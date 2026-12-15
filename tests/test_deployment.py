from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import yaml

from ops_agents import search, vector_store
from ops_agents.graph import ask
from ops_agents.zh_graph import build

ROOT = Path(__file__).parents[1]


def test_compose_assets():
    base = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    extra = yaml.safe_load((ROOT / "compose.storage.yaml").read_text())["services"]
    assert base["web"]["ports"] == ["127.0.0.1:8765:8765"]
    assert set(extra) == {"redis", "web", "mysql", "importer"}
    for svc in (base["catalog"], extra["redis"], extra["mysql"], extra["importer"]):
        assert "ports" not in svc
    assert all("ROOT_PASSWORD" not in k for k in extra["web"]["environment"])
    assert (ROOT / "scripts/reader.sh").stat().st_mode & 0o111


def test_multi_doc_single_generation():
    writer = MagicMock(return_value="建议核查订单。")

    class Stub:
        def invoke(self, args):
            return [
                {
                    "code": c,
                    "region": "华南",
                    "start": "2025-01-01",
                    "end": end,
                    "text": c,
                }
                for c, end in [
                    ("A", "2025-04-01"),
                    ("B", "2025-06-30"),
                    ("OLD", "2025-03-31"),
                ]
            ]

    graph = build(router=lambda q: {"route": "both"}, writer=writer, policy_tool=Stub())
    r = ask(graph, "2025年第二季度华南销售额环比及营销政策")
    assert "OLD" not in r["answer"] and "[B]" in r["answer"]
    writer.assert_called_once()


def test_vector_lookup(monkeypatch):
    docs = [{"text": "销售优惠券"}, {"text": "会员生日"}]
    db = MagicMock()
    db.has_collection.return_value = False
    db.search.return_value = [
        [{"id": 1, "distance": 0.96}, {"id": 0, "distance": 0.21}]
    ]
    monkeypatch.setattr(vector_store, "client", lambda: db)
    monkeypatch.setattr(search, "embed", lambda texts: np.ones((len(texts), 1024)))
    monkeypatch.setattr(vector_store, "embed", search.embed)
    assert search.retrieve(docs, "生日", "milvus", strict=True)[0]["text"] == "会员生日"
    db.insert.assert_called_once()


def test_rerank_schema(monkeypatch):
    fake = MagicMock()
    fake.json.return_value = [{"index": 1, "score": 0.95}, {"index": 0, "score": 0.23}]
    monkeypatch.setenv("RERANK_URL", "http://localhost")
    monkeypatch.setattr(search.httpx, "post", lambda *a, **k: fake)
    assert (
        search.rerank("销售", [{"text": "礼品"}, {"text": "订单"}])[0]["text"] == "订单"
    )
