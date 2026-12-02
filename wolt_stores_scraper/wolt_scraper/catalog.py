"""Phase 2: fetch a venue's public catalog (items + GTIN/barcode)."""

from __future__ import annotations

import logging

from . import api, db, parse
from .http import PoliteClient

log = logging.getLogger("wolt_scraper.catalog")


def fetch_venue_catalog(
    client: PoliteClient, engine, slug: str, venue_id: str, *, language: str = "he"
) -> int:
    """Fetch and store every catalog item for a venue. Returns item count."""
    assortment = api.fetch_assortment(client, slug, language=language)
    leaves = parse.leaf_category_slugs(assortment)
    stored = 0
    for cat_slug in leaves:
        payload = api.fetch_assortment_category(client, slug, cat_slug, language=language)
        name = (payload.get("category") or {}).get("name", "")
        items = list(parse.iter_assortment_items(payload, name))
        if items:
            stored += db.upsert_catalog_items(engine, venue_id, items)
    log.info("catalog for %s: %d items across %d categories", slug, stored, len(leaves))
    return stored
