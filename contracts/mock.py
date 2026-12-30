"""Run with python -m uvicorn contracts.mock:app, export via python -m contracts.mock."""

from pathlib import Path

import yaml

from .routes import business, model


class Fixture:
    def health(self):
        return {"status": "mock"}

    def login(self, data):
        return {"token": "fixture", "role": "forecaster", "username": data.username}

    def identify(self, token):
        return {"username": "fixture", "role": "forecaster"}

    def history(self, page, size, *_):
        return {"items": [], "page": 1, "page_size": size, "total": 0, "anchor": 0}

    def submit(self, user, key, data):
        return {"id": "demo", "status": "queued"}

    def detail(self, fid):
        return {
            "id": fid,
            "status": "done",
            "result": {"series": [{"time": "2023-06-22 00:00", "Q": 10.0}]},
        }

    def __getattr__(self, method):
        if method in ("forecasts", "datasets", "series", "schemes", "alerts", "audits"):
            return lambda *a: []
        if method == "replay":
            return self.submit
        if method == "chart":
            return lambda *_: "<svg/>"
        if method == "export":
            return lambda *_: "time,Q"
        return lambda *a: {}


app = business(Fixture())
if __name__ == "__main__":
    for name, spec in (("openapi", app), ("model-api", model(None))):
        (Path("docs") / (name + ".yaml")).write_text(
            yaml.safe_dump(spec.openapi(), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
