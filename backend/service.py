import csv
import io
import json
import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

from qinghe.data import AREA, DT, RANGES, THRESHOLDS

from .catalog import SYSTEM, Catalog, allow
from .extensions import expand, options, warn
from .quality import SETTINGS
from .schemes import Schemes, freeze, version
from .storage import Store, audit, digest, dump, notify, now, one


def enqueue(db, user, snap, source=None, purpose="forecast"):
    uid = uuid.uuid4().hex
    cfg = snap["scheme"]
    db.execute(
        """INSERT INTO forecasts(id,dataset,scheme,version,source,actor,created,status,snapshot,purpose)
      VALUES(?,?,?,?,?,?,?,'queued',?,?)""",
        (
            uid,
            snap["dataset"],
            cfg["scheme"],
            cfg["version"],
            source,
            user["username"],
            now(),
            dump(snap),
            purpose,
        ),
    )
    audit(
        db,
        user["username"],
        {"replay": "快照回放", "retry": "失败重试", "forecast": "发起预报"}[purpose],
        uid,
        source or snap["name"],
    )
    return {"id": uid, "status": "queued"}


class Service(Catalog, Schemes):
    def __init__(self, db_path, client):
        self.store = Store(db_path)
        self.client = client
        self.seed()
        self.seed_scheme()
        with self.store.open(True) as db:
            db.execute("UPDATE forecasts SET status='queued' WHERE status='running'")

    def health(self):
        with self.store.open() as db:
            db.execute("SELECT 1")
        return {"status": "ok"}

    def overview(self):
        with self.store.open() as db:
            cfg = version(db)
        return {
            "model": SETTINGS["model"],
            "thresholds": THRESHOLDS,
            "area": AREA,
            "dt": DT,
            "ranges": RANGES,
            "active": cfg,
            "patrol_seconds": SETTINGS["patrol_seconds"],
        }

    def submit(self, user, key, data):
        allow(user, "forecaster", "chief")

        def run(db):
            if (data.scheme is None) != (data.version is None):
                raise HTTPException(422, "指定方案时须同时提供方案编号和版本号")
            # Compare and freeze inside the same BEGIN IMMEDIATE transaction.
            try:
                cfg = version(db, data.scheme)
            except HTTPException as exc:
                if data.scheme is not None and exc.status_code == 404:
                    raise HTTPException(409, "该方案已归档或不存在，请重新选择") from exc
                raise
            if data.require_active and version(db)["scheme"] != cfg["scheme"]:
                raise HTTPException(409, "默认方案已变更，请核对后再起报")
            if data.version is not None and cfg["version"] != data.version:
                raise HTTPException(409, f"方案已从 v{data.version} 切换到 v{cfg['version']}，请重新确认")
            return enqueue(db, user, options(freeze(db, cfg, data.dataset), data))

        return self.store.write(user, key, "forecast", data.model_dump(), run)

    def replay(self, user, key, fid):
        allow(user, "forecaster", "chief")

        def run(db):
            row = one(db, "SELECT snapshot,status,purpose FROM forecasts WHERE id=?", fid)
            if row["status"] not in ("done", "failed"):
                raise HTTPException(409, "原任务尚未结束")
            retry = row["status"] == "failed" and row["purpose"] != "replay"
            return enqueue(db, user, json.loads(row["snapshot"]), fid, "retry" if retry else "replay")

        return self.store.write(user, key, "replay", fid, run)

    def forecasts(self, limit):
        with self.store.open() as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT f.id,dataset,scheme,version,source,purpose,actor,created,status,error,duration,
                json_extract(snapshot,'$.name') AS name,json_extract(snapshot,'$.scheme.name') AS scheme_name,
                json_extract(result,'$.peak') AS peak,json_extract(result,'$.metrics.DC') AS dc,
                json_extract(result,'$.metrics.RMSE') AS rmse, p.fid IS NOT NULL AS issued
                FROM forecasts f LEFT JOIN products p ON f.id=p.fid ORDER BY f.rowid DESC LIMIT ?""",
                    (limit,),
                )
            ]

    def detail(self, fid):
        with self.store.open() as db:
            r = one(
                db,
                "SELECT f.*,p.fid IS NOT NULL AS issued FROM forecasts f LEFT JOIN products p ON f.id=p.fid WHERE f.id=?",
                fid,
            )
        r["snapshot_hash"] = digest(r["snapshot"])
        r["snapshot"] = json.loads(r["snapshot"])
        r["result"] = json.loads(r["result"]) if r["result"] else None
        return r

    def issue(self, user, key, fid, comment):
        allow(user, "chief")

        def run(db):
            r = one(db, "SELECT * FROM forecasts WHERE id=?", fid)
            if r["purpose"] == "replay":
                raise HTTPException(409, "历史回放仅供复盘，不可签发")
            if (
                r["status"] != "done"
                or db.execute("SELECT * FROM products WHERE fid=?", (fid,)).fetchone()
            ):
                raise HTTPException(409, "预报未完成或已签发")
            snap = json.loads(r["snapshot"])
            result = json.loads(r["result"])
            if result.get("corrections") and "forecast_start" not in result:
                raise HTTPException(409, "该记录采用旧版全场统计，请按新规则重新起报")
            doc = {
                "id": fid,
                "title": "青河流域洪水预报单（虚拟教学）",
                "forecaster": r["actor"],
                "created": r["created"],
                "issued_at": now(),
                "issuer": user["username"],
                "comment": comment,
                "input_hash": digest(r["snapshot"]),
                "scheme": snap["scheme"],
                "dataset": snap["name"],
                "thresholds": snap["thresholds"],
                "result": result,
            }
            db.execute("INSERT INTO products VALUES(?,?)", (fid, dump(doc)))
            audit(db, user["username"], "复核签发", fid, comment)
            notify(
                db,
                "product:" + fid,
                "签发",
                f"{snap['name']} 已签发，洪峰 {result['peak']:.2f} m³/s",
            )
            return {"id": fid, "issued": True}

        return self.store.write(user, key, "issue", [fid, comment], run)

    def product(self, fid):
        with self.store.open() as db:
            row = db.execute(
                "SELECT document FROM products WHERE fid=?", (fid,)
            ).fetchone()
            if not row:
                raise HTTPException(409, "未签发，禁止发布")
            return json.loads(row[0])

    def chart(self, fid):
        from .chart import hydrograph

        r = self.detail(fid)
        if not r["result"]:
            raise HTTPException(409, "任务未完成")
        return hydrograph(r)

    def export(self, fid):
        r = self.detail(fid)
        if not r["result"]:
            raise HTTPException(409, "任务未完成")
        f = io.StringIO()
        writer = csv.writer(f)
        writer.writerow(
            [
                "时间",
                "面雨量(mm)",
                "模拟(m3/s)",
                "实测(m3/s)",
                "误差(m3/s)",
                "DC",
                "RMSE(m3/s)",
                "时段类型",
            ]
        )
        m = r["result"]["metrics"] or {}
        obs = r["snapshot"]["input"]["obs"]
        correction = len(r["result"].get("corrections", []))
        start = len(r["result"]["series"]) - r["result"].get("forecast_count", len(r["result"]["series"]) - correction)
        for_history = r["result"].get("observed_metrics") or {}
        for i, v in enumerate(r["result"]["series"]):
            score = (m if i >= start else for_history) if i >= correction else {}
            writer.writerow(
                [
                    v["time"],
                    v["P"],
                    v["Q"],
                    obs[i] if obs else None,
                    v["Q"] - obs[i] if obs and obs[i] is not None else None,
                    score.get("DC"),
                    score.get("RMSE"),
                    "预报期" if i >= start else ("校正期" if i < correction else "历史期"),
                ]
            )
        return "\ufeff" + f.getvalue()

    def schedule(self, stamp):
        with self.store.open(True) as db:
            r = db.execute(
                "SELECT * FROM schemes WHERE active=1 AND next_run<=?", (stamp,)
            ).fetchone()
            if r:
                cfg = version(db)
                enqueue(db, SYSTEM, freeze(db, cfg))
                db.execute(
                    "UPDATE schemes SET next_run=? WHERE active=1",
                    (stamp + cfg["interval_minutes"] * 60,),
                )

    def compute(self, uid, snap):
        return expand(self.client, uid, snap)

    def process_one(self):
        with self.store.open(True) as db:
            row = db.execute(
                "SELECT * FROM forecasts WHERE status='queued' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if not row:
                return False
            uid = row["id"]
            db.execute("UPDATE forecasts SET status='running' WHERE id=?", (uid,))
        begin = time.monotonic()
        snap = json.loads(row["snapshot"])
        try:
            result = self.compute(uid, snap)
            if row["source"]:
                previous = self.detail(row["source"])["result"]
                if previous:
                    result["replay_max_diff"] = max(
                        abs(a["Q"] - b["Q"])
                        for a, b in zip(
                            previous["series"], result["series"], strict=True
                        )
                    )
            status, body, error = "done", dump(result), None
        except Exception as exc:
            logging.warning("Model job %s: %s", uid, exc)
            status, body, error = (
                "failed",
                None,
                str(exc)
                if isinstance(exc, ValueError)
                else "计算服务暂不可用，请恢复服务后按快照重试",
            )
        with self.store.open(True) as db:
            db.execute(
                "UPDATE forecasts SET status=?,result=?,error=?,duration=? WHERE id=?",
                (status, body, error, time.monotonic() - begin, uid),
            )
            audit(db, "system", "计算完成" if body else "计算失败", uid, error or "")
            if body:
                if row["purpose"] != "replay":
                    warn(db, uid, snap, result)
                if result.get("corrections"):
                    audit(
                        db,
                        "system",
                        "滚动校正",
                        uid,
                        str(len(result["corrections"])) + " 个时段",
                    )
            if error:
                notify(db, "failed:" + uid, "服务", error)
        return True

    def background(self, stop):
        slot = -1
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = None
            while not stop.is_set():
                try:
                    if job is None or job.done():
                        if job is not None and job.exception():
                            logging.error("worker: %s", job.exception())
                        job = pool.submit(self.process_one)
                    t = time.time()
                    current = int(t // SETTINGS["patrol_seconds"])
                    if slot != current:
                        self.patrol(SYSTEM, "patrol-" + str(current))
                        slot = current
                    self.schedule(t)
                except Exception:
                    logging.exception("background task failed")
                stop.wait(0.4)

    def monitor(self):
        with self.store.open() as db:
            summary = [
                dict(r)
                for r in db.execute("""SELECT substr(created,1,10) AS day,count(*) AS total,
                       sum(status='failed') AS failed, sum(status='done') AS done,
                       max(duration) AS max_seconds FROM forecasts GROUP BY day ORDER BY day DESC LIMIT 30""")
            ]
            last = db.execute(
                "SELECT value FROM metadata WHERE key='patrol'"
            ).fetchone()
        try:
            state = self.client.http.get("/health", timeout=2).raise_for_status().json()
        except Exception:
            state = {"status": "offline"}
        return {"model": state, "daily": summary, "patrol": last[0] if last else None}
