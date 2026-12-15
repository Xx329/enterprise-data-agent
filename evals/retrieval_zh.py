"""Fixed small Chinese retrieval challenge, isolated from the live policy catalog."""

import json

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from ops_agents.retrieval import Chunk, Retriever

CASES = [
    ("普通会员实付满五百元免运费。", "会员要买多少才能免运费"),
    ("会员领取优惠券后七天内完成核销。", "优惠券领完几天内用掉"),
    ("新客首单优惠券不可叠加使用。", "第一次下单能否同时用多张券"),
    ("退货退款后优惠券不返还。", "退货后券会退回来吗"),
    ("会员积分按实付金额累计。", "积分如何累计"),
    ("退款到账时间为三个工作日。", "退款要等多久才到账"),
    ("运费险须在付款前购买。", "运费险什么时候买"),
    ("发票在确认收货后开具。", "收货后能开发票吗"),
    ("客户申请换货需要提供订单号。", "换货需要什么信息"),
    ("下单后两天内安排发货。", "订单何时发货"),
    ("会员生日当月可领取专属礼品。", "过生日有礼物吗"),
    ("订单出库之前可修改收货地址。", "送货地址能改吗"),
]


def pairs(t):
    return [t[i : i + 2] for i in range(len(t) - 1)]


def compare():
    docs = [x for x, _ in CASES]
    base = Retriever([Chunk(str(i), "", "", x) for i, x in enumerate(docs)])
    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 3))
    mat = vec.fit_transform(docs)
    actual = TfidfVectorizer(analyzer="char", ngram_range=(2, 3))
    production = actual.fit_transform(docs)
    svd = TruncatedSVD(n_components=8, random_state=42)
    dense = normalize(svd.fit_transform(mat))
    bm = BM25Okapi([pairs(x) for x in docs])

    def rank(scores):
        return [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 1e-8]

    results = []
    for target, (_, q) in enumerate(CASES):
        x = vec.transform([q])
        lexical = (mat @ x.T).toarray().ravel()
        scores = dense @ normalize(svd.transform(x))[0]
        sparse = bm.get_scores(pairs(q))
        hybrid = 0.5 * scores + 0.5 * sparse / max(sparse.max(), 1e-9)
        reranked = sorted(
            rank(hybrid)[:8], key=lambda i: -(lexical[i] + 0.2 * hybrid[i])
        )
        orders = {
            "upstream": [int(c.doc) for c, _ in base.search(q, 5)],
            "char": rank((production @ actual.transform([q]).T).toarray().ravel()),
            "lsa": rank(scores),
            "bm25_lsa": rank(hybrid),
            "rerank": reranked,
        }
        results.append(
            {
                "query": q,
                "target": target,
                "top5": {k: v[:5] for k, v in orders.items()},
            }
        )
    print(
        json.dumps(
            {
                "documents": docs,
                "results": results,
                "metrics": {
                    k: {
                        str(n): sum(r["target"] in r["top5"][k][:n] for r in results)
                        for n in (1, 5)
                    }
                    for k in orders
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    compare()
