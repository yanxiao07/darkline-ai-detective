from copy import deepcopy

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import CaseValidationError
from src.models.case import Character, CharacterRole, Clue, SiteType
from tests.test_deduction_compilation import recipe, semantic_graph


def inputs():
    return [Clue(id=f'base-{i}', title=name, description=name, site_type=SiteType.EMAIL)
            for i, name in enumerate(['在场记录', '现场痕迹', '收款回单'])]


def people():
    return [Character(id='person', name='林岚', age=30, occupation='管理员', role_in_case=CharacterRole.SUSPECT)]


def question():
    return {'title': '核对收款说法', 'speaker': '林岚', 'site_type': 'email', 'statement': '那笔款是材料报销，与现场交接无关。',
            'requires': ['机会判断', '收款回单'], 'response': '我承认款项来自私下转交设备，之前说成材料报销是为了隐瞒这次交易。',
            'result': {'title': '修正的收款说法', 'description': '补充说法与回单可以相互核对。', 'site_type': 'email',
                       'tier': 2, 'supports_truth': ['method']}}


def compile_rules(deductions, questions, clues):
    generator = CaseGenerator.__new__(CaseGenerator)
    return generator._build_investigation_rules(deductions, questions, clues, people(), ['email'])


def test_rules_share_one_symbol_table_and_support_cross_type_forward_references():
    clues = inputs()
    raw = [recipe('最终判断', ['修正的收款说法', '现场痕迹'], 3), recipe('机会判断', ['在场记录', '现场痕迹'])]
    deductions, questions = compile_rules(raw, [question()], clues)
    names = {clue.id: clue.title for clue in clues}
    assert semantic_graph(clues, deductions)['最终判断'] == frozenset(['修正的收款说法', '现场痕迹'])
    assert {names[id] for id in questions[0].requires} == {'机会判断', '收款回单'}
    assert questions[0].response == question()['response']
    assert names[questions[0].result_clue_id] == '修正的收款说法'


def test_private_dialogue_metadata_survives_compilation():
    raw = question()
    raw['dialogue_trigger_terms'] = [['款项', '报销'], ['来源', '解释']]
    _, questions = compile_rules([recipe('机会判断', ['在场记录', '现场痕迹'])], [raw], inputs())
    assert questions[0].dialogue_trigger_terms == raw['dialogue_trigger_terms']
    generator = CaseGenerator.__new__(CaseGenerator)
    characters = generator._build_characters([{'name': '林岚', 'age': 30, 'occupation': '管理员',
        'role_in_case': 'suspect', 'dialogue_facts': ['我负责登记来往设备。'],
        'avatar_prompt': '日常自然窗光，灰色针织衫半身肖像。'}])
    assert characters[0].dialogue_facts == ['我负责登记来往设备。']
    assert characters[0].avatar_prompt == '日常自然窗光，灰色针织衫半身肖像。'


@pytest.mark.parametrize(('field', 'value', 'message'), [
    ('statement', '', 'statement'), ('response', '', 'response'), ('title', None, 'title'),
    ('speaker', '不存在的人', 'speaker'), ('site_type', 'bank', 'site_type'),
    ('requires', ['机会判断', '未知回单'], 'questionings\\[0\\].*unknown title'),
    ('result', None, 'questionings\\[0\\].*result'),
])
def test_invalid_questioning_is_diagnosed_without_appending_any_result(field, value, message):
    clues = inputs()
    before = deepcopy(clues)
    raw = question()
    raw[field] = value
    with pytest.raises(CaseValidationError, match=message):
        compile_rules([recipe('机会判断', ['在场记录', '现场痕迹'])], [raw], clues)
    assert clues == before


def test_cross_type_cycle_is_rejected_and_leaves_sources_untouched():
    clues = inputs()
    before = deepcopy(clues)
    with pytest.raises(CaseValidationError, match='cycle'):
        compile_rules([recipe('机会判断', ['修正的收款说法', '现场痕迹'])], [question()], clues)
    assert clues == before


def test_missing_questioning_array_is_not_silently_coerced_into_an_empty_array():
    with pytest.raises(CaseValidationError, match='questionings.*list'):
        compile_rules([], None, inputs())


def test_unavailable_speaker_is_rejected_during_local_clue_compilation():
    characters = people()
    characters[0].dialogue_status = 'deceased'
    clues = inputs()
    before = deepcopy(clues)
    with pytest.raises(CaseValidationError, match='speaker.*unavailable'):
        CaseGenerator.__new__(CaseGenerator)._build_investigation_rules(
            [recipe('机会判断', ['在场记录', '现场痕迹'])], [question()], clues, characters, ['email'])
    assert clues == before
