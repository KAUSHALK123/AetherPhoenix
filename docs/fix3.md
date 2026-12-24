# Fix 3 — Smart Form Discovery, Mapping & Verified Filling

## Components Added (`forms/`)
1. **`forms/discovery.py`**:
   - `rank_and_identify_tab`: Lists all open tabs (title + URL) and ranks candidates for mandatory F-1 user confirmation (asks even when only 1 tab is open).
   - `discover_forms`: Walks main document, all nested `iframe`s, and recursively pierces open `shadowRoot` trees to enumerate `<input>` (text, email, tel, date, radio, checkbox, file, password), `<select>`, `<textarea>`, `[role="combobox"]`, `[role="listbox"]`, and `[contenteditable="true"]`. Falls back to SoM screenshot vision when unlabeled controls exist. Reports `"I found N fields"`.
2. **`forms/mapper.py`**:
   - `load_saved_profile`: Opt-in loader for `forms/user_profile.json` (git-ignored). Returns `{}` unless explicitly requested.
   - `map_prompt_to_fields`: Maps prompt / voice transcript / profile values to discovered fields with confidence scores, builds a Markdown preview table, and flags missing values cleanly **without ever inventing or guessing values**.
3. **`forms/filler.py`**:
   - `run_smart_form_workflow`: Enforces F-1 tab confirmation, skips sensitive fields (`password`, `payment`, `card`, `cvv`, `otp`) unless explicitly approved, fills field-by-field across main DOM / iframes / shadow DOM with immediate read-back verification (`fill_accuracy`), collects DOM validation errors, and **never auto-submits** without explicit user confirmation.
4. **Overlay Integration (`api/server.py`, `overlay/renderer.js`)**:
   - `POST /forms/run` surfaces tab selection, sensitive-field prompts, `"I found N fields"` + confidence preview tables, and final submit review inside the Electron overlay.
