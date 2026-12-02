from wolt_scraper import parse


def test_iter_retail_venues_extracts_core_fields(retail_page):
    venues = list(parse.iter_retail_venues(retail_page))
    assert venues, "fixture should contain venues"
    by_name = {v["name"]: v for v in venues}
    fish = by_name["Didi Dag | kosher"]
    assert fish["slug"] == "didi-dag"
    assert fish["product_line"] == "grocery"
    assert "fish" in fish["tags"]
    # location comes as [lon, lat]; we store lat/lon the right way round.
    assert 31.0 < fish["lat"] < 33.5
    assert 34.0 < fish["lon"] < 36.0


def test_iter_retail_venues_skips_non_venue_items(retail_page):
    # The category-list section has tiles without a `venue` object.
    venues = list(parse.iter_retail_venues(retail_page))
    assert all(v["venue_id"] for v in venues)


def test_parse_venue_static(venue_static):
    d = parse.parse_venue_static(venue_static)
    assert d["phone"] == "+97236049566"
    assert d["business_id"] == "513904920"
    assert d["merchant_name"].startswith("דידי דג")
    assert len(d["opening_hours"]) == 7
    assert d["opening_hours"][0]["day"] == "Monday"


def test_leaf_category_slugs(assortment):
    leaves = parse.leaf_category_slugs(assortment)
    assert "menucategory-4" in leaves


def test_iter_assortment_items_gtin_and_price(assortment_category):
    name = assortment_category["category"]["name"]
    items = list(parse.iter_assortment_items(assortment_category, name))
    assert items
    # price is agorot -> shekels
    assert items[0]["price_ils"] == 150.0
    # GTIN carried through when present
    assert any(it["gtin"] for it in items)
