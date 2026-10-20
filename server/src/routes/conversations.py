from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.engine import get_db
from src.models.conversation import ChatMessage
from src.services.conversation_service import get_history, send_message, list_conversations

router = APIRouter(prefix='/api/investigations', tags=['conversations'])


@router.get('/{inv_id}/conversations')
async def conversations(inv_id: str, db: AsyncSession = Depends(get_db)):
    return await list_conversations(db, inv_id)


@router.get('/{inv_id}/conversations/{character_id}')
async def history(inv_id: str, character_id: str, before: int | None = Query(None, gt=0, le=2**63-1),
                  db: AsyncSession = Depends(get_db)):
    return await get_history(db, inv_id, character_id, before)


@router.post('/{inv_id}/conversations/{character_id}')
async def send(inv_id: str, character_id: str, req: ChatMessage, db: AsyncSession = Depends(get_db)):
    return await send_message(db, inv_id, character_id, req)
