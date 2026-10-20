"""Conversation history, idempotency and evidence rewards share a commit."""
import asyncio
import json
from datetime import datetime
from weakref import WeakValueDictionary

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.character_agent import CharacterAgent
from src.db.models import ConversationTurn
from src.domain.character_dialogue import dialogue_context, triggered_testimony
from src.domain.character_availability import contact_unavailable_reason
from src.domain.player_visibility import player_clue, player_timeline
from src.models.conversation import ChatMessage
from src.services.case_service import case_service
from src.services.investigation_service import investigation_service, _mutation_lock

_chat_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def _chat_lock(inv_id):
    lock = _chat_locks.get(inv_id)
    if lock is None:
        lock = asyncio.Lock()
        _chat_locks[inv_id] = lock
    return lock


async def _scope(db, inv_id, character_id, *, writable=False):
    progress = await investigation_service.get(db, inv_id)
    if progress is None:
        raise HTTPException(404, 'Investigation not found')
    if writable and progress.phase == 'case_closed':
        raise HTTPException(409, '调查已归档，不能继续发送消息。')
    case = await case_service.get_case(progress.case_id)
    person = next((p for p in case.characters if p.id == character_id), None) if case else None
    if person is None:
        raise HTTPException(404, 'Character not found')
    if writable and (reason := contact_unavailable_reason(case, person)):
        raise HTTPException(409, reason)
    return progress, case, person


async def get_history(db: AsyncSession, inv_id: str, character_id: str, before: int | None = None):
    await _scope(db, inv_id, character_id)
    query = select(ConversationTurn).where(ConversationTurn.investigation_id == inv_id,
                                           ConversationTurn.character_id == character_id)
    if before is not None:
        query = query.where(ConversationTurn.id < before)
    records = (await db.execute(query.order_by(ConversationTurn.id.desc()).limit(51))).scalars().all()
    page = records[:50]
    return {'turns': [json.loads(row.result_json)['turn'] for row in reversed(page)],
            'before': page[-1].id if len(records) > 50 else None}


async def list_conversations(db: AsyncSession, inv_id: str):
    progress = await investigation_service.get(db, inv_id)
    if progress is None:
        raise HTTPException(404, 'Investigation not found')
    latest = select(func.max(ConversationTurn.id).label('last_id')).where(
        ConversationTurn.investigation_id == inv_id).group_by(ConversationTurn.character_id).subquery()
    records = (await db.execute(select(ConversationTurn).join(
        latest, ConversationTurn.id == latest.c.last_id).order_by(ConversationTurn.id.desc()))).scalars().all()
    return {'conversations': [{'character_id': row.character_id,
                              'last_message': (turn := json.loads(row.result_json)['turn']).get('reply', ''),
                              'updated_at': turn.get('created_at', '')} for row in records]}


async def send_message(db: AsyncSession, inv_id: str, character_id: str, req: ChatMessage):
    # Serialize this investigation's chats without blocking verdicts during model IO.
    async with _chat_lock(inv_id):
        progress, case, person = await _scope(db, inv_id, character_id, writable=True)
        fingerprint = {'character_id': character_id, 'message': req.message, 'clue_ids': sorted(req.clue_ids)}
        previous = (await db.execute(select(ConversationTurn).where(
            ConversationTurn.investigation_id == inv_id, ConversationTurn.request_id == req.request_id))).scalar_one_or_none()
        if previous:
            if json.loads(previous.input_json) != fingerprint:
                raise HTTPException(409, '请求编号已用于另一条消息。')
            return json.loads(previous.result_json)
        discovered = set(progress.discovered_clue_ids)
        if not set(req.clue_ids) <= discovered or not set(req.clue_ids) <= {c.id for c in case.clues}:
            raise HTTPException(409, '只能附带本次调查已经记录的证据。')
        rule = triggered_testimony(case, person, req.message, req.clue_ids, discovered)
        reward = next((c for c in case.clues if rule and c.id == rule.result_clue_id and c.tier >= 2), None)
        history = (await get_history(db, inv_id, character_id))['turns']
        context = dialogue_context(case, person, progress.discovered_clue_ids, req.clue_ids,
                                   [{'message': t['message'], 'reply': t['reply']} for t in history])
        await db.rollback()  # Release read transaction before external IO.
        if rule and reward:
            reply = rule.response
        else:
            try:
                reply = await CharacterAgent().reply(context, req.message)
            except Exception as exc:
                raise HTTPException(502, '消息暂未送达，请保留内容后重试。') from exc
        async with _mutation_lock(inv_id):
            await _scope(db, inv_id, character_id, writable=True)
            record = await investigation_service.get_record(db, inv_id)
            discovered_now = json.loads(record.discovered_clue_ids or '[]')
            if reward and reward.id not in discovered_now:
                discovered_now.append(reward.id)
                record.discovered_clue_ids = json.dumps(discovered_now)
            result = {
                'turn': {'request_id': req.request_id, 'character_id': character_id,
                         'message': req.message, 'reply': reply,
                         'attachments': [{'id': c.id, 'title': c.title} for c in case.clues if c.id in req.clue_ids],
                         'created_at': datetime.now().isoformat(),
                         'clue_ids': [reward.id] if reward else []},
                'unlocked_clues': [player_clue(reward)] if reward else [],
                'timeline': player_timeline(case, set(discovered_now)),
            }
            db.add(ConversationTurn(investigation_id=inv_id, character_id=character_id,
                                    request_id=req.request_id, input_json=json.dumps(fingerprint),
                                    result_json=json.dumps(result, ensure_ascii=False)))
            await db.commit()
            return result
