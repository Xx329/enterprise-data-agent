# M0 上游复现

上游为 [nqasanova/multi-agent-ops-assistant](https://github.com/nqasanova/multi-agent-ops-assistant/tree/9d5368e1b278c4e8c438e3c0d65c766a3523f794)。原作者 Natavan Hasanova，保留仓库根目录的 MIT LICENSE。以下步骤在该提交的干净副本中执行，先将本目录复制到副本的 evidence/M0。脚本会重建模拟库并重新生成上游评测文件，请勿在有未保存修改的副本执行。

```bash
uv venv --python 3.11
uv pip install -c evidence/M0/constraints.txt -e '.[dev]'
bash evidence/M0/replay.sh
```

原始记录见 [run.log](run.log) 和 [逐题评测](results.md)。上游单测含脚本模拟模型，离线评测基于英文规则。所有分数只描述上游提供的合成数据与题集，不能作为中文能力或个人优化成果。

## 2026-12-15 实测

Python 3.11.16，依赖一致性检查通过。原始单测 21/21，英文离线路由 23/24，文档召回 14/15，答案匹配 22/24，审核通过 24/24。审核通过不能保证答案正确。中文首问与追问均没有进入查询或检索节点。

另用本地 Ollama 运行 `python evidence/M0/real.py`，通过原图的模型参数注入 Qwen 2.5 3B，见 [原始记录](qwen.log)。这两问用于观察能力缺口，未计入英文离线结果。

原版 Qwen 在首问生成 SQLite 不支持的 YEAR 函数，未成功查数。追问未找到华东数据，引用审核连续两次拒绝。两轮均未达中文验收标准。下一步使用独立的中文订单和政策对照集。
