"""Inspect an actual local workflow via the Langfuse SDK, without a cloud exporter."""

import json
import os
from collections import Counter

import langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from ops_agents.graph import ask
from ops_agents.telemetry import publish
from ops_agents.zh_graph import build


def main():
    os.environ.update(ZH_TRACE="1", ZH_PROVIDER="qwen")
    question = "2025年第二季度华南销售额环比和营销政策？"
    result = ask(build(), question)
    assert result["status"] == "ok"
    exporter = InMemorySpanExporter()
    sdk = langfuse.Langfuse(
        public_key="local-check",
        secret_key="local-check",
        tracer_provider=TracerProvider(),
        span_exporter=exporter,
        base_url="http://127.0.0.1:1",
    )
    try:
        publish(result, client=sdk)
        sdk.flush()
        spans = exporter.get_finished_spans()
        (root,) = [s for s in spans if s.name == "zh.ask"]
        children = [s for s in spans if s.name != "zh.ask"]
        assert all(
            s.parent.span_id == root.context.span_id
            and s.context.trace_id == root.context.trace_id
            for s in children
        )
        assert Counter(s.name for s in children) == Counter(
            t.get("tool", "correction") for t in result["trace"]
        )
        attrs = str([s.attributes for s in spans])
        for private in (
            question,
            result["answer"],
            "SELECT count",
            "华南",
            "营销政策",
            "local-check",
        ):
            assert private not in attrs
        print(
            json.dumps(
                {
                    "root": root.name,
                    "children": [s.name for s in children],
                    "exporter": "memory",
                    "checked_parentage": True,
                    "checked_content": True,
                },
                indent=2,
            )
        )
    finally:
        sdk.shutdown()


if __name__ == "__main__":
    main()
