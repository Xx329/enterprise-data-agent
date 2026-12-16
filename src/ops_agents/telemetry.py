"""Observability is opt-in. Do not export prompts, evidence, SQL or session keys."""

import logging
import os
from math import isfinite


def publish(result, *, client=None):
    if os.getenv("ZH_TRACE") != "1":
        return
    try:
        from langfuse import get_client

        sdk = client if client is not None else get_client()
        status = result["status"]
        with sdk.start_as_current_observation(
            name="zh.ask",
            metadata={
                "status": status
                if status in ("ok", "partial", "stopped")
                else "unknown"
            },
        ) as root:
            for t in result["trace"]:
                name = t.get("tool", "correction")
                if name not in ("plan", "writer", "policy", "sales", "correction"):
                    continue
                stats = {
                    k: v
                    for k, v in t.get("usage", {}).items()
                    if k in ("ms", "total_tokens") and isinstance(v, int)
                }
                elapsed = t.get("elapsed_ms")
                if type(elapsed) in (int, float) and isfinite(elapsed) and elapsed >= 0:
                    stats["elapsed_ms"] = elapsed
                child = root.start_observation(
                    name=name,
                    metadata={
                        **stats,
                        "failed": "error" in t,
                    },
                )
                child.end()
    except Exception:  # noqa: BLE001 - tracing must not change query results
        logging.getLogger(__name__).warning("Trace export unavailable")
