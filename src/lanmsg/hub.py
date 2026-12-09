from __future__ import annotations

import asyncio
import base64
import binascii
import json
import re
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from nacl.exceptions import CryptoError
from nacl.public import Box, PrivateKey, PublicKey
from nacl.utils import random as nacl_random

PROTOCOL_VERSION = 1
ROOM_RE = re.compile(r"^[0-9a-f]{32}$")
MAX_FRAME = 64 * 1024
MAX_CIPHERTEXT = 48 * 1024
MAX_STATION = 2000
MAX_BAD_FRAMES = 5
MAX_OUTBOX = 256
COPY_CREDIT_CAP = 64
JOIN_TIMEOUT = 10.0
PING_INTERVAL = 1.0

FATAL = {
    "banned": 1008,
    "room_banned": 1008,
    "kicked": 1008,
    "bad_join": 1008,
    "version": 1008,
    "bad_frame": 1008,
    "too_big": 1009,
    "locked": 1013,
    "room_full": 1013,
    "server_full": 1013,
    "slow": 1008,
}
ERROR_MSG = {
    "banned": "you are banned",
    "room_banned": "this frequency is banned",
    "kicked": "kicked by host",
    "bad_join": "invalid join",
    "version": "unsupported protocol version",
    "bad_frame": "invalid frame",
    "too_big": "frame too large",
    "locked": "server is locked",
    "room_full": "frequency is full",
    "server_full": "server is full",
    "slow": "connection too slow",
    "rate_limited": "slow down",
}


def now_ms() -> int:
    return int(time.time() * 1000)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(value: Any) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None


@dataclass
class Settings:
    locked: bool = False
    max_users: int = 50
    rate: tuple[int, float] = (10, 5.0)
    max_conns_ip: int = 10
    max_total: int = 500


class Conn:
    """One websocket connection. Outgoing frames queue in `outbox`; transport drains it."""

    def __init__(self, ip: str, now: float) -> None:
        self.id = uuid.uuid4().hex[:8]
        self.ip = ip
        self.room: str | None = None
        self.joined_at: float | None = None
        self.created = now
        self.outbox: deque[dict] = deque()
        self.wake = asyncio.Event()
        self.closed_ev = asyncio.Event()
        self.on_close: Callable[[], None] | None = None
        self.last_ping = -1e9
        self.closed = False
        self.close_code: int | None = None
        self.tokens = 0.0
        self.stamp = now
        self.copy_credit = 0
        self.bad = 0
        self.limited = False

    def send(self, frame: dict) -> None:
        if self.closed:
            return
        if len(self.outbox) >= MAX_OUTBOX:
            self.outbox.clear()
            self.close(FATAL["slow"])
            if self.on_close is not None:
                self.on_close()
            return
        self.outbox.append(frame)
        self.wake.set()

    def close(self, code: int) -> None:
        if self.closed:
            return
        self.closed = True
        self.close_code = code
        self.wake.set()
        self.closed_ev.set()


@dataclass
class Room:
    id: str
    created: float
    conns: set[Conn] = field(default_factory=set)
    msg_count: int = 0
    msg_times: deque[float] = field(default_factory=deque)


class Hub:
    """In-memory relay state + admin API. Sync; transport-agnostic. Never stores content."""

    def __init__(
        self, settings: Settings | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.settings = settings or Settings()
        self.clock = clock
        self.rooms: dict[str, Room] = {}
        self.conns: dict[str, Conn] = {}
        self.banned_ips: set[str] = set()
        self.banned_rooms: set[str] = set()
        self.room_ip_bans: dict[str, set[str]] = {}
        self.admin_sk = PrivateKey.generate()
        self.admin_pk = self.admin_sk.public_key
        self.tuned: dict[str, dict[str, PublicKey]] = {}
        self._subs: list[asyncio.Queue] = []

    # ---- events -------------------------------------------------------------

    def subscribe(self, maxsize: int = 1000) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize)
        self._subs.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self._subs:
            self._subs.remove(q)

    def _emit(self, type_: str, **data: Any) -> None:
        ev = {"type": type_, "ts": now_ms(), **data}
        for q in self._subs:
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                pass

    async def ticker(self, interval: float = 1.0) -> None:
        while True:
            self._emit("stats", rooms=self.stats())
            await asyncio.sleep(interval)

    # ---- connection lifecycle -----------------------------------------------

    def connect(self, ip: str) -> Conn:
        conn = Conn(ip, self.clock())
        conn.on_close = lambda: self.leave(conn)
        return conn

    def _fatal(self, conn: Conn, code: str) -> None:
        conn.send({"t": "error", "code": code, "msg": ERROR_MSG[code]})
        conn.close(FATAL[code])
        self.leave(conn)

    def _joined_total(self) -> int:
        return len(self.conns)

    def _ip_count(self, ip: str) -> int:
        return sum(1 for c in self.conns.values() if c.ip == ip)

    def _check_join(self, ip: str, room: str) -> str | None:
        s = self.settings
        if ip in self.banned_ips:
            return "banned"
        if s.locked:
            return "locked"
        if self._joined_total() >= s.max_total:
            return "server_full"
        if self._ip_count(ip) >= s.max_conns_ip:
            return "server_full"
        if room in self.banned_rooms:
            return "room_banned"
        if ip in self.room_ip_bans.get(room, ()):
            return "banned"
        r = self.rooms.get(room)
        if r is not None and len(r.conns) >= s.max_users:
            return "room_full"
        return None

    def join(self, conn: Conn, frame: Any) -> bool:
        """Handle first frame. Returns True if joined; else conn got fatal error."""
        if not isinstance(frame, dict) or frame.get("t") != "join":
            self._fatal(conn, "bad_join")
            return False
        if "v" in frame and (isinstance(frame["v"], bool) or frame["v"] != PROTOCOL_VERSION):
            self._fatal(conn, "version")
            return False
        room = frame.get("room")
        if (
            frame.get("v") != PROTOCOL_VERSION
            or not isinstance(room, str)
            or not ROOM_RE.fullmatch(room)
        ):
            self._fatal(conn, "bad_join")
            return False
        err = self._check_join(conn.ip, room)
        if err:
            self._emit("reject", conn=conn.id, ip=conn.ip, room=room, code=err)
            self._fatal(conn, err)
            return False
        now = self.clock()
        r = self.rooms.get(room)
        if r is None:
            r = self.rooms[room] = Room(room, now)
        conn.room = room
        conn.joined_at = now
        conn.tokens = float(self.settings.rate[0])
        conn.stamp = now
        r.conns.add(conn)
        self.conns[conn.id] = conn
        count = len(r.conns)
        conn.send({"t": "joined", "count": count})
        for c in list(r.conns):
            if c is not conn:
                c.send({"t": "presence", "count": count})
        if room in self.tuned:
            conn.send({"t": "monitor", "on": True, "pk": _b64(bytes(self.admin_pk))})
        self._emit("join", conn=conn.id, ip=conn.ip, room=room, count=count)
        return True

    def leave(self, conn: Conn) -> None:
        room = conn.room
        if room is None:
            return
        conn.room = None
        self.conns.pop(conn.id, None)
        r = self.rooms.get(room)
        if r is None:
            return
        r.conns.discard(conn)
        tuned = self.tuned.get(room)
        if tuned is not None:
            tuned.pop(conn.id, None)
        count = len(r.conns)
        for c in list(r.conns):
            c.send({"t": "presence", "count": count})
        self._emit("leave", conn=conn.id, ip=conn.ip, room=room, count=count)
        # presence sends above may overflow other slow conns -> nested leave() may delete room
        if not r.conns and self.rooms.get(room) is r:
            del self.rooms[room]
            if self.tuned.pop(room, None) is not None:
                self._emit("tune", room=room, on=False)

    # ---- frames -------------------------------------------------------------

    def handle_raw(self, conn: Conn, raw: str | bytes | None) -> None:
        """Entry point for a received websocket message (text or bytes)."""
        if conn.closed:
            return
        if raw is None or isinstance(raw, bytes):
            if conn.room is None:
                return self._fatal(conn, "bad_join")
            return self._bad(conn)
        if len(raw.encode("utf-8")) > MAX_FRAME:
            return self._fatal(conn, "too_big")
        try:
            frame = json.loads(raw)
        except (ValueError, RecursionError):
            frame = None
        if conn.room is None:
            self.join(conn, frame)
            return
        self.handle(conn, frame)

    def _bad(self, conn: Conn) -> None:
        conn.bad += 1
        if conn.bad >= MAX_BAD_FRAMES:
            self._fatal(conn, "bad_frame")
        else:
            conn.send({"t": "error", "code": "bad_frame", "msg": ERROR_MSG["bad_frame"]})

    def _take_token(self, conn: Conn) -> bool:
        n, secs = self.settings.rate
        now = self.clock()
        conn.tokens = min(float(n), conn.tokens + (now - conn.stamp) * n / secs)
        conn.stamp = now
        if conn.tokens >= 1.0:
            conn.tokens -= 1.0
            return True
        return False

    def handle(self, conn: Conn, frame: Any) -> None:
        if conn.closed or conn.room is None:
            return
        t = frame.get("t") if isinstance(frame, dict) else None
        if t == "msg":
            nc = self._nonce_box(frame)
            if nc is None:
                return self._bad(conn)
            conn.bad = 0
            self._relay(conn, nc)
        elif t == "copy":
            nc = self._nonce_box(frame)
            if nc is None:
                return self._bad(conn)
            conn.bad = 0
            self._copy(conn, nc)
        elif t == "hpk":
            pk = _unb64(frame.get("pk"))
            if pk is None or len(pk) != 32:
                return self._bad(conn)
            conn.bad = 0
            tuned = self.tuned.get(conn.room)
            if tuned is not None and conn.id not in tuned:
                tuned[conn.id] = PublicKey(pk)
                conn.copy_credit = 1  # hello copy
        elif t == "ping":
            now = self.clock()
            if now - conn.last_ping >= PING_INTERVAL:
                conn.last_ping = now
                conn.send({"t": "pong"})
        else:
            self._bad(conn)

    @staticmethod
    def _nonce_box(frame: dict) -> tuple[str, str, bytes, bytes] | None:
        n, c = frame.get("n"), frame.get("c")
        nb, cb = _unb64(n), _unb64(c)
        if nb is None or cb is None or len(nb) != 24 or not cb or len(cb) > MAX_CIPHERTEXT:
            return None
        return str(n), str(c), nb, cb

    def _relay(self, conn: Conn, nc: tuple[str, str, bytes, bytes]) -> None:
        if not self._take_token(conn):
            conn.send({"t": "error", "code": "rate_limited", "msg": ERROR_MSG["rate_limited"]})
            if not conn.limited:
                conn.limited = True
                self._emit("rate_limited", conn=conn.id, ip=conn.ip, room=conn.room)
            return
        conn.limited = False
        r = self.rooms[conn.room]
        now = self.clock()
        r.msg_count += 1
        r.msg_times.append(now)
        self._prune(r, now)
        frame = {"t": "msg", "n": nc[0], "c": nc[1]}
        for c in list(r.conns):
            if c is not conn:
                c.send(frame)
        if conn.room in self.tuned and conn.id in self.tuned[conn.room]:
            conn.copy_credit = min(COPY_CREDIT_CAP, conn.copy_credit + 1)

    def _copy(self, conn: Conn, nc: tuple[str, str, bytes, bytes]) -> None:
        tuned = self.tuned.get(conn.room)
        epk = tuned.get(conn.id) if tuned is not None else None
        if epk is None:
            return  # race with tune-out; ignore
        if conn.copy_credit <= 0:
            conn.send({"t": "error", "code": "rate_limited", "msg": ERROR_MSG["rate_limited"]})
            return
        conn.copy_credit -= 1
        try:
            plain = Box(self.admin_sk, epk).decrypt(nc[3], nc[2])
            env = json.loads(plain.decode("utf-8"))
        except (CryptoError, ValueError):
            return
        if isinstance(env, dict):
            self._emit("content", room=conn.room, conn=conn.id, env=env)

    @staticmethod
    def _prune(r: Room, now: float) -> None:
        while r.msg_times and now - r.msg_times[0] > 60.0:
            r.msg_times.popleft()

    # ---- admin API ----------------------------------------------------------

    def _kick_where(self, pred: Callable[[Conn], bool], code: str) -> int:
        victims = [c for c in self.conns.values() if pred(c)]
        for c in victims:
            self._fatal(c, code)
        return len(victims)

    def ban_room(self, room: str) -> int:
        self.banned_rooms.add(room)
        n = self._kick_where(lambda c: c.room == room, "room_banned")
        self._emit("ban", kind="room", room=room, kicked=n)
        return n

    def unban_room(self, room: str) -> None:
        self.banned_rooms.discard(room)
        self._emit("unban", kind="room", room=room)

    def ban_ip(self, ip: str) -> int:
        self.banned_ips.add(ip)
        n = self._kick_where(lambda c: c.ip == ip, "banned")
        self._emit("ban", kind="ip", ip=ip, kicked=n)
        return n

    def unban_ip(self, ip: str) -> None:
        self.banned_ips.discard(ip)
        self._emit("unban", kind="ip", ip=ip)

    def ban_ip_from_room(self, ip: str, room: str) -> int:
        self.room_ip_bans.setdefault(room, set()).add(ip)
        n = self._kick_where(lambda c: c.ip == ip and c.room == room, "banned")
        self._emit("ban", kind="room_ip", ip=ip, room=room, kicked=n)
        return n

    def unban_ip_from_room(self, ip: str, room: str) -> None:
        ips = self.room_ip_bans.get(room)
        if ips is not None:
            ips.discard(ip)
            if not ips:
                del self.room_ip_bans[room]
        self._emit("unban", kind="room_ip", ip=ip, room=room)

    def kick(self, conn_id: str) -> bool:
        c = self.conns.get(conn_id)
        if c is None:
            return False
        self._fatal(c, "kicked")
        self._emit("kick", conn=conn_id, ip=c.ip)
        return True

    def kick_ip(self, ip: str, room: str | None = None) -> int:
        n = self._kick_where(lambda c: c.ip == ip and (room is None or c.room == room), "kicked")
        if n:
            self._emit("kick", ip=ip, room=room, kicked=n)
        return n

    def station(self, text: str, room: str | None = None) -> int:
        text = text.strip()[:MAX_STATION]
        if not text:
            return 0
        frame = {
            "t": "station",
            "text": text,
            "ts": now_ms(),
            "scope": "all" if room is None else "room",
        }
        targets = (
            [c for r in self.rooms.values() for c in r.conns]
            if room is None
            else list(self.rooms[room].conns if room in self.rooms else ())
        )
        for c in targets:
            c.send(frame)
        self._emit("station", room=room, sent=len(targets))
        return len(targets)

    def tune_in(self, room: str) -> bool:
        r = self.rooms.get(room)
        if r is None or room in self.tuned:
            return False
        self.tuned[room] = {}
        frame = {"t": "monitor", "on": True, "pk": _b64(bytes(self.admin_pk))}
        for c in list(r.conns):
            c.copy_credit = 0
            c.send(frame)
        self._emit("tune", room=room, on=True)
        return True

    def tune_out(self, room: str) -> bool:
        if self.tuned.pop(room, None) is None:
            return False
        r = self.rooms.get(room)
        if r is not None:
            for c in list(r.conns):
                c.copy_credit = 0
                c.send({"t": "monitor", "on": False})
        self._emit("tune", room=room, on=False)
        return True

    def host_send(self, room: str, text: str) -> int:
        tuned = self.tuned.get(room)
        r = self.rooms.get(room)
        if tuned is None or r is None or not text.strip():
            return 0
        env = {
            "k": "msg",
            "id": str(uuid.uuid4()),
            "nick": "HOST",
            "text": text,
            "ts": now_ms(),
        }
        plain = json.dumps(env, separators=(",", ":")).encode("utf-8")
        sent = 0
        for c in list(r.conns):
            epk = tuned.get(c.id)
            if epk is None:
                continue
            nonce = nacl_random(Box.NONCE_SIZE)
            box = Box(self.admin_sk, epk).encrypt(plain, nonce).ciphertext
            c.send({"t": "host", "n": _b64(nonce), "c": _b64(box)})
            sent += 1
        return sent

    def set_locked(self, locked: bool) -> None:
        self.settings.locked = locked
        self._emit("lock", locked=locked)

    def set_max_users(self, n: int) -> None:
        if n > 0:
            self.settings.max_users = n

    def set_rate(self, n: int, secs: float) -> None:
        if n > 0 and secs > 0:
            self.settings.rate = (n, secs)

    def stats(self) -> list[dict]:
        now = self.clock()
        out = []
        for r in self.rooms.values():
            self._prune(r, now)
            out.append(
                {
                    "room": r.id,
                    "users": len(r.conns),
                    "msgs_per_min": len(r.msg_times),
                    "msg_count": r.msg_count,
                    "created": r.created,
                    "ips": sorted({c.ip for c in r.conns}),
                    "conns": [
                        {"id": c.id, "ip": c.ip, "joined_at": c.joined_at}
                        for c in sorted(r.conns, key=lambda c: c.joined_at or 0)
                    ],
                    "tuned": r.id in self.tuned,
                    "banned": r.id in self.banned_rooms,
                }
            )
        out.sort(key=lambda s: (-s["msgs_per_min"], -s["users"]))
        return out
