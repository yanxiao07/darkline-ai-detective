"""Case-related Pydantic models."""
from datetime import datetime
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator
from src.models.evidence import EvidenceBasis
import uuid


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> str:
    return datetime.now().isoformat()


class CrimeType(StrEnum):
    MURDER = "murder"
    THEFT = "theft"
    KIDNAPPING = "kidnapping"
    FRAUD = "fraud"
    CONSPIRACY = "conspiracy"
    MISSING_PERSON = "missing_person"
    ARSON = "arson"
    ACCIDENT = "accident"
    BLACKMAIL = "blackmail"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class SiteType(StrEnum):
    EMAIL = "email"
    CHAT = "chat"
    SOCIAL = "social"
    NEWS = "news"
    POLICE_DB = "police_db"
    BANK = "bank"
    MAP = "map"
    GENERIC = "generic"


class CharacterRole(StrEnum):
    VICTIM = "victim"
    SUSPECT = "suspect"
    WITNESS = "witness"
    PERPETRATOR = "perpetrator"
    BYSTANDER = "bystander"


class ClueRelationType(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    EXPLAINS = "explains"
    DEPENDS_ON = "depends_on"
    LOCATED_AT = "located_at"
    RED_HERRING_FOR = "red_herring_for"


class ClueRelation(BaseModel):
    from_clue_id: str
    to_clue_id: str
    relation_type: ClueRelationType
    rationale: str = ""


class TruthGraph(BaseModel):
    perpetrator: str
    motive: str
    method: str
    timeline_constraints: list[str] = []
    key_clue_ids: list[str] = []
    supporting_edges: list[ClueRelation] = []
    contradictions: list[str] = []


class CharacterRelationship(BaseModel):
    target_character_id: str
    relationship_type: str
    description: str
    known_to_player: bool = False


class Character(BaseModel):
    id: str = Field(default_factory=new_id)
    name: str
    age: int
    occupation: str
    role_in_case: CharacterRole
    personality: str = ""
    background: str = ""
    secrets: list[str] = []
    alibi: str | None = None
    relationships: list[CharacterRelationship] = []
    avatar_prompt: str = ""
    portrait_url: str = ""  # 生图模型绘制的人物肖像（/media/...）
    dialogue_facts: list[str] = []  # Private: facts this person may volunteer before evidence gates.
    dialogue_status: Literal['available', 'deceased', 'missing', 'unavailable'] | None = None
    dialogue_status_source: str = ""  # Author-only literal excerpt from the public briefing.


TimelineFactKind = Literal["actual", "device_display", "testimony", "hypothesis"]


class TimelineFact(BaseModel, extra="forbid"):
    """Author-only grouping for different accounts of the same occurrence."""

    occurrence: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,47}$")
    kind: TimelineFactKind


class TimelineEvent(BaseModel):
    id: str = Field(default_factory=new_id)
    timestamp: str
    description: str
    confirmed: bool = False
    source_clue_id: str | None = None
    source_excerpt: str | None = None  # Author archive only; player projection strips this field.
    fact: TimelineFact | None = None


class Clue(BaseModel):
    id: str = Field(default_factory=new_id)
    site_type: SiteType
    site_url_path: str = ""
    content_type: str = ""
    title: str
    description: str
    source_metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)  # Private source frame; body stays description.
    analysis: str = ""
    tags: list[str] = []
    connects_to_clue_ids: list[str] = []
    is_red_herring: bool = False
    difficulty_to_find: str = "medium"  # easy, medium, hard, hidden
    prerequisite_clue_ids: list[str] = []
    supports_truth: list[str] = []
    discovered: bool = False
    # 线索等级（孙美琪式联想玩法）：1=基础线索（站点中发现），2=推理线索，3=核心线索
    tier: int = 1


DeductionRelation = Literal["supports", "contradicts", "explains"]


class Deduction(BaseModel):
    """线索联想规则：集齐 requires 中的低级线索，可联想出 result 高级线索。"""
    id: str = Field(default_factory=new_id)
    requires: list[str] = []       # 2-3 条基础/低级线索 id
    result_clue_id: str = ""       # 联想产出的高等级线索 id（tier >= 2）
    insight: str = ""              # 联想引导语（未命中时的提示性描述）
    relation: DeductionRelation | None = None  # None preserves legacy combination-only rules.
    evidence_basis: EvidenceBasis | None = None  # Private author provenance, never player data.


class Questioning(BaseModel):
    """Authored testimony checked against discovered evidence; recipe stays server-side."""
    id: str = Field(default_factory=new_id)
    title: str
    speaker: str
    site_type: SiteType
    statement: str
    requires: list[str]
    result_clue_id: str
    response: str
    dialogue_trigger_terms: list[list[str]] = []  # Every group needs one matching topic term.
    evidence_basis: EvidenceBasis | None = None

    @field_validator('dialogue_trigger_terms')
    @classmethod
    def meaningful_topic_groups(cls, groups):
        if len(groups) > 6 or any(not group or len(group) > 24 or
                any(not term.strip() or len(term) > 40 for term in group) for group in groups):
            raise ValueError('Dialogue topic groups must contain bounded nonempty terms')
        return [[term.strip() for term in group] for group in groups]


class SiteContentBlock(BaseModel):
    id: str = Field(default_factory=new_id)
    block_type: str = ""
    title: str = ""
    raw_content: str = ""
    rendered_html: str = ""
    linked_clue_ids: list[str] = []
    metadata: dict = {}
    portrait_url: str = ""

    @model_validator(mode="after")
    def promote_legacy_image_url(self):
        if self.portrait_url and not self.metadata.get("image_url"):
            self.metadata["image_url"] = self.portrait_url
        return self


class SimulatedSite(BaseModel):
    id: str = Field(default_factory=new_id)
    site_type: SiteType
    name: str
    url_base: str = ""
    description: str = ""
    content_blocks: list[SiteContentBlock] = []


class VerdictClaim(BaseModel):
    id: str
    title: str
    category: Literal["identity", "opportunity", "result"]
    evidence_sets: list[list[str]] = []


class CaseSolution(BaseModel):
    perpetrator: str
    motive: str
    method: str
    key_clue_ids: list[str] = []
    full_explanation: str = ""
    truth_graph: TruthGraph | None = None
    verdict_claims: list[VerdictClaim] = []


class Case(BaseModel):
    id: str = Field(default_factory=new_id)
    title: str
    crime_type: CrimeType
    difficulty: Difficulty
    location: str = ""
    time_period: str = ""
    briefing: str = ""
    victim: str = ""
    characters: list[Character] = []
    timeline: list[TimelineEvent] = []
    clues: list[Clue] = []
    sites: list[SimulatedSite] = []
    solution: CaseSolution
    generated_at: str = Field(default_factory=now)
    status: str = "generating"  # generating, ready, archived
    is_tutorial: bool = False
    # 生图模型绘制的场景插图 [{url, caption}]
    scene_images: list[dict] = []
    # 同一案件所有图片共享的视觉约束，避免地点、色调和镜头语言漂移
    visual_bible: dict[str, str] = {}
    scene_image_prompt: str = ""  # Author-only photo brief, derived from the public scene.
    # 线索联想链：低级线索组合 → 高级推理线索（趋近真相）
    deductions: list[Deduction] = []
    questionings: list[Questioning] = []
    # 生成成本记录：{stages: [{stage, input_tokens, output_tokens, total_tokens, duration_ms}], totals: {...}}
    generation_usage: dict | None = None
    generation_review: dict | None = None  # Private structured semantic review; never player truth.
    # 图片生成任务状态：所有任务、成功数、失败数和可重试失败记录均随案件存档持久化。
    image_generation: dict = Field(default_factory=dict)


class CaseListItem(BaseModel):
    id: str
    title: str
    crime_type: CrimeType
    difficulty: Difficulty
    clue_count: int
    character_count: int
    generated_at: str
    status: str
    is_tutorial: bool = False
    generation_tokens: int = 0
    solved: bool = False
    best_score: int | None = None
