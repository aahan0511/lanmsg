from __future__ import annotations

import socket


def lan_ips() -> list[str]:
    """Best-effort non-loopback IPv4 addresses of this host. No packets are sent."""
    ips: list[str] = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ips.append(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(str(info[4][0]))
    except OSError:
        pass
    out: list[str] = []
    for ip in ips:
        if not ip.startswith("127.") and ip != "0.0.0.0" and ip not in out:
            out.append(ip)
    return out


def join_urls(host: str, port: int) -> list[str]:
    if host not in ("0.0.0.0", ""):
        return [f"http://{host}:{port}"]
    return [f"http://{ip}:{port}" for ip in lan_ips()] or [f"http://127.0.0.1:{port}"]


def port_free(host: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()
