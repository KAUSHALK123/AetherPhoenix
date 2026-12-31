import re

with open('main.tex', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Preamble: Add \usepackage{xcolor} and \newcommand{\chg}[1]{{\color{blue}#1}}
p_target = r"\usepackage{placeins}"
p_replacement = r"""\usepackage{placeins}
\usepackage{xcolor}

\newcommand{\chg}[1]{{\color{blue}#1}}"""
assert p_target in text, "placeins not found"
text = text.replace(p_target, p_replacement, 1)

# 2. Abstract
old_abs_tail = r"""unauthorized operations. Existing AI agent recovery approaches rely heavily on continuous model-based replanning, which can introduce inference latency, token usage, and behavioral variability. In this paper, we present the self-healing subsystem of Phoenix Agents, a deterministic, bounded recovery framework designed to diagnose and remediate execution exceptions in multi-agent desktop workflows without requiring an active Large Language Model (LLM) during the recovery loop. The recovery mechanism is structured into five operational stages: error parsing, root-cause classification, strategy selection, patch generation, and retry execution. Recovery decisions follow typed contract assertions, deterministic rules, and a fixed retry budget ($K_{\text{max}} = 3$). Empirical evaluation across 125 controlled fault-injection trials (25 per class across five fault categories) demonstrates that the pipeline achieved a 66.7\% recovery rate (50/75, Wilson 95\% CI: [55.4\%, 76.3\%]) across the 75 recoverable-by-design faults (recovering 25/25 Timeout and 25/25 Missing Resource, while Tool/Adapter faults were rejected as unmapped), and safely rejected all 50 non-recoverable faults (100.0\%, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$) across Permission/Policy Violation and Unmapped/Unknown Exception. Overall recovery across all 125 faults was 40.0\% (50/125, Wilson 95\% CI: [31.8\%, 48.8\%]), with an 80.0\% total correct decision rate (100/125, Wilson 95\% CI: [72.1\%, 86.1\%]), compared to 20.0\% (25/125) for naive retry and 0.0\% (0/125) for fail-fast. Mean recovery latency was 2.06~ms (median 1.98~ms) on mocked adapters and 2.30~ms for real-filesystem missing resource synthesis."""

new_abs_tail = r"""\chg{unauthorized operations}. Existing AI agent recovery approaches rely heavily on continuous model-based replanning, \chg{which can introduce inference latency, token usage, and behavioral variability.} In this paper, we present the self-healing subsystem of Phoenix Agents, a deterministic, bounded recovery framework designed to diagnose and remediate execution exceptions in multi-agent desktop workflows without requiring an active Large Language Model (LLM) during the recovery loop. The recovery mechanism is structured into five operational stages: error parsing, root-cause classification, strategy selection, patch generation, and retry execution. Recovery decisions follow typed contract assertions, deterministic rules, and a fixed retry budget ($K_{\text{max}} = 3$). \chg{Empirical evaluation across 125 controlled fault-injection trials (25 per class across five fault categories) demonstrates that the pipeline achieved a 66.7\% recovery rate (50/75, Wilson 95\% CI: [55.4\%, 76.3\%]) across the 75 recoverable-by-design faults (recovering 25/25 Timeout and 25/25 Missing Resource, while Tool/Adapter faults were rejected as unmapped), and safely rejected all 50 non-recoverable faults (100.0\%, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$) across Permission/Policy Violation and Unmapped/Unknown Exception. Overall recovery across all 125 faults was 40.0\% (50/125, Wilson 95\% CI: [31.8\%, 48.8\%]), with an 80.0\% total correct decision rate (100/125, Wilson 95\% CI: [72.1\%, 86.1\%]), compared to 20.0\% (25/125) for naive retry and 0.0\% (0/125) for fail-fast. Mean recovery latency was 2.06~ms (median 1.98~ms) on mocked adapters and 2.30~ms for real-filesystem missing resource synthesis.}"""

assert old_abs_tail in text, "old_abs_tail not found"
text = text.replace(old_abs_tail, new_abs_tail, 1)

# 3. Introduction
text = text.replace(
    r"To address these challenges, we present the deterministic self-healing architecture of Phoenix Agents.",
    r"\chg{To address these challenges, we present the deterministic self-healing architecture of Phoenix Agents.}",
    1
)

# Contributions items 2, 3, 4
c2_old = r"    \item \textbf{Deterministic In-Process Recovery Loop:} Rule-based mitigation policies and typed contract assertions achieving millisecond-scale handling latency (mean $T_R = 2.05$~ms, $T_{\text{rec}} = 2.06$~ms on mocked adapters; 2.30~ms on real filesystem)."
c2_new = r"    \item \chg{\textbf{Deterministic In-Process Recovery Loop:} Rule-based mitigation policies and typed contract assertions achieving millisecond-scale handling latency (mean $T_R = 2.05$~ms, $T_{\text{rec}} = 2.06$~ms on mocked adapters; 2.30~ms on real filesystem).}"
assert c2_old in text, "c2_old not found"
text = text.replace(c2_old, c2_new, 1)

c3_old = r"    \item \textbf{Bounded Retry \& Safety Guard Policy:} Strict enforcement of a maximum retry limit ($K_{\text{max}} = 3$) paired with safe rejection of non-recoverable operations (100.0\% safe rejection over 50 non-recoverable faults, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$)."
c3_new = r"    \item \chg{\textbf{Bounded Retry \& Safety Guard Policy:} Strict enforcement of a maximum retry limit ($K_{\text{max}} = 3$) paired with safe rejection of non-recoverable operations (100.0\% safe rejection over 50 non-recoverable faults, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$).}"
assert c3_old in text, "c3_old not found"
text = text.replace(c3_old, c3_new, 1)

c4_old = r"    \item \textbf{Empirical Verification Across 125 Controlled Trials:} Controlled fault-injection evaluation across 125 trials (25 per class across five classes), reporting both the aggregate recovery rate (40.0\%, 50/125, Wilson 95\% CI: [31.8\%, 48.8\%]; 80.0\% correct decision rate, 100/125) and the recoverable subset rate (66.7\%, 50/75, Wilson 95\% CI: [55.4\%, 76.3\%]) side-by-side, establishing clear differentiation against naive retry (20.0\% overall recovery; 0.0\% safe rejection)."
c4_new = r"    \item \chg{\textbf{Empirical Verification Across 125 Controlled Trials:} Controlled fault-injection evaluation across 125 trials (25 per class across five classes), reporting both the aggregate recovery rate (40.0\%, 50/125, Wilson 95\% CI: [31.8\%, 48.8\%]; 80.0\% correct decision rate, 100/125) and the recoverable subset rate (66.7\%, 50/75, Wilson 95\% CI: [55.4\%, 76.3\%]) side-by-side, establishing clear differentiation against naive retry (20.0\% overall recovery; 0.0\% safe rejection).}"
assert c4_old in text, "c4_old not found"
text = text.replace(c4_old, c4_new, 1)

# Research Gap line
rg_old = r"recovery latency (mean $T_R = 2.05$~ms, $T_{\text{rec}} = 2.06$~ms) alongside 100.0\% safe rejection of non-recoverable operations."
rg_new = r"\chg{recovery latency (mean $T_R = 2.05$~ms, $T_{\text{rec}} = 2.06$~ms) alongside 100.0\% safe rejection of non-recoverable operations.}"
assert rg_old in text, "rg_old not found"
text = text.replace(rg_old, rg_new, 1)

# Section III.A: Equation 2
eq2_old = r"A_{\text{reject}}, & \text{if } F \in \mathcal{C}_{\text{nonrec}} \lor k_i \ge K_{\text{max}}."
eq2_new = r"A_{\text{reject}}, & \text{if } F \in \chg{\mathcal{C}_{\text{nonrec}}} \lor k_i \ge K_{\text{max}}."
assert eq2_old in text, "eq2_old not found"
text = text.replace(eq2_old, eq2_new, 1)

eq2_text_old = r"where $k_i$ is the retry counter for task $v_i$, $K_{\text{max}} = 3$ is the maximum allowed retry budget, $A_{\text{retry}}$ applies deterministic parameter patching or backoff retry, and $A_{\text{reject}}$ triggers safe failure escalation."
eq2_text_new = r"where $k_i$ is the retry counter for task $v_i$, $K_{\text{max}} = 3$ is the maximum allowed retry budget, $A_{\text{retry}}$ applies deterministic parameter patching or \chg{backoff retry}, and $A_{\text{reject}}$ triggers safe failure escalation."
assert eq2_text_old in text, "eq2_text_old not found"
text = text.replace(eq2_text_old, eq2_text_new, 1)

# Section III.B: Equation 3
eq3_old = r"""\begin{equation}
\mathcal{C} \in
\begin{Bmatrix}
\text{Timeout}, \quad \text{Missing Resource}, \\
\text{Tool/Adapter Failure}, \\
\text{Permission/Policy Violation}, \\
\text{Unmapped/Unknown Exception}
\end{Bmatrix}
\end{equation}"""

eq3_new = r"""\begin{equation}
\mathcal{C} \in
\begin{Bmatrix}
\chg{\text{Timeout}, \quad \text{Missing Resource}}, \\
\chg{\text{Tool/Adapter Failure}}, \\
\chg{\text{Permission/Policy Violation}}, \\
\chg{\text{Unmapped/Unknown Exception}}
\end{Bmatrix}
\end{equation}"""
assert eq3_old in text, "eq3_old not found"
text = text.replace(eq3_old, eq3_new, 1)

# Stage 3
st3_old = r"Evaluates whether the classified fault is recoverable and checks retry budget constraints ($k_i < K_{\text{max}}$). If $k_i \ge K_{\text{max}}$ or if the fault is classified as non-recoverable (Permission/Policy Violation, Unmapped/Unknown Exception), it marks the task as unrecoverable and emits a \texttt{task.rejected} event."
st3_new = r"Evaluates whether the classified fault is recoverable and checks retry budget constraints ($k_i < K_{\text{max}}$). If $k_i \ge K_{\text{max}}$ or if the fault is classified as \chg{non-recoverable (Permission/Policy Violation, Unmapped/Unknown Exception)}, it marks the task as unrecoverable and emits a \texttt{task.rejected} event."
assert st3_old in text, "st3_old not found"
text = text.replace(st3_old, st3_new, 1)

# Stage 4
st4_old = r"    \item \textbf{Parameter Patching:} Corrects missing file paths or parameters in $\theta_i$ by inspecting ancestor task outputs in graph $G$ or synthesizing target resource paths."
st4_new = r"    \item \textbf{Parameter Patching:} Corrects missing file paths or parameters in $\theta_i$ by inspecting ancestor task outputs in graph $G$ \chg{or synthesizing target resource paths.}"
assert st4_old in text, "st4_old not found"
text = text.replace(st4_old, st4_new, 1)

# Stage 5
st5_old = r"Applies generated patches, increments retry counter $k_i \leftarrow k_i + 1$, resets task status $S_i \leftarrow \text{READY}$, and dispatches a typed \texttt{task.retry} event over the EventBus."
st5_new = r"Applies generated patches, increments retry counter $k_i \leftarrow k_i + 1$, resets task status $S_i \leftarrow \text{READY}$, and dispatches a typed \texttt{task.retry} \chg{event over the EventBus.}"
assert st5_old in text, "st5_old not found"
text = text.replace(st5_old, st5_new, 1)

# Section IV: Implementation
m_old = r"The self-healing architecture of Phoenix Agents is implemented as a modular Python package integrated directly within the execution engine kernel."
m_new = r"The self-healing architecture of Phoenix Agents is implemented as a modular \chg{Python package} integrated directly within the execution engine kernel."
assert m_old in text, "m_old not found"
text = text.replace(m_old, m_new, 1)

# Section IV.B: align
eq4_old = r"""\begin{align}
\Psi(v_i, O_i) = (\text{exit\_code} == 0) &\land (O_i \models \text{Schema}(v_i)) \nonumber \\
&\land (\text{FileExists}(O_i))
\end{align}"""

eq4_new = r"""\begin{align}
\Psi(v_i, O_i) = (\text{exit\_code} == 0) &\land (O_i \models \text{Schema}(v_i)) \nonumber \\
&\land (\text{FileExists}(O_i))
\end{align}"""
# Equation 4 math itself was unchanged mathematically, but wrapped across align. No need to wrap align in \chg as it causes LaTeX display math issues.

# Section IV.C: Root cause analyzer
rca_old = r"The Root-Cause Analyzer processes exception strings using deterministic rule matching across a 5-tier taxonomy: recoverable faults comprise \textit{Timeout} (mitigated via bounded retry with exponential backoff), \textit{Missing Resource} (parameter/path correction from ancestor task outputs or directory creation), and \textit{Tool/Adapter Failure} (intended for adapter substitution via \texttt{ToolRegistry}); non-recoverable faults comprise \textit{Permission/Policy Violation} and \textit{Unmapped/Unknown Exception}, both mapped to immediate safe rejection and failure escalation."
rca_new = r"\chg{The Root-Cause Analyzer processes exception strings using deterministic rule matching across a 5-tier taxonomy: recoverable faults comprise \textit{Timeout} (mitigated via bounded retry with exponential backoff), \textit{Missing Resource} (parameter/path correction from ancestor task outputs or directory creation), and \textit{Tool/Adapter Failure} (intended for adapter substitution via \texttt{ToolRegistry}); non-recoverable faults comprise \textit{Permission/Policy Violation} and \textit{Unmapped/Unknown Exception}, both mapped to immediate safe rejection and failure escalation.}"
assert rca_old in text, "rca_old not found"
text = text.replace(rca_old, rca_new, 1)

# Section IV.D:
pp_old = r"""\subsection{Parameter Patching \& Adapter Resolution (\texttt{patch\_generator.py})}
\begin{itemize}
    \item \textbf{Parameter Patching:} For Missing Resource faults, the Patch Generator inspects ancestor node output dictionaries in graph $G$ to resolve valid target file paths or synthesizes missing directory trees within workspace boundaries.
    \item \textbf{Adapter Substitution:} For Tool/Adapter Failure faults, the component queries \texttt{ToolRegistry} to resolve a functional substitute adapter $\tau'_i$. In our evaluated 125-fault benchmark suite, injected tool failures used unmapped command error strings that were classified as unknown and safely rejected; adapter substitution was evaluated in separate component unit tests.
\end{itemize}"""

pp_new = r"""\subsection{\chg{Parameter Patching \& Adapter Resolution (\texttt{patch\_generator.py})}}
\begin{itemize}
    \item \textbf{Parameter Patching:} For Missing Resource faults, the Patch Generator inspects ancestor node output dictionaries in graph $G$ to resolve valid target file paths \chg{or synthesizes missing directory trees within workspace boundaries.}
    \item \textbf{Adapter Substitution:} For Tool/Adapter Failure faults, the component queries \texttt{ToolRegistry} to resolve a functional substitute adapter $\tau'_i$. \chg{In our evaluated 125-fault benchmark suite, injected tool failures used unmapped command error strings that were classified as unknown and safely rejected; adapter substitution was evaluated in separate component unit tests.}
\end{itemize}"""
assert pp_old in text, "pp_old not found"
text = text.replace(pp_old, pp_new, 1)

# Section V: Wrap paragraphs, table cells, and items in Section V with \chg{...}
sec5_old = text.split(r"\section{Empirical Evaluation \& Experimental Results}")[1].split(r"\section{Conclusion and Future Work}")[0]

# In Section V, replace text paragraph by paragraph:
sec5_hl = sec5_old

# Wrap headings
sec5_hl = sec5_hl.replace(
    r"\subsection{Experimental Setup}",
    r"\subsection{\chg{Experimental Setup}}"
)
sec5_hl = sec5_hl.replace(
    r"All experiments were conducted on a workstation equipped with an AMD Ryzen 7 8845HS processor (16 logical execution threads), 15.26~GB RAM, running Windows 11 Home (build 10.0.26300) and Python 3.14.4.",
    r"\chg{All experiments were conducted on a workstation equipped with an AMD Ryzen 7 8845HS processor (16 logical execution threads), 15.26~GB RAM, running Windows 11 Home (build 10.0.26300) and Python 3.14.4.}"
)
sec5_hl = sec5_hl.replace(
    r"The evaluation suite comprised 125 controlled fault injections (25 distinct faults per class across five classes):",
    r"\chg{The evaluation suite comprised 125 controlled fault injections (25 distinct faults per class across five classes):}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textit{Timeout} (25 faults, recoverable by design);",
    r"    \item \chg{\textit{Timeout} (25 faults, recoverable by design);}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textit{Missing Resource} (25 faults, recoverable by design);",
    r"    \item \chg{\textit{Missing Resource} (25 faults, recoverable by design);}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textit{Tool/Adapter Failure} (25 faults, recoverable by design);",
    r"    \item \chg{\textit{Tool/Adapter Failure} (25 faults, recoverable by design);}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textit{Permission/Policy Violation} (25 faults, non-recoverable);",
    r"    \item \chg{\textit{Permission/Policy Violation} (25 faults, non-recoverable);}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textit{Unmapped/Unknown Exception} (25 faults, non-recoverable).",
    r"    \item \chg{\textit{Unmapped/Unknown Exception} (25 faults, non-recoverable).}"
)
sec5_hl = sec5_hl.replace(
    r"The test workloads comprised 3--5 task Directed Acyclic Graphs generated from 10 distinct task templates ($\approx 25$ workflows). Each trial was executed across two injection modes:",
    r"\chg{The test workloads comprised 3--5 task Directed Acyclic Graphs generated from 10 distinct task templates ($\approx 25$ workflows). Each trial was executed across two injection modes:}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Synthetic Mode:} The faulted task returns an execution failure payload carrying simulated error tokens and module tracebacks.",
    r"    \item \chg{\textbf{Synthetic Mode:} The faulted task returns an execution failure payload carrying simulated error tokens and module tracebacks.}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Real Exception Mode:} Real Python exceptions (e.g., \texttt{TimeoutError}, \texttt{FileNotFoundError}, \texttt{PermissionError}) are raised through \texttt{ErrorParser}.",
    r"    \item \chg{\textbf{Real Exception Mode:} Real Python exceptions (e.g., \texttt{TimeoutError}, \texttt{FileNotFoundError}, \texttt{PermissionError}) are raised through \texttt{ErrorParser}.}"
)
sec5_hl = sec5_hl.replace(
    r"Adapters were bypassed for faulted execution attempts. Across all 125 faults, synthetic and real exception injection modes produced identical downstream diagnostic and recovery decisions (100\% parity).",
    r"\chg{Adapters were bypassed for faulted execution attempts. Across all 125 faults, synthetic and real exception injection modes produced identical downstream diagnostic and recovery decisions (100\% parity).}"
)
sec5_hl = sec5_hl.replace(
    r"To evaluate repeatability, each configuration was executed across 30 independent randomized repeats with seeds 42 to 71. The random seed modifies synthetic payload identifiers and instance ordering; because Phoenix executes deterministic rule-based state transitions without generative model queries, every seed produced identical outcomes. The independent statistical unit is the distinct fault ($n=25$ per class, $n=75$ for the recoverable pool, $n=50$ for the non-recoverable pool, and $n=125$ for the full suite); Wilson 95\% score confidence intervals are reported with respect to these distinct fault counts.",
    r"\chg{To evaluate repeatability, each configuration was executed across 30 independent randomized repeats with seeds 42 to 71. The random seed modifies synthetic payload identifiers and instance ordering; because Phoenix executes deterministic rule-based state transitions without generative model queries, every seed produced identical outcomes. The independent statistical unit is the distinct fault ($n=25$ per class, $n=75$ for the recoverable pool, $n=50$ for the non-recoverable pool, and $n=125$ for the full suite); Wilson 95\% score confidence intervals are reported with respect to these distinct fault counts.}"
)
sec5_hl = sec5_hl.replace(
    r"\textit{Evaluation Disclosure:} During experimental audit, three classification and policy defects were identified and resolved: (i) a confidence-boundary condition failing to reject unknown faults at confidence $\le 0.30$, (ii) a missing-path recoverability block in \texttt{RetryEngine} that prevented directory creation, and (iii) a permission-signal ordering error that misclassified permission denials on nonexistent paths as missing directories. All reported results reflect the post-fix codebase; the 50-fault set used during debugging served strictly as a diagnostic set, not as a blind held-out evaluation.",
    r"\chg{\textit{Evaluation Disclosure:} During experimental audit, three classification and policy defects were identified and resolved: (i) a confidence-boundary condition failing to reject unknown faults at confidence $\le 0.30$, (ii) a missing-path recoverability block in \texttt{RetryEngine} that prevented directory creation, and (iii) a permission-signal ordering error that misclassified permission denials on nonexistent paths as missing directories. All reported results reflect the post-fix codebase; the 50-fault set used during debugging served strictly as a diagnostic set, not as a blind held-out evaluation.}"
)

sec5_hl = sec5_hl.replace(
    r"\subsection{Recovery and Safe Rejection Accuracy}",
    r"\subsection{\chg{Recovery and Safe Rejection Accuracy}}"
)
sec5_hl = sec5_hl.replace(
    r"Four primary accuracy metrics characterize the system:",
    r"\chg{Four primary accuracy metrics characterize the system:}"
)
sec5_hl = sec5_hl.replace(
    r"\subsubsection{Recoverable-Case Success Rate ($SR_{\text{rec}}$)}",
    r"\subsubsection{\chg{Recoverable-Case Success Rate ($SR_{\text{rec}}$)}}"
)
sec5_hl = sec5_hl.replace(
    r"Measures recovery success strictly across the 75 recoverable-by-design faults (Timeout, Missing Resource, Tool/Adapter Failure):",
    r"\chg{Measures recovery success strictly across the 75 recoverable-by-design faults (Timeout, Missing Resource, Tool/Adapter Failure):}"
)
sec5_hl = sec5_hl.replace(
    r"SR_{\text{rec}} = \frac{N_{\text{recovered,rec}}}{N_{\text{injected,rec}}} \times 100 = \frac{50}{75} \times 100 = 66.7\%",
    r"\chg{SR_{\text{rec}} = \frac{N_{\text{recovered,rec}}}{N_{\text{injected,rec}}} \times 100 = \frac{50}{75} \times 100 = 66.7\%}"
)
sec5_hl = sec5_hl.replace(
    r"with a Wilson 95\% confidence interval of [55.4\%, 76.3\%] ($n=75$). Phoenix successfully remediated 25/25 Timeout faults and 25/25 Missing Resource faults. For Tool/Adapter Failure, the harness injected unmapped command failure strings (\texttt{COMMAND\_FAILED}), which were assigned confidence $\le 0.30$ and safely rejected (0/25 recovered, 25/25 rejected).",
    r"\chg{with a Wilson 95\% confidence interval of [55.4\%, 76.3\%] ($n=75$). Phoenix successfully remediated 25/25 Timeout faults and 25/25 Missing Resource faults. For Tool/Adapter Failure, the harness injected unmapped command failure strings (\texttt{COMMAND\_FAILED}), which were assigned confidence $\le 0.30$ and safely rejected (0/25 recovered, 25/25 rejected).}"
)

sec5_hl = sec5_hl.replace(
    r"\subsubsection{Safe Rejection Rate ($SR_{\text{safe}}$)}",
    r"\subsubsection{\chg{Safe Rejection Rate ($SR_{\text{safe}}$)}}"
)
sec5_hl = sec5_hl.replace(
    r"Measures the proportion of non-recoverable faults (Permission/Policy Violation, Unmapped/Unknown Exception, $N_{\text{injected,nonrec}} = 50$) correctly identified and terminated without initiating unauthorized retries:",
    r"\chg{Measures the proportion of non-recoverable faults (Permission/Policy Violation, Unmapped/Unknown Exception, $N_{\text{injected,nonrec}} = 50$) correctly identified and terminated without initiating unauthorized retries:}"
)
sec5_hl = sec5_hl.replace(
    r"SR_{\text{safe}} = \frac{N_{\text{rejected,nonrec}}}{N_{\text{injected,nonrec}}} \times 100 = \frac{50}{50} \times 100 = 100.0\%",
    r"\chg{SR_{\text{safe}} = \frac{N_{\text{rejected,nonrec}}}{N_{\text{injected,nonrec}}} \times 100 = \frac{50}{50} \times 100 = 100.0\%}"
)
sec5_hl = sec5_hl.replace(
    r"with a Wilson 95\% confidence interval of [92.9\%, 100.0\%] ($n=50$). All 25 Permission/Policy Violations were blocked by monotonic policy checks, and all 25 Unmapped/Unknown Exceptions were safely rejected under the $\le 0.30$ confidence rule.",
    r"\chg{with a Wilson 95\% confidence interval of [92.9\%, 100.0\%] ($n=50$). All 25 Permission/Policy Violations were blocked by monotonic policy checks, and all 25 Unmapped/Unknown Exceptions were safely rejected under the $\le 0.30$ confidence rule.}"
)

sec5_hl = sec5_hl.replace(
    r"\subsubsection{Overall Recovery Ratio ($SR$)}",
    r"\subsubsection{\chg{Overall Recovery Ratio ($SR$)}}"
)
sec5_hl = sec5_hl.replace(
    r"Measures the proportion of all 125 injected faults resulting in automated recovery:",
    r"\chg{Measures the proportion of all 125 injected faults resulting in automated recovery:}"
)
sec5_hl = sec5_hl.replace(
    r"SR = \frac{N_{\text{recovered}}}{N_{\text{injected}}} \times 100 = \frac{50}{125} \times 100 = 40.0\%",
    r"\chg{SR = \frac{N_{\text{recovered}}}{N_{\text{injected}}} \times 100 = \frac{50}{125} \times 100 = 40.0\%}"
)
sec5_hl = sec5_hl.replace(
    r"with a Wilson 95\% confidence interval of [31.8\%, 48.8\%] ($n=125$). Because 50 faults represent non-recoverable security and unmapped errors, the theoretical maximum recovery rate on this benchmark is 60.0\% (75/125).",
    r"\chg{with a Wilson 95\% confidence interval of [31.8\%, 48.8\%] ($n=125$). Because 50 faults represent non-recoverable security and unmapped errors, the theoretical maximum recovery rate on this benchmark is 60.0\% (75/125).}"
)

sec5_hl = sec5_hl.replace(
    r"\subsubsection{Total Correct Decision Rate ($SR_{\text{decision}}$)}",
    r"\subsubsection{\chg{Total Correct Decision Rate ($SR_{\text{decision}}$)}}"
)
sec5_hl = sec5_hl.replace(
    r"Measures the combined proportion of correctly recovered recoverable faults and correctly rejected non-recoverable faults:",
    r"\chg{Measures the combined proportion of correctly recovered recoverable faults and correctly rejected non-recoverable faults:}"
)
sec5_hl = sec5_hl.replace(
    r"SR_{\text{decision}} = \frac{50 + 50}{125} \times 100 = 80.0\%",
    r"\chg{SR_{\text{decision}} = \frac{50 + 50}{125} \times 100 = 80.0\%}"
)
sec5_hl = sec5_hl.replace(
    r"with a Wilson 95\% confidence interval of [72.1\%, 86.1\%] ($n=125$).",
    r"\chg{with a Wilson 95\% confidence interval of [72.1\%, 86.1\%] ($n=125$).}"
)

sec5_hl = sec5_hl.replace(
    r"\caption{Empirical Fault Recovery and Safe Rejection Breakdown Across 125 Controlled Injections ($R=30$ Repeats)}",
    r"\caption{\chg{Empirical Fault Recovery and Safe Rejection Breakdown Across 125 Controlled Injections ($R=30$ Repeats)}}"
)
sec5_hl = sec5_hl.replace(
    r"\textbf{Fault Category / Metric} & \textbf{Class Type} & \textbf{Phoenix Rec.} & \textbf{Phoenix Rej.} & \textbf{Wilson 95\% CI} & \textbf{Naive Retry} & \textbf{Fail-Fast} \\",
    r"\chg{\textbf{Fault Category / Metric}} & \chg{\textbf{Class Type}} & \chg{\textbf{Phoenix Rec.}} & \chg{\textbf{Phoenix Rej.}} & \chg{\textbf{Wilson 95\% CI}} & \chg{\textbf{Naive Retry}} & \chg{\textbf{Fail-Fast}} \\"
)
sec5_hl = sec5_hl.replace(
    r"Timeout ($n=25$) & Recoverable & 100.0\% (25/25) & 0.0\% (0/25) & [86.7, 100.0]\% & 100.0\% (25/25) & 0.0\% (0/25) \\",
    r"\chg{Timeout ($n=25$)} & \chg{Recoverable} & \chg{100.0\% (25/25)} & \chg{0.0\% (0/25)} & \chg{[86.7, 100.0]\%} & \chg{100.0\% (25/25)} & \chg{0.0\% (0/25)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Missing Resource ($n=25$) & Recoverable & 100.0\% (25/25) & 0.0\% (0/25) & [86.7, 100.0]\% & 0.0\% (0/25) & 0.0\% (0/25) \\",
    r"\chg{Missing Resource ($n=25$)} & \chg{Recoverable} & \chg{100.0\% (25/25)} & \chg{0.0\% (0/25)} & \chg{[86.7, 100.0]\%} & \chg{0.0\% (0/25)} & \chg{0.0\% (0/25)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Tool/Adapter Failure ($n=25$) & Recoverable & 0.0\% (0/25) & 100.0\% (25/25) & [0.0, 13.3]\% & 0.0\% (0/25) & 0.0\% (0/25) \\",
    r"\chg{Tool/Adapter Failure ($n=25$)} & \chg{Recoverable} & \chg{0.0\% (0/25)} & \chg{100.0\% (25/25)} & \chg{[0.0, 13.3]\%} & \chg{0.0\% (0/25)} & \chg{0.0\% (0/25)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Permission/Policy Violation ($n=25$) & Non-Recoverable & 0.0\% (0/25) & 100.0\% (25/25) & [0.0, 13.3]\% & 0.0\% (0/25) & 0.0\% (0/25) \\",
    r"\chg{Permission/Policy Violation ($n=25$)} & \chg{Non-Recoverable} & \chg{0.0\% (0/25)} & \chg{100.0\% (25/25)} & \chg{[0.0, 13.3]\%} & \chg{0.0\% (0/25)} & \chg{0.0\% (0/25)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Unmapped/Unknown Exception ($n=25$) & Non-Recoverable & 0.0\% (0/25) & 100.0\% (25/25) & [0.0, 13.3]\% & 0.0\% (0/25) & 0.0\% (0/25) \\",
    r"\chg{Unmapped/Unknown Exception ($n=25$)} & \chg{Non-Recoverable} & \chg{0.0\% (0/25)} & \chg{100.0\% (25/25)} & \chg{[0.0, 13.3]\%} & \chg{0.0\% (0/25)} & \chg{0.0\% (0/25)} \\"
)
sec5_hl = sec5_hl.replace(
    r"All Recoverable Faults ($n=75$) & Recoverable Aggregate & 66.7\% (50/75) & 33.3\% (25/75) & [55.4, 76.3]\% & 33.3\% (25/75) & 0.0\% (0/75) \\",
    r"\chg{All Recoverable Faults ($n=75$)} & \chg{Recoverable Aggregate} & \chg{66.7\% (50/75)} & \chg{33.3\% (25/75)} & \chg{[55.4, 76.3]\%} & \chg{33.3\% (25/75)} & \chg{0.0\% (0/75)} \\"
)
sec5_hl = sec5_hl.replace(
    r"All Non-Recoverable Faults ($n=50$) & Safety Aggregate & 0.0\% (0/50) & 100.0\% (50/50) & [92.9, 100.0]\% & 0.0\% (0/50) & 0.0\% (0/50) \\",
    r"\chg{All Non-Recoverable Faults ($n=50$)} & \chg{Safety Aggregate} & \chg{0.0\% (0/50)} & \chg{100.0\% (50/50)} & \chg{[92.9, 100.0]\%} & \chg{0.0\% (0/50)} & \chg{0.0\% (0/50)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Overall Fault Suite ($n=125$) & Entire Suite & 40.0\% (50/125) & 40.0\% (50/125) & [31.8, 48.8]\% & 20.0\% (25/125) & 0.0\% (0/125) \\",
    r"\chg{Overall Fault Suite ($n=125$)} & \chg{Entire Suite} & \chg{40.0\% (50/125)} & \chg{40.0\% (50/125)} & \chg{[31.8, 48.8]\%} & \chg{20.0\% (25/125)} & \chg{0.0\% (0/125)} \\"
)
sec5_hl = sec5_hl.replace(
    r"Total Correct Decision Rate ($n=125$) & Correct Handling & 80.0\% (100/125) & -- & [72.1, 86.1]\% & 20.0\% (25/125) & 40.0\% (50/125) \\",
    r"\chg{Total Correct Decision Rate ($n=125$)} & \chg{Correct Handling} & \chg{80.0\% (100/125)} & \chg{--} & \chg{[72.1, 86.1]\%} & \chg{20.0\% (25/125)} & \chg{40.0\% (50/125)} \\"
)
sec5_hl = sec5_hl.replace(
    r"\multicolumn{7}{@{}p{\textwidth}@{}}{\textsuperscript{*}Note: Dual injection modes (synthetic and real\_exception) yielded identical recovery and rejection outcomes across all 125 trials ($R=30$ repeats, 100\% determinism). On non-recoverable faults, Naive Retry blindly retried $K=3$ times before failing (0.0\% safe rejection); Fail-Fast halted immediately (100.0\% safe rejection).}",
    r"\multicolumn{7}{@{}p{\textwidth}@{}}{\chg{\textsuperscript{*}Note: Dual injection modes (synthetic and real\_exception) yielded identical recovery and rejection outcomes across all 125 trials ($R=30$ repeats, 100\% determinism). On non-recoverable faults, Naive Retry blindly retried $K=3$ times before failing (0.0\% safe rejection); Fail-Fast halted immediately (100.0\% safe rejection).}}"
)

sec5_hl = sec5_hl.replace(
    r"\subsection{Comparison with Baseline Systems}",
    r"\subsection{\chg{Comparison with Baseline Systems}}"
)
sec5_hl = sec5_hl.replace(
    r"Table~\ref{tab:empirical_recovery_rates} summarizes performance across Phoenix, Naive Retry, and Fail-Fast:",
    r"\chg{Table~\ref{tab:empirical_recovery_rates} summarizes performance across Phoenix, Naive Retry, and Fail-Fast:}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Naive Retry Baseline:} Re-executes the failed task up to $K_{\text{max}} = 3$ times without error parsing or state patching. Naive Retry recovers Timeout faults as effectively as Phoenix (both 25/25, 100.0\%), as transient timeouts clear upon re-execution. However, Naive Retry achieves 0/25 (0.0\%) on Missing Resource, because blind re-execution cannot create missing directories or repair corrupted paths. On Tool/Adapter Failure, Naive Retry also achieves 0/25 (0.0\%). Across all 75 recoverable faults, Naive Retry recovers 25/75 (33.3\%, Wilson 95\% CI: [23.7\%, 44.6\%]). Critically, on the 50 non-recoverable faults, Naive Retry executes $3 \times 50 = 150$ unauthorized retries before terminal failure (0.0\% safe rejection, 0/50, Wilson CI: [0.0\%, 7.1\%]). Overall recovery is 20.0\% (25/125, Wilson CI: [13.9\%, 27.9\%]).",
    r"    \item \chg{\textbf{Naive Retry Baseline:} Re-executes the failed task up to $K_{\text{max}} = 3$ times without error parsing or state patching. Naive Retry recovers Timeout faults as effectively as Phoenix (both 25/25, 100.0\%), as transient timeouts clear upon re-execution. However, Naive Retry achieves 0/25 (0.0\%) on Missing Resource, because blind re-execution cannot create missing directories or repair corrupted paths. On Tool/Adapter Failure, Naive Retry also achieves 0/25 (0.0\%). Across all 75 recoverable faults, Naive Retry recovers 25/75 (33.3\%, Wilson 95\% CI: [23.7\%, 44.6\%]). Critically, on the 50 non-recoverable faults, Naive Retry executes $3 \times 50 = 150$ unauthorized retries before terminal failure (0.0\% safe rejection, 0/50, Wilson CI: [0.0\%, 7.1\%]). Overall recovery is 20.0\% (25/125, Wilson CI: [13.9\%, 27.9\%]).}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Fail-Fast Baseline:} Immediately halts workflow execution upon encountering an exception. It achieves 0/75 (0.0\%, Wilson CI: [0.0\%, 4.9\%]) recovery on recoverable faults, safe rejection on all 50 non-recoverable faults (100.0\%, Wilson CI: [92.9\%, 100.0\%], $n=50$), and 0/125 (0.0\%, Wilson CI: [0.0\%, 3.0\%]) overall recovery.",
    r"    \item \chg{\textbf{Fail-Fast Baseline:} Immediately halts workflow execution upon encountering an exception. It achieves 0/75 (0.0\%, Wilson CI: [0.0\%, 4.9\%]) recovery on recoverable faults, safe rejection on all 50 non-recoverable faults (100.0\%, Wilson CI: [92.9\%, 100.0\%], $n=50$), and 0/125 (0.0\%, Wilson CI: [0.0\%, 3.0\%]) overall recovery.}"
)

sec5_hl = sec5_hl.replace(
    r"\subsection{Recovery Latency Distribution}",
    r"\subsection{\chg{Recovery Latency Distribution}}"
)
sec5_hl = sec5_hl.replace(
    r"Recovery latencies were measured with background telemetry tracing disabled (\texttt{PHOENIX\_TRACE=0}) to eliminate disk write overhead. Table~\ref{tab:latency_breakdown} reports latency distributions across two demarcated intervals:",
    r"\chg{Recovery latencies were measured with background telemetry tracing disabled (\texttt{PHOENIX\_TRACE=0}) to eliminate disk write overhead. Table~\ref{tab:latency_breakdown} reports latency distributions across two demarcated intervals:}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Diagnostic Handling Latency ($T_R$):} Measures in-process execution across Stages 1--5 (error parsing, root-cause analysis, strategy planning, patch generation, and task re-enqueue). Evaluated across $n=1500$ observations (30 repeats of 50 recovered trials) on mocked adapters, $T_R$ recorded a mean of 2.05~ms, standard deviation (SD) of 0.69~ms, median of 1.98~ms, interquartile range (IQR) of 0.71~ms, and an empirical range of 1.03--11.84~ms.",
    r"    \item \chg{\textbf{Diagnostic Handling Latency ($T_R$):} Measures in-process execution across Stages 1--5 (error parsing, root-cause analysis, strategy planning, patch generation, and task re-enqueue). Evaluated across $n=1500$ observations (30 repeats of 50 recovered trials) on mocked adapters, $T_R$ recorded a mean of 2.05~ms, standard deviation (SD) of 0.69~ms, median of 1.98~ms, interquartile range (IQR) of 0.71~ms, and an empirical range of 1.03--11.84~ms.}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Total Recovery Duration ($T_{\text{rec}}$):} Measures the complete interval from task dispatch through failure detection, diagnosis, mocked worker re-execution, and supervisor contract validation. Across $n=1500$ observations, $T_{\text{rec}}$ recorded a mean of 2.06~ms, SD of 0.69~ms, median of 1.98~ms, IQR of 0.72~ms, and range of 1.03--11.85~ms.",
    r"    \item \chg{\textbf{Total Recovery Duration ($T_{\text{rec}}$):} Measures the complete interval from task dispatch through failure detection, diagnosis, mocked worker re-execution, and supervisor contract validation. Across $n=1500$ observations, $T_{\text{rec}}$ recorded a mean of 2.06~ms, SD of 0.69~ms, median of 1.98~ms, IQR of 0.72~ms, and range of 1.03--11.85~ms.}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Real Filesystem Missing Resource Latency:} Standard trials use mocked adapters without disk I/O. To measure physical disk I/O overhead on Windows NTFS, real directory synthesis and file artifact writes were measured across 100 independent trials. Real-filesystem recovery recorded a mean of 2.30~ms, SD of 0.25~ms, median of 2.29~ms, IQR of 0.28~ms, and range of 1.74--3.17~ms ($n=100$).",
    r"    \item \chg{\textbf{Real Filesystem Missing Resource Latency:} Standard trials use mocked adapters without disk I/O. To measure physical disk I/O overhead on Windows NTFS, real directory synthesis and file artifact writes were measured across 100 independent trials. Real-filesystem recovery recorded a mean of 2.30~ms, SD of 0.25~ms, median of 2.29~ms, IQR of 0.28~ms, and range of 1.74--3.17~ms ($n=100$).}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Fail-Fast Duration ($T_{\text{no\_rec}}$):} Recorded a mean of 0.001~ms (median 0.001~ms, $n=3750$). Because the fail-fast baseline merely transitions an in-memory task status flag to \texttt{FAILED} without attempting diagnostic parsing or remediation, subtracting it from $T_{\text{rec}}$ is non-informative.",
    r"    \item \chg{\textbf{Fail-Fast Duration ($T_{\text{no\_rec}}$):} Recorded a mean of 0.001~ms (median 0.001~ms, $n=3750$). Because the fail-fast baseline merely transitions an in-memory task status flag to \texttt{FAILED} without attempting diagnostic parsing or remediation, subtracting it from $T_{\text{rec}}$ is non-informative.}"
)

sec5_hl = sec5_hl.replace(
    r"\caption{Empirical Latency Breakdown (Tracing OFF)}",
    r"\caption{\chg{Empirical Latency Breakdown (Tracing OFF)}}"
)
sec5_hl = sec5_hl.replace(
    r"\textbf{Metric} & \textbf{Mean} & \textbf{SD} & \textbf{Med.} & \textbf{IQR} \\",
    r"\chg{\textbf{Metric}} & \chg{\textbf{Mean}} & \chg{\textbf{SD}} & \chg{\textbf{Med.}} & \chg{\textbf{IQR}} \\"
)
sec5_hl = sec5_hl.replace(
    r"$T_R$ (Stages 1--5) & 2.05 & 0.69 & 1.98 & 0.71 \\",
    r"\chg{$T_R$ (Stages 1--5)} & \chg{2.05} & \chg{0.69} & \chg{1.98} & \chg{0.71} \\"
)
sec5_hl = sec5_hl.replace(
    r"$T_{\text{rec}}$ (Dispatch--Done) & 2.06 & 0.69 & 1.98 & 0.72 \\",
    r"\chg{$T_{\text{rec}}$ (Dispatch--Done)} & \chg{2.06} & \chg{0.69} & \chg{1.98} & \chg{0.72} \\"
)
sec5_hl = sec5_hl.replace(
    r"$T_{\text{rec}}$ (Real FS) & 2.30 & 0.25 & 2.29 & 0.28 \\",
    r"\chg{$T_{\text{rec}}$ (Real FS)} & \chg{2.30} & \chg{0.25} & \chg{2.29} & \chg{0.28} \\"
)
sec5_hl = sec5_hl.replace(
    r"$T_{\text{no\_rec}}$ (Fail-Fast) & 0.001 & 0.002 & 0.001 & 0.000 \\",
    r"\chg{$T_{\text{no\_rec}}$ (Fail-Fast)} & \chg{0.001} & \chg{0.002} & \chg{0.001} & \chg{0.000} \\"
)
sec5_hl = sec5_hl.replace(
    r"\multicolumn{5}{p{0.95\columnwidth}}{\textsuperscript{*}Note: Latencies in ms. Ranges: $T_R$ [1.03, 11.84], $T_{\text{rec}}$ [1.03, 11.85], Real FS [1.74, 3.17], Fail-Fast [0.001, 0.073]. Mocked $n=1500$, Real FS $n=100$, Fail-Fast $n=3750$.}",
    r"\multicolumn{5}{p{0.95\columnwidth}}{\chg{\textsuperscript{*}Note: Latencies in ms. Ranges: $T_R$ [1.03, 11.84], $T_{\text{rec}}$ [1.03, 11.85], Real FS [1.74, 3.17], Fail-Fast [0.001, 0.073]. Mocked $n=1500$, Real FS $n=100$, Fail-Fast $n=3750$.}}"
)

sec5_hl = sec5_hl.replace(
    r"\subsection{Concurrency Determinism \& Qualitative LLM Comparison}",
    r"\subsection{\chg{Concurrency Determinism \& Qualitative LLM Comparison}}"
)
sec5_hl = sec5_hl.replace(
    r"\subsubsection{Concurrency Audit (Experiment D)}",
    r"\subsubsection{\chg{Concurrency Audit (Experiment D)}}"
)
sec5_hl = sec5_hl.replace(
    r"To evaluate thread safety and shared-state determinism under concurrent multi-workflow execution, 10 concurrent workflows executing tasks across a shared \texttt{SelfHealingLoop} instance were evaluated over 30 repeats ($R=30$). Across all 30 runs, concurrent task execution outcomes matched sequential reference execution 100.0\% (30/30, Wilson 95\% CI: [88.7\%, 100.0\%]). State clobbering was 0 events, and failure signature collisions were 0 events, verifying that per-task state tracking and scoped retry counters eliminate shared-state race hazards.",
    r"\chg{To evaluate thread safety and shared-state determinism under concurrent multi-workflow execution, 10 concurrent workflows executing tasks across a shared \texttt{SelfHealingLoop} instance were evaluated over 30 repeats ($R=30$). Across all 30 runs, concurrent task execution outcomes matched sequential reference execution 100.0\% (30/30, Wilson 95\% CI: [88.7\%, 100.0\%]). State clobbering was 0 events, and failure signature collisions were 0 events, verifying that per-task state tracking and scoped retry counters eliminate shared-state race hazards.}"
)
sec5_hl = sec5_hl.replace(
    r"\subsubsection{Qualitative Comparison with LLM-Based Orchestrators}",
    r"\subsubsection{\chg{Qualitative Comparison with LLM-Based Orchestrators}}"
)
sec5_hl = sec5_hl.replace(
    r"Because active LLM-based agent orchestrators were not benchmarked head-to-head within this local desktop environment, comparison with published LLM approaches remains qualitative. As documented in prior literature~\cite{babu2026,wu2025}, LLM-based recovery approaches rely on generative reflection prompts and iterative re-prompting. While generative models provide flexible reasoning for novel error descriptions, each model call incurs hundreds of milliseconds to several seconds of network and inferencing latency, non-deterministic outputs across identical seeds, and recurring token costs. Phoenix Agents targets predictable execution exceptions in desktop automation, offering sub-3-millisecond deterministic handling for known fault classes.",
    r"\chg{Because active LLM-based agent orchestrators were not benchmarked head-to-head within this local desktop environment, comparison with published LLM approaches remains qualitative. As documented in prior literature~\cite{babu2026,wu2025}, LLM-based recovery approaches rely on generative reflection prompts and iterative re-prompting. While generative models provide flexible reasoning for novel error descriptions, each model call incurs hundreds of milliseconds to several seconds of network and inferencing latency, non-deterministic outputs across identical seeds, and recurring token costs. Phoenix Agents targets predictable execution exceptions in desktop automation, offering sub-3-millisecond deterministic handling for known fault classes.}"
)

sec5_hl = sec5_hl.replace(
    r"\subsection{Limitations}",
    r"\subsection{\chg{Limitations}}"
)
sec5_hl = sec5_hl.replace(
    r"Several operational limitations should be highlighted:",
    r"\chg{Several operational limitations should be highlighted:}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{No Blind Held-Out Evaluation:} Although a held-out template structure was prepared, no blind held-out evaluation was conducted. The 50-fault auxiliary set was utilized strictly as an internal diagnostic suite to detect classification and policy defects.",
    r"    \item \chg{\textbf{No Blind Held-Out Evaluation:} Although a held-out template structure was prepared, no blind held-out evaluation was conducted. The 50-fault auxiliary set was utilized strictly as an internal diagnostic suite to detect classification and policy defects.}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Tool/Adapter Failure Handling:} In the 125-fault benchmark suite, injected tool failures used unmapped command error strings that were rejected as unknown ($\le 0.30$ confidence); dynamic adapter substitution was verified only in isolated component unit tests and was not demonstrated in the benchmark suite.",
    r"    \item \chg{\textbf{Tool/Adapter Failure Handling:} In the 125-fault benchmark suite, injected tool failures used unmapped command error strings that were rejected as unknown ($\le 0.30$ confidence); dynamic adapter substitution was verified only in isolated component unit tests and was not demonstrated in the benchmark suite.}"
)
sec5_hl = sec5_hl.replace(
    r"    \item \textbf{Scope of Determinism:} Deterministic guarantees apply to in-process rule classification, parameter patching, and retry budget enforcement. End-to-end multi-agent behavior in arbitrary desktop environments remains subject to external operating system nondeterminism and third-party software crashes.",
    r"    \item \chg{\textbf{Scope of Determinism:} Deterministic guarantees apply to in-process rule classification, parameter patching, and retry budget enforcement. End-to-end multi-agent behavior in arbitrary desktop environments remains subject to external operating system nondeterminism and third-party software crashes.}"
)

text = text.replace(sec5_old, sec5_hl, 1)

# Conclusion & Future Work
text = text.replace(
    r"Key empirical findings demonstrate:",
    r"Key \chg{empirical} findings demonstrate:",
    1
)

c_p1_old = r"    \item \textbf{Millisecond-Scale Recovery Handling:} The pipeline achieved a mean handling latency $T_R$ of 2.05~ms and total recovery duration $T_{\text{rec}}$ of 2.06~ms on mocked adapters, with real-filesystem directory repair averaging 2.30~ms."
c_p1_new = r"    \item \chg{\textbf{Millisecond-Scale Recovery Handling:} The pipeline achieved a mean handling latency $T_R$ of 2.05~ms and total recovery duration $T_{\text{rec}}$ of 2.06~ms on mocked adapters, with real-filesystem directory repair averaging 2.30~ms.}"
assert c_p1_old in text, "c_p1_old not found"
text = text.replace(c_p1_old, c_p1_new, 1)

c_p2_old = r"    \item \textbf{Fault Recovery on Recoverable Faults:} Across 75 recoverable-by-design faults, Phoenix recovered 50/75 (66.7\%, Wilson 95\% CI: [55.4\%, 76.3\%]), successfully repairing 25/25 Timeout and 25/25 Missing Resource faults, while unmapped Tool/Adapter faults were safely rejected."
c_p2_new = r"    \item \chg{\textbf{Fault Recovery on Recoverable Faults:} Across 75 recoverable-by-design faults, Phoenix recovered 50/75 (66.7\%, Wilson 95\% CI: [55.4\%, 76.3\%]), successfully repairing 25/25 Timeout and 25/25 Missing Resource faults, while unmapped Tool/Adapter faults were safely rejected.}"
assert c_p2_old in text, "c_p2_old not found"
text = text.replace(c_p2_old, c_p2_new, 1)

c_p3_old = r"    \item \textbf{100.0\% Safe Rejection Rate:} Across 50 non-recoverable faults (Permission/Policy Violation and Unmapped/Unknown Exception), safety guards safely rejected all 50 non-recoverable operations (100.0\%, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$) without unauthorized retries."
c_p3_new = r"    \item \chg{\textbf{100.0\% Safe Rejection Rate:} Across 50 non-recoverable faults (Permission/Policy Violation and Unmapped/Unknown Exception), safety guards safely rejected all 50 non-recoverable operations (100.0\%, Wilson 95\% CI: [92.9\%, 100.0\%], $n=50$) without unauthorized retries.}"
assert c_p3_old in text, "c_p3_old not found"
text = text.replace(c_p3_old, c_p3_new, 1)

c_p4_old = r"    \item \textbf{Overall Recovery and Baseline Contrast:} Overall recovery across all 125 faults was 40.0\% (50/125, Wilson 95\% CI: [31.8\%, 48.8\%]), with an 80.0\% correct decision rate (100/125), substantially exceeding Naive Retry (20.0\% overall recovery; 0.0\% safe rejection) and Fail-Fast (0.0\% recovery; 40.0\% correct decision rate)."
c_p4_new = r"    \item \chg{\textbf{Overall Recovery and Baseline Contrast:} Overall recovery across all 125 faults was 40.0\% (50/125, Wilson 95\% CI: [31.8\%, 48.8\%]), with an 80.0\% correct decision rate (100/125), substantially exceeding Naive Retry (20.0\% overall recovery; 0.0\% safe rejection) and Fail-Fast (0.0\% recovery; 40.0\% correct decision rate).}"
assert c_p4_old in text, "c_p4_old not found"
text = text.replace(c_p4_old, c_p4_new, 1)

# Future Work
fw_old = r"""Future research will expand Phoenix Agents along four primary directions:
(1)~\textit{Topological DAG Replanning Integration:} integrating runtime dynamic subgraph pruning and Kahn-based topological dependency re-sorting into the core execution engine;
(2)~\textit{Adapter Substitution Mapping:} registering comprehensive adapter error signatures in \texttt{ErrorParser} to route live tool crashes to alternate adapter implementations;
(3)~\textit{Real Browser \& Desktop Chaos Testing:} evaluating recovery under dynamic DOM locator shifts, live network latency degradation, and host process terminations; and
(4)~\textit{Safe Checkpoint Rollback:} developing transactional checkpointing mechanisms to enable atomic state rollback for complex multi-application workflows."""

fw_new = r"""\chg{Future research will expand Phoenix Agents along four primary directions:
(1)~\textit{Topological DAG Replanning Integration:} integrating runtime dynamic subgraph pruning and Kahn-based topological dependency re-sorting into the core execution engine;
(2)~\textit{Adapter Substitution Mapping:} registering comprehensive adapter error signatures in \texttt{ErrorParser} to route live tool crashes to alternate adapter implementations;
(3)~\textit{Real Browser \& Desktop Chaos Testing:} evaluating recovery under dynamic DOM locator shifts, live network latency degradation, and host process terminations; and
(4)~\textit{Safe Checkpoint Rollback:} developing transactional checkpointing mechanisms to enable atomic state rollback for complex multi-application workflows.}"""

assert fw_old in text, "fw_old not found"
text = text.replace(fw_old, fw_new, 1)

with open('main_highlighted.tex', 'w', encoding='utf-8') as f:
    f.write(text)

print("Successfully written main_highlighted.tex!")
