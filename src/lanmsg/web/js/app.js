/* lanmsg web client UI (see docs/specs/web-ui.md, protocol.md, crypto.md). Memory only. */
(function () {
  "use strict";
  var C = window.LanCrypto, Md = window.LanMd, nacl = window.nacl;

  var MAX_TEXT = 16000;
  var FATAL = ["banned", "room_banned", "kicked", "bad_join", "version", "bad_frame", "too_big",
    "locked", "room_full", "server_full", "slow"];
  var PALETTE = ["#e53935", "#d81b60", "#8e24aa", "#5e35b1", "#3949ab", "#1e88e5", "#039be5",
    "#00897b", "#43a047", "#7cb342", "#f4511e", "#6d4c41"];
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
    joinBtn: $("join-btn"), tuning: $("tuning"), tuningPct: $("tuning-pct"), joinError: $("join-error"),
    freq: $("freq"), count: $("count"), nickChip: $("nick-chip"), nickForm: $("nick-form"),
    nickInput: $("nick-input"), nickRoll: $("nick-roll"), leave: $("leave"),
    hostBanner: $("host-banner"), lostBanner: $("lost-banner"), log: $("log"), newPill: $("new-pill"),
    emojiBtn: $("emoji-btn"), emojiPop: $("emoji-pop"), input: $("input"), counter: $("counter"),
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
  el.codeShow.addEventListener("click", function () {
    el.code.type = el.code.type === "password" ? "text" : "password";
    el.code.focus();
  });

  el.form.addEventListener("submit", function (e) {
    e.preventDefault();
    var code = C.normalizeCode(el.code.value);
    if (!code) { el.joinError.textContent = "Enter a frequency (any secret phrase)."; return; }
    el.joinError.textContent = "";
    el.joinBtn.disabled = true;
    el.code.disabled = true;
    el.tuning.hidden = false;
    el.tuningPct.textContent = "0%";
    C.deriveKey(code, function (f) { el.tuningPct.textContent = Math.floor(f * 100) + "%"; })
      .then(function (key) {
        S = { code: code, key: key, room: C.roomId(key), ws: null, joined: false,
          everJoined: false, retry: 0, timer: null, ping: null, fatal: null };
        connect();
      });
  });

  function showJoin(err) {
    el.chat.hidden = true;
    el.join.hidden = false;
    el.joinBtn.disabled = false;
    el.code.disabled = false;
    el.tuning.hidden = true;
    el.joinError.textContent = err || "";
    el.code.focus();
  }

  function showChat() {
    el.join.hidden = true;
    el.chat.hidden = false;
    el.code.value = "";
    el.code.type = "password";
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
          chip("Slow down — message dropped", true);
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
    el.input.value = "";
    autoGrow();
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
      chip("👁 Host tuned in — messages are visible to the host", true);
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
    bubble({ who: "host", nick: "👁 HOST", text: env.text.slice(0, MAX_TEXT), ts: ts });
  }

  // ---- rendering -----------------------------------------------------------------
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
    l.textContent = "📡 STATION · unencrypted · " + hhmm(typeof ts === "number" ? ts : Date.now());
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
      if (m.color) n.style.color = m.color;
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
      tick.textContent = "✓";
      meta.appendChild(tick);
    }
    t.appendChild(meta);
    b.appendChild(t);
    row.appendChild(b);
    append(row);
  }

  // code block copy buttons
  el.log.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest(".copy");
    if (!btn) return;
    var code = btn.closest(".code").querySelector("code");
    var text = code.textContent;
    function done(ok) {
      btn.textContent = ok ? "copied" : "select + Ctrl+C";
      setTimeout(function () { btn.textContent = "copy"; }, 1500);
    }
    function selectFallback() {
      var r = document.createRange();
      r.selectNodeContents(code);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      done(ok);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, selectFallback);
    } else {
      selectFallback();
    }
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

  // ---- composer ------------------------------------------------------------------
  function autoGrow() {
    el.input.style.height = "auto";
    el.input.style.height = Math.min(el.input.scrollHeight, 160) + "px";
    var n = el.input.value.length;
    el.counter.hidden = n < MAX_TEXT - 2000;
    el.counter.textContent = n + " / " + MAX_TEXT;
    el.counter.classList.toggle("over", n > MAX_TEXT);
  }
  el.input.addEventListener("input", autoGrow);
  el.input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendText();
    }
  });
  el.send.addEventListener("click", sendText);

  function sendText() {
    var text = el.input.value.replace(/^\s*\n|\s+$/g, "");
    if (!text.trim() || !S || !S.joined) return;
    if (text.length > MAX_TEXT) { chip("Message too long (max " + MAX_TEXT + " chars)", true); return; }
    var env = { k: "msg", id: uuid(), nick: me.nick, color: me.color, text: text, ts: Date.now() };
    var ok = sendEnv(env);
    bubble({ who: "me", text: text, ts: env.ts, sent: ok });
    el.input.value = "";
    autoGrow();
    el.log.scrollTop = el.log.scrollHeight;
    el.newPill.hidden = true;
    el.input.focus();
  }

  // emoji picker
  window.LanEmoji.forEach(function (em) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = em;
    el.emojiPop.appendChild(b);
  });
  el.emojiBtn.addEventListener("click", function (e) {
    e.stopPropagation();
    el.emojiPop.hidden = !el.emojiPop.hidden;
  });
  el.emojiPop.addEventListener("click", function (e) {
    e.stopPropagation();
    if (e.target.tagName !== "BUTTON") return;
    var em = e.target.textContent, i = el.input.selectionStart, j = el.input.selectionEnd;
    el.input.value = el.input.value.slice(0, i) + em + el.input.value.slice(j);
    el.input.selectionStart = el.input.selectionEnd = i + em.length;
    el.input.focus();
    autoGrow();
  });
  document.addEventListener("click", function () { el.emojiPop.hidden = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") el.emojiPop.hidden = true;
  });

  window.lanmsgDebug = debug; // dropped-frame counter, devtools only
})();
