# M10 · 服务回归

在本机启动两个 Uvicorn 进程，使用 Qwen、演示库、字符检索和真实 Redis，运行 `python scripts/check_services.py --url http://127.0.0.1:19875`。[HTTP 记录](http.log)覆盖六组原验收场景。无匹配政策、禁止写入、信息不足时的 partial 或 stopped 均为预期结果。此处验证的是本机进程，未验证容器重启。

## 2026-12-16 回归

- [DeepSeek Flash](deepseek.log)使用演示库、SQLite、独立政策 HTTP 服务和 Redis 复测通过。发送内容为模拟数据，本次产生 API 用量。
- [MySQL 两轮重启](../M9/mysql.log)使用 Qwen。每轮重启数据库后重新启动应用及政策服务，Redis 进程保持运行。各轮覆盖六组场景，另加一次隔离会话请求。
- 使用独立 Docker Compose v5.8.1 运行 `bash scripts/check_compose.sh --config-only`，基础与存储组合配置均解析成功。本机为 8 GB 内存的 Apple Silicon，未安装 Docker 引擎。尚未验证镜像构建、容器健康检查和卷持久化。完整命令见[运行指南](../../docs/backend.md)，M10 待容器环境验收。

## 2026-12-17 Linux 容器验收

[首次干净环境运行](https://github.com/Xx329/enterprise-data-agent/actions/runs/49995653138)使用 Ubuntu、2 个逻辑处理器、7.7 GiB 内存和 Docker Compose v5.1.3。这是运行器配置，未测最低资源需求。运行 `CI_OLLAMA=1 bash scripts/check_compose.sh`，在项目网络内拉取 Qwen 2.5 3B，构建应用、政策服务和导入器，启动 MySQL、Redis 和 Ollama。首次启动和保留卷重新创建容器后均通过六组场景及独立会话检查。随后导入 5 万笔扩展订单，24 组结果与 M7 逐行一致。[脱敏记录](linux.log)保留两轮状态。结束后删除临时项目卷。每轮使用新会话，未测试原浏览器令牌跨重启恢复。

[动态版最终复测](https://github.com/Xx329/enterprise-data-agent/actions/runs/49997572633)在 868dced 上重新构建并启用 --expect-dynamic，核对联合任务首轮包含 current、previous 和 docs。两轮 HTTP 和重启后的 24 组订单核对均通过。[日志摘要](dynamic.log)显示每轮有两次首次建议生成失败，分别为 TimeoutError 和 ValueError，第二次受限重试均成功。低资源环境仍有延迟风险。华北基数为零且无政策，其 partial 为预期行为。
