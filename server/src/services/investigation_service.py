"""
调查持久化服务
===============

管理调查进度的数据库操作：
- CRUD 调查记录
- 线索发现追踪
- 推理历史管理
- 笔记管理
- 提示使用记录

数据存储：SQLite (aiosqlite 异步驱动)
JSON 字段：手动序列化/反序列化（SQLite 无原生 JSON 列）
"""
import json
import asyncio
from weakref import WeakValueDictionary
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.db.models import InvestigationRecord
from src.domain.investigation_hints import investigation_hint
from src.models.case import Case, SiteType
from src.models.investigation import (
    InvestigationProgress, InvestigationPhase, InvestigationListItem,
    PlayerNote, Theory, CaseOutcome,
)

# The desktop backend runs one process. Share locks across its request sessions;
# weak values release idle investigations instead of accumulating forever.
_mutation_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def _mutation_lock(inv_id: str) -> asyncio.Lock:
    lock = _mutation_locks.get(inv_id)
    if lock is None:
        lock = asyncio.Lock()
        _mutation_locks[inv_id] = lock
    return lock


class InvestigationService:
    """调查进度持久化服务"""

    @staticmethod
    def _load_json_list(raw: str | None) -> list:
        return json.loads(raw) if raw else []

    @staticmethod
    def _dump_json(value: list[dict] | list[str]) -> str:
        return json.dumps(value, ensure_ascii=False)

    @staticmethod
    def _site_type_or_none(site_type: str | None) -> SiteType | None:
        if not site_type:
            return None
        try:
            return SiteType(site_type)
        except ValueError:
            return None

    async def create(self, db: AsyncSession, case_id: str, case_title: str,
                     total_clues: int) -> InvestigationProgress:
        """
        创建新的调查记录。

        幂等保护：若该案件已存在"简报阶段且零进度"的记录（例如开发模式
        StrictMode 双触发 effect 或重复请求造成的并发创建），直接复用该记录，
        避免同一案件堆积废弃调查、把玩家进度分裂到不同调查上。

        参数:
            case_id: 关联的案件 ID
            case_title: 案件标题（冗余存储，便于列表展示）
            total_clues: 案件线索总数
        """
        existing = (
            await db.execute(
                select(InvestigationRecord)
                .where(InvestigationRecord.case_id == case_id)
                .where(InvestigationRecord.phase == "briefing")
                .where(InvestigationRecord.discovered_clue_ids == "[]")
                .where(InvestigationRecord.board_clues == "[]")
                .where(InvestigationRecord.open_site_types == "[]")
                .order_by(InvestigationRecord.started_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return InvestigationProgress(
                id=existing.id,
                case_id=existing.case_id,
                phase=InvestigationPhase(existing.phase),
                discovered_clue_ids=[],
                total_clues=existing.total_clues or total_clues,
                elapsed_seconds=float(existing.time_seconds or 0),
                started_at=existing.started_at.isoformat() if existing.started_at else "",
            )

        inv = InvestigationProgress(case_id=case_id)
        record = InvestigationRecord(
            id=inv.id,
            case_id=case_id,
            case_title=case_title,
            phase=inv.phase.value,
            discovered_clue_ids="[]",
            visited_sites="[]",
            open_site_types="[]",
            active_site_type=None,
            notes_json="[]",
            theories_json="[]",
            hint_count=0,
            hints_used="[]",
            board_clues="[]",
            board_connections="[]",
            reasoning_deadline=None,
            total_clues=total_clues,
        )
        db.add(record)
        await db.commit()
        return inv

    async def get(self, db: AsyncSession, inv_id: str) -> InvestigationProgress | None:
        """
        加载调查记录。

        从 SQLite 读取原始数据，反序列化 JSON 字段，
        构造 Pydantic 模型对象返回。
        """
        result = await db.execute(
            select(InvestigationRecord).where(InvestigationRecord.id == inv_id)
        )
        record = result.scalar_one_or_none()
        if not record:
            return None

        return InvestigationProgress(
            id=record.id,
            case_id=record.case_id,
            phase=InvestigationPhase(record.phase),
            discovered_clue_ids=self._load_json_list(record.discovered_clue_ids),
            visited_sites=self._load_json_list(record.visited_sites),
            open_site_types=[
                site_type for site_type in (
                    self._site_type_or_none(site) for site in self._load_json_list(record.open_site_types)
                ) if site_type is not None
            ],
            active_site_type=self._site_type_or_none(record.active_site_type),
            notes=[PlayerNote(**n) for n in self._load_json_list(record.notes_json)],
            theories=[Theory(**t) for t in self._load_json_list(record.theories_json)],
            hint_count=record.hint_count or 0,
            hints_used=self._load_json_list(record.hints_used),
            board_clues=self._load_json_list(record.board_clues),
            board_connections=self._load_json_list(record.board_connections),
            reasoning_deadline=record.reasoning_deadline,
            elapsed_seconds=float(record.time_seconds or 0),
            started_at=record.started_at.isoformat() if record.started_at else "",
            completed_at=record.completed_at.isoformat() if record.completed_at else None,
            outcome=(
                CaseOutcome(**json.loads(record.outcome_json))
                if record.outcome_json else None
            ),
        )

    async def get_record(self, db: AsyncSession, inv_id: str) -> InvestigationRecord | None:
        result = await db.execute(
            select(InvestigationRecord).where(InvestigationRecord.id == inv_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def require_open_investigation(self, db: AsyncSession, inv_id: str) -> InvestigationProgress:
        inv = await self.get(db, inv_id)
        if not inv:
            raise ValueError("Investigation not found")
        if inv.phase == InvestigationPhase.CASE_CLOSED:
            raise RuntimeError("Investigation already closed")
        return inv

    async def update_phase(self, db: AsyncSession, inv_id: str, phase: InvestigationPhase):
        """更新调查阶段"""
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if record and record.phase != InvestigationPhase.CASE_CLOSED.value:
                record.phase = phase.value
                await db.commit()

    async def add_clue(self, db: AsyncSession, inv_id: str, clue_id: str) -> list[str]:
        """Merge with fresh evidence under the same lock used by verdicts/chat."""
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                raise ValueError('Investigation not found')
            if record.phase == InvestigationPhase.CASE_CLOSED.value:
                raise RuntimeError('Investigation already closed')
            clues = self._load_json_list(record.discovered_clue_ids)
            if clue_id not in clues:
                clues.append(clue_id)
                record.discovered_clue_ids = self._dump_json(clues)
                await db.commit()
            return clues

    async def add_visited_site(self, db: AsyncSession, inv_id: str, site_id: str):
        """记录已访问的网站类型"""
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                return
            sites = self._load_json_list(record.visited_sites)
            if site_id not in sites:
                sites.append(site_id)
                record.visited_sites = self._dump_json(sites)
                await db.commit()

    async def save_workspace(self, db: AsyncSession, inv_id: str, *,
                             open_site_types: list[str] | None = None,
                             active_site_type: str | None = None,
                             active_site_type_provided: bool = False,
                             board_clues: list[dict] | None = None,
                             board_connections: list[dict] | None = None,
                             reasoning_deadline: int | None = None,
                             elapsed_seconds: float | None = None):
        """持久化前端工作区状态和玩家实际调查时长。"""
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                raise ValueError('Investigation not found')
            if record.phase == InvestigationPhase.CASE_CLOSED.value:
                raise RuntimeError('Investigation already closed')

            if open_site_types is not None:
                record.open_site_types = self._dump_json(open_site_types)
            if active_site_type_provided or active_site_type is not None:
                record.active_site_type = active_site_type or None
            if board_clues is not None:
                record.board_clues = self._dump_json(board_clues)
            if board_connections is not None:
                record.board_connections = self._dump_json(board_connections)
            record.reasoning_deadline = reasoning_deadline
            if elapsed_seconds is not None:
                record.time_seconds = max(0.0, float(elapsed_seconds))
            await db.commit()

    # ── 笔记管理 ──
    async def add_note(self, db: AsyncSession, inv_id: str, note: PlayerNote) -> PlayerNote:
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                return note
            notes = [PlayerNote(**n) for n in self._load_json_list(record.notes_json)]
            notes.append(note)
            record.notes_json = self._dump_json([n.model_dump() for n in notes])
            await db.commit()
            return note

    async def update_note(self, db: AsyncSession, inv_id: str, note_id: str,
                          updates: dict) -> PlayerNote | None:
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                return None
            notes = [PlayerNote(**n) for n in self._load_json_list(record.notes_json)]
            for i, n in enumerate(notes):
                if n.id == note_id:
                    for k, v in updates.items():
                        if v is not None:
                            setattr(notes[i], k, v)
                    notes[i].updated_at = datetime.now().isoformat()
                    record.notes_json = self._dump_json([n.model_dump() for n in notes])
                    await db.commit()
                    return notes[i]
            return None

    async def delete_note(self, db: AsyncSession, inv_id: str, note_id: str) -> bool:
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                return False
            notes = [PlayerNote(**n) for n in self._load_json_list(record.notes_json)]
            filtered = [n for n in notes if n.id != note_id]
            if len(filtered) == len(notes):
                return False
            record.notes_json = self._dump_json([n.model_dump() for n in filtered])
            await db.commit()
            return True

    # ── 推理管理 ──
    async def add_theory(self, db: AsyncSession, inv_id: str, theory: Theory) -> Theory:
        record = await self.get_record(db, inv_id)
        if not record:
            return theory
        theories = [Theory(**t) for t in self._load_json_list(record.theories_json)]
        theories.append(theory)
        record.theories_json = self._dump_json([t.model_dump() for t in theories])
        await db.commit()
        return theory

    async def complete(self, db: AsyncSession, inv_id: str,
                       outcome: CaseOutcome | None = None,
                       time_seconds: float | None = None,
                       score: int = 0,
                       solved: bool = False):
        """Complete an investigation and persist its automatic outcome."""
        record = await self.get_record(db, inv_id)
        if not record:
            return
        self._apply_completion(record, outcome, time_seconds, score, solved)
        await db.commit()

    @staticmethod
    def _apply_completion(record, outcome, time_seconds, score, solved):
        record.phase = InvestigationPhase.CASE_CLOSED.value
        record.completed_at = datetime.now()
        record.solved = solved if outcome is None else outcome.solved
        record.score = score if outcome is None else outcome.score
        if time_seconds is not None:
            record.time_seconds = max(0.0, float(time_seconds))
        else:
            record.time_seconds = max(0.0, float(record.time_seconds or 0))
        record.reasoning_deadline = None
        record.outcome_json = json.dumps(
            outcome.model_dump() if outcome else {"auto_solved": True, "score": score, "solved": solved},
            ensure_ascii=False,
        )

    async def record_verdict(self, db: AsyncSession, inv_id: str, theory: Theory,
                             elapsed_seconds: float | None = None):
        """Persist a verdict and its outcome together, with closure as a one-way state."""
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if record is None:
                raise ValueError("Investigation not found")
            if record.phase == InvestigationPhase.CASE_CLOSED.value:
                raise RuntimeError("Investigation already closed")
            theories = self._load_json_list(record.theories_json)
            theories.append(theory.model_dump())
            record.theories_json = self._dump_json(theories)
            if theory.case_solved:
                self._apply_completion(record, None, elapsed_seconds, int((theory.score or 0) * 10), True)
            else:
                record.phase = InvestigationPhase.THEORY_BUILDING.value
            await db.commit()

    async def add_hint(self, db: AsyncSession, inv_id: str, case: Case, area: str | None):
        async with _mutation_lock(inv_id):
            record = await self.get_record(db, inv_id)
            if not record:
                raise ValueError("Investigation not found")
            if record.phase == InvestigationPhase.CASE_CLOSED.value:
                raise RuntimeError("Investigation already closed")
            count = record.hint_count or 0
            hint = investigation_hint(case, self._load_json_list(record.discovered_clue_ids), count, area)
            record.hint_count = count + 1
            record.hints_used = self._dump_json([*self._load_json_list(record.hints_used), hint])
            await db.commit()
            return hint, record.hint_count

    async def list_investigations(self, db: AsyncSession) -> list[InvestigationListItem]:
        """列出所有调查记录（按开始时间倒序）"""
        result = await db.execute(
            select(InvestigationRecord).order_by(InvestigationRecord.started_at.desc())
        )
        records = result.scalars().all()
        return [
            InvestigationListItem(
                id=r.id, case_id=r.case_id, case_title=r.case_title,
                phase=r.phase,
                discovered_count=len(self._load_json_list(r.discovered_clue_ids)),
                total_clues=r.total_clues,
                started_at=r.started_at.isoformat() if r.started_at else "",
                completed_at=r.completed_at.isoformat() if r.completed_at else None,
                elapsed_seconds=float(r.time_seconds or 0),
                solved=r.solved, score=r.score,
            )
            for r in records
        ]


# 全局服务实例
investigation_service = InvestigationService()
