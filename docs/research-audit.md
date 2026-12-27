# Research Audit (Fix 5)

- **Root Causes (`research/pipeline.py` & `api/server.py`):**
  1. `run_research_pipeline` relied on DuckDuckGo HTML scraping (`html.duckduckgo.com/html/`), which can return anti-bot/empty results with no Wikipedia/arXiv API fallback.
  2. When DuckDuckGo returned 0 links, `evidence_list` stayed empty and `synthesize_grounded` returned `"not found in sources"` without trying Wikipedia/arXiv or showing per-stage progress (`"Searching..."`, `"Reading source..."`, `"Verifying claims..."`).
  3. Anti-bot / CAPTCHA pages were not explicitly detected to trigger the human-in-the-loop pause.
