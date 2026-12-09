# lanmsg

> **Disclaimer:** Provided as-is, no warranty. Authors/hosts not responsible for any use or misuse.
> You are responsible for following applicable laws and network policies. Messages are end-to-end
> encrypted with your frequency; the host can see who connects, and may tune in to read a
> frequency — clients always see "👁 visible to host" when they do.

LAN "radio" chat. Host runs `lanmsg`, others open `http://<host-ip>:8765` in a desktop browser,
enter a frequency (any code), and chat with everyone tuned to the same code. No internet, no
accounts, nothing stored — refresh or restart and everything is gone.

## Install / run
```sh
uvx lanmsg            # or: pipx install lanmsg / pip install lanmsg
lanmsg --help
lanmsg --headless     # server only, no admin TUI
```
Options: `--host 0.0.0.0`, `--port 8765`, `--max-users 50`, `--rate 10/5` (msgs/seconds).

## Firewall
- Windows: allow the firewall prompt for "Private networks" (needs admin).
- Linux (firewalld): `sudo firewall-cmd --add-port=8765/tcp`.
- macOS: allow incoming connections when prompted.

## Security limits
- Host sees IPs, room ids (hashes), timing, message sizes, user counts — not codes, keys, nicks or
  text, except copies sent while the host is tuned in (room always shows "👁 visible to host").
- Weak/short codes can be guessed offline by the host; key derivation slows this, doesn't stop it.
- The host serves the JavaScript: a malicious host could serve a backdoored page. Trust the host.
- No forward secrecy, no sender authentication: anyone with the code can impersonate any nick.
- Station messages are plaintext and visibly marked; HOST messages are authenticated.
- Plain HTTP on the LAN: an active network attacker could also tamper with the served page.

## Releasing (maintainers)
1. Bump `version` in `pyproject.toml`, commit.
2. `git tag v<version> && git push --tags` → CI tests, builds, publishes to PyPI, creates GitHub release.
3. Dry run: Actions → Release → "Run workflow" → publishes to TestPyPI only.

One-time: add trusted publisher on PyPI + TestPyPI (owner/repo, workflow `release.yml`,
environment `pypi` / `testpypi`); create matching GitHub environments.

## License
AGPL-3.0-or-later. See [LICENSE](LICENSE).
