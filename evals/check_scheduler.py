"""Controlled overlap experiment with real demo tools and injected I/O delay."""

import json
import os
from statistics import median
from threading import Lock
from time import perf_counter, sleep

from ops_agents.graph import ask
from ops_agents.zh_data import DATA
from ops_agents.zh_graph import build
from ops_agents.zh_tools import policy, sales

DELAY = 0.05
QUESTION = "2025年第二季度华南销售额环比和营销政策？"


def trial(strategy, failures):
    lock = Lock()
    active = peak = 0
    counts = {"current": 0, "previous": 0, "docs": 0}

    class Probe:
        def invoke(self, args):
            nonlocal active, peak
            key = (
                "docs"
                if "query" in args
                else "current"
                if args["quarter"] == 2
                else "previous"
            )
            with lock:
                counts[key] += 1
                active += 1
                peak = max(peak, active)
            try:
                sleep(DELAY)
                if key == "docs" and counts[key] <= failures:
                    raise TimeoutError()
                return (policy if key == "docs" else sales).invoke(args)
            finally:
                with lock:
                    active -= 1

    graph = build(
        strategy=strategy,
        router=lambda _: {"route": "both", "steps": ["current", "previous", "docs"]},
        sales_tool=Probe(),
        policy_tool=Probe(),
        writer=lambda _: "建议核查订单。",
    )
    start = perf_counter()
    result = ask(graph, QUESTION)
    ms = (perf_counter() - start) * 1000
    assert peak == (1 if strategy == "serial" else 3)
    assert counts == {"current": 1, "previous": 1, "docs": min(2, 1 + failures)}
    assert "-20.00%" in result["answer"]
    assert result["status"] == ("partial" if failures >= 2 else "ok")
    assert ("[S2]" in result["answer"]) == (failures < 2)
    return {
        "ms": round(ms, 2),
        "peak": peak,
        "calls": counts,
        "status": result["status"],
        "rounds": result["execution"]["rounds"],
    }


def main():
    if (
        DATA.name != "zh"
        or os.getenv("ZH_ORDERS", "sqlite") != "sqlite"
        or os.getenv("ZH_SEARCH", "char") != "char"
    ):
        raise ValueError("Use demo, sqlite and char")
    samples = {"serial": [], "dynamic": []}
    for i in range(10):
        for strategy in list(samples) if i % 2 == 0 else reversed(samples):
            samples[strategy].append(trial(strategy, 0)["ms"])
    print(
        json.dumps(
            {
                "delay_ms": DELAY * 1000,
                "samples_ms": samples,
                "median_ms": {k: median(v) for k, v in samples.items()},
                "scenarios": {k: [trial(k, n) for n in range(3)] for k in samples},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
