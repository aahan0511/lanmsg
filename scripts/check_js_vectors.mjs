// Check web/js/crypto.js against tests/vectors.json: node scripts/check_js_vectors.mjs
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import vm from "node:vm";

const root = new URL("../", import.meta.url);
const read = (p) => readFileSync(new URL(p, root), "utf8");
const ctx = { TextEncoder, TextDecoder, setTimeout, Promise, console, Uint8Array };
ctx.self = ctx;
vm.createContext(ctx);
// nacl-fast uses crypto.getRandomValues or node crypto via require
ctx.crypto = globalThis.crypto;
ctx.require = createRequire(import.meta.url);
vm.runInContext(read("src/lanmsg/web/vendor/nacl-fast.min.js"), ctx);
vm.runInContext(read("src/lanmsg/web/js/crypto.js"), ctx);
const C = ctx.LanCrypto, nacl = ctx.nacl;
const V = JSON.parse(read("tests/vectors.json"));
const fromHex = (h) => Uint8Array.from(h.match(/../g).map((x) => parseInt(x, 16)));
let fail = 0;
const check = (name, got, want) => {
  if (got !== want) { fail++; console.log(`FAIL ${name}: got ${got} want ${want}`); }
};

check("iters", C.ITERS, V.iters);
for (const v of V.kdf) {
  const t0 = Date.now();
  const key = await C.deriveKey(v.code);
  const ms = Date.now() - t0;
  check(`key ${JSON.stringify(v.code)}`, C.hex(key), v.key);
  check(`room ${JSON.stringify(v.code)}`, C.roomId(key), v.room);
  console.log(`kdf ${ms}ms`);
}
const sb = V.secretbox, key = fromHex(sb.key), n = C.b64dec(sb.nonce);
check("secretbox c", C.b64enc(nacl.secretbox(C.utf8(sb.plaintext), n, key)), sb.c);
check("secretbox open", JSON.stringify(C.open(key, sb.nonce, sb.c)), sb.plaintext);
check("secretbox seal", C.seal(key, JSON.parse(sb.plaintext), n).c, sb.c);
check("secretbox tamper", C.open(key, sb.nonce, "A" + sb.c.slice(1)), null);
const bx = V.box;
check("a_pk", C.hex(nacl.box.keyPair.fromSecretKey(fromHex(bx.a_sk)).publicKey), bx.a_pk);
check("box c", C.boxTo(JSON.parse(bx.plaintext), fromHex(bx.b_pk), fromHex(bx.a_sk),
  C.b64dec(bx.nonce)).c, bx.c);
check("box open", JSON.stringify(C.boxOpen(bx.nonce, bx.c, fromHex(bx.a_pk), fromHex(bx.b_sk))),
  bx.plaintext);
for (const s of ["", "f", "fo", "foo", "foob", "fooba", "foobar"]) {
  const b = C.b64enc(C.utf8(s));
  check(`b64 ${s}`, b, Buffer.from(s).toString("base64"));
  check(`unb64 ${s}`, new TextDecoder().decode(C.b64dec(b)), s);
}
check("b64 bad", C.b64dec("@@@@"), null);
console.log(fail ? `${fail} failed` : "all ok");
process.exit(fail ? 1 : 0);
