import json

from nacl.public import Box, PrivateKey
from textual.widgets import DataTable, Input, RichLog

from lanmsg.hub import Hub, _b64
from lanmsg.tui import LanmsgApp
from lanmsg.tui.fmt import content_line, event_line, freq_label, short_id, signal_bar
from lanmsg.tui.screens import BansScreen, ConfirmModal, InputModal, TuneScreen

R1 = "a" * 32
R2 = "b" * 32


def join(hub, room, ip="10.0.0.2"):
    c = hub.connect(ip)
    assert hub.join(c, {"t": "join", "v": 1, "room": room})
    return c


def log_text(app):
    return "\n".join(str(line.text) for line in app.query_one("#log", RichLog).lines)


def test_fmt_helpers():
    f = freq_label(R1)
    assert f.endswith(" MHz") and 88.0 <= float(f.split()[0]) <= 108.0
    assert short_id("a3f9" + "0" * 26 + "c1") == "a3f9…c1"
    assert signal_bar(0).strip() == "▁" and signal_bar(100) == "▁▂▃▅▇"
    assert event_line({"type": "content", "env": {"text": "x"}}) is None
    assert event_line({"type": "stats", "rooms": []}) is None
    line = content_line({"k": "msg", "nick": "a\x1b[31mb", "color": "red;x", "text": "hi"})
    assert line is not None and "\x1b" not in line.plain and "hi" in line.plain


async def test_dial_shows_room_and_ban():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        join(hub, R1)
        join(hub, R1, "10.0.0.3")
        await pilot.pause(1.2)
        dial = app.query_one("#dial", DataTable)
        assert dial.row_count == 1
        row = dial.get_row(R1)
        assert row[1] == freq_label(R1) and row[3] == "2"
        assert app.query_one("#conns", DataTable).row_count == 2
        assert "join" in log_text(app)

        await pilot.press("b")
        assert isinstance(app.screen, ConfirmModal)
        await pilot.press("y")
        await pilot.pause()
        assert R1 in hub.banned_rooms and R1 not in hub.rooms
        assert dial.row_count == 0
        assert "ban" in log_text(app)

        await pilot.press("B")
        assert isinstance(app.screen, BansScreen)
        bans = app.screen.query_one(DataTable)
        assert bans.row_count == 1
        await pilot.press("enter")
        assert R1 not in hub.banned_rooms
        await pilot.press("escape")
        assert not isinstance(app.screen, BansScreen)


async def test_station_modal_calls_hub(monkeypatch):
    hub = Hub()
    calls = []
    monkeypatch.setattr(hub, "station", lambda text, room=None: calls.append((text, room)) or 1)
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        join(hub, R1)
        await pilot.pause(1.2)
        await pilot.press("s")
        assert isinstance(app.screen, InputModal)
        await pilot.press(*"hello", "enter")
        await pilot.press("S")
        await pilot.press(*"all", "enter")
        await pilot.pause()
    assert calls == [("hello", R1), ("all", None)]


async def test_kick_and_ip_ban_from_conn_list():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        a = join(hub, R1, "10.0.0.2")
        join(hub, R1, "10.0.0.3")
        await pilot.pause(1.2)
        conns = app.query_one("#conns", DataTable)
        conns.move_cursor(row=conns.get_row_index(a.id))
        await pilot.press("k")
        assert a.closed and a.id not in hub.conns
        await pilot.pause(1.1)
        await pilot.press("i", "y")
        assert hub.room_ip_bans == {R1: {"10.0.0.3"}}
        assert not hub.rooms


async def test_lock_max_users_rate():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        await pilot.press("l")
        assert hub.settings.locked
        await pilot.press("m")
        app.screen.query_one(Input).value = "7"
        await pilot.press("enter")
        assert hub.settings.max_users == 7
        await pilot.press("r")
        app.screen.query_one(Input).value = "3/2"
        await pilot.press("enter")
        assert hub.settings.rate == (3, 2.0)
        await pilot.press("r")
        app.screen.query_one(Input).value = "bad"
        await pilot.press("enter")
        assert hub.settings.rate == (3, 2.0)


async def test_tune_in_feed_and_host_reply():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        c = join(hub, R1)
        await pilot.pause(1.2)
        await pilot.press("t")
        assert isinstance(app.screen, TuneScreen)
        assert R1 in hub.tuned
        esk = PrivateKey.generate()
        hub.handle(c, {"t": "hpk", "pk": _b64(bytes(esk.public_key))})
        env = {"k": "hello", "nick": "alice", "color": "#ff0000", "ts": 1}
        box = Box(esk, hub.admin_pk).encrypt(json.dumps(env).encode())
        hub.handle(c, {"t": "copy", "n": _b64(box.nonce), "c": _b64(box.ciphertext)})
        await pilot.pause()
        feed = app.screen.query_one("#feed", RichLog)
        assert any("alice" in str(line.text) for line in feed.lines)
        assert "alice" not in log_text(app)

        await pilot.press("escape")
        assert R1 not in hub.tuned
        await pilot.press("t")
        c.outbox.clear()
        await pilot.press(*"yo", "enter")
        hub.handle(c, {"t": "hpk", "pk": _b64(bytes(esk.public_key))})
        await pilot.press(*"hi", "enter")
        frames = [f for f in c.outbox if f["t"] == "host"]
        assert len(frames) == 1
        await pilot.press("escape")
    assert not hub.tuned


async def test_dial_keys_inert_in_tuned_view():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        join(hub, R1)
        await pilot.pause(1.2)
        await pilot.press("t")
        app.screen.query_one("#feed", RichLog).focus()
        await pilot.press("b", "l")
        assert not hub.banned_rooms and not hub.settings.locked
        assert isinstance(app.screen, TuneScreen)


async def test_quit_confirm_when_conns():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test() as pilot:
        join(hub, R2)
        await pilot.press("Q")
        assert isinstance(app.screen, ConfirmModal)
        await pilot.press("n")
        assert not isinstance(app.screen, ConfirmModal)
        await pilot.press("Q", "y")
        await pilot.pause()
    assert app.return_code == 0


async def test_text_marks_and_panels():
    hub = Hub()
    app = LanmsgApp(hub)
    async with app.run_test(size=(100, 30)) as pilot:
        join(hub, R1)
        hub.tune_in(R1)
        app.refresh_all()
        await pilot.pause()
        dial = app.query_one("#dial", DataTable)
        assert str(dial.get_row(R1)[0]) == "TUNED"
        assert dial.border_title == "Dial"
        assert app.query_one("#log", RichLog).border_title == "Events"
        hub.tune_out(R1)
