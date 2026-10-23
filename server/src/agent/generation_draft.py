"""JSON-only authoring state; database sessions and model clients stay outside it."""
from pydantic import BaseModel, Field
import random

from src.models.case import (
    Case, Character, Clue, CrimeType, Deduction, Difficulty, Questioning,
    SimulatedSite, TimelineEvent, VerdictClaim,
)
from src.services.world_echo_service import WorldEcho


class GenerationDraft(BaseModel):
    difficulty: Difficulty
    crime_type: CrimeType | None = None
    entropy: int = Field(default_factory=lambda: random.randint(1, 99999))
    config: dict = Field(default_factory=dict)
    previous: dict = Field(default_factory=dict)
    skeleton: dict = Field(default_factory=dict)
    world_echoes: list[WorldEcho] = Field(default_factory=list)
    characters_raw: list[dict] = Field(default_factory=list)
    characters: list[Character] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    relevant_sites: list[str] = Field(default_factory=list)
    clues: list[Clue] = Field(default_factory=list)
    deductions: list[Deduction] = Field(default_factory=list)
    questionings: list[Questioning] = Field(default_factory=list)
    verdict_claims: list[VerdictClaim] = Field(default_factory=list)
    provenance: dict | None = None
    sites: list[SimulatedSite] = Field(default_factory=list)
    review: dict = Field(default_factory=dict)
    case: Case | None = None
