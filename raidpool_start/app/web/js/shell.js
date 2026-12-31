// Bausteine für Fensterinhalte: Aktionen, Regler, Auffrischen, eingebettete Apps
import { $, $$, toast } from "./core.js";
import { open, close, home, now, view, VIEWS, run, sub, tools, win, still, wacts, minimize, isOpen, back, restore, beside, extras, lift, pin, pinned, trail, knob, quiet, docked, isFixed, isFront, setFix, dockTo, shot, arrange, swap } from "./wm.js";
export { open, close, home, now, view, VIEWS, run, sub, tools, win, minimize, isOpen, back, restore, beside, extras, lift, pin, pinned, trail, knob, quiet, docked, isFixed, isFront, setFix, dockTo, shot, arrange, swap };
/** Eine App von Home Assistant im Fenster zeigen. after(doc, win) stellt den gewünschten Bereich ein. */
export const embed = (b, url, after) => { b._h = null; b.innerHTML = '<iframe class="em" allow="clipboard-read; clipboard-write; fullscreen; autoplay"></iframe><div class="busy"><i></i><i></i><i></i></div>'; const f = $("iframe", b); f.onload = () => { $(".busy", b)?.remove(); f.classList.add("in"); try { after?.(f.contentDocument, f.contentWindow); } catch (e) { console.warn(e); } }; f.src = url; return f; };

/** Eigene Apps nahtlos: Kopfzeile und Hintergrund weg, das Glas des Fensters scheint durch. */
export const seam = (d) => { if (!d?.head || d.getElementById("rps")) return; const s = d.createElement("style"); s.id = "rps"; s.textContent = "html,html[data-nine][data-nine],html[data-look][data-look],body,html[data-look] body,html[data-nine] body,.fm{background:none!important}body>header{display:none!important}main{padding:0!important;max-width:none!important}html.solo #tab-files{margin:0!important}"; d.head.append(s); };

// ---------- Aktionen: data-a="name" an einem Element ruft die eingetragene Funktion auf
const acts = { ...wacts, go: (e) => open(e.dataset.go, e), login: () => {} };
export const act = (o) => Object.assign(acts, o);
const fire = (e, t) => { const el = t.closest?.("[data-a],[data-go]"); if (!el || el.disabled) return; const f = acts[el.dataset.a || "go"]; if (f) { e.preventDefault(); Promise.resolve(f(el, e)).catch((x) => toast(x.message, true)); } };
document.addEventListener("click", (e) => { if (e.target.closest(".sl") && e.target.closest(".sl").dataset.moved) { delete e.target.closest(".sl").dataset.moved; return; } fire(e, e.target); });
document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.('.tile[role="button"],[role="option"]')) fire(e, e.target); });

// ---------- Klick auf den freien Hintergrund schließt nur die Seitenleiste. Fenster bleiben stehen, bis man sie selbst ablegt (Knopf, Esc oder Haus in der Leiste)
const outside = (t) => t instanceof Element && !t.closest(".win,#dock,#find,#side,#view,#toasts,#lay,#assist,#dmenu,dialog,button,a,input"); let down = false;
document.addEventListener("pointerdown", (e) => { down = !e.button && outside(e.target) && !$$(".win:not([hidden])").some((w) => { const r = w.getBoundingClientRect(); return e.clientX > r.left - 12 && e.clientX < r.right + 12 && e.clientY > r.top - 12 && e.clientY < r.bottom + 12; }); }, true);
document.addEventListener("click", (e) => { if (!down || !outside(e.target) || document.body.classList.contains("find")) return; down = false; if (document.body.classList.contains("side")) acts.sidex?.(); });

// ---------- Regler: waagerecht über eine Kachel ziehen, wie in Rondo
const slides = {}; export const slide = (k, f) => { slides[k] = f; };
document.addEventListener("pointerdown", (e) => { const t = e.target.closest(".sl"); if (!t || e.button || e.target.closest(".sub")) return; const r = t.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, p0 = +getComputedStyle(t).getPropertyValue("--p") || 0, lo = +(t.dataset.lo || 0); let on = false, p = p0;
  const mv = (m) => { const dx = m.clientX - x0; if (!on) { if (Math.abs(m.clientY - y0) > 9 && Math.abs(dx) < 9) return up(); if (Math.abs(dx) < 7) return; on = true; t.classList.add("drag"); t.setPointerCapture(e.pointerId); } p = Math.round(Math.max(lo, Math.min(100, p0 + (dx / r.width) * 100))); t.style.setProperty("--p", p); const s = $("strong", t); if (s && !t.dataset.keep) s.textContent = p + " %"; };
  const up = () => { t.removeEventListener("pointermove", mv); t.removeEventListener("pointerup", up); t.removeEventListener("pointercancel", up); if (on) { t.classList.remove("drag"); t.dataset.moved = 1; setTimeout(() => delete t.dataset.moved, 60); slides[t.dataset.slide]?.(t, p); } };
  t.addEventListener("pointermove", mv); t.addEventListener("pointerup", up); t.addEventListener("pointercancel", up); });
/** Inhalt baut sich nacheinander auf: von oben nach unten, nur was gerade zu sehen ist. */
const PIECES = ".tile,.card,.dk,.mc,.ap,.mk,.fc,.wl button,.sep,.op,.lc,.hero button,.mini,.paps button,.phs button,.li,.w,.chip.big";
export const reveal = (el, wait = 90) => { if (still() || !el?.querySelectorAll) return; const h = innerHeight, l = [...el.querySelectorAll(PIECES)].filter((x) => { const r = x.getBoundingClientRect(); return r.width && r.top < h && r.bottom > 0; }).slice(0, 70), y0 = Math.min(...l.map((x) => x.getBoundingClientRect().top)), x0 = Math.min(...l.map((x) => x.getBoundingClientRect().left));
  for (const x of l) { const r = x.getBoundingClientRect(); x.animate([{ opacity: 0, transform: "translateY(26px) scale(.94)" }, { opacity: 1, transform: "none" }], { duration: 520, delay: wait + (r.top - y0) * 0.32 + (r.left - x0) * 0.12, easing: "cubic-bezier(.2,1.15,.35,1)", fill: "backwards" }); } };
/** HTML nur ersetzen, wenn es sich geändert hat und niemand gerade zieht. */
export const put = (el, h) => { if (el && el._h !== h && !$(".drag", el)) { const first = !el._h && el.closest(".body"); el._h = h; const s = el.scrollTop, f = document.activeElement, k = el.contains(f) ? f.dataset?.k : null; el.innerHTML = h; el.scrollTop = s; if (k) { const g = $(`[data-k="${CSS.escape(k)}"]`, el); g?.focus(); if (g?.setSelectionRange) g.setSelectionRange(g.value.length, g.value.length); } if (first) reveal(el); } };
/** Ansicht laufend auffrischen, solange sie offen und sichtbar ist. */
export const every = (ms, f, live) => { let t; const go = async () => { if (!live()) return; if (!document.hidden && live.seen?.() !== false) await f().catch(() => {}); if (live()) t = setTimeout(go, ms); }; t = setTimeout(go, ms); return () => clearTimeout(t); };
