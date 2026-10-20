import asyncio
import base64
import json
from pathlib import Path

from src.agent import image_generator


def test_documentary_prompts_keep_authored_facts_and_do_not_invent_weather(monkeypatch, tmp_path):
    prompts = {}
    async def capture(config, prompt, path, size=None):
        prompts[path.stem] = prompt
        return image_generator.ImageResult(url=f'/media/case-1/{path.name}')
    monkeypatch.setattr(image_generator, 'generate_image', capture)
    case = {'id': 'case-1', 'briefing': '晴天午后，办公室失窃。', 'location': '临江办公室',
            'scene_image_prompt': '午后自然光，空置办公室全景，右侧木桌和关闭的抽屉。',
            'characters': [{'name': '林岚', 'age': 30, 'avatar_prompt': '自然窗光的日常半身照，短发，蓝色棉衬衫。'}],
            'sites': [{'site_type': 'police_db', 'content_blocks': [{'id': 'record',
                'metadata': {'image_description': '工作台上的封闭布包。' * 32 + '包内不可见，不能展示内部物件。'}}]}]}
    asyncio.run(image_generator.generate_case_images(case,
        {'enabled': True, 'api_key': 'key', 'base_url': 'https://example/v1', 'model': 'test'}, tmp_path / 'images'))
    assert '蓝色棉衬衫' in prompts['character_林岚']
    assert '右侧木桌和关闭的抽屉' in prompts['scene_main']
    assert '包内不可见，不能展示内部物件' in prompts['police_db_record']
    for prompt in prompts.values():
        assert '阴雨天气' not in prompt
        assert '悬疑电影风格' not in prompt
        assert '不添加' in prompt


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"data": [{"b64_json": base64.b64encode(b"image-bytes").decode()}]}


class FakeAsyncClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def post(self, url, *, json, headers):
        return FakeResponse()


def test_generate_image_returns_a_url_relative_to_the_media_mount(monkeypatch, tmp_path):
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: FakeAsyncClient())
    image_path = tmp_path / "images" / "case-1" / "portrait.png"

    result = asyncio.run(image_generator.generate_image(
        {
            "enabled": True,
            "api_key": "test-key",
            "base_url": "https://images.example/v1",
            "model": "test-image-model",
        },
        "portrait",
        image_path,
    ))

    assert result is not None
    assert result.url == "/media/case-1/portrait.png"
    assert result.usage == {
        "input_tokens": 2,
        "output_tokens": 0,
        "total_tokens": 2,
        "usage_source": "estimated",
    }
    assert image_path.read_bytes() == b"image-bytes"


def test_generate_case_images_places_site_images_in_block_metadata(monkeypatch, tmp_path):
    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return f"/media/case-1/{save_path.name}"

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case = {
        "id": "case-1",
        "briefing": "",
        "characters": [],
        "sites": [{
            "site_type": "social",
            "content_blocks": [{
                "id": "post-1",
                "metadata": {"image_description": "A gym mirror selfie"},
            }],
        }],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "key", "base_url": "https://images.example/v1", "model": "test"},
        tmp_path / "images",
    ))

    block = case["sites"][0]["content_blocks"][0]
    assert generated == 1
    assert block["metadata"]["image_url"] == "/media/case-1/social_post-1.png"
    assert "portrait_url" not in block


def test_generate_case_images_persists_image_model_usage_per_task(monkeypatch, tmp_path):
    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return image_generator.ImageResult(
            url=f"/media/case-1/{save_path.name}",
            source={"provider": "image_llm", "model": "test-image-model"},
            usage={"input_tokens": 31, "output_tokens": 0, "total_tokens": 31, "usage_source": "provider"},
            requests=2,
            duration_ms=420,
        )

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case = {
        "id": "case-1",
        "briefing": "",
        "characters": [{"name": "Lin Mei", "age": 28, "occupation": "barista", "personality": "calm"}],
        "sites": [],
    }

    asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "key", "base_url": "https://images.example/v1", "model": "test-image-model"},
        tmp_path / "images",
    ))

    task = case["image_generation"]["tasks"][0]
    assert task["usage"]["total_tokens"] == 31
    assert task["usage"]["requests"] == 2
    assert task["duration_ms"] == 420
    assert case["image_generation"]["usage"] == {
        "model": "test-image-model",
        "requests": 2,
        "successful_requests": 1,
        "failed_requests": 0,
        "input_tokens": 31,
        "output_tokens": 0,
        "total_tokens": 31,
        "duration_ms": 420,
        "usage_source": "provider",
    }


def test_summarize_image_usage_excludes_stock_assets_and_keeps_retry_totals():
    usage = image_generator.summarize_image_usage([
        {
            "status": "completed",
            "source": {"provider": "image_llm"},
            "usage": {
                "input_tokens": 20,
                "output_tokens": 5,
                "total_tokens": 25,
                "requests": 2,
                "usage_source": "provider",
            },
            "duration_ms": 320,
        },
        {
            "status": "failed",
            "source": {"provider": "image_llm"},
            "usage": {
                "input_tokens": 9,
                "output_tokens": 0,
                "total_tokens": 9,
                "requests": 1,
                "usage_source": "estimated",
            },
            "duration_ms": 120,
        },
        {
            "status": "completed",
            "source": {"provider": "pexels"},
            "usage": {
                "input_tokens": 999,
                "output_tokens": 0,
                "total_tokens": 999,
                "requests": 1,
                "usage_source": "provider",
            },
            "duration_ms": 50,
        },
    ], "test-image-model")

    assert usage == {
        "model": "test-image-model",
        "requests": 3,
        "successful_requests": 1,
        "failed_requests": 1,
        "input_tokens": 29,
        "output_tokens": 5,
        "total_tokens": 34,
        "duration_ms": 440,
        "usage_source": "provider",
    }


def test_generate_case_images_covers_all_declared_targets_and_persists_progress(monkeypatch, tmp_path):
    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return f"/media/case-1/{save_path.name}"

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case = {
        "id": "case-1",
        "briefing": "A locked cafe was found at dawn.",
        "location": "Old Town",
        "characters": [
            {"name": f"Character {index}", "age": 30, "occupation": "witness", "personality": "calm"}
            for index in range(6)
        ],
        "sites": [{
            "site_type": "social",
            "content_blocks": [{
                "id": "post-1",
                "title": "微博正文",
                "raw_content": "咖啡馆窗边的座位今天很安静。",
                "metadata": {"has_image": "true"},
            }],
        }],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "key", "base_url": "https://images.example/v1", "model": "test"},
        tmp_path / "images",
    ))

    assert generated == 8
    assert case["characters"][5]["portrait_url"] == "/media/case-1/character_Character 5.png"
    assert case["sites"][0]["content_blocks"][0]["metadata"]["image_description"]
    assert case["image_generation"]["status"] == "completed"
    assert case["image_generation"]["completed"] == 8
    assert case["image_generation"]["failed"] == 0


def test_generate_case_images_does_not_mark_partial_batches_completed(monkeypatch, tmp_path):
    snapshots = []
    original_write_text = Path.write_text

    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return f"/media/case-1/{save_path.name}"

    def capture_write_text(path, data, *args, **kwargs):
        if path.name == "case-1.json":
            snapshots.append(json.loads(data))
        return original_write_text(path, data, *args, **kwargs)

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case_path = tmp_path / "cases" / "case-1.json"
    case_path.parent.mkdir(parents=True)
    original_write_text(case_path, "{}", encoding="utf-8")
    monkeypatch.setattr(Path, "write_text", capture_write_text)
    case = {
        "id": "case-1",
        "briefing": "A locked cafe was found at dawn.",
        "characters": [
            {"name": f"Character {index}", "age": 30, "occupation": "witness", "personality": "calm"}
            for index in range(4)
        ],
        "sites": [],
    }

    asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "key", "base_url": "https://images.example/v1", "model": "test"},
        tmp_path / "images",
    ))

    partial_snapshots = [
        snapshot for snapshot in snapshots
        if any(task["status"] == "pending" for task in snapshot["image_generation"]["tasks"])
    ]
    assert partial_snapshots
    assert all(snapshot["image_generation"]["status"] == "running" for snapshot in partial_snapshots)


def test_generate_case_images_preserves_completed_progress_when_no_targets_remain(monkeypatch, tmp_path):
    async def image_generation_must_not_run(*args, **kwargs):
        raise AssertionError("no image generation should run when all assets already exist")

    monkeypatch.setattr(image_generator, "generate_image", image_generation_must_not_run)
    case = {
        "id": "case-1",
        "briefing": "A locked cafe was found at dawn.",
        "characters": [{"name": "Character 1", "portrait_url": "/media/case-1/character_Character 1.png"}],
        "scene_images": [{"url": "/media/case-1/scene_main.png"}],
        "sites": [],
        "image_generation": {
            "status": "completed",
            "total": 2,
            "completed": 2,
            "failed": 0,
            "tasks": [
                {"id": "character_Character 1", "kind": "portrait", "status": "completed", "attempts": 1, "error": None},
                {"id": "scene_main", "kind": "scene", "status": "completed", "attempts": 1, "error": None},
            ],
        },
    }

    asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "key", "base_url": "https://images.example/v1", "model": "test"},
        tmp_path / "images",
    ))

    assert case["image_generation"]["status"] == "completed"
    assert case["image_generation"]["total"] == 2
    assert case["image_generation"]["completed"] == 2
    assert len(case["image_generation"]["tasks"]) == 2


class PexelsResponse:
    def __init__(self, payload, *, content=b"", content_type="application/json"):
        self._payload = payload
        self.content = content
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload

    async def aiter_bytes(self):
        yield self.content


class PexelsClient:
    def __init__(self, search_payload, image_response=None):
        self.search_payload = search_payload
        self.image_response = image_response
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def get(self, url, **kwargs):
        self.requests.append((url, kwargs))
        if url == image_generator.PEXELS_SEARCH_URL:
            return PexelsResponse(self.search_payload)
        return self.image_response


class JudgeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class JudgeClient:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def post(self, url, *, json, headers):
        self.requests.append((url, json, headers))
        return JudgeResponse(self.payload)


def test_visual_judge_accepts_only_a_high_confidence_candidate(monkeypatch):
    client = JudgeClient({
        "choices": [{
            "message": {
                "content": '{"suitable": true, "confidence": 0.91, "reason": "matches the scene"}',
            },
        }],
    })
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: client)

    accepted = asyncio.run(image_generator.is_pexels_image_suitable(
        {"api_key": "judge-key", "base_url": "https://vision.example/v1", "model": "vision-model"},
        "https://images.pexels.com/photos/123/photo.jpeg",
        "a coffee shop with a forced drawer and an untouched window sill",
    ))

    assert accepted is True
    assert client.requests[0][0] == "https://vision.example/v1/chat/completions"
    assert client.requests[0][1]["messages"][1]["content"][1]["image_url"]["url"].startswith(
        "https://images.pexels.com/"
    )


def test_visual_judge_rejects_invalid_or_low_confidence_output(monkeypatch):
    client = JudgeClient({
        "choices": [{
            "message": {
                "content": '{"suitable": true, "confidence": 0.4}',
            },
        }],
    })
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: client)

    accepted = asyncio.run(image_generator.is_pexels_image_suitable(
        {"api_key": "judge-key", "base_url": "https://vision.example/v1", "model": "vision-model"},
        "https://example.invalid/not-allowed.jpg",
        "a coffee shop",
    ))

    assert accepted is False


def test_download_pexels_image_saves_an_allowed_result_locally(monkeypatch, tmp_path):
    client = PexelsClient(
        {"photos": [{
            "url": "https://www.pexels.com/photo/123/",
            "photographer": "Test Photographer",
            "src": {"large": "https://images.pexels.com/photos/123/photo.jpeg"},
        }]},
        PexelsResponse({}, content=b"\xff\xd8\xff\xe0image-bytes", content_type="image/jpeg"),
    )
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: client)
    path = tmp_path / "images" / "case-1" / "scene_main.jpg"

    result = asyncio.run(image_generator.download_pexels_image(
        {"enabled": True, "api_key": "test-key"},
        "rainy apartment building at night",
        path,
    ))

    assert result is not None
    assert result.url == "/media/case-1/scene_main.jpg"
    assert result.source == {
        "provider": "pexels",
        "page_url": "https://www.pexels.com/photo/123/",
        "photographer": "Test Photographer",
    }
    assert path.read_bytes() == b"\xff\xd8\xff\xe0image-bytes"
    assert len(client.requests) == 2
    assert client.requests[1][1]["follow_redirects"] is False


def test_download_pexels_image_rejects_untrusted_download_hosts(monkeypatch, tmp_path):
    client = PexelsClient({"photos": [{
        "src": {"large": "https://example.invalid/not-an-image.jpg"},
    }]})
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: client)
    path = tmp_path / "images" / "case-1" / "scene_main.jpg"

    result = asyncio.run(image_generator.download_pexels_image(
        {"enabled": True, "api_key": "test-key"},
        "apartment building",
        path,
    ))

    assert result is None
    assert not path.exists()
    assert len(client.requests) == 1


def test_download_pexels_image_rejects_responses_larger_than_the_limit(monkeypatch, tmp_path):
    client = PexelsClient(
        {"photos": [{"src": {"large": "https://images.pexels.com/photos/123/photo.jpeg"}}]},
        PexelsResponse(
            {},
            content=b"not-read",
            content_type="image/jpeg",
        ),
    )
    client.image_response.headers["content-length"] = str(image_generator.MAX_STOCK_IMAGE_BYTES + 1)
    monkeypatch.setattr(image_generator.httpx, "AsyncClient", lambda **kwargs: client)
    path = tmp_path / "images" / "case-1" / "scene_main.jpg"

    result = asyncio.run(image_generator.download_pexels_image(
        {"enabled": True, "api_key": "test-key"},
        "apartment building",
        path,
    ))

    assert result is None
    assert not path.exists()


def test_generate_case_images_uses_pexels_before_image_generation(monkeypatch, tmp_path):
    async def fake_download(stock_cfg, query, save_path):
        return image_generator.ImageResult(
            url=f"/media/case-1/{save_path.name}",
            source={"provider": "pexels"},
        )

    async def image_generation_must_not_run(*args, **kwargs):
        raise AssertionError("image generation should only be a fallback")

    monkeypatch.setattr(image_generator, "download_pexels_image", fake_download)
    monkeypatch.setattr(image_generator, "generate_image", image_generation_must_not_run)
    case = {
        "id": "case-1",
        "briefing": "A locked apartment was found at dawn.",
        "location": "Harbor District",
        "characters": [],
        "sites": [],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {},
        tmp_path / "images",
        stock_cfg={"enabled": True, "api_key": "test-key"},
    ))

    assert generated == 1
    assert case["scene_images"] == [{
        "url": "/media/case-1/scene_main.png",
        "caption": "案发现场资料照片",
        "source": {"provider": "pexels"},
    }]


def test_generate_case_images_routes_rejected_stock_to_image_generation(monkeypatch, tmp_path):
    async def fake_search(*args, **kwargs):
        return [{"src": {"large": "https://images.pexels.com/photos/123/photo.jpeg"}}]

    async def reject_candidate(*args, **kwargs):
        return False

    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return f"/media/case-1/{save_path.name}"

    monkeypatch.setattr(image_generator, "_search_pexels_photos", fake_search)
    monkeypatch.setattr(image_generator, "is_pexels_image_suitable", reject_candidate)
    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case = {
        "id": "case-1",
        "briefing": "A locked cafe was found at dawn.",
        "location": "Old Town",
        "characters": [],
        "sites": [],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "image-key", "base_url": "https://images.example/v1", "model": "image-model"},
        tmp_path / "images",
        stock_cfg={"enabled": True, "api_key": "pexels-key"},
        judge_cfg={"api_key": "judge-key", "base_url": "https://vision.example/v1", "model": "vision-model"},
    ))

    assert generated == 1
    assert case["scene_images"][0]["url"] == "/media/case-1/scene_main.png"


def test_generate_case_images_replaces_an_empty_scene_placeholder(monkeypatch, tmp_path):
    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        return f"/media/case-1/{save_path.name}"

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    case = {
        "id": "case-1",
        "briefing": "A locked cafe was found at dawn.",
        "location": "Old Town",
        "characters": [],
        "scene_images": [{"url": "", "caption": "scene prompt"}],
        "sites": [],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "image-key", "base_url": "https://images.example/v1", "model": "image-model"},
        tmp_path / "images",
    ))

    assert generated == 1
    assert len(case["scene_images"]) == 1
    assert case["scene_images"][0]["url"] == "/media/case-1/scene_main.png"


def test_force_generate_rebuilds_existing_assets_with_one_visual_bible(monkeypatch, tmp_path):
    prompts = []

    async def fake_generate_image(image_cfg, prompt, save_path, size=None):
        prompts.append(prompt)
        return image_generator.ImageResult(
            url=f"/media/case-1/{save_path.name}",
            source={"provider": "image_llm", "model": "test-image-model"},
        )

    async def stock_must_not_run(*args, **kwargs):
        raise AssertionError("fixed cases must not use stock images")

    monkeypatch.setattr(image_generator, "generate_image", fake_generate_image)
    monkeypatch.setattr(image_generator, "download_pexels_image", stock_must_not_run)
    case = {
        "id": "case-1",
        "briefing": "A cafe theft was found at dawn.",
        "location": "Old Town",
        "visual_bible": {
            "style": "documentary still photography, consistent cool shadows",
            "location": "the same Star Light Cafe: dark green awning, walnut counter, brass pendant lights",
        },
        "characters": [{
            "name": "Lin Mei",
            "age": 28,
            "occupation": "barista",
            "personality": "quiet",
            "portrait_url": "/media/case-1/old-portrait.jpg",
        }],
        "scene_images": [{"url": "/media/case-1/old-scene.jpg", "caption": "old"}],
        "sites": [{
            "site_type": "police_db",
            "content_blocks": [{
                "id": "evidence-1",
                "metadata": {
                    "image_description": "a forced cash drawer",
                    "image_url": "/media/case-1/old-evidence.jpg",
                },
            }],
        }],
    }

    generated = asyncio.run(image_generator.generate_case_images(
        case,
        {"enabled": True, "api_key": "image-key", "base_url": "https://images.example/v1", "model": "test-image-model"},
        tmp_path / "images",
        stock_cfg={"enabled": True, "api_key": "pexels-key"},
        force_generate=True,
    ))

    assert generated == 3
    assert len(prompts) == 3
    assert all("the same Star Light Cafe" in prompt for prompt in prompts)
    assert all("documentary still photography" in prompt for prompt in prompts)
    assert case["characters"][0]["portrait_url"] == "/media/case-1/character_Lin Mei.png"
    assert case["scene_images"][0]["url"] == "/media/case-1/scene_main.png"
    block = case["sites"][0]["content_blocks"][0]
    assert block["metadata"]["image_url"] == "/media/case-1/police_db_evidence-1.png"
    assert block["metadata"]["image_source"]["provider"] == "image_llm"
