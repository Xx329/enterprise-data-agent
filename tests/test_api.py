import httpx
import pytest
from fastapi.testclient import TestClient

from ops_agents import api
from ops_agents.zh_graph import build


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "STORE", tmp_path / "sessions.db")
    monkeypatch.setattr(
        api,
        "workflow",
        lambda: build(
            router=lambda q: {"route": "both"}, writer=lambda x: "建议核查订单。"
        ),
    )
    return TestClient(api.app)


def login(c):
    return {
        "Authorization": "Bearer " + c.post("/api/session", json={}).json()["token"]
    }


def test_isolation(client):
    a, b = login(client), login(client)

    def ask(auth, q):
        return client.post("/api/ask", json={"question": q}, headers=auth).json()

    assert "8,000" in ask(a, "2025年第二季度华南销售额环比和政策")["answer"]
    assert "补充" in ask(b, "那华东呢？")["answer"]
    assert "15,000" in ask(a, "那华东呢？")["answer"]
    assert len(TestClient(api.app).get("/api/history", headers=a).json()["turns"]) == 2
    assert client.get("/api/history").status_code == 401


def test_params(client):
    assert (
        client.post(
            "/api/ask", json={"question": "  "}, headers=login(client)
        ).status_code
        == 422
    )
    c = TestClient(api.catalog)
    args = {"region": "华东", "year": 2025, "quarter": 2, "query": "营销政策"}
    assert c.post("/search", json=args).json()[0]["code"] == "E2"
    assert c.post("/search", json=dict(args, quarter=8)).status_code == 422


def test_timeout(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(api.httpx, "post", fail)
    with pytest.raises(RuntimeError):
        api.PolicyClient().invoke({})


def test_provider_errors(monkeypatch):
    from ops_agents import providers

    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401))
    with pytest.raises(RuntimeError, match="HTTP 401"):
        providers.plan("test")


def test_auth_stops_without_retry(monkeypatch):
    from ops_agents import providers
    from ops_agents.zh_graph import attempt

    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401))
    trace = []
    assert attempt(providers.plan, "test", "plan", trace) is None
    assert len(trace) == 1 and trace[0]["status"] == 401
    assert "fixture" not in str(trace)
