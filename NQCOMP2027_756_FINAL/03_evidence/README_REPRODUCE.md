# Reproducibility & Artifact Guide (`paper-freeze-v4`)

**Paper:** *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation* (NQCOMP 2027, Paper ID 756)  
**Frozen Git Tag:** `paper-freeze-v4`  
**Frozen Commit Hash:** `82b5128c4ca513a5200ecda099cf8b9d95c17a18`

---

## 1. What This Project Is
Phoenix Agents (part of AetherPhoenix) is a multi-agent desktop automation platform featuring an in-process, deterministic 5-stage self-healing subsystem (`ErrorParser`, `RootCauseAnalyzer`, `RecoveryPlanner`, `PatchGenerator`, `RetryEngine`) coordinated over an asynchronous `asyncio` EventBus and validated by a supervisory contract engine (`SupervisorAgent`).

---

## 2. Environment Specification
- **Operating System:** Windows 11 Home (Build 10.0.26300)
- **CPU / RAM:** AMD Ryzen 7 8845HS (16 logical threads), 15.26 GB RAM
- **Python Runtime:** Python `3.14.4`
- **Locked Dependencies:** See `requirements-lock.txt` (68+ locked packages, including `fastapi`, `pydantic`, `pytest`, `playwright`, `pyautogui`, `pywinauto`, `sqlalchemy`, `httpx`, `reportlab`, `python-pptx`).

```powershell
# Setup virtual environment
python -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
pip install -r requirements-lock.txt
```

---

## 3. Exact Commands to Reproduce `experiments/results/summary.csv`

```powershell
# 1. Core 125-fault suite, latency breakdown (PHOENIX_TRACE=0), concurrency audit, and adversarial safety
python experiments/run_checkpoint6_evaluation.py

# 2. Scenario round (S1 worked examples, S2 real adapters, S3 10/20-task graphs, S4 additional faults)
python experiments/run_checkpoint7.py

# 3. Local test server Playwright case study & safety traps (Checkpoint 8)
python experiments/run_case_study.py

# 4. Compute latency statistics from tracing runs
python experiments/compute_trace_latencies.py
```

All reconciled headline numbers are stored in `experiments/results/summary.csv`, `experiments/results/step0_latencies.json`, `experiments/results/checkpoint6_results.json`, `experiments/results/checkpoint7_results.json`, and `experiments/results/case_study_results.json`.

---

## 4. Known Limitations & Snapshot Test Suite Results
Running the full `pytest` suite on `REPO_SNAPSHOT/backend` (`paper-freeze-v4`) produced:
- **Result:** **1,049 passed, 21 failed, 2 warnings** in `322.57s` (`1,070` total tests; compared to `1,032 passed, 21 failed` in the pre-upgrade baseline `experiments/baseline_test_suite_pre_upgrade.log`, reflecting **+17 new passing unit tests** added for tracing, fault injection, state isolation, and B1–B3 bugfixes; note that the actual failing-test count is **21**, not 22).

All **21 failing tests** are outside the core self-healing unit suite and fail due to unapproved interactive permission gates (30 s timeout), live desktop/PowerPoint/LLM E2E dependencies, path containment, or outdated mocks:

1. **Live Desktop / PowerPoint / Document E2E Required (4 tests):**
   - `tests/agents/worker/test_document_worker.py::TestDocumentWorkerAgent::test_document_worker_successful_task_execution`
   - `tests/regression/test_bug1_ppt_loop.py::test_ppt_5_slide_e2e_valid_pptx`
   - `tests/regression/test_bug2_pdf_search_and_generation.py::test_pdf_generation_e2e_and_contract_validation`
   - `tests/integration/test_automation_integration.py::test_planner_generates_browser_and_desktop_tasks`
2. **Live LLM / Planner / Chat E2E & Outdated Mocks (11 tests):**
   - `tests/api/test_planner.py::test_planner_delete_downloads`
   - `tests/api/test_planner.py::test_planner_clarification_loop`
   - `tests/api/test_planner.py::test_session_isolation`
   - `tests/integration/test_automation_integration.py::test_permission_approval_flow_allows_execution`
   - `tests/integration/test_automation_integration.py::test_automation_failure_reports_to_supervisor_and_triggers_healing`
   - `tests/integration/test_sprint10_pipeline_integration.py::test_permission_required_and_approved`
   - `tests/performance/test_resource_telemetry.py::test_llm_planner_resource_telemetry`
   - `tests/performance/test_resource_telemetry.py::test_planner_agent_resource_telemetry`
   - `tests/regression/test_bug4_organizer_routing.py::test_organizer_preset_and_clarified_goal_decomposes_to_file_explorer_dag`
   - `tests/regression/test_chat_endpoint_e2e.py::test_chat_message_directory_inspection`
   - `tests/regression/test_workflow_output_presentation.py::test_list_folders_in_d_drive_end_to_end`
3. **Path Handling / Security Containment & Outdated Worker/Observability Mocks (6 tests):**
   - `tests/core/test_security_audit.py::test_file_explorer_path_containment`
   - `tests/tools/test_file_explorer.py::test_path_validation`
   - `tests/tools/test_file_explorer.py::test_create_folder_permission_denied`
   - `tests/agents/worker/test_worker_agent_scenarios.py::test_worker_invalid_tool_missing_tool_name`
   - `tests/agents/worker/test_worker_core.py::test_missing_required_tool`
   - `tests/services/test_observability.py::test_get_stats_and_workflows[asyncio]`
