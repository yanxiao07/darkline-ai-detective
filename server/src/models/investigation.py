"""Investigation-related Pydantic models."""
from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, Field
from .case import new_id, now, SiteType


class InvestigationPhase(StrEnum):
    BRIEFING = "briefing"
    EXPLORATION = "exploration"
    ANALYSIS = "analysis"
    THEORY_BUILDING = "theory_building"
    CASE_CLOSED = "case_closed"


class PlayerNote(BaseModel):
    id: str = Field(default_factory=new_id)
    title: str = ""
    content: str = ""
    linked_clue_ids: list[str] = []
    linked_character_ids: list[str] = []
    created_at: str = Field(default_factory=now)
    updated_at: str = Field(default_factory=now)


class ClaimFeedback(BaseModel):
    id: str
    title: str
    satisfied: bool
    matched_sets: list[list[str]] | None = None


class Theory(BaseModel):
    id: str = Field(default_factory=new_id)
    content: str
    ai_evaluation: str | None = None
    score: float | None = None
    submitted_at: str = Field(default_factory=now)
    case_solved: bool | None = None
    verdict_mode: str | None = None
    suspect_id: str | None = None
    claim_evidence: dict[str, list[str]] | None = None
    claim_feedback: list[ClaimFeedback] = []


class CaseOutcome(BaseModel):
    solved: bool = False
    accuracy: float = 0.0
    player_narrative: str = ""
    ai_feedback: str = ""
    missed_clue_ids: list[str] = []
    score: int = 0
    time_taken_seconds: float = 0.0


class InvestigationProgress(BaseModel):
    id: str = Field(default_factory=new_id)
    case_id: str
    phase: InvestigationPhase = InvestigationPhase.BRIEFING
    discovered_clue_ids: list[str] = []
    visited_sites: list[str] = []
    open_site_types: list[SiteType] = []
    active_site_type: SiteType | None = None
    search_history: list[str] = []
    notes: list[PlayerNote] = []
    theories: list[Theory] = []
    hint_count: int = 0
    hints_used: list[str] = []
    board_clues: list[dict] = []
    board_connections: list[dict] = []
    reasoning_deadline: int | None = None
    elapsed_seconds: float = 0.0
    started_at: str = Field(default_factory=now)
    completed_at: str | None = None
    outcome: CaseOutcome | None = None


class InvestigationListItem(BaseModel):
    id: str
    case_id: str
    case_title: str
    phase: InvestigationPhase
    discovered_count: int
    total_clues: int
    started_at: str
    completed_at: str | None
    elapsed_seconds: float
    solved: bool | None
    score: int | None
