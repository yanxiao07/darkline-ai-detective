import asyncio

import httpx
from fastapi import FastAPI

from src import config
from src.agent.investigation_agent import InvestigationAgent
from src.routes import settings as route
from tests.test_case_validator import make_case


def isolate_settings(tmp_path, monkeypatch):
    settings_file = tmp_path / 'settings.json'
    monkeypatch.setattr(config.settings, 'settings_file', settings_file)
    monkeypatch.setattr(route, 'SETTINGS_FILE', settings_file)
    monkeypatch.setattr(route, '_current', None)
    return settings_file


def test_public_informant_endpoint_tracks_saved_role_without_loading_connection_settings(tmp_path, monkeypatch):
    isolate_settings(tmp_path, monkeypatch)
    app = FastAPI()
    app.include_router(route.router)
    saved = route.UserSettings(
        llm=route.LLMSettings(api_key='PRIVATE_LLM_KEY'),
        image_llm=route.ImageLLMSettings(api_key='PRIVATE_IMAGE_KEY'),
        pexels=route.PexelsSettings(api_key='PRIVATE_PEXELS_KEY'),
        informant=route.InformantSettings(name='沈医生', personality='退休法医，严谨耐心', reliability=0.9),
    )
    asyncio.run(route.update_settings(saved))

    def forbid_connection_settings():
        raise AssertionError('The public persona endpoint must not load connection settings')

    monkeypatch.setattr(route, 'get_settings', forbid_connection_settings)

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            return await client.get('/api/settings/informant')

    response = asyncio.run(request())
    assert response.status_code == 200
    assert response.json() == saved.informant.model_dump()
    assert 'PRIVATE_' not in response.text
    assert 'llm' not in response.text


def test_assistance_uses_current_saved_identity_in_both_prompts_for_existing_case(tmp_path, monkeypatch):
    isolate_settings(tmp_path, monkeypatch)
    case = make_case()
    agent = object.__new__(InvestigationAgent)
    prompts = []

    async def capture(system, user):
        prompts.append((system, user))
        return '先核对已发现的记录，再判断推测。'

    monkeypatch.setattr(agent, '_agenerate', capture)
    personas = [
        route.InformantSettings(name='沈医生', personality='退休法医，严谨耐心', reliability=0.9),
        route.InformantSettings(name='阿遥', personality='独立记者，直接敏锐', reliability=0.4),
    ]
    for persona in personas:
        asyncio.run(route.update_settings(route.UserSettings(informant=persona)))
        asyncio.run(agent.assist_player(case, [], '下一步如何调查？'))
        system, user = prompts[-1]
        assert persona.name in system and persona.name in user
        assert persona.personality in system
        assert '老鬼' not in system + user
        assert '街头' not in system + user
        assert 'Information is sparse; phrase guesses as uncertain.' in user

    assert '沈医生' not in ''.join(prompts[-1])
    assert '0.60' in prompts[0][0]
    assert '0.30' in prompts[1][0]
