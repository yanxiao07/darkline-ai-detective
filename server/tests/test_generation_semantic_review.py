import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator


@pytest.mark.parametrize('difficulty', list(Difficulty))
@pytest.mark.parametrize('review', [
    {'approved': False, 'issues': [{'code': 'dead_contact', 'message': 'PRIVATE_STORY_DETAIL'}], 'summary': ''},
    {'approved': True, 'issues': [{'code': 'contradiction', 'message': 'PRIVATE_STORY_DETAIL'}], 'summary': ''},
    {'approved': 'true', 'issues': []},
])
def test_every_difficulty_must_stop_on_rejected_or_invalid_story_review(difficulty, review):
    generator, calls, _ = offline_generator(difficulty)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        return json.dumps(review) if kwargs.get('stage') == 'validate' else raw
    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='story review') as exc:
        asyncio.run(generator.generate_case(difficulty))
    assert calls.count('validate') == 1
    assert 'PRIVATE_STORY_DETAIL' not in str(exc.value)
    assert 'title' not in calls


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_accepted_review_is_private_and_not_used_as_solution_text(difficulty):
    generator, calls, prompts = offline_generator(difficulty)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        return json.dumps({'approved': True, 'issues': [], 'summary': 'PRIVATE_REVIEW_SUMMARY'}) if kwargs.get('stage') == 'validate' else raw
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(difficulty))
    assert calls.count('validate') == 1
    assert case.generation_review['approved'] is True
    assert 'PRIVATE_REVIEW_SUMMARY' not in case.solution.full_explanation
    from src.domain.player_visibility import player_case
    assert 'PRIVATE_REVIEW_SUMMARY' not in json.dumps(player_case(case))
    contract = json.loads(prompts['validate'].split('请审核以下完整案件：', 1)[1])['mechanical_reachability']
    assert contract['unreachable_ids'] == []
    assert set(contract['eventually_reachable_ids']) == {clue.id for clue in case.clues}
    gameplay = json.loads(prompts['validate'].split('请审核以下完整案件：', 1)[1])['gameplay_contract']
    assert gameplay['terminal_testimony_is_usable_evidence'] is True
    assert gameplay['extra_final_deduction_required'] is False
