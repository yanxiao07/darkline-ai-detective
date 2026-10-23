"""Deterministic validation for generated detective cases.

LLM output is treated as untrusted input. A case must pass these rules before
it is exposed as playable content.
"""
from src.models.case import Case
from src.domain.deduction_graph import blocked_by_cycles, deduction_budget_issues
from src.domain.generated_investigation import generated_questioning_issues
from src.domain.timeline_sources import timeline_source_issues
from src.domain.character_availability import contact_unavailable_reason, character_state_issues
from src.domain.evidence_basis import evidence_basis_issues, evidence_source_issues
from src.domain.player_visibility import player_site


class CaseValidationError(ValueError):
    """Raised when a case cannot safely enter the playable case library."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("Case validation failed: " + "; ".join(issues))


def validate_case(case: Case, *, generated: bool = False) -> list[str]:
    """Validate structure; new-generation difficulty budgets are explicitly opt-in."""
    issues: list[str] = []
    character_ids = {character.id for character in case.characters}
    character_names = {character.name for character in case.characters}
    clue_ids = {clue.id for clue in case.clues}
    site_types = {site.site_type for site in case.sites}

    # 数量底线：低于目标难度的 60% 视为 LLM 输出退化（如只生成 1 条线索），
    # 这样的案件无法支撑"多线索交叉推理"的核心玩法，直接拒绝发布。
    min_clues = {"easy": 6, "medium": 10, "hard": 13}
    required = min_clues.get(case.difficulty.value, 8)
    if len(case.clues) < required:
        issues.append(
            f"difficulty {case.difficulty.value} requires at least {required} clues, got {len(case.clues)}"
        )
    sites_with_clues = {clue.site_type for clue in case.clues} & site_types
    if len(case.sites) >= 2 and len(sites_with_clues) < 2:
        issues.append("at least two sites must contain clues")

    if len(character_ids) != len(case.characters):
        issues.append("character ids must be unique")
    if len(clue_ids) != len(case.clues):
        issues.append("clue ids must be unique")
    if not case.solution.perpetrator.strip():
        issues.append("solution.perpetrator is required")
    elif case.solution.perpetrator not in character_ids | character_names:
        issues.append("solution.perpetrator must reference a character")
    if not case.solution.motive.strip():
        issues.append("solution.motive is required")
    if not case.solution.method.strip():
        issues.append("solution.method is required")

    key_ids = set(case.solution.key_clue_ids)
    if not key_ids:
        issues.append("solution.key_clue_ids must contain at least one clue")
    for clue_id in key_ids:
        if clue_id not in clue_ids:
            issues.append(f"key clue {clue_id} does not exist")
        elif next(clue for clue in case.clues if clue.id == clue_id).is_red_herring:
            issues.append(f"key clue {clue_id} cannot be a red herring")

    for clue in case.clues:
        if not clue.title.strip() or not clue.description.strip():
            issues.append(f"clue {clue.id} requires a nonempty title and description")
        if clue.site_type not in site_types:
            issues.append(f"clue {clue.id} has no matching site")
        for referenced_id in clue.connects_to_clue_ids + clue.prerequisite_clue_ids:
            if referenced_id not in clue_ids:
                issues.append(f"clue {clue.id} references missing clue {referenced_id}")

    # 线索嵌入闭环：每条线索必须被对应站点的内容块引用，否则玩家永远无法发现它
    embedded: set[str] = set()
    seen_chat_pairs: set[tuple[str, str]] = set()
    for site in case.sites:
        for block in site.content_blocks:
            embedded.update(block.linked_clue_ids)
            if site.site_type.value == "chat" and block.metadata and block.metadata.get("has_moments") != "true":
                owner = str(block.metadata.get("account_owner") or "?")
                participants = str(block.metadata.get("participants") or "?")
                pair = tuple(sorted((owner, participants)))
                if pair in seen_chat_pairs:
                    issues.append(f"duplicate chat conversation {pair[0]}x{pair[1]}")
                seen_chat_pairs.add(pair)
    # tier>=2 的推理线索由联想产生，天然不嵌入站点内容
    for clue in case.clues:
        if clue.id not in embedded and clue.tier < 2:
            issues.append(f"clue {clue.id} is not embedded in any site content block")

    if len({chain.id for chain in case.deductions}) != len(case.deductions) or any(not chain.id.strip() for chain in case.deductions):
        issues.append("deduction ids must be nonempty and unique")
    recipes = set()
    for chain in case.deductions:
        signature = (frozenset(chain.requires), chain.result_clue_id, chain.relation)
        if signature in recipes:
            issues.append(f"duplicate deduction recipe {chain.id}")
        recipes.add(signature)
    blocked = blocked_by_cycles([*case.deductions, *case.questionings])
    if blocked:
        issues.append(f"deduction dependency cycle or downstream of a cycle: {', '.join(blocked)}")
    # 联想链完整性：requires/result 引用必须存在，结果线索等级必须 >= 2
    for chain in [*case.deductions, *case.questionings]:
        if not 2 <= len(chain.requires) <= 3 or len(set(chain.requires)) != len(chain.requires):
            issues.append(f"deduction {chain.id} requires 2-3 distinct clues")
        for required_id in chain.requires:
            if required_id not in clue_ids:
                issues.append(f"deduction {chain.id} references missing clue {required_id}")
        if chain.result_clue_id not in clue_ids:
            issues.append(f"deduction {chain.id} references missing result clue")
        else:
            result_clue = next(c for c in case.clues if c.id == chain.result_clue_id)
            if result_clue.tier < 2:
                issues.append(f"deduction {chain.id} result clue must have tier >= 2")

    if len({q.id for q in case.questionings}) != len(case.questionings):
        issues.append("questioning ids must be unique")
    for question in case.questionings:
        speaker = next((p for p in case.characters if p.name == question.speaker), None)
        if generated and speaker and contact_unavailable_reason(case, speaker):
            issues.append(f"questioning {question.id} speaker is unavailable for live testimony")
        if question.speaker not in character_names or question.site_type not in site_types:
            issues.append(f"questioning {question.id} must reference a character and site")
        if not all(text.strip() for text in [question.title, question.statement, question.response]):
            issues.append(f"questioning {question.id} requires a statement and response")

    inferred_ids = {clue.id for clue in case.clues if clue.tier >= 2}
    if inferred_ids & embedded:
        issues.append("deduction results must not be embedded in site content")
    reachable = clue_ids - inferred_ids
    while True:
        unlocked = {chain.result_clue_id for chain in [*case.deductions, *case.questionings]
                    if set(chain.requires) <= reachable}
        updated = reachable | unlocked
        if updated == reachable:
            break
        reachable = updated
    for clue_id in inferred_ids - reachable:
        issues.append(f"deduction result {clue_id} is unreachable from base clues")

    claims = case.solution.verdict_claims
    if claims:
        matches = [person for person in case.characters
                   if case.solution.perpetrator in {person.id, person.name}]
        if len(matches) != 1:
            issues.append("local verdict perpetrator must reference a unique character")
        if len({claim.id for claim in claims}) != len(claims) or any(not claim.id.strip() for claim in claims):
            issues.append("verdict claim ids must be nonempty and unique")
        if {claim.category for claim in claims} != {"identity", "opportunity", "result"}:
            issues.append("verdict categories must cover identity, opportunity and result")
        for claim in claims:
            if not claim.title.strip():
                issues.append(f"verdict claim {claim.id} requires a title")
            if not claim.evidence_sets:
                issues.append(f"verdict claim {claim.id} requires nonempty evidence sets")
            for evidence in claim.evidence_sets:
                if not 1 <= len(evidence) <= 3:
                    issues.append(f"verdict claim {claim.id} evidence set requires 1-3 clues")
                if len(set(evidence)) != len(evidence):
                    issues.append(f"verdict claim {claim.id} requires distinct clues")
                for clue_id in evidence:
                    if clue_id not in clue_ids:
                        issues.append(f"verdict claim {claim.id} references missing clue {clue_id}")
                    elif clue_id not in reachable:
                        issues.append(f"verdict claim {claim.id} references unreachable clue {clue_id}")
                    elif next(clue for clue in case.clues if clue.id == clue_id).is_red_herring:
                        issues.append(f"verdict claim {claim.id} cannot use a red herring")

    for relation in (case.solution.truth_graph.supporting_edges
                     if case.solution.truth_graph else []):
        if relation.from_clue_id not in clue_ids or relation.to_clue_id not in clue_ids:
            issues.append("truth graph contains a missing clue reference")

    for site in case.sites:
        for block in site.content_blocks:
            for clue_id in block.linked_clue_ids:
                if clue_id not in clue_ids:
                    issues.append(f"site block {block.id} references missing clue {clue_id}")

    issues.extend(evidence_basis_issues(case.clues, [*case.deductions, *case.questionings], required=generated))
    if generated:
        readable_sources: dict[tuple, list[str]] = {}
        for site in case.sites:
            for block in player_site(case, site).content_blocks:
                if block.raw_content.strip():
                    for clue_id in block.linked_clue_ids:
                        readable_sources.setdefault((site.site_type, clue_id), []).append(block.raw_content)
        for clue in case.clues:
            if clue.tier < 2 and not any(clue.description.strip() in text
                    for text in readable_sources.get((clue.site_type, clue.id), [])):
                issues.append(f'clue {clue.id} requires a readable source in matching site')
        issues.extend(evidence_source_issues(case))
        issues.extend(character_state_issues(case.briefing, case.characters))
        issues.extend(deduction_budget_issues(case.clues, case.deductions, case.difficulty, questionings=case.questionings))
        issues.extend(generated_questioning_issues(case))
        issues.extend(timeline_source_issues(case.timeline, case.clues))
    if issues:
        raise CaseValidationError(issues)
    return []
