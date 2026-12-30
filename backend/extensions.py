"""Optional scenario calculations. Definitions and correction gain are frozen at submission."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from fastapi import HTTPException

from qinghe.data import DATA, rows

from .quality import SETTINGS
from .storage import notify


def options(snap, data):
    body = snap["input"]
    if data.correct_until:
        if not body["obs"] or data.correct_until >= len(body["time"]):
            raise HTTPException(422, "校正需要实测资料，且必须留出未来时段")
        if any(v is None for v in body["obs"][:data.correct_until]):
            raise HTTPException(422, "校正范围超过连续实测时段")
        body.update(correct_until=data.correct_until, gain=SETTINGS["correction_gain"])
    if data.ensemble:
        pool = rows(DATA / "集合预报情景.csv")
        if any(s["基准场次"] != snap["dataset"] for s in pool) or data.correct_until:
            raise HTTPException(422, "请单独选择第 2 场运行集合预报")
        snap["scenarios"] = [
            dict(
                id=s["情景编号"],
                scale=float(s["降雨缩放系数"]),
                shift=int(s["雨型时移(时段)"]),
            )
            for s in pool
        ]
    return snap


def expand(client, uid, snap):
    x = snap["input"]
    result = client.run(x, uid)
    if "scenarios" not in snap:
        return result

    def run(s):
        p = x["rain"]
        shifted = [
            p[i - s["shift"]] * s["scale"] if 0 <= i - s["shift"] < len(p) else 0.0
            for i in range(len(p))
        ]
        series = client.run({**x, "rain": shifted, "obs": None}, uid + "-" + s["id"])
        return {
            **s,
            "peak": series["peak"],
            "time": series["peak_time"],
            "flow": [r["Q"] for r in series["series"]],
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        members = list(pool.map(run, snap["scenarios"]))
    values = [m["flow"] for m in members]
    p05, p50, p95 = np.percentile(values, [5, 50, 95], axis=0).tolist()
    result["ensemble"] = dict(
        members=members,
        p05=p05,
        p50=p50,
        p95=p95,
        above=[
            sum(m["peak"] >= limit for m in members) for limit in snap["thresholds"]
        ],
    )
    return result


def warn(db, uid, snap, result):
    level = sum(result["peak"] >= v for v in snap["thresholds"])
    if level:
        name = ("警戒", "保证")[level - 1]
        notify(
            db,
            "peak:" + uid,
            "超警",
            f"{snap['name']} · {result['peak_time']} 峰值 {result['peak']:.2f} m³/s，达到{name}流量（教学模拟）",
        )
