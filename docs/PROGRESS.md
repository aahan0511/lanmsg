# Progress
Now: M1 scaffold

## Milestone 1: Scaffold
- [ ] pyproject (hatchling, deps, `lanmsg` entry point), src layout, `uv` lock (→ specs/packaging.md)
- [ ] CLI arg parsing + disclaimer in `--help`
- [ ] LICENSE (AGPL-3.0 full text), README w/ disclaimer, firewall note
- [ ] ruff + pytest config, smoke test

## Milestone 2: Server
- [ ] `Hub` state: rooms, conns, bans, limits (→ specs/server.md)
- [ ] FastAPI static serving + `/ws` protocol (→ specs/protocol.md)
- [ ] Rate limit, max users, lock, bans enforced
- [ ] Tune-in: `monitor`/`hpk`/`copy`/`host` frames (→ specs/crypto.md)
- [ ] Tests: join/relay/presence/ban/kick/station/limits

## Milestone 3: Web client
- [ ] Vendor tweetnacl.js + highlight.js into `web/vendor/`
- [ ] Crypto module: KDF, room id, encrypt/decrypt + JS test vectors matching py (→ specs/crypto.md)
- [ ] Join screen + disclaimer, chat UI, nick/color, emoji, markdown+highlight (→ specs/web-ui.md)
- [ ] Dark/light theme
- [ ] "Visible to host" banner, admin copies, HOST bubbles (`host` frame only)

## Milestone 4: TUI
- [ ] Textual app hosting uvicorn in-loop (→ specs/tui.md)
- [ ] Dial view, freq detail, bans, settings, station msg, join URLs, event log
- [ ] Tune-in view: live decrypted feed, HOST reply input

## Milestone 5: CI/release
- [ ] `ci.yml`, `release.yml`, PyPI trusted publisher setup notes (→ specs/packaging.md)

## Next
- v0.2 file upload + image preview + screenshot paste (→ specs/files.md)

## Blockers
- None
