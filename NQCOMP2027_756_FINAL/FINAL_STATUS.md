# FINAL_STATUS.md — NQCOMP 2027 Camera-Ready Final Status (Paper ID 756)

**FINAL `main.tex`:** `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main.tex`  
**FINAL `main.tex` SHA-256:** `3a8ea6443266d1bb795717ac75d8aa22a9f95c116fcf13846a416e66e7288b9d`  
**Deadline:** CMT closes **12 Dec 2026** (opens **9 Dec 2026**) | **IEEE PDF eXpress ID:** `73170X`

---

## 1. Master Check Table (`PASS` / `FAIL` / `NOT RUN`)

| Check Item | Status | Notes / Evidence |
| :--- | :---: | :--- |
| **A4 Option (`a4paper`) in LaTeX** | **PASS** | `\documentclass[conference,a4paper]{IEEEtran}` in `main.tex` |
| **Max 6 Authors & Author Block Match** | **PASS** | 5 authors; identical to `accepted_main_original.pdf` |
| **Title & Abstract Plain Words (No Math/Symbols/`%`)** | **PASS** | Title clean; Abstract = 180 words, 0 symbols/math/`%`, side-by-side rates |
| **Keywords & Two-Column IEEE Format** | **PASS** | `\begin{IEEEkeywords}` & `IEEEtran` |
| **Captions, Equations `(1)`, `nonrecoverable`, `data` Plural, Units, Zeros, `et al.`** | **PASS** | 0 violations across all automated regex scans |
| **No Placeholders (`ASK ME`, `TODO`, `TBD`)** | **PASS** | 0 occurrences |
| **No Duplicated Sentences** | **PASS** | 0 duplicate sentences ($\ge 8$ words) |
| **No Leftover Old Numbers (`1.30`, `1.88`, `0.44`, `3,891`)** | **PASS** | 0 occurrences |
| **All Numbers Traceable to Result Files / Cited Sources** | **PASS** | Traces to `summary.csv`, `step0_latencies.json`, `checkpoint7_results.json`, `case_study_results.json`, `[16]`–`[20]` |
| **Sentence-Case Reference Titles & `< 6` Authors** | **PASS** *(1 open)* | Fixed `patel2026b`, `garcia2026`, `romano2021`, `lee2026`; `wang2026` open |
| **Every `\cite` Listed & Every `\bibitem` Cited** | **PASS** | 20 `\bibitem`s, 20 unique `\cite`s |
| **References Numbered in Order of First Citation** | **FAIL** | `[17]`–`[20]` are cited in Sec. I before `[2]` (`babu2026`) because `[1]`–`[16]` were kept unrenumbered. Needs author approval to reorder. |
| **Stock Phrases** | **PASS (1 pre-existing)** | 0 in new edits; `robust` 1× & `in this paper, we present` 1× in unchanged Abstract |
| **`UPLOAD_READY/` Contents Complete** | **PASS** | `NQCOMP2027_756_source.zip` (clean, no highlighted/notes), `README_UPLOAD.md`, `REPLY_DRAFT.md` |
| **Overleaf Compile (A4 PDF)** | **NOT RUN** | No local LaTeX compiler (`pdflatex`/`tectonic` not installed) |
| **Final PDF Page Count ($\le 6$), Page Size (A4), No Headers/Footers** | **NOT RUN** | Pending Overleaf compile |
| **Final PDF Fonts Embedded (`pdffonts`) & Size (< 5 MB)** | **NOT RUN** | Pending Overleaf + IEEE PDF eXpress (`73170X`) |
| **Similarity (< 20%, single < 3%) & AI Content (< 20%)** | **NOT RUN** | External portal/institutional check required |

---

## 2. Blockers
1. **No Local LaTeX Compiler:** You must compile `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\UPLOAD_READY\NQCOMP2027_756_source.zip` in **Overleaf** to produce the A4 PDF and verify $\le 6$ pages, then validate in **IEEE PDF eXpress (`73170X`)**.
2. **Missing Portal Template Files (`reviews_NQCOMP.txt`, `NQCOMP_Reply_to_reviewers.docx`):** Copy replies from `UPLOAD_READY\REPLY_DRAFT.md` into your official `.docx` reply form before CMT upload.
3. **External Similarity & AI Checks:** Must be run via your institutional/conference checker before CMT upload.

---

## 3. Decisions You Must Make (Before Final Overleaf Compile)
1. **Reference Citation Order (`FAIL` above):** Approve reordering `\bibitem`s `[2]`–`[20]` in `main.tex` so `[1]`–`[20]` match order of first citation (currently `[17]`–`[20]` appear in Sec. I before `[2]`).
2. **`bajoria2026` DOI:** Confirm whether to keep `10.1007/s12559-026-10368-2` (404 on Crossref) or switch to `10.1007/s12559-026-10619-1` (verified on Crossref).
3. **`wang2026` Author List:** Supply full author list for `10.1109/CNML68938.2026.11453032` if fewer than 6 authors.
4. **Public Repository URL (`R2-3`):** Once `REPO_SNAPSHOT/` is pushed to GitHub, supply the URL to insert the sentence from `01_paper\REPO_LINK_SENTENCE.md` into Section V.A.
5. **6-Page Fit After Overleaf A4 Compile:** If Overleaf compiles to 7 pages, approve which secondary wording in Section II.A (`Related Work`) to trim.

---

## 4. Absolute Paths of Every File You Need
- **Upload Bundle (`UPLOAD_READY`):**
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\UPLOAD_READY\NQCOMP2027_756_source.zip`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\UPLOAD_READY\README_UPLOAD.md`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\UPLOAD_READY\REPLY_DRAFT.md`
- **Paper Sources & Figures (`01_paper`):**
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main.tex` (FINAL, SHA-256: `3a8ea6443266d1bb795717ac75d8aa22a9f95c116fcf13846a416e66e7288b9d`)
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main_highlighted.tex`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\extracted_figures`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\QUESTIONS.md`
- **Reports (`00_reports`):**
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\00_reports\REVIEWER_MATRIX_FINAL.md`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\00_reports\COMPLIANCE_FINAL.md`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\00_reports\03_DEVIATION_LOG.md`
- **Evidence (`03_evidence`):**
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\03_evidence\summary.csv`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\03_evidence\case_study_results.json`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\03_evidence\REAL_FAILURE_COVERAGE.md`
- **Archived PDFs (`05_archive`):**
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\05_archive\accepted_main_original.pdf`
  - `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\05_archive\pre_stage_b_main.pdf`
