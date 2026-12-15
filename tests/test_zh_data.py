import sqlite3
from contextlib import closing

from ops_agents.zh_data import build, records


def test_rebuild(tmp_path):
    db = tmp_path / "sales.db"
    for _ in range(2):
        build(db)
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("SELECT count(*) FROM orders").fetchone() == (13,)
            for start, end, expected in [
                (
                    "2025-01-01",
                    "2025-03-31",
                    {"华南": 1000000, "华东": 1200000, "华北": 0},
                ),
                (
                    "2025-04-01",
                    "2025-06-30",
                    {"华南": 800000, "华东": 1500000, "华北": 350000},
                ),
            ]:
                totals = conn.execute(
                    """SELECT region,sum(cents) FROM orders
                    WHERE status='完成' AND paid_on BETWEEN ? AND ? GROUP BY region""",
                    (start, end),
                )
                assert dict(totals) == expected


def test_policy_dates():
    rows = records("policies.csv")
    assert len({p["code"] for p in rows}) == len(rows) == 4
    for date, ids in [
        ("2025-03-31", {"S1", "E1"}),
        ("2025-04-01", {"S2", "E2"}),
        ("2025-06-30", {"S2", "E2"}),
        ("2025-07-01", set()),
    ]:
        assert {p["code"] for p in rows if p["start"] <= date <= p["end"]} == ids
