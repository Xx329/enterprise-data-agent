"""Provider adapters. Record only measured usage, never HTTP headers or raw errors."""

import json
import os
import re
import time
from contextvars import ContextVar

import httpx

from .zh_router import MODEL, PLAN, PROMPT, explain, qwen

usage = ContextVar("usage", default=None)
FLASH = "deepseek-flash"


def provider():
    return os.getenv("ZH_PROVIDER", "qwen")


class ProviderError(RuntimeError):
    """Only safe status metadata may reach the browser."""

    def __init__(self, status):
        self.status = status
        super().__init__(f"DeepSeek HTTP {status}")


def complete(system, user, **options):
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise ProviderError("not_configured")
    started = time.monotonic()
    try:
        response = httpx.post(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json=dict(
                model=FLASH,
                thinking={"type": "disabled"},
                max_tokens=220,
                temperature=0,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                **options,
            ),
            timeout=25,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        raise ProviderError("network") from None
    if response.status_code != 200:
        raise ProviderError(response.status_code)
    data = response.json()
    usage.set(
        {
            "model": data["model"],
            "ms": round((time.monotonic() - started) * 1000),
            **{
                k: data["usage"][k]
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
        }
    )
    return data["choices"][0]["message"]


def plan(question):
    msg = complete(PROMPT, question, tools=[{"type": "function", "function": PLAN}])
    calls = msg["tool_calls"]
    if len(calls) != 1 or calls[0]["function"]["name"] != "plan":
        raise ValueError("invalid function")
    args = json.loads(calls[0]["function"]["arguments"])
    if args["route"] not in ("sales", "policy", "both"):
        raise ValueError("invalid route")
    return {
        "model": FLASH,
        "tool": "plan",
        "route": args["route"],
        "ignored_fields": sorted(set(args) - {"route"}),
    }


def advise(context):
    msg = complete(
        "结合政策与销售结果，输出 JSON 对象，check 字段写需要进一步核实的业务指标，例如“优惠券核销率与复购率”。只写中文名词短语，不要数字、前缀、因果断言。",
        context,
        response_format={"type": "json_object"},
    )
    text = json.loads(msg["content"])["check"]
    if (
        not isinstance(text, str)
        or not re.fullmatch(r"[一-龥、，]{2,64}", text)
        or re.search("导致|必然|证明|已经|引起|造成", text)
    ):
        raise ValueError("invalid advice")
    return f"建议核查{text}，以判断该政策是否可能影响销售表现。"


def adapters():
    return {"deepseek": (plan, advise, FLASH), "qwen": (qwen, explain, MODEL)}[
        provider()
    ]
