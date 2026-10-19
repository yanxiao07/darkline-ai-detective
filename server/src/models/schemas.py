"""API request/response schemas."""
from pydantic import BaseModel
from .case import CrimeType, Difficulty, Case, CaseListItem
from .investigation import InvestigationProgress, InvestigationListItem, InvestigationPhase, PlayerNote, Theory


class GenerateCaseRequest(BaseModel):
    difficulty: Difficulty = Difficulty.MEDIUM
    crime_type: CrimeType | None = None


class CaseListResponse(BaseModel):
    cases: list[CaseListItem]


class StartInvestigationRequest(BaseModel):
    case_id: str


class DiscoverClueRequest(BaseModel):
    clue_id: str


class SubmitTheoryRequest(BaseModel):
    content: str
    elapsed_seconds: float | None = None
    suspect_id: str | None = None
    claim_evidence: dict[str, list[str]] | None = None


class CreateNoteRequest(BaseModel):
    title: str = ""
    content: str = ""
    linked_clue_ids: list[str] = []
    linked_character_ids: list[str] = []


class UpdateNoteRequest(BaseModel):
    title: str | None = None
    content: str | None = None
    linked_clue_ids: list[str] | None = None
    linked_character_ids: list[str] | None = None


class HintRequest(BaseModel):
    area: str | None = None  # optional: "motive", "method", "identity", "timeline"


class ParallelAgentResult(BaseModel):
    name: str
    status: str = "ok"
    output: object


class ParallelAnalysisResponse(BaseModel):
    agents: list[ParallelAgentResult]
    summary: str
    next_actions: list[str] = []
    discovered_count: int
    total_clues: int


class SaveWorkspaceRequest(BaseModel):
    open_site_types: list[str] = []
    active_site_type: str | None = None
    board_clues: list[dict] = []
    board_connections: list[dict] = []
    reasoning_deadline: int | None = None
    elapsed_seconds: float | None = None


class SiteContentRequest(BaseModel):
    site_type: str
    content_id: str | None = None
    query: str | None = None


class SiteContentResponse(BaseModel):
    site_type: str
    content_blocks: list
    discoverable_clues: list[str]
