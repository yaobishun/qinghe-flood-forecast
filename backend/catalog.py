import hmac
import json
import os
import secrets
import time
import uuid

from fastapi import HTTPException

from qinghe.data import DATA, HOLDOUT, TRAIN, load

from .quality import SETTINGS, inspect
from .storage import audit, digest, dump, notify, now, one

ROLES = ("forecaster", "chief", "admin")
SYSTEM = {"role": "system", "username": "system"}


def allow(user, *roles):
    if user["role"] not in roles:
        raise HTTPException(403, "当前角色无权执行该操作")


def save_data(db, uid, name, raw, state, actor):
    series, issues = inspect(raw, state)
    db.execute(
        "INSERT INTO datasets VALUES(?,?,?,?,?,?,?,?)",
        (
            uid,
            name,
            now(),
            raw,
            dump(state),
            dump(series),
            dump(issues),
            len(series["time"]),
        ),
    )
    audit(db, actor, "导入数据", uid, f"{name} · {len(issues)} 处异常")
    if issues:
        notify(db, "qc:" + uid, "质控", f"{name} 已隔离，{len(issues)} 处异常")
    return {"id": uid, "issues": issues, "n": len(series["time"])}


def fetch_data(db, uid):
    d = one(db, "SELECT * FROM datasets WHERE id=?", uid)
    for k in ("state", "series", "issues"):
        d[k] = json.loads(d[k])
    return d


def valid_data(db, uid):
    d = fetch_data(db, uid)
    if d["issues"]:
        raise HTTPException(422, "该批次未通过质控，请订正后重新导入")
    return d


class Catalog:
    def seed(self):
        with self.store.open(True) as db:
            # Recheck previously quarantined batches once, without editing any forecast snapshot.
            if not db.execute("SELECT 1 FROM metadata WHERE key='qc_partial_v1'").fetchone():
                for old in db.execute("SELECT * FROM datasets WHERE issues!='[]'").fetchall():
                    series, issues = inspect(old["raw"], json.loads(old["state"]))
                    if not issues:
                        db.execute("UPDATE datasets SET series=?,issues='[]' WHERE id=?",
                                   (dump(series), old["id"]))
                        audit(db, "system", "重新质控", old["id"], "末尾空白流量作为未来时段")
                db.execute("INSERT INTO metadata VALUES('qc_partial_v1',?)", (now(),))
            for i, uid in enumerate((*TRAIN, HOLDOUT), 1):
                if not db.execute(
                    "SELECT 1 FROM datasets WHERE id=?", (uid,)
                ).fetchone():
                    raw = (DATA / "events" / f"{uid}.csv").read_text(
                        encoding="utf-8-sig"
                    )
                    save_data(
                        db,
                        uid,
                        f"第{i}场 · " + ("独立检验" if uid == HOLDOUT else "率定"),
                        raw,
                        load(uid).state,
                        "system",
                    )
            if not db.execute("SELECT 1 FROM datasets WHERE id='example'").fetchone():
                save_data(
                    db,
                    "example",
                    "情景预报 · 无实测",
                    (DATA / "rain_example.csv").read_text(encoding="utf-8-sig"),
                    json.loads((DATA / "state_example.json").read_text()),
                    "system",
                )

    def login(self, data):
        role = data.username
        expected = (
            os.getenv("QH_" + role.upper() + "_PASSWORD") if role in ROLES else None
        )
        if not expected and os.getenv("QH_DEMO", "1") == "1" and role in ROLES:
            expected = "qinghe-demo"
        if not expected or not hmac.compare_digest(
            expected.encode(), data.password.get_secret_value().encode()
        ):
            raise HTTPException(401, "账号或密码不正确")
        token = secrets.token_urlsafe(32)
        with self.store.open(True) as db:
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
            db.execute(
                "INSERT INTO sessions VALUES(?,?,?,?)",
                (
                    digest(token),
                    role,
                    role,
                    time.time() + SETTINGS["session_hours"] * 3600,
                ),
            )
            audit(db, role, "登录", "console")
        return {"username": role, "role": role, "token": token}

    def identify(self, token):
        with self.store.open() as db:
            row = db.execute(
                "SELECT * FROM sessions WHERE token=? AND expires>?",
                (digest(token), time.time()),
            ).fetchone()
            if not row:
                raise HTTPException(401, "会话已过期")
            return dict(row)

    def logout(self, user):
        with self.store.open(True) as db:
            db.execute("DELETE FROM sessions WHERE token=?", (user["token"],))
        return {"ok": True}

    def upload(self, user, key, data):
        allow(user, "forecaster", "admin")
        return self.store.write(
            user,
            key,
            "upload",
            data.model_dump(),
            lambda db: save_data(
                db, uuid.uuid4().hex, data.name, data.csv, data.state, user["username"]
            ),
        )

    def datasets(self):
        with self.store.open() as db:
            return [
                {**dict(r), "issues": json.loads(r["issues"])}
                for r in db.execute(
                    "SELECT id,name,created,n,issues,(SELECT count(*) FROM json_each(datasets.series,'$.obs') WHERE value IS NOT NULL) AS observed FROM datasets ORDER BY rowid DESC"
                )
            ]

    def dataset(self, uid):
        with self.store.open() as db:
            return fetch_data(db, uid)

    def series(self, station, dataset, start, end):
        with self.store.open() as db:
            s = valid_data(db, dataset)["series"]
        k = f"P_{station}(mm)"
        if station not in ("青河", "青河水文站") and k not in s["stations"]:
            raise HTTPException(404, "该批次无此站点")
        return [
            {
                "time": t,
                "P": s["stations"].get(k, s["rain"])[i],
                "EM": s["em"][i],
                "Q": s["obs"][i] if s["obs"] else None,
            }
            for i, t in enumerate(s["time"])
            if (not start or t >= start) and (not end or t <= end)
        ]

    def patrol(self, user, key):
        def run(db):
            bad = 0
            n = 0
            for row in db.execute("SELECT * FROM datasets"):
                n += 1
                _, issues = inspect(row["raw"], json.loads(row["state"]))
                if issues:
                    bad += 1
                    notify(db, "qc:" + row["id"], "质控", row["name"] + " 数据异常")
            audit(
                db, user["username"], "数据巡检", "datasets", f"{n} 批，隔离 {bad} 批"
            )
            db.execute("INSERT OR REPLACE INTO metadata VALUES('patrol',?)", (now(),))
            return {"checked": n, "bad": bad}

        return self.store.write(user, key, "patrol", {}, run)

    def alerts(self):
        with self.store.open() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM alerts ORDER BY rowid DESC LIMIT 200"
                )
            ]

    def audits(self, actor, start, end, limit):
        with self.store.open() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM audits WHERE (?='' OR actor=?) AND at>=? AND at<=? ORDER BY id DESC LIMIT ?",
                    (actor, actor, start, end or "9999", limit),
                )
            ]
