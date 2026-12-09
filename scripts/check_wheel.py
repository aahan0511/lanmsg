# Usage: uv run python scripts/check_wheel.py [dist/] — assert wheel+sdist contain web assets.
import sys
import tarfile
import zipfile
from pathlib import Path

REQUIRED = [
    "lanmsg/__init__.py",
    "lanmsg/__main__.py",
    "lanmsg/web/index.html",
    "lanmsg/web/css/app.css",
    "lanmsg/web/js/app.js",
    "lanmsg/web/js/crypto.js",
    "lanmsg/web/js/kdf-worker.js",
    "lanmsg/web/vendor/nacl-fast.min.js",
    "lanmsg/web/vendor/highlight.min.js",
    "lanmsg/web/vendor/LICENSES.txt",
]


def check(names: list[str], label: str) -> bool:
    missing = [r for r in REQUIRED if not any(n.endswith(r) for n in names)]
    for m in missing:
        print(f"{label}: missing {m}")
    return not missing


def main() -> int:
    dist = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    wheels = sorted(dist.glob("lanmsg-*.whl"))
    sdists = sorted(dist.glob("lanmsg-*.tar.gz"))
    if not wheels or not sdists:
        print(f"need wheel + sdist in {dist}/")
        return 1
    ok = True
    for w in wheels:
        with zipfile.ZipFile(w) as z:
            ok &= check(z.namelist(), w.name)
    for s in sdists:
        with tarfile.open(s) as t:
            ok &= check(t.getnames(), s.name)
    print("ok" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
