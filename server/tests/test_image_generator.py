import asyncio
import base64
from pathlib import Path

from src.agent import image_generator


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

    url = asyncio.run(image_generator.generate_image(
        {
            "enabled": True,
            "api_key": "test-key",
            "base_url": "https://images.example/v1",
            "model": "test-image-model",
        },
        "portrait",
        image_path,
    ))

    assert url == "/media/case-1/portrait.png"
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
