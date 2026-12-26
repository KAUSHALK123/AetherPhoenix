from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TRACE_PATH = Path("workspace/debug/trace.ndjson")
REGRESSIONS_DIR = Path("tests/regressions")
MAX_TRACE_BYTES = 5 * 1024 * 1024  # 5 MB

_SECRET_PATTERNS = [
    re.compile(r"\b(?:gsk_|sk-|AIza)[A-Za-z0-9_\-]{10,}\b"),
    re.compile(r"(?i)(password|passwd|otp|cvv|card_number|ssn|secret|api_key)\s*[:=]\s*['\"]?([^\s,'\"\}]+)"),
]


def redact_secrets(obj: Any) -> Any:
    if isinstance(obj, str):
        s = obj
        for pat in _SECRET_PATTERNS:
            if pat.groups >= 2:
                s = pat.sub(r"\1=[REDACTED]", s)
            else:
                s = pat.sub("[REDACTED]", s)
        return s
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(w in kl for w in ("password", "otp", "cvv", "card", "secret", "api_key", "token")):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_secrets(v)
        return out
    if isinstance(obj, list):
        return [redact_secrets(x) for x in obj]
    return obj


class TraceLogger:
    def __init__(self, path: str | Path = TRACE_PATH, max_bytes: int = MAX_TRACE_BYTES) -> None:
        self.path = Path(path)
        self.max_bytes = max_bytes

    def _rotate_if_needed(self) -> None:
        if self.path.exists() and self.path.stat().st_size >= self.max_bytes:
            rotated = self.path.with_suffix(f".{int(time.time())}.ndjson")
            self.path.rename(rotated)

    def log_step(
        self,
        *,
        prompt: str,
        intent_route: str = "browse",
        planner_input: dict[str, Any] | None = None,
        raw_model_output: str = "",
        parsed_plan: dict[str, Any] | None = None,
        validator_errors: list[str] | None = None,
        chosen_ref: str | None = None,
        reason: str = "",
        confidence: float | None = None,
        action_executed: dict[str, Any] | None = None,
        post_condition: dict[str, Any] | None = None,
        model_name: str = "",
        latency_ms: float = 0.0,
        event: str = "step",
    ) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._rotate_if_needed()
        record = redact_secrets(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": event,
                "prompt": prompt,
                "intent_route": intent_route,
                "planner_input": planner_input or {},
                "raw_model_output": raw_model_output,
                "parsed_plan": parsed_plan or {},
                "validator_errors": validator_errors or [],
                "chosen_ref": chosen_ref,
                "reason": reason,
                "confidence": confidence,
                "action_executed": action_executed or {},
                "post_condition": post_condition or {},
                "model_name": model_name,
                "latency_ms": round(float(latency_ms), 2),
            }
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record


def save_regression_example(
    prompt: str,
    snapshot_summary: dict[str, Any],
    correct_ref: str,
    out_dir: str | Path = REGRESSIONS_DIR,
) -> Path:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(f"{prompt}|{correct_ref}|{time.time()}".encode("utf-8")).hexdigest()[:10]
    p = d / f"override_{h}.json"
    payload = redact_secrets(
        {
            "prompt": prompt,
            "snapshot_summary": snapshot_summary,
            "correct_ref": correct_ref,
            "saved_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


class StepModeController:
    """Pause-before-action controller for --step / overlay Step Mode."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self.run_all_remaining = False
        self.pending_step: dict[str, Any] | None = None
        self.decision: str | None = None  # run | skip | stop | edit | run_all
        self.edited_step: dict[str, Any] | None = None

    def request_pause(self, proposed_step: dict[str, Any]) -> None:
        if not self.enabled or self.run_all_remaining:
            self.decision = "run"
            return
        self.pending_step = proposed_step
        self.decision = None
        self.edited_step = None

    def resolve(self, decision: str, edited_step: dict[str, Any] | None = None) -> dict[str, Any]:
        self.decision = decision
        if decision == "run_all":
            self.run_all_remaining = True
        if decision == "edit" and edited_step is not None:
            self.edited_step = edited_step
        self.pending_step = None
        return {"decision": decision, "edited_step": self.edited_step}


def _read_records(path: Path = TRACE_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aetherphoenix.debug")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("last")
    p_tail = sub.add_parser("tail")
    p_tail.add_argument("n", nargs="?", type=int, default=20)
    p_show = sub.add_parser("show")
    p_show.add_argument("n", type=int)

    args = parser.parse_args(argv)
    recs = _read_records()
    if not recs:
        print("No trace records found.")
        return 0
    if args.cmd == "last":
        print(json.dumps(recs[-1], indent=2, ensure_ascii=False))
    elif args.cmd == "tail":
        for r in recs[-args.n :]:
            print(json.dumps(r, ensure_ascii=False))
    elif args.cmd == "show":
        idx = args.n - 1 if args.n > 0 else args.n
        if 0 <= idx < len(recs):
            print(json.dumps(recs[idx], indent=2, ensure_ascii=False))
        else:
            print(f"Index {args.n} out of range (1..{len(recs)})", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
