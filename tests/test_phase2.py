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
            "status": "PRIVATE",
            "trace": [
                {
                    "elapsed_ms": "PRIVATE",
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
        return {"Authorization": "Bearer " + token}, "eda:" + api.session_key(token)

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
        with monkeypatch.context() as m:
            m.setattr(api, "DATA", api.DATA / "scale")
            assert c.get("/api/history", headers=a).status_code == 401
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


def test_dataset_sessions(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "STORE", tmp_path / "session.db")
    monkeypatch.setattr(api, "sessions", lambda: None)
    client = TestClient(api.app)

    def login():
        return {
            "Authorization": "Bearer "
            + client.post("/api/session", json={}).json()["token"]
        }

    first = login()
    with monkeypatch.context() as m:
        m.setattr(api, "DATA", tmp_path / "scale")
        assert client.get("/api/history", headers=first).status_code == 401
        second = login()
        assert client.get("/api/history", headers=second).status_code == 200
    assert client.get("/api/history", headers=second).status_code == 401
    assert client.get("/api/history", headers=first).status_code == 200


def test_rerank_failure_boundaries(monkeypatch):
    items = [{"text": "生日会员优惠"}]
    scorer = MagicMock()
    monkeypatch.setattr(search, "rerank", scorer)
    monkeypatch.setattr(
        search, "embed", MagicMock(side_effect=httpx.ConnectError("offline"))
    )
    assert search.retrieve(items, "生日", "rerank")[0]["method"] == "hybrid"
    scorer.assert_not_called()
    with pytest.raises(httpx.ConnectError):
        search.retrieve(items, "生日", "rerank", strict=True)


@pytest.mark.parametrize(
    "bad",
    [None, [], [{"index": 0, "score": float("nan")}], [{"index": False, "score": 1}]],
)
def test_invalid_rerank(monkeypatch, bad):
    monkeypatch.setenv("RERANK_URL", "http://localhost/rerank")
    response = MagicMock()
    response.json.return_value = bad
    monkeypatch.setattr(search.httpx, "post", lambda *a, **kw: response)
    with pytest.raises(ValueError):
        search.rerank("生日", [{"text": "会员生日"}])


def test_pair_endpoint(monkeypatch):
    from types import SimpleNamespace

    import numpy as np

    from ops_agents import rerank_service

    tokenizer, model = MagicMock(), MagicMock()
    tokenizer.encode_batch.return_value = [
        SimpleNamespace(ids=[1, 2]),
        SimpleNamespace(ids=[3, 4]),
    ]
    model.get_inputs.return_value = [SimpleNamespace(name="input_ids")]
    model.run.return_value = [np.asarray([[-2.0], [2.0]])]
    monkeypatch.setenv("RERANK_DIR", ".")
    monkeypatch.setattr(rerank_service, "load_model", lambda folder: (tokenizer, model))
    with TestClient(rerank_service.app) as client:
        body = {"query": "折扣", "texts": ["礼物", "优惠"]}
        response = client.post("/rerank", json=body).json()
        assert [r["index"] for r in response] == [0, 1]
        assert 0 < response[0]["score"] < 0.5 < response[1]["score"] < 1
        tokenizer.encode_batch.assert_called_once_with(
            [("折扣", "礼物"), ("折扣", "优惠")]
        )
        assert (
            client.post("/rerank", json={**body, "texts": ["a"] * 9}).status_code == 422
        )
        assert model.run.call_count == 1


def test_invalid_storage_settings(monkeypatch):
    from ops_agents.zh_data import dataset_root

    monkeypatch.setenv("ZH_DATASET", "scle")
    with pytest.raises(ValueError, match="ZH_DATASET"):
        dataset_root()
    monkeypatch.setenv("ZH_ORDERS", "mysl")
    with pytest.raises(ValueError, match="ZH_ORDERS"):
        sales.invoke({"region": "华北", "year": 2025, "quarter": 1})


def test_milvus_lite_index(monkeypatch, tmp_path):
    import numpy as np

    from ops_agents import vector_store

    pytest.importorskip("milvus_lite")
    pytest.importorskip("pymilvus")
    monkeypatch.setenv("ZH_MILVUS_URI", str(tmp_path / "policies.db"))
    vectors = MagicMock(return_value=np.eye(2, 1024))
    monkeypatch.setattr(vector_store, "embed", vectors)
    docs = [{"text": "会员生日"}, {"text": "修改地址"}]
    vector_store.client.cache_clear()
    db = vector_store.client()
    try:
        for i in range(2):
            if i:
                db.release_collection(collection_name=db.list_collections()[0])
            scores = vector_store.milvus_scores(docs, np.eye(2, 1024)[i])
            np.testing.assert_allclose(scores, np.eye(2)[i], atol=1e-6)
        vectors.assert_called_once()
    finally:
        db.close()
        vector_store.client.cache_clear()


def test_standalone_bm25():
    items = [{"text": t} for t in ("运费险", "会员生日", "修改地址")]
    assert not search.retrieve(items, "险", "char")
    result = search.retrieve(items, "险", "bm25")
    assert [r["text"] for r in result] == ["运费险"]
    assert result[0]["method"] == "bm25"
    assert not search.retrieve(items, "发票", "bm25")
