# TUI (Textual)

## Runtime
- `LanmsgApp(hub, config)`; on mount starts `uvicorn.Server(config).serve()` as Textual worker in same loop. Quit → `server.should_exit = True`, await shutdown.
- uvicorn logging → TUI log pane (not stdout). Access logs off.
- First launch screen line / footer: disclaimer short form.

## Layout
- Top bar: "📻 lanmsg ON AIR" + join URLs (all LAN IPs).
- Left: **Dial** — DataTable of active freqs: pseudo-freq label (`88.0–108.0 MHz` mapped from room id, e.g. `101.7 MHz`), short id (`a3f9…c1`), users, msgs/min, signal bar (▁▂▃▅▇ by activity), 🚫 if banned. Sorted by activity. Refresh 1s.
- Right: **Freq detail** for selected row — full id, created, conns (conn id, IP, joined), per-row actions.
- Bottom: event log (joins, leaves, bans, kicks, rate limits, tune in/out). Metadata only; content only in Tuned view, never logged.
- Dial marks tuned freqs 👁.
- Status bar: total conns, rooms, locked state, limits.

## Actions / keys
- `b` ban selected freq / `u` unban
- `i` ban IP from selected freq (pick from conn list)
- `I` ban IP globally
- `k` kick selected conn
- `t` tune in to selected freq → Tuned view (live decrypted feed, nicks/colors, HOST reply input). `T`/Esc tune out. Freq stays hashed.
- `s` station msg → selected freq; `S` → all freqs (modal input, confirm)
- `l` toggle server lock
- `m` set max users/room, `r` set rate limit (modal)
- `B` bans screen: list room/IP/room-IP bans, unban w/ Enter
- `?` help, `ctrl+c`/`Q` quit (confirm if conns > 0)

## Acceptance
- Textual `App.run_test()` pilot tests: dial shows room after fake join on hub, ban action calls hub + row marked, station modal calls `hub.station`.
