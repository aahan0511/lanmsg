# Packaging & CI

## pyproject
- name `lanmsg`, `requires-python >=3.10`, license `AGPL-3.0-or-later`, build backend hatchling.
- deps: `fastapi`, `uvicorn` (no `[standard]`), `websockets`, `textual`, `pynacl`. Nothing else.
- dev group (uv): `pytest`, `pytest-asyncio`, `httpx`, `ruff`.
- script: `lanmsg = "lanmsg.__main__:main"`.
- Wheel must include `src/lanmsg/web/**` (incl. vendor). Test: build wheel, assert files present.
- Version: static in pyproject, `lanmsg.__version__` via `importlib.metadata`.

## Layout
```
src/lanmsg/{__init__,__main__,app,hub,net}.py
src/lanmsg/tui/
src/lanmsg/web/{index.html,css/,js/,vendor/}
tests/
.github/workflows/{ci,release}.yml
LICENSE  README.md  pyproject.toml
```

## Install / run
- `uvx lanmsg` · `pip install lanmsg && lanmsg` · `pipx install lanmsg`.
- README: Windows firewall prompt needs admin to allow "Private networks"; Linux `firewall-cmd --add-port=8765/tcp` if needed; macOS allow incoming prompt.

## CI (`ci.yml`) — push + PR
- `astral-sh/setup-uv` + `actions/setup-node`; `uv sync`; `uv run ruff check` + `ruff format --check`; `LANMSG_REQUIRE_NODE=1 uv run pytest` (JS crypto vectors must run, never skip).
- Matrix: py 3.10, 3.13 × ubuntu, windows, macos.
- Lint job separate (ubuntu). Build job: `uv build` + `scripts/check_wheel.py` (wheel + sdist contain web assets).

## Release (`release.yml`) — tag `v*`
- Verify tag == pyproject version (`uv version --short`); rerun ruff + pytest before build.
- `uv build` → upload artifact → `pypa/gh-action-pypi-publish` w/ trusted publishing (`id-token: write`, environment `pypi`). No API token.
- After PyPI publish: GitHub release w/ dist files (`gh release create --generate-notes`).
- `workflow_dispatch` input → publish to TestPyPI (environment `testpypi`).
- One-time setup (README "Releasing"): add trusted publisher on PyPI + TestPyPI for repo/workflow/env.

## Disclaimer placement
- README top section, `--help` epilog, TUI footer, web join screen. AGPL no-warranty clauses back it.
