from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any


_STOP_WORDS = {
    "click",
    "on",
    "the",
    "open",
    "play",
    "select",
    "video",
    "by",
    "one",
    "about",
    "watch",
    "result",
    "item",
    "a",
    "an",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]+", " ", (text or "").lower()).strip()


def _query_tokens(phrase: str) -> list[str]:
    return [t for t in _norm(phrase).split() if t and t not in _STOP_WORDS]


def resolve_result_item(phrase: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Deterministic-first resolver for result items (title/channel/topic/ordinal).
    Returns:
      - {"status": "matched", "item": dict, "reason": str, "confidence": float}
      - {"status": "ambiguous", "candidates": list[dict], "question": str}
      - {"status": "not_found", "message": str}
    """
    if not items:
        return {
            "status": "not_found",
            "message": f"I can't find any items matching '{phrase}' on this page. Would you like me to scroll or search?",
        }

    low = _norm(phrase)
    if low in ("that", "that one", "this", "this one", "it"):
        if len(items) == 1:
            return {"status": "matched", "item": items[0], "reason": "only item", "confidence": 0.9}
        return {
            "status": "ambiguous",
            "candidates": items[:4],
            "question": "Which one did you mean?",
        }

    tokens = _query_tokens(phrase)
    if not tokens:
        return {
            "status": "ambiguous",
            "candidates": items[:4],
            "question": "Which item did you mean?",
        }

    scored: list[tuple[float, dict[str, Any]]] = []
    for it in items:
        title = _norm(str(it.get("title") or ""))
        channel = _norm(str(it.get("channel") or ""))
        hay = f"{title} {channel}".strip()
        if not hay:
            continue

        q_str = " ".join(tokens)
        score = 0.0
        if q_str == title or q_str == channel:
            score = 1.0
        elif q_str in title or q_str in channel:
            score = 0.92
        else:
            hits = sum(1 for t in tokens if t in hay)
            tok_ratio = hits / len(tokens)
            seq_ratio = SequenceMatcher(None, q_str, title).ratio()
            score = max(tok_ratio * 0.85, seq_ratio * 0.75)

        if it.get("in_viewport", True):
            score += 0.03
        if score >= 0.45:
            scored.append((score, it))

    if not scored:
        return {
            "status": "not_found",
            "message": f"I can't find a video matching '{' '.join(tokens)}' on this page. Would you like me to scroll or search?",
        }

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_item = scored[0]

    # Check if there is a close tie (>= 2 candidates within 0.08 of best_score)
    close = [it for sc, it in scored if (best_score - sc) <= 0.08 and sc >= 0.55]
    if len(close) >= 2 and best_score < 0.95:
        return {
            "status": "ambiguous",
            "candidates": close[:4],
            "question": f"I found {len(close)} matching items. Which one should I open?",
        }

    return {
        "status": "matched",
        "item": best_item,
        "reason": f"Matched '{best_item.get('title', '')}'",
        "confidence": round(min(best_score, 1.0), 2),
    }
