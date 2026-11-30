from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from app.application.model_health import ModelHealth, ModelProbe
from app.container import model_health
from app.infrastructure.providers.model_health import active_probes, heygen, text_access
from app.infrastructure.providers.text.astra_script import AstraCli
from app.infrastructure.providers.text.claude_script import ClaudeCodeCli
from app.main import app
from app.presentation.http.dependencies import current_user
from fastapi.testclient import TestClient


def test_shared_report_isolates_failures_and_requires_session():
    calls = []

    def broken():
        calls.append(1)
        raise ValueError("private upstream data")

    service = ModelHealth(
        lambda: [
            ModelProbe("A", "script", broken),
            ModelProbe("B", "voice", lambda: "available"),
        ]
    )
    with ThreadPoolExecutor(4) as workers:
        reports = list(workers.map(lambda _: service.report(), range(4)))
    assert reports == [reports[0]] * 4
    assert len(calls) == 1
    client = TestClient(app)
    app.dependency_overrides[model_health] = lambda: service
    try:
        assert client.get("/api/v1/model-health").status_code == 401
        app.dependency_overrides[current_user] = lambda: object()
        response = client.get("/api/v1/model-health")
        assert response.status_code == 200
        assert response.json()["models"] == [
            {"model": "A", "purpose": "script", "status": "unavailable"},
            {"model": "B", "purpose": "voice", "status": "available"},
        ]
        assert "private upstream data" not in response.text
    finally:
        del app.dependency_overrides[model_health]
        app.dependency_overrides.pop(current_user, None)


def test_active_models_follow_configuration():
    default = [probe.model for probe in active_probes({}, AstraCli.model, False)]
    assert len(default) == len(set(default)) == 7
    alternate = {probe.model for probe in active_probes({}, ClaudeCodeCli.model, True)}
    assert alternate == {*default, ClaudeCodeCli.model, "anthropic/claude-opus-5.5"}
    assert text_access(None) == "unconfigured"


@pytest.mark.parametrize(
    ("code", "param", "status"),
    [
        (400, "video", "available"),
        (400, "mode", "unavailable"),
        (401, "video", "unavailable"),
        (500, "video", "unavailable"),
    ],
)
def test_heygen_only_accepts_expected_missing_media(monkeypatch, code, param, status):
    def post(url, *, headers, json, timeout):
        assert url.endswith("/v3/lipsyncs") and json == {"mode": "precision"}
        return httpx.Response(
            code, json={"error": {"code": "invalid_parameter", "param": param}}
        )

    monkeypatch.setenv("HEYGEN_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", post)
    assert heygen("lipsyncs", {"mode": "precision"}, "video") == status
