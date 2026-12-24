# AetherPhoenix — AI Desktop Assistant

> An autonomous multi-agent desktop assistant platform capable of goal understanding, task planning, interactive clarification, secure execution, continuous supervision, self-healing, and multi-format document export.

---

## 📌 Implementation Status Matrix

| Subsystem / Feature | Status | Description |
| :--- | :---: | :--- |
| **Multi-Agent Architecture** | ✅ Implemented | Planner, Worker, Supervisor, and Healing agents integrated via Pipeline Orchestrator. |
| **Planner & Goal Engine** | ✅ Implemented | Goal parsing, clarification engine, DAG task decomposition, risk analysis, and priority ranking. |
| **Worker Execution Engine** | ✅ Implemented | Capability Registry & Tool Adapters (Browser, Desktop, File System, OCR, PDF/PPTX Export, Web Research, PowerShell). Typed DOM-first browser actions behind `DOM_BROWSER_ENABLED` (default `False`). |
| **Supervisor Agent** | ✅ Implemented | Step validation, outcome quality checks, and real-time failure detection. |
| **Self-Healing Loop** | ✅ Implemented | Root cause analysis, error classification, dynamic retry strategy, and recovery plan execution. |
| **Permission System & Safe Mode** | ✅ Implemented | Fine-grained permission approvals, safe execution policies, URL scheme validation, and restricted hotkey enforcement. |
| **Memory & RAG Pipeline** | ✅ Implemented | Conversation memory, task history persistence, vector embeddings (FAISS/ChromaDB), and context retrieval. |
| **Frontend Web Dashboard** | ✅ Implemented | React 19 + TypeScript + Tailwind CSS interface featuring interactive chat, plan review, permission approvals, and observability. |
| **Export Engine** | ✅ Implemented | PDF generation (ReportLab), PowerPoint generation (`python-pptx`), JSON, and Markdown artifact exports. |
| **Browser Extension Integration** | 🟡 Partially Implemented | WebSocket bridge and API contract established; live store extension installation pending. |
| **Distributed Multi-Worker Execution** | 🔮 Planned | Scaling execution across multiple remote worker nodes (Version 2.0). |
| **Plugin Marketplace** | 🔮 Planned | Community plugin distribution ecosystem (Version 2.0). |

---

## 🌐 Live Browser Automation: What Works & What Does Not (Measured)

All new browser, vision, live-view, memory, and state-safety features are gated behind feature flags in `backend/app/core/config.py` that default to **`False`**:
- `DOM_BROWSER_ENABLED=false`
- `VISION_CONTROL_ENABLED=false`
- `LIVE_AGENT_VIEW_ENABLED=false`
- `MEMORY_ASSISTED_HEALING_ENABLED=false`
- `VERIFY_BEFORE_RETRY_ENABLED=false`

| Capability | Status | Measured Result / Evidence |
| :--- | :---: | :--- |
| **Typed DOM-First Browser Actions** | ✅ Works | **20/20 (100.0%)** across all 8 local fixture tasks (`login`, `signup_validation`, `wizard`, `upload`, `overlays_delayed`, `iframe`, `slow_endpoint`, `tabs_keys_observe`) in `tests/tools/test_phase1_dom_acceptance.py` |
| **Path-With-Spaces Decomposer Fix** | ✅ Works | **3/3** unit tests passing in `tests/planner/test_decomposer_paths.py` |
| **Vision & Mouse/Keyboard Fallback** | ✅ Works | **20/20 (100.0%)** across all 4 broken-DOM-locator fixture tasks (`broken_login`, `broken_signup`, `broken_wizard`, `broken_overlays`) with sensitive-field screenshot redaction in `tests/tools/test_phase2_vision_acceptance.py` |
| **Live Agent View & Safe UI Timeout** | ✅ Works | **4/4** backend tests (`tests/tools/test_phase3_live_agent.py`) + **1/1** frontend test (`LiveAgentPage.test.tsx`) + Vite build passing |
| **4-Type Local Memory & PII Blocklist** | ✅ Works | **4/4** tests passing (`tests/memory/test_phase4_agent_memory.py`); blocks passwords, OTP, CVV, card, Aadhaar, PAN, bank accounts |
| **Verify-Before-Retry Order Safety** | ✅ Works | **25/25 completions, 0 duplicates, 0 lost orders** (`phoenix_with_guard`) vs **75 duplicates** (`naive_retry` / `phoenix_without_guard`) and **25 lost** (`fail_fast`) in `tests/tools/test_phase5_order_safety.py` |
| **5 Scripted Fixture Demos** | ✅ Works | **1/1** end-to-end demo suite passing (`tests/tools/test_phase6_demos.py`) |
| **FAISS Vector Index / Tesseract OCR** | 🟡 Fallback | `faiss` and `tesseract` are not installed in this environment; `AgentMemoryStore` uses `numpy` cosine similarity and `VisionClient` falls back cleanly |
| **Generic Unqualified Form Planner** | 🔴 Limited | Plain `"fill this registration form"` without a URL still triggers clarification in `PlannerAgent` (`DIAGNOSIS.md`); live open-web CAPTCHA bypass is intentionally unsupported (handed to user via Takeover mode) |

### Browser Engine v2 (`browser_engine/` — Deterministic Playwright A11y Engine)
To enable the Playwright accessibility-tree browser engine (`Apache-2.0`, deterministic and LLM-free by default, `12/12` on the local benchmark in `docs/browser-benchmark.md`), set in `backend/.env` or environment:
```bash
# Enable Browser Engine v2 (deterministic, LLM-free by default, auto-stops on sign-in/auth)
set BROWSER_ENGINE_V2_ENABLED=true
# Optional off-by-default LLM step planning & single-step fallback (Gemini / Ollama / OpenRouter / OpenAI)
set BROWSER_LLM_PLANNER_ENABLED=false
set BROWSER_LLM_FALLBACK_ENABLED=false
```
**One-command rollback to legacy behaviour:**
```bash
set BROWSER_ENGINE_V2_ENABLED=false
```

---

## 🚀 Quick Start Guide

### Prerequisites
- **Python**: `3.10` or higher
- **Node.js**: `18.0` or higher (npm `9+`)
- **OS**: Windows 10/11 (for Desktop & PowerShell automation capabilities)

---

### 1. Repository Setup

```bash
git clone https://github.com/KAUSHALK123/AetherPhoenix.git
cd AetherPhoenix
```

---

### 2. Backend Setup & Startup

```bash
cd backend

# Create Python virtual environment
python -m venv .venv

# Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install backend dependencies
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Run database migrations (SQLite database created automatically at backend/aether_phoenix.db)
python -m alembic upgrade head

# Start FastAPI backend server
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

> **Backend API Docs**: Swagger UI is accessible at [http://localhost:8000/docs](http://localhost:8000/docs).

---

### 3. Frontend Setup & Startup

In a separate terminal:

```bash
cd frontend

# Install Node.js dependencies
npm install

# Start Vite development server
npm run dev
```

> **Frontend Application**: Open [http://localhost:5173](http://localhost:5173) in your web browser.

---

### 4. Multimodal Vision Model Setup (Free Tier & Local)

AetherPhoenix integrates a unified vision client (`app.llm.vision_client`) with a provider switch between Google Gemini (Free Tier) and Ollama (Local Models):

#### Option A: Google Gemini Free Tier (Recommended Default)
1. Get a free API key from [Google AI Studio](https://aistudio.google.com/).
2. Set the environment variable in your `backend/.env` file:
```env
VISION_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_VISION_MODEL=gemini-2.5-flash
```

#### Option B: Local Vision Model via Ollama
1. Install [Ollama](https://ollama.ai/) and pull a vision-capable model:
```bash
ollama run qwen2.5-vl
# or
ollama run llama3.2-vision
```
2. Configure your `backend/.env`:
```env
VISION_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
OLLAMA_VISION_MODEL=qwen2.5-vl
```

> [!NOTE]
> If vision API calls encounter rate limits (HTTP 429), exponential backoff is automatically applied. If the call cannot complete, the system automatically falls back to local Tesseract OCR text extraction. API keys are never logged.

---

## 🏗 System Architecture Overview

AetherPhoenix is built on a modular, event-driven multi-agent execution pipeline:

```
[ User Request ]
       │
       ▼
[ Planner Agent ] ──► (Generates Clarification Questions if ambiguous)
       │
       ▼ (Produces DAG Task Decomposition)
[ Permission Manager ] ──► (Requests user consent for sensitive actions)
       │
       ▼
[ Pipeline Orchestrator ]
       │
       ├─────────────────────────┐
       ▼                         ▼
[ Worker Agent ]        [ Supervisor Agent ]
  (Capability Registry)    (Step Output Validation)
       │                         │
       ├─────────────────────────┤ (If Failure Detected)
       ▼                         ▼
 [ Tools Sandbox ]       [ Healing Agent ]
 (Browser, Desktop,        (Root Cause Analysis &
  PDF, PPT, OCR, etc.)      Dynamic Recovery Strategy)
       │
       ▼
[ Generated Artifacts & Final Result ]
```

### Core Architecture Components

1. **Planner Agent** ([docs/SYSTEM_ARCHITECTURE.md](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/SYSTEM_ARCHITECTURE.md)): Analyzes natural language goals, extracts intent, asks clarifying questions when needed, and produces structured DAG execution plans.
2. **Worker Agent & Capability Registry**: Dispatches atomic tasks to registered tool adapters (`browser_automation`, `desktop_automation`, `pdf_generator`, `ppt_generator`, `ocr_tool`, `file_explorer`, `powershell_executor`).
3. **Supervisor Agent**: Monitors execution in real time, validates output data quality against expected criteria, and flags execution failures.
4. **Healing Agent**: Analyzes failure stack traces, identifies root causes, formulates recovery strategies, and triggers automated re-execution.
5. **Permission Manager**: Enforces Safe Execution policies, asking for explicit user approval before executing sensitive operations (e.g. system commands, desktop automation, browser navigation).
6. **Memory Subsystem**: Manages short-term conversation context, persistent task execution logs, vector embeddings, and RAG retrieval.

---

## 🧪 Testing & Quality Standards

### Running Backend Tests & Linters

```bash
cd backend

# Run complete pytest suite
.\.venv\Scripts\python.exe -m pytest

# Run fast unit tests only
.\.venv\Scripts\python.exe -m pytest -m "not integration"

# Run code linter (Ruff)
.\.venv\Scripts\python.exe -m ruff check .

# Run code formatter check (Black)
.\.venv\Scripts\python.exe -m black --check .
```

### Running Frontend Tests & Linters

```bash
cd frontend

# Run unit and component tests (Vitest)
npm test

# Run code linter (Oxlint)
npm run lint

# Verify TypeScript types and production build
npm run build
```

---

## 📦 Artifact Storage & Data Locations

- **Database File**: `backend/aether_phoenix.db` (SQLite)
- **Generated Artifacts**: `backend/artifacts/<workflow_id>/<task_id>/`
- **Execution Logs**: `backend/logs/app.log`
- **Vector DB Storage**: `backend/artifacts/vector_db/`

---

## 🐳 Docker Deployment

To run the complete system using Docker Compose:

```bash
# Build and start services in detached mode
docker-compose up --build -d

# Stop services
docker-compose down
```

---

## 🔧 Troubleshooting

### 1. `ModuleNotFoundError` during pytest
**Solution**: Ensure the virtual environment is activated and dependencies are installed in `.venv`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Frontend API Connection Refused (`http://localhost:8000`)
**Solution**: Verify that the FastAPI backend server is running on port 8000 and CORS middleware is active.

### 3. PyAutoGUI / pywinauto GUI Automation Errors
**Solution**: Desktop automation tools require an active Windows display session. Ensure you are not running inside a headless SSH session without a GUI display context.

---

## 📚 Complete Documentation Index

For detailed architectural and API specifications, refer to the documentation inside `docs/`:

- [System Architecture](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/SYSTEM_ARCHITECTURE.md)
- [API Specification](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/API_SPEC.md)
- [Technology Stack](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/TECH_STACK.md)
- [Product Requirements (PRD)](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/PRD.md)
- [Development Guide](file:///c:/Users/dhany/majorproject/AetherPhoenix/docs/IMPLEMENTATION/DEV_GUIDE.md)

---

## 📜 Publications, Patents & Lab Research

This project is developed under the guidance of **Dr. Ramani G**, Department of CSE / AIML, **AMC Engineering College, Bengaluru**.

### 1. Indian Patent
- **Title**: *A System and Method for Deterministic Self-Healing and Fault-Tolerant Task Orchestration in Autonomous Multi-Agent Desktop Automation*
- **Application Number**: `202641126132 A`
- **Official Gazette**: The Patent Office Journal No. 44/2026 (Published 30/10/2026)
- **Inventors**: Kaushal K, Akshitha V G, CG Kruthin Shanmuk Yadav, Dhanyashree G V, Dr. Ramani G

### 2. Journal Publication (Manuscript Ready)
- **Title**: *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*
- **Authors**: Kaushal K, Akshitha V G, CG Kruthin Shanmuk Yadav, Dhanyashree G V, Dr. Ramani G (AMC Engineering College, Bengaluru)
- **Journal**: **International Research Journal of Multidisciplinary Technovation (IRJMT)**
- **Status**: Manuscript ready; about to be submitted to IRJMT
- **Faculty Guide**: Dr. Ramani G (AMC Engineering College, Bengaluru)

### 3. Conference Paper (Accepted)
- **Title**: *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*
- **Conference**: **NQComp 2027**, Manipal Institute of Technology, Manipal
- **Status**: Accepted for Presentation & Publication

### 4. Affiliated / Lab Journal Paper
- **Title**: *VisionX: A Decoupled, Intent-Routed Architecture for Conversational Analysis of Live Multi-Camera Video*
- **Authors**: Benny Daniel Paul, Chinmayi S, Ankitha H R, Abhinav Tiwari, Dr. Ramani G (AMC Engineering College, Bengaluru)
- **Journal**: **International Research Journal of Multidisciplinary Technovation (IRJMT)**
- **Status**: Manuscript ready; about to be submitted to IRJMT

For complete publication records and abstracts, see [research/PUBLICATIONS.md](research/PUBLICATIONS.md).

---

## 📄 License

Internal Project Repository — Proprietary / All Rights Reserved.

---

## 🤖 Fix 1 — LLM Planner, Voice STT & Set-of-Marks Vision (`PLANNER_MODE`)

Fix 1 adds `llm_planner/` and `vision/` behind `PLANNER_MODE="legacy"` (off by default, preserving exact rule-based behaviour unless enabled).

### Environment Variables (put in git-ignored `.env`)

```env
# Planner switch: "legacy" (default rule-based) | "llm" (Fix 1 LLMPlanner)
PLANNER_MODE=llm

# Pluggable LLM / Vision Provider: openrouter | openai | anthropic | ollama | mock
LLM_PROVIDER=openrouter
LLM_MODEL=google/gemini-2.5-flash
OPENROUTER_API_KEY=your_key_here
# OPENAI_API_KEY=your_key_here
# ANTHROPIC_API_KEY=your_key_here
# OLLAMA_HOST=http://127.0.0.1:11434

# Speech-to-Text provider for voice goals: auto | api | local | mock
VOICE_STT_PROVIDER=auto
```

### Enable / Run Demo / Switch Back to `planner: legacy`

```powershell
# 1. Run Fix 1 offline comparison benchmark & unit tests (no API key needed)
python -m pytest tests/llm_planner/test_fix1_llm_planner.py -v
python llm_planner/demo_fix1.py

# 2. Run with live OpenRouter/OpenAI/Anthropic/Ollama key in .env
$env:PLANNER_MODE="llm"
python llm_planner/demo_fix1.py --live

# 3. Launch Chromium via Playwright (installed outside repo via playwright install chromium)
python -m playwright open https://example.com

# 4. One-command switch back to rule-based legacy planner
$env:PLANNER_MODE="legacy"
```

See [docs/architecture-notes.md](docs/architecture-notes.md) and [docs/fix1.md](docs/fix1.md) for architecture details and benchmark results.

---

## 🪟 Fix 2 & Fix 3 — Always-On-Top Overlay (`overlay/`), Token API (`api/`), CDP Attach & Smart Forms (`forms/`)

### 1. Launch Throwaway CDP Chrome Profile (Windows)
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 `
  --user-data-dir="$env:TEMP\aether-cdp-profile" `
  --no-first-run `
  --no-default-browser-check
```

### 2. Start Localhost Token-Protected API & Electron Overlay Pill
```powershell
# Terminal 1 — FastAPI localhost overlay API (optional AETHER_ALLOWED_DOMAINS="example.com,127.0.0.1")
$env:AETHER_OVERLAY_TOKEN = "local-dev-secret"
$env:AETHER_CDP_URL = "http://127.0.0.1:9222"
python -m uvicorn api.server:app --host 127.0.0.1 --port 8765

# Terminal 2 — Electron Dynamic-Island pill (Ctrl+Shift+Space summon/hide, Ctrl+Shift+Esc emergency stop)
cd overlay
npm install --no-audit --no-fund
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$env:AETHER_OVERLAY_API = "http://127.0.0.1:8765"
$env:AETHER_OVERLAY_TOKEN = "local-dev-secret"
npx electron .
```

### 3. Run All Fix 1–3 Suites, Performance Budgets (`n=20`) & 15-Task Benchmark
```powershell
python -m pytest tests/llm_planner tests/vision tests/overlay tests/forms tests/browser_engine tests/context_memory tests/benchmark -v
```

### 4. View, Export, Disable, or Clear Persistent Memory (`.aetherphoenix_memory/`)
```powershell
python -m aetherphoenix.memory list
python -m aetherphoenix.memory export
python -m aetherphoenix.memory delete <entry_id>
python -m aetherphoenix.memory clear --session
python -m aetherphoenix.memory clear
python -m aetherphoenix.memory off      # disables persistent memory (or set MEMORY_ENABLED=false)
python -m aetherphoenix.memory on
```
See [docs/fix2.md](docs/fix2.md), [docs/fix3.md](docs/fix3.md), [docs/context-memory-notes.md](docs/context-memory-notes.md), [docs/STANDARDS_CHECKLIST.md](docs/STANDARDS_CHECKLIST.md), and [docs/metrics.md](docs/metrics.md).
