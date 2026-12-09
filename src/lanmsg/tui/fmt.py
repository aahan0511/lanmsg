from __future__ import annotations

import re
import time

from rich.text import Text

SHORT_DISCLAIMER = (
    "As-is, no warranty; you are responsible for lawful use. "
    "Host sees who connects; tuning in is always disclosed to clients."
)

FREQ_STEPS = 201  # 88.0 .. 108.0 MHz in 0.1 steps
BARS = "▁▂▃▅▇"
BAR_LEVELS = (0, 1, 5, 15, 40)  # msgs/min thresholds
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
MAX_NICK = 32


def freq_label(room: str) -> str:
    i = int(room[:8], 16) % FREQ_STEPS
    return f"{88 + i / 10:.1f} MHz"


def short_id(room: str) -> str:
    return f"{room[:4]}…{room[-2:]}"


def signal_bar(msgs_per_min: int) -> str:
    n = sum(1 for t in BAR_LEVELS if msgs_per_min >= t)
    return BARS[:n].ljust(len(BARS))


def mark_text(tuned: bool, banned: bool, sep: str = " ") -> Text:
    """Text badges for a freq: TUNED (reverse yellow), BANNED (red)."""
    out = Text()
    if tuned:
        out.append("TUNED", style="bold reverse yellow")
    if banned:
        if out:
            out.append(sep)
        out.append("BANNED", style="bold red")
    return out


def ago(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    return f"{s // 3600}h{s % 3600 // 60:02d}m"


def clock_str(ts_ms: int | None = None) -> str:
    t = time.localtime((ts_ms / 1000) if ts_ms else None)
    return time.strftime("%H:%M:%S", t)


def clean(value: object, limit: int | None = None) -> str:
    s = CTRL_RE.sub("", value if isinstance(value, str) else "")
    return s[:limit] if limit else s


def nick_text(env: dict, key: str = "nick") -> Text:
    nick = clean(env.get(key), MAX_NICK) or "?"
    color = env.get("color")
    style = f"bold {color}" if isinstance(color, str) and COLOR_RE.fullmatch(color) else "bold"
    return Text(nick, style=style)


def content_line(env: dict) -> Text | None:
    """Render a decrypted client envelope for the Tuned view. Never logged."""
    k = env.get("k")
    ts = env.get("ts") if isinstance(env.get("ts"), int) else None
    line = Text(f"{clock_str(ts)} ", style="dim")
    if k == "msg":
        line.append_text(nick_text(env))
        line.append(": ")
        line.append(clean(env.get("text")).replace("\r", ""))
    elif k == "hello":
        line.append_text(nick_text(env))
        line.append(" tuned in", style="dim")
    elif k == "bye":
        line.append_text(nick_text(env))
        line.append(" left", style="dim")
    elif k == "nick":
        line.append(clean(env.get("old"), MAX_NICK) or "?", style="bold")
        line.append(" is now ", style="dim")
        line.append_text(nick_text(env))
    else:
        return None
    return line


def event_line(ev: dict) -> str | None:
    """Metadata-only log line for a hub event. Content/stats events → None."""
    t = ev.get("type")
    room = ev.get("room")
    where = f"{freq_label(room)} {short_id(room)}" if isinstance(room, str) else "all freqs"
    ip = ev.get("ip", "")
    conn = ev.get("conn", "")
    if t == "join":
        body = f"join   {where}  {ip} [{conn}]  users={ev.get('count')}"
    elif t == "leave":
        body = f"leave  {where}  {ip} [{conn}]  users={ev.get('count')}"
    elif t == "reject":
        body = f"reject {where}  {ip}  {ev.get('code')}"
    elif t == "ban":
        target = {"room": where, "ip": ip, "room_ip": f"{ip} from {where}"}[ev["kind"]]
        body = f"ban    {target}  kicked={ev.get('kicked')}"
    elif t == "unban":
        target = {"room": where, "ip": ip, "room_ip": f"{ip} from {where}"}[ev["kind"]]
        body = f"unban  {target}"
    elif t == "kick":
        body = f"kick   {ip} [{conn}]" if conn else f"kick   {ip} x{ev.get('kicked')}"
    elif t == "rate_limited":
        body = f"limit  {where}  {ip} [{conn}] rate limited"
    elif t == "station":
        body = f"station → {where}  sent={ev.get('sent')}"
    elif t == "tune":
        body = f"tune   {'in' if ev.get('on') else 'out'}  {where}"
    elif t == "lock":
        body = f"server {'LOCKED' if ev.get('locked') else 'unlocked'}"
    else:
        return None
    return f"{clock_str(ev.get('ts'))} {body}"
