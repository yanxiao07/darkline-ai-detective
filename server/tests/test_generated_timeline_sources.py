import json
from pathlib import Path

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import CaseValidationError
from src.domain.player_visibility import player_timeline
from src.models.case import Case, Clue, SiteType, TimelineEvent
from tests.test_case_validator import make_case


QUOTE = '2026-10-19 18:20，前台交接扫描器记录了一次寄件。'


def content():
    return ([TimelineEvent(id='author-event', timestamp='2026-10-19 18:20', description='AUTHOR_ONLY_CULPRIT_AND_METHOD', confirmed=True)],
            [Clue(id='scan', title='交接扫描记录', description=f'设备报告：{QUOTE}原始编号已保留。', site_type=SiteType.EMAIL)])


def bind(raw, timeline, clues):
    return CaseGenerator._bind_timeline_sources(raw, timeline, clues)


def mapping(**overrides):
    return {'event_key': 'event_001', 'source_title': '交接扫描记录', 'source_excerpt': QUOTE, **overrides}


def test_discovered_projection_uses_exact_source_fact_and_archival_projection_keeps_author_truth():
    timeline, clues = content()
    bound = bind([mapping()], timeline, clues)
    case = make_case()
    case.timeline = bound
    assert player_timeline(case, set()) == []
    visible = player_timeline(case, {'scan'})
    assert visible[0]['description'] == QUOTE
    assert 'AUTHOR_ONLY' not in json.dumps(visible)
    assert 'source_excerpt' not in visible[0]
    archived = player_timeline(case, set(), solved=True)
    assert archived[0]['description'] == 'AUTHOR_ONLY_CULPRIT_AND_METHOD'
    assert 'source_excerpt' not in archived[0]
    assert timeline[0].source_clue_id is None  # Binding is atomic and does not mutate the draft.
    assert TimelineEvent.model_validate_json(bound[0].model_dump_json()).source_excerpt == QUOTE


@pytest.mark.parametrize(('raw', 'message'), [
    ([], 'at least one'), (None, 'timeline_sources.*list'),
    ([mapping(event_key='event_999')], 'event_key'),
    ([mapping(source_title='虚构记录')], 'source_title'),
    ([mapping(source_excerpt='2026-10-19 18:20，作者知道凶手是谁')], 'excerpt'),
    ([mapping(source_excerpt='前台交接扫描器记录了一次寄件。')], 'timestamp'),
    ([mapping(), mapping()], 'duplicate'),
])
def test_invalid_mapping_never_turns_an_author_event_into_a_public_fact(raw, message):
    timeline, clues = content()
    with pytest.raises(CaseValidationError, match=message):
        bind(raw, timeline, clues)
    assert timeline[0].source_clue_id is None


def test_unconfirmed_events_cannot_be_promoted_by_a_source_mapping():
    timeline, clues = content()
    timeline[0].confirmed = False
    with pytest.raises(CaseValidationError, match='confirmed'):
        bind([mapping()], timeline, clues)


def test_generated_sources_must_be_original_records_even_when_inferences_repeat_the_time():
    from src.domain.timeline_sources import timeline_source_issues

    timeline, clues = content()
    clues[0].tier = 2
    with pytest.raises(CaseValidationError, match='base record'):
        bind([mapping()], timeline, clues)
    # The publication validator must enforce this even for an already bound archive.
    timeline[0].source_clue_id = clues[0].id
    timeline[0].source_excerpt = QUOTE
    assert any('base record' in issue for issue in timeline_source_issues(timeline, clues))


def test_prebound_model_event_cannot_bypass_the_explicit_mapping_stage():
    timeline, clues = content()
    timeline[0].source_clue_id = 'scan'
    timeline[0].source_excerpt = QUOTE
    with pytest.raises(CaseValidationError, match='timeline_sources'):
        bind([], timeline, clues)


def test_existing_authored_short_case_without_excerpt_keeps_its_reviewed_public_timeline():
    path = Path(__file__).parents[1] / 'seed/cases/short_001.json'
    before = path.read_bytes()
    case = Case.model_validate_json(before)
    linked = [event for event in case.timeline if event.confirmed and event.source_clue_id]
    visible = player_timeline(case, {event.source_clue_id for event in linked})
    assert [event['description'] for event in visible] == [event.description for event in linked]
    assert all('source_excerpt' not in event for event in visible)
    assert path.read_bytes() == before
