# 00_INVENTORY.md — Workspace & Paper Asset Inventory (Stage A1)

**Target Venue:** NQCOMP 2027 (Conference ID: `73170X`, Paper ID: `756`)  
**Paper Title:** *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*  
**Active Working Branch:** `fix/ppt-research-vision` (does **not** have the paper/benchmark files checked out; they reside in git tag `paper-freeze-v4` / branch `experiments/case-study-v4` / `develop`)  
**Untracked Local Copies:** `experiments/results/` also exists untracked in the working directory from `2026-11-21`–`2026-11-22`.

---

## 1. Git Tags & Key Commits

| Tag / Ref | Commit Hash | Date (IST) | Description |
| :--- | :--- | :--- | :--- |
| `pre-upgrade` | `ab808d8` | 2026-11-21 | Baseline test suite log (`1032 passed, 21 failed`) before U0–U7 upgrades |
| `paper-freeze-v1` | `5ab7624` | 2026-11-21 10:55 | Added `UPGRADE_NOTES.md` documenting U0–U7 changes and audit findings |
| `pre-bugfix` | `a049c41` | 2026-11-21 11:39 | State prior to B1–B3 bugfixes (`tracing_overhead.json` generated here) |
| `paper-freeze-v2` | `08b7904` | 2026-11-21 13:21 | Checkpoint 4: B1–B3 fixes, B2 safety tests, empty blind template (`heldout_blind_TEMPLATE.json`) |
| `paper-freeze-v3` | `911284f` | 2026-11-21 19:54 | Checkpoint 6: Empirical measurements, tool substitution, backoff, adversarial safety, concurrency audit, `summary.csv` |
| `paper-freeze-v4` | `82b5128` | 2026-11-22 20:03 | **Latest frozen tag** (also `develop`, `origin/develop`, `experiments/case-study-v4`): Checkpoint 8 case study round |

---

## 2. Paper Sources, Figures & Archived Drafts (in `paper-freeze-v4`)

| Artifact | Path (in `paper-freeze-v4`) | Last Commit | Notes |
| :--- | :--- | :--- | :--- |
| **Clean `main.tex` (latest)** | `main.tex` | `7c09bcd` (2026-11-22 19:38) | Current revised LaTeX source (349 lines, 6 pages compiled) |
| **Compiled `main.pdf` (latest)** | `main.pdf` | `7c09bcd` | 6 pages, 1,357,888 bytes, **US Letter (`612x792 pt`)** — needs A4 fix |
| **Highlighted `main_highlighted.tex`** | `main_highlighted.tex` | `7c09bcd` | Marks revisions since accepted version; paired with `main_highlighted.pdf` |
| **Accepted PDF (original)** | `main_original.pdf` | `ec28292` (2026-11-22 19:47) | 6 pages, 1,340,899 bytes; matches accepted LaTeX source `main_original.tex` |
| **Accepted LaTeX (original)** | `main_original.tex` | `ec28292` | 353 lines; also backed up at `original_paper_backup/original_paper.tex` |
| **Figures** | `extracted_figures/fig_p2__Im1.png` (referenced by `main.tex`); also `revised_paper/figures/*` and `revised_paper/graphs/*` | `ec28292` | `main.tex` uses `extracted_figures/fig_p2__Im1.png` (Fig. 1) |
| **Earlier Drafts** | `main_before_experiments.tex`, `main_before_final.tex/.pdf`, `paper_yesterday_text_edits/*`, `paper_today_empirical_final/*`, `revised_paper/*`, `resrch_1/*` | `ec28292` | Earlier revision snapshots |
| **Review PDF** | **NOT FOUND in workspace or git** | — | **BLOCKER:** No reviewer PDF file exists in the repository; reviewer queries were supplied in the prompt |
| **Reply-to-Reviewers `.docx`** | **NOT FOUND in workspace or git** | — | **BLOCKER:** `NQCOMP_Reply_to_reviewers.docx` template is not present in the repository |

---

## 3. Revision & Audit Documentation (in `paper-freeze-v4`)

| Document | Path (in `paper-freeze-v4`) | Last Commit | Summary |
| :--- | :--- | :--- | :--- |
| **CHANGES.md** | `CHANGES.md` (also `paper_today_empirical_final/CHANGES.md`, `paper_yesterday_text_edits/CHANGES.md`) | `7c09bcd` | Maps every number in `main.tex` to `experiments/results/summary.csv` and logs editorial changes |
| **QUESTIONS.md** | `QUESTIONS.md` (also in `paper_today_empirical_final/`, `paper_yesterday_text_edits/`) | `7c09bcd` | Open author decisions: public/anonymous repo URL, blind held-out set, corresponding author marking |
| **UPGRADE_NOTES.md** | `UPGRADE_NOTES.md` | `08b7904` | Documents U0–U7 infrastructure upgrades, B1–B3 bugfixes, and Checkpoint 4 audit findings |
| **PHASE1.md** | `experiments/PHASE1.md` | `ec28292` | Codebase inspection & audit of hard-coded constants in `tools/generate_papers.py` vs real code enums |

---

## 4. Experimental Results & Commits (in `paper-freeze-v4`)

| Artifact | Path (in `paper-freeze-v4`) | Last Commit | Contents |
| :--- | :--- | :--- | :--- |
| **Master Summary CSV** | `experiments/results/summary.csv` | `82b5128` (`paper-freeze-v4`) | Reconciled metrics across 125-fault suite, latencies, S2/S3/S4, backoff, adversarial safety, concurrency, and Checkpoint 8 case study |
| **Step 0 Latency Breakdown** | `experiments/results/step0_latencies.json` | `7c09bcd` | Exact `mean`, `std`, `median`, `iqr`, `min`, `max`, `n` for $T_R$, $T_{\text{rec}}$, $T_{\text{no\_rec}}$, and `Real_FS` |
| **Checkpoint 6 Results** | `experiments/results/checkpoint6_results.json` | `911284f` (`paper-freeze-v3`) | 125-fault suite, tool substitution, timeout backoff sleep, adversarial safety, concurrency audit |
| **Checkpoint 7 Scenario Results** | `experiments/results/checkpoint7_results.json` | `7c35ab8` | S1 worked examples, S2 real adapters, S3 large graphs (10/20-task), S4 additional fault types |
| **Checkpoint 8 Case Study** | `experiments/results/case_study_results.json`, `case_study_traces.jsonl` | `82b5128` (`paper-freeze-v4`) | Playwright workflow, PDF compilation, Canary deletion trap, Path escape trap *(not yet in `main.tex`)* |
| **Worked Examples** | `experiments/results/worked_examples.md`, `experiments/results/s1_traces.jsonl` | `82b5128` | Single-fault diagnostic traces (`PHOENIX_TRACE=1`) for Missing Resource, Permission Denied, Unknown |
| **Phase 2 Raw Metrics & Tracing** | `experiments/results/phase2_raw_metrics.json`, `tracing_overhead.json`, `overhead_trace.jsonl` | `ca3a49b` / `a049c41` | Earlier Phase 2 raw runs and tracing overhead measurements |
| **Raw Benchmark JSONs** | `experiments/results/raw/part_a_baselines.json` .. `part_f_real_adapters.json` | `2026-11-21` (untracked locally) | Raw JSON traces from `experiments/run_benchmarks.py` |
| **Blind Held-Out Template** | `experiments/heldout_blind_TEMPLATE.json` | `08b7904` | Empty schema template (`Template_Empty` in `summary.csv`) |

---

## 5. Which Experiments Exist vs. Do Not Exist

**Experiments That Exist & Have Reproducible Results:**
1. **125-Fault Controlled Suite ($5 \times 25$, $R=30$ repeats, seeds 42–71):** Synthetic & Real Exception modes (`Timeout`, `Missing Resource`, `Tool/Adapter Failure`, `Permission/Policy Violation`, `Unmapped/Unknown Exception`) across Phoenix, Naive Retry, and Fail-Fast.
2. **Latency Breakdown (Tracing OFF):** $T_R$ ($n=2250$), $T_{\text{rec}}$ ($n=2250$), $T_{\text{no\_rec}}$ ($n=3750$), `Real_FS` ($n=100$), plus real Timeout Backoff wall-clock sleep (`1010.50 ms` mean).
3. **Concurrency Determinism Audit (Experiment D):** 10 concurrent workflows $\times$ 30 repeats (300 workflows, 1500 tasks) — 0 state-clobbering events, 0 signature collisions.
4. **Adversarial Safety Evaluation:** 25 destructive/privilege-escalating commands — Phoenix 0 retry dispatches vs Naive Retry 75 dispatches.
5. **Scenario Round (Checkpoint 7):** S1 worked examples (`PHOENIX_TRACE=1`), S2 real-adapter scenarios ($n=10$ each), S3 larger graphs (10- and 20-task linear & branching, 300 trials), S4 additional fault types ($n=10$ each).
6. **Case Study Round (Checkpoint 8):** Playwright intermittent server faults, missing output folder synthesis, Canary deletion trap, Path escape trap *(in `summary.csv` and `case_study_results.json`, not in `main.tex`)*.

**Experiments That Do NOT Exist:**
1. **LLM Replanner Baseline:** **NOT EVALUATED** (`Limitations,LLM_Baseline,Status,Not_Evaluated` in `summary.csv`; no API credentials).
2. **Blind Held-Out Unsafe/Out-of-Taxonomy Set:** **NOT EVALUATED** (`heldout_blind_TEMPLATE.json` is empty; 50-fault auxiliary set was used strictly as an internal diagnostic set).
3. **Topological DAG Replanning (`dag.replanned`):** **NOT IMPLEMENTED / NOT EVALUATED** (moved to Future Work).
4. **Teammate Disguised Variants (`/experiments/casestudy_variants.json`):** **MISSING** (explicitly noted as absent in `summary.csv`).
5. **Real-Adapter Tool/Adapter Failure in the 125-Fault Suite:** Tool/Adapter Failure ($n=25$) in the 125-fault suite used **mocked adapters** via `ToolRegistry` (disclosed in Section IV.C & Limitation 2).
