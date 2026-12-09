# Progress
Now: v0.1.1 released (UI redesign, faster tune-in); next v0.2 files

## Milestone 1: Scaffold
- [x] pyproject (hatchling, deps, `lanmsg` entry point), src layout, `uv` lock (→ specs/packaging.md)
- [x] CLI arg parsing + disclaimer in `--help`
- [x] LICENSE (AGPL-3.0 full text), README w/ disclaimer, firewall note
- [x] ruff + pytest config, smoke test

## Milestone 2: Server
- [x] `Hub` state: rooms, conns, bans, limits (→ specs/server.md)
- [x] FastAPI static serving + `/ws` protocol (→ specs/protocol.md)
- [x] Rate limit, max users, lock, bans enforced
- [x] Tune-in: `monitor`/`hpk`/`copy`/`host` frames (→ specs/crypto.md)
- [x] Tests: join/relay/presence/ban/kick/station/limits

## Milestone 3: Web client
- [x] Vendor tweetnacl.js + highlight.js into `web/vendor/`
- [x] Crypto module: KDF, room id, encrypt/decrypt + JS test vectors matching py (→ specs/crypto.md)
- [x] Join screen + disclaimer, chat UI, nick/color, markdown+highlight (→ specs/web-ui.md)
- [x] Dark/light theme
- [x] "Visible to host" banner, admin copies, HOST bubbles (`host` frame only)

## Milestone 4: TUI
- [x] Textual app hosting uvicorn in-loop (→ specs/tui.md)
- [x] Dial view, freq detail, bans, settings, station msg, join URLs, event log
- [x] Tune-in view: live decrypted feed, HOST reply input

## Milestone 5: CI/release
- [x] `ci.yml`, `release.yml`, PyPI trusted publisher setup notes (→ specs/packaging.md)
- [x] CI installs node + sets `LANMSG_REQUIRE_NODE=1` so JS crypto vectors never skip

## Milestone 6: Polish (post-0.1.0)
- [x] Web UI redesign (tuner panel, inline SVG icons, no emoji, picker removed) (→ specs/web-ui.md)
- [x] TUI spacing: titled panels, padding, text badges instead of emoji (→ specs/tui.md)
- [x] Faster tune-in: KDF 50k→20k iters, background precompute in Web Worker while typing (→ specs/crypto.md)
- [x] Warm vintage-receiver palette, AA contrast both themes (→ specs/web-ui.md)
- [x] Composer formatting toolbar + shortcuts (→ specs/web-ui.md)
- [x] Live inline formatting in composer, own undo stack (→ specs/web-ui.md)
- [x] Sticky code-block copy header, per-message copy, bubble spacing (→ specs/web-ui.md)
- [x] Code input not a password field (no password-manager save/suggest) (→ specs/web-ui.md)

## Next
- v0.2 file upload + image preview + screenshot paste (→ specs/files.md)

## Blockers
- None
