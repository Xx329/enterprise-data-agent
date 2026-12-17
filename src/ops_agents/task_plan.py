"""Bounded read-only execution. The model cannot supply SQL, target URLs or dates."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from time import perf_counter
from typing import Literal

from .zh_tools import Period

MAX_ROUNDS = 2
MAX_WORKERS = 3


@dataclass(frozen=True)
class Task:
    slot: Literal["current", "previous", "docs"]
    period: Period
    topic: str = ""

    @property
    def tool(self):
        return "policy" if self.slot == "docs" else "sales"

    def args(self):
        args = self.period.model_dump()
        if self.slot == "docs":
            args["query"] = self.topic
        return args


def compile_tasks(ctx, proposal):
    period = Period(**{k: ctx[k] for k in ("year", "quarter", "region")})
    allowed = {}
    if ctx["expected"] in ("sales", "both"):
        allowed["current"] = Task("current", period)
        if ctx["compare"]:
            q = period.quarter
            allowed["previous"] = Task(
                "previous",
                Period(
                    region=period.region,
                    year=period.year - int(q == 1),
                    quarter=q - 1 or 4,
                ),
            )
    if ctx["expected"] in ("policy", "both"):
        allowed["docs"] = Task("docs", period, ctx["topic"])
    # Accept only a complete permutation. Bind all values to the authorized scope.
    valid = (
        isinstance(proposal, list)
        and len(proposal) == len(allowed)
        and all(isinstance(k, str) for k in proposal)
        and set(proposal) == set(allowed)
    )
    return [allowed[k] for k in (proposal if valid else allowed)], not valid


def verify(task, result):
    start, stop = task.period.bounds()
    if task.tool == "sales":
        if not isinstance(result, dict) or result.get("params") != [
            task.period.region,
            start,
            stop,
        ]:
            raise ValueError("unexpected sales period")
        count, cents = result["count"], result["cents"]
        if (
            type(count) is not int
            or count < 0
            or not (
                (count == 0 and cents is None)
                or (count > 0 and type(cents) is int and cents >= 0)
            )
        ):
            raise ValueError("invalid aggregate")
        return result
    if not isinstance(result, list):
        raise TypeError("invalid policy list")
    accepted = []
    for item in result:
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) and item[k]
            for k in ("region", "start", "end", "text", "code")
        ):
            raise ValueError("invalid policy")
        begin, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
        if (
            item["region"] == task.period.region
            and begin <= end
            and begin < date.fromisoformat(stop)
            and end >= date.fromisoformat(start)
        ):
            accepted.append(item)
    if result and not accepted:
        raise ValueError("no in-scope evidence")
    return accepted


def execute(tasks, tools, round_number):
    if (
        round_number not in range(1, MAX_ROUNDS + 1)
        or not 1 <= len(tasks) <= MAX_WORKERS
    ):
        raise ValueError("invalid execution budget")

    def invoke(task):
        started = perf_counter()
        entry = {
            "tool": task.tool,
            "slot": task.slot,
            "attempt": round_number,
            "args": task.args(),
        }
        try:
            entry["result"] = verify(task, tools[task.tool].invoke(task.args()))
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            RuntimeError,
            sqlite3.Error,
        ) as exc:
            entry["error"] = type(exc).__name__
        entry["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return entry

    if len(tasks) == 1:
        return [invoke(tasks[0])]
    with ThreadPoolExecutor(
        max_workers=len(tasks), thread_name_prefix="evidence"
    ) as pool:
        return list(pool.map(invoke, tasks))
