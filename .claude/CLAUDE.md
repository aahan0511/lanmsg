# lanmsg
LAN radio-style E2E-encrypted chat. Host: FastAPI server + Textual TUI. Clients: browser, raw HTML/CSS/JS.

Specs: docs/SPEC.md; track work in docs/PROGRESS.md.

## Stack
Python ≥3.10, uv, hatchling. Deps only: fastapi, uvicorn, websockets, textual, pynacl. Web: no frameworks, no CDN, vendored tweetnacl + highlight.js.

## Commands
- run: `uv run lanmsg` (`--headless` w/o TUI)
- test: `uv run pytest`
- lint: `uv run ruff check && uv run ruff format --check`
- build: `uv build && uv run python scripts/check_wheel.py` (asserts web assets in wheel+sdist)
- release: bump pyproject version, push tag `v<version>` → `.github/workflows/release.yml`
- crypto vectors: `uv run python scripts/gen_vectors.py > tests/vectors.json`; JS check `node scripts/check_js_vectors.mjs` (pytest runs it if node present)

## Rules
- Low deps: never add runtime dep w/o asking.
- Nothing written to disk at runtime. Never log msg content.
- Server never sees codes/room keys; plaintext only via admin copies while tuned in, always disclosed via client banner (never silent); crypto changes → update docs/specs/crypto.md + test vectors.
- License AGPL-3.0-or-later. Keep disclaimer in README, `--help`, TUI, web join screen.
