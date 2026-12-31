# NQCOMP 2027 — Reply to Reviewers (Paper ID 756)

**Paper Title:** *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*  
**Conference ID:** `73170X`

---

## Reviewer 1
No comments were displayed in the portal.

---

## Reviewer 2 (Major Revision)

**Query 1:** 100% recovery is circular; put the 60% aggregate in the abstract; test faults outside the rule table and report misclassification.  
**Reply 1:** Partly addressed in the Abstract, Section V.A, Section V.B, Section V.G, and Section V.H. The Abstract now reports the recoverable-set rate (75 of 75, one hundred percent), safe-rejection rate (50 of 50, one hundred percent), and overall recovery rate (75 of 125, sixty percent) side by side. Section V.G (Scenario S4) evaluates five additional fault types outside the primary 5-class benchmark (`network_connection_refused`, `unknown_adapter_name`, `file_locked`, `disk_full`, `malformed_json_tool_output`), safely rejecting `disk_full` and `malformed_json_tool_output` under the $\le 0.30$ confidence rule. A blind held-out set (`heldout_blind_TEMPLATE.json`) was not populated and no held-out misclassification confusion matrix was measured; this is disclosed in Section V.A and Section V.H (Limitation 1).

**Query 2:** Recovery on/off baseline is a tautology; add naive-retry and LLM replanner baselines (success, latency, tokens, variance), or say plainly the comparison is qualitative.  
**Reply 2:** Partly addressed in Section II.A (Table I), Section V.D, Table II, and Section V.H (Limitation 3). We replaced the recovery on/off comparison with two implemented baselines—Naive Retry (20.0% overall, 33.3% recoverable) and Fail-Fast (0.0% overall)—with Wilson 95% confidence intervals. An empirical LLM replanner baseline was not evaluated due to lack of local API credentials; Limitation 3 states this plainly, and the comparison with LLM-based approaches in Section II.A and Table I is qualitative (citing published GUI-agent step latencies from Wu et al. [16]).

**Query 3:** Evaluation setup under-specified: corpus, injection points, graph size, applications, trials per class, independence; link the repository.  
**Reply 3:** Partly addressed in Section V.A. Section V.A now specifies the hardware/OS/Python environment, 10 task templates ($\approx 25$ workflows, 3–5 DAG nodes), dual injection modes (`synthetic` and `real_exception`), 25 trials per class across 5 classes, 30 repeats (seeds 42–71), and the distinct fault ($n=25/75/50/125$) as the independent statistical unit. A public repository snapshot (`REPO_SNAPSHOT/`) has been prepared from tag `paper-freeze-v4`; the repository URL will be inserted into Section V.A once published.

**Query 4:** Latency numbers (1.30 vs 1.88 and 0.44 ms) do not reconcile.  
**Reply 4:** Addressed in Section I, Section II.A, Section V.E, and Table III. An audit of the original draft (`PHASE1.md`) revealed that `1.30`, `1.88`, and `0.44 ms` were static constants. All latencies were re-measured using a nanosecond JSONL tracer (`PHOENIX_TRACE=0` for overhead-free timing) and reconciled in `summary.csv`: $T_R = 11.99\text{ ms}$, $T_{\text{rec}} = 12.00\text{ ms}$ (mocked adapters), Real FS $= 1.89\text{ ms}$, $T_{\text{no\_rec}} = 0.0007\text{ ms}$, and real backoff sleep $= 1010.50\text{ ms}$.

**Query 5:** No statistics: add Wilson or Clopper-Pearson intervals; SD or IQR and number of runs for latency.  
**Reply 5:** Addressed in Table II, Section V.B, Section V.D, Section V.E, Table III, and Section V.G. All recovery and rejection proportions report Wilson 95% score confidence intervals, and all latency distributions report Mean, SD, Median, IQR, Min–Max range, and sample count ($n=2250$ for $T_R$/$T_{\text{rec}}$, $n=100$ for Real FS, $n=3750$ for Fail-Fast, $R=30$ repeats).

**Query 6:** Safety claim tested only on the taxonomy it validates; add a held-out unsafe set with confusion matrix and false negatives.  
**Reply 6:** Partly addressed in Section V.A, Section V.F.2, and Section V.H (Limitation 1). We added an adversarial safety evaluation of 25 destructive/privilege-escalating commands (Phoenix: 0 retry dispatches vs. Naive Retry: 75 dispatches). However, a blind held-out unsafe set (`heldout_blind_TEMPLATE.json`) was not populated and no held-out confusion matrix is reported; this gap is explicitly disclosed in Limitation 1.

**Query 7:** DAG replanning is advertised but not evaluated: evaluate or move to future work.  
**Reply 7:** Addressed in Section VI.B. Topological DAG replanning (`dag.replanned` was not implemented in the codebase) was removed from active claims and moved to Future Work (1).

**Query 8:** Novelty is largely packaging; relate to classic fault-tolerance literature.  
**Reply 8:** Addressed in Section II.A. We added a dedicated subsection relating Phoenix Agents to classical dependable-computing and fault-tolerance literature (Avižienis et al. [4], Gray and Siewiorek [5], Nygard [6], and Garcia-Molina and Salem [7]), framing the contribution as integrating bounded rule-based recovery with monotonic permission validation for multi-agent desktop automation.

**Query 9:** Tables: Table III mixes incomparable metrics; add metric definitions and a not-directly-comparable footnote; remove the determinism column; merge Tables I and IV; drop Table II.  
**Reply 9:** Addressed in Table I, Table II, Table III, and Section V.E. Old Table II (taxonomy repeat) and old Table IV were removed/consolidated into three tables: Table I (qualitative architectural comparison, determinism column removed), Table II (recovery/rejection rates with Wilson 95% CIs and explanatory footnote), and Table III (latency breakdown with exact interval definitions in Section V.E).

**Query 10:** LLM latency and token-cost claims in Sections I and II.A lack measurement or citation.  
**Reply 10:** Addressed in Section I and Section II.A. Unmeasured numeric LLM claims were removed; Sections I and II.A state qualitatively that LLM calls incur model- and prompt-dependent latency and token cost, and Section II.A cites Wu et al. [16] (1.374 to 1.938 s per GUI-agent step).

**Query 11:** Reframe: give the aggregate and the definition of the recoverable set side by side, in the abstract and in the contribution bullet.  
**Reply 11:** Addressed in the Abstract and Section I (Contribution 4), and Section V.B. The Abstract states the recoverable-by-design rate (75 of 75, one hundred percent), safe-rejection rate (50 of 50, one hundred percent), and overall recovery rate (75 of 125, sixty percent) side by side, and Section V.B explicitly defines the recoverable set as the three rule-designed classes.

**Query 12:** Describe the experiment: workflow corpus, DAG nodes, OS versions, injection mechanism, per-class counts, seeds.  
**Reply 12:** Addressed in Section V.A. All experimental parameters are documented: Windows 11 Home (build 10.0.26300), AMD Ryzen 7 8845HS, 15.26 GB RAM, Python 3.14.4, 10 task templates ($\approx 25$ workflows, 3–5 DAG nodes), `synthetic` and `real_exception` injection modes, 25 faults per class, and 30 repeats with seeds 42 to 71.

**Query 13:** State the boundary of the safety claim (rule-designed classes; what happens to out-of-taxonomy faults and to misclassification).  
**Reply 13:** Addressed in Section III.B, Section V.A, Section V.B, Section V.G, and Section V.H. The recoverable set is scoped to the three rule-designed classes; out-of-taxonomy faults scoring $\le 0.30$ confidence are safely rejected/escalated (`NO_VIABLE_RECOVERY`), and the permission-signal ordering fix (B3) prevents permission denials on nonexistent paths from being misclassified as missing directories.

**Query 14:** State the ordering guarantee that keeps retry counters and patch generation deterministic under concurrency.  
**Reply 14:** Addressed in Section IV.A and Section V.F.1. Section IV.A specifies that execution occurs on Python's single-threaded cooperative `asyncio` event loop with per-task scoped dictionaries and atomic failure-signature read-modify-write updates without intervening `await` yields; Section V.F.1 reports 0 state-clobbering events and 0 signature collisions across 300 concurrent workflows (1,500 tasks).

**Query 15:** Introduce 75/75 and the 60% overall figure together.  
**Reply 15:** Addressed in the Abstract, Section V.B, Table II, and Section VI.A, where `75/75` (`100.0%` / one hundred percent) and `75/125` (`60.0%` / sixty percent) are presented together.

**Query 16:** Supply DOIs or links for references 1 to 3 and 5 to 9.  
**Reply 16:** Addressed in the References section. Full DOI, arXiv, or ACL Anthology URLs are provided for all 15 article/proceedings references (the remaining reference [6] is a printed book).

**Query 17:** Keep the paper honest about what was not evaluated.  
**Reply 17:** Addressed in Section IV.C, Section V.A, and Section V.H (Limitations 1–4), which disclose the absence of a blind held-out set, mocked adapters for Tool/Adapter failures in the 125-fault suite, absence of an empirical LLM baseline, and the boundary of deterministic guarantees.

**Query 18:** Repeatability study: same faults, several runs, variance in latency and outcome; state how many times the suite ran.  
**Reply 18:** Addressed in Section V.A, Table II, Section V.E, and Table III. The suite ran $R=30$ times (seeds 42–71) with 100% outcome determinism and latency variance reported via SD (7.04 ms) and IQR (10.81 ms) across $n=2250$ observations.

---

## Reviewer 3 (Minor Revision)

**Query 1:** Add real browser or desktop fault scenarios, larger workflow graphs and additional fault types.  
**Reply 1:** Addressed in Section V.G (Scenarios S2, S3, S4, and Table IV). S2 evaluates 5 real-adapter host scenarios ($n=10$ each); S3 evaluates 10-task and 20-task linear and branching graphs (300 trials, 100% completion); S4 evaluates 5 additional fault types ($n=10$ each); and Table IV reports a local-server real Playwright case study ($n=25$ each, with Wilson 95% CIs) across intermittent server faults, missing output folder synthesis, a canary-deletion trap, and a path-escape trap.

**Query 2:** Evaluate DAG replanning (or move to future work).  
**Reply 2:** Addressed in Section VI.B, where Topological DAG Replanning Integration is moved to Future Work (1).

**Query 3:** More direct comparison with existing recovery approaches.  
**Reply 3:** Addressed in Section II.A (Table I) and Section V.D (Table II), providing architectural comparison with recent LLM/GUI recovery systems and quantitative comparison against Naive Retry and Fail-Fast baselines.

**Query 4:** Larger-scale experiments with real applications, browser failures, OS interruptions and diverse workflows.  
**Reply 4:** Partly addressed in Section I (`[17]`–`[20]`), Section V.G (S2–S4, Table IV, and the Coverage Scope paragraph), and Section VI.B (Future Work 2). Real OS exceptions, 10/20-task graphs, and a local-server Playwright case study are evaluated in Section V.G, and the Coverage Scope paragraph explicitly states which real browser failure classes (`[17]`–`[19]`) Phoenix addresses (transient timeouts) versus does not handle (popup overlays misclassified, closed browser contexts rejected, CAPTCHAs handed to the user, and pre-retry idempotency verification deferred to future work). Live open-web DOM chaos and host process kills remain in Future Work (2).

---

## Corrections Made During Re-Evaluation

During camera-ready preparation, all empirical results were re-measured from scratch using a reproducible, nanosecond-traced evaluation harness (git tag `paper-freeze-v4`, commit `82b5128`). The following corrections were applied relative to the accepted version:
1. **Latency Reconciliation:** Hard-coded draft constants (`1.30`, `1.88`, `0.44 ms`) were replaced with measured values from `summary.csv` and `step0_latencies.json` ($T_R = 11.99\text{ ms}$, $T_{\text{rec}} = 12.00\text{ ms}$, Real FS $= 1.89\text{ ms}$, $T_{\text{no\_rec}} = 0.0007\text{ ms}$, real backoff sleep $= 1010.50\text{ ms}$).
2. **Fault Taxonomy Alignment:** The non-existent `State Inconsistency` class and `Invalid Action` label in the accepted draft were corrected to `Unmapped/Unknown Exception` and `Permission/Policy Violation` to match the actual `RootCauseCategory` enums in the codebase.
3. **Codebase Bugfixes Disclosed:** Four classification/policy defects (confidence $\le 0.30$ boundary, missing-path recoverability in `RetryEngine`, permission-signal ordering over path inspection, and registration of real adapter signatures in `ErrorParser`) and two shared-state concurrency fixes (`SelfHealingLoop.current_state` per-task isolation and `RetryEngine._failure_signature_counts` keying) were fixed and transparently disclosed in Section V.A.
4. **Unsupported Claims Removed:** `dag.replanned` (topological DAG replanning) was removed from active claims and placed in Future Work, and unmeasured numeric LLM latency/token claims were replaced with qualitative statements and cited literature.
5. **Conference Compliance Fixes:** Switched `IEEEtran` to `a4paper`, removed math/symbols/`%` from the Abstract, joined `non-` prefixes (`nonrecoverable`, `nonblocking`), expanded `< 6` author lists (`patel2026b`, `garcia2026`), and converted reference titles to sentence case.
