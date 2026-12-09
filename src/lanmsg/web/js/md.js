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
      '</span><button type="button" class="copy">copy</button></div><pre><code class="hljs">' +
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

  root.LanMd = { render: render, escape: esc };
})(typeof self !== "undefined" ? self : globalThis);
