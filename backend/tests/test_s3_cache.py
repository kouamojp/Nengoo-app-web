"""En-tête de cache des fichiers S3 (s3_cache.py, migrations/cache_headers_2026_12.py).

Lancer depuis backend/ :  python -m pytest tests/test_s3_cache.py
"""
import asyncio
import os
import sys

from botocore.exceptions import ClientError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import s3_cache  # noqa: E402
from image_variants import CACHE_CONTROL  # noqa: E402
from migrations import cache_headers_2026_12 as mig  # noqa: E402

BUCKET = "nengoo-bucket"
SETTINGS = {"S3_BUCKET_NAME": BUCKET, "AWS_REGION": "us-east-1"}


class FakeS3:
    def __init__(self, objects=None):
        self.objects = objects or {}
        self.copies = []
        self.heads = 0

    def head_object(self, Bucket, Key):
        self.heads += 1
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return dict(self.objects[Key])

    def copy_object(self, **kwargs):
        self.copies.append(kwargs)
        obj = self.objects[kwargs["Key"]]
        obj.update(CacheControl=kwargs["CacheControl"], ContentType=kwargs["ContentType"],
                   Metadata=kwargs["Metadata"])


def test_set_cache_header_keeps_type_and_metadata():
    s3 = FakeS3({"uploads/a-logo.png": {"ContentType": "image/png", "Metadata": {"owner": "s1"},
                                        "ContentDisposition": "inline"}})
    assert s3_cache.set_cache_header(s3, BUCKET, "uploads/a-logo.png") is True
    copy = s3.copies[0]
    assert copy["CopySource"] == {"Bucket": BUCKET, "Key": "uploads/a-logo.png"}
    assert copy["MetadataDirective"] == "REPLACE" and copy["CacheControl"] == CACHE_CONTROL
    assert (copy["ContentType"], copy["Metadata"], copy["ContentDisposition"]) == ("image/png", {"owner": "s1"}, "inline")
    # Déjà en cache : rien à recopier
    assert s3_cache.set_cache_header(s3, BUCKET, "uploads/a-logo.png") is False
    assert len(s3.copies) == 1


def test_watch_waits_for_the_upload(monkeypatch):
    s3 = FakeS3()
    monkeypatch.setattr(s3_cache, "s3_settings", lambda: SETTINGS)
    monkeypatch.setattr(s3_cache, "s3_client", lambda settings: s3)

    async def scenario():
        arrives = asyncio.get_running_loop().call_later(
            0.025, lambda: s3.objects.update({"uploads/b-photo.jpg": {"ContentType": "image/jpeg"}}))
        await s3_cache._watch("uploads/b-photo.jpg", delays=(0.01, 0.01, 0.01, 0.01, 0.01))
        arrives.cancel()

    asyncio.run(scenario())
    assert s3.objects["uploads/b-photo.jpg"]["CacheControl"] == CACHE_CONTROL
    assert 2 <= s3.heads <= 4  # absent au début, posé dès l'arrivée, puis plus rien

    # Envoi jamais fait : abandon sans erreur
    s3 = FakeS3()
    monkeypatch.setattr(s3_cache, "s3_client", lambda settings: s3)
    asyncio.run(s3_cache._watch("uploads/jamais.jpg", delays=(0.001, 0.001)))
    assert s3.heads == 2 and not s3.copies


def test_watch_upload_outside_server_does_nothing():
    s3_cache.watch_upload("uploads/x.jpg")  # pas de boucle asyncio : ignoré


def test_urls_found_in_database_documents():
    base = f"https://{BUCKET}.s3.us-east-1.amazonaws.com/"
    doc = {
        "logoUrl": base + "uploads/l-logo.png",
        "heroSources": [{"src": base + "uploads/variants/hero/w1000/h.webp"}],
        "images": [base + "uploads/p%20photo.jpg", "https://noudyandco.com/a.jpg", ""],
        "note": "texte libre", "n": 3,
    }
    assert mig.urls_in(doc, BUCKET, set()) == {
        "uploads/l-logo.png", "uploads/variants/hero/w1000/h.webp", "uploads/p photo.jpg"}
    assert mig.group_of("uploads/variants/w400/a.webp") == "uploads/variants/w400"
    assert mig.group_of("uploads/a-logo.png") == "uploads"
