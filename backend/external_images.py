"""
Photos produit hébergées ailleurs que chez nous (site du vendeur, par exemple
noudyandco.com, nkcarental.com, firstresidencecm.com) : rapatriées sur S3,
dans uploads/ comme les photos envoyées depuis la médiathèque, pour profiter
ensuite des versions réduites WebP (image_variants.py).

Pourquoi : ces sites sont lents, changent leurs adresses ou disparaissent ; la
photo se casse alors sur Nengoo, sans version réduite pour les listes.

Le téléchargement est fait par le serveur : il ne suit que des adresses
http(s) publiques (jamais le réseau interne ni le service de métadonnées du
cloud, à chaque redirection), s'arrête à MAX_BYTES, et ne garde le fichier
que si Pillow y lit une vraie image JPEG, PNG, WebP ou GIF.
"""
import io
import ipaddress
import logging
import re
import socket
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Callable, Dict, Optional
from urllib.parse import unquote, urljoin, urlparse

from image_variants import CACHE_CONTROL, key_from_url, public_url

logger = logging.getLogger(__name__)

MAX_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 4
TIMEOUT = (5, 25)  # connexion, lecture (secondes)
USER_AGENT = "Mozilla/5.0 (compatible; NengooImageImport/1.0; +https://www.nengoo.com)"
FORMATS = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"),
           "WEBP": ("webp", "image/webp"), "GIF": ("gif", "image/gif")}


class ExternalImageError(Exception):
    """Photo impossible à rapatrier : la raison est lisible par l'équipe."""


def is_external(url: str, bucket: str) -> bool:
    """Photo http(s) qui n'est pas dans notre bucket."""
    return bool(url) and url.lower().startswith(("http://", "https://")) and not key_from_url(url, bucket)


def check_host(hostname: Optional[str]) -> None:
    """Refuse les adresses non publiques (localhost, réseau interne, métadonnées du cloud)."""
    if not hostname:
        raise ExternalImageError("adresse sans nom de domaine")
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ExternalImageError(f"domaine introuvable ({hostname})") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            raise ExternalImageError(f"adresse non publique refusée ({hostname})")


def _get(url: str):
    import requests
    return requests.get(url, stream=True, timeout=TIMEOUT, allow_redirects=False,
                        headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.5"})


def download(url: str, get: Optional[Callable] = None) -> bytes:
    """Contenu de la photo (MAX_BYTES au plus), redirections vérifiées une à une."""
    get = get or _get
    for _ in range(MAX_REDIRECTS + 1):
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ExternalImageError("adresse non http(s)")
        check_host(parsed.hostname)
        response = get(url)
        try:
            if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                raise ExternalImageError(f"le site répond {response.status_code}")
            if int(response.headers.get("Content-Length") or 0) > MAX_BYTES:
                raise ExternalImageError("photo trop lourde")
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data += chunk
                if len(data) > MAX_BYTES:
                    raise ExternalImageError("photo trop lourde")
            return bytes(data)
        finally:
            response.close()
    raise ExternalImageError("trop de redirections")


def image_format(data: bytes):
    """(extension, type MIME) d'une vraie image ; sinon ExternalImageError."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ExternalImageError("le fichier n'est pas une image lisible") from exc
    if fmt not in FORMATS:
        raise ExternalImageError(f"format d'image non accepté ({fmt})")
    return FORMATS[fmt]


def file_stem(url: str) -> str:
    """Nom lisible tiré de l'adresse : « .../IMG_2034%20(1).jpeg » -> « IMG_2034-1 »."""
    name = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-_")[:80] or "photo"


def import_external(s3, settings: dict, url: str, get: Optional[Callable] = None) -> Dict[str, object]:
    """Copie une photo externe sur S3 (uploads/<uuid>-<nom>.<ext>).

    Renvoie {"url", "key", "size", "mimeType"} ; ExternalImageError si la
    photo est inaccessible ou n'est pas une image."""
    data = download(url, get)
    ext, mime = image_format(data)
    key = f"uploads/{uuid.uuid4()}-{file_stem(url)}.{ext}"
    s3.put_object(Bucket=settings["S3_BUCKET_NAME"], Key=key, Body=data,
                  ContentType=mime, CacheControl=CACHE_CONTROL)
    return {"url": public_url(settings, key), "key": key, "size": len(data), "mimeType": mime}


def media_doc(imported: dict, owner: Optional[str], thumbnail: str = "") -> dict:
    """Entrée de la médiathèque (collection `media`) pour une photo rapatriée."""
    doc = {
        "id": f"med_{uuid.uuid4().hex[:12]}", "url": imported["url"], "key": imported["key"],
        "name": imported["key"].rsplit("/", 1)[-1].split("-", 5)[-1],  # sans le préfixe uuid
        "mimeType": imported["mimeType"], "kind": "image", "size": imported["size"],
        "uploadedAt": datetime.now(timezone.utc).isoformat(), "thumbnail": thumbnail,
    }
    if owner:
        doc["ownerId"] = owner
    return doc
