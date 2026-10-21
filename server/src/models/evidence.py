"""Private author notes grounding a rule in its actual input records."""
from pydantic import BaseModel, ConfigDict, Field


class EvidenceFact(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    clue_id: str = Field(min_length=1, max_length=80)
    excerpt: str = Field(min_length=8, max_length=600)


class EvidenceBasis(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    facts: list[EvidenceFact] = Field(min_length=2, max_length=3)
    reasoning: str = Field(min_length=16, max_length=1200)
    limitations: str = Field(min_length=8, max_length=800)
