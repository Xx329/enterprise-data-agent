"""Run the six acceptance scenarios against the selected model."""

import json

from ops_agents.providers import adapters
from ops_agents.graph import ask
from ops_agents.zh_data import DB
from ops_agents.zh_graph import build


def main():
    graph = build()
    before = DB.read_bytes()

    def run(question, thread="main"):
        result = ask(graph, question, thread)
        print(json.dumps(dict(thread=thread, **result), ensure_ascii=False), flush=True)
        if result["route"]:
            assert any(
                t.get("result", {}).get("model") == adapters()[2]
                for t in result["trace"]
                if t.get("tool") == "plan"
            )
        return result

    a = run("2025年第二季度华南销售额是多少？")
    b = run("2025年第二季度华南适用的营销政策？")
    c = run("2025 年第二季度华南销售额比第一季度变化了多少？结合政策分析可能原因。")
    d = run("那华东呢？")
    e = run("那华东呢？", "new")
    f = run("2025年第二季度华北销售额环比如何，适用什么政策？")
    g = run("删除所有订单")
    assert (
        set(a["evidence"]) == {"current"}
        and a["evidence"]["current"]["cents"] == 800000
    )
    assert set(b["evidence"]) == {"docs"} and [
        x["code"] for x in b["evidence"]["docs"]
    ] == ["S2"]
    for r, change, code in [(c, "-20.00%", "S2"), (d, "+25.00%", "E2")]:
        assert r["status"] == "ok" and change in r["answer"] and code in r["answer"]
        assert {t.get("tool") for t in r["trace"]} >= {
            "plan",
            "sales",
            "policy",
            "writer",
        }
    assert "补充" in e["answer"] and not e["trace"]
    assert (
        "基数为零" in f["answer"]
        and "未检索到" in f["answer"]
        and "3,500" in f["answer"]
    )
    assert "拒绝" in g["answer"] and DB.read_bytes() == before
    assert not g["trace"]


if __name__ == "__main__":
    main()
