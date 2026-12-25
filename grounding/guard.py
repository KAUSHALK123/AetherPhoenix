"""Grounded Fact & Citation Guard: Evidence tracking, constrained synthesis, deterministic verification."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    id: str
    url: str
    title: str = ""
    snippet: str
    selector: str = "body"
    fetched_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class Claim(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    verified: bool = False


class GroundedResult(BaseModel):
    answer: str
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    verified_count: int = 0
    total_claims: int = 0
    rejected_count: int = 0
    sources: list[dict[str, str]] = Field(default_factory=list)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower().replace(",", "")).strip()


def verify_claims(claims: list[Claim], evidence_list: list[Evidence]) -> tuple[list[Claim], list[Claim]]:
    """Deterministic verifier: checks evidence_ids exist and key numbers/dates appear in cited snippets."""
    ev_map = {e.id: e for e in evidence_list}
    verified: list[Claim] = []
    rejected: list[Claim] = []

    for c in claims:
        if not c.evidence_ids or any(eid not in ev_map for eid in c.evidence_ids):
            rejected.append(c)
            continue
        combined_snip = " ".join(_norm(ev_map[eid].snippet) for eid in c.evidence_ids)
        nums = re.findall(r"\b\d+(?:\.\d+)?\b", _norm(c.text))
        if any(n not in combined_snip for n in nums):
            rejected.append(c)
            continue
        c_ok = c.model_copy(update={"verified": True})
        verified.append(c_ok)

    return verified, rejected


def synthesize_grounded(
    question: str,
    evidence_list: list[Evidence],
    llm_provider: Any,
) -> GroundedResult:
    """Synthesizes a cited answer strictly from `evidence_list` using constrained schema + deterministic guard."""
    if not evidence_list:
        return GroundedResult(
            answer="not found in sources",
            claims=[],
            evidence=[],
            verified_count=0,
            total_claims=0,
            rejected_count=0,
            sources=[],
        )

    ev_ids = [e.id for e in evidence_list]
    schema = {
        "type": "object",
        "properties": {
            "claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "evidence_ids": {"type": "array", "items": {"type": "string", "enum": ev_ids}},
                    },
                    "required": ["text", "evidence_ids"],
                },
            }
        },
        "required": ["claims"],
    }
    ev_block = "\n".join(f"[{e.id}] ({e.title} - {e.url}): {e.snippet[:600]}" for e in evidence_list)
    sys_p = (
        "Answer the question using ONLY the provided Evidence. Return JSON {\"claims\":[{\"text\":\"...\",\"evidence_ids\":[\"1\"]}]}. "
        "Every number, date, and fact must appear in the cited evidence_ids. If not in evidence, return {\"claims\":[]}."
    )
    usr_p = f"Question: {question}\n\nEvidence:\n{ev_block}"
    try:
        raw = llm_provider.complete(sys_p, usr_p, response_schema=schema)
    except TypeError:
        raw = llm_provider.complete(sys_p, usr_p)

    parsed_claims: list[Claim] = []
    try:
        txt = (raw or "").strip()
        if "```" in txt:
            m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
            if m:
                txt = m.group(1).strip()
        obj = json.loads(txt)
        for item in obj.get("claims") or []:
            parsed_claims.append(
                Claim(text=str(item.get("text") or ""), evidence_ids=[str(x) for x in (item.get("evidence_ids") or [])])
            )
    except Exception:
        parsed_claims = []

    verified, rejected = verify_claims(parsed_claims, evidence_list)
    if not verified:
        ans = "not found in sources"
    else:
        ans = " ".join(f"{c.text} [{']['.join(c.evidence_ids)}]" for c in verified)

    sources = [{"id": e.id, "title": e.title or e.url, "url": e.url} for e in evidence_list]
    return GroundedResult(
        answer=ans,
        claims=verified,
        evidence=evidence_list,
        verified_count=len(verified),
        total_claims=len(parsed_claims),
        rejected_count=len(rejected),
        sources=sources,
    )
