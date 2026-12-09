from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, DataTable, Footer, Input, Label, RichLog, Static

from lanmsg.tui.fmt import content_line, freq_label, short_id

if TYPE_CHECKING:
    from lanmsg.hub import Hub

HELP = """\
[b]Dial[/b]
  ↑/↓      select freq          tab   focus conn list
  t        tune in (live decrypted feed + HOST reply; clients see banner)
  b / u    ban / unban selected freq
  k        kick selected conn
  i        ban selected conn's IP from this freq
  I        ban selected conn's IP globally
  s / S    station msg → selected freq / all freqs
  l        toggle server lock
  m / r    set max users per freq / rate limit
  B        bans list (Enter unbans)
  ?        this help      Q / ctrl+c   quit

[b]Tuned[/b]
  Enter    send HOST reply      Esc / T   tune out
"""


class InputModal(ModalScreen[str | None]):
    """Single-line prompt. Dismisses with text, or None on cancel."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, prompt: str, value: str = "", placeholder: str = "") -> None:
        super().__init__()
        self.prompt = prompt
        self.value = value
        self.placeholder = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog") as box:
            box.border_title = "Input"
            yield Label(self.prompt, classes="prompt")
            yield Input(self.value, placeholder=self.placeholder, id="modal-input")
            with Horizontal(classes="buttons"):
                yield Button("OK", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "ok":
            self.dismiss(self.query_one("#modal-input", Input).value)
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmModal(ModalScreen[bool]):
    BINDINGS = [
        Binding("escape,n", "answer(False)", "No"),
        Binding("y", "answer(True)", "Yes"),
    ]

    def __init__(self, prompt: str) -> None:
        super().__init__()
        self.prompt = prompt

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog") as box:
            box.border_title = "Confirm"
            yield Label(self.prompt, classes="prompt")
            with Horizontal(classes="buttons"):
                yield Button("Yes (y)", variant="error", id="yes")
                yield Button("No (n)", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "yes")

    def action_answer(self, value: bool) -> None:
        self.dismiss(value)


class HelpModal(ModalScreen[None]):
    BINDINGS = [Binding("escape,question_mark,q", "close", "Close")]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog wide") as box:
            box.border_title = "Help"
            yield Static(HELP.rstrip())
            yield Label("Esc to close", classes="hint")

    def action_close(self) -> None:
        self.dismiss(None)


class BansScreen(Screen[None]):
    BINDINGS = [Binding("escape,B", "app.pop_screen", "Back")]

    def __init__(self, hub: Hub) -> None:
        super().__init__()
        self.hub = hub

    def compose(self) -> ComposeResult:
        yield Static(
            "[b]Bans[/b]   [dim]Enter unbans highlighted row · Esc back[/dim]",
            classes="screen-head",
        )
        yield DataTable(
            id="bans", classes="panel", cursor_type="row", zebra_stripes=True, cell_padding=2
        )
        yield Footer(show_command_palette=False)

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.border_title = "Bans"
        table.add_columns("kind", "target")
        self.refresh_bans()

    def refresh_bans(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for room in sorted(self.hub.banned_rooms):
            table.add_row("freq", f"{freq_label(room)} {short_id(room)}  {room}", key=f"r|{room}")
        for ip in sorted(self.hub.banned_ips):
            table.add_row("ip", ip, key=f"i|{ip}")
        for room, ips in sorted(self.hub.room_ip_bans.items()):
            for ip in sorted(ips):
                where = f"{freq_label(room)} {short_id(room)}"
                table.add_row("ip@freq", f"{ip} from {where}", key=f"ri|{ip}|{room}")
        n = table.row_count
        table.border_subtitle = f"{n} ban(s)" if n else "no bans"

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        key = str(event.row_key.value)
        kind, _, rest = key.partition("|")
        if kind == "r":
            self.hub.unban_room(rest)
        elif kind == "i":
            self.hub.unban_ip(rest)
        elif kind == "ri":
            ip, _, room = rest.partition("|")
            self.hub.unban_ip_from_room(ip, room)
        self.refresh_bans()


class TuneScreen(Screen[None]):
    """Live decrypted feed of one freq. Content shown here only, never logged."""

    BINDINGS = [Binding("escape", "tune_out", "Tune out"), Binding("T", "tune_out", show=False)]

    def __init__(self, hub: Hub, room: str) -> None:
        super().__init__()
        self.hub = hub
        self.room = room

    def compose(self) -> ComposeResult:
        yield Static(
            f"[b]TUNED IN[/b]   {freq_label(self.room)}  {short_id(self.room)}\n"
            'Clients on this freq see a "visible to host" banner. '
            "Content shown here only, never logged.",
            classes="banner",
        )
        yield RichLog(id="feed", classes="panel", wrap=True, markup=False, highlight=False)
        yield Input(placeholder="HOST reply (Enter to send, Esc to tune out)", id="reply")
        yield Footer(show_command_palette=False)

    def on_mount(self) -> None:
        feed = self.query_one("#feed", RichLog)
        feed.border_title = "Live feed"
        feed.border_subtitle = "decrypted admin copies"
        if self.hub.tune_in(self.room) or self.room in self.hub.tuned:
            feed.write(Text("Tuned in. Showing messages from now on.", style="dim"))
        else:
            feed.write(Text("Freq is gone; nothing to tune in to.", style="red"))
        self.query_one("#reply", Input).focus()

    def on_unmount(self) -> None:
        self.hub.tune_out(self.room)

    def show_content(self, env: dict) -> None:
        line = content_line(env)
        if line is not None:
            self.query_one("#feed", RichLog).write(line)

    def show_note(self, text: str) -> None:
        self.query_one("#feed", RichLog).write(Text(text, style="dim italic"))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        text = event.value
        if not text.strip():
            return
        event.input.value = ""
        sent = self.hub.host_send(self.room, text)
        line = Text("HOST", style="bold reverse")
        line.append(f": {text}", style="")
        if not sent:
            line.append("  (not delivered: no clients ready)", style="dim red")
        self.query_one("#feed", RichLog).write(line)

    def action_tune_out(self) -> None:
        self.app.pop_screen()
