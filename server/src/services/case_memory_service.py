"""Compact, local memory used to avoid repeating recently generated cases."""
import json
from pathlib import Path

from pydantic import BaseModel, Field

from src.config import settings
from src.models.case import Case


class CaseMemoryRecord(BaseModel):
    case_id: str
    title: str
    crime_type: str
    location: str = ""
    time_period: str = ""
    character_names: list[str] = Field(default_factory=list)
    occupations: list[str] = Field(default_factory=list)
    briefing: str = ""
    motive: str = ""
    method: str = ""
    generated_at: str = ""


class CaseMemoryService:
    """Derived memory index. Complete case JSON files remain the source of truth."""

    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or settings.data_dir
        self.cases_dir = self.data_dir / "cases"
        self.memory_path = self.data_dir / "case_memory.json"

    def _case_path(self, case_id: str) -> Path:
        return self.cases_dir / f"{case_id}.json"

    @staticmethod
    def _short(value: str, limit: int) -> str:
        return " ".join(value.split())[:limit]

    @staticmethod
    def _unique(values: list[str], limit: int) -> list[str]:
        result: list[str] = []
        for value in values:
            cleaned = " ".join(str(value).split())
            if cleaned and cleaned not in result:
                result.append(cleaned)
            if len(result) >= limit:
                break
        return result

    def build_record(self, case: Case) -> CaseMemoryRecord:
        return CaseMemoryRecord(
            case_id=case.id,
            title=self._short(case.title, 32),
            crime_type=case.crime_type.value,
            location=self._short(case.location, 72),
            time_period=self._short(case.time_period, 48),
            character_names=self._unique([character.name for character in case.characters], 10),
            occupations=self._unique([character.occupation for character in case.characters], 10),
            briefing=self._short(case.briefing, 120),
            motive=self._short(case.solution.motive, 80),
            method=self._short(case.solution.method, 80),
            generated_at=case.generated_at,
        )

    def _read_index(self) -> list[CaseMemoryRecord] | None:
        if not self.memory_path.exists():
            return None
        try:
            data = json.loads(self.memory_path.read_text(encoding="utf-8"))
            records = data.get("records") if isinstance(data, dict) else None
            if not isinstance(records, list):
                return None
            return [CaseMemoryRecord.model_validate(record) for record in records]
        except Exception:
            return None

    def _write_index(self, records: list[CaseMemoryRecord]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.memory_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(
                {"version": 1, "records": [record.model_dump() for record in records]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        tmp_path.replace(self.memory_path)

    def _source_cases(self, *, include_tutorial: bool = False) -> list[Case]:
        if not self.cases_dir.exists():
            return []
        cases: list[Case] = []
        for path in self.cases_dir.glob("*.json"):
            try:
                case = Case.model_validate_json(path.read_text(encoding="utf-8"))
                if include_tutorial or not case.is_tutorial:
                    cases.append(case)
            except Exception:
                continue
        return cases

    def rebuild(self) -> list[CaseMemoryRecord]:
        records = [self.build_record(case) for case in self._source_cases()]
        records.sort(key=lambda record: record.generated_at, reverse=True)
        self._write_index(records)
        return records

    def _ensure_index(self) -> list[CaseMemoryRecord]:
        records = self._read_index()
        actual = sorted((self.build_record(case) for case in self._source_cases()),
                        key=lambda record: record.generated_at, reverse=True)
        if records != actual:
            self._write_index(actual)
            return actual
        return records

    def reserved_character_names(self, *, exclude_case_id: str | None = None) -> list[str]:
        """Untruncated identities from source files, including tutorial and older cases."""
        return sorted({person.name.strip() for case in self._source_cases(include_tutorial=True)
                       if case.id != exclude_case_id for person in case.characters if person.name.strip()})

    def recent_records(self, limit: int = 8) -> list[CaseMemoryRecord]:
        return self.all_records()[:limit]

    def all_records(self) -> list[CaseMemoryRecord]:
        records = self._ensure_index()
        return sorted(records, key=lambda record: record.generated_at, reverse=True)

    def upsert_case(self, case: Case) -> None:
        records = {record.case_id: record for record in self._ensure_index()}
        records[case.id] = self.build_record(case)
        self._write_index(sorted(records.values(), key=lambda record: record.generated_at, reverse=True))

    def remove_case(self, case_id: str) -> None:
        records = [record for record in self._ensure_index() if record.case_id != case_id]
        self._write_index(records)

    def render_avoidance_context(
        self,
        records: list[CaseMemoryRecord] | None = None,
        *,
        limit: int = 8,
        max_chars: int = 1600,
    ) -> str:
        records = records if records is not None else self.recent_records(limit)
        if not records:
            return ""
        output = (
            "\n\n## 历史案件避让记忆\n"
            "以下仅为禁止复用的创作指纹，不是本案背景，不得继承旧案人物、关系或事件。新案件避免复用标题意象、职业组合、地点和核心动机/手法。\n"
        )
        for record in records[:limit]:
            def anonymize(text: str) -> str:
                for name in sorted(record.character_names, key=len, reverse=True):
                    text = text.replace(name, '旧案人物')
                return text
            line = (
                f"- 《{record.title}》｜{record.crime_type}｜地点：{record.location}｜"
                f"职业：{'、'.join(record.occupations)}｜"
                f"禁用动机：{anonymize(record.motive)} 禁用手法：{anonymize(record.method)}\n"
            )
            remaining = max_chars - len(output)
            if remaining <= 0:
                break
            output += line[:remaining]
            if len(line) > remaining:
                break
        return output[:max_chars]


case_memory_service = CaseMemoryService()
