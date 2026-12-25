import asyncio
import json
from typing import Any

from playwright.async_api import Page

from vision.som import BoundingBox, SoMMark


_OVERLAY_INIT_JS = """
(() => {
  if (document.getElementById('__phoenix_overlay_style__')) return;
  window.__phoenixOverlayInit = true;

  const style = document.createElement('style');
  style.id = '__phoenix_overlay_style__';
  style.textContent = `
    #__phoenix_som_layer__ {
      position: fixed;
      inset: 0;
      pointer-events: none;
      z-index: 2147483644;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }
    .phoenix-som-box {
      position: fixed;
      border: 1.5px solid #38bdf8;
      background: rgba(56, 189, 248, 0.06);
      border-radius: 4px;
      box-sizing: border-box;
      pointer-events: none;
    }
    .phoenix-som-box.chosen {
      border: 2.5px solid #f59e0b;
      background: rgba(245, 158, 11, 0.16);
      box-shadow: 0 0 12px rgba(245, 158, 11, 0.65);
    }
    .phoenix-som-badge {
      position: absolute;
      top: -16px;
      left: -1px;
      background: #0284c7;
      color: #ffffff;
      font-size: 10px;
      font-weight: 700;
      line-height: 14px;
      padding: 0 4px;
      border-radius: 3px;
      white-space: nowrap;
    }
    .phoenix-som-box.chosen .phoenix-som-badge {
      background: #d97706;
    }
    #__phoenix_agent_cursor__ {
      position: fixed;
      width: 24px;
      height: 24px;
      left: 20px;
      top: 20px;
      pointer-events: none;
      z-index: 2147483647;
      transition: left 360ms cubic-bezier(0.22, 1, 0.36, 1), top 360ms cubic-bezier(0.22, 1, 0.36, 1);
      filter: drop-shadow(0 2px 6px rgba(0,0,0,0.45));
    }
    #__phoenix_action_badge__ {
      position: fixed;
      left: 44px;
      top: 20px;
      background: rgba(15, 23, 42, 0.92);
      color: #f8fafc;
      border: 1px solid rgba(56, 189, 248, 0.6);
      font-family: ui-sans-serif, system-ui, sans-serif;
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 999px;
      pointer-events: none;
      z-index: 2147483647;
      transition: left 360ms cubic-bezier(0.22, 1, 0.36, 1), top 360ms cubic-bezier(0.22, 1, 0.36, 1);
      white-space: nowrap;
    }
    @keyframes phoenixRipple {
      0% { transform: translate(-50%, -50%) scale(0.3); opacity: 0.95; }
      100% { transform: translate(-50%, -50%) scale(2.6); opacity: 0; }
    }
    .phoenix-click-ripple {
      position: fixed;
      width: 24px;
      height: 24px;
      border-radius: 999px;
      border: 3px solid #f59e0b;
      background: rgba(245, 158, 11, 0.25);
      pointer-events: none;
      z-index: 2147483646;
      animation: phoenixRipple 450ms ease-out forwards;
    }
  `;
  (document.head || document.documentElement).appendChild(style);
})();
"""


async def ensure_overlay_injected(page: Page) -> None:
    if page.is_closed():
        return
    await page.evaluate(_OVERLAY_INIT_JS)


async def render_live_som_boxes(
    page: Page,
    marks: list[SoMMark],
    chosen_mark_id: int | None = None,
    chosen_ref: str | None = None,
    chosen_label: str | None = None,
) -> int:
    """
    Draws live numbered Set-of-Marks boxes `[1..N]` directly onto the browser DOM
    and highlights the chosen target element before acting (C-1).
    Returns the number of rendered marks.
    """
    await ensure_overlay_injected(page)
    payload = [
        {
            "mark_id": m.mark_id,
            "ref": m.ref,
            "x": m.bbox.x,
            "y": m.bbox.y,
            "width": m.bbox.width,
            "height": m.bbox.height,
            "chosen": (
                (chosen_mark_id is not None and m.mark_id == chosen_mark_id)
                or (chosen_ref is not None and m.ref == chosen_ref)
            ),
            "chosen_label": chosen_label or "",
        }
        for m in marks
    ]
    count = await page.evaluate(
        """(items) => {
            let layer = document.getElementById('__phoenix_som_layer__');
            if (!layer) {
                layer = document.createElement('div');
                layer.id = '__phoenix_som_layer__';
                layer.setAttribute('aria-hidden', 'true');
                document.body.appendChild(layer);
            }
            layer.replaceChildren();
            for (const it of items) {
                const box = document.createElement('div');
                box.className = 'phoenix-som-box' + (it.chosen ? ' chosen' : '');
                box.dataset.markId = String(it.mark_id);
                box.dataset.ref = String(it.ref);
                box.style.left = it.x + 'px';
                box.style.top = it.y + 'px';
                box.style.width = Math.max(8, it.width) + 'px';
                box.style.height = Math.max(8, it.height) + 'px';
                const badge = document.createElement('div');
                badge.className = 'phoenix-som-badge';
                if (it.chosen) {
                    badge.textContent = it.chosen_label ? ('#' + it.mark_id + ' ' + it.chosen_label) : ('TARGET [' + it.mark_id + ']');
                } else {
                    badge.textContent = '[' + it.mark_id + ']';
                }
                box.appendChild(badge);
                layer.appendChild(box);
            }
            return items.length;
        }""",
        payload,
    )
    return int(count or 0)


async def move_agent_cursor(
    page: Page,
    x: float,
    y: float,
    label: str = "acting",
    trigger_ripple: bool = False,
    wait_ms: int = 180,
) -> dict[str, Any]:
    """
    Smoothly moves the visible on-screen AetherPhoenix-style SVG agent cursor to `(x, y)`
    and optionally plays an expanding click ripple (D-1).
    """
    await ensure_overlay_injected(page)
    res = await page.evaluate(
        """({x, y, label, ripple}) => {
            let cur = document.getElementById('__phoenix_agent_cursor__');
            if (!cur) {
                cur = document.createElement('div');
                cur.id = '__phoenix_agent_cursor__';
                cur.setAttribute('aria-hidden', 'true');
                const svgNS = 'http://www.w3.org/2000/svg';
                const svg = document.createElementNS(svgNS, 'svg');
                svg.setAttribute('viewBox', '0 0 24 24');
                svg.setAttribute('width', '24');
                svg.setAttribute('height', '24');
                svg.setAttribute('fill', 'none');
                const path = document.createElementNS(svgNS, 'path');
                path.setAttribute('d', 'M4 2L20 11L13 13.5L10 21L4 2Z');
                path.setAttribute('fill', '#0ea5e9');
                path.setAttribute('stroke', '#ffffff');
                path.setAttribute('stroke-width', '1.8');
                path.setAttribute('stroke-linejoin', 'round');
                svg.appendChild(path);
                cur.appendChild(svg);
                document.body.appendChild(cur);
            }
            let pill = document.getElementById('__phoenix_action_badge__');
            if (!pill) {
                pill = document.createElement('div');
                pill.id = '__phoenix_action_badge__';
                pill.setAttribute('aria-hidden', 'true');
                document.body.appendChild(pill);
            }
            cur.style.left = Math.round(x) + 'px';
            cur.style.top = Math.round(y) + 'px';
            pill.style.left = Math.round(x + 22) + 'px';
            pill.style.top = Math.round(y + 18) + 'px';
            pill.textContent = label || 'acting';
            if (ripple) {
                const rip = document.createElement('div');
                rip.className = 'phoenix-click-ripple';
                rip.style.left = Math.round(x) + 'px';
                rip.style.top = Math.round(y) + 'px';
                document.body.appendChild(rip);
                setTimeout(() => rip.remove(), 500);
            }
            return { x: Math.round(x), y: Math.round(y), label };
        }""",
        {"x": float(x), "y": float(y), "label": label, "ripple": bool(trigger_ripple)},
    )
    if wait_ms > 0:
        await asyncio.sleep(wait_ms / 1000.0)
    return dict(res or {})


async def animate_scroll_indicator(page: Page, direction: str = "down", amount: int = 400) -> None:
    """Shows smooth scroll animation indicator and scrolls viewport smoothly (D-1)."""
    await ensure_overlay_injected(page)
    dy = amount if direction == "down" else (-amount if direction == "up" else 0)
    dx = amount if direction == "right" else (-amount if direction == "left" else 0)
    await move_agent_cursor(page, 640, 360, label=f"scrolling {direction}", trigger_ripple=False, wait_ms=80)
    await page.evaluate(
        """({dx, dy}) => window.scrollBy({ left: dx, top: dy, behavior: 'smooth' })""",
        {"dx": dx, "dy": dy},
    )
    await asyncio.sleep(0.2)


async def clear_som_marks(page: Page) -> None:
    """Removes numbered candidate SoM boxes after the step while keeping the agent cursor visible (Bug 1)."""
    if page.is_closed():
        return
    await page.evaluate(
        """() => {
            const el = document.getElementById('__phoenix_som_layer__');
            if (el) el.remove();
        }"""
    )


async def clear_live_overlays(page: Page) -> None:
    if page.is_closed():
        return
    await page.evaluate(
        """() => {
            for (const id of ['__phoenix_som_layer__', '__phoenix_agent_cursor__', '__phoenix_action_badge__']) {
                const el = document.getElementById(id);
                if (el) el.remove();
            }
        }"""
    )


async def render_green_candidate_highlights(
    page: Page,
    candidates: list[dict[str, Any]],
    chosen_index: int | None = None,
) -> None:
    """Draw numbered GREEN candidate boxes on the live page when asking the user to choose."""
    if page.is_closed():
        return
    await ensure_overlay_injected(page)
    payload = [
        {
            "index": i + 1,
            "label": str(c.get("label") or c.get("name") or c.get("text") or f"Option {i + 1}")[:48],
            "bbox": c.get("bbox") or {},
            "chosen": (chosen_index == i + 1),
        }
        for i, c in enumerate(candidates)
        if c.get("bbox")
    ]
    await page.evaluate(
        """(items) => {
            const layer = document.getElementById('__phoenix_som_layer__');
            if (!layer) return;
            layer.innerHTML = '';
            for (const it of items) {
                const b = it.bbox;
                if (!b || !b.width || !b.height) continue;
                const box = document.createElement('div');
                box.className = '__phoenix_green_candidate';
                box.style.position = 'fixed';
                box.style.left = b.x + 'px';
                box.style.top = b.y + 'px';
                box.style.width = b.width + 'px';
                box.style.height = b.height + 'px';
                box.style.border = it.chosen ? '3px solid #16a34a' : '2px solid #22c55e';
                box.style.background = it.chosen ? 'rgba(34, 197, 94, 0.28)' : 'rgba(34, 197, 94, 0.10)';
                box.style.borderRadius = '6px';
                box.style.boxSizing = 'border-box';
                box.style.pointerEvents = 'none';
                const badge = document.createElement('span');
                badge.textContent = '#' + it.index + ' ' + it.label;
                badge.style.position = 'absolute';
                badge.style.top = '-20px';
                badge.style.left = '0px';
                badge.style.background = it.chosen ? '#15803d' : '#22c55e';
                badge.style.color = '#ffffff';
                badge.style.font = 'bold 11px sans-serif';
                badge.style.padding = '1px 6px';
                badge.style.borderRadius = '4px';
                badge.style.whiteSpace = 'nowrap';
                box.appendChild(badge);
                layer.appendChild(box);
            }
        }""",
        payload,
    )


def find_mark_bbox(marks: list[SoMMark], ref: str | None = None, name_hint: str | None = None) -> tuple[int | None, BoundingBox | None]:
    """Looks up the SoM mark_id and bounding box for a resolved ref or target label."""
    if ref:
        for m in marks:
            if m.ref == ref:
                return m.mark_id, m.bbox
    if name_hint:
        hl = name_hint.lower()
        for m in marks:
            if m.name and m.name.lower() == hl:
                return m.mark_id, m.bbox
        for m in marks:
            if m.name and hl in m.name.lower():
                return m.mark_id, m.bbox
    return None, None
