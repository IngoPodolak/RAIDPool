// Designs von Rondo, Hintergründe und die Weitergabe des Designs an eingebettete Apps
import { $, set, ha, call, listen, bus, paper, paperUrl } from "./core.js";
import { malen } from "./malen.js";
export const DESIGNS = { frosted: "Frosted Glass", liquid: "Liquid Glass", frosted_light: "Frosted Hell", dark: "Dunkel", light: "Hell", oled: "OLED", mirror: "Smart Mirror" };
export const PAPERS = { aurora: "Polarlicht", dusk: "Dämmerung", fjord: "Fjord", dune: "Düne", sea: "Meer", green: "Hügel", snow: "Schnee", morning: "Morgen" };
const rng = (s) => () => { s |= 0; s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const PAL = {
  dusk: { sky: ["#1b2550", "#5b4a86", "#d9788a", "#ffc190"], l: ["#8d6a94", "#5f4f80", "#3a3965", "#1d2445", "#0e1429"], sun: "#ffe6bf", sx: 0.68, sy: 0.47, seed: 11 },
  fjord: { sky: ["#0c2238", "#1d5570", "#5fa3a8", "#d5dcc4"], l: ["#6a9ea6", "#3f7885", "#24586a", "#133c4e", "#08222f"], sun: "#fff3d0", sx: 0.88, sy: 0.24, seed: 5 },
  aurora: { sky: ["#050816", "#0b1a34", "#12374a", "#1c5a5b"], l: ["#143a48", "#0e2a3a", "#0a1e2d", "#071521", "#040c14"], seed: 23, au: 1 },
  morning: { sky: ["#a9cbe9", "#cfe0ee", "#f4e4dc", "#fbd9c4"], l: ["#c5cddd", "#a9b9cf", "#8ba3bf", "#6d8aab", "#547394"], sun: "#fff", sx: 0.62, sy: 0.4, seed: 31 },
  dune: { sky: ["#2b1b3d", "#7b3a55", "#e0774f", "#ffcf87"], l: ["#c4654c", "#a14a44", "#77343f", "#4c2235", "#291428"], sun: "#fff0c4", sx: 0.42, sy: 0.5, seed: 77, r: 0.36 },
  green: { sky: ["#7fb4d8", "#b7d8e4", "#e9f0dc"], l: ["#93b7a5", "#6b9d80", "#47805d", "#2c6043", "#173e2b"], sun: "#fff", sx: 0.75, sy: 0.25, seed: 54 },
  sea: { sky: ["#17406e", "#3f86b8", "#a6d6df", "#fdecc8"], l: ["#5fa4b8", "#3b86a3", "#25698a", "#154d6d", "#0b334d"], sun: "#fff", sx: 0.35, sy: 0.45, seed: 91, r: 0.3 },
  snow: { sky: ["#5d7da8", "#9db8d6", "#e6e9f2"], l: ["#d4deea", "#b3c4d9", "#8ba3c2", "#5f7ba1", "#35506f"], sun: "#fff", sx: 0.2, sy: 0.3, seed: 120 },
};
/** Gemalte Landschaft als SVG. Die Ebenen liegen einzeln, damit sie sich beim Öffnen gegeneinander bewegen können. */
export const land = (name, w = 1600, h = 1000) => { const p = PAL[name] || PAL.aurora, r = rng(p.seed), id = `l-${name}-${w}`, f = (x) => x.toFixed(1);
  const ridge = (b, a) => { let q = [(r() - 0.5) * a, (r() - 0.5) * a]; const g = p.r ?? 0.47; while (q.length < 200) { const n = []; for (let i = 0; i < q.length - 1; i++) n.push(q[i], (q[i] + q[i + 1]) / 2 + (r() - 0.5) * a); n.push(q.at(-1)); q = n; a *= g; } return q.map((y, i) => [(i * w * 1.1) / (q.length - 1) - w * 0.05, b + y]); };
  let s = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid slice"><defs><linearGradient id="${id}" x2="0" y2="1">${p.sky.map((c, i) => `<stop offset="${(i / (p.sky.length - 1)) * 0.72}" stop-color="${c}"/>`).join("")}</linearGradient>${p.sun ? `<radialGradient id="${id}s">${[[0, 0.95], [0.14, 0.8], [0.17, 0.32], [1, 0]].map(([o, a]) => `<stop offset="${o}" stop-color="${p.sun}" stop-opacity="${a}"/>`).join("")}</radialGradient>` : ""}<filter id="${id}b" x="-30%" y="-40%" width="160%" height="180%"><feGaussianBlur stdDeviation="${w / 34}"/></filter></defs><rect width="${w}" height="${h}" fill="url(#${id})"/>`;
  if (p.au) { for (let i = 0; i < 130; i++) s += `<circle cx="${f(r() * w)}" cy="${f(r() * h * 0.6)}" r="${f((r() * w) / 900 + 0.3)}" fill="#fff" opacity="${f(r() * 0.7 + 0.1)}"/>`;
    s += `<g class="au" filter="url(#${id}b)" fill="none" stroke-linecap="round"><path d="M${-w * 0.1} ${h * 0.42}C${w * 0.2} ${h * 0.05} ${w * 0.45} ${h * 0.5} ${w * 0.7} ${h * 0.2}S${w} ${h * 0.1} ${w * 1.1} ${h * 0.25}" stroke="#35e0a0" stroke-width="${h * 0.12}" opacity=".55"/><path d="M${w * 0.05} ${h * 0.5}C${w * 0.3} ${h * 0.2} ${w * 0.55} ${h * 0.55} ${w * 1.05} ${h * 0.3}" stroke="#4fa8ff" stroke-width="${h * 0.08}" opacity=".4"/><path d="M${w * 0.3} ${h * 0.12}C${w * 0.5} ${h * 0.3} ${w * 0.7} ${h * 0.02} ${w * 0.95} ${h * 0.14}" stroke="#a06bff" stroke-width="${h * 0.07}" opacity=".42"/></g>`; }
  else s += `<circle cx="${w * p.sx}" cy="${h * p.sy}" r="${h * 0.42}" fill="url(#${id}s)"/>`;
  p.l.forEach((c, i) => { const b = h * (0.56 + i * 0.095), q = ridge(b, h * (0.24 - i * 0.025)), t = Math.min(...q.map((x) => x[1]));
    s += `<defs><linearGradient id="${id}${i}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="${f(t)}" y2="${f(b + h * 0.2)}"><stop stop-color="${c}"/><stop offset="1" stop-color="${p.l[i === 4 ? 4 : Math.max(0, i - 1)]}"/></linearGradient></defs><path class="r" style="--k:${i}" d="M${-w * 0.05} ${h * 1.12}L${q.map((x) => f(x[0]) + " " + f(x[1])).join("L")}L${w * 1.05} ${h * 1.12}Z" fill="url(#${id}${i})"/>`; });
  return s + "</svg>"; };
export const bright = () => ["light", "frosted_light"].includes(set.design);
export const plain = () => ["oled", "mirror", "dark", "light"].includes(set.design);
// ---------- Hintergrund: einmal fertig gerechnet, scharf und unscharf. Danach muss beim Bewegen nichts mehr neu gemalt werden.
let shown, turn = 0; const cache = new Map();
const pic = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
const blob = (c, q) => new Promise((ok) => c.toBlob((b) => ok(b), "image/jpeg", q));
/** Der Hintergrundprozess rechnet. Kann der Browser das nicht oder dauert es zu lange, rechnet die Seite selbst. */
let hand, jobs = new Map(), nr = 0; const helper = () => { if (hand !== undefined) return hand; try { if (!self.OffscreenCanvas || !self.createImageBitmap) throw 0; hand = new Worker("/js/malen.js", { type: "module" }); hand.onmessage = ({ data: d }) => { const j = jobs.get(d.n); jobs.delete(d.n); j?.(d.r || null); }; hand.onerror = () => { hand = null; for (const j of jobs.values()) j(null); jobs.clear(); }; } catch { hand = null; } return hand; };
const compute = async (url, own, o) => { const w = helper(); if (w) { const n = ++nr, bild = own ? null : await createImageBitmap(await pic(url)), B = await new Promise((ok) => { jobs.set(n, ok); w.postMessage({ n, url: own ? new URL(url, location.href).href : "", bild, o }, bild ? [bild] : []); setTimeout(() => { jobs.delete(n); ok(null); }, 20000); }); if (B) return B; }
  return malen(await pic(url), o, (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h }), blob); };
const render = async (key, blur) => { const wide = innerWidth / innerHeight, id = [key, blur, set.back, Math.round(wide * 10)].join(); if (cache.has(id)) return cache.get(id);
  // Fertige Bilder vom letzten Mal: Das Rechnen dauert auf breiten Schirmen sonst bei jedem Öffnen
  const slot = "/x/bild/" + encodeURIComponent(["v2", id, innerWidth, Math.round(devicePixelRatio * 100)].join()) + "/"; let box; try { box = await caches.open("bild"); const l = await Promise.all(["sharp", "ice", "deep"].map((k) => box.match(slot + k))); if (l.every(Boolean)) { const b = await Promise.all(l.map((x) => x.blob())), r = Object.fromEntries(["sharp", "ice", "deep"].map((k, i) => [k, URL.createObjectURL(b[i])])); cache.set(id, r); return r; } } catch { /* geht nur mit https */ }
  const own = key.endsWith(".jpg"), W = Math.min(own ? 5120 : innerWidth > 2600 ? 3840 : 2560, Math.max(1280, Math.round(innerWidth * Math.min(2, devicePixelRatio)))), url = own ? paperUrl() : "data:image/svg+xml;charset=utf-8," + encodeURIComponent(land(key).replace("<svg ", '<svg width="1600" height="1000" '));
  const B = await compute(url, own, { W, wide, blur, back: set.back, inner: innerWidth }), r = Object.fromEntries(Object.entries(B).map(([k, b]) => [k, URL.createObjectURL(b)])); for (const old of [...cache.keys()].slice(0, -3)) { for (const u of Object.values(cache.get(old))) URL.revokeObjectURL(u); cache.delete(old); } cache.set(id, r);
  if (box) setTimeout(async () => { try { const old = await box.keys(); for (const x of old.slice(0, Math.max(0, old.length - 15))) await box.delete(x); for (const k of ["sharp", "ice", "deep"]) await box.put(slot + k, new Response(B[k])); } catch { /* Platz voll oder schon ersetzt */ } }, 2500);
  return r; };
/** Glasflächen zeigen den passenden Ausschnitt des unscharfen Bildes. Das ersetzt die teure Unschärfe des Browsers. */
/** Kräftigste Farbe des Hintergrundbilds, so aufgehellt, dass dunkle Schrift darauf lesbar bleibt. */
let hue = ""; const strong = (im) => { const c = document.createElement("canvas"); c.width = 48; c.height = 30; const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(im, 0, 0, 48, 30); const d = g.getImageData(0, 0, 48, 30).data, bin = Array.from({ length: 24 }, () => [0, 0, 0]); for (let i = 0; i < d.length; i += 4) { const r = d[i] / 255, G = d[i + 1] / 255, b = d[i + 2] / 255, hi = Math.max(r, G, b), lo = Math.min(r, G, b), k = hi - lo; if (k < 0.09 || hi < 0.16) continue; const h = (((hi === r ? (G - b) / k : hi === G ? 2 + (b - r) / k : 4 + (r - G) / k) * 60) + 360) % 360, s = k / hi, w = s * s * Math.sqrt(hi), q = bin[Math.floor(h / 15) % 24]; q[0] += w; q[1] += Math.cos((h * Math.PI) / 180) * w; q[2] += Math.sin((h * Math.PI) / 180) * w; }
  const q = bin.sort((a, b) => b[0] - a[0])[0]; if (q[0] < 6) return ""; const h = ((Math.atan2(q[2], q[1]) * 180) / Math.PI + 360) % 360; return `hsl(${Math.round(h)} 78% ${h > 215 && h < 290 ? 74 : h > 40 && h < 190 ? 58 : 67}%)`; };
const tint = (im) => { const H = document.documentElement; if (im) try { hue = strong(im); } catch { hue = ""; } H.style.setProperty("--acc", (set.accent === "bild" && !["dark", "light", "oled", "mirror"].includes(set.design) && hue) || "#5aa2ff"); dispatchEvent(new Event("farbe")); };
let due = 0; export const ice = () => { if (due) return; due = requestAnimationFrame(() => { due = 0; const l = [...document.querySelectorAll(".ice")].map((e) => [e, e.getBoundingClientRect()]); for (const [e, r] of l) { e.style.setProperty("--ix", -r.left.toFixed(1) + "px"); e.style.setProperty("--iy", -r.top.toFixed(1) + "px"); } }); };
let fades = 0;
export const paint = async (again, soft) => { const H = document.documentElement; H.dataset.d = set.design; H.dataset.icons = set.shape; H.dataset.move = set.move; H.dataset.speed = set.speed; tint(); H.classList.toggle("still", !set.anim || matchMedia("(prefers-reduced-motion:reduce)").matches);
  H.style.setProperty("--al", set.alpha / 100); $('meta[name="theme-color"]').content = bright() ? "#e9edf4" : "#0b0f18";
  const key = plain() ? "" : paper(), sig = [key, set.blur, set.back].join(); if (sig === shown && again !== true) return ice(); shown = sig; const n = ++turn, w = $("#wp"), wb = $("#wb");
  if (!key) { H.style.setProperty("--ice", "none"); w.innerHTML = wb.innerHTML = ""; return; }
  let r; try { r = await render(key, set.blur); } catch { if (key === "aurora") return; r = await render("aurora", set.blur).catch(() => null); if (!r) return; } if (n !== turn) return; if (window.rpFenster !== undefined) { const i = new Image(); i.src = r.ice; await i.decode().catch(() => {}); return tint(i); }   // ein echtes Fenster hat kein eigenes Hintergrundbild
  // Erst alles fertig laden, dann blenden Bild, Glasflächen und der Grund hinter Fenstern gemeinsam über. Sonst wird nichts angefasst
  const make = async (u) => { const i = new Image(); i.alt = ""; i.src = u; await i.decode().catch(() => {}); return i; }, [im, im2] = await Promise.all([make(r.sharp), make(r.deep), make(r.ice)]); if (n !== turn) return;
  const old = [...w.children], o2 = [...wb.children], e = document.createElement("div"), was = H.style.getPropertyValue("--ice"), calm = !old.length || again || H.classList.contains("still"), time = !old.length ? (window.__rp ? 1 : 800) : calm ? 400 : soft ? 2600 : 1500, ease = "cubic-bezier(.45,0,.25,1)"; e.append(im);
  clearTimeout(fades); if (!calm && !document.body.classList.contains("rpos") && was.startsWith("url") && !["dark", "light", "oled", "mirror"].includes(set.design)) { H.style.setProperty("--ice0", was); H.classList.add("bgf"); for (const x of document.querySelectorAll(".ice,.win")) x.animate([{ "--mx": "0%" }, { "--mx": "100%" }], { duration: time, easing: ease }); fades = setTimeout(() => H.classList.remove("bgf"), time); } else H.classList.remove("bgf");
  H.style.setProperty("--ice", `url("${r.ice}")`); tint(im); ice(); wb.append(im2); w.append(e); im2.animate([{ opacity: 0 }, { opacity: 1 }], { duration: time, easing: ease });
  if (!calm) im.animate([{ transform: "scale(1.045)" }, { transform: "none" }], { duration: time + 1400, easing: "cubic-bezier(.2,.6,.2,1)" });
  e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: time, easing: ease }).finished.then(() => { for (const x of [...old, ...o2]) x.remove(); }, () => {}); };
bus.addEventListener("set", () => paint()); bus.addEventListener("paper", () => paint(false, true));
let rs; addEventListener("resize", () => { ice(); clearTimeout(rs); rs = setTimeout(() => paint(true), 500); });

// Eingebettete Apps suchen im Fenster darüber nach Home Assistant, um dessen Design zu übernehmen. Hier bekommen sie das der Startseite.
const KEY = "hc_glass", watchers = new Set();
const mine = () => ({ value: { "*": { style: set.design, transparency: 100 - set.alpha, blur: set.blur, central: true, t: Date.now() } } });
class Bridge extends HTMLElement { get hass() { return { connection: { subscribeMessage: async (f, m) => { if (m?.key === KEY) { watchers.add(f); setTimeout(() => f(mine())); return () => watchers.delete(f); } return () => {}; } }, callWS: async (m) => (m?.key === KEY && /get/.test(m.type) ? mine() : null), user: ha.user || {} }; } }
customElements.define("home-assistant", Bridge);
let last = ""; bus.addEventListener("set", () => { const k = [set.design, set.alpha, set.blur].join(); if (k === last) return; const first = !last; last = k; for (const f of watchers) try { f(mine()); } catch { watchers.delete(f); }
  if (!first && set.sync && ha.ok) share(); });
/** Auf Wunsch dasselbe Design in allen Dashboards von Home Assistant setzen (zentrale Auswahl von Rondo). */
export const share = async () => { const old = (await call("frontend/get_user_data", { key: KEY }).catch(() => null))?.value || {}, v = mine().value["*"], n = { ...old }; for (const k of Object.keys(old)) n[k] = { ...old[k], ...v }; n["*"] = { ...old["*"], ...v }; await call("frontend/set_user_data", { key: KEY, value: n }); };
