import json
import time

from fastapi import HTTPException

from qinghe.data import AREA, CONFIGS, DT, RANGES, ROOT, THRESHOLDS, rows

from .catalog import allow, valid_data
from .quality import SETTINGS
from .storage import audit, dump, now, one


def version(db, sid=None, v=None):
    if sid is None:
        sid = one(db, "SELECT id FROM schemes WHERE active=1")["id"]
    s = one(db, "SELECT * FROM schemes WHERE id=? AND archived=0", sid)
    number = s["selected"] if v is None else v
    row = one(db, "SELECT * FROM versions WHERE sid=? AND version=?", sid, number)
    return {**json.loads(row["config"]), "scheme": sid, "version": number}


def freeze(db, scheme, uid=None):
    d = valid_data(db, uid or scheme["dataset"])
    x = d["series"]
    body = {k: x[k] for k in ("time", "rain", "em", "obs")}
    body.update(
        state=d["state"],
        params=scheme["params"],
        model=scheme["model"],
        area=AREA,
        dt=DT,
    )
    if body["state"]["S"] > body["params"]["SM"]:
        raise HTTPException(422, "期初自由水超过方案容量")
    return {
        "dataset": d["id"],
        "name": d["name"],
        "raw": d["raw"],
        "scheme": scheme,
        "thresholds": THRESHOLDS,
        "input": body,
    }


class Schemes:
    def seed_scheme(self):
        with self.store.open(True) as db:
            if db.execute("SELECT id FROM schemes").fetchone():
                return
            params = json.loads((CONFIGS / "params.json").read_text())
            config = {
                "name": "青河标准方案",
                "params": params,
                "model": SETTINGS["model"],
                "dataset": SETTINGS["default_event"],
                "interval_minutes": 0,
                "note": "一期固定基准",
            }
            db.execute("INSERT INTO schemes(id,active,selected) VALUES(1,1,1)")
            db.execute(
                "INSERT INTO versions VALUES(1,1,?,?,?)",
                (dump(config), now(), "system"),
            )

    def schemes(self):
        with self.store.open() as db:
            out = []
            for row in db.execute(
                "SELECT * FROM schemes WHERE archived=0 ORDER BY active DESC,id DESC"
            ):
                versions = [
                    {**dict(r), "config": json.loads(r["config"])}
                    for r in db.execute(
                        "SELECT * FROM versions WHERE sid=? ORDER BY version DESC",
                        (row["id"],),
                    )
                ]
                out.append(
                    {
                        **dict(row),
                        "versions": versions,
                        "current": version(db, row["id"]),
                    }
                )
            return out

    def validate(self, data):
        if data.model != SETTINGS["model"] or data.params.keys() != RANGES.keys():
            raise HTTPException(422, "模型未注册或参数不完整")
        for k, (lo, hi) in RANGES.items():
            if not lo <= data.params[k] <= hi:
                raise HTTPException(422, f"{k} 应在 {lo} 至 {hi} 之间")
        scores = {}
        for row in rows(ROOT / "tests/golden/scores.csv"):
            if row["params"] != "fitted":
                continue
            uid = row["event"]
            with self.store.open() as db:
                payload = freeze(db, data.model_dump(), uid)["input"]
            try:
                dc = self.client.run(payload)["metrics"]["DC"]
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            except Exception as exc:
                raise HTTPException(503, "模型暂不可用，未更改方案") from exc
            if dc < float(row["DC"]) - SETTINGS["dc_drop_limit"]:
                raise HTTPException(422, f"{uid} 未通过回归，拒绝保存")
            scores[uid] = round(dc, 6)
        if len(scores) != 4:
            raise HTTPException(503, "回归基准不完整")
        return scores

    def write_scheme(self, user, key, data, sid):
        allow(user, "admin")
        payload = [sid, data.model_dump()]
        cached = self.store.cached(user, key, "scheme", payload)
        if cached is not None:
            return cached
        scores = self.validate(data)

        def run(db):
            freeze(db, data.model_dump())
            if sid is None:
                num = db.execute(
                    "INSERT INTO schemes(active,selected) VALUES(0,1)"
                ).lastrowid
            else:
                num = version(db, sid)["scheme"]
            v = db.execute(
                "SELECT coalesce(max(version),0)+1 FROM versions WHERE sid=?", (num,)
            ).fetchone()[0]
            db.execute(
                "INSERT INTO versions VALUES(?,?,?,?,?)",
                (num, v, dump(data.model_dump()), now(), user["username"]),
            )
            audit(
                db,
                user["username"],
                "保存方案",
                num,
                f"v{v} · {data.note} · {dump(scores)}",
            )
            return {"id": num, "version": v, "regression": scores}

        return self.store.write(user, key, "scheme", payload, run)

    def activate(self, user, key, sid, v):
        allow(user, "admin")

        def run(db):
            cfg = version(db, sid, v)
            if cfg["model"] != SETTINGS["model"]:
                raise HTTPException(409, "请先部署相应模型版本")
            interval = cfg["interval_minutes"] * 60
            db.execute("UPDATE schemes SET active=0,next_run=NULL WHERE active=1")
            db.execute(
                "UPDATE schemes SET active=1,selected=?,next_run=? WHERE id=?",
                (v, time.time() + interval if interval else None, sid),
            )
            audit(db, user["username"], "切换方案", sid, f"v{v}")
            return cfg

        return self.store.write(user, key, "activate", [sid, v], run)

    def archive(self, user, key, sid):
        allow(user, "admin")

        def run(db):
            version(db, sid)
            if db.execute("SELECT active FROM schemes WHERE id=?", (sid,)).fetchone()[
                0
            ]:
                raise HTTPException(409, "请先切换到另一方案")
            db.execute("UPDATE schemes SET archived=1 WHERE id=?", (sid,))
            audit(db, user["username"], "归档方案", sid)
            return {"id": sid}

        return self.store.write(user, key, "archive", sid, run)
