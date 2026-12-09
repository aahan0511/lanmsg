/* lanmsg web client UI (see docs/specs/web-ui.md, protocol.md, crypto.md). Memory only. */
(function () {
  "use strict";
  var C = window.LanCrypto, Md = window.LanMd, nacl = window.nacl;

  var MAX_TEXT = 16000;
  var FATAL = ["banned", "room_banned", "kicked", "bad_join", "version", "bad_frame", "too_big",
    "locked", "room_full", "server_full", "slow"];
  var PALETTE = ["#b5452b", "#b03a5b", "#7b4b94", "#4f5d9c", "#2e7d8c", "#3f7f5a", "#6f8a2e",
    "#a8780f", "#c2621a", "#8a5a3c", "#5e6b78", "#9c3d7a"];
  var ADJ = ["Quiet", "Brave", "Clever", "Sleepy", "Swift", "Gentle", "Lucky", "Fuzzy", "Witty",
    "Calm", "Bold", "Shy", "Jolly", "Mellow", "Sunny", "Cosmic", "Silent", "Happy", "Nimble",
    "Curious", "Daring", "Fancy", "Grumpy", "Humble", "Lively", "Mighty", "Proud", "Rusty",
    "Snappy", "Zesty"];
  var ANIMAL = ["Otter", "Fox", "Panda", "Koala", "Falcon", "Badger", "Lynx", "Owl", "Heron",
    "Gecko", "Bison", "Moose", "Raven", "Seal", "Tiger", "Wombat", "Yak", "Zebra", "Llama",
    "Lemur", "Marten", "Newt", "Orca", "Puffin", "Quokka", "Sloth", "Toucan", "Walrus", "Ferret",
    "Hedgehog"];

  function $(id) { return document.getElementById(id); }
  var el = {
    join: $("join"), chat: $("chat"), form: $("join-form"), code: $("code"), codeShow: $("code-show"),
    joinBtn: $("join-btn"), joinError: $("join-error"), needle: $("needle"), lamp: $("lamp"),
    dialText: $("dial-text"),
    freq: $("freq"), count: $("count"), nickChip: $("nick-chip"), nickForm: $("nick-form"),
    nickInput: $("nick-input"), nickRoll: $("nick-roll"), leave: $("leave"),
    hostBanner: $("host-banner"), lostBanner: $("lost-banner"), log: $("log"), newPill: $("new-pill"),
    input: $("input"), counter: $("counter"), lang: $("lang"),
    send: $("send"),
  };

  // ---- state (memory only) ------------------------------------------------
  var S = null; // session: {code, key, room, ws, joined, everJoined, retry, timer, ping, fatal}
  var me = { nick: randomNick(), color: pick(PALETTE) };
  var mon = { on: false, adminPk: null, sk: null, gen: 0 }; // host tune-in state
  var lastSender = null, lastTs = 0, freqShown = false, debug = { dropped: 0 };

  function pick(a) { return a[nacl.randomBytes(1)[0] % a.length]; }
  function randomNick() { return pick(ADJ) + " " + pick(ANIMAL); }
  function uuid() {
    var b = nacl.randomBytes(16);
    b[6] = (b[6] & 15) | 64;
    b[8] = (b[8] & 63) | 128;
    var h = C.hex(b);
    return h.slice(0, 8) + "-" + h.slice(8, 12) + "-" + h.slice(12, 16) + "-" + h.slice(16, 20) +
      "-" + h.slice(20);
  }
  function hhmm(ts) {
    var d = new Date(ts);
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  function cleanNick(n) {
    return typeof n === "string" ? n.replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, 32) : "";
  }
  function cleanColor(c) {
    return typeof c === "string" && /^#[0-9a-fA-F]{6}$/.test(c) ? c : "#667781";
  }

  // ---- join screen ----------------------------------------------------------
  // Mask via CSS (type=text) so password managers never offer to save/fill the code.
  var CSS_MASK = !!(window.CSS && CSS.supports && CSS.supports("-webkit-text-security", "disc"));
  if (!CSS_MASK) {
    el.code.setAttribute("autocomplete", "one-time-code");
    el.code.type = "password";
  }
  function setMasked(masked) {
    if (CSS_MASK) el.code.classList.toggle("masked", masked);
    else el.code.type = masked ? "password" : "text";
    el.codeShow.setAttribute("aria-pressed", String(!masked));
    var label = masked ? "Show frequency" : "Hide frequency";
    el.codeShow.title = label;
    el.codeShow.setAttribute("aria-label", label);
  }
  el.codeShow.addEventListener("click", function () {
    setMasked(el.codeShow.getAttribute("aria-pressed") === "true");
    el.code.focus();
  });

  // Background KDF while typing: one in-flight/finished derivation for the current code.
  var pre = null, preTimer = null;

  function setDial(frac, state, text) {
    el.needle.style.left = "calc(18px + (100% - 36px) * " + Math.max(0, Math.min(1, frac)) + ")";
    el.lamp.className = "lamp" + (state ? " " + state : "");
    el.dialText.textContent = text;
  }

  function dropPrecompute() {
    clearTimeout(preTimer);
    preTimer = null;
    if (pre && !pre.claimed) {
      pre.stop();
      if (pre.key) pre.key.fill(0);
    }
    pre = null;
  }

  // Runs KDF in a Worker (keeps typing smooth); main thread only if Worker unsupported.
  function derive(code, onProgress) {
    if (typeof Worker === "undefined") {
      return { promise: C.deriveKey(code, onProgress), stop: function () {} };
    }
    var w = new Worker("/static/js/kdf-worker.js");
    var promise = new Promise(function (resolve, reject) {
      w.onmessage = function (e) {
        var d = e.data || {};
        if (d.key instanceof Uint8Array) {
          w.terminate();
          resolve(d.key);
        } else if (typeof d.p === "number") {
          onProgress(d.p);
        }
      };
      w.onerror = function (e) {
        e.preventDefault();
        w.terminate();
        reject(new Error("kdf worker failed"));
      };
    });
    w.postMessage({ code: code });
    return { promise: promise, stop: function () { w.terminate(); } };
  }

  function precompute(code) {
    if (pre && pre.code === code) return pre;
    dropPrecompute();
    var p = { code: code, frac: 0, key: null, claimed: false, watch: null, stop: null };
    pre = p;
    var job = derive(code, function (f) {
      p.frac = f;
      if (p.watch) p.watch(f);
      else if (pre === p && f < 1) setDial(f, "busy", "Tuning " + Math.floor(f * 100) + "%");
    });
    p.stop = job.stop;
    p.promise = job.promise.then(function (key) {
      if (pre !== p && !p.claimed) { key.fill(0); return null; }
      p.key = key;
      if (pre === p && !p.watch) setDial(1, "on", "Ready");
      return key;
    });
    p.promise.catch(function () {
      if (pre === p) setDial(0, "", "Waiting");
    });
    return p;
  }

  el.code.addEventListener("input", function () {
    dropPrecompute();
    el.joinError.textContent = "";
    var code = C.normalizeCode(el.code.value);
    if (!code) { setDial(0, "", "Off air"); return; }
    setDial(0, "", "Waiting");
    preTimer = setTimeout(function () { preTimer = null; precompute(code); }, 250);
  });

  el.form.addEventListener("submit", function (e) {
    e.preventDefault();
    var code = C.normalizeCode(el.code.value);
    if (!code) { el.joinError.textContent = "Enter a frequency (any secret phrase)."; return; }
    el.joinError.textContent = "";
    el.joinBtn.disabled = true;
    el.code.disabled = true;
    clearTimeout(preTimer);
    var p = precompute(code);
    p.claimed = true;
    pre = null;
    function show(f) { setDial(f, "busy", "Tuning " + Math.floor(f * 100) + "%"); }
    p.watch = show;
    show(p.frac);
    p.promise.then(function (key) {
      setDial(1, "on", "Connecting");
      S = { code: code, key: key, room: C.roomId(key), ws: null, joined: false,
        everJoined: false, retry: 0, timer: null, ping: null, fatal: null };
      connect();
    }, function () {
      showJoin("Could not derive the key in this browser. Reload and try again.");
    });
  });

  function showJoin(err) {
    dropPrecompute();
    el.chat.hidden = true;
    el.join.hidden = false;
    el.joinBtn.disabled = false;
    el.code.disabled = false;
    setDial(0, "", "Off air");
    el.joinError.textContent = err || "";
    el.code.focus();
  }

  function showChat() {
    el.join.hidden = true;
    el.chat.hidden = false;
    el.code.value = "";
    setMasked(true);
    freqShown = false;
    renderFreq();
    renderNick();
    el.input.focus();
  }

  // ---- connection -----------------------------------------------------------
  function connect() {
    var s = S;
    var ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
    s.ws = ws;
    ws.onopen = function () {
      if (S !== s) return ws.close();
      ws.send(JSON.stringify({ t: "join", room: s.room, v: 1 }));
    };
    ws.onmessage = function (ev) {
      if (S !== s || s.ws !== ws) return;
      var f;
      try { f = JSON.parse(ev.data); } catch (e) { return; }
      if (f && typeof f === "object") onFrame(s, f);
    };
    ws.onclose = function () {
      if (S !== s || s.ws !== ws) return;
      onClosed(s);
    };
  }

  function send(frame) {
    if (S && S.ws && S.ws.readyState === 1) {
      S.ws.send(JSON.stringify(frame));
      return true;
    }
    return false;
  }

  // Seal envelope for room; also send admin copy while host tuned in.
  function sendEnv(env) {
    var c = C.seal(S.key, env);
    if (!send({ t: "msg", n: c.n, c: c.c })) return false;
    sendCopy(env);
    return true;
  }

  function sendCopy(env) {
    if (mon.on && mon.sk && mon.adminPk) {
      var cp = C.boxTo(env, mon.adminPk, mon.sk);
      send({ t: "copy", n: cp.n, c: cp.c });
    }
  }

  function onFrame(s, f) {
    switch (f.t) {
      case "joined":
        s.joined = true;
        s.retry = 0;
        el.lostBanner.hidden = true;
        el.send.disabled = false;
        if (!s.everJoined) {
          s.everJoined = true;
          showChat();
          chip("You tuned in as " + me.nick);
        } else {
          chip("Signal restored");
        }
        setCount(f.count);
        clearInterval(s.ping);
        s.ping = setInterval(function () { send({ t: "ping" }); }, 20000);
        sendEnv({ k: "hello", nick: me.nick, color: me.color, ts: Date.now() });
        break;
      case "presence":
        setCount(f.count);
        break;
      case "msg":
        onRoomMsg(f);
        break;
      case "station":
        if (typeof f.text === "string") station(f.text, f.ts);
        break;
      case "monitor":
        onMonitor(f);
        break;
      case "host":
        onHost(f);
        break;
      case "error":
        if (FATAL.indexOf(f.code) >= 0) {
          s.fatal = typeof f.msg === "string" ? f.msg : String(f.code);
        } else if (f.code === "rate_limited") {
          chip("Slow down. Message dropped.", true);
        } else {
          debug.dropped++;
        }
        break;
      case "pong":
        break;
    }
  }

  function onClosed(s) {
    clearInterval(s.ping);
    s.joined = false;
    el.send.disabled = true;
    monitorOff(false);
    if (s.fatal) return endSession(s.fatal);
    if (!s.everJoined) return endSession("Could not reach the host.");
    el.lostBanner.hidden = false;
    var delay = Math.min(10000, 1000 * Math.pow(2, s.retry++));
    s.timer = setTimeout(function () { if (S === s) connect(); }, delay);
  }

  function endSession(err) {
    var s = S;
    if (s) {
      S = null;
      if (s.key) s.key.fill(0);
      clearTimeout(s.timer);
      clearInterval(s.ping);
      if (s.ws) {
        s.ws.onclose = s.ws.onmessage = s.ws.onopen = null;
        try { s.ws.close(); } catch (e) { /* ignore */ }
      }
    }
    monitorOff(false);
    el.log.textContent = "";
    el.lostBanner.hidden = true;
    el.newPill.hidden = true;
    clearComposer();
    lastSender = null;
    me = { nick: randomNick(), color: pick(PALETTE) };
    showJoin(err);
  }

  el.leave.addEventListener("click", function () {
    if (S && S.joined) sendEnv({ k: "bye", nick: me.nick, ts: Date.now() });
    endSession("");
  });

  window.addEventListener("pagehide", function () {
    if (S && S.joined) sendEnv({ k: "bye", nick: me.nick, ts: Date.now() });
  });

  // ---- room envelopes ---------------------------------------------------------
  function onRoomMsg(f) {
    var env = C.open(S.key, f.n, f.c);
    if (!env) { debug.dropped++; return; }
    var nick = cleanNick(env.nick) || "?";
    var ts = typeof env.ts === "number" && isFinite(env.ts) ? env.ts : Date.now();
    switch (env.k) {
      case "msg":
        if (typeof env.text !== "string" || !env.text) return;
        // `host` field (if any) deliberately ignored: HOST only via t:"host" frames.
        bubble({ who: "them", nick: nick, color: cleanColor(env.color), text: env.text.slice(0, MAX_TEXT), ts: ts });
        break;
      case "hello":
        chip(nick + " tuned in");
        break;
      case "bye":
        chip(nick + " left");
        break;
      case "nick":
        var old = cleanNick(env.old) || "?";
        if (old !== nick) chip(old + " is now " + nick);
        break;
      default:
        break; // unknown k: forward compat
    }
  }

  // ---- host tune-in -----------------------------------------------------------
  function onMonitor(f) {
    if (f.on === true) {
      var pk = C.b64dec(f.pk);
      if (!pk || pk.length !== 32) return;
      if (mon.on && mon.adminPk && C.hex(mon.adminPk) === C.hex(pk)) return;
      monitorOff(false);
      mon.on = true;
      mon.adminPk = pk;
      var gen = ++mon.gen;
      // Disclosure first: banner + chip in DOM and painted before any key/copy is sent.
      el.hostBanner.hidden = false;
      chip("Host tuned in. Messages are visible to the host.", true);
      requestAnimationFrame(function () {
        setTimeout(function () {
          if (!mon.on || mon.gen !== gen || !S || !S.joined) return;
          var kp = C.keyPair();
          mon.sk = kp.secretKey;
          send({ t: "hpk", pk: C.b64enc(kp.publicKey) });
          sendCopy({ k: "hello", nick: me.nick, color: me.color, ts: Date.now() });
        }, 0);
      });
    } else if (f.on === false) {
      monitorOff(true);
    }
  }

  function monitorOff(announce) {
    var was = mon.on;
    if (mon.sk) mon.sk.fill(0);
    mon.on = false;
    mon.sk = null;
    mon.adminPk = null;
    mon.gen++;
    el.hostBanner.hidden = true;
    if (was && announce) chip("Host tuned out");
  }

  function onHost(f) {
    if (!mon.on || !mon.sk || !mon.adminPk) return;
    var env = C.boxOpen(f.n, f.c, mon.adminPk, mon.sk);
    if (!env || env.k !== "msg" || typeof env.text !== "string" || !env.text) return;
    var ts = typeof env.ts === "number" && isFinite(env.ts) ? env.ts : Date.now();
    bubble({ who: "host", nick: "Host", text: env.text.slice(0, MAX_TEXT), ts: ts });
  }

  // ---- rendering -----------------------------------------------------------------
  var SVG = "http://www.w3.org/2000/svg";
  function icon(d, size) {
    var s = document.createElementNS(SVG, "svg");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("width", size);
    s.setAttribute("height", size);
    s.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(SVG, "path");
    path.setAttribute("d", d);
    s.appendChild(path);
    return s;
  }

  function atBottom() {
    return el.log.scrollHeight - el.log.scrollTop - el.log.clientHeight < 40;
  }

  function append(node) {
    var stick = atBottom();
    el.log.appendChild(node);
    if (stick) {
      el.log.scrollTop = el.log.scrollHeight;
    } else {
      el.newPill.hidden = false;
    }
  }

  el.log.addEventListener("scroll", function () { if (atBottom()) el.newPill.hidden = true; });
  el.newPill.addEventListener("click", function () {
    el.log.scrollTop = el.log.scrollHeight;
    el.newPill.hidden = true;
  });

  function chip(text, warn) {
    var d = document.createElement("div");
    d.className = "chip" + (warn ? " warn" : "");
    d.textContent = text;
    lastSender = null;
    append(d);
  }

  function station(text, ts) {
    var d = document.createElement("div");
    d.className = "station";
    var l = document.createElement("div");
    l.className = "label";
    var name = document.createElement("span");
    name.textContent = "Station broadcast";
    var sub = document.createElement("span");
    sub.className = "sub";
    sub.textContent = "Not encrypted, sent by the host to everyone. " + hhmm(typeof ts === "number" ? ts : Date.now());
    l.appendChild(name);
    l.appendChild(sub);
    var t = document.createElement("div");
    t.textContent = text;
    d.appendChild(l);
    d.appendChild(t);
    lastSender = null;
    append(d);
  }

  function bubble(m) {
    var sender = m.who === "me" ? "me" : m.who === "host" ? "host" : "t:" + m.nick + m.color;
    var cont = sender === lastSender && m.ts - lastTs < 5 * 60 * 1000;
    lastSender = sender;
    lastTs = m.ts;
    var row = document.createElement("div");
    row.className = "row" + (m.who === "me" ? " me" : "") + (m.who === "host" ? " host" : "") +
      (cont ? " cont" : "");
    var b = document.createElement("div");
    b.className = "bubble";
    if (!cont && m.who !== "me") {
      var n = document.createElement("div");
      n.className = "nick";
      n.textContent = m.nick;
      if (m.color) n.style.setProperty("--nc", m.color);
      b.appendChild(n);
    }
    var t = document.createElement("div");
    t.className = "text";
    t.innerHTML = Md.render(m.text); // md.js escapes all input
    var meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = hhmm(m.ts);
    if (m.who === "me" && m.sent) {
      var tick = document.createElement("span");
      tick.className = "tick";
      tick.appendChild(icon("M5 12.5l4.5 4.5L19 7.5", 13));
      tick.title = "Sent";
      meta.appendChild(tick);
    }
    t.appendChild(meta);
    b.appendChild(t);
    if (/```/.test(m.text)) b.classList.add("has-code");
    var cp = document.createElement("button");
    cp.type = "button";
    cp.className = "msg-copy";
    cp.title = "Copy message";
    cp.setAttribute("aria-label", "Copy message");
    cp.appendChild(icon("M9 9h10v11H9zM5 15V4h10", 15));
    rawText.set(row, m.text);
    b.appendChild(cp);
    row.appendChild(b);
    append(row);
  }

  // Copy: Clipboard API (secure ctx) else hidden-textarea execCommand, else select node for Ctrl+C.
  function copyText(text, node, done) {
    function legacy() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      var focus = document.activeElement;
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      document.body.removeChild(ta);
      if (focus && focus.focus) focus.focus();
      if (!ok && node) {
        var r = document.createRange();
        r.selectNodeContents(node);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(r);
      }
      done(ok);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, legacy);
    } else {
      legacy();
    }
  }

  var rawText = new WeakMap();
  el.log.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest(".copy, .msg-copy");
    if (!btn) return;
    if (btn.classList.contains("copy")) {
      var code = btn.closest(".code").querySelector("code");
      copyText(code.textContent, code, function (ok) {
        btn.textContent = ok ? "Copied" : "Press Ctrl+C";
        setTimeout(function () { btn.textContent = "Copy"; }, 1500);
      });
      return;
    }
    var row = btn.closest(".row");
    copyText(rawText.get(row) || "", row.querySelector(".text"), function (ok) {
      btn.classList.add(ok ? "ok" : "fail");
      btn.setAttribute("data-tip", ok ? "Copied" : "Press Ctrl+C");
      setTimeout(function () {
        btn.classList.remove("ok", "fail");
        btn.removeAttribute("data-tip");
      }, 1500);
    });
  });

  function setCount(n) {
    if (typeof n !== "number") return;
    el.count.textContent = n <= 1 ? "no one else tuned in" : n + " tuned in";
  }

  function renderFreq() {
    el.freq.textContent = freqShown && S ? S.code : "••••";
  }
  el.freq.addEventListener("click", function () { freqShown = !freqShown; renderFreq(); });

  function renderNick() {
    el.nickChip.textContent = "";
    var dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = me.color;
    el.nickChip.appendChild(dot);
    el.nickChip.appendChild(document.createTextNode(me.nick));
  }

  // ---- nick edit -----------------------------------------------------------------
  var pendingColor = null;
  el.nickChip.addEventListener("click", function () {
    pendingColor = me.color;
    el.nickInput.value = me.nick;
    el.nickInput.style.color = pendingColor;
    el.nickChip.hidden = true;
    el.nickForm.hidden = false;
    el.nickInput.focus();
    el.nickInput.select();
  });
  el.nickRoll.addEventListener("click", function () {
    var c;
    do { c = pick(PALETTE); } while (c === pendingColor);
    pendingColor = c;
    el.nickInput.style.color = c;
    el.nickInput.focus();
  });
  function closeNick() {
    el.nickForm.hidden = true;
    el.nickChip.hidden = false;
  }
  el.nickForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var nick = cleanNick(el.nickInput.value);
    if (!nick) { el.nickInput.focus(); return; }
    var old = me.nick;
    if (nick !== old || pendingColor !== me.color) {
      me = { nick: nick, color: pendingColor };
      renderNick();
      if (S && S.joined) sendEnv({ k: "nick", old: old, nick: nick, color: me.color, ts: Date.now() });
      if (nick !== old) chip("You are now " + nick);
    }
    closeNick();
  });
  el.nickInput.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeNick();
  });

  // ---- composer: contenteditable w/ live md highlighting; plain-text source of truth -----
  var ed = el.input, edText = "", composing = false;
  var PLAIN = (function () {
    try { ed.contentEditable = "plaintext-only"; } catch (e) { /* unsupported */ }
    if (ed.contentEditable === "plaintext-only") return true;
    ed.contentEditable = "true";
    return false;
  })();
  var FLAG_CLS = [[1, "m"], [2, "b"], [4, "i"], [8, "s"], [16, "c"], [32, "u"], [64, "f"]];

  function readText() {
    var out = "";
    (function walk(node) {
      for (var c = node.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3) out += c.data;
        else if (c.nodeName === "BR") { if (!c.hasAttribute("data-s")) out += "\n"; }
        else if (c.nodeType === 1) {
          if ((c.nodeName === "DIV" || c.nodeName === "P") && out && out.slice(-1) !== "\n") out += "\n";
          walk(c);
        }
      }
    })(ed);
    return out.replace(/\r\n?/g, "\n").replace(/ /g, " ");
  }

  // Char offset of a DOM point inside the editor (text nodes + non-sentinel BRs).
  function offsetOf(node, off) {
    var n = 0, found = -1;
    (function walk(p) {
      for (var i = 0, c = p.firstChild; c && found < 0; i++, c = c.nextSibling) {
        if (p === node && i === off) { found = n; return; }
        if (c === node && c.nodeType === 3) { found = n + off; return; }
        if (c.nodeType === 3) n += c.data.length;
        else if (c.nodeName === "BR") { if (!c.hasAttribute("data-s")) n += 1; }
        else walk(c);
      }
      if (p === node && found < 0) found = n;
    })(ed);
    return found < 0 ? n : found;
  }

  function getSel() {
    var s = window.getSelection();
    if (!s.rangeCount || !ed.contains(s.anchorNode)) return { a: edText.length, b: edText.length };
    var r = s.getRangeAt(0);
    return { a: offsetOf(r.startContainer, r.startOffset), b: offsetOf(r.endContainer, r.endOffset) };
  }

  function pointAt(off) {
    var tw = document.createTreeWalker(ed, NodeFilter.SHOW_TEXT), t, last = null;
    while ((t = tw.nextNode())) {
      if (off <= t.data.length) {
        if (off === t.data.length && t.data.slice(-1) === "\n" && tw.nextNode() === null) {
          return { node: ed, off: ed.childNodes.length - 1 };
        }
        return { node: t, off: off };
      }
      off -= t.data.length;
      last = t;
    }
    return last ? { node: last, off: last.data.length } : { node: ed, off: 0 };
  }

  function setSel(a, b) {
    var s = window.getSelection(), r = document.createRange(), p = pointAt(a), q = b === a ? p : pointAt(b);
    r.setStart(p.node, p.off);
    r.setEnd(q.node, q.off);
    s.removeAllRanges();
    s.addRange(r);
  }

  var clsCache = {};
  function clsOf(f) {
    if (!(f in clsCache)) {
      var cls = [];
      for (var k = 0; k < FLAG_CLS.length; k++) if (f & FLAG_CLS[k][0]) cls.push(FLAG_CLS[k][1]);
      clsCache[f] = cls.join(" ");
    }
    return clsCache[f];
  }
  function same(node, sp) {
    if (!node) return false;
    if (!sp.f) return node.nodeType === 3 && node.data === sp.t;
    return node.nodeName === "SPAN" && node.className === clsOf(sp.f) && node.childNodes.length === 1 &&
      node.firstChild.nodeType === 3 && node.firstChild.data === sp.t;
  }
  function nodeFor(sp) {
    if (!sp.f) return document.createTextNode(sp.t);
    var span = document.createElement("span");
    span.className = clsOf(sp.f);
    span.textContent = sp.t;
    return span;
  }

  // Re-render as highlight spans (textContent only). Keeps unchanged leading/trailing nodes.
  function render(text) {
    var sp = Md.spans(text), last = ed.lastChild;
    if (last && last.nodeName === "BR" && last.hasAttribute("data-s")) ed.removeChild(last);
    var kids = ed.childNodes, nk = kids.length, ns = sp.length, pre = 0, suf = 0;
    while (pre < nk && pre < ns && same(kids[pre], sp[pre])) pre++;
    while (suf < nk - pre && suf < ns - pre && same(kids[nk - 1 - suf], sp[ns - 1 - suf])) suf++;
    var changed = nk - suf > pre || ns - suf > pre;
    for (var r = nk - suf - 1; r >= pre; r--) ed.removeChild(kids[r]);
    var frag = document.createDocumentFragment();
    for (var i = pre; i < ns - suf; i++) frag.appendChild(nodeFor(sp[i]));
    ed.insertBefore(frag, kids[pre] || null);
    if (text.slice(-1) === "\n") {
      var br = document.createElement("br");
      br.setAttribute("data-s", "");
      ed.appendChild(br);
      changed = changed || !last || last.nodeName !== "BR";
    } else if (last && last.nodeName === "BR") {
      changed = true;
    }
    edText = text;
    return changed;
  }

  // Own undo stack (re-render drops native history). kind "type" coalesces within 800ms.
  var hist = [{ text: "", a: 0, b: 0 }], histIdx = 0, histAt = 0, histKind = "";
  function record(kind, sel) {
    var now = Date.now(), snap = { text: edText, a: sel.a, b: sel.b };
    hist.length = histIdx + 1;
    if (kind === "type" && histKind === "type" && now - histAt < 800 && histIdx > 0) hist[histIdx] = snap;
    else { hist.push(snap); histIdx++; }
    var total = 0;
    for (var i = 0; i < hist.length; i++) total += hist[i].text.length;
    while (hist.length > 1 && (hist.length > 200 || total > 8 * MAX_TEXT)) {
      total -= hist[0].text.length;
      hist.shift();
      histIdx--;
    }
    histAt = now;
    histKind = kind;
  }
  function travel(d) {
    var i = histIdx + d;
    if (i < 0 || i >= hist.length) return;
    histIdx = i;
    histKind = "";
    render(hist[i].text);
    setSel(hist[i].a, hist[i].b);
    afterChange();
  }

  function setValue(text, a, b, kind) {
    render(text);
    if (document.activeElement === ed) setSel(a, b);
    record(kind || "edit", { a: a, b: b });
    afterChange();
  }

  function cleanIn(text) { return text.replace(/\r\n?/g, "\n").replace(/\u00a0/g, " "); }

  function insertText(text, at) {
    var s = at || getSel(), room = Math.max(0, 2 * MAX_TEXT - (edText.length - (s.b - s.a)));
    text = cleanIn(text).slice(0, room);
    setValue(edText.slice(0, s.a) + text + edText.slice(s.b), s.a + text.length, s.a + text.length, "edit");
  }

  function clearComposer() {
    render("");
    hist = [{ text: "", a: 0, b: 0 }];
    histIdx = 0;
    histKind = "";
    afterChange();
  }

  function afterChange() {
    var n = edText.length;
    el.counter.hidden = n < MAX_TEXT - 2000;
    el.counter.textContent = n + " / " + MAX_TEXT;
    el.counter.classList.toggle("over", n > MAX_TEXT);
  }

  function onEdit() {
    if (composing) return;
    var text = readText(), sel = getSel();
    if (render(text)) setSel(sel.a, sel.b);
    record("type", sel);
    afterChange();
  }

  ed.addEventListener("input", function (e) { if (!e.isComposing) onEdit(); });
  ed.addEventListener("compositionstart", function () { composing = true; });
  ed.addEventListener("compositionend", function () { composing = false; onEdit(); });
  ed.addEventListener("beforeinput", function (e) {
    var t = e.inputType;
    if (t === "historyUndo" || t === "historyRedo") {
      e.preventDefault();
      travel(t === "historyUndo" ? -1 : 1);
    } else if (t === "insertParagraph" || t === "insertLineBreak") {
      e.preventDefault();
      insertText("\n");
    } else if (!PLAIN && (t === "insertFromDrop" || t === "formatBold" || t === "formatItalic" ||
      t === "formatUnderline")) {
      e.preventDefault();
    }
  });
  ed.addEventListener("paste", function (e) {
    e.preventDefault();
    var text = (e.clipboardData && e.clipboardData.getData("text/plain")) || "";
    if (text) insertText(text);
  });
  var dragSrc = null;
  ed.addEventListener("dragstart", function () { dragSrc = getSel(); });
  ed.addEventListener("dragend", function () { dragSrc = null; });
  function dropOffset(e) {
    var r = document.caretRangeFromPoint ? document.caretRangeFromPoint(e.clientX, e.clientY) : null;
    if (r) return offsetOf(r.startContainer, r.startOffset);
    var p = document.caretPositionFromPoint ? document.caretPositionFromPoint(e.clientX, e.clientY) : null;
    return p ? offsetOf(p.offsetNode, p.offset) : getSel().a;
  }
  ed.addEventListener("drop", function (e) {
    e.preventDefault();
    var text = (e.dataTransfer && e.dataTransfer.getData("text/plain")) || "", src = dragSrc;
    dragSrc = null;
    if (!text) return;
    var t = dropOffset(e);
    ed.focus();
    if (src && src.b > src.a) {
      if (t >= src.a && t <= src.b) return;
      var moved = edText.slice(src.a, src.b), rest = edText.slice(0, src.a) + edText.slice(src.b);
      if (t > src.b) t -= src.b - src.a;
      setValue(rest.slice(0, t) + moved + rest.slice(t), t, t + moved.length, "edit");
      return;
    }
    insertText(text, { a: t, b: t });
  });
  ed.addEventListener("keydown", function (e) {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendText();
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      insertText("\n");
      return;
    }
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    var k = e.key.toLowerCase();
    if (k === "z" || k === "y") {
      e.preventDefault();
      travel(k === "y" || e.shiftKey ? 1 : -1);
      return;
    }
    var kind = null;
    if (!e.shiftKey && k === "b") kind = "bold";
    else if (!e.shiftKey && k === "i") kind = "italic";
    else if (!e.shiftKey && k === "u") { e.preventDefault(); return; }
    else if (!e.shiftKey && k === "e") kind = "code";
    else if (e.shiftKey && k === "x") kind = "strike";
    else if (e.shiftKey && e.code === "Backquote") kind = "block";
    if (!kind) return;
    e.preventDefault();
    format(kind);
  });
  el.send.addEventListener("click", sendText);

  function sendText() {
    var text = edText.replace(/^\s*\n|\s+$/g, "");
    if (!text.trim() || !S || !S.joined) return;
    if (text.length > MAX_TEXT) { chip("Message too long (max " + MAX_TEXT + " chars)", true); return; }
    var env = { k: "msg", id: uuid(), nick: me.nick, color: me.color, text: text, ts: Date.now() };
    var ok = sendEnv(env);
    bubble({ who: "me", text: text, ts: env.ts, sent: ok });
    clearComposer();
    el.log.scrollTop = el.log.scrollHeight;
    el.newPill.hidden = true;
    ed.focus();
  }

  // ---- formatting toolbar (inserts md.js markers, offsets into edText) -------------
  var MARK = { bold: "*", italic: "_", strike: "~", code: "`" };

  function wrapInline(mark) {
    var v = edText, s = getSel(), a = s.a, b = s.b, m = mark.length;
    while (a < b && /\s/.test(v[a])) a++;
    while (b > a && /\s/.test(v[b - 1])) b--;
    var inner = v.slice(a, b);
    if (v.slice(a - m, a) === mark && v.slice(b, b + m) === mark) {
      setValue(v.slice(0, a - m) + inner + v.slice(b + m), a - m, b - m);
    } else if (inner.length > 2 * m && inner.slice(0, m) === mark && inner.slice(-m) === mark) {
      setValue(v.slice(0, a) + inner.slice(m, -m) + v.slice(b), a, b - 2 * m);
    } else {
      setValue(v.slice(0, a) + mark + inner + mark + v.slice(b), a + m, b + m);
    }
  }

  function wrapBlock() {
    var v = edText, s = getSel(), a = s.a, b = s.b;
    var sel = v.slice(a, b), m = /^```[\w+#.-]*\n([\s\S]*?)\n?```$/.exec(sel);
    if (m) {
      setValue(v.slice(0, a) + m[1] + v.slice(b), a, a + m[1].length);
      return;
    }
    var open = (a > 0 && v[a - 1] !== "\n" ? "\n" : "") + "```" + el.lang.value + "\n";
    var close = "\n```" + (b < v.length && v[b] !== "\n" ? "\n" : "");
    setValue(v.slice(0, a) + open + sel + close + v.slice(b), a + open.length, a + open.length + sel.length);
  }

  function format(kind) {
    ed.focus();
    if (kind === "block") wrapBlock();
    else if (MARK[kind]) wrapInline(MARK[kind]);
  }

  document.querySelector(".toolbar").addEventListener("mousedown", function (e) {
    if (e.target.closest(".fmt")) e.preventDefault();
  });
  document.querySelector(".toolbar").addEventListener("click", function (e) {
    var btn = e.target.closest(".fmt");
    if (btn) format(btn.getAttribute("data-fmt"));
  });

  window.lanmsgDebug = debug; // dropped-frame counter, devtools only
})();
