# TUI (Textual)

## Runtime
- `LanmsgApp(hub, config)`; on mount starts `uvicorn.Server(config).serve()` as Textual worker in same loop. Quit → `server.should_exit = True`, await shutdown.
- `src/lanmsg/tui/`: `app.py` (LanmsgApp, CSS), `screens.py` (Tune/Bans/modals), `fmt.py` (labels, marks, log/feed lines).
- uvicorn `log_config=None`; root logger WARNING+ → buffer → TUI log pane (not stdout). Access logs off.
- Disclaimer short form always visible under header.

## Layout
- No emojis anywhere. Marks = styled text: `TUNED` (bold reverse yellow), `BANNED` (bold red).
- Header row: `lanmsg` + reverse-red ` ON AIR ` badge left; `join` + all LAN URLs right-aligned.
- Disclaimer line under header (dim, wraps), blank row below.
- Panels = round borders w/ `border_title`; focused panel border/title → accent.
- Left: **Dial** panel — DataTable of active freqs: mark (`TUNED`/`BANNED`), pseudo-freq label (`88.0–108.0 MHz` mapped from room id, e.g. `101.7 MHz`), short id (`a3f9…c1`), users, msgs/min, signal bar (▁▂▃▅▇ by activity). Sorted by activity. Refresh 1s. Subtitle: `N active`. Focused on start.
- Right (min width 40): **Frequency** panel — freq label + marks, full id (dim), blank, labeled fields `uptime`/`users`/`msgs (N/min)`; subtitle short id. **Connections** panel — DataTable (conn id, IP, joined), cell padding 2; subtitle `N conn(s)  tab to focus`. `tab` focuses conn list; conn actions use its highlighted row.
- Bottom: **Events** panel (30% height, 7–14 rows; subtitle `metadata only`): joins, leaves, bans, kicks, rate limits, tune in/out. Metadata only; content only in Tuned view, never logged.
- Status bar: dim labels + bold values: conns, freqs, server open/` LOCKED ` badge, max/freq, rate, bans freq/ip.
- Footer: no command-palette hint; `i`/`I`/`S`/`m`/`r` hidden from footer (listed in `?` help). Fits 100 cols.
- Tuned view: warning-colored banner block (`TUNED IN  <freq> <short id>` + disclosure line: clients see "visible to host" banner, content shown here only, never logged); **Live feed** panel (subtitle `decrypted admin copies`); HOST reply input; all padded/margined.
- Bans screen: header line (`Bans` + hint), **Bans** panel DataTable, subtitle ban count.
- Modals: centered, round border w/ title (`Input`/`Confirm`/`Help`), padding 1×2, prompt spaced from input, buttons right-aligned.
- Must stay usable at 100x30; checked at 160x45.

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
- Textual `App.run_test()` pilot tests: dial shows room after fake join on hub, ban action calls hub + row marked, station modal calls `hub.station`, dial mark `TUNED` text + panel border titles.
