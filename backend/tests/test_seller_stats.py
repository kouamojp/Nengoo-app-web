"""Statistiques des produits d'un vendeur (routers/seller_stats.py).

Lancer depuis backend/ :  python -m pytest tests/test_seller_stats.py
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402  (avant les routeurs)
from routers import highlights as hl  # noqa: E402
from routers import seller_stats as st  # noqa: E402
from tests.session_helpers import session  # noqa: E402


def _local_mongo():
    from pymongo import MongoClient
    try:
        MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=500).server_info()
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _local_mongo(), reason="pas de MongoDB local")


@needs_db
def test_product_stats(monkeypatch):
    from motor.motor_asyncio import AsyncIOMotorClient
    name = f"nengoo_pytest_{uuid.uuid4().hex[:6]}"

    async def scenario():
        client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
        db = client[name]
        for module in (server, hl, st):
            monkeypatch.setattr(module, "db", db)
        now = datetime.utcnow()
        old = now - timedelta(days=60)
        try:
            await db.products.insert_many([
                {"id": "a", "sellerId": "s1", "name": {"fr": "Robe  wax", "en": "Dress"}, "price": 5000,
                 "views": 40, "favorites": 2, "images": ["https://cdn/a.jpg"], "thumbnails": [""]},
                {"id": "b", "sellerId": "s1", "name": "Coiffure", "kind": "service", "price": 3000},
                {"id": "x", "sellerId": "s2", "name": "Autre boutique", "price": 1},
            ])
            human = SimpleNamespace(headers={"user-agent": "Mozilla/5.0"})
            for _ in range(3):
                await hl.count_product_view("a", human)
            await hl.count_product_view("x", human)
            await db.product_stats.insert_one(
                {"_id": f"b:{old:%Y-%m-%d}", "productId": "b", "sellerId": "s1", "day": f"{old:%Y-%m-%d}", "views": 9})
            await db.whatsapp_clicks.insert_many([
                {"productId": "b", "sellerId": "s1", "timestamp": now},
                {"productId": "b", "sellerId": "s1", "timestamp": now},
                {"productId": "b", "sellerId": "s1", "timestamp": old},
                {"productId": "x", "sellerId": "s1", "timestamp": now},  # vendeur annoncé par le navigateur : ignoré
            ])
            await db.orders.insert_many([
                {"id": "o1", "sellerId": "s1", "status": "delivered", "orderedDate": now,
                 "products": [{"productId": "a", "quantity": 2, "price": 5000}]},
                {"id": "o2", "sellerId": "s1", "status": "cancelled", "orderedDate": now,
                 "products": [{"productId": "a", "quantity": 9, "price": 5000}]},
                {"id": "o3", "sellerId": "s1", "status": "delivered", "orderedDate": old,
                 "products": [{"productId": "a", "quantity": 9, "price": 5000}]},
            ])

            stats = await st.seller_product_stats("s1", session("seller", "s1"), days=30)
            assert len(stats["daily"]) == 30 and stats["daily"][-1]["day"] == f"{now:%Y-%m-%d}"
            assert stats["daily"][-1] == {"day": f"{now:%Y-%m-%d}", "views": 3, "contacts": 2, "orders": 1}
            assert stats["totals"] == {"views": 3, "viewsAllTime": 43, "contacts": 2, "orders": 1,
                                       "units": 2, "revenue": 10000, "favorites": 2, "products": 2}
            rows = {r["id"]: r for r in stats["products"]}
            assert set(rows) == {"a", "b"}
            assert rows["a"]["name"] == "Robe wax" and rows["a"]["image"] == "https://cdn/a.jpg"
            assert (rows["a"]["views"], rows["a"]["viewsAllTime"], rows["a"]["units"]) == (3, 43, 2)
            assert (rows["b"]["contacts"], rows["b"]["views"]) == (2, 0)
            assert stats["viewsTrackedSince"] == f"{old:%Y-%m-%d}"

            wide = await st.seller_product_stats("s1", session("seller", "s1"), days=90)
            assert wide["totals"]["views"] == 12 and wide["totals"]["contacts"] == 3 and wide["totals"]["units"] == 11

            # Les chiffres d'une boutique ne sont visibles que par elle (ou l'équipe)
            with pytest.raises(HTTPException):
                await st.seller_product_stats("s1", session("seller", "s2"), days=30)
            await st.seller_product_stats("s1", session("admin", "adm", role="admin"), days=7)
        finally:
            await client.drop_database(name)

    asyncio.run(scenario())
