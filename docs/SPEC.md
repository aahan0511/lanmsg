# lanmsg

## Goal
LAN "radio" chat. Host runs `lanmsg` → others open `http://<host-ip>:8765` → enter frequency (room code) → chat w/ everyone tuned to same code. No internet, no accounts, no storage. Refresh = everything gone. E2E encrypted w/ room code; host relays ciphertext only, unless host tunes in (room sees "visible to host").

## Users
- Host: runs package, admins via Textual TUI.
- Clients: anyone on same LAN w/ desktop browser. No install. No phones/mobile support.

## Stack
- Python ≥3.10, pkg `lanmsg` (pip / `uvx lanmsg`). Build: hatchling, src layout.
- Server: FastAPI + uvicorn + websockets. TUI: textual. Crypto (py): PyNaCl.
- Web: raw HTML/CSS/JS, no framework/build step. Vendored: `tweetnacl.js` (crypto), `highlight.js` common build (syntax). Never CDN.
- Dev: uv, ruff, pytest (+httpx for TestClient).
- CI: GitHub Actions → test; tag `v*` → PyPI trusted publishing.

## MVP features
- Frequency join; empty freq → sit alone, can still send.
- E2E encryption from code → [specs/crypto.md](specs/crypto.md)
- Web UI (tuner-panel look, no emoji in UI chrome): bubbles, nick+color, markdown code + highlight, KDF precompute while typing → [specs/web-ui.md](specs/web-ui.md)
- WS relay hub, in-memory only → [specs/server.md](specs/server.md), [specs/protocol.md](specs/protocol.md)
- Admin TUI: radio dial of active freqs, bans, kicks, station broadcasts, limits → [specs/tui.md](specs/tui.md)
- Host tune-in: admin picks hashed freq → reads live msgs, replies as HOST; room shows banner → [specs/crypto.md](specs/crypto.md#host-tune-in)
- Packaging + CI/release → [specs/packaging.md](specs/packaging.md)
- Disclaimer: README, web join screen, TUI, `--help`.

## Later
- v0.2: encrypted file upload ≤10 MB + image preview + screenshot paste → [specs/files.md](specs/files.md)
- Rest: [SCOPE.md](SCOPE.md) roadmap.

## Non-goals
- Persistence of any kind (msgs, bans, nicks) beyond process memory.
- Accounts, auth, internet relay, federation.
- HTTPS / cert mgmt.
- Restricting codes (any non-empty string allowed).
- Phones/mobile layout, QR codes.

## Key decisions
- Crypto in pure JS (tweetnacl) — `crypto.subtle` unavailable on plain-http LAN IPs (not secure context).
- Server sees room id = hash(derived key), never code/nick/text — host is untrusted relay for content.
- Station msgs (untuned) plaintext, marked unencrypted. Tuned-in admin sends encrypted HOST msgs.
- Host tune-in on-demand per freq: clients send per-msg copies boxed to ephemeral admin pubkey. Admin never gets room key/code; tune-out → copies stop. Always disclosed by non-dismissable banner — never silent monitoring.
- HOST msgs only via server-only `host` frame, boxed by admin key → unforgeable.
- PyNaCl dep — py side needs X25519 + XSalsa20-Poly1305 for tune-in; same primitives as tweetnacl.
- No admin/root required — port >1024. Windows firewall rule needs admin; documented, not enforced.
- uvicorn runs inside Textual's asyncio loop, shared `Hub` state; `--headless` runs w/o TUI.
- Bans in memory only — matches "no storage".
- License AGPL-3.0-or-later.

## Conventions
- Code: `src/lanmsg/`, web assets `src/lanmsg/web/`, tests `tests/`.
- ruff format+lint clean; pytest green before commit.
- Never render untrusted text via raw innerHTML; escape first.
- Never log plaintext/ciphertext content; metadata only.
