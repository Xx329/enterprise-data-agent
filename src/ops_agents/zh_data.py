"""Synthetic fixtures. Keep the original English demo database intact."""

import csv
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2] / "data" / "zh"
DB = ROOT / "sales.db"


def records(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def build(target=DB):
    with TemporaryDirectory(dir=target.parent) as scratch:
        tmp = Path(scratch) / "sales.db"
        with closing(sqlite3.connect(tmp)) as conn, conn:
            conn.execute("""CREATE TABLE orders (
                id INTEGER PRIMARY KEY, region TEXT NOT NULL, paid_on TEXT NOT NULL,
                cents INTEGER NOT NULL CHECK(cents>=0), status TEXT NOT NULL
            ) STRICT""")
            conn.executemany(
                "INSERT INTO orders VALUES (:id,:region,:paid_on,:cents,:status)",
                records("orders.csv"),
            )
        tmp.replace(target)


if __name__ == "__main__":
    build()
    print("已重建中文订单库 data/zh/sales.db")
