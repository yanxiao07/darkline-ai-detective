import asyncio
import pytest

from src.agent import image_generator
from tests.test_image_write_coordination import CONFIG, asset, setup_archive


def image_case():
    return {
        'id': 'visual-case', 'time_period': '2023年秋季', 'location': '临江老城区',
        'briefing': '办公室发生失窃，已封存现场。',
        'hidden_truth': {'method': 'HIDDEN_CRIME_METHOD'},
        'visual_bible': {
            'background': '旧城区的日常商业环境，建筑与衣着符合当代城市。',
            'style': '自然纪实摄影，克制饱和度',
            'location': '办公室有木桌和米白墙面',
            'continuity': '同一人物保持发型和服装细节',
            'private': 'UNAPPROVED_PRIVATE_NOTE',
        },
        'scene_image_prompt': '空置办公室全景，关闭的抽屉，午后日光。',
        'characters': [{'name': '林岚', 'avatar_prompt': '短发女性，蓝衬衫，单人半身肖像。'}],
        'sites': [{'site_type': 'social', 'content_blocks': [{'id': 'home', 'metadata': {
            'image_description': '家中客厅的沙发和遥控器，夜晚台灯照明。',
        }}]}],
    }


def capture_prompts(monkeypatch, tmp_path, case):
    prompts = {}

    async def generate(config, prompt, path, size=None):
        prompts[path.stem] = prompt
        return image_generator.ImageResult(url=f'/media/{case["id"]}/{path.name}')

    monkeypatch.setattr(image_generator, 'generate_image', generate)
    asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
    return prompts


def test_all_image_types_share_public_background_without_importing_hidden_story(monkeypatch, tmp_path):
    case = image_case()
    prompts = capture_prompts(monkeypatch, tmp_path, case)
    assert len(prompts) == 3
    for prompt in prompts.values():
        assert '2023年秋季' in prompt
        assert '临江老城区' in prompt
        assert case['visual_bible']['background'] in prompt
        assert case['visual_bible']['style'] in prompt
        assert 'HIDDEN_CRIME_METHOD' not in prompt
        assert 'UNAPPROVED_PRIVATE_NOTE' not in prompt
        # Place reference is conditional, rather than putting the home photo in the office.
        assert '仅本图明确位于该地点时' in prompt
        assert len(prompt) <= 3800
    home = prompts['social_home']
    assert home.index('家中客厅') < home.index('2023年秋季')
    assert '夜晚台灯照明' in home


def test_legacy_case_without_visual_bible_uses_public_period_and_region(monkeypatch, tmp_path):
    case = image_case()
    del case['visual_bible']
    prompts = capture_prompts(monkeypatch, tmp_path, case)
    for prompt in prompts.values():
        assert '2023年秋季' in prompt
        assert '临江老城区' in prompt
        assert '自然纪实摄影' in prompt
        assert 'HIDDEN_CRIME_METHOD' not in prompt


def test_verbose_context_cannot_crowd_out_local_subject_or_trailing_factual_guard(monkeypatch, tmp_path):
    case = image_case()
    case['visual_bible'].update(background='公共街区。' * 1600, style='自然纪实。' * 1600)
    case['sites'][0]['content_blocks'][0]['metadata']['image_description'] = (
        '工作台上的封闭布包。' * 400 + '包内不可见，不能展示内部物件。'
    )
    prompts = capture_prompts(monkeypatch, tmp_path, case)
    prompt = prompts['social_home']
    assert len(prompt) <= 3800
    assert '工作台上的封闭布包' in prompt
    assert '包内不可见，不能展示内部物件' in prompt
    assert '不添加未经确认' in prompt
    assert '2023年秋季' in prompt


def test_usage_estimate_counts_only_the_prompt_submitted_to_provider(monkeypatch, tmp_path):
    from tests.test_image_generator import FakeAsyncClient

    submitted = []

    class CapturingClient(FakeAsyncClient):
        async def post(self, url, *, json, headers):
            submitted.append(json['prompt'])
            return await super().post(url, json=json, headers=headers)

    monkeypatch.setattr(image_generator.httpx, 'AsyncClient', lambda **kwargs: CapturingClient())
    result = asyncio.run(image_generator.generate_image(CONFIG, '图' * 5000, tmp_path / 'image.png'))
    assert len(submitted[0]) == 3800
    assert result.usage['input_tokens'] == 3800


def test_stock_judge_receives_the_same_background_and_guards_as_generation(monkeypatch, tmp_path):
    from tests.test_image_generator import JudgeClient

    case = image_case()
    case['sites'][0]['content_blocks'][0]['metadata']['image_description'] = (
        '工作台上的封闭布包。' * 150 + '包内不可见，不能展示内部物件。'
    )
    brief = capture_prompts(monkeypatch, tmp_path, case)['social_home']
    client = JudgeClient({'choices': [{'message': {'content': '{"suitable":true,"confidence":0.9}'}}]})
    monkeypatch.setattr(image_generator.httpx, 'AsyncClient', lambda **kwargs: client)
    accepted = asyncio.run(image_generator.is_pexels_image_suitable(
        CONFIG, 'https://images.pexels.com/photos/123/photo.jpeg', brief,
    ))
    assert accepted
    submitted = client.requests[0][1]['messages'][1]['content'][0]['text']
    assert brief in submitted
    assert '2023年秋季' in submitted
    assert '包内不可见，不能展示内部物件' in submitted
    assert '不添加未经确认' in submitted


@pytest.mark.parametrize('changed_field', ['time_period', 'visual_bible'])
def test_context_change_rejects_all_late_image_types(tmp_path, monkeypatch, changed_field):
    async def run():
        archive, case = setup_archive(tmp_path)
        case.update(briefing='公开现场简报', time_period='2023年秋季',
                    visual_bible={'background': '当代城市街区', 'style': '自然纪实摄影'})
        case['sites'][0]['content_blocks'][0]['metadata'] = {'image_description': '桌上的布包'}
        archive.write(case['id'], case)
        started, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def generate(config, prompt, path, size=None):
            nonlocal calls
            calls += 1
            if calls == 3:
                started.set()
            await release.wait()
            return asset(path)

        monkeypatch.setattr(image_generator, 'generate_image', generate)
        job = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            latest = archive.read(case['id'])
            latest[changed_field] = ('1990年冬季' if changed_field == 'time_period'
                                     else {'background': '旧时街区', 'style': '自然纪实摄影'})
            archive.write(case['id'], latest)
        finally:
            release.set()
            await job

        saved = archive.read(case['id'])
        assert saved[changed_field] == latest[changed_field]
        assert not saved['characters'][0].get('portrait_url')
        assert not saved['scene_images']
        assert not saved['sites'][0]['content_blocks'][0]['metadata'].get('image_url')
        assert {task['error'] for task in saved['image_generation']['tasks']} == {'image_source_changed'}

    asyncio.run(asyncio.wait_for(run(), timeout=5))


def test_context_change_rejects_new_scene_but_preserves_existing_completed_assets(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path)
        case.update(time_period='2023年秋季', briefing='公开现场', scene_image_prompt='公开现场')
        case['characters'][0]['portrait_url'] = '/media/existing-portrait.png'
        block = case['sites'][0]['content_blocks'][0]
        block['metadata'] = {'image_description': '公开资料图', 'image_url': '/media/existing-record.png'}
        archive.write(case['id'], case)
        started, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def generate(config, prompt, path, size=None):
            calls.append(path.stem)
            started.set()
            await release.wait()
            return asset(path)

        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            current = archive.read(case['id'])
            current['time_period'] = '1990年冬季'
            archive.write(case['id'], current)
        finally:
            release.set()
            await task
        saved = archive.read(case['id'])
        assert calls == ['scene_main']
        assert saved['characters'][0]['portrait_url'] == '/media/existing-portrait.png'
        assert saved['sites'][0]['content_blocks'][0]['metadata']['image_url'] == '/media/existing-record.png'
        assert saved['scene_images'] == []
        assert saved['image_generation']['completed'] == 2
        assert saved['image_generation']['failed'] == 1
        assert {t['id'] for t in saved['image_generation']['tasks'] if t['error']} == {'scene_main'}
    asyncio.run(asyncio.wait_for(run(), timeout=5))


@pytest.mark.parametrize('late_target', ['scene_main', 'character_Lin Mei', 'email_block-1'])
def test_context_change_preserves_images_already_saved_earlier_in_the_same_job(tmp_path, monkeypatch, late_target):
    async def run():
        archive, case = setup_archive(tmp_path)
        case.update(time_period='2023年秋季', briefing='公开现场')
        case['sites'][0]['content_blocks'][0]['metadata'] = {'image_description': '公开资料图'}
        archive.write(case['id'], case)
        saved, release = asyncio.Event(), asyncio.Event()
        original_write = type(archive).write

        def observe_write(self, case_id, content):
            original_write(self, case_id, content)
            if (content.get('image_generation') or {}).get('completed') == 2:
                saved.set()

        async def generate(config, prompt, path, size=None):
            if path.stem == late_target:
                await release.wait()
            return asset(path)

        monkeypatch.setattr(type(archive), 'write', observe_write)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        try:
            await asyncio.wait_for(saved.wait(), timeout=2)
            current = archive.read(case['id'])
            assert current['image_generation']['completed'] == 2
            current['time_period'] = '1990年冬季'
            archive.write(case['id'], current)
        finally:
            release.set()
            await task
        final = archive.read(case['id'])
        assert final['image_generation']['completed'] == 2
        assert final['image_generation']['failed'] == 1
        assert {t['id'] for t in final['image_generation']['tasks'] if t['error']} == {late_target}
        assert bool(final['scene_images']) is (late_target != 'scene_main')
    asyncio.run(asyncio.wait_for(run(), timeout=5))
