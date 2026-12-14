"""Photos hébergées chez les vendeurs, rapatriées sur S3 (external_images.py et
migrations/external_images_2026_12.py). Aucun accès réseau : résolution DNS et
téléchargements simulés.

Lancer depuis backend/ :  python -m pytest tests/test_external_images.py
"""
import io
import os
import socket
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PIL = pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

import external_images as ext  # noqa: E402
from image_variants import CACHE_CONTROL  # noqa: E402
from migrations import external_images_2026_12 as mig  # noqa: E402

SETTINGS = {"S3_BUCKET_NAME": "nengoo-bucket", "AWS_REGION": "us-east-1"}
S3_URL = "https://nengoo-bucket.s3.us-east-1.amazonaws.com/uploads/abc-robe.jpg"

# Faux DNS : domaines des vendeurs -> adresse publique ; « intranet » -> réseau interne
DNS = {"noudyandco.com": "93.184.216.34", "www.nkcarental.com": "93.184.216.35",
       "firstresidencecm.com": "93.184.216.36", "intranet.local": "10.0.0.5"}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    real = socket.getaddrinfo

    def resolve(host, *args, **kwargs):
        if host in DNS:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (DNS[host], 0))]
        if host.replace(".", "").isdigit() or ":" in host:  # adresse IP écrite telle quelle
            return real(host, *args, **kwargs)
        raise socket.gaierror("inconnu")
    monkeypatch.setattr(ext.socket, "getaddrinfo", resolve)


def image(fmt="JPEG", size=(1600, 1200)):
    out = io.BytesIO()
    Image.new("RGB", size, (120, 40, 160)).save(out, fmt)
    return out.getvalue()


class Response:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}
        self.closed = False

    def iter_content(self, size):
        for i in range(0, len(self.body), size):
            yield self.body[i:i + size]

    def close(self):
        self.closed = True


def web(pages):
    """Faux site : adresse -> réponse ; note les adresses demandées."""
    asked = []

    def get(url):
        asked.append(url)
        page = pages.get(url)
        return page() if callable(page) else (page or Response(404))
    get.asked = asked
    return get


def test_is_external():
    assert ext.is_external("https://noudyandco.com/wp-content/uploads/robe.jpg", "nengoo-bucket")
    assert not ext.is_external(S3_URL, "nengoo-bucket")
    assert not ext.is_external("", "nengoo-bucket")
    assert not ext.is_external("data:image/png;base64,xx", "nengoo-bucket")


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "192.168.1.10", "169.254.169.254", "::1", "intranet.local"])
def test_private_addresses_refused(host):
    with pytest.raises(ext.ExternalImageError, match="non publique"):
        ext.check_host(host)


def test_download_follows_checked_redirects():
    jpg = image()
    get = web({
        "http://noudyandco.com/a.jpg": Response(301, headers={"Location": "https://noudyandco.com/a.jpg"}),
        "https://noudyandco.com/a.jpg": Response(200, jpg),
    })
    assert ext.download("http://noudyandco.com/a.jpg", get) == jpg
    # Redirection vers le réseau interne : refusée avant toute requête
    get = web({"https://noudyandco.com/b.jpg": Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data"})})
    with pytest.raises(ext.ExternalImageError, match="non publique"):
        ext.download("https://noudyandco.com/b.jpg", get)
    assert get.asked == ["https://noudyandco.com/b.jpg"]
    # Boucle de redirections
    loop = web({"https://noudyandco.com/c.jpg": Response(302, headers={"Location": "/c.jpg"})})
    with pytest.raises(ext.ExternalImageError, match="redirections"):
        ext.download("https://noudyandco.com/c.jpg", loop)


def test_download_errors_and_size_limit(monkeypatch):
    with pytest.raises(ext.ExternalImageError, match="404"):
        ext.download("https://noudyandco.com/absente.jpg", web({}))
    with pytest.raises(ext.ExternalImageError, match="non http"):
        ext.download("ftp://noudyandco.com/a.jpg", web({}))
    monkeypatch.setattr(ext, "MAX_BYTES", 1000)
    big = web({"https://noudyandco.com/big.jpg": Response(200, b"x" * 5000)})
    with pytest.raises(ext.ExternalImageError, match="trop lourde"):
        ext.download("https://noudyandco.com/big.jpg", big)
    announced = web({"https://noudyandco.com/big.jpg": Response(200, b"", {"Content-Length": "999999"})})
    with pytest.raises(ext.ExternalImageError, match="trop lourde"):
        ext.download("https://noudyandco.com/big.jpg", announced)


def test_image_format():
    assert ext.image_format(image("PNG")) == ("png", "image/png")
    assert ext.image_format(image("WEBP")) == ("webp", "image/webp")
    with pytest.raises(ext.ExternalImageError, match="pas une image"):
        ext.image_format(b"<html>Page introuvable</html>")
    with pytest.raises(ext.ExternalImageError, match="non accept"):
        ext.image_format(image("BMP"))


def test_file_stem():
    assert ext.file_stem("https://noudyandco.com/wp-content/uploads/IMG_2034%20(1).jpeg?v=3") == "IMG_2034-1"
    assert ext.file_stem("https://firstresidencecm.com/photos/Séjour-éclairé.png") == "Sejour-eclaire"
    assert ext.file_stem("https://nkcarental.com/") == "photo"


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType, CacheControl):
        self.objects[Key] = {"Body": Body, "ContentType": ContentType, "CacheControl": CacheControl}

    def get_object(self, Bucket, Key):
        obj = self.objects[Key]
        return {"Body": io.BytesIO(obj["Body"]), **{k: v for k, v in obj.items() if k != "Body"}}

    def copy_object(self, **kwargs):
        raise AssertionError("l'original est déjà envoyé avec son en-tête de cache")


def test_import_external():
    s3 = FakeS3()
    get = web({"https://noudyandco.com/wp-content/uploads/Robe%20wax.png": Response(200, image("PNG"))})
    copy = ext.import_external(s3, SETTINGS, "https://noudyandco.com/wp-content/uploads/Robe%20wax.png", get)
    assert copy["key"].startswith("uploads/") and copy["key"].endswith("-Robe-wax.png")
    assert copy["url"].startswith("https://nengoo-bucket.s3.us-east-1.amazonaws.com/uploads/")
    stored = s3.objects[copy["key"]]
    assert stored["ContentType"] == "image/png" and stored["CacheControl"] == CACHE_CONTROL
    assert ext.media_doc(copy, "s1")["name"] == "Robe-wax.png"


class Collection:
    def __init__(self, docs=()):
        self.docs = [dict(d) for d in docs]

    def _match(self, doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    def update_one(self, query, update, upsert=False):
        for doc in self.docs:
            if self._match(doc, query):
                doc.update(update.get("$set", {}))
                return SimpleNamespace(matched_count=1)
        if upsert:
            self.docs.append({**query, **update.get("$setOnInsert", {})})
        return SimpleNamespace(matched_count=0)


def test_migrate_products():
    s3 = FakeS3()
    pages = {
        "https://noudyandco.com/robe.jpg": lambda: Response(200, image()),
        "https://www.nkcarental.com/suv.webp": lambda: Response(200, image("WEBP")),
        "https://firstresidencecm.com/salon.jpg": lambda: Response(404),
    }
    get = web(pages)
    fetch = lambda s3_, settings, url: ext.import_external(s3_, settings, url, get)  # noqa: E731
    products = [
        {"_id": 1, "id": "p1", "sellerId": "s1",
         "images": ["https://noudyandco.com/robe.jpg", S3_URL, "https://firstresidencecm.com/salon.jpg"],
         "thumbnails": ["", "t-s3", ""], "previews": ["", "p-s3", ""]},
        # Même photo que p1 : copiée une seule fois
        {"_id": 2, "id": "p2", "sellerId": "s2",
         "images": ["https://www.nkcarental.com/suv.webp", "https://noudyandco.com/robe.jpg"]},
    ]
    db = SimpleNamespace(products=Collection(products), media=Collection())
    imported, report = {}, {"imported": 0, "failed": [], "skipped": []}
    journal = {"products": [], "keys": [], "media": []}
    for product in products:
        assert mig.migrate_product(db, s3, SETTINGS, product, imported, journal, report, fetch)

    p1, p2 = db.products.docs
    robe = imported["https://noudyandco.com/robe.jpg"]["url"]
    assert p1["images"] == [robe, S3_URL, "https://firstresidencecm.com/salon.jpg"]  # 404 : adresse gardée
    assert p1["thumbnails"][0].endswith(".webp") and "/variants/w400/" in p1["thumbnails"][0]
    assert p1["previews"][0].endswith(".webp") and "/variants/w1000/" in p1["previews"][0]
    assert p1["thumbnails"][1:] == ["t-s3", ""] and p1["previews"][1:] == ["p-s3", ""]
    assert p2["images"][1] == robe and p2["images"][0].startswith("https://nengoo-bucket.")
    assert get.asked.count("https://noudyandco.com/robe.jpg") == 1
    assert report["imported"] == 2
    assert [f["url"] for f in report["failed"]] == ["https://firstresidencecm.com/salon.jpg"]
    # Annulation : produits d'avant, 2 originaux + 4 versions réduites, 2 entrées de médiathèque
    assert [e["before"]["images"] for e in journal["products"]] == [products[0]["images"], products[1]["images"]]
    assert len(journal["keys"]) == 6 and set(journal["keys"]) <= set(s3.objects)
    assert {m["ownerId"] for m in db.media.docs} == {"s1", "s2"}

    # Produit modifié pendant la migration : pas écrasé, signalé
    changed = {"_id": 3, "id": "p3", "images": ["https://noudyandco.com/robe.jpg"]}
    db.products.docs.append({**changed, "images": ["https://autre"]})
    assert not mig.migrate_product(db, s3, SETTINGS, changed, imported, journal, report, fetch)
    assert report["skipped"] == ["p3"]


def test_pending_filters_hosts():
    products = [{"images": ["https://noudyandco.com/a.jpg", S3_URL]}, {"images": ["https://www.nkcarental.com/b.jpg"]}]
    assert [urls for _, urls in mig.pending(products, "nengoo-bucket")] == [
        ["https://noudyandco.com/a.jpg"], ["https://www.nkcarental.com/b.jpg"]]
    assert [urls for _, urls in mig.pending(products, "nengoo-bucket", {"www.nkcarental.com"})] == [
        ["https://www.nkcarental.com/b.jpg"]]


def _local_mongo():
    from pymongo import MongoClient
    try:
        MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=500).server_info()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _local_mongo(), reason="pas de MongoDB local")
def test_saving_a_product_imports_external_photos(monkeypatch):
    """Tâche de fond après l'enregistrement d'un produit (refresh_product_variants)."""
    import asyncio
    import uuid
    from motor.motor_asyncio import AsyncIOMotorClient
    import image_variants as iv

    s3 = FakeS3()
    s3.objects["uploads/abc-robe.jpg"] = {"Body": image(), "ContentType": "image/jpeg", "CacheControl": CACHE_CONTROL}
    monkeypatch.setattr(iv, "s3_settings", lambda: SETTINGS)
    monkeypatch.setattr(iv, "s3_client", lambda settings: s3)
    monkeypatch.setattr(ext, "_get", web({"https://noudyandco.com/robe.jpg": Response(200, image("PNG"))}))
    name = f"nengoo_pytest_{uuid.uuid4().hex[:6]}"

    async def scenario():
        client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
        db = client[name]
        try:
            await db.products.insert_one({"id": "p1", "sellerId": "s1", "images": [
                "https://noudyandco.com/robe.jpg", S3_URL, "https://firstresidencecm.com/absente.jpg"]})
            await iv.refresh_product_variants(db, "p1")
            p = await db.products.find_one({"id": "p1"})
            assert p["images"][0].startswith("https://nengoo-bucket.") and p["images"][0].endswith("-robe.png")
            assert p["images"][1:] == [S3_URL, "https://firstresidencecm.com/absente.jpg"]
            assert all(p["thumbnails"][:2]) and all(p["previews"][:2]) and p["thumbnails"][2] == ""
            media = await db.media.find_one({"url": p["images"][0]})
            assert media["ownerId"] == "s1" and media["thumbnail"] == p["thumbnails"][0]
        finally:
            await client.drop_database(name)

    asyncio.run(scenario())
