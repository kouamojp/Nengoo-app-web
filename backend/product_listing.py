"""Liste des produits par lots, filtrée et triée par MongoDB.

Le catalogue n'est plus chargé en entier en mémoire à chaque appel : la base
filtre, trie et découpe la page (skip/limit), et le serveur ne reçoit que les
produits affichés. C'est ce qui permet le chargement au défilement du site et
de l'application sans faire grimper la mémoire du processus Python.

La recherche plein texte reste en Python (tolérance aux fautes, synonymes :
voir product_search.py) ; ce module ne sert qu'aux listes sans recherche.
"""
import random
from typing import Dict, Iterable, List, Optional

# Prix payé : prix promo s'il est renseigné (> 0), sinon prix (comme
# `p.get("promoPrice") or p.get("price") or 0` côté Python)
PAID_PRICE = {
    "$cond": [
        {"$gt": [{"$ifNull": ["$promoPrice", 0]}, 0]},
        "$promoPrice",
        {"$ifNull": ["$price", 0]},
    ]
}

# Dernière mise à jour, ou date de création
LAST_CHANGE = {"$ifNull": ["$updatedAt", "$createdAt"]}

SORTS = ("recent", "price_asc", "price_desc", "name", "random", "pickup")

# Ordres aléatoires différents qu'une graine peut donner (voir random_key)
RANDOM_ORDERS = 16

# Tri par nom sans tenir compte des accents ni de la casse
NAME_COLLATION = {"locale": "fr", "strength": 1}


def price_filter(min_price: Optional[float], max_price: Optional[float]) -> Optional[dict]:
    """Condition $expr sur le prix payé, ou None sans borne."""
    bounds = []
    if min_price is not None:
        bounds.append({"$gte": [PAID_PRICE, min_price]})
    if max_price is not None:
        bounds.append({"$lte": [PAID_PRICE, max_price]})
    if not bounds:
        return None
    return {"$expr": bounds[0] if len(bounds) == 1 else {"$and": bounds}}


def random_key(seed: int) -> dict:
    """Clé de tri pseudo-aléatoire, stable pour une même graine.

    Les identifiants (prod_xxxxxxxx) se terminent par des caractères
    hexadécimaux aléatoires : on fait tourner la chaîne d'un cran choisi par
    la graine, puis on trie dans un sens ou dans l'autre. Même graine, même
    ordre : les pages suivantes ne répètent ni ne sautent de produits.
    """
    shift = 5 + seed % 8
    product_id = {"$ifNull": ["$id", ""]}
    return {"$concat": [
        {"$substrBytes": [product_id, shift, 64]},
        {"$substrBytes": [product_id, 0, shift]},
    ]}


def new_seed() -> int:
    return random.randrange(RANDOM_ORDERS)


def seller_rank(seller_ids: List[str]) -> dict:
    """Rang de la boutique dans `seller_ids` ; les autres passent à la fin."""
    if not seller_ids:
        return {"$literal": 0}
    return {"$switch": {
        "branches": [{"case": {"$eq": ["$sellerId", sid]}, "then": rank}
                     for rank, sid in enumerate(seller_ids)],
        "default": len(seller_ids),
    }}


def sellers_by_distance(sellers: Iterable[dict], lat: float, lng: float, distance_km) -> List[str]:
    """Identifiants des boutiques localisées, de la plus proche à la plus loin."""
    located = [
        s for s in sellers
        if isinstance(s.get("latitude"), (int, float)) and isinstance(s.get("longitude"), (int, float))
    ]
    located.sort(key=lambda s: distance_km(lat, lng, s["latitude"], s["longitude"]))
    return [s["id"] for s in located]


def sort_stages(sort: Optional[str], seed: int = 0, seller_ids: Optional[List[str]] = None) -> List[dict]:
    """Étapes $addFields/$sort pour le tri demandé. `_id` départage toujours,
    pour que skip/limit donnent des pages sans doublon."""
    if sort == "recent":
        return [{"$addFields": {"_k": LAST_CHANGE}}, {"$sort": {"_k": -1, "_id": -1}}]
    if sort == "price_asc":
        return [{"$addFields": {"_k": PAID_PRICE}}, {"$sort": {"_k": 1, "_id": 1}}]
    if sort == "price_desc":
        return [{"$addFields": {"_k": PAID_PRICE}}, {"$sort": {"_k": -1, "_id": -1}}]
    if sort == "name":
        return [{"$sort": {"name": 1, "_id": 1}}]
    if sort == "random":
        direction = 1 if (seed // 8) % 2 == 0 else -1
        return [{"$addFields": {"_k": random_key(seed)}}, {"$sort": {"_k": direction, "_id": 1}}]
    if sort == "pickup":
        # Boutiques les plus proches d'abord, puis les plus récents
        return [
            {"$addFields": {"_k": seller_rank(seller_ids or []), "_k2": LAST_CHANGE}},
            {"$sort": {"_k": 1, "_k2": -1, "_id": -1}},
        ]
    return [{"$sort": {"_id": 1}}]


def page_pipeline(query: dict, sort: Optional[str], skip: int, limit: Optional[int],
                  seed: int = 0, seller_ids: Optional[List[str]] = None) -> List[dict]:
    """Pipeline complet : filtre, tri, page, sans les champs de tri ajoutés."""
    pipeline: List[dict] = [{"$match": query}]
    pipeline += sort_stages(sort, seed, seller_ids)
    if skip:
        pipeline.append({"$skip": skip})
    if limit is not None:
        pipeline.append({"$limit": limit})
    if sort in ("recent", "price_asc", "price_desc", "random", "pickup"):
        pipeline.append({"$project": {"_k": 0, "_k2": 0} if sort == "pickup" else {"_k": 0}})
    return pipeline


def aggregate_options(sort: Optional[str]) -> Dict[str, dict]:
    return {"collation": NAME_COLLATION} if sort == "name" else {}
