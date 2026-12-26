from __future__ import annotations

import json
import subprocess
from pathlib import Path

from aetherphoenix.debug import StepModeController, TraceLogger, save_regression_example


def test_trace_logger_captures_three_prompts_and_redacts_secrets(tmp_path: Path) -> None:
    trace_file = tmp_path / "trace.ndjson"
    logger = TraceLogger(path=trace_file)

    prompts = [
        "open youtube",
        "search machine learning",
        "click the second video",
    ]
    for p in prompts:
        logger.log_step(
            prompt=p,
            intent_route="browse",
            planner_input={"url": "https://www.youtube.com", "api_key": "gsk_supersecretkey1234567890", "elements": 12},
            raw_model_output='{"action":"click","ref":"e2"}',
            parsed_plan={"tasks": [{"action": "click", "target": "e2"}]},
            validator_errors=[],
            chosen_ref="e2",
            reason="second video",
            confidence=0.95,
            action_executed={"action": "click", "target": "e2"},
            post_condition={"ok": True},
            model_name="qwen3.5:2b",
            latency_ms=12.4,
        )

    raw = trace_file.read_text(encoding="utf-8")
    assert "gsk_supersecretkey1234567890" not in raw
    assert "[REDACTED]" in raw
    lines = [json.loads(l) for l in raw.splitlines() if l.strip()]
    assert [l["prompt"] for l in lines] == prompts


def test_step_mode_pause_resume_and_save_regression(tmp_path: Path) -> None:
    ctrl = StepModeController(enabled=True)
    ctrl.request_pause({"action": "click", "target": "e1"})
    assert ctrl.pending_step is not None
    res = ctrl.resolve("edit", edited_step={"action": "click", "target": "e3"})
    assert res["decision"] == "edit"
    assert res["edited_step"]["target"] == "e3"

    reg_path = save_regression_example(
        prompt="click on the OpenAI video",
        snapshot_summary={"url": "https://www.youtube.com/results?search_query=openai", "count": 5},
        correct_ref="e3",
        out_dir=tmp_path / "regressions",
    )
    assert reg_path.exists()
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    assert data["correct_ref"] == "e3"


def test_debug_cli_last_tail_show() -> None:
    proc = subprocess.run(
        ["C:\\Python313\\python.exe", "-m", "aetherphoenix.debug", "last"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
