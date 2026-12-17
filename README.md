# 观澜 · Enterprise Data Agent

用中文联合查询模拟订单与营销政策，按季度复算销售额，追问其他地区并检查每次工具调用。支持 DeepSeek Flash 和本地 Qwen。开发前请阅读 [Agent.md](Agent.md)。

![华南季度分析](evidence/M3/result.png)

## 本地启动

在仓库根目录运行。已验证 macOS、Python 3.11、uv、Node 26 和 npm 11。使用虚拟环境，前端依赖由锁文件固定。

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -c evidence/M5/constraints.txt -e '.[dev]'
python -m ops_agents.zh_data
npm --prefix web ci --ignore-scripts
npm --prefix web run build
```

DeepSeek 模式会把问题、模拟查询结果和命中的政策发给 DeepSeek，并产生 API 用量。仅输入公开或模拟数据。在本地使用以下命令，密钥不会出现在命令历史里。

```bash
export ZH_PROVIDER=deepseek
read -rs DEEPSEEK_API_KEY
export DEEPSEEK_API_KEY
bash scripts/serve.sh
```

也可以用权限为 600 的本地 `.env` 设置这两个环境变量，示例见 [.env.example](.env.example)。勿提交该文件。离线模型路线需要运行 Ollama、安装 `qwen2.5:3b`，然后执行 `ZH_PROVIDER=qwen bash scripts/serve.sh`。

访问 [本地工作台](http://127.0.0.1:8765)。8766 为本机政策服务。停止时按 Ctrl+C。浏览器持有会话令牌，退出前可点“新建分析”。当前仅适合本机单用户演示。

## 第二阶段后端

[运行与验收指南](docs/backend.md)包含扩展数据、模型依赖、检索对照、MySQL 导入、Redis 会话、Langfuse 追踪和服务重启命令。默认保持原演示配置。升级后首次访问如提示会话过期，请点“新建分析”。

进度与实测记录见 [M7 数据](evidence/M7/README.md)、[M8 检索](evidence/M8/README.md)、[M9 存储与观测](evidence/M9/README.md) 和 [M10 部署](evidence/M10/README.md)。

## Agent Harness

中文工作流默认并行执行独立的销售与政策查询，只补查失败项。用 `ZH_EXECUTION=serial` 切回串行。运行 `python evals/harness.py` 可执行 12 项离线任务回归。详见 [M11 评分与基线](evidence/M11/README.md)、[M12 受控规划与并发实验](evidence/M12/README.md) 和 [Compose 回归](evidence/M10/README.md)。

## 三分钟演示

1. 点击“联合分析”。核对华南第一季度 10,000 元、第二季度 8,000 元，环比下降 20%。展开工具步骤，检查地区、日期边界和只读 SQL。
2. 查看政策 S2，说明免运费门槛变化不能单独证明销量下降。点击“那华东呢？”，检查两季金额 12,000 和 15,000 元，以及 E2 优惠券条款。
3. 追问华北。上季为零，不输出环比百分比。新建分析后直接问“那华东呢？”，应先要求补充时间和指标。

## 结构和边界

```text
Vue 3 / Element Plus / ECharts
  └─ FastAPI 工作台 · SQLite 会话
       └─ LangGraph 调度与范围校验 ← DeepSeek 或 Qwen 的计划
            ├─ 销售节点 → 参数化只读 SQL → SQLite 模拟订单
            ├─ 检索节点 → 本地 HTTP 服务 → 时效过滤与字符 TF-IDF
            └─ 审核与汇总 → 确定性计算、引用及模型生成的核查建议
```

只支持华南、华东、华北的单地区季度销售额、相邻季度环比、政策与地区追问。各节点共享结构化状态。程序可纠正模型的路由选择并记录修正，不直接执行模型输出的 SQL。模型负责规划和生成建议，查数与检索由工具执行。历史仅保留最近 20 轮，24 小时不活动后会话失效。

## 复测

```bash
python -m pytest -q
python -m ops_agents.zh -v '2025年第二季度华南销售额环比和政策？' '那华东呢？'
python evals/run_zh.py
python evals/retrieval_zh.py
ZH_PROVIDER=deepseek python evals/compare.py
```

后两类模型实验受模型版本和网络波动影响。详情见 [上游基线](evidence/M0/README.md)、[模拟数据口径](evidence/M1/README.md)、[真实模型调用](evidence/M2/README.md)、[浏览器验证](evidence/M3/README.md)、[对照实验](evidence/M4/README.md) 和 [复现与贡献清单](evidence/M5/README.md)。

## 开源来源

基于 [Natavan Hasanova 的 Multi-Agent Ops Assistant](https://github.com/nqasanova/multi-agent-ops-assistant/tree/9d5368e1b278c4e8c438e3c0d65c766a3523f794) 克隆开发，保留 [MIT 许可](LICENSE)、原始历史和[上游说明](UPSTREAM.md)。英文示例使用原入口 `ops-agents`，中文扩展为独立流程。
