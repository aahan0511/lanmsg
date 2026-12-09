/* KDF off main thread: in {code} -> out {p: frac}* then {key: Uint8Array} (transferred). */
importScripts("/static/vendor/nacl-fast.min.js", "/static/js/crypto.js");
self.onmessage = function (e) {
  self.LanCrypto.deriveKey(e.data.code, function (f) { self.postMessage({ p: f }); })
    .then(function (key) { self.postMessage({ key: key }, [key.buffer]); });
};
