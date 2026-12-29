import importlib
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
