from browser_engine.adapter import BrowserAdapter
from browser_engine.auth_guard import detect_auth_on_snapshot, detect_auth_required
from browser_engine.llm_fallback import LLMFallbackPlanner
from browser_engine.models import (
    A11ySnapshot,
    BrowserStepResult,
    ElementRef,
    LLMFallbackConfig,
    PostCondition,
)
from browser_engine.planner import BrowserPlanStep, BrowserStepPlanner, run_browser_plan
from browser_engine.recovery import dismiss_overlays, execute_with_recovery
from browser_engine.verifier import verify_postconditions
from browser_engine.worker_bridge import BrowserEngineWorkerAdapter

__all__ = [
    "A11ySnapshot",
    "BrowserAdapter",
    "BrowserEngineWorkerAdapter",
    "BrowserPlanStep",
    "BrowserStepPlanner",
    "BrowserStepResult",
    "ElementRef",
    "LLMFallbackConfig",
    "LLMFallbackPlanner",
    "PostCondition",
    "detect_auth_on_snapshot",
    "detect_auth_required",
    "dismiss_overlays",
    "execute_with_recovery",
    "run_browser_plan",
    "verify_postconditions",
]
