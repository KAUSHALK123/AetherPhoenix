import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from playwright.async_api import Browser, BrowserContext, Dialog, Download, Page, Playwright, async_playwright

from browser_engine.models import A11ySnapshot, BrowserStepResult
from browser_engine.snapshot import build_candidate_locators, capture_a11y_snapshot


class BrowserAdapter:
    """
    Deterministic Playwright-based browser automation engine with accessibility-tree
    snapshots, stable element refs, multi-tab/popup tracking, downloads, uploads,
    iframes, dialogs, and storage-state persistence.
    """

    def __init__(
        self,
        headless: bool = True,
        download_dir: Optional[str] = None,
        storage_state_path: Optional[str] = None,
        default_timeout_ms: int = 10000,
    ) -> None:
        self.headless = headless
        self.download_dir = Path(download_dir or tempfile.mkdtemp(prefix="phoenix_dl_"))
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.storage_state_path = storage_state_path
        self.default_timeout_ms = default_timeout_ms

        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._pages: List[Page] = []
        self._active_page: Optional[Page] = None
        self._active_frame: Optional[str] = None
        self._last_snapshot: Optional[A11ySnapshot] = None
        self._dialog_policy: Dict[str, Any] = {"action": "accept", "prompt_text": None}
        self._last_dialog: Optional[Dict[str, str]] = None
        self._downloaded_files: List[str] = []

    @property
    def page(self) -> Optional[Page]:
        return self._active_page

    @property
    def downloaded_files(self) -> List[str]:
        return list(self._downloaded_files)

    async def _ensure_started(self) -> Page:
        if self._active_page and not self._active_page.is_closed():
            return self._active_page

        self._pw = await async_playwright().start()
        launch_err: Optional[Exception] = None
        for kwargs in (
            {"headless": self.headless},
            {"headless": self.headless, "channel": "chrome"},
            {"headless": self.headless, "channel": "msedge"},
        ):
            try:
                self._browser = await self._pw.chromium.launch(**kwargs)
                break
            except Exception as exc:
                launch_err = exc
        if self._browser is None:
            raise RuntimeError(f"Failed to launch Chromium/Chrome/Edge: {launch_err}")

        ctx_kwargs: Dict[str, Any] = {
            "accept_downloads": True,
            "viewport": {"width": 1280, "height": 720},
        }
        if self.storage_state_path and Path(self.storage_state_path).exists():
            ctx_kwargs["storage_state"] = self.storage_state_path

        self._context = await self._browser.new_context(**ctx_kwargs)
        self._context.on("page", self._on_new_page)
        page = await self._context.new_page()
        self._attach_page_listeners(page)
        self._pages = [page]
        self._active_page = page
        return page

    def _on_new_page(self, page: Page) -> None:
        self._attach_page_listeners(page)
        if page not in self._pages:
            self._pages.append(page)
        self._active_page = page

    def _attach_page_listeners(self, page: Page) -> None:
        if getattr(page, "_phoenix_dialog_attached", False):
            return
        setattr(page, "_phoenix_dialog_attached", True)

        async def _on_dialog(dialog: Dialog) -> None:
            self._last_dialog = {
                "type": dialog.type,
                "message": dialog.message,
                "action": self._dialog_policy["action"],
            }
            try:
                if self._dialog_policy["action"] == "dismiss":
                    await dialog.dismiss()
                else:
                    await dialog.accept(self._dialog_policy.get("prompt_text"))
            except Exception:
                pass

        page.on("dialog", _on_dialog)

    async def _resolve_and_act(
        self,
        action_name: str,
        target: Any,
        fn,
        frame_selector: Optional[str] = None,
        timeout_ms: Optional[int] = None,
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        tout = timeout_ms or self.default_timeout_ms
        eff_frame = frame_selector or self._active_frame
        if self._last_snapshot is None or self._last_snapshot.url != page.url:
            try:
                await self.snapshot()
            except Exception:
                pass
        candidates = build_candidate_locators(
            page, target, snapshot=self._last_snapshot, frame_selector=eff_frame
        )
        last_err: Optional[Exception] = None
        for strat, loc in candidates:
            try:
                await loc.wait_for(state="visible", timeout=tout)
                await loc.scroll_into_view_if_needed(timeout=tout)
                res_data = await fn(loc)
                return BrowserStepResult(
                    success=True,
                    action=action_name,
                    url=page.url,
                    title=await page.title(),
                    data=res_data or {},
                    strategy_used=strat,
                )
            except Exception as exc:
                last_err = exc
        return BrowserStepResult(
            success=False,
            action=action_name,
            url=page.url,
            title=await page.title(),
            error=str(last_err or f"Target not found: {target}"),
            error_code="ELEMENT_NOT_FOUND",
        )

    async def open(
        self,
        url: str,
        wait_until: str = "domcontentloaded",
        timeout_ms: int = 30000,
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        self._active_frame = None
        try:
            resp = await page.goto(url, wait_until=wait_until, timeout=timeout_ms)
            status = resp.status if resp else None
            return BrowserStepResult(
                success=True,
                action="open",
                url=page.url,
                title=await page.title(),
                data={"status": status},
                strategy_used="goto",
            )
        except Exception as exc:
            return BrowserStepResult(
                success=False,
                action="open",
                url=page.url,
                error=str(exc),
                error_code="NAVIGATION_ERROR",
            )

    async def snapshot(self) -> A11ySnapshot:
        page = await self._ensure_started()
        self._pages = [p for p in self._context.pages if not p.is_closed()] if self._context else [page]
        idx = self._pages.index(page) if page in self._pages else 0
        snap = await capture_a11y_snapshot(
            page,
            tab_count=len(self._pages),
            active_tab_index=idx,
            last_dialog=self._last_dialog,
        )
        self._last_snapshot = snap
        return snap

    async def click(
        self,
        target: Any,
        frame_selector: Optional[str] = None,
        timeout_ms: Optional[int] = None,
    ) -> BrowserStepResult:
        tout = timeout_ms or self.default_timeout_ms
        return await self._resolve_and_act(
            "click",
            target,
            lambda loc: loc.click(timeout=tout),
            frame_selector=frame_selector,
            timeout_ms=tout,
        )

    async def type(
        self,
        target: Any,
        text: str,
        clear: bool = True,
        frame_selector: Optional[str] = None,
        timeout_ms: Optional[int] = None,
        delay_ms: int = 0,
    ) -> BrowserStepResult:
        tout = timeout_ms or self.default_timeout_ms

        async def _do_type(loc):
            if delay_ms > 0:
                if clear:
                    await loc.fill("", timeout=tout)
                await loc.type(text, delay=delay_ms, timeout=tout)
            elif clear:
                await loc.fill(text, timeout=tout)
            else:
                await loc.type(text, timeout=tout)
            return {"typed_chars": len(text)}

        return await self._resolve_and_act(
            "type",
            target,
            _do_type,
            frame_selector=frame_selector,
            timeout_ms=tout,
        )

    async def select(
        self,
        target: Any,
        value: Optional[str] = None,
        label: Optional[str] = None,
        index: Optional[int] = None,
        frame_selector: Optional[str] = None,
        timeout_ms: Optional[int] = None,
    ) -> BrowserStepResult:
        tout = timeout_ms or self.default_timeout_ms

        async def _do_select(loc):
            if value is not None:
                chosen = await loc.select_option(value=value, timeout=tout)
            elif label is not None:
                chosen = await loc.select_option(label=label, timeout=tout)
            elif index is not None:
                chosen = await loc.select_option(index=index, timeout=tout)
            else:
                raise ValueError("select requires value, label, or index")
            return {"selected": chosen}

        return await self._resolve_and_act(
            "select",
            target,
            _do_select,
            frame_selector=frame_selector,
            timeout_ms=tout,
        )

    async def press(self, key: str, target: Any = None) -> BrowserStepResult:
        page = await self._ensure_started()
        if target is not None:
            return await self._resolve_and_act("press", target, lambda loc: loc.press(key))
        await page.keyboard.press(key)
        return BrowserStepResult(
            success=True,
            action="press",
            url=page.url,
            title=await page.title(),
            data={"key": key},
            strategy_used="keyboard.press",
        )

    async def scroll(
        self,
        direction: str = "down",
        amount: int = 500,
        target: Any = None,
        until_text: Optional[str] = None,
    ) -> BrowserStepResult:
        """
        Scrolls either `window` or the deepest visible scrollable inner container using real mouse wheel events,
        supporting 'down', 'up', 'top', 'bottom', and 'until_text', followed by a fresh snapshot (Bug 4).
        """
        import asyncio

        page = await self._ensure_started()
        if target is not None:
            res = await self._resolve_and_act(
                "scroll", target, lambda loc: loc.scroll_into_view_if_needed()
            )
            await self.snapshot()
            return res

        dir_l = (direction or "down").lower().strip()
        # Locate deepest visible scrollable container (inner feed div or documentElement)
        container = await page.evaluate(
            """() => {
                let best = null;
                let bestArea = 0;
                for (const el of document.querySelectorAll('div, main, section, ul, ytd-app, tp-yt-app-drawer')) {
                    const st = window.getComputedStyle(el);
                    if (!['auto', 'scroll', 'overlay'].includes(st.overflowY)) continue;
                    if (el.scrollHeight <= el.clientHeight + 20) continue;
                    const r = el.getBoundingClientRect();
                    if (r.width < 120 || r.height < 120) continue;
                    const area = r.width * r.height;
                    if (area > bestArea) {
                        bestArea = area;
                        best = { cx: Math.round(r.x + r.width / 2), cy: Math.round(r.y + r.height / 2), sh: el.scrollHeight, ch: el.clientHeight, st: el.scrollTop };
                    }
                }
                if (best) return best;
                const de = document.scrollingElement || document.documentElement;
                return { cx: Math.round(window.innerWidth / 2), cy: Math.round(window.innerHeight / 2), sh: de.scrollHeight, ch: de.clientHeight, st: de.scrollTop };
            }"""
        )
        cx, cy = int(container.get("cx", 400)), int(container.get("cy", 300))
        await page.mouse.move(cx, cy)

        async def _wheel_chunk(dx_v: int, dy_v: int, steps: int = 4) -> None:
            for _ in range(steps):
                await page.mouse.wheel(round(dx_v / steps), round(dy_v / steps))
                await asyncio.sleep(0.05)

        if dir_l == "top":
            await _wheel_chunk(0, -max(4000, int(container.get("sh", 4000))))
            await page.evaluate("() => window.scrollTo({ top: 0, behavior: 'smooth' })")
        elif dir_l == "bottom":
            await _wheel_chunk(0, max(4000, int(container.get("sh", 4000))))
            await page.evaluate("() => { const de = document.scrollingElement || document.documentElement; window.scrollTo({ top: de.scrollHeight, behavior: 'smooth' }); }")
        elif until_text:
            for _ in range(10):
                vis = False
                try:
                    vis = await page.get_by_text(until_text).first.is_visible()
                except Exception:
                    vis = False
                if vis:
                    break
                before = await page.evaluate(
                    "() => (document.scrollingElement || document.documentElement).scrollTop + (document.querySelector('[data-aether-scrolled]')?.scrollTop || 0)"
                )
                await _wheel_chunk(0, amount if dir_l != "up" else -amount, steps=3)
                after = await page.evaluate(
                    "() => (document.scrollingElement || document.documentElement).scrollTop"
                )
                # Stop cleanly if page reached its scroll limit without further movement
                if after == before and dir_l == "bottom":
                    break
        else:
            dx = amount if dir_l == "right" else (-amount if dir_l == "left" else 0)
            dy = -amount if dir_l == "up" else (0 if dir_l in ("left", "right") else amount)
            await _wheel_chunk(dx, dy, steps=4)

        await self.snapshot()
        return BrowserStepResult(
            success=True,
            action="scroll",
            url=page.url,
            title=await page.title(),
            data={"direction": dir_l, "amount": amount, "until_text": until_text},
            strategy_used="mouse.wheel+resnapshot",
        )

    async def wait_for(
        self,
        selector: Optional[str] = None,
        text: Optional[str] = None,
        url_contains: Optional[str] = None,
        load_state: Optional[str] = None,
        timeout_ms: int = 10000,
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        try:
            if load_state:
                await page.wait_for_load_state(load_state, timeout=timeout_ms)
            if url_contains:
                await page.wait_for_url(f"**/*{url_contains}*", timeout=timeout_ms)
            if text:
                await page.get_by_text(text).first.wait_for(state="visible", timeout=timeout_ms)
            if selector:
                await page.locator(selector).first.wait_for(state="visible", timeout=timeout_ms)
            return BrowserStepResult(
                success=True,
                action="wait_for",
                url=page.url,
                title=await page.title(),
                strategy_used="wait_for",
            )
        except Exception as exc:
            return BrowserStepResult(
                success=False,
                action="wait_for",
                url=page.url,
                error=str(exc),
                error_code="WAIT_TIMEOUT",
            )

    async def switch_tab(
        self,
        index: Optional[int] = None,
        url_contains: Optional[str] = None,
        title_contains: Optional[str] = None,
        timeout_ms: int = 3000,
    ) -> BrowserStepResult:
        import asyncio
        await self._ensure_started()
        assert self._context is not None
        deadline = asyncio.get_event_loop().time() + (timeout_ms / 1000.0)
        target_page: Optional[Page] = None

        while True:
            self._pages = [p for p in self._context.pages if not p.is_closed()]
            if index is not None and 0 <= index < len(self._pages):
                target_page = self._pages[index]
                break
            elif url_contains:
                for p in self._pages:
                    if p.url == "about:blank":
                        try:
                            await p.wait_for_load_state("domcontentloaded", timeout=500)
                        except Exception:
                            pass
                    if url_contains in p.url:
                        target_page = p
                        break
            elif title_contains:
                for p in self._pages:
                    if title_contains in (await p.title()):
                        target_page = p
                        break
            if target_page is not None or asyncio.get_event_loop().time() >= deadline:
                break
            await asyncio.sleep(0.1)

        if target_page is None:
            return BrowserStepResult(
                success=False,
                action="switch_tab",
                url=self._active_page.url if self._active_page else "",
                error=f"No matching tab found (open tabs={len(self._pages)})",
                error_code="TAB_NOT_FOUND",
            )

        await target_page.bring_to_front()
        self._active_page = target_page
        self._active_frame = None
        return BrowserStepResult(
            success=True,
            action="switch_tab",
            url=target_page.url,
            title=await target_page.title(),
            data={"tab_index": self._pages.index(target_page), "tab_count": len(self._pages)},
            strategy_used="switch_tab",
        )

    async def download(
        self,
        trigger_target: Any,
        save_dir: Optional[str] = None,
        timeout_ms: int = 15000,
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        out_dir = Path(save_dir) if save_dir else self.download_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            async with page.expect_download(timeout=timeout_ms) as dl_info:
                click_res = await self.click(trigger_target, timeout_ms=timeout_ms)
                if not click_res.success:
                    return BrowserStepResult(
                        success=False,
                        action="download",
                        url=page.url,
                        error=click_res.error,
                        error_code=click_res.error_code,
                    )
            dl: Download = await dl_info.value
            dest = out_dir / dl.suggested_filename
            await dl.save_as(str(dest))
            self._downloaded_files.append(str(dest))
            return BrowserStepResult(
                success=True,
                action="download",
                url=page.url,
                title=await page.title(),
                data={"path": str(dest), "filename": dl.suggested_filename, "bytes": dest.stat().st_size},
                strategy_used="expect_download",
            )
        except Exception as exc:
            return BrowserStepResult(
                success=False,
                action="download",
                url=page.url,
                error=str(exc),
                error_code="DOWNLOAD_FAILED",
            )

    async def upload(
        self,
        target: Any,
        file_paths: Union[str, List[str]],
        frame_selector: Optional[str] = None,
        timeout_ms: Optional[int] = None,
    ) -> BrowserStepResult:
        paths = [file_paths] if isinstance(file_paths, str) else list(file_paths)
        return await self._resolve_and_act(
            "upload",
            target,
            lambda loc: loc.set_input_files(paths),
            frame_selector=frame_selector,
            timeout_ms=timeout_ms,
        )

    async def screenshot(
        self, path: Optional[str] = None, full_page: bool = False
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        out_path = path or str(self.download_dir / "screenshot.png")
        await page.screenshot(path=out_path, full_page=full_page)
        return BrowserStepResult(
            success=True,
            action="screenshot",
            url=page.url,
            title=await page.title(),
            data={"path": out_path},
            strategy_used="screenshot",
        )

    async def extract_text(
        self, target: Any = None, frame_selector: Optional[str] = None
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        if target is None:
            txt = await page.locator("body").inner_text()
            return BrowserStepResult(
                success=True,
                action="extract_text",
                url=page.url,
                title=await page.title(),
                data={"text": txt},
                strategy_used="body.inner_text",
            )
        return await self._resolve_and_act(
            "extract_text",
            target,
            lambda loc: loc.inner_text().then(lambda t: {"text": t}) if False else _extract(loc),
            frame_selector=frame_selector,
        )

    async def handle_dialog(
        self, action: str = "accept", prompt_text: Optional[str] = None
    ) -> BrowserStepResult:
        page = await self._ensure_started()
        self._dialog_policy = {"action": action, "prompt_text": prompt_text}
        return BrowserStepResult(
            success=True,
            action="handle_dialog",
            url=page.url,
            title=await page.title(),
            data={"policy": dict(self._dialog_policy), "last_dialog": self._last_dialog},
            strategy_used="dialog_policy",
        )

    async def set_active_frame(self, frame_selector: Optional[str]) -> None:
        self._active_frame = frame_selector

    async def save_storage_state(self, path: Optional[str] = None) -> str:
        await self._ensure_started()
        assert self._context is not None
        out = path or self.storage_state_path or str(self.download_dir / "storage_state.json")
        await self._context.storage_state(path=out)
        self.storage_state_path = out
        return out

    async def close(self) -> None:
        if self._context:
            await self._context.close()
            self._context = None
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._pw:
            await self._pw.stop()
            self._pw = None
        self._active_page = None
        self._pages = []


async def _extract(loc) -> Dict[str, Any]:
    return {"text": await loc.inner_text()}
