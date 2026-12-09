/* lanmsg crypto (see docs/specs/crypto.md). Needs global `nacl` (vendor/nacl-fast.min.js). */
(function (root) {
  "use strict";
  var nacl = root.nacl;
  var ITERS = 50000;
  var enc = new TextEncoder();
  var dec = new TextDecoder("utf-8", { fatal: true });
  var KEY_SALT = enc.encode("lanmsg/v1/key");
  var ROOM_TAG = enc.encode("lanmsg/v1/room");
  var B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var B64_INV = {};
  for (var i = 0; i < 64; i++) B64_INV[B64[i]] = i;

  function utf8(s) { return enc.encode(s); }

  function b64enc(u8) {
    var out = "", i = 0, n = u8.length;
    for (; i + 2 < n; i += 3) {
      var v = (u8[i] << 16) | (u8[i + 1] << 8) | u8[i + 2];
      out += B64[v >> 18] + B64[(v >> 12) & 63] + B64[(v >> 6) & 63] + B64[v & 63];
    }
    if (i < n) {
      var r = n - i, w = (u8[i] << 16) | (r > 1 ? u8[i + 1] << 8 : 0);
      out += B64[w >> 18] + B64[(w >> 12) & 63] + (r > 1 ? B64[(w >> 6) & 63] : "=") + "=";
    }
    return out;
  }

  function b64dec(s) {
    if (typeof s !== "string" || s.length % 4 !== 0) return null;
    var pad = s.endsWith("==") ? 2 : s.endsWith("=") ? 1 : 0;
    var out = new Uint8Array((s.length / 4) * 3 - pad), o = 0;
    for (var i = 0; i < s.length; i += 4) {
      var v = 0;
      for (var j = 0; j < 4; j++) {
        var ch = s[i + j], d;
        if (ch === "=" && i + 4 === s.length && j >= 4 - pad) d = 0;
        else if ((d = B64_INV[ch]) === undefined) return null;
        v = (v << 6) | d;
      }
      if (o < out.length) out[o++] = v >> 16;
      if (o < out.length) out[o++] = (v >> 8) & 255;
      if (o < out.length) out[o++] = v & 255;
    }
    return out;
  }

  function hex(u8) {
    var s = "";
    for (var i = 0; i < u8.length; i++) s += (u8[i] < 16 ? "0" : "") + u8[i].toString(16);
    return s;
  }

  function concat(a, b) {
    var out = new Uint8Array(a.length + b.length);
    out.set(a, 0);
    out.set(b, a.length);
    return out;
  }

  function normalizeCode(code) { return String(code).trim().normalize("NFC"); }

  // PBKDF2-HMAC-SHA512, dkLen <= 64 (single block). onProgress(frac) optional; yields to event loop.
  function pbkdf2Sha512(password, salt, iters, dkLen, onProgress) {
    var key = password.length > 128 ? nacl.hash(password) : password;
    var inner = new Uint8Array(128 + 64), outer = new Uint8Array(128 + 64);
    for (var i = 0; i < 128; i++) {
      var k = i < key.length ? key[i] : 0;
      inner[i] = k ^ 0x36;
      outer[i] = k ^ 0x5c;
    }
    function hmac(msg) {
      var ih = nacl.hash(concat(inner.subarray(0, 128), msg));
      outer.set(ih, 128);
      return nacl.hash(outer);
    }
    function hmac64(u) { // msg is exactly 64 bytes: reuse buffer
      inner.set(u, 128);
      outer.set(nacl.hash(inner), 128);
      return nacl.hash(outer);
    }
    var block = new Uint8Array(salt.length + 4);
    block.set(salt, 0);
    block[salt.length + 3] = 1;
    var u = hmac(block), t = u.slice();
    var done = 1, CHUNK = 5000;
    return new Promise(function (resolve) {
      function step() {
        var end = Math.min(iters, done + CHUNK);
        for (; done < end; done++) {
          u = hmac64(u);
          for (var j = 0; j < 64; j++) t[j] ^= u[j];
        }
        if (onProgress) onProgress(done / iters);
        if (done < iters) setTimeout(step, 0);
        else resolve(t.slice(0, dkLen));
      }
      step();
    });
  }

  function deriveKey(code, onProgress) {
    return pbkdf2Sha512(utf8(normalizeCode(code)), KEY_SALT, ITERS, 32, onProgress);
  }

  function roomId(key) { return hex(nacl.hash(concat(ROOM_TAG, key))).slice(0, 32); }

  function encodeEnv(env) { return utf8(JSON.stringify(env)); }

  function decodeEnv(bytes) {
    if (!bytes) return null;
    try {
      var env = JSON.parse(dec.decode(bytes));
      return env && typeof env === "object" && !Array.isArray(env) ? env : null;
    } catch (e) {
      return null;
    }
  }

  // Room messages: secretbox w/ room key.
  function seal(key, env, nonce) {
    nonce = nonce || nacl.randomBytes(24);
    return { n: b64enc(nonce), c: b64enc(nacl.secretbox(encodeEnv(env), nonce, key)) };
  }

  function open(key, n, c) {
    var nonce = b64dec(n), box = b64dec(c);
    if (!nonce || nonce.length !== 24 || !box) return null;
    return decodeEnv(nacl.secretbox.open(box, nonce, key));
  }

  // Host copies / HOST msgs: nacl.box (X25519-XSalsa20-Poly1305).
  function boxTo(env, theirPk, mySk, nonce) {
    nonce = nonce || nacl.randomBytes(24);
    return { n: b64enc(nonce), c: b64enc(nacl.box(encodeEnv(env), nonce, theirPk, mySk)) };
  }

  function boxOpen(n, c, theirPk, mySk) {
    var nonce = b64dec(n), box = b64dec(c);
    if (!nonce || nonce.length !== 24 || !box) return null;
    return decodeEnv(nacl.box.open(box, nonce, theirPk, mySk));
  }

  root.LanCrypto = {
    ITERS: ITERS,
    utf8: utf8,
    hex: hex,
    b64enc: b64enc,
    b64dec: b64dec,
    normalizeCode: normalizeCode,
    pbkdf2Sha512: pbkdf2Sha512,
    deriveKey: deriveKey,
    roomId: roomId,
    seal: seal,
    open: open,
    boxTo: boxTo,
    boxOpen: boxOpen,
    keyPair: function () { return nacl.box.keyPair(); },
  };
})(typeof self !== "undefined" ? self : globalThis);
