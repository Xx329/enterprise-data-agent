"""Single-user local application. Sessions are isolated by random bearer tokens."""

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Lock
from typing import Annotated

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints
from redis.exceptions import RedisError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .backends import sessions
from .providers import adapters
from .telemetry import publish
from .zh_data import DATA
from .zh_graph import build
from .zh_tools import Period, policy

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "data" / "sessions.db"
locks = [Lock() for _ in range(32)]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=280)
    ]


class Search(Period):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=280)
    ]


catalog = FastAPI(title="Policy catalog")


@catalog.post("/search")
def search(body: Search):
    return policy.invoke(body.model_dump())


class PolicyClient:
    def invoke(self, args):
        try:
            r = httpx.post(
                os.getenv("POLICY_URL", "http://127.0.0.1:8766/search"),
                json=args,
                timeout=100
                if os.getenv("ZH_SEARCH")
                in ("bge", "dense", "rerank", "milvus", "qwen")
                else 3,
                trust_env=False,
            )
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, list) or any(
                not isinstance(d, dict)
                or not all(
                    isinstance(d.get(k), str)
                    for k in ("region", "code", "text", "start", "end")
                )
                for d in data
            ):
                raise ValueError("invalid catalog")
            return data
        except httpx.HTTPError:
            raise RuntimeError("policy service unavailable") from None


def connect():
    con = sqlite3.connect(STORE, timeout=5)
    con.execute(
        "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, touched INTEGER, history TEXT)"
    )
    return con


def session_key(token):
    # Legacy sessions had no dataset marker and cannot safely be reassigned.
    return hashlib.sha256(f"{DATA.name}:{token}".encode()).hexdigest()


def session(auth):
    if not auth.startswith("Bearer ") or len(auth) != 50:
        raise HTTPException(401)
    key = session_key(auth[7:])
    cache = sessions()
    if cache is not None:
        value = cache.get("eda:" + key)
        if value is None:
            raise HTTPException(401)
        return key, json.loads(value)
    with closing(connect()) as db:
        row = db.execute(
            "SELECT history FROM sessions WHERE id=? AND touched>?",
            (key, time.time() - 86400),
        ).fetchone()
    if not row:
        raise HTTPException(401)
    return key, json.loads(row[0])


app = FastAPI(title="Enterprise Data Agent")
for service in (app, catalog):
    service.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "testserver", "catalog"],
    )


@app.exception_handler(RedisError)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "会话服务暂时不可用"})


@app.post("/api/session")
def create(body: dict):
    token = secrets.token_urlsafe(32)
    cache = sessions()
    if cache is not None:
        cache.set("eda:" + session_key(token), "[]", ex=86400)
        return {"token": token}
    with closing(connect()) as db, db:
        db.execute("DELETE FROM sessions WHERE touched<?", (time.time() - 86400,))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (session_key(token), time.time(), "[]"),
        )
    return {"token": token}


@app.get("/api/history")
def history(authorization: str = Header(default="")):
    return {"model": adapters()[2], "turns": session(authorization)[1]}


def workflow():
    return (
        build(policy_tool=PolicyClient())
        if os.getenv("POLICY_HTTP") == "1"
        else build()
    )


@app.post("/api/ask")
def query(body: Question, authorization: str = Header(default="")):
    key, _ = session(authorization)
    cache = sessions()
    lock = (
        cache.lock("eda:lock:" + key, timeout=600, blocking_timeout=4)
        if cache is not None
        else locks[int(key[:2], 16) % len(locks)]
    )
    with lock:
        _, turns = session(authorization)
        ctx = turns[-1]["context"] if turns else {}
        result = workflow().invoke(
            {"question": body.question, "context": ctx, "trace": []},
            {"configurable": {"thread_id": key}},
        )
        result["model"] = adapters()[2]
        publish(result)
        if cache is not None:
            if not cache.set(
                "eda:" + key,
                json.dumps((turns + [result])[-20:], ensure_ascii=False),
                ex=86400,
                xx=True,
            ):
                raise HTTPException(401)
            return result
        with closing(connect()) as db, db:
            db.execute(
                "UPDATE sessions SET history=?, touched=? WHERE id=?",
                (
                    json.dumps((turns + [result])[-20:], ensure_ascii=False),
                    time.time(),
                    key,
                ),
            )
        return result


if (ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True))
