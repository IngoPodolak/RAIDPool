// Fenster und Übergänge: Der Hintergrund bleibt stehen und wächst, das Fenster entsteht aus dem angetippten Symbol.
import { $, $$, esc, ic, set, ha, bus, toast, rb, C, mix } from "./core.js";
const EASE = "cubic-bezier(.65,0,.35,1)", T = 450;
const still = () => document.documentElement.classList.contains("still");
const run = (el, k, o = {}) => { if (!el?.animate) return Promise.resolve(); const a = el.animate(k, { duration: still() ? 1 : T, easing: EASE, fill: "both", ...o, ...(still() ? { duration: 1, delay: 0 } : {}) }); return a.finished.then(() => { if (!o.keep) a.cancel(); }, () => {}); };
export { run };
export const VIEWS = {}; export const view = (id, v) => { VIEWS[id] = { id, ...v }; };
let cur = null, stop = null, turn = 0;
export const now = () => cur;
const win = () => $("#win"), shell = () => $("#shell"), body = () => $("#body");
const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, width: r.width, height: r.height }; };
const px = (r, rad) => ({ left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px", borderRadius: rad });
const radius = () => getComputedStyle(win()).borderTopLeftRadius;
/** Ausschnitt, der den Inhalt innerhalb der wachsenden Hülle hält. */
const cut = (r, z, rad) => `inset(${r.top - z.top}px ${z.left + z.width - r.left - r.width}px ${z.top + z.height - r.top - r.height}px ${r.left - z.left}px round ${rad}px)`;
const from = (id, el) => (el?.isConnected && el.getClientRects().length ? el : $(`#dock [data-go="${id}"]`) || $("#dock"));
/** Das Symbol fliegt vom Ausgangspunkt in den Kopf des Fensters. */
const fly = (v, a, b, back) => { const e = document.createElement("div"); e.className = "fly"; e.style.setProperty("--c", v.c); e.innerHTML = ic(v.i, 28); document.body.append(e); const s = (r, big) => ({ left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px", background: big ? `color-mix(in srgb,${v.c} 26%,#22252c)` : v.c, color: big ? v.c : "#fff" }), k = [s(a, false), s(b, true)]; return run(e, back ? k.reverse() : k, { keep: true }).then(() => e.remove()); };
const head = (v) => { $("#head").innerHTML = `<span class="rb" id="hi" style="--s:52px;background:${mix(v.c, 28)};color:${v.c}">${ic(v.i, 28)}</span><div><h1>${esc(v.n)}</h1><p id="hs">${esc(v.s || "")}</p></div><div id="tools"></div>${rb("close", { s: 46, a: { a: "close" }, t: "Schließen" })}`; };
export const sub = (t) => { const e = $("#hs"); if (e) e.textContent = t; };
export const tools = (h) => { const e = $("#tools"); if (e) e.innerHTML = h; };
const fill = (v, arg) => { stop?.(); stop = null; const b = body(), t = ++turn; b.className = "v-" + v.id; b.innerHTML = ""; b._h = null; b.scrollTop = 0; const live = () => t === turn; Promise.resolve(v.open(b, arg, live)).then((f) => { if (typeof f === "function") live() ? (stop = f) : f(); }, (e) => { console.error(e); if (live()) toast(e.message, true); }); };
const mark = () => { for (const e of $$("#dock [data-go]")) e.classList.toggle("act", e.dataset.go === (cur || "home")); document.title = cur ? `${VIEWS[cur].n} · RAIDPool` : "RAIDPool Start"; };
let job = Promise.resolve();
export const open = (id, el, arg, hist = true) => { const v = VIEWS[id]; if (!v) return; if (!ha.me.in && !v.free) { location.href = "/auth/login"; return; }
  if (hist && location.hash !== "#" + id) history.pushState({ id }, "", "#" + id);
  const was = cur; cur = id; mark(); document.body.classList.add("open"); document.body.classList.toggle("wide", !!v.wide);
  if (was === id) return arg !== undefined && fill(v, arg);
  if (was) { // Wechsel: Hülle bleibt, Inhalt tauscht, Symbol fliegt nach
    const o = body(), g = o.cloneNode(false); $("#frame").scrollTop = 0; g.removeAttribute("id"); g.className = "ghost"; o.after(g); g.append(...o.childNodes); const src = from(id, el), a = box(src); head(v); const b = box($("#hi")); fill(v, arg);
    $("#hi").style.opacity = 0; fly(v, a, b).then(() => { const h = $("#hi"); if (h) h.style.opacity = ""; }); run(g, [{}, { opacity: 0, transform: "scale(.94) translateX(-26px)", filter: "blur(3px)" }], { duration: 260, keep: true }).then(() => g.remove()); run(o, [{ opacity: 0, transform: "scale(.95) translateX(34px)" }, {}], { duration: 380, delay: 90 }); return; }
  const w = win(), a = box(from(id, el)); w.hidden = false; head(v); const z = box(w), b = box($("#hi")); fill(v, arg);
  $("#hi").style.opacity = 0; const inner = $("#frame"); fly(v, a, b).then(() => { const h = $("#hi"); if (h) h.style.opacity = ""; });
  run(inner, [{ clipPath: cut(a, z, a.height / 2), opacity: 0 }, { opacity: 0, offset: 0.3 }, { clipPath: cut(z, z, parseFloat(radius())), opacity: 1 }]);
  for (const x of [$("#head"), body()]) run(x, [{ transform: "translateY(26px) scale(.95)" }, { transform: "none" }], { duration: T + 60 });
  job = run(shell(), [px(a, a.height / 2 + "px"), px(z, radius())]); };
export const close = (hist = true) => { if (!cur) return; const v = VIEWS[cur], w = win(), id = cur; cur = null; stop?.(); stop = null; const t = ++turn; if (hist) history.pushState({}, "", location.pathname); mark(); document.body.classList.remove("open", "wide");
  const dock = from(id), a = box(dock), z = box(w), h = $("#hi"); if (h) { fly(v, a, box(h), true); h.style.opacity = 0; }
  run($("#frame"), [{}, { opacity: 0, transform: "translateY(22px) scale(.95)", filter: "blur(3px)" }], { duration: 230, keep: true }).then(() => {});
  run(shell(), [px(z, radius()), { ...px(a, a.height / 2 + "px"), opacity: 1, offset: 0.94 }, { ...px(a, a.height / 2 + "px"), opacity: 0 }], { keep: true }).then(() => { if (t === turn && !cur) { w.hidden = true; body().innerHTML = ""; } for (const x of [shell(), $("#frame")]) x.getAnimations().forEach((y) => y.cancel()); }); };
addEventListener("popstate", () => { const id = location.hash.slice(1).split("/")[0]; if (VIEWS[id]) open(id, null, undefined, false); else close(false); });
/** Eine App von Home Assistant im Fenster zeigen. after(doc, win) stellt den gewünschten Bereich ein. */
export const embed = (b, url, after) => { b._h = null; b.innerHTML = '<iframe class="em" allow="clipboard-read; clipboard-write; fullscreen; autoplay"></iframe><div class="busy"><i></i><i></i><i></i></div>'; const f = $("iframe", b); f.onload = () => { $(".busy", b)?.remove(); f.classList.add("in"); try { after?.(f.contentDocument, f.contentWindow); } catch (e) { console.warn(e); } }; f.src = url; return f; };

// ---------- Aktionen: data-a="name" an einem Element ruft die eingetragene Funktion auf
const acts = { close: () => close(), go: (e) => open(e.dataset.go, e), login: () => { location.href = "/auth/login"; } };
export const act = (o) => Object.assign(acts, o);
const fire = (e, t) => { const el = t.closest?.("[data-a],[data-go]"); if (!el || el.disabled) return; const f = acts[el.dataset.a || "go"]; if (f) { e.preventDefault(); Promise.resolve(f(el, e)).catch((x) => toast(x.message, true)); } };
document.addEventListener("click", (e) => { if (e.target.closest(".sl") && e.target.closest(".sl").dataset.moved) { delete e.target.closest(".sl").dataset.moved; return; } fire(e, e.target); });
document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.('.tile[role="button"],[role="option"]')) fire(e, e.target); });

// ---------- Regler: waagerecht über eine Kachel ziehen, wie in Rondo
const slides = {}; export const slide = (k, f) => { slides[k] = f; };
document.addEventListener("pointerdown", (e) => { const t = e.target.closest(".sl"); if (!t || e.button || e.target.closest(".sub")) return; const r = t.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, p0 = +getComputedStyle(t).getPropertyValue("--p") || 0, lo = +(t.dataset.lo || 0); let on = false, p = p0;
  const mv = (m) => { const dx = m.clientX - x0; if (!on) { if (Math.abs(m.clientY - y0) > 9 && Math.abs(dx) < 9) return up(); if (Math.abs(dx) < 7) return; on = true; t.classList.add("drag"); t.setPointerCapture(e.pointerId); } p = Math.round(Math.max(lo, Math.min(100, p0 + (dx / r.width) * 100))); t.style.setProperty("--p", p); const s = $("strong", t); if (s && !t.dataset.keep) s.textContent = p + " %"; };
  const up = () => { t.removeEventListener("pointermove", mv); t.removeEventListener("pointerup", up); t.removeEventListener("pointercancel", up); if (on) { t.classList.remove("drag"); t.dataset.moved = 1; setTimeout(() => delete t.dataset.moved, 60); slides[t.dataset.slide]?.(t, p); } };
  t.addEventListener("pointermove", mv); t.addEventListener("pointerup", up); t.addEventListener("pointercancel", up); });
/** HTML nur ersetzen, wenn es sich geändert hat und niemand gerade zieht. */
export const put = (el, h) => { if (el && el._h !== h && !$(".drag", el)) { el._h = h; const s = el.scrollTop, f = document.activeElement, k = el.contains(f) ? f.dataset?.k : null; el.innerHTML = h; el.scrollTop = s; if (k) $(`[data-k="${CSS.escape(k)}"]`, el)?.focus(); } };
/** Ansicht laufend auffrischen, solange sie offen und sichtbar ist. */
export const every = (ms, f, live) => { let t; const go = async () => { if (!live()) return; if (!document.hidden) await f().catch(() => {}); if (live()) t = setTimeout(go, ms); }; t = setTimeout(go, ms); return () => clearTimeout(t); };
