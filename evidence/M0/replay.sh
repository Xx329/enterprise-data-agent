set -eo pipefail
source .venv/bin/activate
export LLM_PROVIDER=offline
mkdir -p evidence/M0
python -V
python scripts/build_database.py
python -m pytest -q
ops-agents ask "What is the first response target for Helios Energy's open high priority tickets?" -v
python evals/run_eval.py
cp evals/results.md evidence/M0/results.md
git show HEAD:evals/results.md > evals/results.md
python - <<'PY'
from ops_agents.graph import build_graph, ask
g=build_graph()
for q in ['2025 年第二季度华南销售额比第一季度变化了多少？结合政策分析可能原因。','那华东呢？']:
 r=ask(g,q)
 print(q,r['answer'],r['trace'])
PY
git diff --exit-code -- src/ops_agents tests/test_graph.py evals/results.md
