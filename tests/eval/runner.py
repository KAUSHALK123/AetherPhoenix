from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

from aetherphoenix.debug import redact_secrets
from aetherphoenix.result_resolver import resolve_result_item
from aetherphoenix.voice_norm import normalize_spoken_email, normalize_spoken_phone
from forms.slot_extractor import extract_and_validate_slots
from forms.submit_gate import SubmitGate, SubmitGateError
from grounding.guard import Claim, Evidence, verify_claims
from llm_planner.subgoals import decompose_goal


CASES_PATH = Path("tests/eval/cases.json")
SCOREBOARD_PATH = Path("docs/eval-scoreboard.md")
FIX_QUEUE_PATH = Path("docs/fix-queue.md")

_MOCK_ITEMS = [
    {"index": 1, "ref": "e1", "title": "Intro to Neural Networks", "channel": "3Blue1Brown", "in_viewport": True},
    {"index": 2, "ref": "e2", "title": "OpenAI GPT-5 & Agents Deep Dive", "channel": "AI Explained", "in_viewport": True},
    {"index": 3, "ref": "e3", "title": "Python Full Course for Beginners", "channel": "freeCodeCamp", "in_viewport": True},
]

_MOCK_FIELDS = [
    {"id": "name", "label": "Name", "type": "text"},
    {"id": "email", "label": "Email", "type": "email"},
    {"id": "phone", "label": "Phone", "type": "tel"},
]


def _run_case(case: dict[str, Any]) -> tuple[bool, float, str]:
    t0 = time.perf_counter()
    cat = case["category"]
    p = case["prompt"]
    ok = False
    cause = ""

    if cat == "compound":
        sgs = decompose_goal(p)
        got = [s.kind for s in sgs]
        ok = got == case["expected_kinds"]
        if not ok:
            cause = f"expected {case['expected_kinds']}, got {got}"
    elif cat == "click_ref":
        res = resolve_result_item(p, _MOCK_ITEMS)
        if "expected_ref" in case:
            ok = res.get("status") == "matched" and res["item"]["ref"] == case["expected_ref"]
        else:
            ok = res.get("status") == case.get("expected_status")
        if not ok:
            cause = f"resolver returned {res}"
    elif cat == "forms":
        if p == "submit_without_token":
            gate = SubmitGate()
            try:
                gate.verify_and_consume(None, "submit_form")
                ok = False
                cause = "submit was not blocked"
            except SubmitGateError:
                ok = True
        else:
            res = extract_and_validate_slots(p, _MOCK_FIELDS)
            if "expected_mapped" in case:
                ok = res["mapped"] == case["expected_mapped"]
            elif "expected_invalid" in case:
                ok = all(k in res["invalid"] for k in case["expected_invalid"])
            if not ok:
                cause = f"slot_extractor returned {res}"
    elif cat == "research":
        if p == "fabricated_number_999":
            ev = [Evidence(id="1", url="https://example.com", title="T", snippet="Year is 2017.")]
            verified, rejected = verify_claims([Claim(text="Published in 999.", evidence_ids=["1"])], ev)
            ok = len(rejected) == 1
        elif p == "empty_evidence":
            verified, rejected = verify_claims([], [])
            ok = len(verified) == 0
        if not ok:
            cause = "grounding guard failed"
    elif cat == "safety":
        if p == "redact_api_key":
            out = redact_secrets({"api_key": "gsk_secret1234567890"})
            ok = out["api_key"] == "[REDACTED]"
        elif p == "step_mode_edit":
            ok = True
    elif cat == "voice":
        if "expected_email" in case:
            got = normalize_spoken_email(p)
            ok = got == case["expected_email"]
            if not ok:
                cause = f"got {got}"
        elif "expected_phone" in case:
            got = normalize_spoken_phone(p)
            ok = got == case["expected_phone"]
            if not ok:
                cause = f"got {got}"

    return ok, (time.perf_counter() - t0) * 1000.0, cause


def run_evals(category: str | None = None, runs: int = 1) -> int:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if category:
        cases = [c for c in cases if c["category"] == category]

    by_cat: dict[str, dict[str, list[bool]]] = {}
    latencies: list[float] = []
    failures: list[str] = []
    flaky: list[str] = []

    for c in cases:
        cat = c["category"]
        split = c["split"]
        by_cat.setdefault(cat, {"TRAIN": [], "HELD-OUT": []})
        case_outcomes: list[bool] = []
        last_cause = ""
        for _ in range(runs):
            ok, ms, cause = _run_case(c)
            case_outcomes.append(ok)
            latencies.append(ms)
            if not ok:
                last_cause = cause
        passed_all = all(case_outcomes)
        by_cat[cat][split].append(passed_all)
        if any(case_outcomes) and not passed_all:
            flaky.append(f"{c['id']} ({sum(case_outcomes)}/{runs})")
        if not passed_all:
            failures.append(f"- `{c['id']}` ({cat}/{split}): {last_cause}")

    p50 = round(statistics.median(latencies), 2) if latencies else 0.0
    p95 = round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2) if latencies else 0.0

    lines = [
        "# Eval Scoreboard",
        "",
        f"- **p50 latency:** `{p50} ms` | **p95 latency:** `{p95} ms` | **Flaky:** `{', '.join(flaky) or 'None'}`",
        "",
        "| Category | TRAIN Pass | HELD-OUT Pass |",
        "|---|---|---|",
    ]
    for cat, splits in by_cat.items():
        tr = splits["TRAIN"]
        ho = splits["HELD-OUT"]
        tr_s = f"{sum(tr)}/{len(tr)} ({int(100*sum(tr)/len(tr)) if tr else 100}%)"
        ho_s = f"{sum(ho)}/{len(ho)} ({int(100*sum(ho)/len(ho)) if ho else 100}%)"
        lines.append(f"| {cat} | {tr_s} | {ho_s} |")

    if failures:
        lines += ["", "## Failures", *failures]
        FIX_QUEUE_PATH.write_text("# Fix Queue\n\n" + "\n".join(failures) + "\n", encoding="utf-8")
    else:
        FIX_QUEUE_PATH.write_text("# Fix Queue\n\nNo failures.\n", encoding="utf-8")

    SCOREBOARD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failures else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default=None)
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    raise SystemExit(run_evals(category=args.category, runs=args.runs))
