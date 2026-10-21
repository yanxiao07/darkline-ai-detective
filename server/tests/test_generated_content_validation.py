import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Clue, Questioning, SiteType, TimelineEvent
from tests.test_deduction_validation import make_generated_case, with_fixture_bases

RESPONSE = '我承认这笔转账来自私下交接设备，原先说成材料报销是为了掩盖未经许可的交易。'
QUOTE = '2026-10-19 18:20，门口扫描器记录了一次寄件。'


def authored_content():
    case = make_generated_case(with_investigation_content=False)
    case.clues[0].description += QUOTE
    case.clues.append(Clue(id='testimony', title='补充的收款说法', description=RESPONSE, site_type=SiteType.EMAIL,
                          tier=2, supports_truth=['method']))
    case.questionings = [Questioning(id='question', title='核对收款', speaker='Lin Mei', site_type=SiteType.EMAIL,
        statement='这笔款是材料报销。', requires=['judgment', 'clue-3'], result_clue_id='testimony', response=RESPONSE)]
    case.timeline = [TimelineEvent(timestamp='2026-10-19 18:20', description='AUTHOR_ONLY_TRUTH', confirmed=True,
                                  source_clue_id='clue-1', source_excerpt=QUOTE)]
    return with_fixture_bases(case)


def test_valid_generated_questioning_is_reachable_and_its_own_result_can_contain_the_response():
    assert validate_case(authored_content(), generated=True) == []


@pytest.mark.parametrize(('kind', 'message'), [
    ('missing_question', 'at least one.*questioning'), ('only_base_inputs', 'deduction result'),
    ('no_truth', 'supports_truth'), ('red_herring', 'red herring'),
    ('no_mapping', 'at least one.*source'), ('unknown_source', 'source clue'), ('no_excerpt', 'excerpt'),
    ('wrong_time', 'timestamp'), ('early_base', 'leaks before questioning'),
    ('early_judgment', 'leaks before questioning'), ('early_analysis', 'leaks before questioning'),
    ('early_site', 'leaks before questioning'), ('early_statement', 'leaks before questioning'),
    ('early_title', 'leaks before questioning'), ('early_tag', 'leaks before questioning'),
    ('early_insight', 'leaks before questioning'),
    ('early_time_period', 'leaks before questioning'),
])
def test_generated_content_contract_rejects_missing_provenance_or_early_testimony(kind, message):
    case = authored_content()
    if kind == 'missing_question':
        case.questionings = []
        case.clues = [clue for clue in case.clues if clue.id != 'testimony']
    elif kind == 'only_base_inputs': case.questionings[0].requires = ['clue-1', 'clue-3']
    elif kind == 'no_truth': case.clues[-1].supports_truth = []
    elif kind == 'red_herring': case.clues[-1].is_red_herring = True
    elif kind == 'no_mapping': case.timeline = []
    elif kind == 'unknown_source': case.timeline[0].source_clue_id = 'unknown'
    elif kind == 'no_excerpt': case.timeline[0].source_excerpt = None
    elif kind == 'wrong_time': case.timeline[0].timestamp = '2026-10-19 19:20'
    elif kind == 'early_base': case.clues[1].description = RESPONSE
    elif kind == 'early_judgment': next(clue for clue in case.clues if clue.id == 'judgment').description = RESPONSE
    elif kind == 'early_analysis': next(clue for clue in case.clues if clue.id == 'judgment').analysis = RESPONSE
    elif kind == 'early_site': case.sites[0].content_blocks[0].raw_content = RESPONSE
    elif kind == 'early_statement': case.questionings[0].statement = RESPONSE
    elif kind == 'early_title': case.clues[1].title = RESPONSE
    elif kind == 'early_tag': case.clues[1].tags = [RESPONSE]
    elif kind == 'early_insight': case.deductions[0].insight = RESPONSE
    elif kind == 'early_time_period': case.time_period = RESPONSE
    with pytest.raises(CaseValidationError, match=message):
        validate_case(case, generated=True)


def test_legacy_content_does_not_acquire_new_generated_requirements():
    assert validate_case(make_generated_case(with_investigation_content=False)) == []


def test_testimony_in_a_result_downstream_of_the_question_is_not_a_premature_leak():
    from src.models.case import Deduction
    case = authored_content()
    case.clues.append(Clue(id='later', title='后续判断', description=RESPONSE, site_type=SiteType.EMAIL, tier=3))
    case.deductions.append(Deduction(id='later-rule', requires=['testimony', 'clue-4'], result_clue_id='later'))
    assert validate_case(with_fixture_bases(case), generated=True) == []


def test_an_alternate_unlock_of_the_question_result_cannot_reveal_its_response():
    from src.models.case import Deduction
    case = authored_content()
    case.clues[-1].description = '普通的收款总结，没有包含补充回应。'
    case.deductions.append(Deduction(id='shortcut', requires=['clue-1', 'clue-3'], result_clue_id='testimony'))
    with pytest.raises(CaseValidationError, match='leaks before questioning'):
        validate_case(case, generated=True)
