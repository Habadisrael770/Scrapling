"""CSV / XLSX export and the per-category/city summary."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

# Column order tuned for WhatsApp/phone outreach and Meta custom audiences.
COLUMNS = [
    ("name", "שם העסק"),
    ("category_he", "קטגוריה"),
    ("category", "category"),
    ("city_he", "עיר"),
    ("region_he", "אזור"),
    ("address", "כתובת"),
    ("phone", "טלפון"),
    ("website", "אתר"),
    ("is_chain", "רשת?"),
    ("lead_score", "ציון ליד"),
    ("new_since_last_run", "חדש?"),
    ("rating_score", "דירוג"),
    ("rating_volume", "מס' ביקורות"),
    ("merchant_name", "שם משפטי"),
    ("business_id", "ח.פ"),
    ("opening_hours_str", "שעות פתיחה"),
    ("venue_url", "קישור Wolt"),
    ("lat", "lat"),
    ("lon", "lon"),
    ("venue_id", "Wolt venue id"),
    ("slug", "slug"),
    ("first_seen", "נראה לראשונה"),
    ("last_seen", "נראה לאחרונה"),
]


def _hours_str(value) -> str:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return value
    if not isinstance(value, list):
        return ""
    parts = [f"{r.get('day', '')}: {r.get('times', '')}".strip() for r in value]
    return " | ".join(p for p in parts if p not in (":", ""))


def _row_values(lead: dict, *, redact_phones: bool) -> dict:
    out = dict(lead)
    out["opening_hours_str"] = _hours_str(lead.get("opening_hours"))
    out["is_chain"] = "כן" if lead.get("is_chain") else "לא"
    out["new_since_last_run"] = "כן" if lead.get("new_since_last_run") else "לא"
    if redact_phones:
        out["phone"] = ""
    return out


def write_csv(leads: list[dict], path: str | Path, *, redact_phones: bool = False) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig => Excel on Windows/Hebrew renders UTF-8 correctly.
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([heb for _key, heb in COLUMNS])
        for lead in leads:
            vals = _row_values(lead, redact_phones=redact_phones)
            writer.writerow([_fmt(vals.get(key, "")) for key, _heb in COLUMNS])


def write_xlsx(leads: list[dict], path: str | Path, *, redact_phones: bool = False) -> None:
    from openpyxl import Workbook

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "leads"
    ws.append([heb for _key, heb in COLUMNS])
    for lead in leads:
        vals = _row_values(lead, redact_phones=redact_phones)
        ws.append([_fmt(vals.get(key, "")) for key, _heb in COLUMNS])
    wb.save(path)


def _fmt(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "כן" if value else "לא"
    return value if isinstance(value, (int, float, str)) else str(value)


def summary_markdown(leads: list[dict]) -> str:
    """Counts per category and per city, as a Markdown report."""
    by_cat: Counter = Counter()
    by_city: Counter = Counter()
    cat_city: dict = defaultdict(Counter)
    chains = 0
    for lead in leads:
        cat = lead.get("category_he") or lead.get("category") or "?"
        city = lead.get("city_he") or lead.get("city_slug") or "?"
        by_cat[cat] += 1
        by_city[city] += 1
        cat_city[cat][city] += 1
        if lead.get("is_chain"):
            chains += 1

    lines = [
        "# סיכום ליד-ליסט / Lead list summary",
        "",
        f"- סה״כ עסקים / total venues: **{len(leads)}**",
        f"- עצמאיים / independent: **{len(leads) - chains}**",
        f"- רשתות / chains: **{chains}**",
        "",
        "## לפי קטגוריה / by category",
        "",
        "| קטגוריה | כמות |",
        "|---|---|",
    ]
    for cat, n in by_cat.most_common():
        lines.append(f"| {cat} | {n} |")
    lines += ["", "## לפי עיר / by city", "", "| עיר | כמות |", "|---|---|"]
    for city, n in by_city.most_common():
        lines.append(f"| {city} | {n} |")
    return "\n".join(lines) + "\n"
