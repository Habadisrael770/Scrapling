import csv

from wolt_scraper import export


def _lead(**kw):
    base = dict(
        venue_id="v1", slug="didi-dag", name="Didi Dag | kosher",
        category="fish", category_he="חנות דגים", city_he="תל אביב",
        region_he="גוש דן", address="אבן גבירול 138", phone="+97236049566",
        website="", is_chain=False, lead_score=80, new_since_last_run=True,
        rating_score=9.1, rating_volume=120, merchant_name="דידי דג",
        business_id="513904920",
        opening_hours=[{"day": "Monday", "times": "09:00–18:30"}],
        venue_url="https://wolt.com/he/isr/tel-aviv/venue/didi-dag",
        lat=32.08, lon=34.78, first_seen="2026-01-01T00:00:00+00:00",
        last_seen="2026-01-01T00:00:00+00:00",
    )
    base.update(kw)
    return base


def test_csv_hebrew_roundtrip(tmp_path):
    out = tmp_path / "leads.csv"
    export.write_csv([_lead()], out)
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    with out.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    row = rows[0]
    assert row["שם העסק"] == "Didi Dag | kosher"
    assert row["עיר"] == "תל אביב"
    assert row["קטגוריה"] == "חנות דגים"
    assert row["טלפון"] == "+97236049566"
    assert row["שעות פתיחה"] == "Monday: 09:00–18:30"
    assert row["חדש?"] == "כן"
    assert row["רשת?"] == "לא"


def test_csv_redacts_phones(tmp_path):
    out = tmp_path / "leads.csv"
    export.write_csv([_lead()], out, redact_phones=True)
    with out.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["טלפון"] == ""


def test_summary_markdown_counts():
    leads = [
        _lead(venue_id="a", category_he="חנות דגים", city_he="תל אביב", is_chain=False),
        _lead(venue_id="b", category_he="קצבייה / אטליז", city_he="חיפה", is_chain=True),
        _lead(venue_id="c", category_he="חנות דגים", city_he="תל אביב", is_chain=False),
    ]
    md = export.summary_markdown(leads)
    assert "total venues: **3**" in md
    assert "chains: **1**" in md
    assert "| חנות דגים | 2 |" in md
    assert "| תל אביב | 2 |" in md


def test_xlsx_writes(tmp_path):
    out = tmp_path / "leads.xlsx"
    export.write_xlsx([_lead()], out)
    assert out.exists() and out.stat().st_size > 0
