# Wolt Israel Store Directory Scraper — מאגר חנויות וולט ישראל (B2B)

A polite, **public-data-only** scraper that builds a de-duplicated lead list of
food retailers on **Wolt Israel** — groceries/minimarkets (מכולות), butchers
(קצביות), fish shops (חנויות דגים), supermarkets and liquor/alcohol stores —
ready for phone/WhatsApp outreach and Meta custom audiences.

> **מטרה:** איסוף רשימת לידים ממוקדת של קמעונאי מזון עצמאיים בוולט ישראל,
> כולל שם, כתובת, עיר/אזור, טלפון (אם מוצג publicly), קטגוריה בעברית, דירוג,
> שעות פתיחה, ח.פ, וקישור לדף העסק — עם דגל `is_chain` כדי לסנן רשתות גדולות.

---

## עברית

### מה זה עושה
לכל נקודת ציון ברשת (`grid.yaml`) המערכת שולפת את פיד הקמעונאות הציבורי של וולט
(אותו endpoint שאתר וולט עצמו משתמש בו), מסננת לקטגוריות היעד, מעשירה כל עסק
בפרטי הדף הציבורי (טלפון, שעות, אתר, ח.פ), שומרת ל-SQLite ומייצאת CSV/XLSX
בעברית. הרצה חוזרת מזהה עסקים **חדשים מאז ההרצה הקודמת**.

### כללי נימוס (מחייבים)
- IP יחיד, **User-Agent אמין ומזהה**, השהיה אקראית של 2–5 שניות בין בקשות.
- נסיגה אקספוננציאלית על שגיאות שרת; **עצירה מסודרת על 429/403**.
- **ללא** פרוקסי מתחלף, ללא עקיפת הגנות בוט/Cloudflare, ללא דפדפן מזויף, ללא התחברות.
- נתונים ציבוריים בלבד. אין סודות בקוד. `robots.txt` של וולט מתיר זאת.

### שימוש
```bash
pip install -r requirements.txt
python -m wolt_scraper run --area sample --export leads.csv   # 3 נקודות לדוגמה
python -m wolt_scraper run --area all --export leads.xlsx     # כל הארץ (איטי, בכוונה)
python -m wolt_scraper run --area tel-aviv                    # עיר אחת
python -m wolt_scraper export leads.csv --only-independent    # רק עצמאיים
python -m wolt_scraper summary                                # ספירות לפי קטגוריה/עיר
```

### שימו לב — דיוור ישיר (חוק)
הרשימה נועדה לפנייה **עסקית (B2B)**. דיוור פרסומי ב-SMS/וואטסאפ/מייל בישראל כפוף
לסעיף 30א לחוק התקשורת (איסור "ספאם"): נדרשת הסכמה מראש, או הסתמכות על החריג
לפנייה עסקית, ותמיד עם אפשרות הסרה. הטלפונים הם מספרי עסק המוצגים בפומבי בדף וולט.

---

## English

### What it does
For each grid point (`grid.yaml`) it fetches Wolt's **public retail discovery
feed** (the same endpoint Wolt's website uses), filters to the target
categories, enriches each venue from its public page (phone, hours, website,
business id / ח.פ), stores it in SQLite and exports Hebrew-UTF-8 CSV/XLSX.
Re-runs flag venues that are **new since the last run**.

### Verified public endpoints
| Purpose | Endpoint |
|---|---|
| All stores delivering to a point | `GET consumer-api.wolt.com/v1/pages/retail?lat&lon` |
| Venue details (phone, hours, merchant) | `GET consumer-api.wolt.com/order-xp/web/v1/pages/venue/slug/{slug}/static` |
| Public catalog (phase 2, GTIN) | `GET consumer-api.wolt.com/consumer-api/consumer-assortment/v1/venues/slug/{slug}/assortment` |
| City list (grid seed) | `GET restaurant-api.wolt.com/v1/cities` |

No login, cookies, API keys, or JS execution — plain HTTPS GET with an honest
User-Agent. (The older `restaurant-api.../v3/venues/...` endpoint is **410 Gone**
and is not used.)

### Data model
One `venues` row per Wolt venue id (upserted; `first_seen` preserved). Columns
include name, slug, address, city/region (Hebrew), lat/lon, tags, category +
Hebrew label, rating, phone, website, opening hours, merchant name + business id,
`is_chain`, `lead_score`, `venue_url`, `first_seen`/`last_seen`, and
`new_since_last_run` (derived). Storage is SQLite by default, or Postgres via
`DATABASE_URL`.

### Lead scoring & chain flag
`is_chain` is set for large retailers (Shufersal, Rami Levy, Victory, Yochananof,
am:pm, Tiv Taam, …), for Wolt franchise brands, or when the same name stem
appears at ≥3 venues. `lead_score` (0–100) rewards independent shops with no
website and a listed phone in the core food categories — the stores most likely
to need their own online store.

### CLI
```bash
python -m wolt_scraper run --area all|sample|<city-slug> \
    [--max-points N] [--max-enrich N] [--no-enrich] [--catalog] \
    [--export leads.csv] [--only-independent] [--category fish] [--redact-phones]
python -m wolt_scraper export leads.xlsx [--only-independent] [--category butcher]
python -m wolt_scraper summary
python -m wolt_scraper refresh-grid          # rebuild grid from Wolt's city list
```

### Phase 2 — catalog (`--catalog`)
Fetches each venue's public menu/catalog and stores items with price and
`GTIN`/barcode when Wolt exposes it in the item metadata (`barcode_gtin`).

### Tests
```bash
pip install pytest
python -m pytest        # 28 tests, recorded fixtures under tests/fixtures/
```
Fixtures are trimmed real Wolt responses. Tests cover parsing, category/chain
rules, upsert + `new_since_last_run`, Hebrew CSV round-trip, and the polite
HTTP client (429/403 → stop, 5xx → backoff).

### Sample run
`samples/leads_sample.csv` is a real run on 3 grid points (Tel Aviv, Haifa, Beer
Sheva), with the **phone column blanked** because this repository is public (the
tool collects phones locally; run without `--redact-phones` for your own copy).
`samples/summary.md` has the per-category and per-city counts.

### Sample-run results (3 points: Tel Aviv, Haifa, Beer Sheva)

- סה״כ עסקים / total venues: **294**
- עצמאיים / independent: **118**
- רשתות / chains: **176**

## לפי קטגוריה / by category

| קטגוריה | כמות |
|---|---|
| חנות משקאות / אלכוהול | 97 |
| מכולת / מרכול / מינימרקט | 96 |
| קצבייה / אטליז | 42 |
| חנות דגים | 30 |
| סופרמרקט | 29 |

## לפי עיר / by city

| עיר | כמות |
|---|---|
| תל אביב | 96 |
| תל אביב והסביבה | 75 |
| חיפה והקריות | 24 |
| באר שבע | 17 |
| חיפה | 16 |
| רמת גן | 14 |
| גבעתיים | 13 |
| יהוד | 6 |
| הרצליה | 6 |
| רמת השרון | 4 |
| שדרות | 4 |
| קרית מוצקין | 3 |
| ירושלים | 3 |
| קרית ביאליק | 2 |
| בני ברק | 2 |
| טירת כרמל | 2 |
| תל אביב יפו | 2 |
| קרית אתא | 1 |
| קרית ים | 1 |
| קריית ביאליק | 1 |
| קריית מוצקין | 1 |
| קריית ים | 1 |


### Not included (deliberately)
- **10bis** (restaurant-centric) and **Cibus/Pluxee** (venue directory needs an
  employee login) are **skipped** — they are not "equally public" per the brief.
- No proxy rotation, fingerprinting, or auth of any kind.

### Where this lives
Intended as its own private repo (`Habadisrael770/wolt-stores-scraper`); the
session's GitHub integration could not create it, so it ships as this
self-contained `wolt_stores_scraper/` folder with a Draft PR. See `PLAN.md`.

## License
MIT — see `LICENSE`.
