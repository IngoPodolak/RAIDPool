"use strict";
// RAIDPool – Text-Editor im Dateimanager (ersetzt Studio Code Server für die tägliche HA-Arbeit):
// Tabs, Syntaxfarben, Zeilennummern, Suchen/Ersetzen, Gehe zu Zeile, Kommentieren, Einrücken, YAML/JSON/Python-Prüfung,
// Versionsverlauf, Entitäten-Vorschläge, In Dateien suchen, Konfiguration prüfen / neu laden / HA neu starten.

(() => {
  const K = () => window.fmKit;                // Hilfsfunktionen aus files.js
  const E = { tabs: [], cur: -1, el: null, find: null, grepOpen: false, grep: null, entities: null, ac: null };
  const LS = { get(k, d) { try { const v = localStorage.getItem("rp-ed-" + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("rp-ed-" + k, JSON.stringify(v)); } catch (e) { /* egal */ } } };
  const extOf = (p) => { const n = p.split("/").pop(); const i = n.lastIndexOf("."); return i > 0 ? n.slice(i + 1).toLowerCase() : n.toLowerCase(); };
  const LANG = { yaml: "yaml", yml: "yaml", json: "json", py: "python", js: "js", mjs: "js", ts: "js", jsx: "js", tsx: "js", vue: "js", css: "css", scss: "css",
    sh: "shell", bash: "shell", conf: "ini", cfg: "ini", ini: "ini", toml: "ini", env: "ini", properties: "ini", service: "ini", md: "md", html: "xml", htm: "xml", xml: "xml", svg: "xml",
    jinja: "yaml", j2: "yaml", log: "log", txt: "text", csv: "text" };
  const LANG_TXT = { yaml: "YAML", json: "JSON", python: "Python", js: "JavaScript", css: "CSS", shell: "Shell", ini: "INI/Config", md: "Markdown", xml: "HTML/XML", log: "Log", text: "Text" };
  const COMMENT = { yaml: "#", python: "#", shell: "#", ini: "#", js: "//", css: null, json: null, xml: null, md: null };
  const TEXT_EXT = new Set(Object.keys(LANG).concat(["gitignore", "dockerignore", "yamllint", "rb", "go", "rs", "c", "h", "cpp", "java", "kt", "lua", "php", "sql", "bat", "ps1"]));
  window.fmIsText = (name) => { const e = extOf(name); return TEXT_EXT.has(e) || !name.includes("."); };

  // ------------------------------------------------------------ Syntaxfarben
  const kw = (w) => "\\b(?:" + w.split(" ").join("|") + ")\\b";
  const RULES = {
    yaml: [["c", /#.*$/m], ["j", /\{\{[\s\S]*?\}\}|\{%[\s\S]*?%\}/], ["s", /"(?:[^"\\\n]|\\.)*"|'(?:[^'\n]|'')*'/], ["t", /![A-Za-z_][\w]*/],
      ["k", /^[ \t]*(?:- )*[^\s#'"{}\[\]:,][^#\n:]*?(?=:(?:\s|$))/m], ["b", new RegExp(kw("true false yes no on off null True False None"))], ["n", /\b-?\d+(?:\.\d+)?\b/], ["e", /\b[a-z_]+\.[a-z0-9_]+\b/]],
    json: [["k", /"(?:[^"\\\n]|\\.)*"(?=\s*:)/], ["s", /"(?:[^"\\\n]|\\.)*"/], ["b", /\b(?:true|false|null)\b/], ["n", /-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/]],
    python: [["c", /#.*$/m], ["s", /"""[\s\S]*?"""|'''[\s\S]*?'''|[rbfu]*"(?:[^"\\\n]|\\.)*"|[rbfu]*'(?:[^'\\\n]|\\.)*'/], ["d", /@[\w.]+/],
      ["w", new RegExp(kw("and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield"))],
      ["b", /\b(?:True|False|None|self)\b/], ["n", /\b\d+(?:\.\d+)?\b/], ["f", /\b[A-Za-z_]\w*(?=\()/]],
    js: [["c", /\/\/.*$|\/\*[\s\S]*?\*\//m], ["s", /`(?:[^`\\]|\\.)*`|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/],
      ["w", new RegExp(kw("const let var function return if else for while do switch case break continue new class extends import export from default async await try catch finally throw typeof instanceof in of this super"))],
      ["b", /\b(?:true|false|null|undefined)\b/], ["n", /\b\d+(?:\.\d+)?\b/], ["f", /\b[A-Za-z_$][\w$]*(?=\()/]],
    css: [["c", /\/\*[\s\S]*?\*\//], ["s", /"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/], ["k", /[\w-]+(?=\s*:[^;{]*;)/], ["n", /#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|em|rem|%|vh|vw|s|ms)?\b/], ["w", /[.#]?[\w-]+(?=[^{}]*\{)/]],
    shell: [["c", /#.*$/m], ["s", /"(?:[^"\\]|\\.)*"|'[^']*'/], ["d", /\$\{?[\w@#?*!-]+\}?/], ["w", new RegExp(kw("if then else elif fi for do done while case esac function in return export local"))], ["n", /\b\d+\b/]],
    ini: [["c", /^[ \t]*[#;].*$/m], ["w", /^\s*\[[^\]\n]+\]/m], ["k", /^[ \t]*[\w.\-]+(?=\s*[=:])/m], ["s", /"(?:[^"\\\n]|\\.)*"|'[^'\n]*'/], ["n", /\b\d+(?:\.\d+)?\b/]],
    md: [["w", /^#{1,6} .*$/m], ["s", /`[^`\n]+`/], ["k", /\*\*[^*\n]+\*\*/], ["d", /\[[^\]\n]+\]\([^)\n]+\)/]],
    xml: [["c", /<!--[\s\S]*?-->/], ["s", /"[^"\n]*"|'[^'\n]*'/], ["w", /<\/?[\w:-]+|\/?>/], ["k", /\b[\w:-]+(?==)/]],
    log: [["e2", /\b(?:ERROR|CRITICAL|FATAL|Traceback)\b.*$/m], ["c", /\b(?:WARNING|WARN)\b/], ["n", /^\d{4}-\d\d-\d\d[ T][\d:.,]+/m]],
  };
  const COMPILED = {};
  function compiled(lang) {
    if (COMPILED[lang]) return COMPILED[lang];
    const r = RULES[lang]; if (!r) return null;
    // eigene Gruppen in den Regeln zu nicht-erfassenden machen, damit die Gruppennummer die Regel verrät
    const plain = (src) => { let out = "", esc2 = false, cls = false;
      for (let i = 0; i < src.length; i++) { const ch = src[i];
        if (esc2) { out += ch; esc2 = false; continue; }
        if (ch === "\\") { out += ch; esc2 = true; continue; }
        if (cls) { if (ch === "]") cls = false; out += ch; continue; }
        if (ch === "[") { cls = true; out += ch; continue; }
        if (ch === "(" && src[i + 1] !== "?") { out += "(?:"; continue; }
        out += ch; }
      return out; };
    const src = r.map(([, re]) => "(" + plain(re.source) + ")").join("|");
    return (COMPILED[lang] = { re: new RegExp(src, "gm"), names: r.map(([n]) => n) });
  }
  const escH = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  function highlight(text, lang) {
    const c = compiled(lang);
    if (!c || text.length > 400000) return escH(text);
    let out = "", last = 0, m;
    c.re.lastIndex = 0;
    while ((m = c.re.exec(text))) {
      if (m[0] === "") { c.re.lastIndex++; continue; }
      let g = 1; while (g < m.length && m[g] === undefined) g++;
      out += escH(text.slice(last, m.index)) + `<span class="hl-${c.names[g - 1]}">${escH(m[0])}</span>`;
      last = m.index + m[0].length;
    }
    return out + escH(text.slice(last));
  }

  // ------------------------------------------------------------ Grundgerüst
  const tab = () => E.tabs[E.cur];
  // Dialog zeigen und danach wieder in den Text springen
  async function md(html) {
    const r = await K().modal(html);
    const ta = E.el && E.el.querySelector(".ed-ta"); if (ta && !E.el.hidden) ta.focus();
    return r;
  }
  function root() { return K().root(); }
  function ensure() {
    let el = root().querySelector(".fm-editor");
    if (!el) {
      el = document.createElement("div"); el.className = "fm-editor"; el.hidden = true;
      root().appendChild(el); bind(el);
    }
    return (E.el = el);
  }
  window.fmEditorOpen = async (rootId, path, line) => {
    const el = ensure();
    let i = E.tabs.findIndex((t) => t.root === rootId && t.path === path);
    if (i < 0) {
      let r;
      try { r = await api("fm/read?" + new URLSearchParams({ root: rootId, path })); } catch (e) { toast("Fehler: " + e.message); return; }
      if (r.binary) { toast("Das ist keine Textdatei"); return; }
      E.tabs.push({ root: rootId, path: r.path, name: r.path.split("/").pop(), text: r.text, saved: r.text, mtime: r.mtime, enc: r.encoding, eol: r.eol,
        writable: r.writable, lang: LANG[extOf(r.path)] || "text", scroll: 0, sel: [0, 0], check: null });
      i = E.tabs.length - 1;
    }
    el.hidden = false;
    switchTab(i);
    if (line) goLine(line);
    if (tab().root === "ha" && !E.entities) api("fm/entities").then((x) => { E.entities = x.entities; liveDiag(); }).catch(() => {});
    if (tab().root === "ha" && !E.services) api("fm/services").then((x) => { E.services = x.services; }).catch(() => {});
    if (tab().root === "ha" && !E.secrets) api("fm/secrets").then((x) => { E.secrets = x.secrets; liveDiag(); }).catch(() => {});
  };
  window.fmEditorBusy = () => E.el && !E.el.hidden;
  function switchTab(i) {
    const t0 = tab(); const ta = E.el.querySelector(".ed-ta");
    if (t0 && ta) { t0.text = ta.value; t0.scroll = ta.scrollTop; t0.sel = [ta.selectionStart, ta.selectionEnd]; }
    E.cur = i; render();
    const t = tab(); const ta2 = E.el.querySelector(".ed-ta");
    ta2.value = t.text; ta2.scrollTop = t.scroll; ta2.setSelectionRange(t.sel[0], t.sel[1]); ta2.focus();
    paint(); liveCheck(); liveDiag();
  }
  function render() {
    const { svg } = K(); const t = tab();
    const isHa = t.root === "ha" || E.tabs.some((x) => x.root === "ha");
    E.el.innerHTML = `
      <div class="ed-top">
        <div class="ed-tabs">${E.tabs.map((x, k) => `<div class="ed-tab ${k === E.cur ? "on" : ""}" data-e="tab" data-k="${k}" title="${esc(x.path)}">
          <span class="notr">${esc(x.name)}</span>${x.text !== x.saved ? '<i class="ed-dirty"></i>' : ""}<button data-e="close" data-k="${k}" aria-label="Schließen">✕</button></div>`).join("")}</div>
        <div class="ed-tools">
          <button class="fm-btn ${E.grepOpen ? "on" : ""}" data-e="grep" title="In Dateien suchen (Strg+Umschalt+F)">${svg("search", 14)}<span class="ed-l">In Dateien</span></button>
          <button class="fm-btn" data-e="find" title="Suchen/Ersetzen (Strg+F / Strg+H)">${svg("search", 14)}<span class="ed-l">Suchen</span></button>
          <button class="fm-btn" data-e="hist" title="Frühere Fassungen">${svg("clock", 14)}<span class="ed-l">Verlauf</span></button>
          ${isHa ? `<div class="fm-seg ed-ha" title="Home Assistant"><button data-e="ha-check">Konfiguration prüfen</button><button data-e="ha-reload">YAML neu laden</button><button data-e="ha-restart">Neu starten</button></div>` : ""}
          <button class="fm-btn primary" data-e="save" title="Speichern (Strg+S)" ${t.writable ? "" : "disabled"}>${svg("down", 14)} Speichern</button>
          <button class="fm-btn round" data-e="exit" title="Editor schließen (Esc)" aria-label="Schließen">${svg("x", 15)}</button></div>
      </div>
      <div class="ed-main">
        ${E.grepOpen ? `<div class="ed-grep">${grepHtml()}</div>` : ""}
        <div class="ed-col">
          <div class="ed-path notr">${esc(K().rootName(t.root))} › ${esc(t.path.split("/").join(" › "))}${t.writable ? "" : ' <span class="badge">nur lesen</span>'}</div>
          <div class="ed-find" ${E.find ? "" : "hidden"}>${findHtml()}</div>
          <div class="ed-wrap">
            <div class="ed-gutter"><div class="ed-lines"></div></div>
            <div class="ed-code"><pre class="ed-pre ed-guides" aria-hidden="true"></pre><pre class="ed-pre ed-diag" aria-hidden="true"></pre><pre class="ed-pre ed-hl lang-${t.lang}" aria-hidden="true"></pre><textarea class="ed-ta" spellcheck="false" autocapitalize="off" autocomplete="off" ${t.writable ? "" : "readonly"}></textarea></div>
            <div class="ed-ac" hidden></div><div class="ed-hint" hidden></div>
          </div>
          <div class="ed-status"><span class="ed-pos"></span><span class="ed-chk"></span><span class="ed-probs" title="Hinweise – Klick springt zum nächsten (F8)"></span><span style="flex:1"></span>
            <span>${LANG_TXT[t.lang] || "Text"}</span><span>${t.enc === "utf-8-sig" ? "UTF-8 (BOM)" : t.enc.toUpperCase()}</span><span>${t.eol === "\r\n" ? "CRLF" : "LF"}</span></div>
        </div>
      </div>`;
  }
  function findHtml() {
    const f = E.find || {};
    return `<input type="text" class="ed-fq" placeholder="Suchen" value="${esc(f.q || "")}">
      <button class="fm-btn xs ${f.case ? "on" : ""}" data-e="f-case" title="Groß/klein beachten">Aa</button><button class="fm-btn xs ${f.re ? "on" : ""}" data-e="f-re" title="Regulärer Ausdruck">.*</button>
      <span class="ed-fc"></span><button class="fm-btn xs" data-e="f-prev" title="Vorheriger (Umschalt+Enter)">↑</button><button class="fm-btn xs" data-e="f-next" title="Nächster (Enter)">↓</button>
      <input type="text" class="ed-fr" placeholder="Ersetzen durch" value="${esc(f.r || "")}" ${f.replace ? "" : "hidden"}>
      ${f.replace ? `<button class="fm-btn xs" data-e="f-rep">Ersetzen</button><button class="fm-btn xs" data-e="f-repall">Alle ersetzen</button>` : `<button class="fm-btn xs" data-e="f-showrep">Ersetzen …</button>`}
      <button class="fm-btn xs" data-e="f-close" aria-label="Schließen">✕</button>`;
  }
  function grepHtml() {
    const g = E.grep || {};
    const res = g.results || [];
    const byFile = new Map(); for (const r of res) { if (!byFile.has(r.path)) byFile.set(r.path, []); byFile.get(r.path).push(r); }
    return `<div class="ed-gh"><b>In Dateien suchen</b><span class="muted">${esc(g.where || "")}</span></div>
      <input type="text" class="ed-gq" placeholder="Text oder Entität, z. B. light.flur" value="${esc(g.q || "")}">
      <div class="row" style="gap:4px"><button class="fm-btn xs ${g.case ? "on" : ""}" data-e="g-case">Aa</button><button class="fm-btn xs ${g.re ? "on" : ""}" data-e="g-re">.*</button>
        <button class="fm-btn xs primary" data-e="g-go">Suchen</button></div>
      <div class="ed-gres">${g.busy ? '<div class="muted">Sucht …</div>' : g.results ? (res.length ? [...byFile].map(([p, rs]) => `<div class="ed-gf notr">${esc(p)} <span class="muted">${rs.length}</span></div>` +
        rs.map((r) => `<div class="ed-gr" data-e="g-open" data-p="${esc(p)}" data-l="${r.line}"><span>${r.line}</span><span class="notr">${esc(r.text.trim())}</span></div>`).join("")).join("")
        + (g.partial ? '<div class="muted small">Es werden nicht alle Treffer gezeigt.</div>' : "") : `<div class="muted">Nichts gefunden (${g.files || 0} Dateien durchsucht).</div>`) : ""}</div>`;
  }

  // ------------------------------------------------------------ Darstellung des Textes
  let painting = false;
  function paint() {
    if (painting) return; painting = true;
    requestAnimationFrame(() => {
      painting = false;
      const t = tab(); if (!t || !E.el) return;
      const ta = E.el.querySelector(".ed-ta"); const pre = E.el.querySelector(".ed-hl");
      t.text = ta.value;
      pre.innerHTML = highlight(t.text, t.lang) + "\n";
      const gd = E.el.querySelector(".ed-guides");
      if (gd && gd._src !== t.text) { gd.innerHTML = guides(t.text); gd._src = t.text; }
      paintDiag();
      const n = t.text.split("\n").length;
      const lines = E.el.querySelector(".ed-lines");
      if (lines._n !== n || lines._err !== (t.check && t.check.line)) {
        let h = ""; const err = t.check && !t.check.ok ? t.check.line : -1;
        for (let k = 1; k <= n; k++) h += k === err ? `<b>${k}</b>\n` : k + "\n";
        lines.innerHTML = h; lines._n = n; lines._err = err;
      }
      sync(); pos(); dirtyMark();
    });
  }
  // Einrückung sichtbar wie in VS Code (indent-rainbow): farbige Bänder je Stufe, Leerzeichen als Punkte,
  // falsche Einrückung rot, Leerzeichen am Zeilenende als Punkte
  function guides(text) {
    const unit = IND().length;
    const lines = text.split("\n");
    const lead = lines.map((l) => { if (!l.trim()) return -1; let n = 0; for (const c of l) { if (c === " ") n++; else if (c === "\t") n += unit; else break; } return n; });
    let next = 0;
    for (let k = lead.length - 1; k >= 0; k--) { if (lead[k] < 0) lead[k] = -1 - next; else next = lead[k]; }
    let prev = 0; const out = [];
    for (let k = 0; k < lines.length; k++) {
      const l = lines[k];
      let n = lead[k]; const blank = n < 0;
      if (blank) n = Math.min(prev, -1 - n); else prev = n;
      let h = "";
      if (!blank) {
        const ws = l.match(/^[ \t]*/)[0];
        const bad = ws.includes("\t") || ws.length % unit;
        if (bad && tab().lang === "yaml") h += `<span class="ig bad">${ws.replace(/\t/g, "→ ").replace(/ /g, "·")}</span>`;
        else for (let i = 0; i < Math.floor(ws.length / unit); i++) h += `<span class="ig l${i % 4}">${"·".repeat(unit)}</span>`;
        const rest = l.slice(ws.length); const tr = rest.match(/[ \t]+$/);
        if (tr && rest.trim()) h += " ".repeat(rest.length - tr[0].length) + `<span class="tw">${"·".repeat(tr[0].length)}</span>`;
      } else {
        for (let i = 0; i < Math.floor(n / unit); i++) h += `<span class="ig l${i % 4}">${" ".repeat(unit)}</span>`;
      }
      out.push(h);
    }
    return out.join("\n") + "\n";
  }

  // ------------------------------------------------------------ Hinweise (Fehler, Warnungen, Korrekturvorschläge)
  const DOMAINS = new Set("alarm_control_panel automation binary_sensor button calendar camera climate counter cover device_tracker event fan group humidifier image input_boolean input_button input_datetime input_number input_select input_text lawn_mower light lock media_player notify number person remote scene schedule script select sensor siren sun switch text time timer todo tts update vacuum valve water_heater weather zone".split(" "));
  function lev(a, b) {
    if (Math.abs(a.length - b.length) > 6) return 99;
    const d = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) { let p = d[0]; d[0] = i;
      for (let j = 1; j <= b.length; j++) { const t2 = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, p + (a[i - 1] === b[j - 1] ? 0 : 1)); p = t2; } }
    return d[b.length];
  }
  function closestEntity(id) {
    if (!E.entities) return null;
    const dom = id.split(".")[0]; let best = null, bd = 99;
    for (const x of E.entities) { if (!x.id.startsWith(dom + ".")) continue; const dd = lev(id, x.id); if (dd < bd) { bd = dd; best = x; } }
    return best && bd <= Math.max(2, Math.floor(id.length / 4)) ? best : null;
  }
  // Liste der Hinweise für den aktuellen Text: {line (1-basiert), col, len, sev, msg, fix: {label, line, from, to, text}}
  function diagnose(t) {
    const out = [];
    const c = t.check;
    if (c && !c.ok && c.line) out.push({ line: c.line, col: c.col || 1, len: 0, sev: "err", msg: c.error || "Fehler" });
    if (t.lang !== "yaml") return out;
    const lines = t.text.split("\n");
    const ents = E.entities ? new Set(E.entities.map((x) => x.id)) : null;
    const secrets = E.secrets ? new Set(E.secrets) : null;
    const seen = [];   // je Einrückung: Schlüssel im aktuellen Block
    let inBlock = false;
    for (let k = 0; k < lines.length; k++) {
      const l = lines[k]; const n = k + 1;
      if (/^\s*#/.test(l) || !l.trim()) continue;
      if (/^\s*[|>][-+]?\s*$/.test(l.split(":").pop() || "")) inBlock = true;
      const ws = l.match(/^[ \t]*/)[0];
      if (ws.includes("\t")) out.push({ line: n, col: 1, len: ws.length, sev: "err", msg: "Tabulator in YAML nicht erlaubt – Leerzeichen verwenden",
        fix: { label: "Durch Leerzeichen ersetzen", line: n, from: 0, to: ws.length, text: ws.replace(/\t/g, "  ") } });
      else if (ws.length % 2) out.push({ line: n, col: 1, len: ws.length, sev: "warn", msg: "Ungerade Einrückung – üblich sind 2 Leerzeichen je Stufe" });
      const code = l.replace(/\s+#.*$/, "");
      // „key:value“ ohne Leerzeichen (keine URL/Zeit)
      const m1 = code.match(/^(\s*(?:- )?)([A-Za-z_][\w-]*):([^\s:/"'].*)$/);
      if (m1) out.push({ line: n, col: m1[1].length + m1[2].length + 2, len: 1, sev: "warn", msg: "Nach dem Doppelpunkt fehlt ein Leerzeichen",
        fix: { label: "Leerzeichen einfügen", line: n, from: m1[1].length + m1[2].length + 1, to: m1[1].length + m1[2].length + 1, text: " " } });
      // veraltet: service → action
      const m2 = code.match(/^(\s*(?:- )?)service:(\s)/);
      if (m2) out.push({ line: n, col: m2[1].length + 1, len: 7, sev: "info", msg: "„service:“ heißt seit HA 2024.8 „action:“",
        fix: { label: "In „action:“ ändern", line: n, from: m2[1].length, to: m2[1].length + 8, text: "action:" } });
      // doppelte Schlüssel auf gleicher Ebene
      const mi = code.match(/^(\s*)- /);
      if (mi) seen.length = Math.min(seen.length, mi[1].length + 2);   // neuer Listeneintrag: neuer Block
      const mk = code.match(/^(\s*(?:- )?)([A-Za-z_][\w-]*):(\s|$)/);
      if (mk) {
        const d = mk[1].length; seen.length = d + 1;
        const set = seen[d] || (seen[d] = new Set());
        if (set.has(mk[2])) out.push({ line: n, col: d + 1, len: mk[2].length, sev: "warn", msg: `Schlüssel „${mk[2]}“ kommt in diesem Block doppelt vor – nur der letzte gilt` });
        set.add(mk[2]);
      }
      // unbekannte Entitäten
      if (ents && ents.size && !/\{[{%]/.test(code)) {
        for (const m of code.matchAll(/(?<![\w.!$-])([a-z_]+)\.([a-z0-9_]+)(?![\w.(])/g)) {
          if (!DOMAINS.has(m[1]) || ents.has(m[0]) || /^\s*(?:- )?(action|service|platform|trigger|condition|event_type|unique_id|icon|name)\s*:/.test(code)) continue;
          if (m[1] === "notify" || m[1] === "tts" || m[1] === "script" && /^\s*(?:- )?action:/.test(code)) continue;
          const sug = closestEntity(m[0]);
          out.push({ line: n, col: m.index + 1, len: m[0].length, sev: "warn", msg: `Entität „${m[0]}“ gibt es nicht` + (sug ? ` – meintest du „${sug.id}“?` : ""),
            fix: sug ? { label: `„${sug.id}“ übernehmen`, line: n, from: m.index, to: m.index + m[0].length, text: sug.id } : null });
        }
      }
      // !secret, den es nicht gibt
      const ms = code.match(/!secret\s+([A-Za-z0-9_.-]+)/);
      if (ms && secrets && secrets.size && !secrets.has(ms[1])) out.push({ line: n, col: code.indexOf(ms[1]) + 1, len: ms[1].length, sev: "warn", msg: `„${ms[1]}“ steht nicht in secrets.yaml` });
    }
    void inBlock;
    return out;
  }
  let diagT = 0;
  function liveDiag() { clearTimeout(diagT); diagT = setTimeout(() => { const t = tab(); if (!t || !E.el) return; t.diag = diagnose(t); paintDiag(); hint(); }, 250); }
  function paintDiag() {
    const t = tab(); const el = E.el && E.el.querySelector(".ed-diag"); if (!t || !el) return;
    const ds = t.diag || []; const lines = t.text.split("\n"); const by = new Map();
    for (const d of ds) { if (!by.has(d.line)) by.set(d.line, []); by.get(d.line).push(d); }
    const out = [];
    for (let k = 0; k < lines.length; k++) {
      const list = by.get(k + 1);
      if (!list) { out.push(""); continue; }
      const l = lines[k]; const worst = list.some((d) => d.sev === "err") ? "err" : list.some((d) => d.sev === "warn") ? "warn" : "info";
      // Text unsichtbar nachbauen, betroffene Stelle wellig unterstreichen, Meldung ans Zeilenende (wie Error Lens)
      const marks = list.map((d) => [Math.max(0, d.col - 1), d.len ? d.col - 1 + d.len : l.length, d.sev]).sort((a, b) => a[0] - b[0]);
      let h = "", p = 0;
      for (const [a, b, sev] of marks) { if (a < p) continue; h += escH(l.slice(p, a)) + `<span class="sq ${sev}">${escH(l.slice(a, Math.max(a + 1, b))) || " "}</span>`; p = Math.max(a + 1, b); }
      h += escH(l.slice(p));
      out.push(h + `<span class="lens ${worst}">    ${escH((window.t || String)(list[0].msg))}${list.length > 1 ? ` (+${list.length - 1})` : ""}</span>`);
    }
    el.innerHTML = out.join("\n") + "\n";
    const pr = E.el.querySelector(".ed-probs");
    if (pr) { const e = ds.filter((d) => d.sev === "err").length, w = ds.filter((d) => d.sev === "warn").length, i2 = ds.length - e - w;
      pr.innerHTML = ds.length ? `${e ? `<b class="err">✗ ${e}</b>` : ""}${w ? `<b class="warn">⚠ ${w}</b>` : ""}${i2 ? `<b class="info">ℹ ${i2}</b>` : ""}` : ""; }
  }
  // Hinweis zur Zeile mit dem Cursor – mit Korrektur zum Anklicken (oder Strg+.)
  function hint() {
    const t = tab(); const box = E.el && E.el.querySelector(".ed-hint"); if (!t || !box) return;
    const ta = E.el.querySelector(".ed-ta"); const ln = ta.value.slice(0, ta.selectionStart).split("\n").length;
    const d = (t.diag || []).find((x) => x.line === ln);
    if (!d) { box.hidden = true; E.hintD = null; return; }
    E.hintD = d;
    box.className = "ed-hint " + d.sev;
    box.innerHTML = `<span class="notr">${escH(d.msg)}</span>${d.fix ? `<button data-e="fix">💡 ${escH(d.fix.label)}</button><small>Strg+.</small>` : ""}`;
    const lh = parseFloat(getComputedStyle(ta).lineHeight) || 20;
    box.style.top = Math.max(4, Math.min(ta.clientHeight - 30, ln * lh - ta.scrollTop + 12)) + "px";
    box.hidden = false;
  }
  function applyFix(d) {
    if (!d || !d.fix) return;
    const ta = E.el.querySelector(".ed-ta"); const lines = ta.value.split("\n");
    let p = 0; for (let k = 0; k < d.fix.line - 1; k++) p += lines[k].length + 1;
    ta.focus(); ta.setSelectionRange(p + d.fix.from, p + d.fix.to); replaceSel(ta, d.fix.text);
    paint(); liveCheck(); liveDiag();
  }
  function nextProblem() {
    const t = tab(); const ds = (t.diag || []).slice().sort((a, b) => a.line - b.line); if (!ds.length) return;
    const ta = E.el.querySelector(".ed-ta"); const ln = ta.value.slice(0, ta.selectionStart).split("\n").length;
    const d = ds.find((x) => x.line > ln) || ds[0]; goLine(d.line, d.col); hint();
  }
  function sync() {
    const ta = E.el.querySelector(".ed-ta"); const pre = E.el.querySelector(".ed-hl"); const g = E.el.querySelector(".ed-lines");
    pre.style.transform = `translate(${-ta.scrollLeft}px, ${-ta.scrollTop}px)`;
    const gd = E.el.querySelector(".ed-guides"); if (gd) gd.style.transform = pre.style.transform;
    const dg = E.el.querySelector(".ed-diag"); if (dg) dg.style.transform = pre.style.transform;
    const hb = E.el.querySelector(".ed-hint"); if (hb && !hb.hidden) hint();
    g.style.transform = `translateY(${-ta.scrollTop}px)`;
  }
  function pos() {
    const ta = E.el.querySelector(".ed-ta"); const before = ta.value.slice(0, ta.selectionStart);
    const ln = before.split("\n").length, col = before.length - before.lastIndexOf("\n");
    const sel = ta.selectionEnd - ta.selectionStart;
    E.el.querySelector(".ed-pos").textContent = `Zeile ${ln}, Spalte ${col}${sel ? ` (${sel} ausgewählt)` : ""}`;
    if (E._hl !== ln) { E._hl = ln; hint(); }
  }
  function dirtyMark() {
    const t = tab(); const el = E.el.querySelectorAll(".ed-tab")[E.cur]; if (!el) return;
    const d = t.text !== t.saved; const has = el.querySelector(".ed-dirty");
    if (d && !has) el.querySelector("span").insertAdjacentHTML("afterend", '<i class="ed-dirty"></i>');
    if (!d && has) has.remove();
  }
  let chkT = null;
  function liveCheck() {
    clearTimeout(chkT);
    chkT = setTimeout(async () => {
      const t = tab(); if (!t || !["yaml", "json", "python"].includes(t.lang)) { showCheck(null); return; }
      try { t.check = await api("fm/check", { path: t.path, text: E.el.querySelector(".ed-ta").value }); } catch (e) { t.check = null; }
      showCheck(t.check); E.el.querySelector(".ed-lines")._n = -1; t.diag = diagnose(t); paint(); hint();
    }, 700);
  }
  function showCheck(c) {
    const el = E.el && E.el.querySelector(".ed-chk"); if (!el) return;
    el.className = "ed-chk " + (c ? (c.ok ? "ok" : "bad") : "");
    el.innerHTML = !c || !c.kind ? "" : c.ok ? `✓ ${c.kind} in Ordnung` : `✗ ${c.kind}: Zeile ${c.line || "?"}${c.col ? ", Spalte " + c.col : ""} – <span class="notr">${esc(c.error || "")}</span>`;
    el.dataset.line = c && !c.ok ? c.line || "" : "";
  }
  function goLine(n, col = 1) {
    const ta = E.el.querySelector(".ed-ta"); const lines = ta.value.split("\n");
    n = Math.max(1, Math.min(lines.length, n));
    let p = 0; for (let k = 0; k < n - 1; k++) p += lines[k].length + 1;
    p += Math.max(0, col - 1);
    ta.focus(); ta.setSelectionRange(p, p);
    const lh = parseFloat(getComputedStyle(ta).lineHeight) || 19;
    ta.scrollTop = Math.max(0, (n - 1) * lh - ta.clientHeight / 3);
    sync(); pos();
  }

  // ------------------------------------------------------------ Bearbeiten
  function replaceSel(ta, text, selStart, selEnd) {
    ta.focus();
    // execCommand hält den Rückgängig-Verlauf des Browsers intakt
    if (!document.execCommand("insertText", false, text)) ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, "end");
    if (selStart != null) ta.setSelectionRange(selStart, selEnd ?? selStart);
    paint();
  }
  function lineRange(ta) {
    const v = ta.value; const s = v.lastIndexOf("\n", ta.selectionStart - 1) + 1;
    let e = v.indexOf("\n", ta.selectionEnd - (ta.selectionEnd > ta.selectionStart && v[ta.selectionEnd - 1] === "\n" ? 1 : 0));
    if (e < 0) e = v.length;
    return [s, e];
  }
  const IND = () => (tab().lang === "python" ? "    " : "  ");
  function indent(ta, out) {
    const [s, e] = lineRange(ta); const v = ta.value; const block = v.slice(s, e); const ind = IND();
    const lines = block.split("\n");
    const res = lines.map((l) => (out ? l.replace(new RegExp("^( {1," + ind.length + "}|\\t)"), "") : ind + l)).join("\n");
    ta.setSelectionRange(s, e); replaceSel(ta, res, s, s + res.length);
  }
  function toggleComment(ta) {
    const c = COMMENT[tab().lang]; if (!c) return;
    const [s, e] = lineRange(ta); const lines = ta.value.slice(s, e).split("\n");
    const all = lines.filter((l) => l.trim()).every((l) => l.trimStart().startsWith(c));
    const res = lines.map((l) => { if (!l.trim()) return l; const m = l.match(/^(\s*)(.*)$/); return all ? m[1] + m[2].replace(new RegExp("^" + c.replace(/\//g, "\\/") + " ?"), "") : m[1] + c + " " + m[2]; }).join("\n");
    ta.setSelectionRange(s, e); replaceSel(ta, res, s, s + res.length);
  }
  function newline(ta) {
    const v = ta.value; const s = v.lastIndexOf("\n", ta.selectionStart - 1) + 1;
    const line = v.slice(s, ta.selectionStart); let ind = line.match(/^\s*/)[0];
    const lang = tab().lang; const trimmed = line.trimEnd();
    if ((lang === "yaml" && /:$/.test(trimmed)) || (lang === "python" && /:$/.test(trimmed)) || (["json", "js", "css"].includes(lang) && /[{[(]$/.test(trimmed))) ind += IND();
    else if (lang === "yaml" && /^\s*- /.test(line) && !/^\s*- \S.*:\s*\S/.test(line) && trimmed !== "-") ind = line.match(/^\s*/)[0] + (/^\s*- \S+:\s*$/.test(line) ? "    " : "");
    if (lang === "yaml" && /^\s*- [\w-]+:\s*\S/.test(line)) ind = line.match(/^\s*/)[0] + "  ";
    replaceSel(ta, "\n" + ind);
  }

  // ------------------------------------------------------------ Vorschläge beim Tippen (wie in VS Code mit der HA-Erweiterung)
  // Entitäten (nach entity_id:, in Listen oder sobald „domain.“ getippt wird), Aktionen (nach action:/service:),
  // YAML-Tags (!secret, !include …), Namen aus secrets.yaml und übliche HA-Schlüssel am Zeilenanfang.
  const TAGS = [["!secret", "Wert aus secrets.yaml"], ["!include", "Datei einbinden"], ["!include_dir_list", "Ordner als Liste"],
    ["!include_dir_merge_list", "Ordner zu einer Liste zusammenführen"], ["!include_dir_named", "Ordner als Wörterbuch"],
    ["!include_dir_merge_named", "Ordner zu einem Wörterbuch zusammenführen"], ["!env_var", "Umgebungsvariable"], ["!input", "Eingabe eines Blueprints"]];
  const KEYS = ("alias description mode triggers trigger conditions condition actions action entity_id device_id area_id target data "
    + "platform state to from for event event_type event_data at minutes hours seconds offset above below attribute value_template "
    + "template unique_id name icon unit_of_measurement device_class state_class availability attributes sequence variables choose "
    + "default delay wait_template wait_for_trigger timeout continue_on_timeout repeat count while until parallel if then else enabled "
    + "id response_variable stop sensor binary_sensor switch light automation script scene input_boolean input_number input_select "
    + "input_text input_datetime counter timer group homeassistant default_config frontend http recorder logger mqtt").split(" ");
  function charW(ta) {
    if (E._cw) return E._cw;
    const c = document.createElement("canvas").getContext("2d"); const cs = getComputedStyle(ta);
    c.font = `${cs.fontSize} ${cs.fontFamily}`; E._cw = c.measureText("MMMMMMMMMM").width / 10 || 7.8; return E._cw;
  }
  function acShow(force) {
    const ta = E.el.querySelector(".ed-ta"); const box = E.el.querySelector(".ed-ac");
    const t = tab(); if (t.lang !== "yaml" || ta.selectionStart !== ta.selectionEnd) { box.hidden = true; return; }
    const p = ta.selectionStart; const ls = ta.value.lastIndexOf("\n", p - 1) + 1; const line = ta.value.slice(ls, p);
    let w = "", items = [];
    let m;
    if ((m = line.match(/!secret\s+([A-Za-z0-9_.-]*)$/)) && E.secrets) {
      w = m[1]; items = E.secrets.filter((x) => x.toLowerCase().includes(w.toLowerCase())).map((x) => ({ label: x, detail: "secrets.yaml", insert: x, kind: "S" }));
    } else if ((m = line.match(/(?:^|\s)(![a-z_]*)$/))) {
      w = m[1]; items = TAGS.filter(([k]) => k.startsWith(w)).map(([k, d]) => ({ label: k, detail: d, insert: k + " ", kind: "T" }));
    } else if ((m = line.match(/^\s*(?:- )?(?:action|service):\s*([a-z_]*\.?[a-z0-9_]*)$/)) && E.services) {
      w = m[1]; if (!w && !force && !/:\s$/.test(line)) { box.hidden = true; return; }
      items = E.services.filter((x) => x.id.startsWith(w) || (w.length > 1 && (x.id.includes(w) || x.name.toLowerCase().includes(w.toLowerCase())))).map((x) => ({ label: x.id, detail: x.name, insert: x.id, kind: "A" }));
    } else if (E.entities && ((m = line.match(/([a-z_]+\.[a-z0-9_]*)$/)) || ((m = line.match(/(?:entity_id|entity|entities)\s*:\s*([a-z0-9_ ]*)$|^\s*-\s+([a-z0-9_]{2,})$/)) && /entity|^\s*-/.test(line)))) {
      w = (m[1] || m[2] || "").trim();
      if (!w && !force) { box.hidden = true; return; }
      const wl = w.toLowerCase();
      items = E.entities.filter((x) => x.id.startsWith(wl) || (wl.length > 1 && (x.id.includes(wl) || x.name.toLowerCase().includes(wl))))
        .map((x) => ({ label: x.id, detail: x.name, insert: x.id, kind: "E" }));
    } else if ((m = line.match(/^(\s*(?:- )?)([a-z_]{2,})$/)) || (force && (m = line.match(/^(\s*(?:- )?)([a-z_]*)$/)))) {
      w = m[2]; items = KEYS.filter((k) => k.startsWith(w) && k !== w).map((k) => ({ label: k + ":", detail: "Schlüssel", insert: k + ": ", kind: "K" }));
    }
    items = items.slice(0, 50);
    if (!items.length) { box.hidden = true; E.ac = null; return; }
    E.ac = { w, list: items, i: 0, pos: p };
    box.innerHTML = items.map((x, k) => `<div class="ed-aci ${k === 0 ? "on" : ""}" data-e="ac" data-k="${k}"><i class="k${x.kind}">${x.kind}</i><b class="notr">${escH(x.label)}</b><span class="notr">${escH(x.detail || "")}</span></div>`).join("");
    const before = ta.value.slice(0, p); const ln = before.split("\n").length; const col = p - ls - w.length;
    const lh = parseFloat(getComputedStyle(ta).lineHeight) || 20; const cw = charW(ta);
    box.style.top = Math.min(ta.clientHeight - 60, ln * lh - ta.scrollTop + 12) + "px";
    box.style.left = Math.max(4, Math.min(ta.clientWidth - 420, 66 + col * cw - ta.scrollLeft)) + "px";
    box.hidden = false;
  }
  function acPick(k) {
    const ta = E.el.querySelector(".ed-ta"); const a = E.ac; if (!a) return;
    const x = a.list[k]; const p = ta.selectionStart;
    if (p !== a.pos) { E.el.querySelector(".ed-ac").hidden = true; E.ac = null; return; }   // Cursor inzwischen woanders
    ta.setSelectionRange(p - a.w.length, p); replaceSel(ta, x.insert);
    E.el.querySelector(".ed-ac").hidden = true; E.ac = null;
    paint(); liveCheck(); liveDiag();
    if (x.kind === "T" && x.label === "!secret") acShow(true);
  }

  // ------------------------------------------------------------ Suchen / Ersetzen
  function findRe() {
    const f = E.find; if (!f || !f.q) return null;
    try { return new RegExp(f.re ? f.q : f.q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "g" + (f.case ? "" : "i") + "m"); } catch (e) { return null; }
  }
  function findStep(dir) {
    const ta = E.el.querySelector(".ed-ta"); const re = findRe(); const cnt = E.el.querySelector(".ed-fc");
    if (!re) { cnt.textContent = ""; return; }
    const all = [...ta.value.matchAll(re)].filter((m) => m[0].length);
    if (!all.length) { cnt.textContent = "keine Treffer"; return; }
    const from = dir > 0 ? ta.selectionEnd : ta.selectionStart;
    let idx = dir > 0 ? all.findIndex((m) => m.index >= from) : [...all].reverse().findIndex((m) => m.index < from);
    if (dir < 0 && idx >= 0) idx = all.length - 1 - idx;
    if (idx < 0) idx = dir > 0 ? 0 : all.length - 1;
    const m = all[idx];
    ta.focus(); ta.setSelectionRange(m.index, m.index + m[0].length);
    const ln = ta.value.slice(0, m.index).split("\n").length; const lh = parseFloat(getComputedStyle(ta).lineHeight) || 19;
    if (ln * lh < ta.scrollTop + lh || ln * lh > ta.scrollTop + ta.clientHeight - lh) ta.scrollTop = Math.max(0, ln * lh - ta.clientHeight / 3);
    sync(); pos();
    cnt.textContent = `${idx + 1} von ${all.length}`;
    E.el.querySelector(".ed-fq").focus();
  }
  function replaceOne() {
    const ta = E.el.querySelector(".ed-ta"); const re = findRe(); if (!re) return;
    const sel = ta.value.slice(ta.selectionStart, ta.selectionEnd);
    const one = new RegExp("^(?:" + re.source + ")$", re.flags.replace("g", ""));
    if (sel && one.test(sel)) replaceSel(ta, E.find.re ? sel.replace(one, E.find.r || "") : (E.find.r || ""));
    findStep(1);
  }
  function replaceAll() {
    const ta = E.el.querySelector(".ed-ta"); const re = findRe(); if (!re) return;
    const n = (ta.value.match(re) || []).length; if (!n) return;
    const nv = ta.value.replace(re, E.find.re ? (E.find.r || "") : () => E.find.r || "");
    ta.setSelectionRange(0, ta.value.length); replaceSel(ta, nv, 0);
    toast(`${n} ersetzt`);
  }

  // ------------------------------------------------------------ Speichern / Schließen
  async function save(force) {
    const t = tab(); const ta = E.el.querySelector(".ed-ta"); t.text = ta.value;
    if (!t.writable) return;
    if (!force && ["yaml", "json", "python"].includes(t.lang)) {
      let c = null; try { c = await api("fm/check", { path: t.path, text: t.text }); } catch (e) { /* egal */ }
      t.check = c; showCheck(c);
      if (c && !c.ok) {
        const r = await md(`<h3>Fehler in der Datei</h3><p>${esc(c.kind)}: Zeile ${c.line || "?"} – <span class="notr">${esc(c.error || "")}</span></p>
          <p class="muted">Mit diesem Fehler startet Home Assistant eventuell nicht richtig.</p>
          <div class="fm-mact"><button class="fm-btn" data-r="goto">Zur Zeile</button><button class="fm-btn" data-r="save">Trotzdem speichern</button><button class="fm-btn primary" data-r="cancel">Abbrechen</button></div>`);
        if (!r) return;
        if (r.v === "goto") { goLine(c.line || 1, c.col || 1); return; }
      }
    }
    let r;
    try { r = await api("fm/write", { root: t.root, path: t.path, text: t.text, mtime: t.mtime, encoding: t.enc, eol: t.eol, force: !!force }); } catch (e) { toast("Fehler: " + e.message); return; }
    if (r.conflict) {
      const a = await md(`<h3>Datei wurde inzwischen geändert</h3><p class="muted">Jemand (oder Home Assistant selbst) hat <b class="notr">${esc(t.name)}</b> seit dem Öffnen geändert.</p>
        <div class="fm-mact col"><button class="fm-btn primary" data-r="over">Meine Fassung speichern</button><button class="fm-btn" data-r="reload">Neu laden (meine Änderungen verwerfen)</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
      if (!a) return;
      if (a.v === "over") return save(true);
      if (a.v === "reload") { const x = await api("fm/read?" + new URLSearchParams({ root: t.root, path: t.path })); t.text = t.saved = x.text; t.mtime = x.mtime; ta.value = x.text; paint(); }
      return;
    }
    t.saved = t.text; t.mtime = r.mtime; dirtyMark();
    toast(t.root === "ha" && t.path.startsWith("config/") && /\.ya?ml$/i.test(t.path) ? "Gespeichert – zum Übernehmen „YAML neu laden“ oder neu starten" : "Gespeichert");
    if (window.fmAfterChange) window.fmAfterChange();
  }
  async function closeTab(k) {
    const t = E.tabs[k]; const ta = E.el.querySelector(".ed-ta"); if (k === E.cur) t.text = ta.value;
    if (t.text !== t.saved) {
      const r = await md(`<h3>Änderungen an <span class="notr">${esc(t.name)}</span> speichern?</h3>
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn" data-r="drop">Verwerfen</button><button class="fm-btn primary" data-r="save">Speichern</button></div>`);
      if (!r) return false;
      if (r.v === "save") { if (k !== E.cur) switchTab(k); await save(); if (tab().text !== tab().saved) return false; }
    }
    E.tabs.splice(k, 1);
    if (!E.tabs.length) { E.cur = -1; E.el.hidden = true; return true; }
    E.cur = Math.min(E.cur > k ? E.cur - 1 : E.cur, E.tabs.length - 1);
    if (E.cur < 0) E.cur = 0;
    const t2 = tab(); render(); const ta2 = E.el.querySelector(".ed-ta"); ta2.value = t2.text; ta2.scrollTop = t2.scroll; paint(); liveCheck();
    return true;
  }
  async function exitAll() {
    const ta = E.el.querySelector(".ed-ta"); if (tab()) tab().text = ta.value;
    const dirty = E.tabs.filter((t) => t.text !== t.saved);
    if (dirty.length) {
      const r = await md(`<h3>${dirty.length} Datei(en) nicht gespeichert</h3><p class="notr muted">${dirty.map((t) => esc(t.name)).join(", ")}</p>
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn" data-r="drop">Verwerfen</button><button class="fm-btn primary" data-r="save">Alle speichern</button></div>`);
      if (!r) return;
      if (r.v === "save") for (let k = 0; k < E.tabs.length; k++) if (E.tabs[k].text !== E.tabs[k].saved) { switchTab(k); await save(); if (tab().text !== tab().saved) return; }
    }
    E.tabs = []; E.cur = -1; E.el.hidden = true;
  }
  window.addEventListener("beforeunload", (e) => { if (E.tabs.some((t) => t.text !== t.saved)) { e.preventDefault(); e.returnValue = ""; } });

  async function history() {
    const t = tab(); let h;
    try { h = await api("fm/history?" + new URLSearchParams({ root: t.root, path: t.path })); } catch (e) { return toast("Fehler: " + e.message); }
    if (!h.versions.length) return toast("Noch keine früheren Fassungen – sie entstehen beim Speichern");
    const r = await md(`<h3>Frühere Fassungen</h3><p class="muted small">Vor jedem Speichern hebt RAIDPool die alte Fassung auf (die letzten 30).</p>
      <div class="fm-picklist">${h.versions.map((v) => `<a data-r="v:${esc(v.id)}">${K().svg("clock", 14)} ${new Date(v.t * 1000).toLocaleString()} <span class="muted">${K().fmtBytes(v.size)}</span></a>`).join("")}</div>
      <div class="fm-mact"><button class="fm-btn" data-r="cancel">Schließen</button></div>`);
    if (!r || !r.v.startsWith("v:")) return;
    const x = await api("fm/history_get?" + new URLSearchParams({ root: t.root, path: t.path, id: r.v.slice(2) }));
    const ta = E.el.querySelector(".ed-ta"); ta.setSelectionRange(0, ta.value.length); replaceSel(ta, x.text, 0);
    toast("Frühere Fassung geladen – mit Speichern übernehmen, mit Strg+Z rückgängig");
  }
  async function haAction(a) {
    if (a === "restart") {
      const r = await md(`<h3>Home Assistant neu starten?</h3><p class="muted">Vorher wird die Konfiguration geprüft.</p>
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn danger primary" data-r="ok">Prüfen und neu starten</button></div>`);
      if (!r) return;
      const c = await api("fm/ha", { action: "check" }).catch((e) => ({ ok: false, message: e.message }));
      if (!c.ok) { await md(`<h3>Konfiguration fehlerhaft</h3><pre class="ed-msg notr">${esc(c.message || "")}</pre><div class="fm-mact"><button class="fm-btn primary" data-r="cancel">OK</button></div>`); return; }
    }
    toast(a === "check" ? "Konfiguration wird geprüft …" : a === "reload" ? "Wird neu geladen …" : "Home Assistant startet neu …");
    let r; try { r = await api("fm/ha", { action: a }); } catch (e) { return toast("Fehler: " + e.message); }
    if (a === "check" && !r.ok) await md(`<h3>Konfiguration fehlerhaft</h3><pre class="ed-msg notr">${esc(r.message || "")}</pre><div class="fm-mact"><button class="fm-btn primary" data-r="cancel">OK</button></div>`);
    else toast(r.message || "Erledigt");
  }
  async function grepRun() {
    const t = tab(); const g = E.grep;
    g.q = E.el.querySelector(".ed-gq").value.trim(); if (!g.q) return;
    const base = t.root === "ha" ? "" : t.path.split("/").slice(0, -1).join("/");
    g.where = t.root === "ha" ? "in Home Assistant" : "im Ordner " + (base || K().rootName(t.root));
    g.busy = true; g.results = null; refreshGrep();
    try { const r = await api("fm/grep?" + new URLSearchParams({ root: t.root, path: base, q: g.q, regex: g.re ? 1 : 0, case: g.case ? 1 : 0 })); Object.assign(g, r); }
    catch (e) { toast("Fehler: " + e.message); g.results = []; }
    g.busy = false; refreshGrep();
  }
  function refreshGrep() { const el = E.el.querySelector(".ed-grep"); if (el) el.innerHTML = grepHtml(); }

  // ------------------------------------------------------------ Ereignisse
  function bind(el) {
    el.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-e]"); if (!b) return;
      const a = b.dataset.e; const ta = el.querySelector(".ed-ta");
      if (a === "tab" && !e.target.closest("[data-e=close]")) switchTab(+b.dataset.k);
      else if (a === "close") { e.stopPropagation(); closeTab(+b.dataset.k); }
      else if (a === "exit") exitAll();
      else if (a === "save") save();
      else if (a === "find") { E.find = E.find || { q: ta.value.slice(ta.selectionStart, ta.selectionEnd) }; const f = el.querySelector(".ed-find"); f.hidden = false; f.innerHTML = findHtml(); el.querySelector(".ed-fq").focus(); }
      else if (a === "f-close") { E.find = null; el.querySelector(".ed-find").hidden = true; ta.focus(); }
      else if (a === "f-next") findStep(1); else if (a === "f-prev") findStep(-1);
      else if (a === "f-case" || a === "f-re") { E.find[a === "f-case" ? "case" : "re"] = !E.find[a === "f-case" ? "case" : "re"]; el.querySelector(".ed-find").innerHTML = findHtml(); findStep(1); }
      else if (a === "f-showrep") { E.find.replace = true; el.querySelector(".ed-find").innerHTML = findHtml(); el.querySelector(".ed-fr").focus(); }
      else if (a === "f-rep") replaceOne(); else if (a === "f-repall") replaceAll();
      else if (a === "hist") history();
      else if (a.startsWith("ha-")) haAction(a.slice(3));
      else if (a === "grep") { E.grepOpen = !E.grepOpen; E.grep = E.grep || {}; const t = tab(); t.text = ta.value; t.scroll = ta.scrollTop; t.sel = [ta.selectionStart, ta.selectionEnd];
        render(); const ta2 = el.querySelector(".ed-ta"); ta2.value = t.text; ta2.scrollTop = t.scroll; paint(); showCheck(t.check); if (E.grepOpen) el.querySelector(".ed-gq").focus(); }
      else if (a === "g-go") grepRun();
      else if (a === "g-case" || a === "g-re") { E.grep[a === "g-case" ? "case" : "re"] = !E.grep[a === "g-case" ? "case" : "re"]; refreshGrep(); }
      else if (a === "g-open") window.fmEditorOpen(tab().root, b.dataset.p, +b.dataset.l);
      else if (a === "ac") acPick(+b.dataset.k);
      else if (a === "fix") applyFix(E.hintD);
    });
    el.addEventListener("input", (e) => {
      if (e.target.classList.contains("ed-ta")) { paint(); liveCheck(); liveDiag(); acShow(false); }
      else if (e.target.classList.contains("ed-fq")) { E.find.q = e.target.value; const ta = el.querySelector(".ed-ta"); ta.setSelectionRange(ta.selectionStart, ta.selectionStart); findStep(1); }
      else if (e.target.classList.contains("ed-fr")) E.find.r = e.target.value;
    });
    el.addEventListener("scroll", (e) => { if (e.target.classList && e.target.classList.contains("ed-ta")) { sync(); el.querySelector(".ed-ac").hidden = true; } }, true);
    el.addEventListener("keyup", (e) => { if (e.target.classList.contains("ed-ta")) pos(); });
    el.addEventListener("mouseup", (e) => { if (e.target.classList.contains("ed-ta")) { pos(); el.querySelector(".ed-ac").hidden = true; E.ac = null; } });
    el.addEventListener("keydown", (e) => {
      const md = root().querySelector(".fm-modal");
      if (md && !md.hidden) { if (e.key === "Escape") { e.preventDefault(); md.click(); } return; }
      const ctrl = e.ctrlKey || e.metaKey; const k = e.key.toLowerCase(); const ta = el.querySelector(".ed-ta");
      const ac = el.querySelector(".ed-ac");
      if (e.target.classList.contains("ed-gq") && e.key === "Enter") { e.preventDefault(); grepRun(); return; }
      if (e.target.classList.contains("ed-fq") || e.target.classList.contains("ed-fr")) {
        if (e.key === "Enter") { e.preventDefault(); if (e.target.classList.contains("ed-fr")) replaceOne(); else findStep(e.shiftKey ? -1 : 1); return; }
        if (e.key === "Escape") { e.preventDefault(); E.find = null; el.querySelector(".ed-find").hidden = true; ta.focus(); return; }
      }
      if (ctrl && k === "s") { e.preventDefault(); save(); return; }
      if (ctrl && k === "f" && e.shiftKey) { e.preventDefault(); el.querySelector("[data-e=grep]").click(); return; }
      if (ctrl && (k === "f" || k === "h")) { e.preventDefault(); E.find = E.find || {}; const s = ta.value.slice(ta.selectionStart, ta.selectionEnd); if (s && !s.includes("\n")) E.find.q = s; if (k === "h") E.find.replace = true;
        const f = el.querySelector(".ed-find"); f.hidden = false; f.innerHTML = findHtml(); el.querySelector(k === "h" && E.find.q ? ".ed-fr" : ".ed-fq").focus(); el.querySelector(".ed-fq").select(); return; }
      if (ctrl && k === "g") { e.preventDefault(); K().askText("Gehe zu Zeile", "", "Gehe").then((v) => { if (v && +v) goLine(+v); }); return; }
      if (ctrl && (k === "/" || e.code === "Slash" || e.key === "#")) { e.preventDefault(); toggleComment(ta); return; }
      if (e.key === "Escape") {
        if (!ac.hidden) { ac.hidden = true; e.preventDefault(); return; }
        if (E.find) { E.find = null; el.querySelector(".ed-find").hidden = true; e.preventDefault(); return; }
        e.preventDefault(); exitAll(); return;
      }
      if (e.target !== ta) return;
      if (!ac.hidden && ["Home", "End", "PageUp", "PageDown", "ArrowLeft", "ArrowRight"].includes(e.key)) { ac.hidden = true; E.ac = null; }
      if (!ac.hidden && E.ac) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); E.ac.i = (E.ac.i + (e.key === "ArrowDown" ? 1 : -1) + E.ac.list.length) % E.ac.list.length;
          ac.querySelectorAll(".ed-aci").forEach((x, i) => x.classList.toggle("on", i === E.ac.i)); return; }
        if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); acPick(E.ac.i); return; }
      }
      if (ctrl && e.code === "Space") { e.preventDefault(); acShow(true); return; }
      if (ctrl && e.key === ".") { e.preventDefault(); applyFix(E.hintD); return; }
      if (e.key === "F8") { e.preventDefault(); nextProblem(); return; }
      if (!ta.readOnly && e.key === "Tab") { e.preventDefault(); if (e.shiftKey || ta.selectionStart !== ta.selectionEnd && ta.value.slice(ta.selectionStart, ta.selectionEnd).includes("\n")) indent(ta, e.shiftKey); else replaceSel(ta, IND()); return; }
      if (!ta.readOnly && e.key === "Enter" && !ctrl && !e.shiftKey && !e.altKey) { e.preventDefault(); newline(ta); return; }
      if (ctrl && k === "d") { e.preventDefault(); const [s, en] = lineRange(ta); const l = ta.value.slice(s, en); ta.setSelectionRange(en, en); replaceSel(ta, "\n" + l); return; }
    });
    el.querySelector && el.addEventListener("click", (e) => { const c = e.target.closest(".ed-chk.bad"); if (c && c.dataset.line) goLine(+c.dataset.line);
      if (e.target.closest(".ed-probs")) nextProblem(); });
  }
})();
