![Guanlan · Enterprise Data Agent](docs/brand/banner.svg)

[![Agent regression](https://github.com/Xx329/enterprise-data-agent/actions/workflows/harness.yml/badge.svg?branch=main)](https://github.com/Xx329/enterprise-data-agent/actions/workflows/harness.yml)
[![Compose regression](https://github.com/Xx329/enterprise-data-agent/actions/workflows/compose.yml/badge.svg?branch=main)](https://github.com/Xx329/enterprise-data-agent/actions/workflows/compose.yml)
[![Release](https://img.shields.io/github/v/release/Xx329/enterprise-data-agent?color=087f73)](https://github.com/Xx329/enterprise-data-agent/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-087f73)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11-326895)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-12585b)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![Vue](https://img.shields.io/badge/Vue-3-36856a)

**简体中文** · [English](README.en.md) · [运行指南](docs/backend.md) · [评测记录](evidence/M12/README.md) · [路线图](Agent.md)

# 观澜 · 企业数据分析助手

用中文查季度销售额、核对同期政策，追问另一个地区。模型提出任务计划，程序执行只读 SQL、计算环比并引用政策原文。每轮都能查看工具参数和取证结果。

> **2025 年第二季度，华南销售额环比变化了多少？结合营销政策分析。**
>
> 华南从 10,000 元降至 8,000 元，环比 **−20%**。政策 S2 将免运费门槛从 300 元提高至 500 元。可以进一步核查购物车放弃率，现有数据不足以证明因果关系。
>
> **那华东呢？** 华东从 12,000 元增至 15,000 元，环比 **+25%**。本轮重新查数，引用切换为华东的优惠券政策 E2。

以上来自 13 笔模拟订单的演示库。[查看华东追问截图](evidence/M3/east.png) · [查看数据口径](evidence/M1/README.md)

![工作台实测 · 华南两季销售额、环比与政策依据](evidence/M3/result.png)

## 先跑一次回归

使用 Python 3.11 和 uv。以下命令使用离线路由替身、真实 SQLite 和字符检索，无需 API Key。首次安装依赖需要联网。

```bash
git clone https://github.com/Xx329/enterprise-data-agent.git
cd enterprise-data-agent
uv venv --python 3.11
source .venv/bin/activate
uv pip install -c evidence/M5/constraints.txt -e '.[dev]'
python -m ops_agents.zh_data
python evals/harness.py
```

成功时报告包含 `"passed": true`。执行 `python -m pytest -q` 可运行单元和集成测试。真实 Redis 与 Milvus Lite 测试需要[额外配置](docs/backend.md)。

### 启动交互工作台

在上一节环境中安装 Node.js 与 npm，启动本机 Ollama 服务，然后执行以下命令。

```bash
npm --prefix web ci --ignore-scripts
npm --prefix web run build
ollama pull qwen2.5:3b
ZH_PROVIDER=qwen bash scripts/serve.sh
```

打开 [工作台](http://127.0.0.1:8765)，点击“联合分析”，再点“那华东呢？”。仅适合本机单用户演示。切换数据集后请新建会话。

<details>
<summary>DeepSeek、Docker 与扩展数据</summary>

- 使用 DeepSeek 时，在本机权限为 600 的 `.env` 中设置 `ZH_PROVIDER=deepseek` 并填写 `DEEPSEEK_API_KEY`，执行 `bash scripts/serve.sh`。模型服务会收到问题及必要的模拟证据，并产生 API 用量。请勿上传密钥或输入真实企业数据。
- 有 Docker 引擎时，使用 `CI_OLLAMA=1 bash scripts/check_compose.sh` 在隔离网络中运行 Qwen、MySQL、Redis 和两个 API 服务。自动测试两次启动，完成后清理临时卷。
- 使用 `python -m ops_agents.fixtures` 生成独立的 50,000 笔订单和 288 条政策。使用 `ZH_DATASET=scale python evals/check_scale.py` 核对 24 组金额和笔数。两套数据的计算结果不同。

</details>

## 系统架构

```mermaid
flowchart LR
  UI["Vue 3 · ECharts"] --> API["FastAPI 工作台"]
  API <--> S["会话 · SQLite / Redis"]
  API --> G["LangGraph 调度"]
  G <--> L["Qwen / DeepSeek"]
  G --> Q["只读销售工具"] --> DB["SQLite / MySQL"]
  G --> P["政策 HTTP 服务"] --> R["地区与有效期过滤"]
  R --> C["字符检索 / BM25"]
  R --> V["BGE-M3 · 可选 Milvus Lite 与重排"]
  API -.-> T["Langfuse · 默认关闭"]
```

## Agent 如何执行一次联合查询

```mermaid
flowchart TD
  A["解析问题与会话上下文"] --> B{"在支持范围内？"}
  B -->|否| X["澄清或拒绝"]
  B -->|是| C["模型提出路由和子任务"]
  C --> D["程序核定工具与参数"]
  D --> E["查本季"]
  D --> F["查上季"]
  D --> G["检索同期政策"]
  E & F & G --> H{"证据校验"}
  H -->|失败且可重试| J["只补查失败项"]
  J --> H
  H -->|完成或达到上限| K["复算指标、引用政策、标明缺失"]
```

- **受控规划**。按需选择三类任务，模型不能提供任意 SQL 或网络地址。每个问题至多两轮取证，合法空结果不触发补查。[调度代码](src/ops_agents/task_plan.py)
- **可追溯检索**。按地区和有效期筛选候选，记录实际检索模式。网页可降级，严格评测在依赖失败时终止。[检索对照](evidence/M8/README.md)
- **持续回归**。独立核对路由、工具参数、金额、引用、拒答与订单库完整性。GitHub Actions 对串行和动态两条路径运行离线回归。[评分程序](evals/harness.py)

## 实验结果与边界

| 固定演示任务 | 串行通过数 | 动态通过数 | 串行 → 动态 P50 | 串行 → 动态 Token |
| --- | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B | 11/12 | 12/12 | 644 → 723 ms | 2,846 → 2,901 |
| DeepSeek Flash | 12/12 | 12/12 | 2,218 → 2,807 ms | 3,544 → 4,438 |

每种配置各跑一轮。Qwen 有 2 次任务清单由程序修正。给每个工具注入 50 ms 等待时，并行调度中位耗时从 179 ms 降至 65 ms，真实模型端到端中位耗时则上升。详见[串行基线](evidence/M11/README.md)与[动态实验](evidence/M12/README.md)。

在独立的 16 道政策题中，BGE-M3 对 12 道有答案题均首位命中，对 4 道无答案题正确留空 3 次。已知限制包括不相关政策误召回、部分包含“修改”的政策问法被误拒。仅支持华南、华东、华北的单地区季度查询和相邻季度环比。结果仅反映模拟样本。

[69 项本机测试](evidence/M12/tests.log) · [数据库核对](evidence/M9/README.md) · [容器重启](evidence/M10/README.md) · [首版复现说明](evidence/M5/README.md)

## 路线图

| 版本 | 目标 |
| --- | --- |
| **v1.0.0** | 中文联合查询、证据校验、动态调度、自动回归、容器验收 |
| v1.1–1.2 计划 | 检索拒答与独立盲测、上下文预算与检查点 |
| v1.3–1.5 计划 | 权限与注入测试、链路及成本分析、MCP 只读工具 |
| M18 计划 | 综合实验与可复现交付 |

开发前阅读 [Agent.md](Agent.md)。前端改版 M6 仍延后。

## 开源来源

基于 [Natavan Hasanova 的 Multi-Agent Ops Assistant](https://github.com/nqasanova/multi-agent-ops-assistant/tree/9d5368e1b278c4e8c438e3c0d65c766a3523f794) 克隆开发，保留 [MIT 许可](LICENSE)、原始历史和[上游说明](UPSTREAM.md)。英文示例使用原入口 `ops-agents`，中文扩展为独立流程。
