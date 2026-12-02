"""Spoiler-safe, virtual-time historical echoes for newly generated cases."""
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from src.db.models import InvestigationRecord
from src.models.case import Case, SiteContentBlock, SiteType
from src.services.case_memory_service import CaseMemoryService


# Full dates establish the year for later shortened range endpoints in the same string.
_CALENDAR_DATE = re.compile(
    r'(?<!\d)(?:(?P<iso>\d{4})-(?P<im>\d{1,2})-(?P<id>\d{1,2})(?!\d)'
    r'|(?:(?P<year>\d{4})年)?(?P<month>\d{1,2})月(?P<day>\d{1,2})(?:日|\b)'
    r'|(?:至|到|—|–|~|～|-)\s*(?P<end_day>\d{1,2})日)'
)


def _calendar_dates(text: str, anchor: date | None = None) -> list[date]:
    dates = []
    for match in _CALENDAR_DATE.finditer(text):
        previous = dates[-1] if dates else anchor
        if year := (match['iso'] or match['year']):
            stamp = date(int(year), int(match['im'] or match['month']), int(match['id'] or match['day']))
        elif previous is None:
            raise ValueError('date range has no year')
        elif match['end_day']:
            stamp = date(previous.year, previous.month, int(match['end_day']))
            if stamp < previous:
                raise ValueError('ambiguous end of month')
        else:
            month = int(match['month'])
            stamp = date(previous.year + int(month < previous.month), month, int(match['day']))
        dates.append(stamp)
    return dates


class WorldEcho(BaseModel):
    """Public historical facts for compiled background, never current-story prompts."""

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

    def __init__(self, data_dir: Path | None = None):
        self.memory_service = CaseMemoryService(data_dir)

    @staticmethod
    def case_id_from_path(path: str | Path) -> str:
        """Return a file ID portably when persisted paths use Windows separators."""
        return Path(str(path).replace("\\", "/")).stem

    @staticmethod
    def parse_virtual_start(time_period: str) -> date | None:
        """Read the first explicit virtual calendar date; relative seasons have no ordering."""
        try:
            dates = _calendar_dates(time_period or '')
        except ValueError:
            return None
        return dates[0] if dates else None

    @staticmethod
    def latest_case_date(case: Case) -> date | None:
        """Include the range end and any later confirmed investigation event."""
        try:
            dates = _calendar_dates(case.time_period)
            if not dates:
                return None
            for event in case.timeline:
                if event.confirmed:
                    dates.extend(_calendar_dates(event.timestamp, anchor=dates[0]))
        except ValueError:
            return None
        return max(dates)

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

    def _build_echo(self, case_id: str, case: Case, source_date: date) -> WorldEcho:
        title = self._short(case.title, 48)
        perpetrator = self._short(case.solution.perpetrator, 48)
        return WorldEcho(
            case_id=case_id,
            title=title,
            crime_type=case.crime_type.value,
            location=self._short(case.location, 72),
            briefing=self._short(case.briefing, 140),
            source_time_period=self._short(case.time_period, 48),
            source_date=source_date,
            state='resolved',
            public_question=f"《{title}》的后续处理引发市民讨论。",
            perpetrator=perpetrator or None,
            official_outcome=(
                f"警方已确认{perpetrator}涉嫌本案，案件已侦破。"
                if perpetrator else "警方已确认案件侦破。"
            ),
        )

    async def recent_echoes(self, db, *, target_time_period: str,
                            exclude_case_id: str | None = None) -> list[WorldEcho]:
        """Only cases actually solved by a player may become later background news."""
        target_date = self.parse_virtual_start(target_time_period)
        if target_date is None:
            return []

        solved_case_ids = await self._solved_case_ids(db)
        resolved: list[WorldEcho] = []
        for case_id, case in self._source_cases():
            if case_id == exclude_case_id or case_id not in solved_case_ids:
                continue
            source_date = self.latest_case_date(case)
            if source_date is None or source_date >= target_date:
                continue
            resolved.append(self._build_echo(case_id, case, source_date))

        resolved.sort(key=lambda echo: echo.source_date, reverse=True)
        return resolved[:2]

    @staticmethod
    def site_backgrounds(echoes: list[WorldEcho], sites: list[SiteType], *, target_time_period: str,
                         target_title: str, available_authors: list[str]) -> dict[SiteType, SiteContentBlock]:
        """Assign each older case once, before concurrent site creation or checkpoint reuse."""
        seed = f'{target_title}|{target_time_period}'
        channels = sorted({site for site in sites if site in {SiteType.NEWS, SiteType.SOCIAL}
                           or (site == SiteType.CHAT and available_authors)},
                          key=lambda site: sha256(f'{seed}|{site.value}'.encode()).digest())
        blocks = {}
        used_ids = set()
        for echo in echoes:
            if not channels or len(blocks) == 2:
                break
            if echo.case_id in used_ids:
                continue
            site = channels[0]
            block = WorldEchoService.background_block(echo, site, target_time_period=target_time_period,
                                                      available_authors=available_authors)
            if block:
                blocks[site] = block
                channels.pop(0)
                used_ids.add(echo.case_id)
        return blocks

    @staticmethod
    def background_block(echo: WorldEcho, site_type: SiteType, *, target_time_period: str,
                         available_authors: list[str]) -> SiteContentBlock | None:
        """Compile verified public facts separately; the model cannot turn them into evidence."""
        target_date = WorldEchoService.parse_virtual_start(target_time_period)
        if (echo.state != 'resolved' or not echo.official_outcome or target_date is None
                or echo.source_date >= target_date or site_type not in {SiteType.NEWS, SiteType.SOCIAL, SiteType.CHAT}):
            return None
        timestamp = target_date.strftime('%Y年%m月%d日') + ' 09:00'
        title = f'旧案回访｜{echo.title}'
        location = f'{echo.location}，' if echo.location else ''
        report = f'{location}《{echo.title}》的侦查结果已经公布。{echo.official_outcome}'
        metadata = {'world_echo': True, 'referenced_case_id': echo.case_id, 'echo_state': 'resolved',
                    'timestamp': timestamp, 'has_image': 'false'}
        block_type = 'noise'
        if site_type == SiteType.CHAT:
            if not available_authors:
                return None
            author = min(available_authors, key=lambda name: sha256(
                f'{echo.case_id}|{target_date}|{name}'.encode()).digest())
            metadata.update(has_moments='true', participants=author, sender_0=author,
                            start_date=timestamp.split(' ')[0], last_time='09:00', likes='0', comments_count='0')
            if (target_date - echo.source_date).days <= 7:
                note = f'还记得《{echo.title}》吗？我刚看到后续了。'
            else:
                note = f'今天翻到《{echo.title}》。原来这案子已经破了，我一直记着当初那个标题。'
            report = f'{author}\n{note}\n{echo.official_outcome}'
            block_type = 'chat_log'
        elif site_type == SiteType.SOCIAL:
            report = f'#本地旧闻# 《{echo.title}》的结案通报：{echo.official_outcome}'
            metadata.update(author='本地资讯', verified='true', likes='0', comments='0', reposts='0')
        else:
            metadata.update(reporter='本报讯', source='本地新闻', comments='0')
        return SiteContentBlock(block_type=block_type, title=title, raw_content=report,
                                metadata=metadata, linked_clue_ids=[])
