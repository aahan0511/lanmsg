# Progress
Now: v0.1 done; first release pending (GitHub repo + PyPI publisher setup)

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
- [x] Join screen + disclaimer, chat UI, nick/color, emoji, markdown+highlight (→ specs/web-ui.md)
- [x] Dark/light theme
- [x] "Visible to host" banner, admin copies, HOST bubbles (`host` frame only)

## Milestone 4: TUI
- [x] Textual app hosting uvicorn in-loop (→ specs/tui.md)
- [x] Dial view, freq detail, bans, settings, station msg, join URLs, event log
- [x] Tune-in view: live decrypted feed, HOST reply input

## Milestone 5: CI/release
- [x] `ci.yml`, `release.yml`, PyPI trusted publisher setup notes (→ specs/packaging.md)
- [x] CI installs node + sets `LANMSG_REQUIRE_NODE=1` so JS crypto vectors never skip

## Next
- v0.2 file upload + image preview + screenshot paste (→ specs/files.md)

## Blockers
- None
