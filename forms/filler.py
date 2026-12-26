from pathlib import Path
from typing import Any, Awaitable, Callable

from browser_engine import BrowserAdapter

from .discovery import discover_forms, rank_and_identify_tab
from .mapper import load_saved_profile, map_prompt_to_fields
from .models import (
    DiscoveredField,
    FieldFillOutcome,
    FieldMappingRow,
    FormDiscoveryResult,
    FormFillReport,
    FormMappingPlan,
    TabCandidate,
)

TabConfirmFn = Callable[[list[TabCandidate]], bool | int | Awaitable[bool | int]]
SensitiveConfirmFn = Callable[[FieldMappingRow], bool | Awaitable[bool]]
SubmitConfirmFn = Callable[[FormFillReport], bool | Awaitable[bool]]


async def _maybe_await(val: Any) -> Any:
    if hasattr(val, "__await__"):
        return await val
    return val


async def _find_locator_across_frames(page: Any, field: DiscoveredField):
    """Finds the element tagged with `data-aether-fid` across main frame and iframes (pierces shadow DOM)."""
    for frame in page.frames:
        loc = frame.locator(field.selector)
        try:
            if await loc.count() > 0:
                return frame, loc.first
        except Exception:
            continue
    return page.main_frame, page.locator(field.selector).first


async def _collect_validation_errors(page: Any) -> list[str]:
    errs: list[str] = []
    js = r"""
    () => {
      const out = [];
      const msgs = document.querySelectorAll('[aria-invalid="true"], [role="alert"], .error, .validation-error, .field-error');
      for (const m of msgs) {
        const st = window.getComputedStyle(m);
        if (st.display === 'none' || st.visibility === 'hidden') continue;
        const t = (m.innerText || m.validationMessage || '').trim();
        if (t) out.push(t);
      }
      for (const inp of document.querySelectorAll('input,select,textarea')) {
        if (inp.willValidate && !inp.validity.valid && inp.validationMessage) {
          out.push(`${inp.name || inp.id || 'field'}: ${inp.validationMessage}`);
        }
      }
      return Array.from(new Set(out));
    }
    """
    for frame in page.frames:
        try:
            f_errs = await frame.evaluate(js)
            for e in f_errs:
                if e not in errs:
                    errs.append(e)
        except Exception:
            continue
    return errs


async def _fill_single_field(
    frame: Any,
    loc: Any,
    field: DiscoveredField,
    value: Any,
) -> FieldFillOutcome:
    """Fills one field by type and performs mandatory read-back verification (F-4)."""
    ft = (field.field_type or "text").lower()
    tag = (field.tag or "input").lower()
    try:
        await loc.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass

    if ft in ("checkbox",):
        want = bool(value) if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes", "checked", "on")
        if want:
            await loc.check()
        else:
            await loc.uncheck()
        rb = await loc.is_checked()
        return FieldFillOutcome(
            field_id=field.field_id,
            label=field.label,
            attempted_value=want,
            read_back_value=rb,
            verified=(rb is want),
        )

    if ft == "radio":
        want_str = str(value).strip().lower()
        radios = frame.locator(f'input[type="radio"][name="{field.name}"]') if field.name else loc
        count = await radios.count()
        clicked = False
        for i in range(count):
            r = radios.nth(i)
            val_attr = ((await r.get_attribute("value")) or "").strip().lower()
            lbl_text = await r.evaluate(
                "(el) => ((el.closest('label')?.innerText || el.nextSibling?.textContent || '')).trim().toLowerCase()"
            )
            if want_str in (val_attr, lbl_text):
                await r.check()
                clicked = True
                break
        if not clicked:
            await loc.check()
        rb = await frame.evaluate(
            "(name) => { const c = document.querySelector(`input[type='radio'][name='${name}']:checked`); return c ? c.value : ''; }",
            field.name,
        )
        ok = bool(rb) and (rb.strip().lower() == want_str or want_str in rb.strip().lower() or clicked)
        return FieldFillOutcome(
            field_id=field.field_id,
            label=field.label,
            attempted_value=str(value),
            read_back_value=rb,
            verified=ok,
        )

    if tag == "select":
        want_str = str(value).strip()
        try:
            await loc.select_option(label=want_str)
        except Exception:
            await loc.select_option(value=want_str)
        rb_val, rb_text = await loc.evaluate(
            "(el) => [el.value, el.options[el.selectedIndex] ? el.options[el.selectedIndex].text.trim() : '']"
        )
        ok = want_str.lower() in (str(rb_val).lower(), str(rb_text).lower())
        return FieldFillOutcome(
            field_id=field.field_id,
            label=field.label,
            attempted_value=want_str,
            read_back_value=rb_text or rb_val,
            verified=ok,
        )

    if ft in ("combobox", "listbox") or tag not in ("input", "textarea", "select"):
        want_str = str(value).strip()
        await loc.click()
        opt = frame.locator(f'[role="option"]:has-text("{want_str}")').first
        if await opt.count() > 0:
            await opt.click()
        else:
            await loc.fill(want_str)
        rb = (await loc.get_attribute("value")) or (await loc.inner_text())
        rb_clean = (rb or "").strip()
        return FieldFillOutcome(
            field_id=field.field_id,
            label=field.label,
            attempted_value=want_str,
            read_back_value=rb_clean,
            verified=(want_str.lower() in rb_clean.lower()),
        )

    if ft == "file":
        fpath = str(Path(str(value)).expanduser())
        await loc.set_input_files(fpath)
        rb = await loc.evaluate("(el) => el.files && el.files.length ? el.files[0].name : ''")
        ok = Path(fpath).name == rb
        return FieldFillOutcome(
            field_id=field.field_id,
            label=field.label,
            attempted_value=fpath,
            read_back_value=rb,
            verified=ok,
        )

    # Standard text / email / tel / date / textarea / masked inputs
    want_str = str(value)
    await loc.click()
    await loc.fill(want_str)
    rb = await loc.input_value()
    # Retry with key-by-key typing if formatted/masked JS widget ignored bulk fill
    if rb != want_str and (ft in ("tel", "date") or not rb):
        await loc.fill("")
        await loc.type(want_str, delay=15)
        rb = await loc.input_value()

    verified = rb == want_str or (ft == "tel" and "".join(ch for ch in rb if ch.isdigit()) == "".join(ch for ch in want_str if ch.isdigit()))
    return FieldFillOutcome(
        field_id=field.field_id,
        label=field.label,
        attempted_value=want_str,
        read_back_value=rb,
        verified=verified,
    )


async def run_smart_form_workflow(
    adapter: BrowserAdapter,
    prompt_text: str,
    confirm_tab_fn: TabConfirmFn,
    confirm_sensitive_fn: SensitiveConfirmFn | None = None,
    confirm_submit_fn: SubmitConfirmFn | None = None,
    use_saved_profile: bool = False,
    profile_path: Path | None = None,
    provider: Any = None,
) -> tuple[FormDiscoveryResult, FormMappingPlan, FormFillReport]:
    """
    Full F-1 -> F-4 smart form workflow:
    1. F-1: List open tabs & require explicit user tab confirmation BEFORE touching any tab.
    2. F-2: Discover fields across main DOM, nested iframes, and shadow DOM (+ vision fallback).
    3. F-3: Map prompt/opt-in profile details -> confidence preview table; report missing values (never invent).
    4. F-4: Fill field-by-field with read-back check; block sensitive fields unless confirmed; NEVER auto-submit.
    """
    if adapter._context is None:
        raise RuntimeError("Browser context is not initialized.")

    raw_tabs = []
    open_pages = [p for p in adapter._context.pages if not p.is_closed()]
    for idx, p in enumerate(open_pages):
        try:
            raw_tabs.append({"index": idx, "title": await p.title(), "url": p.url})
        except Exception:
            raw_tabs.append({"index": idx, "title": "", "url": p.url})

    candidates = rank_and_identify_tab(raw_tabs, goal=prompt_text)
    if not candidates:
        raise RuntimeError("No open browser tabs found.")

    # F-1: Always ask confirmation before touching any tab (even when 1 tab)
    tab_choice = await _maybe_await(confirm_tab_fn(candidates))
    if tab_choice is False or tab_choice is None:
        raise PermissionError("User did not confirm target form tab (F-1 cancelled).")
    chosen_idx = candidates[0].tab_index if isinstance(tab_choice, bool) else int(tab_choice)
    chosen_tab = next((c for c in candidates if c.tab_index == chosen_idx), candidates[0])
    current_idx = open_pages.index(adapter.page) if adapter.page in open_pages else -1
    if chosen_tab.tab_index != current_idx:
        await adapter.switch_tab(index=chosen_tab.tab_index)

    # F-2: Discover fields
    discovery = await discover_forms(adapter, provider=provider)
    field_by_id = {f.field_id: f for f in discovery.fields}

    # F-3: Map data (opt-in profile only)
    profile_data = load_saved_profile(explicitly_requested=use_saved_profile, profile_path=profile_path)
    plan = await map_prompt_to_fields(prompt_text, discovery, profile_data=profile_data, provider=provider)

    # F-4: Fill field-by-field with read-back check + sensitive block
    page = adapter.page
    outcomes: list[FieldFillOutcome] = []
    for row in plan.rows:
        field = field_by_id[row.field_id]
        if row.value is None or row.value == "":
            outcomes.append(
                FieldFillOutcome(
                    field_id=row.field_id,
                    label=row.label,
                    skipped_reason="missing_value",
                )
            )
            continue

        if field.sensitive:
            allowed = False
            if confirm_sensitive_fn is not None:
                allowed = bool(await _maybe_await(confirm_sensitive_fn(row)))
            if not allowed:
                outcomes.append(
                    FieldFillOutcome(
                        field_id=row.field_id,
                        label=row.label,
                        skipped_reason="sensitive_field_requires_explicit_confirmation",
                    )
                )
                continue

        frame, loc = await _find_locator_across_frames(page, field)
        try:
            out = await _fill_single_field(frame, loc, field, row.value)
            outcomes.append(out)
        except Exception as exc:
            outcomes.append(
                FieldFillOutcome(
                    field_id=row.field_id,
                    label=row.label,
                    attempted_value=row.value,
                    verified=False,
                    error=str(exc),
                )
            )

    # Trigger blur / check validation messages after fill
    try:
        await page.evaluate("() => document.activeElement && document.activeElement.blur && document.activeElement.blur()")
    except Exception:
        pass
    validation_errors = await _collect_validation_errors(page)

    filled_count = sum(1 for o in outcomes if not o.skipped_reason and not o.error)
    verified_count = sum(1 for o in outcomes if o.verified)
    report = FormFillReport(
        confirmed_tab=chosen_tab,
        discovered_count=discovery.field_count,
        discovery_message=discovery.message,
        filled_count=filled_count,
        verified_count=verified_count,
        validation_errors=validation_errors,
        awaiting_submit_confirmation=True,
        submitted=False,
        outcomes=outcomes,
        preview_table=plan.as_markdown_table(),
        missing_fields=plan.missing_fields,
    )

    # NEVER auto-submit; require explicit user confirmation
    if confirm_submit_fn is not None:
        allow_submit = bool(await _maybe_await(confirm_submit_fn(report)))
        if allow_submit:
            submit_btn = page.locator('button[type="submit"], input[type="submit"]').first
            if await submit_btn.count() > 0:
                await submit_btn.click()
                report.submitted = True
                report.awaiting_submit_confirmation = False

    return discovery, plan, report
