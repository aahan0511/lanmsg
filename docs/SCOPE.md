# Scope
Version: v0.1 (current)

## In scope (this version)
- `lanmsg` CLI — starts server on `0.0.0.0:8765` + TUI; `--headless`, `--host`, `--port`.
- Join screen — enter code, disclaimer shown, derives key (spinner), joins room.
- Encrypted chat — 2 browsers same code exchange msgs; server/TUI never see plaintext.
- Alone mode — empty freq still sends, shows "no one tuned in".
- Nick+color — random on load, editable, sent inside ciphertext.
- Rich text — emoji picker, inline `code`, fenced ```lang blocks highlighted, copy btn, *bold* _italic_.
- Presence — user count from server; join/leave notices via encrypted hello/bye.
- TUI dial — live freq list w/ users, msg rate, signal bar.
- TUI admin — ban freq, ban IP from freq, ban IP global, unban, kick, station msg (freq/all), lock server, max users/room, rate limit, join URLs.
- Host tune-in — TUI `t` on freq → live decrypted msgs from that moment, HOST replies; room shows "👁 visible to host" banner until tune-out.
- Ephemeral — nothing written to disk; refresh/restart = gone.
- CI — ruff+pytest matrix on push/PR; tag `v*` publishes to PyPI + GH release.
- Docs — README (install, usage, firewall note, security limits, disclaimer), AGPL LICENSE.

## Out of scope (this version)
- Images/screenshots/files.
- Msg edit/delete/reactions/replies.
- Typing indicators, read receipts.
- Persistent bans/config.
- HTTPS.
- Mobile layout.

## Roadmap
- v0.2: encrypted file upload ≤10 MB, inline image preview, screenshot paste, drag-drop (→ specs/files.md); typing indicator.
- v0.3: replies/reactions, optional config file for default limits/bans.
- v1.0: stable protocol v1 freeze, i18n, accessibility pass.
