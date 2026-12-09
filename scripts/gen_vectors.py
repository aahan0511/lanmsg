# Regenerate crypto test vectors: uv run python scripts/gen_vectors.py > tests/vectors.json
import hashlib
import json
import unicodedata
from base64 import b64encode

from nacl.public import Box, PrivateKey
from nacl.secret import SecretBox

ITERS = 20_000


def derive(code: str) -> bytes:
    norm = unicodedata.normalize("NFC", code.strip()).encode()
    return hashlib.pbkdf2_hmac("sha512", norm, b"lanmsg/v1/key", ITERS, 32)


def room(key: bytes) -> str:
    return hashlib.sha512(b"lanmsg/v1/room" + key).hexdigest()[:32]


CODES = [
    "a",
    "hunter2",
    "  spaces around  ",
    "Case Sensitive",
    "case sensitive",
    "café",  # NFD -> NFC "café"
    "日本語 \U0001f4fb",
    "x" * 200,  # > HMAC block size
]


def main() -> None:
    kdf = []
    for code in CODES:
        key = derive(code)
        kdf.append({"code": code, "key": key.hex(), "room": room(key)})
    key = bytes.fromhex(kdf[1]["key"])
    env = {
        "k": "msg",
        "id": "00000000-0000-4000-8000-000000000000",
        "nick": "Quiet Otter",
        "color": "#25d366",
        "text": "hi ❤ `code`",
        "ts": 1700000000000,
    }
    plain = json.dumps(env, separators=(",", ":"), ensure_ascii=False)
    nonce = bytes(range(24))
    secretbox = {
        "key": key.hex(),
        "nonce": b64encode(nonce).decode(),
        "plaintext": plain,
        "c": b64encode(SecretBox(key).encrypt(plain.encode(), nonce).ciphertext).decode(),
    }
    a_sk, b_sk = PrivateKey(bytes([1] * 32)), PrivateKey(bytes([2] * 32))
    nonce2 = bytes(range(24, 48))
    box = {
        "a_sk": bytes(a_sk).hex(),
        "a_pk": bytes(a_sk.public_key).hex(),
        "b_sk": bytes(b_sk).hex(),
        "b_pk": bytes(b_sk.public_key).hex(),
        "nonce": b64encode(nonce2).decode(),
        "plaintext": plain,
        "c": b64encode(
            Box(a_sk, b_sk.public_key).encrypt(plain.encode(), nonce2).ciphertext
        ).decode(),
    }
    out = {"iters": ITERS, "kdf": kdf, "secretbox": secretbox, "box": box}
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
