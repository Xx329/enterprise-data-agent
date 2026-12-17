import json

from evals.harness import SUITE, grade, offline, run
from ops_agents.graph import ask
from ops_agents.zh_graph import build


def test_independent_checks():
    case = json.loads(SUITE.read_text())[2]
    result = ask(build(router=offline, writer=lambda _: "建议核查订单。"), case["q"])
    assert all(grade(case, result).values())
    result["trace"].append({"tool": "unexpected"})
    assert not grade(case, result)["tools"]
    result["trace"].pop()
    result["trace"][1]["args"]["quarter"] = 4
    result["evidence"]["current"]["cents"] += 1
    result["evidence"]["docs"][0]["text"] = "不相关"
    result["answer"] = result["answer"].replace("-20.00%", "+20.00%")
    checks = grade(case, result)
    assert all(not checks[k] for k in ("args", "sql", "citation", "answer"))


def test_regression_gate():
    class Broken:
        def invoke(self, args):
            raise TimeoutError()

    report = run("offline", sales_tool=Broken())
    assert not report["passed"]
    assert report["metrics"]["sql"] == [0, 6]
    assert report["unchanged"]
