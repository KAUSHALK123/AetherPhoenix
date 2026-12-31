# 04_checks/STAGE_C_CHECKS.md — Final Verification & Scans

**Target File:** `01_paper/main.tex` (and `01_paper/main_highlighted.tex`)  
**Snapshot:** `REPO_SNAPSHOT/` (from tag `paper-freeze-v4`, commit `82b5128c4ca513a5200ecda099cf8b9d95c17a18`)

---

## 1. File Hashes (SHA-256)
- `01_paper/main.tex`: `79ff34118aa9a91729530df258b71a84886a7df0c6ac20fc3770e9315479b32d`
- `01_paper/main_highlighted.tex`: `424ab606e3b63f4dd01f230148adbaa97bcb0e999657f28b1a465b6b006ae448`

---

## 2. Automated Source & Snapshot Checks

| Check | Status | Observed Result |
| :--- | :---: | :--- |
| **A4 Document Class (`a4paper`)** | **PASS** | `\documentclass[conference,a4paper]{IEEEtran}` present in `main.tex` and `main_highlighted.tex` |
| **Abstract Word Count & Plain-Text Rule** | **PASS** | **180 words**; `0` math delimiters, subscripts, `%`, or special symbols |
| **Joined `non` Prefix (`non-` scan)** | **PASS** | `0` occurrences of `non-` in `main.tex` (`nonrecoverable`, `Nonrecoverable`, `nonblocking` applied) |
| **Equation Citations (`Eq.` scan)** | **PASS** | `0` occurrences of `Eq.` / `eq.` |
| **`et al.` Period Scan (`et. al`)** | **PASS** | `0` occurrences of `et. al` |
| **`data` Plurality (`data is/was/has/shows`)** | **PASS** | `0` occurrences |
| **Placeholders (`TODO`, `TBD`, `ASK ME`)** | **PASS** | `0` occurrences |
| **Duplicate-Sentence Scan ($\ge 8$ words)** | **WARN (1)** | 1 repeated sentence between Sec. I (L54) and Sec. IV.A (L146): *"Phoenix Agents uses an in-process asynchronous publish--subscribe EventBus for event delivery, while the five recovery stages execute sequentially within the recovery handler."* |
| **Stock-Phrase Scan** | **PASS (1)** | Only 1 occurrence: `"in this paper, we present"` (Abstract, 1×); 0 occurrences of `novel`, `state-of-the-art`, `paves the way`, `revolutionize`, etc. |
| **Post-Scrub Path Scan (`REPO_SNAPSHOT`)** | **PASS** | `0` leftover `C:\Users\<name>` or `D:\PROJECTS\Major` paths in `docs/` or `experiments/` |
| **Secret / API Key Scan (`REPO_SNAPSHOT` + Git History)** | **PASS** | `0` real API keys or `.env` files in `REPO_SNAPSHOT` or git history of `paper-freeze-v4` (only test fixtures in `test_conversation_memory.py` and `test_feedback.py`). `backend/aether_phoenix.db` removed from `REPO_SNAPSHOT`. |
| **LaTeX PDF Compilation (A4)** | **NOT RUN** | No local `pdflatex` / `tectonic` / `xelatex` installed; compile in Overleaf |
| **Final PDF Page Count ($\le 6$ pages)** | **NOT RUN** | Pending Overleaf A4 compile (pre-edit US Letter `main.pdf` was 6 pages) |
| **Final PDF Page Size (A4)** | **NOT RUN** | Pending Overleaf A4 compile |
| **Final PDF Fonts Embedded (`pdffonts`)** | **NOT RUN** | `pdffonts` not installed; validate in IEEE PDF eXpress (`73170X`) |
| **Final PDF File Size (< 5 MB)** | **NOT RUN** | Pending Overleaf compile (pre-edit `main.pdf` was 1.30 MB) |
| **Similarity (< 20%) & AI Content (< 20%)** | **NOT RUN** | Requires external institutional/portal check |
