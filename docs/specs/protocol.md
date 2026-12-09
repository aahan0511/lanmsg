# Protocol (WebSocket `/ws`, JSON text frames, v1)

## Client → server
- `{"t":"join","room":<32 hex>,"v":1}` — must be first frame, within 10s, else close.
- `{"t":"msg","n":b64,"c":b64}` — relayed to all others in room (not echoed).
- `{"t":"ping"}` → `{"t":"pong"}`.
- `{"t":"hpk","pk":b64}` — client ephemeral pubkey after `monitor on`. Not relayed.
- `{"t":"copy","n","c"}` — admin-sealed copy of own msg while tuned. Not relayed. Counts toward rate limit w/ its msg as 1.

## Server → client
- `{"t":"joined","count":n}` — n incl. self.
- `{"t":"presence","count":n}` — on any join/leave in room.
- `{"t":"msg","n","c"}` — relayed, no sender info.
- `{"t":"station","text":str,"ts":ms,"scope":"room"|"all"}` — plaintext admin msg.
- `{"t":"monitor","on":bool,"pk":b64?}` — host tuned in/out of room (`pk` only when on).
- `{"t":"host","n","c"}` — HOST msg boxed admin→this client. Server-only; never produced from client frames.
- `{"t":"error","code":str,"msg":str}` then close for fatal codes.
- `{"t":"pong"}`.

## Error codes
- fatal (close after): `banned`, `room_banned`, `locked`, `room_full`, `kicked`, `bad_join`, `version`.
- non-fatal: `rate_limited` (msg dropped), `bad_frame` (dropped; 5 in a row → close).

## Limits (defaults, TUI-adjustable)
- Max frame: 64 KiB. Max `c` decoded: 48 KiB (~16k chars text after overhead fine).
- Rate: 10 msgs / 5 s per conn (token bucket).
- Max users/room: 50. Max total conns: 500. Max conns/IP: 10.
- Close codes: 1008 policy (bans/kick), 1009 too big, 1013 full/locked.

## Validation
- `room`: `^[0-9a-f]{32}$`. `n`: b64 → 24 bytes. `c`: valid b64. Else `bad_frame`.
- Unknown `t` → `bad_frame`.
