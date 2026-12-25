import re
from typing import Any, Dict, List, Optional, Tuple
from playwright.async_api import FrameLocator, Locator, Page

from browser_engine.models import A11ySnapshot, ElementRef

INTERACTIVE_ROLES = {
    "button",
    "link",
    "textbox",
    "searchbox",
    "combobox",
    "listbox",
    "option",
    "checkbox",
    "radio",
    "switch",
    "menuitem",
    "tab",
    "slider",
    "spinbutton",
}

_ARIA_LINE_RE = re.compile(
    r'^\s*-\s+([a-zA-Z0-9_-]+)(?:\s+"([^"]*)")?(?:\s*\[([^\]]*)\])?(?::\s*(.*))?$'
)


def parse_aria_snapshot(
    aria_text: str,
    frame_selector: Optional[str] = None,
    start_index: int = 1,
) -> Tuple[str, Dict[str, ElementRef]]:
    """
    Parses Playwright's YAML-like `aria_snapshot()` text and assigns stable `[e1]`, `[e2]`, ...
    refs to interactive elements, preserving duplicate `(role, name)` disambiguation via `nth`.
    """
    refs: Dict[str, ElementRef] = {}
    role_name_counts: Dict[Tuple[str, str], int] = {}
    annotated_lines: List[str] = []
    idx = start_index

    for raw_line in aria_text.splitlines():
        m = _ARIA_LINE_RE.match(raw_line)
        if not m:
            annotated_lines.append(raw_line)
            continue
        role = m.group(1).lower()
        name = (m.group(2) or "").strip()
        val = (m.group(4) or "").strip() or None

        if role in INTERACTIVE_ROLES:
            key = (role, name)
            nth = role_name_counts.get(key, 0)
            role_name_counts[key] = nth + 1
            ref_id = f"e{idx}"
            idx += 1
            refs[ref_id] = ElementRef(
                ref=ref_id,
                role=role,
                name=name,
                value=val,
                frame_selector=frame_selector,
                nth=nth,
            )
            annotated_lines.append(f"{raw_line} [ref={ref_id}]")
        else:
            annotated_lines.append(raw_line)

    return "\n".join(annotated_lines), refs


async def capture_a11y_snapshot(
    page: Page,
    tab_count: int = 1,
    active_tab_index: int = 0,
    last_dialog: Optional[Dict[str, str]] = None,
) -> A11ySnapshot:
    """Captures the accessibility tree of `page` (and visible iframes) with element refs."""
    url = page.url
    try:
        title = await page.title()
    except Exception:
        title = ""

    try:
        body_yaml = await page.locator("body").aria_snapshot(timeout=5000)
    except Exception:
        body_yaml = ""

    annotated, refs = parse_aria_snapshot(body_yaml, frame_selector=None, start_index=1)
    next_idx = len(refs) + 1

    # Inspect accessible iframes if present
    try:
        frames = await page.locator("iframe").count()
        for fi in range(min(frames, 5)):
            f_sel = f"iframe >> nth={fi}"
            try:
                f_yaml = await page.frame_locator(f_sel).locator("body").aria_snapshot(timeout=2000)
                if f_yaml.strip():
                    f_ann, f_refs = parse_aria_snapshot(
                        f_yaml, frame_selector=f_sel, start_index=next_idx
                    )
                    refs.update(f_refs)
                    next_idx += len(f_refs)
                    annotated += f"\n# iframe ({f_sel})\n{f_ann}"
            except Exception:
                continue
    except Exception:
        pass

    return A11ySnapshot(
        url=url,
        title=title,
        tree_text=annotated,
        refs=refs,
        tab_count=tab_count,
        active_tab_index=active_tab_index,
        last_dialog=last_dialog,
    )


def build_candidate_locators(
    page: Page,
    target: Any,
    snapshot: Optional[A11ySnapshot] = None,
    frame_selector: Optional[str] = None,
) -> List[Tuple[str, Locator]]:
    """
    Returns an ordered list of `(strategy_label, Locator)` candidates for deterministic
    resolution and fallback (`ref -> role/name -> label -> text -> css`).
    """
    root: Any = page
    eff_frame = frame_selector

    if isinstance(target, str) and snapshot and target in snapshot.refs:
        er = snapshot.refs[target]
        eff_frame = eff_frame or er.frame_selector
        if eff_frame:
            root = page.frame_locator(eff_frame)
        candidates: List[Tuple[str, Locator]] = []
        if er.name:
            candidates.append(
                (f"ref:{target}:role({er.role},{er.name})", root.get_by_role(er.role, name=er.name).nth(er.nth))
            )
            candidates.append((f"ref:{target}:label({er.name})", root.get_by_label(er.name).first))
            candidates.append((f"ref:{target}:text({er.name})", root.get_by_text(er.name).first))
        else:
            candidates.append((f"ref:{target}:role({er.role})", root.get_by_role(er.role).nth(er.nth)))
        return candidates

    if eff_frame:
        root = page.frame_locator(eff_frame)

    candidates = []
    if isinstance(target, dict):
        role = target.get("role")
        name = target.get("name")
        label = target.get("label")
        text = target.get("text")
        css = target.get("css")
        if role and name:
            candidates.append((f"role({role},{name})", root.get_by_role(role, name=name).first))
        elif role:
            candidates.append((f"role({role})", root.get_by_role(role).first))
        if label:
            candidates.append((f"label({label})", root.get_by_label(label).first))
            candidates.append((f"placeholder({label})", root.get_by_placeholder(label).first))
        if text:
            candidates.append((f"text({text})", root.get_by_text(text).first))
        if css:
            candidates.append((f"css({css})", root.locator(css).first))
        return candidates

    if isinstance(target, str):
        t = target.strip()
        if t.startswith("text="):
            txt = t[5:].strip().strip("'\"")
            candidates.append((f"text({txt})", root.get_by_text(txt).first))
        elif t.startswith("label="):
            lbl = t[6:].strip().strip("'\"")
            candidates.append((f"label({lbl})", root.get_by_label(lbl).first))
            candidates.append((f"placeholder({lbl})", root.get_by_placeholder(lbl).first))
        else:
            if re.match(r"^[ev]\d+$", t, re.I):
                return [(f"missing_ref({t})", root.locator(f"[data-aether-missing-ref='{t}']"))]
            candidates.append((f"css({t})", root.locator(t).first))
            if not any(ch in t for ch in "#.[]:>=") and "_" not in t and "ytd-" not in t:
                candidates.append((f"text({t})", root.get_by_text(t).first))
        return candidates

    raise ValueError(f"Unsupported target specification: {target!r}")
