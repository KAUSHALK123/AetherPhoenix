# 06_MANUAL_STEPS.md — Camera-Ready Submission Checklist (Author Actions)

**Paper:** NQCOMP 2027, Paper ID `756`  
**IEEE PDF eXpress Conference ID:** `73170X`  
**CMT Window:** Opens **9 Dec 2026** | Due **12 Dec 2026**

---

## Step-by-Step Order of Operations

1. **Publish `REPO_SNAPSHOT/` (Optional before compile, required if adding URL to paper):**
   - Follow `07_PUBLISH_STEPS.md` to create the new GitHub repository and push `REPO_SNAPSHOT/`.
   - Choose a license (see `07_PUBLISH_STEPS.md` / `REPO_SNAPSHOT/LICENSE_OPTIONS.md`).
   - Once you have the URL, insert the sentence from `01_paper/REPO_LINK_SENTENCE.md` into `01_paper/main.tex` (Section V.A).

2. **Resolve the Two Open Bibliography Items in `01_paper/QUESTIONS.md`:**
   - Confirm whether `bajoria2026` DOI should be updated from `10.1007/s12559-026-10368-2` (404 on Crossref) to `10.1007/s12559-026-10619-1`.
   - Supply the full author list for `wang2026` (`10.1109/CNML68938.2026.11453032`) if fewer than 6 authors.

3. **Compile in Overleaf (A4 Fit & Font Check):**
   - Upload `01_paper/main.tex`, `01_paper/IEEEtran.cls`, and `01_paper/extracted_figures/fig_p2__Im1.png` to Overleaf.
   - Compile with `pdfLaTeX` (or `XeLaTeX` / `TeX Live`).
   - Verify:
     - **Page count:** Strictly $\le 6$ pages including references.
     - **Page size:** **A4** (`210 x 297 mm` / `595.28 x 841.89 pt`).
     - **No page numbers, headers, or footers.**
     - **Optional Case Study (`01_paper/QUESTIONS.md` §3):** Only if space remains on Page 6 within 6 pages, paste the Playwright case study text & table into Section V.G and re-verify 6 pages.
   - Download the compiled PDF and save it locally.

4. **Check Similarity & AI Content:**
   - Run the compiled PDF through your institution's plagiarism/similarity and AI-content checker.
   - Confirm **Similarity < 20%** (single source **< 3%**) and **AI content < 20%**.

5. **Validate in IEEE PDF eXpress (`73170X`):**
   - Log in to IEEE PDF eXpress using Conference ID **`73170X`**.
   - Upload the compiled PDF (or LaTeX source bundle) for IEEE Xplore-compliant PDF generation/validation (checks embedded fonts, A4 layout, no encryption).
   - Download the IEEE PDF eXpress-validated PDF and rename it **`NQCOMP2027_756.pdf`** (must be **< 5 MB**).

6. **Prepare Final Reply-to-Reviewers Document:**
   - Copy the replies from `02_reply_to_reviewers/REPLY_DRAFT.md` into your official `NQCOMP_Reply_to_reviewers.docx` template.

7. **Upload to CMT (9 Dec – 12 Dec 2026):**
   - Log in to CMT for NQCOMP 2027.
   - Confirm author names, order, affiliations, and emails in CMT match `main.tex` / `main_original.pdf` exactly.
   - Upload **`NQCOMP2027_756.pdf`** as the camera-ready paper.
   - Complete the **IEEE eCF Copyright Form** (via the link in CMT) and upload the signed copyright receipt/form to CMT.
   - Upload/submit the **Reply-to-Reviewers** form.
   - Complete **conference registration** before the deadline.
