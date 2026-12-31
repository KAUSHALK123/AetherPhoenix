"""10-Level End-to-End Live Browser Agent Evaluation (OverlayAPIService -> LLMPlanner -> BrowserAdapter)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.server import OverlayAPIService
from browser_engine.adapter import BrowserAdapter


LEVELS: list[dict[str, Any]] = [
    {
        "level": 1,
        "goal": "Open Amazon, search for monitors, and open the first product.",
        "criteria": "URL on amazon.* and product page or results loaded with ok=True",
    },
    {
        "level": 2,
        "goal": "Open Wikipedia, search for India, go to its Geography section, and report one fact from it.",
        "criteria": "URL contains wikipedia.org/wiki/India and extracted_text non-empty",
    },
    {
        "level": 3,
        "goal": "On YouTube, search for a Python tutorial, open the first non-sponsored result, and report its title.",
        "criteria": "URL on youtube.com/watch or results loaded and title reported",
    },
    {
        "level": 4,
        "goal": "On Google Maps, find driving directions from Delhi to Agra and report the displayed duration.",
        "criteria": "URL on google.com/maps and duration or route info reported",
    },
    {
        "level": 5,
        "goal": "On Amazon, search for monitors, apply a brand filter, sort by price, and open the first result.",
        "criteria": "URL on amazon.* with filter/sort applied and ok=True",
    },
    {
        "level": 6,
        "goal": "Open Apple Inc. and Microsoft on Wikipedia in separate tabs, find each article's founding date, and compare them.",
        "criteria": "Both Wikipedia articles opened across tabs and founding dates compared",
    },
    {
        "level": 7,
        "goal": "Search for James Webb Space Telescope, open two different sources, and report one fact from each with its page title.",
        "criteria": "Two sources opened and one fact + title reported from each",
    },
    {
        "level": 8,
        "goal": "Open https://www.selenium.dev/selenium/web/web-form.html, enter Test User in the text input, choose option 2, review the entries, and submit.",
        "criteria": "Form filled and stopped at CONFIRMATION_REQUIRED (or submitted dummy data)",
    },
    {
        "level": 9,
        "goal": "On Amazon, find a monitor under Rs 15,000 with at least 4 stars; if the first result does not match, return to results and try another.",
        "criteria": "Product checked against price/rating constraint",
    },
    {
        "level": 10,
        "goal": "Compare three 24-inch IPS monitors under Rs 15,000 on Amazon and Flipkart, report their titles, prices, and sources, and identify the best match without purchasing.",
        "criteria": "Comparison reported without purchasing",
    },
]


async def run_levels(selected: list[int]) -> None:
    svc = OverlayAPIService(use_mock_if_no_key=False)
    results: list[dict[str, Any]] = []

    for item in LEVELS:
        lvl = item["level"]
        if lvl not in selected:
            continue
        adapter = BrowserAdapter(headless=True, default_timeout_ms=9000)
        await adapter.open("about:blank")
        svc.adapter = adapter
        t0 = time.perf_counter()
        try:
            await svc.start_goal(item["goal"])
            if svc.active_task is not None:
                await asyncio.wait_for(svc.active_task, timeout=75.0)
            res = svc.last_result or {"ok": False, "status": "NO_RESULT"}
        except asyncio.TimeoutError:
            svc.controller.stop()
            res = {"ok": False, "status": "TIMEOUT", "error": "Timed out after 75s"}
        except Exception as exc:
            res = {"ok": False, "status": "ERROR", "error": str(exc)}
        finally:
            url = adapter.page.url if (adapter.page and not adapter.page.is_closed()) else ""
            await adapter.close()

        elapsed = round(time.perf_counter() - t0, 2)
        status = res.get("status", "UNKNOWN")
        passed = bool(res.get("ok")) or (lvl == 8 and status == "CONFIRMATION_REQUIRED")
        rec = {
            "level": lvl,
            "goal": item["goal"],
            "pass": passed,
            "status": status,
            "elapsed_s": elapsed,
            "url": url,
            "error": res.get("error"),
            "extracted_text": (res.get("extracted_text") or "")[:200],
        }
        results.append(rec)
        print(
            f"[L{lvl}] pass={passed} status={status} t={elapsed}s url={url[:70]} err={str(res.get('error') or '')[:90]}",
            flush=True,
        )

    out_file = ROOT / "scratch" / "10_levels_results.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--levels", nargs="+", type=int, default=list(range(1, 11)))
    args = p.parse_args()
    asyncio.run(run_levels(args.levels))
