# TUI (Textual)

## Runtime
- `LanmsgApp(hub, config)`; on mount starts `uvicorn.Server(config).serve()` as Textual worker in same loop. Quit → `server.should_exit = True`, await shutdown.
- `src/lanmsg/tui/`: `app.py` (LanmsgApp), `screens.py` (Tune/Bans/modals), `fmt.py` (labels, log/feed lines).
- uvicorn `log_config=None`; root logger WARNING+ → buffer → TUI log pane (not stdout). Access logs off.
- First launch screen line / footer: disclaimer short form.

## Layout
- Top bar: "📻 lanmsg ON AIR" + join URLs (all LAN IPs).
- Left: **Dial** — DataTable of active freqs: pseudo-freq label (`88.0–108.0 MHz` mapped from room id, e.g. `101.7 MHz`), short id (`a3f9…c1`), users, msgs/min, signal bar (▁▂▃▅▇ by activity), 🚫 if banned. Sorted by activity. Refresh 1s.
- Right: **Freq detail** for selected row — full id, uptime, msgs; conn list DataTable (conn id, IP, joined). `tab` focuses conn list; conn actions use its highlighted row.
- Bottom: event log (joins, leaves, bans, kicks, rate limits, tune in/out). Metadata only; content only in Tuned view, never logged.
- Dial marks tuned freqs 👁.
- Status bar: total conns, rooms, locked state, limits.

## Actions / keys
- `b` ban selected freq (confirm) / `u` unban selected if banned, else opens bans screen
- `i` ban highlighted conn's IP from selected freq (confirm)
- `I` ban highlighted conn's IP globally (confirm)
- `k` kick highlighted conn
- `t` tune in to selected freq → Tuned view (live decrypted feed, nicks/colors, HOST reply input). `T`/Esc tune out. Freq stays hashed.
- `s` station msg → selected freq; `S` → all freqs (modal input; Enter/OK sends, Esc cancels)
- `l` toggle server lock
- `m` set max users/room, `r` set rate limit (modal)
- `B` bans screen: list room/IP/room-IP bans, unban w/ Enter
- `?` help, `ctrl+c`/`Q` quit (confirm if conns > 0); quit sets `should_exit`, waits ≤5s for uvicorn.
- Dial actions disabled while Tuned/Bans screen open (`check_action`).
- Tuned view: content via `content` events only to open TuneScreen; nick/text control chars stripped, color only if `#rrggbb`. Screen unmount → `tune_out`.

## Acceptance
- Textual `App.run_test()` pilot tests: dial shows room after fake join on hub, ban action calls hub + row marked, station modal calls `hub.station`.
