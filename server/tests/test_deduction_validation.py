import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Clue, Deduction, Difficulty, Questioning, SiteType, TimelineEvent, VerdictClaim
from src.services.case_service import CaseService
from src.models.evidence import EvidenceBasis
from tests.test_case_validator import make_case


def make_generated_case(difficulty=Difficulty.EASY, *, with_investigation_content=True, **solution_overrides):
    case = make_case(**solution_overrides)
    if 'verdict_claims' not in solution_overrides:
        # Structural fixture only: explicit declarations, not semantic approval.
        case.solution.verdict_claims = [VerdictClaim(id=category, category=category,
            title=title, evidence_sets=[[clue_id]]) for category, title, clue_id in [
                ('identity', '人物依据', 'clue-1'), ('opportunity', '行为依据', 'clue-2'), ('result', '结果依据', 'clue-3')]]
    case.difficulty = difficulty
    minimum = {Difficulty.EASY: 6, Difficulty.MEDIUM: 10, Difficulty.HARD: 13}[difficulty]
    case.clues.extend(Clue(id=f'clue-{index}', site_type=SiteType.EMAIL, title=f'记录 {index}', description='原始记录')
                      for index in range(7, minimum + 1))
    case.sites[0].content_blocks[0].linked_clue_ids = [clue.id for clue in case.clues]
    case.clues.append(Clue(id='judgment', title='机会判断', description='两条记录支持机会', site_type=SiteType.EMAIL, tier=2, supports_truth=['timeline']))
    case.deductions = [Deduction(id='first', requires=['clue-1', 'clue-2'], result_clue_id='judgment')]
    if difficulty != Difficulty.EASY:
        case.clues.append(Clue(id='core', title='结果闭环', description='机会判断与资金记录一致', site_type=SiteType.EMAIL, tier=3))
        case.deductions.append(Deduction(id='second', requires=['judgment', 'clue-3'], result_clue_id='core'))
    if difficulty == Difficulty.HARD:
        case.clues.append(Clue(id='other', title='另一项判断', description='另一组独立记录', site_type=SiteType.EMAIL, tier=2))
        case.deductions.append(Deduction(id='third', requires=['clue-4', 'clue-5'], result_clue_id='other'))
    if with_investigation_content:
        quote = '2026-10-19 18:20，扫描器记录了一次寄件。'
        response = '我承认款项来自私下交接设备，之前说成材料报销是为了隐瞒这次交易。'
        case.clues[0].description += quote
        case.timeline = [TimelineEvent(timestamp='2026-10-19 18:20', description='扫描器记录了一次寄件',
            confirmed=True, source_clue_id='clue-1', source_excerpt=quote,
            fact={'occurrence': 'parcel-handoff', 'kind': 'actual'})]
        case.clues.append(Clue(id='testimony', title='补充的收款记录', description=response, site_type=SiteType.EMAIL,
            tier=2, supports_truth=['method']))
        case.questionings = [Questioning(id='question', title='核对收款', speaker='Lin Mei', site_type=SiteType.EMAIL,
            statement='款项来自材料报销，与交接无关。', requires=['judgment', 'clue-3'], result_clue_id='testimony', response=response)]
    return with_fixture_bases(case)


def with_fixture_bases(case):
    """Keep explicitly changed positive fixtures consistent with their own inputs."""
    by_id = {clue.id: clue for clue in case.clues}
    for site in case.sites:
        for block in site.content_blocks:
            block.raw_content = '\n'.join(by_id[key].description for key in block.linked_clue_ids
                                           if key in by_id and by_id[key].tier < 2)
    for chain in [*case.deductions, *case.questionings]:
        chain.evidence_basis = EvidenceBasis(
            facts=[{'clue_id': key, 'excerpt': by_id[key].description} for key in chain.requires],
            reasoning='离线夹具声明当前输入的对应关系，只验证规则边界而不认证剧情充分性。',
            limitations='模型与人工仍需独立核验结果没有超出这些记录能证明的范围。')
    return case


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_new_generated_cases_meet_their_difficulty_budget(difficulty):
    assert validate_case(make_generated_case(difficulty), generated=True) == []


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_generation_rejects_a_case_with_no_deduction_budget(difficulty):
    case = make_generated_case(difficulty)
    case.clues = [clue for clue in case.clues if clue.tier == 1]
    case.deductions = []
    case.questionings = []
    assert validate_case(case) == []  # Legacy/read compatibility does not use the generation gate.
    with pytest.raises(CaseValidationError, match=f'{difficulty.value}.*at least.*deduction'):
        validate_case(case, generated=True)


@pytest.mark.parametrize('difficulty', [Difficulty.MEDIUM, Difficulty.HARD])
@pytest.mark.parametrize('shortcut', [False, True])
def test_parallel_or_shortcut_recipes_cannot_masquerade_as_two_round_inference(difficulty, shortcut):
    case = make_generated_case(difficulty)
    if shortcut:
        case.deductions.append(Deduction(id='shortcut', requires=['clue-1', 'clue-3'], result_clue_id='core'))
    else:
        case.deductions[1].requires = ['clue-1', 'clue-3']
    with pytest.raises(CaseValidationError, match='two-round.*core'):
        validate_case(case, generated=True)


def test_two_round_core_requires_a_judgment_ancestor_not_just_tier_labels():
    case = make_generated_case(Difficulty.MEDIUM)
    next(clue for clue in case.clues if clue.id == 'judgment').tier = 3
    with pytest.raises(CaseValidationError, match='two-round.*core'):
        validate_case(case, generated=True)


def test_hard_case_cannot_meet_its_budget_with_only_two_recipes():
    case = make_generated_case(Difficulty.HARD)
    case.deductions.pop()
    case.clues = [clue for clue in case.clues if clue.id != 'other']
    with pytest.raises(CaseValidationError, match='hard.*at least 3 deduction'):
        validate_case(case, generated=True)


def test_duplicate_recipe_ids_and_duplicate_rules_are_rejected():
    case = make_generated_case(Difficulty.MEDIUM)
    case.deductions[1].id = 'first'
    with pytest.raises(CaseValidationError, match='deduction ids must be.*unique'):
        validate_case(case)
    case = make_generated_case()
    case.deductions.append(Deduction(id='duplicate', requires=['clue-2', 'clue-1'], result_clue_id='judgment'))
    with pytest.raises(CaseValidationError, match='duplicate deduction recipe.*duplicate'):
        validate_case(case)


def test_cycle_is_rejected_even_when_an_alternative_recipe_makes_every_result_reachable():
    case = make_generated_case(Difficulty.MEDIUM)
    case.deductions.append(Deduction(id='back-edge', requires=['core', 'clue-1'], result_clue_id='judgment'))
    with pytest.raises(CaseValidationError, match='cycle.*core.*judgment'):
        validate_case(case)


def test_same_inputs_for_different_results_and_distinct_relationship_rules_remain_valid():
    case = make_generated_case(Difficulty.MEDIUM)
    case.deductions[1].requires = ['clue-1', 'clue-2']
    assert validate_case(with_fixture_bases(case)) == []
    case = make_generated_case()
    case.deductions[0].relation = 'supports'
    case.deductions.append(Deduction(id='other-relation', requires=['clue-2', 'clue-1'], result_clue_id='judgment', relation='explains'))
    assert validate_case(case) == []


def test_old_case_without_recipes_is_read_without_migration_or_rewrite(tmp_path):
    case = make_case()
    case.difficulty = Difficulty.HARD
    path = tmp_path / f'{case.id}.json'
    path.write_text(json.dumps(case.model_dump(), ensure_ascii=False), encoding='utf-8')
    before = path.read_bytes()
    service = CaseService()
    service.cases_dir = tmp_path
    restored = asyncio.run(service.get_case(case.id))
    assert restored.deductions == []
    assert restored.difficulty == Difficulty.HARD
    assert path.read_bytes() == before


@pytest.mark.parametrize('difficulty', [Difficulty.MEDIUM, Difficulty.HARD])
def test_questioning_shortcut_cannot_bypass_the_earliest_core_round(difficulty):
    case = make_generated_case(difficulty)
    case.questionings.append(Questioning(id='shortcut', title='核对记录', speaker='Lin Mei', site_type=SiteType.EMAIL,
        statement='请核对记录', requires=['clue-1', 'clue-3'], result_clue_id='core', response='补充记录'))
    with pytest.raises(CaseValidationError, match='two-round.*core'):
        validate_case(case, generated=True)


def test_questioning_can_supply_a_judgment_without_breaking_a_true_two_round_path():
    case = make_generated_case(Difficulty.MEDIUM)
    case.clues.append(Clue(id='independent', title='独立记录判断', description='另一组资料的判断',
                          site_type=SiteType.EMAIL, tier=2))
    case.deductions[0].result_clue_id = 'independent'
    case.questionings[0].requires = ['core', 'clue-3']
    case.questionings.append(Questioning(id='alternative', title='核对记录', speaker='Lin Mei', site_type=SiteType.EMAIL,
        statement='请核对记录', requires=['clue-1', 'clue-3'], result_clue_id='judgment', response='这段补充记录仅在核对资料之后出现，不含其他追问的回应。'))
    assert validate_case(with_fixture_bases(case), generated=True) == []
