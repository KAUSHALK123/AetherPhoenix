from __future__ import annotations

from typing import Any


def score_scroll_candidates(
    candidates: list[dict[str, Any]],
    target_name: str = "",
) -> list[dict[str, Any]]:
    """
    Score scrollable containers so main feed/content wins over sidebars/nav/drawers,
    unless the user explicitly names 'sidebar' / 'left panel' / 'comments' / etc.
    """
    low_name = (target_name or "").lower()
    wants_sidebar = any(w in low_name for w in ("sidebar", "left panel", "guide", "nav"))
    wants_comments = "comment" in low_name

    scored: list[dict[str, Any]] = []
    for c in candidates:
        if c.get("rejected"):
            continue
        sh = float(c.get("scrollHeight", 0))
        ch = float(c.get("clientHeight", 0))
        if sh <= ch:
            continue

        role = str(c.get("role") or "").lower()
        cid = str(c.get("id") or "").lower()
        tag = str(c.get("tag") or "").lower()
        area = float(c.get("viewport_area", 0))
        score = area / 10000.0 + (sh - ch) / 1000.0

        if role in ("main", "feed", "article") or cid in ("primary", "contents") or "ytd-browse" in tag:
            score += 50.0
        if wants_comments and ("comment" in cid or "comment" in tag):
            score += 80.0
        if role in ("navigation", "complementary") or tag in ("aside", "nav", "header", "footer") or cid in ("guide", "guide-inner-content") or "drawer" in tag:
            score += 150.0 if wants_sidebar else -100.0

        scored.append({**c, "score": round(score, 2)})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored
