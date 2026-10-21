import pytest
from pydantic import ValidationError

from src.models.case import (
    Case,
    CaseSolution,
    Character,
    CharacterRole,
    Clue,
    CrimeType,
    Difficulty,
    SimulatedSite,
    SiteContentBlock,
    SiteType,
)
from src.domain.case_validator import CaseValidationError, validate_case


def make_case(**solution_overrides) -> Case:
    clue = Clue(
        id="clue-1",
        site_type=SiteType.EMAIL,
        title="A useful clue",
        description="A clue that supports the truth.",
        supports_truth=["perpetrator", "motive"],
    )
    filler_clues = [
        Clue(
            id=f"clue-{i}",
            site_type=SiteType.EMAIL,
            title=f"Filler clue {i}",
            description="Background detail.",
        )
        for i in range(2, 7)
    ]
    solution = {
        "perpetrator": "Lin Mei",
        "motive": "Debt",
        "method": "Forged transfer",
        "key_clue_ids": ["clue-1"],
        **solution_overrides,
    }
    return Case(
        id="case-1",
        title="The Quiet Ledger",
        crime_type=CrimeType.FRAUD,
        difficulty=Difficulty.EASY,
        briefing="A short case briefing.",
        characters=[
            Character(
                id="person-1",
                name="Lin Mei",
                age=31,
                occupation="Accountant",
                role_in_case=CharacterRole.SUSPECT,
            )
        ],
        clues=[clue, *filler_clues],
        sites=[
            SimulatedSite(
                id="site-1",
                site_type=SiteType.EMAIL,
                name="Mail",
                content_blocks=[
                    SiteContentBlock(
                        id="block-1",
                        title="Message",
                        linked_clue_ids=["clue-1", "clue-2", "clue-3", "clue-4", "clue-5", "clue-6"],
                    )
                ],
            )
        ],
        solution=CaseSolution(**solution),
        status="ready",
    )


def test_rejects_case_without_key_clues():
    case = make_case(key_clue_ids=[])

    with pytest.raises(CaseValidationError, match="key_clue_ids"):
        validate_case(case)


def test_valid_case_can_serialize_without_defaults_and_roundtrip():
    case = make_case()
    case.generated_at = '2024-05-11T10:45:00'
    compact = case.model_dump(mode='json', exclude_defaults=True)
    assert Case.model_validate(compact) == case


def test_missing_solution_is_reported_at_the_case_field_boundary():
    data = make_case().model_dump(exclude={'solution'})
    with pytest.raises(ValidationError) as error:
        Case.model_validate(data)
    assert error.value.errors()[0]['loc'] == ('solution',)


def test_rejects_missing_or_red_herring_key_clue():
    case = make_case(key_clue_ids=["does-not-exist"])

    with pytest.raises(CaseValidationError, match="does-not-exist"):
        validate_case(case)

    red_herring = make_case()
    red_herring.clues[0].is_red_herring = True
    with pytest.raises(CaseValidationError, match="cannot be a red herring"):
        validate_case(red_herring)


def test_rejects_dangling_clue_reference():
    case = make_case()
    case.clues[0].connects_to_clue_ids = ["missing-clue"]

    with pytest.raises(CaseValidationError, match="missing-clue"):
        validate_case(case)


def test_accepts_complete_case():
    assert validate_case(make_case()) == []
