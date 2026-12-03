"""
案件存储服务 — JSON 文件 + SQLite 元数据 + 内存缓存
====================================================

设计策略：
- 案件完整数据（人物、线索、网站等）以 JSON 文件存储在 data/cases/ 目录
- 案件元数据（标题、类型、线索数等）存储在 SQLite 的 cases 表
- 两者通过 case_id 关联，JSON 文件便于 AI 生成和维护，SQLite 便于查询和列表展示
- 内存缓存避免每次请求都读取/解析 JSON（案件数据在调查期间不变）

这种混合存储兼顾了灵活性和查询效率。
"""
import json
import logging
import os
import re
import uuid
from pathlib import Path
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.config import settings
from src.db.models import CaseRecord, InvestigationRecord
from src.models.case import Case, CaseListItem
from src.domain.case_validator import validate_case
from src.services.case_memory_service import CaseMemoryService
from src.services.case_archive import CaseArchive, atomic_write_bytes

logger = logging.getLogger(__name__)


class CaseService:
    """案件持久化服务（带内存缓存）"""

    def __init__(self):
        self.cases_dir = settings.cases_dir
        self.memory_service = CaseMemoryService(settings.data_dir)
        self._cache: dict[str, tuple[Case, tuple[int, int, int]]] = {}

    @property
    def archive(self) -> CaseArchive:
        return CaseArchive(self.cases_dir)

    def _case_path(self, case_id: str) -> Path:
        """获取案件 JSON 文件的路径"""
        self.cases_dir.mkdir(parents=True, exist_ok=True)
        return self.archive.path(case_id)

    async def save_case(self, db: AsyncSession, case: Case) -> Case:
        async with self.archive.lease(case.id):
            return await self._save_case_locked(db, case)

    async def _save_case_locked(self, db: AsyncSession, case: Case) -> Case:
        """Publish once, or reconcile an identical already-published archive.

        Files and SQLite cannot share a transaction. Install complete JSON before
        committing its index, compensate known rollbacks, and retain ambiguous
        outcomes for explicit retry with the same ID.
        """
        validate_case(case)
        if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', case.id) is None:
            raise ValueError('Invalid case id')
        path = self._case_path(case.id)
        indexed = await db.get(CaseRecord, case.id)
        existing = await self.get_case(case.id) if path.exists() else None
        if existing:
            if self._authored_content(existing) != self._authored_content(case):
                raise ValueError('Case id already belongs to a different archive')
            if indexed:
                return existing
            case = existing  # Recover an unindexed file without overwriting enrichment.
        elif indexed:
            raise ValueError('Case index exists without its archive; explicit repair required')

        record = CaseRecord(
            id=case.id,
            title=case.title,
            crime_type=case.crime_type.value,
            difficulty=case.difficulty.value,
            location=case.location,
            generated_at=datetime.fromisoformat(case.generated_at),
            status=case.status,
            json_path=str(path),
            clue_count=len(case.clues),
            character_count=len(case.characters),
            generation_tokens=int((case.generation_usage or {}).get("totals", {}).get("total_tokens") or 0),
        )
        temporary = path.with_suffix(f'.{uuid.uuid4().hex}.tmp')
        payload = json.dumps(case.model_dump(), ensure_ascii=False, indent=2).encode('utf-8')
        installed = False
        try:
            if existing is None:
                with temporary.open('xb') as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            await db.merge(record)
            await db.flush()
            if existing is None:
                temporary.replace(path)
                installed = True
            await db.commit()
        except BaseException:
            try:
                # https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#sqlalchemy.ext.asyncio.AsyncSession.rollback
                await db.rollback()
                committed = await db.get(CaseRecord, case.id, populate_existing=True)
                if installed and committed is None and path.exists() and path.read_bytes() == payload:
                    path.unlink()
            except Exception:
                # An uncertain commit must keep its complete archive for reconciliation.
                logger.warning('Case publication requires reconciliation: %s', case.id)
            self._cache.pop(case.id, None)
            raise
        finally:
            temporary.unlink(missing_ok=True)
        try:
            self.memory_service.upsert_case(case)
        except Exception:
            # The index is derived from case JSON and can rebuild on the next generation.
            logger.exception("Failed to update case memory index for %s", case.id)
        # 更新缓存
        self._cache[case.id] = (case, self.archive.revision(case.id))
        return case

    @staticmethod
    def _authored_content(case: Case) -> dict:
        """Compare source facts while retaining newer optional media on replay."""
        data = case.model_dump(exclude={'scene_images', 'image_generation', 'generation_usage'})
        for person in data['characters']:
            person.pop('portrait_url', None)
        for site in data['sites']:
            for block in site['content_blocks']:
                block.pop('portrait_url', None)
                for key in ('image_url', 'image_source'):
                    block['metadata'].pop(key, None)
                fallback = f"{block['title'] or '内容配图'}：{block['raw_content'][:220]}"
                if block['metadata'].get('image_description') == fallback:
                    block['metadata'].pop('image_description')
        return data

    async def get_case(self, case_id: str) -> Case | None:
        """
        从缓存或 JSON 文件加载案件完整数据。

        案件数据在调查期间不变，因此缓存命中时直接返回，
        避免每次请求都执行 JSON 读取 + Pydantic 解析。
        检测文件修改时间以自动刷新缓存。
        """
        path = self._case_path(case_id)
        if not path.exists():
            self._cache.pop(case_id, None)
            return None

        # 检查缓存：文件未修改则命中。图片后台任务会直接更新 JSON。
        modified_at = self.archive.revision(case_id)
        if modified_at is None:
            self._cache.pop(case_id, None)
            return None
        cached = self._cache.get(case_id)
        if cached and cached[1] == modified_at:
            return cached[0]

        data = self.archive.read(case_id)
        if data is None:
            self._cache.pop(case_id, None)
            return None
        case = Case(**data)
        # 写入缓存
        self._cache[case_id] = (case, modified_at)
        return case

    async def list_cases(self, db: AsyncSession) -> list[CaseListItem]:
        """
        列出所有案件（仅元数据）。

        按生成时间倒序排列，用于大厅页面展示。
        CaseListItem 是轻量级的 Pydantic 模型，不包含完整数据。
        """
        result = await db.execute(
            select(CaseRecord).order_by(CaseRecord.generated_at.desc())
        )
        records = result.scalars().all()

        # 通关状态聚合：该案件存在 solved 记录即已侦破，分数取历史最高
        solved_map: dict[str, tuple[bool, int | None]] = {}
        if records:
            from src.db.models import InvestigationRecord as _Inv
            inv_rows = (
                await db.execute(
                    select(_Inv.case_id, _Inv.solved, _Inv.score).where(
                        _Inv.case_id.in_([r.id for r in records])
                    )
                )
            ).fetchall()
            for case_id, solved, score in inv_rows:
                entry = solved_map.setdefault(case_id, (False, None))
                best = entry[1]
                new_best = score if isinstance(score, int) and (best is None or score > best) else best
                solved_map[case_id] = (entry[0] or bool(solved), new_best)

        return [
            CaseListItem(
                id=r.id,
                title=r.title,
                crime_type=r.crime_type,
                difficulty=r.difficulty,
                clue_count=r.clue_count,
                character_count=r.character_count,
                generated_at=r.generated_at.isoformat() if r.generated_at else "",
                status=r.status,
                is_tutorial=(r.id == "tutorial_001"),
                generation_tokens=int(r.generation_tokens or 0),
                solved=solved_map.get(r.id, (False, None))[0],
                best_score=solved_map.get(r.id, (False, None))[1],
            )
            for r in records
        ]

    async def delete_case(self, db: AsyncSession, case_id: str) -> bool:
        """删除案件：移除 JSON 文件 + 数据库记录"""
        async with self.archive.lease(case_id):
            return await self._delete_case_locked(db, case_id)

    async def _delete_case_locked(self, db: AsyncSession, case_id: str) -> bool:
        saved = await db.scalar(select(InvestigationRecord.id).where(
            InvestigationRecord.case_id == case_id).limit(1))
        if saved is not None:
            raise ValueError("案卷已有调查记录，为保留调查历史无法删除。")
        path = self._case_path(case_id)
        result = await db.execute(
            select(CaseRecord).where(CaseRecord.id == case_id)
        )
        record = result.scalar_one_or_none()
        backup = path.read_bytes() if path.exists() else None
        if not record and backup is None:
            return False
        try:
            if backup is not None:
                path.unlink()
            if record:
                await db.delete(record)
                await db.commit()
        except BaseException:
            try:
                await db.rollback()
            except Exception:
                logger.warning('Case deletion rollback unavailable: %s', case_id)
            try:
                if backup is not None and not path.exists():
                    atomic_write_bytes(path, backup)
            except Exception:
                logger.warning('Case deletion requires archive recovery: %s', case_id)
            self._cache.pop(case_id, None)
            raise
        try:
            self.memory_service.remove_case(case_id)
        except Exception:
            logger.exception("Failed to remove %s from case memory index", case_id)
        self._cache.pop(case_id, None)
        return True


# 全局服务实例
case_service = CaseService()
