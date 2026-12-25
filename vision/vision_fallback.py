"""Deterministic-trigger Vision Fallback with constrained ref enum and graceful degrade."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from PIL import Image

from llm_planner.providers import build_vision_provider, get_model_roles
from vision.som import PerceptionSnapshot


def should_trigger_vision(
    perception: PerceptionSnapshot | None,
    dom_candidates_count: int = 1,
    failed_post_count: int = 0,
) -> tuple[bool, str]:
    """Deterministic checks (no LLM) deciding when DOM/a11y is insufficient."""
    if perception is None:
        return False, ""
    if failed_post_count >= 2:
        return True, "post_condition_failed_twice"
    if perception.has_canvas:
        return True, "canvas_or_custom_widget"
    if perception.unlabeled_interactive_count > 0 or any(not m.has_label for m in perception.marks):
        return True, "DOM had no label for this icon"
    if dom_candidates_count == 0 or dom_candidates_count >= 2:
        return True, f"ambiguous_or_zero_dom_candidates ({dom_candidates_count})"
    return False, ""


def downscale_screenshot(src_path: str | Path, max_width: int = 1280) -> str:
    """Downscales a PNG screenshot to at most `max_width` px wide to keep vision latency low."""
    p = Path(src_path)
    if not p.exists():
        return str(src_path)
    with Image.open(p) as im:
        if im.width <= max_width:
            return str(p)
        ratio = max_width / float(im.width)
        new_h = max(1, int(im.height * ratio))
        resized = im.resize((max_width, new_h), Image.Resampling.LANCZOS)
        out = p.with_name(f"{p.stem}_1280{p.suffix}")
        resized.save(out, format="PNG")
        return str(out)


async def run_vision_fallback(
    goal: str,
    perception: PerceptionSnapshot,
    trigger_reason: str,
    vision_provider: Any = None,
    controller: Any = None,
) -> dict[str, Any]:
    """
    Runs constrained-schema vision fallback on a Set-of-Marks screenshot.
    Never guesses on low confidence or missing vision model.
    """
    t0 = time.perf_counter()
    prov = vision_provider if vision_provider is not None else build_vision_provider()
    if prov is None:
        msg = "Can't identify this element: no vision model configured"
        if controller is not None:
            await controller.emit({"type": "status", "status": "clarifying", "error": msg})
        return {
            "ref": "none",
            "reason": msg,
            "confidence": 0.0,
            "clarify": True,
            "question": f"{msg}. Which element did you mean?",
            "model": "none",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "trigger_reason": trigger_reason,
        }

    if controller is not None:
        await controller.emit({"type": "scope_decision", "status_line": f"Using vision: {trigger_reason}"})

    img_path = downscale_screenshot(perception.som_screenshot_path, max_width=1280)
    allowed_refs = list(perception.refs.keys()) + ["none"]
    schema = {
        "type": "object",
        "properties": {
            "ref": {"type": "string", "enum": allowed_refs},
            "reason": {"type": "string"},
            "confidence": {"type": "number"},
        },
        "required": ["ref", "reason", "confidence"],
    }
    sys_p = (
        "You are a UI vision resolver. Inspect the numbered Set-of-Marks screenshot and pick the single best "
        "matching ref from the allowed enum, or 'none' if unsure. Respond ONLY with JSON."
    )
    usr_p = f"Goal: {goal}\nAllowed refs: {allowed_refs}\n"

    last_err = ""
    for attempt in range(2):
        prompt = usr_p + (f"\nRetry: {last_err}" if last_err else "")
        try:
            raw = prov.complete(sys_p, prompt, image_path=img_path, response_schema=schema)
        except TypeError:
            raw = prov.complete(sys_p, prompt, image_path=img_path)
        try:
            txt = (raw or "").strip()
            if "```" in txt:
                m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
                if m:
                    txt = m.group(1).strip()
            obj = json.loads(txt)
            ref = str(obj.get("ref") or "none").strip()
            conf = float(obj.get("confidence") or 0.0)
            if ref not in allowed_refs:
                raise ValueError(f"Hallucinated ref '{ref}' not in {allowed_refs}")
            lat = round((time.perf_counter() - t0) * 1000.0, 2)
            model_name = getattr(prov, "model", get_model_roles().get("vision", "vision"))
            print(f"[VISION_CALL] model={model_name} latency_ms={lat} trigger={trigger_reason} ref={ref}")
            if ref == "none" or conf < 0.5:
                return {
                    "ref": "none",
                    "reason": str(obj.get("reason") or "Low confidence"),
                    "confidence": conf,
                    "clarify": True,
                    "question": "I'm not sure which element you meant. Could you clarify?",
                    "model": model_name,
                    "latency_ms": lat,
                    "trigger_reason": trigger_reason,
                }
            return {
                "ref": ref,
                "reason": str(obj.get("reason") or ""),
                "confidence": conf,
                "clarify": False,
                "model": model_name,
                "latency_ms": lat,
                "trigger_reason": trigger_reason,
            }
        except Exception as exc:
            last_err = str(exc)

    return {
        "ref": "none",
        "reason": last_err or "Vision enum validation failed",
        "confidence": 0.0,
        "clarify": True,
        "question": "I could not reliably match that element. Which one did you mean?",
        "model": getattr(prov, "model", "vision"),
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "trigger_reason": trigger_reason,
    }
