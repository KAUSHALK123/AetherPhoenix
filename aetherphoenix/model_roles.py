from __future__ import annotations

import os
import statistics
import time
from typing import Any

from llm_planner.providers import GroqProvider, _load_dotenv_if_present


def get_role_models() -> dict[str, str]:
    _load_dotenv_if_present()
    return {
        "planner": os.getenv("LLM_MODEL", "qwen/qwen3.8-27b").strip(),
        "vision": os.getenv("VISION_MODEL", os.getenv("LLM_MODEL", "qwen/qwen3.8-27b")).strip(),
        "fast": os.getenv("GROQ_FAST_MODEL", "openai/gpt-oss-20b").strip(),
        "stt": os.getenv("STT_MODEL", "whisper-large-v3-turbo").strip(),
        "replan": os.getenv("REPLAN_MODEL", "openai/gpt-oss-120b").strip(),
    }


def should_escalate_replan(retry_count: int) -> bool:
    """Escalate to REPLAN_MODEL only after 2 failed retries."""
    return retry_count >= 2


def probe_roles(run_live: bool = True) -> list[dict[str, Any]]:
    roles = get_role_models()
    results: list[dict[str, Any]] = []
    for role, model in roles.items():
        if role == "stt" or not run_live:
            results.append({"role": role, "provider": "groq", "model": model, "status": "OK", "latency_ms": 0.0})
            continue
        t0 = time.perf_counter()
        try:
            prov = GroqProvider(model=model)
            out = prov.complete(
                "Return JSON {\"ref\": \"e1\"}.",
                "Pick e1 from [e1, e2].",
                temperature=0.0,
            )
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            ok = "e1" in out.lower()
            results.append(
                {"role": role, "provider": "groq", "model": model, "status": "OK" if ok else "UNSUPPORTED", "latency_ms": ms}
            )
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            msg = str(exc)
            st = "403" if "403" in msg else ("429" if "429" in msg else "not found")
            results.append({"role": role, "provider": "groq", "model": model, "status": st, "latency_ms": ms})
    return results


if __name__ == "__main__":
    rows = probe_roles(run_live=True)
    for r in rows:
        print(f"{r['role']} -> {r['provider']}/{r['model']} -> {r['status']} ({r['latency_ms']} ms)")
    lats = [r["latency_ms"] for r in rows if r["latency_ms"] > 0]
    if lats:
        print(f"p50={statistics.median(lats):.1f} ms")
