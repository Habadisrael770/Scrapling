"""Turn raw Wolt JSON into plain dicts. Defensive against shape drift."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


def iter_retail_venues(page: dict) -> Iterator[dict]:
    """Yield normalised venue dicts from a retail discovery page.

    Walks every section item that carries a ``venue`` object (the
    ``retail-delivering-venues`` section), skipping banners and category tiles.
    """
    for section in page.get("sections", []) or []:
        for item in section.get("items", []) or []:
            venue = item.get("venue")
            if not isinstance(venue, dict) or not venue.get("id"):
                continue
            yield normalise_venue(venue)


def normalise_venue(v: dict) -> dict:
    """Flatten the listing-level venue object into our row shape."""
    loc = v.get("location") or []
    lon, lat = (loc + [None, None])[:2] if isinstance(loc, list) else (None, None)
    rating = v.get("rating") or {}
    return {
        "venue_id": v.get("id"),
        "slug": v.get("slug") or "",
        "name": (v.get("name") or "").strip(),
        "address": (v.get("address") or "").strip(),
        "lat": lat,
        "lon": lon,
        "tags": [t for t in (v.get("tags") or []) if t],
        "product_line": v.get("product_line") or "",
        "price_range": v.get("price_range"),
        "rating_score": rating.get("score"),
        "rating_volume": rating.get("volume"),
        "online": bool(v.get("online")),
        "country": v.get("country") or "",
        "short_description": _short_desc(v),
    }


def _short_desc(v: dict) -> str:
    d = v.get("short_description_v2")
    if isinstance(d, dict) and d.get("value"):
        return str(d["value"]).strip()
    return (v.get("short_description") or "").strip()


# --- venue details (the /static page) -------------------------------------

_HE_DAYS = {
    "Monday": "יום שני", "Tuesday": "יום שלישי", "Wednesday": "יום רביעי",
    "Thursday": "יום חמישי", "Friday": "יום שישי", "Saturday": "יום שבת",
    "Sunday": "יום ראשון",
}


def parse_venue_static(data: dict) -> dict:
    """Extract phone/hours/merchant/website from the venue details page."""
    venue = data.get("venue") or {}
    merchant = venue.get("merchant") or {}
    hours = []
    for row in venue.get("opening_times_schedule") or []:
        day = row.get("day") or ""
        hours.append({"day": day, "times": row.get("formatted_times") or ""})
    return {
        "phone": _clean_phone(venue.get("phone")),
        "website": (venue.get("website") or "").strip(),
        "address": (venue.get("address") or "").strip(),
        "post_code": (venue.get("post_code") or "").strip(),
        "secondary_product_line": venue.get("secondary_product_line") or "",
        "brand_slug": venue.get("brand_slug") or "",
        "brand_name": (venue.get("brand_name") or "").strip(),
        "merchant_name": (merchant.get("name") or "").strip(),
        "business_id": (merchant.get("business_id") or "").strip(),
        "opening_hours": hours,
    }


def _clean_phone(phone: Any) -> str:
    if not phone:
        return ""
    return str(phone).strip()


# --- catalog (phase 2) -----------------------------------------------------


def iter_assortment_items(category_payload: dict, category_name: str = "") -> Iterator[dict]:
    """Yield item dicts (incl. GTIN when present) from one catalog category."""
    for item in category_payload.get("items", []) or []:
        if not item.get("id"):
            continue
        yield {
            "item_id": item["id"],
            "name": (item.get("name") or "").strip(),
            "price_ils": _agorot_to_ils(item.get("price")),
            "gtin": (item.get("barcode_gtin") or "") or "",
            "category": category_name,
        }


def leaf_category_slugs(assortment: dict) -> list[str]:
    """Return slugs of catalog categories that directly hold items.

    The assortment tree nests categories; a leaf is one with no subcategories.
    """
    slugs: list[str] = []

    def walk(cats: list[dict]) -> None:
        for cat in cats or []:
            subs = cat.get("subcategories") or []
            if subs:
                walk(subs)
            elif cat.get("slug"):
                slugs.append(cat["slug"])

    walk(assortment.get("categories") or [])
    return slugs


def _agorot_to_ils(price: Any) -> float | None:
    if price is None:
        return None
    try:
        return round(int(price) / 100.0, 2)
    except (TypeError, ValueError):
        return None
