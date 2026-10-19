import copy

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.player_visibility import player_case
from src.models.case import VerdictClaim
from tests.test_case_validator import make_case
from tests.test_tutorial_case import load_tutorial


def claims():
    return [VerdictClaim(id=kind, title=kind, category=kind, evidence_sets=[[f"clue-{index}"]])
            for index, kind in enumerate(["identity", "opportunity", "result"], 1)]


def test_old_case_needs_no_rules_and_public_rules_never_include_recipes():
    case = make_case()
    assert case.solution.verdict_claims == []
    assert player_case(case)["verdict"] == {"mode": "model", "claims": []}
    case.solution.verdict_claims = claims()
    assert validate_case(case) == []
    public = player_case(case)["verdict"]
    assert public == {"mode": "local", "claims": [{"id": c.id, "title": c.title} for c in claims()]}
    assert "evidence_sets" not in str(player_case(case))


@pytest.mark.parametrize("change, error", [
    ("missing", "missing clue"), ("empty", "nonempty"), ("duplicate", "distinct"),
    ("red_herring", "red herring"), ("category", "categories"), ("id", "unique"),
    ("too_many", "1-3"), ("blank_title", "title"),
])
def test_invalid_rule_sets_are_rejected(change, error):
    case = make_case()
    case.solution.verdict_claims = copy.deepcopy(claims())
    first = case.solution.verdict_claims[0]
    if change == "missing": first.evidence_sets = [["absent"]]
    if change == "empty": first.evidence_sets = []
    if change == "duplicate": first.evidence_sets = [["clue-1", "clue-1"]]
    if change == "red_herring": case.clues[0].is_red_herring = True
    if change == "category": case.solution.verdict_claims.pop()
    if change == "id": case.solution.verdict_claims[1].id = first.id
    if change == "too_many": first.evidence_sets = [["clue-1", "clue-2", "clue-3", "clue-4"]]
    if change == "blank_title": first.title = " "
    with pytest.raises(CaseValidationError, match=error): validate_case(case)


def test_tutorial_has_covered_claims_with_alternative_evidence_paths():
    case = load_tutorial()
    rules = case.solution.verdict_claims
    assert {rule.category for rule in rules} == {"identity", "opportunity", "result"}
    assert any(len(rule.evidence_sets) > 1 for rule in rules)
    assert validate_case(case) == []
