"""Phase 4: Four-type local memory (SQLite + vector index) with consent & sensitive-data blocklist."""

import hashlib
import json
import math
import sqlite3
import time
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from app.memory.sensitive_guard import is_sensitive_memory_item

try:
    import faiss  # type: ignore
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover
    faiss = None
    np = None


class MemoryType(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    PROFILE = "profile"
    PROCEDURAL = "procedural"


class MemoryRecord(BaseModel):
    memory_id: str = Field(default_factory=lambda: str(uuid4()))
    memory_type: MemoryType
    key: str
    value: str
    domain: str = ""
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    user_approved: bool = False
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievedMemory(BaseModel):
    record: MemoryRecord
    relevance_score: float
    recency_score: float
    importance_score: float
    combined_score: float


def _embed_text(text: str, dim: int = 128) -> List[float]:
    vec = [0.0] * dim
    words = (text or "").lower().split()
    tokens = list(words) + [
        f"{words[i]}_{words[i+1]}" for i in range(max(0, len(words) - 1))
    ]
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        vec[idx] += 1.0 if ((h >> 16) & 1) else -1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [v / norm for v in vec]
    return vec


class AgentMemoryStore:
    """Local-only SQLite + vector store for working, episodic, profile, and procedural memory."""

    def __init__(self, db_path: Optional[Path] = None, dim: int = 128):
        self.db_path = db_path or (Path("artifacts") / "agent_memory.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.dim = dim
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS agent_memories (
                    memory_id TEXT PRIMARY KEY,
                    memory_type TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT '',
                    importance REAL NOT NULL DEFAULT 0.5,
                    user_approved INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                )
                """)
            conn.commit()

    def save_memory(
        self,
        memory_type: MemoryType,
        key: str,
        value: str,
        domain: str = "",
        importance: float = 0.5,
        user_approved: bool = False,
        field_type: Optional[str] = None,
        label: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryRecord:
        reason = is_sensitive_memory_item(
            key=key, value=value, field_type=field_type, label=label
        )
        if reason:
            raise ValueError(reason)

        if memory_type == MemoryType.PROFILE and not user_approved:
            raise PermissionError(
                "Profile memory requires explicit user approval before saving."
            )

        now = time.time()
        rec = MemoryRecord(
            memory_type=memory_type,
            key=key,
            value=value,
            domain=domain,
            importance=importance,
            user_approved=user_approved,
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_memories
                (memory_id, memory_type, key, value, domain, importance, user_approved, created_at, updated_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.memory_id,
                    rec.memory_type.value,
                    rec.key,
                    rec.value,
                    rec.domain,
                    rec.importance,
                    1 if rec.user_approved else 0,
                    rec.created_at,
                    rec.updated_at,
                    json.dumps(rec.metadata),
                ),
            )
            conn.commit()
        return rec

    def list_memories(
        self, memory_type: Optional[MemoryType] = None
    ) -> List[MemoryRecord]:
        with self._connect() as conn:
            if memory_type is not None:
                rows = conn.execute(
                    "SELECT * FROM agent_memories WHERE memory_type = ? ORDER BY updated_at DESC",
                    (memory_type.value,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_memories ORDER BY updated_at DESC"
                ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def update_memory(
        self, memory_id: str, new_value: str, label: str = ""
    ) -> MemoryRecord:
        existing = self.get_memory(memory_id)
        if not existing:
            raise KeyError(f"Memory {memory_id} not found")
        reason = is_sensitive_memory_item(
            key=existing.key, value=new_value, label=label
        )
        if reason:
            raise ValueError(reason)
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "UPDATE agent_memories SET value = ?, updated_at = ? WHERE memory_id = ?",
                (new_value, now, memory_id),
            )
            conn.commit()
        return self.get_memory(memory_id)  # type: ignore[return-value]

    def get_memory(self, memory_id: str) -> Optional[MemoryRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM agent_memories WHERE memory_id = ?", (memory_id,)
            ).fetchone()
        return self._row_to_record(row) if row else None

    def delete_memory(self, memory_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM agent_memories WHERE memory_id = ?", (memory_id,)
            )
            conn.commit()
            return cur.rowcount > 0

    def forget_all(self, memory_type: Optional[MemoryType] = None) -> int:
        with self._connect() as conn:
            if memory_type is not None:
                cur = conn.execute(
                    "DELETE FROM agent_memories WHERE memory_type = ?",
                    (memory_type.value,),
                )
            else:
                cur = conn.execute("DELETE FROM agent_memories")
            conn.commit()
            return cur.rowcount

    def retrieve(
        self,
        query: str,
        memory_type: Optional[MemoryType] = None,
        domain: Optional[str] = None,
        top_k: int = 5,
    ) -> List[RetrievedMemory]:
        """Retrieves memories scored by relevance (vector cosine), recency, and importance."""
        candidates = self.list_memories(memory_type=memory_type)
        if domain:
            candidates = [c for c in candidates if not c.domain or c.domain == domain]
        if not candidates:
            return []

        q_vec = _embed_text(query, self.dim)
        vecs = [
            _embed_text(f"{c.key} {c.value} {c.domain}", self.dim) for c in candidates
        ]

        if faiss is not None and np is not None:
            mat = np.array(vecs, dtype=np.float32)
            q_arr = np.array(q_vec, dtype=np.float32).reshape(1, -1)
            index = faiss.IndexFlatIP(self.dim)
            index.add(mat)
            sims, _ = index.search(q_arr, len(candidates))
            rel_scores = [float(max(0.0, s)) for s in sims[0]]
        else:
            rel_scores = [
                float(max(0.0, sum(a * b for a, b in zip(v, q_vec)))) for v in vecs
            ]

        now = time.time()
        scored: List[RetrievedMemory] = []
        for rec, rel in zip(candidates, rel_scores):
            age_hours = max(0.0, (now - rec.updated_at) / 3600.0)
            recency = 1.0 / (1.0 + age_hours / 24.0)
            combined = round(0.55 * rel + 0.25 * recency + 0.20 * rec.importance, 4)
            scored.append(
                RetrievedMemory(
                    record=rec,
                    relevance_score=round(rel, 4),
                    recency_score=round(recency, 4),
                    importance_score=round(rec.importance, 4),
                    combined_score=combined,
                )
            )
        scored.sort(key=lambda x: x.combined_score, reverse=True)
        return scored[:top_k]

    def suggest_autofill(
        self, field_label: str, domain: str = ""
    ) -> Optional[Dict[str, Any]]:
        """Suggests a profile value for a form field; caller must confirm with the user before typing."""
        if is_sensitive_memory_item(key=field_label, label=field_label):
            return None
        hits = self.retrieve(
            field_label, memory_type=MemoryType.PROFILE, domain=domain, top_k=1
        )
        if not hits:
            return None
        top = hits[0]
        return {
            "memory_id": top.record.memory_id,
            "key": top.record.key,
            "suggested_value": top.record.value,
            "requires_user_confirmation": True,
            "score": top.combined_score,
        }

    def _row_to_record(self, row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            memory_id=row["memory_id"],
            memory_type=MemoryType(row["memory_type"]),
            key=row["key"],
            value=row["value"],
            domain=row["domain"],
            importance=float(row["importance"]),
            user_approved=bool(row["user_approved"]),
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
            metadata=json.loads(row["metadata_json"] or "{}"),
        )


_GLOBAL_MEMORY_STORE: Optional[AgentMemoryStore] = None


def get_agent_memory_store() -> AgentMemoryStore:
    global _GLOBAL_MEMORY_STORE
    if _GLOBAL_MEMORY_STORE is None:
        _GLOBAL_MEMORY_STORE = AgentMemoryStore()
    return _GLOBAL_MEMORY_STORE
