# PLAN — Wolt Israel food-retail store directory (B2B lead list)

## Context
Ori wants a de-duplicated lead list of food retailers on Wolt Israel: groceries/minimarkets (מכולות), butchers (קצביות), fish shops (חנויות דגים), supermarkets and liquor stores. The list is for WhatsApp/phone outreach and Meta custom audiences, pitching "your own online store". The scraper must be polite, public-data-only and repeatable, and it must flag stores that are new since the last run.

## Verified endpoints
Probed live on 2026-10-29 and re-checked on 2026-12-02, with an honest UA and 3–4 s between calls.

| Purpose | Endpoint | Result |
|---|---|---|
| Wolt city list (seed for grid) | `GET https://restaurant-api.wolt.com/v1/cities` | 200. 27 ISR cities with slug and centre coordinates |
| **All stores delivering to a point** | `GET https://consumer-api.wolt.com/v1/pages/retail?lat=..&lon=..` | 200. Section `retail-delivering-venues` had **1,469–1,520 venues** for central TLV. Each venue has `id, slug, name, address, location[lon,lat], rating{score,volume}, tags, product_line, price_range, online` |
| Category list | `GET https://consumer-api.wolt.com/v1/pages/venue-list/category-<slug>?lat&lon` | **429** on the first try. Not needed: the retail page already holds every venue |
| Venue details (phone, hours, merchant) | `GET https://consumer-api.wolt.com/order-xp/web/v1/pages/venue/slug/<slug>/static` (no trailing slash) | 200, ~8.5 KB. `phone`, `website`, `address`, `post_code`, `opening_times_schedule`, `secondary_product_line` (e.g. `supermarket`), `brand_slug`, `merchant{name,business_id,…}`, `share_url` |
| Old venue API | `restaurant-api.wolt.com/v3/venues/slug/<slug>` | **410 Gone**, not used |
| Catalog root (phase 2) | `GET https://consumer-api.wolt.com/consumer-api/consumer-assortment/v1/venues/slug/<slug>/assortment?language=he` | 200. Category tree; `loading_strategy: partial` |
| Catalog items | `…/assortment/categories/slug/<leaf-cat-slug>?language=he` | 200. Items have `id, name, price` (agorot) and **`barcode_gtin`** (null for produce) |
| robots.txt | `wolt.com/robots.txt` | `User-agent: * / Disallow:` (everything allowed) |

There is no login, cookies, API keys or JS execution. Plain HTTPS GET with a truthful User-Agent.

## Approach
1. **Grid** (`grid.yaml`): per Wolt city, a centre plus `radius_km` and `step_km`, expanded to points on a square grid clipped to a circle. A `sample` area holds 3 points (TLV, Haifa, Beer Sheva). One call returns every store that delivers to the point, so a coarse grid is enough; venues are de-duplicated by id.
2. **Discovery**: `pages/retail` per point; every section item that has a `venue` is parsed.
3. **Filter** (`categories.yaml`): product_line gate plus tags plus Hebrew/English name regexes, giving `butcher`, `fish`, `alcohol`, `supermarket` and `grocery`. Each category has a Hebrew label and a priority.
4. **Enrich** (filtered venues only): the `static` endpoint gives phone, hours, website, merchant and ח.פ. Re-enriched after 14 days.
5. **City/region**: town from the address tail (Hebrew town list), region from the Wolt city slug.
6. **Lead scoring**: `is_chain` from a chain list, `brand_slug`, or a name stem shared by 3 or more venues. `lead_score` 0–100.
7. **Storage**: SQLAlchemy Core. SQLite by default, Postgres via `DATABASE_URL`. Venue PK is the Wolt venue id; upserts keep `first_seen`. `new_since_last_run` is derived from `first_run_id`.
8. **Export**: CSV (`utf-8-sig`) or XLSX, plus a `summary` command that prints counts per category × city.
9. **Politeness**: one client, 2–5 s random delay, backoff on 5xx and network errors, stop on 429/403 (honour a short `Retry-After` once). Recently fetched points are skipped, so runs can resume.
10. **CLI**: `python -m wolt_scraper run --area all|sample|<slug> [--export leads.csv] [--catalog]`, `export`, `summary`, `refresh-grid`.

## Where the code lives
Plan: a new private repo `Habadisrael770/wolt-stores-scraper`. The session's GitHub integration was refused repo creation (HTTP 403 "Resource not accessible by integration"), so the code lives in `wolt_stores_scraper/` on `Habadisrael770/Scrapling`, branch `claude/nice-bardeen-sdirdn`, with a Draft PR. **That repo is public**, so the committed sample CSV has the `phone` column blanked (`--redact-phones`). The tool collects phones locally as normal.

## Risks
- **Rate limit** (429 already seen once): slow pacing, stop on 429/403, resumable runs.
- **Endpoint drift** (v3 already returns 410): endpoints sit in one module, fixture tests pin the shapes, and parsing is defensive.
- **Category precision**: Wolt has a combined "meat & fish" category, so tags and names decide between them. The rules in `categories.yaml` are editable.
- **Legal**: public business data only, and robots.txt allows it. Israeli anti-spam law (חוק התקשורת, סעיף 30א) applies to outreach (see README).
- **10bis / Cibus-Pluxee**: skipped. 10bis is restaurant-centric, and the Cibus/Pluxee directories need an employee login, so they are not "equally public".

## Suggestions (applied)
1. Use `pages/retail` (one call per point) instead of per-category calls: about 20× fewer requests, and it avoids the 429-prone endpoint.
2. Seed the grid from Wolt's own `/v1/cities`.
3. Add `business_id` (ח.פ), merchant legal name and `website`. "No website" is a strong signal for selling an online store.
4. Add a `lead_score` column.
5. Commit the sample with phones redacted, because the repo is public.

## Time estimate
About 3–4 h in total.

## Verification
- `pytest -q` (fixtures, filters, upsert/new-since-last-run, CSV Hebrew round-trip, 429 → stop, 5xx backoff).
- `python -m wolt_scraper run --area sample --max-enrich 150 --export samples/leads_sample.csv --redact-phones`.
- `python -m wolt_scraper summary > samples/summary.md`.
