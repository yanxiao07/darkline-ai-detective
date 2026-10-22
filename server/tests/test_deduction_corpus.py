import asyncio

import pytest

from src.domain.case_validator import validate_case
from src.models.case import Difficulty
from src.services.case_quality import evaluate_case_bytes
from tests.deduction_corpus import LONG_RESULT_TITLE, deduction_corpus_case


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_variable_model_outputs_compile_with_three_inputs_and_exact_source_quotes(difficulty):
    case = asyncio.run(deduction_corpus_case(difficulty))
    assert validate_case(case, generated=True) == []
    first = next(rule for rule in case.deductions
                 if next(c for c in case.clues if c.id == rule.result_clue_id).title == LONG_RESULT_TITLE)
    assert len(first.requires) == 3 and first.relation == 'explains'
    assert evaluate_case_bytes(case.model_dump_json().encode(), profile='generated')['deterministic_passed']
