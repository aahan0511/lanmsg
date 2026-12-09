from __future__ import annotations

import argparse
import sys

from lanmsg import DISCLAIMER, __version__


def parse_rate(value: str) -> tuple[int, float]:
    try:
        msgs, _, secs = value.partition("/")
        n, s = int(msgs), float(secs)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid rate {value!r}, expected N/SECONDS") from None
    if n <= 0 or s <= 0:
        raise argparse.ArgumentTypeError(f"invalid rate {value!r}, values must be > 0")
    return n, s


def positive_int(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid number {value!r}") from None
    if n <= 0:
        raise argparse.ArgumentTypeError(f"{value!r} must be > 0")
    return n


def port_number(value: str) -> int:
    n = positive_int(value)
    if n > 65535:
        raise argparse.ArgumentTypeError(f"invalid port {value!r}")
    return n


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lanmsg",
        description="LAN radio-style end-to-end encrypted chat. "
        "Others join from a browser at http://<your-ip>:<port>.",
        epilog=f"DISCLAIMER: {DISCLAIMER} License: AGPL-3.0-or-later.",
    )
    p.add_argument("--host", default="0.0.0.0", help="bind address (default: %(default)s)")
    p.add_argument("--port", type=port_number, default=8765, help="port (default: %(default)s)")
    p.add_argument("--headless", action="store_true", help="run server without the admin TUI")
    p.add_argument(
        "--max-users", type=positive_int, default=50, help="max users per room (default: 50)"
    )
    p.add_argument(
        "--rate",
        type=parse_rate,
        default=(10, 5.0),
        metavar="N/SECONDS",
        help="per-connection message rate limit (default: 10/5)",
    )
    p.add_argument("--version", action="version", version=f"lanmsg {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    import uvicorn

    from lanmsg.app import create_app
    from lanmsg.hub import MAX_FRAME, Hub, Settings
    from lanmsg.net import join_urls, port_free

    if not port_free(args.host, args.port):
        print(
            f"lanmsg: port {args.port} on {args.host} is busy; try --port <other>",
            file=sys.stderr,
        )
        return 1
    hub = Hub(Settings(max_users=args.max_users, rate=args.rate))
    config = uvicorn.Config(
        create_app(hub),
        host=args.host,
        port=args.port,
        ws_max_size=MAX_FRAME,
        access_log=False,
        log_level="warning",
        log_config=None if not args.headless else uvicorn.config.LOGGING_CONFIG,
    )
    if not args.headless:
        from lanmsg.tui import LanmsgApp

        LanmsgApp(hub, config, join_urls(args.host, args.port)).run()
        return 0
    print(f"lanmsg {__version__} ON AIR. {DISCLAIMER}", flush=True)
    for url in join_urls(args.host, args.port):
        print(f"  join: {url}", flush=True)
    try:
        uvicorn.Server(config).run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
