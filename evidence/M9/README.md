# M9 · 会话、数据库与观测

- 在本机从源代码构建 Redis 7.4.2，使用独立 Unix 套接字。测试覆盖会话隔离、刷新读取、24 小时 TTL 及强制过期。单会话使用 Redis 锁串行更新，缓存故障返回 503，避免读到另一个数据库的历史。
- [三轮会话](session.jsonl)使用 50,000 笔模拟订单、Qwen 2.5 3B、独立政策 HTTP 服务与 Redis。首问华南环比 +0.60%，追问华东 −3.89%。四个季度金额与 M7 基准逐一比对，隔离会话收到澄清请求。该结果不适用于原演示库。
- Langfuse 使用真实 SDK 与 OpenTelemetry 内存导出器验证追踪和字段过滤。[联合分析记录](trace.json)中，规划、两次销售查询、政策检索和生成建议共享一个根节点。运行 `python scripts/check_trace.py` 可复查。步骤耗时来自工具记录，追踪在回答生成后集中导出。未对接外部控制台。
- [MySQL 8.4.9 实测](mysql.log)在本机临时数据目录中进行。仅启用私有 Unix 套接字，导入与查询账号分离。两次重启后各自重复导入，分别按行比对 13 笔和 50,000 笔订单。每轮 `ZH_DATASET=scale ZH_ORDERS=mysql python evals/check_scale.py` 输出与 [SQLite 记录](../M7/totals.jsonl)逐字节一致，独立 Python 聚合同时通过。只读用户执行不匹配任何行的 UPDATE 时返回 1142。两轮均通过 Qwen、Redis 和独立政策服务的演示回归，第一轮另查扩展库的跨区追问与会话隔离。
- 这次升级为会话哈希加入数据集标识。SQLite 和 Redis 都拒绝跨数据集访问，原有无标识令牌需新建会话。错误的 ZH_ORDERS 或 ZH_DATASET 不再静默改用默认数据。

[测试结果](tests.log)包含原版测试及新增后端测试。安装可选向量依赖、设置 TEST_REDIS_URL 指向隔离 Redis 后执行 `python -m pytest -q`。未提供这些依赖时，相应集成测试会跳过。详见[运行指南](../../docs/backend.md)。
