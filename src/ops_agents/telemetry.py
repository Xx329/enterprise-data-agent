"""Observability is opt-in. Do not export prompts, evidence, SQL or session keys."""

import logging
import os


def publish(result):
    if os.getenv("ZH_TRACE") != "1":
        return
    try:
        from langfuse import get_client

        with get_client().start_as_current_observation(
            name="zh.ask", metadata={"status": result["status"]}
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
                child = root.start_observation(
                    name=name,
                    metadata={
                        **stats,
                        "failed": "error" in t,
                        "elapsed_ms": t.get("elapsed_ms", 0),
                    },
                )
                child.end()
    except Exception:  # noqa: BLE001 - tracing must not change query results
        logging.getLogger(__name__).warning("Trace export unavailable")
