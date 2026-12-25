# Form Flow Audit (`docs/form-flow-audit.md`)

Evaluated `forms/` (`discovery.py`, `mapper.py`, `filler.py`, `models.py`) on `tests/fixtures/form.html` (`10` discovered fields; hidden `hp_trap` skipped, `Account ID (Disabled)` included).

## Answers (1–7)
1. **Detection (`forms/discovery.py`):** DOM `evaluate` across main frame + iframes + open shadow DOM; extracts `field_id`, `label` (`for`/`aria-label`/`placeholder`/nearby text), `field_type`, `required`, `current_value`, `options`.
2. **LLM usage (`forms/mapper.py`):** Zero LLM calls by default (`map_user_data_to_fields` uses deterministic regex/alias matching); no LLM label cleanup or answer parsing yet.
3. **Interactive per-field Q&A:** **No** — batch-maps prompt/profile upfront and lists `missing_fields` after fill, rather than asking field-by-field in page order.
4. **Prompt/Profile/Memory & Preview:** Reads prompt + optional `forms/user_profile.json` (sensitive fields gated); broadcasts `form_info` preview at submit review, not before filling known details.
5. **Submit approval:** **Yes** (`confirm_submit_fn` in `forms/filler.py` & `api/server.py`, never auto-submits).
6. **Field handlers & errors:** Deterministic Playwright (`select_option`, `check`, `fill`, read-back); skips `hidden` inputs, **does not skip `disabled`/`readonly`**, no `date` format normalization, supports multi-step & validation error capture.
7. **Read-back verification:** **Yes** (`verified_count` in `forms/filler.py`).

## Requirement Status
| Requirement | Status (Before) | Gap / Notes |
|---|---|---|
| Mode 1 (guided one-by-one + pointer highlight) | **MISSING** | Batch-only; no per-field interactive prompt loop |
| Mode 2 (known details -> confirm -> Mode 1 missing) | **PARTIAL** | Maps prompt/profile, lacks pre-fill confirm + Mode 1 fallback |
| Clean labels (strip `*` & whitespace) | **MISSING** | `'First name *'` kept trailing `*` |
| Deterministic handlers (`select`, `check`, `date`, `tel`) | **PARTIAL** | `select`/`check` work; `date`/`tel` sanitization missing |
| Skip `disabled` / `hidden` / `honeypot` / `readonly` | **PARTIAL** | `hidden` skipped; `disabled` (`f0_af_9`) was discovered |
| Optional `"skip"` & `"change <field>"` / `"change last"` | **MISSING** | No interactive edit/skip commands |
| Read-back + Submit approval + Secret redaction | **MET** | Verified in `forms/filler.py` & `memory.py` |
| `/goal` intent routing to `forms/` | **MET** | Added in `api/server.py` (`classify_intent`) |
