# COMPLIANCE_FINAL.md — NQCOMP 2027 & IEEE Compliance Audit (Post Fix Round)

**Audited Source (`main.tex`):** `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main.tex`  
**SHA-256 (`main.tex`):** `76568709932230B3AC9209D50E5FB48E411FD571FC47823D59244F38DD117030` (366 lines)  
**Audited Source (`main_short.tex`):** `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main_short.tex`  
**SHA-256 (`main_short.tex`):** `D937731FAEE49F919B95A03C8AB1965BB40147D75903A0A0793603AFC3A6DE17` (335 lines)

---

## 1. Template, Layout & PDF Checks

| Check | Status | Evidence / Observation |
| :--- | :---: | :--- |
| **A4 page size (`\documentclass[conference,a4paper]{IEEEtran}`)** | **PASS (Source)** / **NOT RUN (PDF)** | `a4paper` option set in `main.tex` & `main_short.tex` line 1; Overleaf compile needed to verify A4 PDF |
| **No `\def\UrlFont` or custom `\textfloatsep`/`\floatsep`/`\intextsep`/caption-skip** | **PASS** | All custom spacing overrides and `\def\UrlFont{\tiny...}` removed in Fix Round B6 |
| **At most 6 authors** | **PASS** | 5 authors listed |
| **Title, authors, order, affiliations & emails identical to accepted PDF** | **PASS** | Verified identical to `05_archive/accepted_main_original.pdf` (`Ramani G`, `Akshitha V G`, `Kruthin Shanmuk Yadav CG`, `Dhanyashree G V`, `Kaushal K`; AMC Engineering College) |
| **Abstract & Title: plain words, no symbols, math, `%`, or footnotes** | **PASS** | Title clean; Abstract = 0 symbols/math/`%`/footnotes |
| **Keywords present** | **PASS** | `\begin{IEEEkeywords}` present |
| **Two-column IEEE format** | **PASS** | `IEEEtran` conference class |
| **No page numbers, headers, or footers** | **NOT RUN** | Verify after Overleaf A4 compile |
| **Page count $\le 6$ incl. references** | **NOT RUN** | No local LaTeX compiler installed; `main.tex` (366 lines) and `main_short.tex` (335 lines, D14 Cuts 1–5) prepared for Overleaf |
| **Fonts embedded (`pdffonts`) & File size < 5 MB** | **NOT RUN** | No local LaTeX/`pdffonts`; verify via Overleaf + IEEE PDF eXpress (`73170X`) |
| **Similarity (< 20%, single < 3%) & AI content (< 20%)** | **NOT RUN** | External institutional/portal check required |

---

## 2. Style, Grammar, Captions & Number Traceability

| Check | Status | Evidence / Observation |
| :--- | :---: | :--- |
| **Figure captions below; TABLE captions above** | **PASS** | Verified in `main.tex` & `main_short.tex` (`fig:architecture` below; Tables I–IV above) |
| **Equations cited as `(1)`, not `Eq. (1)`** | **PASS** | 0 occurrences of `Eq.` |
| **`nonrecoverable`-style joined prefixes** | **PASS** | 0 occurrences of `non-` |
| **`et al.` with no period after `et`** | **PASS** | 0 occurrences of `et. al` |
| **No placeholders (`ASK ME`, `TODO`, `TBD`, `FIXME`)** | **PASS** | 0 occurrences |
| **No duplicated sentences (>40 chars)** | **PASS** | 0 duplicate sentences |
| **No banned/removed wording (`industrial case study`, `zero safety violations`, `significant advantage`)** | **PASS** | 0 occurrences in both `main.tex` and `main_short.tex` |
| **No leftover old numbers (`1.30`, `1.88`, `0.44`, `3,891`)** | **PASS** | 0 occurrences; `75/75` paired with `75/125` (`60.0%`) |
| **No file/line refs in Sec. V.E** | **PASS** | Interval definitions described in words (Fix Round B6) |
| **Figure 1 (`fig1_pipeline.pdf`) vector PDF check** | **PASS** | Rebuilt as 5-stage vector PDF (`0.75\columnwidth`, no `dag.replanned` / replanning text, spelling verified via PNG preview). |

---

## 3. References Audit (`[1]`–`[20]`)

| Check | Status | Evidence / Observation |
| :--- | :---: | :--- |
| **Numbered in order of first citation** | **PASS** | Verified programmatically: 20 `\cite` keys in first-appearance order == 20 `\bibitem` entries (`Match: True`) in both `main.tex` and `main_short.tex` |
| **All authors listed when < 6; `et al.` only when $\ge 6$** | **PASS (1 open)** | Crossref/arXiv verified: `bajoria2026` (7), `anupam2025` (6), `patel2026a` (6), `wang2026` (6), `ju2025` (12), `guo2026` (9) use `et al.`; `romano2021` (5), `lee2026` (1), `babu2026` (2), `jeong2026` (2), `avizienis2004` (4), `gray1991` (2), `nygard2018` (1), `garciamolina1987` (2), `patel2026b` (5), `bara2026` (3), `wu2025` (4) list all authors. **`garcia2026` (`[18]`, 4 authors on Crossref) kept unchanged until user chooses.** |
| **Sentence-case titles** | **PASS** | All 20 references in sentence case |
| **Each cited & each listed** | **PASS** | 20 `\bibitem`s, 20 unique `\cite` keys, 0 missing, 0 uncited |
| **DOIs or links present** | **PASS** | 19 of 20 have DOI/arXiv/ACL/vendor URLs (`[10]` Nygard is a printed book). `bajoria2026` (`[1]`) updated to Crossref-verified `10.1007/s12559-026-10619-1`, vol. 18, art. 103. |
