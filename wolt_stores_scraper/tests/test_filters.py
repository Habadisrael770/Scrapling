from wolt_scraper import parse
from wolt_scraper.filters import (
    count_stems,
    lead_score,
    load_categories,
    load_chains,
    name_stem,
)


def _venues(retail_page):
    return {v["name"]: v for v in parse.iter_retail_venues(retail_page)}


def test_categories_classify_real_venues(retail_page):
    cats = load_categories()
    v = _venues(retail_page)

    def cat(name):
        return cats.classify(v[name])[0]

    assert cat("Didi Dag | kosher") == "fish"
    assert cat("Meatman | Butcher Shop - TLV") == "butcher"
    assert cat("123 Alcohol & Wine") == "alcohol"
    assert cat("am:pm | Nordau") in ("supermarket", "grocery")
    # pharmacy and florist are not food-retail leads
    assert cat("Be Pharm | Gan Haeir") == ""
    assert cat("Flora Bloom Flowers | Ibn Gabirol") == ""


def test_fish_wins_over_grocery_for_fish_shop(retail_page):
    cats = load_categories()
    v = _venues(retail_page)
    key, label, keys = cats.classify(v["Basta Dagim"])
    assert key == "fish"
    assert "דגים" in label


def test_name_stem_groups_branches():
    assert name_stem("am:pm | Nordau") == name_stem("am:pm | Gordon")
    assert name_stem("am:pm | Nordau") == "am pm"


def test_chain_detection(retail_page):
    chains = load_chains()
    v = _venues(retail_page)
    # am:pm matches the chain name patterns
    assert chains.is_chain(v["am:pm | Nordau"])
    # Wolt's own brand_slug marks a franchise branch
    assert chains.is_chain(v["Basta Dagim"], brand_slug="basta-dagim")
    # an independent fish shop with no brand and a unique name is not a chain
    assert not chains.is_chain(v["Basta Dagim"])


def test_chain_detection_by_stem_threshold():
    chains = load_chains()
    names = ["Foo Market | A", "Foo Market | B", "Foo Market | C"]
    counts = count_stems(names)
    venue = {"name": "Foo Market | A"}
    assert chains.is_chain(venue, stem_counts=counts)
    # below threshold -> not a chain
    assert not chains.is_chain(venue, stem_counts=count_stems(names[:2]))


def test_lead_score_prefers_independent_no_website():
    indep = lead_score(
        {"rating_volume": 50}, is_chain=False, category="butcher",
        website="", phone="+9721234567",
    )
    chain = lead_score(
        {"rating_volume": 5000}, is_chain=True, category="grocery",
        website="https://x", phone="",
    )
    assert indep > chain
    assert indep <= 100
