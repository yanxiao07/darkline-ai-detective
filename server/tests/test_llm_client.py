from langchain_core.messages import HumanMessage
import pytest

from src.agent import llm_client


class StubChatOpenAI:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def test_keyless_local_connection_builds_without_reusing_environment_secrets(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'ENV_SECRET')
    model = llm_client.build_llm_from_config({'base_url': 'http://localhost:11434/v1',
        'api_key': '', 'model': 'local-model'})
    assert model.root_client.api_key == 'not-required'


def test_build_llm_disables_qwen_thinking_for_dashscope(monkeypatch):
    captured = {}

    def build_stub(**kwargs):
        captured.update(kwargs)
        return StubChatOpenAI(**kwargs)

    monkeypatch.setattr(llm_client, "ChatOpenAI", build_stub)
    monkeypatch.setattr(
        llm_client,
        "get_llm_config",
        lambda: {
            "model": "qwen3.7-flash-2026-07-15",
            "api_key": "test-key",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "temperature": 0.5,
            "max_tokens": 1024,
        },
    )

    llm_client.build_llm()

    assert captured["extra_body"] == {"enable_thinking": False}


def test_build_llm_keeps_other_openai_compatible_models_unchanged(monkeypatch):
    captured = {}

    def build_stub(**kwargs):
        captured.update(kwargs)
        return StubChatOpenAI(**kwargs)

    monkeypatch.setattr(llm_client, "ChatOpenAI", build_stub)
    monkeypatch.setattr(
        llm_client,
        "get_llm_config",
        lambda: {
            "model": "deepseek-chat",
            "api_key": "test-key",
            "base_url": "https://api.deepseek.com/v1",
            "temperature": 0.5,
            "max_tokens": 4096,
        },
    )

    llm_client.build_llm()

    assert "extra_body" not in captured


def test_build_llm_does_not_send_dashscope_options_to_qwen_relay(monkeypatch):
    captured = {}

    def build_stub(**kwargs):
        captured.update(kwargs)
        return StubChatOpenAI(**kwargs)

    monkeypatch.setattr(llm_client, "ChatOpenAI", build_stub)
    monkeypatch.setattr(
        llm_client,
        "get_llm_config",
        lambda: {
            "model": "qwen-plus",
            "api_key": "test-key",
            "base_url": "https://relay.example.com/v1",
            "temperature": 0.5,
            "max_tokens": 4096,
        },
    )

    llm_client.build_llm()

    assert "extra_body" not in captured


def test_auto_mode_keeps_legacy_token_name_for_non_openai_endpoint():
    model = llm_client.build_llm_from_config({
        "model": "deepseek-chat",
        "api_key": "test-key",
        "base_url": "https://relay.example.com/v1",
        "temperature": 0.5,
        "max_tokens": 4096,
        "compatibility_mode": "auto",
    })

    payload = model._get_request_payload([HumanMessage(content="ping")])

    assert payload["max_tokens"] == 4096
    assert "max_completion_tokens" not in payload

    bound_payload = model._get_request_payload(
        [HumanMessage(content="ping")], max_tokens=27
    )
    assert bound_payload["max_tokens"] == 27


def test_reasoning_models_use_modern_tokens_and_omit_temperature(monkeypatch):
    captured = {}

    def build_stub(**kwargs):
        captured.update(kwargs)
        return StubChatOpenAI(**kwargs)

    monkeypatch.setattr(llm_client, "ChatOpenAI", build_stub)
    monkeypatch.setattr(
        llm_client,
        "get_llm_config",
        lambda: {
            "model": "o3-mini",
            "api_key": "test-key",
            "base_url": "https://relay.example.com/v1",
            "temperature": 0.5,
            "max_tokens": 4096,
            "compatibility_mode": "auto",
        },
    )

    llm_client.build_llm()

    assert captured["temperature"] is None
    assert captured["max_tokens"] == 4096


def test_explicit_modern_mode_can_be_used_by_a_relay():
    model = llm_client.build_llm_from_config({
        "model": "deepseek-chat",
        "api_key": "test-key",
        "base_url": "https://relay.example.com/v1",
        "temperature": 0.5,
        "max_tokens": 4096,
        "compatibility_mode": "modern",
    })

    payload = model._get_request_payload([HumanMessage(content="ping")])

    assert payload["max_completion_tokens"] == 4096
    assert "max_tokens" not in payload


@pytest.mark.parametrize(('model_name', 'url', 'expected_temperature'), [
    ('kimi-k3.1-pro', 'https://dashscope.aliyuncs.com/compatible-mode/v1', None),
    ('kimi/kimi-k3', 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1', None),
    ('kimi/kimi-k3.1-pro-highspeed', 'https://dashscope.aliyuncs.com/compatible-mode/v1', None),
    ('kimi-k2.6', 'https://dashscope.aliyuncs.com/compatible-mode/v1', 0.35),
    ('kimi-k3.1-pro', 'https://relay.example.com/dashscope.aliyuncs.com/v1', 0.35),
])
def test_dashscope_kimi_k3_uses_the_provider_sampling_default(model_name, url, expected_temperature):
    model = llm_client.build_llm_from_config({
        'model': model_name, 'api_key': 'test-key', 'base_url': url, 'temperature': 0.85,
    }, temperature=0.35)
    payload = model._get_request_payload([HumanMessage(content='ping')], max_tokens=3072)

    if expected_temperature is None:
        assert 'temperature' not in payload
    else:
        assert payload['temperature'] == expected_temperature
    assert payload['max_tokens'] == 3072
    assert 'max_completion_tokens' not in payload


@pytest.mark.parametrize(('model_name', 'url', 'extra_body', 'thinking'), [
    ('kimi-k3.1-pro', 'https://dashscope.aliyuncs.com/compatible-mode/v1', {}, False),
    ('kimi/kimi-k3.1-pro-highspeed', 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1',
     {'reasoning_effort': 'high', 'custom_option': True}, None),
    ('kimi-k3.1-pro', 'https://dashscope.aliyuncs.com/compatible-mode/v1',
     {'enable_thinking': False}, False),
    ('kimi-k3.1-pro', 'https://dashscope.aliyuncs.com/compatible-mode/v1',
     {'enable_thinking': True}, True),
    ('kimi-k3', 'https://dashscope.aliyuncs.com/compatible-mode/v1', {}, False),
    ('kimi-k3.1-pro', 'https://relay.example.com/v1', {}, None),
    ('deepseek-v4.1-flash', 'https://dashscope.aliyuncs.com/compatible-mode/v1', {}, False),
    ('deepseek-v4.1-flash-1017', 'https://ws-example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1',
     {'reasoning_effort': 'low'}, None),
    ('deepseek-v4.1-flash', 'https://relay.example.com/v1', {}, None),
])
def test_dashscope_models_reserve_token_budget_for_the_answer(model_name, url, extra_body, thinking):
    model = llm_client.build_llm_from_config({
        'model': model_name, 'api_key': 'test-key', 'base_url': url, 'extra_body': extra_body,
    })
    payload = model._get_request_payload([HumanMessage(content='ping')], max_tokens=3072)

    assert payload.get('extra_body', {}).get('enable_thinking') is thinking
    assert payload.get('extra_body', {}).get('reasoning_effort') == extra_body.get('reasoning_effort')
    assert payload['max_tokens'] == 3072
    assert all(payload.get('extra_body', {}).get(key) == value for key, value in extra_body.items())


def test_custom_extra_body_is_preserved_and_dashscope_default_is_non_thinking():
    model = llm_client.build_llm_from_config({
        "model": "qwen-plus",
        "api_key": "test-key",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "temperature": 0.5,
        "max_tokens": 4096,
        "extra_body": {"custom_option": "on"},
    })

    payload = model._get_request_payload([HumanMessage(content="ping")])

    assert payload["extra_body"] == {
        "custom_option": "on",
        "enable_thinking": False,
    }


def test_dashscope_option_is_detected_for_vendor_prefixed_qwen_model():
    model = llm_client.build_llm_from_config({
        "model": "Qwen/Qwen3-235B-A22B",
        "api_key": "test-key",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "temperature": 0.5,
        "max_tokens": 4096,
    })

    payload = model._get_request_payload([HumanMessage(content="ping")])

    assert payload["extra_body"] == {"enable_thinking": False}


def test_content_to_text_supports_openai_content_blocks():
    assert llm_client.content_to_text([
        {"type": "text", "text": "first"},
        {"type": "text", "text": "second"},
    ]) == "firstsecond"


def test_system_one_model_rejected_before_chat_client_construction(monkeypatch):
    import pytest
    from src.agent import llm_client
    def unexpected(**kwargs):
        pytest.fail("must reject before creating a chat client")
    monkeypatch.setattr(llm_client, "ChatOpenAI", unexpected)
    with pytest.raises(ValueError, match="决策"):
        llm_client.build_llm_from_config({"model": "decision-model", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1"})
