import re
from typing import Any, Callable, Coroutine, List, Optional
from playwright.async_api import Page

from browser_engine.adapter import BrowserAdapter
from browser_engine.models import BrowserStepResult, LLMFallbackConfig

COOKIE_BUTTON_PATTERNS = [
    re.compile(r"^(accept( all)?|agree|i agree|allow all|got it|ok|continue)$", re.I),
    re.compile(r"^(reject all|decline|dismiss|close)$", re.I),
]

COOKIE_CSS_CANDIDATES = [
    "#onetrust-accept-btn-handler",
    "button[id*='accept' i]",
    "button[class*='accept' i]",
    "button[aria-label*='close' i]",
    "[data-testid='cookie-accept']",
    ".cookie-banner button",
    ".modal button.close",
]


async def dismiss_overlays(page: Page) -> List[str]:
    """Deterministically dismisses common cookie banners and popup overlays."""
    dismissed: List[str] = []
    for pat in COOKIE_BUTTON_PATTERNS:
        try:
            btn = page.get_by_role("button", name=pat).first
            if await btn.is_visible(timeout=400):
                await btn.click(timeout=1000)
                dismissed.append(f"role_button:{pat.pattern}")
        except Exception:
            continue

    for css in COOKIE_CSS_CANDIDATES:
        try:
            loc = page.locator(css).first
            if await loc.is_visible(timeout=300):
                await loc.click(timeout=1000)
                dismissed.append(f"css:{css}")
        except Exception:
            continue

    return dismissed


async def execute_with_recovery(
    adapter: BrowserAdapter,
    action_fn: Callable[[], Coroutine[Any, Any, BrowserStepResult]],
    target: Any = None,
    goal: str = "",
    llm_fallback: Optional[Any] = None,
    llm_config: Optional[LLMFallbackConfig] = None,
    max_retries: int = 3,
) -> BrowserStepResult:
    """
    Executes a BrowserAdapter action with deterministic multi-strategy healing:
    1) Direct execution
    2) Auto-dismiss cookie/popup overlays + wait_for networkidle + re-snapshot
    3) Scroll-into-view / tab recovery + retry
    4) Optional off-by-default LLMFallbackPlanner single-step recovery
    Never silently stops: returns a clear BrowserStepResult with error and attempts.
    """
    res = await action_fn()
    if res.success:
        return res

    last_res = res
    page = adapter.page

    for attempt in range(2, max_retries + 2):
        # Tab recovery if current page closed or popup opened
        if adapter._context:
            live_pages = [p for p in adapter._context.pages if not p.is_closed()]
            if live_pages and (page is None or page.is_closed()):
                await adapter.switch_tab(index=len(live_pages) - 1)
                page = adapter.page

        if page and not page.is_closed():
            await dismiss_overlays(page)
            try:
                await page.wait_for_load_state("networkidle", timeout=2000)
            except Exception:
                pass
            await adapter.snapshot()
            try:
                await page.mouse.wheel(0, 250)
            except Exception:
                pass

        retry_res = await action_fn()
        if retry_res.success:
            retry_res.recovered = True
            retry_res.attempts = attempt
            retry_res.strategy_used = f"recovered({retry_res.strategy_used})"
            return retry_res
        last_res = retry_res

    # Optional LLM fallback (strictly off by default)
    if llm_fallback is not None and llm_config is not None and llm_config.enabled:
        try:
            snap = await adapter.snapshot()
            next_act = await llm_fallback.propose_next_action(
                snapshot=snap, goal=goal or last_res.action, last_error=last_res.error or ""
            )
            if next_act and next_act.get("action"):
                act_name = next_act["action"]
                tgt = next_act.get("target")
                if act_name == "click" and tgt:
                    fb_res = await adapter.click(tgt)
                elif act_name == "type" and tgt:
                    fb_res = await adapter.type(tgt, str(next_act.get("value", "")))
                elif act_name == "press" and next_act.get("key"):
                    fb_res = await adapter.press(str(next_act["key"]), target=tgt)
                elif act_name == "scroll":
                    fb_res = await adapter.scroll(direction=str(next_act.get("direction", "down")))
                else:
                    fb_res = last_res
                if fb_res.success:
                    fb_res.recovered = True
                    fb_res.attempts = max_retries + 2
                    fb_res.strategy_used = f"llm_fallback:{act_name}"
                    return fb_res
                last_res = fb_res
        except Exception as exc:
            last_res.error = f"{last_res.error} | LLM fallback failed: {exc}"

    last_res.attempts = max_retries + 1
    return last_res
