"""Liste des produits par lots : pipelines MongoDB (sans base)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import product_listing as pl  # noqa: E402
from geocode import distance_km  # noqa: E402


def test_price_filter_uses_paid_price():
    assert pl.price_filter(None, None) is None
    both = pl.price_filter(500, 3000)["$expr"]["$and"]
    assert both[0] == {"$gte": [pl.PAID_PRICE, 500]}
    assert both[1] == {"$lte": [pl.PAID_PRICE, 3000]}
    assert pl.price_filter(None, 10)["$expr"] == {"$lte": [pl.PAID_PRICE, 10]}


def test_page_pipeline_pages_and_drops_sort_keys():
    pipeline = pl.page_pipeline({"status": "approved"}, "recent", 20, 10)
    assert pipeline[0] == {"$match": {"status": "approved"}}
    assert {"$skip": 20} in pipeline and {"$limit": 10} in pipeline
    assert pipeline[-1] == {"$project": {"_k": 0}}
    # _id départage toujours : pages sans doublon
    sort = next(stage["$sort"] for stage in pipeline if "$sort" in stage)
    assert "_id" in sort


def test_whole_list_without_limit():
    pipeline = pl.page_pipeline({}, None, 0, None)
    assert not any("$skip" in s or "$limit" in s for s in pipeline)


def test_random_order_depends_on_seed():
    assert pl.sort_stages("random", 3) == pl.sort_stages("random", 3)
    assert pl.sort_stages("random", 3) != pl.sort_stages("random", 4)
    assert all(0 <= pl.new_seed() < pl.RANDOM_ORDERS for _ in range(50))


def test_pickup_ranks_nearest_sellers_first():
    sellers = [
        {"id": "douala", "latitude": 4.05, "longitude": 9.70},
        {"id": "yaounde", "latitude": 3.87, "longitude": 11.52},
        {"id": "unknown", "latitude": None, "longitude": None},
    ]
    assert pl.sellers_by_distance(sellers, 3.86, 11.50, distance_km) == ["yaounde", "douala"]
    rank = pl.seller_rank(["yaounde", "douala"])["$switch"]
    assert rank["default"] == 2 and rank["branches"][0]["then"] == 0
    assert pl.seller_rank([]) == {"$literal": 0}


def test_name_sort_ignores_accents():
    assert pl.aggregate_options("name") == {"collation": {"locale": "fr", "strength": 1}}
    assert pl.aggregate_options("recent") == {}
