"""Synthetic fixtures. Keep the original English demo database intact."""

import csv
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from . import config  # noqa: F401 - load local environment before resolving dataset

ROOT = Path(__file__).resolve().parents[2] / "data" / "zh"


def dataset_root():
    dataset = os.getenv("ZH_DATASET", "demo")
    if dataset not in {"demo", "scale"}:
        raise ValueError("ZH_DATASET must be demo or scale")
    return ROOT / "scale" if dataset == "scale" else ROOT


DATA = dataset_root()
DB = DATA / "sales.db"


def records(name, folder=DATA):
    with (folder / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def build(target=DB, folder=DATA):
    with TemporaryDirectory(dir=target.parent) as scratch:
        tmp = Path(scratch) / "sales.db"
        with closing(sqlite3.connect(tmp)) as conn, conn:
            conn.execute("""CREATE TABLE orders (
                id INTEGER PRIMARY KEY, region TEXT NOT NULL, paid_on TEXT NOT NULL,
                cents INTEGER NOT NULL CHECK(cents>=0), status TEXT NOT NULL
            ) STRICT""")
            conn.executemany(
                "INSERT INTO orders VALUES (:id,:region,:paid_on,:cents,:status)",
                records("orders.csv", folder),
            )
        tmp.replace(target)


if __name__ == "__main__":
    build()
    print("已重建中文订单库", DB.relative_to(ROOT.parent))
