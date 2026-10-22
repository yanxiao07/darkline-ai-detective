"""Conservative repair of redundant JSON closers, using synthetic author data."""

import json

import pytest

from src.agent.json_response import repair_redundant_closers


def test_extra_array_closer_after_questioning_preserves_every_section():
    expected = (
        '{"clues":[{"id":"c1","text":"原始记录"}],'
        '"deductions":[],"questionings":[{"result":{"supports_truth":["method"]}}],'
        '"timeline_sources":[{"id":"t1","clue_id":"c1"}]}'
    )
    malformed = expected.replace('],"timeline_sources"', ']],"timeline_sources"')

    repaired = repair_redundant_closers(malformed)

    assert repaired == expected
    assert json.loads(repaired) == json.loads(expected)


@pytest.mark.parametrize(('malformed', 'expected'), [
    ('[{"id":1}}, {"id":2}]', '[{"id":1}, {"id":2}]'),
    ('{"items":[1,2]],"ok":true}', '{"items":[1,2],"ok":true}'),
    ('{"items":[{"id":1}}, {"id":2}]],"ok":true}',
     '{"items":[{"id":1}, {"id":2}],"ok":true}'),
])
def test_repairs_at_most_two_mismatched_closers_for_object_or_array_roots(malformed, expected):
    assert repair_redundant_closers(malformed) == expected


def test_brackets_quotes_and_escaped_backslashes_inside_strings_are_untouched():
    payload = {'text': '引号 " 与转义 \\，以及 ] } [ {', 'nested': [{'text': '\\"}]'}],
               'number': -1.25e4, 'nullable': None, 'flag': False}
    expected = json.dumps(payload, ensure_ascii=False)
    malformed = expected.replace(', "number":', '], "number":')

    repaired = repair_redundant_closers(malformed)

    assert repaired == expected
    assert json.loads(repaired) == payload


@pytest.mark.parametrize('malformed', [
    '{"items":[1,2]],"pending":[',  # No invented closing brackets.
    '{"items":[1,2]],"pending":"unfinished',  # No invented closing quotes.
    '{"items":[1,2]]]],"ok":true}',  # More than two deletions required.
    '{"items":[1,2]],"ok":tru}',  # No scalar correction.
    '{"items":[1,2]],"ok":true,}',  # No trailing-comma correction.
    '{"items":[1,2]],"ok":true} {"second":1}',  # No discarded second root.
    '{"items":[1,2]],"ok":true} [1,2]',
    '{"items":[1,2]],"ok":true} explanatory suffix',
    '{"items":[1,2]],"ok":true',  # Do not promote a complete nested array.
    '{"items":[1,2]],"pending":}',  # Do not fill missing values.
    '{"items":[1,2]],"pending":{{}}}',  # Do not remove opening brackets.
])
def test_refuses_changes_beyond_bounded_redundant_closer_deletion(malformed):
    assert repair_redundant_closers(malformed) is None


@pytest.mark.parametrize('valid', [
    '{"items":[],"nested":{"items":[1,2]}}',
    ' [{"id":1}, [2,3]]\n',
    '"a string with ] }"',
    'null',
])
def test_already_valid_input_does_not_report_a_repair(valid):
    assert repair_redundant_closers(valid) is None
