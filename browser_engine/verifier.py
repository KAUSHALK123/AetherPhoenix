from pathlib import Path
from typing import Tuple

from browser_engine.adapter import BrowserAdapter
from browser_engine.models import PostCondition


async def verify_postconditions(
    adapter: BrowserAdapter, cond: PostCondition
) -> Tuple[bool, str]:
    """
    Supervisor post-condition verifier for browser DAG nodes.
    Checks URL, title, text presence, element visibility, and downloaded file.
    """
    page = adapter.page
    if page is None or page.is_closed():
        return False, "Browser page is closed or not started."

    cur_url = page.url
    if cond.url_contains and cond.url_contains not in cur_url:
        return False, f"URL '{cur_url}' does not contain '{cond.url_contains}'."

    if cond.url_equals and cur_url != cond.url_equals:
        return False, f"URL '{cur_url}' != '{cond.url_equals}'."

    try:
        cur_title = await page.title()
    except Exception:
        cur_title = ""

    if cond.title_contains and cond.title_contains not in cur_title:
        return False, f"Title '{cur_title}' does not contain '{cond.title_contains}'."

    if cond.text_present:
        body_text = await page.locator("body").inner_text()
        if cond.text_present not in body_text:
            return False, f"Expected text '{cond.text_present}' not found on page."

    if cond.element_visible:
        try:
            vis = await page.locator(cond.element_visible).first.is_visible(timeout=2000)
        except Exception:
            vis = False
        if not vis:
            return False, f"Expected visible element '{cond.element_visible}' not visible."

    if cond.downloaded_file_exists:
        dls = adapter.downloaded_files
        if not dls:
            return False, "No downloaded file recorded."
        latest = Path(dls[-1])
        if not latest.exists() or latest.stat().st_size < cond.min_download_bytes:
            return False, f"Downloaded file invalid or missing: {latest}"

    return True, "All browser post-conditions satisfied."
