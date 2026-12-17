![Guanlan · Enterprise Data Agent](docs/brand/banner.svg)

[![Agent regression](https://github.com/Xx329/enterprise-data-agent/actions/workflows/harness.yml/badge.svg?branch=main)](https://github.com/Xx329/enterprise-data-agent/actions/workflows/harness.yml)
[![Compose regression](https://github.com/Xx329/enterprise-data-agent/actions/workflows/compose.yml/badge.svg?branch=main)](https://github.com/Xx329/enterprise-data-agent/actions/workflows/compose.yml)
[![Release](https://img.shields.io/github/v/release/Xx329/enterprise-data-agent?color=087f73)](https://github.com/Xx329/enterprise-data-agent/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-087f73)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11-326895)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-12585b)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![Vue](https://img.shields.io/badge/Vue-3-36856a)

[简体中文](README.md) · **English** · [Backend guide](docs/backend.md) · [Evaluation](evidence/M12/README.md) · [Roadmap](Agent.md)

# Guanlan · Enterprise Data Agent

Ask quarterly sales questions in Chinese, inspect the policy in effect, then switch regions with a follow-up. The model proposes a plan. Read-only tools fetch orders and policy text. The application calculates changes, checks dates and attaches references.

> **How did South China sales change in Q2 2025? Which marketing policy applied?**
>
> Sales fell from CNY 10,000 to CNY 8,000 **(−20%)**. Policy S2 raised the free shipping threshold from CNY 300 to CNY 500. Cart abandonment is worth checking. These records alone cannot establish causality.
>
> **What about East China?** A fresh query returns CNY 12,000 → 15,000 **(+25%)** and East China's coupon policy E2.

This example uses 13 synthetic orders. [Follow-up screenshot](evidence/M3/east.png) · [Data definitions](evidence/M1/README.md)

![Chinese workbench showing quarterly revenue and policy evidence](evidence/M3/result.png)

## Run the offline suite

Use Python 3.11 and uv. This path uses a stub router and writer with real SQLite queries, character retrieval and graph execution. No model key is required. Installation requires internet access.

```bash
git clone https://github.com/Xx329/enterprise-data-agent.git
cd enterprise-data-agent
uv venv --python 3.11
source .venv/bin/activate
uv pip install -c evidence/M5/constraints.txt -e '.[dev]'
python -m ops_agents.zh_data
python evals/harness.py
```

Look for `"passed": true`. Run `python -m pytest -q` for unit and integration tests. Redis and Milvus Lite tests require [additional setup](docs/backend.md).

### Start the workbench

Install Node.js and npm, start Ollama and run the following in the same environment.

```bash
npm --prefix web ci --ignore-scripts
npm --prefix web run build
ollama pull qwen2.5:3b
ZH_PROVIDER=qwen bash scripts/serve.sh
```

Open the [local workbench](http://127.0.0.1:8765). Try **联合分析** (combined analysis), then **那华东呢？** (switch to East China). This is a single-user local demo. Start a new session when switching datasets.

<details>
<summary>DeepSeek, Docker and the larger dataset</summary>

- Set `ZH_PROVIDER=deepseek` and `DEEPSEEK_API_KEY` in a private local `.env` with file mode 600. Run `bash scripts/serve.sh`. The provider receives questions and selected evidence. Usage charges apply. Keep secrets out of Git and use synthetic data only.
- With Docker Engine and Compose, run `CI_OLLAMA=1 bash scripts/check_compose.sh` to run Qwen, MySQL, Redis and both APIs. The script checks two startups and removes the temporary volumes on exit.
- Generate 50,000 synthetic orders and 288 policy versions with `python -m ops_agents.fixtures`. Run `ZH_DATASET=scale python evals/check_scale.py` to verify counts and totals for all 24 partitions. The two datasets have different totals.

</details>

## Architecture

```mermaid
flowchart LR
  UI["Vue 3 · ECharts"] --> API["FastAPI"]
  API <--> S["Sessions · SQLite / Redis"]
  API --> G["LangGraph"]
  G <--> L["Qwen / DeepSeek"]
  G --> Q["Read-only sales tool"] --> DB["SQLite / MySQL"]
  G --> P["Policy HTTP service"] --> R["Region and date filters"]
  R --> C["Character TF-IDF / BM25"]
  R --> V["BGE-M3 · optional Milvus Lite and reranking"]
  API -.-> T["Langfuse · opt-in"]
```

## Combined query workflow

```mermaid
flowchart TD
  A["Parse question and context"] --> B{"In scope?"}
  B -->|No| X["Clarify or refuse"]
  B -->|Yes| C["Propose route and tasks"]
  C --> D["Validate tools and bind arguments"]
  D --> E["Current quarter"]
  D --> F["Previous quarter"]
  D --> G["Applicable policies"]
  E & F & G --> H{"Verify evidence"}
  H -->|Retry available| J["Schedule failed tasks only"]
  J --> H
  H -->|Done or exhausted| K["Calculate, cite and identify gaps"]
```

- **Bounded execution.** Up to three concurrent read-only tasks and two rounds per question. The model cannot choose arbitrary SQL or endpoints. Valid empty results do not trigger retries. [Scheduler](src/ops_agents/task_plan.py)
- **Retrieval.** The service filters by region and effective dates. The UI reports the retrieval method used, including fallbacks. Strict evaluation fails if the selected backend is unavailable. [Retrieval experiments](evidence/M8/README.md)
- **Regression testing.** GitHub Actions checks both execution modes offline. The [grader](evals/harness.py) verifies routing, tool arguments, financial results, citations, refusals and order database integrity.

## Results and limitations

| Fixed demo tasks | Serial | Dynamic | P50 serial → dynamic | Tokens serial → dynamic |
| --- | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B | 11/12 | 12/12 | 644 → 723 ms | 2,846 → 2,901 |
| DeepSeek Flash | 12/12 | 12/12 | 2,218 → 2,807 ms | 3,544 → 4,438 |

Each configuration ran once. The application corrected two Qwen task lists. In a controlled experiment with 50 ms added per tool, median scheduling time fell from 179 ms to 65 ms. Median end-to-end latency increased with both live models. [Serial baseline](evidence/M11/README.md) · [Dynamic evaluation](evidence/M12/README.md)

On a separate 16-question policy set, BGE-M3 ranked the expected document first for 12/12 answerable questions and abstained on 3/4 unanswerable questions. Unrelated policy matches and false refusals for questions containing “修改” remain possible. Queries cover one region at a time in South, East or North China, with adjacent-quarter comparisons. These small synthetic samples do not establish production performance.

[69 local tests](evidence/M12/tests.log) · [Database checks](evidence/M9/README.md) · [Container restarts](evidence/M10/README.md) · [Reproduction notes](evidence/M5/README.md)

## Roadmap

| Version | Scope |
| --- | --- |
| **v1.0.0** | Chinese queries, evidence checks, bounded parallel execution, regression suite and Compose |
| v1.1–1.2 planned | Abstention, blind evaluation, context budgets and checkpoints |
| v1.3–1.5 planned | Authorization and injection tests, tracing, cost analysis and read-only MCP tools |
| M18 planned | Final experiments and reproducibility package |

Read [Agent.md](Agent.md) before development. The UI redesign remains deferred.

## Upstream

Based on a clone of [Natavan Hasanova’s Multi-Agent Ops Assistant](https://github.com/nqasanova/multi-agent-ops-assistant/tree/9d5368e1b278c4e8c438e3c0d65c766a3523f794). The [MIT license](LICENSE), commit history and [original documentation](UPSTREAM.md) are preserved. The English demo uses `ops-agents`. The Chinese workflow runs separately.
