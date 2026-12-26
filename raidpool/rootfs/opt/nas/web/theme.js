"use strict";
// Designs (Looks) für die ganze Oberfläche: neun gemeinsame Varianten der Dashboard-Karten, dazu eigene, Glas-Stufe, Hell/Dunkel. Farben stehen in looks.css.
(() => {
  const KEY = "rp-fm-theme";                       // hell/dunkel (gemeinsam mit dem Dateimanager)
  const LK = { dark: "rp-look-dark", light: "rp-look-light" }, GK = "rp-glass";
  const LOOKS = [
    { id: "central", name: "Wie im Dashboard", sw: null },
    { id: "none", name: "Standard", dark: 1, nine: 1, sw: ["#111214", "#282828", "#5ba4fc"] },
    { id: "dark", name: "Dunkel", dark: 1, nine: 1, sw: ["#111214", "#303137", "#5ba4fc"] },
    { id: "light", name: "Hell", dark: 0, nine: 1, sw: ["#eef1f5", "#ffffff", "#1f74db"] },
    { id: "oled", name: "OLED", dark: 1, nine: 1, sw: ["#000000", "#000000", "#3f97ff"] },
    { id: "mirror", name: "Smart Mirror", dark: 1, nine: 1, sw: ["#000000", "#000000", "#f6f7f9"], ring: 1 },
    { id: "frosted", name: "Frosted Glass", dark: 1, nine: 1, sw: ["linear-gradient(120deg,#5b7fa6,#a26f8f)", "rgba(22,24,28,.5)", "#5ba4fc"] },
    { id: "frosted_light", name: "Frosted Hell", dark: 0, nine: 1, sw: ["linear-gradient(120deg,#c3d8f0,#f0d3e2)", "rgba(255,255,255,.65)", "#1f74db"] },
    { id: "liquid", name: "Liquid Glass", dark: 1, nine: 1, sw: ["linear-gradient(120deg,#5b7fa6,#a26f8f)", "rgba(255,255,255,.12);box-shadow:inset 1px 1px 1px #fffb,inset -1px -1px 1px #fff7", "#5ba4fc"] },
    { id: "glow", name: "Window Glow", dark: 1, nine: 1, sw: ["linear-gradient(120deg,#5b7fa6,#a26f8f)", "radial-gradient(circle at 20% 20%,#5ba4fc,#232733 75%)", "#5ba4fc"] },
    { id: "oled-red", name: "OLED rot (Amoled)", dark: 1, sw: ["#000000", "#000000", "#ff2d2d"] },
    { id: "ha-dark", name: "HA Standard dunkel", dark: 1, sw: ["#111111", "#1c1c1c", "#03a9f4"] },
    { id: "ha-light", name: "HA Standard hell", dark: 0, sw: ["#fafafa", "#ffffff", "#03a9f4"] },
    { id: "mush-dark", name: "Mushroom dunkel", dark: 1, sw: ["#111318", "#1d2026", "#ff9800"] },
    { id: "mush-light", name: "Mushroom hell", dark: 0, sw: ["#f3f4f6", "#ffffff", "#ff9800"] },
    { id: "windows", name: "Windows", sw: ["#f3f3f3", "#ffffff", "#005fb8"] },
    { id: "android", name: "Android (Material You)", sw: ["#1d2024", "#284777", "#aac7ff"] },
    { id: "auto", name: "Folgt HA-Theme", sw: null },
  ];
  const OLD = { "bubble-dark": "dark", "bubble-light": "light", "amber-glass": "frosted" };   // Namen aus älteren Versionen
  const FK = "rp-central";                          // zentrale Wahl (Rondo oder Stil-Umschalter): true, false oder null = wenn vorhanden
  const D = window.HA_DESIGN || globalThis.__haDesign || null;
  const central = () => { if (ls.get(FK) === false) return null; const c = D && D.latest ? D.latest() : null; return c && byId(c.style) ? c : null; };
  const byId = (id) => LOOKS.find((l) => l.id === id);
  const ls = {
    get: (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* egal */ } },
  };
  const mq = matchMedia("(prefers-color-scheme: dark)");
  const H = document.documentElement;
  const weak = matchMedia("(pointer: coarse)").matches && ((navigator.hardwareConcurrency || 8) <= 4 || (navigator.deviceMemory || 8) <= 3);

  // ---- Home-Assistant-Theme auslesen (RAIDPool läuft im HA-Fenster, gleiche Adresse) ----
  function haDoc() {
    for (const w of [() => window.top, () => window.parent]) {
      try { const x = w(); if (x && x !== window && x.document && x.document.querySelector("home-assistant")) return x.document; } catch (e) { /* fremde Adresse */ }
    }
    return null;
  }
  let probe = null;
  function rgba(c) {           // beliebige CSS-Farbe → [r,g,b,a]
    if (!c) return null;
    if (!probe) { probe = document.createElement("i"); probe.style.display = "none"; document.documentElement.appendChild(probe); }
    probe.style.color = ""; probe.style.color = c;
    if (!probe.style.color) return null;
    const m = getComputedStyle(probe).color.match(/[\d.]+/g); if (!m) return null;
    return [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]];
  }
  const lum = (c) => (c ? (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255 : 0);
  const hex = (c) => `rgb(${c[0]},${c[1]},${c[2]})`;
  function haTheme() {
    const d = haDoc(); if (!d) return null;
    const cs = getComputedStyle(d.documentElement), v = (n) => cs.getPropertyValue(n).trim();
    const bg = v("--primary-background-color") || v("--lovelace-background");
    const card = v("--ha-card-background") || v("--card-background-color") || v("--primary-background-color");
    const fg = v("--primary-text-color"), mu = v("--secondary-text-color"), acc = v("--primary-color") || v("--accent-color");
    const bgC = rgba(bg), cardC = rgba(card), fgC = rgba(fg), accC = rgba(acc);
    if (!bgC || !cardC || !fgC) return null;
    const dark = lum(bgC) < 0.5;
    const r = v("--ha-card-border-radius");
    const bw = parseFloat(v("--ha-card-border-width")) || 0;
    const T = {
      "--L-bg": bg, "--L-card": card, "--L-fg": fg, "--L-mu": mu || (dark ? "#9a9ea8" : "#6b7280"),
      "--L-card2": `color-mix(in srgb, ${hex(cardC)} 90%, ${fg})`, "--L-line": v("--divider-color") || (dark ? "#ffffff14" : "#00000012"),
      "--L-acc": acc || "#03a9f4", "--L-on": accC && lum(accC) > 0.62 ? "#111" : "#fff", "--L-hover": dark ? "#ffffff0d" : "#0000000a",
      "--L-page": v("--lovelace-background") || bg,
    };
    if (r) T["--L-r"] = r;
    if (bw > 0) T["--L-border"] = v("--ha-card-border-color") || v("--divider-color");
    if (cardC[3] < 0.95) T["--L-glass"] = hex(cardC);
    return { vars: T, dark, glass: cardC[3] < 0.95 ? 2 : 0, sig: JSON.stringify(T) };
  }

  // ---- aktuellen Zustand bestimmen ----
  function state() {
    const mode = ls.get(KEY);                       // "dark" | "light" | null (= System)
    const c = central();
    if (c) return { look: c.style, dark: !!byId(c.style).dark, ha: null, glass: 0, noblur: weak, c };
    const known = (k, d) => { const v = ls.get(k); return OLD[v] || v || d; };
    const ld = known(LK.dark, "dark"), ll = known(LK.light, "light");
    let look, dark, ha = null;
    if (ld === "auto" && ll === "auto") {
      ha = haTheme();
      if (ha) { look = "auto"; dark = ha.dark; } else { dark = mode ? mode === "dark" : mq.matches; look = dark ? "dark" : "light"; }
    } else if ((ld === "windows" && ll === "windows") || (ld === "android" && ll === "android")) {
      const h = window.__rpHostTheme;
      look = ld; dark = h && h.dark != null ? !!h.dark : (mode ? mode === "dark" : mq.matches);
    } else {
      dark = mode ? mode === "dark" : mq.matches;
      look = dark ? ld : ll;
      if (look === "auto" || !byId(look)) look = dark ? "dark" : "light";
    }
    const gs = ls.get(GK);                          // "auto" | 0..3
    const def = look === "auto" ? (ha ? ha.glass : 0) : ((byId(look) || {}).glass || 0);
    const glass = (byId(look) || {}).nine ? 0 : gs === null || gs === "auto" ? def : Math.max(0, Math.min(3, +gs || 0));
    return { look, dark, ha, glass, noblur: (gs === null || gs === "auto") && weak };
  }
  const AUTO_VARS = ["--m3-s1", "--m3-s4", "--m3-accC", "--m3-onAccC", "--m3-sec", "--m3-onSec", "--m3-line", "--L-bg", "--L-card", "--L-card2", "--L-fg", "--L-mu", "--L-line", "--L-acc", "--L-on", "--L-hover", "--L-page", "--L-r", "--L-rb", "--L-border", "--L-glass"];

  const SUN = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"/></svg>';
  const MOON = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>';
  const PAL = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21a9 9 0 0 1 0-18c4.97 0 9 3.58 9 8 0 2.5-2 4-4.5 4H15a2 2 0 0 0-1.5 3.3A1.6 1.6 0 0 1 12 21z"/><circle cx="7.5" cy="10.5" r=".6"/><circle cx="12" cy="7.5" r=".6"/><circle cx="16.5" cy="10.5" r=".6"/></svg>';

  let last = "", picker = null, bend = null;
  function apply() {
    const S = state();
    const sig = [JSON.stringify(S.c || 0), S.look, S.dark, S.glass, S.noblur, S.ha ? S.ha.sig : "", JSON.stringify(window.__rpHostTheme || {})].join("|");
    const b = document.querySelector(".theme-btn:not(.expert-btn):not(.look-btn)");
    if (b) { b.innerHTML = S.dark ? SUN : MOON; b.title = S.dark ? "Hell" : "Dunkel"; }
    if (sig === last) return;
    last = sig;
    H.dataset.look = S.look;
    H.dataset.theme = S.dark ? "dark" : "light";
    const nine = !!(byId(S.look) || {}).nine, c = S.c || {};
    if (nine) H.dataset.nine = S.look; else delete H.dataset.nine;
    // Hintergrundbild, Durchsicht und Unschärfe der zentralen Wahl übernehmen
    const V = { "--shot": nine && c.background && D.background ? (D.background(c.background) || "").replace(/^center \/ cover no-repeat fixed /, "").replace(/ fixed$/, "") : "", "--al": c.transparency != null ? String(D.norm(c).alpha) : "", "--bl": c.blur != null ? c.blur + "px" : "" };
    for (const [k, v] of Object.entries(V)) v ? H.style.setProperty(k, v) : H.style.removeProperty(k);
    if (nine && S.look === "liquid" && D && D.lens && !bend) { const on = () => H.dataset.nine === "liquid" && !H.classList.contains("noblur"), go = () => { bend = D.lens(document.body, ".card:not(.card .card),.guest,nav,.pills,.subtabs,.hdr-chip,.theme-btn", on); }; document.body ? go() : document.addEventListener("DOMContentLoaded", go); bend = () => {}; } else if (bend) bend();
    for (const n of AUTO_VARS) H.style.removeProperty(n);
    if (S.look === "auto" && S.ha) for (const [k, v] of Object.entries(S.ha.vars)) H.style.setProperty(k, v);
    if (S.look === "windows") {   // Windows-Optik: Systemakzent und hell/dunkel kommen aus der Windows-App
      const h = window.__rpHostTheme || {};
      const acc = h.accent || (S.dark ? "#60cdff" : "#005fb8");
      const W = S.dark ? { "--L-bg": "#202020", "--L-card": "#2b2b2b", "--L-card2": "#383838", "--L-fg": "#ffffff", "--L-mu": "#c5c5c5", "--L-line": "#ffffff14", "--L-hover": "#ffffff0f", "--L-border": "#3a3a3a" }
        : { "--L-bg": "#f3f3f3", "--L-card": "#ffffff", "--L-card2": "#f9f9f9", "--L-fg": "#1b1b1b", "--L-mu": "#616161", "--L-line": "#0000000f", "--L-hover": "#0000000a", "--L-border": "#e5e5e5" };
      W["--L-acc"] = acc; W["--L-on"] = S.dark ? "#000000" : "#ffffff"; W["--L-r"] = h.win === 10 ? "2px" : "8px"; W["--L-rb"] = h.win === 10 ? "2px" : "4px";
      for (const [k, v] of Object.entries(W)) H.style.setProperty(k, v);
    }
    if (S.look === "android") {   // Android-Optik: Material-You-Farben (aus dem Hintergrundbild) kommen aus der Android-App
      const h = window.__rpHostTheme || {};
      const d = S.dark;
      const m = (h.m3 && !!h.dark === d ? h.m3 : null) || (d
        ? { bg: "#111318", s1: "#191c20", s2: "#1d2024", s3: "#282a2f", s4: "#33353a", fg: "#e2e2e9", mu: "#c4c6d0", line: "#44474e", acc: "#aac7ff", onAcc: "#0a305f", accC: "#284777", onAccC: "#d6e3ff", sec: "#3e4759", onSec: "#dae2f9" }
        : { bg: "#f9f9ff", s1: "#f3f3fa", s2: "#ededf4", s3: "#e7e8ee", s4: "#e2e2e9", fg: "#191c20", mu: "#44474e", line: "#c4c6d0", acc: "#415f91", onAcc: "#ffffff", accC: "#d6e3ff", onAccC: "#001b3e", sec: "#dae2f9", onSec: "#3e4759" });
      const A = { "--L-bg": m.bg, "--L-card": m.s2, "--L-card2": m.s3, "--L-fg": m.fg, "--L-mu": m.mu, "--L-line": m.line + "66", "--L-hover": d ? "#ffffff12" : "#0000000d",
        "--L-acc": m.acc, "--L-on": m.onAcc, "--L-r": "16px", "--L-rb": "20px", "--L-page": m.bg,
        "--m3-s1": m.s1, "--m3-s4": m.s4, "--m3-accC": m.accC, "--m3-onAccC": m.onAccC, "--m3-sec": m.sec, "--m3-onSec": m.onSec, "--m3-line": m.line };
      for (const [k, v] of Object.entries(A)) H.style.setProperty(k, v);
    }
    H.classList.remove("glass", "glass-1", "glass-2", "glass-3", "noblur");
    if (S.glass > 0) H.classList.add("glass", "glass-" + S.glass);
    if (S.noblur) H.classList.add("noblur");
    const cs = getComputedStyle(H);
    H.classList.toggle("lr", !!cs.getPropertyValue("--L-r").trim());
    H.classList.toggle("lrb", !!cs.getPropertyValue("--L-rb").trim());
    const mc = document.querySelector('meta[name="theme-color"]'); if (mc) mc.content = cs.getPropertyValue("--L-bg").trim() || "";
    if (window.fmApplyLook) window.fmApplyLook();
    if (picker) renderPicker();
  }
  // Hell/Dunkel umschalten (Kopfzeile und Dateimanager)
  window.rpSetTheme = (t) => {
    ls.set(FK, false);
    if (["auto", "windows", "android"].includes(ls.get(LK.dark))) { ls.set(LK.dark, "dark"); ls.set(LK.light, "light"); }
    ls.set(KEY, t); apply();
  };
  window.rpSetLook = (id) => {
    const L = byId(id); if (!L) return;
    ls.set(FK, id === "central"); if (id === "central") { apply(); return; }
    if (id === "auto" || id === "windows" || id === "android") { ls.set(LK.dark, id); ls.set(LK.light, id); ls.set(KEY, null); }
    else {
      if (["auto", "windows", "android"].includes(ls.get(LK.dark))) { ls.set(LK.dark, "dark"); ls.set(LK.light, "light"); }
      ls.set(L.dark ? LK.dark : LK.light, id); ls.set(KEY, L.dark ? "dark" : "light");
    }
    apply();
  };
  window.rpSetGlass = (g) => { ls.set(GK, g); apply(); };
  // Windows-App: Systemfarben melden; Optik zwischen RAIDPool und Windows umschalten (vorherige merken)
  window.rpHostTheme = (h) => { window.__rpHostTheme = h || {}; last = ""; apply(); };
  window.rpAppLook = (mode) => {
    if (mode === "windows" || mode === "android") { if (!["windows", "android"].includes(ls.get(LK.dark))) ls.set("rp-look-before", [ls.get(LK.dark), ls.get(LK.light), ls.get(KEY)]); window.rpSetLook(mode); }
    else { const b = ls.get("rp-look-before") || ["dark", "light", null]; ls.set(LK.dark, b[0] || "dark"); ls.set(LK.light, b[1] || "light"); ls.set(KEY, b[2]); last = ""; apply(); }
  };
  if ((window.chrome && window.chrome.webview) || window.rpAndroid) H.classList.add("inapp");
  if (window.rpAndroid) H.classList.add("android");
  window.rpLooks = LOOKS;
  mq.addEventListener("change", apply);
  window.addEventListener("ha-design", () => apply());
  apply();

  // HA-Theme beobachten (Wechsel in HA wirkt sofort)
  const watchHA = () => {
    const d = haDoc(); if (!d) return;
    try { new MutationObserver(() => setTimeout(apply, 50)).observe(d.documentElement, { attributes: true, attributeFilter: ["style", "class"] }); } catch (e) { /* egal */ }
    setInterval(() => { if (H.dataset.look === "auto" || ls.get(LK.dark) === "auto") apply(); }, 5000);
  };

  // ---- Auswahlfenster ----
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function swatch(L) {
    if (!L.sw) return `<div class="lp-sw" style="background:linear-gradient(135deg,#101219 0 50%,#fafafa 50%)"><i style="background:#171a22"></i><i style="background:#ffffff"></i><b style="background:conic-gradient(#f5c26b,#03a9f4,#ff9800,#f5c26b)"></b></div>`;
    const [bg, card, acc] = L.sw;
    const g = bg;
    const bd = L.ring || L.id === "oled" || L.id === "oled-red" ? "outline:1px solid #333;" : "";
    return `<div class="lp-sw" style="background:${g}"><i style="background:${card};${bd}"></i><i style="background:${card};${bd}"></i><b style="background:${acc}"></b></div>`;
  }
  function renderPicker() {
    const S = state(), gs = ls.get(GK);
    const gsel = gs === null || gs === "auto" ? "auto" : String(gs);
    const haOk = !!haDoc();
    const G = [["auto", "Automatisch"], ["0", "Aus"], ["1", "Leicht"], ["2", "Mittel"], ["3", "Stark"]];
    picker.innerHTML = `<h4>Design</h4><div class="lp-grid">${LOOKS.filter((L) => L.id !== "android" || window.rpAndroid).map((L) => `<button type="button" class="lp${(S.c ? L.id === "central" : S.look === L.id) || (["auto", "windows", "android"].includes(L.id) && ls.get(LK.dark) === L.id) ? " on" : ""}" data-look="${L.id}">${swatch(L)}<span>${esc(L.name)}</span></button>`).join("")}</div>
      <div${(byId(S.look) || {}).nine ? " hidden" : ""}><h4>Glas (Milchglas)</h4><div class="seg">${G.map(([v, n]) => `<button type="button" data-glass="${v}" class="${gsel === v ? "active" : ""}">${n}</button>`).join("")}</div></div>
      <p class="lp-note">${gsel === "auto" ? (S.glass ? (S.noblur ? "Automatisch: durchscheinend ohne Unschärfe (schwächeres Gerät)." : "Automatisch: Glas passend zum Design.") : "Automatisch: dieses Design nutzt kein Glas.") : "Gilt für alle Designs auf diesem Gerät."}
      ${S.c ? "<br>„Wie im Dashboard“ übernimmt das Design, das zuletzt in Rondo oder im Stil-Umschalter gewählt wurde." : ls.get(FK) === true ? "<br>„Wie im Dashboard“: In Rondo oder im Stil-Umschalter ist noch kein Design gewählt." : ""}${!haOk ? "<br>„Folgt HA-Theme“ und „Wie im Dashboard“ funktionieren nur, wenn RAIDPool in Home Assistant geöffnet ist." : ""}<br>Die Auswahl wird pro Browser gespeichert.</p>`;
  }
  function openPicker(btn) {
    if (picker) { closePicker(); return; }
    picker = document.createElement("div"); picker.className = "lookpick"; picker.setAttribute("role", "dialog");
    renderPicker(); document.body.appendChild(picker);
    const r = btn.getBoundingClientRect(), w = picker.offsetWidth;
    picker.style.top = r.bottom + 8 + "px";
    picker.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w)) + "px";
    picker.addEventListener("click", (e) => {
      const l = e.target.closest("[data-look]"), g = e.target.closest("[data-glass]");
      if (l) window.rpSetLook(l.dataset.look);
      if (g) window.rpSetGlass(g.dataset.glass === "auto" ? "auto" : +g.dataset.glass);
    });
    setTimeout(() => document.addEventListener("pointerdown", outside, true), 0);
    document.addEventListener("keydown", escKey);
  }
  const outside = (e) => { if (picker && !picker.contains(e.target) && !e.target.closest(".look-btn")) closePicker(); };
  const escKey = (e) => { if (e.key === "Escape") closePicker(); };
  function closePicker() {
    if (!picker) return;
    picker.remove(); picker = null;
    document.removeEventListener("pointerdown", outside, true); document.removeEventListener("keydown", escKey);
  }
  window.rpOpenLooks = openPicker;

  const add = () => {
    const h = document.querySelector("header"); if (!h || h.querySelector(".theme-btn")) return;
    const b = document.createElement("button");
    b.className = "theme-btn"; b.type = "button"; b.setAttribute("aria-label", "Hell / dunkel");
    b.onclick = () => window.rpSetTheme(H.dataset.theme === "dark" ? "light" : "dark");
    const lang = h.querySelector(".lang-switch");
    if (lang) h.insertBefore(b, lang); else h.appendChild(b);
    const p = document.createElement("button");
    p.className = "theme-btn look-btn"; p.type = "button"; p.setAttribute("aria-label", "Design"); p.title = "Design";
    p.innerHTML = PAL; p.onclick = () => openPicker(p);
    h.insertBefore(p, b);
    last = ""; apply();
  };
  // Expertenmodus: seltene Einstellungen und Detailansichten nur auf Wunsch
  const EK = "rp-expert";
  const expert = () => { try { return localStorage.getItem(EK) === "1"; } catch (e) { return false; } };
  const applyExpert = () => {
    H.classList.toggle("expert", expert());
    const b = document.querySelector(".expert-btn"); if (b) { b.classList.toggle("on", expert()); b.title = expert() ? "Expertenmodus an – alle Einstellungen sichtbar" : "Expertenmodus aus – nur das Wichtigste"; }
  };
  window.rpToggleExpert = () => { try { localStorage.setItem(EK, expert() ? "0" : "1"); } catch (e) { /* egal */ } applyExpert(); };
  applyExpert();
  const addExpert = () => {
    const h = document.querySelector("header"); if (!h || h.querySelector(".expert-btn")) return;
    const b = document.createElement("button");
    b.className = "theme-btn expert-btn"; b.type = "button"; b.setAttribute("aria-label", "Expertenmodus");
    b.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>';
    b.onclick = window.rpToggleExpert;
    const t = h.querySelector(".look-btn") || h.querySelector(".theme-btn"); if (t) h.insertBefore(b, t); else h.appendChild(b);
    applyExpert();
  };
  const addAll = () => { add(); addExpert(); watchHA(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(addAll, 0)); else setTimeout(addAll, 0);
})();
