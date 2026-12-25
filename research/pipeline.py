"""Multi-Source Web Research Pipeline grounded by Capability 4 Evidence Guard."""

from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

from browser_engine.adapter import BrowserAdapter
from grounding.guard import Evidence, GroundedResult, synthesize_grounded


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "research").lower()).strip("-")
    return (s[:48] or "research")


async def _collect_ddg_links(adapter: BrowserAdapter, query: str, limit: int = 6) -> list[str]:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    await adapter.open(url)
    if adapter.page is None or adapter.page.is_closed():
        return []
    links = await adapter.page.evaluate(
        """() => Array.from(document.querySelectorAll('a.result__a, a[href^="http"]'))
            .map(a => a.href)
            .filter(h => h && !h.includes('duckduckgo.com'))"""
    )
    out: list[str] = []
    seen_domains: set[str] = set()
    for u in links or []:
        dom = (urlparse(u).hostname or "").lower()
        if not dom or dom in seen_domains:
            continue
        if any(bad in dom for bad in ("facebook.com", "instagram.com", "linkedin.com")):
            continue
        seen_domains.add(dom)
        out.append(u)
        if len(out) >= limit:
            break
    return out


async def run_research_pipeline(
    question: str,
    adapter: BrowserAdapter,
    llm_provider: Any,
    controller: Any = None,
    max_sources: int = 4,
    per_page_timeout_ms: int = 20000,
    total_budget_s: float = 90.0,
    workspace_dir: str | Path = "workspace/research",
    save_reports: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    urls = await _collect_ddg_links(adapter, question, limit=max_sources + 2)
    evidence_list: list[Evidence] = []
    skipped: list[str] = []

    orig_page = adapter.page
    opened_pages = []
    for idx, u in enumerate(urls[:max_sources], start=1):
        if (time.perf_counter() - t0) > total_budget_s:
            break
        try:
            if controller is not None:
                await controller.emit({"type": "scope_decision", "status_line": f"Reading source {idx}/{min(len(urls), max_sources)}: {u[:45]}"})
            p = await adapter._context.new_page() if adapter._context else adapter.page
            opened_pages.append(p)
            await p.goto(u, wait_until="domcontentloaded", timeout=per_page_timeout_ms)
            title = await p.title()
            snippet = await p.evaluate(
                """() => {
                    const el = document.querySelector('article, main, #mw-content-text, .content') || document.body;
                    return (el ? el.innerText : '').replace(/\\s+/g, ' ').trim().slice(0, 1200);
                }"""
            )
            if snippet:
                evidence_list.append(
                    Evidence(id=str(len(evidence_list) + 1), url=p.url, title=title, snippet=snippet)
                )
        except Exception as exc:
            skipped.append(f"{u}: {exc}")

    for p in opened_pages:
        if p != orig_page and not p.is_closed():
            try:
                await p.close()
            except Exception:
                pass
    if orig_page and not orig_page.is_closed():
        adapter._active_page = orig_page

    grounded: GroundedResult = synthesize_grounded(question, evidence_list, llm_provider)
    report_path: str | None = None
    if save_reports:
        out_dir = Path(workspace_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        md_path = out_dir / f"{_slugify(question)}.md"
        src_lines = "\n".join(f"- [{s['id']}] [{s['title']}]({s['url']})" for s in grounded.sources)
        md_path.write_text(
            f"# {question}\n\n"
            f"- **Generated:** {datetime.now(timezone.utc).isoformat()}\n"
            f"- **Verified:** {grounded.verified_count}/{grounded.total_claims} claims\n\n"
            f"## Answer\n{grounded.answer}\n\n"
            f"## Sources\n{src_lines or 'None'}\n",
            encoding="utf-8",
        )
        report_path = str(md_path)
    return {
        "ok": True,
        "status": "COMPLETED",
        "answer": grounded.answer,
        "verified_count": grounded.verified_count,
        "total_claims": grounded.total_claims,
        "rejected_count": grounded.rejected_count,
        "sources": grounded.sources,
        "skipped_sources": skipped,
        "report_path": report_path,
        "ephemeral": not save_reports,
        "duration_s": round(time.perf_counter() - t0, 2),
    }
