"""Chinese sales graph with per-thread memory and inspectable evidence."""

import sqlite3
import time
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from .providers import ProviderError, adapters, usage
from .zh_router import interpret
from .zh_tools import Period, percentage, policy, sales


class State(TypedDict, total=False):
    question: str
    context: dict
    answer: str
    route: str
    trace: list
    evidence: dict
    status: str


def attempt(fn, arg, name, trace):
    for i in range(1, 3):
        started = time.monotonic()
        try:
            usage.set(None)
            value = fn(arg)
            trace.append(
                {
                    "tool": name,
                    "attempt": i,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                    "args": arg if isinstance(arg, dict) else {},
                    "result": value,
                    **({"usage": usage.get()} if usage.get() else {}),
                }
            )
            return value
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            RuntimeError,
            sqlite3.Error,
        ) as error:
            trace.append(
                {
                    "tool": name,
                    "attempt": i,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                    "args": arg if isinstance(arg, dict) else {},
                    "error": type(error).__name__,
                    **({"usage": usage.get()} if usage.get() else {}),
                }
            )
            if isinstance(error, ProviderError):
                trace[-1]["status"] = error.status
                if error.status in (400, 401, 402, 403, 404, 422, "not_configured"):
                    break
                if i == 1:
                    time.sleep(1)
    return None


def build(router=None, sales_tool=sales, policy_tool=policy, writer=None):
    router = router or adapters()[0]
    writer = writer or adapters()[1]

    def supervisor(state):
        question = state["question"]
        prior = state.get("context", {})
        ctx, notice = interpret(question, prior)
        out = {
            "context": ctx,
            "answer": notice,
            "route": "",
            "trace": [],
            "evidence": {},
            "status": "stopped",
        }
        if notice:
            return out
        prompt = question
        if prior and ctx == dict(prior, region=ctx["region"]):
            subject = {
                "both": "销售额和营销政策",
                "sales": "销售额",
                "policy": "营销政策",
            }[ctx["expected"]]
            prompt = f"{ctx['year']}年Q{ctx['quarter']}{ctx['region']}{subject}"
        plan = attempt(router, prompt, "plan", out["trace"])
        if not plan:
            return dict(
                out, answer="模型未返回有效计划，已停止。请检查模型配置或服务。"
            )
        choice = plan["route"]
        if choice != ctx["expected"]:
            out["trace"].append(
                {"corrected_from": choice, "corrected_to": ctx["expected"]}
            )
            choice = ctx["expected"]
        return dict(out, route=choice, status="running")

    def query(state):
        ctx = state["context"]
        trace = list(state["trace"])
        evidence = dict(state["evidence"])
        period = {k: ctx[k] for k in ("region", "year", "quarter")}
        if state["route"] in ("sales", "both"):
            evidence["current"] = attempt(sales_tool.invoke, period, "sales", trace)
            if ctx["compare"]:
                q = ctx["quarter"]
                previous = dict(
                    period, year=ctx["year"] - int(q == 1), quarter=q - 1 or 4
                )
                evidence["previous"] = attempt(
                    sales_tool.invoke, previous, "sales", trace
                )
        return {"trace": trace, "evidence": evidence}

    def retrieve(state):
        ctx = state["context"]
        trace = list(state["trace"])
        evidence = dict(state["evidence"])
        if state["route"] in ("policy", "both"):
            args = {k: ctx[k] for k in ("region", "year", "quarter")}
            args["query"] = ctx["topic"]
            evidence["docs"] = attempt(policy_tool.invoke, args, "policy", trace)
        return {"trace": trace, "evidence": evidence}

    graph = StateGraph(State)
    for name, fn in [
        ("supervisor", supervisor),
        ("data_agent", query),
        ("docs_agent", retrieve),
        ("reviewer", lambda state: review_and_render(state, writer)),
    ]:
        graph.add_node(name, fn)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor", lambda s: "data_agent" if s["route"] else END
    )
    graph.add_edge("data_agent", "docs_agent")
    graph.add_edge("docs_agent", "reviewer")
    graph.add_edge("reviewer", END)
    return graph.compile(checkpointer=MemorySaver())


def review_and_render(state, writer):
    trace = list(state["trace"])
    ctx, evidence = state["context"], state["evidence"]
    lines = [f"{ctx['region']} {ctx['year']} 年第 {ctx['quarter']} 季度"]
    partial = False
    values = {}
    for key, label, ref in [("current", "本季", "Q1"), ("previous", "上季", "Q2")]:
        if key not in evidence:
            continue
        row = evidence[key]
        if row is None or row["cents"] is None or row["params"][0] != ctx["region"]:
            lines.append(
                label + ("查询失败，已停止重试。" if not row else "没有可核实的订单。")
            )
            partial = True
            continue
        values[key] = row["cents"]
        lines.append(f"{label}销售额 {row['cents'] / 100:,.2f} 元 [{ref}]")
    if len(values) == 2:
        now, prior = values["current"], values["previous"]
        lines.append(
            f"变化 {(now - prior) / 100:+,.2f} 元，{percentage(now, prior)} [Q1][Q2]"
        )
    if "docs" in evidence:
        docs = evidence["docs"]
        if not docs:
            lines.append(
                "政策检索失败，已停止重试。" if docs is None else "未检索到适用政策。"
            )
            partial = True
        begin, stop = Period(
            **{k: ctx[k] for k in ("region", "year", "quarter")}
        ).bounds()
        accepted = 0
        for doc in docs or []:
            if (
                doc["region"] != ctx["region"]
                or doc["start"] >= stop
                or doc["end"] < begin
            ):
                partial = True
                lines.append("政策地区或时间不一致，已排除。")
                continue
            accepted += 1
            lines.append(
                f"[{doc['code']}] {doc['start']} 至 {doc['end']} {doc['text']}"
            )
        if accepted and len(values) == 2:
            suggestion = attempt(writer, "\n".join(lines), "writer", trace)
            if suggestion:
                lines.append(suggestion)
            else:
                partial = True
                lines.append("未获得可核实的分析建议，保留订单与政策原文。")
            lines.append("当前数据不足以证明政策与销售变化的因果关系。")
    return {
        "trace": trace,
        "answer": "\n".join(lines),
        "status": "partial" if partial else "ok",
    }
