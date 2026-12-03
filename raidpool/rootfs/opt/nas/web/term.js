"use strict";
// RAIDPool – Terminal im Dateimanager (ersetzt die Terminal-&-SSH-App): mehrere Sitzungen als Tabs,
// laufen im Hintergrund weiter, Zusatztasten auf dem Handy. Nur für Administratoren.

(() => {
  const K = () => window.fmKit;
  const T = { list: [], cur: null, x: {}, el: null, ctrl: false, last: { root: null, path: "" }, lib: null };
  const LS = { get(k, d) { try { const v = localStorage.getItem("rp-term-" + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("rp-term-" + k, JSON.stringify(v)); } catch (e) { /* egal */ } } };
  let fontSize = LS.get("fs", window.innerWidth < 760 ? 12 : 13);

  // ------------------------------------------------------------ xterm.js nachladen (liegt in web/vendor/xterm)
  function loadLib() {
    if (T.lib) return T.lib;
    const add = (tag, attrs) => new Promise((res, rej) => {
      const e = document.createElement(tag); Object.assign(e, attrs); e.onload = res; e.onerror = () => rej(new Error("fehlt"));
      document.head.appendChild(e);
    });
    T.lib = Promise.all([add("link", { rel: "stylesheet", href: "vendor/xterm/xterm.css" }), add("script", { src: "vendor/xterm/xterm.js" })])
      .then(() => add("script", { src: "vendor/xterm/addon-fit.js" }))
      .then(() => { if (!window.Terminal) throw new Error("fehlt"); })
      .catch((e) => { T.lib = null; throw e; });
    return T.lib;
  }

  // ------------------------------------------------------------ Grundgerüst
  function ensure() {
    const r = K().root();
    let el = r.querySelector(".fm-term");
    if (!el) {
      el = document.createElement("div"); el.className = "fm-term"; el.hidden = true;
      el.innerHTML = `<div class="tm-top"></div><div class="tm-body"></div><div class="tm-keys"></div>`;
      r.appendChild(el); bind(el);
    }
    return (T.el = el);
  }
  const prevBusy = window.fmEditorBusy;
  window.fmEditorBusy = () => (prevBusy ? prevBusy() : false) || !!(T.el && !T.el.hidden);

  function theme() {
    const dark = K().root().dataset.theme === "dark";
    const cs = getComputedStyle(document.documentElement), v = (n) => cs.getPropertyValue(n).trim();
    const lb = v("--L-bg"), la = v("--L-acc"), lf = v("--L-fg");
    const t = dark ? { background: "#16181d", foreground: "#e6e6e6", cursor: "#3d9df3", selectionBackground: "#3d9df355",
      black: "#1c1e23", brightBlack: "#6b7280", blue: "#3d9df3", brightBlue: "#6cb6ff", cyan: "#2fb3a1", brightCyan: "#56d4c3",
      green: "#2fb380", brightGreen: "#5fd39b", yellow: "#e3a008", brightYellow: "#f5c451", red: "#e5484d", brightRed: "#ff6b6f",
      magenta: "#a875e8", brightMagenta: "#c39bf5", white: "#d0d3da", brightWhite: "#ffffff" }
      : { background: "#ffffff", foreground: "#1c1f24", cursor: "#1f7fd6", selectionBackground: "#3d9df344",
        black: "#1c1f24", brightBlack: "#6b7280", blue: "#1f6fc4", brightBlue: "#2f86e0", cyan: "#11877a", brightCyan: "#169c8d",
        green: "#1d8a5a", brightGreen: "#22a36a", yellow: "#a86f00", brightYellow: "#c48400", red: "#c9302c", brightRed: "#e04440",
        magenta: "#8146c4", brightMagenta: "#9a5ee0", white: "#d0d3da", brightWhite: "#f6f7f9" };
    if (lb && /^#|^rgb/.test(lb)) t.background = lb;
    if (lf) t.foreground = lf;
    if (la) { t.cursor = la; }
    return t;
  }

  window.fmTermOpen = async (rootId, path, reuse) => {
    const { toast } = window;
    try { await loadLib(); } catch (e) {
      (toast || alert)("Terminal nicht verfügbar – xterm.js fehlt. Die App einmal neu bauen bzw. aktualisieren."); return;
    }
    ensure();
    T.last = { root: rootId, path: path || "" };
    try { T.list = (await api("term/list")).sessions; } catch (e) { (toast || alert)("Fehler: " + e.message); return; }
    T.el.hidden = false;
    if (reuse && T.list.some((s) => s.alive)) {
      if (!T.list.some((s) => s.id === T.cur && s.alive)) T.cur = T.list.find((s) => s.alive).id;
    } else {
      try { const s = await api("term/new", { root: rootId, path: path || "" }); T.list.push(s); T.cur = s.id; } catch (e) { (toast || alert)("Fehler: " + e.message); if (!T.list.length) T.el.hidden = true; return; }
    }
    render();
  };

  function render() {
    const { svg } = K();
    T.list = T.list.filter((s) => s.alive || T.x[s.id]);
    T.el.querySelector(".tm-top").innerHTML = `
      <div class="ed-tabs">${T.list.map((s) => `<div class="ed-tab ${s.id === T.cur ? "on" : ""} ${s.alive ? "" : "dead"}" data-t="tab" data-id="${s.id}" title="${esc(s.cwd)}">
        ${svg("term", 13)}<span class="notr">${esc(s.title)}</span><button data-t="kill" data-id="${s.id}" title="Terminal beenden" aria-label="Terminal beenden">✕</button></div>`).join("")}
        <button class="fm-btn round sm" data-t="new" title="Neues Terminal" aria-label="Neues Terminal">${svg("plus", 14)}</button></div>
      <div class="ed-tools">
        <div class="fm-seg"><button data-t="fs" data-v="-1" aria-label="Kleiner">A−</button><button data-t="fs" data-v="1" aria-label="Größer">A+</button></div>
        <button class="fm-btn" data-t="paste" title="Einfügen (Strg+V)">${svg("copy", 14)}<span class="ed-l">Einfügen</span></button>
        <button class="fm-btn round" data-t="hide" title="Zurück zu den Dateien – Terminals laufen weiter" aria-label="Schließen">${svg("x", 15)}</button></div>`;
    T.el.querySelector(".tm-keys").innerHTML = [["esc", "Esc"], ["tab", "Tab"], ["ctrl", "Strg"], ["up", "↑"], ["down", "↓"], ["left", "←"], ["right", "→"],
      ["|", "|"], ["/", "/"], ["~", "~"], ["-", "-"]].map(([k, l]) => `<button data-k="${esc(k)}" class="${k === "ctrl" && T.ctrl ? "on" : ""}">${l}</button>`).join("");
    const body = T.el.querySelector(".tm-body");
    for (const id of Object.keys(T.x)) if (!T.list.some((s) => s.id === id)) { dispose(id); }
    for (const s of T.list) {
      let x = T.x[s.id];
      if (!x) x = T.x[s.id] = create(s, body);
      x.box.hidden = s.id !== T.cur;
    }
    const x = T.x[T.cur];
    if (x) { const th = theme(); if (x.term.options.theme.background !== th.background) for (const y of Object.values(T.x)) y.term.options.theme = th; }
    if (x) { requestAnimationFrame(() => { fit(x); x.term.focus(); }); if (!x.ws && x.alive) connect(T.cur); }
  }

  function create(s, body) {
    const box = document.createElement("div"); box.className = "tm-box"; body.appendChild(box);
    const term = new window.Terminal({ fontSize, fontFamily: 'ui-monospace, "Cascadia Mono", "SF Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace',
      theme: theme(), cursorBlink: true, scrollback: 5000, allowProposedApi: false, macOptionIsMeta: true });
    const fitA = new window.FitAddon.FitAddon(); term.loadAddon(fitA);
    term.open(box);
    const x = { id: s.id, box, term, fitA, ws: null, alive: s.alive, retry: 0 };
    term.onData((d) => {
      if (T.ctrl && d.length === 1) { const c = d.toUpperCase().charCodeAt(0); if (c >= 64 && c <= 95) d = String.fromCharCode(c - 64); T.ctrl = false; renderKeys(); }
      if (!x.alive) { if (d === "\r") restart(x); return; }
      send(x, { t: "i", d });
    });
    // Strg+C mit Markierung = kopieren (wie im Windows-Terminal), Strg+Umschalt+C/V
    term.attachCustomKeyEventHandler((e) => {
      if (e.type !== "keydown") return true;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "c" && (e.shiftKey || term.hasSelection())) { copy(term.getSelection()); term.clearSelection(); return false; }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && k === "v") { paste(x); return false; }
      return true;
    });
    new ResizeObserver(() => { if (!box.hidden) fit(x); }).observe(box);
    return x;
  }
  function dispose(id) { const x = T.x[id]; if (!x) return; x.closing = true; try { x.ws && x.ws.close(); } catch (e) { /* egal */ } x.term.dispose(); x.box.remove(); delete T.x[id]; }
  function fit(x) {
    try { x.fitA.fit(); } catch (e) { return; }
    if (x.cols !== x.term.cols || x.rows !== x.term.rows) { x.cols = x.term.cols; x.rows = x.term.rows; send(x, { t: "r", c: x.cols, r: x.rows }); }
  }
  function send(x, msg) { if (x.ws && x.ws.readyState === 1) x.ws.send(JSON.stringify(msg)); }

  function connect(id) {
    const x = T.x[id]; if (!x || x.ws) return;
    if (location.host === "raidpool.offline") {   // Oberfläche aus der Windows-App: Terminal gibt es in der RAIDPool-Verwaltung
      x.term.write("\r\n  Das Terminal ist in der RAIDPool-Verwaltung verfügbar (Tray-Symbol → RAIDPool öffnen).\r\n"); return;
    }
    const u = new URL("api/term/ws?id=" + encodeURIComponent(id), location.href);
    u.protocol = u.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(u.href); ws.binaryType = "arraybuffer"; x.ws = ws;
    ws.onopen = () => { x.retry = 0; x.cols = x.rows = null; fit(x); };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") { x.term.write(new Uint8Array(ev.data)); return; }
      let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
      if (m.t === "hello") { x.term.reset(); }           // gleich kommt der letzte Bildschirminhalt noch einmal
      else if (m.t === "exit") ended(x);
    };
    ws.onclose = () => {
      x.ws = null;
      if (x.closing || !x.alive) return;
      // Verbindung weg (z. B. Handy im Standby): neu verbinden, solange das Terminal offen ist
      x.retry++;
      setTimeout(async () => {
        if (!T.x[id] || x.closing) return;
        try { const l = (await api("term/list")).sessions; const s = l.find((y) => y.id === id); if (!s || !s.alive) return ended(x); } catch (e) { /* später nochmal */ }
        if (T.el && !T.el.hidden) connect(id); else x.retry = 0;
      }, Math.min(10000, 800 * x.retry));
    };
  }
  function ended(x) {
    if (!x.alive) return;
    x.alive = false;
    const msg = "Sitzung beendet – Enter öffnet eine neue";
    x.term.write("\r\n\x1b[2m[" + (window.t ? window.t(msg) : msg) + "]\x1b[0m\r\n");
    const s = T.list.find((y) => y.id === x.id); if (s) s.alive = false;
    render();
  }
  async function restart(x) {
    const s = T.list.find((y) => y.id === x.id);
    try { await api("term/kill", { id: x.id }); } catch (e) { /* egal */ }
    T.list = T.list.filter((y) => y.id !== x.id); dispose(x.id);
    try { const n = await api("term/new", { root: T.last.root, path: T.last.path }); n.title = s ? s.title : n.title; T.list.push(n); T.cur = n.id; } catch (e) { window.toast("Fehler: " + e.message); }
    render();
  }

  async function copy(text) {
    if (!text) return;
    try { await navigator.clipboard.writeText(text); window.toast && window.toast("Kopiert"); }
    catch (e) { const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
  }
  async function paste(x) {
    try { const t = await navigator.clipboard.readText(); if (t) x.term.paste(t); }
    catch (e) { window.toast && window.toast("Einfügen hier mit Strg+V (der Browser erlaubt keinen Zugriff auf die Zwischenablage)"); }
    x.term.focus();
  }
  function renderKeys() { const b = T.el && T.el.querySelector('.tm-keys [data-k="ctrl"]'); if (b) b.classList.toggle("on", T.ctrl); }

  function bind(el) {
    el.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-t],[data-k]"); if (!b) return;
      const x = T.x[T.cur];
      if (b.dataset.k) {
        const k = b.dataset.k;
        if (k === "ctrl") { T.ctrl = !T.ctrl; renderKeys(); }
        else if (x) {
          const map = { esc: "\x1b", tab: "\t", up: "\x1b[A", down: "\x1b[B", right: "\x1b[C", left: "\x1b[D" };
          send(x, { t: "i", d: map[k] || k });
        }
        if (x) x.term.focus();
        return;
      }
      const a = b.dataset.t;
      if (a === "tab") { if (e.target.closest('[data-t="kill"]')) return; T.cur = b.dataset.id; render(); }
      else if (a === "kill") {
        e.stopPropagation();
        const id = b.dataset.id;
        try { await api("term/kill", { id }); } catch (err) { /* egal */ }
        T.list = T.list.filter((s) => s.id !== id); dispose(id);
        if (T.cur === id) T.cur = T.list.length ? T.list[T.list.length - 1].id : null;
        if (!T.list.length) { T.el.hidden = true; return; }
        render();
      } else if (a === "new") {
        try { const s = await api("term/new", { root: T.last.root, path: T.last.path }); T.list.push(s); T.cur = s.id; render(); } catch (err) { window.toast("Fehler: " + err.message); }
      } else if (a === "fs") {
        fontSize = Math.max(9, Math.min(24, fontSize + +b.dataset.v)); LS.set("fs", fontSize);
        for (const y of Object.values(T.x)) { y.term.options.fontSize = fontSize; }
        if (x) fit(x);
      } else if (a === "paste") { if (x) paste(x); }
      else if (a === "hide") { T.el.hidden = true; }
    });
  }
  // Hell/Dunkel des Dateimanagers übernehmen
  const prevLook = window.fmApplyLook;
  window.fmApplyLook = () => { if (prevLook) prevLook(); for (const x of Object.values(T.x)) x.term.options.theme = theme(); };
})();
