# 02_COMPLIANCE_CHECKLIST.md — NQCOMP 2027 & IEEE Compliance Checklist (Stage A3)

Checked against `main.tex` and `main.pdf` from `paper-freeze-v4` (commit `7c09bcd`), plus NQCOMP 2027 conference rules and Word/IEEE template rules.

---

## 1. Document Layout, PDF & Structural Rules

| Rule | Current Status | Observed Value / Detail | Action Needed in Stage B |
| :--- | :---: | :--- | :--- |
| **Max 6 pages (incl. references)** | **PASS** | `main.pdf` is **6 pages** (inspected via `pypdf`) | Maintain $\le 6$ pages after Stage B edits |
| **Max 6 authors** | **PASS** | **5 authors** listed | None |
| **IEEE two-column template** | **PASS** | `\documentclass[conference]{IEEEtran}` | Keep; add `a4paper` option |
| **Page size = A4 (`210 x 297 mm`)** | **FAIL** | `main.pdf` is **US Letter** (`612.0 x 792.0 pt` = `215.9 x 279.4 mm`) because `IEEEtran` defaults to `letterpaper` | Change line 1 to `\documentclass[conference,a4paper]{IEEEtran}` and recompile |
| **No page numbers, headers, or footers** | **PASS** *(with check)* | `pypdf` text extraction of `main.pdf` pages 1–6 shows no running headers, footers, or page numbers | Verify `\pagestyle{empty}` / `\thispagestyle{empty}` after A4 recompile |
| **Fonts embedded** | **PASS** *(via `pypdf`; `pdffonts` not installed)* | All inspected font resources in `main.pdf` use subset prefixes (e.g., `AKHCZK+LMRoman6-Regular-Identity-H`, `DDIEWW+CMMI9`, `FKPJSN+CMR9`), indicating embedded subsets. `pdffonts` is **NOT FOUND** on this host. | Validate final PDF in **IEEE PDF eXpress** (Conference ID `73170X`) |
| **PDF size under 5 MB** | **PASS** | `main.pdf` = `1,357,888 bytes` (~1.30 MB) | None |
| **Similarity < 20% (single source < 3%); AI content < 20%** | **NOT RUN** | Requires external plagiarism/AI-detection check; local duplicate-sentence & stock-phrase scan will run in Stage B/C | Run external similarity/AI check before CMT upload |

---

## 2. Title, Abstract, Captions, Equations & Style Rules

| Rule | Current Status | Observed Violations in `main.tex` | Action Needed in Stage B |
| :--- | :---: | :--- | :--- |
| **Title & Abstract: NO symbols, special characters, footnotes, or math** | **FAIL** | Title is clean. **Abstract (L42)** contains: `($K_{\text{max}} = 3$)`, `100.0\%`, `60.0\%`. | Rewrite abstract without LaTeX math (`$...$`), subscripts, `=` or `%` signs (e.g., spell out `percent`, `maximum retry budget of three`). |
| **`Fig. 1` style captions below figures** | **PASS** | `IEEEtran` places `\caption{...}` below figure (L107) as `Fig. 1.` | None |
| **`TABLE` captions above tables** | **PASS** | `\caption{...}` is above `\begin{tabular*}` / `\begin{tabularx}` in Tables I, II, III | None |
| **Equations numbered flush right & cited as `(1)`, not `Eq. (1)`** | **PASS** | Equations (1)–(8) are numbered flush right; `0` occurrences of `Eq.` in `main.tex` | None |
| **Joined `non` prefix (`nonrecoverable`, `nondeterministic`, `nonblocking`)** | **FAIL** | `main.tex` has **17** `non-recoverable`, **3** `Non-Recoverable`, and **1** `non-blocking` (L152). (`nondeterminism` on L276 is already joined.) | Replace all `non-recoverable` $\to$ `nonrecoverable`, `Non-Recoverable` $\to$ `Nonrecoverable`, `non-blocking` $\to$ `nonblocking`. |
| **`data` is plural** | **PASS** | `0` occurrences of `data is/was/has/shows` | None |
| **Zero before decimals** | **PASS** | `0` occurrences of `.5`-style decimals without leading zero | None |
| **Space before units** | **PASS** | All `ms`, `s`, `GB` units use `~` or `\,` space | None |
| **`et al.` without period after `et`** | **PASS** | `0` occurrences of `et. al` | None |

---

## 3. Author Block Consistency (vs. Accepted PDF `main_original.pdf`)

| Field | `main_original.pdf` / `main_original.tex` | `main.tex` (`7c09bcd`) | Match? |
| :--- | :--- | :--- | :---: |
| **Title** | `Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation` | Identical | **PASS** |
| **Authors & Order** | Ramani G$^1$, Akshitha V G$^2$, Kruthin Shanmuk Yadav CG$^3$, Dhanyashree G V$^4$, Kaushal K$^5$ | Identical | **PASS** |
| **Affiliation** | Department of Computer Science and Engineering (AI \& ML), AMC Engineering College, Bengaluru, Karnataka, India | Identical | **PASS** |
| **Emails** | `gowrisan.ramani@amceducation.in`, `akshithavg1@gmail.com`, `kruthin008@gmail.com`, `dhanyashreegv206@gmail.com`, `kaushalk123000@gmail.com` | Identical | **PASS** |
| **Layout Note** | Uses IEEEtran `\IEEEauthorblockN` + `\IEEEauthorblockA` (grouped 5-author block, not 5 separate columns). User will confirm against NQCOMP Word template / CMT. | — | Report only |

---

## 4. References Audit (Author Count `< 6` Rule & Sentence-Case Titles)

| Bibkey | Current Authors in `main.tex` | Verified Source Author Count & Names | Title Case Check & DOI/URL Status |
| :--- | :--- | :--- | :--- |
| `bajoria2026` | `S.~Bajoria et al.` | **7 authors** (Sparsh Bajoria, Shreyanshu Ranjan, M. Adhitya, Vineet Suri, Vikas Hassija, Vinay Chamola, Amir Hussain) — `et al.` **OK** | Title is **Title Case** (needs sentence case). **DOI Warning:** `main.tex` has `10.1007/s12559-026-10368-2`, while web search returned `10.1007/s12559-026-10619-1` — verify before Stage B! |
| `babu2026` | `R.~S.~Babu and A.~Agrawal` | **2 authors** (Rahul Suresh Babu, Adarsh Agrawal) — **OK** | Title is **Title Case** (needs sentence case). arXiv:2606.01416 verified. |
| `jeong2026` | `C.~Jeong and Y.~Shin` | **2 authors** (Cheonsu Jeong, Younggun Shin) — **OK** | Title is **Title Case** (needs sentence case). arXiv:2605.06737 verified. |
| `avizienis2004` | `A.~Avi\v{z}ienis, J.-C.~Laprie, B.~Randell, and C.~Landwehr` | **4 authors** — **OK** | Title is **Title Case** (needs sentence case). DOI verified. |
| `gray1991` | `J.~Gray and D.~P.~Siewiorek` | **2 authors** — **OK** | Title is **Title Case** (needs sentence case). DOI verified. |
| `nygard2018` | `M.~T.~Nygard` | **1 author** — **OK** | Book title (italicized); no DOI (book). |
| `garciamolina1987` | `H.~Garcia-Molina and K.~Salem` | **2 authors** — **OK** | Title `Sagas` — **OK**. DOI verified. |
| `patel2026a` | `T.~P.~Patel et al.` | **6 authors** (Tejas Pravinbhai Patel, Amit Kumar Padhy, Sandeep Shivam, Viswanathan Ranganathan, Arun Kumar Elengovan, Deepak Kole) — `et al.` **OK** | Title is **Title Case** (needs sentence case). DOI verified. |
| `patel2026b` | `T.~P.~Patel et al.` | **FAIL — 5 authors** (< 6): Tejas Pravinbhai Patel, Arun Kumar Elengovan, Viswanathan Ranganathan, Milan Parikh, Deepak Kole | Must list all 5 authors! Title is **Title Case** (needs sentence case). |
| `wang2026` | `F.~Wang et al.` | **UNVERIFIED author count** (IEEE CNML 2026, `10.1109/CNML68938.2026.11453032`; search confirmed *RoleFix* paper but not full author count) | Title is **Title Case** (needs sentence case). **Report to user / verify on IEEE Xplore.** |
| `ju2025` | `T.~Ju et al.` | **12 authors** ($\ge 6$) — `et al.` **OK** | Title is **Title Case** (needs sentence case). arXiv:2502.15153 verified. |
| `guo2026` | `X.~Guo et al.` | **9 authors** ($\ge 6$) — `et al.` **OK** | Title is **Title Case** (needs sentence case). arXiv:2601.16489 verified. |
| `bara2026` | `A.~Bara, G.~Dobri\c{t}a, and S.-V.~Oprea` | **3 authors** — **OK** | Sentence case (`Think it, Run it: Autonomous machine learning...` — lowercase `run` optional). |
| `garcia2026` | `B.~Garc\'{\i}a et al.` | **FAIL — 4 authors** (< 6): Boni García, Filippo Ricca, Maurizio Leotta, Mario Muñoz Organero | Must list all 4 authors! Also verify exact title (`Test automation with Selenium: A survey` vs `A survey on Selenium usage...`). |
| `nguyen2025` | `D.~Nguyen et al.` | **30 authors** ($\ge 6$) — `et al.` **OK** | Title `GUI Agents: A Survey` — needs sentence case (`GUI agents: A survey`). |
| `wu2025` | `Q.~Wu, P.~Gao, W.~Liu, and J.~Luan` | **4 authors** — **OK** | Title is **Title Case** (needs sentence case). ACL Anthology URL verified. |
