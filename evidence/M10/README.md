# M10 · 服务回归

在本机启动两个 Uvicorn 进程，使用 Qwen、演示库、字符检索和真实 Redis，运行 `python scripts/check_services.py --url http://127.0.0.1:19875`。[HTTP 记录](http.log)覆盖六组原验收场景。无匹配政策、禁止写入、信息不足时的 partial 或 stopped 均为预期结果。此处验证的是本机进程，未验证容器重启。
