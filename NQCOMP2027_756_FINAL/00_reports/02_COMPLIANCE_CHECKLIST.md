# 02_COMPLIANCE_CHECKLIST.md — Updated Compliance Checklist (Post-Stage B / Stage C)

Checked against `01_paper/main.tex` (SHA-256: `79ff34118aa9a91729530df258b71a84886a7df0c6ac20fc3770e9315479b32d`).

---

## 1. Document Layout, PDF & Structural Rules

| Rule | Status | Detail |
| :--- | :---: | :--- |
| **IEEE two-column A4 (`a4paper`)** | **PASS (Source)** / **NOT RUN (PDF)** | `\documentclass[conference,a4paper]{IEEEtran}` applied in `main.tex` & `main_highlighted.tex`; Overleaf A4 compile pending |
| **Max 6 pages (incl. references)** | **NOT RUN** | Pre-edit US Letter `main.pdf` was 6 pages; verify $\le 6$ pages after Overleaf A4 compile |
| **No page numbers, headers, or footers** | **NOT RUN** | Pre-edit `main.pdf` had none; verify after Overleaf A4 compile |
| **Fonts embedded (`pdffonts`)** | **NOT RUN** | `pdffonts` not installed; verify via IEEE PDF eXpress (`73170X`) |
| **PDF size < 5 MB** | **NOT RUN** | Pre-edit `main.pdf` was 1.30 MB; verify after Overleaf A4 compile |
| **Similarity < 20% (single < 3%); AI < 20%** | **NOT RUN** | Requires external plagiarism/AI-content check |

---

## 2. Title, Abstract, Captions, Equations & Style Rules

| Rule | Status | Detail |
| :--- | :---: | :--- |
| **Title & Abstract: NO math, symbols, `%`, CIs, or footnotes** | **PASS** | Abstract rewritten in plain words (180 words); states 75 of 75 (one hundred percent), 50 of 50 (one hundred percent), and 75 of 125 (sixty percent) side by side |
| **Joined `non` prefix (`nonrecoverable`, `nonblocking`)** | **PASS** | All 21 hyphenated `non-` occurrences in `main.tex` and `main_highlighted.tex` joined |
| **`Fig. 1` below figure; `TABLE` above tables** | **PASS** | Verified in `main.tex` |
| **Equations numbered flush right & cited as `(1)`** | **PASS** | `0` occurrences of `Eq.` |
| **`data` plural; zero before decimals; space before units; `et al.`** | **PASS** | Verified via automated regex scan (`0` violations) |
| **No placeholders (`TODO`, `TBD`, `ASK ME`)** | **PASS** | `0` occurrences |

---

## 3. Author Block (Compare Against CMT)

Identical to `main_original.pdf` (accepted PDF):
- **Title:** `Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation`
- **Authors & Order (5):**
  1. `Ramani G` — `gowrisan.ramani@amceducation.in`
  2. `Akshitha V G` — `akshithavg1@gmail.com`
  3. `Kruthin Shanmuk Yadav CG` — `kruthin008@gmail.com`
  4. `Dhanyashree G V` — `dhanyashreegv206@gmail.com`
  5. `Kaushal K` — `kaushalk123000@gmail.com`
- **Affiliation:** `Department of Computer Science and Engineering (AI & ML), AMC Engineering College, Bengaluru, Karnataka, India`
- **Layout:** Grouped `\IEEEauthorblockN` + `\IEEEauthorblockA` (kept unchanged per Rule 4).

---

## 4. References Audit

| Rule / Bibkey | Status | Detail |
| :--- | :---: | :--- |
| **Sentence-case titles (all 20 refs)** | **PASS** | Converted all article/proceedings titles (including new `[17]`–`[20]`) to sentence case while preserving proper nouns & acronyms (`LLM`, `GUI`, `UI`, `ACL`, `EvoConfig`, `BacktrackAgent`, `BrowserArena`, `Selenium`, `API`, `AI`, `MPC`) |
| **`romano2021` (`[17]`, < 6 authors)** | **PASS** | All 5 authors listed (`A.~Romano, Z.~Song, S.~Grandhi, W.~Yang, and W.~Wang`) |
| **`lee2026` (`[18]`, 1 author)** | **PASS** | `H.~Lee` |
| **`anupam2025` (`[19]`, $\ge 6$ authors)** | **PASS** | 6 authors verified on arXiv (`S.~Anupam et al.` allowed) |
| **`mollie2026` (`[20]`, vendor doc)** | **PASS** | Cited as web resource with accessed date (`Dec. 6, 2026`) |
| **`patel2026b` (< 6 authors)** | **PASS** | Expanded to all 5 authors: `T.~P.~Patel, A.~K.~Elengovan, V.~Ranganathan, M.~Parikh, and D.~Kole` |
| **`garcia2026` (< 6 authors)** | **PASS** | Expanded to all 4 authors: `B.~Garc\'{\i}a, F.~Ricca, M.~Leotta, and M.~M.~Organero`, title updated to `Test automation with Selenium: A survey` |
| **`wang2026` (Author count)** | **OPEN (Unchanged)** | Kept `F.~Wang et al.` unchanged pending author-supplied full author list |
| **`bajoria2026` (DOI choice)** | **OPEN (Unchanged)** | Kept `10.1007/s12559-026-10368-2` (404 on Crossref) unchanged pending author choice vs `10.1007/s12559-026-10619-1` (Crossref: 2026, 7 authors, *From Language Models to Agentic AI: A Survey of Autonomous, Action-Enabled, and Collaborative LLM Agents*) |
