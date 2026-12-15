"""Small paired trials, no retries or cherry-picking for the single-call baseline."""

import json
import time
from pathlib import Path

from ops_agents.graph import ask
from ops_agents.providers import complete, provider, usage
from ops_agents.zh_graph import build
from ops_agents.zh_tools import policy, sales

ROOT = Path(__file__).resolve().parents[1]
rows = [
    json.loads(l)
    for l in (ROOT / "evidence/M2/deepseek.jsonl").read_text().splitlines()
]
gold = [
    ("华南", 800000, None, None),
    ("华南", None, None, "S2"),
    ("华南", 800000, 1000000, "S2"),
    ("华东", 1500000, 1200000, "E2"),
    ("华北", 350000, 0, None),
]
system = """你是一个数据查询助手。只输出JSON，字段region为华南、华东或华北，year和quarter为目标年份和季度整数，sales、compare、policy是布尔值，分别代表是否查销售额、是否环比、是否查政策。环比必须查销售额。追问仅替换地区。"""


def single(question):
    args = json.loads(
        complete(system, question, response_format={"type": "json_object"})["content"]
    )
    period = {k: args[k] for k in ["region", "year", "quarter"]}
    result = {}
    if args["sales"]:
        result["current"] = sales.invoke(period)
        if args["compare"]:
            q = period["quarter"]
            result["previous"] = sales.invoke(
                dict(period, quarter=q - 1 or 4, year=period["year"] - int(q == 1))
            )
    if args["policy"]:
        result["docs"] = policy.invoke(dict(period, query="营销政策"))
    return result


def trial():
    assert provider() == "deepseek"
    for mode in ["single_full", "single_compact", "graph"]:
        graph = build()
        for i, (r, g) in enumerate(zip([rows[j] for j in (0, 1, 2, 3, 5)], gold)):
            if i != 3 and mode == "single_compact":
                continue
            q = r["question"]
            if i == 3 and mode != "graph":
                q = (
                    (
                        rows[2]["question"] + "\n" + rows[2]["answer"]
                        if mode == "single_full"
                        else "上一轮：2025年第二季度华南销售额环比与营销政策"
                    )
                    + "\n追问："
                    + q
                )
            start = time.monotonic()
            usage.set(None)
            try:
                if mode == "graph":
                    rec = ask(graph, q, "compare")
                    e = rec["evidence"]
                    calls = [t["usage"] for t in rec["trace"] if "usage" in t]
                else:
                    e = single(q)
                    calls = [usage.get()]
                region, now, prior, code = g
                got = [
                    (e.get(key) or {}).get("cents") for key in ["current", "previous"]
                ]
                docs = [x["code"] for x in e.get("docs") or []]
                sql = got == [now, prior] and all(
                    not e.get(k) or e[k]["params"][0] == region
                    for k in ["current", "previous"]
                )
                passed = (
                    sql
                    and docs == ([code] if code else [])
                    and ("docs" in e) == (i != 0)
                    and (
                        mode != "graph"
                        or rec["status"] == ("partial" if i == 4 else "ok")
                    )
                )
                record = {
                    "pass": passed,
                    "sql": sql if now is not None else None,
                    "values": got,
                    "docs": docs,
                    "calls": calls,
                }
            except (
                ValueError,
                KeyError,
                TypeError,
                RuntimeError,
                OSError,
                IndexError,
            ) as exc:
                record = {
                    "pass": False,
                    "error": type(exc).__name__,
                    "calls": [usage.get()] if usage.get() else [],
                }
            print(
                json.dumps(
                    dict(
                        mode=mode,
                        case=i + 1,
                        ms=round((time.monotonic() - start) * 1000),
                        **record,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    trial()
