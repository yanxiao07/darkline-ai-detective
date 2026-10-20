import asyncio
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base, ConversationTurn, InvestigationRecord
from src.models.conversation import ChatMessage
from src.services import conversation_service as module
from tests.test_character_dialogue import tutorial


@pytest.mark.parametrize('crime', ['murder', 'missing_person', 'kidnapping', 'conspiracy'])
def test_unavailable_victim_cannot_reply_or_unlock_evidence(monkeypatch, crime):
    case = tutorial()
    case.crime_type = crime
    case.briefing = '王建国已离世。' if crime in {'murder', 'conspiracy'} else '王建国已经失踪，至今下落不明。'
    calls = []
    class Agent:
        async def reply(self, context, message):
            calls.append(message)
            return '不应该出现的回复'
    async def load(_): return case
    monkeypatch.setattr(module, 'CharacterAgent', Agent)
    monkeypatch.setattr(module.case_service, 'get_case', load)
    async def run():
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            db.add(InvestigationRecord(id='inv', case_id=case.id, phase='exploration'))
            await db.commit()
            person = next(p for p in case.characters if p.role_in_case == 'victim')
            with pytest.raises(HTTPException) as exc:
                await module.send_message(db, 'inv', person.id, ChatMessage(request_id='blocked', message='你好'))
            assert exc.value.status_code == 409
            assert not calls
            assert not (await db.execute(select(ConversationTurn))).scalars().all()
            assert (await module.get_history(db, 'inv', person.id))['turns'] == []
        await engine.dispose()
    asyncio.run(run())


@pytest.mark.parametrize('source_site', ['chat', 'police_db', 'email'])
def test_chat_persistence_idempotence_and_evidence_gate(monkeypatch, source_site):
    case = tutorial()
    case.questionings[0].site_type = type(case.questionings[0].site_type)(source_site)
    calls = []
    class Agent:
        async def reply(self, context, message):
            calls.append(context)
            return '我只知道自己的经历，具体记录可以一起核实。'
    async def load(_): return case
    monkeypatch.setattr(module, 'CharacterAgent', Agent)
    monkeypatch.setattr(module.case_service, 'get_case', load)
    async def run():
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        zhang = next(c.id for c in case.characters if c.name == '张伟')
        async with factory() as db:
            db.add(InvestigationRecord(id='inv', case_id=case.id, phase='exploration',
                                       discovered_clue_ids='["tut_clue_04", "tut_clue_05"]'))
            await db.commit()
            assert (await module.list_conversations(db, 'inv'))['conversations'] == []
            req = ChatMessage(request_id='hello-1', message='你好', clue_ids=['tut_clue_04', 'tut_clue_05'])
            first = await module.send_message(db, 'inv', zhang, req)
            assert not first['unlocked_clues']
            assert await module.send_message(db, 'inv', zhang, req) == first
            assert len(calls) == 1
            with pytest.raises(HTTPException) as exc:
                await module.send_message(db, 'inv', zhang, req.model_copy(update={'message': '篡改'}))
            assert exc.value.status_code == 409
            req = ChatMessage(request_id='gate-1', message='你带着电脑包，是否去过收银台？', clue_ids=req.clue_ids)
            opened = await module.send_message(db, 'inv', zhang, req)
            assert opened['unlocked_clues'][0]['id'] == 'tut_clue_11'
            assert '我没一直坐在桌边' in opened['turn']['reply']
            assert len(calls) == 1  # Canonical testimony never depends on a model rewrite.
            summaries = (await module.list_conversations(db, 'inv'))['conversations']
            assert len(summaries) == 1
            assert summaries[0]['character_id'] == zhang
            assert summaries[0]['last_message'] == opened['turn']['reply']
            db.add(InvestigationRecord(id='other', case_id=case.id, phase='exploration'))
            await db.commit()
            assert (await module.list_conversations(db, 'other'))['conversations'] == []
        async with factory() as db:
            history = await module.get_history(db, 'inv', zhang)
            assert len(history['turns']) == 2
            li = next(c.id for c in case.characters if c.name == '小李')
            assert not (await module.get_history(db, 'inv', li))['turns']
            record = await db.get(InvestigationRecord, 'inv')
            assert json.loads(record.discovered_clue_ids).count('tut_clue_11') == 1
            record.phase = 'case_closed'
            await db.commit()
            with pytest.raises(HTTPException) as exc:
                await module.send_message(db, 'inv', zhang, ChatMessage(request_id='late', message='你好'))
            assert exc.value.status_code == 409
        await engine.dispose()
    asyncio.run(run())


def test_concurrent_retries_charge_once_and_history_pages_do_not_overlap(monkeypatch, tmp_path):
    case = tutorial()
    calls = []
    async def load(_): return case
    class Agent:
        async def reply(self, context, message):
            calls.append(message)
            await asyncio.sleep(0.02)
            return '只讲我知道的事。'
    monkeypatch.setattr(module, 'CharacterAgent', Agent)
    monkeypatch.setattr(module.case_service, 'get_case', load)
    async def run():
        engine = create_async_engine(f'sqlite+aiosqlite:///{tmp_path / "chat.db"}')
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        person = case.characters[0].id
        async with factory() as db:
            db.add(InvestigationRecord(id='inv', case_id=case.id, phase='exploration'))
            for i in range(51):
                db.add(ConversationTurn(investigation_id='inv', character_id=person, request_id=f'old-{i}',
                    input_json='{}', result_json=json.dumps({'turn': {'request_id': f'old-{i}',
                        'message': '旧消息', 'reply': '旧回复'}})))
            await db.commit()
        async def send():
            async with factory() as db:
                return await module.send_message(db, 'inv', person, ChatMessage(request_id='same', message='你好'))
        first, second = await asyncio.gather(send(), send())
        assert first == second and calls == ['你好']
        async with factory() as db:
            latest = await module.get_history(db, 'inv', person)
            earlier = await module.get_history(db, 'inv', person, latest['before'])
            ids = [row['request_id'] for row in earlier['turns'] + latest['turns']]
            assert len(ids) == len(set(ids)) == 52
            assert len(latest['turns']) == 50 and len(earlier['turns']) == 2
            assert earlier['before'] is None
            for inv_id, char_id in [('unknown', person), ('inv', 'unknown')]:
                with pytest.raises(HTTPException) as exc:
                    await module.get_history(db, inv_id, char_id)
                assert exc.value.status_code == 404
        await engine.dispose()
    asyncio.run(run())


@pytest.mark.parametrize('failure', ['model', 'closed', 'undiscovered', 'unavailable'])
def test_failed_or_late_chat_never_writes_half_turn(monkeypatch, failure):
    case = tutorial()
    async def load(_): return case
    monkeypatch.setattr(module.case_service, 'get_case', load)
    async def run():
        engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        class Agent:
            async def reply(self, context, message):
                if failure == 'model': raise TimeoutError('private provider data')
                if failure == 'unavailable':
                    case.characters[0].dialogue_status = 'unavailable'
                    return '迟到回复'
                async with factory() as other:
                    record = await other.get(InvestigationRecord, 'inv')
                    record.phase = 'case_closed'
                    await other.commit()
                return '迟到回复'
        monkeypatch.setattr(module, 'CharacterAgent', Agent)
        async with factory() as db:
            db.add(InvestigationRecord(id='inv', case_id=case.id, phase='exploration'))
            await db.commit()
            req = ChatMessage(request_id='failed', message='你好',
                              clue_ids=['tut_clue_05'] if failure == 'undiscovered' else [])
            with pytest.raises(HTTPException) as exc:
                await module.send_message(db, 'inv', case.characters[0].id, req)
            assert exc.value.status_code == (502 if failure == 'model' else 409)
            assert 'private provider' not in str(exc.value.detail)
            assert not (await db.execute(select(ConversationTurn))).scalars().all()
        await engine.dispose()
    asyncio.run(run())
