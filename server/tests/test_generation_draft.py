import asyncio

from src.agent.generation_draft import GenerationDraft
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator


def test_completed_authoring_stages_roundtrip_as_json_without_runtime_resources():
    async def run():
        generator, _, _ = offline_generator()
        generator.stage_usage = []
        generator.provenance_draft = None
        generator._reserved_names = []
        generator._name_pool = []
        draft = GenerationDraft(difficulty=Difficulty.EASY,
            config=generator._difficulty_config(Difficulty.EASY),
            previous=await generator._load_previous_cases())
        for stage in generator.AUTHORING_STAGES:
            await getattr(generator, '_author_' + stage)(draft)
            encoded = draft.model_dump_json()
            restored = GenerationDraft.model_validate_json(encoded)
            assert restored.model_dump() == draft.model_dump()
            draft = restored
        assert draft.case is not None
        assert {c.id for c in draft.case.clues} == {c.id for c in draft.clues}
        assert draft.case.timeline == draft.timeline
    asyncio.run(run())
