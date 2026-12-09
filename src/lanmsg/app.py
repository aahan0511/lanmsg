from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from lanmsg.hub import JOIN_TIMEOUT, Conn, Hub

WEB_DIR = Path(__file__).parent / "web"


async def _reader(ws: WebSocket, hub: Hub, conn: Conn) -> None:
    while not conn.closed:
        try:
            if conn.room is None:
                msg = await asyncio.wait_for(ws.receive(), JOIN_TIMEOUT)
            else:
                msg = await ws.receive()
        except asyncio.TimeoutError:
            hub.join(conn, None)
            return
        if msg["type"] == "websocket.disconnect":
            return
        raw = msg.get("text")
        if raw is None:
            raw = msg.get("bytes")
        hub.handle_raw(conn, raw)


async def _writer(ws: WebSocket, conn: Conn) -> None:
    while True:
        while conn.outbox:
            frame = conn.outbox.popleft()
            await ws.send_text(json.dumps(frame, separators=(",", ":")))
        if conn.closed:
            await ws.close(conn.close_code or 1000)
            return
        conn.wake.clear()
        await conn.wake.wait()


def create_app(hub: Hub) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.hub = hub

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        ip = ws.client.host if ws.client else "?"
        conn = hub.connect(ip)
        tasks = [
            asyncio.create_task(_reader(ws, hub, conn)),
            asyncio.create_task(_writer(ws, conn)),
            asyncio.create_task(conn.closed_ev.wait()),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if tasks[0] in done and not conn.closed:
                conn.close(1000)  # client went away
            if tasks[1] not in done:
                # flush error + close frame; give up on stuck (slow) clients
                await asyncio.wait({tasks[1]}, timeout=2.0)
        finally:
            # leave before awaiting: handler may itself be cancelled (shutdown, test teardown)
            hub.leave(conn)
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app
