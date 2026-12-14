"""
Cache navigateur des fichiers du bucket public (S3_BUCKET_NAME) :
« Cache-Control: public, max-age=31536000, immutable ». Sans risque, car
chaque envoi reçoit un nom unique (uploads/<uuid>-<nom>) : un fichier
modifié change d'adresse, il n'est jamais remplacé.

L'en-tête ne peut pas être imposé dans le lien d'envoi signé : il ferait
partie de la signature, et les applications déjà installées, qui ne
l'envoient pas, verraient leurs envois refusés. Le serveur le pose donc
après coup, en recopiant le fichier sur lui-même (même contenu, mêmes
type et métadonnées) :
  - à chaque lien d'envoi délivré, il surveille l'arrivée du fichier
    (watch_upload) ;
  - les versions réduites, photos rapatriées et vignettes l'ont dès leur
    création ;
  - migrations/cache_headers_2026_12.py rattrape les fichiers existants (et
    ceux manqués lors d'un redémarrage du serveur).
"""
import asyncio
import logging
from typing import Optional, Set

from botocore.exceptions import ClientError

from image_variants import CACHE_CONTROL, s3_client, s3_settings

logger = logging.getLogger(__name__)

# Délais entre deux vérifications de l'arrivée d'un envoi (environ 30 minutes en tout)
WATCH_DELAYS = (5, 10, 15, 30, 60, 120, 240, 420, 900)
_watching: Set[asyncio.Task] = set()


def set_cache_header(s3, bucket: str, key: str, current: Optional[dict] = None) -> bool:
    """Pose l'en-tête de cache s'il manque. `current` : réponse head_object ou
    get_object déjà obtenue. Renvoie True si le fichier a été modifié."""
    current = current if current is not None else s3.head_object(Bucket=bucket, Key=key)
    if current.get("CacheControl") == CACHE_CONTROL:
        return False
    extra = {name: current[name] for name in ("ContentDisposition", "ContentEncoding", "ContentLanguage")
             if current.get(name)}
    s3.copy_object(Bucket=bucket, Key=key, CopySource={"Bucket": bucket, "Key": key},
                   MetadataDirective="REPLACE", CacheControl=CACHE_CONTROL,
                   ContentType=current.get("ContentType") or "application/octet-stream",
                   Metadata=current.get("Metadata") or {}, **extra)
    return True


def _missing(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound")


async def _watch(key: str, delays=WATCH_DELAYS) -> None:
    settings = s3_settings()
    if not settings:
        return
    s3 = s3_client(settings)
    for delay in delays:
        await asyncio.sleep(delay)
        try:
            await asyncio.to_thread(set_cache_header, s3, settings["S3_BUCKET_NAME"], key)
            return
        except ClientError as error:
            if not _missing(error):  # droits, panne S3 : le script de rattrapage s'en chargera
                logger.warning("Cache-Control non posé sur %s : %s", key, error)
                return
        except Exception as error:
            logger.warning("Cache-Control non posé sur %s : %s", key, error)
            return
    # Envoi jamais terminé (ou trop long) : rien à faire


def watch_upload(key: str) -> None:
    """Après un lien d'envoi : pose l'en-tête dès que le fichier arrive sur S3."""
    try:
        task = asyncio.get_running_loop().create_task(_watch(key))
    except RuntimeError:  # hors du serveur (scripts)
        return
    _watching.add(task)  # garde une référence jusqu'à la fin de la tâche
    task.add_done_callback(_watching.discard)
