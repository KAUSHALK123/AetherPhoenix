import sys
from pathlib import Path

import pytest

_DIR = str(Path(__file__).resolve().parent)
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)

from run_metrics_and_15_tasks import run_all


@pytest.mark.asyncio
async def test_performance_budgets_20_runs_and_15_task_benchmark():
    """Verifies I-1..I-5 (n=20 runs each) and J-2 (>=13/15 >=85% pass rate vs Legacy baseline)."""
    res = await run_all(save_json=True)
    m = res["metrics"]
    for mid in ("I-1", "I-2", "I-3", "I-4", "I-5"):
        assert m[mid]["n"] == 20, f"{mid} must measure 20 runs"
        assert m[mid]["pass"] is True, f"{mid} missed budget: {m[mid]}"

    b = res["benchmark_15_tasks"]
    assert b["total_tasks"] == 15
    assert b["llm_pass"] >= 13, f"Expected >= 13/15 (>=85%), got {b['llm_pass']}/15: {b['llm_per_task']}"
    assert b["llm_pass"] > b["legacy_pass"]
