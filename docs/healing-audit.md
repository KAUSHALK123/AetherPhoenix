# Healing Agent Audit (`docs/healing-audit.md`)
1. **Trigger:** `execute_with_recovery` in `browser_engine/recovery.py` catches `BrowserStepResult(success=False)` and exceptions up to `max_retries=2`.
2. **LLM-planner wiring:** Wired into `LLMSupervisedRunner._run_leaf_browser_task` (`llm_planner/planner.py`), which also runs `replan_after_step` (`max_replans=2`).
3. **Why timeout & "no tab found" didn't heal:** `recovery.py` only retried `dismiss_overlays` + `snapshot()` + `scroll_into_view`; it had no strategy for `TAB_NOT_FOUND` (opening a new tab) or `type` on a URL (rewriting to `navigate`).
4. **Strategies:** `dismiss_overlays`, `re-snapshot`, `scroll_into_view`, and `LLMPlanner.replan_after_step`.
