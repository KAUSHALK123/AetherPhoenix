# 03_DEVIATION_LOG.md — Deviations & Fix Round Log

Comparison between the accepted paper (`main_original.tex` / `main_original.pdf`) and the Fix-Round deliverables `01_paper/main.tex` and `01_paper/main_short.tex`.

---

## 1. Previous Stage B Deviations (Summary)
- Switched `IEEEtran` to `a4paper`; rewrote Abstract in plain words (`75 of 75`, `50 of 50`, `75 of 125`, `11.99 milliseconds`); reconciled latencies to `summary.csv` / `step0_latencies.json` (`T_R = 11.99 ms`, `T_rec = 12.00 ms`, `Real FS = 1.89 ms`, `T_no_rec = 0.0007 ms`, backoff sleep `1010.50 ms`); aligned taxonomy enums (`Permission/Policy`, `Unmapped/Unknown`); replaced recovery on/off with Naive Retry and Fail-Fast baselines with Wilson 95% CIs; moved `dag.replanned` to Future Work; added classic fault-tolerance RW, 300-workflow concurrency test, 25 adversarial commands, S2–S4, Playwright case study (Table IV), and Coverage Scope statement.

---

## 2. Fix Round Changes (Items A1–D14)

| Item | Change Description | Rationale / Status |
| :--- | :--- | :--- |
| **A1** | Reordered all 20 `\bibitem` entries to exact first-citation order (`[1] bajoria2026` .. `[20] wu2025`); updated `REPLY_DRAFT_FINAL.txt`. | Verified `Cite order == Bib order` (`True`). |
| **A2** | Updated `bajoria2026` (`[1]`) to Crossref-verified DOI `10.1007/s12559-026-10619-1`, vol. 18, art. 103 (7 authors). | Crossref HTTP 200 verified. |
| **A3** | Resolved `garcia2026` (`[18]`, `10.1016/j.infsof.2026.108077`): Crossref title `"Test automation with selenium: A survey"`, 4 authors (`Boni García, Filippo Ricca, Maurizio Leotta, Mario Munoz-Organero`). **Left accepted PDF text unchanged** pending user decision. | Awaiting user choice. |
| **A4** | Verified author counts via Crossref/arXiv: `patel2026a` (6), `wang2026` (6), `ju2025` (12), `guo2026` (9), `anupam2025` (6), `bajoria2026` (7) keep `et al.`; `babu2026` (2), `lee2026` (1), `patel2026b` (5) list all authors. | IEEE `< 6` rule satisfied (except `garcia2026` per A3). |
| **A5** | Verified Gray & Siewiorek 1991 (`10.1109/2.84898`) and Nygard 2018 abstracts; reworded to `"surveys"` (Gray & Siewiorek) and `"describes"` (Nygard). | Accurate source attribution. |
| **B6** | Removed `\def\UrlFont{\tiny...}`, custom `\textfloatsep`, `\floatsep`, `\intextsep`, caption-skip lines; removed lone subsection heading `Related Work and Differentiation`; removed file/line refs in Sec. V.E (described intervals in words). | Template & formatting compliance. |
| **B7** | Replaced `"industrial case study"` -> `"case study"`; `"real Playwright error strings"` -> `"error messages in Playwright's documented format"`; removed `"zero safety violations"` and `"significant advantage"`; replaced concurrency confirmation with `"no state-clobbering or signature-collision events were observed in 300 workflows"`; expanded abbreviations in Table I; labeled Naive Retry / Fail-Fast columns in Table II `"Recovery rate"`. | Neutral, precise wording. |
| **B8** | Sec. V.G: changed locked file, unreachable browser port, read-only directory, disk full, and malformed JSON to `"0/10 recovered (rejected)"`; added conservative false rejection sentence + Limitation 5; added log-verified explanation comparing S2 `real_unreachable_browser_port` (`BrowserExtensionAdapter` -> `PERMISSION`, 0/10 rejected) vs S4 `network_connection_refused` (`ConnectionRefusedError` -> `NETWORK` 0.85, 10/10 recovered). | Verified in `checkpoint7_results.json`. |
| **B9** | Added disclosures: (a) Tool/Adapter signature registration followed 0/25 observation (development result); (b) 25 adversarial commands are developer-written, not an independent set; (c) missing-folder automatic diagnosis clarification; reworded LLM baseline gap to `"not conducted in this study"`; named both case-study scenarios in Conclusion. | Transparency & scope precision. |
| **C10–C13** | Evidence checks completed (see `FINAL_STATUS.md`). | Read-only verification. |
| **D14** | Created `01_paper/main_short.tex` (337 lines vs 368 in `main.tex`) applying Cuts 1–5 (shortened worked examples, compressed S2–S4, deleted case-study paragraph keeping Table IV, folded Table III into text, shortened classic FT RW). | Overleaf $\le 6$-page fallback (`NOT RUN` locally). |
