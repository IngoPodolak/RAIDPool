// Grundlagen: Symbole, Verbindung zu Home Assistant, Schnittstellen der Apps, Einstellungen
// Der Browser baut für jedes einzelne Datum und jede Zahl die Regeln der Sprache neu auf. Bei Tausenden Fotos steht die Seite dann sekundenlang. Hier merkt sie sich die Regeln.
const forms = new Map(), form = (K, l, o) => { const k = K.name + l + JSON.stringify(o ?? 0); let f = forms.get(k); if (!f) forms.set(k, (f = new K(l, o))); return f; };
const quick = (P, n, K, ok) => { const old = P[n]; P[n] = function (l, o) { return typeof l === "string" && ok(o) && !Number.isNaN(+this) ? form(K, l, o).format(this) : old.call(this, l, o); }; };
quick(Date.prototype, "toLocaleDateString", Intl.DateTimeFormat, (o) => !o || o.year || o.month || o.day || o.weekday); quick(Date.prototype, "toLocaleTimeString", Intl.DateTimeFormat, (o) => o?.hour || o?.minute); quick(Number.prototype, "toLocaleString", Intl.NumberFormat, () => true);
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const C = { or: "#ffb060", bl: "var(--acc)", he: "#ff8a3c", te: "#2fcfc0", gr: "#5fd08a", re: "#f0605e", vi: "#a98bff", cy: "#4fbdf5", pk: "#ff7eb0", ye: "#ffd45c", gy: "#8d919b" };
export const mix = (c, p) => `color-mix(in srgb,${c} ${p}%,transparent)`;
export const num = (v, d = 0) => (v == null || isNaN(v) ? "–" : Number(v).toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d }));
export const size = (b) => { if (b == null) return ""; const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; while (b >= 1000 && i < 4) { b /= 1000; i++; } return `${num(b, i > 1 && b < 100 ? 1 : 0)} ${u[i]}`; };
export const day = (t, o = { day: "numeric", month: "short", year: "numeric" }) => new Date(t * 1000).toLocaleDateString("de-DE", o);
export const ago = (t) => { const s = Date.now() / 1000 - t; return s < 90 ? "gerade eben" : s < 5400 ? `vor ${Math.round(s / 60)} Min.` : s < 86400 ? `vor ${Math.round(s / 3600)} Std.` : s < 172800 ? "gestern" : day(t); };
export const debounce = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };
const LS = { get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* voll oder gesperrt */ } } };
export { LS };

// ---------- Symbole: nur die gebrauchten werden geladen und im Browser gemerkt
const shapes = LS.get("icons", {}); let want = new Set(), wt;
const load = async () => { const n = [...want].slice(0, 200); want = new Set([...want].slice(200)); if (!n.length) return;
  try { const r = await fetch("/x/icons?n=" + n.join(",")); if (!r.ok) return; Object.assign(shapes, await r.json()); LS.set("icons", shapes); for (const p of $$("path[data-i]")) if (shapes[p.dataset.i]) { p.setAttribute("d", shapes[p.dataset.i]); p.removeAttribute("data-i"); } } catch { /* offline */ } if (want.size) load(); };
export const ic = (n, s = 22, c = "currentColor") => { n = String(n || "help-circle-outline").replace(/^mdi:/, "").replace(/[^a-z0-9-]/g, ""); const d = shapes[n]; if (d === undefined) { want.add(n); clearTimeout(wt); wt = setTimeout(load, 15); } return `<svg class="i" width="${s}" height="${s}" viewBox="0 0 24 24" aria-hidden="true"><path fill="${c}" ${d ? `d="${d}"` : `data-i="${n}"`}/></svg>`; };

// ---------- Bausteine im Rondo-Stil
const A = (o) => Object.entries(o || {}).map(([k, v]) => ` data-${k}="${esc(v)}"`).join("");
/** Runder Knopf. a: data-Attribute, darunter „a“ für die Aktion. */
export const rb = (i, o = {}) => `<${o.a ? "button" : "span"} class="rb ${o.cls || ""}" style="--s:${o.s || 42}px;${o.on ? `background:${o.on};color:#15161a;` : ""}${o.tint ? `background:${mix(o.tint, 25)};color:${o.tint};` : ""}" ${o.t ? `aria-label="${esc(o.t)}" title="${esc(o.t)}"` : ""}${A(o.a)}>${ic(i, Math.round((o.s || 42) * 0.52))}</${o.a ? "button" : "span"}>`;
/** Kachel. i Symbol, c Farbe, n Name, s Unterzeile, fill 0–100, r Wert rechts, sub Knöpfe (HTML), a Aktion beim Antippen, slide Regler. */
export const tile = (o) => `<div class="tile g ${o.a ? "tap" : ""} ${o.slide ? "sl" : ""} ${o.cls || ""}" ${o.a ? 'role="button" tabindex="0"' : ""}${A(o.a)} style="--c:${o.c || "var(--m)"};--p:${o.fill ?? 0}">${o.fill != null ? '<i class="fill"></i>' : ""}<span class="sy">${o.img ? `<img src="${esc(o.img)}" alt="" loading="lazy">` : ic(o.i, 22)}${o.bd ? `<em style="background:${o.bd[1]}">${ic(o.bd[0], 12)}</em>` : ""}</span><span class="tx"><b>${esc(o.n)}</b>${o.s ? `<small>${esc(o.s)}</small>` : ""}</span>${o.r != null ? `<strong>${esc(o.r)}</strong>` : ""}${o.sub ? `<span class="sub">${o.sub}</span>` : ""}</div>`;
export const sep = (i, t, r = "") => `<h3 class="sep">${i ? ic(i, 20) : ""}<span>${esc(t)}</span><i></i>${r ? `<small>${esc(r)}</small>` : ""}</h3>`;
export const chip = (t, o = {}) => `<${o.a ? "button" : "span"} class="chip ${o.on ? "on" : ""} ${o.g === false ? "" : "g"}" style="${o.on ? `background:${o.on};color:#15161a` : ""}"${A(o.a)}>${o.i ? ic(o.i, 18, o.ic || "currentColor") : ""}<span>${esc(t)}</span></${o.a ? "button" : "span"}>`;
export const empty = (i, t, s = "", b = "") => `<div class="empty">${ic(i, 54)}<b>${esc(t)}</b><p>${esc(s)}</p>${b}</div>`;
export const busy = () => '<div class="busy"><i></i><i></i><i></i></div>';
export const ring = (p, c, t, l) => { const u = 2 * Math.PI * 33; return `<div class="ring"><svg viewBox="0 0 74 74"><circle cx="37" cy="37" r="33"/><circle cx="37" cy="37" r="33" style="stroke:${c};stroke-dasharray:${(u * Math.max(0, Math.min(100, p || 0))) / 100} ${u}"/></svg><b>${esc(t)}</b><small>${esc(l)}</small></div>`; };
let gid = 0;
export const area = (v, c, max) => { v = v.filter((x) => x != null && !isNaN(x)); if (v.length < 2) return ""; const w = 300, h = 90, hi = max ?? (Math.max(...v) * 1.15 || 1), P = v.map((y, i) => [(i * w) / (v.length - 1), h - 3 - (y / hi) * (h - 6)]), id = "a" + gid++; let d = `M${P[0]}`; for (let i = 1; i < P.length; i++) { const m = (P[i - 1][0] + P[i][0]) / 2; d += `C${m} ${P[i - 1][1]} ${m} ${P[i][1]} ${P[i]}`; } return `<svg class="area" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".45"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs><path d="${d}L${w} ${h}L0 ${h}Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${c}" stroke-width="2.2" vector-effect="non-scaling-stroke"/></svg>`; };

// ---------- Meldungen und Nachfragen
export const toast = (t, bad) => { const e = document.createElement("div"); e.className = "toast g"; e.setAttribute("role", "status"); e.innerHTML = ic(bad ? "alert-circle" : "check-circle", 20, bad ? C.re : C.gr) + `<span>${esc(t)}</span>`; $("#toasts").append(e); setTimeout(() => { e.classList.add("out"); setTimeout(() => e.remove(), 300); }, bad ? 6000 : 3000); };
export const ask = (o) => new Promise((ok) => { const d = document.createElement("dialog"); d.className = "ask"; d.innerHTML = `<form method="dialog"><h2>${esc(o.t)}</h2>${o.s ? `<p>${esc(o.s)}</p>` : ""}${o.input != null ? `<input name="v" autocomplete="off" value="${esc(o.input)}">` : ""}${o.check ? `<label><input type="checkbox" name="c">${esc(o.check)}</label>` : ""}<div><button value="" class="chip g">Abbrechen</button><button value="ok" class="chip" style="background:${o.bad ? C.re : C.bl};color:#15161a">${esc(o.ok || "Ja")}</button></div></form>`; document.body.append(d);
  const f = $("form", d), go = $('button[value="ok"]', d); if (o.check) { go.disabled = true; f.c.onchange = () => { go.disabled = !f.c.checked; }; } if (o.input != null) f.v.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); go.click(); } };
  d.onclose = () => { const y = d.returnValue === "ok"; ok(o.input != null ? (y ? f.v.value.trim() : null) : y); d.remove(); }; d.showModal(); if (o.input != null) { f.v.focus(); const p = o.input.lastIndexOf("."); f.v.setSelectionRange(0, p > 0 ? p : o.input.length); } else $('button[value=""]', d).focus(); });

// ---------- Home Assistant
export const ha = { ok: false, states: {}, user: null, me: { in: false }, areas: [], floors: [], ents: {}, devs: {} };
/** Läuft die Seite in der Windows-App oder in RAIDPool OS, steht hier, was das Gerät selbst kann (siehe device.js). */
export const here = { on: !!window.rpDevice, ...window.rpDevice };
export const bus = new EventTarget(); export const emit = (n) => bus.dispatchEvent(new Event(n));
let sock, seq = 0, wait = new Map(), subs = new Map(), retry = 0;
export const call = (type, d = {}) => new Promise((ok, no) => { if (!ha.ok) return no(new Error("Keine Verbindung zu Home Assistant")); const id = ++seq; wait.set(id, [ok, no]); sock.send(JSON.stringify({ id, type, ...d })); });
export const listen = async (d, f) => { const id = ++seq; subs.set(id, f); await new Promise((ok, no) => { wait.set(id, [ok, no]); sock.send(JSON.stringify({ id, ...d })); }).catch((e) => { subs.delete(id); throw e; }); return () => { subs.delete(id); if (ha.ok) call("unsubscribe_events", { subscription: id }).catch(() => {}); }; };
export const service = (dom, s, id, data = {}) => call("call_service", { domain: dom, service: s, target: { entity_id: id }, service_data: data }).catch((e) => toast(e.message, true));
export const sup = (endpoint, method = "get", data, timeout = 30) => call("supervisor/api", { endpoint, method, ...(data ? { data } : {}), timeout });
// Welche Geräte es je Art gibt und welche Arten sich gerade geändert haben. Damit muss niemand für jede Kleinigkeit alle Geräte durchsehen
const kinds = new Map(), dirty = new Set(), kindOf = (id) => id.slice(0, id.indexOf("."));
export const allOf = (d) => [...(kinds.get(d) || [])].map((id) => ha.states[id]).filter(Boolean);
/** Hat sich seit der letzten Meldung etwas an einer dieser Arten getan? */
export const moved = (...d) => d.some((x) => ha.fresh?.has(x));
const merge = (e) => { const S = ha.states; for (const id of Object.keys(e.a || {})) { const k = kindOf(id); (kinds.get(k) || kinds.set(k, new Set()).get(k)).add(id); } for (const id of [...Object.keys(e.a || {}), ...Object.keys(e.c || {}), ...(e.r || [])]) dirty.add(kindOf(id));
  for (const [id, x] of Object.entries(e.a || {})) S[id] = { id, s: x.s, a: x.a || {}, lc: x.lc };
  for (const [id, x] of Object.entries(e.c || {})) { const o = S[id], p = x["+"] || {}, m = x["-"] || {}; if (!o) continue; S[id] = { ...o, s: p.s ?? o.s, a: { ...o.a, ...p.a }, lc: p.lc ?? o.lc }; for (const k of m.a || []) delete S[id].a[k]; }
  for (const id of e.r || []) { delete S[id]; kinds.get(kindOf(id))?.delete(id); } pulse(); };
let pt; const pulse = () => { if (!pt) pt = setTimeout(() => { pt = 0; ha.fresh = new Set(dirty); dirty.clear(); emit("states"); }, 350); };
export const connect = () => { if (sock && sock.readyState < 2) return; sock = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/x/ws`);
  sock.onmessage = async (m) => { for (const d of [JSON.parse(m.data)].flat()) {
    if (d.type === "ready") { ha.ok = true; retry = 0; seq = 0; init().catch((e) => console.warn(e)); }
    else if (d.type === "event") subs.get(d.id)?.(d.event);
    else if (d.type === "result") { const w = wait.get(d.id); wait.delete(d.id); if (w) d.success ? w[0](d.result) : w[1](new Error(d.error?.message || "Abgelehnt")); } } };
  sock.onclose = async () => { const was = ha.ok; ha.ok = false; for (const w of wait.values()) w[1](new Error("Verbindung getrennt")); wait.clear(); subs.clear(); if (was) emit("net"); setTimeout(check, Math.min(30000, 800 * 2 ** retry++)); }; };
const VERSION = "0.35.1";
/** Läuft auf dem Server schon eine neuere Fassung, lädt sich die Seite einmal frisch. */
const stale = async () => { const v = ha.me.version; if (!v || v === VERSION) return false; try { if (sessionStorage.getItem("neu") === v) return false; sessionStorage.setItem("neu", v); } catch { return false; } for (const k of await caches?.keys?.() || []) if (!/^(show|bild)$/.test(k)) await caches.delete(k); location.reload(); return true; };
/** Angemeldet? Erreichbar? */
export const check = async () => { try { const r = await fetch("/x/me"); if (!r.ok || r.headers.get("X-Offline")) throw 0; ha.me = await r.json(); ha.net = true; if (await stale()) return; LS.set("ha", ha.me.ha); if (ha.me.in) connect(); emit("net"); } catch { ha.net = false; emit("net"); setTimeout(check, 15000); } };
const init = async () => {
  await listen({ type: "subscribe_entities" }, merge);
  const [u, areas, floors, ents, devs, st] = await Promise.all([call("auth/current_user"), call("config/area_registry/list"), call("config/floor_registry/list").catch(() => []), call("config/entity_registry/list_for_display").catch(() => ({ entities: [] })), call("config/device_registry/list").catch(() => []), call("frontend/get_user_data", { key: "raidpool_start" }).catch(() => ({}))]);
  Object.assign(ha, { user: u, areas, floors, ents: Object.fromEntries(ents.entities.map((e) => [e.ei, e])), devs: Object.fromEntries(devs.map((d) => [d.id, d])) });
  LS.set("name", u.name); if (st?.value) { const was = JSON.stringify(set); Object.assign(set, st.value); if (JSON.stringify(set) !== was) { LS.set("set", set); emit("set"); } }
  emit("net"); emit("ready"); await apps(); };

// ---------- Apps: Adressen und Schnittstellen
export const app = { all: [], by: {}, done: false };
const OWN = { raidpool: /(^|_)raidpool$/, proxmox: /_proxmox_manager$/ };
const list = (r) => r?.addons || r?.apps || [];
/** Eine Schnittstelle, alte und neue Bezeichnung (addons/apps). */
export const supApps = async (rest = "", ...a) => { try { return await sup("/addons" + rest, ...a); } catch (e) { if (/not found|404|unknown/i.test(e.message)) return sup("/apps" + rest, ...a); throw e; } };
export const apps = async () => { try {
  if (ha.user?.is_admin) app.all = list(await supApps());
  else { const p = await call("get_panels"); app.all = Object.values(p).filter((x) => x.config?.ingress || x.config?.addon).map((x) => ({ slug: x.config.ingress || x.config.addon, name: x.title, state: "started", panel: x.url_path })); }
  app.all = app.all.filter((a) => !/raidpool_start$/.test(a.slug)); app.by = Object.fromEntries(app.all.map((a) => [a.slug, a])); for (const [k, re] of Object.entries(OWN)) app[k] = app.all.find((a) => re.test(a.slug) && a.state === "started")?.slug; } catch (e) { console.warn(e); } app.done = true; emit("apps"); };
const infos = {};
export const info = (slug) => (infos[slug] ??= supApps(`/${slug}/info`).catch((e) => { delete infos[slug]; throw e; }));
/** Adresse der Oberfläche einer App, wie sie auch in Home Assistant lautet. */
export const base = async (slug) => { const i = await info(slug); return i.ingress ? (i.ingress_url || i.ingress_entry + "/").replace(/\/?$/, "/") : null; };
const api = (k, head = {}) => { const f = async (path, body, o = {}) => { const mine = k === "raidpool" && here.on && !ha.ok; if (!mine && !app.done) await new Promise((r) => bus.addEventListener("apps", r, { once: true })); if (!mine && !app[k]) throw Object.assign(new Error(k === "raidpool" ? "RAIDPool läuft nicht" : "Der Proxmox Manager läuft nicht"), { missing: k }); f.url = mine ? here.base : await base(app[k]); const r = await fetch(f.url + "api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json", ...head }, body: JSON.stringify(body) } : { signal: o.signal }); const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || `Fehler ${r.status}`); return j; }; f.url = ""; return f; };
export const rp = api("raidpool"), pvm = api("proxmox", { "X-PVM": "1" });
export const q = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v != null && v !== "")).toString();

// ---------- Einstellungen: je Benutzer in Home Assistant, zusätzlich im Browser für den schnellen Start
export const set = Object.assign({ design: "frosted", paper: "aurora", alpha: 46, blur: 26, back: 50, shape: "rund", accent: "bild", move: "federnd", speed: "normal", anim: true, home: "minimal", house: "side", board: "", chips: ["ok", "pool", "windows", "lights", "weather"], google: true, sites: {}, known: [], sync: false, skip: "", dock: ["files", "photos", "media", "youtube", "house", "storage", "machines", "downloads", "apps", "market", "load"] }, LS.get("set", {}));
const push = debounce(() => { if (ha.ok) call("frontend/set_user_data", { key: "raidpool_start", value: { ...set } }).catch(() => {}); }, 700);
const ONLYPAPER = new Set(["paper", "papers", "credit", "shows"]);
/** Ein neuer Hintergrund meldet nur „paper“. Alles andere auf der Seite bleibt dabei stehen, wie es ist. */
export const change = (d) => { Object.assign(set, d); LS.set("set", set); emit(Object.keys(d).every((k) => ONLYPAPER.has(k)) ? "paper" : "set"); push(); if (window.webkit?.messageHandlers?.fenster) window.webkit.messageHandlers.fenster.postMessage(JSON.stringify({ token: window.__rp, all: { k: "set", d, paper: Object.keys(d).every((k) => ONLYPAPER.has(k)) } })); };
/** Bildschirmformat. Breite Schirme und Handys merken sich ihren eigenen Hintergrund, alle anderen teilen sich einen. */
export const screenFormat = () => { const r = screen.width / screen.height; return r >= 2.9 ? "32:9" : r >= 2.1 && Math.min(screen.width, screen.height) > 600 ? "21:9" : r < 0.8 ? "hoch" : ""; };
/** Läuft eine Diashow, bestimmt sie das Bild. */
export const showing = { x: null }, showKey = () => screenFormat() || "std";
export const paperUrl = () => showing.x?.u || "/x/bg/" + encodeURIComponent(paper());
/** Bilder, die der Server beim Aufräumen behalten soll. */
export const keepers = () => ({ "X-Keep": [...new Set([set.paper, ...Object.values(set.papers || {}).map((x) => x?.p), ...Object.values(set.shows || {}).flatMap((x) => (x.l || []).map((y) => y.p))])].filter((x) => x?.endsWith(".jpg")).join() });
export const paper = () => showing.x?.p || set.papers?.[screenFormat()]?.p || set.paper;
export const credit = () => { if (showing.x) return showing.x.c; const x = set.papers?.[screenFormat()]; return x ? x.c : set.credit; };
export const withPaper = (p, c = null) => { const f = screenFormat(), k = showKey(), s = set.shows?.[k]?.on ? { shows: { ...set.shows, [k]: { ...set.shows[k], on: false } } } : {}; showing.x = null; return f ? { ...s, papers: { ...set.papers, [f]: { p, c } } } : { ...s, paper: p, credit: c }; };

/** Federn als Kurve für alle Übergänge. Ruhig heißt: ohne Überschwingen. */
export const springy = (z = 0.74, w = 15, n = 30, T = 0.56) => { const l = []; for (let i = 0; i <= n; i++) { const t = (T * i) / n, d = w * Math.sqrt(Math.max(1e-6, 1 - z * z)); l.push(i === n ? 1 : +(z < 0.999 ? 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + ((z * w) / d) * Math.sin(d * t)) : 1 - Math.exp(-w * t) * (1 + w * t)).toFixed(4)); } return `linear(${l.join(",")})`; };
