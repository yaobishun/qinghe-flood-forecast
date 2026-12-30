"""Process-local compute queue. Durable snapshots live in the business service."""

import hashlib
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from fastapi import HTTPException

from contracts.routes import model
from qinghe.data import INITIAL, RANGES, ROOT, Event
from qinghe.engine import CHECKS, simulate
from qinghe.metrics import evaluate

VERSION = json.loads((ROOT / "configs/system.json").read_text(encoding="utf-8"))[
    "model"
]


def roll(event, params, steps, gain):
    """Assimilate outlet flow only after emitting the current prediction."""
    if not event.obs or steps >= len(event.time) or gain is None:
        raise ValueError("滚动校正需提供实测、增益并至少留一个预报时段")
    state = event.state
    series = []
    edits = []
    for i in range(len(event.time)):
        segment = replace(
            event,
            state=state,
            time=event.time[i : i + 1],
            rain=event.rain[i : i + 1],
            em=event.em[i : i + 1],
            obs=None,
        )
        row = simulate(segment, params)[0]
        series.append(row)
        state = {k: row[k] for k in ("WU", "WL", "WD", "S", "QS", "QI", "QG", "Q")}
        if i < steps:
            state["Q"] += gain * (event.obs[i] - row["Q"])
            edits.append(
                dict(
                    time=row["time"],
                    before=row["Q"],
                    obs=event.obs[i],
                    after=state["Q"],
                )
            )
    return series, edits


def compute(action, data):
    if action == "calibrate":
        from qinghe.calibration import fit

        with TemporaryDirectory() as tmp:
            return {"params": fit(Path(tmp)), "model": VERSION}
    dates = tuple(datetime.strptime(s, "%Y-%m-%d %H:%M") for s in data.time)
    if not dates or any(
        b - a != timedelta(hours=data.dt) for a, b in zip(dates, dates[1:])
    ):
        raise ValueError("时间间隔不符")
    if data.obs is not None and len(data.obs) != len(dates):
        raise ValueError("实测序列长度不符")
    if action == "evaluate":
        return evaluate(data.model_copy(update={"time": dates}), data.sim)
    if data.model != VERSION:
        raise ValueError("模型版本不匹配，请加载对应镜像")
    if set(data.params) != set(INITIAL) or any(
        not lo <= data.params[k] <= hi for k, (lo, hi) in RANGES.items()
    ):
        raise ValueError("参数缺失或超出范围")
    known = 0
    for i, value in enumerate(data.obs or []):
        if value is None:
            continue
        if value < 0 or i != known:
            raise ValueError("实测应为连续的非负前缀")
        known += 1
    if data.correct_until > known:
        raise ValueError("校正范围超过连续实测时段")
    event = Event(
        "http",
        dates,
        tuple(data.rain),
        tuple(data.em),
        data.obs,
        data.state,
        0.0,
        data.area,
        data.dt,
    )
    if data.correct_until:
        series, edits = roll(event, data.params, data.correct_until, data.gain)
    else:
        series, edits = simulate(event, data.params), []
    q = [r["Q"] for r in series]
    # All public forecast statistics start strictly after the last assimilated sample.
    partial = 0 < known < len(dates)
    start = known if partial else data.correct_until
    horizon = q[start:]
    # Restrict verification to observed points not used for state correction.
    begin = data.correct_until
    obs = data.obs[begin:known] if data.obs else None
    scores = None
    if obs and max(obs) > min(obs):
        validation = replace(event, time=dates[begin:known], obs=obs,
                             rain=event.rain[begin:known], em=event.em[begin:known])
        scores = evaluate(validation, q[begin:known])
    i = start + horizon.index(max(horizon))
    return {
        "corrections": edits,
        "model": VERSION,
        "forecast_start": data.time[start],
        "forecast_count": len(horizon),
        "peak": q[i],
        "peak_time": data.time[i],
        "metrics": None if partial else scores,
        "observed_metrics": scores if partial else None,
        "observed_count": known,
        "balance": {k: max(abs(r[k]) for r in series) for k in CHECKS},
        "series": [
            {
                k: r[k]
                for k in (
                    "time",
                    "P",
                    "EM",
                    "Q",
                    "QS",
                    "QI",
                    "QG",
                    "WU",
                    "WL",
                    "WD",
                    "S",
                )
            }
            for r in series
        ],
    }


class Worker:
    def __init__(self):
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=int(os.getenv("MODEL_THREADS", "4")))
        self.jobs = {}

    def health(self):
        return {"status": "ok", "model": VERSION}

    def enqueue(self, action, data, key):
        digest = hashlib.sha256(
            (action + (data.model_dump_json() if data else "")).encode()
        ).hexdigest()
        uid = uuid.uuid5(uuid.NAMESPACE_URL, key).hex
        with self.lock:
            now = time.monotonic()
            for k, (_, job, stamp) in list(self.jobs.items()):
                if job.done() and now - stamp > 1800:
                    del self.jobs[k]
            if uid in self.jobs and self.jobs[uid][0] != digest:
                raise HTTPException(409, "幂等键冲突")
            if uid not in self.jobs:
                if len(self.jobs) >= 512:
                    finished = next(
                        (k for k, (_, f, _) in self.jobs.items() if f.done()), None
                    )
                    if not finished:
                        raise HTTPException(503, "模型队列繁忙")
                    del self.jobs[finished]
                self.jobs[uid] = (digest, self.pool.submit(compute, action, data), now)
        return {"id": uid, "status": "queued"}

    def job(self, uid):
        with self.lock:
            if uid not in self.jobs:
                raise HTTPException(404, "任务不存在或已过期")
            future = self.jobs[uid][1]
        if not future.done():
            return {"id": uid, "status": "running"}
        try:
            return {"id": uid, "status": "done", "result": future.result()}
        except Exception as exc:
            return {"id": uid, "status": "failed", "error": str(exc)}


app = model(Worker())
