import base64
import json
import re
from pathlib import Path

import pytest
from nacl.public import Box, PrivateKey, PublicKey

from lanmsg.hub import FATAL, MAX_BAD_FRAMES, Hub, Settings

R1 = "a" * 32
R2 = "b" * 32
NONCE = base64.b64encode(b"\0" * 24).decode()
BOX = base64.b64encode(b"ciphertext-bytes").decode()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def hub(clock):
    return Hub(clock=clock)


def frames(conn):
    out = list(conn.outbox)
    conn.outbox.clear()
    return out


def join(hub, room=R1, ip="10.0.0.1"):
    c = hub.connect(ip)
    hub.handle_raw(c, json.dumps({"t": "join", "room": room, "v": 1}))
    return c


def msg(hub, c, n=NONCE, b=BOX):
    hub.handle_raw(c, json.dumps({"t": "msg", "n": n, "c": b}))


def err_code(conn):
    errs = [f["code"] for f in frames(conn) if f["t"] == "error"]
    return errs[-1] if errs else None


def test_join_and_relay(hub):
    a = join(hub)
    assert frames(a) == [{"t": "joined", "count": 1}]
    b = join(hub, ip="10.0.0.2")
    assert frames(b) == [{"t": "joined", "count": 2}]
    assert frames(a) == [{"t": "presence", "count": 2}]
    msg(hub, a)
    assert frames(b) == [{"t": "msg", "n": NONCE, "c": BOX}]
    assert frames(a) == []


def test_rooms_isolated(hub):
    a, b = join(hub, R1), join(hub, R2)
    frames(a)
    frames(b)
    msg(hub, a)
    assert frames(b) == []


def test_leave_presence_and_cleanup(hub):
    a, b = join(hub), join(hub)
    frames(a)
    hub.leave(b)
    assert frames(a) == [{"t": "presence", "count": 1}]
    hub.leave(a)
    assert hub.rooms == {} and hub.conns == {}
    hub.leave(a)  # idempotent


@pytest.mark.parametrize(
    "frame,code",
    [
        ({"t": "msg"}, "bad_join"),
        ({"t": "join", "room": "XYZ", "v": 1}, "bad_join"),
        ({"t": "join", "room": R1}, "bad_join"),
        ({"t": "join", "room": R1, "v": 2}, "version"),
        (None, "bad_join"),
    ],
)
def test_bad_join(hub, frame, code):
    c = hub.connect("10.0.0.1")
    hub.handle_raw(c, "not json" if frame is None else json.dumps(frame))
    assert err_code(c) == code and c.closed and c.close_code == FATAL[code]
    assert hub.rooms == {}


def test_bad_frames_then_close(hub):
    c = join(hub)
    frames(c)
    for bad in [{"t": "nope"}, {"t": "msg", "n": "!!", "c": BOX}, {"t": "msg", "n": BOX, "c": BOX}]:
        hub.handle_raw(c, json.dumps(bad))
        assert err_code(c) == "bad_frame" and not c.closed
    hub.handle_raw(c, json.dumps({"t": "ping"}))
    assert frames(c) == [{"t": "pong"}]
    for _ in range(MAX_BAD_FRAMES):
        hub.handle_raw(c, b"binary")
    assert c.closed and c.close_code == 1008
    assert hub.rooms == {}


def test_too_big(hub):
    c = join(hub)
    hub.handle_raw(c, "x" * (64 * 1024 + 1))
    assert err_code(c) == "too_big" and c.close_code == 1009


def test_rate_limit(hub, clock):
    hub.settings.rate = (3, 3.0)
    a, b = join(hub), join(hub)
    frames(a)
    frames(b)
    for _ in range(4):
        msg(hub, a)
    assert len(frames(b)) == 3
    assert err_code(a) == "rate_limited" and not a.closed
    clock.t += 1.0
    msg(hub, a)
    assert len(frames(b)) == 1


@pytest.mark.parametrize(
    "setup,code",
    [
        (lambda h: h.banned_ips.add("10.0.0.1"), "banned"),
        (lambda h: h.set_locked(True), "locked"),
        (lambda h: setattr(h.settings, "max_total", 0), "server_full"),
        (lambda h: setattr(h.settings, "max_conns_ip", 0), "server_full"),
        (lambda h: h.banned_rooms.add(R1), "room_banned"),
        (lambda h: h.room_ip_bans.setdefault(R1, set()).add("10.0.0.1"), "banned"),
    ],
)
def test_join_rejections(hub, setup, code):
    setup(hub)
    c = join(hub)
    assert err_code(c) == code and c.closed and c.close_code == FATAL[code]


def test_enforcement_order(hub):
    hub.banned_ips.add("10.0.0.1")
    hub.set_locked(True)
    hub.banned_rooms.add(R1)
    assert err_code(join(hub)) == "banned"


def test_max_users_and_per_ip(hub):
    hub.settings.max_users = 1
    join(hub)
    assert err_code(join(hub, ip="10.0.0.9")) == "room_full"
    hub.settings.max_conns_ip = 1
    assert err_code(join(hub, R2)) == "server_full"


def test_lock_keeps_existing(hub):
    a = join(hub)
    hub.set_locked(True)
    assert not a.closed


def test_ban_room_kicks_and_blocks(hub):
    a, b, other = join(hub), join(hub), join(hub, R2)
    assert hub.ban_room(R1) == 2
    assert a.closed and b.closed and not other.closed
    assert err_code(join(hub)) == "room_banned"
    hub.unban_room(R1)
    assert join(hub).room == R1


def test_ban_ip_global(hub):
    a, b = join(hub, R1, "10.0.0.5"), join(hub, R2, "10.0.0.5")
    keep = join(hub, R1, "10.0.0.6")
    assert hub.ban_ip("10.0.0.5") == 2
    assert a.closed and b.closed and not keep.closed
    assert err_code(join(hub, R2, "10.0.0.5")) == "banned"
    hub.unban_ip("10.0.0.5")
    assert not join(hub, R2, "10.0.0.5").closed


def test_ban_ip_from_room(hub):
    a, b = join(hub, R1, "10.0.0.5"), join(hub, R2, "10.0.0.5")
    assert hub.ban_ip_from_room("10.0.0.5", R1) == 1
    assert a.closed and not b.closed
    assert err_code(join(hub, R1, "10.0.0.5")) == "banned"
    hub.unban_ip_from_room("10.0.0.5", R1)
    assert hub.room_ip_bans == {}


def test_kick(hub):
    a, b = join(hub), join(hub, ip="10.0.0.2")
    frames(b)
    assert hub.kick(a.id)
    assert err_code(a) == "kicked" and a.close_code == 1008
    assert frames(b) == [{"t": "presence", "count": 1}]
    assert not hub.kick("nope")
    assert hub.kick_ip("10.0.0.2", R2) == 0
    assert hub.kick_ip("10.0.0.2") == 1


def test_station(hub):
    a, b = join(hub, R1), join(hub, R2)
    frames(a)
    frames(b)
    assert hub.station("hello", R1) == 1
    (f,) = frames(a)
    assert f["t"] == "station" and f["text"] == "hello" and f["scope"] == "room"
    assert frames(b) == []
    assert hub.station("all") == 2
    assert frames(b)[0]["scope"] == "all"
    assert hub.station("   ") == 0


def test_events(hub):
    q = hub.subscribe()
    a = join(hub)
    hub.kick(a.id)
    types = [q.get_nowait()["type"] for _ in range(q.qsize())]
    assert types == ["join", "leave", "kick"]
    hub.unsubscribe(q)


def test_stats(hub):
    a, _ = join(hub, ip="10.0.0.1"), join(hub, ip="10.0.0.2")
    join(hub, R2)
    msg(hub, a)
    s = hub.stats()
    assert [r["room"] for r in s] == [R1, R2]
    assert s[0]["users"] == 2 and s[0]["msgs_per_min"] == 1
    assert s[0]["ips"] == ["10.0.0.1", "10.0.0.2"]


# ---- tune-in --------------------------------------------------------------


def b64(x):
    return base64.b64encode(x).decode()


def seal(hub, esk, env):
    box = Box(esk, hub.admin_pk).encrypt(json.dumps(env).encode())
    return {"t": "copy", "n": b64(box.nonce), "c": b64(box.ciphertext)}


def test_tune_in_flow(hub):
    a, b = join(hub), join(hub)
    frames(a)
    frames(b)
    q = hub.subscribe()
    assert hub.tune_in(R1)
    (mon,) = frames(a)
    assert mon["t"] == "monitor" and mon["on"] is True
    admin_pk = PublicKey(base64.b64decode(mon["pk"]))
    assert bytes(admin_pk) == bytes(hub.admin_pk)

    esk = PrivateKey.generate()
    hub.handle_raw(a, json.dumps({"t": "hpk", "pk": b64(bytes(esk.public_key))}))
    hub.handle_raw(a, json.dumps(seal(hub, esk, {"k": "hello", "nick": "al"})))
    msg(hub, a)
    hub.handle_raw(a, json.dumps(seal(hub, esk, {"k": "msg", "nick": "al", "text": "hi"})))
    # copies are never relayed
    assert [f["t"] for f in frames(b)] == ["monitor", "msg"]
    evs = [q.get_nowait() for _ in range(q.qsize())]
    contents = [e["env"] for e in evs if e["type"] == "content"]
    assert contents == [{"k": "hello", "nick": "al"}, {"k": "msg", "nick": "al", "text": "hi"}]

    # extra copy without matching msg -> rate limited, not decrypted
    hub.handle_raw(a, json.dumps(seal(hub, esk, {"k": "msg", "text": "spam"})))
    assert err_code(a) == "rate_limited"

    # HOST reply opens only with admin_pk + client esk; b has no hpk -> not sent
    frames(b)
    assert hub.host_send(R1, "hello room") == 1
    (h,) = frames(a)
    assert h["t"] == "host"
    plain = Box(esk, admin_pk).decrypt(base64.b64decode(h["c"]), base64.b64decode(h["n"]))
    env = json.loads(plain)
    assert env["nick"] == "HOST" and env["text"] == "hello room"
    assert frames(b) == []

    # tune out
    assert hub.tune_out(R1)
    assert frames(a) == [{"t": "monitor", "on": False}]
    hub.handle_raw(a, json.dumps(seal(hub, esk, {"k": "msg", "text": "late"})))
    assert hub.host_send(R1, "x") == 0
    assert not any(e["type"] == "content" for e in [q.get_nowait() for _ in range(q.qsize())])


def test_new_join_in_tuned_room_gets_monitor(hub):
    join(hub)
    hub.tune_in(R1)
    b = join(hub)
    assert [f["t"] for f in frames(b)] == ["joined", "monitor"]


def test_client_msg_never_becomes_host(hub):
    a, b = join(hub), join(hub)
    frames(a)
    frames(b)
    hub.handle_raw(a, json.dumps({"t": "host", "n": NONCE, "c": BOX}))
    assert err_code(a) == "bad_frame"
    hub.handle_raw(a, json.dumps({"t": "msg", "n": NONCE, "c": BOX, "host": True}))
    assert frames(b) == [{"t": "msg", "n": NONCE, "c": BOX}]


def test_tune_ends_when_room_empties(hub):
    a = join(hub)
    hub.tune_in(R1)
    hub.leave(a)
    assert hub.tuned == {}
    assert not hub.tune_in(R1)


def test_settings_from_ctor():
    h = Hub(Settings(max_users=3, rate=(1, 1.0)))
    assert h.settings.max_users == 3


def test_no_file_writes_in_src():
    src = Path(__file__).parent.parent / "src" / "lanmsg"
    pat = re.compile(r"open\([^)]*['\"][wax+]|write_text|write_bytes|FileHandler")
    hits = [p for p in src.rglob("*.py") if pat.search(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_review_regressions(hub, clock):
    c = hub.connect("10.0.0.1")
    hub.handle_raw(c, b"bin")
    assert err_code(c) == "bad_join" and c.closed
    for bad in [
        {"t": "join", "room": R1 + "\n", "v": 1},
        {"t": "join", "room": R1, "v": True},
    ]:
        c = hub.connect("10.0.0.1")
        hub.handle_raw(c, json.dumps(bad))
        assert c.closed and hub.rooms == {}
    a = join(hub)
    frames(a)
    hub.handle_raw(a, "[" * 60000)
    assert err_code(a) == "bad_frame" and not a.closed
    hub.handle_raw(a, json.dumps({"t": "ping"}))
    hub.handle_raw(a, json.dumps({"t": "ping"}))
    assert frames(a) == [{"t": "pong"}]
    clock.t += 1.0
    hub.handle_raw(a, json.dumps({"t": "ping"}))
    assert frames(a) == [{"t": "pong"}]


def test_slow_client_leaves(hub):
    a, b = join(hub), join(hub)
    for _ in range(300):
        hub.station("x", R1)
    assert a.closed and a.close_code == 1008
    assert hub.rooms == {} and hub.conns == {}
    assert b.closed
