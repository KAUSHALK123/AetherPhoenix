# Item Grouping & Confirm Loop Audit (Step 1)

- **(a) Item list & why empty/fragmented:** On YouTube Home (`ytd-rich-item-renderer`), SoM (`vision/som.py`) attaches fragment-level refs (`[71]` avatar, `[72]` title, `[73]` channel, `[74]` menu) instead of grouping cards. `result_items` only matched search-result selectors (`ytd-video-renderer`), leaving Home `result_items` empty or including Sponsored ads as item #1.
- **(b) "Cannot identify..." & unrelated options:** When `ordinal_match` is empty, `LLMSupervisedRunner.run` falls through to `LLMPlanner.predict_next_actions`, which returns `clarifying` with generic LLM-invented options (`"Search for 'top 10 videos'"`) instead of grounded on-screen candidates.
- **(c) Redundant "Open new tab -> Navigate to YouTube":** The planner does not short-circuit when the active tab's domain already matches the target site (`youtube.com`), so it emits `new_tab` + `navigate` again.
