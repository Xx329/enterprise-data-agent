"""One-time import with dedicated credentials. Never replace an existing table."""

from contextlib import closing

from ops_agents.backends import mysql, table
from ops_agents.zh_data import records


def main():
    name = table()
    rows = records("orders.csv")
    with closing(mysql(admin=True)) as conn, conn.cursor() as cur:
        cur.execute(
            f"CREATE TABLE IF NOT EXISTS {name} (id BIGINT PRIMARY KEY,region VARCHAR(12) NOT NULL,paid_on DATE NOT NULL,cents BIGINT UNSIGNED NOT NULL,status VARCHAR(12) NOT NULL,INDEX region_date(region,paid_on)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
        cur.execute(f"SELECT id,region,paid_on,cents,status FROM {name} ORDER BY id")
        existing = cur.fetchall()
        if existing:
            if len(existing) != len(rows) or any(
                tuple(map(str, item)) != tuple(r.values())
                for item, r in zip(existing, rows)
            ):
                raise ValueError(
                    "Existing table differs from fixture. Refusing to replace data."
                )
            print("Verified existing table", name, len(rows))
            return
        cur.executemany(
            f"INSERT INTO {name} VALUES (%(id)s,%(region)s,%(paid_on)s,%(cents)s,%(status)s)",
            rows,
        )
        cur.execute(f"SELECT count(*), sum(cents) FROM {name}")
        if cur.fetchone() != (len(rows), sum(int(r["cents"]) for r in rows)):
            raise ValueError("order import verification failed")
        conn.commit()
        print(name, len(rows))


if __name__ == "__main__":
    main()
