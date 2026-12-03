"use strict";
// RAIDPool – öffentliche Seite für Freigabe-Links (Portal, Datei-Browser, Zugriffsanfragen)

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const BASE = new URL(document.baseURI).pathname;          // z. B. /raidpool-share/ oder /
const CHUNK = 32 * 1024 * 1024;
const PERM_TXT = { r: "Nur lesen", rw: "Lesen und hochladen", rwd: "Lesen, hochladen und löschen" };
const st = { token: null, info: null, path: "", list: null, queue: [], uploading: false, tx: { mode: "cf" } };

function fmtBytes(b) {
  if (b == null) return "";
  const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; let v = Number(b);
  while (v >= 1000 && i < u.length - 1) { v /= 1000; i++; }
  return (i ? v.toFixed(v >= 100 ? 0 : 1) : v) + " " + u[i];
}
const fmtDate = (t) => (t ? new Date(t * 1000).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" }) : "");
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 4000); }

async function api(path, body, method) {
  const opt = { method: method || (body === undefined ? "GET" : "POST"), headers: { "X-RP": "1" }, credentials: "same-origin" };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(data.error || r.statusText); e.status = r.status; throw e; }
  return data;
}
if (window.langSwitch) document.querySelector("header").appendChild(window.langSwitch());
const L = (p) => `api/s/${encodeURIComponent(st.token)}/${p}`;

function route() {
  // Link-Adresse am Ende des Pfads erkennen – auch wenn eine Weiterleitung den Basis-Pfad verändert hat
  const p = location.pathname;
  let m = p.match(/(?:^|\/)s\/([A-Za-z0-9_-]{16,64})\/?$/);
  if (m) return linkPage(m[1]);
  m = p.match(/(?:^|\/)r\/([A-Za-z0-9_-]{16,64})\/?$/);
  if (m) return requestPage(m[1]);
  return portal();
}

// ---------------------------------------------------------------- Portal
async function portal() {
  const app = $("#app");
  let p;
  try { p = await api("api/portal"); } catch (e) { app.innerHTML = `<div class="card">Fehler: ${esc(e.message)}</div>`; return; }
  document.title = p.title; $("#title").textContent = p.title;
  whoBar(p.user);
  const how = (l) => l.access ? "✓ Zugriff" : l.mode === "ha" ? "Anmeldung mit Home Assistant" : "Anmeldung mit Benutzername";
  app.innerHTML = `
    ${p.user ? "" : `<div class="card hero"><h1>Willkommen</h1>
        <p>Hier findest du freigegebene Ordner. Wähle einen aus und melde dich an – mit deinem Home-Assistant-Konto
        oder den Zugangsdaten, die du bekommen hast. Hast du einen Link bekommen, öffne einfach diesen.</p>
        <a class="btn primary" href="auth/login?next=/">Mit Home Assistant anmelden</a></div>`}
    <h1 style="margin:6px 4px 10px">Freigaben</h1>
    ${p.links.length ? `<div class="grid">${p.links.map((l) => `<a class="card tile" href="s/${esc(l.token)}">
        <div class="ficon">${l.access ? "📂" : l.mode === "ha" ? "🏠" : "🔑"}</div><div><b>${esc(l.name)}</b>
        <div class="muted small">${esc(how(l))} · ${esc(PERM_TXT[l.perm])}</div>
        ${l.note ? `<div class="small">${esc(l.note)}</div>` : ""}</div></a>`).join("")}</div>`
      : `<div class="card muted">Hier sind noch keine Freigaben aufgelistet.</div>`}
    ${p.requests ? requestForm(null) : ""}`;
  bindRequestForm(null);
}

function whoBar(user) {
  $("#who").innerHTML = user ? `<span class="muted small">👤 ${esc(user.name)}</span> <button class="btn small" id="logout">Abmelden</button>` : "";
  if (user) $("#logout").onclick = async () => { await api("auth/logout", {}); location.reload(); };
}

function requestForm(linkToken) {
  return `<details class="card" ${linkToken ? "open" : ""}><summary><b>Zugriff anfragen</b></summary>
    <p class="muted small">Deine Anfrage geht an den Besitzer des Servers. Du bekommst danach eine Seite, auf der du sehen kannst,
      ob sie angenommen wurde – speichere sie dir am besten als Lesezeichen.</p>
    <form id="rq" class="form">
      <label>Dein Name<input name="name" required maxlength="80" autocomplete="name"></label>
      <label>Wie erreicht man dich? <span class="muted">(optional, E-Mail oder Telefon)</span><input name="contact" maxlength="120"></label>
      <label>Nachricht <span class="muted">(optional)</span><textarea name="message" maxlength="600" rows="3"></textarea></label>
      <label>Gewünscht<select name="want"><option value="r">Nur ansehen und herunterladen</option>
        <option value="rw">Auch Dateien hochladen</option><option value="rwd">Hochladen und löschen</option></select></label>
      <button class="btn primary" type="submit">Anfrage senden</button></form></details>`;
}
function bindRequestForm(linkToken) {
  const f = $("#rq"); if (!f) return;
  f.onsubmit = async (ev) => {
    ev.preventDefault();
    const d = Object.fromEntries(new FormData(f).entries());
    if (linkToken) d.link = linkToken;
    try { const r = await api("api/request", d); location.href = `r/${r.token}`; } catch (e) { toast(e.message); }
  };
}

// ---------------------------------------------------------------- Anfrage-Status
async function requestPage(token) {
  const app = $("#app");
  let r;
  try { r = await api(`api/r/${token}`); } catch (e) { app.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  whoBar(null);
  const txt = { pending: ["⏳", "Deine Anfrage wartet auf Antwort", "Diese Seite aktualisiert sich von selbst. Speichere sie dir als Lesezeichen, um später nachzusehen."],
    approved: ["✅", "Zugriff erlaubt", ""], denied: ["⛔", "Anfrage abgelehnt", "Der Besitzer hat die Anfrage abgelehnt."],
    expired: ["⌛", "Anfrage abgelaufen", "Es kam keine Antwort. Du kannst eine neue Anfrage stellen."] }[r.status] || ["", r.status, ""];
  app.innerHTML = `<div class="card hero center"><div style="font-size:48px">${txt[0]}</div><h1>${esc(txt[1])}</h1>
    <p class="muted">${r.link_name ? `Ordner: <b>${esc(r.link_name)}</b><br>` : ""}${esc(txt[2])}</p>
    ${r.link ? `<a class="btn primary" href="s/${esc(r.link)}">Ordner öffnen</a>
      ${r.expires ? `<p class="muted small">Zugriff bis ${esc(fmtDate(r.expires))}</p>` : ""}` : ""}</div>`;
  if (r.status === "pending") setTimeout(() => requestPage(token), 10000);
}

// ---------------------------------------------------------------- Link-Seite
async function linkPage(token) {
  st.token = token;
  const app = $("#app");
  try { st.info = await api(L("info")); } catch (e) {
    app.innerHTML = `<div class="card hero center"><div style="font-size:48px">🔒</div><h1>${esc(e.message)}</h1>
      <p class="muted">Frag bei der Person nach, die dir den Link geschickt hat.</p></div>`; whoBar(null); return;
  }
  const i = st.info;
  whoBar(i.user ? { name: i.user } : null);
  document.title = i.name;
  if (!i.access) {
    app.innerHTML = `<div class="card hero"><div class="row"><div class="ficon big">📁</div><div><h1>${esc(i.name)}</h1>
      <div class="muted">${i.mode === "ha" ? "Anmeldung mit Home Assistant erforderlich" : "Anmeldung erforderlich"}</div></div></div>
      ${i.mode === "ha" ? (i.user ? `<p>Du bist als <b>${esc(i.user)}</b> angemeldet, hast für diesen Ordner aber keinen Zugriff.</p>`
        : `<a class="btn primary" href="auth/login?next=/s/${esc(token)}">Mit Home Assistant anmelden</a>`)
        : `<form id="lg" class="form"><label>Benutzername<input name="user" required autocomplete="username"></label>
          <label>Passwort<input name="password" type="password" required autocomplete="current-password"></label>
          <button class="btn primary" type="submit">Anmelden</button></form>`}</div>
      ${i.requests ? requestForm(token) : ""}`;
    const f = $("#lg");
    if (f) f.onsubmit = async (ev) => { ev.preventDefault(); try { await api(L("login"), Object.fromEntries(new FormData(f).entries())); linkPage(token); } catch (e) { toast(e.message); } };
    bindRequestForm(token);
    return;
  }
  st.path = decodeURIComponent((location.hash || "#").slice(1)).replace(/^\/+|\/+$/g, "");
  await loadList();
  setupTransport();
}
window.addEventListener("hashchange", () => { if (st.info && st.info.access) { st.results = null; st.q = ""; st.path = decodeURIComponent(location.hash.slice(1)).replace(/^\/+|\/+$/g, ""); loadList(); } });

async function loadList() {
  try { st.list = await api(L("list?path=" + encodeURIComponent(st.path))); } catch (e) {
    if (e.status === 401) return linkPage(st.token);
    toast(e.message); st.path = ""; location.hash = ""; return;
  }
  renderBrowser();
}

function crumbs() {
  const parts = st.path ? st.path.split("/") : [];
  let acc = "";
  return `<nav class="crumbs"><a href="${esc(here(""))}">${esc(st.info.name)}</a>${parts.map((p) => { acc += (acc ? "/" : "") + p;
    return ` <span class="muted">›</span> <a href="${esc(here(acc))}">${esc(p)}</a>`; }).join("")}</nav>`;
}

function fileIcon(it) {
  if (it.dir) return "📁";
  const e = it.name.split(".").pop().toLowerCase();
  if (["jpg", "jpeg", "png", "gif", "webp", "heic", "avif", "bmp"].includes(e)) return "🖼️";
  if (["mp4", "mkv", "mov", "avi", "webm", "m4v"].includes(e)) return "🎬";
  if (["mp3", "flac", "wav", "m4a", "ogg", "aac"].includes(e)) return "🎵";
  if (["pdf"].includes(e)) return "📕";
  if (["zip", "rar", "7z", "tar", "gz"].includes(e)) return "🗜️";
  if (["doc", "docx", "odt", "txt", "md", "rtf"].includes(e)) return "📝";
  if (["xls", "xlsx", "ods", "csv"].includes(e)) return "📊";
  return "📄";
}
// Ordner-Adressen immer mit vollem Pfad: wegen <base> würde "#…" sonst auf die Startseite zeigen
const here = (rel) => location.pathname + "#" + encodeURIComponent(rel);
const relOf = (name) => (st.path ? st.path + "/" : "") + name;
const cfUrl = (p) => L(p);
const dataUrl = (p) => (st.tx.mode === "direct" ? st.tx.base + p : L(p));
const dlUrl = (name, inline) => dataUrl(`dl?path=${encodeURIComponent(relOf(name))}${inline ? "&inline=1" : ""}`);
const zipUrl = (rel) => dataUrl("zip?path=" + encodeURIComponent(rel));

// ---------------------------------------------------------------- Übertragungsweg: direkt → Peer-to-Peer → Cloudflare
async function setupTransport() {
  let t;
  try { t = await api(L("ticket"), {}); } catch (e) { return; }
  if (t.direct) {
    try {
      const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), 2500);
      const r = await fetch(t.direct.base + "/ping", { signal: ctl.signal, mode: "cors", cache: "no-store" });
      clearTimeout(tm);
      if (r.ok) { st.tx = { mode: "direct", base: `${t.direct.base}/d/${t.direct.ticket}/` }; return renderBrowser(); }
    } catch (e) { /* nicht erreichbar */ }
  }
  if (t.p2p && window.RTCPeerConnection) { st.tx = { mode: "p2p", stun: t.p2p.stun }; renderBrowser(); }
}
function txBadge() {
  return { direct: '<span class="tx ok" title="Daten fließen direkt zum Server">⚡ Direkt</span>',
    p2p: '<span class="tx ok" title="Daten fließen per Peer-to-Peer direkt zum Server">🔗 Peer-to-Peer</span>',
    cf: '<span class="tx" title="Daten laufen über den normalen Weg">☁️ Standard</span>' }[st.tx.mode] || "";
}

const p2p = { ready: null, dc: null, cur: null, chain: Promise.resolve(), lock: Promise.resolve() };
function p2pConnect() {
  if (p2p.ready) return p2p.ready;
  p2p.ready = (async () => {
    const pc = new RTCPeerConnection({ iceServers: [{ urls: st.tx.stun }] });
    const dc = pc.createDataChannel("rp", { ordered: true });
    dc.binaryType = "arraybuffer"; dc.bufferedAmountLowThreshold = 1 << 20;
    const opened = new Promise((res, rej) => { dc.onopen = res; setTimeout(() => rej(new Error("Peer-to-Peer-Verbindung nicht möglich")), 12000); });
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise((res) => { if (pc.iceGatheringState === "complete") return res(); const t = setTimeout(res, 3000);
      pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === "complete") { clearTimeout(t); res(); } }; });
    const a = await api(L("rtc"), { sdp: pc.localDescription.sdp });
    await pc.setRemoteDescription({ type: "answer", sdp: a.sdp });
    await opened;
    dc.onmessage = p2pMessage;
    pc.onconnectionstatechange = () => { if (["failed", "closed", "disconnected"].includes(pc.connectionState)) { p2p.ready = null; if (p2p.cur) p2p.cur.reject(new Error("Verbindung getrennt")); } };
    p2p.dc = dc;
    return dc;
  })();
  p2p.ready.catch(() => { p2p.ready = null; });
  return p2p.ready;
}
function p2pMessage(ev) {
  const c = p2p.cur; if (!c) return;
  if (typeof ev.data !== "string") {
    if (c.kind === "dl") { const chunk = ev.data; c.got += chunk.byteLength; c.onprogress(c.got); p2p.chain = p2p.chain.then(() => c.write(chunk)); }
    return;
  }
  const m = JSON.parse(ev.data);
  if (m.op === "error") c.reject(new Error(m.error));
  else if (m.op === "meta") c.size = m.size;
  else if (m.op === "end") p2p.chain.then(() => c.resolve());
  else if (m.op === "done") c.resolve(m);
}
function p2pRun(job) {      // nur eine Übertragung gleichzeitig über den Kanal
  const run = p2p.lock.then(job);
  p2p.lock = run.catch(() => {});
  return run;
}
async function p2pDownload(name, size, fallback) {
  let out; let handle = null;
  if (window.showSaveFilePicker) {
    try { handle = await window.showSaveFilePicker({ suggestedName: name }); } catch (e) { return; }   // abgebrochen
  } else if (size > 1e9) { location.href = fallback; return; }
  toast(`„${name}“ wird per Peer-to-Peer geladen …`);
  try {
    const dc = await p2pConnect();
    await p2pRun(async () => {
      const parts = []; let w = null;
      if (handle) w = await handle.createWritable();
      out = { kind: "dl", got: 0, size, write: (c) => (w ? w.write(c) : parts.push(c)), onprogress: (g) => showDl(name, g, size) };
      await new Promise((resolve, reject) => { Object.assign(out, { resolve, reject }); p2p.cur = out;
        dc.send(JSON.stringify({ op: "dl", id: Date.now(), path: relOf(name) })); });
      p2p.cur = null;
      if (w) await w.close();
      else { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(parts)); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
    });
    showDl(name, size, size, true); toast(`„${name}“ gespeichert`);
  } catch (e) { p2p.cur = null; showDl(name, 0, 0, true); toast("Peer-to-Peer ging nicht – lade über den Standardweg"); location.href = fallback; }
}
function showDl(name, got, size, done) {
  const q = $("#queue"); if (!q) return;
  q.innerHTML = done ? "" : `<div class="card"><div class="row spread small"><span class="nm">⬇ ${esc(name)}</span><span class="muted">${esc(fmtBytes(got))} / ${esc(fmtBytes(size))}</span></div>
    <div class="bar"><div style="width:${size ? (100 * got / size).toFixed(1) : 0}%"></div></div></div>`;
}
async function p2pUpload(x) {
  const dc = await p2pConnect();
  return p2pRun(async () => {
    const id = Date.now();
    const done = new Promise((resolve, reject) => { p2p.cur = { kind: "up", resolve, reject }; });
    dc.send(JSON.stringify({ op: "up", id, path: x.path, name: x.file.name, size: x.file.size }));
    const C = 64 * 1024; let off = 0;
    while (off < x.file.size) {
      while (dc.bufferedAmount > 8 * 1024 * 1024) await new Promise((r) => { dc.onbufferedamountlow = r; setTimeout(r, 1000); });
      if (dc.readyState !== "open") throw new Error("Verbindung getrennt");
      const buf = await x.file.slice(off, off + C).arrayBuffer();
      dc.send(buf); off += buf.byteLength; x.sent = off; if (off % (C * 32) === 0) renderQueue();
    }
    const r = await done; p2p.cur = null; return r;
  });
}

function renderBrowser() {
  const i = st.info; const l = st.list;
  const canW = i.perm !== "r"; const canD = i.perm === "rwd";
  const lim = i.limits || {}; const used = i.used || {};
  const limTxt = canW && (lim.total_mb || lim.files || lim.file_mb) ? [
    lim.total_mb ? `${fmtBytes(used.bytes)} von ${fmtBytes(lim.total_mb * 1e6)} hochgeladen` : "",
    lim.files ? `${used.files || 0} von ${lim.files} Dateien` : "",
    lim.file_mb ? `max. ${fmtBytes(lim.file_mb * 1e6)} pro Datei` : ""].filter(Boolean).join(" · ") : "";
  $("#app").innerHTML = `
    <div class="card head"><div class="row spread wrap">
      <div><h1>${esc(i.name)}</h1><div class="muted small">${esc(PERM_TXT[i.perm])}${i.expires ? ` · gültig bis ${esc(fmtDate(i.expires))}` : ""}</div>
        ${i.note ? `<div class="small">${esc(i.note)}</div>` : ""}${limTxt ? `<div class="small muted">${esc(limTxt)}</div>` : ""}</div>
      <div class="row wrap">
        ${txBadge()}<button class="btn" id="share">📤 Teilen</button><a class="btn" href="${esc(zipUrl(st.path))}">⬇ Alles als ZIP</a>
        ${canW ? `<button class="btn" id="mk">+ Ordner</button><label class="btn primary" title="Fotos und Videos aus der Galerie (mehrere möglich)">🖼 Fotos/Videos<input type="file" id="upm" accept="image/*,video/*" multiple hidden></label><label class="btn primary">⬆ Dateien<input type="file" id="up" multiple hidden></label>` : ""}
      </div></div></div>
    ${crumbs()}
    <div class="row wrap toolbar">
      <form id="sf" class="row" style="flex:1;min-width:220px"><input type="search" id="sq" placeholder="In diesem Ordner suchen …" value="${esc(st.q || "")}" style="flex:1">
        <button class="btn" type="submit">🔎</button></form>
      ${hasImages(l.items) ? `<div class="seg"><button class="btn small ${view() === "list" ? "on" : ""}" data-view="list">☰ Liste</button>
        <button class="btn small ${view() === "grid" ? "on" : ""}" data-view="grid">▦ Galerie</button></div>` : ""}
    </div>
    <div id="queue"></div>
    ${st.results ? searchHtml() : view() === "grid" && hasImages(l.items) ? galleryHtml(l.items) : ""}
    <div class="card list ${canW ? "drop" : ""}" id="list" ${st.results || (view() === "grid" && hasImages(l.items)) ? "hidden" : ""}>
      ${st.path ? `<a class="item" href="${esc(here(st.path.split("/").slice(0, -1).join("/")))}"><span class="ficon">↩</span><span>Zurück</span></a>` : ""}
      ${l.items.length ? l.items.map((it, idx) => `<div class="item">
        ${it.dir ? `<a class="name" href="${esc(here(relOf(it.name)))}"><span class="ficon">📁</span><span class="nm">${esc(it.name)}</span></a>`
          : `<a class="name" href="${esc(dlUrl(it.name, true))}" target="_blank" rel="noopener"><span class="ficon">${fileIcon(it)}</span><span class="nm">${esc(it.name)}</span></a>`}
        <span class="meta muted small">${it.dir ? "" : esc(fmtBytes(it.size))}<br>${esc(fmtDate(it.mtime))}</span>
        <span class="acts">${it.dir ? `<a class="btn small" title="Als ZIP" href="${esc(zipUrl(relOf(it.name)))}">⬇</a>`
          : `<a class="btn small" title="Herunterladen" href="${esc(dlUrl(it.name))}" ${st.tx.mode === "p2p" ? `data-p2p="${idx}"` : ""}>⬇</a>`}
          ${canD ? `<button class="btn small" data-ren="${idx}" title="Umbenennen">✎</button><button class="btn small danger" data-del="${idx}" title="Löschen">🗑</button>` : ""}</span>
      </div>`).join("") : `<div class="empty muted">${canW ? "Noch leer – Dateien hierher ziehen oder „Hochladen“ wählen." : "Dieser Ordner ist leer."}</div>`}
      ${l.truncated ? '<div class="muted small">Nur die ersten 5000 Einträge werden angezeigt.</div>' : ""}
    </div>`;
  renderQueue();
  $("#sf").onsubmit = (ev) => { ev.preventDefault(); runSearch($("#sq").value.trim()); };
  document.querySelectorAll("[data-view]").forEach((b) => (b.onclick = () => { setView(b.dataset.view); renderBrowser(); }));
  document.querySelectorAll(".gtile img").forEach((img) => (img.onerror = () => {
    const sp = document.createElement("span"); sp.className = "ficon big"; sp.textContent = "🖼️"; img.replaceWith(sp); }));
  document.querySelectorAll("[data-img]").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); lightbox(+a.dataset.img); }));
  const sx = $("#sx"); if (sx) sx.onclick = () => { st.results = null; st.q = ""; renderBrowser(); };
  $("#share").onclick = () => shareDialog(st.info.name, location.origin + location.pathname);
  document.querySelectorAll("[data-p2p]").forEach((a) => (a.onclick = (ev) => {
    ev.preventDefault(); const it = l.items[+a.dataset.p2p];
    p2pDownload(it.name, it.size, cfUrl(`dl?path=${encodeURIComponent(relOf(it.name))}`));
  }));
  document.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => delItem(l.items[+b.dataset.del])));
  document.querySelectorAll("[data-ren]").forEach((b) => (b.onclick = () => renItem(l.items[+b.dataset.ren])));
  if (canW) {
    $("#up").onchange = (e) => { addFiles([...e.target.files]); e.target.value = ""; };
    $("#upm").onchange = (e) => { addFiles([...e.target.files]); e.target.value = ""; };
    $("#mk").onclick = async () => {
      const n = prompt("Name des neuen Ordners:"); if (!n) return;
      try { await api(L("mkdir"), { path: st.path, name: n }); loadList(); } catch (e) { toast(e.message); }
    };
    const z = $("#list");
    z.ondragover = (e) => { e.preventDefault(); z.classList.add("over"); };
    z.ondragleave = () => z.classList.remove("over");
    z.ondrop = (e) => { e.preventDefault(); z.classList.remove("over"); addFiles([...e.dataTransfer.files]); };
  }
}

// ---------------------------------------------------------------- Galerie, Suche
const IMG = ["jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff"];
const isImg = (n) => IMG.includes(n.split(".").pop().toLowerCase());
const hasImages = (items) => items.filter((x) => !x.dir && isImg(x.name)).length >= 3;
function view() {
  if (st.view) return st.view;
  try { const v = localStorage.getItem("rp-view"); if (v) return v; } catch (e) { /* egal */ }
  const items = (st.list && st.list.items) || [];
  const files = items.filter((x) => !x.dir);
  return files.length && files.filter((x) => isImg(x.name)).length / files.length >= 0.6 ? "grid" : "list";
}
function setView(v) { st.view = v; try { localStorage.setItem("rp-view", v); } catch (e) { /* egal */ } }
const thumbUrl = (rel, big) => L(`thumb?path=${encodeURIComponent(rel)}${big ? "&s=1200" : ""}`);
function galleryHtml(items) {
  st.imgs = items.filter((x) => !x.dir && isImg(x.name));
  const dirs = items.filter((x) => x.dir); const other = items.filter((x) => !x.dir && !isImg(x.name));
  return `<div class="gallery">${dirs.map((it) => `<a class="gtile dir" href="${esc(here(relOf(it.name)))}"><span class="ficon big">📁</span><span class="cap">${esc(it.name)}</span></a>`).join("")}
    ${st.imgs.map((it, i) => `<a class="gtile" href="${esc(dlUrl(it.name, true))}" data-img="${i}"><img loading="lazy" src="${esc(thumbUrl(relOf(it.name)))}" alt=""><span class="cap">${esc(it.name)}</span></a>`).join("")}
    ${other.map((it) => `<a class="gtile dir" href="${esc(dlUrl(it.name, true))}" target="_blank" rel="noopener"><span class="ficon big">${fileIcon(it)}</span><span class="cap">${esc(it.name)}</span></a>`).join("")}</div>`;
}
function lightbox(i) {
  const imgs = st.imgs; if (!imgs || !imgs.length) return;
  let box = $("#lb");
  if (!box) { box = document.createElement("div"); box.id = "lb"; document.body.appendChild(box); }
  const show = () => {
    const it = imgs[i];
    box.innerHTML = `<img src="${esc(thumbUrl(relOf(it.name), true))}" alt="">
      <div class="lb-bar"><span>${esc(it.name)} · ${i + 1}/${imgs.length}</span><span class="row">
        <a class="btn small" href="${esc(dlUrl(it.name, true))}" target="_blank" rel="noopener">Original</a>
        <a class="btn small" href="${esc(dlUrl(it.name))}">⬇</a><button class="btn small" id="lb-x">✕</button></span></div>
      <button class="lb-nav prev" id="lb-p">‹</button><button class="lb-nav next" id="lb-n">›</button>`;
    $("#lb-x").onclick = close; $("#lb-p").onclick = (e) => { e.stopPropagation(); go(-1); }; $("#lb-n").onclick = (e) => { e.stopPropagation(); go(1); };
    const nx = imgs[(i + 1) % imgs.length]; if (nx) new Image().src = thumbUrl(relOf(nx.name), true);
  };
  const go = (d) => { i = (i + d + imgs.length) % imgs.length; show(); };
  const key = (e) => { if (e.key === "Escape") close(); if (e.key === "ArrowLeft") go(-1); if (e.key === "ArrowRight") go(1); };
  let x0 = null;
  box.ontouchstart = (e) => { x0 = e.touches[0].clientX; };
  box.ontouchend = (e) => { if (x0 == null) return; const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 50) go(dx < 0 ? 1 : -1); x0 = null; };
  function close() { box.hidden = true; document.removeEventListener("keydown", key); }
  document.addEventListener("keydown", key);
  box.hidden = false; show();
}
async function runSearch(q) {
  st.q = q;
  if (!q) { st.results = null; renderBrowser(); return; }
  try { st.results = (await api(L("search?q=" + encodeURIComponent(q)))).results; } catch (e) { toast(e.message); return; }
  renderBrowser();
}
function searchHtml() {
  const r = st.results;
  return `<div class="card list"><div class="row spread"><b>${r.length} Treffer für „${esc(st.q)}“</b><button class="btn small" id="sx">✕ Suche schließen</button></div>
    ${r.map((x) => { const name = x.path.split("/").pop(); const dir = x.path.split("/").slice(0, -1).join("/");
      const href = x.dir ? here(x.path) : dataUrl(`dl?path=${encodeURIComponent(x.path)}&inline=1`);
      return `<div class="item"><a class="name" href="${esc(href)}" ${x.dir ? "" : 'target="_blank" rel="noopener"'}><span class="ficon">${x.dir ? "📁" : fileIcon({ name })}</span>
        <span class="nm">${esc(name)}<span class="muted small" style="display:block">${esc(dir || "/")}</span></span></a>
        <span class="meta muted small">${x.dir ? "" : esc(fmtBytes(x.size))}<br>${esc(fmtDate(x.mtime))}</span>
        <span class="acts">${x.dir ? "" : `<a class="btn small" href="${esc(dataUrl(`dl?path=${encodeURIComponent(x.path)}`))}">⬇</a>`}</span></div>`; }).join("")
      || '<div class="empty muted">Nichts gefunden.</div>'}</div>`;
}

async function delItem(it) {
  if (!confirm(`„${it.name}“ löschen?`)) return;
  try { await api(L("delete"), { path: relOf(it.name) }); toast("Gelöscht"); loadList(); } catch (e) { toast(e.message); }
}
async function renItem(it) {
  const n = prompt("Neuer Name:", it.name); if (!n || n === it.name) return;
  try { await api(L("rename"), { path: relOf(it.name), name: n }); loadList(); } catch (e) { toast(e.message); }
}

// ---------------------------------------------------------------- Hochladen (in Teilen, fortsetzbar)
function addFiles(files) {
  for (const f of files) {
    if (!f.size && !f.type && f.name.indexOf(".") < 0) { toast(`„${f.name}“: Ordner bitte einzeln anlegen`); continue; }
    st.queue.push({ file: f, path: st.path, id: Math.random().toString(36).slice(2, 12) + Date.now().toString(36), sent: 0, state: "wartet" });
  }
  renderQueue(); pump();
}
function renderQueue() {
  const q = $("#queue"); if (!q) return;
  const active = st.queue.filter((x) => x.state !== "fertig" || Date.now() - (x.done || 0) < 4000);
  q.innerHTML = active.length ? `<div class="card">${active.map((x) => `<div class="up">
    <div class="row spread small"><span class="nm">${esc(x.file.name)}</span><span class="muted">${esc(x.state)} · ${esc(fmtBytes(x.sent))} / ${esc(fmtBytes(x.file.size))}</span></div>
    <div class="bar"><div style="width:${x.file.size ? (100 * x.sent / x.file.size).toFixed(1) : 100}%"></div></div></div>`).join("")}</div>` : "";
}
function putChunk(x, offset, blob) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const url = dataUrl(`upload?path=${encodeURIComponent(x.path)}&name=${encodeURIComponent(x.file.name)}&id=${x.id}&offset=${offset}&total=${x.file.size}`);
    xhr.open("PUT", url); xhr.setRequestHeader("X-RP", "1"); xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.upload.onprogress = (e) => { x.sent = offset + e.loaded; renderQueue(); };
    xhr.onload = () => { let d = {}; try { d = JSON.parse(xhr.responseText); } catch (e) { /* leer */ }
      if (xhr.status === 200) resolve(d); else { const err = new Error(d.error === "offset" ? "offset" : d.error || "Fehler " + xhr.status); err.data = d; err.status = xhr.status; reject(err); } };
    xhr.onerror = () => reject(new Error("Verbindung unterbrochen"));
    xhr.send(blob);
  });
}
async function pump() {
  if (st.uploading) return;
  st.uploading = true;
  try {
    let x;
    while ((x = st.queue.find((q) => q.state === "wartet"))) {
      x.state = "lädt hoch"; renderQueue();
      let offset = 0; let tries = 0;
      try {
        while (true) {
          if (st.tx.mode === "p2p" && !x.noP2P) {
            try { await p2pUpload(x); x.state = "fertig"; x.sent = x.file.size; x.done = Date.now(); break; }
            catch (e) { if (/Limit|groß|erlaubt|Höchstzahl|Platz/.test(e.message)) throw e; x.noP2P = true; x.id += "c"; offset = 0; x.state = "lädt hoch (Standardweg)"; renderQueue(); continue; }
          }
          const blob = x.file.slice(offset, Math.min(x.file.size, offset + CHUNK));
          try {
            const r = await putChunk(x, offset, blob);
            if (r.ok) { x.state = "fertig"; x.sent = x.file.size; x.done = Date.now(); break; }
            offset = r.offset; tries = 0;
          } catch (e) {
            if (e.message === "offset" && e.data && e.data.offset != null) { offset = e.data.offset; continue; }
            if (!e.status && st.tx.mode === "direct") { st.tx = { mode: "cf" }; x.id += "c"; offset = 0; continue; }   // direkter Weg weg → Standardweg
            if (e.status === 401 && st.tx.mode === "direct") { st.tx = { mode: "cf" }; continue; }
            if (e.status && e.status < 500 && e.status !== 408) throw e;
            if (++tries > 5) throw e;
            x.state = "neuer Versuch …"; renderQueue();
            await new Promise((r) => setTimeout(r, 2000 * tries));
          }
        }
      } catch (e) { x.state = "Fehler: " + e.message; x.done = Date.now() + 60000; toast(`${x.file.name}: ${e.message}`); }
      renderQueue();
      if (!st.queue.some((q) => q.state === "wartet" && q.path === st.path)) loadList();
    }
  } finally { st.uploading = false; }
  try { st.info = await api(L("info")); } catch (e) { /* egal */ }
}
window.addEventListener("beforeunload", (e) => { if (st.uploading) { e.preventDefault(); e.returnValue = ""; } });

// ---------------------------------------------------------------- Teilen + QR-Code
function shareDialog(name, url) {
  let d = $("#sharedlg");
  if (!d) { d = document.createElement("dialog"); d.id = "sharedlg"; document.body.appendChild(d); }
  const text = `Hier ist der Link zu „${name}“:`;
  const enc = encodeURIComponent;
  d.innerHTML = `<h2>„${esc(name)}“ teilen</h2>
    <div class="qr">${window.RPQR ? window.RPQR.toSvg(url, { border: 3 }) : ""}</div>
    <div class="row"><input type="text" readonly value="${esc(url)}" id="sh-url" style="flex:1"><button class="btn" id="sh-copy">Kopieren</button></div>
    <div class="row wrap" style="margin-top:10px">
      <button class="btn primary" id="sh-native">📤 Teilen …</button>
      <a class="btn" target="_blank" rel="noopener" href="https://wa.me/?text=${enc(text + " " + url)}">WhatsApp</a>
      <a class="btn" href="mailto:?subject=${enc(name)}&body=${enc(text + "\n" + url)}">E-Mail</a>
      <a class="btn" href="sms:?&body=${enc(text + " " + url)}">SMS</a>
      <button class="btn" id="sh-png">QR speichern</button></div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" id="sh-close">Schließen</button></div>`;
  const copy = async () => { try { await navigator.clipboard.writeText(url); } catch (e) { $("#sh-url").select(); document.execCommand("copy"); } toast("Link kopiert"); };
  $("#sh-copy").onclick = copy;
  $("#sh-close").onclick = () => d.close();
  $("#sh-native").onclick = async () => {
    if (navigator.share) { try { await navigator.share({ title: name, text, url }); return; } catch (e) { if (e.name === "AbortError") return; } }
    copy();
  };
  $("#sh-png").onclick = async () => {
    const blob = await window.RPQR.toPngBlob(url, 1200);
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `QR ${name}.png`; a.click();
  };
  d.showModal();
}

route();
