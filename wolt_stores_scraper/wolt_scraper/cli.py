"""Command-line interface: run / export / summary / refresh-grid."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import yaml

from . import api, db, export
from .filters import load_categories, load_chains
from .http import HttpConfig, PoliteClient
from .scraper import RunOptions, Scraper, load_grid

_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GRID = _ROOT / "grid.yaml"
DEFAULT_CATEGORIES = _ROOT / "categories.yaml"
DEFAULT_CHAINS = _ROOT / "chains.yaml"


def _engine(args):
    return db.make_engine(args.database_url or os.environ.get("DATABASE_URL"))


def _client(args) -> PoliteClient:
    cfg = HttpConfig()
    if args.min_delay is not None:
        cfg.min_delay = args.min_delay
    if args.max_delay is not None:
        cfg.max_delay = args.max_delay
    return PoliteClient(cfg)


def cmd_run(args) -> int:
    engine = _engine(args)
    db.init_db(engine)
    grid = load_grid(args.grid)
    categories = load_categories(args.categories)
    chains = load_chains(args.chains)
    with _client(args) as client:
        scraper = Scraper(client, engine, grid, categories, chains)
        opts = RunOptions(
            area=args.area,
            max_points=args.max_points,
            enrich=not args.no_enrich,
            max_enrich=args.max_enrich,
            catalog=args.catalog,
        )
        result = scraper.run(opts)
    print(f"Run {result['run_id']} {result['status']}: "
          f"{result['points_done']}/{result['points_total']} points, "
          f"{result['venues']} target venues, {result['new']} new, "
          f"{result['enriched']} enriched.")
    if args.export:
        _do_export(engine, args.export, args)
    return 0 if result["status"] != "stopped" else 2


def _do_export(engine, path, args) -> None:
    leads = db.fetch_leads(
        engine, only_independent=args.only_independent, category=args.category
    )
    p = str(path)
    if p.lower().endswith(".xlsx"):
        export.write_xlsx(leads, p, redact_phones=args.redact_phones)
    else:
        export.write_csv(leads, p, redact_phones=args.redact_phones)
    print(f"Exported {len(leads)} leads to {p}"
          + (" (phones redacted)" if args.redact_phones else ""))


def cmd_export(args) -> int:
    engine = _engine(args)
    db.init_db(engine)
    _do_export(engine, args.output, args)
    return 0


def cmd_summary(args) -> int:
    engine = _engine(args)
    db.init_db(engine)
    leads = db.fetch_leads(engine)
    sys.stdout.write(export.summary_markdown(leads))
    return 0


def cmd_refresh_grid(args) -> int:
    """Regenerate the `areas` block of grid.yaml from Wolt's live city list."""
    grid_path = Path(args.grid)
    data = yaml.safe_load(grid_path.read_text(encoding="utf-8"))
    existing = data.get("areas", {})
    with _client(args) as client:
        cities = api.fetch_cities(client)
    areas = {}
    for c in cities:
        if c.get("country_code_alpha3") != "ISR":
            continue
        slug = c.get("slug")
        coord = (c.get("location") or {}).get("coordinates")
        if not slug or not coord:
            continue
        prev = existing.get(slug, {})
        areas[slug] = {
            "name": c.get("name", slug),
            "lat": round(coord[1], 4),
            "lon": round(coord[0], 4),
            "radius_km": prev.get("radius_km", data.get("defaults", {}).get("radius_km", 6)),
            "step_km": prev.get("step_km", data.get("defaults", {}).get("step_km", 4)),
        }
    data["areas"] = areas
    grid_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    print(f"Refreshed {len(areas)} ISR areas in {grid_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m wolt_scraper",
        description="Polite Wolt Israel food-retail store directory scraper (B2B leads).",
    )
    p.add_argument("--database-url", help="SQLAlchemy URL (default sqlite:///data/wolt.db)")
    p.add_argument("--grid", default=str(DEFAULT_GRID))
    p.add_argument("--categories", default=str(DEFAULT_CATEGORIES))
    p.add_argument("--chains", default=str(DEFAULT_CHAINS))
    p.add_argument("--min-delay", type=float, default=None, help="min seconds between requests")
    p.add_argument("--max-delay", type=float, default=None, help="max seconds between requests")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="scrape an area and store venues")
    run.add_argument("--area", default="sample", help="'all', 'sample', or a city slug")
    run.add_argument("--max-points", type=int, default=None)
    run.add_argument("--no-enrich", action="store_true", help="skip phone/hours enrichment")
    run.add_argument("--max-enrich", type=int, default=None, help="cap enriched venues")
    run.add_argument("--catalog", action="store_true", help="also fetch public catalog (GTINs)")
    run.add_argument("--export", help="write CSV/XLSX after the run")
    _add_export_flags(run)
    run.set_defaults(func=cmd_run)

    exp = sub.add_parser("export", help="export stored leads to CSV/XLSX")
    exp.add_argument("output", help="leads.csv or leads.xlsx")
    _add_export_flags(exp)
    exp.set_defaults(func=cmd_export)

    summ = sub.add_parser("summary", help="print per-category/city counts (Markdown)")
    summ.set_defaults(func=cmd_summary)

    rg = sub.add_parser("refresh-grid", help="rebuild grid areas from Wolt's city list")
    rg.set_defaults(func=cmd_refresh_grid)
    return p


def _add_export_flags(parser) -> None:
    parser.add_argument("--only-independent", action="store_true",
                        help="exclude chains from the export")
    parser.add_argument("--category", help="limit export to one category key")
    parser.add_argument("--redact-phones", action="store_true",
                        help="blank the phone column (for committing samples publicly)")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Export flags only exist on some subcommands; default them.
    for flag in ("only_independent", "category", "redact_phones", "export"):
        if not hasattr(args, flag):
            setattr(args, flag, None if flag in ("category", "export") else False)
    return args.func(args)
