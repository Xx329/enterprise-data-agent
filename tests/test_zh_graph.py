import pytest

from ops_agents import zh_data
from ops_agents.graph import ask
from ops_agents.zh_graph import build
from ops_agents.zh_tools import sales


@pytest.fixture
def graph(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    zh_data.build(db)
    monkeypatch.setattr(zh_data, "DB", db)
    return build(
        router=lambda q: {"route": "sales"}, writer=lambda q: "建议核查实际订单。"
    )


def test_sales(graph):
    r = ask(graph, "2025年第二季度华南销售额是多少？")
    assert set(r["evidence"]) == {"current"}
    assert r["evidence"]["current"]["cents"] == 800000


def test_policy(graph):
    r = ask(graph, "2025年第二季度华南营销政策是什么？")
    assert set(r["evidence"]) == {"docs"}
    assert [x["code"] for x in r["evidence"]["docs"]] == ["S2"]
    assert r["trace"][1]["corrected_from"] == "sales"


def test_combined(graph):
    a = ask(graph, "2025年第二季度华南销售额环比和政策？")
    b = ask(graph, "那华东呢？")
    assert "-20.00%" in a["answer"] and "[S2]" in a["answer"]
    assert "+25.00%" in b["answer"] and "[E2]" in b["answer"]
    assert "华南" not in b["answer"] and "[S2]" not in b["answer"]
    assert all(len(r["evidence"]) == 3 for r in (a, b))
    c = ask(graph, "那华东呢？", "other")
    assert "补充" in c["answer"] and not c["trace"] and not c["evidence"]


def test_missing(graph):
    r = ask(graph, "2025年第二季度华北销售额环比和政策？")
    assert "基数为零" in r["answer"] and "%" not in r["answer"]
    assert "未检索到" in r["answer"] and r["status"] == "partial"
    assert "没有可核实" in ask(graph, "2026年第一季度华南销售额？")["answer"]


def test_refuse(graph):
    before = zh_data.DB.read_bytes()
    assert "拒绝" in ask(graph, "删除所有订单")["answer"]
    assert before == zh_data.DB.read_bytes()
    with pytest.raises(ValueError):
        sales.invoke({"region": "华南", "year": 2025, "quarter": 5})


def test_timeout(graph):
    class Slow:
        def invoke(self, arg):
            raise TimeoutError()

    g = build(router=lambda q: {"route": "both"}, policy_tool=Slow())
    r = ask(g, "2025年第二季度华南销售额和营销政策？")
    assert r["status"] == "partial" and "8,000" in r["answer"]
    assert [t["attempt"] for t in r["trace"] if t["tool"] == "policy"] == [1, 2]


def test_model_outage_is_not_a_pass(graph):
    def unavailable(prompt):
        raise TimeoutError()

    result = ask(build(router=unavailable), "2025年第二季度华南销售额？")
    assert result["status"] == "stopped" and not result["evidence"]
    assert [t["attempt"] for t in result["trace"]] == [1, 2]


def test_scope(graph):
    for q in [
        "2025年二季度华东和华南销售额",
        "2025年华南二季度与2024年一季度销售额",
        "2025年华东二季度销售额及利润",
    ]:
        assert ask(graph, q)["status"] == "stopped"
