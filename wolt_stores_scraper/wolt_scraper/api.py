"""Wolt public consumer endpoints, verified live (see PLAN.md).

Keeping every URL in one module makes endpoint drift easy to fix: Wolt has
already retired `restaurant-api.wolt.com/v3/venues/...` (410 Gone), so the
ones used here are the current web-app endpoints.
"""

from __future__ import annotations

from .http import PoliteClient

CONSUMER_API = "https://consumer-api.wolt.com"
RESTAURANT_API = "https://restaurant-api.wolt.com"

# One retail "discovery" page per lat/lon: lists every venue delivering there.
RETAIL_PAGE = CONSUMER_API + "/v1/pages/retail"
# Per-venue details page (phone, opening hours, merchant, website).
VENUE_STATIC = CONSUMER_API + "/order-xp/web/v1/pages/venue/slug/{slug}/static"
# Public catalog (phase 2): category tree, then items per leaf category.
ASSORTMENT = (
    CONSUMER_API + "/consumer-api/consumer-assortment/v1/venues/slug/{slug}/assortment"
)
ASSORTMENT_CATEGORY = ASSORTMENT + "/categories/slug/{category_slug}"
# City list used to seed the grid.
CITIES = RESTAURANT_API + "/v1/cities"


def fetch_retail_page(client: PoliteClient, lat: float, lon: float) -> dict:
    """Return the raw retail discovery page for a coordinate."""
    return client.get_json(RETAIL_PAGE, params={"lat": lat, "lon": lon})


def fetch_venue_static(client: PoliteClient, slug: str) -> dict:
    """Return the raw venue details page for a venue slug."""
    return client.get_json(VENUE_STATIC.format(slug=slug))


def fetch_assortment(client: PoliteClient, slug: str, *, language: str = "he") -> dict:
    """Return the venue's catalog category tree."""
    return client.get_json(ASSORTMENT.format(slug=slug), params={"language": language})


def fetch_assortment_category(
    client: PoliteClient, slug: str, category_slug: str, *, language: str = "he"
) -> dict:
    """Return the items under one leaf catalog category."""
    url = ASSORTMENT_CATEGORY.format(slug=slug, category_slug=category_slug)
    return client.get_json(url, params={"language": language})


def fetch_cities(client: PoliteClient) -> list[dict]:
    """Return Wolt's city list (used by `refresh-grid`)."""
    data = client.get_json(CITIES)
    return data.get("results", data) if isinstance(data, dict) else data
