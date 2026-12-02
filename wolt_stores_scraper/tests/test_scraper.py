"""End-to-end run against mocked endpoints and in-memory SQLite."""

import json
from pathlib import Path

import httpx

from wolt_scraper import db
from wolt_scraper.filters import load_categories, load_chains
from wolt_scraper.http import HttpConfig, PoliteClient
from wolt_scraper.scraper import GridConfig, RunOptions, Scraper

FIXTURES = Path(__file__).parent / "fixtures"


def _grid():
    return GridConfig({
        "sample": {"points": [{"lat": 32.0872, "lon": 34.787, "label": "TLV"}]},
        "regions": {"tel-aviv": "גוש דן"},
    })


def _mock_client():
    retail = json.loads((FIXTURES / "retail_page.json").read_text(encoding="utf-8"))
    static = json.loads((FIXTURES / "venue_static.json").read_text(encoding="utf-8"))

    def handler(request):
        path = request.url.path
        if path == "/v1/pages/retail":
            return httpx.Response(200, json=retail)
        if "/static" in path:
            return httpx.Response(200, json=static)
        return httpx.Response(404)

    client = PoliteClient(HttpConfig(min_delay=0, max_delay=0), sleep=lambda s: None)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def test_full_run_sample(tmp_path):
    engine = db.make_engine("sqlite:///:memory:")
    db.init_db(engine)
    scraper = Scraper(_mock_client(), engine, _grid(), load_categories(), load_chains())
    result = scraper.run(RunOptions(area="sample", enrich=True))

    assert result["status"] == "completed"
    assert result["venues"] >= 10  # fish/meat/alcohol/grocery minus pharmacy+florist
    leads = db.fetch_leads(engine)
    names = {ld["name"] for ld in leads}
    assert "Be Pharm | Gan Haeir" not in names  # excluded product_line
    assert "Flora Bloom Flowers | Ibn Gabirol" not in names

    fish = next(ld for ld in leads if ld["name"] == "Didi Dag | kosher")
    assert fish["category"] == "fish"
    assert fish["phone"] == "+97236049566"  # enriched
    assert fish["business_id"] == "513904920"
    assert fish["region_he"] == "גוש דן"
    assert fish["new_since_last_run"] is True

    # chains get flagged; am:pm is a chain, independent fish shop is not
    ampm = next(ld for ld in leads if ld["name"].startswith("am:pm"))
    assert ampm["is_chain"] is True
    assert fish["is_chain"] is True  # Didi Dag has a brand_slug in the fixture


def test_export_after_run(tmp_path):
    from wolt_scraper import export

    engine = db.make_engine(f"sqlite:///{tmp_path/'wolt.db'}")
    db.init_db(engine)
    scraper = Scraper(_mock_client(), engine, _grid(), load_categories(), load_chains())
    scraper.run(RunOptions(area="sample", enrich=True))
    out = tmp_path / "leads.csv"
    export.write_csv(db.fetch_leads(engine), out, redact_phones=True)
    text = out.read_text(encoding="utf-8-sig")
    assert "Didi Dag" in text
    assert "+97236049566" not in text  # redacted
