"""Spoiler-safe, virtual-time historical echoes for newly generated cases."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from src.db.models import InvestigationRecord
from src.models.case import Case
from src.services.case_memory_service import CaseMemoryService


class WorldEcho(BaseModel):
    """The only historical-case representation allowed into site prompts."""

    case_id: str
    title: str
    crime_type: str
    location: str
    briefing: str
    source_time_period: str
    source_date: date
    state: Literal["ongoing", "resolved"]
    public_question: str
    perpetrator: str | None = None
    official_outcome: str | None = None


class WorldEchoService:
    """Derives public historical events while keeping hidden case data out of prompts."""

    ONGOING_WINDOW = timedelta(days=21)

    def __init__(self, data_dir: Path | None = None):
        self.memory_service = CaseMemoryService(data_dir)

    @staticmethod
    def case_id_from_path(path: str | Path) -> str:
        """Return a file ID portably when persisted paths use Windows separators."""
        return Path(str(path).replace("\\", "/")).stem

    @staticmethod
    def parse_virtual_start(time_period: str) -> date | None:
        """Parse only an explicit Chinese YYYY年M月D日 virtual start date."""
        match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", time_period or "")
        if not match:
            return None
        try:
            return date(*(int(part) for part in match.groups()))
        except ValueError:
            return None

    @staticmethod
    def _short(value: str, limit: int) -> str:
        return " ".join((value or "").split())[:limit]

    async def _solved_case_ids(self, db) -> set[str]:
        if db is None:
            return set()
        try:
            result = await db.execute(
                select(InvestigationRecord.case_id).where(
                    InvestigationRecord.solved.is_(True)
                )
            )
            return {str(case_id) for case_id in result.scalars().all() if case_id}
        except Exception:
            return set()

    def _source_cases(self) -> list[tuple[str, Case]]:
        """Load source-of-truth files identified by the compact local index."""
        source_cases: list[tuple[str, Case]] = []
        for record in self.memory_service.all_records():
            path = self.memory_service._case_path(record.case_id)
            try:
                case = Case.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if case.is_tutorial or case.status not in {"ready", "archived"}:
                continue
            source_cases.append((self.case_id_from_path(path), case))
        return source_cases

    def _build_echo(self, case_id: str, case: Case, source_date: date,
                    *, resolved: bool) -> WorldEcho:
        title = self._short(case.title, 48)
        state: Literal["ongoing", "resolved"] = "resolved" if resolved else "ongoing"
        perpetrator = self._short(case.solution.perpetrator, 48) if resolved else ""
        return WorldEcho(
            case_id=case_id,
            title=title,
            crime_type=case.crime_type.value,
            location=self._short(case.location, 72),
            briefing=self._short(case.briefing, 140),
            source_time_period=self._short(case.time_period, 48),
            source_date=source_date,
            state=state,
            public_question=(
                f"《{title}》仍在调查中，公众正围绕已公开信息讨论。"
                if not resolved else f"《{title}》的后续处理引发市民讨论。"
            ),
            perpetrator=perpetrator or None,
            official_outcome=(
                f"警方已确认{perpetrator}涉嫌本案，案件已侦破。"
                if perpetrator else "警方已确认案件侦破。"
            ) if resolved else None,
        )

    async def recent_echoes(self, db, *, target_time_period: str,
                            exclude_case_id: str | None = None) -> list[WorldEcho]:
        """Return timeline-eligible echoes, capped to two resolved and one ongoing."""
        target_date = self.parse_virtual_start(target_time_period)
        if target_date is None:
            return []

        solved_case_ids = await self._solved_case_ids(db)
        resolved: list[WorldEcho] = []
        ongoing: list[WorldEcho] = []
        for case_id, case in self._source_cases():
            if case_id == exclude_case_id:
                continue
            source_date = self.parse_virtual_start(case.time_period)
            if source_date is None or source_date >= target_date:
                continue
            if case_id in solved_case_ids:
                resolved.append(self._build_echo(
                    case_id, case, source_date, resolved=True
                ))
            elif target_date <= source_date + self.ONGOING_WINDOW:
                ongoing.append(self._build_echo(
                    case_id, case, source_date, resolved=False
                ))

        resolved.sort(key=lambda echo: echo.source_date, reverse=True)
        ongoing.sort(key=lambda echo: echo.source_date, reverse=True)
        echoes = resolved[:2] + ongoing[:1]
        return sorted(echoes, key=lambda echo: echo.source_date, reverse=True)

    @staticmethod
    def render_for_prompt(echoes: list[WorldEcho]) -> str:
        """Serialize only the visibility-filtered contract for an LLM site prompt."""
        return json.dumps(
            [echo.model_dump(mode="json") for echo in echoes],
            ensure_ascii=False,
        )
