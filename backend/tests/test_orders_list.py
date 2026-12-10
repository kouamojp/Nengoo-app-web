"""Liste des commandes de l'admin : une commande à l'ancien format ne doit pas
faire échouer toute la liste.

Base MongoDB LOCALE jetable (ignoré si MongoDB n'est pas lancé).
Lancer depuis backend/ :  python -m pytest tests/test_orders_list.py
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime

import pytest
from starlette.requests import Request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402


def _local_mongo():
    from pymongo import MongoClient
    try:
        MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=500).server_info()
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _local_mongo(), reason="pas de MongoDB local")


@needs_db
def test_admin_order_list_survives_legacy_and_broken_orders(monkeypatch):
    from motor.motor_asyncio import AsyncIOMotorClient
    name = f"nengoo_pytest_{uuid.uuid4().hex[:6]}"
    monkeypatch.setattr(server, "session_claims", lambda request: {"sub": "admin_1", "type": "admin", "role": "super_admin"})
    monkeypatch.setattr(server, "is_staff", lambda claims: True)

    async def scenario():
        client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
        db = client[name]
        monkeypatch.setattr(server, "db", db)
        try:
            await db.orders.insert_many([
                # Format actuel
                {"id": "ord_new", "buyerId": "b1", "buyerName": "Awa", "sellerId": "s1", "sellerName": "Chez Awa",
                 "products": [{"productId": "p1", "name": "Ananas", "quantity": 1, "price": 5000}],
                 "totalAmount": 5000.0, "shippingAddress": "Akwa", "shippingCity": "Douala",
                 "shippingRegion": "Littoral", "shippingPhone": "+237690000001", "status": "received",
                 "orderedDate": datetime(2026, 12, 1)},
                # Ancien format : orderDate, total, items, adresse en objet
                {"id": "CMD001", "buyerId": "b2", "buyerName": "Paul", "sellerId": "s1", "sellerName": "Chez Awa",
                 "items": [{"productId": "p2", "productName": "Pagne", "quantity": 2, "price": 7500}],
                 "total": 15000, "shippingAddress": {"address": "Bastos", "city": "Yaoundé", "phone": "+237690000002"},
                 "status": "delivered", "orderDate": datetime(2026, 1, 1)},
                # Illisible (montant et produits mal formés) : ignorée, sans bloquer les autres
                {"id": "ord_broken", "buyerId": "b3", "buyerName": "X", "sellerId": "s1", "sellerName": "Chez Awa",
                 "products": "oops", "totalAmount": "abc", "shippingAddress": "", "status": "received",
                 "orderedDate": datetime(2026, 6, 1)},
            ])
            request = Request({"type": "http", "method": "GET", "path": "/api/orders", "headers": [],
                               "query_string": b"", "state": {}})
            orders = await server.list_orders(request, None, None, "super_admin")
            by_id = {o.id: o for o in orders}
            assert set(by_id) == {"ord_new", "CMD001"}
            legacy = by_id["CMD001"]
            assert legacy.orderedDate == datetime(2026, 1, 1)
            assert legacy.totalAmount == 15000
            assert [(p.name, p.quantity, p.price) for p in legacy.products] == [("Pagne", 2, 7500)]
            assert legacy.shippingCity == "Yaoundé"
        finally:
            await client.drop_database(name)
            client.close()

    asyncio.run(scenario())
