/* Markdown subset -> safe HTML (see docs/specs/web-ui.md). Uses global `hljs` if present. */
(function (root) {
  "use strict";

  function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function highlight(code, lang) {
    var hljs = root.hljs;
    if (!hljs) return esc(code);
    try {
      if (lang && hljs.getLanguage(lang)) {
        return hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
      }
      return hljs.highlightAuto(code).value;
    } catch (e) {
      return esc(code);
    }
  }

  function codeBlock(code, lang) {
    var label = lang && root.hljs && root.hljs.getLanguage(lang) ? lang : (lang || "code");
    return '<div class="code"><div class="code-head"><span>' + esc(label) +
      '</span><button type="button" class="copy" aria-label="Copy code">Copy</button></div><pre><code class="hljs">' +
      highlight(code, lang) + "</code></pre></div>";
  }

  var URL_RE = /\bhttps?:\/\/[^\s<>"'`]+[^\s<>"'`.,:;!?)\]}]/g;
  var FMT = [
    [/(^|[^\w*])\*(?=\S)([^*\n]*?\S)\*(?![\w*])/g, "strong"],
    [/(^|[^\w_])_(?=\S)([^_\n]*?\S)_(?![\w_])/g, "em"],
    [/(^|[^\w~])~(?=\S)([^~\n]*?\S)~(?![\w~])/g, "del"],
  ];

  // Plain segment (no fences): inline code + links become placeholders, rest formatted.
  function inline(text) {
    var slots = [];
    function slot(html) { slots.push(html); return "\u0000" + (slots.length - 1) + "\u0000"; }
    text = text.replace(/\u0000/g, "");
    text = text.replace(/`([^`\n]+)`/g, function (_, c) { return slot("<code>" + esc(c) + "</code>"); });
    text = text.replace(URL_RE, function (u) {
      var e = esc(u);
      return slot('<a href="' + e + '" target="_blank" rel="noopener noreferrer">' + e + "</a>");
    });
    text = esc(text);
    for (var i = 0; i < FMT.length; i++) {
      var tag = FMT[i][1];
      text = text.replace(FMT[i][0], function (_, pre, body) {
        return pre + "<" + tag + ">" + body + "</" + tag + ">";
      });
    }
    text = text.replace(/\n/g, "<br>");
    return text.replace(/\u0000(\d+)\u0000/g, function (_, n) { return slots[+n]; });
  }

  function render(text) {
    var out = "", last = 0, m;
    var FENCE = /```([\w+#.-]*)[^\S\n]*\n?([\s\S]*?)```/g;
    while ((m = FENCE.exec(text)) !== null) {
      out += inline(text.slice(last, m.index).replace(/\n$/, ""));
      out += codeBlock(m[2].replace(/\n$/, ""), m[1].toLowerCase());
      last = FENCE.lastIndex;
      if (text[last] === "\n") last++;
    }
    return out + inline(text.slice(last));
  }

  // Source highlighting for the composer: same regexes/order as render(), output = runs of
  // source text w/ style flags. MARKER 1, BOLD 2, ITALIC 4, STRIKE 8, CODE 16, URL 32, FENCE 64.
  var SLOT = "\u0002", GONE = "\u0003";

  function fill(bits, a, b, v) { for (var i = a; i < b; i++) bits[i] |= v; }

  function inlineBits(seg, off, bits) {
    var s = seg.replace(/`([^`\n]+)`/g, function (all, c, i) {
      fill(bits, off + i, off + i + all.length, 16);
      bits[off + i] |= 1;
      bits[off + i + all.length - 1] |= 1;
      return SLOT.repeat(all.length);
    });
    s = s.replace(URL_RE, function (u, i) {
      fill(bits, off + i, off + i + u.length, 32);
      return SLOT.repeat(u.length);
    });
    var FLAG = { strong: 2, em: 4, del: 8 };
    for (var k = 0; k < FMT.length; k++) {
      var flag = FLAG[FMT[k][1]];
      s = s.replace(FMT[k][0], function (all, pre, body, i) {
        var st = off + i + pre.length, end = st + body.length + 2;
        fill(bits, st, end, flag);
        bits[st] |= 1;
        bits[end - 1] |= 1;
        return pre + GONE + body + GONE;
      });
    }
  }

  function spans(text) {
    var n = text.length, bits = new Uint8Array(n), last = 0, m;
    var FENCE = /```([\w+#.-]*)[^\S\n]*\n?([\s\S]*?)```/g;
    while ((m = FENCE.exec(text)) !== null) {
      inlineBits(text.slice(last, m.index), last, bits);
      var e = FENCE.lastIndex, bodyStart = e - 3 - m[2].length;
      fill(bits, m.index, e, 64);
      fill(bits, m.index, bodyStart, 1);
      fill(bits, e - 3, e, 1);
      last = e;
      if (text[last] === "\n") last++;
    }
    inlineBits(text.slice(last), last, bits);
    var out = [], start = 0;
    for (var i = 1; i <= n; i++) {
      if (i === n || bits[i] !== bits[start]) {
        out.push({ t: text.slice(start, i), f: bits[start] });
        start = i;
      }
    }
    return out;
  }

  root.LanMd = { render: render, escape: esc, spans: spans };
})(typeof self !== "undefined" ? self : globalThis);
