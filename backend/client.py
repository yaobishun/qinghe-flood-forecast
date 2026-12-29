"""HTTP boundary for independent model processes."""

import time
import uuid

import httpx

from .quality import SETTINGS


class ModelClient:
    def __init__(self, base_url):
        self.http = httpx.Client(base_url=base_url, timeout=5, trust_env=False)

    def run(self, payload, uid=None):
        r = self.http.post(
            "/api/v1/simulate",
            json=payload,
            headers={"Idempotency-Key": uid or uuid.uuid4().hex},
        )
        r.raise_for_status()
        key = r.json()["id"]
        deadline = time.monotonic() + SETTINGS["timeout_seconds"]
        while time.monotonic() < deadline:
            reply = self.http.get("/api/v1/jobs/" + key)
            reply.raise_for_status()
            data = reply.json()
            if data["status"] == "done":
                result = data["result"]
                if (
                    result["model"] != payload["model"]
                    or [s["time"] for s in result["series"]] != payload["time"]
                ):
                    raise ValueError("模型返回版本或时间序列不匹配")
                return result
            if data["status"] == "failed":
                raise ValueError(data["error"])
            time.sleep(0.12)
        raise TimeoutError("模型超时")
