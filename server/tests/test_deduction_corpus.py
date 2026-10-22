import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Difficulty
from src.services.case_quality import evaluate_case_bytes
from tests.deduction_corpus import LONG_RESULT_TITLE, deduction_corpus_case
from tests.test_generation_recipe_gate import offline_generator


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_variable_model_outputs_compile_with_three_inputs_and_exact_source_quotes(difficulty):
    case = asyncio.run(deduction_corpus_case(difficulty))
    assert validate_case(case, generated=True) == []
    first = next(rule for rule in case.deductions
                 if next(c for c in case.clues if c.id == rule.result_clue_id).title == LONG_RESULT_TITLE)
    assert len(first.requires) == 3 and first.relation == 'explains'
    assert evaluate_case_bytes(case.model_dump_json().encode(), profile='generated')['deterministic_passed']


@pytest.mark.parametrize('broken', ['relation', 'cycle', 'unknown_reference', 'input_count'])
def test_bad_model_rules_stop_before_site_generation_after_one_bounded_rewrite(broken):
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def invalid(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if not kwargs.get('stage', '').startswith('clues'):
            return response
        payload = json.loads(response)
        rule = payload['deductions'][0]
        if broken == 'relation':
            rule['relation'] = 'invented'
        elif broken == 'cycle':
            rule['requires'][0] = rule['result']['title']
        elif broken == 'unknown_reference':
            rule['requires'][0] = '不存在的线索标题'
        else:
            rule['requires'] = rule['requires'][:1]
        return json.dumps(payload)
    generator._agenerate = invalid
    with pytest.raises(CaseValidationError):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert sum(stage.startswith('clues') for stage in calls) == 2
    assert not any(stage.startswith('site:') for stage in calls)
