import hashlib
import json
import os
import shutil
import subprocess
import unicodedata
from base64 import b64decode
from pathlib import Path

import pytest
from nacl.public import Box, PrivateKey, PublicKey
from nacl.secret import SecretBox

ROOT = Path(__file__).parent.parent
V = json.loads((ROOT / "tests" / "vectors.json").read_text("utf-8"))


@pytest.mark.parametrize("v", V["kdf"], ids=lambda v: repr(v["code"])[:20])
def test_kdf_room(v):
    norm = unicodedata.normalize("NFC", v["code"].strip()).encode()
    key = hashlib.pbkdf2_hmac("sha512", norm, b"lanmsg/v1/key", V["iters"], 32)
    assert key.hex() == v["key"]
    assert hashlib.sha512(b"lanmsg/v1/room" + key).hexdigest()[:32] == v["room"]


def test_nfc_and_trim_equivalence():
    by_code = {v["code"]: v for v in V["kdf"]}
    assert by_code["Case Sensitive"]["key"] != by_code["case sensitive"]["key"]
    norm = unicodedata.normalize("NFC", "  café ".strip()).encode()
    key = hashlib.pbkdf2_hmac("sha512", norm, b"lanmsg/v1/key", V["iters"], 32)
    assert key.hex() == by_code["café"]["key"]


def test_secretbox():
    sb = V["secretbox"]
    box = SecretBox(bytes.fromhex(sb["key"]))
    nonce = b64decode(sb["nonce"])
    assert box.encrypt(sb["plaintext"].encode(), nonce).ciphertext == b64decode(sb["c"])
    assert box.decrypt(b64decode(sb["c"]), nonce).decode() == sb["plaintext"]


def test_box():
    bx = V["box"]
    a_sk = PrivateKey(bytes.fromhex(bx["a_sk"]))
    b_sk = PrivateKey(bytes.fromhex(bx["b_sk"]))
    assert bytes(a_sk.public_key).hex() == bx["a_pk"]
    nonce = b64decode(bx["nonce"])
    c = Box(a_sk, PublicKey(bytes.fromhex(bx["b_pk"]))).encrypt(bx["plaintext"].encode(), nonce)
    assert c.ciphertext == b64decode(bx["c"])
    plain = Box(b_sk, PublicKey(bytes.fromhex(bx["a_pk"]))).decrypt(b64decode(bx["c"]), nonce)
    assert plain.decode() == bx["plaintext"]


def test_js_vectors():
    if shutil.which("node") is None:
        if os.environ.get("LANMSG_REQUIRE_NODE"):
            pytest.fail("node required (LANMSG_REQUIRE_NODE set)")
        pytest.skip("node not installed")
    r = subprocess.run(
        ["node", str(ROOT / "scripts" / "check_js_vectors.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
