# NQCOMP2027_756_FINAL — Camera-Ready Package Index & Status

**Conference:** NQCOMP 2027 (IEEE PDF eXpress ID: `73170X`)  
**Paper ID:** `756`  
**Title:** *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*  
**Final `01_paper/main.tex` SHA-256:** `79ff34118aa9a91729530df258b71a84886a7df0c6ac20fc3770e9315479b32d`  
**Final `01_paper/main_highlighted.tex` SHA-256:** `424ab606e3b63f4dd01f230148adbaa97bcb0e999657f28b1a465b6b006ae448`

---

## Directory Index
- `00_reports/` — `00_INVENTORY.md`, `01_REVIEWER_MATRIX.md`, `02_COMPLIANCE_CHECKLIST.md`, `03_DEVIATION_LOG.md`
- `01_paper/` — Final `main.tex`, `main_highlighted.tex`, `IEEEtran.cls`, `extracted_figures/fig_p2__Im1.png`, `CHANGES.md`, `QUESTIONS.md`, `REPO_LINK_SENTENCE.md`
- `02_reply_to_reviewers/` — `REPLY_DRAFT.md` (structured for `NQCOMP_Reply_to_reviewers.docx`)
- `03_evidence/` — `summary.csv`, `step0_latencies.json`, `checkpoint6_results.json`, `checkpoint7_results.json`, `case_study_results.json`, `worked_examples.md`, `raw/*.json`, `README_REPRODUCE.md`
- `04_checks/` — `STAGE_C_CHECKS.md` (automated source, duplicate, stock-phrase, and secret scans)
- `05_archive/` — `accepted_main_original.pdf`, `accepted_main_original.tex`, `pre_stage_b_main.pdf`, `main_before_final.pdf`, `pre_stage_b_main_highlighted.pdf`
- `06_MANUAL_STEPS.md` — Ordered checklist for Overleaf, IEEE PDF eXpress, eCF copyright, and CMT upload
- `07_PUBLISH_STEPS.md` — Ordered git commands to publish `REPO_SNAPSHOT/`
- `REPO_SNAPSHOT/` — Clean `git archive` snapshot from `paper-freeze-v4` (no history, scrubbed paths, `README_REPRODUCE.md`, `LICENSE_OPTIONS.md`)

---

## Stage C Verification Status

| Check Item | Status | Notes |
| :--- | :---: | :--- |
| **A4 Document Class (`a4paper`)** | **PASS** | Set in `01_paper/main.tex` & `main_highlighted.tex` |
| **Abstract Plain-Text & Word Count** | **PASS** | 180 words; no math, symbols, `%`, or CIs; 75/75, 50/50, 75/125 side by side |
| **Joined `non` Prefix (`non-` scan)** | **PASS** | 0 occurrences of `non-` |
| **Equation, `et al.`, `data`, Unit & Decimal Rules** | **PASS** | 0 violations |
| **Placeholders (`TODO`, `TBD`, `ASK ME`)** | **PASS** | 0 occurrences |
| **References (`< 6` authors & sentence case)** | **PASS** *(2 open)* | Fixed `patel2026b`, `garcia2026`, and all titles; `bajoria2026` DOI & `wang2026` authors awaiting author confirmation |
| **Number Traceability to `summary.csv`** | **PASS** | All numbers in `main.tex` trace to `03_evidence/` |
| **Duplicate-Sentence Scan** | **PASS (1 note)** | 1 repeated EventBus sentence between Sec. I and Sec. IV.A |
| **Stock-Phrase Scan** | **PASS** | 1 occurrence (`"in this paper, we present"`) |
| **Secret / PII / Path Scrub (`REPO_SNAPSHOT`)** | **PASS** | 0 real keys in snapshot or history; 9 files scrubbed to `<USER>`/`<WORKSPACE>`; `aether_phoenix.db` removed |
| **LaTeX PDF Compilation (Overleaf)** | **NOT RUN** | No local LaTeX compiler (`pdflatex`/`tectonic` not installed) |
| **Final PDF Page Count ($\le 6$)** | **NOT RUN** | Pending Overleaf A4 compile |
| **Final PDF Page Size (A4)** | **NOT RUN** | Pending Overleaf A4 compile |
| **Final PDF Fonts Embedded (`pdffonts`)** | **NOT RUN** | `pdffonts` not installed; validate in IEEE PDF eXpress (`73170X`) |
| **Final PDF File Size (< 5 MB)** | **NOT RUN** | Pending Overleaf A4 compile |
| **Similarity (< 20%) & AI Content (< 20%)** | **NOT RUN** | External institutional/portal check required |
