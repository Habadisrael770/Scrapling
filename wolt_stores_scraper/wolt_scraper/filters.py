"""Category classification and chain detection, driven by the YAML configs."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_CONFIG_DIR = Path(__file__).resolve().parent.parent


@dataclass
class CategoryRule:
    key: str
    label_he: str
    product_lines: set[str]
    tag_patterns: list[re.Pattern]
    name_patterns: list[re.Pattern]

    def matches(self, venue: dict) -> bool:
        pl = venue.get("product_line") or ""
        if self.product_lines and pl not in self.product_lines:
            return False
        name = venue.get("name") or ""
        tags = venue.get("tags") or []
        sec = venue.get("secondary_product_line") or ""
        if any(p.search(name) for p in self.name_patterns):
            return True
        hay = list(tags) + ([sec] if sec else [])
        return any(p.search(t) for t in hay for p in self.tag_patterns)


@dataclass
class CategoryConfig:
    rules: list[CategoryRule]
    exclude_product_lines: set[str] = field(default_factory=set)

    def classify(self, venue: dict) -> tuple[str, str, list[str]]:
        """Return (primary_key, primary_label_he, all_matching_keys).

        Empty primary_key means the venue is not a target food-retail lead.
        """
        if (venue.get("product_line") or "") in self.exclude_product_lines:
            return "", "", []
        matched = [r for r in self.rules if r.matches(venue)]
        if not matched:
            return "", "", []
        primary = matched[0]
        return primary.key, primary.label_he, [r.key for r in matched]


def load_categories(path: str | Path | None = None) -> CategoryConfig:
    path = Path(path) if path else _CONFIG_DIR / "categories.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules = []
    for raw in data.get("categories", []):
        rules.append(
            CategoryRule(
                key=raw["key"],
                label_he=raw.get("label_he", raw["key"]),
                product_lines=set(raw.get("product_lines") or []),
                tag_patterns=[re.compile(p, re.I) for p in raw.get("tag_any") or []],
                name_patterns=[re.compile(p, re.I) for p in raw.get("name_any") or []],
            )
        )
    return CategoryConfig(
        rules=rules,
        exclude_product_lines=set(data.get("exclude_product_lines") or []),
    )


@dataclass
class ChainConfig:
    patterns: list[re.Pattern]
    stem_threshold: int = 3

    def is_chain(
        self, venue: dict, *, brand_slug: str = "", stem_counts: Counter | None = None
    ) -> bool:
        if brand_slug:
            return True
        name = venue.get("name") or ""
        if any(p.search(name) for p in self.patterns):
            return True
        if stem_counts is not None:
            stem = name_stem(name)
            if stem and stem_counts.get(stem, 0) >= self.stem_threshold:
                return True
        return False


def load_chains(path: str | Path | None = None) -> ChainConfig:
    path = Path(path) if path else _CONFIG_DIR / "chains.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ChainConfig(
        patterns=[re.compile(p, re.I) for p in data.get("name_patterns") or []],
        stem_threshold=int(data.get("stem_threshold", 3)),
    )


def name_stem(name: str) -> str:
    """Normalise a venue name to a stem for counting sibling branches.

    Drops the branch part after '|' and strips accents/case so e.g.
    "am:pm | Gordon" and "am:pm | Nordau" share the stem "am:pm".
    """
    base = name.split("|")[0]
    base = unicodedata.normalize("NFKD", base)
    base = "".join(ch for ch in base if not unicodedata.combining(ch))
    base = re.sub(r"[^0-9a-zA-Z֐-׿]+", " ", base)
    return base.strip().lower()


def count_stems(names: list[str]) -> Counter:
    return Counter(s for s in (name_stem(n) for n in names) if s)


def lead_score(venue: dict, *, is_chain: bool, category: str, website: str, phone: str) -> int:
    """Heuristic 0-100 lead score. Higher = better outreach target.

    Independent shops with no website and a listed phone, in the core food
    categories, score highest (they most likely need their own online store).
    """
    score = 0
    if not is_chain:
        score += 50
    if not website:
        score += 20
    if phone:
        score += 10
    if category in ("butcher", "fish", "grocery"):
        score += 10
    volume = venue.get("rating_volume")
    if isinstance(volume, int) and volume < 200:
        score += 10
    return min(score, 100)
