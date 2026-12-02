"""SQLite (default) / Postgres storage via SQLAlchemy Core.

Primary key is the Wolt venue id; discovery and enrichment upsert into one
`venues` table. `first_seen` is preserved across runs, `last_seen` is bumped,
and `first_run_id` lets us derive `new_since_last_run` at export time.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

runs = Table(
    "runs",
    metadata,
    Column("run_id", Integer, primary_key=True, autoincrement=True),
    Column("area", String(128)),
    Column("started_at", String(32)),
    Column("finished_at", String(32)),
    Column("points_total", Integer, default=0),
    Column("points_done", Integer, default=0),
    Column("venues_seen", Integer, default=0),
    Column("new_count", Integer, default=0),
    Column("status", String(32), default="running"),
)

venues = Table(
    "venues",
    metadata,
    Column("venue_id", String(64), primary_key=True),
    Column("slug", String(255)),
    Column("name", Text),
    Column("address", Text),
    Column("city_slug", String(128)),
    Column("city_he", String(128)),
    Column("region_he", String(128)),
    Column("lat", Float),
    Column("lon", Float),
    Column("tags", JSON),
    Column("product_line", String(64)),
    Column("secondary_product_line", String(64)),
    Column("category", String(32)),
    Column("category_he", String(64)),
    Column("categories", JSON),
    Column("rating_score", Float),
    Column("rating_volume", Integer),
    Column("phone", String(32)),
    Column("website", Text),
    Column("opening_hours", JSON),
    Column("merchant_name", Text),
    Column("business_id", String(32)),
    Column("brand_slug", String(128)),
    Column("is_chain", Boolean, default=False),
    Column("lead_score", Integer, default=0),
    Column("venue_url", Text),
    Column("first_seen", String(32)),
    Column("last_seen", String(32)),
    Column("first_run_id", Integer),
    Column("last_run_id", Integer),
    Column("last_enriched_at", String(32)),
)

# Phase 2 catalog items.
catalog_items = Table(
    "catalog_items",
    metadata,
    Column("venue_id", String(64), primary_key=True),
    Column("item_id", String(64), primary_key=True),
    Column("name", Text),
    Column("price_ils", Float),
    Column("gtin", String(32)),
    Column("category", Text),
    Column("fetched_at", String(32)),
)

# Columns that enrichment / classification may overwrite on re-scrape.
_UPDATABLE = (
    "slug", "name", "address", "city_slug", "city_he", "region_he", "lat", "lon",
    "tags", "product_line", "secondary_product_line", "category", "category_he",
    "categories", "rating_score", "rating_volume", "phone", "website",
    "opening_hours", "merchant_name", "business_id", "brand_slug", "is_chain",
    "lead_score", "venue_url", "last_enriched_at",
)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def make_engine(database_url: str | None) -> Engine:
    """Create an engine. Defaults to a local SQLite file."""
    url = database_url or "sqlite:///data/wolt.db"
    if url.startswith("sqlite:///"):
        path = url[len("sqlite:///"):]
        if path and "/" in path:
            from pathlib import Path

            Path(path).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, future=True)


def init_db(engine: Engine) -> None:
    metadata.create_all(engine)


def start_run(engine: Engine, area: str, points_total: int) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            insert(runs).values(
                area=area,
                started_at=now_iso(),
                points_total=points_total,
                status="running",
            )
        )
        return int(result.inserted_primary_key[0])


def finish_run(engine: Engine, run_id: int, *, status: str, points_done: int,
               venues_seen: int, new_count: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(runs).where(runs.c.run_id == run_id).values(
                finished_at=now_iso(),
                status=status,
                points_done=points_done,
                venues_seen=venues_seen,
                new_count=new_count,
            )
        )


def upsert_venue(engine: Engine, row: dict, run_id: int) -> bool:
    """Insert or update one venue. Returns True if it was newly inserted.

    `first_seen` / `first_run_id` are set once; `last_seen` / `last_run_id`
    are always bumped. Only non-None values in `row` overwrite existing columns
    (so a listing-only pass never wipes enrichment, and vice versa).
    """
    ts = now_iso()
    with engine.begin() as conn:
        existing = conn.execute(
            select(venues.c.venue_id).where(venues.c.venue_id == row["venue_id"])
        ).first()
        if existing is None:
            values = {k: _enc(v) for k, v in row.items()}
            values.update(
                first_seen=ts, last_seen=ts, first_run_id=run_id, last_run_id=run_id
            )
            conn.execute(insert(venues).values(**values))
            return True
        changes = {
            k: _enc(v) for k, v in row.items() if k in _UPDATABLE and v is not None
        }
        changes.update(last_seen=ts, last_run_id=run_id)
        conn.execute(
            update(venues).where(venues.c.venue_id == row["venue_id"]).values(**changes)
        )
        return False


def _enc(value):
    # SQLAlchemy JSON handles dict/list; pass everything else through.
    return value


def venue_needs_enrichment(engine: Engine, venue_id: str, max_age_days: int = 14) -> bool:
    with engine.begin() as conn:
        row = conn.execute(
            select(venues.c.last_enriched_at, venues.c.phone).where(
                venues.c.venue_id == venue_id
            )
        ).first()
    if row is None or not row.last_enriched_at:
        return True
    try:
        last = datetime.fromisoformat(row.last_enriched_at)
    except ValueError:
        return True
    age = datetime.now(UTC) - last
    return age.days >= max_age_days


def upsert_catalog_items(engine: Engine, venue_id: str, items: list[dict]) -> int:
    ts = now_iso()
    n = 0
    with engine.begin() as conn:
        for it in items:
            vals = dict(
                venue_id=venue_id,
                item_id=it["item_id"],
                name=it.get("name"),
                price_ils=it.get("price_ils"),
                gtin=it.get("gtin") or "",
                category=it.get("category") or "",
                fetched_at=ts,
            )
            exists = conn.execute(
                select(catalog_items.c.item_id).where(
                    (catalog_items.c.venue_id == venue_id)
                    & (catalog_items.c.item_id == it["item_id"])
                )
            ).first()
            if exists is None:
                conn.execute(insert(catalog_items).values(**vals))
            else:
                conn.execute(
                    update(catalog_items)
                    .where(
                        (catalog_items.c.venue_id == venue_id)
                        & (catalog_items.c.item_id == it["item_id"])
                    )
                    .values(**vals)
                )
            n += 1
    return n


def latest_run_id(engine: Engine) -> int | None:
    with engine.begin() as conn:
        return conn.execute(select(func.max(runs.c.run_id))).scalar()


def fetch_leads(engine: Engine, *, only_independent: bool = False,
                category: str | None = None) -> list[dict]:
    """Return lead rows (dicts) with `new_since_last_run` derived."""
    latest = latest_run_id(engine)
    stmt = select(venues)
    if only_independent:
        stmt = stmt.where(venues.c.is_chain.is_(False))
    if category:
        stmt = stmt.where(venues.c.category == category)
    stmt = stmt.order_by(venues.c.lead_score.desc(), venues.c.rating_volume.desc())
    rows = []
    with engine.begin() as conn:
        for r in conn.execute(stmt).mappings():
            d = dict(r)
            d["new_since_last_run"] = bool(latest and d.get("first_run_id") == latest)
            rows.append(d)
    return rows
