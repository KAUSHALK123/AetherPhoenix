from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


TabRole = Literal["HOME", "AGENT", "USER"]


class ProtectedHomeTabError(PermissionError):
    """Raised when an agent action attempts to navigate or close the protected HOME tab."""


@dataclass
class TabEntry:
    tab_id: str
    url: str
    title: str
    role: TabRole
    opened_by: str = "system"


class TabRegistry:
    def __init__(self, protect_home_tab: bool = True, home_url: str = "http://localhost:5173") -> None:
        self.protect_home_tab = protect_home_tab
        self.home_url = home_url
        self.tabs: dict[str, TabEntry] = {}
        self.active_agent_tab_id: str | None = None

    def register(self, tab_id: str, url: str, title: str, role: TabRole, opened_by: str = "system") -> TabEntry:
        entry = TabEntry(tab_id=tab_id, url=url, title=title, role=role, opened_by=opened_by)
        self.tabs[tab_id] = entry
        if role == "AGENT":
            self.active_agent_tab_id = tab_id
        elif self.active_agent_tab_id is None:
            self.active_agent_tab_id = tab_id
        return entry

    def get_home_tab(self) -> TabEntry | None:
        for t in self.tabs.values():
            if t.role == "HOME":
                return t
        return None

    def assert_can_mutate(self, tab_id: str, explicit_user_confirm: bool = False) -> None:
        entry = self.tabs.get(tab_id)
        if entry and entry.role == "HOME" and self.protect_home_tab and not explicit_user_confirm:
            raise ProtectedHomeTabError("HOME tab is protected; opening a new AGENT tab instead.")

    def list_numbered(self) -> list[dict]:
        return [
            {"index": i + 1, "tab_id": t.tab_id, "role": t.role, "title": t.title, "url": t.url}
            for i, t in enumerate(self.tabs.values())
        ]
