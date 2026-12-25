"""Deterministic Constraint-Based Product & Attribute Comparison."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any


_WORD_RATINGS = {"one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0}


def parse_price(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(raw))
    return float(m.group(0).replace(",", "")) if m else None


def parse_rating(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    low = str(raw).lower()
    for w, val in _WORD_RATINGS.items():
        if re.search(rf"\b{w}\b", low):
            return val
    m = re.search(r"(\d(?:\.\d+)?)", low)
    return float(m.group(1)) if m else None


def rank_candidates(
    items: list[dict[str, Any]],
    max_price: float | None = None,
    min_rating: float | None = None,
    export_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Filters and ranks candidates deterministically; missing values stay None ('not found')."""
    matched: list[dict[str, Any]] = []
    for it in items:
        p = parse_price(it.get("price"))
        r = parse_rating(it.get("rating"))
        if max_price is not None and (p is None or p > max_price):
            continue
        if min_rating is not None and (r is None or r < min_rating):
            continue
        matched.append({**it, "parsed_price": p, "parsed_rating": r})

    matched.sort(key=lambda x: (x["parsed_price"] if x["parsed_price"] is not None else 1e12, -(x["parsed_rating"] or 0.0)))

    if export_dir is not None:
        d = Path(export_dir)
        d.mkdir(parents=True, exist_ok=True)
        csv_p = d / "comparison.csv"
        with csv_p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["title", "price", "rating", "url"])
            w.writeheader()
            for row in matched:
                w.writerow({k: row.get(k) or "not found" for k in ("title", "price", "rating", "url")})
    return matched
