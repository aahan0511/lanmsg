import pytest

from lanmsg import DISCLAIMER, __version__
from lanmsg.__main__ import build_parser, main


def test_version():
    assert __version__ == "0.1.1"


def test_defaults():
    a = build_parser().parse_args([])
    assert (a.host, a.port, a.headless, a.max_users, a.rate) == (
        "0.0.0.0",
        8765,
        False,
        50,
        (10, 5.0),
    )


def test_args():
    a = build_parser().parse_args(
        ["--host", "127.0.0.1", "--port", "9000", "--headless", "--max-users", "5", "--rate", "3/2"]
    )
    assert (a.host, a.port, a.headless, a.max_users, a.rate) == (
        "127.0.0.1",
        9000,
        True,
        5,
        (3, 2.0),
    )


@pytest.mark.parametrize(
    "bad", [["--rate", "x"], ["--rate", "0/5"], ["--port", "70000"], ["--max-users", "0"]]
)
def test_bad_args(bad):
    with pytest.raises(SystemExit):
        build_parser().parse_args(bad)


def test_help_has_disclaimer(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "no warranty" in out and "AGPL" in out
    assert DISCLAIMER.split(".")[0] in out
