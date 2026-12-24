"use strict";
// RAIDPool – Weboberfläche (läuft über HA-Ingress, daher nur relative URLs)

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// ?solo=files: nur der Dateimanager (eigener Eintrag „Dateien“ in der HA-Seitenleiste)
window.SOLO = new URLSearchParams(location.search).get("solo") === "files";
if (window.SOLO) document.documentElement.classList.add("solo");
window.addEventListener("message", (e) => {
  if (e.source !== window.parent || !e.data || e.data.type !== "raidpool-narrow") return;
  window.rpNarrow = !!e.data.narrow;
  if (window.fmRenderTop) window.fmRenderTop();
});
const state = { tab: window.SOLO ? "files" : "overview", status: null, disks: [], dup: { pool: null, path: "", mode: "direct" }, timer: null };

function fmtBytes(b) {
  if (b == null) return "–";
  const u = ["B", "KB", "MB", "GB", "TB", "PB"]; let i = 0; let v = Number(b);
  while (v >= 1000 && i < u.length - 1) { v /= 1000; i++; }
  return (i ? v.toFixed(v >= 100 ? 0 : 1) : v) + " " + u[i];
}
const js = (v) => esc(JSON.stringify(v));
const fmtNum = (n) => Number(n || 0).toLocaleString("de-DE");
const fmtTime = (t) => (t ? new Date(t * 1000).toLocaleString("de-DE") : "–");

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch("api/" + path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3500); }
// Rückgängig: Leiste unten mit Knopf, Strg+Z macht den letzten Schritt rückgängig
const UNDO = [];
window.undoPeek = () => (UNDO.length ? UNDO[UNDO.length - 1].label : null);
window.undoPush = (u) => {
  u.t = Date.now(); UNDO.push(u); if (UNDO.length > 20) UNDO.shift();
  if (window.fmUndoChanged) window.fmUndoChanged();
  let bar = $("#undobar");
  if (!bar) { bar = document.createElement("div"); bar.id = "undobar"; document.body.appendChild(bar); }
  bar.innerHTML = `<span>${esc(u.label)}</span><button>Rückgängig</button><button class="x" aria-label="Schließen">✕</button>`;
  bar.querySelector("button").onclick = () => undoLast();
  bar.querySelector(".x").onclick = () => bar.classList.remove("show");
  bar.classList.add("show"); clearTimeout(bar._h); bar._h = setTimeout(() => bar.classList.remove("show"), 12000);
};
async function undoLast() {
  const u = UNDO.pop(); const bar = $("#undobar"); if (bar) bar.classList.remove("show");
  if (window.fmUndoChanged) window.fmUndoChanged();
  if (!u) return toast("Nichts zum Rückgängigmachen");
  try { const r = await u.run(); toast(r && r.failed && r.failed.length ? `Teilweise rückgängig – ${r.failed.length} nicht möglich` : "Rückgängig gemacht"); await refresh(); }
  catch (e) { toast("Fehler: " + e.message); }
}
window.undoLast = undoLast;
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z") {
    const t = e.target; if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.closest(".xterm,.ed-wrap"))) return;
    if (!UNDO.length) return; e.preventDefault(); undoLast();
  }
});
async function act(fn, okMsg) {
  try { await fn(); if (okMsg) toast(okMsg); await refresh(); } catch (e) { toast("Fehler: " + e.message); }
}

function copiesBadge(min, max, files) {
  if (!files) return '<span class="muted">–</span>';
  if (min === max) return `<span class="badge ${min > 1 ? "dup" : ""}">${min}×</span>`;
  return `<span class="badge warn">${min}–${max}×</span>`;
}
function smartBadge(s) {
  if (!s) return '<span class="badge">SMART –</span>';
  if (!s.available) return '<span class="badge" title="' + esc(s.reason) + '">SMART n. v.</span>';
  const cls = { ok: "ok", warnung: "warn", fehler: "bad" }[s.state] || "";
  return `<span class="badge ${cls}">${esc(s.state === "ok" ? "SMART ok" : "SMART " + s.state)}</span>` + (s.standby ? ' <span class="badge">schläft</span>' : "");
}
function diskOf(uuid) {
  for (const d of state.disks) for (const p of d.partitions) if (p.uuid === uuid) return d;
  return null;
}
function diskName(uuid) {
  for (const d of state.disks) for (const p of d.partitions) if (p.uuid === uuid) return (d.model || d.name) + (p.label ? " · " + p.label : "");
  return uuid.slice(0, 8);
}
// Tortendiagramm (Donut) als SVG: segs = [{v, color, label}]
function donut(segs, size = 120, center = "", sub = "") {
  const total = segs.reduce((a, x) => a + Math.max(0, x.v || 0), 0) || 1;
  const r = 15.9155; // Umfang 100
  let off = 25;
  const stroke = size < 60 ? 6 : 4.2;
  const arcs = segs.map((x) => {
    const pct = (100 * Math.max(0, x.v || 0)) / total;
    const el = pct > 0 ? `<circle r="${r}" cx="21" cy="21" fill="transparent" stroke="${x.color}" stroke-width="${stroke}"
      stroke-dasharray="${pct.toFixed(3)} ${(100 - pct).toFixed(3)}" stroke-dashoffset="${off.toFixed(3)}"><title>${esc(x.label)}: ${pct.toFixed(1)} %</title></circle>` : "";
    off = (off - pct + 100) % 100;
    return el;
  }).join("");
  return `<svg class="donut" width="${size}" height="${size}" viewBox="0 0 42 42" role="img">
    <circle r="${r}" cx="21" cy="21" fill="transparent" stroke="var(--seg-free)" stroke-width="${stroke}"></circle>${arcs}
    ${center ? `<text x="21" y="${sub ? 20.5 : 22.5}" text-anchor="middle" class="donut-c">${esc(center)}</text>` : ""}
    ${sub ? `<text x="21" y="26" text-anchor="middle" class="donut-s">${esc(sub)}</text>` : ""}</svg>`;
}
function chartLegend(segs, total) {
  return `<div class="dlegend">${segs.map((x) => `<div><i style="background:${x.color}"></i><span>${esc(x.label)}</span>
    <b>${fmtBytes(x.v)}</b><span class="muted">${total ? ((100 * x.v) / total).toFixed(1) : 0} %</span></div>`).join("")}</div>`;
}
// Bubble-Bausteine
const BICO = {
  photo: "M4 5h16v14H4zM4 15l4-4 4 4 3-3 5 5M15 9h.01",
  pool: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  disk: "M3 12h18v7H3zM5 12l2-7h10l2 7M7 16h.01", ssd: "M4 7h16v10H4zM8 11h.01M12 11h4", net: "M12 3v6M5 21h14M12 9a6 6 0 0 0-6 6h12a6 6 0 0 0-6-6z",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", copy: "M8 8h12v12H8zM4 16V4h12",
  camera: "M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4", sync: "M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4", warn: "M12 3 2 21h20zM12 10v5M12 18h.01", temp: "M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0z",
  clock: "M12 7v5l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", users: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-1a6 6 0 0 1 12 0v1M17 11a3 3 0 1 0 0-6M22 21v-1a5 5 0 0 0-4-4.9",
  cloud: "M7 18h10a4 4 0 0 0 0-8 6 6 0 0 0-11.5 1.5A3.5 3.5 0 0 0 7 18z", mail: "M3 6h18v12H3zM3 6l9 7 9-7", home: "M3 11 12 4l9 7v9h-6v-6H9v6H3z",
  lang: "M4 5h10M9 3v2M6 5c1 4 4 7 8 8M13 5c-1 4-4 7-8 9M14 21l4-9 4 9M15.5 18h5", link: "M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
  dup: "M8 4h11v11H8zM5 8v12h11", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-3.5-3.5", bug: "M8 8a4 4 0 0 1 8 0v6a4 4 0 0 1-8 0zM4 13h4M16 13h4M5 7l3 2M19 7l-3 2M5 19l3-2M19 19l-3-2", moon: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z", bolt: "M13 2 4 14h7l-1 8 9-12h-7z",
};
function bico(k, c = "var(--accent)", sm = false) {
  return `<span class="bc-ico${sm ? " sm" : ""}" style="--c:${c}"><svg width="${sm ? 15 : 18}" height="${sm ? 15 : 18}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${BICO[k]}"></path></svg></span>`;
}
const btile = (k, c, value, label, color) => `<div class="bc-tile">${bico(k, c, true)}<div style="min-width:0"><b style="${color ? "color:" + color : ""}">${value}</b><span>${label}</span></div></div>`;
// Ausklappbereich, der sich seinen Zustand merkt (auch über das automatische Neuzeichnen hinweg)
const foldOpen = (() => { try { return JSON.parse(localStorage.getItem("rp-fold") || "{}"); } catch (e) { return {}; } })();
function fold(id, title, html, def = false, extra = "") {
  const open = foldOpen[id] ?? def;
  return `<details class="more" data-fold="${esc(id)}" ${open ? "open" : ""}><summary>${title}${extra ? ` <span class="muted">${extra}</span>` : ""}</summary>${html}</details>`;
}
document.addEventListener("toggle", (e) => {
  const d = e.target; if (!d.dataset || !d.dataset.fold) return;
  foldOpen[d.dataset.fold] = d.open;
  try { localStorage.setItem("rp-fold", JSON.stringify(foldOpen)); } catch (err) { /* egal */ }
}, true);
window.fold = fold; window.bico = bico; window.btile = btile;

function usageBar(sp) {
  const t = sp.total || 1;
  const segs = [{ v: sp.pool_logical, color: "var(--seg-data)", label: "Daten" },
    { v: sp.duplication_overhead, color: "var(--seg-dup)", label: "Duplikate" },
    { v: sp.other, color: "var(--seg-other)", label: "Sonstiges" },
    { v: sp.free, color: "var(--seg-free)", label: "Frei" }];
  const pct = Math.round((100 * (t - sp.free)) / t);
  return `<div class="chartrow">${donut(segs.slice(0, 3).concat([{ v: sp.free, color: "transparent", label: "Frei" }]), 130, pct + " %", "belegt")}
    ${chartLegend(segs, sp.total)}</div>`;
}
function diskDonut(u, size = 64) {
  if (!u || !u.total) return "";
  const used = u.total - u.free;   // inkl. Dateisystem-Reserve, damit Belegt + Frei = Größe
  const pct = Math.round((100 * used) / u.total);
  return donut([{ v: used, color: pct > 90 ? "var(--bad)" : pct > 80 ? "var(--warn)" : "var(--seg-data)", label: "Belegt" },
    { v: u.free, color: "transparent", label: "Frei" }], size, size >= 50 ? pct + " %" : "");
}

// ---------------------------------------------------------------- Übersicht
window.stAnswer = (choice) => act(() => api("selftest/answer", { choice }), { now: "Selbsttest gestartet", later: "Test läuft nachts bei Leerlauf", ignore: "Diesmal kein Test" }[choice]);
window.stStart = () => act(() => api("selftest/start", {}), "Selbsttest gestartet");
// Ergebnis des letzten Selbsttests (für Duplizierungsdienst und Home-Assistant-Reiter)
window.selftestCard = () => {
  const st = state.selftest; if (!st) return "";
  const l = st.last; const run = st.job && st.job.running;
  const steps = (run ? st.job.steps : l ? l.steps : []) || [];
  return `<div class="st-card"><div class="row spread"><div><b>Selbsttest</b> <span class="small muted">${run ? "läuft …" : l ? `${fmtTime(l.t)} · Version ${esc(l.version)} · ${l.ok ? '<span class="badge ok">bestanden</span>' : '<span class="badge bad">fehlgeschlagen</span>'}` : "noch nie ausgeführt"}${st.pending ? ' · <span class="badge info">geplant für die Nacht</span>' : ""}</span></div>
    <div class="row"><button class="btn" ${run ? "disabled" : ""} onclick="stStart()">Jetzt testen</button><a class="btn" href="api/diag" download>Diagnose</a></div></div>
    ${steps.length ? `<div class="st-steps">${steps.map((x) => `<div><span class="st-i ${x.ok === false ? "bad" : x.ok ? "ok" : "skip"}">${x.ok === false ? "✕" : x.ok ? "✓" : "–"}</span><span>${esc(x.name)}</span><span class="small muted">${esc(x.detail)}</span></div>`).join("")}</div>` : ""}
    <div class="small muted" style="margin-top:6px">Prüft Duplizieren, Ändern, Integritätsprüfung, Umbenennen, Herabsetzen und Platz-Sicherung in einem versteckten Testordner, der danach wieder entfernt wird.</div></div>`;
};
function renderBanner() {
  const s = state.status; const el = $("#banner"); let html = "";
  if (s.protected) html += `<div class="banner warn"><b>Kein Zugriff auf die Platten:</b> Der <b>Schutzmodus</b> dieser App ist eingeschaltet.
    Bitte in Home Assistant unter Einstellungen → Apps → RAIDPool den Schalter „Schutzmodus“ ausschalten und die App neu starten.</div>`;
  if (s.options.read_only) html += `<div class="banner warn"><b>Schreibschutz aktiv.</b> Alle Platten und Pools werden nur lesend eingebunden – nichts auf den Platten wird verändert. Zum Schreiben in den Add-on-Optionen <code>read_only</code> ausschalten.</div>`;
  if (window.healthBanner) html += window.healthBanner();
  const stt = state.selftest;
  if (stt && stt.ask) html += `<div class="banner st-ask"><div class="grow"><b>Update ${esc(stt.ask.version)} betrifft einen sensiblen Bereich</b>
      <div class="small">Geändert: ${esc(stt.ask.what)}. Ein Selbsttest prüft auf deinem Pool in einem versteckten Testordner, ob alles richtig funktioniert – deine Dateien bleiben unberührt (dauert etwa 1 Minute).</div></div>
    <div class="row" style="flex-wrap:wrap"><button class="btn primary" onclick="stAnswer('now')">Jetzt testen</button>
      <button class="btn" onclick="stAnswer('later')" title="nachts im Abgleich-Zeitfenster, wenn nichts los ist">Später testen</button>
      <button class="btn" onclick="stAnswer('ignore')" title="diesmal nicht – beim nächsten sensiblen Update wieder fragen">Ignorieren</button></div></div>`;
  if (stt && stt.job && stt.job.running) html += `<div class="banner row spread"><div><div class="phase"><div class="spinner"></div><b>Selbsttest läuft</b> <span class="small muted">${esc(stt.job.current || "")}</span></div></div></div>`;
  if (s.candidates.length) html += `<div class="banner row spread"><div><b>Bestehender DrivePool gefunden:</b> ${s.candidates.length} PoolPart-Ordner auf ${new Set(s.candidates.map((c) => c.uuid)).size} Platten.</div><button class="btn primary" onclick="openCreate(true)">Als Pool übernehmen</button></div>`;
  el.innerHTML = html;
}

// Belegung einer Platte: nur hier / mit Kopie / Versionen / Sonstiges / frei
const BD = [["single", "nur auf dieser Platte", "var(--seg-data)"], ["multi", "mit Kopie auf anderer Platte", "var(--ok)"],
  ["versions", "Versionen", "var(--warn)"], ["other", "Sonstiges", "var(--seg-other)"]];
function diskBar(m, u, col, w) {
  const b = m.breakdown;
  if (!b || !u || !u.total) return `<div class="bc-bar"><i style="width:${w}%;background:${col}"></i></div>`;
  const used = u.total - u.free;
  const v = { single: b.single, multi: b.multi, versions: b.versions, other: Math.max(0, used - b.single - b.multi - b.versions) };
  const tip = BD.map(([k, l]) => `${l}: ${fmtBytes(v[k])}`).join("\n") + `\nfrei: ${fmtBytes(u.free)}`;
  return `<div class="bc-bar seg" title="${esc(tip)}">${BD.map(([k, l, c]) => v[k] > 0 ? `<i style="width:${(100 * v[k] / u.total).toFixed(2)}%;background:${c}"></i>` : "").join("")}</div>`;
}
window.diskBarLegend = () => `<div class="bd-legend">${BD.map(([, l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join("")}<span><i style="background:var(--seg-free)"></i>frei</span></div>`;

// Statuskarte: ein Satz, der sagt, ob alles in Ordnung ist – Details darunter
function statusHero(s) {
  const r = state.rep || {}; const items = [];   // [Stufe, Text, Unterzeile]
  for (const p of s.pools) {
    const pct = p.space.total ? Math.round((100 * (p.space.total - p.space.free)) / p.space.total) : 0;
    if (!p.mounted) items.push([3, `Pool „${p.name}“ ist nicht eingehängt`, "Dateien sind gerade nicht erreichbar."]);
    else if (p.degraded) items.push([3, `Im Pool „${p.name}“ fehlt eine Platte`, "Dateien ohne Kopie sind nicht erreichbar – Platte prüfen oder ersetzen."]);
    for (const m of p.members) if (m.smart_state === "fehler") items.push([3, `Platte ${m.model || m.disk} meldet Fehler`, "SMART-Werte ansehen und Ersatz bereitlegen."]);
    else if (m.smart_state === "warnung") items.push([2, `Platte ${m.model || m.disk} zeigt Warnzeichen`, "SMART-Werte im Blick behalten."]);
    if (pct >= 95) items.push([2, `Pool „${p.name}“ ist fast voll (${pct} %)`, `Nur noch ${fmtBytes(p.space.free)} frei.`]);
    else if (pct >= 90) items.push([1, `Pool „${p.name}“ ist zu ${pct} % belegt`, `${fmtBytes(p.space.free)} frei.`]);
    if (p.dup.inconsistent) items.push([2, `${fmtNum(p.dup.inconsistent)} ${p.dup.inconsistent === 1 ? "Datei" : "Dateien"} mit abweichenden Kopien`, "Unter „Duplizierung“ lösen."]);
  }
  const st = state.selftest;
  if (st && st.last && st.last.ok === false) items.push([3, "Der letzte Selbsttest ist fehlgeschlagen", st.last.error || ""]);
  if (r.stats && r.stats.errors) items.push([1, `${fmtNum(r.stats.errors)} Fehler beim Duplizieren seit dem Start`, "Details im Duplizierungsdienst."]);
  const busy = r.job && r.job.running ? r.job : null;
  const scan = s.pools.find((p) => p.scan && p.scan.status === "läuft");
  items.sort((a, b) => b[0] - a[0]);
  let lvl, title, sub;
  if (items.length && items[0][0] >= 2) [lvl, title, sub] = items[0];
  else if (busy) { const pct = busy.total ? Math.round((100 * busy.done) / busy.total) : null; lvl = 0; title = `${busy.label} läuft${pct != null ? ` – ${pct} %` : ""}`; sub = busy.phase || "Läuft im Hintergrund, du kannst normal weiterarbeiten."; }
  else if (scan) { lvl = 0; title = `Pool „${scan.name}“ wird gescannt`; sub = `${fmtNum(scan.scan.files)} Dateien bisher`; }
  else if (items.length) [lvl, title, sub] = items[0];
  else {
    lvl = -1; title = "Alles in Ordnung";
    const c = r.config || {};
    sub = (r.last_full ? `Letzter Abgleich ${fmtTime(r.last_full)}` : "Noch kein vollständiger Abgleich") + ` · nächster nachts ${c.reconcile_from || "03:00"}–${c.reconcile_to || "06:00"} Uhr`;
  }
  const look = { "-1": ["ok", "shield"], 0: ["info", "sync"], 1: ["warn", "warn"], 2: ["warn", "warn"], 3: ["bad", "warn"] }[lvl];
  const more = items.filter((x) => x[1] !== title);
  return `<div class="card hero hero-${look[0]}"><div class="hero-ic">${bico(look[1], `var(--${look[0] === "info" ? "accent" : look[0]})`)}</div>
    <div class="grow"><div class="hero-t">${esc(title)}</div><div class="hero-s">${esc(sub || "")}</div>
    ${more.length ? `<ul class="hero-more">${more.slice(0, 4).map((x) => `<li class="l${x[0]}">${esc(x[1])}</li>`).join("")}</ul>` : ""}</div>
    ${busy ? `<button class="btn" onclick="act(()=>api('rep/cancel',{}),'Wird abgebrochen …')">Abbrechen</button>` : ""}</div>`;
}

function renderOverview() {
  const s = state.status; const el = $("#tab-overview");
  if (!s.pools.length) {
    el.innerHTML = `<div class="card empty">Noch kein Pool eingerichtet.<br><br><button class="btn primary" onclick="openCreate(${s.candidates.length > 0})">Pool anlegen</button></div>`;
    return;
  }
  const mq = s.mqtt || {};
  const integ = mq.connected ? `<div class="row small muted" style="margin:-6px 0 10px">🔗 In Home Assistant eingebunden über MQTT · ${fmtNum(mq.entities)} Entitäten
      <button class="btn" style="padding:2px 10px;font-size:12px" onclick="makeDashboard()">Dashboard in HA erzeugen</button></div>`
    : `<div class="small muted" style="margin:-6px 0 10px">🔗 ${esc(mq.error || "Verbinde mit Home Assistant …")}</div>`;
  { const hb = $("#hero-box"); if (hb) window.setHtml(hb, statusHero(s)); }
  window.setHtml(el, `<div class="row spread"><h2>Pools</h2><button class="btn" onclick="openCreate(false)">+ Pool</button></div>${integ}<div class="grid pools">` +
    s.pools.map((p) => {
      const sc = p.scan || {}; const running = sc.status === "läuft";
      const pct = p.space.total ? Math.round((100 * (p.space.total - p.space.free)) / p.space.total) : 0;
      const prog = running && sc.disks_total ? Math.round((100 * sc.disks_done) / sc.disks_total) : 0;
      const dupOk = p.files ? Math.round((100 * (p.files - (p.dup.under || 0))) / p.files) : 100;
      const members = p.members.map((m) => {
        const u = m.usage; const w = u && u.total ? Math.round((100 * (u.total - u.free)) / u.total) : 0;
        const col = !m.available ? "var(--bad)" : m.smart_state && m.smart_state !== "ok" ? "var(--warn)" : "var(--accent)";
        const dk = diskOf(m.uuid); const sm = dk && dk.smart && dk.smart.available ? dk.smart : null;
        const temp = sm && sm.temperature != null ? sm.temperature + " °C" : "";
        const sleeping = sm && sm.standby;
        const id = "pm-" + p.id + "-" + m.uuid;
        const kv = (k, v) => v == null || v === "" ? "" : `<div><span>${k}</span><span>${v}</span></div>`;
        const det = `<div class="bc-kv bc-kv2">${kv("Temperatur", temp)}${kv("Betriebsstunden", sm ? fmtNum(sm.power_on_hours) : "")}
            ${kv("Einschaltvorgänge", sm ? fmtNum(sm.power_cycles) : "")}${kv("Anläufe (Motor)", sm && sm.start_stop != null ? fmtNum(sm.start_stop) : "")}
            ${kv("Kopf-Parkvorgänge", sm && sm.load_cycles != null ? fmtNum(sm.load_cycles) : "")}${kv("Verschleiß", sm && sm.nvme ? (sm.nvme.percentage_used ?? "–") + " %" : "")}
            ${kv("Größe", u ? fmtBytes(u.total) : "")}${kv("Belegt", u ? fmtBytes(u.total - u.free) : "")}${kv("Frei", u ? fmtBytes(u.free) : "")}
            ${kv("Seriennummer", dk && dk.serial ? `<span class="mono">${esc(dk.serial)}</span>` : "")}${kv("Gerät", esc(m.disk || ""))}${kv("Bezeichnung", esc(m.label || ""))}</div>
          ${sm && sm.warnings && sm.warnings.length ? `<ul class="warnings">${sm.warnings.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
          ${dk && window.diskExtra ? window.diskExtra(dk) : ""}
          <div class="row" style="margin-top:8px;flex-wrap:wrap">${!m.available ? `<button class="btn primary" onclick='memberDialog(${js(p.id)}, ${js(m.uuid)}, ${js(m.model || m.label || m.uuid)})'>Ersetzen …</button>`
            : p.members.length > 1 ? `<button class="btn" onclick='removeMember(${js(p.id)}, ${js(m.uuid)}, ${js(m.model || m.label || m.uuid)})'>Aus Pool nehmen</button>` : ""}
            <button class="btn" onclick="switchTab('disks')">Zur Plattenseite</button></div>`;
        return `<details class="bc-diskd" data-fold="${esc(id)}" ${foldOpen[id] ? "open" : ""}><summary class="bc-disk">${bico("disk", col, true)}<div class="grow"><div class="ln"><b>${esc(m.model || m.disk || m.uuid)}</b>
            <span class="small muted" style="white-space:nowrap">${m.available ? (u ? fmtBytes(u.free) + " frei · " + w + " %" : "") : "fehlt"}</span></div>
            ${diskBar(m, u, col, w)}
            <div class="row small muted" style="margin-top:4px;gap:6px;flex-wrap:nowrap"><span>${esc(m.disk || "")}</span>${m.available && m.smart_state ? smartBadge({ available: true, state: m.smart_state }) : ""}
              ${temp ? `<span class="badge">🌡 ${temp}</span>` : ""}${sleeping ? '<span class="badge">schläft</span>' : ""}<span style="flex:1"></span><span class="bc-more">Details ▾</span></div></div></summary>
          <div class="bc-diskbody">${det}</div></details>`;
      }).join("");
      const sp = p.space; const t = sp.total || 1;
      const segs = [{ v: sp.pool_logical, color: "var(--seg-data)", label: "Daten" }, { v: sp.duplication_overhead, color: "var(--seg-dup)", label: "Duplikate" },
        { v: sp.other, color: "var(--seg-other)", label: "Sonstiges" }, { v: sp.free, color: "var(--seg-free)", label: "Frei" }];
      return `<div class="card pool-card">
        <div class="bc-head">${bico("pool")}<div class="grow"><h2>${esc(p.name)}</h2>
          <div class="bc-sub">${fmtBytes(p.space.total)} gesamt · ${p.members.length} Platten · Standard-Duplizierung ${p.default_target}×</div></div>
          <div class="row">${p.mounted ? (p.degraded ? '<span class="badge bad">Platte fehlt</span>' : p.dup.under ? '<span class="badge warn">nicht alles auf Soll</span>' : '<span class="badge ok">alles in Ordnung</span>') : '<span class="badge bad">nicht eingehängt</span>'}
          ${p.read_only ? '<span class="badge">nur lesen</span>' : ""}${p.adopted_drivepool ? '<span class="badge info">DrivePool</span>' : ""}</div></div>
        <div class="pool-cols"><div>
          <div class="bc-donut">${donut(segs.slice(0, 3).concat([{ v: sp.free, color: "transparent", label: "Frei" }]), 150, pct + " %", "belegt")}${chartLegend(segs, sp.total)}</div>
          <div class="bc-tiles">
            ${btile("folder", "#3d9df3", fmtNum(p.files), "Dateien")}
            ${btile("copy", p.dup.under ? "#e3a008" : "#2fb380", dupOk + " %", "Duplizierung auf Soll")}
            ${btile("warn", p.dup.inconsistent ? "#e3a008" : "#8e95a3", fmtNum(p.dup.inconsistent), "abweichende Kopien", p.dup.inconsistent ? "var(--warn)" : "")}
          </div>
          ${running ? `<div class="small muted" style="margin-top:8px">Scan läuft: ${fmtNum(sc.files)} Dateien (${fmtBytes(sc.bytes)}), Platte ${sc.disks_done + 1}/${sc.disks_total}</div><div class="progress"><div style="width:${prog}%"></div></div>` : ""}
          ${p.error ? `<ul class="warnings"><li>${esc(p.error)}</li></ul>` : ""}
          ${window.repPoolLine ? window.repPoolLine(p) : ""}
          ${window.cacheLine ? window.cacheLine(p) : ""}
          <div class="adv">${fold("pool-det-" + p.id, "Details", `<div class="stats" style="margin-top:0">
              <div class="stat"><b>${fmtNum(p.dup.c1)}</b><span>1× gespeichert</span></div>
              <div class="stat"><b>${fmtNum(p.dup.c2)}</b><span>2×</span></div>
              <div class="stat"><b>${fmtNum(p.dup.c3)}</b><span>3× und mehr</span></div>
              <div class="stat"><b style="color:${p.dup.under ? "var(--bad)" : "inherit"}">${fmtNum(p.dup.under)}</b><span>unter Soll</span></div>
              <div class="stat"><b style="color:${p.dup.inconsistent ? "var(--warn)" : "inherit"}">${fmtNum(p.dup.inconsistent)}</b><span>abweichende Kopien</span></div></div>
            <div class="small muted">${sc.status && !running ? `Letzter Scan: ${fmtTime(sc.finished)} – ${esc(sc.status)}${sc.error ? ": " + esc(sc.error) : ""}` : running ? "" : "Noch nicht gescannt"}</div>
            <div class="muted small mono" style="margin-top:6px">${esc(p.mountpoint)}</div>`)}</div>
        </div><div>
          <h3 style="margin-top:4px">Platten</h3>
          ${members}
          ${p.members.some((m) => m.breakdown) ? diskBarLegend() : ""}
          <div style="margin-top:8px"><button class="btn" onclick='memberDialog(${js(p.id)})'>+ Platte hinzufügen</button></div>
        </div></div>
        <div class="bc-actions">
          <button class="btn primary" onclick="openDup('${p.id}')">Duplizierung</button>
          <button class="btn" onclick="repJob('abgleich','${p.id}')" title="Soll-Duplizierung jetzt vollständig herstellen">Jetzt abgleichen</button>
          <button class="btn adv" onclick="repJob('balance','${p.id}')" title="Füllstände der Platten angleichen">Ausbalancieren</button>
          <span class="adv">${fold("pool-act-" + p.id, "Weitere Aktionen", `<div class="row" style="flex-wrap:wrap">
            <button class="btn" ${running ? "disabled" : ""} onclick="act(()=>api('pools/scan',{pool:'${p.id}'}),'Scan gestartet')">Neu scannen</button>
            <button class="btn" onclick="adopt('${p.id}')">Erkannte Duplizierung als Soll</button>
            ${p.mounted ? `<button class="btn" onclick="act(()=>api('pools/unmount',{pool:'${p.id}'}),'Ausgehängt')">Aushängen</button>`
              : `<button class="btn" onclick="act(()=>api('pools/mount',{pool:'${p.id}'}),'Eingehängt')">Einhängen</button>`}
            <button class="btn danger" onclick="delPool('${p.id}','${esc(p.name)}')">Entfernen</button></div>`)}</span>
        </div>
      </div>`;
    }).join("") + "</div>");
}

window.adopt = (pid) => {
  if (!confirm("Die aktuell erkannte Duplizierung (wie oft liegt jede Datei auf den Platten) wird als Soll-Einstellung pro Ordner übernommen. Bisherige Soll-Einstellungen dieses Pools werden ersetzt. Fortfahren?")) return;
  act(() => api("pools/adopt_targets", { pool: pid }), "Soll-Duplizierung übernommen");
};
window.delPool = (pid, name) => {
  if (!confirm(`Pool „${name}“ entfernen?\n\nEs werden KEINE Dateien gelöscht – nur die Pool-Einstellung und der Index. Die Dateien bleiben auf den Platten erhalten.`)) return;
  act(() => api("pools/delete", { pool: pid }), "Pool entfernt");
};

window.openCreate = async (adopt) => {
  await loadDisks();
  const cands = state.status.candidates;
  const used = new Set(state.status.pools.flatMap((p) => p.members.map((m) => m.uuid)));
  const empty = [];
  for (const d of state.disks) {
    if (d.system) continue;
    for (const p of d.partitions) if (p.mountpoint && !p.poolparts.length && !used.has(p.uuid)) empty.push({ d, p });
  }
  const ro = state.status.options.read_only;
  $("#dlg-body").innerHTML = `<h2>${adopt ? "DrivePool übernehmen" : "Neuen Pool anlegen"}</h2>
    <div class="field"><label>Name</label><input type="text" id="c-name" value="${adopt ? "DrivePool" : "Pool"}"></div>
    ${cands.length ? `<h3>Vorhandene DrivePool-Ordner</h3>` + cands.map((c, i) => `<label class="check"><input type="checkbox" data-c="${i}" ${adopt ? "checked" : ""}>
      <div><b>${esc(c.model || c.disk)}</b> <span class="muted small">${esc(c.disk)} ${esc(c.label)}</span><br>
      <span class="mono">${esc(c.poolpart)}</span><br><span class="muted small">${c.usage ? fmtBytes(c.usage.used) + " belegt von " + fmtBytes(c.usage.total) : ""}</span></div></label>`).join("") : ""}
    ${!adopt ? `<h3>Weitere Platten und Netzwerkfreigaben</h3>` + (empty.length ? empty.map(({ d, p }, i) => `<label class="check"><input type="checkbox" data-e="${i}">
      <div style="flex:1"><b>${d.network ? "🌐 " : ""}${esc(d.model || d.name)}</b> <span class="muted small">${esc(p.path)} · ${esc(p.fstype)} · ${fmtBytes(p.usage ? p.usage.total : p.size)}</span>
      <div style="margin-top:6px"><select data-m="${i}" onclick="event.stopPropagation()">
        <option value="pp" ${ro ? "disabled" : d.network ? "" : "selected"}>Eigenen PoolPart-Ordner anlegen${ro ? " (nur mit Schreibzugriff)" : ""}</option>
        <option value="direct" ${ro || d.network ? "selected" : ""}>Vorhandenen Inhalt direkt einbinden</option></select></div>
      <span class="muted small">PoolPart-Ordner: Pool-Dateien bleiben getrennt von anderen Daten. Direkt: alle Dateien der ${d.network ? "Freigabe" : "Platte"} erscheinen im Pool (z. B. externes NAS).</span></div></label>`).join("")
      : '<div class="muted small">Keine weiteren eingehängten Platten oder Freigaben.</div>') : ""}
    <div class="field"><label>Standard-Duplizierung</label><select id="c-def"><option value="1">1× (keine)</option><option value="2">2×</option><option value="3">3×</option></select>
    <span class="muted small">Gilt für alle Ordner ohne eigene Einstellung. Bei DrivePool-Übernahme danach „Erkannte Duplizierung als Soll“ nutzen.</span></div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" value="cancel">Abbrechen</button><button class="btn primary" id="c-ok" value="ok">Anlegen</button></div>`;
  $("#c-ok").onclick = (ev) => {
    ev.preventDefault();
    const members = [...document.querySelectorAll("[data-c]:checked")].map((x) => ({ uuid: cands[x.dataset.c].uuid, poolpart: cands[x.dataset.c].poolpart }))
      .concat([...document.querySelectorAll("[data-e]:checked")].map((x) => ({ uuid: empty[x.dataset.e].p.uuid,
        poolpart: document.querySelector(`[data-m="${x.dataset.e}"]`).value === "direct" ? "." : "" })));
    $("#dlg").close();
    act(() => api("pools/create", { name: $("#c-name").value, members, default_target: +$("#c-def").value, adopt }), "Pool angelegt – Scan läuft");
  };
  $("#dlg").showModal();
};

// ---------------------------------------------------------------- Platten
const POWER_LABEL = { always: "Immer an (Dauerbetrieb)", vendor: "Herstellervorgabe", spindown: "Abschalten" };
function powerSelect(d) {
  const p = d.power || {}; const def = state.status.options;
  const defLabel = def.power_default === "spindown" ? `Abschalten nach ${def.spindown_minutes} min` : POWER_LABEL[def.power_default];
  const cur = p.inherited ? "default" : p.mode === "spindown" ? "spindown:" + p.minutes : p.mode;
  const opts = [["default", `Standard (${defLabel})`], ["always", POWER_LABEL.always], ["vendor", POWER_LABEL.vendor],
    ...[30, 60, 120, 180, 300].map((m) => ["spindown:" + m, `Abschalten nach ${m >= 60 ? m / 60 + " h" : m + " min"}`])];
  if (cur.startsWith("spindown:") && !opts.some((o) => o[0] === cur)) opts.push([cur, `Abschalten nach ${p.minutes} min`]);
  return `<div class="row spread" style="margin-top:10px"><span class="small muted">Energie</span>
    <select onchange='setPower(${js(p.key)}, this.value)'>${opts.map(([v, l]) => `<option value="${v}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>
    ${p.mode === "always" ? '<div class="muted small">Kein Standby, Kopfparken aus, Platte wird alle 3 min kurz gelesen.</div>' : ""}
    ${p.error ? `<div class="muted small">Hinweis: ${esc(p.error)}${p.mode === "always" ? " – Wachhalten durch Lesen ist aktiv." : ""}</div>` : ""}`;
}
window.setPower = (key, v) => {
  const [mode, minutes] = v.split(":");
  act(() => api("disks/power", { key, mode, minutes: minutes ? +minutes : undefined }), "Energieeinstellung gespeichert");
};
async function loadDisks() { state.disks = await api("disks"); }
function netCard(d) {
  const p = d.partitions[0]; const s = d.share; const u = p.usage;
  return `<div class="card"><div class="row spread"><b>🌐 ${esc(s.name)}</b><div class="row">
      <span class="badge info">${s.kind.toUpperCase()}</span>${p.mountpoint ? '<span class="badge ok">verbunden</span>' : '<span class="badge bad">getrennt</span>'}</div></div>
    <div class="muted small mono">${esc(d.path)}${s.username ? " · " + esc(s.username) : " · Gast"}</div>
    ${u ? `<div class="chartrow" style="margin:8px 0">${diskDonut(u, 76)}${chartLegend([{ v: u.total - u.free, color: "var(--seg-data)", label: "Belegt" }, { v: u.free, color: "var(--seg-free)", label: "Frei" }], u.total)}</div>` : ""}
    <div class="row" style="margin-top:6px">${p.pool ? `<span class="badge info">Pool ${esc(p.pool)}</span>` : ""}${p.poolparts.length && !p.pool ? '<span class="badge dup">DrivePool</span>' : ""}
      ${p.poolparts.map((x) => `<span class="mono small muted">${esc(x)}</span>`).join(" ")}</div>
    ${p.error ? `<ul class="warnings"><li>${esc(p.error)}</li></ul>` : ""}
    <div class="row" style="margin-top:10px">
      ${p.mountpoint ? `<button class="btn" onclick="act(()=>api('disks/unmount',{uuid:'${p.uuid}'}),'Getrennt')">Trennen</button>`
        : `<button class="btn primary" onclick="act(()=>api('disks/mount',{uuid:'${p.uuid}'}),'Verbunden')">Verbinden</button>`}
      <button class="btn" onclick='openNetShare(${js(s.id)})' ${p.mountpoint ? 'disabled title="Zum Bearbeiten zuerst trennen"' : ""}>Bearbeiten</button>
      <button class="btn danger" onclick='removeNetShare(${js(s.id)}, ${js(s.name)})'>Entfernen</button></div>
  </div>`;
}
window.removeNetShare = (id, name) => {
  if (!confirm(`Netzwerkfreigabe „${name}“ entfernen?\n\nAuf dem Server wird nichts gelöscht.`)) return;
  act(() => api("net/remove", { id }), "Freigabe entfernt");
};
window.openNetShare = (id) => {
  const s = id ? (state.disks.find((d) => d.network && d.share.id === id) || {}).share : null;
  const v = s || { kind: "smb", automount: true };
  $("#dlg-body").innerHTML = `<h2>${s ? "Netzwerkfreigabe bearbeiten" : "Netzwerkfreigabe hinzufügen"}</h2>
    <div class="field"><label>Typ</label><div class="seg" id="ns-kind">
      <button type="button" data-k="smb" class="${v.kind === "smb" ? "active" : ""}">SMB / Windows / NAS</button>
      <button type="button" data-k="nfs" class="${v.kind === "nfs" ? "active" : ""}">NFS</button></div></div>
    <div class="settings-grid">
      <div class="field"><label>Name</label><input type="text" id="ns-name" value="${esc(v.name || "")}" placeholder="z. B. Synology Filme"></div>
      <div class="field"><label>Server (Name oder IP)</label><input type="text" id="ns-server" value="${esc(v.server || "")}" placeholder="192.168.1.20"></div>
      <div class="field"><label id="ns-share-l">${v.kind === "nfs" ? "Export-Pfad" : "Freigabe"}</label><input type="text" id="ns-share" value="${esc(v.share || "")}" placeholder="${v.kind === "nfs" ? "volume1/filme" : "Filme"}"></div>
    </div>
    <div class="settings-grid" id="ns-auth" ${v.kind === "nfs" ? "hidden" : ""}>
      <div class="field"><label>Benutzer <span class="muted small">(leer = Gast)</span></label><input type="text" id="ns-user" value="${esc(v.username || "")}" autocomplete="off"></div>
      <div class="field"><label>Passwort</label><input type="password" id="ns-pass" placeholder="${s ? "unverändert lassen" : ""}" autocomplete="new-password"
        style="font:inherit;padding:6px 8px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg)"></div>
      <div class="field"><label>Domäne <span class="muted small">(optional)</span></label><input type="text" id="ns-domain" value="${esc(v.domain || "")}"></div>
    </div>
    <div class="field"><label>Protokollversion</label><select id="ns-ver"></select></div>
    <label class="row small"><input type="checkbox" id="ns-auto" ${v.automount !== false ? "checked" : ""}> Beim Start automatisch verbinden</label>
    <p class="muted small">Die Freigabe wird ${state.status.options.read_only ? "<b>nur lesend</b> (read_only aktiv)" : "mit Schreibzugriff"} eingebunden. Das Passwort wird getrennt und nicht im sichtbaren Konfigurationsordner gespeichert.</p>
    <div class="row" style="justify-content:flex-end;margin-top:10px"><button type="button" class="btn" id="ns-cancel">Abbrechen</button>
      <button type="button" class="btn primary" id="ns-ok">${s ? "Speichern und verbinden" : "Hinzufügen und verbinden"}</button></div>`;
  let kind = v.kind;
  const vers = () => {
    const list = kind === "smb" ? [["", "Automatisch"], ["3.1.1", "SMB 3.1.1"], ["3.0", "SMB 3.0"], ["2.1", "SMB 2.1"], ["1.0", "SMB 1 (alt, unsicher)"]]
      : [["", "Automatisch"], ["4.2", "NFS 4.2"], ["4.1", "NFS 4.1"], ["4", "NFS 4"], ["3", "NFS 3"]];
    $("#ns-ver").innerHTML = list.map(([x, l]) => `<option value="${x}" ${x === (v.kind === kind ? v.version || "" : "") ? "selected" : ""}>${l}</option>`).join("");
  };
  vers();
  document.querySelectorAll("#ns-kind button").forEach((b) => (b.onclick = () => {
    kind = b.dataset.k;
    document.querySelectorAll("#ns-kind button").forEach((x) => x.classList.toggle("active", x === b));
    $("#ns-auth").hidden = kind === "nfs";
    $("#ns-share-l").textContent = kind === "nfs" ? "Export-Pfad" : "Freigabe";
    $("#ns-share").placeholder = kind === "nfs" ? "volume1/filme" : "Filme";
    vers();
  }));
  $("#ns-cancel").onclick = () => $("#dlg").close();
  $("#ns-ok").onclick = async () => {
    const body = { id: s ? s.id : undefined, kind, name: $("#ns-name").value, server: $("#ns-server").value, share: $("#ns-share").value,
      username: kind === "smb" ? $("#ns-user").value : "", password: kind === "smb" ? $("#ns-pass").value : "",
      domain: kind === "smb" ? $("#ns-domain").value : "", version: $("#ns-ver").value, automount: $("#ns-auto").checked };
    const btn = $("#ns-ok"); btn.disabled = true; btn.textContent = "Verbinde …";
    try { await api("net/save", body); $("#dlg").close(); toast("Netzwerkfreigabe verbunden"); }
    catch (e) { btn.disabled = false; btn.textContent = "Erneut versuchen"; toast("Fehler: " + e.message); if (e.message.startsWith("Gespeichert")) $("#dlg").close(); }
    refresh();
  };
  $("#dlg").showModal();
};

function renderDisks() {
  const el = $("#tab-disks");
  const nets = state.disks.filter((d) => d.network);
  const locals = state.disks.filter((d) => !d.network);
  el.innerHTML = (window.healthTop ? window.healthTop() : "") + `<div class="row spread"><h2>Netzwerkfreigaben</h2><button class="btn" onclick="openNetShare()">+ Netzwerkfreigabe</button></div>
    ${nets.length ? `<div class="grid">${nets.map(netCard).join("")}</div>` : '<div class="card muted small">Noch keine Netzwerkfreigabe eingebunden. Freigaben eines anderen NAS (SMB oder NFS) können wie eine Platte in einen Pool aufgenommen oder nach Duplikaten durchsucht werden.</div>'}
    <div class="row spread" style="margin-top:8px"><h2>Platten</h2><div class="row">
      <button class="btn" onclick="act(()=>api('smart/refresh',{}),'SMART aktualisiert')">SMART aktualisieren</button>
      <button class="btn" onclick="if(confirm('Auch schlafende Platten aufwecken?'))act(()=>api('smart/refresh',{wake:true}),'SMART aktualisiert')">inkl. schlafender</button></div></div>
    <div class="grid">` + locals.map((d) => {
      const s = d.smart;
      const ok = s && s.available;
      const main = d.partitions.filter((p) => p.usage).sort((x, y) => y.usage.total - x.usage.total)[0];
      const u = main && main.usage; const up = u && u.total ? Math.round((100 * (u.total - u.free)) / u.total) : null;
      const col = !ok ? "#8e95a3" : s.state === "fehler" ? "var(--bad)" : s.state === "warnung" ? "var(--warn)" : d.rotational ? "var(--accent)" : "#2fb3a1";
      const kv = (k, v) => v == null || v === "" ? "" : `<div><span>${k}</span><span>${v}</span></div>`;
      const values = ok ? `<div class="stats" style="margin-top:0"><div class="stat"><b>${s.temperature ?? "–"} °C</b><span>Temperatur</span></div>
          <div class="stat"><b>${fmtNum(s.power_on_hours)}</b><span>Betriebsstunden</span></div>
          ${s.nvme ? `<div class="stat"><b>${s.nvme.percentage_used ?? "–"} %</b><span>Verschleiß</span></div>` : ""}
          <div class="stat"><b>${fmtNum(s.power_cycles)}</b><span>Einschaltvorgänge</span></div>
          ${s.start_stop != null ? `<div class="stat"><b>${fmtNum(s.start_stop)}</b><span>Anläufe (Motor)</span></div>` : ""}
          ${s.load_cycles != null ? `<div class="stat"><b style="color:${s.load_cycles > 300000 ? "var(--bad)" : "inherit"}">${fmtNum(s.load_cycles)}</b><span>Kopf-Parkvorgänge</span></div>` : ""}</div>` : "";
      const parts = d.partitions.map((p) => `<div class="member"><div><b>${esc(p.label || p.name)}</b> <span class="muted small">${esc(p.fstype || "?")} · ${fmtBytes(p.size)}</span>
            ${p.pool ? `<span class="badge info">Pool ${esc(p.pool)}</span>` : ""}${p.poolparts.length && !p.pool ? '<span class="badge dup">DrivePool</span>' : ""}</div>
          <div>${d.system ? "" : p.mountpoint ? `<span class="badge ok">${p.mount_ro === false ? "rw" : "ro"}</span> <button class="btn" onclick="act(()=>api('disks/unmount',{uuid:'${p.uuid}'}),'Ausgehängt')">Aushängen</button>`
            : `<button class="btn" onclick="act(()=>api('disks/mount',{uuid:'${p.uuid}'}),'Eingehängt')">Einhängen</button>`}</div>
          <div class="muted small" style="grid-column:1/-1">${p.usage ? `<div class="chartrow" style="margin:6px 0">${diskDonut(p.usage, 76)}${chartLegend([{ v: p.usage.total - p.usage.free, color: "var(--seg-data)", label: "Belegt" }, { v: p.usage.free, color: "var(--seg-free)", label: "Frei" }], p.usage.total)}</div>` : ""}
            ${p.poolparts.map((x) => `<div class="mono">${esc(x)}</div>`).join("")}${p.error ? `<ul class="warnings"><li>${esc(p.error)}</li></ul>` : ""}
            ${!d.system && window.fsckLine ? window.fsckLine(d, p) : ""}</div></div>`).join("") || '<div class="muted small">Keine Partitionen</div>';
      const key = "disk-" + (d.serial || d.name);
      return `<div class="card">
        <div class="bc-head">${bico(d.rotational ? "disk" : "ssd", col)}<div class="grow"><h2 style="font-size:15px">${esc(d.model || d.name)}</h2>
          <div class="bc-sub">${esc(d.path)} · ${fmtBytes(d.size)} · ${d.rotational ? "HDD" : "SSD"}${d.transport ? " · " + esc(d.transport.toUpperCase()) : ""}</div></div>
          <div class="row">${d.system ? '<span class="badge info">System</span>' : ""}${smartBadge(s)}</div></div>
        <div class="bc-donut">${up != null ? donut([{ v: up, color: col }, { v: 100 - up, color: "transparent", label: "Frei" }], 104, up + " %", fmtBytes(u.total - u.free)) : ""}
          <div class="bc-kv">${kv("Temperatur", ok && s.temperature != null ? s.temperature + " °C" : null)}${kv("Betriebsstunden", ok ? fmtNum(s.power_on_hours) : null)}
            ${kv(s && s.nvme ? "Verschleiß" : "Kopf-Parkvorgänge", ok ? (s.nvme ? (s.nvme.percentage_used ?? "–") + " %" : s.load_cycles != null ? fmtNum(s.load_cycles) : null) : null)}
            ${kv("Frei", u ? fmtBytes(u.free) : null)}${kv("Seriennummer", d.serial ? `<span class="mono">${esc(d.serial)}</span>` : null)}</div></div>
        ${s && s.warnings && s.warnings.length ? `<ul class="warnings">${s.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
        ${s && !s.available ? `<div class="muted small" style="margin-top:8px">SMART nicht lesbar${s.reason ? ": " + esc(s.reason) : ""}. Unter Proxmox den SATA-Controller per PCIe durchreichen, nicht nur die einzelne Platte.</div>` : ""}
        ${window.diskExtra ? window.diskExtra(d) : ""}
        ${fold(key + "-vals", "Alle Werte", values + (s && s.attributes && s.attributes.length ? `<div class="table-wrap"><table class="small"><tr><th>ID</th><th>Attribut</th><th class="num">Wert</th><th class="num">Schwelle</th><th class="num">Rohwert</th></tr>
          ${s.attributes.map((a) => `<tr><td>${a.id}</td><td>${esc(a.name)}</td><td class="num">${a.value}</td><td class="num">${a.thresh}</td><td class="num">${fmtNum(a.raw)}</td></tr>`).join("")}</table></div>` : "") || '<div class="muted small">Keine SMART-Werte.</div>',
          false, ok ? `${fmtNum(s.power_on_hours)} h · ${s.start_stop != null ? fmtNum(s.start_stop) + " Anläufe" : fmtNum(s.power_cycles) + " Einschaltungen"}` : "")}
        ${d.system ? "" : fold(key + "-pow", "Energie und Tests", powerSelect(d) + (window.smartTestLine ? window.smartTestLine(d) : ""), false, d.power ? esc(d.power.inherited ? "Standard" : (d.power.mode === "spindown" ? `Abschalten nach ${d.power.minutes} min` : POWER_LABEL[d.power.mode] || "")) : "")}
        ${window.fmtLine ? window.fmtLine(d) : ""}
        ${fold(key + "-parts", "Partitionen", parts, false, d.partitions.length + "")}
      </div>`;
    }).join("") + "</div>";
}

// ---------------------------------------------------------------- Duplizierung
window.openDup = (pid) => { state.dup = { pool: pid, path: "", mode: "direct" }; switchTab("dup"); };
window.goDir = (path) => { const ch = path !== state.dup.path; state.dup.path = path; state.dup.mode = "direct"; if (ch) navPush(); renderDup(); };
window.setMode = (m) => { state.dup.mode = m; renderDup(); };
// Ein Knopf pro Ordner: geerbt (gestrichelt) oder fest (ausgefüllt).
// Tippen: geerbt N → N fest → N+1 … max → 1 … N-1 → geerbt. Rechtsklick / langes Drücken: Auswahlmenü.
window.dupBtn = (o) => {
  const eff = o.own ?? o.inh; const id = "db" + Math.random().toString(36).slice(2, 8);
  DUPB[id] = o; o.after = o.after || window._dupAfter;
  const tip = o.root ? "Standard für den ganzen Pool – tippen zum Ändern" : o.own == null ? `geerbt vom übergeordneten Ordner (${o.inh}×) – tippen zum Festlegen, Rechtsklick für Auswahl` : `fest auf ${o.own}× – tippen für nächsten Wert, Rechtsklick für Auswahl`;
  return `<button class="dupb ${o.own == null && !o.root ? "inh" : "fix"}" data-db="${id}" title="${tip}" onclick="event.stopPropagation();dupCycle('${id}')" oncontextmenu="event.preventDefault();event.stopPropagation();dupMenu('${id}',event)">${eff}×${o.own == null && !o.root ? '<small>geerbt</small>' : ""}</button>`;
};
const DUPB = {};
// Inhaltssuche je Ordner: geerbt → Gegenteil fest → gleich fest → geerbt (wie die Duplizierung vererbt)
const FTB = {};
window.ftBtn = (o) => {
  const eff = o.own ?? o.inh; const id = "ft" + Math.random().toString(36).slice(2, 8); FTB[id] = o;
  const tip = o.own == null ? `Inhaltssuche ${o.inh ? "an" : "aus"} – geerbt vom übergeordneten Ordner. Tippen zum Festlegen.`
    : `Inhaltssuche fest ${o.own ? "an" : "aus"} – tippen zum Ändern.`;
  return `<button class="dupb ftb ${eff ? "on" : "off"} ${o.own == null ? "inh" : "fix"}" title="${tip}" onclick="event.stopPropagation();ftCycle('${id}')">${eff ? "an" : "aus"}${o.own == null ? "<small>geerbt</small>" : ""}</button>`;
};
window.ftCycle = (id) => {
  const o = FTB[id]; if (!o) return;
  const next = o.own == null ? !o.inh : o.own === !o.inh ? o.inh : null;
  undoPush({ label: `Inhaltssuche „${o.path || "Pool"}“`, run: () => api("fulltext/folder", { pool: o.pool, path: o.path, value: o.own }) });
  act(() => api("fulltext/folder", { pool: o.pool, path: o.path, value: next }), next == null ? "Inhaltssuche: wie übergeordneter Ordner" : `Inhaltssuche ${next ? "an" : "aus"}`).then(() => (o.after || window._dupAfter || (() => {}))());
};
function dupSeq(o) {
  if (o.root) return Array.from({ length: o.max }, (_, i) => i + 1);
  const a = [o.inh]; for (let v = o.inh + 1; v <= o.max; v++) a.push(v); for (let v = 1; v < o.inh; v++) a.push(v);
  return a.concat([null]);
}
function dupApply(o, v) {
  const old = o.own ?? o.inh, neu = v ?? o.inh;
  if (neu < old) {
    const gb = o.bytes ? ` (ca. ${fmtBytes(o.bytes * (old - neu))})` : "";
    if (!confirm(`„${o.path || "Pool"}“ von ${old}× auf ${neu}× herabsetzen?\n\nÜberzählige Kopien${gb} werden beim Abgleich entfernt.`)) return;
  }
  if (o.root) return act(() => api("pools/default_target", { pool: o.pool, value: neu }), "Gespeichert").then(() => o.after && o.after());
  undoPush({ label: `Duplizierung „${o.path}“`, run: () => api("pools/target", { pool: o.pool, path: o.path, value: o.own == null ? "" : String(o.own) }) });
  act(() => api("pools/target", { pool: o.pool, path: o.path, value: v == null ? "" : String(v) }), "Soll-Duplizierung gespeichert").then(() => o.after && o.after());
}
window.dupCycle = (id) => {
  const o = DUPB[id]; if (!o) return;
  const seq = dupSeq(o);
  if (o.own == null && !o.root) return dupApply(o, seq[0]);
  dupApply(o, seq[(seq.indexOf(o.own) + 1) % seq.length]);
};
window.dupMenu = (id, ev) => {
  const o = DUPB[id]; if (!o) return;
  document.querySelectorAll(".dupm").forEach((x) => x.remove());
  const m = document.createElement("div"); m.className = "dupm";
  const opts = (o.root ? [] : [[null, `geerbt (${o.inh}×)`]]).concat(Array.from({ length: o.max }, (_, i) => [i + 1, `${i + 1}× fest`]));
  m.innerHTML = opts.map(([v, l]) => `<button class="${(o.own ?? null) === v ? "on" : ""}">${l}</button>`).join("");
  [...m.children].forEach((b, i) => b.onclick = (e) => { e.stopPropagation(); m.remove(); dupApply(o, opts[i][0]); });
  document.body.appendChild(m);
  const r = (ev.target.closest(".dupb") || ev.target).getBoundingClientRect();
  m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 8) + "px";
  m.style.top = (r.bottom + m.offsetHeight + 8 > innerHeight ? r.top - m.offsetHeight - 4 : r.bottom + 4) + "px";
  setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }), 0);
};
// langes Drücken (Handy) = Menü
document.addEventListener("touchstart", (e) => {
  const b = e.target.closest && e.target.closest(".dupb"); if (!b) return;
  b._lp = setTimeout(() => { b._lpDone = true; dupMenu(b.dataset.db, e); }, 550);
}, { passive: true });
document.addEventListener("touchend", (e) => {
  const b = e.target.closest && e.target.closest(".dupb"); if (!b) return;
  clearTimeout(b._lp); if (b._lpDone) { b._lpDone = false; e.preventDefault(); }
});
window.setTarget = (path, value) => act(() => api("pools/target", { pool: state.dup.pool, path, value }), "Soll-Duplizierung gespeichert");

async function renderDup() {
  const el = $("#tab-dup"); const pools = state.status.pools;
  if (!pools.length) { el.innerHTML = '<div class="card empty">Noch kein Pool vorhanden.</div>'; return; }
  if (!state.dup.pool || !pools.find((p) => p.id === state.dup.pool)) state.dup.pool = pools[0].id;
  const pool = pools.find((p) => p.id === state.dup.pool); const d = state.dup;
  let data, files;
  try {
    [data, files] = await Promise.all([api(`folders?pool=${encodeURIComponent(d.pool)}&path=${encodeURIComponent(d.path)}`),
      api(`files?pool=${encodeURIComponent(d.pool)}&path=${encodeURIComponent(d.path)}&mode=${d.mode}&limit=500`)]);
  } catch (e) { el.innerHTML = `<div class="card">Fehler: ${esc(e.message)}</div>`; return; }
  const f = data.folder; const n = data.members;
  const parts = d.path ? d.path.split("/") : [];
  const crumbs = [`<a onclick="goDir('')">${esc(pool.name)}</a>`].concat(parts.map((x, i) => `<a onclick='goDir(${js(parts.slice(0, i + 1).join("/"))})'>${esc(x)}</a>`)).join(" / ");
  const seg = (path, cur, inherited, isRoot, bytes) => dupBtn({ pool: d.pool, path, own: cur, inh: inherited, max: n, root: isRoot, bytes });
  const okPct = f && f.files ? Math.round((100 * (f.files - (f.under || 0))) / f.files) : 100;
  const rows = data.children.map((c) => `<div class="drow" onclick='goDir(${js(c.path)})'>
      <span class="dname">${bico("folder", "#e9b949", true)}<b>${esc(c.name)}</b></span>
      ${seg(c.path, c.target ?? null, data.effective ?? (f ? f.effective_target : pool.default_target), false, c.bytes)}
      ${ftBtn({ pool: d.pool, path: c.path, own: c.ft ?? null, inh: data.ft ? data.ft.effective : false })}
      ${c.pending ? `<span class="small muted" style="grid-column:span 5" title="Wird beim nächsten Abgleich erfasst – die Einstellung gilt trotzdem schon">noch nicht erfasst – beim nächsten Abgleich</span>`
        : `<span class="num">${fmtNum(c.files)}</span><span class="num">${fmtBytes(c.bytes)}</span>
      <span>${copiesBadge(c.min_c, c.max_c, c.files)}</span>
      <span class="num" style="color:${c.under ? "var(--bad)" : "var(--muted)"}">${fmtNum(c.under)}</span>
      <span class="num">${c.inconsistent ? `<span class="badge warn">${fmtNum(c.inconsistent)}</span>` : '<span class="muted">0</span>'}</span>`}</div>`).join("");
  el.innerHTML = (window.repCard ? window.repCard() : "") + `<div class="dup-wrap"><div class="card dup-main">
    <div class="row spread" style="gap:10px"><div class="row"><select onchange="openDup(this.value)">${pools.map((p) => `<option value="${p.id}" ${p.id === d.pool ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
      <div class="crumbs" style="margin:0">${crumbs}</div></div>
      <span class="small muted">Wie oft soll jeder Ordner gespeichert werden? Unterordner erben, solange sie nichts Eigenes haben.</span></div>
    ${data.children.length ? `<div class="drow dhead"><span>Ordner</span><span>Soll</span><span title="Inhalt von Dokumenten durchsuchbar machen">Inhalt</span><span class="num">Dateien</span><span class="num">Größe</span><span>Ist</span><span class="num">unter Soll</span><span class="num">abweichend</span></div>${rows}`
      : '<div class="muted small" style="margin-top:12px">Keine Unterordner.</div>'}
  </div>
  <div class="card dup-side">
    <div class="bc-head">${bico(d.path ? "folder" : "pool", d.path ? "#e9b949" : "var(--accent)")}<div class="grow"><h2 style="font-size:15px">${esc(d.path ? parts[parts.length - 1] : pool.name)}</h2>
      <div class="bc-sub">${esc(pool.name)}${d.path ? " › " + esc(parts.join(" › ")) : " · ganzer Pool"}</div></div></div>
    ${f ? `<div class="bc-donut">${donut([{ v: okPct, color: f.under ? "var(--warn)" : "var(--ok)" }, { v: 100 - okPct, color: "transparent", label: "unter Soll" }], 110, okPct + " %", "auf Soll")}
      <div class="bc-kv"><div><span>Dateien</span><span>${fmtNum(f.files)}</span></div><div><span>Daten</span><span>${fmtBytes(f.bytes)}</span></div>
        <div><span>belegt inkl. Kopien</span><span>${fmtBytes(f.stored)}</span></div><div><span>Ist</span><span>${copiesBadge(f.min_c, f.max_c, f.files)}</span></div>
        <div><span>Soll</span><span>${f.effective_target}×</span></div><div><span>unter Soll</span><span style="color:${f.under ? "var(--bad)" : "inherit"}">${fmtNum(f.under)}</span></div>
        ${f.inconsistent != null ? `<div><span>abweichende Kopien</span><span>${fmtNum(f.inconsistent)}</span></div>` : ""}</div></div>`
      : '<div class="muted small" style="margin-top:10px">Keine Daten – Pool noch nicht gescannt?</div>'}
    <h3 style="margin-top:14px">Soll-Duplizierung ${d.path ? "dieses Ordners" : "(Standard für den Pool)"}</h3>
    ${seg(d.path, d.path ? ("own" in data ? data.own : (f ? f.target ?? null : null)) : pool.default_target, data.inherited ?? (f ? f.inherited_target : pool.default_target), !d.path)}
    <h3 style="margin-top:14px">Inhaltssuche ${d.path ? "dieses Ordners" : "(Standard für den Pool)"}</h3>
    <div class="row" style="gap:8px;align-items:center">${ftBtn({ pool: d.pool, path: d.path, own: data.ft ? data.ft.own : null, inh: data.ft ? data.ft.inherited : false })}
      <span class="small muted">Text in PDFs, Word, Excel, Mails … wird durchsuchbar (Dateimanager, Windows, KI). Unterordner erben.</span></div>
    <div class="bc-actions"><button class="btn primary" onclick="repJob('abgleich','${d.pool}')">Jetzt abgleichen</button>
      <button class="btn" onclick="document.querySelector('[data-fold=dup-files]').open=true;document.querySelector('[data-fold=dup-files]').scrollIntoView({behavior:'smooth'})">Dateien zeigen</button></div>
  </div></div>
  <div class="card adv">${fold("dup-files", "Dateien und Kopien je Platte", `<div class="pills">${[["direct", "Dateien hier"], ["under", "unter Soll"], ["single", "nur 1×"], ["multi", "dupliziert"], ["inconsistent", "abweichende Kopien"]]
    .map(([m, l]) => `<button class="${d.mode === m ? "active" : ""}" onclick="setMode('${m}')">${l}</button>`).join("")}</div>
    ${files.length ? `<div class="table-wrap"><table><tr><th>Datei</th><th class="num">Größe</th><th>Kopien</th><th>auf Platten</th></tr>
      ${files.map((x) => `<tr><td class="mono">${esc(d.mode === "direct" ? x.path.split("/").pop() : x.path)}</td><td class="num">${fmtBytes(x.size)}</td>
        <td><span class="badge ${x.copies > 1 ? "dup" : ""}">${x.copies}×</span>${x.target ? ` <span class="muted small">Soll ${x.target}×</span>` : ""}${x.consistent ? "" : ` <span class="badge warn">abweichend</span> <button class="btn" style="padding:1px 8px;font-size:12px" onclick='resolveDialog(${js(d.pool)}, ${js(x.path)})'>Lösen …</button>`}</td>
        <td class="small">${x.disks.split(",").map((u) => esc(diskName(u))).join("<br>")}</td></tr>`).join("")}</table></div>
      ${files.length >= 500 ? '<div class="muted small">Es werden die ersten 500 Einträge angezeigt.</div>' : ""}` : '<div class="muted small">Keine Dateien in dieser Ansicht.</div>'}`, false, files.length >= 500 ? "500+" : files.length + "")}
  </div>
  <div class="card" id="ft-card">${fold("ft-status", "Inhaltssuche – Status und Einstellungen", '<div class="ftbox"><div class="muted small">Lädt …</div></div>', false)}</div>`;
  ftStatus();
}
async function ftStatus() {
  const box = document.querySelector("#ft-card .ftbox"); if (!box) return;
  let s; try { s = await api("fulltext/status"); } catch (e) { box.innerHTML = `<div class="muted small">${esc(e.message)}</div>`; return; }
  const c = s.cfg;
  box.innerHTML = `<div class="bc-kv">
      <div><span>Durchsuchbare Dokumente</span><span>${fmtNum(s.docs || 0)}</span></div>
      <div><span>ohne Text (z. B. Scans)</span><span>${fmtNum(s.empty || 0)}</span></div>
      <div><span>noch zu lesen</span><span>${fmtNum(s.pending || 0)}${s.waiting_disks ? ` <span class="muted small">(${fmtNum(s.waiting_disks)} warten auf schlafende Platten)</span>` : ""}</span></div>
      <div><span>Größe des Suchindex</span><span>${fmtBytes(s.db_bytes || 0)}</span></div>
      <div><span>Ordner mit Inhaltssuche</span><span>${fmtNum(s.folders || 0)}</span></div>
      <div><span>Stand</span><span>${s.running ? "liest gerade" + (s.current ? ": " + esc(s.current.split("/").pop()) : "") : s.last ? fmtTime(s.last) : "–"}</span></div></div>
    <p class="small muted">Gelesen wird nur von laufenden Platten – schlafende werden nie geweckt. Größere Mengen (erster Aufbau) nur nachts
      zwischen <b>${esc(c.night_start)}</b> und <b>${esc(c.night_end)}</b>, tagsüber höchstens ${150} Dokumente am Stück. Keine Texterkennung für Scans (dafür Paperless).</p>
    <div class="row" style="gap:8px;flex-wrap:wrap">
      <button class="btn" onclick="act(()=>api('fulltext/start',{}),'Inhaltssuche wird jetzt aufgebaut').then(ftStatus)">Jetzt aufbauen</button>
      <label class="small">Dateien bis <input type="number" min="1" max="2000" value="${c.max_mb}" style="width:70px" onchange="act(()=>api('fulltext/config',{max_mb:+this.value}),'Gespeichert')"> MB</label>
      <label class="small">Nachts von <input type="time" value="${c.night_start}" onchange="act(()=>api('fulltext/config',{night_start:this.value}),'Gespeichert')"></label>
      <label class="small">bis <input type="time" value="${c.night_end}" onchange="act(()=>api('fulltext/config',{night_end:this.value}),'Gespeichert')"></label>
    </div>`;
}
window.ftStatus = ftStatus;

// ---------------------------------------------------------------- Ablauf
// Zurück/Vor (Browser, Maustasten, Alt+Pfeile) in ganz RAIDPool: jeder Reiterwechsel und jeder Ordner in der
// Duplizierung ist ein Schritt im Verlauf. Der Dateimanager hängt seine Ordnerschritte davor (window.fmPop).
const NAV = { restoring: false };
function navState() {
  const rp = { tab: state.tab };
  if (state.tab === "dup") rp.dup = { pool: state.dup.pool, path: state.dup.path };
  return state.tab === "files" ? { rp, rpfm: 1 } : { rp };
}
function navPush() {
  if (NAV.restoring || window.SOLO) return;
  try { history.pushState(navState(), ""); } catch (e) { /* egal */ }
}
window.addEventListener("popstate", (e) => {
  if (window.fmPop && window.fmPop(e.state)) return;   // Ordnerschritt im Dateimanager
  const s = e.state && e.state.rp; if (!s) return;
  NAV.restoring = true;
  try {
    if (s.dup) { state.dup.pool = s.dup.pool; state.dup.path = s.dup.path || ""; state.dup.mode = "direct"; }
    if (s.tab !== state.tab) {
      switchTab(s.tab);
      // in den Dateimanager zurück: den Ordner dieses Eintrags öffnen, sobald er bereit ist
      if (s.tab === "files" && e.state.fm) setTimeout(() => { if (window.fmPop) window.fmPop(e.state); }, 300);
    } else if (s.tab === "dup") renderDup();
  } finally { NAV.restoring = false; }
});
try { if (!window.SOLO && !(history.state && history.state.rp)) history.replaceState(navState(), ""); } catch (e) { /* egal */ }

// Windows-App: Verwaltung und Dateimanager sind zwei eigene Programme – „Dateien“ öffnet den Dateimanager
window.ADMINAPP = !!(window.chrome && window.chrome.webview) && new URLSearchParams(location.search).get("app") === "admin";
if (window.ADMINAPP) {
  document.documentElement.classList.add("adminapp");
  window.addEventListener("DOMContentLoaded", () => {
    window.fmOpenRoot = async (root, path = "") => window.chrome.webview.postMessage({ cmd: "files", root, path });
  });
}
function switchTab(tab) {
  if (window.ADMINAPP && tab === "files") {
    if (performance.now() < 3000) tab = "overview";   // zuletzt offene Seite beim Start: nicht gleich den Dateimanager aufmachen
    else { window.chrome.webview.postMessage({ cmd: "files" }); return; }
  }
  const changed = tab !== state.tab;
  state.tab = tab;
  if (changed) navPush();
  if (tab !== "dupes") $("#selbar").hidden = true;
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll("main > section").forEach((s) => (s.hidden = s.id !== "tab-" + tab && !(s.id === "hero-box" && tab === "overview")));
  if (window.liveTick) window.liveTick();
  refresh();
}
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => switchTab(b.dataset.tab)));

// HTML nur austauschen, wenn sich wirklich etwas geändert hat – verhindert Zucken und Springen beim Aktualisieren
window.setHtml = (el, html) => {
  if (el._html === html) return false;
  el._html = html; el.innerHTML = html; return true;
};

async function refresh() {
  if (window.SOLO) {   // nur Dateimanager: keine Pool-/Plattenabfragen (Nicht-Admins dürfen die auch nicht)
    try { await window.renderFiles(); } catch (e) { /* egal */ }
    clearTimeout(state.timer); state.timer = setTimeout(refresh, 30000); return;
  }
  try {
    state.status = await api("status");
    state.rep = await api("rep/status").catch(() => null);
    state.health = await api("health/status").catch(() => null);
    state.selftest = await api("selftest/status").catch(() => null);
    if (!state.guard || state.tab === "dup") state.guard = await api("guard").catch(() => null);
    if (!state.disks.length || state.tab === "disks" || (state.tab === "overview" && Date.now() - (state.disksAt || 0) > 60000)) { await loadDisks(); state.disksAt = Date.now(); }
    if (state.tab === "disks") state.disktest = await api("disktest/status").catch(() => null);
  } catch (e) { $("#banner").innerHTML = `<div class="banner warn">Keine Verbindung zum Add-on: ${esc(e.message)}</div>`; return; }
  renderBanner();
  { const hb = $("#hero-box"); if (hb) hb.hidden = state.tab !== "overview"; }
  if (state.tab === "overview") renderOverview();
  else if (state.tab === "disks") renderDisks();
  else if (state.tab === "dup") await renderDup();
  else if (state.tab === "shares") await window.renderShares();
  else if (state.tab === "raid") await window.renderRaid();
  else if (state.tab === "ha") await window.renderHa();
  else if (state.tab === "protect") await window.renderProtect();
  else if (state.tab === "files") await window.renderFiles();
  else if (state.tab === "xfer") window.renderXferPage();
  else if (state.tab === "sorter") await window.renderSorter(true);
  else await window.renderDupes();
  const scanning = (state.tab === "raid" && window.raidBusy && window.raidBusy()) || (state.health && state.health.check && state.health.check.running) || state.status.pools.some((p) => p.scan && p.scan.status === "läuft") || (state.selftest && state.selftest.job && state.selftest.job.running) || (state.rep && ((state.rep.job && state.rep.job.running) || state.rep.current || state.rep.queue)) || (state.tab === "dupes" && window.dupesRunning && window.dupesRunning()) || (state.tab === "sorter" && window.sorterRunning && window.sorterRunning()) || (state.tab === "protect" && window.protectBusy && window.protectBusy()) || (state.tab === "disks" && state.disktest && Object.values(state.disktest.running).some((t) => t.running));
  clearTimeout(state.timer);
  state.timer = setTimeout(refresh, scanning ? 3000 : 30000);
}
window.act = act; window.api = api;
if (window.SOLO) window.addEventListener("DOMContentLoaded", () => switchTab("files")); else refresh();

window.makeDashboard = () => {
  if (!confirm("Dashboard „RAIDPool“ in Home Assistant anlegen bzw. aktualisieren?\n\nEs enthält Tortendiagramme (apexcharts-card) und Bubble Cards für alle Pools und Platten. Eigene Änderungen an diesem Dashboard werden dabei überschrieben.")) return;
  act(async () => { const r = await api("ha/dashboard", {});
    toast(`Dashboard erzeugt: ${r.url}` + ((r.resources_added || []).length ? ` · Karten eingetragen: ${r.resources_added.join(", ")} – Seite in HA einmal neu laden (Strg+F5)` : "")); });
};
