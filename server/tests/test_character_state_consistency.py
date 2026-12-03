"""Story facts, case classification and live-contact capability are independent."""
import pytest

from src.domain.character_availability import contact_status
from src.domain.player_visibility import player_case
from src.models.case import CrimeType
from tests.test_character_dialogue import tutorial


@pytest.mark.parametrize('crime', list(CrimeType))
def test_explicit_public_death_disables_contact_for_every_crime_type(crime):
    case = tutorial()
    person = case.characters[0]
    case.crime_type = crime
    case.briefing = f'{person.name}在个人回顾展开幕前夜突发心梗离世，其家属随后报警。'
    person.dialogue_status = 'available'  # A contradictory model flag must not revive someone.
    assert contact_status(case, person) == 'deceased'
    public = player_case(case)
    assert len(public['characters']) == len(case.characters)
    assert public['characters'][0]['can_chat'] is False


@pytest.mark.parametrize('briefing', [
    '王建国的父亲已经去世，王建国今天正在店里核对账目。',
    '王建国发现另一名顾客死亡后报了警。',
    '警方怀疑王建国可能已经死亡，但尚未证实。',
    '王建国并未死亡，目前正在店里配合调查。',
    '如果王建国死亡，保险公司将启动理赔。',
    '王建国发现另一名顾客坠楼，送医后不治。',
    '王建国坠落受伤，另一名工人送医后不治。',
    '王建国可能坠楼，送医后不治。',
    '王建国坠落受伤。送医后不治。',
    '王建国与李女士同时坠落，送医后不治。',
])
def test_death_of_another_person_rumour_negation_and_condition_do_not_kill_contact(briefing):
    case = tutorial()
    case.briefing = briefing
    assert contact_status(case, case.characters[0]) == 'available'


def test_living_victim_is_not_killed_by_murder_classification_alone():
    case = tutorial()
    case.crime_type = CrimeType.MURDER
    assert contact_status(case, case.characters[0]) == 'available'


def test_cross_case_identity_is_preserved_in_both_projections():
    first = tutorial()
    second = tutorial()
    first.characters[0].name = '陆文远'
    first.victim = '陆文远'
    first.briefing = '陆文远在展览开幕前夜离世。'
    first.crime_type = CrimeType.CONSPIRACY
    second.characters[0].name = '苏婉清'
    second.victim = '苏婉清'
    second.briefing = '苏婉清在台风过境后的清晨失踪，至今下落不明。'
    second.crime_type = CrimeType.MISSING_PERSON
    assert player_case(first)['characters'][0]['name'] == '陆文远'
    assert player_case(second)['characters'][0]['name'] == '苏婉清'
    assert contact_status(first, first.characters[0]) == 'deceased'
    assert contact_status(second, second.characters[0]) == 'missing'


@pytest.mark.parametrize('declared,source,error', [
    ('available', '', 'contradicts'),
    ('deceased', '', 'literal'),
    ('deceased', '并不存在的死亡记录', 'literal'),
    ('missing', '王建国在展览开幕前夜离世', 'contradicts'),
])
def test_authored_contact_state_must_agree_with_its_public_source(declared, source, error):
    from src.domain.character_availability import character_state_issues
    case = tutorial()
    case.briefing = '王建国在展览开幕前夜离世。'
    person = case.characters[0]
    person.dialogue_status = declared
    person.dialogue_status_source = source
    assert any(error in issue for issue in character_state_issues(case.briefing, case.characters))


def test_authored_death_source_is_private_and_grounded():
    from src.domain.character_availability import character_state_issues
    case = tutorial()
    case.briefing = '王建国在展览开幕前夜离世。'
    person = case.characters[0]
    person.dialogue_status = 'deceased'
    person.dialogue_status_source = '王建国在展览开幕前夜离世'
    assert character_state_issues(case.briefing, case.characters) == []
    assert 'dialogue_status_source' not in str(player_case(case))
