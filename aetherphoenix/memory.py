"""
Persistent human-readable user memory for AetherPhoenix (`K-4`, `K-5`, `K-6`).

Storage layout (git-ignored `.aetherphoenix_memory/`):
  - memory.json           structured preferences, habits, topics, site strategies, corrections
  - memory.md             human-readable Markdown view
  - sessions/<date>.md    compact per-day session summaries
  - config.json           persistent on/off switch (`enabled`)

CLI:
  python -m aetherphoenix.memory clear
  python -m aetherphoenix.memory clear --session
  python -m aetherphoenix.memory list
  python -m aetherphoenix.memory delete <id>
  python -m aetherphoenix.memory export
  python -m aetherphoenix.memory off
  python -m aetherphoenix.memory on
"""

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

DEFAULT_MEMORY_DIR = Path(os.getenv("AETHER_MEMORY_DIR") or ".aetherphoenix_memory")


class MemoryEntry(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    kind: str = "preference"  # preference | strategy | topic | correction | habit | session_fact
    key: str
    value: str
    site: str = ""
    tags: list[str] = Field(default_factory=list)
    source: str = "observed"  # observed | user_correction | explicit
    confidence: float = 0.85
    ttl_days: int = 90
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MemoryRedactor:
    """Blocks/redacts secrets, OTPs, payment details, govt IDs, and private-page dumps before disk writes (K-5)."""

    _SECRET_VALUE_PATTERNS = [
        re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}(?:[-\s]?\d{4})?\b"),  # 12-16 digit card / Aadhaar
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),  # PAN
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # SSN
        re.compile(r"\bsk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{12,}\b"),  # OpenAI / OpenRouter keys
        re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b"),  # Groq keys
        re.compile(r"\bBearer\s+[A-Za-z0-9._-]{12,}\b", re.I),
    ]

    _SENSITIVE_KEY_RE = re.compile(
        r"(?<![A-Za-z])(password|passcode|passwd|pwd|otp|one[-_ ]?time|pin|pin[-_ ]?code|cvv|cvc|credit[-_ ]?card|debit|card[-_ ]?number|"
        r"iban|routing|bank[-_ ]?account|ssn|aadhaar|pan[-_ ]?card|passport|driver[-_ ]?license|govt[-_ ]?id|secret|token|api[-_ ]?key)(?![A-Za-z])",
        re.I,
    )

    _PRIVATE_URL_RE = re.compile(
        r"/(login|signin|sign-in|auth|oauth|account|billing|checkout|payment|settings|admin|mail|inbox|bank|wallet)\b",
        re.I,
    )

    @classmethod
    def is_private_url(cls, url: str) -> bool:
        return bool(cls._PRIVATE_URL_RE.search(url or ""))

    @classmethod
    def is_sensitive(cls, key: str = "", value: str = "", tags: list[str] | None = None, url: str = "", sensitive_flag: bool = False) -> bool:
        if sensitive_flag:
            return True
        if url and cls.is_private_url(url) and "page_content" in (tags or []):
            return True
        joined_meta = f"{key} {' '.join(tags or [])}"
        if cls._SENSITIVE_KEY_RE.search(joined_meta):
            return True
        text_val = f"{key}={value}"
        if cls._SENSITIVE_KEY_RE.search(text_val):
            return True
        for pat in cls._SECRET_VALUE_PATTERNS:
            if pat.search(value or ""):
                return True
        return False

    @classmethod
    def redact_text(cls, text: str) -> str:
        out = text or ""
        if cls._SENSITIVE_KEY_RE.search(out):
            out = re.sub(
                r"\b(password|passcode|otp|pin|cvv|ssn|aadhaar|api[-_ ]?key|token)\s*[:=is]+\s*\S+",
                r"\1=[REDACTED]",
                out,
                flags=re.I,
            )
        for pat in cls._SECRET_VALUE_PATTERNS:
            out = pat.sub("[REDACTED]", out)
        return out


def is_memory_enabled(memory_dir: str | Path | None = None) -> bool:
    env_flag = os.getenv("MEMORY_ENABLED", "").strip().lower()
    if env_flag in ("0", "false", "no", "off"):
        return False
    if env_flag in ("1", "true", "yes", "on"):
        return True
    root = Path(memory_dir) if memory_dir is not None else DEFAULT_MEMORY_DIR
    cfg = root / "config.json"
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "enabled" in data:
                return bool(data["enabled"])
        except Exception:
            pass
    return True


class PersistentMemoryStore:
    """File-backed persistent user memory with redaction, relevant-only retrieval, compaction, and CLI control."""

    def __init__(
        self,
        memory_dir: str | Path | None = None,
        max_bytes: int = 256_000,
        max_entries: int = 300,
    ) -> None:
        self.root = Path(memory_dir) if memory_dir is not None else DEFAULT_MEMORY_DIR
        self.json_path = self.root / "memory.json"
        self.md_path = self.root / "memory.md"
        self.sessions_dir = self.root / "sessions"
        self.config_path = self.root / "config.json"
        self.max_bytes = max_bytes
        self.max_entries = max_entries

    @property
    def enabled(self) -> bool:
        return is_memory_enabled(self.root)

    def set_enabled(self, flag: bool) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps({"enabled": bool(flag)}, indent=2), encoding="utf-8")

    def _load_raw(self) -> list[MemoryEntry]:
        if not self.json_path.exists():
            return []
        try:
            raw = json.loads(self.json_path.read_text(encoding="utf-8"))
            items = raw.get("entries", []) if isinstance(raw, dict) else []
            return [MemoryEntry.model_validate(it) for it in items]
        except Exception:
            return []

    def _save_all(self, entries: list[MemoryEntry]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "updated_at": datetime.now(timezone.utc).isoformat(), "entries": [e.model_dump() for e in entries]}
        raw_txt = json.dumps(payload, indent=2)
        while len(raw_txt.encode("utf-8")) > self.max_bytes and len(entries) > 5:
            entries = entries[1:]
            payload["entries"] = [e.model_dump() for e in entries]
            raw_txt = json.dumps(payload, indent=2)
        self.json_path.write_text(raw_txt, encoding="utf-8")
        self._render_markdown(entries)

    def _render_markdown(self, entries: list[MemoryEntry]) -> None:
        lines = [
            "# AetherPhoenix Persistent User Memory",
            "",
            f"_Updated: {datetime.now(timezone.utc).isoformat()} | Entries: {len(entries)}_",
            "",
        ]
        for e in entries:
            site_note = f" (site: `{e.site}`)" if e.site else ""
            lines.append(f"- **[{e.id}] `{e.kind}` {e.key}**{site_note}: {e.value} *(source={e.source}, conf={e.confidence:.2f})*")
        self.md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def list_entries(self) -> list[MemoryEntry]:
        if not self.enabled:
            return []
        return self._load_raw()

    def remember(
        self,
        kind: str,
        key: str,
        value: str,
        site: str = "",
        tags: list[str] | None = None,
        source: str = "observed",
        confidence: float = 0.85,
        ttl_days: int = 90,
        url: str = "",
        sensitive_flag: bool = False,
    ) -> MemoryEntry | None:
        """Stores a deduped memory entry unless memory is disabled or content triggers privacy redaction."""
        if not self.enabled:
            return None
        if MemoryRedactor.is_sensitive(key=key, value=value, tags=tags, url=url, sensitive_flag=sensitive_flag):
            return None
        clean_val = MemoryRedactor.redact_text(value).strip()
        clean_key = MemoryRedactor.redact_text(key).strip()
        if not clean_key or not clean_val or "[REDACTED]" in clean_val or "[REDACTED]" in clean_key:
            return None

        entries = self._load_raw()
        now_iso = datetime.now(timezone.utc).isoformat()
        norm_site = site.strip().lower()
        for existing in entries:
            if existing.kind == kind and existing.key.lower() == clean_key.lower() and existing.site == norm_site:
                existing.value = clean_val
                existing.source = source
                existing.confidence = max(existing.confidence, confidence)
                existing.updated_at = now_iso
                existing.tags = sorted(set(existing.tags + list(tags or [])))
                self._save_all(entries)
                return existing

        entry = MemoryEntry(
            kind=kind,
            key=clean_key,
            value=clean_val,
            site=norm_site,
            tags=list(tags or []),
            source=source,
            confidence=confidence,
            ttl_days=ttl_days,
        )
        entries.append(entry)
        self._save_all(entries)
        self.compact()
        return entry

    def record_scope_preference(self, site: str, preferred_scope: str, reason: str = "") -> MemoryEntry | None:
        """Learns from explicit user scope overrides ('no, search in a new tab') keyed by site (K-6)."""
        norm_site = (site or "general").strip().lower()
        return self.remember(
            kind="correction",
            key=f"scope_preference:{norm_site}",
            value=f"Prefer '{preferred_scope}' when searching/typing on {norm_site}. {reason}".strip(),
            site=norm_site,
            tags=["scope", preferred_scope, norm_site],
            source="user_correction",
            confidence=0.98,
        )

    def retrieve_relevant(
        self,
        query: str,
        active_site: str = "",
        max_items: int = 5,
        token_budget: int = 250,
    ) -> list[str]:
        """Returns only the most relevant memory lines fitting strictly inside `token_budget`."""
        if not self.enabled:
            return []
        entries = self._load_raw()
        if not entries:
            return []

        q_words = set(re.findall(r"[a-z0-9]{2,}", (query or "").lower()))
        site_low = (active_site or "").lower()
        scored: list[tuple[float, MemoryEntry]] = []

        for e in entries:
            score = 0.0
            if e.source == "user_correction":
                score += 2.5
            if site_low and e.site and (e.site in site_low or site_low in e.site):
                score += 4.0
            hay = set(re.findall(r"[a-z0-9]{2,}", f"{e.key} {e.value} {' '.join(e.tags)} {e.site}".lower()))
            overlap = q_words.intersection(hay)
            score += len(overlap) * 1.5
            if score > 0 or e.kind in ("preference", "correction"):
                scored.append((score + e.confidence * 0.2, e))

        scored.sort(key=lambda pair: (-pair[0], pair[1].updated_at))
        selected: list[str] = []
        used_chars = 0
        char_budget = token_budget * 4
        for _sc, e in scored[:max_items]:
            line = f"[{e.id}|{e.kind}] {e.key}: {e.value}"
            if used_chars + len(line) > char_budget:
                break
            selected.append(line)
            used_chars += len(line) + 1
        return selected

    def append_session_summary(self, summary: str, url: str = "") -> Path | None:
        if not self.enabled:
            return None
        if url and MemoryRedactor.is_private_url(url):
            return None
        safe = MemoryRedactor.redact_text(summary).strip()
        if not safe:
            return None
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        sfile = self.sessions_dir / f"{day}.md"
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
        existing = sfile.read_text(encoding="utf-8") if sfile.exists() else f"# Session Summary {day}\n\n"
        updated = existing + f"- `{stamp}`: {safe[:240]}\n"
        # Cap daily session file at 32 KB by keeping newest lines
        if len(updated.encode("utf-8")) > 32_768:
            lines = updated.splitlines()
            updated = "\n".join(lines[:2] + lines[-60:]) + "\n"
        sfile.write_text(updated, encoding="utf-8")
        return sfile

    def delete_entry(self, entry_id: str) -> bool:
        entries = self._load_raw()
        kept = [e for e in entries if e.id != entry_id]
        if len(kept) == len(entries):
            return False
        self._save_all(kept)
        return True

    def forget_matching(self, text_hint: str) -> int:
        """Removes memories matching a 'forget this ...' voice/text instruction."""
        hint = re.sub(r"\b(forget|remove|delete|this|that|about|memory|preference)\b", " ", (text_hint or "").lower())
        tokens = [t for t in re.findall(r"[a-z0-9]{2,}", hint)]
        entries = self._load_raw()
        if not entries:
            return 0
        if not tokens:
            # Forget most recent memory if no specific keyword given ("forget this")
            self._save_all(entries[:-1])
            return 1
        kept: list[MemoryEntry] = []
        removed = 0
        for e in entries:
            hay = f"{e.key} {e.value} {e.site} {' '.join(e.tags)}".lower()
            if any(tok in hay for tok in tokens):
                removed += 1
            else:
                kept.append(e)
        if removed:
            self._save_all(kept)
        return removed

    def compact(self) -> dict[str, int]:
        """Deduplicates entries, expires stale TTL items, caps entry count, and summarizes old session logs."""
        entries = self._load_raw()
        now = datetime.now(timezone.utc)
        kept: list[MemoryEntry] = []
        seen: set[tuple[str, str, str]] = set()
        for e in reversed(entries):
            try:
                upd = datetime.fromisoformat(e.updated_at.replace("Z", "+00:00"))
                if (now - upd) > timedelta(days=e.ttl_days):
                    continue
            except Exception:
                pass
            sig = (e.kind.lower(), e.site.lower(), e.key.lower())
            if sig in seen:
                continue
            seen.add(sig)
            kept.append(e)
        kept.reverse()
        if len(kept) > self.max_entries:
            kept = kept[-self.max_entries :]
        if entries or self.json_path.exists():
            self._save_all(kept)

        # Compact session files older than 14 days into single-line digests
        compacted_sessions = 0
        if self.sessions_dir.exists():
            for p in sorted(self.sessions_dir.glob("*.md")):
                try:
                    fdate = datetime.strptime(p.stem, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    if (now - fdate).days > 14:
                        lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip().startswith("- ")]
                        if len(lines) > 3:
                            digest = f"# Session Summary {p.stem} (Compacted)\n\n- Condensed {len(lines)} events; latest: {lines[-1][2:]}\n"
                            p.write_text(digest, encoding="utf-8")
                            compacted_sessions += 1
                except Exception:
                    continue
        return {"entries_kept": len(kept), "compacted_sessions": compacted_sessions}

    def clear_all(self, session_only: bool = False) -> None:
        if session_only:
            if self.sessions_dir.exists():
                shutil.rmtree(self.sessions_dir, ignore_errors=True)
            return
        if self.json_path.exists():
            self.json_path.unlink()
        if self.md_path.exists():
            self.md_path.unlink()
        if self.sessions_dir.exists():
            shutil.rmtree(self.sessions_dir, ignore_errors=True)

    def export_data(self) -> dict[str, Any]:
        entries = [e.model_dump() for e in self._load_raw()]
        sessions: dict[str, str] = {}
        if self.sessions_dir.exists():
            for p in sorted(self.sessions_dir.glob("*.md")):
                sessions[p.name] = p.read_text(encoding="utf-8")
        return {"enabled": self.enabled, "entries": entries, "sessions": sessions}


def _cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aetherphoenix.memory", description="Manage AetherPhoenix persistent user memory.")
    parser.add_argument("--dir", default=None, help="Override memory directory (default .aetherphoenix_memory)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_clear = sub.add_parser("clear", help="Clear stored memory or only session summaries")
    p_clear.add_argument("--session", action="store_true", help="Clear only sessions/<date>.md summaries")

    sub.add_parser("list", help="List stored memory entries")

    p_del = sub.add_parser("delete", help="Delete one memory entry by ID")
    p_del.add_argument("entry_id")

    sub.add_parser("export", help="Export full memory & sessions as JSON")
    sub.add_parser("off", help="Disable persistent memory writes/retrieval (session-only mode)")
    sub.add_parser("on", help="Enable persistent memory")

    args = parser.parse_args(argv)
    store = PersistentMemoryStore(memory_dir=args.dir)

    if args.cmd == "clear":
        store.clear_all(session_only=bool(args.session))
        print(json.dumps({"ok": True, "cleared": "sessions" if args.session else "all"}))
        return 0
    if args.cmd == "list":
        entries = [e.model_dump() for e in store._load_raw()]
        print(json.dumps({"ok": True, "enabled": store.enabled, "count": len(entries), "entries": entries}, indent=2))
        return 0
    if args.cmd == "delete":
        removed = store.delete_entry(args.entry_id)
        print(json.dumps({"ok": removed, "deleted_id": args.entry_id}))
        return 0 if removed else 1
    if args.cmd == "export":
        print(json.dumps(store.export_data(), indent=2))
        return 0
    if args.cmd == "off":
        store.set_enabled(False)
        print(json.dumps({"ok": True, "enabled": False}))
        return 0
    if args.cmd == "on":
        store.set_enabled(True)
        print(json.dumps({"ok": True, "enabled": True}))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli_main())
