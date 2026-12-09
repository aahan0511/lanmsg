# Web UI

## Files (`src/lanmsg/web/`)
- `index.html`, `css/app.css`, `js/app.js` (UI), `js/crypto.js`, `js/md.js` (markdown subset), `js/emoji.js` (static list).
- `vendor/nacl-fast.min.js`, `vendor/highlight.min.js` (common langs), `vendor/hljs-light.css`, `vendor/hljs-dark.css`.
- `vendor/LICENSES.txt` (tweetnacl 1.0.3 Unlicense, highlight.js 11.12.0 BSD-3). `test.html` = manual crypto vector runner.
- No external requests ever. Plain `<script>` tags, no modules bundler. CSP meta: `default-src 'none'`, script/style/connect `'self'`.

## Join screen
- Radio motif: 📻 logo, "Tune in" input (type=password w/ show toggle), Enter/btn → join.
- Disclaimer box (always visible, small): "Provided as-is, no warranty. Authors/hosts not responsible for any use or misuse. You are responsible for following applicable laws and network policies. Messages are end-to-end encrypted with your frequency; the host can see who connects, and may tune in to read a frequency — you will always see \"👁 visible to host\" when they do."
- Spinner "tuning…" during KDF; errors (banned, locked, full) shown here.

## Chat screen (WhatsApp-like)
- Header (green bar): 📻 masked freq `••••` (tap to reveal, local only), user count "3 tuned in" / "no one else tuned in", nick chip (tap → edit nick, re-roll color), leave btn (→ join screen, wipes state).
- Body: wallpaper-ish bg; bubbles: self right (light green), others left (white) w/ colored nick, time `HH:MM`, ✓ sent tick (local only). Consecutive same-sender grouping.
- Center chips: system (joined/left/nick changed), date not needed.
- Host tune-in: red non-dismissable banner under header "👁 Visible to host — the host can read this frequency" while monitor on; chips "host tuned in/out". Banner shown before `hpk`/copies sent.
- HOST msgs: left bubble, distinct style + 👁 HOST label — only from `t:"host"` frames.
- Station msgs: centered amber card "📡 STATION · unencrypted" + text.
- Footer: emoji btn → grid popover; auto-grow textarea; send btn. Enter = send, Shift+Enter = newline.
- Auto-scroll when at bottom; "↓ new" pill otherwise.

## Markdown subset (`md.js`)
- Escape HTML first, then: fenced ```lang\n…``` (hljs.highlight if lang known, else highlightAuto), inline `code`, *bold*, _italic_, ~strike~, URLs → `<a rel="noopener noreferrer" target="_blank">`.
- Code block: monospace, horizontal scroll, lang label, copy btn (use `navigator.clipboard` if available else select-text fallback; clipboard API needs secure context).
- Max text 16 000 chars; counter near limit.

## Nick
- Random `Adjective Animal` (e.g. "Quiet Otter") + color from 12-color palette. Edit: 1–32 chars. Kept in memory only.

## Ephemeral
- No localStorage/sessionStorage/cookies/IndexedDB. Refresh = new nick, empty chat, re-enter code.

## Theme / layout
- `prefers-color-scheme` dark/light. Desktop only, min width ~800px; no mobile layout.

## Reconnect
- WS drop → banner "signal lost, retuning…", backoff 1s→10s, rejoin same room (key kept in memory). Fatal error codes → no retry, back to join screen w/ msg.
