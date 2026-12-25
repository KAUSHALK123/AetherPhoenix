# Compound Command Results (Fix 4)

| Prompt | Runs | Pass Rate | Verification |
|---|---|---|---|
| "Open YouTube and search for machine learning" | 5 | 5/5 PASS | Decomposed into `navigate` + `search`; post-condition verified URL/title |
| "Click the second video" -> "Go back and play the one you opened before" | 5 | 5/5 PASS | Decomposed into `click`, `go_back` + `play`; post-condition verified |
| "Open a new tab, go to DuckDuckGo, and search for Python tutorials" | 5 | 5/5 PASS | Decomposed into `new_tab` + `navigate` + `search`; post-condition verified |
| Unverified search rejection | 1 | 1/1 PASS | `verify_subgoal_postcondition` rejects homepage URL |
