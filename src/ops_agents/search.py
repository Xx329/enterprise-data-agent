"""Rank only prefiltered policy passages. External model calls are opt-in."""

import json
import os
from functools import lru_cache

import httpx
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer


def grams(s):
    return list(s) + [s[i : i + 2] for i in range(len(s) - 1)]


@lru_cache(maxsize=64)
def embed(texts):
    r = httpx.post(
        os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/embed",
        json={"model": "bge-m3", "input": list(texts)},
        timeout=45,
        trust_env=False,
    )
    r.raise_for_status()
    vectors = np.array(r.json()["embeddings"], dtype=float)
    if vectors.shape != (len(texts), 1024) or not np.isfinite(vectors).all():
        raise ValueError("invalid embeddings")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if np.any(norms < 1e-12) or not np.isfinite(norms).all():
        raise ValueError("invalid embedding norm")
    return vectors / norms


def rerank(query, docs):
    """Score candidate pairs using a local neural rerank service."""
    r = httpx.post(
        os.environ["RERANK_URL"],
        json={"query": query, "texts": [d["text"] for d in docs], "raw_scores": False},
        timeout=30,
        trust_env=False,
    )
    r.raise_for_status()
    items = r.json()
    if (
        not isinstance(items, list)
        or any(
            not isinstance(i, dict)
            or type(i.get("index")) is not int
            or type(i.get("score")) not in (float, int)
            or not np.isfinite(i["score"])
            for i in items
        )
        or sorted(i["index"] for i in items) != list(range(len(docs)))
    ):
        raise ValueError("bad ranks")
    return [
        dict(docs[x["index"]], rerank_score=float(x["score"]))
        for x in sorted(items, key=lambda y: -y["score"])
    ]


def local_rank(query, docs):
    options = {str(i): d["text"] for i, d in enumerate(docs)}
    prompt = (
        "从下面的政策原文中为用户问题选择最相关的一条。只返回编号，无匹配选 none。问题："
        + query
        + "\n"
        + json.dumps(options, ensure_ascii=False)
    )
    r = httpx.post(
        os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/generate",
        json={
            "model": "qwen2.5:3b",
            "stream": False,
            "prompt": prompt,
            "format": {
                "type": "object",
                "properties": {"best": {"type": "string", "enum": [*options, "none"]}},
                "required": ["best"],
            },
            "options": {"temperature": 0, "num_predict": 48},
        },
        timeout=45,
        trust_env=False,
    )
    r.raise_for_status()
    best = json.loads(r.json()["response"])["best"]
    if best == "none":
        return []
    if best not in options:
        raise ValueError("bad index")
    i = int(best)
    return [docs[i], *docs[:i], *docs[i + 1 :]]


def retrieve(docs, query, mode="char", limit=3, strict=False):
    if not docs:
        return []
    texts = tuple(d["text"] for d in docs)
    if mode not in (
        "char",
        "bm25",
        "hybrid",
        "qwen",
        "dense",
        "bge",
        "rerank",
        "milvus",
    ):
        raise ValueError("unknown search mode")
    base = np.zeros(len(texts))
    if mode != "bm25":
        vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3))
        base = (vec.fit_transform(texts) @ vec.transform([query]).T).toarray().ravel()
    score = base
    actual = mode
    if mode != "char":
        raw = BM25Okapi([grams(t) for t in texts]).get_scores(grams(query))
        bm = np.maximum(raw, 0) / max(1e-8, raw.max())
        score = bm if mode == "bm25" else 0.55 * base + 0.45 * bm
        if mode in ("dense", "bge", "milvus", "rerank"):
            try:
                vector = embed((query,))[0]
                if mode == "milvus":
                    from .vector_store import milvus_scores

                    try:
                        dense = milvus_scores(docs, vector)
                    except Exception as exc:
                        raise RuntimeError("vector store unavailable") from exc
                else:
                    dense = embed(texts) @ vector
                score = dense if mode == "dense" else 0.5 * dense + 0.5 * score
            except (
                TypeError,
                OSError,
                KeyError,
                ValueError,
                RuntimeError,
                ImportError,
                httpx.HTTPError,
            ):
                if strict:
                    raise
                actual = "hybrid"
    ranked = [
        dict(docs[i], score=round(float(score[i]), 6), method=actual)
        for i in np.argsort(-score, kind="stable")
        if score[i] > 0
        and (
            actual == "bm25"
            or base[i] > 0
            or (actual in ("dense", "bge", "milvus", "rerank") and dense[i] >= 0.55)
        )
    ]
    if mode == "qwen" and ranked:
        try:
            ranked = local_rank(query, ranked[:8])
        except (KeyError, TypeError, ValueError, httpx.HTTPError):
            if strict:
                raise
            for row in ranked:
                row["method"] = "hybrid"
    if actual == "rerank" and ranked:
        try:
            ranked = rerank(query, ranked[:8])
        except (KeyError, TypeError, ValueError, httpx.HTTPError):
            if strict:
                raise
            for row in ranked:
                row["method"] = "bge"
    return ranked[:limit]
