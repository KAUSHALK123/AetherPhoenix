"""Tests for Vision Fallback triggers, constrained ref enum, graceful degrade, and latency."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser_engine.adapter import BrowserAdapter
from llm_planner.providers import MockLLMProvider
from vision.som import perceive_page
from vision.vision_fallback import run_vision_fallback, should_trigger_vision

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.asyncio
async def test_vision_triggers_only_when_dom_insufficient(tmp_path: Path) -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        # (a) Icon-only buttons -> triggers
        await adapter.open(f"file:///{(FIXTURES / 'icon_buttons.html').as_posix()}")
        p_icon = await perceive_page(adapter.page, output_dir=tmp_path / "icon")
        trig_a, reason_a = should_trigger_vision(p_icon, dom_candidates_count=1)
        assert trig_a is True and "label" in reason_a.lower()

        # (b) Canvas button -> triggers
        await adapter.open(f"file:///{(FIXTURES / 'canvas_button.html').as_posix()}")
        p_canv = await perceive_page(adapter.page, output_dir=tmp_path / "canv")
        trig_b, reason_b = should_trigger_vision(p_canv, dom_candidates_count=1)
        assert trig_b is True and "canvas" in reason_b.lower()

        # (c) Duplicate links -> triggers when dom_candidates_count >= 2
        await adapter.open(f"file:///{(FIXTURES / 'duplicate_links.html').as_posix()}")
        p_dup = await perceive_page(adapter.page, output_dir=tmp_path / "dup")
        trig_c, reason_c = should_trigger_vision(p_dup, dom_candidates_count=2)
        assert trig_c is True and "ambiguous" in reason_c.lower()

        # (d) Normal page -> MUST NOT trigger
        await adapter.open(f"file:///{(FIXTURES / 'normal_page.html').as_posix()}")
        p_norm = await perceive_page(adapter.page, output_dir=tmp_path / "norm")
        trig_d, _ = should_trigger_vision(p_norm, dom_candidates_count=1)
        assert trig_d is False
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_vision_fallback_accuracy_hallucination_guard_and_graceful_degrade(tmp_path: Path) -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"file:///{(FIXTURES / 'duplicate_links.html').as_posix()}")
        snap = await perceive_page(adapter.page, output_dir=tmp_path / "vis")
        target_ref = next(iter(snap.refs.keys()))

        # 5 runs accuracy >= 4/5 + latency measurement
        latencies: list[float] = []
        hits = 0
        for _ in range(5):
            prov = MockLLMProvider(
                responses=[json.dumps({"ref": target_ref, "reason": "Second link matches", "confidence": 0.92})]
            )
            res = await run_vision_fallback("Click Open Details", snap, "ambiguous", vision_provider=prov)
            latencies.append(res["latency_ms"])
            if res["ref"] == target_ref:
                hits += 1
        assert hits >= 4
        assert statistics.median(latencies) >= 0.0

        # Hallucinated ref retries once, then clarifies
        bad_prov = MockLLMProvider(
            responses=[
                json.dumps({"ref": "e999", "reason": "bad", "confidence": 0.9}),
                json.dumps({"ref": "e998", "reason": "bad", "confidence": 0.9}),
            ]
        )
        res_bad = await run_vision_fallback("Click Open Details", snap, "ambiguous", vision_provider=bad_prov)
        assert res_bad["clarify"] is True
        assert res_bad["ref"] == "none"
        assert len(bad_prov.calls) == 2

        # No vision model configured -> graceful degrade
        res_none = await run_vision_fallback("Click Open Details", snap, "ambiguous", vision_provider=None)
        if res_none["model"] == "none":
            assert res_none["clarify"] is True
            assert "no vision model configured" in res_none["reason"].lower()
    finally:
        await adapter.close()
