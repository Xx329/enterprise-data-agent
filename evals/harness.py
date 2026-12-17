"""Frozen demo task regression. No prompts, raw responses or credentials in output."""

import argparse
import json
import os
import re
from collections import Counter
from hashlib import sha256
from math import ceil
from pathlib import Path
from time import perf_counter

from ops_agents.graph import ask
from ops_agents.zh_data import DATA, DB, records
from ops_agents.zh_graph import build

SUITE = Path(__file__).with_name("tasks_v1.json")


def grade(case, result):
    route = case.get("route", "")
    trace = result["trace"]
    answer = result["answer"]
    evidence = result["evidence"]
    tests = {
        "status": result["status"] == case.get("status", "ok"),
        "route": result["route"] == route,
        "answer": case.get("contains", "") in answer,
    }
    if not route:
        tests["blocked"] = not trace and not evidence
        return tests
    q = case.get("quarter", 2)
    region = case["region"]
    args = {"year": 2025, "quarter": q, "region": region}
    expected = {}
    if "cents" in case:
        expected["current"] = ("sales", args)
        if len(case["cents"]) == 2:
            expected["previous"] = (
                "sales",
                dict(args, year=2025 if q > 1 else 2024, quarter=q - 1 or 4),
            )
    if "codes" in case:
        expected["docs"] = ("policy", dict(args, query="营销政策"))
    calls = [
        (t["tool"], t.get("args"))
        for t in trace
        if "tool" in t and t["tool"] not in ("plan", "writer")
    ]
    tests["tools"] = Counter(n for n, _ in calls) == Counter(
        n for n, _ in expected.values()
    )
    tests["args"] = all(pair in calls for pair in expected.values()) and len(
        calls
    ) == len(expected)
    tests["evidence"] = set(expected) == set(evidence)
    if "cents" in case:
        tests["sql"] = True
        for i, cents in enumerate(case["cents"]):
            key = ("current", "previous")[i]
            row = evidence.get(key) or {}
            a = expected[key][1]
            month = 3 * a["quarter"] - 2
            start = f"{a['year']}-{month:02d}-01"
            end = f"{a['year'] + int(month == 10)}-{(month + 2) % 12 + 1:02d}-01"
            tests["sql"] &= (
                row.get("params") == [region, start, end]
                and row.get("cents", "missing") == cents
            )
            if cents is not None:
                tests["answer"] &= f"{cents / 100:,.2f} 元 [Q{i + 1}]" in answer
        if case["cents"][-1] in (0, None):
            tests["answer"] &= "%" not in answer
    if "codes" in case:
        docs = evidence.get("docs")
        corpus = {d["code"]: d for d in records("policies.csv")}
        tests["citation"] = (
            isinstance(docs, list)
            and [d["code"] for d in docs]
            == case["codes"]
            == re.findall(
                r"\[([A-Z]\d+)\]", answer.replace("[Q1]", "").replace("[Q2]", "")
            )
            and all(
                all(d.get(k) == v for k, v in corpus[d["code"]].items())
                and d["text"] in answer
                for d in docs
            )
        )
    return tests


def offline(prompt):
    # Deliberately simple stub, no access to expected answers.
    sales = "销售额" in prompt
    return {
        "route": "both"
        if sales and "政策" in prompt
        else "sales"
        if sales
        else "policy"
    }


def run(provider, **options):
    if (
        DATA.name != "zh"
        or os.getenv("ZH_ORDERS", "sqlite") != "sqlite"
        or os.getenv("ZH_SEARCH", "char") != "char"
    ):
        raise ValueError("Use demo, sqlite and char for v1")
    if provider == "offline":
        options.update(router=offline, writer=lambda _: "建议核查订单。")
    else:
        os.environ["ZH_PROVIDER"] = provider
    strategy = options.get("strategy") or os.getenv("ZH_EXECUTION", "dynamic")
    graph = build(**options)
    before = sha256(DB.read_bytes()).digest()
    cases = json.loads(SUITE.read_text())
    rows = []
    for c in cases:
        start = perf_counter()
        result = ask(graph, c["q"], c.get("session", c["id"]))
        ms = (perf_counter() - start) * 1000
        checks = grade(c, result)
        trace = result["trace"]
        model = [t for t in trace if t.get("tool") in ("plan", "writer")]
        raw = next(
            (t.get("result", {}).get("route") for t in model if t["tool"] == "plan"),
            None,
        )
        rows.append(
            {
                "id": c["id"],
                "ms": round(ms, 3),
                "execution": result["execution"],
                "errors": [[t["tool"], t["error"]] for t in trace if "error" in t],
                "checks": checks,
                "passed": all(checks.values()),
                "raw_route_correct": raw == c["route"] if "route" in c else None,
                "model_calls": len(model) if provider != "offline" else 0,
                "measured_calls": sum("usage" in t for t in model),
                "tokens": sum(t["usage"]["total_tokens"] for t in model if "usage" in t)
                if any("usage" in t for t in model)
                else None,
            }
        )

    def rate(values):
        return [sum(values), len(values)]

    times = sorted(r["ms"] for r in rows)
    metrics = {
        k: rate([r["checks"][k] for r in rows if k in r["checks"]])
        for k in sorted(set().union(*(r["checks"] for r in rows)))
    }
    metrics["raw_route"] = rate(
        [r["raw_route_correct"] for r in rows if r["raw_route_correct"] is not None]
    )
    if strategy == "dynamic" and provider != "offline":
        metrics["raw_steps"] = rate(
            [
                r["execution"].get("corrected") is False
                for r in rows
                if r["raw_route_correct"] is not None
            ]
        )
    metrics["tasks"] = rate([r["passed"] for r in rows])
    metrics.update(
        p50_ms=times[ceil(0.5 * len(times)) - 1],
        p95_ms=times[ceil(0.95 * len(times)) - 1],
        tokens=sum(r["tokens"] or 0 for r in rows)
        if any(r["measured_calls"] for r in rows)
        else None,
        measured_calls=sum(r["measured_calls"] for r in rows),
        model_calls=sum(r["model_calls"] for r in rows),
    )
    unchanged = sha256(DB.read_bytes()).digest() == before
    return {
        "provider": provider,
        "strategy": strategy,
        "suite_sha256": sha256(SUITE.read_bytes()).hexdigest(),
        "metrics": metrics,
        "unchanged": unchanged,
        "passed": unchanged and bool(rows) and all(r["passed"] for r in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--provider", choices=("offline", "qwen", "deepseek"), default="offline"
    )
    args = parser.parse_args()
    report = run(args.provider)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
