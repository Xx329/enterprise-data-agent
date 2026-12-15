import hashlib
import os
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from ops_agents import api, backends, search, telemetry
from ops_agents.fixtures import generate
from ops_agents.zh_data import records
from ops_agents.zh_graph import build
from ops_agents.zh_tools import sales


def test_seeds(tmp_path):
    generate(tmp_path, 200)
    orders = records("orders.csv", tmp_path)
    generate(tmp_path, 200)
    assert records("orders.csv", tmp_path) == orders
    assert len(records("policies.csv", tmp_path)) == 288


def test_fallback(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(search, "embed", fail)
    items = [{"text": "会员生日礼品"}, {"text": "退货退款"}]
    assert search.retrieve(items, "会员生日", "bge")[0]["method"] == "hybrid"
    with pytest.raises(httpx.ConnectError):
        search.retrieve(items, "会员生日", "bge", strict=True)
    assert not search.retrieve(items, "开具发票", "char")


def test_mysql_params(monkeypatch):
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (1, 12345)
    monkeypatch.setenv("ZH_ORDERS", "mysql")
    monkeypatch.setattr(backends, "mysql", lambda: conn)
    row = sales.invoke({"region": "华东", "year": 2025, "quarter": 4})
    assert row["params"] == ["华东", "2025-10-01", "2026-01-01"]
    assert row["cents"] == 12345 and row["sql"].count("%s") == 3
    cur = conn.cursor.return_value.__enter__.return_value
    assert cur.execute.call_args_list[0].args == ("START TRANSACTION READ ONLY",)
    assert cur.execute.call_args_list[1].args == (row["sql"], tuple(row["params"]))


def test_trace_allowlist(monkeypatch):
    import langfuse

    client = MagicMock()
    monkeypatch.setenv("ZH_TRACE", "1")
    monkeypatch.setattr(langfuse, "get_client", lambda: client)
    telemetry.publish(
        {
            "status": "ok",
            "trace": [
                {
                    "tool": "plan",
                    "args": "PRIVATE",
                    "result": "PRIVATE",
                    "usage": {"total_tokens": 4, "raw": "PRIVATE"},
                }
            ],
        }
    )
    assert "PRIVATE" not in str(client.mock_calls) and "total_tokens" in str(
        client.mock_calls
    )


@pytest.mark.skipif(not os.getenv("TEST_REDIS_URL"), reason="needs isolated Redis")
def test_live_redis(monkeypatch):
    monkeypatch.setenv("ZH_REDIS_URL", os.environ["TEST_REDIS_URL"])
    backends.sessions.cache_clear()
    cache = backends.sessions()
    monkeypatch.setattr(
        api, "workflow", lambda: build(router=lambda q: {"route": "sales"})
    )
    c = TestClient(api.app)

    def login():
        token = c.post("/api/session", json={}).json()["token"]
        return {"Authorization": "Bearer " + token}, "eda:" + hashlib.sha256(
            token.encode()
        ).hexdigest()

    a, key = login()
    b, other = login()
    try:
        assert 86390 < cache.ttl(key) <= 86400
        r = c.post(
            "/api/ask", headers=a, json={"question": "2025年第二季度华南销售额？"}
        )
        assert "8,000" in r.json()["answer"]
        assert c.get("/api/history", headers=b).json()["turns"] == []
        assert len(c.get("/api/history", headers=a).json()["turns"]) == 1
        cache.expire(key, 0)
        assert c.get("/api/history", headers=a).status_code == 401
    finally:
        cache.delete(key, other)
        backends.sessions.cache_clear()


def test_in_memory_langfuse_export(monkeypatch):
    import langfuse
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )

    exporter = InMemorySpanExporter()
    sdk = langfuse.Langfuse(
        public_key="fixture-local",
        secret_key="fixture-local",
        tracer_provider=TracerProvider(),
        span_exporter=exporter,
        base_url="http://127.0.0.1:1",
    )
    monkeypatch.setenv("ZH_TRACE", "1")
    monkeypatch.setattr(langfuse, "get_client", lambda: sdk)
    telemetry.publish(
        {
            "status": "ok",
            "trace": [
                {"tool": "policy", "result": "PRIVATE_USER_DATA", "elapsed_ms": 22}
            ],
        }
    )
    sdk.flush()
    spans = exporter.get_finished_spans()
    assert {s.name for s in spans} == {"zh.ask", "policy"}
    assert len({s.context.trace_id for s in spans}) == 1
    assert "PRIVATE_USER_DATA" not in str([s.attributes for s in spans])
    sdk.shutdown()
