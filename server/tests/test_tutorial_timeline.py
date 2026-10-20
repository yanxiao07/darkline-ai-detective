"""Authored teaching facts must support the window used in the tutorial's proof."""
import re
from datetime import datetime

from tests.test_tutorial_case import load_tutorial


def minute(timestamp):
    hour, minute = re.search(r"(\d{1,2}):(\d{2})$", timestamp).groups()
    return int(hour) * 60 + int(minute)


def test_tutorial_window_is_ten_minutes_in_the_source_and_archive():
    case = load_tutorial()
    leaves = next(event for event in case.timeline if event.id == "tut_tl_05")
    returns = next(event for event in case.timeline if event.id == "tut_tl_08")
    assert minute(returns.timestamp) - minute(leaves.timestamp) == 10
    report = next(clue for clue in case.clues if clue.id == "tut_clue_05")
    raw_report = next(block.raw_content for site in case.sites for block in site.content_blocks
                      if "tut_clue_05" in block.linked_clue_ids)
    for timestamp in ["14:40", "14:44", "14:50"]:
        assert timestamp in report.description and timestamp in raw_report
    judgment = next(clue for clue in case.clues if clue.id == "tut_clue_09")
    assert "14:40" in judgment.description and "14:50" in judgment.description
    dates = [datetime.strptime(event.timestamp, '%m月%d日 %H:%M') for event in case.timeline]
    assert dates == sorted(dates)  # The archive now includes next-day settlement as well.


def test_tutorial_explanation_uses_the_supported_alibi_instead_of_pry_direction_as_exoneration():
    case = load_tutorial()
    alibi = next(person.alibi for person in case.characters if person.name == "小李")
    assert "14:40–14:50" in alibi
    assert "去后厨的10分钟" not in case.solution.full_explanation
    assert "撬痕方向排除了" not in case.solution.full_explanation
    assert "14:47" in case.solution.full_explanation
    assert not any("洗手间" in event.description and event.source_clue_id == "tut_clue_03" for event in case.timeline)
