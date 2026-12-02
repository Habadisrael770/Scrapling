"""Grid expansion and Israeli town lookup."""

from __future__ import annotations

import math
from dataclasses import dataclass

# Degrees per km near Israel (~31.5N). Longitude shrinks by cos(lat).
_KM_PER_DEG_LAT = 110.574


@dataclass(frozen=True)
class GridPoint:
    lat: float
    lon: float
    label: str = ""

    def key(self) -> str:
        """Stable id for a point, used to record which points a run visited."""
        return f"{self.lat:.4f},{self.lon:.4f}"


def expand_area(
    lat: float, lon: float, radius_km: float, step_km: float
) -> list[GridPoint]:
    """Square lattice of points spaced `step_km` apart within `radius_km`.

    A radius of 0 returns a single point at the centre.
    """
    if radius_km <= 0 or step_km <= 0:
        return [GridPoint(round(lat, 6), round(lon, 6))]

    km_per_deg_lon = _KM_PER_DEG_LAT * math.cos(math.radians(lat))
    steps = int(math.floor(radius_km / step_km))
    points: list[GridPoint] = []
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            dnorth = i * step_km
            deast = j * step_km
            if math.hypot(dnorth, deast) > radius_km + 1e-9:
                continue
            plat = lat + dnorth / _KM_PER_DEG_LAT
            plon = lon + deast / km_per_deg_lon
            points.append(GridPoint(round(plat, 6), round(plon, 6)))
    return points


# A small list of Israeli town names (Hebrew) matched against a venue address
# tail to fill the city column. Not exhaustive; the Wolt area name is the
# fallback. Keep the most specific (longest) names first so e.g. "רמת גן"
# wins over "גן".
TOWN_NAMES: list[str] = [
    "תל אביב יפו", "תל אביב", "תל-אביב", "רמת גן", "רמת השרון", "גבעתיים",
    "בני ברק", "פתח תקווה", "פתח תקוה", "הרצליה", "רעננה", "כפר סבא",
    "הוד השרון", "ראש העין", "ראשון לציון", "רחובות", "נס ציונה", "לוד",
    "רמלה", "בת ים", "חולון", "אזור", "קריית אונו", "קרית אונו", "יהוד",
    "אור יהודה", "גבעת שמואל", "ירושלים", "בית שמש", "מבשרת ציון", "מודיעין",
    "חיפה", "קריית ביאליק", "קרית ביאליק", "קריית מוצקין", "קרית מוצקין",
    "קריית ים", "קרית ים", "קריית אתא", "קרית אתא", "נשר", "טירת כרמל",
    "עכו", "נהריה", "כרמיאל", "צפת", "ראש פינה", "טבריה", "נצרת", "נוף הגליל",
    "עפולה", "יקנעם", "מגדל העמק", "בית שאן", "קריית שמונה", "קרית שמונה",
    "מעלות", "תרשיחא", "סכנין", "באר שבע", "דימונה", "אשדוד", "אשקלון",
    "קריית גת", "קרית גת", "שדרות", "נתיבות", "אופקים", "אילת", "נתניה",
    "חדרה", "פרדס חנה", "כרכור", "זכרון יעקב", "קיסריה",
]


def guess_town(address: str, fallback: str = "") -> str:
    """Pick an Israeli town name occurring in `address`, else `fallback`."""
    if not address:
        return fallback
    for town in TOWN_NAMES:
        if town in address:
            return town
    return fallback
