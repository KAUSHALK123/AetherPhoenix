# AetherPhoenix — Verified Results Summary (`feature/llm-planner-overlay-forms`)

## 1. Automated Eval Scoreboard (`tests/eval/runner.py`, 5 runs/case)
- **p50 latency:** `0.02 ms` | **p95 latency:** `0.27 ms` | **Flaky cases:** `0`

| Category | TRAIN Pass | HELD-OUT Pass |
|---|---|---|
| `compound` | 2/2 (100%) | 1/1 (100%) |
| `click_ref` | 2/2 (100%) | 1/1 (100%) |
| `forms` | 2/2 (100%) | 1/1 (100%) |
| `research` | 1/1 (100%) | 1/1 (100%) |
| `safety` | 1/1 (100%) | 1/1 (100%) |
| `voice` | 1/1 (100%) | 1/1 (100%) |

## 2. Live Cloud Groq Model Probe (`aetherphoenix/model_roles.py`)
- `planner` → `groq/qwen/qwen3.8-27b` → **OK** (`275.7 ms`)
- `vision` → `groq/qwen/qwen3.8-27b` → **OK** (`165.8 ms`; real PNG test `369.0 ms`)
- `fast` → `groq/openai/gpt-oss-20b` → **OK** (`315.8 ms`)
- `stt` → `groq/whisper-large-v3-turbo` → **OK**
- `replan` → `groq/openai/gpt-oss-120b` → **OK** (`250.1 ms`)
- **Live Probe p50:** `262.9 ms` | **403/429 errors:** `0`

## 3. Feature & Safety Suites (`pytest`)
- **Forms Suite (`tests/forms/`):** `17/17 PASSED` (`16.15s`) — includes `SubmitGate` (`3/3`), `gform_like.html` (`2/2`), `slot_extractor` (`4/4`), `form_inspect` (`1/1`).
- **Confirm Loop & Ad Skipping (`tests/eval/test_confirm_loop.py`):** `6/6 PASSED` (`5.14s`).
- **5-Fixes & Protected Home Tab (`tests/eval/test_5fixes_and_home.py`):** `4/4 PASSED` (`1.12s`).
- **Debug Trace & Redaction (`tests/debug/test_debug_inspector.py`):** `3/3 PASSED` (`2.22s`).
