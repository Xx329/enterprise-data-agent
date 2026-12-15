"""Verify all partitions against an independent Python aggregation."""

import json
from collections import defaultdict

from ops_agents.zh_data import DATA, records
from ops_agents.zh_tools import Period, sales


def check():
    assert DATA.name == "scale"
    rows = records("orders.csv")
    docs = records("policies.csv")
    assert len(rows) == len({r["id"] for r in rows}) == 50000
    assert len(docs) == len({r["code"] for r in docs}) == 288
    totals = defaultdict(list)
    for r in rows:
        if r["status"] == "完成":
            y, m, _ = map(int, r["paid_on"].split("-"))
            totals[r["region"], y, 1 + (m - 1) // 3].append(int(r["cents"]))
    assert len(totals) == 24
    for (region, year, quarter), amounts in sorted(totals.items()):
        args = {"region": region, "year": year, "quarter": quarter}
        row = sales.invoke(args)
        assert (row["count"], row["cents"]) == (len(amounts), sum(amounts))
        begin, stop = Period(**args).bounds()
        valid = [
            p
            for p in docs
            if p["region"] == region and p["start"] < stop and p["end"] >= begin
        ]
        assert len(valid) == 12
        print(
            json.dumps(
                dict(
                    **args, count=row["count"], cents=row["cents"], policies=len(valid)
                ),
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    check()
