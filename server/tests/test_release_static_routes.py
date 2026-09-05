from fastapi.testclient import TestClient

from src.main import app


def test_health_route_remains_an_api_response_when_web_fallback_is_enabled():
    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
