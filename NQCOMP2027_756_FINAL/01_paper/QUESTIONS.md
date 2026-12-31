# QUESTIONS.md: Open Items & Author Decisions

This document captures items requiring final author confirmation for camera-ready submission (NQCOMP 2027, Paper ID 756).

---

### 1. Public Repository URL (R2-3)
- **Current Status:** `REPO_SNAPSHOT/` has been prepared from tag `paper-freeze-v4`. No placeholder URL was inserted into `main.tex`.
- **Action Required:** After pushing `REPO_SNAPSHOT/` (see `07_PUBLISH_STEPS.md`), supply the exact GitHub URL so the sentence in `01_paper/REPO_LINK_SENTENCE.md` can be inserted into Section V.A.

---

### 2. Bibliography Verifications (`bajoria2026` and `wang2026`)
- **`bajoria2026` DOI Discrepancy:**
  - `10.1007/s12559-026-10368-2` (currently in `main.tex`): Crossref API returned **HTTP 404 Not Found**.
  - `10.1007/s12559-026-10619-1`: Crossref API returned **Year: 2026**, **Title:** *From Language Models to Agentic AI: A Survey of Autonomous, Action-Enabled, and Collaborative LLM Agents*, **Authors (7):** Sparsh Bajoria, Shreyanshu Ranjan, Adhitya M, Vineet Suri, Vikas Hassija, Vinay Chamola, Amir Hussain.
  - **Action Required:** Confirm whether to update the DOI in `main.tex` to `10.1007/s12559-026-10619-1`.
- **`wang2026` Author Count:**
  - Currently `F.~Wang et al.` (`10.1109/CNML68938.2026.11453032`, *Detecting and repairing role drift in multi-agent collaboration with lightweight protocols*, Proc. CNML 2026). Full author count could not be verified automatically.
  - **Action Required:** Supply the exact author list if fewer than six authors.

---

### 3. Overleaf A4 6-Page Fit Verification
- **Current Status:** The Local Server Playwright Case Study (paragraph + Table IV), sourced browser-failure introduction paragraph (`[17]`–`[20]`), and Coverage Scope statement are now included in `01_paper/main.tex`, with repeated numbers trimmed in Contributions, Related Work, and Conclusion.
- **Action Required:** Compile `UPLOAD_READY/NQCOMP2027_756_source.zip` in Overleaf with `a4paper` and confirm the PDF is strictly $\le 6$ pages. If it slightly overflows onto Page 7, trim secondary wording in Section II.A (`Related Work`) first without removing any reviewer-required statement or Table IV.

---

### 4. Author Block & Correspondence
- **Current Status:** Identical to `main_original.pdf` (5 authors, AMC Engineering College, 5 emails). Confirm against CMT and the NQCOMP Word template layout.
