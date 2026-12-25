"""Tests for Capability 4: Grounded Fact & Citation Guard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from grounding.guard import Evidence, synthesize_grounded
from llm_planner.providers import MockLLMProvider


def test_grounding_guard_rejects_fabricated_number_and_wrong_id() -> None:
    ev = [
        Evidence(
            id="1",
            url="https://en.wikipedia.org/wiki/Attention_Is_All_You_Need",
            title="Attention Is All You Need",
            snippet="The Transformer architecture was proposed by Vaswani et al. in 2017.",
        )
    ]
    prov = MockLLMProvider(
        responses=[
            json.dumps(
                {
                    "claims": [
                        {"text": "Vaswani et al. proposed the Transformer in 2017.", "evidence_ids": ["1"]},
                        {"text": "It has 999 billion parameters.", "evidence_ids": ["1"]},
                        {"text": "Invented in 2020.", "evidence_ids": ["99"]},
                    ]
                }
            )
        ]
    )
    res = synthesize_grounded("Who proposed Transformer and when?", ev, prov)
    assert res.verified_count == 1
    assert res.rejected_count == 2
    assert "2017" in res.answer
    assert "999" not in res.answer
    assert "2020" not in res.answer


def test_grounding_guard_empty_evidence_returns_not_found() -> None:
    prov = MockLLMProvider(responses=[])
    res = synthesize_grounded("Population of Atlantis in 2020?", [], prov)
    assert res.answer == "not found in sources"
    assert res.verified_count == 0
    assert len(prov.calls) == 0
