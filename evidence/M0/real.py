"""Probe the original graph with a local model, without modifying upstream."""

from langchain_openai import ChatOpenAI

from ops_agents.graph import ask, build_graph

model = ChatOpenAI(
    base_url="http://127.0.0.1:11434/v1",
    api_key="local",
    model="qwen2.5:3b",
    temperature=0,
    timeout=60,
    max_retries=0,
)
graph = build_graph(model)
print("Local Ollama qwen2.5:3b / upstream graph")
for question in (
    "2025 年第二季度华南销售额比第一季度变化了多少？结合政策分析可能原因。",
    "那华东呢？",
):
    print(question)
    result = ask(graph, question)
    print(result["trace"], result["answer"])
