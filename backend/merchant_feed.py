"""Flux produits pour Google Merchant Center (annonces Shopping).

Format RSS 2.0 avec l'espace de noms Google (g:). Merchant Center le relit
chaque jour à l'adresse https://www.nengoo.com/merchant-feed.xml.

Seuls les articles vendus en ligne y figurent : services, biens immobiliers,
véhicules et plats ne s'achètent pas sur le site (WhatsApp, livraison du
restaurant) et Google refuserait leurs annonces Shopping.

Le g:id est l'id du produit, comme l'item_id que le site envoie au tag Google
(frontend/src/lib/analytics.js) : Google relie ainsi les vues, paniers et
achats aux annonces.

Ce module ne lit pas la base : server.py lui passe les documents.
"""
from typing import Iterable, List, Optional
from xml.sax.saxutils import escape

from seo_pages import plain_text, product_price

CONDITIONS = {"new", "used", "refurbished"}
MAX_TITLE = 150
MAX_DESCRIPTION = 5000
MAX_EXTRA_IMAGES = 10


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _amount(value) -> str:
    try:
        return f"{int(round(float(value or 0)))} XAF"
    except (TypeError, ValueError):
        return "0 XAF"


def is_feed_product(product: dict) -> bool:
    """Article classique en ligne, en stock, avec un prix et une image. Un
    article épuisé est masqué aux clients (isAvailable dans
    frontend/src/lib/productRules.js) : il sort du flux."""
    return (product.get("kind") in (None, "", "product")
            and product.get("status") == "approved"
            and (product.get("stock") or 0) > 0
            and (product.get("price") or 0) > 0
            and bool(_images(product)))


def _images(product: dict) -> List[str]:
    """Photos originales ; à défaut, leurs miniatures (previews). Les deux
    listes montrent les mêmes photos : les mélanger les doublerait."""
    for key in ("images", "previews"):
        images = []
        for url in product.get(key) or []:
            if isinstance(url, str) and url.strip().startswith("http") and url.strip() not in images:
                images.append(url.strip())
        if images:
            return images
    return []


def feed_item(product: dict, site_url: str, category_path: Optional[str] = None) -> str:
    name = " ".join((product.get("name") or "").split())
    description = plain_text(product.get("description")) or name
    slug = product.get("slug") or product.get("id")
    price = product.get("price") or 0
    paid = product_price(product)
    images = _images(product)
    condition = product.get("condition") if product.get("condition") in CONDITIONS else "new"

    fields = [
        ("g:id", str(product["id"])),
        ("g:title", _clip(name, MAX_TITLE)),
        ("g:description", _clip(description, MAX_DESCRIPTION)),
        ("g:link", f"{site_url}/product/{slug}"),
        ("g:image_link", images[0]),
        *[("g:additional_image_link", url) for url in images[1:1 + MAX_EXTRA_IMAGES]],
        ("g:availability", "in_stock"),
        ("g:price", _amount(price)),
    ]
    if paid < price:
        fields.append(("g:sale_price", _amount(paid)))
    fields.append(("g:condition", condition))
    if product.get("brand"):
        fields.append(("g:brand", product["brand"].strip()))
    else:
        # Sans marque ni code-barres : Google l'accepte s'il le sait
        fields.append(("g:identifier_exists", "no"))
    if category_path:
        fields.append(("g:product_type", category_path))
    if product.get("sellerName"):
        fields.append(("g:custom_label_0", _clip(product["sellerName"].strip(), 100)))

    body = "".join(f"<{tag}>{escape(str(value))}</{tag}>" for tag, value in fields)
    return f"<item>{body}</item>"


def build_feed(products: Iterable[dict], categories: List[dict], site_url: str) -> str:
    """categories : documents {id, name, parentId}, pour g:product_type
    (« Mode > Robes »)."""
    by_id = {c["id"]: c for c in categories if c.get("id")}

    def path_of(category_id) -> Optional[str]:
        category = by_id.get(category_id)
        if not category:
            return None
        parent = by_id.get(category.get("parentId"))
        names = [c.get("name") for c in ([parent] if parent else []) + [category] if c.get("name")]
        return " > ".join(names) or None

    items = [feed_item(p, site_url, path_of(p.get("category"))) for p in products if is_feed_product(p)]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
            f"<title>Nengoo</title><link>{escape(site_url)}</link>"
            "<description>Produits vendus sur Nengoo</description>"
            + "".join(items) + "</channel></rss>")
