import json
import pytest
from pathlib import Path

from src.models.case import Case, CrimeType
from src.domain.player_visibility import player_case
from src.domain.character_dialogue import dialogue_context, triggered_testimony
from src.domain.character_availability import contact_status


def tutorial():
    return Case.model_validate_json((Path(__file__).parents[1] / 'data/cases/tutorial_001.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('crime,declared,expected', [
    ('theft', None, 'available'), ('murder', 'available', 'available'),
    ('missing_person', None, 'available'), ('kidnapping', None, 'available'),
    ('missing_person', 'available', 'available'), ('theft', 'deceased', 'deceased'),
    ('theft', 'unavailable', 'unavailable'),
])
def test_public_contact_status_respects_case_and_explicit_availability(crime, declared, expected):
    case = tutorial()
    case.crime_type = CrimeType(crime)
    person = next(p for p in case.characters if p.role_in_case == 'victim')
    person.dialogue_status = declared
    assert contact_status(case, person) == expected
    public = next(p for p in player_case(case)['characters'] if p['id'] == person.id)
    assert public['can_chat'] == (expected == 'available')
    assert bool(public['chat_unavailable_reason']) == (expected != 'available')


def test_all_contacts_are_public_but_pending_chat_targets_are_not():
    case = tutorial()
    public = player_case(case)
    assert len(public['characters']) == 3
    assert public['has_character_dialogue']
    assert public['questionings'] == []
    for private in ['dialogue_facts', 'dialogue_trigger_terms', 'tut_question_01', '电脑包与现场记录']:
        assert private not in json.dumps(public, ensure_ascii=False)


def test_evidence_and_relevant_question_are_both_required():
    case = tutorial()
    person = next(c for c in case.characters if c.name == '张伟')
    evidence = ['tut_clue_04', 'tut_clue_05']
    assert triggered_testimony(case, person, '你好', evidence, set(evidence)) is None
    assert triggered_testimony(case, person, '你的包真好看', evidence, set(evidence)) is None
    assert triggered_testimony(case, person, '你的包是在哪里买的？', evidence, set(evidence)) is None
    assert triggered_testimony(case, person, '电脑包是你的？你去过收银台吗？', [], set(evidence)) is None
    assert triggered_testimony(case, person, '电脑包是你的？你去过收银台吗？', evidence, set()) is None
    rule = triggered_testimony(case, person, '电脑包是你的？你去过收银台吗？', evidence, set(evidence))
    assert rule and rule.result_clue_id == 'tut_clue_11'
    other = next(c for c in case.characters if c.name == '小李')
    assert triggered_testimony(case, other, '电脑包是你的？你去过收银台吗？', evidence, set(evidence)) is None


def test_context_is_scoped_to_person_and_unlocked_facts():
    case = tutorial()
    person = next(c for c in case.characters if c.name == '张伟')
    context = dialogue_context(case, person, [], [], [])
    text = json.dumps(context, ensure_ascii=False)
    assert person.name in text
    for forbidden in [case.solution.full_explanation, case.questionings[1].response,
                      'SG14-2023-0816', 'RC2403121720', 'requires', 'perpetrator']:
        assert forbidden not in text
    opened = dialogue_context(case, person, ['tut_clue_12'], [], [])
    assert case.questionings[1].response in json.dumps(opened, ensure_ascii=False)
    assert '背景' not in context


def test_preserved_legacy_claims_can_be_challenged_without_rewriting_case():
    case = tutorial()
    person = next(c for c in case.characters if c.name == '张伟')
    person.dialogue_facts = []
    case.questionings[0].dialogue_trigger_terms = []
    evidence = ['tut_clue_04', 'tut_clue_05']
    assert triggered_testimony(case, person, '你好', evidence, set(evidence)) is None
    assert triggered_testimony(case, person, '电脑包真好看', evidence, set(evidence)) is None
    assert triggered_testimony(case, person, '请解释这个电脑包与你的现场说法。', evidence, set(evidence))
    assert case.questionings[0].statement in dialogue_context(case, person, [], [], [])['person']['allowed_facts']


@pytest.mark.parametrize('source_site', ['police_db', 'email', 'bank', 'social', 'news'])
def test_testimony_source_does_not_force_a_second_interview_interface(source_site):
    case = tutorial()
    person = next(c for c in case.characters if c.name == '张伟')
    rule = case.questionings[0]
    rule.site_type = type(rule.site_type)(source_site)
    original = case.model_dump_json()
    evidence = ['tut_clue_04', 'tut_clue_05']
    assert triggered_testimony(case, person, '电脑包是你的？你去过收银台吗？', evidence, set(evidence)) == rule
    public = player_case(case)
    assert public['questionings'] == []
    assert rule.response not in json.dumps(public, ensure_ascii=False)
    assert case.model_dump_json() == original


def test_characters_remain_contactable_when_the_case_has_no_authored_chat_records():
    import asyncio
    from src.services.site_service import SiteService

    case = tutorial()
    case.sites = [site for site in case.sites if site.site_type != 'chat']
    original = case.model_dump_json()
    public = player_case(case)
    assert len([site for site in public['sites'] if site['site_type'] == 'chat']) == 1
    site = asyncio.run(SiteService().get_site_content(case, type(case.sites[0].site_type)('chat')))
    assert site['site_name'] == '微信'
    assert site['content_blocks'] == []
    assert site['discoverable_clues'] == []
    assert case.model_dump_json() == original


def test_initial_dialogue_facts_do_not_hide_the_persons_authored_claim():
    case = tutorial()
    person = next(c for c in case.characters if c.name == '张伟')
    person.dialogue_facts = ['我平时在这附近工作。']
    context = dialogue_context(case, person, [], [], [])
    assert person.dialogue_facts[0] in context['person']['allowed_facts']
    assert case.questionings[0].statement in context['person']['allowed_facts']
    assert case.questionings[0].response not in json.dumps(context, ensure_ascii=False)
