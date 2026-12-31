# 03_DEVIATION_LOG.md — Deviations & Number Traceability (Stages A4 & A5)

Comparison between the accepted paper (`main_original.tex` / `main_original.pdf`) and the current revised paper (`main.tex` / `main.pdf`, commit `7c09bcd`).

---

## 1. Deviation Log (Accepted PDF $\rightarrow$ Current `main.tex`)

| # | Section / Element | Change Description | Tag | Rationale / Query ID |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Abstract** | Replaced `100%` / `1.30 ms` / `Invalid Action, State Inconsistency` / `100% vs 0%` with `100.0% of recoverable-by-design faults`, `60.0%` overall recovery, `11.99 ms` on mocked adapters, and `50/50` safe rejection. | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-1`, `R2-4`, `R2-11`; re-measured with reproducible harness (`summary.csv`). |
| 2 | **Sec. I (Introduction)** | Replaced `1.30 ms` in Contributions with `T_R = 11.99 ms, T_rec = 12.00 ms` (mocked) and `1.89 ms` (real FS); softened LLM latency/token claims to qualitative statements; clarified EventBus + sequential 5-stage handler. | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-4`, `R2-10`, `R2-11`, `R2-14`. |
| 3 | **Sec. II (Related Work)** | Consolidated 4 subsections into `II.A Related Work and Differentiation`; added classic fault-tolerance paragraph (Avižienis, Gray & Siewiorek, Nygard, Garcia-Molina & Salem); cited Wu et al. (1.374–1.938 s/step); updated Table I (removed old determinism column, consolidated comparison). | `REVIEWER-REQUESTED` | `R2-2`, `R2-8`, `R2-9`, `R2-10`, `R3-3`. |
| 4 | **Sec. III (Architecture)** | Renamed fault classes in Eq. (3) and text from `Invalid Action` and `State Inconsistency` to `Permission/Policy` and `Unmapped/Unknown` (matching real codebase `RootCauseCategory` enums per `PHASE1.md`). Added $\le 0.30$ confidence rejection rule and monotonic risk invariance. | `CORRECTION` + `REVIEWER-REQUESTED` | `PHASE1.md` §2 (`State Inconsistency` did not exist in code); `R2-13`. |
| 5 | **Sec. IV (Methodology)** | Added explicit `asyncio` single-threaded cooperative event loop + per-task state + atomic read-modify-write ordering guarantee; disclosed mocked-adapter scope for Tool/Adapter substitution (`n=25`). | `REVIEWER-REQUESTED` | `R2-14`, `R2-17`. |
| 6 | **Sec. V.A (Experimental Setup)** | Added hardware/OS/Python specs, 10-template DAG corpus, dual injection modes (`synthetic` & `real_exception`), $R=30$ repeats (seeds 42–71), statistical unit definition, and **Evaluation Disclosure** of 4 classification/policy fixes + 2 shared-state fixes + diagnostic-only role of 50-fault auxiliary set. | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-1`, `R2-3`, `R2-5`, `R2-12`, `R2-13`, `R2-17`, `R2-18`. |
| 7 | **Table II (Empirical Recovery)** | Dropped old Table II (taxonomy repeat) and old Table IV; replaced with Table II showing per-class & aggregate recovery/rejection rates, **Wilson 95% CIs**, Naive Retry, and Fail-Fast baselines. | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-5`, `R2-9`, `R2-15`, `R2-2`. |
| 8 | **Sec. V.B–D (Metrics & Baselines)** | Removed former Eq. (9) ("total correct decision rate"); added `SR_rec`, `SR_safe`, `SR` (60.0%) with Wilson CIs; replaced recovery on/off tautology with Naive Retry (20.0% overall, 33.3% recoverable) and Fail-Fast (0.0%). | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-1`, `R2-2`, `R2-5`, `R2-11`, `R2-15`. |
| 9 | **Sec. V.E & Table III (Latency)** | Replaced hard-coded `1.30 / 1.88 / 0.44 ms` with measured `T_R = 11.99 ms` (SD 7.04, Med 11.36, IQR 10.81, $n=2250$), `T_rec = 12.00 ms`, `Real FS = 1.89 ms` ($n=100$), `Fail-Fast = 0.0007 ms` ($n=3750$), and real backoff sleep `1010.50 ms`. | `REVIEWER-REQUESTED` + `CORRECTION` | `R2-4`, `R2-5`, `R2-9`, `R2-18`. |
| 10 | **Sec. V.F–G (Concurrency, Safety, Scenarios)** | Added Experiment D (300 concurrent workflows, 0 clobbering/collisions), Adversarial Safety (25 destructive commands, 0 vs 75 retries), and S2/S3/S4 scenario studies (real adapters, 10/20-task graphs, 5 additional fault types). | `REVIEWER-REQUESTED` | `R2-1`, `R2-6`, `R2-14`, `R3-1`, `R3-4`. |
| 11 | **Sec. V.H (Limitations)** | Added explicit 4-point Limitations subsection (no blind held-out set, mocked Tool/Adapter in 125-fault suite, no empirical LLM baseline, scope of determinism). | `REVIEWER-REQUESTED` | `R2-2`, `R2-6`, `R2-17`. |
| 12 | **Sec. VI (Conclusion & Future Work)** | Updated conclusion numbers to match `summary.csv`; moved DAG replanning to Future Work (1) alongside Real Browser/Desktop Chaos Testing (2) and Safe Checkpoint Rollback (3). | `REVIEWER-REQUESTED` | `R2-7`, `R2-15`, `R3-2`. |
| 13 | **References** | Added DOI/arXiv/ACL links for 15 of 16 references (book `[6]` has no DOI); added classic fault-tolerance citations `[4]`–`[7]` and Wu et al. `[16]`. | `REVIEWER-REQUESTED` | `R2-8`, `R2-16`. |

---

## 2. Number Traceability Audit (Stage A5)

Every empirical number in `main.tex` (`7c09bcd`) was cross-checked against `experiments/results/summary.csv`, `step0_latencies.json`, and `checkpoint7_results.json` in `paper-freeze-v4`:

- **All recovery & rejection counts/percentages** (`75/75`, `50/50`, `75/125 = 60.0%`, `25/125 = 20.0%`, `25/75 = 33.3%`, `0/125 = 0.0%`, `50/125 = 40.0%`, Wilson 95% CIs): **TRACEABLE** to `summary.csv` Rows 14–22.
- **All latency means, SDs, medians, IQRs, min–max ranges, and sample sizes** (`T_R`: `11.99 / 7.04 / 11.36 / 10.81 ms`, `[1.27, 84.26]`, $n=2250$; `T_rec`: `12.00 / 7.04 / 11.36 / 10.81 ms`, `[1.27, 84.27]`, $n=2250$; `Real FS`: `1.89 / 1.79 / 1.67 / 0.38 ms`, `[1.23, 19.28]`, $n=100$; `T_no_rec`: `0.0007 / 0.001` ms, `0.0006` med, `[0.0005, 0.069]`, $n=3750$; Backoff sleep: `1010.50 ms` mean, `1010.35 ms` med): **TRACEABLE** to `summary.csv` Rows 2–13, 45–46 and `step0_latencies.json`.
- **Concurrency & Adversarial Safety** (`300` workflows, `1500` tasks, `0` clobbering, `0` collisions; `0` vs `75` retries over `25` commands): **TRACEABLE** to `summary.csv` Rows 47–49.
- **S2, S3, S4 Scenario Studies** (`10/10` subprocess timeout `8.39 ms`; `0/10` on 4 permission scenarios; `300/300` on 10/20-task graphs `2.23–5.47 ms` $T_R$ and `2.25–5.52 ms` total; S4 `10/10` / `0/10`): **TRACEABLE** to `summary.csv` Rows 23–44 and `checkpoint7_results.json`.
- **Literature citation number:** `1.374 to 1.938 s per step` (Sec. II.A L71) is cited directly to Wu et al. `[16]` (BacktrackAgent).
- **One minor unverified/rounded descriptor:** Sec. V.A (L170) says `10 distinct task templates ($\approx 25$ workflows)` — exact workflow count in the 125-fault suite is `25` or `125` tasks across `25` workflows (`5` tasks/workflow), which should be stated exact if needed.
- **Untraceable numbers found:** **NONE** in `main.tex` (`7c09bcd`). *(Note: Checkpoint 8 case study results in `summary.csv` Rows 52–56 and `case_study_results.json` are not yet included in `main.tex`.)*
