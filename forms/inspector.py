from __future__ import annotations

import re
from typing import Any

from playwright.async_api import Page


def _clean_label(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "").replace("*", "")).strip()


async def inspect_form_readonly(page: Page, highlight_green: bool = True) -> dict[str, Any]:
    """Read-only form inspection: returns form title and field metadata without filling or asking."""
    raw = await page.evaluate(
        """() => {
            const h = document.querySelector('form h1, form h2, form legend, h1, h2');
            const title = (h && h.innerText ? h.innerText.trim() : '') || document.title || 'Form';
            const els = Array.from(document.querySelectorAll('input, select, textarea'));
            const fields = [];
            for (const el of els) {
                const tag = el.tagName.toLowerCase();
                const type = tag === 'select' ? 'select' : tag === 'textarea' ? 'textarea' : (el.getAttribute('type') || 'text').toLowerCase();
                const style = window.getComputedStyle(el);
                const hidden = type === 'hidden' || style.display === 'none' || style.visibility === 'hidden' || el.offsetParent === null;
                const disabled = Boolean(el.disabled);
                const required = Boolean(el.required || el.getAttribute('aria-required') === 'true');
                let label = el.getAttribute('aria-label') || '';
                if (!label && el.id) {
                    const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                    if (lbl) label = lbl.innerText || '';
                }
                if (!label) {
                    const parentLbl = el.closest('label');
                    if (parentLbl) label = parentLbl.innerText || '';
                }
                if (!label) label = el.getAttribute('placeholder') || el.getAttribute('name') || el.id || type;
                let options = [];
                if (tag === 'select') {
                    options = Array.from(el.options).map(o => (o.text || o.value || '').trim()).filter(Boolean);
                }
                const rect = el.getBoundingClientRect();
                fields.push({
                    label,
                    type,
                    required,
                    options,
                    disabled,
                    hidden,
                    bbox: hidden ? null : { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
                });
            }
            return { title, fields };
        }"""
    )
    fields = []
    green_candidates = []
    for f in raw.get("fields", []):
        cleaned = {
            "label": _clean_label(f.get("label", "")),
            "type": f.get("type", "text"),
            "required": bool(f.get("required", False)),
            "options": list(f.get("options") or []),
            "disabled": bool(f.get("disabled", False)),
            "hidden": bool(f.get("hidden", False)),
        }
        fields.append(cleaned)
        if not cleaned["hidden"] and f.get("bbox"):
            green_candidates.append({"label": cleaned["label"], "bbox": f["bbox"]})

    if highlight_green and green_candidates:
        try:
            from vision.live_overlay import render_green_candidate_highlights

            await render_green_candidate_highlights(page, green_candidates)
        except Exception:
            pass

    return {"title": raw.get("title", "Form"), "fields": fields, "count": len(fields)}
