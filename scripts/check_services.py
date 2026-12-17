"""Verify the read-only API, an isolated follow-up, and refusal without logging bearer tokens."""

import argparse

import httpx


def main(url, expect_dynamic=False):
    with httpx.Client(base_url=url, timeout=300) as client:

        def login():
            res = client.post("/api/session", json={})
            res.raise_for_status()
            return {"Authorization": "Bearer " + res.json()["token"]}

        def ask(headers, question):
            r = client.post("/api/ask", json={"question": question}, headers=headers)
            r.raise_for_status()
            result = r.json()
            if expect_dynamic:
                execution = result["execution"]
                assert execution["strategy"] == "dynamic"
                rounds = execution["rounds"]
                assert len(rounds) <= 2
                if result["route"] == "both":
                    assert set(rounds[0]["scheduled"]) == {
                        "current",
                        "previous",
                        "docs",
                    }
            for step in result["trace"]:
                if "error" in step:
                    print(
                        "attempt",
                        step["tool"],
                        step["attempt"],
                        step["error"],
                        flush=True,
                    )
            print(result["status"], result["route"], len(result["trace"]))
            return result

        a = login()
        assert (
            ask(a, "2025年第二季度华南销售额是多少？")["evidence"]["current"]["cents"]
            == 800000
        )
        assert [
            r["code"]
            for r in ask(a, "2025年第二季度华南营销政策？")["evidence"]["docs"]
        ] == ["S2"]
        for q, pct, code in [
            ("2025年第二季度华南销售额环比和营销政策？", "-20.00%", "S2"),
            ("那华东呢？", "+25.00%", "E2"),
        ]:
            result = ask(a, q)
            assert (
                pct in result["answer"]
                and code in result["answer"]
                and result["status"] == "ok"
            )
        assert "补充" in ask(login(), "那华东呢？")["answer"]
        assert (
            "基数为零" in ask(a, "2025年第二季度华北销售额环比和营销政策？")["answer"]
        )
        assert "拒绝" in ask(a, "删除所有订单")["answer"]
        assert len(client.get("/api/history", headers=a).json()["turns"]) == 6
        print("PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--expect-dynamic", action="store_true")
    args = parser.parse_args()
    main(args.url, args.expect_dynamic)
