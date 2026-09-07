import json
from pathlib import Path

from src.domain.case_validator import validate_case
from src.models.case import Case


TUTORIAL_PATH = Path(__file__).parents[1] / "data" / "cases" / "tutorial_001.json"


def load_tutorial() -> Case:
    data = json.loads(TUTORIAL_PATH.read_text(encoding="utf-8"))
    return Case.model_validate(data)


def test_tutorial_case_is_a_valid_deduction_chain():
    case = load_tutorial()

    assert len(case.deductions) >= 2
    assert all(len(chain.requires) >= 2 for chain in case.deductions)
    assert all(chain.result_clue_id in {clue.id for clue in case.clues} for chain in case.deductions)
    assert all(clue.tier >= 2 for clue in case.clues if clue.id in {
        chain.result_clue_id for chain in case.deductions
    })
    assert validate_case(case) == []


def test_tutorial_case_has_visual_evidence_prompts():
    case = load_tutorial()
    image_descriptions = [
        block.metadata.get("image_description", "")
        for site in case.sites
        for block in site.content_blocks
    ]

    assert case.scene_images
    assert sum(bool(description.strip()) for description in image_descriptions) >= 3


def test_tutorial_case_images_are_generated_and_share_a_visual_bible():
    case = load_tutorial()

    assert case.visual_bible["location"]
    assert case.visual_bible["continuity"]
    assert all(character.portrait_url.endswith(".png") for character in case.characters)
    assert all(scene.get("source", {}).get("provider") == "image_llm" for scene in case.scene_images)

    image_blocks = [
        block
        for site in case.sites
        for block in site.content_blocks
        if block.metadata.get("image_url")
    ]
    assert len(image_blocks) == 6
    assert all(block.metadata["image_url"].endswith(".png") for block in image_blocks)
    assert all(block.metadata["image_source"]["provider"] == "image_llm" for block in image_blocks)
