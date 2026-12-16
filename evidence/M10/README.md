# M10 · 服务回归

在本机启动两个 Uvicorn 进程，使用 Qwen、演示库、字符检索和真实 Redis，运行 `python scripts/check_services.py --url http://127.0.0.1:19875`。[HTTP 记录](http.log)覆盖六组原验收场景。无匹配政策、禁止写入、信息不足时的 partial 或 stopped 均为预期结果。此处验证的是本机进程，未验证容器重启。

## 2026-12-16 回归

- [DeepSeek Flash](deepseek.log)使用演示库、SQLite、独立政策 HTTP 服务和 Redis 复测通过。发送内容为模拟数据，本次产生 API 用量。
- [MySQL 两轮重启](../M9/mysql.log)使用 Qwen。每轮重启数据库后重新启动应用及政策服务，Redis 进程保持运行。各轮覆盖六组场景，另加一次隔离会话请求。
- 使用独立 Docker Compose v5.8.1 运行 `bash scripts/check_compose.sh --config-only`，基础与存储组合配置均解析成功。本机为 8 GB 内存的 Apple Silicon，未安装 Docker 引擎。尚未验证镜像构建、容器健康检查和卷持久化。完整命令见[运行指南](../../docs/backend.md)，M10 待容器环境验收。
