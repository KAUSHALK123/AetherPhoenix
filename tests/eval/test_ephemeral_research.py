from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from llm_planner.providers import MockLLMProvider
from research.pipeline import run_research_pipeline


def test_research_is_ephemeral_by_default(tmp_path: Path) -> None:
    out_dir = tmp_path / "research"
    adapter = MagicMock()
    adapter.open = AsyncMock()
    page = MagicMock()
    page.is_closed.return_value = False
    page.goto = AsyncMock()
    page.title = AsyncMock(return_value="Test Page")
    page.evaluate = AsyncMock(return_value=[])
    adapter.page = page

    llm = MockLLMProvider(responses=[])
    res = asyncio.run(
        run_research_pipeline(
            question="what is a transformer",
            adapter=adapter,
            llm_provider=llm,
            workspace_dir=out_dir,
        )
    )
    assert res["ephemeral"] is True
    assert res["report_path"] is None
    assert not out_dir.exists()
