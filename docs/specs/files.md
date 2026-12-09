# Files (v0.2)

Encrypted file/image sharing. Relay only, never on disk (server or client). Late joiners never get earlier files.

## Limits
- Max file: 10 MB (10_485_760 bytes), client-enforced; server enforces byte budget.
- Chunk: 24 KiB raw → fits 64 KiB frame after b64+box+b64.
- Server byte budget: 2 MB/s per conn, separate from msg rate limit. Over → `rate_limited`.
- One outgoing file at a time per client (queue rest).

## Envelopes (inside ciphertext, see crypto.md)
- `{"k":"file","fid":<uuid>,"name":str,"mime":str,"size":int,"chunks":int,"sha":<hex sha512>,"nick","color","ts"}` — header, sent first.
- `{"k":"chunk","fid","i":int,"data":b64}` — each chunk.
- Wire: header uses `{"t":"msg",...}`; chunks use `{"t":"chunk","n","c"}` so server can apply byte budget (leaks "file transfer" + size to host; accepted).

## Receive
- Header → placeholder bubble w/ name, size, progress bar.
- Assemble in memory; all chunks → verify `sha` (nacl.hash) → Blob. Mismatch/missing → "transfer failed".
- No chunk for 30s → discard, "transfer failed".
- Images (`image/png|jpeg|gif|webp`) → inline preview via blob URL, click → full view, download btn. Everything else (incl. SVG — script risk) → file card + download btn. Never auto-open.
- Blob URLs revoked on leave/refresh.

## Send
- Attach btn (📎), drag-drop onto chat, paste image from clipboard (screenshots; `paste` event works on http).
- Sender bubble shows progress; cancel btn → stops sending, receivers time out.

## Host tune-in
- While tuned, client sends `copy` of file header only (no chunk copies). TUI shows file card: name, mime, size. No content, no save.

## Protocol/server changes
- protocol.md: add `chunk` frame both directions (relayed, not echoed). Bump `v` → 2; v1 clients ignore unknown `k`.
- Hub: per-conn byte token bucket; TUI dial shows KB/s per freq.

## Acceptance
- 10 MB file A→B intact (sha match), image previews inline, 10 MB + 1 byte rejected client-side, paste screenshot works, nothing in localStorage/disk.
