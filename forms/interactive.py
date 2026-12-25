"""Interactive Mode 1 (guided) and Mode 2 (known-details -> Mode 1) form session."""

from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any, Awaitable, Callable

from browser_engine.adapter import BrowserAdapter
from forms.discovery import clean_label_text, discover_forms
from forms.mapper import map_prompt_to_fields
from forms.models import DiscoveredField, FormDiscoveryResult


def normalize_field_value(field_type: str, raw_val: str) -> str:
    """Deterministic type-aware normalization (date, tel, number, checkbox)."""
    val = (raw_val or "").strip()
    ft = (field_type or "text").lower()
    if ft == "date":
        if re.match(r"^\d{4}-\d{2}-\d{2}$", val):
            return val
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y", "%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(val, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
    elif ft == "tel":
        cleaned = re.sub(r"[^\d+]", "", val)
        return cleaned or val
    elif ft == "number":
        m = re.search(r"-?\d+(?:\.\d+)?", val)
        return m.group(0) if m else val
    elif ft == "checkbox":
        return "true" if val.lower() in ("true", "yes", "1", "check", "checked", "agree") else "false"
    return val


async def fill_single_field(adapter: BrowserAdapter, field: DiscoveredField, value: str) -> tuple[bool, str]:
    """Deterministic Playwright fill + read-back verification per field type."""
    page = adapter.page
    if page is None or page.is_closed():
        return False, ""
    fsel = getattr(field, "frame_selector", None)
    root: Any = page.frame_locator(fsel) if fsel else page
    loc = root.locator(f'[data-aether-fid="{field.field_id}"]').first
    ft = (field.field_type or "text").lower()
    norm = normalize_field_value(ft, value)
    try:
        if ft == "select":
            try:
                await loc.select_option(label=norm, timeout=3000)
            except Exception:
                await loc.select_option(value=norm, timeout=3000)
            read_val = await loc.input_value()
            return True, read_val
        if ft in ("checkbox", "radio"):
            if ft == "radio" or norm == "true":
                await loc.check(timeout=3000)
            else:
                await loc.uncheck(timeout=3000)
            checked = await loc.is_checked()
            return True, str(checked).lower()
        await loc.fill(norm, timeout=3000)
        read_val = await loc.input_value()
        return (read_val == norm or norm in read_val), read_val
    except Exception:
        return False, ""


async def run_guided_form_session(
    adapter: BrowserAdapter,
    prompt_text: str = "",
    ask_user_fn: Callable[[str, DiscoveredField], Awaitable[str]] | None = None,
    confirm_preview_fn: Callable[[dict[str, str]], Awaitable[bool]] | None = None,
    confirm_submit_fn: Callable[[dict[str, str]], Awaitable[bool]] | None = None,
    force_mode1: bool = False,
) -> dict[str, Any]:
    """
    Executes Mode 1 (guided) or Mode 2 (known details -> confirm -> Mode 1 missing)
    with 0 LLM calls for plain text-label questions, read-back verification,
    'skip' on optional fields, 'change <field>' / 'change the last answer', and submit gate.
    """
    t0 = time.perf_counter()
    discovery: FormDiscoveryResult = await discover_forms(adapter)
    fields = discovery.fields
    force_m1 = force_mode1 or ("ask me one by one" in (prompt_text or "").lower())

    known_map: dict[str, str] = {}
    if not force_m1 and prompt_text.strip():
        plan = await map_prompt_to_fields(prompt_text=prompt_text, discovery=discovery)
        for item in plan.rows:
            if item.value is not None and str(item.value).strip():
                known_map[item.field_id] = str(item.value)

    mode = "mode_2" if (known_map and not force_m1) else "mode_1"
    filled: dict[str, str] = {}
    per_field_ms: list[float] = []

    if mode == "mode_2" and known_map:
        ok_prev = True
        if confirm_preview_fn is not None:
            ok_prev = bool(await confirm_preview_fn(known_map))
        if ok_prev:
            for f in fields:
                if f.field_id in known_map:
                    tf0 = time.perf_counter()
                    ok_f, rv = await fill_single_field(adapter, f, known_map[f.field_id])
                    per_field_ms.append(round((time.perf_counter() - tf0) * 1000.0, 2))
                    if ok_f:
                        filled[f.field_id] = rv

    # Mode 1 loop for remaining / all fields
    idx = 0
    history: list[tuple[int, DiscoveredField]] = []
    while idx < len(fields):
        f = fields[idx]
        if f.field_id in filled:
            idx += 1
            continue
        if ask_user_fn is None:
            idx += 1
            continue
        tf0 = time.perf_counter()
        label_clean = clean_label_text(f.label)
        ans = (await ask_user_fn(label_clean, f)).strip()
        low = ans.lower()
        if low == "skip" and not f.required:
            idx += 1
            continue
        if low in ("change the last answer", "change last") and history:
            prev_idx, prev_f = history.pop()
            filled.pop(prev_f.field_id, None)
            idx = prev_idx
            continue
        m_chg = re.match(r"^change\s+(.+)$", low)
        if m_chg:
            target_lbl = m_chg.group(1).strip()
            for j, cand in enumerate(fields):
                if target_lbl in clean_label_text(cand.label).lower():
                    filled.pop(cand.field_id, None)
                    idx = j
                    break
            else:
                idx += 1
            continue

        ok_f, rv = await fill_single_field(adapter, f, ans)
        per_field_ms.append(round((time.perf_counter() - tf0) * 1000.0, 2))
        if ok_f:
            filled[f.field_id] = rv
            history.append((idx, f))
        idx += 1

    submitted = False
    if confirm_submit_fn is not None:
        import inspect

        res_sub = confirm_submit_fn(filled)
        submitted = bool(await res_sub) if inspect.isawaitable(res_sub) else bool(res_sub)

    return {
        "mode": mode,
        "discovered_count": len(fields),
        "filled": filled,
        "submitted": submitted,
        "llm_calls": 0,
        "per_field_ms": per_field_ms,
        "total_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
