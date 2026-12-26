import re
from typing import Any

from browser_engine import BrowserAdapter
from llm_planner.providers import LLMProvider, MockLLMProvider
from vision.som import perceive_page

from .models import DiscoveredField, FormDiscoveryResult, TabCandidate

_SENSITIVE_RE = re.compile(
    r"(password|passcode|pin|otp|one[-_ ]?time|verification[-_ ]?code|2fa|cvv|cvc|card[-_ ]?number|credit[-_ ]?card|debit|iban|routing)",
    re.IGNORECASE,
)

_DISCOVER_JS = r"""
(frameMeta) => {
  const results = [];
  const seen = new Set();
  const radioGroups = new Map();
  let fidCounter = 0;

  function clean(s) {
    return (s || '').replace(/\s+/g, ' ').trim();
  }

  function findLabel(el, rootDoc) {
    const id = el.getAttribute && el.getAttribute('id');
    if (id && rootDoc && rootDoc.querySelector) {
      try {
        const lbl = rootDoc.querySelector(`label[for="${CSS.escape(id)}"]`);
        if (lbl && clean(lbl.innerText)) return clean(lbl.innerText);
      } catch (e) {}
    }
    const wrap = el.closest ? el.closest('label') : null;
    if (wrap) {
      const clone = wrap.cloneNode(true);
      clone.querySelectorAll('input,select,textarea').forEach((n) => n.remove());
      if (clean(clone.innerText)) return clean(clone.innerText);
    }
    const aria = clean(el.getAttribute('aria-label'));
    if (aria) return aria;
    const labelledBy = el.getAttribute('aria-labelledby');
    if (labelledBy && rootDoc) {
      const parts = labelledBy.split(/\s+/).map((x) => {
        const ref = rootDoc.getElementById ? rootDoc.getElementById(x) : null;
        return ref ? clean(ref.innerText) : '';
      }).filter(Boolean);
      if (parts.length) return parts.join(' ');
    }
    const ph = clean(el.getAttribute('placeholder'));
    if (ph) return ph;
    const ttl = clean(el.getAttribute('title'));
    if (ttl) return ttl;
    if (el.previousElementSibling && ['LABEL', 'SPAN', 'DIV', 'TD', 'TH', 'P'].includes(el.previousElementSibling.tagName)) {
      const t = clean(el.previousElementSibling.innerText);
      if (t && t.length <= 80) return t;
    }
    const parent = el.parentElement;
    if (parent && parent.previousElementSibling) {
      const t = clean(parent.previousElementSibling.innerText);
      if (t && t.length <= 80) return t;
    }
    return clean(el.getAttribute('name') || id || '');
  }

  function walk(node, inShadow) {
    if (!node) return;
    if (node.querySelectorAll) {
      const selector = 'input, select, textarea, [role="combobox"], [role="listbox"], [contenteditable="true"]';
      for (const el of node.querySelectorAll(selector)) {
        if (seen.has(el)) continue;
        seen.add(el);
        const tag = el.tagName.toLowerCase();
        const type = tag === 'input' ? (el.getAttribute('type') || 'text').toLowerCase() : (el.getAttribute('role') || tag);
        if (['hidden', 'submit', 'button', 'reset', 'image'].includes(type)) continue;

        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') continue;
        if (el.disabled || el.readOnly || el.getAttribute('aria-disabled') === 'true') continue;

        // Deduplicate radio group into one logical choice field while tagging elements
        if (type === 'radio') {
          const rname = el.getAttribute('name') || `radio_${fidCounter}`;
          if (!radioGroups.has(rname)) {
            const fid = `${frameMeta.prefix}_af_${fidCounter++}`;
            el.setAttribute('data-aether-fid', fid);
            const entry = {
              field_id: fid,
              form_index: 0,
              tag: 'input',
              field_type: 'radio',
              label: findLabel(el.closest('fieldset') || el, node.getRootNode ? node.getRootNode() : document) || rname,
              name: rname,
              required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
              current_value: el.checked ? (el.value || 'on') : '',
              options: [clean(el.value || findLabel(el, node.getRootNode ? node.getRootNode() : document))],
              in_iframe: frameMeta.inIframe,
              iframe_url: frameMeta.url,
              in_shadow_dom: inShadow,
              selector: `[data-aether-fid="${fid}"]`,
            };
            radioGroups.set(rname, entry);
            results.push(entry);
          } else {
            const grp = radioGroups.get(rname);
            const valOpt = clean(el.value || findLabel(el, node.getRootNode ? node.getRootNode() : document));
            if (valOpt && !grp.options.includes(valOpt)) grp.options.push(valOpt);
            if (el.checked) grp.current_value = el.value || valOpt;
          }
          continue;
        }

        const fid = `${frameMeta.prefix}_af_${fidCounter++}`;
        el.setAttribute('data-aether-fid', fid);

        let options = [];
        if (tag === 'select') {
          options = Array.from(el.options).map((o) => clean(o.textContent || o.value)).filter(Boolean);
        } else if (el.getAttribute('role') === 'combobox' || el.getAttribute('role') === 'listbox') {
          const root = node.getRootNode ? node.getRootNode() : document;
          const optEls = root.querySelectorAll ? root.querySelectorAll('[role="option"], option') : [];
          options = Array.from(optEls).map((o) => clean(o.textContent)).filter(Boolean).slice(0, 30);
        }

        let currentVal = '';
        if (type === 'checkbox') currentVal = Boolean(el.checked);
        else if (tag === 'select' || tag === 'input' || tag === 'textarea') currentVal = el.value || '';
        else currentVal = clean(el.textContent || '');

        const rootDoc = node.getRootNode ? node.getRootNode() : document;
        const label = findLabel(el, rootDoc);
        const formEl = el.closest ? el.closest('form') : null;
        const formIdx = formEl ? Array.from(document.querySelectorAll('form')).indexOf(formEl) : 0;

        results.push({
          field_id: fid,
          form_index: Math.max(0, formIdx),
          tag,
          field_type: type,
          label,
          name: clean(el.getAttribute('name') || el.getAttribute('id') || ''),
          required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
          current_value: currentVal,
          options,
          in_iframe: frameMeta.inIframe,
          iframe_url: frameMeta.url,
          in_shadow_dom: inShadow,
          selector: `[data-aether-fid="${fid}"]`,
        });
      }
      for (const allEl of node.querySelectorAll('*')) {
        if (allEl.shadowRoot) {
          walk(allEl.shadowRoot, true);
        }
      }
    }
  }

  walk(document, false);
  return results;
}
"""


def rank_and_identify_tab(tabs: list[dict[str, Any]], goal: str = "") -> list[TabCandidate]:
    """Scores and lists all open tabs for mandatory user tab confirmation (F-1)."""
    goal_words = {w for w in re.findall(r"[a-z0-9]{3,}", (goal or "").lower())}
    candidates: list[TabCandidate] = []
    for t in tabs:
        idx = int(t.get("index", 0))
        title = str(t.get("title", "") or "")
        url = str(t.get("url", "") or "")
        hay = f"{title} {url}".lower()
        score = 0.0
        reasons: list[str] = []
        for kw in ("form", "apply", "register", "signup", "contact", "checkout", "survey"):
            if kw in hay:
                score += 2.0
                reasons.append(f"keyword:{kw}")
        overlap = [w for w in goal_words if w in hay]
        if overlap:
            score += 3.0 * len(overlap)
            reasons.append(f"goal_match:{','.join(overlap[:3])}")
        if not url or url == "about:blank":
            score -= 1.0
        candidates.append(
            TabCandidate(
                tab_index=idx,
                title=title or "(untitled)",
                url=url or "about:blank",
                score=score,
                reason=", ".join(reasons) or "open_tab",
            )
        )
    candidates.sort(key=lambda c: (-c.score, c.tab_index))
    return candidates


def clean_label_text(label: str) -> str:
    """Strips required '*' markers and collapses whitespace from a form field label."""
    return re.sub(r"\s+", " ", re.sub(r"\s*\*+\s*", " ", label or "")).strip()


async def discover_forms(
    adapter: BrowserAdapter,
    provider: LLMProvider | None = None,
) -> FormDiscoveryResult:
    """
    Enumerates every form control across main DOM, nested iframes, and shadow DOM (F-2),
    falling back to SoM screenshot vision when unlabeled/custom widgets remain.
    """
    page = adapter.page
    if page is None:
        raise RuntimeError("No active browser page open for form discovery.")

    all_fields: list[DiscoveredField] = []
    for idx, frame in enumerate(page.frames):
        try:
            in_iframe = frame != page.main_frame
            raw = await frame.evaluate(
                _DISCOVER_JS,
                {"inIframe": in_iframe, "url": frame.url or "", "prefix": f"f{idx}"},
            )
            for item in raw:
                lbl = item.get("label", "") or item.get("name", "")
                ft = item.get("field_type", "text")
                sensitive = ft == "password" or bool(_SENSITIVE_RE.search(f"{lbl} {item.get('name', '')}"))
                all_fields.append(
                    DiscoveredField(
                        **item,
                        sensitive=sensitive,
                    )
                )
        except Exception:
            # Skip detached or cross-origin restricted frames cleanly
            continue

    # Vision fallback for unlabeled / custom widgets (never inventing field values)
    unlabeled = [f for f in all_fields if not f.label.strip()]
    needs_vision = bool(unlabeled)
    if needs_vision and provider is not None and not isinstance(provider, MockLLMProvider):
        try:
            snap = await perceive_page(page, llm_provider=provider, goal="Identify unlabeled form fields")
            if snap.som_screenshot_path:
                hint_ids = ", ".join(f.field_id for f in unlabeled[:10])
                raw_text = provider.complete(
                    system_prompt='Identify labels for unlabeled form inputs. Reply JSON: {"labels": {"field_id": "label"}}',
                    user_prompt=f"Unlabeled field IDs: {hint_ids}",
                    image_path=snap.som_screenshot_path,
                )
                import json

                match = re.search(r"\{[\s\S]*\}", raw_text or "")
                if match:
                    parsed = json.loads(match.group(0)).get("labels", {})
                    for f in all_fields:
                        if not f.label.strip() and f.field_id in parsed:
                            f.label = str(parsed[f.field_id]).strip()
                            f.vision_labeled = True
        except Exception:
            pass

    # Merge ARIA / Google Forms MCQ & custom widgets from universal_scanner
    try:
        from forms.universal_scanner import scan_all_questions

        uni = await scan_all_questions(page)
        existing_labels = {f.label.strip().lower() for f in all_fields if f.label.strip()}
        for q in uni.get("questions", []):
            if q.get("hidden") or q.get("disabled"):
                continue
            qt = str(q.get("title") or "").strip()
            qk = str(q.get("kind") or "text")
            if qk in ("single-choice", "multi-choice", "dropdown") and qt.lower() not in existing_labels:
                all_fields.append(
                    DiscoveredField(
                        field_id=f"aria_q_{q['index']}",
                        tag="div",
                        field_type="radio" if qk == "single-choice" else ("checkbox" if qk == "multi-choice" else "select"),
                        name=qt,
                        label=qt,
                        required=bool(q.get("required", False)),
                        options=list(q.get("options") or []),
                        selector=f'[role="radiogroup"][aria-label="{qt}"], [role="listbox"][aria-label="{qt}"]',
                    )
                )
    except Exception:
        pass

    title = await page.title()
    return FormDiscoveryResult(
        url=page.url,
        title=title,
        field_count=len(all_fields),
        message=f"I found {len(all_fields)} fields",
        fields=all_fields,
        needs_vision_fallback=needs_vision,
    )
