import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from contracts.routes import business

from .client import ModelClient
from .service import Service

root = Path(__file__).resolve().parents[1]


def create_app():
    client = ModelClient(os.getenv("MODEL_URL", "http://127.0.0.1:8101"))
    ops = Service(os.getenv("QH_DB", str(root / "runtime/qinghe.db")), client)

    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()
        t = threading.Thread(target=ops.background, args=(stop,), daemon=True)
        t.start()
        try:
            yield
        finally:
            stop.set()
            t.join(10)
            client.http.close()

    app = business(ops, lifespan)
    dist = root / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app
