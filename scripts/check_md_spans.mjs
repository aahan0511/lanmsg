// Parity: composer highlighting (LanMd.spans) vs rendered markdown (LanMd.render): node scripts/check_md_spans.mjs
import { readFileSync } from "node:fs";
import vm from "node:vm";

const ctx = {};
ctx.self = ctx;
vm.createContext(ctx);
vm.runInContext(readFileSync(new URL("../src/lanmsg/web/js/md.js", import.meta.url), "utf8"), ctx);
const Md = ctx.LanMd;
const TAG = { strong: 2, em: 4, del: 8, code: 16, a: 32, pre: 64 };
const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" };

function fromHtml(html) {
  html = html.replace(/<div class="code-head">[\s\S]*?<\/div>/g, "");
  const out = [], stack = [];
  const re = /<(\/?)(\w+)[^>]*>|&(amp|lt|gt|quot|#39);|([\s\S])/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    if (m[2]) {
      if (m[2] === "br") continue;
      if (m[1]) stack.splice(stack.lastIndexOf(m[2]), 1);
      else stack.push(m[2]);
      continue;
    }
    const ch = m[3] ? ENT[m[3]] : m[4];
    let f = 0;
    for (const t of stack) f |= TAG[t] || 0;
    if (f & 64) f = 64;
    out.push([ch, f]);
  }
  return out;
}

function fromSpans(text) {
  const out = [];
  for (const s of Md.spans(text)) {
    if (s.f & 1) continue;
    for (const ch of s.t) out.push([ch, s.f & 64 ? 64 : s.f]);
  }
  return out;
}

const key = (arr) => arr.filter(([c]) => c !== "\n").map(([c, f]) => c + f).join("|");
const S = [
  "plain text", "*bold* _it_ ~st~", "a*b*c *x* y", "*a _b_ c*", "_a *b* c_", "~*_all_*~",
  "`code *x*` and *b `c` d*", "see https://x.lan/a_b_c, ok", "*https://x.lan* end",
  "<b>*esc*</b> & 'q' \"d\"", "* not* *not *", "**double**", "x_y_z _ok_", "1*2*3",
  "pre\n```py\nprint(*a*)\n```\npost *b*", "```\nno lang\n```", "in ```js x=1``` line",
  "multi\n*line*\n_two_ lines", "*open\nclose*", "a ~b~c ~d~", "tail *", "`unclosed",
  "https://a.lan/x)", "*_~`all`~_*", "x*y* *z*w", "(*paren*)", "*a*_b_", "_*a*_",
];
let fail = 0;
for (const t of S) {
  const a = key(fromHtml(Md.render(t))), b = key(fromSpans(t));
  if (a !== b) { fail++; console.log("FAIL", JSON.stringify(t), "\n render:", a, "\n spans: ", b); }
  if (Md.spans(t).map((s) => s.t).join("") !== t) { fail++; console.log("FAIL concat", JSON.stringify(t)); }
}
console.log(fail ? `${fail} failures` : `all ok (${S.length})`);
process.exit(fail ? 1 : 0);
