import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from browser_engine.adapter import BrowserAdapter


def find_chromium_binary() -> str | None:
    """Locates Chrome / Edge / Brave / Playwright Chromium binary on Windows or POSIX."""
    for name in ("chrome", "msedge", "brave", "google-chrome", "chromium"):
        hit = shutil.which(name)
        if hit:
            return hit
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def launch_throwaway_cdp_browser(
    port: int = 9222,
    user_data_dir: str | None = None,
    headless: bool = False,
) -> tuple[subprocess.Popen[Any], str, str]:
    """
    Launches a running Chromium-family browser with `--remote-debugging-port`
    and an isolated throwaway `--user-data-dir` (never touches user's personal profile).
    Returns `(process, cdp_url, profile_dir)`.
    """
    exe = find_chromium_binary()
    if not exe:
        raise RuntimeError("No Chrome/Edge/Brave binary found for CDP launch.")
    profile_dir = user_data_dir or tempfile.mkdtemp(prefix="phoenix_cdp_profile_")
    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    args = [
        exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
    ]
    if headless:
        args.append("--headless=new")
    args.append("about:blank")
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc, f"http://127.0.0.1:{port}", profile_dir


async def attach_to_cdp_browser(cdp_url: str = "http://127.0.0.1:9222") -> BrowserAdapter:
    """
    Attaches Playwright's `BrowserAdapter` to an already-running Chromium browser
    exposed on `cdp_url` (`connect_over_cdp`).
    """
    adapter = BrowserAdapter(headless=False)
    adapter._pw = await async_playwright().start()
    adapter._browser = await adapter._pw.chromium.connect_over_cdp(cdp_url)
    contexts = adapter._browser.contexts
    adapter._context = contexts[0] if contexts else await adapter._browser.new_context(viewport={"width": 1280, "height": 720})
    adapter._context.on("page", adapter._on_new_page)
    pages = [p for p in adapter._context.pages if not p.is_closed()]
    if not pages:
        p = await adapter._context.new_page()
        adapter._attach_page_listeners(p)
        pages = [p]
    else:
        for p in pages:
            adapter._attach_page_listeners(p)
    adapter._pages = pages
    adapter._active_page = pages[-1]
    return adapter


async def list_open_tabs(cdp_url: str | None = None, adapter: BrowserAdapter | None = None) -> list[dict[str, Any]]:
    """
    Enumerates all open tabs `(tab_index, title, url)` on an attached CDP browser
    or active `BrowserAdapter` (used by Overlay API and Fix 3 Tab Confirmation).
    """
    if adapter and adapter._context:
        out: list[dict[str, Any]] = []
        pages = [p for p in adapter._context.pages if not p.is_closed()]
        adapter._pages = pages
        for idx, p in enumerate(pages):
            try:
                title = await p.title()
            except Exception:
                title = ""
            out.append({"tab_index": idx, "title": title, "url": p.url, "is_active": p is adapter._active_page})
        return out

    if not cdp_url:
        return []

    import json
    import urllib.request

    # First try lightweight CDP /json endpoint (faster than Playwright connect)
    try:
        with urllib.request.urlopen(f"{cdp_url.rstrip('/')}/json/list", timeout=3) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        tabs = [
            {
                "tab_index": idx,
                "title": str(it.get("title") or ""),
                "url": str(it.get("url") or ""),
                "target_id": it.get("id"),
            }
            for idx, it in enumerate(t for t in items if t.get("type") == "page")
        ]
        if tabs:
            return tabs
    except Exception:
        pass

    attached = await attach_to_cdp_browser(cdp_url)
    try:
        return await list_open_tabs(adapter=attached)
    finally:
        # Disconnect PW cleanly without closing the user's running browser if CDP
        if attached._pw:
            await attached._pw.stop()
            attached._pw = None
            attached._browser = None
            attached._context = None
