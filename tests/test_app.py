import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from lanmsg.app import create_app
from lanmsg.hub import Hub

R1 = "c" * 32
NONCE = "A" * 32
BOX = "Ym94"


def wait_empty(get, timeout=2.0):
    """Server-side disconnect cleanup runs async after the client closes."""
    deadline = time.monotonic() + timeout
    while get() and time.monotonic() < deadline:
        time.sleep(0.01)
    return not get()


@pytest.fixture
def hub():
    return Hub()


@pytest.fixture
def client(hub):
    return TestClient(create_app(hub))


def test_index(client):
    r = client.get("/")
    assert r.status_code == 200 and "lanmsg" in r.text
    assert client.get("/docs").status_code == 404


def test_relay_over_ws(client, hub):
    with client.websocket_connect("/ws") as a, client.websocket_connect("/ws") as b:
        a.send_json({"t": "join", "room": R1, "v": 1})
        assert a.receive_json() == {"t": "joined", "count": 1}
        b.send_json({"t": "join", "room": R1, "v": 1})
        assert b.receive_json() == {"t": "joined", "count": 2}
        assert a.receive_json() == {"t": "presence", "count": 2}
        a.send_json({"t": "msg", "n": NONCE, "c": BOX})
        assert b.receive_json() == {"t": "msg", "n": NONCE, "c": BOX}
        b.send_json({"t": "ping"})
        assert b.receive_json() == {"t": "pong"}
    assert wait_empty(lambda: hub.rooms)


def test_bad_join_closes(client):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"t": "join", "room": "nope", "v": 1})
        assert ws.receive_json()["code"] == "bad_join"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 1008


def test_kick_closes(client, hub):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"t": "join", "room": R1, "v": 1})
        ws.receive_json()
        (conn_id,) = hub.conns
        hub.kick(conn_id)
        assert ws.receive_json()["code"] == "kicked"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 1008
    assert wait_empty(lambda: hub.conns)


def test_locked_close_code(client, hub):
    hub.set_locked(True)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"t": "join", "room": R1, "v": 1})
        assert ws.receive_json()["code"] == "locked"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 1013


def test_leave_runs_when_handler_cancelled(hub, monkeypatch):
    import asyncio

    import lanmsg.app as app_mod

    orig = app_mod._reader

    async def slow_reader(ws, hub, conn):
        await orig(ws, hub, conn)
        await asyncio.sleep(0.3)  # teardown cancels handler while this sleeps

    monkeypatch.setattr(app_mod, "_reader", slow_reader)
    client = TestClient(create_app(hub))
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"t": "join", "room": R1, "v": 1})
        ws.receive_json()
    assert wait_empty(lambda: hub.rooms)
