# 本地交付与代码来源

## 可复现性

2026-12-15，从 Git 暂存树导出干净副本，不带工作区密钥、数据库、虚拟环境或前端构建产物。利用本机已缓存的依赖包及 [Python 版本约束](constraints.txt) 和 npm 锁文件重新安装，建库、执行测试、比对检索结果并构建前端。[构建日志](rebuild.log)中的 35 项通过后补充了鉴权失败不重试测试，再在两处执行全套测试。[干净副本](fresh-tests.log)和[工作区](tests.log)均为 36 项通过。Vite 对延迟加载的 ECharts 模块报告 501 kB 体积提示，不影响构建。启动命令与演示步骤见[项目说明](../../README.md)。

通过进程环境向干净副本提供密钥。第一次复测中首问连续失败，原日志无法区分网络与服务端异常，见[失败记录](initial.jsonl)。补充脱敏状态、临时错误等待一秒再试一次及鉴权错误直接停止后，[第二次复测](deepseek.jsonl)通过全部六组断言。其中政策查询经历一次网络异常后恢复，不代表服务始终稳定。

## 贡献边界

| 部分 | 来源和工作内容 |
| --- | --- |
| 原始项目 | 完整克隆 nqasanova/multi-agent-ops-assistant，基准提交 9d5368e1b278c4e8c438e3c0d65c766a3523f794。保留原英文业务图、工具、测试、示例库生成脚本与 MIT 许可 |
| 直接复用 | 中文命令行和评测调用原 graph.ask，中文工具调用原 sql_tools.validate_query，检索实验使用原 Retriever，沿用配置加载逻辑 |
| 本仓库新增 | zh_data、zh_router、zh_tools、zh_graph、zh、providers、api，中文订单与政策、DeepSeek 和 Ollama 适配、会话存储、独立政策 HTTP 接口、网页、测试和实验脚本 |
| 架构参考 | Hybrid RAG Multi-Agent 和 DataPilot 仅作设计参考，未把这两个项目的代码合入仓库 |

执行 `git diff --stat 9d5368e..HEAD` 查看改动。项目定位为开源二次开发与个人技术复现，原项目能力和后续新增成果分别陈述。当前未做公网部署，未使用真实企业数据，未验证 MySQL、Redis、Milvus、BGE、Langfuse 或 Docker Compose 生产环境。
