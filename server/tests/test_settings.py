import asyncio
from types import SimpleNamespace

from src.models.schemas import GenerateCaseRequest
from src.routes import settings as settings_route


def test_test_connection_uses_the_shared_langchain_client(monkeypatch):
    captured = {}

    class FakeLLM:
        async def ainvoke(self, messages):
            captured["messages"] = messages
            return SimpleNamespace(content=" OK ")

    def build_stub(config, **kwargs):
        captured["config"] = config
        captured["kwargs"] = kwargs
        return FakeLLM()

    monkeypatch.setattr(settings_route, "build_llm_from_config", build_stub)
    request = settings_route.UserSettings(
        llm=settings_route.LLMSettings(
            api_key="test-key",
            base_url="https://relay.example.com/v1/chat/completions",
            model="relay-model",
            compatibility_mode="legacy",
        )
    )

    result = asyncio.run(settings_route.test_connection(request))

    assert result == {"ok": True, "reply": "OK"}
    assert captured["config"]["base_url"] == "https://relay.example.com/v1"
    assert captured["kwargs"] == {"temperature": 0, "timeout": 15, "max_retries": 0}
    assert captured["messages"][0].content == "回复OK"


def test_test_connection_preserves_edited_config_when_key_is_masked(monkeypatch):
    captured = {}

    class FakeLLM:
        async def ainvoke(self, messages):
            return SimpleNamespace(content="OK")

    def build_stub(config, **kwargs):
        captured["config"] = config
        return FakeLLM()

    monkeypatch.setattr(settings_route, "build_llm_from_config", build_stub)
    settings_route._current = settings_route.UserSettings(
        llm=settings_route.LLMSettings(
            api_key="saved-key",
            base_url="https://old.example.com/v1",
            model="old-model",
        )
    )
    request = settings_route.UserSettings(
        llm=settings_route.LLMSettings(
            api_key="__MASKED__:sav...key",
            base_url="https://old.example.com/v1/",
            model="new-model",
        )
    )

    asyncio.run(settings_route.test_connection(request))

    assert captured["config"]["api_key"] == "saved-key"
    assert captured["config"]["base_url"] == "https://old.example.com/v1"
    assert captured["config"]["model"] == "new-model"


def test_read_settings_masks_the_pexels_api_key(monkeypatch):
    monkeypatch.setattr(
        settings_route,
        "_current",
        settings_route.UserSettings(
            pexels=settings_route.PexelsSettings(enabled=True, api_key="pexels-secret-key")
        ),
    )

    result = asyncio.run(settings_route.read_settings())

    assert result["pexels"] == {"enabled": True, "api_key": "__MASKED__:pex...key"}


def test_test_pexels_connection_uses_the_supplied_or_saved_key(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"photos": [{"id": 1}]}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def get(self, url, **kwargs):
            captured["url"] = url
            captured["headers"] = kwargs["headers"]
            return FakeResponse()

    monkeypatch.setattr(settings_route.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    request = settings_route.UserSettings(
        pexels=settings_route.PexelsSettings(enabled=True, api_key="test-key")
    )

    result = asyncio.run(settings_route.test_pexels_connection(request))

    assert result == {"ok": True, "error": None}
    assert captured["url"] == "https://api.pexels.com/v1/search"
    assert captured["headers"] == {"Authorization": "test-key"}


def test_image_key_cannot_follow_a_changed_endpoint(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    saved = settings_route.UserSettings(image_llm=settings_route.ImageLLMSettings(
        base_url="https://old.example", api_key="abc"))
    monkeypatch.setattr(settings_route, "_current", saved)
    monkeypatch.setattr(settings_route, "SETTINGS_FILE", tmp_path / "settings.json")
    assert asyncio.run(settings_route.read_settings())["image_llm"]["api_key"] != "abc"
    for key in ("", "__MASKED__:"):
        req = saved.model_copy(deep=True)
        req.image_llm.base_url = "https://new.example"
        req.image_llm.api_key = key
        with pytest.raises(HTTPException):
            asyncio.run(settings_route.update_settings(req))


def test_image_connection_rejects_masked_key_before_http(monkeypatch):
    import pytest
    from fastapi import HTTPException
    saved = settings_route.UserSettings(image_llm=settings_route.ImageLLMSettings(
        base_url="https://old.example", api_key="secret"))
    monkeypatch.setattr(settings_route, "_current", saved)
    req = saved.model_copy(deep=True)
    req.image_llm.base_url = "https://new.example"
    req.image_llm.api_key = "__MASKED__:"
    with pytest.raises(HTTPException) as failure:
        asyncio.run(settings_route.test_image_connection(req))
    assert failure.value.status_code == 400
