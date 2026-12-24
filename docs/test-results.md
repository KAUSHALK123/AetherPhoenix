# 9-Level Live Overlay Suite Results (`docs/test-results.md`)

Executed via live `OverlayAPIService` (`/goal`, `/control`, `/confirm`, `/ws`) -> `LLMPlanner` -> `BrowserAdapter` (real Chromium) using `.env` (`LLM_PROVIDER=groq`).

| level | prompt | result | latency | pointer visible | note |
|---|---|---|---|---|---|
| 1 | Open YouTube. | PASS | 1.89s | yes (`#open Navigate to YouTube`, ripple=0) | Live `https://www.youtube.com/` loaded cleanly |
| 1 | Search for machine learning. | PASS | 4.59s | yes (`#press Initiate search`, ripple=2) | Landed on `https://www.youtube.com/results?search_query=machine+learning` |
| 1 | Click the first video. | BLOCKED | 1.06s | n/a | `HTTP Error 429: Too Many Requests` (Groq free-tier daily quota exhausted on `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`; `safeguard-20b` at 2000 TPM) |
| 1 | Pause the video. Then play it. | BLOCKED | 3.16s | n/a | `HTTP Error 429: Too Many Requests` (Groq quota exhausted) |
| 1 | Go back. | BLOCKED | 2.45s | n/a | `HTTP Error 429: Too Many Requests` (Groq quota exhausted; prior run passed in `5.62s` with `#go_back` visible) |
| 2–9 | All remaining 34 prompts (Levels 2–9) | BLOCKED | - | - | Not run because Groq free-tier API quota is exhausted (`OPENROUTER_API_KEY` empty, no local Ollama running) |
