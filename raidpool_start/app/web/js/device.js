// Dieses Gerät: Dateien, Bilder, Videos und Musik gibt es auch ohne Server. Die Windows-App und RAIDPool OS stellen dafür unter
// here.base den Dateimanager dieses Geräts bereit (window.rpDevice). In einem normalen Browser passiert hier nichts.
import { dress } from "./fmlook.js";
import { $, esc, ic, tile, sep, chip, empty, busy, toast, ask, ha, here, bus, emit, rp, q, size, num, C, LS, set, paper, day } from "./core.js";
import { VIEWS, act, open, isOpen, embed, seam, tools, sub, win, put, trail, now } from "./shell.js";
import { viewer, thumbOf } from "./files.js";
const up = (p) => p.split("/").slice(0, -1).join("/"), alone = () => !ha.ok, tell = (m) => { try { window.chrome.webview.postMessage(m); } catch { /* nur in der App */ } };

// ---------- Bilder, Videos und Musik dieses Geräts
const SRC = { photos: [["local:pictures", "Alle Bilder", "image-multiple", C.he, "image,video"]], media: [["local:videos", "Videos", "movie-open", C.ye, "video"], ["local:music", "Musik", "music", C.te, "audio"]] };
const L = { photos: {}, media: {} };
const shot = (r, x, i) => `<button data-a="dvo" data-i="${i}" title="${esc(x.name)}" style="--r:1.4"><img src="${esc(thumbOf(r, x, up(x.path)))}" alt="${esc(x.name)}" loading="lazy" decoding="async">${x.kind === "video" ? `<em class="pl">${ic("play", 22, "#fff")}</em>` : ""}</button>`;
const card = (r, x, i) => `<button class="fc g" data-a="dvo" data-i="${i}" title="${esc(x.name)}"><span class="th">${ic("movie", 60, C.vi)}<img src="${esc(thumbOf(r, x, up(x.path)))}" alt="" loading="lazy" decoding="async"><em class="pl">${ic("play", 24, "#fff")}</em></span><span class="nm"><b>${esc(x.name.replace(/\.[^.]+$/, ""))}</b><small>${size(x.size)}</small></span></button>`;
const song = (x, i) => tile({ i: "music-note", c: C.te, n: x.name.replace(/\.[^.]+$/, ""), s: up(x.path).split("/").join(" › "), r: size(x.size), a: { a: "dvo", i } });
const paint = (k) => { const s = L[k], g = $("#fg", win(k)); if (!g) return; const l = s.dir == null ? s.all : s.all.filter((x) => (x.path.includes("/") ? x.path.split("/")[0] : "") === s.dir); s.l = l; sub(s.dir || s.src[1], k);
  if (!l.length) { g.className = ""; return void (g.innerHTML = empty(s.src[2], "Hier ist noch nichts", `Was du in den Ordner „${{ "local:pictures": "Bilder", "local:videos": "Videos", "local:music": "Musik" }[s.src[0]]}“ legst, steht dann hier.`)); }
  const part = l.slice(0, s.n), rest = l.length > s.n ? '<i id="more"></i>' : "";
  if (k === "photos") { let m = "", h = ""; part.forEach((x, i) => { const t = new Date(x.mtime * 1000).toLocaleDateString("de-DE", { month: "long", year: "numeric" }); if (t !== m) { h += (m ? "</div>" : "") + sep("", t) + '<div class="wl">'; m = t; } h += shot(s.src[0], x, i); }); g.className = "wall"; put(g, h + "</div>" + rest); }
  else if (s.src[4] === "audio") { g.className = ""; put(g, `<div class="two">${part.map(song).join("")}</div>` + rest); } else { g.className = "grid"; put(g, part.map((x, i) => card(s.src[0], x, i)).join("") + rest); }
  s.eye?.disconnect(); const e = $("#more", g); if (e) { s.eye = new IntersectionObserver((z) => { if (z.some((y) => y.isIntersecting)) { s.n += 150; paint(k); } }, { root: g, rootMargin: "1000px" }); s.eye.observe(e); } };
const side = (k) => { const s = L[k], n = new Map(); for (const x of s.all || []) if (x.path.includes("/")) { const d = x.path.split("/")[0]; n.set(d, (n.get(d) || 0) + 1); }
  put($("#fs", win(k)), SRC[k].map((x, i) => `<button class="li ${s.src === x && s.dir == null ? "on" : ""}" data-a="dvs" data-v="${k}" data-i="${i}">${ic(x[2], 20, x[3])}<span>${x[1]}</span>${s.src === x && s.all ? `<small>${num(s.all.length)}</small>` : ""}</button>`).join("") + (n.size ? '<p class="yr">Ordner</p>' + [...n].sort((a, b) => a[0].localeCompare(b[0], "de", { numeric: true })).map(([d, c]) => `<button class="li ${s.dir === d ? "on" : ""}" data-a="dvd" data-v="${k}" data-d="${esc(d)}">${ic("folder", 20, C.bl)}<span>${esc(d)}</span><small>${num(c)}</small></button>`).join("") : "")); };
const go = async (k, src, dir) => { const s = L[k], other = s.src !== src || !s.all, was = [s.src, s.dir]; if (was[0] && $("#fg", win(k))?.childElementCount && (was[0] !== src || was[1] !== dir)) trail(k, () => go(k, ...was)); Object.assign(s, { src, dir, n: 150 }); if (other) { s.all = null; side(k); $("#fg", win(k)).innerHTML = busy(); const me = (s.turn = (s.turn || 0) + 1); let all;
    try { all = (await rp("fm/media?" + q({ root: src[0], path: "", recursive: 1, kinds: src[4] }))).items; } catch { all = []; } if (me !== s.turn) return; s.all = src[4] === "audio" ? all.sort((a, b) => a.path.localeCompare(b.path, "de", { numeric: true })) : all.sort((a, b) => b.mtime - a.mtime); } side(k); paint(k); };
const gallery = (k) => async (b, _a, live) => { tools("", k); b.innerHTML = `<nav id="fs" class="nav" data-t="${k === "photos" ? "Fotos" : "Medien"}"></nav><section><div id="fg"></div></section>`; L[k] = {}; await go(k, SRC[k][0], null); return () => { L[k].eye?.disconnect(); if (!live()) L[k].turn++; }; };
act({ dvs: (e) => go(e.dataset.v, SRC[e.dataset.v][+e.dataset.i], null), dvd: (e) => go(e.dataset.v, L[e.dataset.v].src, e.dataset.d),
  dvo: (e) => { const k = e.closest(".win").querySelector(".body").classList.contains("v-photos") ? "photos" : "media", s = L[k]; viewer(s.src[0], s.l.map((x) => ({ ...x, p: x.path })), +e.dataset.i, $("img", e) || e); } });

// ---------- Suche in den Ordnern dieses Geräts
const PLACES = ["documents", "desktop", "downloads", "pictures", "videos", "music", "offline"]; let hits = [];
const find = async (t, s) => { const l = await Promise.all(PLACES.map((p) => fetch(here.base + "api/fm/search?" + q({ root: "local:" + p, path: "", q: t }), s).then((r) => (r.ok ? r.json() : {})).then((r) => (r.results || []).slice(0, 12).map((x) => ({ ...x, root: "local:" + p })), () => []))); const a = t.toLowerCase(); return (hits = l.flat().sort((x, y) => y.name.toLowerCase().startsWith(a) - x.name.toLowerCase().startsWith(a) || (y.mtime || 0) - (x.mtime || 0)).slice(0, 8)); };
act({ dvhit: (e) => { const x = hits[+e.dataset.i]; dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })); if (alone() && ["image", "video", "audio", "pdf"].includes(x.kind)) return viewer(x.root, [{ ...x, p: x.path }], 0); open("files", null, { root: x.root, path: x.dir ? x.path : up(x.path), sel: x.dir ? "" : x.name }); } });

if (here.on) {
  here.find = find;
  here.rows = (l, row) => sep("laptop", here.name) + `<div class="two">${l.map((x, i) => row({ i: x.dir ? "folder" : { image: "image", video: "movie", audio: "music-note", pdf: "file-pdf-box" }[x.kind] || "file-document-outline", c: C.bl, n: x.name, s: up(x.path).split("/").filter(Boolean).join(" › ") || (x.mtime ? day(x.mtime) : ""), a: { a: "dvhit", i } })).join("")}</div>`;
  // Dateien, Fotos und Medien kommen ohne Server von diesem Gerät. Kennt der Dateimanager hier auch den Server (here.all), bleibt er immer zuständig
  const wrap = (id, when, f) => { const v = VIEWS[id], old = v.open; v.free = true; v.open = (b, a, l) => (when() ? f : old)(b, a, l); };
  wrap("files", () => alone() || here.all, (b, a) => { here.files?.(a); tools("", "files"); sub(alone() ? here.name : here.name + " und Server", "files"); embed(b, here.base + "index.html?" + q({ solo: "files", root: a?.root, path: a?.path, select: a?.sel }), (d) => { seam(d); dress(d); }); });
  wrap("photos", alone, gallery("photos")); wrap("media", alone, gallery("media"));
  bus.addEventListener("ready", () => { for (const id of ["files", "photos", "media"]) if (isOpen(id) && (id !== "files" || !here.all)) open(id, null, {}); });
  // Alles andere braucht den Server und sagt das auch
  document.addEventListener("click", (e) => { const g = e.target.closest?.("[data-go]"), v = g && VIEWS[g.dataset.go]; if (!v || ha.ok || v.free || g.closest(".menu") || document.body.classList.contains("locked")) return; e.preventDefault(); e.stopImmediatePropagation(); toast(`${v.n}: Dafür brauchst du deinen Server`, true); }, true);
  const mark = () => document.body.classList.toggle("alone", alone()); mark(); for (const n of ["net", "ready"]) bus.addEventListener(n, mark);

  // ---------- Windows-App: Sie zeigt die Seite vom Server, solange er da ist, und sonst die mitgelieferte. Beide sollen gleich aussehen
  if (here.app === "win") {
    here.chips = () => (ha.me.offline ? [chip("Ohne Server", { i: "cloud-off-outline", ic: C.or, a: { a: "dvnet" } }), ...(here.free || []).map(([n, f]) => chip(`${n} ${size(f)} frei`, { i: "harddisk", a: { go: "files" } }))] : []);
    act({ dvnet: async () => { if (here.url) { toast("Suche deinen Server"); return tell({ cmd: "start", do: "online" }); } const u = await ask({ t: "Mit deiner Startseite verbinden", s: "Adresse, unter der du sie im Browser öffnest, z. B. https://start.example.com", input: "https://", ok: "Verbinden" }); if (u) tell({ cmd: "start", do: "link", url: u }); } });
    window.rpNoServer = (t) => toast(t || "Dein Server ist gerade nicht erreichbar", true);
    if (here.online) { // Einstellungen und Hintergrund für unterwegs mitgeben
      let t, sent = ""; const give = () => { clearTimeout(t); t = setTimeout(async () => { if (!ha.ok) return; const d = JSON.stringify({ set, name: LS.get("name", ""), icons: LS.get("icons", {}) }); try { if (d !== sent) { await fetch("/x/local/prefs", { method: "POST", headers: { "Content-Type": "application/json" }, body: d }); sent = d; } const p = paper(); if (p?.endsWith(".jpg") && LS.get("bg-here", "") !== p) { const r = await fetch("/x/bg/" + p); if (r.ok && (await fetch("/x/local/bg/" + p, { method: "PUT", body: await r.blob() })).ok) LS.set("bg-here", p); } } catch { /* beim nächsten Mal */ } }, 4000); };
      for (const n of ["ready", "set"]) bus.addEventListener(n, give);
      let gone = 0; setInterval(() => { if (ha.net !== false) { gone = 0; return; } gone ||= Date.now(); if (Date.now() - gone > 12000 && !now()) tell({ cmd: "start", do: "lost" }); }, 4000);
    } else { let back = false, said = false; window.rpBack = () => { back = true; }; setInterval(() => { if (!back) return; if (!now()) { back = false; tell({ cmd: "start", do: "online" }); } else if (!said) { said = true; toast("Dein Server ist wieder da. Schließ das Fenster, dann wechselt die Seite"); } }, 1500); }
  }
}
