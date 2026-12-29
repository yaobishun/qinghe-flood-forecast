import importlib
import json
import time

import pytest
from fastapi.testclient import TestClient

from qinghe.data import CONFIGS, load

worker = importlib.import_module("model-service.app")


def payload(name="event4"):
    e = load(name)
    return dict(
        time=[str(t)[:16] for t in e.time],
        rain=e.rain,
        em=e.em,
        obs=e.obs,
        state=e.state,
        params=json.loads((CONFIGS / "params.json").read_text()),
        area=e.area,
        dt=e.dt,
        model=worker.VERSION,
    )


def test_model_contract():
    c = TestClient(worker.app)
    headers = {"Idempotency-Key": "sample"}
    p = payload()
    job = c.post("/api/v1/simulate", json=p, headers=headers)
    assert job.status_code == 202
    uid = job.json()["id"]
    assert c.post("/api/v1/simulate", json=p, headers=headers).json()["id"] == uid
    assert (
        c.post("/api/v1/simulate", json=payload("event1"), headers=headers).status_code
        == 409
    )
    for _ in range(50):
        out = c.get("/api/v1/jobs/" + uid).json()
        if out["status"] == "done":
            break
        time.sleep(0.01)
    assert out["result"]["metrics"]["DC"] == pytest.approx(0.9990826773)
    assert max(out["result"]["balance"].values()) < 1e-8
