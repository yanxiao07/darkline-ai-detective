from copy import deepcopy

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import CaseValidationError
from src.models.case import Clue, SiteType


def base_clues():
    return [Clue(id=f'base-{i}', title=title, description=title, site_type=SiteType.EMAIL)
            for i, title in enumerate(['在场记录', '现场痕迹', '事后收款'])]


def recipe(title, requires, tier=2):
    return {'requires': requires, 'result': {'title': title, 'description': f'{title}的依据',
            'site_type': 'email', 'tier': tier, 'supports_truth': ['perpetrator']}}


def semantic_graph(clues, chains):
    names = {clue.id: clue.title for clue in clues}
    return {names[chain.result_clue_id]: frozenset(names[id] for id in chain.requires) for chain in chains}


def test_forward_and_reverse_recipes_compile_to_equivalent_playable_graphs():
    raw = [recipe('机会判断', ['在场记录', '现场痕迹']), recipe('收款闭环', ['机会判断', '事后收款'], 3)]
    forward, backward = base_clues(), base_clues()
    first = CaseGenerator._build_deductions(raw, forward)
    second = CaseGenerator._build_deductions(list(reversed(raw)), backward)
    assert semantic_graph(forward, first) == semantic_graph(backward, second) == {
        '机会判断': frozenset(['在场记录', '现场痕迹']), '收款闭环': frozenset(['机会判断', '事后收款'])}
    assert len(backward) == 5
    assert [clue.tier for clue in backward if clue.title == '收款闭环'] == [3]


@pytest.mark.parametrize(('raw', 'message'), [
    ([recipe('判断', ['在场记录', '不存在'])], 'unknown title.*不存在'),
    ([recipe('在场记录', ['在场记录', '现场痕迹'])], 'duplicate title.*在场记录'),
    ([recipe('同名', ['在场记录', '现场痕迹']), recipe(' 同名 ', ['在场记录', '事后收款'])], 'duplicate title.*同名'),
    ([recipe('判断', ['在场记录', '在场记录'])], 'distinct'),
    ([recipe('判断', ['在场记录'])], '2-3'),
    ([recipe('判断', '在场记录')], 'requires.*list'),
    ([recipe('判断', ['在场记录', 123])], 'reference.*string'),
    ([recipe('判断', ['在场记录', '现场痕迹'], 1)], 'tier'),
    ([recipe('判断', ['在场记录', '现场痕迹'], 'invalid')], 'tier'),
    ([{'requires': ['在场记录', '现场痕迹']}], 'result'),
    ([recipe('   ', ['在场记录', '现场痕迹'])], 'title'),
    (['not an object'], 'deductions\\[0\\]'),
    ({'not': 'a list'}, 'deductions.*list'),
    ([recipe('重复', ['在场记录', '现场痕迹']), recipe('重复', ['现场痕迹', '在场记录'])], 'duplicate recipe'),
    ([recipe('自己', ['自己', '在场记录'])], 'cycle'),
    ([recipe('甲', ['乙', '在场记录']), recipe('乙', ['甲', '现场痕迹'])], 'cycle'),
])
def test_invalid_recipes_are_diagnosed_without_mutating_the_base_clues(raw, message):
    clues = base_clues()
    before = [clue.model_dump() for clue in clues]
    with pytest.raises(CaseValidationError, match=message):
        CaseGenerator._build_deductions(raw, clues)
    assert [clue.model_dump() for clue in clues] == before


def test_a_late_invalid_recipe_cannot_leave_an_earlier_result_in_the_callers_list():
    clues = base_clues()
    before = deepcopy(clues)
    with pytest.raises(CaseValidationError, match='unknown title'):
        CaseGenerator._build_deductions([
            recipe('有效判断', ['在场记录', '现场痕迹']), recipe('坏判断', ['有效判断', '错别字'])], clues)
    assert clues == before


def test_ambiguous_basic_titles_are_rejected_instead_of_overwriting_the_symbol_table():
    clues = base_clues()
    clues[1].title = ' 在场记录 '
    with pytest.raises(CaseValidationError, match='duplicate title.*在场记录'):
        CaseGenerator._build_deductions([recipe('判断', ['在场记录', '事后收款'])], clues)


def test_distinct_results_can_share_an_input_combination():
    clues = base_clues()
    chains = CaseGenerator._build_deductions([
        recipe('位置判断', ['在场记录', '现场痕迹']), recipe('说法矛盾', ['现场痕迹', '在场记录'])], clues)
    assert len(chains) == 2
    assert len({chain.result_clue_id for chain in chains}) == 2


@pytest.mark.parametrize('relation', ['supports', 'contradicts', 'explains'])
def test_authored_relation_survives_compilation(relation):
    clues = base_clues()
    raw = recipe('关系判断', ['在场记录', '现场痕迹'])
    raw['relation'] = relation
    assert CaseGenerator._build_deductions([raw], clues)[0].relation == relation


@pytest.mark.parametrize('relation', ['invented', {}, False])
def test_invalid_authored_relation_fails_atomically(relation):
    clues = base_clues()
    before = deepcopy(clues)
    raw = recipe('关系判断', ['在场记录', '现场痕迹'])
    raw['relation'] = relation
    with pytest.raises(CaseValidationError, match='relation'):
        CaseGenerator._build_deductions([raw], clues)
    assert clues == before
