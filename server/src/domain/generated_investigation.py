"""Structural and literal-leak checks for newly generated investigation content."""
from collections.abc import Iterable

from src.models.case import Case, Clue, Deduction, Questioning
from src.domain.player_visibility import player_case, player_clue, player_deduction


def text_values(value) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from text_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from text_values(child)


def questioning_issues(clues: list[Clue], deductions: list[Deduction], questions: list[Questioning],
                      *, public_texts: Iterable[str] = ()) -> list[str]:
    issues = []
    if not questions:
        return ['generated cases require at least one questioning']
    by_id = {clue.id: clue for clue in clues}
    deduction_results = {chain.result_clue_id for chain in deductions}
    if not any(deduction_results.intersection(question.requires) for question in questions):
        issues.append('at least one questioning must use an actual deduction result')
    always_visible = [*public_texts, *(q.statement for q in questions), *(q.title for q in questions)]
    for question in questions:
        path = f'questioning {question.id}'
        result = by_id.get(question.result_clue_id)
        if result is not None:
            if result.is_red_herring:
                issues.append(f'{path} result cannot be a red herring')
            if not result.supports_truth or not set(result.supports_truth) <= {'perpetrator', 'motive', 'method', 'timeline'}:
                issues.append(f'{path} result requires explicit valid supports_truth')
        if len(question.response.strip()) < 16:
            issues.append(f'{path} response must contain at least 16 characters')
        # Any state obtainable without this question must not already contain its response.
        reachable = {clue.id for clue in clues if clue.tier < 2}
        alternatives = [*deductions, *(q for q in questions if q.id != question.id)]
        while True:
            updated = reachable | {chain.result_clue_id for chain in alternatives if set(chain.requires) <= reachable}
            if updated == reachable:
                break
            reachable = updated
        texts = [*always_visible]
        texts.extend(text for clue in clues if clue.id in reachable for text in text_values(player_clue(clue)))
        texts.extend(text for chain in deductions if chain.result_clue_id in reachable
                     for text in text_values(player_deduction(chain)))
        texts.extend(q.response for q in questions if q.id != question.id and q.result_clue_id in reachable)
        # The player projection also exposes response when any action discovers its result.
        if question.result_clue_id in reachable or (question.response.strip()
                and any(question.response.strip() in text for text in texts)):
            issues.append(f'{path} response leaks before questioning')
    return issues


def generated_questioning_issues(case: Case) -> list[str]:
    public = text_values(player_case(case))
    return questioning_issues(case.clues, case.deductions, case.questionings, public_texts=public)
