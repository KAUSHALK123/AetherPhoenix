# Fix 1 — Input Layer, LLM Planner, Set-of-Marks Vision & Supervised Healing

## Summary of Changes

- **Text & Voice Input Layer (`llm_planner/input_layer.py`)**:
  - Accepts text prompts (`GoalInputLayer.from_text`) and audio files (`GoalInputLayer.from_voice`) via pluggable `SpeechToTextProvider` (`WhisperAPISTTProvider`, `WhisperLocalSTTProvider`, `MockSTTProvider`).
  - Always surfaces the transcript via `confirm_fn` so the user can confirm or edit it prior to execution (`TranscriptConfirmation`).
- **Pluggable LLM & Vision Providers (`llm_planner/providers.py`)**:
  - Supports **OpenRouter**, **OpenAI**, **Anthropic**, **local Ollama**, and **MockLLMProvider**, configured via `.env` (`LLM_PROVIDER`, `LLM_MODEL`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OLLAMA_HOST`).
- **Browser Perception — A11y + Set-of-Marks (`vision/som.py`)**:
  - `perceive_page(page, ...)` combines Playwright's ARIA snapshot with stable `[eN]` element refs and a Pillow-rendered **Set-of-Marks** screenshot (numbered color boxes `[1]..[N]` mapped back to refs & bounding boxes).
  - Automatically triggers multimodal vision fallback (`vision_analysis`) when `<canvas>` or unlabeled interactive widgets are present.
- **Schema-Validated LLM Planner, Safety Gate & Healing Loop (`llm_planner/planner.py`, `tool_catalog.py`, `safety.py`)**:
  - `LLMPlanner` receives the `ToolCatalog` (`name`, `description`, `input_schema`, `risk_level`) and live `PerceptionSnapshot`, emits JSON matching the existing `PlannerOutput` schema (`shared/contracts/planner.py`), and validates strictly (reject & retry up to 3 times on invalid JSON, unknown tools, or cyclic DAGs).
  - Supports clarifying questions (`PlannerResponse(status="clarifying")`) and closed-loop `replan_after_step(...)`.
  - `require_user_confirmation` blocks irreversible actions (`submit`, `pay`, `delete`, `send`, or `HIGH`/`CRITICAL` risk) until explicitly approved.
  - `LLMSupervisedRunner` enforces concrete `Supervisor` post-conditions (`url_contains`, `title_contains`, `text_present`, `downloaded_file_exists`) after every step and runs `Healing`: retry -> overlay dismissal -> re-snapshot -> alternative locator -> LLM replan.
- **Minimal Flag Hook (`backend/app/core/config.py`, `backend/app/agents/planner/agent.py`)**:
  - `PLANNER_MODE` defaults to `"legacy"` (exact rule-based behaviour unchanged). Setting `PLANNER_MODE=llm` enables `LLMPlanner`.

---

## Measured Test & Comparison Results

- `pytest tests/llm_planner/test_fix1_llm_planner.py -v`: **6 passed in 26.86s** (voice STT confirm/edit, schema reject-and-retry, clarifying & legacy/llm toggle, Set-of-Marks + canvas vision fallback, safety gate & Healing replan, and 5-task comparison).
- `python llm_planner/demo_fix1.py` (`MockLLMProvider` + local HTML server, **12.16s**):

| Task | Legacy Planner/Adapter | Fix 1 LLM Planner + SoM + Supervisor |
|---|---:|---:|
| `1_search_and_open` | FAIL (`Browser session not started`) | PASS |
| `2_form_fill_and_confirm` | FAIL (`Browser session not started`) | PASS |
| `3_canvas_unlabeled_widget` | FAIL (`Unknown browser action: open_canva`) | PASS |
| `4_cookie_overlay_and_extract` | FAIL (`Browser session not started`) | PASS |
| `5_multi_tab_and_download` | FAIL (`Browser session not started`) | PASS |
| **Total** | **0 / 5** | **5 / 5** |

## Known Limitations

- The 5-task automated suite & demo use `MockLLMProvider` + `MockSTTProvider` and local HTML fixtures so CI runs offline with zero API keys; live OpenRouter/OpenAI/Anthropic/Ollama accuracy and latency depend on the configured model and target website's bot protections.
- Set-of-Marks overlays inspect top-level frames plus `vision` DOM fallback heuristics; deeply nested cross-origin iframes and custom WebGL canvases still rely on vision-model guesses (`vision_analysis`) unless exposed cleanly in the page DOM.
- Live push-to-talk always-on-top overlay (Fix 2) and multi-step form discovery/review with CDP tab attach (Fix 3) are intentionally deferred to Fix 2 and Fix 3.
