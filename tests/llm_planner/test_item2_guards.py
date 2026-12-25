"""Unit tests for Item 2: deterministic pre-LLM guards."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aetherphoenix.context_manager import ContextManager
from browser_engine.adapter import BrowserAdapter
from llm_planner.planner import LLMPlanner, LLMSupervisedRunner
from llm_planner.providers import MockLLMProvider


@pytest.mark.asyncio
async def test_item2_bare_pronoun_without_context_clarifies_without_llm() -> None:
    prov = MockLLMProvider(responses=[])
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open("data:text/html,<html><body><p>Hello</p></body></html>")
        runner = LLMSupervisedRunner(
            planner=LLMPlanner(provider=prov),
            adapter=adapter,
            context_manager=ContextManager(),
            visible_overlay=False,
        )
        res = await runner.run("click that")
        assert res.status == "CLARIFYING"
        assert len(prov.calls) == 0
    finally:
        await adapter.close()
