"""Evaluate the frozen policy holdout. Failure of an optional dependency fails the run."""

import json
import statistics
import sys
import time
from pathlib import Path

from ops_agents.search import retrieve
from ops_agents.zh_data import DATA, records
from ops_agents.zh_tools import Period


def evaluate(mode):
    assert DATA.name == "scale"
    cases = json.loads(Path(__file__).with_name("holdout.json").read_text())
    corpus = records("policies.csv")
    results = []
    for region, y, q, query, label in cases:
        a, b = Period(region=region, year=y, quarter=q).bounds()
        eligible = [
            r
            for r in corpus
            if r["region"] == region and r["start"] < b and r["end"] >= a
        ]
        start = time.perf_counter()
        out = retrieve(eligible, query, mode, 5, strict=True)
        ids = [p["code"] for p in out]
        target = f"{region}-{y}Q{q}-{label}" if label else None
        results.append(
            {
                "question": query,
                "expected": target,
                "ranked": ids,
                "ms": round((time.perf_counter() - start) * 1000, 2),
            }
        )
    items = [r for r in results if r["expected"]]
    negatives = [r for r in results if not r["expected"]]
    metrics = {
        "top1": sum(r["expected"] in r["ranked"][:1] for r in items),
        "top5": sum(r["expected"] in r["ranked"] for r in items),
        "questions": len(items),
        "abstained": sum(not r["ranked"] for r in negatives),
        "negatives": len(negatives),
        "median_ms": statistics.median(r["ms"] for r in results),
    }
    return {"mode": mode, "metrics": metrics, "results": results}


if __name__ == "__main__":
    print(json.dumps(evaluate(sys.argv[1]), ensure_ascii=False, indent=2))
