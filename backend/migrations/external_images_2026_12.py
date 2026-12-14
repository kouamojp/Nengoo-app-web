"""
Rapatrie sur S3 les photos produit hébergées chez les vendeurs (noudyandco.com,
nkcarental.com, firstresidencecm.com…) et crée leurs versions WebP 400 et
1000 px, comme pour les photos envoyées sur Nengoo. Voir external_images.py.

Pour chaque produit : les photos externes sont copiées dans uploads/, le champ
`images` pointe vers la copie (même ordre), `thumbnails` et `previews` sont
remplis, et la photo est ajoutée à la médiathèque du vendeur. Une photo
inaccessible (site en panne, 404, pas une image) garde son adresse d'origine
et figure dans le rapport ; relancer le script la retente.

Par défaut le script SIMULE : il compte les photos par site. --sample N
télécharge N photos pour vérifier qu'elles sont accessibles (rien n'est écrit).
--apply rapatrie ; --limit N pour commencer par quelques produits ; --host
pour un seul site. --undo JOURNAL remet les produits et supprime les copies.

  python -m migrations.external_images_2026_12 --url "$MONGO_URL" --db nengoo --sample 10
  python -m migrations.external_images_2026_12 --url "$MONGO_URL" --db nengoo --allow-remote --apply --limit 3
  python -m migrations.external_images_2026_12 --url "$MONGO_URL" --db nengoo --allow-remote --apply
"""
import argparse
import collections
import datetime
import os
import sys
from urllib.parse import urlparse

from bson import json_util
from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from external_images import (ExternalImageError, download, image_format, import_external,  # noqa: E402
                             is_external, media_doc)
from image_variants import (WIDTHS, aligned_variants, key_from_url, make_variants,  # noqa: E402
                            s3_client, s3_settings, variant_key)
from migrations.categories_2026_11 import LOCAL_HOSTS  # noqa: E402


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "?").lower()


def pending(products, bucket, hosts=None):
    """(produit, photos externes) à traiter, éventuellement pour certains sites seulement."""
    for product in products:
        todo = [u for u in product.get("images") or []
                if is_external(u, bucket) and (not hosts or host_of(u) in hosts)]
        if todo:
            yield product, todo


def migrate_product(db, s3, settings, product, imported, journal, report, fetch=import_external):
    """Rapatrie les photos externes d'un produit. `imported` : cache url -> copie
    (une photo partagée par deux produits n'est copiée qu'une fois)."""
    bucket = settings["S3_BUCKET_NAME"]
    images = product.get("images") or []
    known = {url: {"thumbnails": t, "previews": p} for url, t, p in
             zip(images, product.get("thumbnails") or [], product.get("previews") or []) if t and p}
    new_images = []
    for url in images:
        if not is_external(url, bucket):
            new_images.append(url)
            continue
        if url not in imported:
            try:
                copy = fetch(s3, settings, url)
            except Exception as exc:  # site en panne, 404, pas une image : on garde l'adresse
                reason = str(exc) if isinstance(exc, ExternalImageError) else f"{type(exc).__name__}: {exc}"
                report["failed"].append({"product": product.get("id"), "url": url, "reason": reason})
                imported[url] = None
            else:
                journal["keys"].append(copy["key"])
                variants = {}
                try:
                    variants = make_variants(s3, settings, copy["url"], cache_original=False)
                    journal["keys"] += [variant_key(copy["key"], w) for w in WIDTHS.values()]
                except Exception as exc:  # copie gardée, l'interface affichera l'originale
                    report["failed"].append({"product": product.get("id"), "url": url,
                                             "reason": f"versions réduites : {exc}"})
                imported[url] = {**copy, "variants": variants}
                doc = media_doc(copy, product.get("sellerId"), variants.get("thumbnails", ""))
                db.media.update_one({"url": doc["url"]}, {"$setOnInsert": doc}, upsert=True)
                journal["media"].append(doc["url"])
                report["imported"] += 1
        copy = imported[url]
        if copy:
            new_images.append(copy["url"])
            if copy["variants"]:
                known[copy["url"]] = copy["variants"]
        else:
            new_images.append(url)

    if new_images == images:
        return False
    journal["products"].append({"_id": product["_id"], "before": {
        "images": images, "thumbnails": product.get("thumbnails") or [], "previews": product.get("previews") or []}})
    # Produit modifié entre-temps par le vendeur : on ne l'écrase pas
    result = db.products.update_one({"_id": product["_id"], "images": images},
                                    {"$set": {"images": new_images, **aligned_variants(new_images, known)}})
    if not result.matched_count:
        journal["products"].pop()
        report["skipped"].append(product.get("id"))
        return False
    return True


def sample(products, bucket, hosts, count):
    """Télécharge quelques photos (lecture seule) pour vérifier qu'elles sont accessibles."""
    done = 0
    for _, urls in pending(products, bucket, hosts):
        for url in urls:
            if done >= count:
                return
            done += 1
            try:
                data = download(url)
                ext, _ = image_format(data)
                print(f"  ok      {len(data) // 1024:>6} Ko {ext:<4} {url[:90]}")
            except Exception as exc:
                print(f"  échec   {url[:90]} : {exc}")


def undo(db, s3, bucket, path):
    data = json_util.loads(open(path, encoding="utf-8").read())
    for entry in data["products"]:
        db.products.update_one({"_id": entry["_id"]}, {"$set": entry["before"]})
    for key in data["keys"]:
        s3.delete_object(Bucket=bucket, Key=key)
    if data.get("media"):
        db.media.delete_many({"url": {"$in": data["media"]}})
    print(f"{len(data['products'])} produit(s) remis, {len(data['keys'])} fichier(s) supprimé(s) sur S3, "
          f"{len(data.get('media') or [])} entrée(s) retirée(s) de la médiathèque.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="mongodb://127.0.0.1:27017")
    parser.add_argument("--db", default="nengoo_test")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, help="nombre maximal de produits à traiter")
    parser.add_argument("--host", action="append", help="seulement ce site (répétable), ex. nkcarental.com")
    parser.add_argument("--sample", type=int, default=0, help="télécharger N photos pour test (lecture seule)")
    parser.add_argument("--undo", metavar="JOURNAL")
    parser.add_argument("--allow-remote", action="store_true")
    parser.add_argument("--log-dir", default=os.path.expanduser("~/nengoo-backups"))
    args = parser.parse_args()

    db_hosts = {h.split(":")[0].strip("[]") for h in (urlparse(args.url).netloc.split("@")[-1]).split(",")}
    if not db_hosts <= LOCAL_HOSTS and not args.allow_remote and (args.apply or args.undo):
        sys.exit("Base distante : ajoutez --allow-remote après avoir fait une sauvegarde.")
    settings = s3_settings()
    if not settings:
        sys.exit("Variables AWS absentes du .env.")
    s3 = s3_client(settings)
    bucket = settings["S3_BUCKET_NAME"]
    db = MongoClient(args.url, serverSelectionTimeoutMS=20000)[args.db]

    if args.undo:
        undo(db, s3, bucket, args.undo)
        return

    hosts = {h.lower().removeprefix("www.") for h in args.host or []}
    hosts |= {f"www.{h}" for h in hosts}
    products = list(db.products.find({}, {"_id": 1, "id": 1, "sellerId": 1, "images": 1,
                                          "thumbnails": 1, "previews": 1}))
    todo = list(pending(products, bucket, hosts))
    by_host = collections.Counter(host_of(u) for _, urls in todo for u in urls)
    if args.limit:
        todo = todo[:args.limit]
    print(f"{'MIGRATION' if args.apply else 'SIMULATION'} sur {args.db} : "
          f"{len(todo)} produit(s), {sum(len(u) for _, u in todo)} photo(s) externe(s)")
    for host, n in by_host.most_common():
        print(f"  {n:>5}  {host}")
    if args.sample:
        sample(products, bucket, hosts, args.sample)
    if not args.apply:
        print("Rien n'a été écrit. Relancez avec --apply pour rapatrier.")
        return

    journal = {"database": db.name, "products": [], "keys": [], "media": []}
    report = {"imported": 0, "failed": [], "skipped": []}
    imported = {}
    try:
        for n, (product, _) in enumerate(todo, 1):
            migrate_product(db, s3, settings, product, imported, journal, report)
            if n % 10 == 0:
                print(f"  {n}/{len(todo)} produits")
    finally:
        # Même après une erreur : ce qui a été créé doit pouvoir être annulé
        os.makedirs(args.log_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = os.path.join(args.log_dir, f"migration-photos-externes-{stamp}.json")
        open(path, "w", encoding="utf-8").write(json_util.dumps({**journal, "report": report}))
        for fail in report["failed"]:
            print(f"  échec   {fail['product']}  {fail['url'][:80]} : {fail['reason']}")
        if report["skipped"]:
            print(f"  ignorés (modifiés pendant la migration, à relancer) : {', '.join(report['skipped'])}")
        print(f"{len(journal['products'])} produit(s) mis à jour, {report['imported']} photo(s) rapatriée(s), "
              f"{len(report['failed'])} échec(s)")
        print("Journal d'annulation :", path)


if __name__ == "__main__":
    main()
