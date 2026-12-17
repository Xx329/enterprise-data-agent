# 观澜后端复现

先按 [README](../README.md) 安装核心依赖并激活 Python 3.11 环境，在仓库根目录执行。原演示使用 13 笔订单，第二阶段的 50,000 笔订单是独立模拟数据。切换数据集要重启两个进程并点“新建分析”。本次升级前的会话没有数据集标识，旧令牌会返回 401。

## 本机运行

```bash
python -m ops_agents.fixtures
ZH_DATASET=scale ZH_ORDERS=sqlite python evals/check_scale.py
ZH_DATASET=scale ZH_PROVIDER=qwen ZH_SEARCH=hybrid bash scripts/serve.sh
```

本机 Ollama 需要有 `qwen2.5:3b`。可问“2025年第二季度华南销售额环比和优惠券政策？”，再追问“那华东呢？”。两次环比分别是 +0.60% 和 −3.89%。切回演示库用 `ZH_DATASET=demo ZH_SEARCH=char`，金额按原演示核对。只要本地演示时不必安装向量或重排依赖。

## 严格评测

```bash
uv pip install -c evidence/M5/constraints.txt -c evidence/M8/versions.txt -e '.[dev,vector,rerank]'
ollama pull bge-m3
for mode in char bm25 hybrid qwen dense bge milvus; do
  ZH_DATASET=scale python evals/eval_scale.py "$mode" || break
done
```

`dense` 按 BGE-M3 余弦相似度排序，`bge` 叠加字符和 BM25 分数，`milvus` 将同样的向量计算交给 Milvus Lite。默认在所选数据目录内建立 policy_vectors.db，按候选集内容区分集合。自定义本地文件用 `ZH_MILVUS_URI`，路径以 .db 结尾。若更换嵌入模型版本，请使用新索引路径。每题先按地区与日期过滤，只对同期 12 条政策排序，不能据此推算大规模向量检索性能。

在 Apple Silicon 上，本地神经重排使用 [多语言 MiniLM](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/tree/1427fd652930e4ba29e8149678df786c240d8825) 的 CPU 量化版。脚本校验两个文件的 SHA-256，模型权重不随仓库分发。

```bash
python scripts/fetch_reranker.py
RERANK_DIR="$PWD/data/reranker" python -m uvicorn ops_agents.rerank_service:app --host 127.0.0.1 --port 8080 --no-access-log
```

另开已激活环境的终端运行以下命令。若要把该模式用于网页，在启动服务时同样传入 RERANK_URL 并设 ZH_SEARCH=rerank。

```bash
RERANK_URL=http://127.0.0.1:8080/rerank ZH_DATASET=scale python evals/eval_scale.py rerank
```

网页端在 BGE 或向量库失败时回退到 hybrid。重排服务单独失败时保留 bge 排序。返回文档的 method 记录实际模式。独立评测遇到错误即失败，避免把回退成绩记在其他模型名下。详见 [M8](../evidence/M8/README.md)。

## 存储和观测

- MySQL 8.4 使用独立数据库 eda，导入账号仅需对该库建表、插入与读取。设置 MYSQL_HOST 或 MYSQL_UNIX_SOCKET，按需指定 MYSQL_PORT 和 MYSQL_DATABASE。只在导入进程提供 MYSQL_IMPORT_USER、MYSQL_IMPORT_PASSWORD。分别以 demo 和 scale 执行 `python scripts/import_orders.py`。已有数据会逐行核对，发现差异立即停止。
- 应用只接收有 SELECT 权限的 MYSQL_USER 和 MYSQL_PASSWORD。用 `ZH_DATASET=scale ZH_ORDERS=mysql python evals/check_scale.py` 对照 [24 组基准](../evidence/M7/totals.jsonl)。启动应用时也需设置 ZH_ORDERS=mysql，否则使用 SQLite。
- ZH_REDIS_URL 切换会话存储，未设置时使用本机 SQLite。Redis 保存最近 20 轮完整对话，包括问题、答案和工具结果，写入时续期 24 小时。测试请使用独立 Redis 实例并设置 TEST_REDIS_URL 后运行 `python -m pytest -q`。
- 执行 `ZH_DATASET=demo ZH_SEARCH=char ZH_ORDERS=sqlite python scripts/check_trace.py`，在本机用 Qwen 和 Langfuse 内存导出器核对父子步骤。ZH_TRACE 默认为 0。显式启用时先配置受信任的 LANGFUSE_BASE_URL 及对应凭据。应用只传递状态、步骤名、耗时、用量和失败标志，SDK 还会生成追踪标识和运行环境元数据。处理真实数据前需单独审查服务端与网络设置。
- 远程部署 Ollama、Milvus、Redis、重排或模型服务会改变数据边界。嵌入服务接收问句及候选原文，重排服务接收问句和最多八段原文。DeepSeek 模式会发送问题和生成建议所需的模拟证据。请仅用模拟数据。

## 容器回归

需 Docker 引擎、Compose、空闲端口 8765 和安装了 httpx 的 Python。推荐运行 `CI_OLLAMA=1 bash scripts/check_compose.sh`，在临时卷内下载 Qwen 2.5 3B。默认不设置 CI_OLLAMA 时需宿主机 Ollama 与 qwen2.5:3b。配置使用 Docker Desktop 的 host.docker.internal，需确保容器可连接宿主机模型。基础镜像提供字符、BM25 和 Ollama 路线。Milvus Lite 和神经重排按上文在本地独立验证。

```bash
bash scripts/check_compose.sh --config-only
bash scripts/check_compose.sh
```

第一条只解析配置。第二条使用随机临时项目和独立卷，忽略本地 .env，启动 MySQL、Redis、导入任务和两个 API 服务。运行演示库 HTTP 回归，保留卷停止再启动后重复回归，最后导入扩展库并核对 24 组金额。退出时清理本次临时项目及其卷。单独验证已有演示服务可运行 `python scripts/check_services.py`。实测范围见 [M10](../evidence/M10/README.md)。

## Agent 回归与调度

从仓库根目录运行。任务回归固定使用 demo、SQLite 和 char。切换执行模式需重启应用。模型仅在显式指定 provider 时用于以下评测。

```bash
export ZH_DATASET=demo ZH_ORDERS=sqlite ZH_SEARCH=char
python -m ops_agents.zh_data
ZH_EXECUTION=serial python evals/harness.py
ZH_EXECUTION=dynamic python evals/harness.py
python evals/check_scheduler.py
ZH_EXECUTION=dynamic python evals/harness.py --provider qwen
```

[评分方法](../evidence/M11/README.md)和[并行执行记录](../evidence/M12/README.md)包含原始失败案例及限制。可在 GitHub Actions 手动运行 Compose regression，自动回归工作流 Agent regression 无需 API Key。

## 贡献范围

保留上游英文入口、许可和提交记录。第二阶段扩展包括模拟数据生成、独立题集、多种检索对照、模型回退、数据库迁移、分数据集会话、追踪字段过滤、服务编排和回归脚本。模型、数据库和 SDK 归各自项目所有。所有结果属于个人复现与扩展。
