import importlib
import sqlite3
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.client import ModelClient
from backend.service import Service
from contracts.routes import business


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("QH_DEMO", "1")
    for role in ["ADMIN", "FORECASTER", "CHIEF"]:
        monkeypatch.delenv("QH_" + role + "_PASSWORD", raising=False)
    gateway = ModelClient("http://example.invalid")
    gateway.http.close()
    gateway.http = TestClient(importlib.import_module("model-service.app").app)
    service = Service(tmp_path / "app.db", gateway)
    c = TestClient(business(service))

    def headers(role):
        login = c.post(
            "/api/v1/login", json={"username": role, "password": "qinghe-demo"}
        ).json()
        return {"Authorization": "Bearer " + login["token"]}

    h = {r: headers(r) for r in ("forecaster", "chief", "admin")}

    def req(method, path, data=None, role="forecaster", key=None, code=200):
        response = c.request(
            method,
            "/api/v1/" + path,
            json=data,
            headers={**h[role], "Idempotency-Key": key or uuid.uuid4().hex},
        )
        assert response.status_code == code, response.text
        return response.text if path.endswith((".csv", ".svg")) else response.json()

    return service, req


def test_full_cycle(env):
    s, r = env
    task = r("POST", "forecasts", {"dataset": "event4"}, key="same", code=202)
    assert r("POST", "forecasts", {"dataset": "event4"}, key="same", code=202) == task
    r("POST", "forecasts", {}, key="same", code=409)
    assert s.process_one()
    path = "forecasts/" + task["id"]
    result = r("GET", path)
    assert result["result"]["metrics"]["DC"] > 0.99
    assert r("GET", path + "/chart.svg").count("<polyline") == 2
    assert "RMSE" in r("GET", path + "/errors.csv")
    r("GET", path + "/product", code=409)
    r("POST", path + "/issue", {"comment": "test"}, code=403)
    r("POST", path + "/issue", {"comment": "复核通过"}, "chief")
    assert r("GET", path + "/product")["issuer"] == "chief"
    r("POST", path + "/issue", {"comment": "重复"}, "chief", code=409)
    replay = r("POST", path + "/replay", code=202)
    assert s.process_one()
    res = r("GET", "forecasts/" + replay["id"])
    assert res["snapshot_hash"] == result["snapshot_hash"]
    assert res["result"]["replay_max_diff"] == 0
    with pytest.raises(sqlite3.IntegrityError), s.store.open(True) as db:
        db.execute("DELETE FROM audits")
    assert len(r("GET", "audits?actor=chief")) >= 2


def test_versions_and_scheduler(env):
    s, r = env
    conf = r("GET", "schemes")[0]["versions"][0]["config"]
    r("POST", "schemes", conf, code=403)
    conf.update(name="定时", interval_minutes=1)
    new = r("POST", "schemes", conf, "admin")
    assert len(new["regression"]) == 4
    sid = new["id"]
    path = "schemes/" + str(sid)
    r(
        "POST",
        path + "/versions",
        {**conf, "note": "第二版", "interval_minutes": 0},
        "admin",
    )
    r("POST", path + "/activate/2", role="admin")
    r("POST", path + "/activate/1", role="admin")
    s.schedule(time.time() + 61)
    assert r("GET", "forecasts")[0]["actor"] == "system"
    r("DELETE", path, role="admin", code=409)
    r("POST", "schemes/1/activate/1", role="admin")
    r("DELETE", path, role="admin")
    assert len(r("GET", "schemes")) == 1
    assert s.process_one() and r("GET", "forecasts")[0]["status"] == "done"


def test_outage(env, monkeypatch):
    s, r = env
    uid = r("POST", "forecasts", {"dataset": "example"}, code=202)["id"]
    real = s.client.run

    def offline(*_):
        raise TimeoutError()

    monkeypatch.setattr(s.client, "run", offline)
    s.process_one()
    assert s.detail(uid)["status"] == "failed"
    monkeypatch.setattr(s.client, "run", real)
    second = r("POST", "forecasts/" + uid + "/replay", code=202)["id"]
    s.process_one()
    assert s.detail(second)["result"]["metrics"] is None
    assert len(r("GET", "alerts")) >= 1


def test_ensemble_and_correction(env):
    service, r = env
    r("POST", "forecasts", {"dataset": "example", "correct_until": 1}, code=422)
    r("POST", "forecasts", {"dataset": "event1", "ensemble": True}, code=422)

    def compute(**data):
        fid = r("POST", "forecasts", data, code=202)["id"]
        service.process_one()
        return service.detail(fid)["result"]

    base = compute(dataset="event2", ensemble=True)
    band = base["ensemble"]
    assert len(band["members"]) == 15
    assert band["members"][7]["flow"] == pytest.approx([p["Q"] for p in base["series"]])
    assert all(
        lo <= mid <= hi for lo, mid, hi in zip(band["p05"], band["p50"], band["p95"])
    )
    assert any(a["kind"] == "超警" for a in r("GET", "alerts"))
    fixed = compute(dataset="event2", correct_until=6)
    assert len(fixed["corrections"]) == 6
    assert fixed["series"][0] == base["series"][0]
    assert fixed["series"][1]["Q"] != base["series"][1]["Q"]
