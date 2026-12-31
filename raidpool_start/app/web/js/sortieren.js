// Leiste frei anordnen: Symbol greifen (Maus: ziehen, Finger: gedrückt halten) und an einen anderen Platz schieben.
// set.order merkt die Reihenfolge von Bereichen, Gruppen und auf RAIDPool OS auch Programmen. Umgestellt wird nur die Anzeige (CSS order),
// die Leiste selbst zeichnen home.js und os.js wie bisher.
import { $, $$, set, change, bus } from "./core.js";
const D = $("#dock"), HOLD = 330;
export const keyOf = (b) => (b.dataset.app ? "p:" + b.dataset.app : b.dataset.go ? b.dataset.go : b.dataset.k ? "g:" + b.dataset.k : "");
/** Beweglich ist alles außer der Startseite. */
const free = (b) => b.dataset.go !== "home" && !!keyOf(b);
const items = () => $$(".di", D).filter((b) => free(b) && b.getClientRects().length);   // manche stehen doppelt da, eines davon unsichtbar
/** Gemerkte Reihenfolge. Was darin fehlt, steht hinter seinem gewohnten Nachbarn. */
const line = (want) => { const now = items().map(keyOf), out = want.filter((k) => now.includes(k)); now.forEach((k, i) => { if (!out.includes(k)) out.splice(i ? out.indexOf(now[i - 1]) + 1 : 0, 0, k); }); return out; };
let hand = null;   // was gerade in der Hand liegt
const lay = (l) => { const by = new Map(l.map((k, i) => [k, i + 10])), H = $$("hr", D); let loose = false;
  for (const b of $$(".di", D)) { const o = b.dataset.go === "home" ? 0 : free(b) ? by.get(keyOf(b)) ?? 890 : ((loose = true), 901); b.style.order = o; }
  H.forEach((h, i) => { h.style.order = i ? 900 : 5; h.style.display = i && !(loose && i === H.length - 1) ? "none" : ""; }); D.dispatchEvent(new Event("neuordnung")); };
export const sortDock = () => { if (hand) return; if (set.order?.length) lay(line(set.order)); else for (const e of D.children) { e.style.order = ""; if (e.tagName === "HR") e.style.display = ""; } if (!set.order?.length) D.dispatchEvent(new Event("neuordnung")); };
/** Reihenfolge merken. Einträge, die nur ein anderes Gerät kennt (Programme eines Laptops), behalten ihren Platz. */
const keep = (l, more = {}) => { const old = set.order || [], once = (k) => /^p:w\d+$/.test(k), out = l.filter((k) => !once(k)); old.forEach((k, i) => { if (!out.includes(k) && k !== more.gone) out.splice(i ? out.indexOf(old[i - 1]) + 1 : 0, 0, k); }); const dock = (more.dock || set.dock).slice().sort((a, b) => out.indexOf(a) - out.indexOf(b)); delete more.gone; change({ ...more, order: out, dock }); };
export const moveBy = (key, d) => { const l = line(set.order || []), i = l.indexOf(key), j = i + d; if (i < 0 || j < 0 || j >= l.length) return; [l[i], l[j]] = [l[j], l[i]]; keep(l); };
export const canMove = (key, d) => { const l = line(set.order || []), i = l.indexOf(key); return i >= 0 && l[i + d] !== undefined; };
// RAIDPool OS meldet hier an, wie ein Programm dazukommt und wieder geht
let apps = null; export const dockApps = (x) => { apps = x; };

const rects = () => new Map([...D.children].map((e) => [e, e.getBoundingClientRect()]));
const glide = (f) => { const was = rects(); f(); if (document.documentElement.classList.contains("still")) return; for (const [e, r] of was) { if (e === hand?.el) continue; const n = e.getBoundingClientRect(), x = r.left - n.left; if (Math.abs(x) > 1) e.animate([{ transform: `translateX(${x}px)` }, { transform: "none" }], { duration: 230, easing: "cubic-bezier(.2,.9,.2,1)" }); } };
/** Symbol in die Hand nehmen. Kommt es aus einer Liste (add), öffnet sich in der Leiste ein Platz, sobald es darüber ist. */
const lift = (e, { el, key, face, add }) => { const box = (el || face).getBoundingClientRect(), g = document.createElement("div"), i = (el ? $("i", el) : face).cloneNode(true); g.className = "dghost"; g.append(i); g.style.cssText = `--a:${el?.style.getPropertyValue("--a") || ""};--z:${el?.style.getPropertyValue("--z") || ""}`; document.body.append(g);
  document.body.classList.add("dsort"); D.dispatchEvent(new PointerEvent("pointerleave")); hand = { el, key, g, add, l: line(set.order || []), from: box, over: !!el }; el?.classList.add("drag"); if (el) lay(hand.l); navigator.vibrate?.(12); follow(e); };
const slot = () => { const s = document.createElement("span"); s.className = "di drag dslot"; s.dataset.app = hand.key.slice(2); s.classList.add("ow", "op"); return s; };
const follow = (e) => { const h = hand, r = D.getBoundingClientRect(), x = e.clientX, y = e.clientY; h.g.style.transform = `translate(${x}px,${y}px)`; h.over = y > r.top - (h.el && !h.add ? 90 : 36) && x > r.left - 60 && x < r.right + 60; const goes = !h.over && !h.add && may(h.key); h.g.classList.toggle("away", goes);
  if (!h.over) { if (h.add && h.el) glide(() => { h.el.remove(); h.el = null; h.l = h.l.filter((k) => k !== h.key); lay(h.l); }); return; }
  if (!h.el) { h.el = slot(); h.l = [...h.l.filter((k) => k !== h.key), h.key]; glide(() => { D.append(h.el); lay(h.l); }); }
  const at = new Map(items().map((b) => [keyOf(b), b])), rest = h.l.filter((k) => k !== h.key && at.has(k)); let n = rest.findIndex((k) => { const q = home(at.get(k)); return x < q.left + q.width / 2; }); if (n < 0) n = rest.length; const l = [...rest.slice(0, n), h.key, ...rest.slice(n)]; if (l.join() !== h.l.join()) { h.l = l; glide(() => lay(l)); } };
/** Platz ohne die laufende Bewegung, sonst springen Nachbarn hin und her. */
const home = (b) => { const r = b.getBoundingClientRect(), m = new DOMMatrixReadOnly(getComputedStyle(b).transform); return { left: r.left - m.m41, width: r.width }; };
const may = (key) => (key.startsWith("p:") ? !!apps?.may(key.slice(2)) : set.dock.includes(key));
const drop = (e) => { const h = hand; if (!h) return; const ok = e?.type === "pointerup"; if (ok) follow(e); document.body.classList.remove("dsort"); hand = null; h.el?.classList.remove("drag"); if (h.add) h.el?.remove();
  const end = () => h.g.remove(); if (ok && !h.over && !h.add && may(h.key)) { h.g.animate([{ opacity: 1 }, { opacity: 0, scale: 0.5 }], { duration: 200, fill: "forwards" }).finished.then(end, end); if (h.key.startsWith("p:")) apps.remove(h.key.slice(2)); keep(h.l.filter((k) => k !== h.key), { gone: h.key, dock: set.dock.filter((k) => k !== h.key) }); return; }
  end(); if (ok && h.over) { if (h.add) h.add(); keep(h.l); } sortDock(); };
/** Für eine Leiste, die der Schreibtisch selbst zeichnet: neue Reihenfolge merken, Symbol herausnehmen. */
export const setLine = (l) => { keep(line(l)); sortDock(); }, canGo = (key) => may(key), takeOut = (key) => { if (!may(key)) return; const l = line(set.order || []).filter((k) => k !== key); if (key.startsWith("p:")) apps.remove(key.slice(2)); keep(l, { gone: key, dock: set.dock.filter((k) => k !== key) }); };
let held = null;
const stop = () => { clearTimeout(held?.t); held = null; };
/** Nach dem Drücken: mit der Maus genügt Ziehen, mit dem Finger erst gedrückt halten, damit die Leiste weiter rollt. */
export const grab = (e, o) => { if (e.button) return; stop(); const touch = e.pointerType === "touch", me = (held = { x: e.clientX, y: e.clientY, last: e, o, touch }); me.t = setTimeout(() => { if (held === me && (touch || o.el)) { me.up = true; lift(me.last, o); } }, HOLD); };
addEventListener("pointermove", (e) => { if (hand) { e.stopPropagation(); follow(e); return; } if (!held) return; held.last = e; if (Math.hypot(e.clientX - held.x, e.clientY - held.y) < 8) return; if (held.touch) return stop(); clearTimeout(held.t); held.up = true; lift(e, held.o); }, true);
let quiet = 0; const up = (e) => { const was = held; stop(); if (!hand) return; const still = was && Math.hypot(e.clientX - was.x, e.clientY - was.y) < 8; if (still && e.type === "pointerup") { const h = hand; hand = null; document.body.classList.remove("dsort"); h.g.remove(); h.el?.classList.remove("drag"); if (h.add) h.el?.remove(); sortDock(); if (was.touch) { quiet = Date.now() + 400; was.o.menu?.(); } return; } quiet = Date.now() + 400; drop(e); };
addEventListener("pointerup", up, true); addEventListener("pointercancel", up, true); addEventListener("blur", () => { stop(); drop(); });
addEventListener("click", (e) => { if (Date.now() < quiet) { quiet = 0; e.stopPropagation(); e.preventDefault(); } }, true);
addEventListener("contextmenu", (e) => { if (hand) { e.stopPropagation(); e.preventDefault(); } }, true);
addEventListener("touchmove", (e) => { if (hand) e.preventDefault(); }, { passive: false, capture: true });
D.addEventListener("dragstart", (e) => e.preventDefault());
/** Symbole in der Leiste. menu öffnet bei langem Druck ohne Bewegung das Menü. */
export const watchDock = (menu) => D.addEventListener("pointerdown", (e) => { const b = e.target.closest?.(".di"); if (!b) return; if (!free(b)) { if (e.pointerType === "touch") grabMenu(e, b, menu); return; } grab(e, { el: b, key: keyOf(b), menu: () => menu(b) }); });
const grabMenu = (e, b, menu) => { const x = e.clientX, y = e.clientY, t = setTimeout(() => { quiet = Date.now() + 700; menu(b); }, 520), off = (m) => { if (m.type === "pointermove" && Math.hypot(m.clientX - x, m.clientY - y) < 9) return; clearTimeout(t); for (const n of ["pointermove", "pointerup", "pointercancel"]) removeEventListener(n, off, true); }; for (const n of ["pointermove", "pointerup", "pointercancel"]) addEventListener(n, off, true); };
new MutationObserver(sortDock).observe(D, { childList: true }); bus.addEventListener("set", sortDock); sortDock();
