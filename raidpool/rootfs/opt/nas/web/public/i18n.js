"use strict";
// RAIDPool – Sprachumschaltung. Die Oberfläche ist auf Deutsch geschrieben; für Englisch werden sichtbare Texte
// über ein Wörterbuch ersetzt (Texte, Platzhalter, Tooltips, Rückfragen, Meldungen).
(function () {
  let lang = null;
  try { lang = localStorage.getItem("rp-lang"); } catch (e) { /* egal */ }
  if (lang !== "de" && lang !== "en") lang = /^de\b/i.test(navigator.language || "") ? "de" : "en";
  window.rpLang = lang;
  window.setLang = (l) => { try { localStorage.setItem("rp-lang", l); } catch (e) { /* egal */ } location.reload(); };
  document.documentElement.lang = lang;
  if (lang === "de") { window.t = (s) => s; return; }

  // Zahlen und Daten im englischen Format
  const fix = (loc) => (loc === "de-DE" || loc === "de" ? "en-GB" : loc);
  for (const [proto, names] of [[Number.prototype, ["toLocaleString"]], [Date.prototype, ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"]]]) {
    for (const n of names) { const orig = proto[n]; proto[n] = function (loc, opt) { return orig.call(this, fix(loc), opt); }; }
  }

  const D = window.I18N_EN || {};
  const exact = new Map();
  const patterns = [];
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  for (const [de, en] of Object.entries(D)) {
    if (de.includes("{}")) {
      const parts = de.split("{}");
      const lit = parts.reduce((a, b) => (b.trim().length > a.length ? b.trim() : a), "");
      if (lit.length < 2) continue;
      if (de.startsWith("{}") && de.endsWith("{}") && (parts.join(" ").match(/[A-Za-zÄÖÜäöüß]{2,}/g) || []).length < 2 && !/[·:–()/]/.test(parts.join(""))) continue;   // zu allgemein
      patterns.push({ re: new RegExp("^" + parts.map(reEsc).join("([\\s\\S]*?)") + "$"), en, lit, n: parts.length - 1 });
    } else exact.set(de, en);
  }
  patterns.sort((a, b) => b.lit.length - a.lit.length);
  const LETTER = /[A-Za-zÄÖÜäöüß]/;
  const cache = new Map();
  const SEPS = [" · ", " – ", ": ", " → ", " | ", ", "];

  function core(s, depth) {
    if (exact.has(s)) return exact.get(s);
    if (s.includes("\n")) return s.split("\n").map((x) => tr(x, depth)).join("\n");
    if (depth > 3) return null;
    for (const p of patterns) {
      if (!s.includes(p.lit)) continue;
      const m = s.match(p.re);
      if (!m) continue;
      let i = 1;
      return p.en.replace(/\{\}/g, () => { const g = m[i++] || ""; return tr(g, depth + 1); });
    }
    if (s.includes(". ")) {
      const parts = s.split(/(?<=[.!?]) /);
      const out = parts.map((p) => tr(p, depth + 1));
      if (out.some((x, i) => x !== parts[i])) return out.join(" ");
    }
    for (const sep of SEPS) {
      if (!s.includes(sep)) continue;
      const parts = s.split(sep);
      let changed = false;
      const out = parts.map((p) => { const t = tr(p, depth + 1); if (t !== p) changed = true; return t; });
      if (changed) return out.join(sep);
    }
    // Symbole/Emojis am Anfang („🗄️ Name“) abtrennen
    const e = s.match(/^([^\p{L}]+)(\p{L}[\s\S]*)$/u);
    if (e) { const r = tr(e[2], depth + 1); if (r !== e[2]) return e[1] + r; }
    // Satzzeichen am Ende („Speichern …“, „Fehler:“) abtrennen
    const m = s.match(/^(.*?)([\s.:…!?]+)$/);
    if (m && m[1] && exact.has(m[1])) return exact.get(m[1]) + m[2];
    return null;
  }
  function tr(s, depth = 0) {
    if (!s || !LETTER.test(s)) return s;
    const m = s.match(/^(\s*)([\s\S]*?)(\s*)$/);
    const c = m[2].replace(/\s+/g, " ");
    let r;
    if (cache.has(c)) r = cache.get(c);
    else { r = core(c, depth); if (depth === 0) { if (cache.size > 20000) cache.clear(); cache.set(c, r); } }
    return r == null ? s : m[1] + r + m[3];
  }
  window.t = (s) => tr(String(s));

  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE"]);
  const ATTRS = ["title", "placeholder", "aria-label", "alt"];
  const skipEl = (el) => !el || SKIP.has(el.nodeName) || (el.closest && el.closest(".mono,.notr,[translate=no]"));
  function doText(node) {
    const p = node.parentElement;
    if (skipEl(p)) return;
    const v = node.nodeValue;
    if (node._rp === v) return;
    const t = tr(v);
    node._rp = t;
    if (t !== v) node.nodeValue = t;
  }
  function doEl(el) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (v && LETTER.test(v)) { const t = tr(v); if (t !== v) el.setAttribute(a, t); }
    }
    if (el.nodeName === "INPUT" && (el.type === "button" || el.type === "submit") && el.value) el.value = tr(el.value);
  }
  function walk(root) {
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 || skipEl(root)) return;
    doEl(root);
    const it = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    let n;
    while ((n = it.nextNode())) {
      if (n.nodeType === 3) doText(n);
      else if (!skipEl(n)) doEl(n);
    }
  }
  const obs = new MutationObserver((list) => {
    for (const m of list) {
      if (m.type === "characterData") doText(m.target);
      else if (m.type === "attributes") { if (m.target.nodeType === 1 && !skipEl(m.target)) doEl(m.target); }
      else m.addedNodes.forEach(walk);
    }
  });
  const start = () => {
    walk(document.body);
    document.title = tr(document.title);
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  };
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);

  const oc = window.confirm.bind(window); window.confirm = (msg) => oc(tr(String(msg)));
  const oa = window.alert.bind(window); window.alert = (msg) => oa(tr(String(msg)));
  const op = window.prompt.bind(window); window.prompt = (msg, def) => op(tr(String(msg)), def);
})();

// Sprachauswahl (wird von den Seiten in die Kopfzeile gesetzt)
window.langSwitch = () => {
  const s = document.createElement("select");
  s.className = "lang-switch notr"; s.title = "Sprache / Language";
  s.innerHTML = '<option value="de">DE</option><option value="en">EN</option>';
  s.value = window.rpLang; s.onchange = () => window.setLang(s.value);
  return s;
};
