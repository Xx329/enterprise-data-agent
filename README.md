# Enterprise Data Agent

面向中文电商的多智能体数据分析助手。目标是联合查订单和营销政策，支持连续追问、只读查询与可追溯引用。业务数据均为模拟数据。

开发前请阅读 [Agent.md](Agent.md)。第一版聚焦命令行核心功能，先使用本地 Qwen 验证。请勿提交环境变量文件或密钥。

## 来源

基于 [Natavan Hasanova 的 Multi-Agent Ops Assistant](https://github.com/nqasanova/multi-agent-ops-assistant/tree/9d5368e1b278c4e8c438e3c0d65c766a3523f794) 开发，保留 [MIT 许可](LICENSE) 和 [上游说明](UPSTREAM.md)。原有英文规则、测试和评测结果属于上游。

## 本地运行

在仓库根目录使用 Python 3.11、uv 和运行中的 Ollama。首次使用请先安装模型。无需云端密钥。

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -c evidence/M0/constraints.txt -e '.[dev]'
ollama pull qwen2.5:3b
python -m ops_agents.zh_data
python -m ops_agents.zh -v '2025 年第二季度华南销售额比第一季度变化了多少？结合政策分析可能原因。' '那华东呢？'
```

一次传入的多条问题共享会话，重新启动后清空。去掉 `-v` 仅显示问答。中文入口复用原项目的图调用接口和只读 SQL 校验，英文入口 `ops-agents` 仍可使用。

## 验证与边界

```bash
python -m pytest -q
python evals/run_zh.py
```

第一条命令使用隔离测试，第二条实际请求本机模型并输出 JSONL。详情见 [上游基线](evidence/M0/README.md)、[手算标准](evidence/M1/README.md) 与 [中文验收](evidence/M2/README.md)。

当前支持华南、华东、华北的单地区季度销售额、相邻季度环比、营销政策及地区追问。模型提出工具计划，程序校验范围和参数，LangGraph 节点执行固定的只读 SQL 与字符 TF-IDF 检索。模型结合结果建议进一步核查的指标。金额、环比和原文引用由程序生成。尚未做通用 SQL 生成、向量检索或 DeepSeek 实测。
