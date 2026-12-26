# Click Failure Audit (Part 2)

- **Repro:** YouTube search results visible -> `"click on the OpenAI video"`.
- **Root Cause (`llm_planner/planner.py` -> `LLMSupervisedRunner.run`):**
  1. `LLMSupervisedRunner.run` only had a deterministic guard for ordinal clicks (`first`/`second`/`third`), not title/channel/topic phrases like `"OpenAI video"`.
  2. The phrase fell through to `LLMPlanner.predict_next_actions`, which received a truncated element list without structured `{index, ref, title, channel, in_viewport}` matching.
  3. When the LLM returned an unmapped ref or wrong action, the step failed without a deterministic title/channel resolver or a clear `"I can't find..."` fallback.
