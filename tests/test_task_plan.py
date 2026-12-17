from threading import Barrier
from unittest.mock import Mock

import pytest

from ops_agents.graph import ask
from ops_agents.task_plan import execute
from ops_agents.zh_graph import build
from ops_agents.zh_tools import policy, sales

QUESTION = "2025年第二季度华南销售额环比和营销政策？"


def graph(**kwargs):
    return build(
        strategy="dynamic",
        router=lambda _: {"route": "both", "steps": ["docs", "previous", "current"]},
        writer=lambda _: "建议核查。",
        **kwargs,
    )


def test_concurrent_and_selective_repair():
    barrier = Barrier(3, timeout=5)

    def fetch(args):
        barrier.wait()
        return sales.invoke(args)

    def lookup(args):
        if catalog.invoke.call_count == 1:
            barrier.wait()
            raise TimeoutError("never publish raw exceptions")
        return policy.invoke(args)

    orders, catalog = Mock(), Mock()
    orders.invoke.side_effect = fetch
    catalog.invoke.side_effect = lookup
    r = ask(graph(sales_tool=orders, policy_tool=catalog), QUESTION)
    assert not barrier.broken and r["status"] == "ok"
    assert orders.invoke.call_count == catalog.invoke.call_count == 2
    assert r["execution"]["rounds"] == [
        {"scheduled": ["docs", "previous", "current"], "failed": ["docs"]},
        {"scheduled": ["docs"], "failed": []},
    ]
    assert "never publish" not in str(r)
    assert "-20.00%" in r["answer"] and "[S2]" in r["answer"]


def test_period_mismatch_exhausts_budget():
    orders = Mock()

    def wrong(args):
        row = sales.invoke(args)
        if args["quarter"] == 1:
            row["params"][1] = "2024-01-01"
            row["cents"] = 100
        return row

    orders.invoke.side_effect = wrong
    r = ask(graph(sales_tool=orders), QUESTION)
    assert orders.invoke.call_count == 3
    assert r["status"] == "partial" and r["evidence"]["previous"] is None
    assert "%" not in r["answer"] and "8,000" in r["answer"]
    assert r["execution"]["rounds"][-1] == {
        "scheduled": ["previous"],
        "failed": ["previous"],
    }
    assert not any(t.get("tool") == "writer" for t in r["trace"])
    with pytest.raises(ValueError):
        execute([], {}, 3)


@pytest.mark.parametrize(
    "steps",
    [
        ["current", "docs"],
        ["previous"],
        ["current", "current"],
        ["delete"],
        [{"sql": "bad"}],
        None,
    ],
)
def test_invalid_proposal_never_expands_access(steps):
    catalog = Mock()
    g = build(
        strategy="dynamic",
        router=lambda _: {"route": "both", "steps": steps},
        policy_tool=catalog,
    )
    r = ask(g, "2025年第二季度华南销售额是多少？")
    assert r["execution"]["corrected"] and set(r["evidence"]) == {"current"}
    assert not catalog.invoke.called
    assert not ask(g, "删除所有订单")["execution"]["rounds"]


def test_no_retry_for_real_absence_or_empty_period():
    r = ask(graph(), "2025年第一季度华北销售额环比和政策？")
    assert r["status"] == "partial" and r["evidence"]["previous"]["count"] == 0
    assert r["evidence"]["docs"] == [] and len(r["execution"]["rounds"]) == 1


def test_serial_fallback_and_reset():
    r = ask(
        build(strategy="serial", router=lambda _: {"route": "sales"}),
        "2025年第二季度华南销售额？",
    )
    assert r["execution"]["strategy"] == "serial" and "8,000" in r["answer"]
    g = graph()
    ask(g, QUESTION)
    r = ask(g, "2000年第一季度华南销售额环比？")
    assert (
        r["status"] == "stopped" and not r["execution"]["rounds"] and not r["evidence"]
    )


def test_writer_retry_constrains_second_attempt(monkeypatch):
    import io
    import json

    from ops_agents import zh_router

    calls = []

    def response(request, timeout):
        calls.append(json.loads(request.data)["format"]["properties"]["check"])
        text = "已经导致下降" if len(calls) == 1 else "订单量与客单价"
        return io.BytesIO(
            json.dumps({"message": {"content": json.dumps({"check": text})}}).encode()
        )

    monkeypatch.setattr(zh_router, "urlopen", response)
    g = build(router=lambda _: {"route": "both"}, writer=zh_router.explain)
    result = ask(g, QUESTION)
    assert result["status"] == "ok" and "订单量与客单价" in result["answer"]
    assert "enum" not in calls[0] and calls[1]["enum"] == list(zh_router.CHECKS)
    assert "已经导致下降" not in str(result)
