from wolt_scraper import db


def _row(vid, name="Shop", run_first=None, **kw):
    base = dict(
        venue_id=vid, slug=name.lower(), name=name, address="addr",
        city_slug="tel-aviv", city_he="תל אביב", region_he="גוש דן",
        lat=32.0, lon=34.0, tags=["fish"], product_line="grocery",
        category="fish", category_he="חנות דגים", categories=["fish"],
        is_chain=False, lead_score=70,
        venue_url="https://wolt.com/he/isr/tel-aviv/venue/shop",
    )
    base.update(kw)
    return base


def test_upsert_preserves_first_seen_and_tracks_new():
    engine = db.make_engine("sqlite:///:memory:")
    db.init_db(engine)

    run1 = db.start_run(engine, "sample", 1)
    assert db.upsert_venue(engine, _row("v1", "Alpha"), run1) is True
    assert db.upsert_venue(engine, _row("v2", "Beta"), run1) is True

    leads = db.fetch_leads(engine)
    first_seen = {ld["venue_id"]: ld["first_seen"] for ld in leads}
    # both are new in the latest (only) run
    assert all(ld["new_since_last_run"] for ld in leads)

    run2 = db.start_run(engine, "sample", 1)
    # v1 seen again (not new), v3 appears (new)
    assert db.upsert_venue(engine, _row("v1", "Alpha"), run2) is False
    assert db.upsert_venue(engine, _row("v3", "Gamma"), run2) is True

    leads2 = {ld["venue_id"]: ld for ld in db.fetch_leads(engine)}
    assert leads2["v1"]["first_seen"] == first_seen["v1"]  # preserved
    assert leads2["v1"]["new_since_last_run"] is False
    assert leads2["v3"]["new_since_last_run"] is True
    assert leads2["v2"]["new_since_last_run"] is False


def test_enrichment_does_not_wipe_on_relisting():
    engine = db.make_engine("sqlite:///:memory:")
    db.init_db(engine)
    run = db.start_run(engine, "sample", 1)
    db.upsert_venue(engine, _row("v1", "Alpha", phone="+972500", website="x.co",
                                 last_enriched_at=db.now_iso()), run)
    # a later listing-only pass sends phone=None -> must not overwrite
    db.upsert_venue(engine, _row("v1", "Alpha", phone=None, website=None), run)
    lead = db.fetch_leads(engine)[0]
    assert lead["phone"] == "+972500"
    assert lead["website"] == "x.co"


def test_needs_enrichment_logic():
    engine = db.make_engine("sqlite:///:memory:")
    db.init_db(engine)
    run = db.start_run(engine, "sample", 1)
    db.upsert_venue(engine, _row("v1"), run)
    assert db.venue_needs_enrichment(engine, "v1") is True
    db.upsert_venue(engine, _row("v1", last_enriched_at=db.now_iso()), run)
    assert db.venue_needs_enrichment(engine, "v1") is False


def test_fetch_leads_filters():
    engine = db.make_engine("sqlite:///:memory:")
    db.init_db(engine)
    run = db.start_run(engine, "sample", 1)
    db.upsert_venue(engine, _row("v1", "Indie", is_chain=False, category="fish"), run)
    db.upsert_venue(engine, _row("v2", "BigCo", is_chain=True, category="grocery"), run)
    only_indep = db.fetch_leads(engine, only_independent=True)
    assert {ld["venue_id"] for ld in only_indep} == {"v1"}
    only_fish = db.fetch_leads(engine, category="fish")
    assert {ld["venue_id"] for ld in only_fish} == {"v1"}
