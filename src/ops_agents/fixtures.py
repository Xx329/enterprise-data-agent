"""Reproducible synthetic workload, separate from the original demonstration."""

import csv
from datetime import date, timedelta
from pathlib import Path
from random import Random

from .zh_data import ROOT

REGIONS = ("华南", "华东", "华北")
RULES = {
    "welcome": "新客首单优惠券每笔限用一张，禁止叠加。",
    "invoice": "付款后 {n} 个工作日内发送电子发票。",
    "refund": "整单退款后未到期的优惠券原路退回。",
    "shipping": "订单实付金额达到 {amount} 元可免运费。",
    "birthday": "生日当月可领取会员礼品一份。",
    "points": "会员积分按实付金额计算，每元积一分。",
    "insurance": "运费险仅支持在支付前投保。",
    "exchange": "申请换货需提供订单编号和商品照片。",
    "address": "包裹出库前允许修改收货地址。",
    "dispatch": "仓库将在下单后 {n} 天内发货。",
    "expiry": "会员优惠券自领取之日起 {n} 日内核销，过期作废。",
    "discount": "满减活动与会员折扣不可同时使用。",
}


def generate(folder: Path = ROOT / "scale", count=50000, seed=20261215):
    rng = Random(seed)
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "orders.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["id", "region", "paid_on", "cents", "status"])
        for i in range(1, count + 1):
            day = date(2024, 1, 1) + timedelta(days=rng.randrange(731))
            writer.writerow(
                [
                    i,
                    rng.choice(REGIONS),
                    day,
                    rng.randint(50, 200000),
                    rng.choice(["完成"] * 8 + ["退款", "取消"]),
                ]
            )
    with (folder / "policies.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["code", "region", "start", "end", "text"])
        for ri, region in enumerate(REGIONS):
            for i in range(8):
                year, q = 2024 + i // 4, i % 4 + 1
                begin = date(year, 3 * q - 2, 1)
                end = date(year + q // 4, 3 * (q % 4) + 1, 1) - timedelta(days=1)
                for topic, template in RULES.items():
                    writer.writerow(
                        [
                            f"{region}-{year}Q{q}-{topic}",
                            region,
                            begin,
                            end,
                            template.format(
                                n=1 + (ri + i) % 5, amount=100 * (1 + ri + q)
                            ),
                        ]
                    )


if __name__ == "__main__":
    generate()
    from .zh_data import build

    build(ROOT / "scale" / "sales.db", ROOT / "scale")
