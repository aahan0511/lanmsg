import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lanmsg.app import WEB_DIR, create_app
from lanmsg.hub import Hub

ASSETS = [
    "css/app.css",
    "js/app.js",
    "js/crypto.js",
    "js/md.js",
    "js/emoji.js",
    "vendor/nacl-fast.min.js",
    "vendor/highlight.min.js",
    "vendor/hljs-light.css",
    "vendor/hljs-dark.css",
]


@pytest.fixture
def client():
    return TestClient(create_app(Hub()))


def test_index_references_served_assets(client):
    html = client.get("/").text
    refs = re.findall(r'(?:src|href)="/static/([^"]+)"', html)
    assert set(ASSETS) <= set(refs)
    for ref in refs:
        assert client.get(f"/static/{ref}").status_code == 200, ref


def test_disclaimer_and_csp_on_join_screen(client):
    html = client.get("/").text
    assert "Provided as-is, no warranty" in html
    assert "visible to host" in html
    assert "Content-Security-Policy" in html and "default-src 'none'" in html


def test_no_external_urls_in_own_web_code():
    for p in [WEB_DIR / "index.html", *WEB_DIR.glob("js/*.js"), *WEB_DIR.glob("css/*.css")]:
        text = p.read_text("utf-8")
        assert not re.search(r"(?:src|href)=[\"']https?:", text), p
        assert "fetch(" not in text and "XMLHttpRequest" not in text, p


def test_no_persistent_storage_in_web_code():
    for p in WEB_DIR.glob("js/*.js"):
        text = p.read_text("utf-8")
        for bad in ("localStorage", "sessionStorage", "indexedDB", "document.cookie"):
            assert bad not in text, (p, bad)


def test_host_bubble_only_from_host_frames():
    app = (WEB_DIR / "js" / "app.js").read_text("utf-8")
    assert app.count('who: "host"') == 1
    host_fn = app[app.index("function onHost") :]
    assert 'who: "host"' in host_fn[: host_fn.index("\n  }\n")]


def test_vendor_licenses_present():
    text = (Path(WEB_DIR) / "vendor" / "LICENSES.txt").read_text("utf-8")
    assert "tweetnacl" in text and "highlight.js" in text
