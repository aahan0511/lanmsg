# Web UI

## Files (`src/lanmsg/web/`)
- `index.html`, `css/app.css`, `js/app.js` (UI), `js/crypto.js`, `js/md.js` (markdown subset), `js/kdf-worker.js` (KDF Web Worker: `importScripts` nacl + crypto.js).
- `vendor/nacl-fast.min.js`, `vendor/highlight.min.js` (common langs), `vendor/hljs-light.css`, `vendor/hljs-dark.css`.
- `vendor/LICENSES.txt` (tweetnacl 1.0.3 Unlicense, highlight.js 11.12.0 BSD-3). `test.html` = manual crypto vector runner.
- No external requests ever. Plain `<script>` tags, no modules bundler. CSP meta: `default-src 'none'`, script/style/connect/worker `'self'`.

## Look
- Vintage-receiver direction: flat panels, hairline borders, FM dial w/ warm backlight glow, orange needle, status lamp (grey off / amber tuning / olive-green ready). System font stacks only; mono only for freq readout + code.
- Palette light: cream/paper surfaces (`#e9dfcb` bg, `#f6f0e3` panel, `#fcf9f2` raised), walnut ink `#2b1f15`, amber accent `#a8500c` (btn, focus, own bubbles `#f4e0c2`), teal links `#22605a`, oxblood host `#7c1d1f`, brass station `#9a7826`.
- Palette dark: brown-charcoal (`#15100c` / `#1e1813` / `#28201a`), cream text `#f0e5d0`, amber phosphor accent `#f0a03a`, teal links `#82c8bd`, host `#8f2a27`, brass `#c7a049`.
- All text + btn labels WCAG AA (≥4.5:1) incl. timestamps on own bubbles. Nick colors: 12 muted warm-friendly hues, rendered via `color-mix` w/ ink (72% light / 58% dark) so ≥4.5:1 both themes.
- No emoji anywhere in UI chrome. Icons = inline SVG (stroke, `currentColor`) in HTML or built via `createElementNS`; else text labels.
- Visible focus ring on all controls; `prefers-reduced-motion` kills transitions/animation. Motion only: needle sweep, lamp pulse while tuning.

## Join screen
- Wordmark `lanmsg` + 1-line explainer. FM dial (88–108 scale, ticks via CSS gradients, needle = KDF progress) + lamp/status text ("Off air" / "Waiting" / "Tuning N%" / "Ready" / "Connecting").
- "Frequency" input, SVG eye show/hide toggle w/ `aria-pressed`, Enter/btn "Tune in" → join.
- No password-manager save/fill: input `type=text` masked by CSS `-webkit-text-security: disc` (`.masked` class, toggle flips class) when `CSS.supports`; else fallback `type=password` + `autocomplete="one-time-code"` (toggle flips type). No `name`; `autocomplete=off autocapitalize=off autocorrect=off spellcheck=false data-1p-ignore data-lpignore=true data-bwignore data-form-type=other` on code input, nick input, join form. Value cleared on entering chat.
- Disclaimer (always visible, small): "Provided as-is, no warranty. Authors/hosts not responsible for any use or misuse. You are responsible for following applicable laws and network policies. Messages are end-to-end encrypted with your frequency; the host can see who connects, and may tune in to read a frequency. You will always see \"visible to host\" when they do."
- Errors (banned, locked, full) shown under btn.

## KDF precompute (`app.js` + `kdf-worker.js`)
- Input idle 250ms → new Worker `/static/js/kdf-worker.js`, posted `{code}`; worker runs `LanCrypto.deriveKey`, posts `{p}` progress then `{key}` (Uint8Array, buffer transferred). Needle/lamp show progress, "Ready" when done. KDF never on main thread when `Worker` exists (fallback to main-thread `deriveKey` only if `Worker` undefined); worker error → join error msg.
- Submit: same normalized code done/in flight → reuse its promise (instant join if done), dial shows remaining progress; else start fresh.
- Input change → terminate in-flight worker, drop cached promise/key (finished unclaimed key zeroed). Leave/endSession → drop too + session key zeroed. Key memory-only, no storage APIs.

## Chat screen
- Header (panel, hairline bottom): wordmark, green lamp, masked freq `••••` mono (click to reveal, local only), count "3 tuned in" / "no one else tuned in", nick chip w/ color dot (click → inline edit: "Color" re-roll, "Save"; Esc cancels), "Leave" btn (→ join screen, wipes state).
- Body: plain bg, centered column max ~860px. Bubbles: self right (amber tint), others left (raised white/dark) w/ colored nick, time `HH:MM`, SVG check = sent (local only). Consecutive same-sender grouping.
- System lines: centered muted text between short rules (joined/left/nick changed); warn variant red.
- Host tune-in: red non-dismissable banner under header (eye SVG + "Visible to host. The host can read this frequency.") while monitor on; lines "Host tuned in. Messages are visible to the host." / "Host tuned out". Banner shown before `hpk`/copies sent.
- HOST msgs: left bubble, red-tinted + "Host" label — only from `t:"host"` frames.
- Station msgs: full-width amber card w/ left rail, "Station broadcast" + "Not encrypted, sent by the host to everyone. HH:MM" + text.
- Footer: formatting toolbar + bordered compose box (live-highlight editor + SVG arrow send btn). Enter = send, Shift+Enter = newline (hint at toolbar right). No emoji picker (OS picker still works).
- Toolbar (`role=toolbar`, aria-labels, tooltips w/ shortcuts): Bold `*` (Ctrl+B), Italic `_` (Ctrl+I), Strike `~` (Ctrl+Shift+X), Inline code `` ` `` (Ctrl+E), Code block (Ctrl+Shift+`) + language select (Auto + common hljs langs). Cmd works for Ctrl on macOS.
- Behavior: wrap selection (trimmed of edge whitespace) in markers; no selection → insert pair, caret between; selection already wrapped (inside or just outside) → unwrap. Code block: own lines, ```` ```lang\n…\n``` ````; selecting a whole fence unwraps. Operates on char offsets into composer text; Buttons don't steal focus (mousedown preventDefault).
- Composer = `div#input` `contenteditable="plaintext-only"` (fallback `true` if unsupported, e.g. older Firefox), `role=textbox aria-multiline`, spellcheck on, placeholder via `:empty::before`, max-height 160px scroll. Source of truth = plain markdown text (sent text identical to what md.js gets).
- Live inline rendering: on input (skipped while IME composing, redone on `compositionend`) read plain text, save caret as char offsets, rebuild highlight spans from `LanMd.spans(text)` via `createElement`/`textContent` only (never innerHTML). Bold/italic/strike/inline code/fenced block (mono + bg, no hljs)/URL (link color, not clickable); markers dimmed. Diff render: unchanged leading/trailing nodes kept; caret restored only if DOM changed. Trailing `\n` → sentinel `<br data-s>` so caret shows on empty last line.
- `LanMd.spans` (md.js) mirrors `render()` regexes + order exactly; parity checked by `scripts/check_md_spans.mjs` (pytest runs it if node present).
- Editing: Enter send, Shift+Enter → own `\n` insert; paste/drop → plain text only; own undo stack (snapshots {text, sel}, typing coalesced 800ms, 200 max): Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y, `historyUndo/Redo` beforeinput. Ctrl+U blocked. Cleared on send/leave.
- Perf (Chromium, i7): 16k chars prose ~8ms/keystroke, no long tasks; 16k worst-case dense markup (~2500 spans) ~30–40ms/keystroke (browser editing cost on many nodes).
- Auto-scroll when at bottom; "New messages" pill otherwise.
- Bubble spacing: 16px between sender groups, 4px within group; padding 8/13px; time floats right w/ 14px gap (drops below code blocks). Bubbles w/ code block: fixed 86% width so code isn't cramped.
- Per-message copy: SVG copy btn beside every bubble (outside edge: right of others, left of own), shown on row hover / keyboard focus, `aria-label="Copy message"`; copies raw markdown source; "Copied" / "Press Ctrl+C" tooltip 1.5s.
- Copy fallback (both copy kinds): Clipboard API in secure ctx, else hidden textarea + `execCommand("copy")` (works on http LAN), else select node + "Press Ctrl+C".

## Markdown subset (`md.js`)
- Escape HTML first, then: fenced ```lang\n…``` (hljs.highlight if lang known, else highlightAuto), inline `code`, *bold*, _italic_, ~strike~, URLs → `<a rel="noopener noreferrer" target="_blank">`.
- Code block: monospace, horizontal scroll, header (lang label + "Copy" btn) `position: sticky` in log scroller so copy stays reachable mid-way through long blocks; copy btn (use `navigator.clipboard` if available else select-text fallback; clipboard API needs secure context).
- Max text 16 000 chars; counter near limit.

## Nick
- Random `Adjective Animal` (e.g. "Quiet Otter") + color from 12-color palette. Edit: 1–32 chars. Kept in memory only.

## Ephemeral
- No localStorage/sessionStorage/cookies/IndexedDB. Refresh = new nick, empty chat, re-enter code.

## Theme / layout
- `prefers-color-scheme` dark/light. Desktop only, min width ~800px; no mobile layout.

## Reconnect
- WS drop → banner "signal lost, retuning…", backoff 1s→10s, rejoin same room (key kept in memory). Fatal error codes → no retry, back to join screen w/ msg.
