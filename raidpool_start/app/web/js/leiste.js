// Rechtsklick in der Leiste: Meldungen, andocken, gruppieren, anheften. Dazu die Zahl am Symbol, wenn es etwas Neues gibt
import { $, esc, set, ha, allOf, bus, change, listen, service, ask, toast, emit } from "./core.js";
import { VIEWS, open, close, minimize, isOpen, isFixed, setFix, dockTo, shot, arrange, now } from "./shell.js";
import { facts } from "./server.js";
import { menu } from "./tube.js";
import { mail } from "./mail.js";
export const groups = () => set.groups || [];
let catalog = {}; export const setCatalog = (d) => { catalog = d; };
const nameOf = (id) => catalog[id]?.[1] || VIEWS[id]?.n || id, iconOf = (id) => catalog[id]?.[0] || VIEWS[id]?.i;

// ---------- Meldungen: Benachrichtigungen aus Home Assistant, Updates, Zustand der Pools
let P = {}, started = false; const cut = (t, n = 74) => (t.length > n ? t.slice(0, n - 1) + "…" : t), flat = (t) => String(t || "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[*_`#>]+/g, "").replace(/\s+/g, " ").trim();
const all = () => { if (!ha.me.in) return []; const o = Object.values(P).map((x) => ({ id: "n:" + x.notification_id + ":" + x.created_at, at: "house", t: flat(x.title) || flat(x.message) || "Meldung", s: x.message, n: x.notification_id }));
  for (const x of allOf("update")) if (x.s === "on" && !ha.ents[x.id]?.hb) o.push({ id: `u:${x.id}:${x.a.latest_version}`, at: "market", t: `${(x.a.title || x.a.friendly_name || x.id).replace(/ Update$/i, "")} ${x.a.latest_version || ""}`.trim(), s: "Update verfügbar" });
  for (const p of facts.pools || []) if (p.degraded || p.error || p.members.some((m) => ["warnung", "fehler"].includes(m.smart_state))) o.push({ id: `p:${p.id}:${p.degraded ? "d" : ""}${p.error ? "e" : ""}${p.members.map((m) => m.smart_state || "").join("")}`, at: "storage", t: `${p.name}: bitte prüfen`, s: "Speicher", bad: 1 });
  return o; };
const quiet = (id) => (set.mute || []).includes(id), seen = () => set.seen || [];
export const notes = (id) => all().filter((x) => (id === "home" || x.at === id) && !quiet(x.at));
export const badge = (id) => { if (id === "home") return ""; if (id === "mail") return mail.n && !quiet("mail") ? `<b class="bdg" aria-label="${mail.n} ungelesen">${mail.n > 99 ? "99+" : mail.n}</b>` : ""; const n = notes(id).filter((x) => !seen().includes(x.id)); return n.length ? `<b class="bdg ${n.some((x) => x.bad) ? "bad" : ""}" aria-label="${n.length} neu">${n.length > 9 ? "9+" : n.length}</b>` : ""; };
/** Gelesen gilt auf allen Geräten. Nur noch vorhandene Meldungen bleiben gemerkt. */
export const read = (id) => { const n = notes(id).filter((x) => !seen().includes(x.id)); if (!n.length) return; const live = new Set(all().map((x) => x.id)); change({ seen: [...seen().filter((x) => live.has(x) || x[0] === "p"), ...n.map((x) => x.id)].slice(-300) }); };
const show = async (x) => { read(x.at); if (!x.n) return open(x.at); if (await ask({ t: x.t, s: flat(x.s).slice(0, 900), ok: "Erledigt" })) await service("persistent_notification", "dismiss", undefined, { notification_id: x.n }); };
const hear = () => { if (started) return; started = true; let first = true; listen({ type: "persistent_notification/subscribe" }, (e) => { if (e.type === "removed") for (const k of Object.keys(e.notifications)) delete P[k]; else { if (e.type === "current") P = {}; const fresh = Object.entries(e.notifications).filter(([k]) => !P[k]); Object.assign(P, e.notifications); if (!first && e.type === "added" && !quiet("house")) for (const [, x] of fresh) toast(cut(flat(x.title) || flat(x.message))); } first = false; emit("notes"); }).catch(() => { started = false; }); };
bus.addEventListener("ready", () => { started = false; hear(); });

// ---------- Gruppen: mehrere Fenster, die zusammen aufgehen
const two = (a, b) => [{ id: a, mode: "snap", zone: [0, 0, 0.5, 1] }, { id: b, mode: "snap", zone: [0.5, 0, 0.5, 1] }];
const add = async (w) => { const ids = [...new Set(w.map((x) => x.id))], n = await ask({ t: "Gruppe anlegen", s: "Die Fenster öffnen sich dann gemeinsam an ihrem Platz.", input: ids.slice(0, 3).map(nameOf).join(" + "), ok: "Anlegen" }); if (n == null) return; change({ groups: [...groups(), { k: "g" + Date.now().toString(36), n: n || "Gruppe", w }] }); toast("Gruppe liegt in der Leiste"); };
const edit = (k, d) => change({ groups: d ? groups().map((g) => (g.k === k ? { ...g, ...d } : g)) : groups().filter((g) => g.k !== k) });
export const openGroup = (k) => { const g = groups().find((x) => x.k === k); if (!g) return; innerWidth < 860 ? open(g.w[0].id) : arrange(g.w.filter((x) => VIEWS[x.id])); };
export const groupIcon = (g, ic) => `<button class="di grp" data-a="gopen" data-k="${esc(g.k)}" aria-label="${esc(g.n)}" style="--a:#5a6274;--z:#363c4a"><i>${g.w.slice(0, 4).map((x) => { const d = catalog[x.id] || []; return `<u style="--a:${d[2] || VIEWS[x.id]?.c || "#888"};--z:${d[3] || VIEWS[x.id]?.c || "#555"}">${ic(iconOf(x.id), 15)}</u>`; }).join("")}</i><em>${esc(g.n)}</em></button>`;

// ---------- Menü
const move = (id, d) => { const a = [...set.dock], i = a.indexOf(id), j = i + d; if (i < 0 || j < 0 || j >= a.length) return; [a[i], a[j]] = [a[j], a[i]]; change({ dock: a }); };
const at = (el, items) => { const r = el.getBoundingClientRect(); menu({ clientX: r.left + r.width / 2 - 130, clientY: 0 }, items); const m = $("#dmenu"); m.classList.add("dkm"); m.style.top = "auto"; m.style.bottom = innerHeight - $("#dock").getBoundingClientRect().top + 34 + "px"; };
const pickMate = (el, id) => at(el, Object.keys(catalog).filter((x) => x !== id && VIEWS[x]).map((x) => [esc(nameOf(x)), iconOf(x), () => { const w = two(id, x); arrange(w); return add(w); }]));
export const dockMenu = (el) => { const wide = innerWidth >= 860;
  if (el.dataset.k) { const g = groups().find((x) => x.k === el.dataset.k); if (!g) return; const i = groups().indexOf(g); return at(el, [["Öffnen", "view-split-vertical", () => openGroup(g.k)], "-", ...g.w.map((x) => [esc(nameOf(x.id)) + " einzeln öffnen", iconOf(x.id), () => open(x.id)]), "-", wide && shot().length > 1 && ["Jetzige Anordnung übernehmen", "content-save-outline", () => { edit(g.k, { w: shot() }); toast("Gruppe angepasst"); }], ["Umbenennen", "form-textbox", async () => { const n = await ask({ t: "Gruppe umbenennen", input: g.n, ok: "Speichern" }); if (n) edit(g.k, { n }); }], groups().length > 1 && i > 0 && ["Nach links", "arrow-left", () => { const a = [...groups()]; [a[i - 1], a[i]] = [a[i], a[i - 1]]; change({ groups: a }); }], ["Gruppe auflösen", "ungroup", () => edit(g.k)]]); }
  const id = el.dataset.go, N = notes(id), fresh = N.filter((x) => !seen().includes(x.id)), has = isOpen(id), S = shot(), i = set.dock.indexOf(id), can = !!catalog[id], src = ["mail", "house", "market", "storage"].includes(id);
  const list = N.slice(0, 5).map((x) => [`<b class="${fresh.includes(x) ? "nw" : ""}">${esc(cut(x.t, 60))}</b><small>${esc(cut(flat(x.s), 60))}</small>`, x.bad ? "alert-circle" : x.n ? "bell-outline" : "update", () => show(x)]);
  if (id === "home") return at(el, [...(list.length ? list : [["Keine neuen Meldungen", "bell-check-outline", () => {}]]), N.length > 5 && [`Noch ${N.length - 5} weitere im Marktplatz und bei Zuhause`, "", () => {}], fresh.length && ["Alle als gelesen", "check-all", () => read("home")], "-", wide && S.length > 1 && ["Offene Fenster gruppieren", "group", () => add(S)], ["Leiste einstellen", "dock-bottom", () => open("settings", null, { tab: "dock" })]]);
  at(el, [...list, list.length && fresh.length && ["Als gelesen", "check-all", () => read(id)], list.length && "-",
    has && now() === id ? ["Ablegen", "minus", () => minimize(id)] : ["Öffnen", iconOf(id) || "open-in-app", () => open(id)],
    ...(wide && VIEWS[id] ? [["Links andocken", "dock-left", () => dockTo(id, [0, 0, 0.5, 1])], ["Rechts andocken", "dock-right", () => dockTo(id, [0.5, 0, 0.5, 1])], ["Ganze Fläche", "dock-window", () => dockTo(id, "max")], VIEWS[id].fix && [isFixed(id) ? "Nicht mehr fixieren" : "Fixieren", isFixed(id) ? "pin-off" : "pin", () => setFix(id, !isFixed(id))], can && "-", can && ["Gruppieren mit …", "group", () => pickMate(el, id)], S.length > 1 && S.some((x) => x.id === id) && ["Offene Fenster gruppieren", "select-group", () => add(S)]] : []),
    can && "-", can && (i >= 0 ? ["Von der Leiste lösen", "bookmark-off-outline", () => change({ dock: set.dock.filter((x) => x !== id) })] : ["An die Leiste anheften", "bookmark-outline", () => change({ dock: [...set.dock, id] })]), i > 0 && ["Nach links", "arrow-left", () => move(id, -1)], i >= 0 && i < set.dock.length - 1 && ["Nach rechts", "arrow-right", () => move(id, 1)],
    src && [quiet(id) ? "Meldungen einschalten" : "Meldungen stummschalten", quiet(id) ? "bell-outline" : "bell-off-outline", () => change({ mute: quiet(id) ? set.mute.filter((x) => x !== id) : [...(set.mute || []), id] })],
    has && "-", has && ["Schließen", "close", () => close(id)]]); };
let hush = 0; const D = $("#dock"), hit = (e) => e.target.closest?.(".di");
D.addEventListener("contextmenu", (e) => { e.preventDefault(); const b = hit(e); if (b && ha.me.in && Date.now() > hush) { hush = Date.now() + 700; dockMenu(b); } });
// Langes Drücken auf dem Handy, auch dort, wo der Browser kein Rechtsklick-Ereignis schickt
let lp; D.addEventListener("pointerdown", (e) => { const b = e.pointerType === "touch" && hit(e); if (!b) return; const x = e.clientX, y = e.clientY; lp = setTimeout(() => { if (ha.me.in && Date.now() > hush) { hush = Date.now() + 700; dockMenu(b); } }, 520); const mv = (m) => { if (Math.hypot(m.clientX - x, m.clientY - y) > 9) stop(); }, stop = () => { clearTimeout(lp); D.removeEventListener("pointermove", mv); }; D.addEventListener("pointermove", mv); addEventListener("pointerup", stop, { once: true }); addEventListener("pointercancel", stop, { once: true }); });
D.addEventListener("click", (e) => { if (e.detail && Date.now() < hush && e.pointerType === "touch") { e.stopPropagation(); e.preventDefault(); } }, true);
