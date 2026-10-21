import asyncio
from copy import deepcopy
import json

from src.domain.player_visibility import player_case, player_site
from src.models.investigation import InvestigationProgress
from src.routes import cases, sites
from tests.test_case_validator import make_case
from tests.test_investigation_service import FakeDb, make_record


def illustrated_case():
    case = make_case()
    case.sites[0].content_blocks[0].metadata.update({
        'image_description': 'PRIVATE_IMAGE_PROMPT：特写镜头，人物居中。',
        'image_descriptions': 'PRIVATE_GRID_ONE||PRIVATE_GRID_TWO',
        'image_url': '/media/test/photo.png',
        'image_source': {'provider': 'image_llm', 'model': 'illustrator'},
    })
    case.scene_images = [{'url': '/media/test/scene.png', 'caption': '现场照片', 'prompt': 'PRIVATE_SCENE_PROMPT'}]
    case.image_generation = {'status': 'completed', 'total': 1, 'completed': 1, 'failed': 0,
        'tasks': [{'id': 'photo', 'kind': 'site', 'status': 'completed', 'attempts': 1,
                   'prompt': 'PRIVATE_TASK_PROMPT', 'usage': {'total_tokens': 123}}]}
    return case


def test_preview_and_active_projections_keep_image_assets_but_never_author_prompts():
    case = illustrated_case()
    original = case.model_dump_json()
    for progress in [None, InvestigationProgress(case_id=case.id)]:
        public = player_case(case, progress)
        assert 'PRIVATE_' not in json.dumps(public)
        assert public['sites'][0]['content_blocks'][0]['metadata']['image_url'] == '/media/test/photo.png'
        assert public['scene_images'][0]['caption'] == '现场照片'
        assert public['image_generation']['tasks'][0]['usage'] == {'total_tokens': 123}
    assert case.model_dump_json() == original


def test_image_intent_and_grid_count_survive_without_private_description_text():
    case = illustrated_case()
    block = player_site(case, case.sites[0]).content_blocks[0]
    assert block.metadata['has_image'] == 'true'
    assert block.metadata['image_count'] == '2'
    assert 'PRIVATE_' not in json.dumps(block.model_dump())
    block.metadata['has_image'] = 'false'
    assert case.sites[0].content_blocks[0].metadata.get('has_image') is None


def test_every_site_entry_point_filters_image_prompts_without_rewriting_the_archive(monkeypatch):
    case = illustrated_case()
    original = deepcopy(case.model_dump())
    async def load(_): return case
    monkeypatch.setattr(cases.case_service, 'get_case', load)
    db = FakeDb(make_record())
    results = [
        asyncio.run(cases.get_case(case.id)),
        asyncio.run(sites.get_site_content('inv-1', 'email', db)),
        asyncio.run(sites.search_site('inv-1', 'email', '', db)),
        asyncio.run(sites.get_site_block('inv-1', 'email', 'block-1', db)),
    ]
    assert all('PRIVATE_' not in json.dumps(result) for result in results)
    assert case.model_dump() == original


def test_image_retry_response_does_not_reintroduce_author_prompts(monkeypatch):
    case = illustrated_case()
    async def load(_): return case
    monkeypatch.setattr(cases.case_service, 'get_case', load)
    async def queue(_): return True
    monkeypatch.setattr(cases, 'queue_case_image_generation', queue)
    assert 'PRIVATE_' not in json.dumps(asyncio.run(cases.retry_case_images(case.id)))
