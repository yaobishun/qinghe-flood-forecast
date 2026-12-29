"""Exercise restart recovery, ownership, and preservation of original snapshots."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.service import Service
from contracts.routes import business


def test_session_and_required_headers(env):
    service, _ = env
    c = TestClient(business(service))
    assert c.get("/api/v1/forecasts").status_code == 401
    bad = {"username": "chief", "password": "bad"}
    assert c.post("/api/v1/login", json=bad).status_code == 401
    body = {"username": "forecaster", "password": "qinghe-demo"}
    h = {
        "Authorization": "Bearer " + c.post("/api/v1/login", json=body).json()["token"]
    }
    assert c.post("/api/v1/forecasts", json={}, headers=h).status_code == 422
    assert c.post("/api/v1/logout", headers=h).is_success
    assert c.get("/api/v1/datasets", headers=h).status_code == 401


def test_restart_recovers_interrupted_job(env):
    s, r = env
    fid = r("POST", "forecasts", {}, code=202)["id"]
    initial = s.detail(fid)
    with s.store.open(True) as db:
        db.execute("UPDATE forecasts SET status='running' WHERE id=?", (fid,))
    restored = Service(s.store.path, s.client)
    assert restored.detail(fid)["status"] == "queued"
    assert restored.process_one()
    result = restored.detail(fid)
    assert initial["snapshot_hash"] == result["snapshot_hash"]
    assert result["status"] == "done"
    with pytest.raises(sqlite3.IntegrityError), restored.store.open(True) as db:
        db.execute("UPDATE forecasts SET snapshot='{}' WHERE id=?", (fid,))


def test_invalid_scheme_never_replaces_current_version(env):
    s, r = env
    config = r("GET", "schemes")[0]["versions"][0]["config"]
    config["params"]["SM"] = -1
    r("POST", "schemes/1/versions", config, "admin", code=422)
    assert s.schemes()[0]["selected"] == 1
    assert len(s.schemes()[0]["versions"]) == 1


def test_quarantined_data_cannot_start_forecast(env):
    _, r = env
    d = r("GET", "datasets/example")
    body = {
        "csv": d["raw"].replace(",0.0,", ",-999,", 1),
        "name": "异常测试",
        "state": d["state"],
    }
    uid = r("POST", "datasets", body)["id"]
    r("POST", "forecasts", {"dataset": uid}, code=422)
    assert r("GET", "forecasts") == []
