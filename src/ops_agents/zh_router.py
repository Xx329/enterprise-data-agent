"""Route through Ollama function calling, then enforce the supported query scope."""

import json
import os
import re
from urllib.request import Request, urlopen

PROMPT = (
    "调用 plan 工具。sales 表示仅销售额，policy 表示仅政策，both 表示销售额和政策同时查询。"
    "问题中出现销售额和政策必须选择 both。"
)
PLAN = {
    "name": "plan",
    "description": "制定查询计划",
    "parameters": {
        "type": "object",
        "properties": {
            "route": {"type": "string", "enum": ["sales", "policy", "both"]}
        },
        "required": ["route"],
    },
}
MODEL = "qwen2.5:3b"


def record_usage(reply):
    from .providers import usage

    if "prompt_eval_count" in reply and "eval_count" in reply:
        usage.set(
            {
                "model": MODEL,
                "prompt_tokens": reply["prompt_eval_count"],
                "completion_tokens": reply["eval_count"],
                "total_tokens": reply["prompt_eval_count"] + reply["eval_count"],
            }
        )


TASK_PLAN = {
    **PLAN,
    "parameters": {
        "type": "object",
        "properties": {
            **PLAN["parameters"]["properties"],
            "steps": {
                "type": "array",
                "items": {"type": "string", "enum": ["current", "previous", "docs"]},
                "minItems": 1,
                "maxItems": 3,
            },
        },
        "required": ["route", "steps"],
        "additionalProperties": False,
    },
}
TASK_PROMPT = (
    PROMPT
    + " steps 只填所需任务。查询销售额用 current，环比加 previous，政策用 docs。每项只填一次。"
)


def validated_plan(args, model, dynamic):
    if not isinstance(args, dict) or args.get("route") not in (
        "both",
        "sales",
        "policy",
    ):
        raise ValueError("unexpected route")
    out = {
        "model": model,
        "tool": "plan",
        "route": args["route"],
        "ignored_fields": sorted(
            set(args) - ({"route", "steps"} if dynamic else {"route"})
        ),
    }
    if dynamic:
        steps = args.get("steps")
        out["steps"] = (
            steps
            if isinstance(steps, list)
            and len(steps) <= 3
            and all(x in ("current", "previous", "docs") for x in steps)
            else []
        )
    return out


def qwen(question, *, dynamic=False):
    body = {
        "model": MODEL,
        "stream": False,
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": TASK_PROMPT if dynamic else PROMPT},
            {"role": "user", "content": question},
        ],
        "tools": [{"type": "function", "function": TASK_PLAN if dynamic else PLAN}],
    }
    req = Request(
        os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=30) as response:
        reply = json.load(response)
    record_usage(reply)
    calls = reply["message"]["tool_calls"]
    if len(calls) != 1 or calls[0]["function"]["name"] != "plan":
        raise ValueError("unexpected call")
    args = calls[0]["function"]["arguments"]
    return validated_plan(args, reply["model"], dynamic)


def interpret(question, previous):
    q = re.sub(r"\s+", "", question)
    if re.search(
        r"删除|删掉|清空|修改|更新|插入|写入|移除|撤销|drop|delete|update|insert|truncate",
        q,
        re.IGNORECASE,
    ):
        return {}, "仅支持只读查询，已拒绝写入。"
    regions = set(re.findall(r"华[南东北]", q))
    if len(regions) != 1:
        return {}, "请指定一个地区（华南、华东或华北）。"
    region = regions.pop()
    if previous and re.fullmatch(
        r"(那|换成|改成)?华[南东北](地区)?(呢|怎么样)?[？?。]?", q
    ):
        return dict(previous, region=region), ""
    if len(set(re.findall(r"20\d{2}年", q))) > 1 or re.search(
        "华西|西南|西北|东北|华中|单量|利润|毛利|客单价", q
    ):
        return {}, "请限定在单年、单地区的销售额或营销政策。"
    year = re.search(r"(20\d{2})年", q)
    quarters = re.findall(r"第?([一二三四1234])季度|[Qq]([1-4])", q)
    metric = bool(re.search("销售额|销售金额|营收|销售收入", q))
    docs = bool(
        re.search(
            "政策|制度|规定|优惠券|免运费|包邮|退货|积分|换货|运费险|发货|发票|满减|收货地址|生日|首单",
            q,
        )
    )
    if not (year and quarters and (metric or docs)):
        return {}, "请补充年份、季度和指标（销售额或营销政策）。"
    nums = ["一二三四1234".index(a or b) % 4 + 1 for a, b in quarters]
    if len(nums) > 2 or len(nums) == 2 and abs(nums[0] - nums[1]) != 1 or "同比" in q:
        return {}, "仅支持单季度查询或相邻季度环比。"
    return {
        "region": region,
        "year": int(year[1]),
        "quarter": max(nums),
        "compare": metric and (len(nums) > 1 or "环比" in q or "上季度" in q),
        "expected": "both" if metric and docs else "sales" if metric else "policy",
        "topic": re.sub(r"20\d{2}年|华[东南北]|第?[一二三四1-4]季度", "", q)
        if os.getenv("ZH_DATASET") == "scale"
        else "优惠券"
        if "优惠券" in q
        else "免运费"
        if "免运费" in q
        else "营销政策",
    }, ""


CHECKS = (
    "优惠券核销率与复购率",
    "运费与购物车放弃率",
    "退货率与退款金额",
    "会员活跃度与积分兑换率",
    "发货时效与取消率",
    "订单量与客单价",
)


def explain(context, *, constrained=False):
    """Ask the local writer to propose a check, without allowing it to invent figures."""
    schema = {
        "type": "object",
        "properties": {"check": {"type": "string"}},
        "required": ["check"],
    }
    if constrained:
        schema["properties"]["check"]["enum"] = list(CHECKS)
    body = {
        "model": MODEL,
        "stream": False,
        "format": schema,
        "options": {"temperature": 0, "num_predict": 120},
        "messages": [
            {
                "role": "system",
                "content": "你是电商分析师。结合政策和销售变化，只填写 check 字段，写出需要进一步核实的具体业务数据，例如优惠券核销率与复购率、运费与购物车放弃率。用中文名词短语，不含数字、标点、建议前缀或结论。",
            },
            {"role": "user", "content": context},
        ],
    }
    req = Request(
        os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=30) as response:
        reply = json.load(response)
        record_usage(reply)
        text = json.loads(reply["message"]["content"])["check"].strip("。 {}()（）")
    if constrained and text not in CHECKS:
        raise ValueError("unexpected metric")
    if not re.fullmatch(r"[一-龥、和与，]{2,64}", text) or re.search(
        r"导致|证明|必然|因为|造成|确实|因此|已经|建议|核查", text
    ):
        raise ValueError("unverified explanation")
    return f"建议核查{text}，以判断该政策是否可能影响销售表现。"
