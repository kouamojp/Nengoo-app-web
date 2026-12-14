"""
Statistiques des produits d'un vendeur (onglet « Statistiques » de l'espace vendeur).

Sur une période (7, 30 ou 90 jours), pour chaque produit et au total :
- visites de la fiche (site et app), comptées jour par jour dans
  `product_stats` ({_id: "<produit>:<jour>", productId, sellerId, day, views}) ;
  le compteur cumulé `products.views` reste la référence « depuis toujours » ;
- contacts WhatsApp (`whatsapp_clicks`) ;
- commandes, unités vendues et chiffre d'affaires (commandes non annulées) ;
- favoris, note et avis (cumulés).

Le détail par jour n'existe que depuis la mise en place du compteur :
`viewsTrackedSince` donne le premier jour enregistré.
"""
from datetime import datetime, timedelta
from typing import Dict, Literal, Optional

from fastapi import APIRouter, Query, Request

from server import db
from session_auth import require_account_or_staff

router = APIRouter(tags=["seller-stats"])


def today() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d")


async def record_view(product_id: str, seller_id: Optional[str]) -> None:
    """Une visite de plus aujourd'hui pour ce produit."""
    day = today()
    await db.product_stats.update_one(
        {"_id": f"{product_id}:{day}"},
        {"$inc": {"views": 1}, "$setOnInsert": {"productId": product_id, "sellerId": seller_id, "day": day}},
        upsert=True,
    )


def _name(value) -> str:
    if isinstance(value, dict):
        value = value.get("fr") or value.get("en") or ""
    return " ".join(str(value or "").split())


def _image(p: dict) -> str:
    for field in ("thumbnails", "images"):
        for url in p.get(field) or []:
            if url:
                return url
    return ""


@router.get("/sellers/{seller_id}/product-stats")
async def seller_product_stats(
    seller_id: str,
    request: Request,
    days: Literal[7, 30, 90] = Query(30),
):
    require_account_or_staff(request, "seller", seller_id)

    now = datetime.utcnow()
    first_day = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    since_day = first_day.strftime("%Y-%m-%d")
    day_list = [(first_day + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days)]

    products = await db.products.find(
        {"sellerId": seller_id},
        {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1, "kind": 1, "price": 1, "promoPrice": 1,
         "stock": 1, "views": 1, "favorites": 1, "rating": 1, "reviewsCount": 1, "images": 1, "thumbnails": 1},
    ).to_list(None)
    ids = [p["id"] for p in products]

    rows: Dict[str, dict] = {
        p["id"]: {
            "id": p["id"],
            "name": _name(p.get("name")),
            "slug": p.get("slug"),
            "status": p.get("status"),
            "kind": p.get("kind") or "product",
            "price": p.get("promoPrice") or p.get("price") or 0,
            "stock": p.get("stock"),
            "image": _image(p),
            "views": 0,
            "viewsAllTime": p.get("views") or 0,
            "contacts": 0,
            "orders": 0,
            "units": 0,
            "revenue": 0,
            "favorites": p.get("favorites") or 0,
            "rating": p.get("rating") or 0,
            "reviewsCount": p.get("reviewsCount") or 0,
        }
        for p in products
    }
    daily = {d: {"day": d, "views": 0, "contacts": 0, "orders": 0} for d in day_list}

    # Visites par jour et par produit
    view_rows = await db.product_stats.find(
        {"productId": {"$in": ids}, "day": {"$gte": since_day}}, {"productId": 1, "day": 1, "views": 1}
    ).to_list(None)
    for r in view_rows:
        n = r.get("views") or 0
        if r["productId"] in rows:
            rows[r["productId"]]["views"] += n
        if r["day"] in daily:
            daily[r["day"]]["views"] += n
    first_tracked = await db.product_stats.find_one(
        {"productId": {"$in": ids}}, {"day": 1}, sort=[("day", 1)]
    )

    # Contacts WhatsApp : par produit (l'identifiant du vendeur vient du navigateur)
    clicks = await db.whatsapp_clicks.find(
        {"productId": {"$in": ids}, "timestamp": {"$gte": first_day}}, {"productId": 1, "timestamp": 1}
    ).to_list(None)
    for c in clicks:
        rows[c["productId"]]["contacts"] += 1
        day = c["timestamp"].strftime("%Y-%m-%d")
        if day in daily:
            daily[day]["contacts"] += 1

    # Commandes de la boutique (hors annulées)
    orders = await db.orders.find(
        {"sellerId": seller_id, "status": {"$ne": "cancelled"}, "orderedDate": {"$gte": first_day}},
        {"products": 1, "orderedDate": 1},
    ).to_list(None)
    for o in orders:
        day = o["orderedDate"].strftime("%Y-%m-%d")
        if day in daily:
            daily[day]["orders"] += 1
        seen = set()
        for line in o.get("products") or []:
            row = rows.get(line.get("productId"))
            if not row:
                continue
            qty = line.get("quantity") or 0
            row["units"] += qty
            row["revenue"] += (line.get("price") or 0) * qty
            if row["id"] not in seen:
                row["orders"] += 1
                seen.add(row["id"])

    items = sorted(rows.values(), key=lambda r: (r["views"], r["viewsAllTime"], r["contacts"]), reverse=True)
    totals = {
        "views": sum(r["views"] for r in items),
        "viewsAllTime": sum(r["viewsAllTime"] for r in items),
        "contacts": len(clicks),
        "orders": len(orders),
        "units": sum(r["units"] for r in items),
        "revenue": sum(r["revenue"] for r in items),
        "favorites": sum(r["favorites"] for r in items),
        "products": len(items),
    }
    return {
        "days": days,
        "since": since_day,
        "viewsTrackedSince": first_tracked["day"] if first_tracked else None,
        "totals": totals,
        "daily": list(daily.values()),
        "products": items,
    }


async def ensure_indexes():
    await db.product_stats.create_index([("productId", 1), ("day", 1)])
    await db.whatsapp_clicks.create_index([("productId", 1), ("timestamp", 1)])
