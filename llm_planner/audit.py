import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def is_url_in_allowlist(url: str, allowed_domains: list[str] | None) -> tuple[bool, str]:
    """
    Validates `url` against an optional domain allowlist (G-2).
    Empty/None allowlist permits any domain; non-empty allowlist requires an exact or subdomain match.
    """
    if not allowed_domains:
        return True, ""
    if not url or url == "about:blank":
        return True, ""

    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, f"Blocked URL without valid hostname: {url!r}"

    normalized = [d.strip().lower().lstrip(".") for d in allowed_domains if d and d.strip()]
    for dom in normalized:
        if host == dom or host.endswith(f".{dom}"):
            return True, ""
    return False, f"Domain '{host}' is not in allowlist {normalized}"


class ActionAuditLogger:
    """Append-only JSONL action audit logger for every pre-check and executed agent step (G-2)."""

    def __init__(self, log_path: str | Path | None = None) -> None:
        default_path = os.getenv("AETHER_AUDIT_LOG", "").strip() or "logs/action_audit.jsonl"
        self.log_path = Path(log_path) if log_path is not None else Path(default_path)

    def append_event(self, event: dict[str, Any]) -> dict[str, Any]:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **event,
        }
        line = json.dumps(record, default=str)
        # Open in append mode ("a") only — never truncates existing history
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
        return record

    def read_entries(self) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        out: list[dict[str, Any]] = []
        for raw in self.log_path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if s:
                out.append(json.loads(s))
        return out
