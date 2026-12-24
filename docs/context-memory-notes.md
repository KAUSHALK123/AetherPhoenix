# Context & Memory Reproduction and Root-Cause Diagnosis (`K-1`)

> Reproduced on branch `feature/llm-planner-overlay-forms` via `tests/context_memory/repro_step1.py` before implementing Step 2–4 fixes.

## 1. Exact Reproduction Sequence
1. Turn 1: `"open YouTube"` -> opens mock YouTube page (`/youtube` containing `<input id="search" aria-label="Search" ...>` and `<button id="search-btn">Search</button>`).
2. Turn 2: `"type something related to ML"` -> dispatched immediately while `/youtube` remains open in `BrowserAdapter.page`.

## 2. Exact Captured Planner Input & Output at Turn 2

```json
{
  "turn1": {
    "ok": true,
    "status": "COMPLETED",
    "url": "http://127.0.0.1:52840/youtube"
  },
  "turn2": {
    "ok": false,
    "status": "CLARIFYING",
    "url": "",
    "clarification": {
      "session_id": "84bff554-311f-448f-a7a4-821b89504aa4",
      "status": "clarifying",
      "reply": "Which website or search box should I type into? I have no active tab or conversation history.",
      "action": "await_user_input",
      "options": ["Current page", "Google search"]
    },
    "page_url_still_open": "http://127.0.0.1:52840/youtube"
  },
  "captured_planner_call_turn2": {
    "user_prompt": "User Goal: type something related to ML",
    "image_path": null,
    "system_prompt_has_scope_resolver": false,
    "active_tab_url_passed_to_planner": false,
    "prior_turns_passed_to_planner": false,
    "interactive_elements_passed_to_planner": false
  }
}
```

## 3. Root Causes Verified in Code
1. **Pre-Plan Blindness (`llm_planner/planner.py`):** `LLMSupervisedRunner.run(goal)` calls `self.planner.plan(goal=goal)` with `context=None` and `perception=None`. When the user follows up on an already-open page (`/youtube`), the planner receives literally `"User Goal: type something related to ML"` with `image_path: null` and **zero** active URL, open tabs, or interactive elements (`Search`).
2. **Stateless Multi-Turn Execution (`api/server.py`):** `OverlayAPIService.start_goal()` creates a fresh `LLMSupervisedRunner(...)` on each prompt with no `ContextManager` carrying prior turns (`"open YouTube"`), recent actions, resolved references (`"it"`, `"there"`, `"related to ML"`), or persistent site preferences.
3. **No Explicit Scope Resolution Contract:** `LLMPlanner`'s system prompt lacks a pre-action scope decision (`in_page` vs `new_tab` vs `same_tab_navigate` vs `ask_user`), so follow-up search/typing commands do not default to `in_page` search on the active tab or concretize vague topics (`"related to ML"`).
