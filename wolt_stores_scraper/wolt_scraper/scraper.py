"""Run orchestration: discover -> filter -> enrich -> store."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import yaml

from . import api, db, parse
from . import catalog as catalog_mod
from .filters import CategoryConfig, ChainConfig, count_stems, lead_score
from .geo import GridPoint, expand_area, guess_town
from .http import PoliteClient, StopScraping

log = logging.getLogger("wolt_scraper.scraper")

VENUE_URL = "https://wolt.com/he/isr/{city}/venue/{slug}"


@dataclass
class GridConfig:
    raw: dict

    def area_points(self, area: str) -> list[tuple[GridPoint, str, str]]:
        """Return (point, city_slug, city_name) tuples for an area name.

        `area` is "all", "sample", or a specific city slug.
        """
        if area == "sample":
            pts = self.raw.get("sample", {}).get("points", [])
            return [(GridPoint(p["lat"], p["lon"], p.get("label", "")), "", "") for p in pts]

        defaults = self.raw.get("defaults", {})
        areas = self.raw.get("areas", {})
        if area == "all":
            selected = areas.items()
        elif area in areas:
            selected = [(area, areas[area])]
        else:
            raise ValueError(f"unknown area {area!r}; expected 'all', 'sample', or a city slug")

        out: list[tuple[GridPoint, str, str]] = []
        for slug, cfg in selected:
            radius = cfg.get("radius_km", defaults.get("radius_km", 6))
            step = cfg.get("step_km", defaults.get("step_km", 4))
            for pt in expand_area(cfg["lat"], cfg["lon"], radius, step):
                out.append((pt, slug, cfg.get("name", slug)))
        return out

    def region_for(self, city_slug: str) -> str:
        return self.raw.get("regions", {}).get(city_slug, "")

    def city_he_for(self, city_slug: str) -> str:
        """Hebrew area label for a Wolt city slug (fallback for city_he)."""
        return self.raw.get("city_names", {}).get(city_slug, city_slug)


def load_grid(path) -> GridConfig:
    from pathlib import Path

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return GridConfig(data)


@dataclass
class RunOptions:
    area: str = "sample"
    max_points: int | None = None
    enrich: bool = True
    max_enrich: int | None = None
    catalog: bool = False
    language: str = "he"


class Scraper:
    def __init__(
        self,
        client: PoliteClient,
        engine,
        grid: GridConfig,
        categories: CategoryConfig,
        chains: ChainConfig,
    ):
        self.client = client
        self.engine = engine
        self.grid = grid
        self.categories = categories
        self.chains = chains

    def run(self, opts: RunOptions) -> dict:
        points = self.grid.area_points(opts.area)
        if opts.max_points:
            points = points[: opts.max_points]
        run_id = db.start_run(self.engine, opts.area, len(points))
        log.info("run %d: %d grid points for area %r", run_id, len(points), opts.area)

        # Pass 1: discover + classify every venue (listing-level fields only).
        discovered: dict[str, dict] = {}
        points_done = 0
        status = "completed"
        try:
            for pt, city_slug, city_name in points:
                page = api.fetch_retail_page(self.client, pt.lat, pt.lon)
                page_city_slug = (page.get("city") or city_slug or "")
                for venue in parse.iter_retail_venues(page):
                    self._accept(venue, page_city_slug or city_slug, city_name, discovered)
                points_done += 1
                log.info("point %d/%d done (%d venues so far)",
                         points_done, len(points), len(discovered))
        except StopScraping as exc:
            status = "stopped"
            log.warning("stopping early: %s", exc)

        # Chain detection needs the whole batch (sibling-branch counting).
        stem_counts = count_stems([v["name"] for v in discovered.values()])
        new_count = 0
        for venue in discovered.values():
            row = self._build_row(venue, stem_counts, run_id)
            if db.upsert_venue(self.engine, row, run_id):
                new_count += 1

        # Pass 2: enrich the filtered leads (phone/hours/merchant/website).
        enriched = 0
        if opts.enrich and status != "stopped":
            status, enriched = self._enrich(discovered, stem_counts, run_id, opts)

        db.finish_run(
            self.engine, run_id, status=status, points_done=points_done,
            venues_seen=len(discovered), new_count=new_count,
        )
        result = dict(
            run_id=run_id, status=status, points_done=points_done,
            points_total=len(points), venues=len(discovered),
            new=new_count, enriched=enriched,
        )
        log.info("run %d finished: %s", run_id, result)
        return result

    def _accept(self, venue, city_slug, city_name, discovered):
        cat_key, cat_he, cats = self.categories.classify(venue)
        if not cat_key:
            return
        vid = venue["venue_id"]
        if vid in discovered:
            return
        venue["category"] = cat_key
        venue["category_he"] = cat_he
        venue["categories"] = cats
        venue["city_slug"] = city_slug
        venue["city_name"] = city_name
        discovered[vid] = venue

    def _build_row(self, venue, stem_counts, run_id, enrich: dict | None = None) -> dict:
        enrich = enrich or {}
        city_slug = venue.get("city_slug") or ""
        website = enrich.get("website", "")
        phone = enrich.get("phone", "")
        brand_slug = enrich.get("brand_slug", "")
        is_chain = self.chains.is_chain(venue, brand_slug=brand_slug, stem_counts=stem_counts)
        row = {
            "venue_id": venue["venue_id"],
            "slug": venue.get("slug"),
            "name": venue.get("name"),
            "address": enrich.get("address") or venue.get("address"),
            "city_slug": city_slug,
            "city_he": guess_town(
                enrich.get("address") or venue.get("address", ""),
                fallback=venue.get("city_name", "") or self.grid.city_he_for(city_slug),
            ),
            "region_he": self.grid.region_for(city_slug),
            "lat": venue.get("lat"),
            "lon": venue.get("lon"),
            "tags": venue.get("tags"),
            "product_line": venue.get("product_line"),
            "secondary_product_line": enrich.get("secondary_product_line", ""),
            "category": venue.get("category"),
            "category_he": venue.get("category_he"),
            "categories": venue.get("categories"),
            "rating_score": venue.get("rating_score"),
            "rating_volume": venue.get("rating_volume"),
            "phone": phone,
            "website": website,
            "opening_hours": enrich.get("opening_hours"),
            "merchant_name": enrich.get("merchant_name", ""),
            "business_id": enrich.get("business_id", ""),
            "brand_slug": brand_slug,
            "is_chain": is_chain,
            "venue_url": VENUE_URL.format(
                city=city_slug or "isr", slug=venue.get("slug", "")
            ),
            "last_enriched_at": enrich.get("_enriched_at"),
        }
        row["lead_score"] = lead_score(
            venue, is_chain=is_chain, category=venue.get("category", ""),
            website=website, phone=phone,
        )
        return row

    def _enrich(self, discovered, stem_counts, run_id, opts) -> tuple[str, int]:
        status = "completed"
        enriched = 0
        targets = list(discovered.values())
        if opts.max_enrich:
            targets = targets[: opts.max_enrich]
        try:
            for venue in targets:
                slug = venue.get("slug")
                if not slug:
                    continue
                if not db.venue_needs_enrichment(self.engine, venue["venue_id"]):
                    continue
                static = api.fetch_venue_static(self.client, slug)
                details = parse.parse_venue_static(static)
                details["_enriched_at"] = db.now_iso()
                row = self._build_row(venue, stem_counts, run_id, enrich=details)
                db.upsert_venue(self.engine, row, run_id)
                enriched += 1
                if opts.catalog:
                    catalog_mod.fetch_venue_catalog(
                        self.client, self.engine, slug, venue["venue_id"],
                        language=opts.language,
                    )
        except StopScraping as exc:
            status = "stopped"
            log.warning("stopping enrichment early: %s", exc)
        return status, enriched
