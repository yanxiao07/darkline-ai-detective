"""Player notes API."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.engine import get_db
from src.services.investigation_service import investigation_service
from src.models.investigation import PlayerNote
from src.models.schemas import CreateNoteRequest, UpdateNoteRequest

router = APIRouter(prefix="/api/investigations", tags=["notes"])


@router.get("/{inv_id}/notes")
async def get_notes(inv_id: str, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return inv.notes


@router.post("/{inv_id}/notes")
async def create_note(inv_id: str, req: CreateNoteRequest, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    note = PlayerNote(
        title=req.title,
        content=req.content,
        linked_clue_ids=req.linked_clue_ids,
        linked_character_ids=req.linked_character_ids,
    )
    saved = await investigation_service.add_note(db, inv_id, note)
    return saved.model_dump()


@router.put("/{inv_id}/notes/{note_id}")
async def update_note(inv_id: str, note_id: str, req: UpdateNoteRequest, db: AsyncSession = Depends(get_db)):
    updated = await investigation_service.update_note(db, inv_id, note_id, req.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Note not found")
    return updated.model_dump()


@router.delete("/{inv_id}/notes/{note_id}")
async def delete_note(inv_id: str, note_id: str, db: AsyncSession = Depends(get_db)):
    success = await investigation_service.delete_note(db, inv_id, note_id)
    if not success:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"success": True}
