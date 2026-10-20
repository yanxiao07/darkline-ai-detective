import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Clue, Deduction, Difficulty, Questioning, SiteType
from src.services.case_service import CaseService
from tests.test_case_validator import make_case


def make_generated_case(difficulty=Difficulty.EASY, **solution_overrides):
    case = make_case(**solution_overrides)
    case.difficulty = difficulty
    minimum = {Difficulty.EASY: 6, Difficulty.MEDIUM: 10, Difficulty.HARD: 13}[difficulty]
    case.clues.extend(Clue(id=f'clue-{index}', site_type=SiteType.EMAIL, title=f'记录 {index}', description='原始记录')
                      for index in range(7, minimum + 1))
    case.sites[0].content_blocks[0].linked_clue_ids = [clue.id for clue in case.clues]
    case.clues.append(Clue(id='judgment', title='机会判断', description='两条记录支持机会', site_type=SiteType.EMAIL, tier=2))
    case.deductions = [Deduction(id='first', requires=['clue-1', 'clue-2'], result_clue_id='judgment')]
    if difficulty != Difficulty.EASY:
        case.clues.append(Clue(id='core', title='结果闭环', description='机会判断与资金记录一致', site_type=SiteType.EMAIL, tier=3))
        case.deductions.append(Deduction(id='second', requires=['judgment', 'clue-3'], result_clue_id='core'))
    if difficulty == Difficulty.HARD:
        case.clues.append(Clue(id='other', title='另一项判断', description='另一组独立记录', site_type=SiteType.EMAIL, tier=2))
        case.deductions.append(Deduction(id='third', requires=['clue-4', 'clue-5'], result_clue_id='other'))
    return case


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_new_generated_cases_meet_their_difficulty_budget(difficulty):
    assert validate_case(make_generated_case(difficulty), generated=True) == []


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_generation_rejects_a_case_with_no_deduction_budget(difficulty):
    case = make_generated_case(difficulty)
    case.clues = [clue for clue in case.clues if clue.tier == 1]
    case.deductions = []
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
    case.clues[-2].tier = 3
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
    assert validate_case(case) == []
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
    case.questionings.append(Questioning(id='alternative', title='核对记录', speaker='Lin Mei', site_type=SiteType.EMAIL,
        statement='请核对记录', requires=['clue-1', 'clue-3'], result_clue_id='judgment', response='补充记录'))
    assert validate_case(case, generated=True) == []
