"""Read-only, parameterized tools for quarterly sales and policy evidence."""

import os
import sqlite3
from contextlib import closing
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from . import zh_data
from .search import retrieve
from .sql_tools import validate_query


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    region: str = Field(pattern="^华[南东北]$")
    year: int = Field(ge=2000, le=2099)
    quarter: int = Field(ge=1, le=4)

    def bounds(self):
        start = date(self.year, 3 * self.quarter - 2, 1)
        stop = date(self.year + self.quarter // 4, self.quarter % 4 * 3 + 1, 1)
        return start.isoformat(), stop.isoformat()


@tool(args_schema=Period)
def sales(region: str, year: int, quarter: int) -> dict:
    """按地区和自然季度查询已完成订单，金额单位为分。"""
    start, stop = Period(region=region, year=year, quarter=quarter).bounds()
    sql = validate_query(
        "SELECT count(*), sum(cents) FROM orders WHERE region=? "
        "AND paid_on>=? AND paid_on<? AND status='完成'"
    )
    backend = os.getenv("ZH_ORDERS", "sqlite")
    if backend not in {"sqlite", "mysql"}:
        raise ValueError("ZH_ORDERS must be sqlite or mysql")
    if backend == "mysql":
        from .backends import aggregate, table

        sql = sql.replace("FROM orders ", f"FROM {table()} ").replace("?", "%s")
        count, cents = aggregate(sql, (region, start, stop))
        return {
            "sql": sql,
            "params": [region, start, stop],
            "count": count,
            "cents": cents,
        }
    with closing(
        sqlite3.connect(zh_data.DB.as_uri() + "?mode=ro", uri=True, timeout=2)
    ) as con:
        count, cents = con.execute(sql, (region, start, stop)).fetchone()
    return {"sql": sql, "params": [region, start, stop], "count": count, "cents": cents}


@tool
def policy(region: str, year: int, quarter: int, query: str) -> list:
    """按区域和有效期过滤，再按所选模式检索政策原文。"""
    start, stop = Period(region=region, year=year, quarter=quarter).bounds()
    docs = [
        p
        for p in zh_data.records("policies.csv")
        if p["region"] == region and p["start"] < stop and p["end"] >= start
    ]
    return retrieve(docs, query, os.getenv("ZH_SEARCH", "char"))


def percentage(now, prior):
    if prior == 0:
        return "上季基数为零，环比无法计算"
    pct = (Decimal(now - prior) * 100 / prior).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return f"环比 {pct:+.2f}%"
