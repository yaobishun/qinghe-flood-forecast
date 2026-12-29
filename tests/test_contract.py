from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from contracts.mock import app
from contracts.routes import business, model


def test_spec():
    for name, spec in (("openapi", business(None)), ("model-api", model(None))):
        contract = yaml.safe_load(
            (Path("docs") / (name + ".yaml")).read_text(encoding="utf-8")
        )
        assert contract == spec.openapi()


def test_mock():
    c = TestClient(app)
    h = {"Authorization": "Bearer fixture", "Idempotency-Key": "first"}
    assert c.post("/api/v1/forecasts", json={}, headers=h).status_code == 202
    assert c.get("/api/v1/forecasts/demo", headers=h).json()["status"] == "done"
