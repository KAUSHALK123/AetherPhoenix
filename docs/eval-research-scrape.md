# Research, Scraping & Comparison Evaluation (`docs/eval-research-scrape.md`)

| Capability | Benchmark / Fixture | Result | Notes |
|---|---|---|---|
| **Cap 4: Grounding Guard** | `tests/grounding/test_grounding_guard.py` | **2/2 PASS** | Fabricated number (`999`) & invalid `evidence_id` (`99`) rejected; empty evidence → `"not found in sources"` |
| **Cap 1: Multi-Source Research** | `research/pipeline.py` (DDG + main-text + `workspace/research/*.md`) | **Implemented** | Max 5 sources, 20s/page, 90s total budget; skips failed URLs cleanly |
| **Cap 2: Structured Scraper** | `tests/eval/test_research_scrape_compare.py` (`product_pod` fixture) | **1/1 PASS (3/3 rows)** | `100%` precision/recall on fixture; CSV + JSON exported; `robots.txt` checked |
| **Cap 3: Constraint Comparator** | `tests/eval/test_research_scrape_compare.py` (`max_price=30`, `min_rating=4.0`) | **2/2 PASS** | Deterministic ranking (`Book Gamma` £12.50 → `Book Alpha` £19.99); `null` kept as `"not found"` |

- **Models:** Groq `qwen/qwen3.8-27b` (main) + `openai/gpt-oss-20b` (fast) or local Ollama `qwen2.5:3b`.
