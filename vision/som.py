import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from playwright.async_api import Page
from pydantic import BaseModel, Field

from browser_engine.models import ElementRef
from browser_engine.snapshot import build_candidate_locators, capture_a11y_snapshot


class BoundingBox(BaseModel):
    x: float
    y: float
    width: float
    height: float


class SoMMark(BaseModel):
    """Single numbered Set-of-Marks visual box mapped back to an A11y/DOM ref."""

    mark_id: int
    ref: str
    role: str
    name: str = ""
    bbox: BoundingBox
    frame_selector: str | None = None
    has_label: bool = True
    css_fallback: str | None = None


class PerceptionSnapshot(BaseModel):
    """Combined A11y/DOM tree + Set-of-Marks screenshot perception state."""

    url: str
    title: str = ""
    a11y_tree: str = ""
    refs: dict[str, ElementRef] = Field(default_factory=dict)
    marks: list[SoMMark] = Field(default_factory=list)
    raw_screenshot_path: str | None = None
    som_screenshot_path: str | None = None
    has_canvas: bool = False
    unlabeled_interactive_count: int = 0
    needs_vision_fallback: bool = False
    vision_analysis: str | None = None


_MARK_COLORS = [
    "#ef4444",  # red
    "#2563eb",  # blue
    "#16a34a",  # green
    "#d97706",  # amber
    "#9333ea",  # purple
    "#0891b2",  # cyan
]


def annotate_screenshot_with_marks(
    raw_png_path: str,
    marks: list[SoMMark],
    output_png_path: str,
) -> str:
    """
    Draws Set-of-Marks numbered bounding boxes and corner labels on `raw_png_path`
    using Pillow and writes the annotated image to `output_png_path`.
    """
    img = Image.open(raw_png_path).convert("RGBA")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    for m in marks:
        color = _MARK_COLORS[(m.mark_id - 1) % len(_MARK_COLORS)]
        x0 = max(0, int(m.bbox.x))
        y0 = max(0, int(m.bbox.y))
        x1 = min(img.width - 1, int(m.bbox.x + m.bbox.width))
        y1 = min(img.height - 1, int(m.bbox.y + m.bbox.height))
        if x0 >= img.width - 1 or y0 >= img.height - 1 or x1 <= x0 + 2 or y1 <= y0 + 2:
            continue

        draw.rectangle([x0, y0, x1, y1], outline=color, width=2)
        tag = f"[{m.mark_id}]"
        tw = len(tag) * 7 + 6
        th = 14
        bx0 = min(x0, max(0, img.width - tw - 1))
        by0 = max(0, y0 - th)
        by1 = min(img.height - 1, by0 + th)
        draw.rectangle([bx0, by0, min(img.width - 1, bx0 + tw), by1], fill=color)
        draw.text((bx0 + 3, by0 + 1), tag, fill="#ffffff", font=font)

    out = Path(output_png_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, format="PNG")
    return str(out)


async def _collect_dom_fallback_boxes(page: Page) -> dict[str, Any]:
    """Detects `<canvas>` presence and any visible interactive widgets missing ARIA names."""
    try:
        return await page.evaluate(
            """() => {
                const canvases = document.querySelectorAll('canvas').length;
                const els = document.querySelectorAll(
                    'button, a[href], input, select, textarea, [role="button"], [role="textbox"], canvas, [data-widget]'
                );
                const extras = [];
                for (const el of els) {
                    const r = el.getBoundingClientRect();
                    if (r.width < 4 || r.height < 4) continue;
                    const labelEl = (el.labels && el.labels.length > 0) ? el.labels[0].innerText : '';
                    const label = (
                        el.getAttribute('aria-label') ||
                        el.innerText ||
                        labelEl ||
                        el.getAttribute('placeholder') ||
                        el.getAttribute('name') ||
                        el.getAttribute('title') ||
                        ''
                    ).trim();
                    extras.push({
                        tag: el.tagName.toLowerCase(),
                        role: el.getAttribute('role') || el.tagName.toLowerCase(),
                        id: el.id || '',
                        label,
                        has_label: Boolean(label),
                        x: r.x, y: r.y, width: r.width, height: r.height,
                    });
                }
                return { has_canvas: canvases > 0, extras };
            }"""
        )
    except Exception:
        return {"has_canvas": False, "extras": []}


async def perceive_page(
    page: Page,
    output_dir: str | Path | None = None,
    llm_provider: Any = None,
    goal: str = "",
    max_refs: int = 45,
) -> PerceptionSnapshot:
    """
    Captures combined Fix 1 browser perception:
      1) A11y tree / DOM with stable `[eN]` refs
      2) Set-of-Marks numbered screenshot mapped back to `[eN]` refs & fallback CSS
      3) Optional vision model call when canvas/unlabeled/custom widgets lack DOM labels
    """
    import asyncio

    out_root = Path(output_dir) if output_dir else Path(tempfile.mkdtemp(prefix="phoenix_som_"))
    out_root.mkdir(parents=True, exist_ok=True)
    raw_png = out_root / "page_raw.png"
    som_png = out_root / "page_som.png"

    a11y = await capture_a11y_snapshot(page)
    await page.screenshot(path=str(raw_png), type="png")

    marks: list[SoMMark] = []
    mark_idx = 1
    used_centers: list[tuple[float, float]] = []

    # Prioritize searchboxes/inputs/buttons first and cap refs so heavy sites (e.g. YouTube) resolve in < 0.5s
    ordered_refs = sorted(
        a11y.refs.items(),
        key=lambda kv: (0 if kv[1].role in ("searchbox", "textbox", "combobox", "button") else 1, kv[0]),
    )[:max_refs]

    async def _measure_ref(ref_id: str, er: ElementRef):
        for _strat, loc in build_candidate_locators(page, ref_id, snapshot=a11y)[:2]:
            try:
                b = await loc.bounding_box(timeout=150)
                if b and b["width"] > 0 and b["height"] > 0:
                    return ref_id, er, b
            except Exception:
                continue
        return ref_id, er, None

    measured = await asyncio.gather(*(_measure_ref(rid, er) for rid, er in ordered_refs))
    for ref_id, er, box in measured:
        if not box:
            continue
        cx = box["x"] + box["width"] / 2.0
        cy = box["y"] + box["height"] / 2.0
        used_centers.append((cx, cy))
        marks.append(
            SoMMark(
                mark_id=mark_idx,
                ref=ref_id,
                role=er.role,
                name=er.name,
                bbox=BoundingBox(**box),
                frame_selector=er.frame_selector,
                has_label=bool((er.name or "").strip()),
            )
        )
        mark_idx += 1

    dom_meta = await _collect_dom_fallback_boxes(page)
    unlabeled_count = 0
    for item in dom_meta.get("extras", []):
        cx = item["x"] + item["width"] / 2.0
        cy = item["y"] + item["height"] / 2.0
        already = any(abs(cx - ux) < 8 and abs(cy - uy) < 8 for ux, uy in used_centers)
        if already:
            continue
        if not item.get("has_label"):
            unlabeled_count += 1
        css = f"#{item['id']}" if item.get("id") else None
        marks.append(
            SoMMark(
                mark_id=mark_idx,
                ref=f"v{mark_idx}",
                role=str(item.get("role", "widget")),
                name=str(item.get("label", "")),
                bbox=BoundingBox(
                    x=float(item["x"]),
                    y=float(item["y"]),
                    width=float(item["width"]),
                    height=float(item["height"]),
                ),
                has_label=bool(item.get("has_label")),
                css_fallback=css,
            )
        )
        mark_idx += 1

    annotate_screenshot_with_marks(str(raw_png), marks, str(som_png))

    has_canvas = bool(dom_meta.get("has_canvas"))
    # Vision fallback triggers when canvas widgets exist, unlabeled controls exist, or DOM has too few labeled refs
    labeled_refs = sum(1 for m in marks if m.has_label and m.name.strip())
    needs_vision = has_canvas or unlabeled_count > 0 or (len(marks) > 0 and labeled_refs == 0)

    vision_analysis: str | None = None
    if needs_vision and llm_provider is not None:
        mark_table = "\n".join(
            f"[{m.mark_id}] ref={m.ref} role={m.role} label={m.name!r} bbox=({int(m.bbox.x)},{int(m.bbox.y)})"
            for m in marks
        )
        try:
            vision_analysis = llm_provider.complete(
                system_prompt=(
                    "You are a UI vision inspector. Examine the Set-of-Marks numbered screenshot "
                    "and identify unlabeled buttons, custom widgets, or canvas elements relevant to the goal."
                ),
                user_prompt=f"Goal: {goal}\nURL: {a11y.url}\nMarks:\n{mark_table}",
                image_path=str(som_png),
            )
        except Exception as exc:
            vision_analysis = f"vision_fallback_error: {exc}"

    return PerceptionSnapshot(
        url=a11y.url,
        title=a11y.title,
        a11y_tree=a11y.tree_text,
        refs=a11y.refs,
        marks=marks,
        raw_screenshot_path=str(raw_png),
        som_screenshot_path=str(som_png),
        has_canvas=has_canvas,
        unlabeled_interactive_count=unlabeled_count,
        needs_vision_fallback=needs_vision,
        vision_analysis=vision_analysis,
    )
