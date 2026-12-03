"""Flux Google Merchant Center : seuls les articles en ligne, en stock, avec
image, au format RSS attendu par Google.

Lancer depuis backend/ :  python -m pytest tests/test_merchant_feed.py
"""
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import merchant_feed  # noqa: E402

G = "{http://base.google.com/ns/1.0}"
SITE = "https://www.nengoo.com"
CATEGORIES = [
    {"id": "mode", "name": "Mode", "parentId": None},
    {"id": "robes", "name": "Robes", "parentId": "mode"},
]


def product(**fields):
    base = {
        "id": "p1", "slug": "robe-pagne", "name": "Robe  pagne", "status": "approved",
        "description": "<p>Robe <b>en pagne</b> &amp; coton</p>", "price": 15000, "stock": 3,
        "category": "robes", "images": ["https://cdn.nengoo.com/a.jpg", "https://cdn.nengoo.com/b.jpg"],
        "sellerName": "Atelier Mballa",
    }
    base.update(fields)
    return base


def items(products):
    root = ET.fromstring(merchant_feed.build_feed(products, CATEGORIES, SITE))
    return [{child.tag.replace(G, ""): child.text for child in item} | {
        "extra": [c.text for c in item if c.tag == G + "additional_image_link"]}
        for item in root.iter("item")]


def test_article_fields():
    [item] = items([product()])
    assert item["id"] == "p1"
    assert item["title"] == "Robe pagne"
    assert item["link"] == f"{SITE}/product/robe-pagne"
    assert item["description"] == "Robe en pagne & coton"
    assert item["price"] == "15000 XAF"
    assert "sale_price" not in item
    assert item["availability"] == "in_stock"
    assert item["condition"] == "new"
    assert item["identifier_exists"] == "no"
    assert item["product_type"] == "Mode > Robes"
    assert item["image_link"] == "https://cdn.nengoo.com/a.jpg"
    assert item["extra"] == ["https://cdn.nengoo.com/b.jpg"]


def test_promo_brand_and_condition():
    [item] = items([product(promoPrice=12000, brand="Nike", condition="used")])
    assert item["price"] == "15000 XAF"
    assert item["sale_price"] == "12000 XAF"
    assert item["brand"] == "Nike"
    assert "identifier_exists" not in item
    assert item["condition"] == "used"


def test_only_buyable_articles():
    kept = items([
        product(id="ok"),
        product(id="service", kind="service"),
        product(id="house", kind="property"),
        product(id="car", kind="vehicle"),
        product(id="meal", kind="meal"),
        product(id="empty", stock=0),
        product(id="pending", status="pending"),
        product(id="noimage", images=[]),
        product(id="free", price=0),
    ])
    assert [i["id"] for i in kept] == ["ok"]


def test_originals_not_doubled_by_previews():
    [item] = items([product(images=["https://cdn.nengoo.com/a.jpg"],
                            previews=["https://cdn.nengoo.com/w1000/a.webp"])])
    assert item["image_link"] == "https://cdn.nengoo.com/a.jpg"
    assert item["extra"] == []
    [item] = items([product(images=[], previews=["https://cdn.nengoo.com/w1000/a.webp"])])
    assert item["image_link"] == "https://cdn.nengoo.com/w1000/a.webp"
