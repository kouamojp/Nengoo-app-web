"""
Pose « Cache-Control: public, max-age=31536000, immutable » sur les fichiers
du bucket public qui ne l'ont pas encore (logos de boutique, images du
carrousel, bannières, catégories, photos envoyées avant novembre…).
Voir s3_cache.py.

Les fichiers sont trouvés dans le bucket (dossier uploads/) si la clé AWS a le
droit ListBucket, sinon dans la base : toute adresse de notre bucket présente
dans un document, quelle que soit la collection.

Seul l'en-tête change : contenu, adresse, type et métadonnées restent
identiques ; il n'y a donc rien à annuler. Les navigateurs qui ont déjà la
photo la gardent jusqu'à un an.

Par défaut le script SIMULE (lecture seule) : il compte les fichiers sans
en-tête. --apply les corrige ; --limit N pour commencer par quelques-uns.

  python -m migrations.cache_headers_2026_12 --url "$MONGO_URL" --db nengoo
  python -m migrations.cache_headers_2026_12 --url "$MONGO_URL" --db nengoo --apply --limit 5
  python -m migrations.cache_headers_2026_12 --url "$MONGO_URL" --db nengoo --apply
"""
import argparse
import collections
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from botocore.exceptions import ClientError
from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from image_variants import CACHE_CONTROL, key_from_url, s3_client, s3_settings  # noqa: E402
from s3_cache import set_cache_header  # noqa: E402

PREFIX = "uploads/"


def keys_in_bucket(s3, bucket):
    """Fichiers du dossier uploads/ ; None si la clé AWS n'a pas le droit de lister."""
    keys = []
    try:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
            keys += [o["Key"] for o in page.get("Contents", []) if not o["Key"].endswith("/")]
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in ("AccessDenied", "AllAccessDisabled"):
            return None
        raise
    return keys


def urls_in(value, bucket, found):
    """Adresses de notre bucket dans un document (champs imbriqués compris)."""
    if isinstance(value, str):
        key = key_from_url(value.strip(), bucket)
        if key:
            found.add(key)
    elif isinstance(value, dict):
        for v in value.values():
            urls_in(v, bucket, found)
    elif isinstance(value, (list, tuple)):
        for v in value:
            urls_in(v, bucket, found)
    return found


def keys_in_database(db, bucket):
    found = set()
    for name in db.list_collection_names():
        for doc in db[name].find({}):
            urls_in(doc, bucket, found)
    return sorted(found)


def group_of(key):
    parts = key.split("/")
    return "/".join(parts[:3]) if parts[1:2] == ["variants"] else parts[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="mongodb://127.0.0.1:27017")
    parser.add_argument("--db", default="nengoo_test")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, help="nombre maximal de fichiers à corriger")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    settings = s3_settings()
    if not settings:
        sys.exit("Variables AWS absentes du .env.")
    s3 = s3_client(settings)
    bucket = settings["S3_BUCKET_NAME"]

    keys = keys_in_bucket(s3, bucket)
    source = "bucket"
    if keys is None:
        source = "base"
        keys = keys_in_database(MongoClient(args.url, serverSelectionTimeoutMS=20000)[args.db], bucket)
    print(f"{len(keys)} fichier(s) trouvé(s) ({'liste du bucket' if source == 'bucket' else 'adresses en base'})")

    def head(key):
        try:
            return key, s3.head_object(Bucket=bucket, Key=key)
        except ClientError as error:
            return key, error

    todo, absent, by_group = [], 0, collections.Counter()
    with ThreadPoolExecutor(args.workers) as pool:
        for key, info in pool.map(head, keys):
            if isinstance(info, Exception):
                absent += 1
            elif info.get("CacheControl") != CACHE_CONTROL:
                todo.append((key, info))
                by_group[group_of(key)] += 1
    print(f"{len(todo)} sans en-tête de cache, {len(keys) - len(todo) - absent} déjà en cache"
          + (f", {absent} introuvable(s)" if absent else ""))
    for group, n in by_group.most_common():
        print(f"  {n:>5}  {group}/")
    if args.limit:
        todo = todo[:args.limit]
    if not args.apply:
        print("Rien n'a été écrit. Relancez avec --apply pour poser l'en-tête.")
        return

    def fix(item):
        key, info = item
        try:
            set_cache_header(s3, bucket, key, info)
            return None
        except Exception as error:
            return f"{key} : {error}"

    with ThreadPoolExecutor(args.workers) as pool:
        failures = [f for f in pool.map(fix, todo) if f]
    for failure in failures:
        print("  échec  ", failure)
    print(f"{len(todo) - len(failures)} fichier(s) mis en cache, {len(failures)} échec(s).")


if __name__ == "__main__":
    main()
