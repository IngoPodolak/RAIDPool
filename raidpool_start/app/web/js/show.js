// Diashow im Hintergrund: eigene Auswahl, ein Thema aus dem Internet oder ein Album. Der Takt kommt von der Uhr, darum zeigen alle Geräte dasselbe Bild.
import { $, LS, set, ha, bus, emit, change, showing, showKey, screenFormat, rp, q, toast } from "./core.js";
export const every = [[1, "1 Min."], [5, "5 Min."], [15, "15 Min."], [60, "1 Std."], [360, "6 Std."], [1440, "Täglich"]];
export const show = () => ({ on: false, src: "web", q: "", web: "wallhaven", every: 15, mix: true, l: [], ...set.shows?.[showKey()] });
export const setShow = (d) => { change({ shows: { ...set.shows, [showKey()]: { ...show(), ...d } } }); at = ""; if ("on" in d && !d.on) clear(); return tick(); };
const rnd = (s) => () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
/** Jede Runde neu gemischt, aber auf jedem Gerät gleich. Kein Bild kommt zweimal, bevor alle dran waren. */
export const pick = (n, slot, mix) => { const i = ((slot % n) + n) % n; if (!mix) return i; const a = [...Array(n).keys()], r = rnd(Math.floor(slot / n) * 7919 + n); for (let k = n - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [a[k], a[j]] = [a[j], a[k]]; } return a[i]; };
const lists = new Map();
const load = async (s) => { if (s.src === "own") return s.l; const k = [s.src, s.q, s.web, s.album, screenFormat()].join("|"), h = lists.get(k); if (h && Date.now() - h.t < 36e5) return h.l; let l = [];
  if (s.src === "web") { const got = await Promise.all([0, 1, 2].map((p) => fetch(`/x/photos?s=${s.web}&p=${p}&f=${encodeURIComponent(screenFormat())}&q=${encodeURIComponent(s.q)}`).then((r) => (r.ok ? r.json() : []), () => []))), seen = new Set(); l = got.flat().filter((x) => !seen.has(x.page) && seen.add(x.page)); }
  else if (s.album) { const all = (await rp("fm/list?" + q({ root: "immich", path: s.album }))).items.filter((x) => x.kind === "image" && x.imm).sort((a, b) => (a.taken || 0) - (b.taken || 0)), tall = innerHeight > innerWidth, fit = all.filter((x) => !x.w || !x.h || (tall ? x.h > x.w : x.w > x.h)); l = fit.length > 4 ? fit : all; }
  if (l.length) lists.set(k, { t: Date.now(), l }); return l; };
const blobOf = async (s, x) => { let r; if (s.src === "web") { const wide = screen.width * devicePixelRatio > 3840 || x.w / x.h > 2.05; r = await fetch("/x/photo", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: x.raw || (x.orig && wide) ? x.orig : x.full, raw: 1 }) }); }
  else r = await fetch(rp.url + "api/fm/" + (/\.(jpe?g|png|webp)$/i.test(x.name) ? "raw?" + q({ root: "immich", path: s.album + "/" + x.name }) : "immthumb?" + q({ id: x.imm, size: 1440 }))); if (!r.ok) throw new Error("Bild fehlt"); return r.blob(); };
const KEEP = "/x/shownow"; let at = "", busy = false, urls = [];
const clear = () => { const had = showing.x; showing.x = null; at = ""; LS.set("shownow", null); try { caches.delete("show"); } catch { /* geht nur mit https */ } if (had) emit("paper"); };
/** Nächstes Bild sofort zeigen. */
export const skip = () => { LS.set("showoff", LS.get("showoff", 0) + 1); return tick(); };
const probe = (u) => new Promise((ok, no) => { const i = new Image(); i.onload = ok; i.onerror = no; i.src = u; });
export const tick = async () => { if (ha.net && !ha.me.in) return void (showing.x && clear()); const s = show(); if (!s.on || !ha.me.in || document.hidden || busy || document.fullscreenElement || $(".win.cine")) return;
  const slot = Math.floor((Date.now() / 6e4 - new Date().getTimezoneOffset()) / s.every) + LS.get("showoff", 0), k = [slot, s.src, s.q, s.web, s.album, s.mix, s.l.length].join("|"); if (k === at) return; busy = true;
  try { const l = await load(s); if (!l.length) { at = k; if (s.src === "web" || (s.src === "album" && s.album)) toast("Für die Diashow gibt es dort keine Bilder", true); return; }
    for (let t = 0; t < Math.min(4, l.length); t++) { const x = l[pick(l.length, slot + t, s.mix)]; try { let n;
      if (s.src === "own") { if (x.p.endsWith(".jpg")) await probe("/x/bg/" + x.p); n = { p: x.p, c: x.c }; }
      else { const b = await blobOf(s, x), u = URL.createObjectURL(b); await probe(u); urls.push(u); while (urls.length > 3) URL.revokeObjectURL(urls.shift()); n = { p: (x.page || x.imm) + "#.jpg", u, c: s.src === "web" ? { t: x.t, by: x.by, lic: x.lic, page: x.page } : null }; try { await (await caches.open("show")).put(KEEP, new Response(b)); } catch { /* geht nur mit https */ } }
      if (!show().on) return; at = k; if (showing.x?.p === n.p) return; showing.x = n; LS.set("shownow", { ...n, u: n.u ? 1 : 0, f: showKey() }); emit("paper"); return; } catch { /* nächstes versuchen */ } } at = k; } catch { /* später noch einmal */ } finally { busy = false; } };
// Beim Start gleich mit dem letzten Bild beginnen, statt erst den festen Hintergrund zu zeigen
export const first = async () => { const n = LS.get("shownow", null); if (!n || !show().on || n.f !== showKey()) return; if (n.u) { try { const r = await (await caches.open("show")).match(KEEP); if (!r) return; n.u = URL.createObjectURL(await r.blob()); urls.push(n.u); } catch { return; } } showing.x = n; };
setInterval(tick, 10000); document.addEventListener("visibilitychange", () => tick()); bus.addEventListener("ready", () => setTimeout(tick, 1500));
