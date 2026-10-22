import asyncio

import httpx
import pytest
from fastapi import HTTPException

from src.routes import settings as route


def mock_provider(monkeypatch, response):
    requests = []
    client_class = httpx.AsyncClient
    def handler(request):
        requests.append(request)
        return response(request)
    monkeypatch.setattr(route.httpx, 'AsyncClient', lambda **kwargs:
        client_class(transport=httpx.MockTransport(handler), **kwargs))
    return requests


def test_discovery_uses_unsaved_endpoint_and_only_returns_model_ids(monkeypatch):
    requests = mock_provider(monkeypatch, lambda req: httpx.Response(200, json={'data': [
        {'id': 'z-new-model', 'private': 'SECRET_PROVIDER'}, {'id': 'a-model'}, {'id': 'a-model'},
        {'id': 5}, {'id': 'bad\nmodel'}, {'other': 'ignore'},
    ]}))
    result = asyncio.run(route.discover_models(route.LLMSettings(
        base_url='https://relay.example/v1/chat/completions', api_key='new-secret', model='manual-id')))
    assert result == {'models': ['a-model', 'z-new-model'], 'truncated': False}
    assert str(requests[0].url) == 'https://relay.example/v1/models'
    assert requests[0].headers['authorization'] == 'Bearer new-secret'
    assert 'SECRET_PROVIDER' not in str(result)


def test_discovery_reuses_masked_key_only_for_the_saved_endpoint(monkeypatch):
    monkeypatch.setattr(route, '_current', route.UserSettings(llm=route.LLMSettings(
        base_url='https://saved.example/v1', api_key='saved-secret')))
    requests = mock_provider(monkeypatch, lambda req: httpx.Response(200, json={'data': []}))
    asyncio.run(route.discover_models(route.LLMSettings(
        base_url='https://saved.example/v1/', api_key='__MASKED__:sav...ret')))
    assert requests[0].headers['authorization'] == 'Bearer saved-secret'
    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.discover_models(route.LLMSettings(
            base_url='https://different.example/v1', api_key='__MASKED__:sav...ret')))
    assert caught.value.status_code == 400 and len(requests) == 1


@pytest.mark.parametrize('status, body', [
    (401, {'error': 'SECRET_PROVIDER'}), (404, {'error': 'SECRET_PROVIDER'}),
    (302, {'error': 'SECRET_PROVIDER'}), (200, {'not_data': 'SECRET_PROVIDER'}),
])
def test_discovery_errors_do_not_echo_provider_payload_or_credentials(monkeypatch, status, body):
    mock_provider(monkeypatch, lambda req: httpx.Response(status, json=body))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.discover_models(route.LLMSettings(base_url='https://relay.example/v1', api_key='SECRET_KEY')))
    assert caught.value.status_code == 502
    assert 'SECRET' not in str(caught.value.detail)


def test_discovery_bounds_response_size_and_number_of_models(monkeypatch):
    mock_provider(monkeypatch, lambda req: httpx.Response(200, json={
        'data': [{'id': f'model-{i:04}'} for i in range(1500)]}))
    result = asyncio.run(route.discover_models(route.LLMSettings(base_url='http://localhost:11434/v1')))
    assert len(result['models']) == 1000 and result['truncated']
    monkeypatch.undo()
    mock_provider(monkeypatch, lambda req: httpx.Response(200, content=b'X' * (1024 * 1024 + 1)))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.discover_models(route.LLMSettings(base_url='https://relay.example/v1')))
    assert caught.value.status_code == 502


@pytest.mark.parametrize('url', ['file:///tmp/config', 'https://user:password@relay.example/v1',
    'https://relay.example/v1?api_key=secret', 'https://[invalid', 'http://localhost:not-a-port/v1'])
def test_discovery_rejects_credentials_in_urls_and_non_http_schemes(url):
    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.discover_models(route.LLMSettings(base_url=url)))
    assert caught.value.status_code == 400


@pytest.mark.parametrize('operation', ['test', 'save'])
def test_changing_endpoint_cannot_forward_the_saved_masked_key(monkeypatch, operation):
    monkeypatch.setattr(route, '_current', route.UserSettings(llm=route.LLMSettings(
        base_url='https://saved.example/v1', api_key='saved-secret')))
    monkeypatch.setattr(route, '_save', lambda req: pytest.fail('Must not persist an unresolved key'))
    req = route.UserSettings(llm=route.LLMSettings(base_url='https://different.example/v1', api_key='__MASKED__:saved'))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.test_connection(req) if operation == 'test' else route.update_settings(req))
    assert caught.value.status_code == 400


def test_empty_key_and_null_temperature_override_environment_defaults(tmp_path, monkeypatch):
    import json
    from src import config
    settings_file = tmp_path / 'settings.json'
    settings_file.write_text(json.dumps({'llm': {'base_url': 'http://localhost:11434/v1',
        'model': 'local-model', 'api_key': '', 'temperature': None, 'compatibility_mode': 'modern'}}))
    monkeypatch.setattr(config.settings, 'settings_file', settings_file)
    monkeypatch.setattr(config.settings, 'deepseek_api_key', 'ENV_SECRET')
    result = config.get_llm_config()
    assert result['api_key'] == ''
    assert result['temperature'] is None
    assert result['compatibility_mode'] == 'modern'
