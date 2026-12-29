"""Exercise a running Compose stack using only its public HTTP port."""

import os
import time
import uuid

import httpx

base = os.getenv("QH_URL", "http://127.0.0.1:8080")
c = httpx.Client(base_url=base + "/api/v1/", timeout=20, trust_env=False)


def login(role):
    token = (
        c.post(
            "login",
            json={
                "username": role,
                "password": os.getenv(
                    "QH_" + role.upper() + "_PASSWORD", "qinghe-demo"
                ),
            },
        )
        .raise_for_status()
        .json()["token"]
    )
    c.headers["Authorization"] = "Bearer " + token


def post(path, body, code=200, key=None):
    r = c.post(path, json=body, headers={"Idempotency-Key": key or uuid.uuid4().hex})
    if r.status_code != code:
        raise RuntimeError((path, r.status_code, r.text[:300]))
    return r.json()


def wait(fid):
    for _ in range(360):
        data = c.get("forecasts/" + fid).raise_for_status().json()
        if data["status"] == "done":
            return data
        if data["status"] == "failed":
            raise RuntimeError(data["error"])
        time.sleep(0.5)
    raise TimeoutError(fid)


if __name__ == "__main__":
    start = time.monotonic()
    login("forecaster")
    key = uuid.uuid4().hex
    f = post("forecasts", {"dataset": "event4"}, 202, key)["id"]
    assert post("forecasts", {"dataset": "event4"}, 202, key)["id"] == f
    data = wait(f)
    path = "forecasts/" + f
    assert data["result"]["metrics"]["DC"] > 0.85
    assert c.get(path + "/product").status_code == 409
    post(path + "/issue", {"comment": "越权测试"}, 403)
    assert "<polyline" in c.get(path + "/chart.svg").raise_for_status().text
    assert "RMSE" in c.get(path + "/errors.csv").raise_for_status().text
    clone = wait(post(path + "/replay", {}, 202)["id"])
    assert clone["result"]["replay_max_diff"] == 0
    login("chief")
    post(path + "/issue", {"comment": "课程演示，复核峰值与回放误差"})
    assert c.get(path + "/product").raise_for_status().json()["issuer"] == "chief"
    assert c.get("monitor").raise_for_status().json()["patrol"]
    print(
        "PASS",
        f,
        "DC",
        data["result"]["metrics"]["DC"],
        "replay diff=0",
        "elapsed",
        round(time.monotonic() - start, 2),
        "s",
    )
