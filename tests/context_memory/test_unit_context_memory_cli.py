import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aetherphoenix.context_manager import ContextManager
from aetherphoenix.memory import MemoryEntry, MemoryRedactor, PersistentMemoryStore


def test_k2_context_manager_packet_compaction_and_token_budget():
    cm = ContextManager(max_recent_turns=4, max_recent_actions=4, token_budget=260)
    for i in range(12):
        cm.add_user_turn(f"Turn {i}: open page {i} and search topic about machine learning optimization #{i}", source="voice" if i % 2 else "text")
        cm.record_action("click", target=f"Search #{i}", result="ok", url=f"http://example.com/{i}", tab_index=0)

    cm.update_browser_state(
        active_url="https://www.youtube.com/results?search_query=ml",
        active_title="YouTube",
        active_tab_index=0,
        open_tabs=[
            {"index": 0, "title": "YouTube", "url": "https://www.youtube.com/"},
            {"index": 1, "title": "Google", "url": "https://www.google.com/"},
        ],
    )
    cm.last_topic = "machine learning"
    cm.last_query = "machine learning explained for beginners"

    class _FakeMark:
        def __init__(self, mid, ref, role, name):
            self.mark_id = mid
            self.ref = ref
            self.role = role
            self.name = name

    marks = [_FakeMark(1, "e1", "searchbox", "Search YouTube"), _FakeMark(2, "e2", "button", "Home")]
    pkt = cm.build_context_packet("type something related to ML there", interactive_marks=marks, relevant_memories=["[m1] topic: ML"])
    prompt_txt = cm.format_prompt_block("search it on there", interactive_marks=marks, relevant_memories=["[m1] topic: ML"])

    assert cm.older_summary != ""
    assert pkt["active_tab"]["domain"] == "www.youtube.com"
    assert len(pkt["open_tabs"]) == 2
    assert any(s["ref"] == "e1" for s in pkt["search_inputs"])
    assert "site_ref" in pkt["resolved_references"]
    assert "it_ref" in cm.resolve_references("search it there")
    assert ContextManager.approx_tokens(prompt_txt) <= 265


def test_k5_redaction_and_disk_grep_never_writes_secrets(tmp_path: Path):
    mem_dir = tmp_path / ".aetherphoenix_memory"
    store = PersistentMemoryStore(memory_dir=mem_dir)

    secrets = [
        ("password", "MySecretPass123!"),
        ("otp_code", "948201"),
        ("credit_card", "4532-1111-2222-3333"),
        ("ssn", "123-45-6789"),
        ("aadhaar", "1234 5678 9012"),
        ("pan_card", "ABCDE1234F"),
        ("api_key", "sk-or-v1-abc123def4567890"),
    ]
    for k, v in secrets:
        assert store.remember("session_fact", k, v) is None

    # Private / logged-in page contents blocked
    assert store.remember("session_fact", "inbox_dump", "Private email salary $5000", tags=["page_content"], url="https://mail.example.com/inbox") is None
    assert store.remember("session_fact", "sensitive_form", "anything", sensitive_flag=True) is None
    assert store.append_session_summary("Logged in bank transfer password=secret", url="https://bank.example.com/login") is None

    # Non-sensitive preference & topic ARE stored
    assert store.remember("topic", "interest:ml", "machine learning tutorials", site="youtube.com") is not None
    store.append_session_summary("Searched ML tutorials with password=should_redact and sk-or-v1-abcdef1234567890", url="https://youtube.com/")

    # Disk grep across every file under mem_dir: zero secret literals allowed
    forbidden = ["MySecretPass123", "948201", "4532-1111-2222-3333", "123-45-6789", "1234 5678 9012", "ABCDE1234F", "sk-or-v1-", "should_redact", "Private email salary"]
    for p in mem_dir.rglob("*"):
        if p.is_file():
            content = p.read_text(encoding="utf-8")
            for bad in forbidden:
                assert bad not in content, f"Leaked '{bad}' inside {p}"


def test_k4_k6_compaction_relevance_missing_folder_and_cli_commands(tmp_path: Path):
    mem_dir = tmp_path / ".aetherphoenix_memory"
    store = PersistentMemoryStore(memory_dir=mem_dir)

    # Safe when directory does not exist
    assert store.list_entries() == []
    assert store.retrieve_relevant("youtube ml") == []

    # Add 25 entries + 1 expired stale entry + duplicate key + old session file (>14 days)
    stale = MemoryEntry(
        id="stale001",
        kind="topic",
        key="old_topic",
        value="should expire",
        ttl_days=5,
        updated_at=(datetime.now(timezone.utc) - timedelta(days=30)).isoformat(),
    )
    store._save_all([stale])
    for i in range(10):
        store.remember("topic", f"topic_{i}", f"Topic detail {i} about systems", site="example.com")
    e_yt = store.remember("strategy", "youtube_search", "Search inside YouTube first", site="youtube.com")
    assert e_yt is not None

    old_day = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%d")
    store.sessions_dir.mkdir(parents=True, exist_ok=True)
    (store.sessions_dir / f"{old_day}.md").write_text(
        "# Old\n\n- 1: a\n- 2: b\n- 3: c\n- 4: d\n", encoding="utf-8"
    )
    comp = store.compact()
    assert comp["compacted_sessions"] == 1
    ids = {e.id for e in store.list_entries()}
    assert "stale001" not in ids

    # Relevance retrieval respects budget & prefers site match
    rel = store.retrieve_relevant("search ML", active_site="youtube.com", max_items=3, token_budget=120)
    assert len(rel) <= 3
    assert any("youtube" in r.lower() for r in rel)
    assert sum(len(r) for r in rel) <= 500

    # CLI tests: list, export, delete, clear --session, off, on, clear
    def _cli(*args):
        proc = subprocess.run(
            [sys.executable, "-m", "aetherphoenix.memory", "--dir", str(mem_dir), *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    listed = _cli("list")
    assert listed["ok"] is True and listed["count"] >= 2
    exported = _cli("export")
    assert "entries" in exported and "sessions" in exported
    deleted = _cli("delete", e_yt.id)
    assert deleted["ok"] is True
    _cli("clear", "--session")
    assert not (store.sessions_dir / f"{old_day}.md").exists()
    off_res = _cli("off")
    assert off_res["enabled"] is False
    assert PersistentMemoryStore(memory_dir=mem_dir).remember("topic", "blocked_when_off", "val") is None
    on_res = _cli("on")
    assert on_res["enabled"] is True
    _cli("clear")
    assert not store.json_path.exists()
    assert not store.md_path.exists()
