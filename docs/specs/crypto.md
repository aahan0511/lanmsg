# Crypto

All in browser, `web/js/crypto.js` on vendored `tweetnacl.js` (nacl-fast). No `crypto.subtle` (unavailable on http LAN IP). RNG: `crypto.getRandomValues` (works in insecure contexts, used by nacl).

## Code normalization
- `code.trim()` → NFC. Case-sensitive. Any non-empty string. No other rules.

## Key derivation
- `key = PBKDF2-HMAC-SHA512(password=utf8(code), salt=utf8("lanmsg/v1/key"), iters=20_000, dkLen=32)`
- HMAC-SHA512 built on `nacl.hash` only — no hand-written crypto primitives. ~0.25s node/V8 desktop (salt stays `v1`). Iters history: 100k → 50k (pre-release) → 20k in v0.1.1 (Dec 2026; rooms from v0.1.0 codes not reachable across versions, same host serves same JS so no in-host break) for join speed; tradeoff: weak codes 5× cheaper to guess offline vs 100k (2.5× vs 50k). Runs in 1k-iter chunks (~12ms each, 20 total) reporting progress. Web client runs it in a dedicated Web Worker (`js/kdf-worker.js`, `importScripts` nacl-fast + crypto.js; CSP `worker-src 'self'`) → zero main-thread KDF, typing never stutters; main-thread fallback only if `Worker` undefined. Precomputed while user types code (`app.js`, 250ms debounce, in-flight worker terminated on change), so join usually instant. Key returned as transferred Uint8Array, memory only, zeroed on leave.
- `ITERS` constant in `crypto.js`; changing it = protocol version bump (salt `v2`).

## Room id
- `room = hex(nacl.hash(utf8("lanmsg/v1/room") || key))[0:32]` (128-bit, 32 hex chars).
- Server only ever sees `room`. Brute-forcing code from `room` costs full KDF per guess.

## Message encryption
- `nacl.secretbox` (XSalsa20-Poly1305), fresh 24-byte random nonce per msg.
- Plaintext = UTF-8 JSON envelope:
  - `{"k":"msg","id":<uuid>,"nick":str,"color":"#rrggbb","text":str,"ts":<ms>}`
  - `{"k":"hello","nick","color","ts"}` — on join
  - `{"k":"bye","nick","ts"}` — on `pagehide` (best effort)
  - `{"k":"nick","old","nick","color","ts"}` — nick change
- Wire: `{"t":"msg","n":b64(nonce),"c":b64(box)}`.
- Decrypt fail → drop silently (count in debug console only).
- Unknown `k` → ignore (forward compat).

## Host tune-in
Admin never gets room key or code. Reads only per-message copies sealed to admin, sent while tuned in.
- Server startup: ephemeral X25519 keypair `admin_sk/admin_pk` (PyNaCl), memory only, new each run.
- Tune in → server sends room `{"t":"monitor","on":true,"pk":b64(admin_pk)}`. Client shows banner first, then:
  - makes ephemeral `client_esk/client_epk` (per tune-in session), sends `{"t":"hpk","pk":b64(client_epk)}`.
  - sends copy of `hello` envelope (so admin knows nick).
  - every outgoing `msg` also sent as `{"t":"copy","n","c"}` = `nacl.box(envelope, n, admin_pk, client_esk)`. Not relayed.
- Admin TUI decrypts copies w/ `admin_sk` + sender `client_epk`. Live only, nothing stored, never logged.
- HOST reply: server-only frame `{"t":"host","n","c"}` = `nacl.box(envelope, n, client_epk, admin_sk)` per conn. Client shows HOST bubble only for `t:"host"` that opens w/ `admin_pk` from `monitor` frame — relayed `msg` can never carry HOST label (client ignores `host` field in room envelopes).
- Tune out → `{"t":"monitor","on":false}`; clients stop copies, discard `client_esk`. Admin can't read further.
- New client joining tuned room gets `monitor on` right after `joined`.
- Disclosure mandatory: banner before `hpk`/copies. No silent mode, no flag to hide.

## Test vectors
- `tests/vectors.json`: code → key hex → room hex; fixed nonce+plaintext → box b64.
- Python test checks all vectors (hashlib for KDF/room, PyNaCl for box). Regenerate: `scripts/gen_vectors.py`.
- JS: `scripts/check_js_vectors.mjs` (node, run by pytest if node installed, else skipped; `LANMSG_REQUIRE_NODE=1` → fail instead of skip, set in CI). Manual: `/static/test.html` + pick `tests/vectors.json`.
- Copies: every outgoing room envelope (`hello`/`msg`/`nick`/`bye`) gets a copy while tuned in, plus `hello` copy right after `hpk`.

## Threat model / limits (document in README)
- Host sees: IPs, room ids, timing, msg sizes, user counts. Not: codes, keys, nicks, text — except copies sent while host tuned in to a room (never code/key).
- Weak/short codes guessable by host offline (KDF slows, not stops). No code restrictions by design.
- Host serves the JS → malicious host could serve backdoored JS. Trust the host.
- No forward secrecy, no sender auth: anyone w/ code can impersonate any nick.
- Station msgs plaintext, visibly marked. HOST msgs authenticated (box w/ admin_sk) — unforgeable by room members.
- Copies produced by host-served JS → honest behavior assumes honest host (same as all crypto here).
