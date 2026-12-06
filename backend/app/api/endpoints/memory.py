"""API endpoints for local 4-type agent memory management (view, save, edit, delete, forget)."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.memory.agent_memory import MemoryType, get_agent_memory_store

router = APIRouter()


class SaveMemoryRequest(BaseModel):
    memory_type: MemoryType
    key: str
    value: str
    domain: str = ""
    importance: float = 0.5
    user_approved: bool = False
    field_type: Optional[str] = None
    label: str = ""


class UpdateMemoryRequest(BaseModel):
    value: str
    label: str = ""


@router.get("")
async def list_memories(memory_type: Optional[MemoryType] = Query(None)):
    store = get_agent_memory_store()
    return {
        "items": [m.model_dump() for m in store.list_memories(memory_type=memory_type)]
    }


@router.get("/search")
async def search_memories(
    q: str = Query(...),
    memory_type: Optional[MemoryType] = Query(None),
    domain: Optional[str] = Query(None),
    top_k: int = Query(5, ge=1, le=20),
):
    store = get_agent_memory_store()
    hits = store.retrieve(query=q, memory_type=memory_type, domain=domain, top_k=top_k)
    return {"results": [h.model_dump() for h in hits]}


@router.post("")
async def save_memory(req: SaveMemoryRequest):
    store = get_agent_memory_store()
    try:
        rec = store.save_memory(
            memory_type=req.memory_type,
            key=req.key,
            value=req.value,
            domain=req.domain,
            importance=req.importance,
            user_approved=req.user_approved,
            field_type=req.field_type,
            label=req.label,
        )
        return rec.model_dump()
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.put("/{memory_id}")
async def update_memory(memory_id: str, req: UpdateMemoryRequest):
    store = get_agent_memory_store()
    try:
        return store.update_memory(memory_id, req.value, label=req.label).model_dump()
    except KeyError:
        raise HTTPException(status_code=404, detail="Memory item not found")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.delete("/{memory_id}")
async def delete_memory(memory_id: str):
    store = get_agent_memory_store()
    deleted = store.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory item not found")
    return {"deleted": True, "memory_id": memory_id}


@router.post("/forget")
async def forget_memories(memory_type: Optional[MemoryType] = Query(None)):
    store = get_agent_memory_store()
    count = store.forget_all(memory_type=memory_type)
    return {"forgotten": count}
