from __future__ import annotations

import argparse
import asyncio
import logging
from collections import deque
from typing import TYPE_CHECKING

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, RichLog, Static
from textual.worker import Worker, WorkerState

from lanmsg.tui.fmt import (
    SHORT_DISCLAIMER,
    ago,
    clock_str,
    event_line,
    freq_label,
    mark_text,
    short_id,
    signal_bar,
)
from lanmsg.tui.screens import (
    BansScreen,
    ConfirmModal,
    HelpModal,
    InputModal,
    TuneScreen,
)

if TYPE_CHECKING:
    import uvicorn

    from lanmsg.hub import Hub


class _BufferHandler(logging.Handler):
    """Collects server log records for the TUI log pane (stdout is the TUI)."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.lines: deque[str] = deque(maxlen=200)
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record).splitlines()[0])
        except Exception:  # noqa: BLE001 - logging must never raise
            pass


class LanmsgApp(App[None]):
    TITLE = "lanmsg"
    CSS = """
    Screen { background: $background; }
    #header { height: 1; background: $boost; padding: 0 1; }
    #brand { width: auto; }
    #urls { width: 1fr; text-align: right; color: $text-muted; }
    #disclaimer { height: auto; color: $text-muted; padding: 0 1; margin-bottom: 1; }
    #main { height: 1fr; padding: 0 1; }
    .panel { border: round $primary 50%; border-title-color: $text-muted;
             border-subtitle-color: $text-muted; background: $background; }
    .panel:focus-within { border: round $accent; border-title-color: $accent;
                          border-title-style: bold; }
    #dial { width: 3fr; height: 1fr; }
    #side { width: 2fr; min-width: 40; margin-left: 1; }
    #detail { height: auto; padding: 0 1; }
    #conns { height: 1fr; }
    #log { height: 30%; min-height: 7; max-height: 14; margin: 0 1; padding: 0 1; }
    #status { height: 1; background: $boost; padding: 0 1; margin-top: 1; }
    DataTable, RichLog { scrollbar-size-vertical: 1; scrollbar-background: $background; }
    DataTable > .datatable--header { color: $text-muted; background: $background; }
    .banner { height: auto; padding: 1 2; margin: 1 1 0 1; background: $warning;
              color: $background; }
    .screen-head { height: auto; padding: 1 2 0 2; }
    #feed { height: 1fr; margin: 1 1 0 1; padding: 0 1; }
    #reply { margin: 1 1 1 1; }
    #bans { height: 1fr; margin: 1 1 0 1; }
    InputModal, ConfirmModal, HelpModal { align: center middle; }
    .dialog { width: 64; max-width: 90%; height: auto; max-height: 90%;
              border: round $primary; border-title-color: $primary;
              border-title-style: bold; background: $surface; padding: 1 2; }
    .dialog.wide { width: 84; }
    .dialog .prompt { margin-bottom: 1; }
    .dialog .hint { margin-top: 1; color: $text-muted; }
    .buttons { height: auto; margin-top: 1; align-horizontal: right; }
    .buttons Button { margin-left: 2; }
    """
    BINDINGS = [
        Binding("t", "tune", "Tune in"),
        Binding("b", "ban_room", "Ban freq"),
        Binding("u", "unban_room", "Unban"),
        Binding("k", "kick", "Kick"),
        Binding("i", "ban_ip_room", "Ban IP@freq", show=False),
        Binding("I", "ban_ip", "Ban IP", show=False),
        Binding("s", "station", "Station"),
        Binding("S", "station_all", "Station all", show=False),
        Binding("l", "lock", "Lock"),
        Binding("m", "max_users", "Max users", show=False),
        Binding("r", "rate", "Rate", show=False),
        Binding("B", "bans", "Bans"),
        Binding("question_mark", "help", "Help"),
        Binding("Q", "request_quit", "Quit"),
        Binding("ctrl+c", "request_quit", "Quit", show=False, priority=True),
    ]
    MAIN_ONLY = frozenset(
        "tune ban_room unban_room kick ban_ip_room ban_ip station station_all lock "
        "max_users rate bans".split()
    )

    def __init__(
        self,
        hub: Hub,
        config: uvicorn.Config | None = None,
        urls: list[str] | None = None,
    ) -> None:
        super().__init__()
        self.hub = hub
        self.config = config
        self.urls = urls or []
        self.server: uvicorn.Server | None = None
        self._server_worker: Worker | None = None
        self._log_handler = _BufferHandler()
        self._events = hub.subscribe()
        self._stats: list[dict] = []

    # ---- layout -------------------------------------------------------------

    def compose(self) -> ComposeResult:
        urls = "   ".join(self.urls) or "(no server)"
        with Horizontal(id="header"):
            yield Static("[b]lanmsg[/b]  [b reverse red] ON AIR [/]", id="brand")
            yield Static(f"join  [b]{urls}[/b]", id="urls")
        yield Static(SHORT_DISCLAIMER, id="disclaimer")
        with Horizontal(id="main"):
            yield DataTable(id="dial", classes="panel", cursor_type="row", zebra_stripes=True)
            with Vertical(id="side"):
                yield Static("No freq selected.", id="detail", classes="panel")
                yield DataTable(id="conns", classes="panel", cursor_type="row", cell_padding=2)
        yield RichLog(id="log", classes="panel", wrap=False, markup=False, max_lines=1000)
        yield Static(id="status")
        yield Footer(show_command_palette=False)

    def on_mount(self) -> None:
        dial = self.query_one("#dial", DataTable)
        dial.border_title = "Dial"
        dial.add_column("", key="mark", width=6)
        dial.add_column("freq", key="freq")
        dial.add_column("id", key="id")
        dial.add_column("users", key="users")
        dial.add_column("msg/min", key="rate")
        dial.add_column("signal", key="signal")
        conns = self.query_one("#conns", DataTable)
        conns.border_title = "Connections"
        conns.add_columns("conn", "ip", "joined")
        self.query_one("#detail", Static).border_title = "Frequency"
        self.query_one("#log", RichLog).border_title = "Events"
        self.query_one("#log", RichLog).border_subtitle = "metadata only"
        dial.focus()
        root = logging.getLogger()
        root.addHandler(self._log_handler)
        self.run_worker(self._consume_events(), name="events", exclusive=False)
        if self.config is not None:
            import uvicorn

            self.server = uvicorn.Server(self.config)
            self._server_worker = self.run_worker(self.server.serve(), name="server")
        self.log_line(f"{clock_str()} lanmsg on air. {len(self.urls)} join URL(s).")
        self.refresh_all()
        self.set_interval(1.0, self.refresh_all)

    def on_unmount(self) -> None:
        if self.server is not None:
            self.server.should_exit = True
        logging.getLogger().removeHandler(self._log_handler)
        self.hub.unsubscribe(self._events)

    # ---- data ---------------------------------------------------------------

    def log_line(self, text: str) -> None:
        self.query_one("#log", RichLog).write(text)

    async def _consume_events(self) -> None:
        while True:
            ev = await self._events.get()
            self.handle_event(ev)

    def handle_event(self, ev: dict) -> None:
        t = ev.get("type")
        if t == "content":
            # decrypted copy: only to the open Tuned view, never to the log
            screen = self.screen
            if isinstance(screen, TuneScreen) and screen.room == ev.get("room"):
                env = ev.get("env")
                if isinstance(env, dict):
                    screen.show_content(env)
            return
        screen = self.screen
        if isinstance(screen, TuneScreen) and ev.get("room") == screen.room:
            if t == "leave" and ev.get("count") == 0:
                screen.show_note("Freq went silent (everyone left).")
            elif t == "ban" and ev.get("kind") == "room":
                screen.show_note("Freq banned.")
        line = event_line(ev)
        if line is not None:
            self.log_line(line)

    def selected_room(self) -> str | None:
        dial = self.query_one("#dial", DataTable)
        if not dial.row_count:
            return None
        try:
            key = dial.coordinate_to_cell_key(dial.cursor_coordinate).row_key
        except Exception:  # noqa: BLE001 - empty / out of range
            return None
        room = key.value
        return room if room in self.hub.rooms else None

    def selected_conn(self) -> tuple[str, str] | None:
        """(conn_id, ip) highlighted in the conn list of the selected freq."""
        room = self.selected_room()
        conns = self.query_one("#conns", DataTable)
        if room is None or not conns.row_count:
            return None
        try:
            key = conns.coordinate_to_cell_key(conns.cursor_coordinate).row_key
        except Exception:  # noqa: BLE001
            return None
        c = self.hub.conns.get(str(key.value))
        return (c.id, c.ip) if c is not None and c.room == room else None

    def refresh_all(self) -> None:
        while self._log_handler.lines:
            self.log_line(f"{clock_str()} {self._log_handler.lines.popleft()}")
        self._stats = self.hub.stats()
        self._refresh_dial()
        self._refresh_detail()
        self._refresh_status()

    def _refresh_dial(self) -> None:
        dial = self.query_one("#dial", DataTable)
        prev = self.selected_room()
        dial.clear()
        for s in self._stats:
            dial.add_row(
                mark_text(s["tuned"], s["banned"]),
                freq_label(s["room"]),
                short_id(s["room"]),
                str(s["users"]),
                str(s["msgs_per_min"]),
                signal_bar(s["msgs_per_min"]),
                key=s["room"],
            )
        if prev is not None and prev in self.hub.rooms:
            dial.move_cursor(row=dial.get_row_index(prev), animate=False)

    def _refresh_detail(self) -> None:
        room = self.selected_room()
        detail = self.query_one("#detail", Static)
        conns = self.query_one("#conns", DataTable)
        prev = self.selected_conn()
        conns.clear()
        s = next((x for x in self._stats if x["room"] == room), None)
        if room is None or s is None:
            detail.update(
                "[dim]No freq selected.[/dim]"
                if self._stats
                else "[dim]No active freqs.\nShare a join URL to get started.[/dim]"
            )
            detail.border_subtitle = ""
            conns.border_subtitle = ""
            return
        now = self.hub.clock()
        flags = mark_text(s["tuned"], s["banned"], sep="  ").markup
        rate = f"{s['msg_count']}  [dim]({s['msgs_per_min']}/min)[/dim]"
        detail.update(
            f"[b]{freq_label(room)}[/b]   {flags}\n"
            f"[dim]{room}[/dim]\n\n"
            f"[dim]uptime[/dim] {ago(now - s['created'])}\n"
            f"[dim]users [/dim] {s['users']}\n"
            f"[dim]msgs  [/dim] {rate}"
        )
        detail.border_subtitle = short_id(room)
        conns.border_subtitle = f"{len(s['conns'])} conn(s)  [dim]tab to focus[/dim]"
        for c in s["conns"]:
            joined = ago(now - c["joined_at"]) if c["joined_at"] is not None else "?"
            conns.add_row(c["id"], c["ip"], joined, key=c["id"])
        if prev is not None and prev[0] in {c["id"] for c in s["conns"]}:
            conns.move_cursor(row=conns.get_row_index(prev[0]), animate=False)

    def _refresh_status(self) -> None:
        st = self.hub.settings
        n, secs = st.rate
        lock = "[b reverse red] LOCKED [/]" if st.locked else "[b green]open[/]"
        fields = (
            ("conns", f"[b]{len(self.hub.conns)}[/b]"),
            ("freqs", f"[b]{len(self.hub.rooms)}[/b]"),
            ("server", lock),
            ("max/freq", f"[b]{st.max_users}[/b]"),
            ("rate", f"[b]{n}/{secs:g}s[/b]"),
            (
                "bans",
                f"[b]{len(self.hub.banned_rooms)}[/b] freq [b]{len(self.hub.banned_ips)}[/b] ip",
            ),
        )
        self.query_one("#status", Static).update(
            "   ".join(f"[dim]{k}[/dim] {v}" for k, v in fields)
        )
        dial = self.query_one("#dial", DataTable)
        dial.border_subtitle = f"{len(self._stats)} active" if self._stats else "no active freqs"

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "dial":
            self._refresh_detail()

    # ---- actions ------------------------------------------------------------

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in self.MAIN_ONLY and len(self.screen_stack) > 1:
            return False
        return True

    def _need_room(self) -> str | None:
        room = self.selected_room()
        if room is None:
            self.notify("Select a freq first.", severity="warning")
        return room

    def _need_conn(self) -> tuple[str, str] | None:
        c = self.selected_conn()
        if c is None:
            self.notify("Select a conn in the conn list first (tab).", severity="warning")
        return c

    def action_tune(self) -> None:
        room = self._need_room()
        if room is not None:
            self.push_screen(TuneScreen(self.hub, room))

    def action_ban_room(self) -> None:
        room = self._need_room()
        if room is None:
            return

        def done(ok: bool | None) -> None:
            if ok:
                self.hub.ban_room(room)
                self.refresh_all()

        self.push_screen(ConfirmModal(f"Ban {freq_label(room)} {short_id(room)}?"), done)

    def action_unban_room(self) -> None:
        room = self.selected_room()
        if room is not None and room in self.hub.banned_rooms:
            self.hub.unban_room(room)
            self.refresh_all()
        else:
            self.push_screen(BansScreen(self.hub))

    def action_kick(self) -> None:
        c = self._need_conn()
        if c is not None:
            self.hub.kick(c[0])
            self.refresh_all()

    def action_ban_ip_room(self) -> None:
        room, c = self.selected_room(), self._need_conn()
        if room is None or c is None:
            return

        def done(ok: bool | None) -> None:
            if ok:
                self.hub.ban_ip_from_room(c[1], room)
                self.refresh_all()

        self.push_screen(ConfirmModal(f"Ban {c[1]} from {freq_label(room)}?"), done)

    def action_ban_ip(self) -> None:
        c = self._need_conn()
        if c is None:
            return

        def done(ok: bool | None) -> None:
            if ok:
                self.hub.ban_ip(c[1])
                self.refresh_all()

        self.push_screen(ConfirmModal(f"Ban {c[1]} from ALL freqs?"), done)

    def action_station(self) -> None:
        room = self._need_room()
        if room is None:
            return

        def done(text: str | None) -> None:
            if text and text.strip():
                n = self.hub.station(text, room)
                self.notify(f"Station msg sent to {n} conn(s).")

        self.push_screen(InputModal(f"Station msg → {freq_label(room)} {short_id(room)}"), done)

    def action_station_all(self) -> None:
        def done(text: str | None) -> None:
            if text and text.strip():
                n = self.hub.station(text)
                self.notify(f"Station msg sent to {n} conn(s).")

        self.push_screen(InputModal(f"Station msg → ALL {len(self.hub.rooms)} freq(s)"), done)

    def action_lock(self) -> None:
        self.hub.set_locked(not self.hub.settings.locked)
        self.refresh_all()

    def action_max_users(self) -> None:
        def done(text: str | None) -> None:
            if text is None:
                return
            try:
                n = int(text)
            except ValueError:
                n = 0
            if n <= 0:
                self.notify(f"Invalid number {text!r}.", severity="error")
                return
            self.hub.set_max_users(n)
            self.refresh_all()

        cur = str(self.hub.settings.max_users)
        self.push_screen(InputModal("Max users per freq", value=cur), done)

    def action_rate(self) -> None:
        from lanmsg.__main__ import parse_rate

        def done(text: str | None) -> None:
            if text is None:
                return
            try:
                n, secs = parse_rate(text)
            except argparse.ArgumentTypeError as e:
                self.notify(str(e), severity="error")
                return
            self.hub.set_rate(n, secs)
            self.refresh_all()

        n, secs = self.hub.settings.rate
        self.push_screen(InputModal("Rate limit per conn (N/SECONDS)", value=f"{n}/{secs:g}"), done)

    def action_bans(self) -> None:
        self.push_screen(BansScreen(self.hub))

    def action_help(self) -> None:
        self.push_screen(HelpModal())

    def action_request_quit(self) -> None:
        if not self.hub.conns:
            self.run_worker(self._shutdown(), name="shutdown")
            return

        def done(ok: bool | None) -> None:
            if ok:
                self.run_worker(self._shutdown(), name="shutdown")

        self.push_screen(ConfirmModal(f"Quit? {len(self.hub.conns)} conn(s) will drop."), done)

    async def _shutdown(self) -> None:
        if self.server is not None and self._server_worker is not None:
            self.server.should_exit = True
            try:
                await asyncio.wait_for(self._server_worker.wait(), 5.0)
            except Exception:  # noqa: BLE001 - timeout / worker error: exit anyway
                pass
        self.exit()

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        if event.worker is self._server_worker and event.state == WorkerState.ERROR:
            self.log_line(f"{clock_str()} server stopped: {event.worker.error!r}")
            self.notify("Server stopped with an error; see log.", severity="error")
