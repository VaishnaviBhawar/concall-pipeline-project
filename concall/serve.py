"""Stage 4: REST + WebSocket + UI. The watcher runs in a background thread."""
import asyncio
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from . import db, pipeline


def create_app(watch: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()
        if watch:
            threading.Thread(target=pipeline.watch, args=(stop,), daemon=True).start()
        yield
        stop.set()

    app = FastAPI(title="Concall pipeline", lifespan=lifespan)

    @app.get("/")
    def index():
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    @app.get("/api/summaries")
    def summaries():
        return db.summaries_after(0)

    @app.get("/api/status")
    def status():
        return {"counts": db.status_counts(), "problems": db.problems()}

    @app.websocket("/ws")
    async def feed(socket: WebSocket, since: int | None = None):
        """Sends each new summary. Reconnect with ?since=<last seq> to miss nothing."""
        await socket.accept()
        last = db.latest_seq() if since is None else since

        async def push():
            nonlocal last
            while True:
                for event in db.summaries_after(last):
                    await socket.send_json({"type": "summary", **event})
                    last = event["seq"]
                await asyncio.sleep(1)

        await socket.send_json({"type": "hello", "seq": last})
        sender = asyncio.create_task(push())
        try:
            while True:
                await socket.receive_text()  # only used to notice disconnects
        except WebSocketDisconnect:
            pass
        finally:
            sender.cancel()

    return app
