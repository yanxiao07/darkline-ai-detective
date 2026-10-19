"""Register fixed cases without replacing player-owned files or investigations."""
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from src.db.models import CaseRecord
from src.models.case import Case
from src.runtime_paths import copy_seed_file
from src.seed_manifest import FIXED_CASE_IDS


async def register_fixed_cases(connection: AsyncConnection, seed_dir: Path, cases_dir: Path) -> None:
    for case_id in FIXED_CASE_IDS:
        destination = cases_dir / f"{case_id}.json"
        copy_seed_file(seed_dir / "cases" / f"{case_id}.json", destination)
        if not destination.is_file():
            # Older bundles may contain only the tutorial.
            continue
        existing = (await connection.execute(
            select(CaseRecord.id).where(CaseRecord.id == case_id))).scalar_one_or_none()
        if existing is not None:
            continue
        case = Case.model_validate_json(destination.read_text(encoding="utf-8"))
        if case.id != case_id:
            raise ValueError(f"Fixed case file has a mismatched ID: {case_id}")
        await connection.execute(CaseRecord.__table__.insert().values(
            id=case.id, title=case.title, crime_type=case.crime_type.value,
            difficulty=case.difficulty.value, location=case.location,
            generated_at=datetime.fromisoformat(case.generated_at), status=case.status,
            json_path=str(destination), clue_count=len(case.clues), character_count=len(case.characters),
        ))
