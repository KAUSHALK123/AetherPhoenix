from __future__ import annotations

from typing import Any, Literal

from playwright.async_api import Page

from vision.live_overlay import ensure_overlay_injected


HighlightState = Literal["candidate", "asked", "chosen", "done"]


async def render_energy_highlights(
    page: Page,
    items: list[dict[str, Any]],
    state: HighlightState = "candidate",
) -> None:
    """
    Shared neon-green 'energy' highlight renderer used everywhere:
    form questions/options, search results, shopping items, links, and clarifications.
    Each highlight carries data-ap-state and data-ap-ref for deterministic eval assertions.
    """
    if page.is_closed():
        return
    await ensure_overlay_injected(page)
    payload = [
        {
            "index": i + 1,
            "ref": str(it.get("ref") or f"e{i + 1}"),
            "label": str(it.get("label") or it.get("title") or it.get("name") or f"#{i + 1}")[:48],
            "bbox": it.get("bbox") or {},
            "state": str(it.get("state") or state),
        }
        for i, it in enumerate(items)
        if it.get("bbox")
    ]
    await page.evaluate(
        """(items) => {
            const layer = document.getElementById('__phoenix_som_layer__');
            if (!layer) return;
            if (!document.getElementById('__ap_energy_css__')) {
                const st = document.createElement('style');
                st.id = '__ap_energy_css__';
                st.textContent = `
                    @keyframes apEnergyPulse {
                        0%, 100% { box-shadow: 0 0 8px rgba(34,197,94,0.65); }
                        50% { box-shadow: 0 0 18px rgba(34,197,94,0.95); }
                    }
                `;
                document.head.appendChild(st);
            }
            layer.innerHTML = '';
            for (const it of items) {
                const b = it.bbox;
                if (!b || !b.width || !b.height) continue;
                const box = document.createElement('div');
                box.setAttribute('data-ap-state', it.state);
                box.setAttribute('data-ap-ref', it.ref);
                box.style.position = 'fixed';
                box.style.left = b.x + 'px';
                box.style.top = b.y + 'px';
                box.style.width = b.width + 'px';
                box.style.height = b.height + 'px';
                box.style.borderRadius = '8px';
                box.style.boxSizing = 'border-box';
                box.style.pointerEvents = 'none';
                box.style.border = it.state === 'chosen' || it.state === 'done' ? '3px solid #16a34a' : '2px solid #22c55e';
                box.style.background = it.state === 'chosen' || it.state === 'done' ? 'rgba(34,197,94,0.24)' : 'rgba(34,197,94,0.10)';
                if (it.state === 'candidate') box.style.animation = 'apEnergyPulse 1.4s ease-in-out infinite';

                const badge = document.createElement('span');
                const prefix = it.state === 'done' ? '✓ ' : (it.state === 'asked' ? '? ' : '');
                badge.textContent = `${prefix}#${it.index} ${it.label}`;
                badge.style.position = 'absolute';
                badge.style.top = '-22px';
                badge.style.left = '0';
                badge.style.background = it.state === 'chosen' || it.state === 'done' ? '#15803d' : '#22c55e';
                badge.style.color = '#fff';
                badge.style.font = 'bold 11px sans-serif';
                badge.style.padding = '2px 6px';
                badge.style.borderRadius = '4px';
                badge.style.whiteSpace = 'nowrap';
                box.appendChild(badge);
                layer.appendChild(box);
            }
        }""",
        payload,
    )
