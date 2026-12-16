"""Optional Milvus Lite index, scoped by a fingerprint of eligible policy rows."""

import hashlib
import json
import os
from functools import lru_cache
from threading import Lock

import numpy as np

from .search import embed
from .zh_data import DATA

guard = Lock()


@lru_cache(maxsize=1)
def client():
    from pymilvus import MilvusClient

    return MilvusClient(uri=os.getenv("ZH_MILVUS_URI", str(DATA / "policy_vectors.db")))


def milvus_scores(docs, query):
    fingerprint = hashlib.sha256(json.dumps(docs, sort_keys=True).encode()).hexdigest()[
        :20
    ]
    name = "policies_" + fingerprint
    with guard:
        db = client()
        if not db.has_collection(collection_name=name):
            vectors = embed(tuple(row["text"] for row in docs))
            db.create_collection(
                collection_name=name,
                dimension=1024,
                metric_type="COSINE",
                consistency_level="Strong",
            )
            try:
                db.insert(
                    collection_name=name,
                    data=[
                        {"id": i, "vector": v.tolist()} for i, v in enumerate(vectors)
                    ],
                )
                db.flush(collection_name=name)
            except Exception:
                db.drop_collection(collection_name=name)
                raise
        # A persisted collection can be released when the process restarts.
        db.load_collection(collection_name=name)
        rows = db.search(collection_name=name, data=[query.tolist()], limit=len(docs))[
            0
        ]
        if sorted(int(r["id"]) for r in rows) != list(range(len(docs))):
            raise RuntimeError("incomplete vector index")
        scores = np.zeros(len(docs))
        for row in rows:
            scores[int(row["id"])] = float(row["distance"])
        if not np.isfinite(scores).all():
            raise RuntimeError("invalid vector scores")
        return scores
