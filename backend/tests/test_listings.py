"""Biens immobiliers (kind="property") et véhicules (kind="vehicle") :
contact WhatsApp comme un service, vendus ou loués selon `offer`.

Les scénarios avec base s'exécutent sur une base MongoDB LOCALE jetable
(ignorés si MongoDB n'est pas lancé).
Lancer depuis backend/ :  python -m pytest tests/test_listings.py
"""
import asyncio
import os
import sys
import uuid

import pytest
from fastapi import BackgroundTasks, HTTPException
from pydantic import ValidationError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402
import assistant_tools  # noqa: E402
import product_draft as drafts  # noqa: E402


def _local_mongo():
    from pymongo import MongoClient
    try:
        MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=500).server_info()
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _local_mongo(), reason="pas de MongoDB local")

BASE = dict(name="Studio meublé à Bonapriso", description="Studio meublé, climatisé, Wi-Fi et parking gardé.",
            category="cat_1", price=25000, sellerId="shop", sellerName="Immo Douala", stock=3,
            images=[], colors=["#000000"], condition="new")


def test_models():
    assert server.ProductCreate(**BASE, kind="property", offer="rent_night").offer == "rent_night"
    assert server.ProductCreate(**BASE, kind="vehicle").offer is None
    with pytest.raises(ValidationError):
        server.ProductCreate(**BASE, kind="property", offer="rent_week")


def test_listing_fields():
    # Bien : pas de stock, d'état ni de couleurs ; à la nuit par défaut
    home = server.service_fields({**BASE, "kind": "property"})
    assert (home["stock"], home["condition"], home["colors"], home["offer"]) == (0, None, [], "rent_night")
    assert server.service_fields({**BASE, "kind": "property", "offer": "sale"})["offer"] == "sale"
    # Offre d'un autre type : remplacée par celle par défaut
    assert server.service_fields({**BASE, "kind": "property", "offer": "rent_day"})["offer"] == "rent_night"
    # Véhicule : garde son état (neuf, occasion) ; vendu par défaut
    car = server.service_fields({**BASE, "kind": "vehicle", "condition": "used"})
    assert (car["stock"], car["condition"], car["colors"], car["offer"]) == (0, "used", [], "sale")
    assert server.service_fields({**BASE, "kind": "vehicle", "condition": "refurbished"})["condition"] is None
    assert server.service_fields({**BASE, "kind": "vehicle", "offer": "rent_day"})["offer"] == "rent_day"
    # Les autres types n'ont pas d'offre
    assert server.service_fields({**BASE, "kind": "product", "offer": "sale"})["offer"] is None


def test_whatsapp_only_and_assistant():
    assert server.whatsapp_only({"kind": "property"})
    assert server.whatsapp_only({"kind": "vehicle"})
    assert {"kind": "property"} in assistant_tools.FOR_SALE["$or"]
    assert {"kind": "vehicle"} in assistant_tools.FOR_SALE["$or"]


def test_ai_draft_hints():
    good = '{"usable": true, "name": "Toyota Corolla 2015", "description": "Berline en bon état, intérieur propre.",' \
           ' "specs": {}, "brand": "Toyota", "condition": "used", "colors": ["#ffffff"]}'
    car = drafts.parse_draft(good, kind="vehicle")
    assert (car.brand, car.condition, car.colors) == ("Toyota", "used", [])
    home = drafts.parse_draft(good, kind="property")
    assert (home.condition, home.colors) == (None, [])
    text = drafts.build_messages(["data:a"], 25000, "Immobilier", "property", "fr")[1]["content"][0]["text"]
    assert "bien immobilier" in text


@needs_db
def test_create_update_and_checkout(monkeypatch):
    from motor.motor_asyncio import AsyncIOMotorClient
    name = f"nengoo_pytest_{uuid.uuid4().hex[:6]}"

    async def scenario():
        client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
        db = client[name]
        monkeypatch.setattr(server, "db", db)

        async def no_category_check(_category):
            return None
        monkeypatch.setattr(server, "check_product_category", no_category_check)
        try:
            await db.sellers.insert_one({"id": "shop", "whatsapp": "+237690000003", "businessName": "Immo Douala"})
            home = await server.create_product(server.ProductCreate(**BASE, kind="property", offer="rent_month"),
                                               BackgroundTasks(), current_seller_id="shop", admin_role=None)
            assert (home.kind, home.offer, home.stock) == ("property", "rent_month", 0)

            # Changement de la seule offre : reste un bien, offre vérifiée
            await server.update_product(home.id, server.ProductUpdate(offer="sale"),
                                        BackgroundTasks(), admin_role=None)
            stored = await db.products.find_one({"id": home.id})
            assert (stored["kind"], stored["offer"]) == ("property", "sale")
            await server.update_product(home.id, server.ProductUpdate(offer="rent_day"),
                                        BackgroundTasks(), admin_role=None)
            assert (await db.products.find_one({"id": home.id}))["offer"] == "rent_night"

            # Redevenu un article : plus d'offre
            await server.update_product(home.id, server.ProductUpdate(kind="product", stock=2),
                                        BackgroundTasks(), admin_role=None)
            stored = await db.products.find_one({"id": home.id})
            assert (stored["kind"], stored["offer"], stored["stock"]) == ("product", None, 2)

            # Un véhicule ne passe pas par le panier
            car = await server.create_product(
                server.ProductCreate(**{**BASE, "name": "Toyota Corolla 2015"}, kind="vehicle", offer="rent_day"),
                BackgroundTasks(), current_seller_id="shop", admin_role=None)
            await db.products.update_many({}, {"$set": {"status": "approved"}})
            with pytest.raises(HTTPException) as refused:
                await server.process_checkout(server.CheckoutRequest(
                    firstName="Awa", phone="+237690000002", paymentMethod="cash", deliveryOption="pickup",
                    cartItems=[server.CheckoutProduct(id=car.id, quantity=1)]), BackgroundTasks())
            assert refused.value.status_code == 400 and "véhicule" in refused.value.detail
        finally:
            await client.drop_database(name)
            client.close()

    asyncio.run(scenario())


@needs_db
def test_seller_position_on_products(monkeypatch):
    """Position de la boutique jointe aux produits (tri par point de retrait), jamais enregistrée."""
    from motor.motor_asyncio import AsyncIOMotorClient
    name = f"nengoo_pytest_{uuid.uuid4().hex[:6]}"

    async def scenario():
        client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
        db = client[name]
        monkeypatch.setattr(server, "db", db)
        try:
            await db.sellers.insert_many([
                {"id": "shop", "whatsapp": "+237690000003", "latitude": 4.05, "longitude": 9.7},
                {"id": "nowhere", "whatsapp": "+237690000004"},
            ])
            products = await server.with_seller_details([{"sellerId": "shop"}, {"sellerId": "nowhere"}])
            assert (products[0]["sellerLatitude"], products[0]["sellerLongitude"]) == (4.05, 9.7)
            assert products[1]["sellerLatitude"] is None
            assert {"sellerLatitude", "sellerLongitude"} <= server.SELLER_DETAIL_FIELDS
        finally:
            await client.drop_database(name)
            client.close()

    asyncio.run(scenario())
