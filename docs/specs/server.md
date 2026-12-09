# Server

## Layout
- `src/lanmsg/__main__.py` — CLI `main()`.
- `src/lanmsg/hub.py` — `Hub`: pure state + logic, no FastAPI imports (easy tests).
- `src/lanmsg/app.py` — `create_app(hub) -> FastAPI`: `/` → `web/index.html`, `/static` → `web/`, `/ws`.
- `src/lanmsg/tui/` — Textual app (→ tui.md).
- `src/lanmsg/net.py` — LAN IP discovery (UDP-connect trick + `socket.getaddrinfo(hostname)`), skip loopback.

## CLI
- `lanmsg [--host 0.0.0.0] [--port 8765] [--headless] [--max-users 50] [--rate 10/5] [--version]`
- `--help` epilog = disclaimer.
- Port busy → clear error + suggest `--port`.
- Startup prints/ shows join URLs per LAN IP.

## Hub state (memory only)
- `rooms: dict[room_id, Room]`; Room: `conns: set[Conn]`, `msg_count`, `msg_times` deque (rate calc), `created`.
- `Conn`: id (short uuid), ip, room, joined_at, token bucket, ws send callable.
- `banned_ips: set`, `banned_rooms: set`, `room_ip_bans: dict[room, set[ip]]`.
- `admin_sk/admin_pk` (ephemeral), `tuned: dict[room, dict[conn_id, client_epk]]`. Never holds room keys.
- Settings: `locked`, `max_users`, `rate`, `max_conns_ip`, `max_total`.
- Empty room deleted when last conn leaves (banned_rooms entry persists until unban/restart).
- Event stream: `Hub.subscribe()` → async queue of metadata events (join, leave, ban, kick, rate-limited, stats tick, tune) for TUI. Content events only for tuned rooms, TUI-only, never logged.

## Admin API (Python, called by TUI)
- `ban_room(room)`, `unban_room(room)` — ban kicks all conns w/ `room_banned`.
- `ban_ip(ip)`, `unban_ip(ip)` — global, kicks all conns of ip.
- `ban_ip_from_room(ip, room)`, `unban_ip_from_room(...)`.
- `kick(conn_id)` / `kick_ip(ip, room=None)`.
- `station(text, room=None)` — room=None → all rooms.
- `tune_in(room)` / `tune_out(room)` — send `monitor`, collect `hpk`, decrypt `copy` frames → `content` events to TUI subscriber only (never logged).
- `host_send(room, text)` — box envelope per conn w/ its `client_epk`, send `t:"host"`.
- `set_locked(bool)` — new joins rejected `locked`; existing stay.
- `stats()` → snapshot list per room: id, users, msgs/min, msg_count, created, ips, conns, tuned, banned. Sorted by activity.
- `set_max_users(n)`, `set_rate(n, secs)` — apply live.
- Transport: `Conn.outbox` deque + `wake` event; `app.py` writer task drains (slow client never blocks room). Hub is sync.

## Enforcement order on join
global IP ban (`banned`) → locked → total conns (`server_full`) → conns/IP (`server_full`) → room banned → IP banned from room (`banned`) → room full → accept.

## Acceptance
- Two TestClient ws in same room: A msg reaches B, not A.
- Different rooms isolated.
- Each ban/kick/limit path returns correct error code + close.
- Tune-in: clients get `monitor on`, `hpk`+copies → TUI receives decrypted msgs; tune-out → `monitor off`, copies stop; client `msg` w/ `host:true` never shown as HOST; `host` frames open only w/ admin_pk.
- No file writes anywhere (grep test: no `open(` w/ write mode in src).
