"""Selectable storage. No silent cross-backend session or financial data fallback."""

import os
from contextlib import closing
from functools import lru_cache

import pymysql
from redis import Redis

from .zh_data import DATA


@lru_cache(maxsize=1)
def sessions():
    url = os.getenv("ZH_REDIS_URL")
    if not url:
        return None
    return Redis.from_url(
        url, decode_responses=True, socket_timeout=3, socket_connect_timeout=3
    )


def mysql(admin=False):
    prefix = "MYSQL_IMPORT_" if admin else "MYSQL_"
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        unix_socket=os.getenv("MYSQL_UNIX_SOCKET"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ[prefix + "USER"],
        password=os.environ[prefix + "PASSWORD"],
        database=os.getenv("MYSQL_DATABASE", "eda"),
        connect_timeout=4,
        read_timeout=10,
        write_timeout=20,
        charset="utf8mb4",
    )


def table():
    return "orders_scale" if DATA.name == "scale" else "orders_demo"


def aggregate(sql, params):
    try:
        with closing(mysql()) as db, db.cursor() as cur:
            cur.execute("START TRANSACTION READ ONLY")
            cur.execute(sql, params)
            count, cents = cur.fetchone()
            return count, int(cents) if cents is not None else None
    except pymysql.MySQLError:
        raise RuntimeError("order backend unavailable") from None
