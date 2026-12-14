"""Pages déjà remplies (prerender.py) : accueil, catalogue, fiche produit.

Lancer depuis backend/ :  python -m pytest tests/test_prerender.py
"""
import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import prerender  # noqa: E402


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def product(**extra):
    base = {"id": "p1", "slug": "robe-wax", "name": "Robe <wax>", "price": 15000, "stock": 3,
            "images": ["https://cdn/a.jpg"], "thumbnails": ["https://cdn/a-400.webp"],
            "previews": ["https://cdn/a-1000.webp"], "createdAt": "2026-01-01T00:00:00"}
    return {**base, **extra}


def test_price_matches_the_site_format():
    assert prerender.price(12500) == "12 500 FCFA"
    assert prerender.price(None) == "0 FCFA"


def test_card_is_escaped_and_uses_the_small_photo():
    html = prerender.product_card(product(), NOW)
    assert "Robe &lt;wax&gt;" in html and "<wax>" not in html
    assert 'src="https://cdn/a-400.webp"' in html
    assert 'href="/product/robe-wax"' in html
    assert "15 000 FCFA" in html
    assert ">Ajouter<" in html and 'type="button" disabled' not in html


def test_card_badges_follow_the_product_rules():
    out = prerender.product_card(product(stock=0), NOW)
    assert "Rupture de Stock" in out and 'type="button" disabled' in out
    new = prerender.product_card(product(createdAt=(NOW - timedelta(hours=5)).isoformat()), NOW)
    assert ">Nouveau<" in new
    promo = prerender.product_card(product(promoPrice=12000), NOW)
    assert "-20 %" in promo and "line-through" in promo
    rental = prerender.product_card(product(kind="property", offer="rent_night", sellerWhatsapp="237600"), NOW)
    assert "Immobilier · Location" in rental and " / nuit" in rental and ">Contacter<" in rental
    service = prerender.product_card(product(kind="service", stock=0), NOW)
    assert "Voir le service" in service


def test_card_without_photo_shows_the_shop_logo():
    html = prerender.product_card(product(images=[], thumbnails=[], sellerLogo="https://cdn/logo.png"), NOW)
    assert 'src="https://cdn/logo.png"' in html and "img-logo" in html


def test_home_lists_filled_categories_and_products():
    categories = [
        {"id": "a", "name": "Mode femme", "productCount": 1},
        {"id": "b", "name": "Informatique", "productCount": 0},
        {"id": "b1", "name": "Portables", "parentId": "b", "productCount": 5},
        {"id": "c", "name": "Vide", "productCount": 0},
    ]
    settings = {"heroImages": ["https://cdn/hero.jpg"],
                "heroSources": [{"avif": "https://cdn/h.avif 1000w", "webp": "https://cdn/h.webp 1000w", "src": "https://cdn/h.jpg"}]}
    html = prerender.home_page(settings, categories, [product()], True, slug, NOW)
    # Sous-catégories comptées avec leur parent ; plus fournie d'abord ; vides absentes
    assert html.index("Informatique") < html.index("Mode femme")
    assert "Vide" not in html and "5 produits" in html
    assert 'type="image/avif"' in html and 'fetchpriority="high"' in html
    assert html.count("<article") == 1
    assert 'href="/catalog">Voir plus de produits' in html
    assert html.startswith('<div class="App"><div class="min-h-screen')


def test_catalog_marks_the_selected_category():
    categories = [{"id": "a", "name": "Mode", "productCount": 2},
                  {"id": "a1", "name": "Robes", "parentId": "a", "productCount": 2}]
    counts = {"a1": 2}
    html = prerender.catalog_page(categories, counts, categories[1], [product()], 2, 15500, slug, False, NOW)
    assert '<h1 class="font-display text-4xl sm:text-5xl text-purple-950">Robes</h1>' in html
    assert 'href="/catalog/mode">Mode</a>' in html  # catégorie principale au-dessus du titre
    assert "2 produits" in html
    assert 'max="16000"' in html  # prix maximum arrondi au millier
    assert "Tout Mode" in html


def test_product_page_has_the_main_content():
    seller = {"id": "s1", "slug": "atelier", "businessName": "Atelier", "city": "Douala", "whatsapp": "237600"}
    html = prerender.product_page(product(description="Belle <b>robe</b>", brand="Wax"), seller,
                                  {"id": "a1", "name": "Robes", "parentId": "a"}, {"id": "a", "name": "Mode"}, slug)
    assert '<h1 class="mt-1 text-3xl sm:text-4xl font-extrabold">Robe &lt;wax&gt;</h1>' in html
    assert 'src="https://cdn/a-1000.webp"' in html
    assert 'href="/catalog/mode">Mode</a>' in html and 'href="/catalog/robes">Robes</a>' in html
    assert "Belle &lt;b&gt;robe&lt;/b&gt;" in html
    assert 'href="/seller/atelier"' in html and "Douala" in html
    assert "Ajouter au Panier" in html and "Marque" in html
