from __future__ import annotations

import re
from collections import Counter
from typing import Any

from playwright.async_api import Page


def _clean(s: str) -> str:
    s = re.sub(r"\brequired\b", "", (s or ""), flags=re.I)
    return re.sub(r"\s+", " ", s.replace("*", "")).strip()


_UNUSABLE_LABELS = {"", "text", "input", "textbox", "field", "search", "your answer"}


def is_usable_label(label: str) -> bool:
    return _clean(label).lower() not in _UNUSABLE_LABELS


def summarize_questions(questions: list[dict[str, Any]]) -> str:
    counts = Counter(q.get("kind", "text") for q in questions)
    parts = [f"{n} {k}" for k, n in counts.items()]
    return f"I found {len(questions)} questions: " + (", ".join(parts) if parts else "none")


async def scan_all_questions(page: Page) -> dict[str, Any]:
    """
    Universal form & ARIA widget scanner:
    Detects native inputs/selects/textareas, ARIA widgets (radio, radiogroup, checkbox,
    listbox, combobox, textbox, slider, switch), contenteditable, and Google Forms-style blocks.
    """
    raw = await page.evaluate(
        """() => {
            const results = [];
            const seen = new Set();

            // 1. Google Forms / ARIA radiogroup or group blocks
            const groups = Array.from(document.querySelectorAll('[role="radiogroup"], [role="group"], [role="listbox"]'));
            for (const g of groups) {
                const role = (g.getAttribute('role') || '').toLowerCase();
                let title = g.getAttribute('aria-label') || '';
                const lblId = g.getAttribute('aria-labelledby');
                if (!title && lblId) {
                    const el = document.getElementById(lblId);
                    if (el) title = el.innerText || '';
                }
                if (!title) {
                    const prev = g.closest('[role="listitem"], .freebirdFormviewerComponentsQuestionBaseRoot, fieldset');
                    if (prev) {
                        const h = prev.querySelector('[role="heading"], legend, .M7eMe');
                        if (h) title = h.innerText || '';
                    }
                }
                const optEls = Array.from(g.querySelectorAll('[role="radio"], [role="checkbox"], [role="option"]'));
                const options = optEls.map(o => (o.innerText || o.getAttribute('aria-label') || o.getAttribute('data-value') || '').trim()).filter(Boolean);
                optEls.forEach(o => seen.add(o));
                const kind = role === 'listbox' ? 'dropdown' : (optEls.some(o => o.getAttribute('role') === 'checkbox') ? 'multi-choice' : 'single-choice');
                results.push({
                    title: title || role,
                    kind,
                    options,
                    required: g.getAttribute('aria-required') === 'true',
                    disabled: g.getAttribute('aria-disabled') === 'true',
                    hidden: g.offsetParent === null,
                    widget: 'aria-' + role,
                });
            }

            // 2. Native inputs, selects, textareas, and standalone ARIA/contenteditable
            const els = Array.from(document.querySelectorAll('input, select, textarea, [contenteditable="true"], [role="textbox"], [role="combobox"], [role="slider"], [role="switch"]'));
            const radioGroups = new Map();
            for (const el of els) {
                if (seen.has(el)) continue;
                const tag = el.tagName.toLowerCase();
                const role = (el.getAttribute('role') || '').toLowerCase();
                const itype = (el.getAttribute('type') || '').toLowerCase();
                if (itype === 'hidden') continue;

                let label = '';
                const ariaLblBy = el.getAttribute('aria-labelledby');
                if (ariaLblBy) {
                    const refEl = document.getElementById(ariaLblBy);
                    if (refEl) label = refEl.innerText || '';
                }
                if (!label) label = el.getAttribute('aria-label') || '';
                if (!label && el.id) {
                    const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                    if (l) label = l.innerText || '';
                }
                if (!label) {
                    const pl = el.closest('label');
                    if (pl) label = pl.innerText || '';
                }
                if (!label) {
                    const container = el.closest('[role="listitem"], fieldset, [role="group"], .freebirdFormviewerComponentsQuestionBaseRoot');
                    if (container) {
                        const h = container.querySelector('[role="heading"], legend, h1, h2, h3, h4, h5, h6, .M7eMe');
                        if (h) label = h.innerText || '';
                    }
                }
                if (!label) label = el.getAttribute('placeholder') || el.getAttribute('name') || '';

                if (tag === 'input' && itype === 'radio' && el.name) {
                    if (!radioGroups.has(el.name)) {
                        radioGroups.set(el.name, {
                            title: label,
                            kind: 'single-choice',
                            options: [],
                            required: Boolean(el.required),
                            disabled: Boolean(el.disabled),
                            hidden: el.offsetParent === null,
                            widget: 'native-radio',
                        });
                    }
                    const optLbl = (el.closest('label')?.innerText || el.value || '').trim();
                    if (optLbl) radioGroups.get(el.name).options.push(optLbl);
                    continue;
                }

                let kind = 'text';
                let options = [];
                if (tag === 'select' || role === 'combobox') {
                    kind = 'dropdown';
                    if (tag === 'select') {
                        options = Array.from(el.options).map(o => (o.text || o.value || '').trim()).filter(Boolean);
                    }
                } else if (tag === 'textarea' || el.getAttribute('contenteditable') === 'true') {
                    kind = 'descriptive';
                } else if (itype === 'email') kind = 'email';
                else if (itype === 'number') kind = 'number';
                else if (itype === 'tel') kind = 'tel';
                else if (itype === 'date' || itype === 'datetime-local' || itype === 'time') kind = 'date/time';
                else if (itype === 'file') kind = 'file';
                else if (itype === 'checkbox' || role === 'switch') kind = 'multi-choice';
                else if (itype === 'range' || role === 'slider') kind = 'rating/scale';
                else if (itype === 'submit' || itype === 'button') kind = 'button/action';

                results.push({
                    title: label,
                    kind,
                    options,
                    required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
                    disabled: Boolean(el.disabled || el.getAttribute('aria-disabled') === 'true'),
                    hidden: el.offsetParent === null,
                    widget: tag,
                });
            }
            for (const rg of radioGroups.values()) results.push(rg);
            return results;
        }"""
    )

    questions = []
    for i, q in enumerate(raw, start=1):
        cleaned_title = _clean(q.get("title", ""))
        questions.append(
            {
                "index": i,
                "title": cleaned_title,
                "unusable_label": not is_usable_label(cleaned_title),
                "kind": q.get("kind", "text"),
                "options": list(q.get("options") or []),
                "required": bool(q.get("required", False)),
                "disabled": bool(q.get("disabled", False)),
                "hidden": bool(q.get("hidden", False)),
                "widget": q.get("widget", "input"),
            }
        )
    visible = [q for q in questions if not q["hidden"] and not q["disabled"] and q["kind"] != "button/action"]
    return {
        "questions": questions,
        "visible_count": len(visible),
        "summary": summarize_questions(visible),
    }
