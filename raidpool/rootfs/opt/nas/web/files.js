"use strict";
// RAIDPool – Dateimanager (Reiter „Dateien“) im Bubble-Card-Stil:
// Tabs, 1–3 Bereiche nebeneinander, Ordnerbaum, Liste/Details/Kacheln/Fotos/Medien, Ziehen & Ablegen,
// Übertragungen mit Fortschritt, Infobereich, Betrachter mit Vollbild und Playlists.

(() => {
  const LS = {
    get(k, d) { try { const v = localStorage.getItem("rp-fm-" + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("rp-fm-" + k, JSON.stringify(v)); } catch (e) { /* egal */ } },
  };
  const P = {
    vol: "M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11",
    mute: "M4 9h4l5-4v14l-5-4H4zM17 9l5 6M22 9l-5 6",
    folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    share: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM12 11.5a1.5 1.5 0 1 0 0-.01M9 17a3 3 0 0 1 6 0",
    image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9.5h.01",
    person: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20a7.5 7.5 0 0 1 15 0",
    video: "M4 6h12v12H4zM16 10l5-3v10l-5-3",
    audio: "M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
    pdf: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h4",
    doc: "M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 15h7M9 18h5",
    archive: "M4 4h16v4H4zM5 8v12h14V8M10 12h4",
    code: "M8 8l-4 4 4 4M16 8l4 4-4 4M14 5l-4 14",
    file: "M6 3h9l4 4v14H6zM14 3v5h5",
    pool: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
    disk: "M3 12h18v7H3zM5 12l2-7h10l2 7M7 16h.01",
    usb: "M10 2h4v6h-4zM8 8h8v9a4 4 0 0 1-8 0z",
    phone: "M7 3h10a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2",
    sdcard: "M8 3h8l3 3v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6zM9 6v3M12 6v3M15 6v3",
    net: "M12 3v6M5 21h14M12 9a6 6 0 0 0-6 6h12a6 6 0 0 0-6-6zM12 15v6",
    onedrive: "M7 18h11a4 4 0 0 0 .5-8 6 6 0 0 0-11.3-1.6A4.8 4.8 0 0 0 7 18z", gdrive: "M8 4h8l6 10-4 6H6l-4-6zM8 4l6 10M16 4l-6 10M2 14h20", pc: "M3 4h18v12H3zM8 20h8M12 16v4",
    cloud: "M7 18h11a4 4 0 0 0 .5-8 6 6 0 0 0-11.3-1.6A4.8 4.8 0 0 0 7 18z",
    cloudon: "M7 18h11a4 4 0 0 0 .5-8 6 6 0 0 0-11.3-1.6A4.8 4.8 0 0 0 7 18z",
    star: "M12 3l2.8 6 6.2.6-4.7 4.2 1.4 6.2L12 17l-5.7 3 1.4-6.2L3 9.6 9.2 9z", ha: "M3 11 12 4l9 7v9h-6v-6H9v6H3z", clock: "M12 7v5l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
    edit: "M4 20h4l11-11-4-4L4 16zM13 7l4 4", filep: "M6 3h9l4 4v14H6zM14 3v5h5M12 11v6M9 14h6", term: "M3 5h18v14H3zM7 9l3 3-3 3M12 15h5", unzip: "M4 4h16v4H4zM5 8v12h14V8M12 11v6M9 14l3 3 3-3",
    copy: "M8 8h12v12H8zM4 16V4h12", move: "M5 12h14M13 6l6 6-6 6", trash: "M4 7h16M6 7l1 13h10l1-13M9 7V4h6v3",
    down: "M12 3v13M7 11l5 5 5-5M4 21h16", up: "M12 21V8M7 13l5-5 5 5M4 3h16", ren: "M4 20h4l11-11-4-4L4 16z",
    link: "M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
    plus: "M12 5v14M5 12h14", info: "M12 8h.01M11 12h1v5h1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
    play: "M7 4v16l13-8z", pause: "M7 4h4v16H7zM13 4h4v16h-4z", next: "M5 4l10 8-10 8zM17 4h2v16h-2z", prev: "M19 4L9 12l10 8zM5 4h2v16H5z",
    shuffle: "M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5", repeat: "M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3",
    pip: "M3 5h18v14H3zM12 12h7v5h-7z", undo: "M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11", external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6", stripb: "M3 4h18v11H3zM3 18h4M10 18h4M17 18h4", stripr: "M3 4h11v16H3zM17 4h4M17 10h4M17 16h4",
    chevd: "M6 9l6 6 6-6", chevr: "M9 6l6 6-6 6",
    home: "M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z", sort: "M7 4v16M3 16l4 4 4-4M17 20V4M13 8l4-4 4 4", vdet: "M4 6h16M4 10h16M4 14h16M4 18h16", grid4: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", cols: "M3 4h18v16H3zM9 4v16M15 4v16", gallery: "M3 3h8v10H3zM13 3h8v6h-8zM3 15h8v6H3zM13 11h8v10h-8z",
    restore: "M3 12a9 9 0 1 0 2.6-6.4M3 4v5h5", sidebar: "M3 4h18v16H3zM9 4v16",
    ashare: "M18 3a3 3 0 1 0 .01 0zM6 9a3 3 0 1 0 .01 0zM18 15a3 3 0 1 0 .01 0zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4", dots: "M12 5h.01M12 12h.01M12 19h.01",
    sel: "M4 4h16v16H4zM8 12l3 3 5-6",
    full: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5", winfull: "M3 4h18v16H3zM7 10V8h2M17 10V8h-2M7 14v2h2M17 14v2h-2", x: "M6 6l12 12M18 6 6 18", check: "M5 12l5 5L20 7", blank: "M0 0", list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
    one: "M5 4h14v16H5z", two: "M4 4h7v16H4zM13 4h7v16h-7z", three: "M3 4h5v16H3zM9.5 4h5v16h-5zM16 4h5v16h-5z",
    sun: "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
    moon: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z", menu: "M4 6h16M4 12h16M4 18h16", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-3.5-3.5",
    upl: "M12 16V4M7 9l5-5 5 5M4 20h16", mini: "M5 19h14M8 13l4 4 4-4", gear: "M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1M15 4v4M9 10v4M17 16v4", gearOld: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM19 12l2-1-1-3-2 .3-1.4-1.4.3-2-3-1-1 2h-2l-1-2-3 1 .3 2L5.8 7.3 4 7l-1 3 2 1v2l-2 1 1 3 2-.3 1.4 1.4-.3 2 3 1 1-2h2l1 2 3-1-.3-2 1.4-1.4 2 .3 1-3-2-1z",
  };
  const TY = { folder: "#e9b949", image: "#f2994a", video: "#e0565b", audio: "#a875e8", pdf: "#e5484d", doc: "#4f8ef7",
    archive: "#8e95a3", code: "#2fb3a1", file: "#8e95a3", pool: "#3d9df3", disk: "#8e95a3", usb: "#2fb3a1", net: "#a875e8", share: "#2fb380", onedrive: "#2f7fe0", cloud: "#3d9df3", gdrive: "#34a853", pc: "#4f8ef7", star: "#f2b84b", ha: "#41bdf5", phone: "#4f8ef7", sdcard: "#e9a23b" };
  const KIND_TXT = { folder: "Ordner", image: "Bild", video: "Video", audio: "Musik", pdf: "PDF", doc: "Dokument", archive: "Archiv", code: "Programm/Skript", file: "Datei" };
  let svg = (k, s = 14, extra = "") => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}><path d="${P[k] || P.file}"></path></svg>`;
  // Windows-Optik in der Windows-App: Befehlssymbole aus „Segoe Fluent Icons“, Datei-/Ordnersymbole aus Windows
  const WINNATIVE = () => !!window.rpHost && !window.rpLinux && document.documentElement.dataset.look === "windows";
  const FLU = { plus: "E710", copy: "E8C8", move: "E8DE", trash: "E74D", ren: "E8AC", link: "E71B", down: "E896", up: "E898", upl: "E898", search: "E721",
    chevd: "E70D", chevr: "E76C", x: "E711", check: "E73E", undo: "E7A7", info: "E946", list: "E8FD", menu: "E700", star: "E734", external: "E8A7",
    play: "E768", pause: "E769", next: "E893", prev: "E892", shuffle: "E8B1", repeat: "E72C", full: "E740", sun: "E706", moon: "E708", edit: "E70F",
    filep: "E8A5", term: "E756", clock: "E823", folder: "E8B7", archive: "F012", unzip: "F012", gear: "E713", winfull: "E8A7", cut: "E8C6", paste: "E77F", share: "E72D", home: "E80F", restore: "E777" };
  const svgPlain = svg;
  svg = (k, s = 14, extra = "") => WINNATIVE() && FLU[k] ? `<i class="fm-wi" style="font-size:${s}px;width:${s}px;height:${s}px" aria-hidden="true">&#x${FLU[k]};</i>` : svgPlain(k, s, extra);
  // Windows-Symbol; klappt das nicht, das eigene Symbol nehmen (nie ein kaputtes Bild)
  const shellIco = (e, size, kind) => `<img class="fm-sico" style="width:${size}px;height:${size}px" src="api/fm/shellicon?${q({ ext: e, size: size > 48 ? 256 : size > 32 ? 48 : size > 16 ? 32 : 16 })}" alt="" loading="lazy" draggable="false" onerror="window.fmIcoFb&&fmIcoFb(this,'${kind || (e === "folder" ? "folder" : "file")}',${size})">`;
  window.fmIcoFb = (img, kind, size) => { try { const t = document.createElement("span"); t.innerHTML = svgPlainIco(kind, size); img.replaceWith(t.firstChild); } catch (e) { img.style.visibility = "hidden"; } };
  // Dateiendungen ausblenden (wie im Explorer) – beim Umbenennen erscheint der volle Name
  const dname = (x) => !LS.get("showExt", true) && !x.dir && x.kind !== "folder" && x.name.lastIndexOf(".") > 0 ? x.name.slice(0, x.name.lastIndexOf(".")) : x.name;
  const fico = (x, size) => (x.kind === "folder" || x.dir) && x._root && ftGet(x._root, x.rel, x.name) ? folderIco(x._root, x.rel, size <= 24 ? (WINNATIVE() ? 16 : size) : size, x.name) : WINNATIVE() ? shellIco(x.kind === "folder" || x.dir ? "folder" : "." + ext(x.name || ""), size <= 24 ? 16 : size, x.kind) : ico(x.kind, size);
  // Windows-App: Orte auf diesem PC (Desktop, Downloads, Laufwerke …) mit genau dem Symbol, das Windows dafür zeigt
  const winRoot = (id) => !!window.rpHost && !window.rpAndroid && !window.rpLinux && /^local:/.test(id || "") && !((rootOf(id) || {}).cloud);
  const shellRootIco = (id, size, kind) => `<img class="fm-sico" style="width:${size}px;height:${size}px" src="api/fm/shellicon?${q({ root: id, size: Math.round(size * (window.devicePixelRatio || 1)) })}" alt="" draggable="false" onerror="window.fmIcoFb(this,'${kind || "folder"}',${size})">`;
  const svgPlainIco = (kind, size) => `<span class="fm-ico" style="--c:${TY[kind] || TY.file};width:${size}px;height:${size}px">${svgPlain(kind, Math.round(size * 0.54))}</span>`;
  const ico = (kind, size = 26) => WINNATIVE() && kind === "folder" ? shellIco("folder", size <= 24 ? 16 : size) : `<span class="fm-ico" style="--c:${TY[kind] || TY.file};width:${size}px;height:${size}px">${svg(kind, Math.round(size * 0.54))}</span>`;
  // ---------- Ordnertypen (wie „Ordner anpassen“ im Explorer): Symbol, und bei Bildern/Videos die passende Ansicht ----------
  const FT = {
    pictures: { n: "Bilder und Fotos", g: "image", c: "#f2994a", view: "tiles", re: /bild|foto|photo|picture|dcim|camera|kamera|screenshot|urlaub|album/i },
    videos: { n: "Videos und Filme", g: "video", c: "#e0565b", view: "tiles", re: /video|film|movie|serie|tv\b|aufnahme|clips?/i },
    music: { n: "Musik und Hörbücher", g: "audio", c: "#a875e8", re: /musik|music|audio|hörbuch|hoerbuch|podcast|sound/i },
    documents: { n: "Dokumente", g: "doc", c: "#4f8ef7", re: /dokument|document|docs?\b|papier|rechnung|vertr|brief|unterlagen|scan/i },
    downloads: { n: "Downloads", g: "down", c: "#2fb3a1", re: /download/i },
    projects: { n: "Projekte und Code", g: "code", c: "#2fb380", re: /projekt|project|code|src|source|git|repo|entwickl|firmware/i },
    work: { n: "Arbeit", g: "list", c: "#8a6cf0", re: /arbeit|work|büro|buero|firma|kunde/i },
    backups: { n: "Backups und Sicherungen", g: "clock", c: "#6b7a90", re: /backup|sicherung|snapshot/i },
    archive: { n: "Archiv", g: "archive", c: "#8e95a3", re: /archiv|archive|^alt$|^old$/i },
    games: { n: "Spiele", g: "play", c: "#e5484d", re: /spiel|game|steam/i },
    software: { n: "Programme und Installer", g: "pc", c: "#3d9df3", re: /software|programm|install|setup|tools?\b|apps?\b/i },
    share: { n: "Geteilt", g: "link", c: "#2fb380", re: /geteilt|shared?|austausch|public|öffentlich/i },
    home: { n: "Zuhause und Smart Home", g: "ha", c: "#41bdf5", re: /home.?assistant|smart.?home|haus|zuhause/i },
    general: { n: "Allgemein", g: null, c: null, re: null },
  };
  const ftKey = (root, path) => root + "|" + (path || "");
  const ftGet = (root, path, name) => {
    const set = (fm.ftypes || (fm.ftypes = LS.get("ftypes", {})))[ftKey(root, path)];
    if (set) return set === "general" ? null : set;
    const n = name || base(path || "");
    if (!n) return null;
    for (const [k, v] of Object.entries(FT)) if (v.re && v.re.test(n)) return k;
    return null;
  };
  const ftSet = (root, path, type) => { fm.ftypes = LS.get("ftypes", {}); if (!type || type === "auto") delete fm.ftypes[ftKey(root, path)]; else fm.ftypes[ftKey(root, path)] = type; LS.set("ftypes", fm.ftypes); };
  // Ordnersymbol mit kleinem Typ-Abzeichen (z. B. Kamera bei Bildern)
  const folderIco = (root, path, size, name) => {
    const ty = FT[ftGet(root, path, name)];
    const baseIco = ico("folder", size);
    if (!ty || !ty.g) return baseIco;
    const b = Math.max(10, Math.round(size * 0.55));
    return `<span class="fm-fwrap" style="width:${size}px;height:${size}px">${baseIco}<i class="fm-fbadge" style="--b:${ty.c};width:${b}px;height:${b}px">${svgPlain(ty.g, Math.round(b * 0.66))}</i></span>`;
  };
  const rootIco = (r) => (r.kind === "immich" ? "image" : r.kind === "lib" ? ({ person: "person", doc: "doc" }[r.icon] || "video") : r.kind === "cloud" ? ({ onedrive: "onedrive", drive: "gdrive" }[r.provider] || "cloud") : r.kind);
  const join = (a, b) => (a ? a + "/" + b : b);
  const parent = (p) => (p.includes("/") ? p.slice(0, p.lastIndexOf("/")) : "");
  const base = (p) => (p.includes("/") ? p.slice(p.lastIndexOf("/") + 1) : p);
  const ext = (n) => (n.includes(".") ? n.slice(n.lastIndexOf(".") + 1).toLowerCase() : "");
  const q = (o) => Object.entries(o).filter(([, v]) => v != null).map(([k, v]) => k + "=" + encodeURIComponent(v)).join("&");
  // Windows-App: Dateien auf diesem PC direkt aus dem Ordner laden (Videos starten sofort, Spulen ohne Umweg)
  // Windows-App: Medien vom Server über den Zwischenserver der App (läuft im Hintergrund – die Oberfläche stockt nicht)
  const mbase = (root) => (window.rpMediaBase && location.host === "raidpool.offline" && !String(root || "").startsWith("local:") ? window.rpMediaBase + "/" : "");
  const rawUrl = (root, path, dl) => !dl && window.rpLocalHosts && window.rpLocalHosts[root] ? window.rpLocalHosts[root] + String(path || "").split("/").map(encodeURIComponent).join("/")
    : (dl ? "" : mbase(root)) + "api/fm/raw?" + q({ root, path, dl: dl ? 1 : null });
  // Mediatheken (Plex, Siteloader): Cover/Szenen-/Profilbilder kommen aus der App
  const isLib = (root) => (fm.roots || []).some((r) => r.id === root && r.kind === "lib");
  const libUrl = (root, key, size = 320) => mbase(root) + "api/fm/libthumb?" + q({ root, key, size });
  const thumbUrl = (root, path, size = 320) => { const k = fm.libTh && fm.libTh[root + "|" + path];
    return k ? libUrl(root, k, size) : mbase(root) + "api/fm/thumb?" + q({ root, path, size }); };
  // Immich: Cover und Gesichter
  const immUrl = (id, person, size = 320) => mbase("immich") + "api/fm/immthumb?" + q({ id, person, size });
  // gehört dieser Ort zur Immich-Bibliothek? (dann löschen/umbenennen/verschieben über Immich)
  const immLib = (root, rel) => { const r = (fm.roots || []).find((x) => x.kind === "immich"); return !!r && (r.libs || []).some((l) => l.root === root && (!l.path || rel === l.path || String(rel || "").startsWith(l.path + "/"))); };
  // virtuelle Immich-Ordner mit Fotos (sonst Ordner wie Alben, Personen …)
  const immAssets = (path) => { const p = String(path || "").split("/").filter(Boolean); return (["Alben", "Personen", "Zeitachse", "Suche"].includes(p[0]) && p.length === 2) || (p[0] === "Orte" && p.length === 3) || ["Favoriten", "Papierkorb"].includes(p[0]); };
  // Video-Vorschaubilder: Grenze in GB (0 = aus, -1 = alle), pro Browser
  // Treffer aus der Inhaltssuche: Textstelle mit markierten Suchwörtern
  const snip = (x) => x.hit === "image" ? `<span class="fm-snip fm-snipimg">${svg("image", 11)} Bildinhalt (Immich)</span>` : x.snippet ? `<span class="fm-snip notr" title="${esc(x.snippet.replace(/\[\[|\]\]/g, ""))}"><b>Inhalt:</b> ${esc(x.snippet.replace(/\s+/g, " ")).replace(/\[\[/g, "<mark>").replace(/\]\]/g, "</mark>")}</span>` : "";
  const vOk = (x) => { const g = LS.get("vthumbMax", 10); return g < 0 || (g > 0 && (x.size == null || x.size <= g * 1e9)); };
  const DTF = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }), DF = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
  const fmtDate = (t) => (t ? DTF.format(new Date(t * 1000)) : "–");
  const fmtDay = (t) => (t ? DF.format(new Date(t * 1000)) : "–");
  const fmtDur = (s) => { if (s == null || !isFinite(s)) return "–"; s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
  const MEDIA = new Set(["image", "video", "audio"]);
  const archStem = (n) => n.replace(/\.part0*1(?=\.rar$)/i, "").replace(/\.(zip|7z|rar|tar|tgz|tbz2|txz|tar\.gz|tar\.bz2|tar\.xz)$/i, "");
  const VSCALE = { fit: "Einpassen", fill: "Füllen", stretch: "Strecken", orig: "Original" };
  const VSC = ["fit", "fill", "stretch", "orig"];
  const ARCH = /\.(zip|7z|rar|tar|tgz|tbz2|txz|tar\.gz|tar\.bz2|tar\.xz)$/i;

  const COLS = { loc: "Status", kind: "Typ", ext: "Erweiterung", mtime: "Geändert", ctime: "Erstellt", atime: "Letzter Zugriff", size: "Größe",
    taken: "Aufnahmedatum", dims: "Abmessungen", dur: "Länge", camera: "Kamera", copies: "Kopien", disks: "Platten", path: "Ordner" };
  // Spalten, deren Werte extra geladen werden (fm/meta)
  const META_MEDIA = ["taken", "dims", "dur", "camera"], META_POOL = ["copies", "disks"];
  const COL_GROUPS = [["Allgemein", ["loc", "kind", "ext", "size", "mtime", "ctime", "atime"]], ["Fotos, Videos, Musik", META_MEDIA], ["Pool", META_POOL]];
  const metaOf = (t, x) => (t.meta && !t.search && t.meta[x.name]) || {};
  // Spaltenvorlage der Detailansicht – eigene Breiten (gezogen) haben Vorrang
  function colTpl(cols) {
    const CW = fm.colW || (fm.colW = LS.get("colw", {}));
    const def = { loc: "84px", size: "90px", kind: "110px", ext: "80px", path: "minmax(120px,.7fr)", dims: "110px", dur: "70px", camera: "130px", copies: "64px", disks: "170px" };
    const name = CW.name ? CW.name + "px" : "minmax(160px,1fr)";
    const rest = cols.map((c) => (CW[c] ? CW[c] + "px" : def[c] || "150px"));
    // sind alle Spalten fest, nimmt die letzte (schmale) Spalte den Rest auf
    const fixed = CW.name && cols.every((c) => CW[c] || (def[c] && !def[c].includes("fr")));
    return `30px ${name} ${rest.join(" ")} ${fixed ? "minmax(26px,1fr)" : "26px"}`;
  }
  const ITABS = { general: "Allgemein", details: "Details", place: "Speicherort", versions: "Versionen" };

  const fm = {
    inited: false, roots: [], readOnly: false,
    theme: LS.get("theme", null), zoom: LS.get("zoom", 100), split: LS.get("split", 1), drop: LS.get("drop", null),
    cols: LS.get("cols", ["mtime", "kind", "size"]), info: LS.get("info", true), itabs: LS.get("itabs", ["general", "details", "place", "versions"]),
    itab: "general", favs: LS.get("favs", []), treeOpen: new Set() /* jedes neue Fenster startet mit eingeklapptem Ordnerbaum */, treeCache: {}, panes: [], active: 0,
    clip: null, jobs: [], uploads: [], jobOpen: {}, jobFiles: {}, parallel: false, xferMin: LS.get("xferMin", false), sideOpen: false, menu: null, infoData: null, playlists: [],
  };
  const newTab = (root, path = "") => ({ root, path, back: [], fwd: [], view: LS.get("view", "details"), sort: LS.get("sort", { k: "name", d: 1 }),
    group: LS.get("group", ""), items: [], sel: new Set(), anchor: null, search: null, loading: false, error: null, media: null, limit: 3000 });
  const pane = (i = fm.active) => fm.panes[i];
  const tab = (i = fm.active) => { const p = pane(i); return p.tabs[p.cur]; };

  // ------------------------------------------------------------ Grundgerüst
  const NOROOT = document.createElement("div");
  function root() { return $("#tab-files .fm") || NOROOT; }
  function applyLook() {
    const el = root(); if (!el) return;
    const ht = document.documentElement.dataset.theme, dark = ht ? ht === "dark" : (fm.theme ? fm.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
    el.dataset.theme = dark ? "dark" : "light";
    el.style.zoom = fm.zoom / 100;
    el.classList.toggle("side-open", fm.sideOpen);
    applyDensity();
    applyWidths();
  }
  // Breiten von Seitenleiste und Infobereich (verstellbar, je Gerät gespeichert)
  function applyWidths() {
    const side = $(".fm-side", root()), right = $(".fm-right", root());
    const sw = LS.get("sidew", null), rw = LS.get("rightw", null);
    if (side) side.style.width = !mobile() && sw ? sw + "px" : "";
    if (right) right.style.width = !mobile() && rw ? rw + "px" : "";
  }
  function fitHeight() {
    const sec = $("#tab-files"); if (!sec) return;
    const top = sec.getBoundingClientRect().top + window.scrollY;
    sec.style.height = Math.max(window.SOLO ? 200 : 420, window.innerHeight - top - (window.rpNavH || 0) - (window.SOLO ? (document.documentElement.classList.contains("frameless") || window.rpAndroid ? 0 : 8) : 12)) + "px";
  }
  const mobile = () => window.innerWidth < 760;
  // Android-App auf dem Handy: eigene Oberfläche (Suchleiste, Pfad-Chips, zweizeilige Liste, Plus-Knopf, Leiste unten)
  const PHONE = () => !!window.rpAndroid && mobile() && !document.documentElement.classList.contains("desk");
  const canShare = (rootId) => rootId.startsWith("pool:") && (!fm.me || fm.me.admin);   // Links/Versionen nur für Admins
  const termOk = () => !!(fm.me && fm.me.terminal && window.fmTermOpen);

  async function init() {
    const sec = $("#tab-files");
    sec.innerHTML = `<div class="fm">
      <div class="fm-top"></div>
      <div class="fm-main"><div class="fm-side"></div><div class="fm-split" data-split="side" title="Breite ändern (Doppelklick: zurücksetzen)"></div><div class="fm-panes"></div><div class="fm-split" data-split="right" title="Breite ändern (Doppelklick: zurücksetzen)"></div><div class="fm-right"><aside class="fm-info"></aside><div class="fm-xfer" hidden></div></div></div>
      <div class="fm-actbar" hidden></div>
      <div class="fm-menu" hidden></div>
      <div class="fm-modal" hidden><div class="fm-mbox"></div></div>
      <div class="fm-viewer" hidden></div>
      <input type="file" multiple hidden class="fm-upl-input">
    </div>`;
    fm.inited = true;
    try { if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage({ cmd: "devjobs" }); } catch (e) { /* egal */ }
    applyLook(); fitHeight();
    window.addEventListener("resize", () => { fitHeight(); renderAll(); });
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applyLook);
    bindEvents();
    try { fm.me = await api("me"); } catch (e) { fm.me = { admin: true, terminal: false }; }
    if (window.rpNavAdmin) window.rpNavAdmin(!!fm.me.admin);
    await loadRoots();
    const first = fm.roots.find((r) => r.mounted) || fm.roots[0];
    const saved = LS.get("last", null);
    const ok = (t) => t && fm.roots.some((r) => r.id === t.root);
    fm.panes = [0, 1, 2].map((i) => {
      const s = saved && saved[i];
      const tabs = s && s.tabs && s.tabs.filter(ok).length ? s.tabs.filter(ok).map((t) => Object.assign(newTab(t.root, t.path), { view: t.view || LS.get("view", "details") })) : [newTab(first ? first.id : "", "")];
      return { tabs, cur: Math.min((s && s.cur) || 0, tabs.length - 1) };
    });
    renderTop(); renderSide();
    for (let i = 0; i < 3; i++) if (first) await load(i);
    renderAll(); loadInfo();
    api("fm/playlists").then((r) => { fm.playlists = r.playlists; }).catch(() => {});
    pollJobs();
    openFromUrl();
  }
  // ------------------------------------------------------------ In neuem Browser-Tab / Fenster öffnen
  // Die Auswahl wird kurz im Browser abgelegt (gleiche Adresse → gleicher Speicher), der neue Tab öffnet den
  // Dateimanager allein (?solo=files) und zeigt sie dort: Medien im Betrachter/Player, Text im Editor, Ordner als Ordner,
  // alles andere (PDF …) direkt im Browser.
  function specFor(t, items) {
    const ks = (x) => x.kind || kindOf(x.name);
    if (items.length === 1 && items[0].dir) return { t: "dir", root: t.root, path: items[0].rel };
    const media = items.filter((x) => !x.dir && MEDIA.has(ks(x)));
    if (media.length) {
      const list = media.map((x) => ({ root: t.root, path: x.rel || x.path, name: x.name, kind: ks(x) }));
      return { t: "view", list, i: 0, mode: list.every((x) => x.kind !== "image") ? "player" : "gallery", dir: { root: t.root, path: t.path } };
    }
    const one = items[0];
    if (one && window.fmIsText && window.fmIsText(one.name)) return { t: "edit", root: t.root, path: one.rel, dir: { root: t.root, path: t.path } };
    return { t: "raw", root: t.root, path: one.rel };
  }
  function openExtern(spec, win) {
    if (!spec) return;
    if (spec.t === "raw") { window.open(rawUrl(spec.root, spec.path), win ? "rp-" + Date.now() : "_blank", win ? popupFeat() : ""); return; }
    const k = "ext-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    LS.set(k, spec);
    const u = new URL(location.href); u.search = ""; u.hash = "";
    u.searchParams.set("solo", "files"); u.searchParams.set("open", k);
    window.open(u.href, win ? "rp-" + k : "_blank", win ? popupFeat() : "");
  }
  const popupFeat = () => `popup=yes,width=${Math.min(1400, screen.availWidth - 40)},height=${Math.min(900, screen.availHeight - 60)}`;
  window.fmOpenExtern = openExtern;
  window.fmUndoChanged = () => { if (fm.inited && fm.panes && fm.panes.length) { try { renderTop(); } catch (e) { /* noch nicht bereit */ } } };
  async function openFromUrl() {
    const sp = new URLSearchParams(location.search);
    if (sp.get("root")) {   // Windows-App / Explorer: Ordner (und Datei markiert) direkt öffnen
      try { history.replaceState(history.state, "", location.pathname + "?solo=files"); } catch (e) { /* egal */ }
      if (fm.roots.some((r) => r.id === sp.get("root"))) {
        await go(sp.get("root"), sp.get("path") || "", 0);
        const sel = sp.get("select"); if (sel) { const t = tab(0); t.sel = new Set([sel]); t.anchor = sel; renderPane(0); }
      }
      return;
    }
    const k = sp.get("open"); if (!k) return;
    const spec = LS.get(k, null); try { localStorage.removeItem("rp-fm-" + k); } catch (e) { /* egal */ }
    try { history.replaceState(history.state, "", location.pathname + "?solo=files"); } catch (e) { /* egal */ }
    if (!spec) return;
    const d = spec.t === "dir" ? spec : spec.dir;
    if (d && fm.roots.some((r) => r.id === d.root)) await go(d.root, d.path || "", 0);
    if (spec.t === "view") viewer(spec.list, spec.i || 0, { mode: spec.mode });
    else if (spec.t === "edit" && window.fmEditorOpen) window.fmEditorOpen(spec.root, spec.path);
  }
  function saveLast() {
    LS.set("last", fm.panes.map((p) => ({ cur: p.cur, tabs: p.tabs.map((t) => ({ root: t.root, path: t.path, view: t.view })) })));
  }
  async function loadRoots() {
    if (window.rpLoc && !fm._locLoaded) { fm._locLoaded = true; rpLoc.load().then(() => { if (fm.inited && fm.panes && fm.panes.length) renderAll(); }); }
    try { const r = await api("fm/roots"); fm.roots = r.roots; fm.readOnly = r.read_only; fm.limited = !!r.limited; fm.smbUser = r.smb_user || null; } catch (e) { fm.roots = []; toast("Fehler: " + e.message); }
  }
  // „Dieser PC“: Übersicht über alle Orte (wie im Explorer) – in der Windows-App „Dieser PC“, im Browser „Übersicht“
  const PC = "pc:";
  const TRASH = "trash:";   // Papierkorb der Server-Pools als eigene Ansicht
  const pcName = () => (window.rpHost && !window.rpAndroid ? "Dieser PC" : "Übersicht");
  const rootOf = (id) => id === PC ? { id, name: pcName(), kind: "pc", writable: false } : id === TRASH ? { id, name: "Papierkorb", kind: "trash", writable: false } : fm.roots.find((r) => r.id === id) || { id, name: id, kind: "pool", writable: false };

  // ------------------------------------------------------------ Laden
  async function load(i = fm.active, keepSel) {
    const t = tab(i); if (!t || !t.root) return;
    if (t.root === PC) { t.items = []; t.writable = false; t.mirror = null; t.error = null; t.loading = false; t.sel.clear(); return; }
    if (t.root === TRASH) { t.items = []; t.writable = false; t.mirror = null; t.error = null; t.loading = false; await loadTrash(true); return; }
    t.loading = true; t.error = null;
    try {
      if (t.view === "photos" || t.view === "media") {
        // nur der aktuelle Ordner – Unterordner nur auf Wunsch (Schalter „mit Unterordnern“)
        const r = await api("fm/media?" + q({ root: t.root, path: t.path, kinds: t.view === "photos" ? "image,video" : "audio,video", recursive: LS.get("mediaSub", false) ? 1 : 0 }));
        t.media = r.items;
        if (r.pending && t.view === "photos") { clearTimeout(t._pend); t._pend = setTimeout(() => { if (tab(i) === t && t.view === "photos") load(i, true).then(() => renderPane(i)); }, 4000); }
      }
      const r = await api("fm/list?" + q({ root: t.root, path: t.path, hidden: LS.get("hidden", false) ? 1 : null }));
      t.archive = !!r.archive; t.imm = r.immich || null;
      if (r.lib && t._libfPath !== t.root + "|" + t.path) { t.libf = {}; t._libfPath = t.root + "|" + t.path; }
      t.lib = r.lib || null;
      if (r.lib) { fm.libTh = fm.libTh || {}; for (const x of r.items) if (x.thumb) fm.libTh[t.root + "|" + join(t.path, x.name)] = x.thumb; }
      t.items = r.items.map((x) => Object.assign(x, { rel: join(t.path, x.name), _root: t.root })).filter((x) => !isGhost(t.root, x.rel));
      t.writable = r.writable;
      t.mirror = r.mirror || null;
      loadMeta(i, t);
      if (!keepSel) { t.sel.clear(); t.anchor = null; } else for (const s of [...t.sel]) if (!t.items.some((x) => x.rel === s)) t.sel.delete(s);
      // Seitenleiste an den tatsächlichen Inhalt angleichen (Änderungen von außen: SMB, Import, andere Fenster)
      syncTree(t.root, t.path, t.items.filter((x) => x.dir).map((x) => ({ name: x.name, path: x.rel })), !LS.get("hidden", false));
    } catch (e) {
      t.error = e.message; t.items = [];
      // Ordner gibt es nicht mehr (gelöscht/verschoben): nicht „Nicht gefunden“ zeigen, sondern zum nächsten vorhandenen Ordner
      if (/nicht gefunden|not found|kein ordner/i.test(e.message || "") && t.path && (t._climb || 0) < 12) {
        const gone = t.path, top = !t._climb;
        dropTree(t.root, gone);
        t._climb = (t._climb || 0) + 1; t.path = parent(gone); t.back = t.back.filter((b) => !(b.root === t.root && (b.path === gone || b.path.startsWith(gone + "/"))));
        try { await load(i, keepSel); } finally { t._climb--; }
        if (top && !t.error) {
          const name = gone.slice(gone.lastIndexOf("/") + 1);
          if (!t.items.some((x) => x.rel === gone)) dropFav(t.root, gone);
          toast(`„${name}“ gibt es nicht mehr – übergeordneter Ordner geöffnet`);
          saveLast();
        }
        return;
      }
    }
    t.loading = false;
  }
  // Ordnerbaum: Unterordner eines Knotens auf den echten Stand bringen; verschwundene Zweige entfernen
  function syncTree(rootId, path, dirs, addNew = true) {
    const k = rootId + "|" + path; const old = fm.treeCache[k];
    if (!Array.isArray(old)) return false;
    const now = new Set(dirs.map((d) => d.path));
    const keep = old.filter((d) => now.has(d.path));
    for (const d of old) if (!now.has(d.path)) dropTree(rootId, d.path, false);
    if (addNew) for (const d of dirs) if (!old.some((o) => o.path === d.path) && !d.name.startsWith(".") && !isGhost(rootId, d.path)) keep.push(d);
    keep.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true }));
    const changed = JSON.stringify(keep.map((d) => d.path)) !== JSON.stringify(old.map((d) => d.path));
    if (changed) { fm.treeCache[k] = keep; renderSide(); }
    return changed;
  }
  // Zweig (Ordner + alles darunter) aus Baum-Zwischenspeicher und aufgeklappten Knoten nehmen
  function dropTree(rootId, path, fromParent = true) {
    const pre = rootId + "|" + path;
    for (const k of Object.keys(fm.treeCache)) if (k === pre || k.startsWith(pre + "/")) delete fm.treeCache[k];
    for (const k of [...fm.treeOpen]) if (k === pre || k.startsWith(pre + "/")) fm.treeOpen.delete(k);
    const pk = rootId + "|" + parent(path);
    if (fromParent && Array.isArray(fm.treeCache[pk])) fm.treeCache[pk] = fm.treeCache[pk].filter((d) => d.path !== path);
  }
  function dropFav(rootId, path) {
    const before = fm.favs.length;
    fm.favs = fm.favs.filter((f) => !(f.root === rootId && (f.path === path || f.path.startsWith(path + "/"))));
    if (fm.favs.length !== before) LS.set("favs", fm.favs);
  }
  // Aufgeklappte Knoten der Seitenleiste regelmäßig gegen den Server prüfen (alle 30 s und beim Zurückkehren ins Fenster)
  async function revalidateTree() {
    if (!fm.inited || fm._revalT) return;
    fm._revalT = true;
    try {
      const keys = Object.keys(fm.treeCache).filter((k) => Array.isArray(fm.treeCache[k]) && fm.treeOpen.has(k))
        .sort((a, b) => a.split("/").length - b.split("/").length).slice(0, 60);
      for (const k of keys) {
        if (!Array.isArray(fm.treeCache[k])) continue;   // inzwischen mit dem Elternordner entfernt
        const rootId = k.slice(0, k.indexOf("|")), path = k.slice(k.indexOf("|") + 1);
        if (rootId === PC || !fm.roots.some((r) => r.id === rootId && r.mounted !== false)) continue;
        try { syncTree(rootId, path, (await api("fm/tree?" + q({ root: rootId, path }))).dirs); } catch (e) { /* Ort gerade nicht erreichbar – Baum so lassen */ }
      }
      // Favoriten auf Ordner, die es nicht mehr gibt, entfernen (nur wenn der Elternordner sicher lesbar ist)
      if (Date.now() - (fm._favCheck || 0) > 120000) {
        fm._favCheck = Date.now();
        for (const f of [...fm.favs]) {
          if (!f.path || !fm.roots.some((r) => r.id === f.root && r.mounted !== false)) continue;
          try {
            const r = await api("fm/list?" + q({ root: f.root, path: parent(f.path) }));
            if (!r.items.some((x) => join(parent(f.path), x.name) === f.path)) { dropFav(f.root, f.path); renderSide(); }
          } catch (e) { /* nicht erreichbar – Favorit behalten */ }
        }
      }
    } finally { fm._revalT = false; }
  }
  // Zusatzspalten (Aufnahmedatum, Abmessungen, Kopien …) nachladen, wenn sie sichtbar sind
  async function loadMeta(i, t, tries = 0) {
    if (t.view !== "details" || t.search) return;
    const want = [];
    if (fm.cols.some((c) => META_MEDIA.includes(c))) want.push("media");
    if (fm.cols.some((c) => META_POOL.includes(c)) && /^(pool|share):/.test(t.root)) want.push("copies");
    if (fm.cols.includes("size") && /^(pool|share):/.test(t.root)) want.push("dirsize");   // Ordnergrößen aus dem Index
    if (!want.length) return;
    const key = t.root + "|" + t.path;
    try {
      const r = await api("fm/meta?" + q({ root: t.root, path: t.path, want: want.join(",") }));
      if (t.root + "|" + t.path !== key) return;
      t.meta = r.items; renderPane(i);
      // fehlende Werte werden im Hintergrund gelesen bzw. der Index ist gerade belegt – nachladen, bis alles da ist
      if ((r.pending || r.busy) && tries < 40) setTimeout(() => { if (t.root + "|" + t.path === key && tab(i) === t) loadMeta(i, t, tries + 1); }, Math.min(15000, 2500 + tries * 1000));
    } catch (e) { /* Spalten bleiben leer */ }
  }
  async function go(root, path, i = fm.active, opts = {}) {
    const t = tab(i);
    const moved = t.root !== root || t.path !== path;
    if (!opts.noHist && moved) { t.back.push({ root: t.root, path: t.path }); t.fwd = []; }
    t.root = root; t.path = path; t.search = null; t.limit = 3000;
    // jeder Ordnerwechsel ist ein Schritt im Verlauf des Browsers (Zurück/Vor, Maustasten, Alt+Pfeile)
    if (!opts.fromPop && moved && state.tab === "files") {
      try { history.pushState({ rp: { tab: "files" }, rpfm: 1, fm: { i, root, path } }, ""); } catch (e) { /* egal */ }
    }
    if (["photos", "media"].includes(t.view) && opts.leaveMedia) t.view = LS.get("view", "details");
    {   // Ordnertyp mit eigener Ansicht (Bilder/Videos → Kacheln), nur wenn ausdrücklich eingestellt
      const ty = FT[(fm.ftypes || LS.get("ftypes", {}))[ftKey(root, path)]];
      if (ty && ty.view && !["photos", "media"].includes(t.view)) { t.view = ty.view; t._ftView = true; }
      else if (t._ftView) { t.view = LS.get("view", "details"); t._ftView = false; }
    }
    if (root === "paperless" && (/^(Alle Dokumente|Neu hinzugefügt|Posteingang)$/.test(path || "") || (path || "").includes("/"))) { if (!t._srt) { t._srt = t.sort; t.sort = { k: "mtime", d: -1 }; } }
    else if (t._srt) { t.sort = t._srt; t._srt = null; }
    if (root === "immich") { t.view = immAssets(path) ? "photos" : "tiles"; t._immView = true; t.media = null; }
    else if (isLib(root)) { t.view = "tiles"; t._immView = true; t.media = null; }
    else if (t._immView) { t.view = LS.get("view", "details"); t._immView = false; t.media = null; }
    fm.active = i; fm._navAt = Date.now();
    if (root && root !== PC && root !== TRASH && !mobile()) { openTreeTo(root, path + "/x"); }   // Baum links bis zum Ziel aufklappen
    if (root && root !== PC && root !== TRASH && moved) {   // zuletzt besuchte Ordner für den Schnellsprung (Strg+P)
      const l = LS.get("recentDirs", []).filter((r) => !(r.root === root && r.path === path));
      l.unshift({ root, path }); LS.set("recentDirs", l.slice(0, 20));
    }
    await load(i);
    if (mobile()) { fm.sideOpen = false; applyLook(); }
    saveLast(); renderAll(); loadInfo();
  }
  // Nach Änderungen: sofort neu einlesen und kurz danach noch einmal – der Pool hält Ordnerlisten bis zu 2 s im Zwischenspeicher
  function settle(keep = true) {
    reloadAll(keep);
    clearTimeout(fm._settleT);
    fm._settleT = setTimeout(() => reloadAll(true), 2600);
  }
  // Gelöschte/verschobene Einträge sofort aus allen Ansichten nehmen
  function isGhost(rootId, p) {
    const now = Date.now();
    fm.ghosts = (fm.ghosts || []).filter((g) => g.until > now);
    return fm.ghosts.some((g) => g.root === rootId && (p === g.path || p.startsWith(g.path + "/")));
  }
  function forget(rootId, paths) {
    fm.ghosts = (fm.ghosts || []).concat(paths.map((p) => ({ root: rootId, path: p, until: Date.now() + 5000 })));
    const gone = (p) => paths.some((x) => p === x || p.startsWith(x + "/"));
    for (const pn of fm.panes) for (const t of pn.tabs) if (t.root === rootId) {
      t.items = t.items.filter((x) => !gone(x.rel));
      for (const x of [...t.sel]) if (gone(x)) t.sel.delete(x);
      if (t.path && gone(t.path)) { t.path = parent(paths.find((x) => t.path === x || t.path.startsWith(x + "/"))); t.back = []; }
    }
    for (const k of Object.keys(fm.treeCache)) {
      const [r, p] = [k.slice(0, k.indexOf("|")), k.slice(k.indexOf("|") + 1)];
      if (r !== rootId) continue;
      if (gone(p)) delete fm.treeCache[k];
      else if (Array.isArray(fm.treeCache[k])) fm.treeCache[k] = fm.treeCache[k].filter((d) => !gone(d.path));
    }
    const before = fm.favs.length;
    fm.favs = fm.favs.filter((f) => f.root !== rootId || !gone(f.path));
    if (fm.favs.length !== before) LS.set("favs", fm.favs);
    renderAll();
  }
  function navBack(i = fm.active) {
    const t = tab(i); if (!t.back.length) return false;
    t.fwd.push({ root: t.root, path: t.path }); const b = t.back.pop(); go(b.root, b.path, i, { noHist: true }); return true;
  }
  function navFwd(i = fm.active) {
    const t = tab(i); if (!t.fwd.length) return false;
    t.back.push({ root: t.root, path: t.path }); const b = t.fwd.pop(); go(b.root, b.path, i, { noHist: true }); return true;
  }
  // Zurück/Vor wie im Windows-Explorer: Maustasten, Alt+Pfeile und die Zurück-Taste des Browsers bleiben im Dateimanager
  // Den aktuellen Verlaufseintrag mit dem offenen Ordner versehen (z. B. nach dem Wechsel in den Reiter „Dateien“)
  function historyGuard() {
    if (state.tab !== "files" || !fm.inited) return;
    const t = tab(); if (!t) return;
    const cur = { rp: { tab: "files" }, rpfm: 1, fm: { i: fm.active, root: t.root, path: t.path } };
    try {
      if (!(history.state && history.state.rpfm)) history.pushState(cur, "");
      else if (!history.state.fm) history.replaceState(cur, "");
    } catch (e) { /* egal */ }
  }
  // Maustaste/Alt+←/Rücktaste: Betrachter/Dialog schließen, sonst ein Schritt zurück im Verlauf (Ordner, dann Reiter)
  function backAction() {
    if (window.fmEditorBusy && window.fmEditorBusy()) return;
    const vw = $(".fm-viewer", root());
    if (vw && !vw.hidden && !vw.classList.contains("mini")) { closeViewer(); return; }
    if (!$(".fm-modal", root()).hidden) { $(".fm-modal", root()).click(); return; }
    try { history.back(); } catch (e) { /* egal */ }
  }
  function fwdAction() { try { history.forward(); } catch (e) { /* egal */ } }
  // Verlaufsschritt des Browsers: Ordner des Eintrags öffnen (app.js kümmert sich um Reiterwechsel)
  window.fmPop = (st) => {
    if (V.skipPop) { V.skipPop = false; return true; }   // unser eigenes history.back() beim Schließen
    if (state.tab !== "files" || !fm.inited) return false;
    const vw = $(".fm-viewer", root());
    // Zurück (Handy-Zurücktaste, Maustaste, Alt+←) schließt zuerst nur den Betrachter – der Ordner bleibt
    if (vw && !vw.hidden && !vw.classList.contains("mini")) { V.hist = false; closeViewer(); return true; }
    if (!$(".fm-modal", root()).hidden) $(".fm-modal", root()).click();
    const f = st && st.fm;
    if (!f || !(st.rp && st.rp.tab === "files")) return false;
    const i = Math.min(f.i || 0, fm.split - 1);
    if (rootOf(f.root) && fm.roots.some((r) => r.id === f.root)) go(f.root, f.path || "", i, { fromPop: true, noHist: true });
    return true;
  };
  async function reloadAll(keep = true, tree = true) {
    fm.peek = {};
    fm.colCache = {};
    const seen = new Set();
    for (let i = 0; i < fm.split; i++) {
      const t = tab(i); const k = t.root + "|" + t.path;
      if (seen.has(k) && !t.search) { await load(i, keep); continue; }
      seen.add(k); await load(i, keep);
    }
    if (tree) fm.treeCache = {};
    renderSide(); renderAll();
  }

  // ------------------------------------------------------------ Sortieren / Gruppieren
  // Ordnergröße aus dem Index (ohne die Platten zu durchsuchen); Stand des letzten Abgleichs
  const dirSize = (t, x) => { const m = metaOf(t, x); return m.dsize != null ? `<span title="${m.dfiles != null ? fmtNum(m.dfiles) + " Dateien – " : ""}Stand des Index">${fmtBytes(m.dsize)}</span>` : ""; };
  function sorted(t, items) {
    if (t.lib && !t.search && items.length && items.every((x) => x.order != null)) return items.slice().sort((a, b) => a.order - b.order);
    const { k, d } = t.sort;
    const mv = (x) => { const m = metaOf(t, x); return k === "dims" ? (m.w || 0) * (m.h || 0) : k === "disks" ? (m.disks || []).join(",") : k === "camera" ? (m.camera || "") : (m[k] ?? 0); };
    const val = (x) => (k === "name" ? x.name.toLocaleLowerCase() : k === "ext" ? ext(x.name) : k === "kind" ? (KIND_TXT[x.kind] || "")
      : META_MEDIA.includes(k) || META_POOL.includes(k) ? mv(x) : k === "size" && x.dir ? (metaOf(t, x).dsize ?? 0) : (x[k] ?? 0));
    return items.slice().sort((a, b) => (b.dir - a.dir) || (val(a) < val(b) ? -d : val(a) > val(b) ? d : a.name.localeCompare(b.name, undefined, { numeric: true })));
  }
  function groupKey(t, x) {
    const g = t.group;
    if (g === "kind") return x.dir ? "Ordner" : (KIND_TXT[x.kind] || "Datei");
    if (g === "letter") { const c = (x.name[0] || "#").toUpperCase(); return /\p{L}/u.test(c) ? c : "#"; }
    if (g === "size") { if (x.dir) return "Ordner"; const s = x.size || 0; return s < 1e6 ? "Klein (unter 1 MB)" : s < 1e8 ? "Mittel (1–100 MB)" : s < 1e9 ? "Groß (100 MB – 1 GB)" : "Riesig (über 1 GB)"; }
    if (g === "date") {
      const d = new Date((x.mtime || 0) * 1000), now = new Date(); const day = 864e5;
      const t0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
      if (d >= t0) return "Heute"; if (d >= t0 - day) return "Gestern"; if (d >= t0 - 6 * day) return "Diese Woche";
      if (d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth()) return "Diesen Monat";
      if (d.getFullYear() === now.getFullYear()) return "Dieses Jahr";
      return String(d.getFullYear());
    }
    return "";
  }
  // RAW + normales Bild mit gleichem Namen im selben Ordner gehören zusammen
  const RAWX = new Set(["cr2", "cr3", "crw", "nef", "nrw", "arw", "srf", "sr2", "dng", "orf", "rw2", "raf", "pef", "srw", "3fr", "erf", "kdc", "mrw", "x3f", "iiq", "rwl", "mef", "mos"]);
  const NORMX = new Set(["jpg", "jpeg", "heic", "heif", "png", "tif", "tiff", "webp"]);
  const isRaw = (n) => RAWX.has(ext(n));
  const stemKey = (p) => { const i = p.lastIndexOf("."); return (i > p.lastIndexOf("/") ? p.slice(0, i) : p).toLowerCase(); };
  // markiert x._rawOf (RAW → normales Bild) und x._raw (normales Bild → RAW); gibt die Paare zurück
  // Begleitdateien zu Bildern/Videos: RAW, Info-/Index-Dateien (XMP, LRF, THM, SRT, AAE, JSON …), Vorschaubilder, Live-Fotos
  const SIDEX = new Set(["xmp", "lrf", "lrv", "thm", "srt", "aae", "json", "pp3", "dop", "on1", "nfo", "ass", "vtt", "sub", "idx", "info", "ini", "txt", "xml", "dat", "mpl", "cpi", "ctg", "bdm", "sup"]);
  const VIDX = new Set(["mp4", "mov", "m4v", "mkv", "avi", "mts", "m2ts", "wmv", "webm", "3gp", "mpg", "mpeg", "ts", "flv", "insv", "360"]);
  const POSTER = /[-.](poster|fanart|thumb|landscape|banner|clearlogo|clearart|disc|logo|backdrop)$/;
  const isMediaN = (n) => NORMX.has(ext(n)) || VIDX.has(ext(n)) || RAWX.has(ext(n));
  const subLabel = (x) => (x._rawOf ? "RAW" : x._live ? "LIVE" : x._poster ? "BILD" : ext(x.name).toUpperCase() || "DATEI");
  function pairUp(items, relOf = (x) => x.rel) {
    const norm = new Map();
    for (const x of items) { delete x._raw; delete x._rawOf; delete x._of; delete x._subs; delete x._live; delete x._poster; if (!x.dir && NORMX.has(ext(x.name))) norm.set(stemKey(relOf(x)), x); }
    const attach = (h, x) => { x._of = h; (h._subs || (h._subs = [])).push(x); };
    for (const x of items) {
      if (x.dir || !isRaw(x.name)) continue;
      const n = norm.get(stemKey(relOf(x)));
      if (n && !n._raw) { n._raw = x; x._rawOf = n; attach(n, x); }
    }
    // Hauptdateien: Bilder und Videos, die nicht selbst zu etwas gehören
    const vids = new Map(), heads = new Map(), full = new Map();
    for (const x of items) if (!x.dir && !x._of && VIDX.has(ext(x.name))) vids.set(stemKey(relOf(x)), x);
    // Bild + Video gleichen Namens: kurzes MOV/MP4 zum Foto = Live-Foto, sonst ist das Bild das Vorschaubild zum Video
    for (const [k, v] of vids) {
      const im = norm.get(k); if (!im || im._of || v._of) continue;
      if (["mov", "mp4"].includes(ext(v.name)) && (v.size || 0) < 25e6 && ["heic", "heif", "jpg", "jpeg"].includes(ext(im.name))) { v._live = true; attach(im, v); }
      else { im._poster = true; attach(v, im); if (im._raw) { attach(v, im._raw); im._subs = null; } }
    }
    for (const x of items) if (!x.dir && !x._of && isMediaN(x.name)) { heads.set(stemKey(relOf(x)), x); full.set(relOf(x).toLowerCase(), x); }
    if (!heads.size) return;
    // Kodi/Jellyfin-Bilder: film-poster.jpg, film-fanart.jpg … zum Video
    for (const x of items) {
      if (x.dir || x._of || x._subs || !NORMX.has(ext(x.name))) continue;
      const st = stemKey(relOf(x)), m = st.match(POSTER);
      if (m) { const h = heads.get(st.slice(0, -m[0].length)); if (h && h !== x && VIDX.has(ext(h.name))) { x._poster = true; heads.delete(st); attach(h, x); } }
    }
    for (const x of items) {
      if (x.dir || x._of || x._subs || !SIDEX.has(ext(x.name))) continue;
      let k = relOf(x).toLowerCase(), h = null;
      for (let n = 0; n < 3 && !h; n++) { const s2 = stemKey(k); if (s2 === k) break; k = s2; h = heads.get(k) || full.get(k); }
      // GoPro: GL010001.LRV / GX010001.THM gehören zu GX010001.MP4 bzw. GH010001.MP4
      if (!h) { const st = stemKey(relOf(x)), b = st.lastIndexOf("/") + 1, nm = st.slice(b); if (/^g[lxh]\d{6}$/.test(nm)) h = heads.get(st.slice(0, b) + "gx" + nm.slice(2)) || heads.get(st.slice(0, b) + "gh" + nm.slice(2)); }
      if (h && h !== x) attach(h, x);
    }
  }
  // eingeklappt? „Nur Hauptdateien“ klappt alle ein – einzelne lassen sich trotzdem auf-/zuklappen
  const subMain = () => LS.get("subMain", false);
  const subOpen = (t, h) => { const s = t.subX || (t.subX = new Set()); return subMain() ? s.has(h.rel) : !s.has(h.rel); };
  // für Kopieren, Verschieben, Löschen, Herunterladen: eingeklappte Begleitdateien gehen mit
  // Hauptdatei umbenannt → Begleitdateien mit gleichem Namensanfang mit umbenennen (wie Lightroom/Explorer-Gruppen)
  // nur wenn die Gruppe eingeklappt ist – ausgeklappt wird nur die angeklickte Datei umbenannt; gibt die Rückgängig-Schritte zurück
  async function renameSubs(t, one, n) {
    const undos = [];
    if (!one || one.dir || !one._subs || subOpen(t, one)) return undos;
    const st = (nm) => (nm.lastIndexOf(".") > 0 ? nm.slice(0, nm.lastIndexOf(".")) : nm);
    const o = st(one.name), nn = st(n); if (o === nn) return undos;
    for (const y of one._subs) {
      if (!y.name.toLowerCase().startsWith(o.toLowerCase())) continue;
      try { const r = await api("fm/rename", { root: t.root, path: y.rel, name: nn + y.name.slice(o.length) }); forget(t.root, [y.rel]); if (r.undo) undos.push(r.undo); } catch (e) { toast("Begleitdatei nicht umbenannt: " + e.message); }
    }
    return undos;
  }
  function withSubs(t, s) {
    const out = [...s], seen = new Set(s.map((x) => x.rel));
    for (const x of s) if (x._subs && !subOpen(t, x)) for (const y of x._subs) if (!seen.has(y.rel)) { seen.add(y.rel); out.push(y); }
    return out;
  }
  function libMatch(t, x) {   // Filter der Mediatheken (Genre, Jahrzehnt, Status, Darsteller …): je Gruppe eines der gewählten
    for (const [k, vs] of Object.entries(t.libf || {})) {
      if (!vs || !vs.length) continue;
      const have = (x.facets || {})[k] || [];
      if (!vs.some((v) => have.includes(v))) return false;
    }
    return true;
  }
  function visible(t) {
    let src = t.search ? t.search.results.map((x) => Object.assign(x, { rel: x.path })) : t.items;
    if (t.lib && !t.search && t.libf) src = src.filter((x) => libMatch(t, x));
    let list = sorted(t, src);
    pairUp(list);
    // RAW direkt unter ihr normales Bild – außer beim Sortieren/Gruppieren nach Dateityp
    if (!["kind", "ext"].includes(t.sort.k) && t.group !== "kind") {
      const out = [];
      for (const x of list) { if (x._of) continue; out.push(x); if (x._subs && subOpen(t, x)) out.push(...x._subs); }
      list = out;
    } else for (const x of list) { delete x._raw; delete x._rawOf; delete x._of; delete x._subs; delete x._live; delete x._poster; }
    if (t.group) {
      const groups = new Map();
      for (const x of list) { const g = groupKey(t, x._of || x); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(x); }
      list = []; for (const [g, xs] of groups) { list.push({ head: g, n: xs.length, rels: xs.flatMap((y) => [y.rel].concat(y._subs && !subOpen(t, y) ? y._subs.map((z) => z.rel) : [])).filter(Boolean) }); list.push(...xs); }
    }
    return list;
  }
  const filesOf = (t) => (t.search ? t.search.results : t.items);
  const selItems = (t = tab()) => filesOf(t).filter((x) => t.sel.has(x.rel));
  // Auswahl für die Leisten – im Layout-Modus wahlweise als Vorschau „Nichts ausgewählt“ / „Dateien ausgewählt“
  const barSel = (t) => { const pv = fm.layoutEdit && fm.layoutEdit.preview;
    if (pv === "none") return []; if (pv === "sel" || pv === "all") { const f = filesOf(t); const x = f.find((y) => !y.dir) || f[0]; return x ? [x] : []; } return selItems(t); };

  // ------------------------------------------------------------ Darstellung: oben
  // Ein Bereich: Tabs über die volle Breite, darunter Adresse/Suche und Befehlsleiste (wie der Windows-Explorer).
  // Mehrere Bereiche: gemeinsame Befehlsleiste oben, Tabs und Adresse je Bereich.
  const wide = () => fm.split === 1 || mobile();
  // Symbolgröße in der Ansicht „Symbole“ folgt dem Regler (wie bei Arke)
  // Kachel-Inhalt: mit Vorschaubild → Bild im echten Format und kleines Symbol oben rechts (Markierfeld bleibt frei);
  // ohne → großes Symbol mittig; Ordner mit Bildern → kleine Vorschaubilder auf dem Ordner (wie bei Arke)
  // Dokumente mit Vorschaubild: PDF (erste Seite), Office/OpenDocument (mitgespeichertes Bild); in der Windows-App
  // liefert Windows selbst die Vorschau für alles, wofür es eine hat
  const DOCTH = /\.(pdf|docx|docm|dotx|xlsx|xlsm|pptx|pptm|ppsx|potx|odt|ods|odp|odg|ott|otp)$/i;
  const LOCALDOCTH = /\.(pdf|docx?|xlsx?|pptx?|ppsx|odt|ods|odp|rtf|psd|ai|eps|svg|stl|3mf|obj|epub|txt|md)$/i;
  const hasTh = (t, x) => !x.dir && (x.kind === "image" || (x.kind === "video" && vOk(x)) || DOCTH.test(x.name) || (String(t.root || "").startsWith("local:") && LOCALDOCTH.test(x.name)));
  function tileTh(t, x) {
    if (x.icon === "history") return `<div class="fm-th fm-thposter"><span class="fm-thico">${svg("repeat", tileIco())}</span>`;
    if (x.thumb && isLib(t.root)) {
      const cnt = x.count != null || (x.dir && x.sub) ? `<span class="fm-immcnt">${[x.dir ? x.sub : "", x.count != null ? fmtNum(x.count) : ""].filter(Boolean).map(esc).join(" · ")}</span>` : "";
      return `<div class="fm-th hasimg ${x.face ? "fm-thface" : x.poster ? "fm-thcover fm-thposter" : x.wide ? "fm-thcover fm-thwide" : "fm-thcover"}"><img loading="lazy" decoding="async" src="${libUrl(t.root, x.thumb, x.poster ? 640 : 320)}" alt="" onerror="this.parentNode.classList.remove('hasimg');this.remove()"><span class="fm-thico">${fico(x, tileIco())}</span>${x.seen ? '<span class="fm-libseen" title="Gesehen">✓</span>' : ""}${cnt}`;
    }    if (t.root === "immich" && x.dir && (x.cover || x.face)) return `<div class="fm-th hasimg ${x.face ? "fm-thface" : "fm-thcover"}"><img loading="lazy" decoding="async" src="${x.face ? immUrl(null, x.face) : immUrl(x.cover, null)}" alt="" onerror="this.parentNode.classList.remove('hasimg');this.remove()"><span class="fm-thico">${fico(x, tileIco())}</span>${x.count != null || x.sub ? `<span class="fm-immcnt">${[x.sub, x.count != null ? fmtNum(x.count) : ""].filter(Boolean).join(" · ")}</span>` : ""}`;
    const th = hasTh(t, x);
    if (th) return `<div class="fm-th hasimg"><img loading="lazy" decoding="async" src="${thumbUrl(t.root, x.rel)}" alt="" onerror="this.parentNode.classList.remove('hasimg');this.remove()"><span class="fm-thico">${fico(x, tileIco())}</span><span class="fm-tbadge">${fico(x, 16)}</span>`;
    if (x.dir) {
      const pk = (fm.peek || {})[t.root + "|" + x.rel];
      return `<div class="fm-th fm-thdir" data-peek="${esc(x.rel)}">${pk && pk.length ? peekHtml(t.root, pk) : ""}<span class="fm-thico">${fico(x, tileIco())}</span>`;
    }
    return `<div class="fm-th"><span class="fm-thico">${fico(x, tileIco())}</span>`;
  }
  const peekHtml = (rootId, pk) => `<span class="fm-peek n${pk.length}">${pk.slice(0, 3).map((y) => `<img loading="lazy" decoding="async" src="${thumbUrl(rootId, y.rel, 160)}" alt="" onerror="this.remove()">`).join("")}</span>`;
  async function loadPeek(i) {
    const t = tab(i); if (!t || t.view !== "tiles" || !t.root || t.root === PC || t.root === TRASH || t.root === "immich") return;
    const P2 = fm.peek || (fm.peek = {});
    const want = (t.items || []).filter((x) => x.dir && !x.online && P2[t.root + "|" + x.rel] === undefined).map((x) => x.rel).slice(0, 150);
    if (!want.length) return;
    want.forEach((r) => { P2[t.root + "|" + r] = null; });
    let res; try { res = await api("fm/peek", { root: t.root, paths: want }); } catch (e) { return; }
    for (const [r, pk] of Object.entries(res.peek || {})) {
      P2[t.root + "|" + r] = pk;
      if (!pk.length) continue;
      const el = $(`.fm-pane[data-pane="${i}"] .fm-thdir[data-peek="${CSS.escape(r)}"]`, root());
      if (el && !el.querySelector(".fm-peek")) el.insertAdjacentHTML("afterbegin", peekHtml(t.root, pk));
    }
  }
  const tileIco = () => Math.max(48, Math.min(160, Math.round(LS.get("tileSize", 120) * 0.62)));
  // Registerkarten: „top“ = ganz oben (bei mehreren Spalten gruppiert), „pane“ = in jeder Spalte (Suche dann oben), „side“ = Seitenleiste
  const tabPos = () => PHONE() ? "top" : LS.get("tabPos", null) || (LS.get("tabsSide", false) ? "side" : "top");
  const tabsSide = () => tabPos() === "side";
  const tabEnd = () => `<span style="flex:1"></span>${rpBtn()}${trashTop() ? trashHtml() : ""}`;
  // obere Zeile: Registerkarten (gruppiert je Spalte) bzw. Suche – immer gleich, egal ob eine oder mehrere Spalten
  function topRow(i) {
    const pos = tabPos(); const n = mobile() ? 1 : fm.split;
    if (pos === "top" && n === 1) return tabsHtml(0, true);
    if (pos === "top") return `<div class="fm-tabs fm-tgrps">${Array.from({ length: n }, (_, j) => `<div class="fm-tgrp ${j === fm.active ? "on" : ""}" data-pane-i="${j}">${tabStrip(j)}</div>`).join("")}${tabEnd()}</div>`;
    return `<div class="fm-tabs fm-tabs-none">${pos === "pane" ? `<span style="flex:1"></span><span class="fm-topsearch" data-pane-i="${i}">${navExtra(i).search}</span>` : ""}${tabEnd()}</div>`;
  }
  function tabsHtml(i, top) {
    return `<div class="fm-tabs">${tabStrip(i)}${top ? tabEnd() : ""}</div>`;
  }
  function tabStrip(i) {
    const p = pane(i);
    return `${p.tabs.map((x, k) => { const r = rootOf(x.root);
      return `<div class="fm-tab ${k === p.cur ? "on" : ""}" data-a="tab" data-k="${k}" data-drop="tab" draggable="true">
        ${!x.path && r.kind === "cloud" && window.rpLoc ? rpLoc.G(({ onedrive: "onedrive", drive: "drive" })[r.provider] || "onedrive", "full", 16) : ico(x.path ? "folder" : rootIco(r), 20)}<span class="notr">${esc(x.path ? base(x.path) : r.name)}</span>
        ${p.tabs.length > 1 ? `<button class="fm-tx" data-a="tab-close" data-k="${k}" aria-label="Tab schließen">✕</button>` : ""}</div>`; }).join("")}
      <button class="fm-btn round sm fm-tadd" data-a="tab-new" aria-label="Neuer Tab" title="Neuer Tab">${svg("plus", 14)}</button>`;
  }
  // Papierkorb oben rechts: Klick löscht Markiertes, beim Ziehen groß und rot
  // Windows-App (Dateimanager): dezenter Knopf zur RAIDPool-Verwaltung
  const rpBtn = () => window.SOLO && window.rpHost ? `<button class="fm-rpbtn" data-a="rpadmin" title="RAIDPool-Verwaltung öffnen (Platten, Freigaben, Duplizierung …)"><svg width="14" height="14" viewBox="0 0 48 48"><rect x="4" y="4" width="40" height="40" rx="11" fill="#3d9df3"/><rect x="12" y="13" width="24" height="9" rx="3" fill="#fff"/><rect x="12" y="26" width="24" height="9" rx="3" fill="#fff" opacity=".85"/></svg><span>RAIDPool</span></button>` : "";
  // Papierkorb-Feld: RAIDPool-Optik oben rechts in der Tab-Zeile, Windows-Optik/App-Fenster neben „Infobereich“
  const trashTop = () => document.documentElement.dataset.look !== "windows" && !document.documentElement.classList.contains("frameless");
  const trashHtml = () => `<button class="fm-trashp" data-a="trash" data-drop="trash" title="Markiertes löschen (Entf) – oder Dateien hierher ziehen">${svg("trash", 15)}<span class="fm-trash-l">Löschen</span><span class="fm-trash-d">Hierher ziehen = löschen</span></button>`;
  function navHtml(i, compact) {
    const t = tab(i); const { act, pct } = xferSum(); const ed = fm.layoutEdit && !PHONE();
    const tools = (compact || LS.get("paneToolsAlways", false)) && !PHONE();
    const P = paneToolParts(i);
    const parts = Object.assign({}, cmdParts(i), {
      nav: `<div class="fm-seg fm-navb"><button data-a="back" ${t.back.length ? "" : "disabled"} aria-label="Zurück" title="Zurück">‹</button>${compact ? "" : `<button data-a="fwd" ${t.fwd.length ? "" : "disabled"} aria-label="Vor" title="Vor">›</button>`}<button data-a="upd" ${t.path || t.root !== PC ? "" : "disabled"} aria-label="Nach oben" title="Nach oben">↑</button>${compact ? "" : `<button data-a="refresh" aria-label="Aktualisieren" title="Aktualisieren">⟳</button>`}</div>`,
      crumbs: `<div class="fm-crumbs notr">${crumbs(t)}<span style="flex:1"></span>
        <button class="fm-fav ${fm.favs.some((f) => f.root === t.root && f.path === t.path) ? "fav-on" : ""}" data-a="pin" title="Diesen Ordner an Favoriten anheften" aria-label="Favorit">${svg("star", 14)}</button></div>`,
      paste: tools || navMoved("paste") ? P.paste : "", mkdir: tools || navMoved("mkdir") ? P.mkdir : "", sort: tools || navMoved("sort") ? P.sort : "", view: tools || navMoved("view") ? P.view : "",
      search: tabPos() === "pane" ? "" : navExtra(i).search,
    });
    const L = lyGet("nav");
    const body = L.order.filter((k) => !L.hidden.includes(k)).map((k) => !parts[k] ? (ed && ["paste", "mkdir", "sort", "view"].includes(k) ? `<span class="fm-lyi" draggable="true" data-ly="nav:${k}" title="${esc(NAV_NAMES[k])} – erscheint bei mehreren Spalten"><span class="fm-lyph">${esc(NAV_NAMES[k])}</span></span>` : "")
      : ed ? `<span class="fm-lyi ${k === "crumbs" ? "grow" : k === "gap" ? "gap" : ""}" draggable="true" data-ly="nav:${k}" title="${esc(NAV_NAMES[k] || CMD_NAMES[k] || k)} – ziehen zum Verschieben">${parts[k]}</span>` : parts[k]).join("");
    return `<div class="fm-nav ${ed ? "fm-lyedit" : ""} ${ed && fm.layoutEdit.preview === "all" ? "fm-lyall" : ""} ${LS.get("hideOff", false) ? "fm-hideoff" : ""}" ${ed && i === 0 ? 'data-lylabel="Bereichsleiste"' : ""}>
      ${!compact && window.SOLO && window.rpNarrow ? `<button class="fm-btn round" data-a="ha-menu" aria-label="Menü">${svg("menu", 16)}</button>` : ""}
      ${!compact ? `<button class="fm-btn round fm-only-mobile" data-a="side" aria-label="Ordner">${svg("menu", 16)}</button>` : ""}
      ${body}
      ${!compact && (fm.jobs.length || fm.uploads.length || (fm.devJobs || []).length) ? `<button class="fm-pill fm-only-mobile ${act ? "busy" : ""}" data-a="jobs">${svg(act ? "copy" : "down", 14)} ${act ? `${pct} %` : ""}${act ? `<i style="width:${pct}%"></i>` : ""}</button>` : ""}
    </div>`;
  }
  // bei mehreren Bereichen: jeder Bereich hat seine eigenen Werkzeuge (wie bei Arke)
  const navMoved = (k) => ((LS.get("cmdLayout", null) || {}).moved || []).includes(k);
  // Teile der Bereichsleiste, die auch in der Befehlsleiste stehen dürfen
  function navExtra(i) {
    const t = tab(i);
    return {
      search: `<label class="fm-search">${svg("search", 14)}<input type="search" data-a="search" placeholder="${esc(t.path ? base(t.path) : rootOf(t.root).name || "")} durchsuchen" value="${esc(t.search ? t.search.q : "")}" aria-label="Suchen"></label>`,
      nav: `<div class="fm-seg fm-navb"><button data-a="back" ${t.back.length ? "" : "disabled"} aria-label="Zurück" title="Zurück">‹</button><button data-a="fwd" ${t.fwd.length ? "" : "disabled"} aria-label="Vor" title="Vor">›</button><button data-a="upd" ${t.path || t.root !== PC ? "" : "disabled"} aria-label="Nach oben" title="Nach oben">↑</button><button data-a="refresh" aria-label="Aktualisieren" title="Aktualisieren">⟳</button></div>`,
      crumbs: `<div class="fm-crumbs notr">${crumbs(t)}<span style="flex:1"></span></div>`,
    };
  }
  function paneToolParts(i) {
    const t = tab(i); const w = t.writable && !fm.readOnly; const media = ["photos", "media"].includes(t.view);
    const VI = { details: "vdet", list: "vdet", tiles: "grid4", cols: "cols", photos: "gallery", media: "play" };
    return {
      paste: `<button class="fm-cmdb ic" data-a="paste" ${fm.clip && w ? "" : "disabled"} title="Einfügen (Strg+V)">${svgPlain("filep", 15)}</button>`,
      mkdir: `<button class="fm-cmdb ic" data-a="mkdir-q" ${w ? "" : "disabled"} title="Neuer Ordner">${svgPlain("folder", 15)}</button>`,
      sort: t.view === "media" ? "" : `<button class="fm-cmdb fm-sortb" data-a="sortmenu" title="Sortieren und gruppieren">${svgPlain("sort", 15)}<span class="fm-sortd">${t.sort.d > 0 ? "▴" : "▾"}</span></button>`,
      view: `<button class="fm-cmdb fm-sortb" data-a="viewmenu" title="Ansicht">${svgPlain(VI[t.view] || "vdet", 15)}<span class="fm-sortd">▾</span></button>`,
    };
  }
  function mirChip(t) {
    const m = t && t.mirror; if (!m || !window.rpLoc || t.search) return "";
    const n = (t.items || []).filter((x) => x.online).length;
    const when = m.running ? "gleicht ab …" : m.last ? (m.last.ok ? fmtAgo(m.last.t) : "⚠️ Fehler") : "neu";
    return `<button class="fm-mirchip ${m.last && !m.last.ok ? "bad" : ""}" data-a="mirchip" title="Gespiegelt mit ${esc(m.targets.map((x) => x.name).join(", "))}">⇄ ${m.targets.map((x) => rpLoc.G(x.p, "full", 15)).join("")}
      <span class="fm-hide-narrow muted">${esc(when)}</span>${n ? `<span class="fm-mirw fm-hide-narrow">· ${n} nur online</span>` : ""} ▾</button>`;
  }
  // Befehlsleiste aus Bausteinen – Reihenfolge und Sichtbarkeit lassen sich unter „Layout anpassen“ ändern (wie bei Arke)
  const CMD_DEFAULT = ["newmenu", "upload", "sep1", "cut", "copy", "paste", "rename", "share", "sep2", "sort", "views", "submode", "more", "gap", "undo", "sep3", "split", "info", "trash"];
  const CMD_NAMES = { newmenu: "Neu", upload: "Hochladen", cut: "Ausschneiden", copy: "Kopieren", paste: "Einfügen", rename: "Umbenennen", share: "Link teilen",
    sort: "Sortieren", views: "Ansichten", submode: "Nur Hauptdateien / Alle Dateien", more: "Weitere ⋯", undo: "Rückgängig", split: "Bereiche", info: "Infobereich", trash: "Löschen", sep1: "Trenner", sep2: "Trenner", sep3: "Trenner", gap: "Abstand" };
  // Layout je Bereich: Reihenfolge + Ausgeblendetes (cmd = Befehlsleiste, nav = Bereichsleiste, side = Seitenleiste)
  const NAV_DEFAULT = ["nav", "crumbs", "paste", "mkdir", "sort", "view", "search"];
  const NAV_NAMES = { nav: "Zurück / Vor / Nach oben", crumbs: "Pfad", paste: "Einfügen", mkdir: "Neuer Ordner", sort: "Sortieren", view: "Ansicht", search: "Suche" };
  const SIDE_NAMES = { start: "Start", favs: "Favoriten", trash: "Papierkorb", tabs: "Registerkarten", view: "Ansicht" };
  const lyDefault = (z) => z === "cmd" ? CMD_DEFAULT : z === "nav" ? NAV_DEFAULT : (fm._sideKeys || []);
  const lyKey = (z) => z === "cmd" ? "cmdLayout" : z === "nav" ? "navLayout" : "sideLayout";
  function lyGet(z) {
    const D = lyDefault(z); const L = LS.get(lyKey(z), null);
    if (z === "side" && !L) { const h = LS.get("sideHide", []) || []; return { order: D.slice(), hidden: h.slice() }; }
    if (!L || !Array.isArray(L.order)) return { order: D.slice(), hidden: [], moved: [] };
    const hidden = (L.hidden || []).slice();
    const ALL = CMD_DEFAULT.concat(NAV_DEFAULT);
    const order = z === "side" ? L.order.slice() : L.order.filter((k) => ALL.includes(k));
    // in die andere Leiste verschoben: dort nicht wieder hinzufügen
    const moved = new Set(L.moved || []);   // aus dieser Leiste in die andere verschoben
    D.forEach((k) => { if (!order.includes(k) && !hidden.includes(k) && !moved.has(k)) { const at = D.indexOf(k); let j = order.length; for (let q = at + 1; q < D.length; q++) { const o = order.indexOf(D[q]); if (o >= 0) { j = o; break; } } order.splice(j, 0, k); } });
    return { order, hidden, moved: (L.moved || []).slice() };
  }
  const lySet = (z, L) => LS.set(lyKey(z), L);
  const cmdLayout = () => lyGet("cmd");
  const sideHide = (k) => lyGet("side").hidden.includes(k);
  function cmdParts(i) {
    const t = tab(i); const s = barSel(t); const w = t.writable && !fm.readOnly; const one = s.length === 1 ? s[0] : null;
    const un = window.undoPeek && window.undoPeek();
    const b = (a, icon, label, dis, text, extra = "") => `<button class="fm-cmdb ${text ? "" : "ic"}" data-a="${a}" ${dis ? "disabled" : ""} title="${esc(label)}" aria-label="${esc(label)}" ${extra}>${svg(icon, 15)}${text ? `<span class="fm-hide-narrow">${text}</span>` : ""}</button>`;
    const media = ["photos", "media"].includes(t.view); const multi = !wide() && fm.split > 1;
    return {
      newmenu: b("newmenu", "plus", "Neu", !w, "Neu ▾"), upload: b("upload", "upl", "Hochladen", !w, "Hochladen"),
      sep1: `<span class="fm-vsep"></span>`, sep2: `<span class="fm-vsep"></span>`, sep3: `<span class="fm-vsep fm-hide-mobile"></span>`,
      cut: b("c-cut", WINNATIVE() ? "cut" : "move", "Ausschneiden (Strg+X)", !(s.length && w)), copy: b("c-copy", "copy", "Kopieren (Strg+C)", !s.length),
      paste: b("paste", WINNATIVE() ? "paste" : "filep", fm.clip ? `Einfügen (${fm.clip.items.length})` : "Einfügen (Strg+V)", !(fm.clip && w), fm.clip ? `${fm.clip.items.length}` : ""),
      rename: b("c-rename", "ren", "Umbenennen (F2)", !(one && w)), share: b("c-share", "link", "Link teilen", !(one && canShare(t.root))),
      sort: t.view === "media" || multi ? "" : `<button class="fm-cmdb fm-sortb" data-a="sortmenu" title="Sortieren und gruppieren" aria-label="Sortieren">${svgPlain("sort", 15)}<span class="fm-sortd">${t.sort.d > 0 ? "▴" : "▾"}</span></button>`,
      views: multi ? "" : `<span class="fm-vquick">${[["details", "vdet", "Details"], ["tiles", "grid4", "Symbole"], ["cols", "cols", "Spalten"], ["photos", "gallery", "Fotos"]].map(([k, ic, l]) =>
        `<button class="fm-cmdb ic ${t.view === k ? "on" : ""}" data-a="view" data-v="${k}" title="${l}" aria-label="${l}">${svgPlain(ic, 15)}</button>`).join("")}<button class="fm-cmdb ic fm-vmore" data-a="viewmenu" title="Weitere Ansichten und Einstellungen" aria-label="Anzeigen">${svgPlain("chevd", 13)}</button></span>`,
      submode: media ? "" : `<div class="fm-seg fm-subseg" title="Begleitdateien (RAW, LRF, XMP, Vorschaubilder …) unter Bildern und Videos">${[["main", "Nur Hauptdateien"], ["all", "Alle Dateien"]].map(([k, l]) =>
        `<button class="${(k === "main") === subMain() ? "on" : ""}" data-a="submode" data-v="${k}" title="${l}">${l}</button>`).join("")}</div>`,
      more: `<button class="fm-cmdb" data-a="moremenu" title="Weitere" aria-label="Weitere">⋯</button>`,
      gap: `<span class="fm-cmdgap" style="flex:1"></span>${mirChip(t)}`,
      undo: b("undo", "undo", un ? "Rückgängig: " + un + " (Strg+Z)" : "Nichts zum Rückgängigmachen", !un),
      split: `<div class="fm-seg fm-hide-mobile">${[[1, "one", "Ein Bereich"], [2, "two", "Zwei nebeneinander"], [3, "three", "Drei nebeneinander"]].map(([n, k, l]) =>
        `<button class="ic ${fm.split === n ? "on" : ""}" data-a="split" data-v="${n}" title="${l}" aria-label="${l}">${svg(k, 14)}</button>`).join("")}</div>`,
      info: `<button class="fm-cmdb fm-hide-mobile ${fm.info ? "on" : ""}" data-a="info" title="Infobereich" aria-label="Infobereich">${svg("info", 15)}<span class="fm-hide-narrow">Infobereich</span></button>`,
      trash: trashTop() ? "" : `<span class="fm-vsep"></span>${trashHtml()}`,
    };
  }
  function cmdHtml(i) {
    const parts = Object.assign({}, paneToolParts(i), navExtra(i), cmdParts(i)); const L = cmdLayout(); const ed = fm.layoutEdit;
    const nm = (k) => CMD_NAMES[k] || NAV_NAMES[k] || k;
    const wrap = (k) => ed ? `<span class="fm-lyi ${k === "gap" ? "gap" : k === "crumbs" ? "grow" : ""}" draggable="true" data-ly="cmd:${k}" title="${esc(nm(k))} – ziehen zum Verschieben">${parts[k] || `<span class="fm-lyph">${esc(nm(k))}</span>`}</span>` : parts[k] || "";
    return `<div class="fm-cmd ${ed ? "fm-lyedit" : ""} ${ed && fm.layoutEdit.preview === "all" ? "fm-lyall" : ""} ${LS.get("hideOff", false) ? "fm-hideoff" : ""}" ${ed ? 'data-lylabel="Befehlsleiste"' : ""}>${L.order.filter((k) => !L.hidden.includes(k)).map(wrap).join("")}</div>`;
  }
  // ------------------------------------------------------------ Layout anpassen (wie Arke)
  function layoutStart() {
    fm.layoutEdit = { preview: "all", snap: Object.fromEntries(["cmdLayout", "navLayout", "sideLayout", "sideHide", "tabsSide", "tabPos", "paneToolsAlways", "hideOff"].map((k) => [k, LS.get(k, null)])) };
    closeMenu(); renderAll(); layoutPanel();
  }
  function layoutEnd(keep) {
    const S = fm.layoutEdit && fm.layoutEdit.snap;
    if (!keep && S) for (const k in S) LS.set(k, S[k]);
    fm.layoutEdit = null; const el = $(".fm-lypanel", root()); if (el) el.remove(); renderAll();
    if (keep) toast("Layout gespeichert");
  }
  const lyName = (z, k) => z === "cmd" ? CMD_NAMES[k] || k : z === "nav" ? NAV_NAMES[k] || k : SIDE_NAMES[k] || (k.startsWith("sec:") ? k.slice(4) : k);
  function layoutPanel() {
    const R = root(); let el = $(".fm-lypanel", R);
    if (!el) { el = document.createElement("div"); el.className = "fm-lypanel"; R.appendChild(el); }
    const hid = ["cmd", "nav", "side"].flatMap((z) => lyGet(z).hidden.map((k) => [z, k]));
    const ZL = { cmd: "Befehlsleiste", nav: "Bereichsleiste", side: "Seitenleiste" };
    el.innerHTML = `<div class="fm-lyhead">${svg("edit", 15)}<b>Layout bearbeiten</b><span class="muted">Schaltflächen und Seitenleisten-Bereiche ziehen zum Verschieben, auf „Ausblenden“ ziehen zum Entfernen; Esc bricht ab.</span><span style="flex:1"></span>
        <button class="fm-cmdb" data-ly-a="reset">${svg("undo", 14)}<span>Alles zurücksetzen</span></button><button class="fm-btn" data-ly-a="cancel">Abbrechen</button><button class="fm-btn primary" data-ly-a="done">Fertig</button></div>
      <div class="fm-lybody">
        <div class="fm-lycol"><div class="fm-lyh">Ausgeblendet</div><div class="fm-lyhidden">${hid.length ? hid.map(([z, k]) => `<span class="fm-lychip" draggable="true" data-ly="${z}:${esc(k)}" title="Zurückholen: anklicken oder an die gewünschte Stelle ziehen"><small>${ZL[z]}</small> ${esc(lyName(z, k))}</span>`).join("") : `<span class="muted">nichts</span>`}</div></div>
        <div class="fm-lycol"><div class="fm-lyh">Leisten in der Vorschau</div><div class="fm-lypv">${[["all", "Alle Schaltflächen"], ["none", "Nichts ausgewählt"], ["sel", "Dateien ausgewählt"]].map(([k, l]) => `<button class="fm-lypvb ${(fm.layoutEdit.preview || "all") === k ? "on" : ""}" data-ly-a="pv" data-v="${k}">${l}</button>`).join("")}</div>
          <button class="fm-vptog" data-ly-a="hideoff"><span>Nicht verfügbare Schaltflächen ausblenden</span><i class="fm-sw ${LS.get("hideOff", false) ? "on" : ""}"></i></button></div>
        <div class="fm-lycol"><div class="fm-lyh">Registerkarten</div><div class="fm-lycards">
          <button class="fm-lycard ${tabPos() === "top" ? "on" : ""}" data-ly-a="tabpos" data-v="top"><i class="t1"></i>Ganz oben</button>
          <button class="fm-lycard ${tabPos() === "pane" ? "on" : ""}" data-ly-a="tabpos" data-v="pane"><i class="t3"></i>Eigene Zeile</button>
          <button class="fm-lycard ${tabPos() === "side" ? "on" : ""}" data-ly-a="tabpos" data-v="side"><i class="t2"></i>Seitenleiste</button></div></div>
        <div class="fm-lycol"><div class="fm-lyh">Bereichsleiste</div>
          <button class="fm-vptog" data-ly-a="ptools"><span>Werkzeuge auch bei einer Spalte</span><i class="fm-sw ${LS.get("paneToolsAlways", false) ? "on" : ""}"></i></button>
          <button class="fm-vptog" data-ly-a="bars"><span>Füllstand der Laufwerke</span><i class="fm-sw ${lyGet("side").hidden.includes("bars") ? "" : "on"}"></i></button></div>
        <div class="fm-lytrash" data-lytrash="1">${svg("trash", 22)}<span>Zum Ausblenden hier ablegen</span></div>
      </div>`;
    if (!el._wired) {
      el._wired = true;
      el.addEventListener("click", (e) => {
        const a = e.target.closest("[data-ly-a]"); const chip = e.target.closest(".fm-lychip");
        if (chip) { const [z, k] = lySplit(chip.dataset.ly); const L = lyGet(z); L.hidden = L.hidden.filter((x) => x !== k); if (!L.order.includes(k)) { const gi = L.order.indexOf("gap"); L.order.splice(z === "cmd" && gi >= 0 ? gi : L.order.length, 0, k); } lySet(z, L); renderAll(); layoutPanel(); return; }
        if (!a) return; const k = a.dataset.lyA;
        if (k === "done") layoutEnd(true); else if (k === "cancel") layoutEnd(false);
        else if (k === "reset") { ["cmdLayout", "navLayout", "sideLayout", "sideHide", "hideOff"].forEach((x) => LS.set(x, null)); LS.set("tabsSide", false); LS.set("tabPos", null); LS.set("paneToolsAlways", false); renderAll(); layoutPanel(); }
        else if (k === "tabpos") { LS.set("tabPos", a.dataset.v); LS.set("tabsSide", a.dataset.v === "side"); renderAll(); layoutPanel(); }
        else if (k === "pv") { fm.layoutEdit.preview = a.dataset.v; renderAll(); layoutPanel(); }
        else if (k === "hideoff") { LS.set("hideOff", !LS.get("hideOff", false)); renderAll(); layoutPanel(); }
        else if (k === "ptools") { LS.set("paneToolsAlways", !LS.get("paneToolsAlways", false)); renderAll(); layoutPanel(); }
        else if (k === "bars") { const L = lyGet("side"); L.hidden.includes("bars") ? (L.hidden = L.hidden.filter((x) => x !== "bars")) : L.hidden.push("bars"); lySet("side", L); renderSide(); layoutPanel(); }
      });
    }
  }
  const lySplit = (v) => { const i = v.indexOf(":"); return [v.slice(0, i), v.slice(i + 1)]; };
  // Ziehen im Layout-Modus: Befehlsleiste, Bereichsleiste und Seitenleiste – jeweils innerhalb des eigenen Bereichs
  function layoutDnD(R) {
    const $$ = (q, el) => [...(el || document).querySelectorAll(q)];
    let cur = null;
    const zoneOf = (el) => el.closest(".fm-cmd") ? "cmd" : el.closest(".fm-nav") ? "nav" : el.closest(".fm-side") ? "side" : null;
    const clear = () => { $$(".fm-lyi.before, .fm-lyi.after, .fm-lyi.drag", R).forEach((x) => x.classList.remove("before", "after", "drag")); $$(".fm-lytrash", R).forEach((x) => x.classList.remove("on")); };
    R.addEventListener("click", (e) => { if (fm.layoutEdit && e.target.closest && e.target.closest(".fm-lyi")) { e.preventDefault(); e.stopPropagation(); } }, true);
    R.addEventListener("dragstart", (e) => {
      const it = fm.layoutEdit && e.target.closest && e.target.closest("[data-ly]"); if (!it) return;
      e.stopPropagation(); cur = it.dataset.ly; e.dataTransfer.setData("text/x-rply", cur); e.dataTransfer.effectAllowed = "move"; it.classList.add("drag");
    }, true);
    R.addEventListener("dragover", (e) => {
      if (!fm.layoutEdit || !cur) return; e.preventDefault(); e.stopPropagation();
      clear(); const src = R.querySelector(`[data-ly="${CSS.escape(cur)}"]`); if (src) src.classList.add("drag");
      if (e.target.closest(".fm-lytrash")) { $$(".fm-lytrash", R).forEach((x) => x.classList.add("on")); return; }
      const it = e.target.closest(".fm-lyi"); if (!it || lySplit(it.dataset.ly)[0] !== lySplit(cur)[0]) return;
      const r = it.getBoundingClientRect(); const vert = lySplit(cur)[0] === "side";
      it.classList.add(vert ? (e.clientY < r.top + r.height / 2 ? "before" : "after") : (e.clientX < r.left + r.width / 2 ? "before" : "after"));
    }, true);
    R.addEventListener("drop", (e) => {
      if (!fm.layoutEdit || !cur) return; e.preventDefault(); e.stopPropagation();
      const [z, k] = lySplit(cur); cur = null; clear(); const L = lyGet(z);
      if (e.target.closest(".fm-lytrash")) { L.order = L.order.filter((x) => x !== k); if (!L.hidden.includes(k)) L.hidden.push(k); }
      else {
        const it = e.target.closest(".fm-lyi"); const zt = zoneOf(e.target);
        if (!zt || (zt !== z && (zt === "side" || z === "side"))) return;
        L.hidden = L.hidden.filter((x) => x !== k); L.order = L.order.filter((x) => x !== k);
        const T = zt === z ? L : lyGet(zt);
        if (zt !== z) {   // in die andere Leiste: hier merken, dass es verschoben wurde
          L.moved = [...new Set((L.moved || []).concat(k))]; T.moved = (T.moved || []).filter((x) => x !== k);
          T.order = T.order.filter((x) => x !== k); T.hidden = T.hidden.filter((x) => x !== k);
        }
        const [, kt] = it ? lySplit(it.dataset.ly) : [null, null];
        if (it && kt !== k) { const r = it.getBoundingClientRect(); let j = T.order.indexOf(kt); if (zt === "side" ? e.clientY >= r.top + r.height / 2 : e.clientX >= r.left + r.width / 2) j++; T.order.splice(j, 0, k); }
        else T.order.push(k);
        if (zt !== z) lySet(zt, T);
      }
      lySet(z, L); renderAll(); layoutPanel();
    }, true);
    R.addEventListener("dragend", () => { cur = null; clear(); }, true);
  }
  // Handy (Android-App): oben Suche, Pfad als Chips, Filter-Chips – bei Auswahl eine Auswahlleiste
  function phoneTop(i) {
    const t = tab(i); const s = selItems(t);
    if (s.length) return `<div class="ph-selbar"><button class="ph-ib" data-a="selnone" aria-label="Auswahl aufheben">${svg("x", 22)}</button>
      <span class="ph-selt">${fmtNum(s.length)} ausgewählt</span><button class="ph-ib" data-a="ph-share" aria-label="Teilen">${svg("ashare", 21)}</button>
      <button class="ph-ib" data-a="cball" aria-label="Alle auswählen">${svg("sel", 21)}</button><button class="ph-ib" data-a="ph-more" aria-label="Weitere">${svg("dots", 22)}</button></div>`;
    const r = rootOf(t.root); const parts = t.path ? t.path.split("/") : [];
    let acc = "";
    const chips = t.root === PC ? [`<span class="ph-chip on">${esc(pcName())}</span>`]
      : [`<button class="ph-chip ${parts.length ? "" : "on"}" data-a="crumb" data-path="">${svg(rootIco(r) === "folder" ? "folder" : rootIco(r), 16)}<span class="notr">${esc(r.name || "")}</span></button>`]
        .concat(parts.map((p, k) => { acc = join(acc, p); return `<span class="ph-sep">${svg("chevr", 14)}</span><button class="ph-chip ${k === parts.length - 1 ? "on" : ""}" data-a="crumb" data-path="${esc(acc)}"><span class="notr">${esc(p)}</span></button>`; }));
    const media = ["photos", "media"].includes(t.view);
    const sortTxt = { name: "Name", mtime: "Datum", size: "Größe", kind: "Typ", ext: "Endung" }[t.sort.k] || "Name";
    const viewTxt = { list: "Liste", details: "Liste", tiles: "Kacheln", photos: "Fotos", media: "Medien" }[t.view] || "Liste";
    return `<div class="ph-search"><button class="ph-ib" data-a="side" aria-label="Orte">${svg("menu", 22)}</button>
        <input type="search" data-a="search" placeholder="In „${esc(t.path ? base(t.path) : r.name || "")}“ suchen" value="${esc(t.search ? t.search.q : "")}" aria-label="Suchen">
        <button class="ph-ib" data-a="moremenu" aria-label="Weitere">${svg("dots", 22)}</button></div>
      <div class="ph-chips ph-crumbs notr">${chips.join("")}</div>
      <div class="ph-chips">${media ? "" : `<button class="ph-chip ${subMain() ? "on" : ""}" data-a="submode" data-v="${subMain() ? "all" : "main"}">${subMain() ? svg("check", 15) : ""}Nur Hauptdateien</button>`}
        ${media ? "" : `<button class="ph-chip" data-a="sortmenu">${svg("list", 15)}${sortTxt}</button>`}<button class="ph-chip" data-a="viewmenu">${svg(t.view === "tiles" ? "two" : t.view === "photos" ? "image" : t.view === "media" ? "play" : "list", 15)}${viewTxt}</button>
        ${fm.jobs.length || fm.uploads.length || (fm.devJobs || []).length ? (() => { const { act, pct } = xferSum(); return `<button class="ph-chip ${act ? "on" : ""}" data-a="jobs">${svg(act ? "copy" : "down", 15)}${act ? pct + " %" : "Übertragungen"}</button>`; })() : ""}</div>`;
  }
  function renderTop() {
    const el = $(".fm-top", root()); if (!el || !fm.panes) return;
    const i = Math.min(fm.active, (mobile() ? 1 : fm.split) - 1);
    const act = document.activeElement; const inSearch = act && act.dataset && act.dataset.a === "search" && el.contains(act);
    const sel = inSearch ? [act.selectionStart, act.selectionEnd] : null;
    root().classList.toggle("phone", PHONE());
    if (PHONE()) { el.innerHTML = phoneTop(0); if (inSearch) { const n = $("input[data-a=search]", el); if (n) { n.focus(); try { n.setSelectionRange(sel[0], sel[1]); } catch (e) { /* egal */ } } } return; }
    el.classList.add("wide");
    el.innerHTML = `${topRow(i)}<div class="fm-chrome">${cmdHtml(i)}</div>`;
    if (inSearch) { const n = $("input[data-a=search]", el); if (n) { n.focus(); try { n.setSelectionRange(sel[0], sel[1]); } catch (e) { /* egal */ } } }
  }
  function renderCmd() {   // nur die Befehlsleiste (Auswahl geändert) – Suche bleibt unberührt
    if (PHONE()) return renderTop();
    const c = $(".fm-top .fm-cmd", root()); if (!c) return renderTop();
    const i = wide() ? 0 : Math.min(fm.active, fm.split - 1);
    c.outerHTML = cmdHtml(i);
  }
  const fmtAgo = (t) => { const d = Date.now() / 1000 - t; return d < 90 ? "gerade eben" : d < 3600 ? `vor ${Math.round(d / 60)} Min.` : d < 86400 ? `vor ${Math.round(d / 3600)} Std.` : fmtDate(t); };

  // ------------------------------------------------------------ Ordnerbaum
  function openTreeTo(rootId, path) {
    const parts = path.split("/"); let acc = "";
    fm.treeOpen.add(rootId + "|");
    for (let i = 0; i < parts.length - 1; i++) { acc = join(acc, parts[i]); fm.treeOpen.add(rootId + "|" + acc); }
  }
  async function treeKids(rootId, path) {
    const k = rootId + "|" + path;
    if (!fm.treeCache[k]) {
      fm.treeCache[k] = "loading";
      try { fm.treeCache[k] = (await api("fm/tree?" + q({ root: rootId, path }))).dirs.filter((d) => !isGhost(rootId, d.path)); } catch (e) { fm.treeCache[k] = []; }
      renderSide();
    }
    return fm.treeCache[k];
  }
  function renderSide() {
    const el = $(".fm-side", root()); if (!el) return;
    const t = tab();
    const cur = t ? t.root + "|" + t.path : "";
    const blocks = []; let out = [];
    const blk = (k) => { out = []; blocks.push([k, out]); };
    let pcSec = false;
    const node = (rootId, path, label, kind, depth, meta) => {
      const k = rootId + "|" + path;
      const open = fm.treeOpen.has(k);
      const kids = open ? treeKids(rootId, path) && fm.treeCache[k] : null;
      const hasKids = !Array.isArray(fm.treeCache[k]) || fm.treeCache[k].length > 0;
      const r = !path && depth === 0 ? fm.roots.find((x) => x.id === rootId) : null;
      const fill = r && r.total && !sideHide("bars") ? Math.max(1, Math.round((1 - r.free / r.total) * 100)) : 0;
      out.push(`<a class="fm-tn ${k === cur ? "on" : ""} ${fill ? "fm-tnbar" : ""}" style="padding-left:${6 + depth * 14}px" data-a="tree-go" data-root="${esc(rootId)}" data-path="${esc(path)}" data-drop="tree" draggable="${path ? "true" : "false"}">
        <span class="fm-chev" data-a="tree-tog" data-k="${esc(k)}">${hasKids ? (open ? "▾" : "▸") : ""}</span>
        ${kind === "folder" && path ? folderIco(rootId, path, 22, label) : !path && winRoot(rootId) ? shellRootIco(rootId, 20, kind) : ico(kind, 22)}<span class="fm-tl notr">${esc(label)}</span>${meta ? `<span class="fm-tm">${esc(meta)}</span>` : ""}${fill ? `<i class="fm-tbar ${fill >= 90 ? "low" : ""}" style="--f:${fill}%"></i>` : ""}</a>`);
      if (open && Array.isArray(kids)) for (const d of kids) node(rootId, d.path, d.name, "folder", depth + 1);
      if (open && kids === "loading") out.push(`<div class="fm-tn muted" style="padding-left:${26 + depth * 14}px">…</div>`);
    };
    const tiles = !PHONE();   // wie Arke: Favoriten als kleine Kacheln
    blk("start"); out.push(`<a class="fm-tn fm-start ${cur === PC + "|" ? "on" : ""}" data-a="tree-go" data-root="${PC}" data-path="" title="Übersicht über alle Orte">${svg("home", 15)}<span class="fm-tl">Start</span></a>`);
    const favsHidden = false; blk("favs");
    if (!favsHidden) out.push(`<div class="fm-favs ${tiles ? "tiles" : ""}" data-drop="fav"><div class="fm-sec">${svg("star", 11)} Favoriten</div>`);
    if (!favsHidden && tiles && fm.favs.length) out.push(`<div class="fm-ftiles">${fm.favs.map((f) => `<a class="fm-ft ${f.root + "|" + f.path === cur ? "on" : ""}" data-a="tree-go" data-root="${esc(f.root)}" data-path="${esc(f.path)}" data-drop="tree" data-fav="${esc(f.root + "|" + f.path)}" draggable="true" title="${esc(f.name)}">
        ${f.path ? folderIco(f.root, f.path, 22, f.name) : winRoot(f.root) ? shellRootIco(f.root, 20, rootIco(rootOf(f.root))) : ico(rootIco(rootOf(f.root)), 22)}<span class="notr">${esc(f.name)}</span><span class="fm-x" data-a="unfav" data-k="${esc(f.root + "|" + f.path)}" title="Von Favoriten lösen">✕</span></a>`).join("")}</div>`);
    if (!favsHidden && !tiles) for (const f of fm.favs) out.push(`<a class="fm-tn ${f.root + "|" + f.path === cur ? "on" : ""}" style="padding-left:6px" data-a="tree-go" data-root="${esc(f.root)}" data-path="${esc(f.path)}" data-drop="tree" data-fav="${esc(f.root + "|" + f.path)}" draggable="true">
        <span class="fm-chev"></span>${f.path ? folderIco(f.root, f.path, 22, f.name) : winRoot(f.root) ? shellRootIco(f.root, 20, rootIco(rootOf(f.root))) : ico(rootIco(rootOf(f.root)), 22)}<span class="fm-tl notr">${esc(f.name)}</span><span class="fm-x" data-a="unfav" data-k="${esc(f.root + "|" + f.path)}" title="Von Favoriten lösen">✕</span></a>`);
    if (!favsHidden && !fm.favs.length) out.push(`<div class="fm-favhint">Ordner hierher ziehen oder per Rechtsklick „An Favoriten anheften“</div>`);
    if (!favsHidden) out.push(`</div>`);
    blk("trash");
    if ((!fm.limited && fm.roots.some((r) => r.kind === "pool")) || LOCALBIN()) {
      if (!fm._trT || Date.now() - fm._trT > 60000) { fm._trT = Date.now(); loadTrash(false); }
      const T = { total: binTotal() };
      out.push(`<a class="fm-tn fm-binside ${cur === TRASH + "|" ? "on" : ""}" style="padding-left:6px" data-a="tree-go" data-root="${TRASH}" data-path="" data-drop="trash" title="Papierkorb – Gelöschtes zurückholen">
        <span class="fm-chev"></span>${svg("trash", 16)}<span class="fm-tl">Papierkorb</span>${T && T.total ? `<span class="fm-tm">${fmtBytes(T.total)}</span>` : ""}</a>`);
    }
    const secs = [[window.rpAndroid ? "Dieses Gerät" : "Dieser PC", (r) => r.local && !r.cloud], ["Cloud", (r) => (r.local && r.cloud) || (!r.local && r.kind === "cloud")], ["Meine Freigaben", (r) => !r.local && r.kind === "share"], ["Home Assistant", (r) => !r.local && r.kind === "ha"], ["Fotos (Immich)", (r) => r.kind === "immich"], ["Mediatheken", (r) => r.kind === "lib"], ["Pools", (r) => !r.local && r.kind === "pool"], ["Weitere Platten", (r) => !r.local && (r.kind === "disk" || r.kind === "usb")], ["Netzwerk", (r) => !r.local && r.kind === "net"]];
    for (const [title, f] of secs) {
      const rs = fm.roots.filter(f); if (!rs.length) continue;
      blk("sec:" + title); const pcHere = title === "Dieser PC" || (!window.rpHost && !pcSec); if (pcHere) pcSec = true;
      out.push(pcHere ? `<a class="fm-sec fm-sec-pc" data-a="tree-go" data-root="${PC}" data-path="" title="${esc(pcName())} – alle Orte im Überblick">${title}</a>` : `<div class="fm-sec">${title}</div>`);
      for (const r of rs) node(r.id, "", r.name, rootIco(r), 0, r.local && r.cloud ? "dieser PC" : r.total ? fmtBytes(r.free) + " frei" : r.mounted ? (r.kind === "cloud" ? "Server" : "") : "aus");
    }
    if (!fm.roots.length) { blk("empty"); out.push(fm.limited
      ? `<div class="fm-empty">${fm.smbUser ? "Für dich ist noch kein Ordner freigegeben." : "Zu deinem Home-Assistant-Konto gibt es noch keinen Freigabe-Benutzer."}
          <div class="fm-xs" style="margin-top:6px;white-space:normal">${fm.smbUser ? "Ein Administrator kann dir im Reiter „Freigaben“ Zugriff geben." : "Ein Administrator kann ihn im Reiter „Freigaben“ anlegen (gleicher Name wie in Home Assistant, z. B. über „Aus Home Assistant übernehmen“)."}</div></div>`
      : `<div class="fm-empty">Noch kein Pool und keine Platte eingebunden.</div>`); }
    if (tabsSide()) {
      blk("tabs");
      const n = mobile() ? 1 : fm.split;
      out.push(`<div class="fm-sec fm-tabsec">${svg("sidebar", 11)} Registerkarten<span style="flex:1"></span><button class="fm-secb" data-a="tab-new" title="Neuer Tab">${svg("plus", 13)}</button><button class="fm-secb" data-a="tabs-top" title="Registerkarten wieder oben zeigen">${svg("up", 13)}</button></div>`);
      for (let j = 0; j < n; j++) {
        const p = pane(j); if (!p) continue;
        if (n > 1) out.push(`<div class="fm-tabgrp">Bereich ${j + 1}</div>`);
        p.tabs.forEach((x, k) => { const r = rootOf(x.root); const on = k === p.cur;
          out.push(`<a class="fm-tn fm-stab ${on && (j === fm.active || n === 1) ? "on" : ""} ${on ? "cur" : ""}" style="padding-left:6px" data-a="tab" data-k="${k}" data-pane-i="${j}">
            <span class="fm-chev"></span>${ico(x.path ? "folder" : rootIco(r), 20)}<span class="fm-tl notr">${esc(x.path ? base(x.path) : r.name)}</span>${p.tabs.length > 1 ? `<span class="fm-x" data-a="tab-close" data-k="${k}" title="Tab schließen">✕</span>` : ""}</a>`); });
      }
    }
    blk("view"); out.push(`<div class="fm-sec">Ansicht</div>
      <label class="fm-chk"><input type="checkbox" data-a="hidden" ${LS.get("hidden", false) ? "checked" : ""}> Versteckte Dateien zeigen</label>
      <label class="fm-chk fm-vtm">Video-Vorschaubilder <select data-a="vthumb">${[[0, "aus"], [2, "bis 2 GB"], [5, "bis 5 GB"], [10, "bis 10 GB"], [20, "bis 20 GB"], [-1, "alle"]].map(([v, n]) => `<option value="${v}" ${LS.get("vthumbMax", 10) === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>`);
    // Reihenfolge und Sichtbarkeit aus „Layout anpassen“
    fm._sideKeys = blocks.map((b) => b[0]).filter((k) => k !== "empty");
    const L = lyGet("side"); const ed = fm.layoutEdit && !PHONE();
    const rank = (k) => { const j = L.order.indexOf(k); return j < 0 ? 1e3 + fm._sideKeys.indexOf(k) : j; };
    const sorted = blocks.filter(([k, o]) => o.length && !L.hidden.includes(k)).sort((a, b) => rank(a[0]) - rank(b[0]));
    el.classList.toggle("fm-lyedit", !!ed); if (ed) el.dataset.lylabel = "Seitenleistenbereiche"; else delete el.dataset.lylabel;
    el.innerHTML = sorted.map(([k, o]) => ed && k !== "empty" ? `<div class="fm-lyi fm-lyside" draggable="true" data-ly="side:${esc(k)}" title="${esc(lyName("side", k))} – ziehen zum Verschieben">${o.join("")}</div>` : o.join("")).join("");
  }

  // ------------------------------------------------------------ Bereiche
  function renderAll() {
    const el = $(".fm-panes", root()); if (!el) return;
    const n = mobile() ? 1 : fm.split;
    if (fm.active >= n) fm.active = 0;
    el.className = "fm-panes n" + n;
    if (el.querySelectorAll(".fm-pane").length !== n) el.innerHTML = Array.from({ length: n }, (_, i) => (i ? `<div class="fm-psplit" data-ps="${i - 1}" title="Breite ändern (Doppelklick: gleich breit)"></div>` : "") + `<div class="fm-pane" data-pane="${i}"></div>`).join("");
    applyPaneW(el, n);
    for (let i = 0; i < n; i++) renderPane(i);
    renderSide(); renderInfo(); renderActbar(); renderTop(); renderXfer();
  }
  // Breite der Bereiche nebeneinander (Schieber dazwischen, wie bei Seitenleiste und Infobereich)
  function applyPaneW(el, n) {
    const w = (LS.get("paneW" + n, null) || []).slice(0, n);
    const fr = n > 1 && w.length === n ? w : Array(n).fill(1);
    el.style.gridTemplateColumns = n > 1 ? fr.map((f, i) => (i ? "0px " : "") + `minmax(180px, ${f}fr)`).join(" ") : "";
  }
  // ------------------------------------------------------------ Schnellsprung (Strg+P) wie bei Arke
  function quickJump() {
    const R = root(); let el = $(".fm-qj", R);
    if (!el) { el = document.createElement("div"); el.className = "fm-qj"; R.appendChild(el); }
    el.innerHTML = `<div class="fm-qjbox"><label class="fm-qjin">${svg("search", 15)}<input type="text" placeholder="Ordner oder Pfad eingeben, oder > für Befehle" spellcheck="false"></label>
      <div class="fm-qjl"></div><div class="fm-qjk"><span><kbd>Enter</kbd> öffnen</span><span><kbd>Strg+Enter</kbd> neuer Tab</span>${!mobile() ? `<span><kbd>Umschalt+Enter</kbd> daneben öffnen</span>` : ""}<span><kbd>Esc</kbd> schließen</span></div></div>`;
    el.hidden = false;
    const inp = $("input", el), list = $(".fm-qjl", el);
    let res = [], hi = 0, seq = 0;
    const name = (r) => r.path ? base(r.path) : rootOf(r.root).name;
    const where = (r) => [rootOf(r.root).name].concat(r.path && parent(r.path) ? parent(r.path).split("/") : []).join(" › ");
    const CMDS = [["start", "home", "Start"], ["trash", "trash", "Papierkorb"], ["split2", "two", "Zwei Bereiche nebeneinander"], ["split3", "three", "Drei Bereiche nebeneinander"], ["split1", "one", "Ein Bereich"], ["newtab", "plus", "Neuer Tab"], ["hidden", "eye", "Ausgeblendete Elemente ein/aus"]];
    const draw = () => {
      list.innerHTML = res.length ? res.map((r, k) => `<button class="fm-qji ${k === hi ? "on" : ""}" data-k="${k}">${r.cmd ? svg(r.ic, 16) : r.dir === false ? fico({ name: r.name, kind: r.kind || "file" }, 18) : ico(r.path ? "folder" : rootIco(rootOf(r.root)), 18)}
        <b class="notr">${esc(r.cmd ? "> " + r.label : r.name || name(r))}</b><span class="muted notr">${r.cmd ? "" : esc(r.where || where(r))}</span><span class="fm-qjt">${esc(r.tag || "")}</span></button>`).join("") : `<div class="muted" style="padding:10px 14px">Nichts gefunden</div>`;
    };
    const update = async () => {
      const v = inp.value.trim(); const my = ++seq; hi = 0;
      if (v.startsWith(">")) { const w = v.slice(1).trim().toLowerCase(); res = CMDS.filter(([, , l]) => l.toLowerCase().includes(w)).map(([k, ic, l]) => ({ cmd: k, ic, label: l, tag: "Befehl" })); return draw(); }
      const w = v.toLowerCase();
      const seen = new Set(); const add = (r, tag) => { const k = r.root + "|" + r.path; if (seen.has(k) || !fm.roots.some((x) => x.id === r.root)) return; seen.add(k); res.push(Object.assign({ tag }, r)); };
      res = [];
      const m = (r) => !w || name(r).toLowerCase().includes(w) || (r.path || "").toLowerCase().includes(w);
      fm.favs.filter(m).forEach((r) => add({ root: r.root, path: r.path }, "Favorit"));
      LS.get("recentDirs", []).filter(m).forEach((r) => add(r, "Zuletzt verwendet"));
      fm.roots.filter((r) => !w || r.name.toLowerCase().includes(w)).forEach((r) => add({ root: r.id, path: "" }, "Ort"));
      res = res.slice(0, 12); draw();
      // ab 2 Zeichen: Ordner und Dateien im aktuellen Ort suchen (Index des Servers)
      const t = tab(); if (w.length < 2 || !t || !t.root || t.root === PC || t.root === TRASH) return;
      try {
        const r = await api("fm/search?" + q({ root: t.root, path: "", q: v, limit: 30 }));
        if (my !== seq) return;
        for (const x of (r.results || []).slice(0, 15)) { const pth = x.rel || x.path; if (!pth) continue; const k = t.root + "|" + pth; if (seen.has(k)) continue; seen.add(k);
          res.push({ root: t.root, path: pth, name: x.name || base(pth), dir: !!x.dir, kind: x.kind, tag: x.dir ? "Ordner" : "Datei" }); }
        draw();
      } catch (e) { /* egal */ }
    };
    const pick = async (r, how) => {
      el.hidden = true; if (!r) return;
      const i = fm.active;
      if (r.cmd) {
        if (r.cmd === "start") go(PC, "", i); else if (r.cmd === "trash") go(TRASH, "", i);
        else if (r.cmd.startsWith("split")) { fm.split = +r.cmd.slice(5); LS.set("split", fm.split); renderAll(); }
        else if (r.cmd === "newtab") { const t = tab(i); const p = pane(i); p.tabs.push(newTab(t.root, t.path)); p.cur = p.tabs.length - 1; await load(i); saveLast(); renderAll(); }
        else if (r.cmd === "hidden") { LS.set("hidden", !LS.get("hidden", false)); reloadAll(); }
        return;
      }
      const dirPath = r.dir === false ? parent(r.path) : r.path;
      let j = i;
      if (how === "side" && !mobile()) { if (fm.split < 2) { fm.split = 2; LS.set("split", 2); renderAll(); } j = i === 0 ? 1 : 0; }
      if (how === "tab") { const p = pane(j); p.tabs.push(newTab(r.root, dirPath)); p.cur = p.tabs.length - 1; fm.active = j; await load(j); saveLast(); renderAll(); }
      else await go(r.root, dirPath, j);
      if (r.dir === false) { const t = tab(j); const x = (t.items || []).find((y) => y.rel === r.path); if (x) { t.sel = new Set([x.rel]); t.anchor = x.rel; updateSel(j); } }
    };
    inp.addEventListener("input", () => { clearTimeout(inp._t); inp._t = setTimeout(update, 120); });
    inp.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "ArrowDown") { e.preventDefault(); hi = Math.min(res.length - 1, hi + 1); draw(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); hi = Math.max(0, hi - 1); draw(); }
      else if (e.key === "Escape") { e.preventDefault(); pick(null); }
      else if (e.key === "Enter") {
        e.preventDefault();
        const v = inp.value.trim();
        if (!res.length && /[\\/]/.test(v)) { const parts = v.replace(/\\/g, "/").split("/").filter(Boolean); const r0 = fm.roots.find((x) => x.name.toLowerCase() === (parts[0] || "").toLowerCase()); if (r0) return pick({ root: r0.id, path: parts.slice(1).join("/") }); }
        pick(res[hi], e.ctrlKey || e.metaKey ? "tab" : e.shiftKey ? "side" : "");
      }
    });
    list.addEventListener("click", (e) => { const b = e.target.closest("[data-k]"); if (b) pick(res[+b.dataset.k], e.ctrlKey || e.metaKey ? "tab" : e.shiftKey ? "side" : ""); });
    el.onclick = (e) => { if (e.target === el) pick(null); };
    update(); setTimeout(() => inp.focus(), 0);
  }
  // ------------------------------------------------------------ Spaltenansicht (wie macOS/Arke)
  function colList(rootId, path) {
    const k = rootId + "|" + path; const C = fm.colCache || (fm.colCache = {});
    if (C[k] === undefined) {
      C[k] = null;
      api("fm/list?" + q({ root: rootId, path, hidden: LS.get("hidden", false) ? 1 : 0 })).then((r) => {
        const its = (r.items || []).filter((x) => !isGhost(rootId, x.rel || join(path, x.name)));
        its.sort((a, b) => (b.dir ? 1 : 0) - (a.dir ? 1 : 0) || a.name.localeCompare(b.name, "de", { numeric: true, sensitivity: "base" }));
        C[k] = its.map((x) => Object.assign({}, x, { rel: x.rel || join(path, x.name) }));
        for (let j = 0; j < fm.split; j++) if (tab(j) && tab(j).view === "cols") renderPane(j);
      }).catch(() => { C[k] = []; });
    }
    return C[k];
  }
  function colsView(t, i) {
    const parts = t.path ? t.path.split("/") : [];
    const anc = [""]; let acc = ""; for (const p of parts) { acc = join(acc, p); anc.push(acc); }
    const row = (x, on, extra) => `<div class="fm-colr ${on ? "on" : ""}" ${extra}>${fico(x, 18)}<span class="notr">${esc(x.name)}</span>${x.dir ? `<span class="fm-colc">›</span>` : ""}</div>`;
    const cols = [];
    for (let k = 0; k < anc.length - 1; k++) {   // Ordner oberhalb: Klick wechselt dorthin
      const l = colList(t.root, anc[k]);
      cols.push(`<div class="fm-col">${l === null ? `<div class="muted" style="padding:8px">…</div>` : l.filter((x) => x.dir).map((x) => row(x, x.rel === anc[k + 1], `data-a="colgo" data-path="${esc(x.rel)}"`)).join("")}</div>`);
    }
    const list = visible(t).filter((x) => !x.head);
    cols.push(`<div class="fm-col fm-colcur">${list.map((x) => row(x, t.sel.has(x.rel), `data-rel="${esc(x.rel)}" ${x.dir ? 'data-drop="item"' : ""}`)).join("") || `<div class="muted" style="padding:8px">leer</div>`}</div>`);
    const s = selItems(t); const one = s.length === 1 ? s[0] : null;
    if (one && one.dir) {   // markierter Ordner: Inhalt als nächste Spalte
      const l = colList(t.root, one.rel);
      cols.push(`<div class="fm-col">${l === null ? `<div class="muted" style="padding:8px">…</div>` : l.map((x) => row(x, false, `data-a="colgo" data-path="${esc(x.dir ? x.rel : one.rel)}"`)).join("") || `<div class="muted" style="padding:8px">leer</div>`}</div>`);
    }
    const prev = one && !one.dir ? `<div class="fm-colprev">${["image", "video"].includes(one.kind) ? `<img src="${esc(thumbUrl(t.root, one.rel, 480))}" alt="" loading="lazy">` : `<div class="fm-colbig">${fico(one, 64)}</div>`}
      <b class="notr">${esc(one.name)}</b><span class="muted">${[fmtBytes(one.size || 0), one.mtime ? fmtDate(one.mtime) : ""].filter(Boolean).join(" · ")}</span></div>` : "";
    return `<div class="fm-cols">${cols.join("")}${prev}</div>`;
  }
  // ------------------------------------------------------------ Papierkorb
  const LOCALBIN = () => !!window.rpHost && !window.rpAndroid;   // Windows-App: auch den Papierkorb dieses PCs zeigen
  async function loadTrash(render) {
    const empty = (e) => ({ items: [], count: 0, total: 0, error: e && e.message });
    const [srv, loc] = await Promise.all([
      fm.roots.some((r) => r.kind === "pool") && !fm.limited ? api("fm/trash").catch(empty) : Promise.resolve(null),
      LOCALBIN() ? api("fm/localtrash").catch(empty) : Promise.resolve(null)]);
    fm.trash = srv; fm.ltrash = loc; fm._trT = Date.now();
    const ids = new Set([...(srv ? srv.items.map((x) => "S|" + x.id) : []), ...(loc ? loc.items.map((x) => "L|" + x.id) : [])]);
    if (fm.trashSel) fm.trashSel = new Set([...fm.trashSel].filter((x) => ids.has(x)));
    renderSide();
    if (render !== false) for (let i = 0; i < (mobile() ? 1 : fm.split); i++) if (tab(i) && tab(i).root === TRASH) renderPane(i);
  }
  const binTotal = () => ((fm.trash && fm.trash.total) || 0) + ((fm.ltrash && fm.ltrash.total) || 0);
  const binCount = () => ((fm.trash && fm.trash.count) || 0) + ((fm.ltrash && fm.ltrash.count) || 0);
  function trashView() {
    if (!fm.trash && !fm.ltrash) return `<div class="fm-empty">Lädt …</div>`;
    const sel = fm.trashSel || (fm.trashSel = new Set());
    const w = !fm.readOnly;
    const when = (t) => { const d = new Date(t * 1000), n = new Date(); const y = new Date(n); y.setDate(n.getDate() - 1);
      const hm = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
      return d.toDateString() === n.toDateString() ? "Heute " + hm : d.toDateString() === y.toDateString() ? "Gestern " + hm : fmtDate(t); };
    const kOf = (x) => x.dir ? "folder" : kindOf(x.name);
    const sec = (T, pre, title, icon) => {
      if (!T) return "";
      const open = !(fm.binClosed || {})[pre];
      return `<div class="fm-binsec" data-a="bin-tog" data-k="${pre}">${open ? "▾" : "▸"} ${svg(icon, 15)} <b>${title}</b><span class="muted">${fmtNum(T.count)} Elemente · ${fmtBytes(T.total)}</span><span style="flex:1"></span>
        <button class="fm-cmdb" data-a="bin-empty" data-k="${pre}" ${T.count && w ? "" : "disabled"}>${svg("trash", 14)}<span>Leeren</span></button></div>
        ${!open ? "" : T.error ? `<div class="fm-empty">⚠️ ${esc(T.error)}</div>` : !T.items.length ? `<div class="muted" style="padding:8px 14px 14px">Leer.</div>` : `<table class="fm-bint"><colgroup><col style="width:38%"><col style="width:32%"><col style="width:18%"><col style="width:12%"></colgroup><tbody>
        ${T.items.map((x) => { const id = pre + "|" + x.id; return `<tr class="${sel.has(id) ? "sel" : ""}" data-a="tr-row" data-id="${esc(id)}"><td><span class="fm-binn">${ico(kOf(x), 18)}<span class="notr">${esc(x.name)}</span></span></td>
          <td class="muted notr">${esc(pre === "S" ? x.orig.split("/").join(" › ") : x.orig)}</td><td class="muted">${when(x.t)}</td><td class="r muted">${fmtBytes(x.size)}</td></tr>`; }).join("")}</tbody></table>`}`;
    };
    return `<div class="fm-bin">
      <div class="fm-binbar"><b>${fmtNum(binCount())} Elemente · ${fmtBytes(binTotal())}</b><span style="flex:1"></span>
        <button class="fm-cmdb" data-a="tr-restore" ${sel.size && w ? "" : "disabled"}>${svg("restore", 15)}<span>Wiederherstellen</span></button>
        <button class="fm-cmdb" data-a="tr-purge" ${sel.size && w ? "" : "disabled"}>${svg("x", 15)}<span>Endgültig löschen</span></button></div>
      <div class="fm-binhead"><span>Name</span><span>Ursprünglicher Ort</span><span>Gelöscht</span><span class="r">Größe</span></div>
      ${sec(fm.ltrash, "L", window.rpHost ? "Dieser PC" : "Dieses Gerät", "pc")}${sec(fm.trash, "S", "Server", "pool")}</div>`;
  }
  async function trashAct(a, ids, which) {
    // ids mit Vorsilbe: „L|…“ = Papierkorb dieses PCs, „S|…“ = Server
    const L = ids.filter((x) => x.startsWith("L|")).map((x) => x.slice(2)), S = ids.filter((x) => x.startsWith("S|")).map((x) => x.slice(2));
    if (a === "purge" || a === "empty") {
      const n = a === "empty" ? ((which === "L" ? fm.ltrash : fm.trash) || {}).count : ids.length;
      if (!confirm((a === "empty" ? `Papierkorb ${which === "L" ? "dieses PCs" : "des Servers"} leeren (${fmtNum(n)} Elemente)?` : `${fmtNum(n)} Element(e) endgültig löschen?`) + "\n\nDas lässt sich nicht rückgängig machen.")) return;
    }
    try {
      let done = 0;
      if (a === "restore") {
        if (S.length) done += (await api("fm/trash/restore", { ids: S })).restored || 0;
        if (L.length) done += (await api("fm/localtrash/restore", { ids: L })).restored || 0;
        toast(`${fmtNum(done)} Element(e) wiederhergestellt`);
      } else if (a === "empty") {
        await api(which === "L" ? "fm/localtrash/purge" : "fm/trash/purge", { all: true }); toast("Papierkorb geleert");
      } else {
        if (S.length) await api("fm/trash/purge", { ids: S });
        if (L.length) await api("fm/localtrash/purge", { ids: L });
        toast("Endgültig gelöscht");
      }
    } catch (e) { toast("Fehler: " + e.message); }
    fm.trashSel = new Set(); await loadTrash(true); settle();
  }
  function pcView() {
    const bar = (r) => r.total ? `<div class="fm-pcbar ${r.free / r.total < 0.1 ? "low" : ""}"><i style="width:${Math.max(1, Math.round((1 - r.free / r.total) * 100))}%"></i></div><small>${fmtBytes(r.free)} frei von ${fmtBytes(r.total)}</small>` : `<small>${r.local && r.cloud ? "auf diesem PC" : r.mounted === false ? "nicht verbunden" : r.kind === "cloud" ? "auf dem Server" : ""}</small>`;
    const S = [
      ["Ordner", (r) => r.local && !r.cloud && r.kind === "folder", true],
      ["Geräte und Laufwerke", (r) => (r.local && !r.cloud && r.kind !== "folder") || (!r.local && ["pool", "disk", "usb"].includes(r.kind))],
      ["Cloud", (r) => (r.local && r.cloud) || (!r.local && r.kind === "cloud")],
      ["Freigaben und Netzwerk", (r) => !r.local && ["share", "net", "ha"].includes(r.kind)],
    ];
    const out = [];
    for (const [title, f, folders] of S) {
      const rs = fm.roots.filter(f); if (!rs.length) continue;
      out.push(`<div class="fm-pcsec">⌄ ${title}</div><div class="fm-pcgrid ${folders ? "fold" : ""}">${rs.map((r) => `<button class="fm-pct" data-a="tree-go" data-root="${esc(r.id)}" data-path="" data-drop="tree" title="${esc(r.name)}">
        <span class="fm-pci">${winRoot(r.id) ? shellRootIco(r.id, 48, rootIco(r)) : folders ? ico("folder", 48) : winRoot(r.id) ? shellRootIco(r.id, 48, rootIco(r)) : !r.local && r.kind === "cloud" && window.rpLoc ? rpLoc.G(({ onedrive: "onedrive", drive: "drive" })[r.provider] || "onedrive", "full", 40) : ico(rootIco(r), 48)}</span>
        <span class="fm-pcn"><b class="notr">${esc(r.name)}</b>${folders ? "" : bar(r)}</span></button>`).join("")}</div>`);
    }
    // Startseite wie bei Arke: oben die Favoriten als Kacheln, unten zuletzt geöffnete Dateien
    const favs = fm.favs.length ? `<div class="fm-pcsec">⌄ Favoriten</div><div class="fm-stiles">${fm.favs.map((f) => `<button class="fm-stile" data-a="tree-go" data-root="${esc(f.root)}" data-path="${esc(f.path)}" data-drop="tree" title="${esc(f.name)}">
        ${f.path ? folderIco(f.root, f.path, 32, f.name) : winRoot(f.root) ? shellRootIco(f.root, 32, rootIco(rootOf(f.root))) : ico(rootIco(rootOf(f.root)), 32)}<span class="notr">${esc(f.name)}</span></button>`).join("")}</div>` : "";
    const rec = LS.get("recent", []).filter((r) => fm.roots.some((x) => x.id === r.root));
    const recent = `<div class="fm-pcsec">⌄ Zuletzt verwendet</div>${rec.length ? `<div class="fm-recent">${rec.slice(0, 8).map((r, k) => `<button class="fm-rec" data-a="recent" data-k="${k}">${ico(r.kind || "file", 20)}<span class="notr fm-recn">${esc(r.name)}</span><span class="muted notr fm-recp">${esc([rootOf(r.root).name].concat(parent(r.path) ? parent(r.path).split("/") : []).join(" › "))}</span><span class="muted fm-rect">${fmtAgo(r.t)}</span></button>`).join("")}</div>` : `<div class="muted" style="padding:2px 6px 10px">Noch keine Dateien geöffnet.</div>`}`;
    return `<div class="fm-pc">${favs}${out.join("") || `<div class="fm-empty">Keine Orte gefunden.</div>`}${recent}</div>`;
  }
  function crumbs(t) {
    if (t.root === PC) return `<a data-a="crumb" data-path="">${esc(pcName())}</a>`;
    if (t.root === TRASH) return `<a data-a="tree-go" data-root="${PC}" data-path="">${esc(pcName())}</a><span class="fm-sep">›</span><a data-a="crumb" data-path="">Papierkorb</a>`;
    const r = rootOf(t.root);
    const parts = t.path ? t.path.split("/") : [];
    let acc = "";
    // jeder Pfeil › klappt die Unterordner des Teils links davon auf (wie im Explorer und bei Arke)
    const dd = (p) => `<span class="fm-sep fm-sepdd" data-a="crumbdd" data-path="${esc(p)}" title="Unterordner zeigen">›</span>`;
    return `<a data-a="tree-go" data-root="${PC}" data-path="">${esc(pcName())}</a><span class="fm-sep">›</span><a data-a="crumb" data-path="" data-drop="crumb">${esc(r.name)}</a>` + parts.map((p) => { const before = acc; acc = join(acc, p); return `${dd(before)}<a data-a="crumb" data-path="${esc(acc)}" data-drop="crumb">${esc(p)}</a>`; }).join("") + (t.root !== TRASH ? dd(t.path) : "");
  }
  function renderPane(i) {
    const el = $(`.fm-pane[data-pane="${i}"]`, root()); if (!el) return;
    const p = pane(i), t = tab(i);
    el.classList.toggle("active", i === fm.active && fm.split > 1 && !mobile());
    const views = [["list", "Liste"], ["details", "Details"], ["tiles", "Kacheln"], ["photos", "Fotos"], ["media", "Medien"]];
    const sortTxt = { name: "Name", mtime: "Geändert", size: "Größe", kind: "Typ", ext: "Erweiterung" }[t.sort.k];
    const groupTxt = { "": "", kind: "Typ", date: "Datum", size: "Größe", letter: "Anfangsbuchstabe" }[t.group];
    const writable = t.writable && !fm.readOnly;
    const scroll = $(".fm-body", el) ? $(".fm-body", el).scrollTop : 0;
    // auch andere Listen mit eigenem Scrollbereich (Medienansicht, Playlist) behalten ihre Position
    const keepScroll = [...el.querySelectorAll(".fm-mlist, .fm-mside, .fm-mqi, .fm-vq, .fm-picklist, .fm-photos, .fm-grid")].filter((x) => x.scrollTop > 0 && x.className && typeof x.className === "string")
      .map((x) => [x.className.split(" ")[0], x.scrollTop]);
    t._w = el.clientWidth || (root().clientWidth - 560) / (mobile() ? 1 : fm.split);
    el.innerHTML = `
      ${PHONE() ? "" : (tabPos() === "pane" ? tabsHtml(i) : "") + navHtml(i, !wide())}
      <div class="fm-body" data-drop="pane" tabindex="0">${body(t, i)}</div>
      <div class="fm-status"><span class="fm-stl">${status(t)}</span>${(wide() ? i === 0 : i === Math.min(fm.split, 3) - 1) ? `<span style="flex:1"></span>
        <button class="fm-stb fm-hide-mobile" data-a="dropmenu" title="Was beim Ziehen und Ablegen passiert">Ziehen: ${{ copy: "Kopieren", move: "Verschieben", ask: "Fragen" }[fm.drop || "ask"]} ▾</button>
        <span class="fm-stz fm-hide-mobile"><button class="fm-stb" data-a="zoom" data-v="-10" aria-label="Kleiner">−</button>${fm.zoom} %<button class="fm-stb" data-a="zoom" data-v="10" aria-label="Größer">+</button></span>` : ""}</div>`;
    if (PHONE() && writable && t.root !== PC && !t.sel.size) el.insertAdjacentHTML("beforeend", `<button class="ph-fab" data-a="newmenu" aria-label="Neu">${svg("plus", 24)}</button>`);
    if (window.rpNavActive && i === fm.active) window.rpNavActive(t.view === "photos" ? "photos" : "files");
    if (i === fm.active || wide() || tabPos() === "top") renderTop();
    const b = $(".fm-body", el); if (b) b.scrollTop = scroll;
    const cc = $(".fm-cols", el); if (cc) cc.scrollLeft = cc.scrollWidth;
    if (t.view === "tiles") loadPeek(i);
    for (const [cls, top] of keepScroll) { const x = el.querySelector("." + CSS.escape(cls)); if (x) x.scrollTop = top; }
  }
  // Nur Markierungen umschalten statt neu zu zeichnen – sonst geht ein Doppelklick verloren
  // Kopf-Häkchen „alle aus-/abwählen“: an, aus oder teilweise
  function allState(t) { const n = filesOf(t).length, k = t.sel.size; return !k ? "false" : k >= n ? "true" : "mixed"; }
  // Häkchen je Gruppe (Tag, Monat, Typ, Ordner …): ganze Gruppe aus-/abwählen
  function grpState(t, gi) { const r = (t._groups || [])[gi] || []; const k = r.filter((x) => t.sel.has(x)).length; return !k ? "false" : k >= r.length ? "true" : "mixed"; }
  const grpChk = (t, gi) => `<span class="fm-cb fm-cball fm-cbg" data-a="cbgrp" data-g="${gi}" role="checkbox" aria-checked="${grpState(t, gi)}" title="Ganze Gruppe auswählen / abwählen"></span>`;
  const allChk = (t) => `<span class="fm-cb fm-cball" data-a="cball" role="checkbox" aria-checked="${allState(t)}" title="Alle auswählen / abwählen"></span>`;
  function updateSel(i) {
    fm._selAt = Date.now();
    const el = $(`.fm-pane[data-pane="${i}"]`, root()); if (!el) return;
    const t = tab(i);
    if (t.view === "cols") { clearTimeout(fm._colT); fm._colT = setTimeout(() => renderPane(i), 260); }   // Spaltenansicht: nächste Spalte/Vorschau nachziehen
    const ca = $(".fm-cball:not(.fm-cbg)", el); if (ca) ca.setAttribute("aria-checked", allState(t));
    el.querySelectorAll(".fm-cbg").forEach((g) => g.setAttribute("aria-checked", grpState(t, Number(g.dataset.g))));
    el.querySelectorAll(".fm-body [data-rel]").forEach((r) => {
      const on = t.sel.has(r.dataset.rel);
      if (r.classList.contains("sel") !== on) r.classList.toggle("sel", on);
      const cb = r.querySelector(".fm-cb"); if (cb) cb.setAttribute("aria-checked", on);
    });
    const st = $(".fm-status .fm-stl", el); if (st) st.innerHTML = status(t);
    renderCmd(); renderActbar(); loadInfo();
  }
  function status(t) {
    if (t.loading) return "Lädt …";
    if (t.root === TRASH) { const n = (fm.trashSel || new Set()).size; return `${fmtNum(binCount())} Elemente · ${fmtBytes(binTotal())}${n ? ` · ${fmtNum(n)} ausgewählt` : ""}`; }
    const all = filesOf(t), s = selItems(t);
    const size = s.reduce((a, x) => a + (x.size || 0), 0);
    return `${fmtNum(all.length)} Elemente${t.search ? ` gefunden${t.search.content ? ` (davon ${fmtNum(t.search.content)} im Inhalt)` : ""}${t.search.image ? ` (${fmtNum(t.search.image)} über den Bildinhalt)` : ""}${t.search.source === "immich" ? " – Suche nach Bildinhalt in Immich" : ""}${t.search.source === "index" ? " (Index)" : ""}${t.search.partial ? " – Suche abgebrochen, zu viele Ordner" : ""}` : ""}` +
      (s.length ? ` · ${fmtNum(s.length)} ausgewählt${size ? " · " + fmtBytes(size) : ""}` : "") + (t.writable === false || fm.readOnly ? ` · <span class="fm-ro">nur lesen</span>` : "");
  }
  // Paperless: Tags in ihren Farben
  const plCol = (c) => (/^#[0-9a-f]{6}$/i.test(c || "") ? c : "");
  const plTag = (x, link) => { const st = plCol(x.c) ? ` style="background:${plCol(x.c)};color:${plCol(x.t) || "#fff"}"` : "";
    return link ? `<a class="fm-pltag notr"${st} data-a="tree-go" data-root="paperless" data-path="${esc(x.p)}">${esc(x.n)}</a>` : `<span class="fm-pltag notr"${st}>${esc(x.n)}</span>`; };
  const plTags = (l) => (l && l.length ? `<div class="fm-pltags" title="${esc(l.map((x) => x.n).join(", "))}">${l.slice(0, 3).map((x) => plTag(x)).join("")}${l.length > 3 ? `<span class="fm-pltag">+${l.length - 3}</span>` : ""}</div>` : "");
  const plWhen = (s) => { if (!s) return ""; const d = new Date(s * 1000), n = new Date(); const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    return d.toDateString() === n.toDateString() ? "heute " + hm : d.toLocaleDateString([], { day: "2-digit", month: "2-digit", year: d.getFullYear() === n.getFullYear() ? undefined : "numeric" }) + " " + hm; };
  // Scanverlauf: was gerade verarbeitet wird, was wartet, was erledigt ist – aktualisiert sich selbst
  function plHist(t, i) {
    const h = t._hist;
    if (!h || Date.now() - (t._histAt || 0) > 4000) plHistLoad(t, i);
    if (!h) return `<div class="fm-empty">Lädt …</div>`;
    if (h.error) return `<div class="fm-empty">⚠️ ${esc(h.error)}</div>`;
    const ST = { run: ["läuft", "run"], wait: ["wartet", "wait"], ok: ["fertig", "ok"], fail: ["Fehler", "fail"] };
    const row = (r) => `<div class="fm-plrow">
      <span class="fm-plst ${ST[r.state][1]}">${ST[r.state][0]}</span>
      <div class="fm-plmain"><div class="notr">${r.path ? `<a data-a="plopen" data-path="${esc(r.path)}">${esc(r.name)}</a>` : esc(r.name)}</div>
        <div class="fm-plsub">${[r.what, r.app, r.src, r.dur ? Math.max(1, Math.round(r.dur)) + " s" : ""].filter(Boolean).map(esc).join(" · ")}${r.file ? ` · <span class="notr">${esc(r.file)}</span>` : ""}</div>
        ${r.text ? `<div class="fm-plsub notr ${r.state === "fail" ? "bad" : ""}">${esc(r.text)}</div>` : ""}</div>
      <span class="fm-plt">${plWhen(r.t)}</span>
      ${r.doc && (r.state === "ok" || r.state === "fail") ? `<button class="fm-btn xs soft" data-a="plreread" data-doc="${r.doc}">Neu einlesen</button>` : ""}</div>`;
    const ai = h.ai; const f = t._histF || "all";
    const done = h.done.filter((r) => f === "all" || (f === "fail" ? r.state === "fail" : f === "ai" ? r.app === "Paperless-AI" : r.app === "Paperless"));
    const chip = (k, l) => `<button class="fm-libchip${f === k ? " on" : ""}" data-a="plhf" data-k="${k}">${l}</button>`;
    const note = ai && (ai.paused ? "Paperless-AI ist angehalten." : ai.why ? ai.why + (ai.until ? ` – weiter um ${plWhen(ai.until)}` : "") + "." : "");
    return `<div class="fm-plhist">
      ${(h.warn || []).map((w) => `<div class="banner warn">${esc(w)}</div>`).join("")}
      <h4>Wird gerade verarbeitet</h4>${h.now.length ? h.now.map(row).join("") : `<div class="muted small">Im Moment nichts.</div>`}
      <h4>Warteschlange</h4>${h.wait.map(row).join("")}
      ${ai && ai.queued ? `<div class="fm-plrow"><span class="fm-plst wait">wartet</span><div class="fm-plmain">${fmtNum(ai.queued)} ${ai.queued === 1 ? "Dokument wartet" : "Dokumente warten"} auf Paperless-AI</div></div>` : ""}
      ${!h.wait.length && !(ai && ai.queued) ? `<div class="muted small">Leer.</div>` : ""}${note ? `<div class="fm-plsub bad">${esc(note)}</div>` : ""}
      <h4>Erledigt${ai ? ` <small>heute ${fmtNum(ai.today)} von Paperless-AI</small>` : ""}</h4>
      <div class="fm-libgrp">${chip("all", "Alle")}${chip("ngx", "Paperless")}${ai ? chip("ai", "Paperless-AI") : ""}${chip("fail", "Fehler")}</div>
      ${done.length ? done.map(row).join("") : `<div class="muted small">Noch keine Einträge.</div>`}
      ${t.lib.ai ? "" : `<p class="muted small">Titel und Tags der KI erscheinen hier auch, sobald unter Home Assistant → Einstellungen der API-Schlüssel von Paperless-AI eingetragen ist.</p>`}</div>`;
  }
  async function plHistLoad(t, i) {
    if (t._histBusy) return; t._histBusy = true; t._histAt = Date.now();
    let h; try { h = await api("paperless/history"); } catch (e) { h = { error: e.message }; }
    t._histBusy = false; t._histAt = Date.now();
    const here = () => tab(i) === t && t.lib && t.lib.history && state.tab === "files";
    if (!here()) return;
    if (JSON.stringify(h) !== JSON.stringify(t._hist)) { t._hist = h; renderPane(i); }
    clearTimeout(t._histT);
    const busy = !h.error && (h.now.length || h.wait.length || (h.ai && h.ai.queued));
    t._histT = setTimeout(() => { if (here() && !document.hidden) plHistLoad(t, i); else if (here()) t._histT = setTimeout(() => here() && plHistLoad(t, i), 15000); }, busy ? 5000 : 20000);
  }
  async function plReread(docs, paths) {
    const n = (docs || paths).length;
    const r = rootOf("paperless");
    const a = await modal(`<h3>Neu einlesen</h3><p>${n === 1 ? "Was soll mit dem Dokument neu gemacht werden?" : `Was soll mit den ${n} Dokumenten neu gemacht werden?`}</p>
      <p class="muted small"><b>Text neu erkennen:</b> Paperless liest den Scan noch einmal und erneuert den durchsuchbaren Text. Das Original bleibt unverändert, Titel und Tags auch. Von Hand korrigierter Text geht verloren.</p>
      ${r.ai ? `<p class="muted small"><b>Titel und Tags neu vergeben:</b> Paperless-AI wertet den Text noch einmal aus und überschreibt dabei den Titel. Der Text geht an den dort eingestellten KI-Anbieter.</p>` : ""}
      <div class="fm-mact col"><button class="fm-btn primary" data-r="ocr">Text neu erkennen</button>${r.ai ? `<button class="fm-btn" data-r="ai">Titel und Tags neu vergeben (KI)</button>` : ""}<button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
    if (!a) return;
    try { const x = await api("paperless/reread", Object.assign({ mode: a.v }, docs ? { docs } : { paths })); toast(x.msg);
      for (let j = 0; j < fm.split; j++) { const y = tab(j); if (y && y.lib && y.lib.history) plHistLoad(y, j); } } catch (e) { toast("Fehler: " + e.message); }
  }
  function plInfo(m) {
    const link = (x) => (x ? `<a class="fm-immchip" style="padding-left:9px" data-a="tree-go" data-root="paperless" data-path="${esc(x.p)}"><span class="notr">${esc(x.n)}</span></a>` : "");
    const kv = (k, v) => (v ? `<div class="fm-immrow"><span>${k}</span>${v}</div>` : "");
    return `<div class="fm-immbox">${m.thumb ? `<img class="fm-libposter" src="${libUrl("paperless", m.thumb, 640)}" alt="" onerror="this.remove()">` : ""}
      <div class="notr"><b>${esc(m.title)}</b></div>
      ${kv("Tags", m.tags.length ? `<div class="fm-pltags">${m.tags.map((x) => plTag(x, true)).join("")}</div>` : "")}
      ${kv("Korrespondent", link(m.corr))}${kv("Dokumenttyp", link(m.type))}
      ${kv("Dokumentdatum", m.created ? new Date(m.created * 1000).toLocaleDateString() : "")}${kv("Hinzugefügt", m.added ? fmtDate(m.added) : "")}
      ${kv("Seiten", m.pages ? fmtNum(m.pages) : "")}${kv("Archivnummer", m.asn ? esc(m.asn) : "")}${kv("Originalname", m.orig ? `<div class="notr">${esc(m.orig)}</div>` : "")}
      ${(m.more || []).map(([k, v]) => kv(esc(k), `<div class="notr">${esc(v)}</div>`)).join("")}
      <div><button class="fm-btn soft" data-a="plreread" data-doc="${m.id}">Neu einlesen …</button></div></div>`;
  }
  function libHead(t) {
    const h = t.lib && t.lib.head; if (!h) return "";
    return `<div class="fm-immhead fm-libhead">${h.thumb ? `<img class="${h.face ? "fm-immface" : "fm-libposter"}" src="${libUrl(t.root, h.thumb, 640)}" alt="" onerror="this.remove()">` : ""}
      <div><div class="fm-immtitle notr">${esc(h.title || base(t.path))}</div><div class="muted">${[h.kind, ...(h.meta || [])].filter(Boolean).map(esc).join(" · ")}</div>
      ${h.text ? `<div class="fm-libtext">${esc(h.text)}</div>` : ""}${t.lib.drop ? `<div class="muted small">${t.root === "paperless" ? "Dateien hierher ziehen: Sie werden als Kopie an Paperless übergeben und bekommen diese Zuordnung gleich mit." : t.root === "siteloader" ? "Dateien hierher ziehen: Siteloader prüft sie, benennt sie um und sortiert sie bei diesem Darsteller ein." : "Dateien hierher ziehen: Sie werden umbenannt und in diesen Ordner einsortiert – wie beim Download-Eingang."}</div>` : ""}</div></div>`;
  }
  function libChips(t) {
    const fs = (t.lib && t.lib.facets) || []; if (!fs.length) return "";
    const on = t.libf || {};
    const any = Object.values(on).some((v) => v && v.length);
    return `<div class="fm-libchips">${fs.map((f) => `<div class="fm-libgrp"><span class="fm-libgl">${esc(f.label)}</span>${f.values.slice(0, ["genre", "person", "tags", "corr"].includes(f.key) ? 24 : 40).map(([v, n]) =>
      `<button class="fm-libchip${(on[f.key] || []).includes(v) ? " on" : ""}" data-a="libf" data-k="${esc(f.key)}" data-v="${esc(v)}">${esc(v)} <small>${fmtNum(n)}</small></button>`).join("")}</div>`).join("")}${any ? `<button class="fm-libchip clr" data-a="libf" data-k="" data-v="">Filter zurücksetzen</button>` : ""}</div>`;
  }
  function body(t, i) {
    if (t.error) return `<div class="fm-empty">⚠️ ${esc(t.error)}</div>`;
    if (t.root === PC) return pcView();
    if (t.root === TRASH) return trashView(t);
    if (!t.root) return `<div class="fm-empty">${fm.limited ? "Für dich ist noch kein Ordner freigegeben." : "Noch kein Pool und keine Platte eingebunden."}</div>`;
    if (t.view === "cols") return colsView(t, i);
    if (t.view === "photos") return photosView(t);
    if (t.view === "media") return mediaView(t);
    if (t.lib && t.lib.history && !t.search) return plHist(t, i);
    const list = visible(t);
    const libTop = t.lib && !t.search ? libHead(t) + libChips(t) : "";
    if (!list.length && t.loading) return `<div style="padding:8px 12px">${Array.from({ length: 8 }, (_, i) => `<div class="skel" style="height:28px;margin:8px 0;width:${90 - (i % 3) * 15}%;border-radius:10px"></div>`).join("")}</div>`;
    if (!list.length && t.lib && !t.search) return libHead(t) + libChips(t) + `<div class="fm-empty">${t.loading ? "Lädt …" : Object.values(t.libf || {}).some((v) => v && v.length) ? "Nichts passt zu den gewählten Filtern." : "Hier ist noch nichts."}${t.lib.drop ? `<br><span class="muted">Dateien aus einem anderen Bereich hierher ziehen zum Einsortieren.</span>` : ""}</div>`;
    if (!list.length && !t.search && !t.loading && t.writable && !fm.readOnly) return `<button class="fm-dropz" data-a="upload"><span class="fm-dzi">${svg("plus", 24)}</span><b>Dateien hierher ziehen</b><small>oder antippen und auswählen, dieser Ordner ist noch leer</small></button>`;
    if (!list.length) return `<div class="fm-empty">${t.loading ? "Lädt …" : t.search ? "Nichts gefunden." : "Dieser Ordner ist leer."}<br><span class="muted">Dateien hierher ziehen zum Hochladen.</span></div>`;
    const shown = list.slice(0, t.limit);
    const more = list.length > t.limit ? `<button class="fm-btn soft fm-more" data-a="more">Weitere ${fmtNum(list.length - t.limit)} anzeigen</button>` : "";
    t._groups = [];
    const head = (x) => { const gi = t._groups.push(x.rels || []) - 1; return `<div class="fm-gh">${grpChk(t, gi)}▾ ${esc(x.head)} <span>${x.n}</span></div>`; };
    const pairC = (x) => (x._of ? " fm-pair" : x._subs ? " fm-pairhead" : "");
    const CLOUD = { online: ["Nur online – wird beim Öffnen geladen", "☁"], local: ["Auf diesem PC verfügbar", "✓"], pinned: ["Immer auf diesem PC behalten", "●"] };
    const cloudTag = (x) => (x.cloud && CLOUD[x.cloud] ? `<span class="fm-cloud ${x.cloud}" title="${CLOUD[x.cloud][0]}">${CLOUD[x.cloud][1]}</span>` : "");
    const locTag = (x) => (t._locCol || !window.rpLoc ? "" : `<span class="fm-loct">${rpLoc.html(x, 15)}</span>`);
    const rawTag = (x) => locTag(x) + (x._subs ? (() => { const op = subOpen(t, x);
        return `<span class="fm-rawtag fm-subtog${op ? " open" : ""}" data-a="subtog" data-rel="${esc(x.rel)}" title="${op ? "Zuklappen" : "Aufklappen"} – dazu gehör${x._subs.length > 1 ? "en" : "t"}: ${esc(x._subs.map((y) => y.name).join(", "))}"><i>›</i>+${x._subs.length > 1 ? x._subs.length : esc(x._subs[0]._live ? "LIVE" : ext(x._subs[0].name).toUpperCase())}</span>`; })()
      : x._of ? `<span class="fm-rawtag raw" title="Gehört zu ${esc(x._of.name)}">${esc(subLabel(x))}</span>` : "");
    const selC = (x) => pairC(x) + (t.sel.has(x.rel) ? " sel" : "") + (fm.clip && fm.clip.op === "move" && fm.clip.items.some((c) => c.root === t.root && c.path === x.rel) ? " cut" : "");
    // Ziehen wie im Windows-Explorer: in Liste und Details nur am Symbol oder Namen – sonst zieht man ein Auswahlrechteck
    const attrs = (x, rowDrag) => `data-rel="${esc(x.rel)}" ${rowDrag ? 'draggable="true"' : ""} ${x.dir && (!isLib(t.root) || x.drop) ? 'data-drop="item"' : ""}`;
    const chk = (x) => `<span class="fm-cb" data-a="cb" role="checkbox" aria-checked="${t.sel.has(x.rel)}"></span>`;
    if (t.view !== "details") t._locCol = false;
    if (t.view === "tiles") {
      return libTop + `<div class="fm-tiles${t.lib ? " fm-libtiles" : ""}">${shown.map((x) => x.head ? head(x) : `<div class="fm-tile${selC(x)}" ${attrs(x, true)}>${chk(x)}
        ${tileTh(t, x)}${x.kind === "video" ? `<span class="fm-vplay">▶</span>` : ""}</div>
        <div class="fm-tn2 notr" title="${esc(x.name)}">${esc(dname(x))}</div>${rawTag(x)}<div class="fm-tsub">${isLib(t.root) && (x.sub || x.dir) ? esc(x.dir ? (x.poster ? "" : x.sub || "") : x.sub) || (x.dir ? "" : fmtBytes(x.size)) : x.dir ? "Ordner" : fmtBytes(x.size)}</div>${plTags(x.tags)}${isLib(t.root) && x.snippet ? `<div class="fm-tsub fm-plsnip">${snip(x)}</div>` : ""}</div>`).join("")}</div>${more}`;
    }
    if (PHONE() && (t.view === "list" || t.view === "details")) {
      const cl = (x) => (x.dev ? `<span class="ph-st dev" title="Offline auf diesem Gerät">${window.rpLoc ? rpLoc.D(x.dev, 14) : svg("check", 13)}</span>`
        : x.cloud === "online" || x.online ? `<span class="ph-st">${svg("cloud", 13)}</span>` : x.cloud ? `<span class="ph-st ok">${svg("check", 13)}</span>` : `<span class="ph-st">${svg("cloud", 13)}</span>`);
      const thumbOk = (x) => hasTh(t, x);
      return `<div class="fm-list ph-list">${shown.map((x) => x.head ? head(x) : `<div class="fm-li ph-li${selC(x)}" ${attrs(x)}>${t.sel.size ? chk(x) : ""}${x._of ? '<span class="fm-pairln">↳</span>' : ""}
        <span class="ph-ic">${fico(x, 40)}${thumbOk(x) ? `<img loading="lazy" decoding="async" src="${thumbUrl(t.root, x.rel, 160)}" alt="" onerror="this.remove()">` : ""}</span>
        <span class="ph-t"><span class="fm-name fm-dn notr">${esc(dname(x))}</span><span class="ph-s">${cl(x)}${x.dir ? (x.mtime ? fmtDay(x.mtime) : "Ordner") : `${fmtBytes(x.size)} · ${fmtDay(x.mtime)}`}${rawTag(x)}</span></span>
        <button class="ph-ib ph-more" data-a="ph-item" aria-label="Mehr">${svg("dots", 20)}</button></div>`).join("")}</div>${more}`;
    }
    if (t.view === "list") {
      return `<div class="fm-list">${shown.map((x) => x.head ? head(x) : `<div class="fm-li${selC(x)}" ${attrs(x)}>${chk(x)}${x._of ? '<span class="fm-pairln">↳</span>' : ""}<span class="fm-ic2" draggable="true">${fico(x, 24)}</span><span class="fm-name fm-dn notr" draggable="true" title="${esc(x.name)}">${esc(dname(x))}</span>${rawTag(x)}${snip(x)}</div>`).join("")}</div>${more}`;
    }
    let cols = fm.cols.filter((c) => COLS[c] && (c !== "path" || t.search));
    // Statusspalte von selbst, sobald es Speicherorte gibt (gespiegelter Ordner, Cloud-Ordner auf diesem PC)
    // Status-Spalte (wie OneDrive): auf dem Server immer – lokale Ordner nur, wenn es etwas zu zeigen gibt
    const srvRoot = !String(t.root || "").startsWith("local:");
    if (!cols.includes("loc") && !LS.get("locOff", false) && (srvRoot || t.mirror || (t.items || []).some((x) => x.loc || x.cloud || x.dev))) cols.unshift("loc");
    if (t.search && !cols.includes("path")) cols.unshift("path");
    // Schmale Bereiche: nur so viele Spalten, wie hineinpassen (Größe bleibt am längsten)
    const CW = fm.colW || (fm.colW = LS.get("colw", {}));
    const W = { loc: 84, size: 100, kind: 120, ext: 90, path: 140, mtime: 160, ctime: 160, atime: 160, taken: 160, dims: 110, dur: 80, camera: 140, copies: 70, disks: 180 };
    for (const k of Object.keys(W)) if (CW[k]) W[k] = CW[k];
    let room = (t._w || 900) - 30 - Math.max(200, CW.name || 0) - 26 - 30;
    const keep = new Set();
    for (const c of ["loc", "size"].concat(cols.filter((c) => c !== "size" && c !== "loc"))) if (cols.includes(c) && room >= W[c]) { keep.add(c); room -= W[c] + 10; }
    cols = cols.filter((c) => keep.has(c));
    const tpl = colTpl(cols);
    const cellM = (x, c) => { const m = metaOf(t, x);
      if (c === "taken") return `<span>${m.taken ? fmtDate(m.taken) : ""}</span>`;
      if (c === "dims") return `<span>${m.w && m.h ? `${m.w} × ${m.h}` : ""}</span>`;
      if (c === "dur") return `<span class="r">${m.dur ? fmtDur(m.dur) : ""}</span>`;
      if (c === "camera") return `<span class="notr" title="${esc(m.camera || "")}">${esc(m.camera || "")}</span>`;
      if (c === "copies") return `<span class="r">${m.copies ? m.copies + "×" : ""}</span>`;
      if (c === "disks") return `<span class="notr" title="${esc((m.disks || []).join(", "))}">${esc((m.disks || []).join(", "))}</span>`;
      return "<span></span>"; };
    t._locCol = cols.includes("loc");
    const cell = (x, c) => c === "loc" ? `<span class="fm-locc">${window.rpLoc ? rpLoc.html(srvRoot && !x.loc && !x.online && !x.cloud ? Object.assign({}, x, { loc: { s: "full", c: [] } }) : x) : ""}</span>` : META_MEDIA.includes(c) || META_POOL.includes(c) ? cellM(x, c) : c === "atime" ? `<span>${fmtDate(x.atime)}</span>` : c === "size" ? `<span class="r">${x.dir ? dirSize(t, x) : fmtBytes(x.size)}</span>` : c === "kind" ? `<span>${x.label ? esc(x.label) : KIND_TXT[x.kind] || ""}</span>` :
      c === "ext" ? `<span>${x.dir ? "" : esc(ext(x.name))}</span>` : c === "path" ? `<span class="notr" title="${esc(parent(x.rel))}">${esc(parent(x.rel) || "/")}</span>` : `<span>${fmtDate(x[c])}</span>`;
    const sortable = { name: "name", mtime: "mtime", ctime: "ctime", atime: "atime", size: "size", kind: "kind", ext: "ext",
      taken: "taken", dims: "dims", dur: "dur", camera: "camera", copies: "copies", disks: "disks" };
    const hd = (k, l, right) => `<span class="fm-hc ${t.sort.k === k ? "on" : ""} ${right ? "r" : ""}" data-a="sortcol" data-v="${sortable[k] || ""}" data-col="${k}" ${k !== "name" ? 'draggable="true"' : ""}>${l}${t.sort.k === k ? (t.sort.d > 0 ? " ▲" : " ▼") : ""}<i class="fm-colrs" data-col="${k}" title="Breite ändern (Doppelklick: zurücksetzen)"></i></span>`;
    return `<div class="fm-det" style="--cols:${tpl}">
      <div class="fm-dh">${allChk(t)}${hd("name", "Name")}${cols.map((c) => hd(c, COLS[c], ["size", "dur", "copies"].includes(c))).join("")}<button class="fm-btn round xs" data-a="colmenu" aria-label="Spalten anpassen" title="Spalten anpassen">${svg("gear", 12)}</button></div>
      ${shown.map((x) => x.head ? head(x) : `<div class="fm-dr${selC(x)}" ${attrs(x)}>${chk(x)}<span class="fm-name">${x._of ? '<span class="fm-pairln">↳</span>' : ""}<span class="fm-ic2" draggable="true">${fico(x, 24)}</span><span class="notr fm-dn" draggable="true" title="${esc(x.name)}">${esc(dname(x))}</span>${rawTag(x)}${snip(x)}</span>${cols.map((c) => cell(x, c)).join("")}<span></span></div>`).join("")}
    </div>${more}`;
  }

  // ------------------------------------------------------------ Fotos (Zeitleiste) und Medien
  const otherBtn = () => `<label class="fm-chk fm-sub"><input type="checkbox" data-a="photoother" ${LS.get("photoOther", false) ? "checked" : ""}> andere Dateien</label>`;
  const subBtn = () => `<label class="fm-chk fm-sub"><input type="checkbox" data-a="mediasub" ${LS.get("mediaSub", false) ? "checked" : ""}> mit Unterordnern</label>`;
  // echtes Seitenverhältnis der Vorschaubilder (Fotos-Ansicht in Zeilen wie bei Arke) – gemerkt, damit nichts springt
  const AR = {};
  const jsq = (v) => String(v).replace(/\\/g, "\\\\").replace(/'/g, "\\'");
  window.fmAR = (img, k) => { const w = img.naturalWidth, h = img.naturalHeight; if (!w || !h) return; const r = Math.max(0.4, Math.min(3, w / h)).toFixed(3);
    AR[k] = r; const p = img.closest(".fm-ph"); if (p) p.style.setProperty("--ar", r); };
  const pgTl = (t) => t && t.root === "immich" && /^Zeitachse\//.test(t.path);
  const pgKey = (t) => pgTl(t) ? "photoGroupTl" : "photoGroup2";
  const pgDef = (t) => pgTl(t) ? "month" : "none";
  function immHead(t) {
    const h = t.imm && t.imm.head; if (!h) return "";
    return `<div class="fm-immhead">${h.face ? `<img class="fm-immface" src="${immUrl(null, h.face, 320)}" alt="">` : h.cover ? `<img class="fm-immcov" src="${immUrl(h.cover, null, 320)}" alt="">` : ""}
      <div><div class="fm-immtitle notr">${esc(base(t.path))}</div><div class="muted">${[h.kind, fmtNum((t.media || []).length) + " Fotos und Videos", h.sub].filter(Boolean).join(" · ")}</div></div></div>`;
  }
  function photosView(t) {
    if (!t.media) return `<div class="fm-empty">Lädt …</div>`;
    const ord = LS.get("photoSort", "new");
    const by = LS.get(pgKey(t), pgDef(t));
    const other = LS.get("photoOther", false);
    const others = other ? (t.items || []).filter((x) => x.dir || !["image", "video"].includes(x.kind)).sort((a, b) => (b.dir - a.dir) || a.name.localeCompare(b.name, undefined, { numeric: true })) : [];
    pairUp(t.media, (x) => x.path);
    const items = t.media.filter((x) => !x._rawOf).sort((a, b) => (ord === "new" ? b.taken - a.taken : ord === "old" ? a.taken - b.taken : a.name.localeCompare(b.name, undefined, { numeric: true })));
    const otherHtml = others.length ? `<div class="fm-photos just fm-phothers">${others.map((x) => `<div class="fm-ph fm-pho ${t.sel.has(x.rel) ? "sel" : ""}" data-rel="${esc(x.rel)}" draggable="true" ${x.dir ? 'data-drop="item"' : ""} title="${esc(x.name)}">
        ${hasTh(t, x) ? `<img class="fm-phoimg" loading="lazy" decoding="async" src="${thumbUrl(t.root, x.rel)}" alt="" onload="fmAR(this,'${esc(jsq(t.root + "|" + x.rel))}');this.parentNode.classList.add('hasimg')" onerror="this.remove()">` : ""}<span class="fm-phoi">${fico(x, 46)}</span><span class="fm-phon notr">${esc(x.name)}</span><span class="fm-cb" data-a="cb" data-rel="${esc(x.rel)}"></span></div>`).join("")}</div>` : "";
    if (!items.length && !others.length) return `<div class="fm-empty">Keine Fotos oder Videos in diesem Ordner${LS.get("mediaSub", false) ? " (auch nicht in Unterordnern)" : ""}.</div>${subBtn()}${otherBtn()}`;
    const key = (x) => { const d = new Date(x.taken * 1000); return by === "day" ? d.toLocaleDateString(undefined, { dateStyle: "full" }) : by === "year" ? String(d.getFullYear()) : by === "folder" ? parent(x.path) || "/" : d.toLocaleDateString(undefined, { month: "long", year: "numeric" }); };
    const groups = new Map();
    for (const x of items) { const k = by === "none" || (ord === "name" && by !== "folder") ? "" : key(x); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(x); }
    let n = 0;
    const out = [immHead(t) + `<div class="fm-phbar">
      <div class="fm-seg">${[["new", "Neueste zuerst"], ["old", "Älteste zuerst"], ["name", "Name"]].map(([k, l]) => `<button data-a="psort" data-v="${k}" class="${ord === k ? "on" : ""}">${l}</button>`).join("")}</div>
      <div class="fm-seg" title="Gruppieren">${[["none", "Keine Gruppen"], ["day", "Tag"], ["month", "Monat"], ["year", "Jahr"], ["folder", "Ordner"]].map(([k, l]) => `<button data-a="pgroup" data-v="${k}" class="${by === k ? "on" : ""}">${l}</button>`).join("")}</div>
      <span class="muted">${fmtNum(items.length)} Fotos und Videos</span>${subBtn()}${otherBtn()}
      <button class="fm-btn soft" data-a="slideshow">${svg("play", 13)} Diashow</button></div>`];
    t._mediaOrder = items;
    t._groups = [];
    out.push(otherHtml);
    for (const [g, xs] of groups) {
      if (g) { const gi = t._groups.push(xs.map((x) => x.path)) - 1; out.push(`<div class="fm-gh big notr">${grpChk(t, gi)}${esc(g)} <span>${xs.length}</span></div>`); }
      out.push(`<div class="fm-photos just">${xs.map((x) => `<div class="fm-ph ${t.sel.has(x.path) ? "sel" : ""}" data-a="ph" data-i="${n++}" data-rel="${esc(x.path)}" draggable="true" ${AR[t.root + "|" + x.path] ? `style="--ar:${AR[t.root + "|" + x.path]}"` : ""}>
        ${x.kind === "image" ? `<img loading="lazy" decoding="async" src="${thumbUrl(t.root, x.path)}" alt="" onload="fmAR(this,'${esc(jsq(t.root + "|" + x.path))}')" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'fm-ico',style:'--c:#f2994a;width:40px;height:40px',textContent:'?'}))">` : `${ico("video", 40)}${vOk(x) ? `<img class="fm-vthumb" loading="lazy" decoding="async" src="${thumbUrl(t.root, x.path)}" alt="" onload="fmAR(this,'${esc(jsq(t.root + "|" + x.path))}')" onerror="this.remove()">` : ""}<span class="fm-dur">${x.duration ? "▶ " + fmtDur(x.duration) : "▶"}</span>`}
        ${x._raw ? '<span class="fm-phraw">+RAW</span>' : ""}<span class="fm-cb" data-a="cb" data-rel="${esc(x.path)}"></span></div>`).join("")}</div>`);
    }
    return out.join("");
  }
  function mediaView(t) {
    if (!t.media) return `<div class="fm-empty">Lädt …</div>`;
    const items = t.media.slice().sort((a, b) => a.path.localeCompare(b.path, undefined, { numeric: true }));
    t._mediaOrder = items;
    const pls = fm.playlists;
    const mq = fm.mq || (fm.mq = LS.get("mq", []));
    const inq = new Set(mq.map((x) => x.root + "|" + x.path));
    return `<div class="fm-media">
      <div class="fm-mside"><div class="fm-sec">Playlists</div>
        <a class="fm-tn" data-a="pl-folder">${ico("folder", 22)}<span class="fm-tl">Dieser Ordner</span><span class="fm-tm">${items.length}</span></a>
        ${pls.map((p) => `<a class="fm-tn" data-a="pl-play" data-id="${esc(p.id)}">${ico("list", 22)}<span class="fm-tl notr">${esc(p.name)}</span><span class="fm-tm">${p.items.length}</span><span class="fm-x" data-a="pl-del" data-id="${esc(p.id)}" title="Playlist löschen">✕</span></a>`).join("")}
        ${pls.length ? "" : `<div class="fm-empty sm">Noch keine Playlist. Mit + Titel sammeln und speichern – oder im Player „Als Playlist speichern“.</div>`}</div>
      <div class="fm-mlist">
        ${mq.length ? `<div class="fm-mq"><div class="fm-mqh"><b>Neue Playlist · ${mq.length} Titel</b><span style="flex:1"></span>
            <button class="fm-btn primary sm" data-a="mq-play">${svg("play", 13)} Abspielen</button>
            <button class="fm-btn soft sm" data-a="mq-save">${svg("list", 13)} Speichern …</button>
            <button class="fm-btn soft sm" data-a="mq-clear">Leeren</button></div>
          <div class="fm-mqi">${mq.map((x, k) => `<span class="fm-mqc notr" title="${esc(x.path)}">${k + 1}. ${esc(x.name.replace(/\.[^.]+$/, ""))}<i data-a="mq-del" data-i="${k}" title="Entfernen">✕</i></span>`).join("")}</div></div>` : ""}
        <div class="fm-phbar"><button class="fm-btn primary" data-a="m-all">${svg("play", 13)} Alle abspielen</button><button class="fm-btn soft" data-a="m-shuffle">${svg("shuffle", 13)} Zufällig</button>
          <span class="muted">${fmtNum(items.length)} Titel und Videos</span>${subBtn()}
          ${items.length ? (() => { const all = items.every((x) => inq.has(t.root + "|" + x.path)); return `<span style="flex:1"></span><button class="fm-btn round xs fm-mqall ${all ? "on" : ""}" data-a="m-queue-all" title="${all ? "Alle aus der Playlist entfernen" : "Alle zur Playlist hinzufügen"}">${svg(all ? "check" : "plus", 14)}</button>`; })() : ""}</div>
        ${items.length ? items.map((x, k) => `<div class="fm-mr ${t.sel.has(x.path) ? "sel" : ""}" data-a="m-play" data-i="${k}" data-rel="${esc(x.path)}" draggable="true">
          <span class="fm-mn">${k + 1}</span>${x.kind === "video" ? `<span class="fm-mth">${ico("video", 26)}${vOk(x) ? `<img class="fm-vthumb" loading="lazy" decoding="async" src="${thumbUrl(t.root, x.path)}" alt="" onerror="this.remove()">` : ""}<span class="fm-vplay xs">▶</span></span>` : `<span class="fm-mth">${ico(x.kind, 26)}</span>`}<span class="fm-name notr"><b>${esc(x.name.replace(/\.[^.]+$/, ""))}</b><small>${esc(parent(x.path) || "/")}</small></span>
          <span class="muted">${x.duration ? fmtDur(x.duration) : ""}</span><span class="muted r">${fmtBytes(x.size)}</span>
          <button class="fm-btn round xs ${inq.has(t.root + "|" + x.path) ? "on" : ""}" data-a="m-queue" data-i="${k}" title="Zur Playlist hinzufügen (ohne abzuspielen)">${svg(inq.has(t.root + "|" + x.path) ? "check" : "plus", 14)}</button></div>`).join("")
          : `<div class="fm-empty">Keine Musik oder Videos in diesem Ordner${LS.get("mediaSub", false) ? " (auch nicht in Unterordnern)" : ""}.</div>${subBtn()}`}
      </div></div>`;
  }

  // ------------------------------------------------------------ Infobereich
  async function loadInfo() {
    const t = tab(); if (!t || !t.root || t.root === PC || t.root === TRASH) { fm.infoData = null; const el = $(".fm-info", root()); if (el) el.innerHTML = ""; return; }
    const s = selItems(t);
    const on = s.length === 1 && s[0].online && s[0].croot ? s[0] : null;   // nur online: Angaben aus der Cloud
    const iroot = on ? on.croot : t.root;
    const target = on ? on.cpath : s.length === 1 ? s[0].rel : s.length ? null : t.path;
    const locOf = s.length === 1 ? s[0] : null;
    const key = iroot + "|" + target;
    if (target == null) { fm.infoData = { multi: s }; renderInfo(); return; }
    if (fm.infoData && fm.infoData._key === key) return;
    fm.infoData = { _key: key, loading: true };
    renderInfo();
    clearTimeout(fm._infoT);
    fm._infoT = setTimeout(async () => {
      try { const r = await api("fm/info?" + q({ root: iroot, path: target })); if (fm.infoData._key === key) fm.infoData = Object.assign(r, { _key: key, _loc: locOf, _online: !!on }); } catch (e) { fm.infoData = on ? { _key: key, _loc: on, _online: true, root: t.root, path: on.rel, name: on.name, dir: on.dir, kind: on.kind, size: on.size, mtime: on.mtime, ctime: on.ctime, atime: on.atime } : { _key: key, error: e.message }; }
      if (fm.itab === "versions" && fm.infoData.root && fm.infoData.root.startsWith("pool:") && !fm.infoData.dir) {
        try { fm.infoData.vlist = (await api("versions/list?" + q({ pool: fm.infoData.root.slice(5), path: fm.infoData.path }))).versions; } catch (e) { fm.infoData.vlist = []; }
      }
      renderInfo();
    }, 120);
  }
  function renderInfo() {
    const el = $(".fm-info", root()); if (!el) return;
    const show = fm.info && !mobile();
    el.hidden = !show;
    layoutRight();
    if (!show) return;
    const d = fm.infoData;
    if (!d || d.loading) { el.innerHTML = `<div class="skel" style="height:160px;margin:12px"></div><div class="skel" style="height:16px;margin:12px 40px"></div><div class="skel" style="height:90px;margin:12px"></div>`; return; }
    if (d.error) { el.innerHTML = `<div class="fm-empty">⚠️ ${esc(d.error)}</div>`; return; }
    if (d.multi) {
      const size = d.multi.reduce((a, x) => a + (x.size || 0), 0);
      el.innerHTML = `<div class="fm-prev">${ico("copy", 56)}</div><div class="fm-iname">${fmtNum(d.multi.length)} Elemente ausgewählt</div>
        <div class="fm-kv"><div><span>Größe der Dateien</span><span>${fmtBytes(size)}</span></div>
        <div><span>Davon Ordner</span><span>${d.multi.filter((x) => x.dir).length}</span></div></div>`;
      return;
    }
    const t = tab();
    const prev = d.kind === "image" ? `<img src="${thumbUrl(d.root, d.path, 640)}" alt="">` : d.kind === "video" && vOk(d) ? `<img src="${thumbUrl(d.root, d.path, 640)}" alt="" onerror="this.replaceWith(Object.assign(document.createElement('video'),{src:this.dataset.v,preload:'metadata',muted:true}))" data-v="${rawUrl(d.root, d.path)}#t=1">` : d.kind === "video" ? `<video src="${rawUrl(d.root, d.path)}#t=1" preload="metadata" muted></video>` : ico(d.dir ? (d.path ? "folder" : rootIco(rootOf(d.root))) : d.kind, 64);
    const rows = [];
    const kv = (k, v) => v != null && v !== "" && rows.push(`<div><span>${k}</span><span>${v}</span></div>`);
    const tabs = fm.itabs.filter((k) => ITABS[k] && (k !== "versions" || (d.root.startsWith("pool:") && !d.dir && canShare(d.root))) && (k !== "details" || ["image", "video", "audio"].includes(d.kind) || d.dir));
    if (!tabs.includes(fm.itab)) fm.itab = tabs[0] || "general";
    if (fm.itab === "general") {
      kv("Typ", d.dir ? "Ordner" : `<span>${KIND_TXT[d.kind] || "Datei"}</span>${ext(d.name) ? " (." + esc(ext(d.name)) + ")" : ""}`);
      kv("Größe", fmtBytes(d.size) + (d.partial ? " (mindestens)" : ""));
      if (d.dir) kv("Inhalt", `${fmtNum(d.files)} Dateien, ${fmtNum(d.dirs)} Ordner`);
      kv("Geändert", fmtDate(d.mtime)); kv("Erstellt", fmtDate(d.ctime)); kv("Letzter Zugriff", fmtDate(d.atime));
      if (d._loc && window.rpLoc && rpLoc.html(d._loc)) kv("Speicherorte", `<span title="">${rpLoc.html(d._loc, 18)}</span>${d._online ? '<div class="small" style="color:#a8650e;margin-top:3px">nur online – Plex, Immich und Suche sehen die Datei nicht</div>' : ""}`);
      kv("Ort", `<span class="notr">${esc(rootOf(d.root).name)}${parent(d.path) ? " › " + esc(parent(d.path).split("/").join(" › ")) : ""}</span>`);
      if (!d.writable) kv("Zugriff", "nur lesen");
      if (d.dup && window.dupBtn) kv("Duplizierung", window.dupBtn({ pool: d.dup.pool, path: d.path, own: d.dup.own ?? null, inh: d.dup.inh, max: d.dup.max, root: !d.path, bytes: d.size,
        after: () => { fm.infoData = null; loadInfo(); } }));
      if (d.ft && window.ftBtn) kv("Inhaltssuche", window.ftBtn({ pool: d.ft.pool, path: d.path, own: d.ft.own ?? null, inh: d.ft.inherited,
        after: () => { fm.infoData = null; loadInfo(); } }));
      if (d.immich) rows.push(immInfo(d.immich));
      if (d.libinfo) rows.push(libInfo(d.libinfo, d.root));
      { const it0 = filesOf(t).find((y) => y.rel === d.path); if (it0 && it0._raw) kv("RAW dazu", `<span class="notr">${esc(it0._raw.name)}</span>`); if (it0 && it0._rawOf) kv("Gehört zu", `<span class="notr">${esc(it0._rawOf.name)}</span>`); }
    } else if (fm.itab === "details") {
      if (d.dir) { kv("Dateien", fmtNum(d.files)); kv("Unterordner", fmtNum(d.dirs)); kv("Größe gesamt", fmtBytes(d.size)); }
      kv("Aufgenommen", d.taken ? fmtDate(d.taken) : null);
      kv("Abmessung", d.w ? `${d.w} × ${d.h} px` + (d.w * d.h > 1e5 ? ` (${(d.w * d.h / 1e6).toFixed(1)} MP)` : "") : null);
      kv("Kamera", d.camera ? esc(d.camera) : null); kv("Objektiv", d.lens ? esc(d.lens) : null);
      kv("Blende", d.fnum ? "f/" + d.fnum : null); kv("Belichtung", d.exposure || null); kv("ISO", d.iso || null); kv("Brennweite", d.focal || null);
      kv("Dauer", d.duration ? fmtDur(d.duration) : null); kv("Format", d.mime ? esc(d.mime) : null);
      if (!rows.length) rows.push(`<div class="muted">Keine weiteren Angaben in der Datei.</div>`);
    } else if (fm.itab === "place") {
      kv("Pfad", `<span class="notr mono">${esc(rootOf(d.root).name + "/" + d.path)}</span>`);
      if (d.disks) kv("Liegt auf", d.disks.length ? `<span class="notr">${d.disks.map(esc).join("<br>")}</span>` : "–");
      if (d.shares) kv("SMB-Freigabe", d.shares.length ? `<span class="notr">${d.shares.map(esc).join(", ")}</span>` : "keine");
      if (d.links) kv("Links", d.links.length ? `<span class="notr">${d.links.map((l) => esc(l.name)).join(", ")}</span>` : "keine");
      if (d.versions_on != null) kv("Versionen", d.versions_on ? "eingeschaltet" : "aus");
    } else if (fm.itab === "versions") {
      if (!d.vlist) { loadVersionsInfo(d); rows.push(`<div class="muted">Lädt …</div>`); }
      else if (!d.vlist.length) rows.push(`<div class="muted">${d.versions_on ? "Noch keine älteren Versionen gespeichert." : "Für diesen Ordner sind Versionen ausgeschaltet (Reiter „Schutz“)."}</div>`);
      else for (const v of d.vlist.slice(0, 30)) rows.push(`<div><span>${fmtDate(v.t)}</span><span>${fmtBytes(v.size)} <button class="fm-btn xs soft" data-a="vrestore" data-snap="${esc(v.snap)}">Wiederherstellen</button></span></div>`);
    }
    const quick = [];
    if (!d.dir) quick.push(["down", "Herunterladen", "dl"]);
    if (!d.dir && window.fmIsText && window.fmIsText(d.name)) quick.push(["edit", "Bearbeiten", "edit"]);
    if (canShare(d.root)) quick.push(["link", "Link teilen", "share"]);
    if (d.path && d.writable) quick.push(["ren", "Umbenennen", "rename"], ["trash", "Löschen", "del"]);
    el.innerHTML = `<div class="fm-prev">${prev}</div><div class="fm-iname notr">${esc(d.name)}</div>
      <div class="fm-seg fm-itabs">${tabs.map((k) => `<button data-a="itab" data-v="${k}" class="${fm.itab === k ? "on" : ""}">${ITABS[k]}</button>`).join("")}
        <button data-a="itabs-cfg" title="Reiter anpassen" aria-label="Reiter anpassen">${svg("gear", 12)}</button></div>
      <div class="fm-kv">${rows.join("")}</div><div style="flex:1"></div>
      <div class="fm-quick">${quick.map(([k, l, a]) => `<button class="fm-btn round lg" data-a="q-${a}" title="${l}" aria-label="${l}">${svg(k, 16)}</button>`).join("")}</div>`;
    void t;
  }
  // Angaben aus Immich: Personen, Ort mit Karte, Erkanntes, Favorit/Bewertung, Alben
  function libInfo(m, rootId) {   // Plex/Siteloader: Titel, Inhalt, Status
    if (m.paperless) return plInfo(m);
    const SRC = { geladen: "Geladen", importiert: "Importiert", andere: "Andere Quelle", gefunden: "Gefunden" };
    const bits = [m.kind, m.dur ? Math.round(m.dur / 60) + " min" : "", typeof m.rating === "number" ? "★ " + m.rating.toFixed(1) : "",
      m.seen === true ? "Gesehen" : m.seen === false ? "Ungesehen" : "", m.source ? SRC[m.source] || m.source : "",
      m.taken ? new Date(m.taken * 1000).toLocaleDateString() : ""].filter(Boolean);
    return `<div class="fm-immbox">${m.thumb ? `<img class="${m.person ? "fm-immface" : "fm-libposter"}" src="${libUrl(rootId, m.thumb, 320)}" alt="" onerror="this.remove()">` : ""}
      ${m.title ? `<div class="notr"><b>${esc(m.title)}</b></div>` : ""}<div class="muted small">${bits.map(esc).join(" · ")}</div>
      ${(m.genres || []).length ? `<div class="small">${m.genres.map(esc).join(", ")}</div>` : ""}
      ${m.orig ? `<div class="small muted notr">Originalname: ${esc(m.orig)}</div>` : ""}
      ${m.summary ? `<div class="small">${esc(m.summary)}</div>` : ""}</div>`;
  }
  function immInfo(m) {
    const chip = (path, label, img) => `<a class="fm-immchip" data-a="tree-go" data-root="immich" data-path="${esc(path)}">${img || ""}<span class="notr">${esc(label)}</span></a>`;
    const place = [m.city, m.state, m.country].filter(Boolean);
    const map = m.lat != null && m.lon != null ? (() => { const d = 0.02; const bb = [m.lon - d, m.lat - d / 2, m.lon + d, m.lat + d / 2].map((v) => v.toFixed(5)).join(",");
      return `<iframe class="fm-immmap" loading="lazy" referrerpolicy="no-referrer" src="https://www.openstreetmap.org/export/embed.html?${q({ bbox: bb, layer: "mapnik", marker: m.lat.toFixed(5) + "," + m.lon.toFixed(5) })}"></iframe>`; })() : "";
    const stars = m.rating ? "★".repeat(Math.max(0, Math.min(5, m.rating))) + "☆".repeat(5 - Math.max(0, Math.min(5, m.rating))) : "";
    return `<div class="fm-immbox"><div class="fm-immhd">${svg("image", 13)} Immich<span style="flex:1"></span>
        <button class="fm-btn xs soft ${m.fav ? "on" : ""}" data-a="imm-fav" data-id="${esc(m.id)}" data-on="${m.fav ? 0 : 1}" title="${m.fav ? "Aus den Favoriten nehmen" : "Als Favorit markieren"}">${m.fav ? "★ Favorit" : "☆ Favorit"}</button></div>
      ${m.trash ? `<div class="small" style="color:#a8650e">liegt im Papierkorb von Immich</div>` : ""}
      ${m.people.length ? `<div class="fm-immrow"><span>Personen</span><div class="fm-immchips">${m.people.map((p) => p.name ? chip("Personen/" + p.name, p.name, `<img src="${immUrl(null, p.id, 160)}" alt="">`) : `<span class="fm-immchip"><img src="${immUrl(null, p.id, 160)}" alt=""><span>Unbenannt</span></span>`).join("")}</div></div>` : ""}
      ${place.length ? `<div class="fm-immrow"><span>Ort</span><div>${m.country && m.city ? chip("Orte/" + m.country + "/" + m.city, place.join(", ")) : `<span class="notr">${esc(place.join(", "))}</span>`}</div></div>` : ""}
      ${map}
      ${m.tags.length ? `<div class="fm-immrow"><span>Schlagwörter</span><div class="fm-immchips">${m.tags.map((x) => `<span class="fm-immchip"><span class="notr">${esc(x)}</span></span>`).join("")}</div></div>` : ""}
      ${stars ? `<div class="fm-immrow"><span>Bewertung</span><div class="fm-immstars">${stars}</div></div>` : ""}
      ${m.albums.length ? `<div class="fm-immrow"><span>Alben</span><div class="fm-immchips">${m.albums.map((a) => chip("Alben/" + a, a)).join("")}</div></div>` : ""}
      ${m.desc ? `<div class="fm-immrow"><span>Beschreibung</span><div class="notr">${esc(m.desc)}</div></div>` : ""}</div>`;
  }
  async function loadVersionsInfo(d) {
    if (d._vload) return; d._vload = true;
    try { d.vlist = (await api("versions/list?" + q({ pool: d.root.slice(5), path: d.path }))).versions; } catch (e) { d.vlist = []; }
    renderInfo();
  }

  // ------------------------------------------------------------ Auswahlleiste
  function renderActbar() {
    const el = $(".fm-actbar", root()); if (!el) return;
    const t = tab(); const s = t ? selItems(t) : [];
    el.hidden = !s.length;
    if (!s.length) return;
    const size = s.reduce((a, x) => a + (x.size || 0), 0);
    const w = t.writable && !fm.readOnly;
    el.classList.toggle("ph-acts", PHONE());
    if (PHONE()) {
      const B = [["move", "Verschieben", "moveto", !w], ["copy", "Kopieren", "copyto"], ["ashare", "Teilen", "ashare"], ["link", "Link", "share", !(canShare(t.root) && s.length === 1)], ["trash", "Löschen", "del", !w]];
      el.innerHTML = B.map(([k, l, a, dis]) => `<button data-a="q-${a}" ${dis ? "disabled" : ""}>${svg(k, 22)}<span>${l}</span></button>`).join("");
      return;
    }
    const other = fm.split > 1 && !mobile();
    const b = [];
    if (s.length === 1) b.push(["play", "Öffnen", "open"]);
    b.push(["down", "Herunterladen", "dl"]);
    if (other) { b.push(["copy", "Kopieren →", "copyto"]); if (w) b.push(["move", "Verschieben →", "moveto"]); }
    else { b.push(["copy", "Kopieren nach …", "copyto"]); if (w) b.push(["move", "Verschieben nach …", "moveto"]); }
    if (s.length === 1 && w) b.push(["ren", "Umbenennen", "rename"]);
    if (canShare(t.root) && s.length === 1) b.push(["link", "Teilen", "share"]);
    if (w) b.push(["trash", "Löschen", "del"]);
    el.innerHTML = `<b>${fmtNum(s.length)} ausgewählt${size ? " · " + fmtBytes(size) : ""}</b>
      ${b.map(([k, l, a]) => `<button class="fm-btn ${a === "del" ? "danger" : ""}" data-a="q-${a}" title="${l}">${svg(k, 14)}<span class="fm-hide-narrow">${l}</span></button>`).join("")}
      <button class="fm-btn round sm" data-a="selnone" aria-label="Auswahl aufheben" title="Auswahl aufheben">${svg("x", 13)}</button>`;
  }

  // ------------------------------------------------------------ Kleine Dialoge (im Dateimanager-Stil)
  function modal(html, onOpen) {
    const m = $(".fm-modal", root()); const box = $(".fm-mbox", m);
    box.innerHTML = html; m.hidden = false;
    return new Promise((resolve) => {
      const close = (v) => { m.hidden = true; m.onclick = null; box.onkeydown = null; resolve(v); };
      m.onclick = (e) => {
        if (e.target === m) return close(null);
        const b = e.target.closest("[data-r]"); if (!b) return;
        const v = b.dataset.r;
        if (v === "cancel") return close(null);
        const form = {}; box.querySelectorAll("input,select").forEach((x) => { if (x.type === "radio") { if (x.checked) form[x.name] = x.value; return; } form[x.name] = x.type === "checkbox" ? x.checked : x.value; });
        close({ v, form });
      };
      box.onkeydown = (e) => {
        if (e.key === "Escape") close(null);
        if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type !== "checkbox") { const ok = box.querySelector("[data-r].primary"); if (ok) ok.click(); }
      };
      if (onOpen) onOpen(box);
      if (!box.contains(document.activeElement)) { const f = box.querySelector("input[type=text]") || box.querySelector("button.primary"); if (f) { f.focus(); if (f.select) f.select(); } }
    });
  }
  async function askText(title, value, okLabel) {
    const r = await modal(`<h3>${esc(title)}</h3><input type="text" name="v" value="${esc(value || "")}" class="notr">
      <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">${esc(okLabel || "OK")}</button></div>`, (box) => {
      const i = box.querySelector("input"); const dot = value ? value.lastIndexOf(".") : -1;
      i.focus(); if (dot > 0) i.setSelectionRange(0, dot); else i.select();
    });
    return r && r.form.v.trim() ? r.form.v.trim() : null;
  }

  // ------------------------------------------------------------ Aktionen
  // In der Windows-App: Dateien direkt im passenden Windows-Programm öffnen (über die Freigabe, ohne Download)
  const HOST = window.chrome && window.chrome.webview ? window.chrome.webview : (window.rpAndroidHost || null);
  window.rpHost = HOST;
  async function hostOpen(t, x, how = "open") {
    let unc = null;
    if (t.archive || x.inArchive || t.root === "paperless") {   // Datei in einem Archiv: nur eine Kopie zum Ansehen (kein Zurückschreiben)
      HOST.postMessage({ cmd: how, root: t.root, path: x.rel, name: x.name, size: x.size || 0, mtime: x.mtime || 0, unc: null, temp: true,
        raw: new URL(rawUrl(t.root, x.rel, true), location.href).href, dir: !!x.dir });
      return;
    }
    try { unc = (await api("fm/unc?" + q({ root: t.root, path: x.rel }))).unc; } catch (e) { /* egal */ }
    HOST.postMessage({ cmd: how, root: t.root, path: x.rel, name: x.name, size: x.size || 0, mtime: x.mtime || 0, unc,
      raw: new URL(rawUrl(t.root, x.rel, true), location.href).href, dir: !!x.dir });
  }
  window.fmHostOpen = hostOpen;
  window.fmGoto = (root, path) => { if (fm.inited) go(root, path || ""); };
  window.fmOfflineChanged = () => { if (fm.inited) reloadAll(true, false); };
  // Android-App: Übertragungen auf dieses Gerät (Öffnen, Teilen, Herunterladen, Offline) – wie die Aufträge des Servers
  window.fmDevJobs = (list) => {
    const live = (j) => j.state === "läuft" || j.state === "wartet" || j.state === "pausiert";
    const had = (fm.devJobs || []).some(live);
    fm.devJobs = list || [];
    const has = fm.devJobs.some(live);
    if (!fm.inited) return;
    renderXfer(); if (PHONE() || had !== has) renderTop();
  };
  // Android-App: Zurück-Taste (Menü, Betrachter, Dialog, Seitenleiste, Auswahl, Suche) – false = App entscheidet (Verlauf/Beenden)
  window.rpBack = () => {
    if (!fm.inited) return false;
    if (!$(".fm-menu", root()).hidden) { closeMenu(); return true; }
    const vw = $(".fm-viewer", root());
    if (vw && !vw.hidden && !vw.classList.contains("mini")) {   // Zurück: erst Player-Menü, dann Vollbild, dann Player schließen
      const pm = $(".rpp-menu", vw); if (pm) { pm.remove(); return true; }
      if (vw.classList.contains("immersive")) { setImmersive(false); return true; }
      closeViewer(); return true;
    }
    if (!$(".fm-modal", root()).hidden) { $(".fm-modal", root()).click(); return true; }
    if (fm.sideOpen) { fm.sideOpen = false; applyLook(); return true; }
    const t = tab(); if (!t) return false;
    if (t.sel.size) { t.sel.clear(); renderPane(fm.active); updateSel(fm.active); return true; }
    if (t.search) { const n = $("input[data-a=search]", root()); if (n) { n.value = ""; n.dispatchEvent(new Event("input", { bubbles: true })); } return true; }
    if (["photos", "media"].includes(t.view)) { window.fmPhoneNav("files"); return true; }
    if (navBack()) return true;
    if (t.path) { go(t.root, parent(t.path)); return true; }
    return false;
  };
  // Android-App: untere Leiste (Dateien / Fotos)
  window.fmPhoneNav = async (k) => {
    if (!fm.inited) return;
    const i = fm.active, t = tab(i);
    const v = k === "photos" ? "photos" : (LS.get("view", "details") === "photos" ? "details" : LS.get("view", "details"));
    if (t.view === v) return;
    t.view = v; t.sel.clear(); t.media = null; renderActbar(); renderPane(i); await load(i, true); saveLast(); renderPane(i);
  };
  async function mirAct(i, what, paths) {
    const t = tab(i);
    toast({ "mirror/fetch": "Wird auf den Server geladen …", "mirror/online": "Wird nur online gestellt …", "mirror/sync": "Abgleich gestartet" }[what] || "…");
    try {
      const r = await api(what, { root: t.root, paths });
      if (what === "mirror/online" && r.freed) toast(`${fmtBytes(r.freed)} auf dem Server freigegeben`);
      else if (what === "mirror/fetch") toast("Auf dem Server");
      else if (what !== "mirror/sync") toast("Gespeichert");
    } catch (e) { toast("Fehler: " + e.message); }
    return settle();
  }
  window.fmReloadMirror = () => settle();
  // zuletzt geöffnete Dateien (Startseite)
  function addRecent(rootId, path, name, kind) {
    if (!rootId || rootId === PC || rootId === TRASH) return;
    const l = LS.get("recent", []).filter((r) => !(r.root === rootId && r.path === path));
    l.unshift({ root: rootId, path, name, kind, t: Math.floor(Date.now() / 1000) }); LS.set("recent", l.slice(0, 12));
  }
  async function openRecent(r, i = fm.active) {
    await go(r.root, parent(r.path), i);
    const t = tab(i); const x = (t.items || []).find((y) => y.rel === r.path);
    if (x) { t.sel = new Set([x.rel]); updateSel(i); openItem(t, x, i); } else toast("Die Datei gibt es dort nicht mehr");
  }
  function openItem(t, x, i) {
    if (!x.dir) addRecent(x.online ? null : t.root, x.rel, x.name, x.kind);
    if (x.online && x.croot) {   // nur online: direkt aus der Cloud öffnen (wird dabei geladen)
      if (x.dir) return go(x.croot, x.cpath, i);
      return openItem(Object.assign({}, t, { root: x.croot, sel: new Set() }), Object.assign({}, x, { online: false, rel: x.cpath }), i);
    }
    if (x.dir) return go(t.root, x.rel, i);
    // Archive (ZIP, 7z, RAR, TAR) öffnen wie einen Ordner – wie in Windows üblich, ohne zu entpacken
    if (ARCH.test(x.name) && !x.inArchive) return go(t.root, x.rel, i);
    // In der Startseite eingebettet: Word, Excel und PowerPoint öffnet sie in ihrem eigenen Fenster zum Bearbeiten
    try { if (window.parent !== window && !x.inArchive && !x.online && window.parent.rpsOffice && window.parent.rpsOffice(t.root, x.rel)) return; } catch (e) { /* fremde Seite */ }
    if (HOST && !MEDIA.has(x.kind) && !(window.fmIsText && window.fmIsText(x.name) && (x.size || 0) < 64 << 10)) return hostOpen(t, x);
    if (MEDIA.has(x.kind)) {
      const it = (y) => ({ root: t.root, path: y.rel, name: y.name, kind: y.kind });
      const multi = t.sel.size > 1 && t.sel.has(x.rel) ? sorted(t, selItems(t).filter((y) => !y.dir && MEDIA.has(y.kind))) : null;
      if (x.kind === "audio") {   // Medienplayer: nur das Angeklickte – oder die markierten Titel
        const list = multi || [x];
        return viewer(list.map(it), Math.max(0, list.findIndex((y) => y.rel === x.rel)), { mode: "player" });
      }
      // Fotos/Videos: im Ordner durchblättern (oder nur durch die markierten); RAW mit passendem Bild nur als Hinweis
      let list = multi || sorted(t, filesOf(t).filter((y) => !y.dir && ["image", "video"].includes(y.kind)));
      pairUp(list);
      const target = x._rawOf || (list.find((y) => y.rel === x.rel) || {})._rawOf || x;
      list = list.filter((y) => !y._rawOf);
      return viewer(list.map((y) => Object.assign(it(y), y._raw ? { raw: { path: y._raw.rel, name: y._raw.name } } : {})), Math.max(0, list.findIndex((y) => y.rel === target.rel)), { mode: "gallery" });
    }
    if (window.fmIsText && window.fmIsText(x.name) && (x.size || 0) < 5 << 20) return window.fmEditorOpen(t.root, x.rel);
    if (x.kind === "pdf") window.open(rawUrl(t.root, x.rel), "_blank", "noopener");
    else download(t.root, [x]);
  }
  // Android-App: Dateien über das Teilen-Menü von Android weitergeben (WhatsApp, Mail …)
  function hostShare(t, items) {
    const files = items.filter((x) => !x.dir);
    if (!files.length) return toast("Ordner lassen sich nicht teilen – nur Dateien");
    HOST.postMessage({ cmd: "share", items: files.map((x) => ({ name: x.name, size: x.size || 0, raw: new URL(rawUrl(t.root, x.rel, true), location.href).href })) });
  }
  async function askPassword(names, wrong) {
    const a = await modal(`<h3>🔒 Passwort nötig</h3>
      <p><b class="notr">${(names || []).slice(0, 3).map(esc).join(", ")}</b> ${(names || []).length > 1 ? "sind" : "ist"} mit einem Passwort geschützt.</p>
      <p class="muted small">${wrong ? '<b style="color:var(--bad,#e5484d)">Das Passwort passt nicht.</b> ' : ""}Geprüft wurden schon die Passwortliste von JDownloader und früher eingegebene Passwörter. Ein passendes Passwort merkt sich RAIDPool und trägt es auch in die Passwortliste von JDownloader ein (gilt dort ab dem nächsten Start).</p>
      <input type="text" name="pw" autocomplete="off" spellcheck="false" class="notr" placeholder="Passwort">
      <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">Entpacken</button></div>`);
    return a && a.v === "ok" && a.form.pw ? a.form.pw : null;
  }
  async function libDrop(items, dest) {
    if (items.some((x) => rootOf(x.root).local)) return toast("Dateien von diesem Gerät bitte zuerst auf den Server laden (z. B. in Downloads) und dann von dort hierher ziehen");
    const target = base(dest.path) || rootOf(dest.root).name;
    const sl = dest.root === "siteloader";
    const n = items.length;
    if (dest.root === "paperless") {
      const a = await modal(`<h3>An Paperless übergeben</h3>
        <p><b class="notr">${n === 1 ? esc(base(items[0].path)) : n + " Elemente"}</b> → <b class="notr">${esc(target)}</b></p>
        <p class="muted">Paperless bekommt eine Kopie, erkennt den Text und nimmt sie auf. Die Dateien bleiben, wo sie sind.${dest.path.includes("/") ? " Die Zuordnung „" + esc(target) + "“ wird gleich gesetzt." : ""} Den Stand zeigt der Scanverlauf.</p>
        <div class="fm-mact"><button class="fm-btn primary" data-r="ok">Übergeben</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
      if (!a || a.v !== "ok") return;
      try { const r = await api("fm/transfer", { op: "copy", items, dest }); toast(r.msg || "Erledigt"); if (r.notes && r.notes.length) setTimeout(() => toast(r.notes.slice(0, 2).join(" · ")), 2500); }
      catch (e) { toast("Fehler: " + e.message); }
      return;
    }
    const a = await modal(`<h3>${sl ? "An Siteloader übergeben" : "In Plex einsortieren"}</h3>
      <p><b class="notr">${n === 1 ? esc(base(items[0].path)) : n + " Elemente"}</b> → <b class="notr">${esc(target)}</b></p>
      <p class="muted">${sl ? "Die Dateien werden verschoben. Siteloader vergleicht jede Datei Byte für Byte mit der Sammlung, benennt Neues nach dem Darsteller um und sortiert es in seinen Ordner ein. Doppelte werden gelöscht, ähnliche Dateien bleiben in Siteloader zur Entscheidung."
        : "Wie beim Download-Eingang: Die Videos werden passend benannt (Titel, Jahr, Edition bzw. Serie SxxEyy – Folgentitel) und in den Ordner verschoben, der Originalname kommt in „Herkunft.txt“, Reste wie Samples landen im Papierkorb. Im Download-Eingang lässt sich das rückgängig machen. Plex liest den Ordner danach neu ein."}</p>
      <div class="fm-mact"><button class="fm-btn primary" data-r="ok">${sl ? "Übergeben" : "Einsortieren"}</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
    if (!a || a.v !== "ok") return;
    try {
      let r = await api("fm/transfer", { op: "move", items, dest });
      while (r.need_password && r.retry && r.retry.length) {   // Archiv mit Passwort, keins aus den Listen passt
        if (r.moved) toast(r.msg || "Teilweise erledigt");
        const pw = await askPassword(r.need_password, r.wrong);
        if (pw == null) { if (!r.moved) toast("Abgebrochen – nichts verschoben"); break; }
        r = await api("fm/transfer", { op: "move", items: r.retry, dest, password: pw });
      }
      if (r.need_password) return;
      toast(r.msg || "Erledigt");
      if (r.notes && r.notes.length) setTimeout(() => toast(r.notes.slice(0, 2).join(" · ")), 2500);
      if (fm.clip && fm.clip.op === "move") fm.clip = null;
      setTimeout(() => { for (let j = 0; j < fm.split; j++) if (tab(j)) load(j, true).then(() => renderPane(j)); }, 1500);
    } catch (e) { toast("Fehler: " + e.message); }
  }
  function download(rootId, items) {
    if (window.rpAndroid && HOST) {   // Android-App: in „Downloads“ speichern
      const one = items.length === 1 && !items[0].dir;
      const dir = parent(items[0].rel);
      const url = one ? rawUrl(rootId, items[0].rel, true) : "api/fm/zip?" + q({ root: rootId, path: dir, names: items.filter((x) => parent(x.rel) === dir).map((x) => x.name).join("\n"), zipname: items.length === 1 ? items[0].name : (dir ? base(dir) : rootOf(rootId).name) });
      HOST.postMessage({ cmd: "download", url: new URL(url, location.href).href, name: one ? items[0].name : (items.length === 1 ? items[0].name : (dir ? base(dir) : rootOf(rootId).name)) + ".zip" });
      return;
    }
    if (items.length === 1 && !items[0].dir) { const a = document.createElement("a"); a.href = rawUrl(rootId, items[0].rel, true); a.download = items[0].name; document.body.appendChild(a); a.click(); a.remove(); return; }
    const dir = parent(items[0].rel);
    const names = items.filter((x) => parent(x.rel) === dir).map((x) => x.name);
    const zipname = items.length === 1 ? items[0].name : (dir ? base(dir) : rootOf(rootId).name);
    location.href = "api/fm/zip?" + q({ root: rootId, path: dir, names: names.join("\n"), zipname });
  }
  async function transfer(op, items, dest, conflict = "ask", keep) {
    if (!items.length) return;
    if (isLib(dest.root)) return libDrop(items, dest);
    try {
      if (keep === undefined && op === "move" && (dest.root === "immich" || immLib(dest.root, dest.path)) && items.every((x) => x.root === "immich" || immLib(x.root, x.path))) {
        const a = await modal(`<h3>In anderes Album</h3><p class="muted">Die Fotos gehören zu Immich. RAIDPool ändert das Album in Immich – Immich legt die Dateien danach selbst in den passenden Ordner.</p>
          <div class="fm-mact col"><button class="fm-btn primary" data-r="move">Ins neue Album verschieben</button><button class="fm-btn" data-r="keep">Auch im bisherigen Album lassen</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
        if (!a) return;
        keep = a.v === "keep";
      }
      const r = await api("fm/transfer", { op, items, dest, conflict, keep: !!keep });
      if (r.immich) { toast(r.msg || "In Immich geändert"); if (op === "move" && fm.clip && fm.clip.op === "move") fm.clip = null; setTimeout(() => { for (let j = 0; j < fm.split; j++) if (tab(j)) load(j, true).then(() => renderPane(j)); }, 800); return; }
      if (r.conflicts) {
        const a = await modal(`<h3>Schon vorhanden</h3><p>Im Ziel gibt es bereits: <b class="notr">${r.conflicts.slice(0, 5).map(esc).join(", ")}${r.conflicts.length > 5 ? " …" : ""}</b></p><p class="muted">Was soll passieren?</p>
          <div class="fm-mact col"><button class="fm-btn primary" data-r="rename">Beide behalten (umbenennen)</button><button class="fm-btn" data-r="overwrite">Ersetzen</button><button class="fm-btn" data-r="skip">Überspringen</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
        if (!a) return;
        return transfer(op, items, dest, a.v, keep);
      }
      if (r.queued) { if (op === "move" && fm.clip && fm.clip.op === "move") fm.clip = null; fm.xferMin = false; toast(op === "copy" ? "Kopieren gestartet" : "Verschieben gestartet"); return; }
      if (r.native) return;
      if (r.skipped) { toast("Liegt schon dort"); return; }
      if (op === "move" && fm.clip && fm.clip.op === "move") fm.clip = null;
      toast(op === "copy" ? "Kopieren gestartet" : "Verschieben gestartet");
      pollJobs(true);
    } catch (e) { diag("übertragung fehler", { op, n: items.length, ziel: (dest.root || "").split(":")[0], von: [...new Set(items.map((x) => (x.root || "").split(":")[0]))].join(","), fehler: e.message }); toast("Fehler: " + e.message); }
  }
  async function dropTransfer(src, dest, ev) {
    let op = ev && (ev.ctrlKey || ev.altKey) ? "copy" : ev && ev.shiftKey ? "move" : fm.drop;
    if (!op || op === "ask") {
      const first = fm.drop == null;
      const r = await modal(`<h3>${src.items.length} ${src.items.length === 1 ? "Element" : "Elemente"} ablegen</h3>
        <p class="notr muted">${esc(rootOf(dest.root).name)}${dest.path ? " › " + esc(dest.path.split("/").join(" › ")) : ""}</p>
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn" data-r="move">${svg("move", 14)} Verschieben</button><button class="fm-btn primary" data-r="copy">${svg("copy", 14)} Kopieren</button></div>
        <label class="fm-chk"><input type="checkbox" name="remember" ${first ? "checked" : ""}> Merken (oben unter „Ziehen“ jederzeit änderbar)</label>
        <p class="muted small">Tipp: Strg beim Loslassen = Kopieren, Umschalt = Verschieben.</p>`);
      if (!r) return;
      op = r.v;
      if (r.form.remember) { fm.drop = op; LS.set("drop", op); }
      else if (first) { fm.drop = "ask"; LS.set("drop", "ask"); }
      renderTop();
    }
    if (op === "move" && !rootOf(src.root).writable) op = "copy";
    await transfer(op, src.items.map((p) => ({ root: src.root, path: p })), dest);
  }
  async function pickFolder(title) {
    let cur = { root: tab().root, path: tab().path };
    const draw = async (box) => {
      let dirs = [];
      try { dirs = (await api("fm/tree?" + q(cur))).dirs; } catch (e) { /* leer */ }
      box.querySelector(".fm-pick").innerHTML = `<div class="fm-crumbs notr">${esc(rootOf(cur.root).name)}${cur.path ? " › " + esc(cur.path.split("/").join(" › ")) : ""}</div>
        <div class="fm-picklist">${cur.path ? `<a data-p="..">${ico("folder", 22)} ..</a>` : `<select class="fm-in" data-root>${fm.roots.filter((r) => r.mounted).map((r) => `<option value="${esc(r.id)}" ${r.id === cur.root ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>`}
        ${dirs.map((x) => `<a data-p="${esc(x.path)}" class="notr">${ico("folder", 22)} ${esc(x.name)}</a>`).join("")}</div>`;
      box.querySelectorAll("[data-p]").forEach((a) => (a.onclick = () => { cur.path = a.dataset.p === ".." ? parent(cur.path) : a.dataset.p; draw(box); }));
      const s = box.querySelector("[data-root]"); if (s) s.onchange = () => { cur = { root: s.value, path: "" }; draw(box); };
    };
    const r = await modal(`<h3>${esc(title)}</h3><div class="fm-pick"></div>
      <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">Hierher</button></div>`, draw);
    return r ? cur : null;
  }
  // Umbenennen in der Seitenleiste: geöffneten Ordner noch einmal anklicken (Favoriten: nur den angezeigten Namen)
  function inlineRenameTree(a) {
    const rootId = a.dataset.root, path = a.dataset.path, favKey = a.dataset.fav;
    if (!path) return;
    const tl = a.querySelector(".fm-tl"); if (!tl || a.querySelector(".fm-ren")) return;
    const old = tl.textContent;
    if (!favKey && (fm.readOnly || rootOf(rootId).writable === false)) return;
    const inp = document.createElement("input");
    inp.type = "text"; inp.className = "fm-ren notr"; inp.value = old; inp.spellcheck = false;
    tl.replaceWith(inp); a.draggable = false; inp.focus(); inp.select();
    let done = false;
    const finish = async (save) => {
      if (done) return; done = true;
      const n = inp.value.trim();
      if (!save || !n || n === old) return renderSide();
      if (favKey) {
        const f = fm.favs.find((x) => x.root + "|" + x.path === favKey); if (f) { f.name = n; LS.set("favs", fm.favs); }
        return renderSide();
      }
      try {
        const x = await api("fm/rename", { root: rootId, path, name: n });
        const np = (path.includes("/") ? path.slice(0, path.lastIndexOf("/") + 1) : "") + n;
        const fix = (p) => p === path ? np : p.startsWith(path + "/") ? np + p.slice(path.length) : p;
        for (const t of fm.panes.flatMap((pn) => pn.tabs || [])) if (t.root === rootId) { t.path = fix(t.path); t.back = []; t.fwd = []; }
        for (const f of fm.favs) if (f.root === rootId && (f.path === path || f.path.startsWith(path + "/"))) { if (f.path === path && f.name === old) f.name = n; f.path = fix(f.path); }
        LS.set("favs", fm.favs);
        const par = rootId + "|" + (path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "");
        delete fm.treeCache[par];
        for (const k of Object.keys(fm.treeCache)) if (k.startsWith(rootId + "|" + path)) delete fm.treeCache[k];
        if (x.undo) fmUndo(x.undo, `„${old}“ umbenannt`);
        reloadAll();
      } catch (e) { toast("Fehler: " + e.message); renderSide(); }
    };
    inp.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") { e.preventDefault(); finish(true); } else if (e.key === "Escape") { e.preventDefault(); finish(false); } });
    ["mousedown", "click", "dblclick", "pointerdown"].forEach((ev) => inp.addEventListener(ev, (e) => { e.stopPropagation(); }));
    inp.addEventListener("blur", () => finish(true));
  }

  // Umbenennen direkt in der Liste (wie im Explorer): F2 oder markierte Datei noch einmal anklicken
  function inlineRename(i, one) {
    const t = tab(i);
    if (!(t.writable && !fm.readOnly)) return false;
    const pe = pane(i) && root().querySelectorAll(".fm-pane")[i];
    const row = pe && [...pe.querySelectorAll("[data-rel]")].find((r) => r.dataset.rel === one.rel);
    const nm = row && (row.querySelector(".fm-dn") || row.querySelector(".fm-tn2, .fm-name"));
    if (!nm) return false;
    if (row.querySelector(".fm-ren")) return true;
    const inp = document.createElement("input");
    inp.type = "text"; inp.className = "fm-ren notr"; inp.value = one.name; inp.spellcheck = false;
    nm.replaceWith(inp);
    row.draggable = false;
    inp.focus();
    const dot = one.dir ? -1 : one.name.lastIndexOf(".");
    if (dot > 0) inp.setSelectionRange(0, dot); else inp.select();
    let done = false;
    const finish = async (save) => {
      if (done) return; done = true;
      const n = inp.value.trim();
      if (!save || !n || n === one.name) { renderPane(i); return; }
      try {
        const x = await api("fm/rename", { root: t.root, path: one.rel, name: n });
        forget(t.root, [one.rel]); const su = await renameSubs(t, one, n);
        fmUndo([x.undo, ...su], `„${one.name}“ umbenannt${su.length ? ` (+${su.length})` : ""}`);
        const np = (one.rel.includes("/") ? one.rel.slice(0, one.rel.lastIndexOf("/") + 1) : "") + n;
        t.sel = new Set([np]); t.anchor = np;
      } catch (e) { toast("Fehler: " + e.message); }
      settle();
    };
    inp.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); finish(true); }
      else if (e.key === "Escape") { e.preventDefault(); finish(false); }
    });
    ["mousedown", "click", "dblclick"].forEach((ev) => inp.addEventListener(ev, (e) => e.stopPropagation()));
    inp.addEventListener("blur", () => finish(true));
    return true;
  }

  async function doAction(a, i = fm.active) {
    const t = tab(i); const s = selItems(t);
    const one = s[0] || (fm.infoData && fm.infoData.path != null && !fm.infoData.multi ? filesOf(t).find((x) => x.rel === fm.infoData.path) || { rel: fm.infoData.path, name: fm.infoData.name, dir: fm.infoData.dir, kind: fm.infoData.kind } : null);
    if (a === "open" && one) return openItem(t, one, i);
    if (a === "edit" && one) return window.fmEditorOpen(t.root, one.rel);
    if (a === "dl") return download(t.root, withSubs(t, s.length ? s : one ? [one] : []));
    if (a === "ashare") return hostShare(t, withSubs(t, s.length ? s : one ? [one] : []));
    if (a === "copyto" || a === "moveto") {
      const op = a === "copyto" ? "copy" : "move";
      let dest;
      if (fm.split > 1 && !mobile()) { const o = tab((i + 1) % fm.split); dest = { root: o.root, path: o.path }; }
      else dest = await pickFolder(op === "copy" ? "Kopieren nach …" : "Verschieben nach …");
      if (dest) await transfer(op, withSubs(t, s).map((x) => ({ root: t.root, path: x.rel })), dest);
      return;
    }
    if (a === "rename" && one && inlineRename(i, one)) return;
    if (a === "rename" && one) {
      const n = await askText("Umbenennen", one.name, "Umbenennen");
      if (!n || n === one.name) return;
      try { const x = await api("fm/rename", { root: t.root, path: one.rel, name: n }); toast(x.msg || (x.immich ? "Album in Immich umbenannt" : "Umbenannt")); forget(t.root, [one.rel]); const su = await renameSubs(t, one, n); fmUndo([x.undo, ...su], `„${one.name}“ umbenannt${su.length ? ` (+${su.length})` : ""}`); } catch (e) { toast("Fehler: " + e.message); }
      return settle();
    }
    if (a === "del") {
      const items = withSubs(t, s.length ? s : one ? [one] : []); if (!items.length) return;
      const imm = t.root === "immich" || items.some((y) => immLib(t.root, y.rel));
      const r = await modal(`<h3>${items.length === 1 ? `„<span class="notr">${esc(items[0].name)}</span>“ löschen?` : `${items.length} Elemente löschen?`}</h3>
        ${imm ? `<p class="fm-immnote">${svg("image", 14)} Diese Fotos gehören zu Immich. Sie kommen in den <b>Papierkorb von Immich</b> und verschwinden hier und in Immich – dort lassen sie sich zurückholen, bis Immich den Papierkorb leert (Standard: nach 30 Tagen).</p>` : ""}
        ${imm ? "" : window.rpAndroid && t.root.startsWith("local:") ? `<p class="muted">Auf diesem Gerät gibt es keinen Papierkorb – das Löschen lässt sich nicht rückgängig machen.</p>`
          : `<p class="muted">Gelöschtes landet im Papierkorb des Pools (Ordner .nas-recycle) und kann von dort zurückgeholt werden.</p>
        <label class="fm-chk"><input type="checkbox" name="perm"> Endgültig löschen, nicht in den Papierkorb</label>`}
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn danger primary" data-r="ok">Löschen</button></div>`);
      if (!r) return;
      try {
        const x = await api("fm/delete", { root: t.root, paths: items.map((y) => y.rel), permanent: r.form.perm });
        toast(x.immich && x.immich >= x.deleted ? "In den Papierkorb von Immich verschoben" : x.permanent ? "Endgültig gelöscht" : "In den Papierkorb verschoben"); fm._trT = 0;
        forget(t.root, items.map((y) => y.rel));
        if (x.undo) fmUndo(x.undo, items.length === 1 ? `„${items[0].name}“ gelöscht` : `${items.length} Elemente gelöscht`);
      } catch (e) { toast("Fehler: " + e.message); }
      return settle(false);
    }
    if (a === "share" && one) {
      const pool = t.root.slice(5);
      const path = one.dir ? one.rel : parent(one.rel);
      if (!one.dir) toast("Links teilen immer einen Ordner – es wird der Ordner der Datei geteilt");
      try {
        if (!lnk.data) lnk.data = await api("links");
        if (!sh.st) sh.st = await api("smb/status").catch(() => null);
        window.linkDialog(null, null, { pool, path, share: null, name: path ? base(path) : rootOf(t.root).name });
      } catch (e) { toast("Fehler: " + e.message); }
      return;
    }
  }
  async function newFile(i = fm.active) {
    const t = tab(i);
    const n = await askText("Neue Datei", t.root === "ha" ? "neu.yaml" : "Neue Datei.txt", "Anlegen");
    if (!n) return;
    try { await api("fm/newfile", { root: t.root, path: t.path, name: n }); } catch (e) { return toast("Fehler: " + e.message); }
    await load(i); t.sel = new Set([join(t.path, n)]); renderAll();
    if (window.fmIsText && window.fmIsText(n)) window.fmEditorOpen(t.root, join(t.path, n));
  }
  async function mkdir(i = fm.active) {
    const t = tab(i);
    const n = await askText("Neuer Ordner", "Neuer Ordner", "Anlegen");
    if (!n) return;
    try { await api("fm/mkdir", { root: t.root, path: t.path, name: n }); } catch (e) { return toast("Fehler: " + e.message); }
    fm.treeCache = {}; await load(i); t.sel = new Set([join(t.path, n)]); renderAll(); clearTimeout(fm._settleT); fm._settleT = setTimeout(() => reloadAll(true), 2600);
  }

  // ------------------------------------------------------------ Hochladen
  async function upload(files, dest) {
    const CH = window.rpAndroid ? 2 << 20 : 8 << 20;
    for (const f of files) {
      const u = { name: f.webkitRelativePath || f.relName || f.name, size: f.size, sent: 0, done: false, err: null, dest, root: dest && dest.root };
      fm.uploads.push(u);
    }
    renderTop();
    for (const f of files) {
      const u = fm.uploads.find((x) => x.name === (f.webkitRelativePath || f.relName || f.name) && !x.done && !x.started);
      if (!u) continue; u.started = true;
      try {
        let off = 0;
        while (true) {
          const part = f.slice(off, off + CH);
          const r = await fetch("api/fm/upload?" + q({ root: dest.root, path: dest.path, name: u.name, offset: off, total: f.size }), { method: "PUT", body: part });
          const j = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(j.error || r.statusText);
          if (j.done) break;
          off = j.offset; u.sent = off; renderTop(); renderXfer();
          if (f.size === 0) break;
        }
        u.sent = u.size; u.done = true;
      } catch (e) { u.err = e.message; u.done = true; toast("Fehler beim Hochladen: " + e.message); }
      renderTop();
    }
    toast("Hochladen fertig");
    settle();
    setTimeout(() => { fm.uploads = fm.uploads.filter((x) => !x.done || x.err); renderTop(); renderXfer(); }, 5000);
  }
  async function filesFromDrop(dt) {
    const out = [];
    const items = [...(dt.items || [])].map((x) => x.webkitGetAsEntry && x.webkitGetAsEntry()).filter(Boolean);
    if (!items.length) return [...dt.files];
    const walkE = async (e, pre) => {
      if (e.isFile) { await new Promise((res) => e.file((f) => { f.relName = pre + f.name; out.push(f); res(); }, res)); return; }
      const rd = e.createReader();
      let batch;
      do { batch = await new Promise((res) => rd.readEntries(res, () => res([]))); for (const c of batch) await walkE(c, pre + e.name + "/"); } while (batch.length);
    };
    for (const e of items) await walkE(e, "");
    return out;
  }

  // ------------------------------------------------------------ Übertragungen
  const ACTIVE = ["wartet", "läuft", "pausiert"];
  function fmUndo(id, label) {
    const ids = [].concat(id).filter(Boolean); if (!ids.length) return;
    // mehrere Schritte (z. B. Hauptdatei + Begleitdateien umbenannt) = ein Rückgängig
    if (window.undoPush) window.undoPush({ label, run: async () => { let r; for (const k of ids.slice().reverse()) r = await api("fm/undo", { id: k }); fm.ghosts = []; settle(false); return r; } });
  }
  async function pollJobs(force) {
    clearTimeout(fm._jobT);
    try {
      const r = await api("fm/jobs");
      if (!fm.doneSeen) fm.doneSeen = new Set(r.jobs.filter((j) => !ACTIVE.includes(j.state)).map((j) => j.id));
      const finished = r.jobs.filter((j) => !ACTIVE.includes(j.state) && !fm.doneSeen.has(j.id));
      finished.forEach((j) => fm.doneSeen.add(j.id));
      fm.jobs = r.jobs; fm.parallel = r.parallel;
      for (const id of Object.keys(fm.jobOpen || {})) if (fm.jobOpen[id] && fm.jobs.some((j) => j.id === id && (ACTIVE.includes(j.state) || !fm.jobFiles[id]))) await loadJobFiles(id);
      if (finished.length && fm.inited) {
        for (const j of finished) if (j.state === "fehler") toast("Fehler: " + j.error); else if (j.state === "fertig") toast(j.op === "copy" ? "Kopieren fertig" : "Verschieben fertig");
        for (const j of finished) if (j.undo) fmUndo(j.undo, `${j.names.length} ${j.names.length === 1 ? "Element" : "Elemente"} ${j.op === "copy" ? "kopiert" : "verschoben"}`);
        settle();
      }
      const now = fm.jobs.filter((j) => ACTIVE.includes(j.state)).length;
      renderTop(); renderXfer();
      fm._jobT = setTimeout(pollJobs, now ? 1000 : 10000);
    } catch (e) { fm._jobT = setTimeout(pollJobs, 15000); }
  }
  // Wohin schreibt der Server gerade? (SSD-Zwischenspeicher oder direkt auf die Platten) – nur solange etwas zum Server läuft
  function writeRoot() {
    const srv = (r) => r && /^(pool|share):/.test(r);
    const dv = (fm.devJobs || []).find((j) => (j.state === "läuft" || j.state === "wartet") && j.up && srv(j.root));
    if (dv) return dv.root;
    const jb = fm.jobs.find((j) => ACTIVE.includes(j.state) && srv(j.dest_root));
    if (jb) return jb.dest_root;
    const up = fm.uploads.find((u) => !u.done && srv(u.root));
    if (up) return up.root;
    return null;
  }
  async function pollWrite() {
    clearTimeout(fm._wsT); fm._wsT = null;
    const r = writeRoot();
    if (!r) { if (fm.ws) { fm.ws = null; renderXfer(); } return; }
    try { fm.ws = await api("fm/writestate?" + q({ root: r })); renderXfer(); } catch (e) { /* egal */ }
    fm._wsT = setTimeout(pollWrite, 5000);
  }
  function kickWrite() { if (!fm._wsT && writeRoot()) pollWrite(); else if (!writeRoot() && fm.ws) { fm.ws = null; } }
  function wsHtml() {
    const w = fm.ws; if (!w || !w.pool) return "";
    const parts = [];
    let warn = false;
    if (w.cache) {
      if (w.direct) { parts.push(`<b>Zwischenspeicher voll</b> – neue Dateien gehen direkt auf die Platten (langsamer)`); warn = true; }
      else parts.push(`SSD-Zwischenspeicher ${w.pct} % belegt · noch ${fmtBytes(w.room)} Platz`);
      if (w.moving) parts.push(`verschiebt gerade auf die Platten${w.moving_total ? ` (${fmtNum(w.moved_files || 0)} von ${fmtNum(w.moving_total)})` : ""}`);
    }
    if (w.disk_pct != null && w.disk_pct >= 90) { parts.push(`Platten zu ${w.disk_pct} % voll${w.disk_pct >= 95 ? " – Schreiben dort langsamer" : ""}`); if (w.disk_pct >= 95) warn = true; }
    else if (!w.cache && w.disk_pct != null) parts.push(`schreibt direkt auf die Platten (${w.disk_pct} % belegt)`);
    return parts.length ? `<div class="fm-ws ${warn ? "warn" : ""}" title="Wohin der Server neue Dateien gerade schreibt">${svg("info", 12)}<span>${parts.join(" · ")}</span></div>` : "";
  }
  async function loadJobFiles(id) {
    try { fm.jobFiles[id] = await api("fm/job_files?" + q({ id, offset: -1, limit: 300 })); } catch (e) { delete fm.jobOpen[id]; }
  }
  function xferSum() {
    const act = fm.jobs.filter((j) => ACTIVE.includes(j.state));
    const list = act.length ? act : [];
    let done = 0, total = 0, speed = 0;
    for (const j of list) { done += j.bytes || 0; total += j.total || 0; speed += j.speed || 0; }
    const up = fm.uploads.filter((u) => !u.done);
    for (const u of up) { done += u.sent; total += u.size; }
    const dv = (fm.devJobs || []).filter((j) => j.state === "läuft" || j.state === "wartet" || j.state === "pausiert");   // Apps: auf/von diesem Gerät
    for (const j of dv) { done += j.bytes || 0; total += j.total || j.bytes || 0; speed += j.state === "pausiert" ? 0 : j.speed || 0; }
    const pct = total ? Math.min(100, Math.round((100 * done) / total)) : (list.length ? 0 : 100);
    const eta = speed && total > done ? (total - done) / speed : null;
    const all = list.concat(dv);
    const paused = all.length && all.every((j) => j.state === "pausiert" || j.state === "wartet") && all.some((j) => j.state === "pausiert");
    return { act: list.length + up.length + dv.length, done, total, pct, speed, eta, paused };
  }
  const fmtEta = (s) => (s == null ? "" : s < 60 ? "noch < 1 min" : s < 3600 ? `noch ${Math.round(s / 60)} min` : `noch ${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`);
  function xferHtml(full) {
    const S = xferSum();
    const min = !full && fm.xferMin;
    const head = `<div class="fm-xh" data-a="xfer-min">${ico("copy", 32)}<div style="flex:1;min-width:0"><b>Übertragungen</b>
        <div class="fm-xs">${S.act ? `<b class="fm-xp">${S.pct} %</b> · ${S.paused ? "pausiert" : fmtEta(S.eta) || "wird berechnet …"}` : "alles erledigt"}</div>
        ${S.act ? `<div class="fm-xs">${fmtBytes(S.done)} von ${fmtBytes(S.total)}${S.speed ? " · " + fmtBytes(S.speed) + "/s" : ""}</div>` : ""}</div>
        ${full ? `<button class="fm-btn round xs" data-a="jobs-close" aria-label="Schließen">${svg("x", 12)}</button>` : `<span class="fm-chev2">${min ? "▴" : "▾"}</span>`}</div>
      ${S.act ? `<div class="fm-bar big"><i style="width:${S.pct}%"></i></div>` : ""}${S.act ? wsHtml() : ""}`;
    if (min) return head;
    const jobs = fm.jobs.slice().sort((a, b) => (ACTIVE.indexOf(a.state) < 0) - (ACTIVE.indexOf(b.state) < 0) || (a.queue_pos || 0) - (b.queue_pos || 0) || a.created - b.created);
    const jobHtml = (j) => {
      const pct = j.total ? Math.round((100 * j.bytes) / j.total) : (j.state === "fertig" ? 100 : 0);
      const open = fm.jobOpen[j.id];
      const col = { "läuft": "", pausiert: "warn", fertig: "ok", fehler: "bad", abgebrochen: "bad", wartet: "wait" }[j.state];
      const st = { "läuft": `${fmtBytes(j.speed || 0)}/s · ${fmtEta(j.speed && j.total ? (j.total - j.bytes) / j.speed : null)}`, pausiert: "pausiert",
        wartet: `wartet${j.wait_reason ? " – " + j.wait_reason : ""}`, fertig: "fertig", fehler: j.error || "Fehler", abgebrochen: "abgebrochen" }[j.state];
      const files = open && fm.jobFiles[j.id] ? fm.jobFiles[j.id] : null;
      return `<div class="fm-job ${col}">
        <div class="fm-jh" data-a="job-tog" data-id="${esc(j.id)}"><span class="fm-chev">${open ? "▾" : "▸"}</span>${ico(j.op === "copy" ? "copy" : "move", 28)}
          <div style="flex:1;min-width:0"><div class="fm-jn notr">${esc(j.names.slice(0, 2).join(", "))}${j.names.length > 2 ? " +" + (j.names.length - 2) : ""}</div>
          <div class="fm-xs notr">${esc(j.src_label || "")} → ${esc(j.dest_label)}</div></div><b>${pct} %</b></div>
        <div class="fm-bar"><i style="width:${pct}%" class="${col}"></i></div>
        <div class="fm-jf"><span class="fm-xs">${esc(st)}${j.total_files ? ` · ${fmtNum(j.files)} von ${fmtNum(j.total_files)} Dateien` : ""}${j.total ? ` · ${fmtBytes(j.bytes)} von ${fmtBytes(j.total)}` : ""}</span>
          <span style="flex:1"></span>
          ${j.state === "wartet" && j.queue_pos > 1 ? `<button class="fm-btn round xs" data-a="job-up" data-id="${esc(j.id)}" title="Nach vorn">${svg("up", 11)}</button>` : ""}
          ${j.state === "läuft" ? `<button class="fm-btn round xs" data-a="job-pause" data-id="${esc(j.id)}" title="Pausieren">${svg("pause", 11)}</button>` : ""}
          ${j.state === "pausiert" ? `<button class="fm-btn round xs" data-a="job-resume" data-id="${esc(j.id)}" title="Fortsetzen">${svg("play", 11)}</button>` : ""}
          ${ACTIVE.includes(j.state) ? `<button class="fm-btn round xs" data-a="job-cancel" data-id="${esc(j.id)}" title="Abbrechen">${svg("x", 11)}</button>` : ""}</div>
        ${open ? `<div class="fm-jfiles">${files ? files.files.map((f) => {
          const fp = f.size ? Math.round((100 * f.done) / f.size) : (f.state === "done" ? 100 : 0);
          const mark = { done: `<span class="fm-mk ok">${svg("check", 10)}</span>`, run: `<span class="fm-mk run"></span>`, err: `<span class="fm-mk bad">!</span>`, skip: `<span class="fm-mk">–</span>` }[f.state] || `<span class="fm-mk"></span>`;
          return `<div class="fm-fr ${f.state}" title="${esc(f.name)}${f.error ? " – " + esc(f.error) : ""}">${mark}<span class="notr">${esc(f.name.split("/").pop())}</span><div class="fm-bar sm"><i style="width:${f.state === "skip" ? 0 : fp}%" class="${f.state === "done" ? "ok" : f.state === "err" ? "bad" : ""}"></i></div></div>`;
        }).join("") + (files.total > files.offset + files.files.length || files.offset ? `<div class="fm-xs" style="padding:4px 8px">Zeige ${fmtNum(files.offset + 1)}–${fmtNum(files.offset + files.files.length)} von ${fmtNum(files.total)}</div>` : "")
          : `<div class="fm-xs" style="padding:6px">Lädt …</div>`}</div>` : ""}
      </div>`;
    };
    const ups = fm.uploads.map((u) => `<div class="fm-job ${u.err ? "bad" : u.done ? "ok" : ""}"><div class="fm-jh">${ico("upl", 28)}<div style="flex:1;min-width:0"><div class="fm-jn notr">${esc(u.name)}</div><div class="fm-xs">${u.err ? "Fehler: " + esc(u.err) : u.done ? "hochgeladen" : `${fmtBytes(u.sent)} von ${fmtBytes(u.size)}`}</div></div>
      <b>${u.size ? Math.round((100 * u.sent) / u.size) : 100} %</b></div><div class="fm-bar"><i style="width:${u.size ? Math.round((100 * u.sent) / u.size) : 100}%" class="${u.err ? "bad" : u.done ? "ok" : ""}"></i></div></div>`).join("");
    const devs = (fm.devJobs || []).map((j) => {
      const pct = j.total ? Math.min(100, Math.round((100 * j.bytes) / j.total)) : (j.state === "fertig" ? 100 : 0);
      const col = { "läuft": "", pausiert: "warn", fertig: "ok", fehler: "bad", abgebrochen: "bad", wartet: "wait" }[j.state] || "";
      const st = { "läuft": `${j.speed ? fmtBytes(j.speed) + "/s · " : ""}${fmtEta(j.speed && j.total ? (j.total - j.bytes) / j.speed : null)}`, pausiert: j.note || "pausiert", wartet: "wartet", fertig: j.note || (j.skipped ? `fertig · ${fmtNum(j.skipped)} schon vorhanden, übersprungen` : "fertig"), fehler: j.error || "Fehler", abgebrochen: "abgebrochen" }[j.state];
      const live = j.state === "läuft" || j.state === "wartet" || j.state === "pausiert";
      return `<div class="fm-job ${col}"><div class="fm-jh">${ico(j.up ? "upl" : "down", 28)}<div style="flex:1;min-width:0"><div class="fm-jn notr">${esc(j.name)}</div><div class="fm-xs notr">${esc(j.from || "Server")} → ${esc(j.dest)}</div></div><b>${j.total ? pct + " %" : fmtBytes(j.bytes)}</b></div>
        <div class="fm-bar"><i style="width:${pct}%" class="${col}"></i></div>
        <div class="fm-jf"><span class="fm-xs" ${j.waiting ? 'style="color:#c98a00"' : ""}>${esc(((j.state === "läuft" || j.state === "pausiert") && j.note) || st || "")}${j.total_files > 1 ? ` · ${fmtNum(j.files)} von ${fmtNum(j.total_files)} Dateien` : ""}${j.total ? ` · ${fmtBytes(j.bytes)} von ${fmtBytes(j.total)}` : ""}</span><span style="flex:1"></span>
        ${j.pausable && (j.state === "läuft" || j.state === "wartet") && !j.waiting ? `<button class="fm-btn round xs" data-a="dev-pause" data-id="${esc(j.id)}" title="Pausieren">${svg("pause", 11)}</button>` : ""}
        ${j.pausable && j.state === "pausiert" && !j.waiting ? `<button class="fm-btn round xs" data-a="dev-resume" data-id="${esc(j.id)}" title="Fortsetzen">${svg("play", 11)}</button>` : ""}
        ${live ? `<button class="fm-btn round xs" data-a="dev-cancel" data-id="${esc(j.id)}" title="Abbrechen">${svg("x", 11)}</button>` : ""}</div></div>`;
    }).join("");
    return head + `
      <div class="row" style="gap:8px;padding:2px"><span class="fm-xs" style="flex:1;color:var(--text)" title="Aufträge, die sich keine Platte teilen, laufen gleichzeitig">Parallel, wenn möglich</span><label class="fm-switch"><input type="checkbox" data-a="xfer-par" ${fm.parallel ? "checked" : ""}><i></i></label></div>
      <div class="fm-jobs-list">${devs + jobs.map(jobHtml).join("") + ups || `<div class="fm-xs" style="padding:8px">Keine Übertragungen.</div>`}</div>
      <div class="fm-xa">${S.act ? `<button class="fm-btn xs" data-a="xfer-pauseall">${svg("pause", 11)} Alle pausieren</button><button class="fm-btn xs" data-a="xfer-resumeall">${svg("play", 11)} Fortsetzen</button>` : ""}
        ${fm.jobs.some((j) => !ACTIVE.includes(j.state)) || fm.uploads.some((u) => u.done) || (fm.devJobs || []).some((j) => !["läuft", "wartet", "pausiert"].includes(j.state)) ? `<button class="fm-btn xs" data-a="xfer-clear">Fertige entfernen</button>` : ""}
        ${window.SOLO ? "" : `<button class="fm-btn xs" data-a="xfer-page">${svg("full", 11)} Große Ansicht</button>`}</div>`;
  }
  function renderXfer() {
    kickWrite();
    renderXferPage();
    const el = $(".fm-xfer", root()); if (!el) return;
    const has = fm.jobs.length || fm.uploads.length || (fm.devJobs || []).length;
    el.hidden = !has;
    el.classList.toggle("min", !!fm.xferMin);
    if (has) { const sc = $(".fm-jobs-list", el); const top = sc ? sc.scrollTop : 0; el.innerHTML = xferHtml(false); const sc2 = $(".fm-jobs-list", el); if (sc2) sc2.scrollTop = top; }
    const sheet = $(".fm-jobs", root()); if (sheet) sheet.innerHTML = xferHtml(true);
    layoutRight();
  }
  // ---- Reiter „Übertragungen“ (nur sichtbar, solange es Übertragungen gibt)
  function renderXferPage() {
    const nav = document.querySelector('nav [data-tab="xfer"]');
    const has = fm.jobs.length || fm.uploads.length || (fm.devJobs || []).length;
    if (nav) nav.hidden = !has && state.tab !== "xfer";
    const sec = $("#tab-xfer"); if (!sec || state.tab !== "xfer") return;
    const ht = document.documentElement.dataset.theme, dark = ht ? ht === "dark" : (fm.theme ? fm.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
    const S = xferSum();
    const cnt = (f) => fm.jobs.filter(f).length;
    const F = { run: (j) => ["läuft", "pausiert"].includes(j.state), wait: (j) => j.state === "wartet", done: (j) => j.state === "fertig", err: (j) => ["fehler", "abgebrochen"].includes(j.state) };
    const filt = fm.pageFilter || "all";
    const jobs = fm.jobs.filter((j) => filt === "all" || F[filt](j)).sort((a, b) => (ACTIVE.indexOf(a.state) < 0) - (ACTIVE.indexOf(b.state) < 0) || (a.queue_pos || 0) - (b.queue_pos || 0) || a.created - b.created);
    const job = (j) => {
      const pct = j.total ? Math.round((100 * j.bytes) / j.total) : (j.state === "fertig" ? 100 : 0);
      const open = fm.jobOpen[j.id];
      const col = { "läuft": "", pausiert: "warn", fertig: "ok", fehler: "bad", abgebrochen: "bad", wartet: "wait" }[j.state];
      const stb = { "läuft": badge2("läuft", "#3d9df3"), pausiert: badge2("pausiert", "#e3a008"), wartet: badge2("wartet" + (j.wait_reason ? " · " + j.wait_reason : ""), "#8e95a3"),
        fertig: badge2("fertig", "#2fb380"), fehler: badge2(j.error || "Fehler", "#e5484d"), abgebrochen: badge2("abgebrochen", "#e5484d") }[j.state];
      const files = open && fm.jobFiles[j.id];
      return `<div class="fm-pjob ${open ? "open" : ""}">
        <div class="fm-pjh" data-a="job-tog" data-id="${esc(j.id)}"><span class="fm-chev">${open ? "▾" : "▸"}</span>${ico(j.op === "copy" ? "copy" : "move", 40)}
          <div style="flex:1;min-width:0"><div class="row" style="gap:8px"><b class="notr">${esc(j.names.slice(0, 3).join(", "))}${j.names.length > 3 ? " +" + (j.names.length - 3) : ""}</b>${stb}</div>
          <div class="fm-xs notr">${j.op === "copy" ? "Kopieren" : "Verschieben"}: ${esc(j.src_label || "")} → ${esc(j.dest_label)}</div></div>
          <div style="text-align:right"><b>${pct} %</b><div class="fm-xs">${j.total_files != null ? `${fmtNum(j.files)} von ${fmtNum(j.total_files)} Dateien` : "wird gezählt …"}${j.total ? ` · ${fmtBytes(j.bytes)} von ${fmtBytes(j.total)}` : ""}</div></div>
          ${j.state === "wartet" && j.queue_pos > 1 ? `<button class="fm-btn round" data-a="job-up" data-id="${esc(j.id)}" title="Nach vorn">${svg("up", 14)}</button>` : ""}
          ${j.state === "läuft" ? `<button class="fm-btn round" data-a="job-pause" data-id="${esc(j.id)}" title="Pausieren">${svg("pause", 14)}</button>` : ""}
          ${j.state === "pausiert" ? `<button class="fm-btn round" data-a="job-resume" data-id="${esc(j.id)}" title="Fortsetzen">${svg("play", 14)}</button>` : ""}
          ${ACTIVE.includes(j.state) ? `<button class="fm-btn round" data-a="job-cancel" data-id="${esc(j.id)}" title="Abbrechen">${svg("x", 14)}</button>` : ""}</div>
        <div class="fm-bar big"><i style="width:${pct}%" class="${col}"></i></div>
        ${j.state === "läuft" ? `<div class="fm-xs">${fmtBytes(j.speed || 0)}/s · ${fmtEta(j.speed && j.total ? (j.total - j.bytes) / j.speed : null)}${j.current ? ` · <span class="notr">${esc(j.current)}</span>` : ""}</div>` : ""}
        ${open ? `<div class="fm-pfiles">${files ? files.files.map((f) => {
          const fp = f.size ? Math.round((100 * f.done) / f.size) : (f.state === "done" ? 100 : 0);
          const mark = { done: `<span class="fm-mk ok">${svg("check", 11)}</span>`, run: `<span class="fm-mk run"></span>`, err: `<span class="fm-mk bad">!</span>`, skip: `<span class="fm-mk">–</span>` }[f.state] || `<span class="fm-mk"></span>`;
          const nm = f.name.split("/").pop();
          const txt = { done: "fertig", run: fp + " %", wait: "wartet", err: f.error || "Fehler", skip: "übersprungen" }[f.state];
          return `<div class="fm-pfr ${f.state}" title="${esc(f.name)}">${mark}${ico(kindOf(nm), 26)}<span class="notr">${esc(f.name)}</span><div class="fm-bar"><i style="width:${f.state === "skip" ? 0 : fp}%" class="${f.state === "done" ? "ok" : f.state === "err" ? "bad" : ""}"></i></div><span class="muted r">${fmtBytes(f.size)}</span><span class="${f.state === "err" ? "" : "muted"}" style="${f.state === "err" ? "color:var(--danger)" : ""}">${esc(txt)}</span></div>`;
        }).join("") + (files.total > files.files.length ? `<div class="fm-xs" style="padding:6px 10px">Zeige ${fmtNum(files.offset + 1)}–${fmtNum(files.offset + files.files.length)} von ${fmtNum(files.total)} Dateien (um die laufende Datei herum)</div>` : "")
          : `<div class="fm-xs" style="padding:8px">Lädt …</div>`}</div>` : ""}
      </div>`;
    };
    const ups = fm.uploads.map((u) => `<div class="fm-pjob"><div class="fm-pjh">${ico("upl", 40)}<div style="flex:1;min-width:0"><b class="notr">${esc(u.name)}</b><div class="fm-xs">Hochladen</div></div>
      <div style="text-align:right"><b>${u.size ? Math.round((100 * u.sent) / u.size) : 100} %</b><div class="fm-xs">${fmtBytes(u.sent)} von ${fmtBytes(u.size)}</div></div></div>
      <div class="fm-bar big"><i style="width:${u.size ? Math.round((100 * u.sent) / u.size) : 100}%" class="${u.err ? "bad" : u.done ? "ok" : ""}"></i></div></div>`).join("");
    const html = `<div class="fm fm-page" data-theme="${dark ? "dark" : "light"}">
      <div class="fm-ptop">
        <div class="fm-seg">${[["all", "Alle", fm.jobs.length], ["run", "Laufend", cnt(F.run)], ["wait", "Wartend", cnt(F.wait)], ["done", "Fertig", cnt(F.done)], ["err", "Fehler", cnt(F.err)]].map(([k, l, n]) =>
          `<button data-a="pfilt" data-v="${k}" class="${filt === k ? "on" : ""}">${l} · ${n}</button>`).join("")}</div>
        <div style="flex:1"></div>
        <span class="muted">${S.act ? `gesamt ${S.pct} % · ${S.paused ? "pausiert" : fmtBytes(S.speed) + "/s · " + (fmtEta(S.eta) || "wird berechnet …")} · ${fmtBytes(S.done)} von ${fmtBytes(S.total)}` : "Alles erledigt"}</span>
        ${S.act ? `<button class="fm-btn" data-a="xfer-pauseall">${svg("pause", 13)} Alle pausieren</button><button class="fm-btn" data-a="xfer-resumeall">${svg("play", 13)} Fortsetzen</button>` : ""}
        <button class="fm-btn" data-a="xfer-clear">Fertige entfernen</button>
      </div>
      ${S.act ? `<div class="fm-bar big"><i style="width:${S.pct}%"></i></div>` : ""}
      <div class="fm-opt">${ico("list", 36)}<div style="flex:1"><b>Parallel ausführen, wenn möglich</b>
        <div class="fm-xs" style="white-space:normal">Aufträge zwischen verschiedenen Platten laufen gleichzeitig. Teilen sie sich eine Platte, warten sie – sonst würden sich beide gegenseitig bremsen. Aus: ein Auftrag nach dem anderen.</div></div>
        <label class="fm-switch"><input type="checkbox" data-a="xfer-par" ${fm.parallel ? "checked" : ""}><i></i></label></div>
      ${jobs.map(job).join("") + (filt === "all" ? ups : "") || `<div class="fm-empty">Keine Übertragungen.</div>`}
      </div>`;
    if (sec._html !== html) { const y = window.scrollY; const sc = [...sec.querySelectorAll(".fm-pfiles")].map((x) => x.scrollTop); sec._html = html; sec.innerHTML = html; [...sec.querySelectorAll(".fm-pfiles")].forEach((x, i) => { x.scrollTop = sc[i] || 0; }); window.scrollTo(0, y); }
  }
  const badge2 = (t, c) => `<span style="display:inline-flex;align-items:center;height:22px;padding:0 10px;border-radius:11px;background:${c}2e;color:${c};font-size:12px;font-weight:500;white-space:nowrap;max-width:320px;overflow:hidden;text-overflow:ellipsis">${esc(t)}</span>`;
  function kindOf(n) {
    const e = ext(n);
    if (["jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "tif", "tiff"].includes(e)) return "image";
    if (["mp4", "m4v", "mov", "mkv", "webm", "avi"].includes(e)) return "video";
    if (["mp3", "m4a", "flac", "wav", "ogg", "opus", "aac"].includes(e)) return "audio";
    if (e === "pdf") return "pdf"; if (["zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz"].includes(e)) return "archive";
    return "doc";
  }
  function layoutRight() {
    const r = $(".fm-right", root()); if (!r) return;
    const has = fm.jobs.length || fm.uploads.length || (fm.devJobs || []).length;
    r.hidden = mobile() || (!fm.info && !has);
    const sp = $('.fm-split[data-split="right"]', root()); if (sp) sp.hidden = r.hidden;
    const ss = $('.fm-split[data-split="side"]', root()); if (ss) ss.hidden = mobile();
  }
  function toggleJobs() {
    if (!mobile()) { fm.xferMin = false; LS.set("xferMin", false); renderXfer(); return; }
    let el = $(".fm-jobs", root());
    if (el) { el.remove(); return; }
    el = document.createElement("div"); el.className = "fm-jobs";
    root().appendChild(el); el.innerHTML = xferHtml(true);
  }

  // ------------------------------------------------------------ Kontextmenü
  function menu(x, y, entries) {
    const el = $(".fm-menu", root());
    let quick = "";
    if (document.documentElement.dataset.look === "windows") {   // wie Windows 11: Ausschneiden, Kopieren, Umbenennen, Teilen, Löschen oben als Symbolreihe
      const QK = [["cut", WINNATIVE() ? "cut" : "move"], ["copy", "copy"], ["rename", "ren"], ["share", WINNATIVE() ? "share" : "link"], ["del", "trash"]];
      const got = QK.map(([k, ic]) => [entries.find((e) => Array.isArray(e) && e[0] === k), ic]).filter(([e]) => e);
      if (got.length >= 2) {
        quick = `<div class="fm-mquick">${got.map(([e, ic]) => `<button data-m="${e[0]}" title="${esc(e[2])}" ${e[3] ? "disabled" : ""}>${svg(ic, 16)}</button>`).join("")}</div>`;
        entries = entries.filter((e) => !got.some(([g]) => g === e));
        entries = entries.filter((e, k, a) => !(e === "-" && (k === 0 || a[k - 1] === "-" || k === a.length - 1)));
      }
    }
    el.innerHTML = quick + entries.map((e) => e === "-" ? `<hr>` : `<button data-m="${e[0]}" ${e[3] ? "disabled" : ""}>${svg(e[1], 14)}<span>${e[2]}</span></button>`).join("");
    el.hidden = false;
    const z = fm.zoom / 100;
    const r = root().getBoundingClientRect();
    let left = (x - r.left) / z, top = (y - r.top) / z;
    el.style.left = left + "px"; el.style.top = top + "px";
    requestAnimationFrame(() => {
      const w = el.offsetWidth, h = el.offsetHeight, W = r.width / z, H = r.height / z;
      if (left + w > W) left = Math.max(4, W - w - 4); if (top + h > H) top = Math.max(4, H - h - 4);
      el.style.left = left + "px"; el.style.top = top + "px";
    });
    return new Promise((res) => { fm.menu = res; });
  }
  // Ansichts-Menü wie bei Arke: Layout als Kacheln, Dichte, Schalter – bleibt beim Umschalten offen
  function viewPop(anchor, i) {
    const t = tab(i); const el = $(".fm-menu", root());
    const L = [["details", "list", "Details"], ["list", "menu", "Liste"], ["tiles", "two", "Symbole"], ["cols", "cols", "Spalten"], ["photos", "gallery", "Fotos"], ["media", "play", "Medien"]];
    const sw = (k, on, l, kbd) => `<button class="fm-vptog" data-vp="${k}"><span>${l}</span>${kbd ? `<kbd>${kbd}</kbd>` : ""}<i class="fm-sw ${on ? "on" : ""}"></i></button>`;
    const dens = LS.get("density", "normal");
    el.innerHTML = `<div class="fm-vpop"><div class="fm-vph">Ansicht</div>
      <div class="fm-vgrid">${L.map(([k, ic, l]) => `<button data-vp="v:${k}" class="${t.view === k ? "on" : ""}">${svg(ic, 16)}<span>${l}</span></button>`).join("")}</div>
      ${["details", "list", "cols", "tiles", "photos"].includes(t.view) ? `<div class="fm-vph">Dichte</div><div class="fm-vpseg">${[["compact", "Kompakt"], ["normal", "Normal"], ["large", "Groß"]].map(([k, l]) => `<button data-vp="d:${k}" class="${dens === k ? "on" : ""}">${l}</button>`).join("")}</div>` : ""}
      ${["tiles", "photos"].includes(t.view) ? `<div class="fm-vph" style="display:flex">${t.view === "tiles" ? "Symbolgröße" : "Bildgröße"}<span style="margin-left:auto">${LS.get("tileSize", 120)} px</span></div><input type="range" class="fm-vprange" data-vp="ts" min="72" max="320" step="8" value="${LS.get("tileSize", 120)}">` : ""}
      <hr>
      ${sw("checks", LS.get("checksAlways", false), "Markierfelder immer zeigen")}
      ${sw("hid", LS.get("hidden", false), "Ausgeblendete Elemente", "Strg+H")}
      ${sw("ext", LS.get("showExt", true), "Dateiendungen anzeigen")}
      ${sw("loc", !LS.get("locOff", false), "Status (Server/Cloud)")}
      ${sw("tabsSide", !!LS.get("tabsSide", false), "Registerkarten links")}
      ${t.view === "details" ? `<hr><button class="fm-vptog" data-vp="cols"><span>Spalten auswählen …</span></button>` : ""}</div>`;
    el.hidden = false; el.classList.add("vp");
    const z = fm.zoom / 100, R0 = root().getBoundingClientRect(), r = anchor.getBoundingClientRect();
    let left = (r.left - R0.left) / z, top = (r.bottom + 4 - R0.top) / z;
    el.style.left = left + "px"; el.style.top = top + "px";
    requestAnimationFrame(() => { const W = R0.width / z; if (left + el.offsetWidth > W) left = Math.max(4, W - el.offsetWidth - 4); el.style.left = left + "px"; });
    fm.menu = () => el.classList.remove("vp"); fm._vp = { anchor, i };
  }
  async function viewPopAct(k, i) {
    const t = tab(i);
    if (k.startsWith("v:")) { t.view = k.slice(2); t.sel.clear(); renderActbar(); if (!["photos", "media"].includes(t.view)) LS.set("view", t.view); t.media = null; renderPane(i); await load(i, true); saveLast(); renderPane(i); }
    else if (k.startsWith("d:")) { LS.set("density", k.slice(2)); applyDensity(); }
    else if (k === "checks") { LS.set("checksAlways", !LS.get("checksAlways", false)); applyDensity(); }
    else if (k === "hid") { LS.set("hidden", !LS.get("hidden", false)); reloadAll(); }
    else if (k === "ext") { LS.set("showExt", !LS.get("showExt", true)); renderAll(); }
    else if (k === "loc") { LS.set("locOff", !LS.get("locOff", false)); renderAll(); }
    else if (k === "tabsSide") { LS.set("tabsSide", !LS.get("tabsSide", false)); renderAll(); }
    else if (k === "cols") { const r = fm._vp.anchor.getBoundingClientRect(); closeMenu(); colMenu({ clientX: r.left, clientY: r.bottom + 4 }); return; }
    const a = $(`.fm-pane[data-pane="${i}"] [data-a=viewmenu], .fm-top [data-a=viewmenu]`, root()) || fm._vp.anchor;
    viewPop(a, i);
  }
  function applyDensity() {
    const el = root(); if (!el) return;
    el.dataset.density = LS.get("density", "normal");
    el.classList.toggle("checks", !!LS.get("checksAlways", false));
    el.style.setProperty("--tile", LS.get("tileSize", 120) + "px");
    el.classList.toggle("ts", LS.get("tileSize", null) != null);
  }
  function closeMenu(v) { const el = $(".fm-menu", root()); if (el) el.hidden = true; if (fm.menu) { const f = fm.menu; fm.menu = null; f(v || null); } }
  async function itemMenu(e, i, rel) {
    const t = tab(i);
    if (rel && !t.sel.has(rel)) { t.sel = new Set([rel]); t.anchor = rel; updateSel(i); }
    const s = selItems(t); const w = t.writable && !fm.readOnly;
    const one = s.length === 1 ? s[0] : null;
    const isFav = fm.favs.some((f) => f.root === t.root && f.path === (one && one.dir ? one.rel : t.path));
    const un = window.undoPeek && window.undoPeek();
    const undoEnt = un ? [["undo", "undo", `Rückgängig: ${esc(un)} (Strg+Z)`], "-"] : [];
    const ent = rel ? [...undoEnt,
      ["open", "play", "Öffnen", !one], ...(HOST && window.rpAndroid ? [["winopen", "external", "In anderer App öffnen", !(one && !one.dir)], ["ashare", "ashare", "Teilen über Android …", !s.some((x) => !x.dir)]]
        : HOST ? [["winopen", "external", window.rpLinux ? "Mit Programm öffnen" : "In Windows-Programm öffnen", !(one && !one.dir)], ...(window.rpLinux ? [] : [["winshow", "folder", "Im Windows-Explorer zeigen", !one]])] : []), ["edit", "edit", "Bearbeiten", !(one && !one.dir && window.fmIsText && window.fmIsText(one.name))], ["tab", "folder", "In neuem Tab öffnen", !(one && one.dir)],
      ...(window.rpAndroid ? [] : HOST ? [["xwin", "winfull", "In neuem Fenster öffnen", !s.length]] : [["xtab", "external", "In neuem Browser-Tab öffnen", !s.length], ["xwin", "winfull", "In neuem Fenster öffnen", !s.length]]), "-",
      ["dl", "down", s.length > 1 || (one && one.dir) ? "Als ZIP herunterladen" : "Herunterladen"],
      ["copy", "copy", "Kopieren (Strg+C)"], ["cut", "move", "Ausschneiden (Strg+X)", !w],
      ["copyto", "copy", fm.split > 1 ? "In anderen Bereich kopieren" : "Kopieren nach …"], ["moveto", "move", fm.split > 1 ? "In anderen Bereich verschieben" : "Verschieben nach …", !w], "-",
      ["rename", "ren", "Umbenennen (F2)", !(one && w)], ["share", "link", "Link teilen …", !(one && canShare(t.root))],
      ...(t.root === "paperless" ? [["plreread", "repeat", "Neu einlesen …", !s.some((x) => x.doc)]] : []),
      ["zip", "archive", "Packen (ZIP / 7z) …", !(s.length && w)], ...(one && ARCH.test(one.name) ? [["unzip:here", "unzip", "Hier entpacken", !w],
        ["unzip:folder", "unzip", `Entpacken nach „${archStem(one.name)}/“`, !w], ["unzip:to", "unzip", "Entpacken nach …"]] : []),
      ...(t.mirror ? ["-", ["m-fetch", "down", "Auf den Server holen", !s.some((x) => x.online)],
        ["m-online", "cloud", "Nur online (Platz auf dem Server freigeben)", !(w && s.some((x) => !x.online))],
        ["m-pin", "check", s.length && s.every((x) => x.loc && x.loc.s === "pin") ? "Nicht mehr immer auf dem Server behalten" : "Immer auf dem Server behalten", !s.some((x) => !x.online)],
        ["m-sync", "repeat", "Jetzt abgleichen"]] : []),
      ...(HOST && window.rpAndroid && !t.root.startsWith("local:") ? ["-", ["d-on", "down", "Offline verfügbar machen (auf dieses Gerät)", !s.some((x) => !x.online && !x.dev)],
        ["d-off", "cloud", "Nicht mehr offline (Platz freigeben)", !s.some((x) => x.dev)]] : []),
      ...(HOST && !window.rpAndroid && !t.root.startsWith("local:") ? ["-", ["d-on", "down", "Auf diesem PC offline verfügbar machen", !s.some((x) => !x.online && !x.dev)],
        ["d-pin", "check", "Immer auf diesem PC behalten", !s.some((x) => !x.online && x.dev !== "pinned")],
        ["d-off", "cloud", "Platz auf diesem PC freigeben", !s.some((x) => x.dev)]] : []),
      ...(t.root.startsWith("pool:") && !fm.limited ? [["m-setup", "cloud", t.mirror ? "Ordner-Spiegelung …" : "Mit Cloud spiegeln …", !(one && one.dir) && !t.mirror]] : []), "-",
      ["fav", "star", isFav ? "Von Favoriten lösen" : "An Favoriten anheften", !(one && one.dir)], ...(one && one.dir ? [["ftype", "folder", "Ordnertyp …"]] : []), ["info", "info", "Eigenschaften"],
      ...(termOk() && one && one.dir ? [["term", "term", "Terminal hier öffnen"]] : []), "-",
      ["del", "trash", "Löschen (Entf)", !w],
    ] : [...undoEnt,
      ["paste", "copy", "Einfügen (Strg+V)", !(fm.clip && w)], ["mkdir", "plus", "Neuer Ordner", !w], ["newfile", "filep", "Neue Datei", !w], ["upload", "upl", "Hochladen …", !w], "-",
      ["fav", "star", isFav ? "Von Favoriten lösen" : "Diesen Ordner an Favoriten anheften"], ...(t.path ? [["ftype", "folder", "Ordnertyp dieses Ordners …"]] : []), ["all", "list", "Alles auswählen (Strg+A)"], ["refresh", "repeat", "Aktualisieren"], ["info", "info", "Eigenschaften"],
      ...(termOk() ? ["-", ["term", "term", "Terminal hier öffnen"]] : []),
    ];
    const v = await menu(e.clientX, e.clientY, ent);
    if (!v) return;
    return runAct(i, v, rel);
  }
  async function runAct(i, v, rel = null) {
    const t = tab(i); const s = selItems(t); const w = t.writable && !fm.readOnly;
    const one = s.length === 1 ? s[0] : null;
    if (v === "undo") return window.undoLast && window.undoLast();
    if (v === "plreread") return plReread(s.filter((x) => x.doc).map((x) => x.doc));
    if (v === "xtab" || v === "xwin") return openExtern(specFor(t, s), v === "xwin");
    if (v === "winopen") return hostOpen(t, one, "open");
    if (v === "ftype") return one && one.dir ? pickFolderType(t.root, one.rel, one.name) : pickFolderType(t.root, t.path, base(t.path));
    if (v === "winshow") return hostOpen(t, one, "show");
    if (v === "tab") { pane(i).tabs.push(newTab(t.root, one.rel)); pane(i).cur = pane(i).tabs.length - 1; await load(i); saveLast(); return renderAll(); }
    if (v === "copy" || v === "cut") { fm.clip = { op: v === "copy" ? "copy" : "move", root: t.root, items: withSubs(t, s).map((x) => ({ root: t.root, path: x.rel })) }; toast(v === "copy" ? "Kopiert – mit Strg+V einfügen" : "Ausgeschnitten – mit Strg+V einfügen"); return renderAll(); }
    if (v === "paste") return paste(i);
    if (v === "mkdir") return mkdir(i);
    if (v === "newfile") return newFile(i);
    if (v === "edit") return window.fmEditorOpen(t.root, one.rel);
    if (v === "term") return window.fmTermOpen(t.root, one && one.dir && rel ? one.rel : t.path);
    if (v === "d-on" || v === "d-pin" || v === "d-off") {
      const host = (window.chrome && window.chrome.webview) || window.rpAndroidHost; if (!host) return;
      const sel = withSubs(t, s).filter((x) => !x.online && (v === "d-off" ? x.dev : true));
      // Android: Videos, die das Handy nicht selbst abspielt – umwandeln lassen oder nur herunterladen?
      let convert = false;
      if (window.rpAndroid && !window.rpAndroid.vlc && v !== "d-off") {
        const vids = sel.filter((x) => !x.dir && x.kind === "video").slice(0, 30);
        let need = 0;
        for (const x of vids) { try { const pl = await api("fm/probe?" + q({ root: t.root, path: x.rel, caps: vcaps() || null })); if (pl.mode && pl.mode !== "direct") need++; } catch (e) { /* egal */ } }
        const dirs = sel.some((x) => x.dir);
        if (need || dirs) {
          const a = await modal(`<h3>Videos fürs Handy umwandeln?</h3>
            <p>${need ? `${need === 1 ? "Ein Video ist" : need + " Videos sind"} in einem Format, das das Handy ohne Verbindung nicht selbst abspielen kann (z. B. MKV, AVI, HEVC).` : "In den Ordnern können Videos sein, die das Handy ohne Verbindung nicht selbst abspielen kann (z. B. MKV, AVI, HEVC)."}</p>
            <p class="muted">Umwandeln: Der Server macht daraus einmal MP4 (höchstens Full HD) – läuft dann überall. Nur herunterladen: das Original, unverändert.</p>
            <div class="fm-mact col"><button class="fm-btn primary" data-r="conv">Umwandeln, damit es abspielbar ist</button><button class="fm-btn" data-r="raw">Nur herunterladen (Original)</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
          if (!a) return;
          convert = a.v === "conv";
        }
      }
      host.postMessage({ cmd: "offline", root: t.root, paths: sel.map((x) => x.rel), on: v !== "d-off", pinned: v === "d-pin", convert,
        items: sel.map((x) => ({ path: x.rel, name: x.name, dir: !!x.dir, size: x.size || 0, mtime: x.mtime || 0 })) });
      toast(v === "d-off" ? (window.rpAndroid ? "Kopie auf diesem Gerät wird entfernt" : "Kopie auf diesem PC wird entfernt") : (window.rpAndroid ? "Wird auf dieses Gerät geladen …" : "Wird auf diesen PC geladen …"));
      return;
    }
    if (v === "m-fetch") return mirAct(i, "mirror/fetch", s.filter((x) => x.online).map((x) => x.rel));
    if (v === "m-online") {
      const n = s.filter((x) => !x.online);
      if (!confirm(`${n.length === 1 ? "„" + n[0].name + "“" : n.length + " Elemente"} nur noch online behalten?\n\nSie werden vom Server entfernt (Platz frei) und bleiben in der Cloud. Plex, Immich und die Suche sehen sie dann nicht mehr. Jederzeit zurückholbar.`)) return;
      return mirAct(i, "mirror/online", n.map((x) => x.rel));
    }
    if (v === "m-pin") return mirAct(i, s.every((x) => x.loc && x.loc.s === "pin") ? "mirror/unpin" : "mirror/pin", s.filter((x) => !x.online).map((x) => x.rel));
    if (v === "m-sync") return mirAct(i, "mirror/sync", [t.path]);
    if (v === "m-setup") return window.clMirrorDialog && window.clMirrorDialog({ root: t.root, path: t.mirror ? t.mirror.path : (one && one.dir ? one.rel : t.path), id: t.mirror && t.mirror.id });
    if (v === "zip") {
      const def = s.length === 1 ? s[0].name.replace(/\.[^.]+$/, "") : (t.path ? base(t.path) : "Archiv");
      const fmt0 = LS.get("archFmt", "zip");
      const r0 = await modal(`<h3>Packen</h3><input type="text" name="v" value="${esc(def)}" class="notr" aria-label="Name">
        <div class="fm-seg" style="margin:10px 0"><label><input type="radio" name="f" value="zip" ${fmt0 === "zip" ? "checked" : ""}> ZIP</label><label><input type="radio" name="f" value="7z" ${fmt0 === "7z" ? "checked" : ""}> 7z (kleiner)</label></div>
        <input type="password" name="pw" placeholder="Kennwort (optional)" autocomplete="new-password">
        <p class="muted small">ZIP öffnet jeder Rechner ohne Zusatzprogramm, 7z packt kleiner. RAR kann nur entpackt werden – Packen ist dem kostenpflichtigen WinRAR vorbehalten.</p>
        <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">Packen</button></div>`, (box) => { const i = box.querySelector("input"); i.focus(); i.select(); });
      if (!r0 || !r0.form.v.trim()) return;
      const fmt = r0.form.f || "zip"; LS.set("archFmt", fmt);
      toast("Wird gepackt …");
      try { const r = await api("fm/compress", { root: t.root, path: t.path, names: s.map((x) => x.name), name: r0.form.v.trim(), format: fmt, password: r0.form.pw || null }); toast(`${r.name} erstellt (${fmtNum(r.files)} Dateien)`); } catch (e) { toast("Fehler: " + e.message); }
      return settle();
    }
    if (v.startsWith("unzip")) {
      const mode = v.split(":")[1] || "folder";
      let dest = null;
      if (mode === "to") { dest = await pickFolder("Entpacken nach …"); if (!dest) return; }
      toast("Wird entpackt …");
      diag("entpacken", { ort: (t.root || "").split(":")[0], art: (one.name.match(/\.[^.]+$/) || [""])[0], modus: mode });
      let pw = null;
      for (let k = 0; k < 4; k++) {
        try {
          const r = await api("fm/extract", { root: t.root, path: one.rel, password: pw, mode, dest_root: dest && dest.root, dest_path: dest && dest.path });
          if (r.need_password) {
            const r2 = await modal(`<h3>Kennwort nötig</h3><p class="muted">${r.wrong ? "Das Kennwort war falsch. " : ""}„<span class="notr">${esc(one.name)}</span>“ ist verschlüsselt.</p>
              <input type="password" name="pw" autocomplete="off" aria-label="Kennwort">
              <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">Entpacken</button></div>`, (box) => box.querySelector("input").focus());
            if (!r2 || !r2.form.pw) return settle();
            pw = r2.form.pw; toast("Wird entpackt …"); continue;
          }
          toast(mode === "folder" ? `Entpackt nach „${r.folder}“` : `${fmtNum(r.entries)} Dateien entpackt nach „${r.folder}“`);
          if (dest) for (let j = 0; j < fm.split; j++) { const o = tab(j); if (o.root === dest.root && o.path === dest.path) load(j, true).then(() => renderPane(j)); }
          break;
        } catch (e) { diag("entpacken fehler", { ort: (t.root || "").split(":")[0], art: (one.name.match(/\.[^.]+$/) || [""])[0], modus: mode, fehler: e.message }); toast("Fehler: " + e.message); break; }
      }
      return settle();
    }
    if (v === "upload") return $(".fm-upl-input", root()).click();
    if (v === "all") { selectAll(i); return; }
    if (v === "refresh") return reloadAll();
    if (v === "layout") return layoutStart();
    if (v === "info") { fm.info = true; LS.set("info", true); renderAll(); return loadInfo(); }
    if (v === "fav") {
      const path = one && one.dir ? one.rel : t.path; const k = t.root + "|" + path;
      if (fm.favs.some((f) => f.root + "|" + f.path === k)) fm.favs = fm.favs.filter((f) => f.root + "|" + f.path !== k);
      else fm.favs.push({ root: t.root, path, name: path ? base(path) : rootOf(t.root).name });
      LS.set("favs", fm.favs); return renderSide();
    }
    return doAction(v, i);
  }
  async function pickFolderType(rootId, path, name) {
    const cur = (fm.ftypes || LS.get("ftypes", {}))[ftKey(rootId, path)] || "auto";
    const auto = (() => { for (const [k, v] of Object.entries(FT)) if (v.re && v.re.test(name || base(path))) return v.n; return "Allgemein"; })();
    const opts = [["auto", "Automatisch (" + auto + ")", null, null]].concat(Object.entries(FT).map(([k, v]) => [k, v.n, v.g, v.c]));
    const r = await modal(`<h3>Ordnertyp für „${esc(name || base(path))}“</h3>
      <div class="fm-xs" style="margin:-4px 0 6px">Bestimmt das Symbol – bei Bildern und Videos öffnet der Ordner gleich als Kacheln.</div>
      <div class="fm-ftgrid">${opts.map(([k, n, g, c]) => `<label class="fm-ftopt ${cur === k ? "on" : ""}"><input type="radio" name="ft" value="${k}" ${cur === k ? "checked" : ""}>
        <span class="fm-fwrap" style="width:28px;height:28px">${ico("folder", 28)}${g ? `<i class="fm-fbadge" style="--b:${c};width:16px;height:16px">${svgPlain(g, 11)}</i>` : ""}</span><span>${esc(n)}</span></label>`).join("")}</div>
      <div class="fm-mact"><button class="fm-btn" data-r="cancel">Abbrechen</button><button class="fm-btn primary" data-r="ok">Übernehmen</button></div>`, (box) => {
      box.querySelectorAll(".fm-ftopt input").forEach((i) => i.addEventListener("change", () => box.querySelectorAll(".fm-ftopt").forEach((l) => l.classList.toggle("on", l.contains(box.querySelector(".fm-ftopt input:checked"))))));
    });
    if (!r || !r.form || !r.form.ft) return;
    ftSet(rootId, path, r.form.ft);
    renderAll();
  }

  // Rechtsklick im Ordnerbaum
  async function treeMenu(e, rootId, path) {
    const r = rootOf(rootId); const w = r.writable && !fm.readOnly;
    const k = rootId + "|" + path; const isFav = fm.favs.some((f) => f.root + "|" + f.path === k);
    const name = path ? base(path) : r.name;
    const v = await menu(e.clientX, e.clientY, [
      ["open", "folder", "Öffnen"], ["tab", "folder", "In neuem Tab öffnen"], ["other", "two", "Im anderen Bereich öffnen", fm.split < 2 || mobile()], "-",
      ["paste", "copy", "Hier einfügen (Strg+V)", !(fm.clip && w)], ["mkdir", "plus", "Neuer Ordner hier", !w], ["upload", "upl", "Hierher hochladen …", !w], "-",
      ["fav", "star", isFav ? "Von Favoriten lösen" : "An Favoriten anheften"],
      ...(isFav ? [["favup", "up", "Favorit nach oben", fm.favs.findIndex((f) => f.root + "|" + f.path === k) <= 0], ["favdown", "down", "Favorit nach unten", fm.favs.findIndex((f) => f.root + "|" + f.path === k) >= fm.favs.length - 1]] : []),
      ...(path ? [["ftype", "folder", "Ordnertyp: " + (FT[ftGet(rootId, path, name)] || { n: "Allgemein" }).n + " …"]] : []),
      ["share", "link", "Link teilen …", !canShare(rootId)],
      ["rename", "ren", "Umbenennen", !(path && w)], ["info", "info", "Eigenschaften"], ...(termOk() ? [["term", "term", "Terminal hier öffnen"]] : []),
      "-", ["del", "trash", "Löschen", !(path && w)],
    ]);
    if (!v) return;
    const i = fm.active;
    if (v === "open") return go(rootId, path, i);
    if (v === "term") return window.fmTermOpen(rootId, path);
    if (v === "other") return go(rootId, path, (i + 1) % fm.split);
    if (v === "tab") { pane(i).tabs.push(newTab(rootId, path)); pane(i).cur = pane(i).tabs.length - 1; await load(i); saveLast(); return renderAll(); }
    if (v === "fav") {
      if (isFav) fm.favs = fm.favs.filter((f) => f.root + "|" + f.path !== k); else fm.favs.push({ root: rootId, path, name });
      LS.set("favs", fm.favs); return renderSide();
    }
    if (v === "favup" || v === "favdown") {
      const from = fm.favs.findIndex((f) => f.root + "|" + f.path === k), to = from + (v === "favup" ? -1 : 1);
      if (from >= 0 && to >= 0 && to < fm.favs.length) { const [x] = fm.favs.splice(from, 1); fm.favs.splice(to, 0, x); LS.set("favs", fm.favs); renderSide(); }
      return;
    }
    if (v === "ftype") return pickFolderType(rootId, path, name);
    if (v === "paste") { if (fm.clip) await transfer(fm.clip.op, fm.clip.items, { root: rootId, path }); if (fm.clip && fm.clip.op === "move") { fm.clip = null; renderAll(); } return; }
    if (v === "mkdir") {
      const n = await askText("Neuer Ordner", "Neuer Ordner", "Anlegen"); if (!n) return;
      try { await api("fm/mkdir", { root: rootId, path, name: n }); fm.treeOpen.add(k); } catch (err) { return toast("Fehler: " + err.message); }
      return settle();
    }
    if (v === "upload") { await go(rootId, path, i); const inp = $(".fm-upl-input", root()); inp.dataset.pane = i; return inp.click(); }
    // Die übrigen Aktionen wirken auf den Ordner: dazu den übergeordneten Ordner öffnen und ihn markieren
    await go(rootId, parent(path), i);
    const t = tab(i);
    if (path) { t.sel = new Set([path]); t.anchor = path; updateSel(i); }
    if (v === "info") { fm.info = true; LS.set("info", true); renderAll(); return loadInfo(); }
    if (v === "share" && !path) {
      try { if (!lnk.data) lnk.data = await api("links"); if (!sh.st) sh.st = await api("smb/status").catch(() => null); window.linkDialog(null, null, { pool: rootId.slice(5), path: "", share: null, name: r.name }); } catch (err) { toast("Fehler: " + err.message); }
      return;
    }
    return doAction(v, i);
  }
  async function paste(i = fm.active) {
    if (!fm.clip) return;
    const t = tab(i);
    await transfer(fm.clip.op, fm.clip.items, { root: t.root, path: t.path });
    if (fm.clip && fm.clip.op === "copy") return;
    fm.clip = null; renderAll();
  }
  function selectAll(i = fm.active) { const t = tab(i); t.sel = new Set(filesOf(t).map((x) => x.rel)); updateSel(i); }
  async function sortMenu(e, i) {
    const t = tab(i);
    if (t.view === "photos") {
      const ord = LS.get("photoSort", "new"), by = LS.get(pgKey(t), pgDef(t));
      const mk = (k, l, cur, pre) => [pre + k, cur === k ? "check" : "list", l];
      const v = await menu(e.clientX, e.clientY, [mk("new", "Neueste zuerst", ord, "s:"), mk("old", "Älteste zuerst", ord, "s:"), mk("name", "Name", ord, "s:"), "-",
        mk("none", "Nicht gruppieren", by, "g:"), mk("day", "Nach Tag", by, "g:"), mk("month", "Nach Monat", by, "g:"), mk("year", "Nach Jahr", by, "g:"), mk("folder", "Nach Ordner", by, "g:")]);
      if (!v) return;
      LS.set(v.startsWith("s:") ? "photoSort" : pgKey(t), v.slice(2)); renderPane(i); return;
    }
    const ent = [["s:name", "list", "Name"], ["s:mtime", "list", "Geändert"], ["s:size", "list", "Größe"], ["s:kind", "list", "Typ"], ["s:ext", "list", "Erweiterung"], "-",
      ["d", t.sort.d > 0 ? "down" : "up", t.sort.d > 0 ? "Absteigend" : "Aufsteigend"], "-",
      ["g:", "x", "Nicht gruppieren"], ["g:kind", "folder", "Gruppieren nach Typ"], ["g:date", "folder", "Gruppieren nach Datum"], ["g:size", "folder", "Gruppieren nach Größe"], ["g:letter", "folder", "Gruppieren nach Anfangsbuchstabe"]]
      .map((x) => (x === "-" ? x : x[0] === "s:" + t.sort.k ? [x[0], t.sort.d > 0 ? "up" : "down", x[2] + (t.sort.d > 0 ? " ▲" : " ▼")]
        : [x[0], x[0] === "g:" + t.group ? "star" : x[1], x[2]]));
    const v = await menu(e.clientX, e.clientY, ent);
    if (!v) return;
    // nochmal auf die aktive Sortierung = Richtung umkehren (wie beim Spaltenkopf)
    if (v.startsWith("s:")) t.sort = { k: v.slice(2), d: v.slice(2) === t.sort.k ? -t.sort.d : 1 };
    else if (v === "d") t.sort = { k: t.sort.k, d: -t.sort.d };
    else t.group = v.slice(2);
    LS.set("sort", t.sort); LS.set("group", t.group);
    renderPane(i);
  }
  // Spaltenauswahl wie im Explorer (Zahnrad oder Rechtsklick auf den Spaltenkopf)
  async function colMenu(e) {
    const ent = [];
    for (const [title, ks] of COL_GROUPS) {
      if (ent.length) ent.push("-");
      ent.push(["", "blank", `<b class="fm-mhead">${title}</b>`, true]);
      for (const k of ks) ent.push([k, (k === "loc" ? !LS.get("locOff", false) : fm.cols.includes(k)) ? "check" : "blank", k === "loc" ? "Status (Server/Cloud)" : COLS[k]]);
    }
    ent.push("-", ["ext", LS.get("showExt", true) ? "check" : "blank", "Dateiendungen anzeigen"]);
    ent.push("-", ["reset-w", "repeat", "Spaltenbreiten zurücksetzen"], ["reset-c", "repeat", "Standardspalten"]);
    const v = await menu(e.clientX, e.clientY, ent);
    if (!v) return;
    if (v === "reset-w") { fm.colW = {}; LS.set("colw", {}); }
    else if (v === "ext") LS.set("showExt", !LS.get("showExt", true));
    else if (v === "reset-c") { fm.cols = ["mtime", "kind", "size"]; LS.set("locOff", false); }
    else if (v === "loc") { LS.set("locOff", !LS.get("locOff", false)); fm.cols = fm.cols.filter((c) => c !== "loc"); }
    else fm.cols = fm.cols.includes(v) ? fm.cols.filter((c) => c !== v) : fm.cols.concat([v]);
    LS.set("cols", fm.cols); renderAll();
    if ([...META_MEDIA, ...META_POOL].includes(v)) for (let i = 0; i < fm.split; i++) loadMeta(i, tab(i));
  }

  // ------------------------------------------------------------ Betrachter / Player
  // Betrachter: „gallery“ = durchblättern (Fotos und Videos, Filmstreifen), „player“ = Medienplayer mit Warteschlange
  const V = { list: [], i: 0, slide: null, shuffle: false, repeat: false, mode: "gallery" };
  function viewer(list, i = 0, opts = {}) {
    V.list = list; V.i = Math.max(0, i); V.shuffle = !!opts.shuffle; clearInterval(V.slide); V.slide = null;
    V.mode = opts.mode || (list[V.i] && list[V.i].kind === "audio" ? "player" : "gallery");
    if (V.shuffle) shuffleRest();
    const el = $(".fm-viewer", root());
    el.hidden = false; el.classList.remove("mini");
    if (!V.hist) { try { history.pushState(Object.assign({}, history.state, { fmViewer: 1 }), ""); V.hist = true; } catch (e) { /* egal */ } }
    showItem(opts.at);
    if (LS.get("vwin", false) && V.mode !== "player") setWin(true);
    if (opts.slide) toggleSlide();
  }
  function shuffleRest() {
    const cur = V.list[V.i]; const rest = V.list.filter((_, k) => k !== V.i);
    for (let k = rest.length - 1; k > 0; k--) { const j = Math.floor(Math.random() * (k + 1)); [rest[k], rest[j]] = [rest[j], rest[k]]; }
    V.list = [cur].concat(rest); V.i = 0;
  }
  function stageHtml(x) {
    if (x.kind === "image" || x.asImage) return `<img class="fm-vimg" src="${thumbUrl(x.root, x.showRaw && x.raw ? x.raw.path : x.path, 1600)}" alt="" draggable="false">`;
    if (x.kind === "video") {
      // MP4/MOV/WebM erst direkt versuchen; alles andere (AVI, MKV, HEVC, AC3 …) wandelt der Server live um bzw. spielt
      // in den Apps VLC – die Bedienleiste ist immer dieselbe
      const poster = vOk(x) ? `<img class="rpp-poster" src="${thumbUrl(x.root, x.path, 1600)}" alt="" onerror="this.remove()">` : "";
      if (x.engine === "?" || x.engine === "vlc") return `<div class="fm-vsw ${x.engine === "vlc" ? "rpp-vlc" : ""}">${poster}<div class="fm-vwait"><span class="fm-spin"></span>Video wird geladen …</div></div>`;
      const direct = !x.stream && (x.direct || /\.(mp4|m4v|mov|webm)$/i.test(x.name));
      if (direct) return `<div class="fm-vsw"><video class="fm-vvid" src="${rawUrl(x.root, x.path)}" ${vOk(x) ? `poster="${thumbUrl(x.root, x.path, 1600)}"` : ""} autoplay playsinline></video></div>`;
      x.stream = true;
      return `<div class="fm-vsw"><video class="fm-vvid" autoplay playsinline></video>${poster}<div class="fm-vwait">Video wird vorbereitet …</div></div>`;
    }
    return `<div class="fm-vaudio">${ico("audio", 120)}<div class="notr fm-vname">${esc(x.name.replace(/\.[^.]+$/, ""))}</div><audio src="${rawUrl(x.root, x.path)}" controls autoplay></audio></div>`;
  }
  // Bilder zoomen: Mausrad (zur Mausposition hin), Ziehen verschiebt, Doppelklick wechselt Einpassen ↔ 100 %,
  // zwei Finger auf dem Handy. Ab etwa doppelter Größe wird das Original statt der Vorschau geladen.
  function imgZoom(img, x) {
    const stage = img.parentElement; if (!stage) return;
    const Z = { s: 1, x: 0, y: 0 };
    const apply = () => {
      img.style.transform = Z.s === 1 ? "" : `translate(${Z.x}px, ${Z.y}px) scale(${Z.s})`;
      img.classList.toggle("zoomed", Z.s > 1);
      const lbl = $(".fm-vzoom", stage.closest(".fm-viewer"));
      if (lbl) { lbl.hidden = Z.s === 1; lbl.textContent = Math.round(Z.s * 100) + " %"; }
      if (Z.s > 1 && V.slide) { clearInterval(V.slide); V.slide = null; const b = $("[data-a=v-slide]", stage.closest(".fm-viewer")); if (b) { b.classList.remove("on"); b.innerHTML = svg("play", 15); } }
      if (Z.s >= 1.8 && !img.dataset.full && !img.dataset.raw && /\.(jpe?g|png|gif|webp|avif|bmp)$/i.test(x.name) && !x.showRaw) {
        img.dataset.full = 1; const hi = new Image();
        hi.onload = () => { if (img.isConnected) img.src = hi.src; };
        hi.src = rawUrl(x.root, x.path);
      }
    };
    const zoomAt = (ns, cx, cy) => {
      ns = Math.max(1, Math.min(16, ns));
      const r = stage.getBoundingClientRect();
      const px = cx - (r.left + r.width / 2), py = cy - (r.top + r.height / 2);   // Punkt relativ zur Mitte
      Z.x = px - (px - Z.x) * (ns / Z.s); Z.y = py - (py - Z.y) * (ns / Z.s); Z.s = ns;
      if (Z.s === 1) { Z.x = 0; Z.y = 0; }
      apply();
    };
    stage.onwheel = (e) => { e.preventDefault(); zoomAt(Z.s * Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), e.clientX, e.clientY); };
    let drag = null, moved = false;
    img.onpointerdown = (e) => {
      if (e.pointerType === "touch") return;
      moved = false; if (Z.s === 1) return;
      drag = { x: e.clientX - Z.x, y: e.clientY - Z.y }; img.setPointerCapture(e.pointerId); e.preventDefault();
    };
    img.onpointermove = (e) => { if (!drag) return; moved = true; Z.x = e.clientX - drag.x; Z.y = e.clientY - drag.y; apply(); };
    img.onpointerup = () => { drag = null; };
    img.ondblclick = (e) => { e.preventDefault(); if (Z.s > 1) zoomAt(1, e.clientX, e.clientY); else zoomAt(Math.max(2, (img.naturalWidth || 1600) / (img.clientWidth || 1)), e.clientX, e.clientY); };
    // zwei Finger
    let pinch = null;
    let sw0 = null;   // Wischen nach links/rechts: nächstes/voriges Bild (nur ungezoomt)
    stage.ontouchstart = (e) => { sw0 = e.touches.length === 1 && Z.s === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now() } : null; if (e.touches.length === 2) { const [a, b] = e.touches; pinch = { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), s: Z.s }; } else if (e.touches.length === 1 && Z.s > 1) { drag = { x: e.touches[0].clientX - Z.x, y: e.touches[0].clientY - Z.y }; } };
    stage.ontouchmove = (e) => {
      if (pinch && e.touches.length === 2) { e.preventDefault(); const [a, b] = e.touches; const d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY); zoomAt(pinch.s * d / pinch.d, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2); }
      else if (drag && e.touches.length === 1 && Z.s > 1) { e.preventDefault(); Z.x = e.touches[0].clientX - drag.x; Z.y = e.touches[0].clientY - drag.y; apply(); }
    };
    stage.ontouchend = (e) => {
      pinch = null; drag = null;
      const t0 = sw0; sw0 = null;
      if (!t0 || Z.s !== 1 || e.touches.length) return;
      const c = e.changedTouches[0]; const dx = c.clientX - t0.x, dy = c.clientY - t0.y;
      if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5 && Date.now() - t0.t < 800) step(dx < 0 ? 1 : -1);
    };
    img._zoomed = () => Z.s > 1;
    img._reset = () => zoomAt(1, 0, 0);
  }
  function cantPlay(el, x) {
    const st = $(".fm-vstage", el); if (!st) return;
    st.innerHTML = `<div class="fm-vfail">${ico(x.kind === "audio" ? "audio" : "video", 80)}<b>Diese Datei kann der Browser nicht abspielen.</b>
      <span class="muted">Sie ist beschädigt oder in einem Format, das der Browser nicht kennt.</span>
      <a class="fm-btn" href="${rawUrl(x.root, x.path, true)}" download>${svg("down", 14)} Herunterladen</a></div>`;
  }
  // laufende Wiedergabe sofort beenden (Netzwerkverbindung und Umwandlung auf dem Server freigeben),
  // sonst blockieren beim schnellen Weiterblättern alte Ströme die neuen
  // Warteschlange bzw. Vorschauleiste: normal sichtbar, bei „Browserfenster füllen“ ausgeblendet –
  // jeweils umschaltbar, die Wahl wird für beide Fälle getrennt gemerkt
  const qShown = () => (V.win ? LS.get("vqWin", false) : LS.get("vqShow", true));
  // Ausgeblendete Leiste: Maus an den Rand → kleiner Knopf zum Wiedereinblenden
  document.addEventListener("mousemove", (e) => {
    const el = document.querySelector(".fm-viewer.noq"); if (!el || el.hidden) return;
    const r = el.getBoundingClientRect();
    el.classList.toggle("edge-r", e.clientX > r.right - 60 && e.clientX <= r.right && e.clientY > r.top && e.clientY < r.bottom);
    el.classList.toggle("edge-b", e.clientY > r.bottom - 70 && e.clientY <= r.bottom && e.clientX > r.left && e.clientX < r.right);
  });
  function applyQ() {
    const el = $(".fm-viewer", root()); if (!el) return;
    el.classList.toggle("noq", !qShown());
    el.classList.toggle("hasstrip", !!$(".fm-vstrip", el));
    const b = $("[data-a=v-q]", el); if (b) b.classList.toggle("on", qShown());
  }
  // Vollbild im Fenster (Windows-App): nur noch Bild/Video und dessen Bedienung; oben hinfahren blendet die Leiste ein
  function setImmersive(on) {
    const v = $(".fm-viewer", root()); if (!v) return;
    if (window.rpAndroid && window.rpNative && v.classList.contains("immersive") !== !!on) window.rpNative("fullscreen", { on: !!on }).catch(() => {});   // Statusleiste aus/an
    v.classList.toggle("immersive", !!on);
    document.documentElement.classList.toggle("fm-immersive", !!on);
    if (on && !V.win) { setWin(true); V._immWin = true; } else if (!on && V._immWin) { setWin(false); V._immWin = false; }
    const b = $("[data-a=v-full]", v); if (b) b.classList.toggle("on", !!on);
  }
  window.fmSetImmersive = setImmersive;
  function toggleQ() { if (V.win) LS.set("vqWin", !LS.get("vqWin", false)); else LS.set("vqShow", !LS.get("vqShow", true)); applyQ(); }
  function stopMedia() {
    const t0 = performance.now(), hadVideo = !!(V.vlc || $(".fm-viewer video", root()));
    setTimeout(() => { const d = performance.now() - t0; if (hadVideo) diag("video schließen", d > 300 ? "Oberfläche blockiert " + Math.round(d) + " ms" : ""); }, 0);
    if (V._barClean) { try { V._barClean(); } catch (e) { /* egal */ } V._barClean = null; }
    vlcStop();
    if (V.cleanup) { try { V.cleanup(); } catch (e) { /* egal */ } V.cleanup = null; }
    document.querySelectorAll(".fm-viewer video, .fm-viewer audio").forEach((m) => { try { m.pause(); m.removeAttribute("src"); m.load(); } catch (e) { /* egal */ } });
  }
  function showItem(at) {
    stopMedia();
    const el = $(".fm-viewer", root()); const x = V.list[V.i]; if (!x) return closeViewer();
    const player = V.mode === "player";
    if (x.kind === "video" && !x.asImage && x.engine == null) {
      diagT0 = performance.now(); diag("video öffnen", { name: x.name, ort: x.root.split(":")[0] });
      if (VLCHOST()) { x.engine = "?"; pickEngine(x).then((e) => { diag("technik", { technik: e, plan: x.plan && x.plan.mode }); x.engine = e; if (V.list[V.i] === x && !el.hidden) showItem(at); }); }
      else x.engine = "html";
    }
    const media = x.kind === "video" || x.kind === "audio";
    const strip = !player && V.list.length > 1 ? V.list.slice(Math.max(0, V.i - 15), V.i + 16).map((y) => {
      const k = V.list.indexOf(y);
      return `<button class="fm-vs ${k === V.i ? "on" : ""}" data-a="v-go" data-i="${k}" title="${esc(y.name)}">${y.kind === "image" || y.asImage ? `<img loading="lazy" src="${thumbUrl(y.root, y.path)}" alt="">` : y.kind === "video" ? `${ico("video", 30)}${vOk(y) ? `<img class="fm-vthumb" loading="lazy" src="${thumbUrl(y.root, y.path)}" alt="" onerror="this.remove()">` : ""}<span class="fm-vplay sm">▶</span>` : ico(y.kind, 30)}</button>`;
    }).join("") : "";
    const queue = player ? `<div class="fm-vq"><div class="row spread"><b>Warteschlange · ${V.list.length}</b><span class="row" style="gap:4px;margin:0"><button class="fm-btn xs soft" data-a="v-savepl">Als Playlist speichern</button><button class="fm-btn xs soft" data-a="v-q" title="Warteschlange ausblenden (Q)" aria-label="Warteschlange ausblenden">${svg("chevr", 12)}</button></span></div>
      ${V.list.map((y, k) => `<a class="fm-vqi ${k === V.i ? "on" : ""}" data-a="v-go" data-i="${k}"><span>${k + 1}</span>${y.kind === "video" || y.kind === "image" ? `<span class="fm-mth sm">${ico(y.kind, 22)}${y.kind === "image" || vOk(y) ? `<img class="fm-vthumb" loading="lazy" src="${thumbUrl(y.root, y.path)}" alt="" onerror="this.remove()">` : ""}${y.kind === "video" ? `<span class="fm-vplay xs">▶</span>` : ""}</span>` : ico(y.kind, 22)}<span class="notr">${esc(y.name)}</span></a>`).join("")}</div>` : "";
    el.innerHTML = `
      <div class="fm-vtop"><div class="fm-vtitle"><span class="notr fm-vname">${esc(x.name)}</span><span class="muted fm-vcount">${V.i + 1} / ${V.list.length}</span></div><div class="fm-vgap"></div>
        ${!player && media ? `<button class="fm-btn soft" data-a="v-toplayer" title="Im Medienplayer weiterspielen">${svg("list", 14)} <span class="lbl">Medienplayer</span></button>` : ""}
        ${player ? `<button class="fm-btn soft" data-a="v-togallery" title="Zurück zum Durchblättern">${svg("image", 14)} <span class="lbl">Durchblättern</span></button>` : ""}
        ${!player ? `<button class="fm-btn round ${V.slide ? "on" : ""}" data-a="v-slide" title="Diashow" aria-label="Diashow">${svg(V.slide ? "pause" : "play", 15)}</button>` : ""}
        ${player ? `<button class="fm-btn round ${V.shuffle ? "on" : ""}" data-a="v-shuffle" title="Zufällig" aria-label="Zufällig">${svg("shuffle", 15)}</button><button class="fm-btn round ${V.repeat ? "on" : ""}" data-a="v-repeat" title="Wiederholen" aria-label="Wiederholen">${svg("repeat", 15)}</button>
        <button class="fm-btn round" data-a="v-mini" title="Verkleinern" aria-label="Verkleinern">${svg("mini", 15)}</button>` : ""}
        <a class="fm-btn round" href="${rawUrl(x.root, x.path, true)}" download title="Herunterladen" aria-label="Herunterladen">${svg("down", 15)}</a>
        ${(x.kind === "video" || x.kind === "image" || x.asImage) ? `<button class="fm-btn soft" data-a="v-scale" title="Bildgröße: Einpassen (so groß wie möglich) → Füllen (Rand abschneiden) → Strecken (ganze Fläche, verzerrt) → Original">${svg("winfull", 14)} <span class="lbl">${VSCALE[LS.get("vscale", "fit")]}</span></button>` : ""}
        <span class="fm-vzoom" hidden title="Doppelklick ins Bild: zurück zur Gesamtansicht"></span>
        ${queue || strip ? `<button class="fm-btn round ${qShown() ? "on" : ""}" data-a="v-q" title="${player ? "Warteschlange" : "Vorschauleiste"} ein-/ausblenden (Q)" aria-label="Liste ein-/ausblenden">${svg(player ? "stripr" : "stripb", 15)}</button>` : ""}
        <button class="fm-btn round ${V.win ? "on" : ""}" data-a="v-win" title="Browserfenster füllen (W) – der Rest des Bildschirms bleibt frei" aria-label="Browserfenster füllen">${svg("winfull", 15)}</button>
        <button class="fm-btn round" data-a="v-full" title="Vollbild im Fenster (F)" aria-label="Vollbild im Fenster">${svg("full", 15)}</button>
        <button class="fm-btn round" data-a="v-close" title="Schließen (Esc)" aria-label="Schließen">${svg("x", 15)}</button></div>
      ${x.raw && !player ? `<div class="fm-vraw">${svg("image", 13)} Dazu gibt es auch die RAW-Datei <b class="notr">${esc(x.raw.name)}</b>
        <button class="fm-btn xs" data-a="v-rawshow">${x.showRaw ? "Bild zeigen" : "RAW ansehen"}</button><a class="fm-btn xs" href="${rawUrl(x.root, x.raw.path, true)}" download>${svg("down", 11)} RAW herunterladen</a></div>` : ""}
      <div class="fm-vmain ${player ? "with-q" : ""}">
        <button class="fm-vnav l" data-a="v-prev" aria-label="Vorheriges" ${V.i > 0 || V.repeat ? "" : "disabled"}>‹</button>
        <div class="fm-vstage ${x.kind === "video" || x.kind === "image" || x.asImage ? "vsc-" + LS.get("vscale", "fit") : ""}">${stageHtml(x)}</div>
        <button class="fm-vnav r" data-a="v-next" aria-label="Nächstes" ${V.i < V.list.length - 1 || V.repeat ? "" : "disabled"}>›</button>
        ${queue}
      </div>
      ${strip ? `<div class="fm-vstripw"><button class="fm-qhide b" data-a="v-q" title="Vorschauleiste ausblenden (Q)" aria-label="Vorschauleiste ausblenden">${svg("chevd", 14)}</button><div class="fm-vstrip">${strip}</div></div>` : ""}
      ${queue ? `<button class="fm-qtab r" data-a="v-q" title="Warteschlange einblenden (Q)" aria-label="Warteschlange einblenden">${svg("stripr", 16)}</button>` : ""}
      ${strip ? `<button class="fm-qtab b" data-a="v-q" title="Vorschauleiste einblenden (Q)" aria-label="Vorschauleiste einblenden">${svg("stripb", 16)}</button>` : ""}
      <div class="fm-vminibar"><span class="notr">${esc(x.name)}</span><button class="fm-btn round sm" data-a="v-prev">${svg("prev", 12)}</button><button class="fm-btn round sm" data-a="v-pp">${svg("pause", 12)}</button><button class="fm-btn round sm" data-a="v-next">${svg("next", 12)}</button><button class="fm-btn round sm" data-a="v-max">${svg("up", 12)}</button><button class="fm-btn round sm" data-a="v-close">${svg("x", 12)}</button></div>`;
    applyQ();
    if (x.kind === "video" && !x.asImage && x.engine === "vlc") setupVlc(el, x, at);
    const m = $("video,audio", el);
    if (m) mediaPrefs(m, el);
    if (m && x.kind === "video") { diagMedia(m, x); diag((x.stream ? "browser: über den Server" : "browser: direkt") + (mbase(x.root) ? " (Zwischenserver der App)" : "")); rpBar(el, x, m); m.addEventListener("playing", () => { const p2 = $(".rpp-poster", el); if (p2) p2.hidden = true; }); }
    if (m && x.stream) setupStream(el, m, x, at || 0);
    else if (m) {
      if (x.kind === "video") m.addEventListener("loadedmetadata", () => {
        // Bild fehlt (z. B. HEVC in MP4): auf Umwandlung im Server umschalten
        if (!m.videoWidth && V.list[V.i] === x) { x.stream = true; x.directFailed = true; showItem(m.currentTime || at || 0); }
      }, { once: true });
      if (x.kind === "video") {   // Anzeige „Wird geladen …“ statt leerem Bild; startet es gar nicht, wandelt der Server um
        const st = $(".fm-vstage", el);
        const w = document.createElement("div"); w.className = "fm-vwait fm-vbuf"; w.innerHTML = `<span class="fm-spin"></span>Wird geladen …`;
        if (st) st.appendChild(w);
        const hide = () => { w.hidden = true; }, show = () => { w.hidden = false; w.lastChild.textContent = "Wird gepuffert …"; };
        m.addEventListener("playing", hide); m.addEventListener("pause", hide); m.addEventListener("waiting", show); m.addEventListener("error", hide);
        m.addEventListener("canplay", () => { if (m.paused) hide(); });
        const dog = setTimeout(() => {
          if (V.list[V.i] !== x || x.stream || !m.isConnected) return;
          if (m.readyState < 2 || (m.readyState >= 1 && !m.videoWidth)) { x.stream = true; x.directFailed = true; showItem(m.currentTime || at || 0); }
        }, 15000);
        m.addEventListener("playing", () => clearTimeout(dog), { once: true });
      }
      if (at) m.addEventListener("loadedmetadata", () => { try { m.currentTime = at; } catch (e) { /* egal */ } }, { once: true });
      // Im Durchblättern läuft ein Video einmal; nur im Player oder in der Diashow geht es danach weiter
      m.onended = () => { if (player || V.slide || (x.kind === "video" && LS.get("vnext", false))) step(1, true); };
      m.onerror = () => {
        if (V.list[V.i] !== x) return;
        // Video, das der Browser nicht selbst abspielt (z. B. HEVC): vom Server umwandeln lassen
        if (x.kind === "video" && !x.stream) { x.stream = true; x.directFailed = true; showItem(m.currentTime || at || 0); return; }
        asImageOr(el, x);
      };
    }
    const img = $(".fm-vimg", el);
    if (img) img.onerror = () => {
      if (img.dataset.raw) { img.remove(); cantPlay(el, x); $(".fm-vfail b", el).textContent = "Dieses Bild kann nicht angezeigt werden."; return; }
      img.dataset.raw = 1; img.src = rawUrl(x.root, x.path);
    };
    if (img) imgZoom(img, x);
    const on = $(".fm-vs.on", el); if (on) on.scrollIntoView({ block: "nearest", inline: "center" });
    const qi = $(".fm-vqi.on", el); if (qi) qi.scrollIntoView({ block: "nearest" });
  }
  function curTime() {
    const m = curMedia(); if (!m) return 0;
    const x = V.list[V.i]; const t = (x && x.stream && !m.vlc ? x.off || 0 : 0) + m.currentTime;
    return t > 0.5 ? t : 0;
  }
  // Umgewandeltes Video: eigene Zeitleiste (der Datenstrom hat keine feste Länge), Springen = neu ab Position
  // Stummschaltung und Lautstärke gelten auch für das nächste Video
  function mediaPrefs(m, el) {
    m.muted = !!LS.get("muted", false); m.volume = Math.max(0, Math.min(1, +LS.get("vol", 1)));
    const btn = $("[data-a=vs-mute]", el);
    if (btn) btn.onclick = (e) => { e.stopPropagation(); m.muted = !m.muted; };
    m.addEventListener("volumechange", () => {
      LS.set("muted", m.muted); if (!m.muted && m.volume > 0) LS.set("vol", m.volume);
      if (btn) btn.innerHTML = svg(m.muted ? "mute" : "vol", 13);
    });
  }
  // manche Programme speichern Bilder mit Video-Endung: dann als Bild zeigen, sonst Hinweis
  function asImageOr(el, x, msg) {
    const probe = new Image();
    probe.onload = () => { if (V.list[V.i] !== x) return; x.asImage = true; showItem(); };
    probe.onerror = () => { if (V.list[V.i] !== x) return; cantPlay(el, x); const s2 = msg && $(".fm-vfail .muted", el); if (s2) s2.textContent = msg; };
    probe.src = rawUrl(x.root, x.path);
  }
  // ------------------------------------------------------------ Diagnose (Player)
  // Ereignisse rund ums Abspielen gehen gesammelt an den eigenen Server (bleiben dort, „app_logs“ über die KI-Schnittstelle).
  const DIAG_SRC = window.rpAndroid ? "android-app" : window.rpLinux ? "linux-app" : window.chrome && window.chrome.webview ? "windows-app" : "browser";
  let diagBuf = [], diagT = null, diagT0 = 0;
  function diag(ev, data) {
    const now = new Date(), rel = diagT0 ? " +" + ((performance.now() - diagT0) / 1000).toFixed(2) + "s" : "";
    let line = now.toTimeString().slice(0, 8) + "." + String(now.getMilliseconds()).padStart(3, "0") + rel + " " + ev;
    if (data != null) { try { line += " " + (typeof data === "string" ? data : JSON.stringify(data)); } catch (e) { /* egal */ } }
    diagBuf.push(line); if (diagBuf.length > 400) diagBuf.splice(0, diagBuf.length - 400);
    if (!diagT) diagT = setTimeout(diagFlush, 4000);
  }
  function diagFlush() {
    clearTimeout(diagT); diagT = null;
    if (!diagBuf.length) return;
    const lines = diagBuf.splice(0);
    api("fm/diag", { src: DIAG_SRC, lines: [navigator.userAgent.slice(0, 160) + (window.rpUiBuild ? " ui " + window.rpUiBuild : "")].concat(lines) }).catch(() => {});
  }
  window.rpDiag = diag;
  window.addEventListener("pagehide", diagFlush);
  window.addEventListener("error", (e) => diag("js-fehler", (e.message || "") + " @" + String(e.filename || "").split("/").pop() + ":" + e.lineno));
  window.addEventListener("unhandledrejection", (e) => diag("js-promise", String((e.reason && e.reason.message) || e.reason)));
  // Video-Element: die wichtigsten Ereignisse mit Zeit seit dem Öffnen
  function diagMedia(m, x) {
    let waitAt = 0;
    const on = (ev, f) => m.addEventListener(ev, f);
    on("loadedmetadata", () => diag("metadaten", { w: m.videoWidth, h: m.videoHeight, dauer: Math.round(m.duration || 0) }));
    on("playing", () => { diag("spielt", waitAt ? "nach Puffern " + ((performance.now() - waitAt) / 1000).toFixed(1) + "s" : ""); waitAt = 0; });
    on("waiting", () => { waitAt = performance.now(); diag("puffert", { t: Math.round(m.currentTime) }); });
    on("stalled", () => diag("stockt (keine Daten)", { t: Math.round(m.currentTime) }));
    on("error", () => diag("fehler", { code: m.error && m.error.code, msg: m.error && m.error.message, name: x.name }));
    on("ended", () => diag("ende"));
  }

  // ------------------------------------------------------------ Einheitlicher Player
  // Die Bedienleiste ist auf allen Geräten gleich. Darunter spielt der Browser (Video-Element) – oder in den Apps VLC:
  // Android immer (alles offline, ohne Umwandeln), Windows je nach Einstellung „Video-Unterbau“.
  const PI = {
    play: '<path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none"/>',
    pause: '<rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/>',
    prev: '<path d="M18 6v12L9 12z" fill="currentColor" stroke="none"/><path d="M6 6v12"/>',
    next: '<path d="M6 6v12l9-6z" fill="currentColor" stroke="none"/><path d="M18 6v12"/>',
    vol: '<path d="M4 9v6h4l5 4V5L8 9z" fill="currentColor" stroke="none"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>',
    mute: '<path d="M4 9v6h4l5 4V5L8 9z" fill="currentColor" stroke="none"/><path d="M17 9l5 6M22 9l-5 6"/>',
    cc: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 10.5a2 2 0 1 0 0 3M16.5 10.5a2 2 0 1 0 0 3"/>',
    fs: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    fsx: '<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>',
    pip: '<rect x="3" y="5" width="18" height="14" rx="2"/><rect x="12" y="12" width="7" height="5" rx="1" fill="currentColor" stroke="none"/>',
    more: '<circle cx="12" cy="5" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="19" r="1.6" fill="currentColor"/>',
    ck: '<path d="M5 12l5 5 9-10"/>', rw: '<path d="M11 6L5 12l6 6M19 6l-6 6 6 6"/>', ff: '<path d="M13 6l6 6-6 6M5 6l6 6-6 6"/>',
  };
  const pic = (k, s = 20) => `<svg class="rpp-i" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PI[k]}</svg>`;
  const tfmt = (s) => { s = Math.max(0, Math.floor(s || 0)); const h = Math.floor(s / 3600), mm = Math.floor((s % 3600) / 60), ss = s % 60; return (h ? h + ":" + String(mm).padStart(2, "0") : mm) + ":" + String(ss).padStart(2, "0"); };
  const LANG = { ger: "Deutsch", deu: "Deutsch", de: "Deutsch", eng: "Englisch", en: "Englisch", fre: "Französisch", fra: "Französisch", fr: "Französisch", spa: "Spanisch", es: "Spanisch", ita: "Italienisch", it: "Italienisch", jpn: "Japanisch", ja: "Japanisch", dut: "Niederländisch", nld: "Niederländisch", pol: "Polnisch", tur: "Türkisch", rus: "Russisch", por: "Portugiesisch", kor: "Koreanisch", chi: "Chinesisch", zho: "Chinesisch" };
  const trackName = (t, k, kind) => {
    const l = LANG[(t.lang || "").toLowerCase()] || (t.lang && t.lang !== "und" ? t.lang.toUpperCase() : (kind === "a" ? "Tonspur " : "Untertitel ") + (k + 1));
    const ch = t.ch ? (t.ch >= 6 ? " " + (t.ch - 1) + ".1" : t.ch === 2 ? " Stereo" : t.ch === 1 ? " Mono" : "") : "";
    return { name: l + (t.title && t.title.toLowerCase() !== l.toLowerCase() ? " – " + t.title : "") + (t.forced ? " (erzwungen)" : ""), note: (String(t.codec || "").toUpperCase().replace("SUBRIP", "SRT").replace("HDMV_PGS_SUBTITLE", "PGS") + ch).trim() };
  };
  // VLC-Unterbau: Android-App immer, Windows-App wenn eingeschaltet
  const VLCHOST = () => (window.rpAndroid && window.rpAndroid.vlc ? "android" : window.rpNativePlayer && window.rpNativePlayer.vlc ? "win" : "");
  const vlcCmd = (op, a = {}) => { if (HOST) HOST.postMessage(Object.assign({ cmd: "vlc", op }, a)); };
  class VlcMedia extends EventTarget {
    constructor() {
      super();
      Object.assign(this, { _t: 0, _len: 0, _paused: false, _playing: false, _stamp: performance.now(), _seekAt: 0, _rate: 1, _vol: 1, _muted: false, videoWidth: 0, videoHeight: 0, readyState: 0, ended: false, vlc: true, tracks: { audio: [], sub: [], a: -1, s: -1 } });
      this.buffered = { length: 0, start: () => 0, end: () => 0 };
    }
    _ev(n) { this.dispatchEvent(new Event(n)); }
    get currentTime() { const t = this._playing && !this._paused ? this._t + ((performance.now() - this._stamp) / 1000) * this._rate : this._t; return this._len ? Math.min(t, this._len) : t; }
    set currentTime(v) { this._t = Math.max(0, +v || 0); this._stamp = this._seekAt = performance.now(); vlcCmd("seek", { t: this._t }); this._ev("seeking"); this._ev("timeupdate"); }
    get duration() { return this._len || NaN; }
    get paused() { return this._paused; }
    play() { this._paused = false; this.ended = false; this._stamp = performance.now(); vlcCmd("play"); this._ev("play"); return Promise.resolve(); }
    pause() { this._t = this.currentTime; this._paused = true; vlcCmd("pause"); this._ev("pause"); }
    get playbackRate() { return this._rate; }
    set playbackRate(v) { this._t = this.currentTime; this._stamp = performance.now(); this._rate = v; vlcCmd("rate", { v }); this._ev("ratechange"); }
    get volume() { return this._vol; }
    set volume(v) { this._vol = v; vlcCmd("vol", { v, muted: this._muted }); this._ev("volumechange"); }
    get muted() { return this._muted; }
    set muted(v) { this._muted = !!v; vlcCmd("vol", { v: this._vol, muted: this._muted }); this._ev("volumechange"); }
    _native(o) {
      if (o.ev === "status") {
        const had = this._len;
        if (o.len > 0) this._len = o.len;
        if (performance.now() - this._seekAt > 900) { this._t = o.t || 0; this._stamp = performance.now(); }
        if (o.w && o.h && (o.w !== this.videoWidth || o.h !== this.videoHeight)) { this.videoWidth = o.w; this.videoHeight = o.h; this._ev("resize"); }
        if (!had && this._len) { this.readyState = 4; this._ev("durationchange"); this._ev("loadedmetadata"); }
        const pl = !!o.playing && !o.buffering;
        if (pl && !this._playing) { this._playing = true; this._ev("playing"); }
        else if (!pl && this._playing) { this._playing = false; if (o.buffering) this._ev("waiting"); }
        if (typeof o.paused === "boolean" && o.paused !== this._paused && performance.now() - this._seekAt > 900) { this._paused = o.paused; this._ev(o.paused ? "pause" : "play"); }
        this._ev("timeupdate");
      } else if (o.ev === "tracks") { this.tracks = o; this._ev("tracks"); }
      else if (o.ev === "end") { this.ended = true; this._paused = true; this._playing = false; this._ev("ended"); }
      else if (o.ev === "error") { this.error = { message: o.msg || "" }; this._ev("error"); }
      else if (o.ev === "click" || o.ev === "dblclick") this._ev("v" + o.ev);   // Windows: Klick ins VLC-Bild
    }
  }
  window.__rpVlc = (o) => {
    try {
      o = typeof o === "string" ? JSON.parse(o) : o;
      if (o.ev === "log") { diag("app: " + o.msg); return; }
      if (o.ev === "error") diag("vlc-fehler", o.msg);
      if (V.vlc) V.vlc._native(o);
    } catch (e) { /* egal */ }
  };
  const curMedia = (vw) => V.vlc || $(".fm-vstage video, .fm-vstage audio", vw || root()) || $(".fm-viewer video, .fm-viewer audio", root());
  // Welcher Unterbau? Windows „Automatisch“: Browser, solange er es (ggf. nur umverpackt) kann – VLC, wenn der Server
  // umrechnen müsste oder nicht erreichbar ist. „ffmpeg“: immer Browser/Server, nur ohne Server VLC.
  // Offline-Status einer Datei aus der geladenen Ordneransicht („auf diesem Gerät“)
  function devOf(x) {
    for (let i = 0; i < (fm.split || 1); i++) {
      const t = tab(i); if (!t || t.root !== x.root) continue;
      const it = (t.items || []).find((y) => y.rel === x.path); if (it) return it.dev || null;
    }
    return null;
  }
  async function pickEngine(x) {
    const h = VLCHOST(); if (!h) return "html";
    if (h === "android") return "vlc";
    const mode = LS.get("vengine", "auto");
    if (mode === "vlc") return "vlc";
    // Windows „Automatisch“: Dateien auf dem PC und offline verfügbare Kopien spielt VLC lokal,
    // alles andere kommt wie im Browser vom Server (der bei Bedarf umwandelt)
    if (/\.(mp4|m4v|mov|webm)$/i.test(x.name)) return "html";   // kann der Browser fast immer – sofort, ohne VLC
    if (x.root.startsWith("local:") || (mode === "auto" && devOf(x))) return "vlc";
    if (!x.plan) { try { x.plan = await api("fm/probe?" + q({ root: x.root, path: x.path, caps: vcaps() || null })); } catch (e) { return "vlc"; } }   // Server nicht erreichbar
    return "html";
  }

  // Android: unter der Weboberfläche liegt das VLC-Bild – alles rund um den Player wird durchsichtig gemacht
  function hole(on) {
    if (V._hole) { V._hole.forEach(([n, p, v]) => { n.style[p] = v; }); V._hole = null; }
    document.documentElement.classList.toggle("rpp-hole", !!on);
    if (!on) return;
    const vw = $(".fm-viewer", root()); if (!vw) return;
    V._hole = [];
    for (let n = vw; n && n !== document.documentElement; n = n.parentElement) {
      if (n !== vw) { V._hole.push([n, "background", n.style.background]); n.style.background = "transparent"; }
      const p = n.parentElement; if (!p) break;
      for (const s of p.children) if (s !== n && !/^(SCRIPT|STYLE|LINK)$/.test(s.tagName)) { V._hole.push([s, "visibility", s.style.visibility]); s.style.visibility = "hidden"; }
    }
  }
  function vlcStop() { if (V.vlc) { vlcCmd("stop"); V.vlc = null; } if (V._hole) hole(false); }
  function playerMenuHtml(m, x, narrow) {
    const sec = (h, items) => (items.length ? `<h4>${h}</h4><div class="rpp-ch">${items.join("")}</div>` : "");
    const chip = (a, v, on, label, note, dis) => `<button class="${on ? "on" : ""}" data-pm="${a}" data-v="${esc(String(v))}" ${dis ? "disabled" : ""}>${on ? pic("ck", 14) : ""}<span>${esc(label)}</span>${note ? `<small>${esc(note)}</small>` : ""}</button>`;
    let aud = [], sub = [];
    if (m.vlc) {
      const T = m.tracks || {};
      aud = (T.audio || []).filter((t) => t.id !== -1).map((t) => chip("a", t.id, t.id === T.a, t.name || "Tonspur"));
      if ((T.sub || []).length) sub = [chip("s", -1, T.s === -1, "Aus")].concat(T.sub.filter((t) => t.id !== -1).map((t) => chip("s", t.id, t.id === T.s, t.name || "Untertitel")));
    } else if (x.plan) {
      const cur = x.aidx != null ? x.aidx : x.plan.audio_index;
      if ((x.plan.audios || []).length > 1) aud = x.plan.audios.map((t, k) => { const n = trackName(t, k, "a"); return chip("a", k, k === cur, n.name, n.note); });
      if ((x.plan.subs || []).length) sub = [chip("s", -1, x.sidx == null, "Aus")].concat(x.plan.subs.map((t, k) => { const n = trackName(t, k, "s"); return chip("s", k, x.sidx === k, n.name, t.text ? n.note : "nur mit VLC", !t.text); }));
    }
    const rates = [0.5, 0.75, 1, 1.25, 1.5, 2].map((r) => chip("r", r, Math.abs(m.playbackRate - r) < 0.01, String(r).replace(".", ",") + "×"));
    const sc = LS.get("vscale", "fit");
    const scale = VSC.map((k) => chip("z", k, sc === k, VSCALE[k]));
    return sec("Tonspur", aud) + sec("Untertitel", sub) + sec("Tempo", rates) + (narrow ? sec("Bild", scale) : "");
  }
  // Bedienleiste an ein Medium (Video-Element oder VLC) hängen
  function rpBar(el, x, m) {
    const sw = $(".fm-vsw", el); if (!sw) return;
    const solid = !!m.vlc && VLCHOST() === "win";
    sw.classList.toggle("solid", solid);
    const touch = matchMedia("(pointer: coarse)").matches;
    const box = document.createElement("div"); box.className = "rpp-box" + (solid ? " solid" : "");
    box.innerHTML = `<div class="rpp-pic"></div><div class="rpp-hint" hidden></div>
      <div class="rpp-bar">
        <div class="rpp-prog"><div class="t"></div><div class="b"></div><div class="p"></div><div class="k"></div><div class="tip" hidden><i></i><span></span></div></div>
        <div class="rpp-row">
          <button data-p="prev" title="Vorheriges (P)" aria-label="Vorheriges" ${V.list.length > 1 ? "" : "disabled"}>${pic("prev")}</button>
          <button data-p="pp" class="big" title="Abspielen/Pause (Leertaste)" aria-label="Abspielen/Pause">${pic("pause", 22)}</button>
          <button data-p="next" title="Nächstes (N)" aria-label="Nächstes" ${V.list.length > 1 ? "" : "disabled"}>${pic("next")}</button>
          <span class="rpp-time">0:00 <span>/ 0:00</span></span><span class="rpp-sp"></span>
          <button data-p="menu" class="chip wide" title="Tempo">1×</button>
          <button data-p="menu" class="cc" title="Ton, Untertitel und Tempo" aria-label="Ton, Untertitel und Tempo">${pic("cc")}</button>
          <span class="rpp-vol wide"><button data-p="mute" title="Stumm (M)" aria-label="Stumm">${pic("vol")}</button><input type="range" min="0" max="1" step="0.02" aria-label="Lautstärke"></span>
          ${!m.vlc && document.pictureInPictureEnabled ? `<button data-p="pip" class="wide" title="Bild im Bild" aria-label="Bild im Bild">${pic("pip")}</button>` : ""}
          <button data-p="fs" title="Vollbild auf dem ganzen Bildschirm (F)" aria-label="Vollbild auf dem ganzen Bildschirm">${pic("fs")}</button>
          <button data-p="menu" class="narrow" title="Mehr" aria-label="Mehr">${pic("more")}</button>
        </div>
      </div>`;
    sw.appendChild(box);
    const vid = $("video", sw);
    const bar = $(".rpp-bar", box), prog = $(".rpp-prog", box), tip = $(".tip", prog), timeEl = $(".rpp-time", box), vol = $("input", box), hint = $(".rpp-hint", box);
    // Bildfläche bestimmen (Leiste liegt auf dem Bild bzw. bei VLC unter Windows fest darunter)
    const layout = () => {
      if (!box.isConnected) return;
      const A = sw.getBoundingClientRect(); if (!A.width) return;
      const bh = solid ? bar.offsetHeight : 0;
      const known = !!(m.videoWidth && m.videoHeight);
      const vw = m.videoWidth || 16, vh = m.videoHeight || 9, sc = known ? LS.get("vscale", "fit") : "fit";   // Größe noch unbekannt: erst einpassen
      let R2;
      if (!m.vlc && vid) { const E = vid.getBoundingClientRect(); R2 = { x: E.left - A.left, y: E.top - A.top, w: E.width, h: E.height }; }
      else R2 = { x: 0, y: 0, w: A.width, h: A.height - bh };
      let w = R2.w, h = R2.h;
      if (sc !== "fill" && sc !== "stretch") { const s = Math.min(R2.w / vw, R2.h / vh, sc === "orig" && m.vlc ? 1 / (window.devicePixelRatio || 1) : Infinity); w = vw * s; h = vh * s; }
      const px = R2.x + (R2.w - w) / 2, py = R2.y + (R2.h - h) / 2;
      Object.assign(box.style, { left: px + "px", top: py + "px", width: w + "px", height: h + bh + "px" });
      box.classList.toggle("narrow", w < 560);
      if (m.vlc) {
        const d = window.devicePixelRatio || 1;
        const r = { x: Math.round((A.left + px) * d), y: Math.round((A.top + py) * d), w: Math.round(w * d), h: Math.round(h * d), scale: sc };
        const k = JSON.stringify(r); if (k !== V._rect) { V._rect = k; vlcCmd("rect", r); }
      }
    };
    const ro = new ResizeObserver(layout); ro.observe(sw); if (vid) ro.observe(vid);
    m.addEventListener("loadedmetadata", layout); m.addEventListener("resize", layout);
    const onWin = () => layout(); window.addEventListener("resize", onWin);
    V._barClean = () => { ro.disconnect(); window.removeEventListener("resize", onWin); clearInterval(tick); };
    // Anzeige aktualisieren
    let dragging = null;
    const upd = () => {
      if (!box.isConnected) return;
      const d = isFinite(m.duration) ? m.duration : 0, t = dragging != null ? dragging * d : m.currentTime;
      const p = d ? Math.min(1, t / d) : 0;
      $(".p", prog).style.width = p * 100 + "%"; $(".k", prog).style.left = p * 100 + "%";
      let b = 0; try { for (let k = 0; k < m.buffered.length; k++) if (m.buffered.start(k) <= m.currentTime + 1) b = Math.max(b, m.buffered.end(k)); } catch (e) { /* egal */ }
      $(".b", prog).style.width = (d ? Math.min(1, b / d) : 0) * 100 + "%";
      timeEl.innerHTML = `${tfmt(t)} <span>/ ${d ? tfmt(d) : "–:––"}</span>`;
      $("[data-p=pp]", box).innerHTML = pic(m.paused ? "play" : "pause", 22);
      $("[data-p=mute]", box).innerHTML = pic(m.muted || m.volume === 0 ? "mute" : "vol");
      vol.value = m.muted ? 0 : m.volume;
      $(".chip", box).textContent = String(m.playbackRate || 1).replace(".", ",") + "×";
      $("[data-p=fs]", box).innerHTML = pic(isFull() ? "fsx" : "fs");
    };
    const isFull = () => !!document.fullscreenElement || (!!window.rpAndroid && !!$(".fm-viewer.immersive", root()));
    document.addEventListener("fullscreenchange", () => { upd(); setTimeout(layout, 120); });
    ["timeupdate", "play", "pause", "volumechange", "ratechange", "durationchange", "progress", "loadedmetadata"].forEach((ev) => m.addEventListener(ev, upd));
    var tick = setInterval(() => { if (!box.isConnected) { clearInterval(tick); return; } layout(); if (m.vlc && !m.paused) upd(); }, 250);
    upd();
    // Spulen
    const at = (e) => { const r = prog.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); };
    let tipT = -1;
    const showTip = (e) => {
      const d = isFinite(m.duration) ? m.duration : 0; if (!d) return;
      const p = at(e), t = p * d;
      $("span", tip).textContent = tfmt(t);
      const img = $("i", tip); const step2 = Math.max(5, Math.round(d / 200));
      const tt = Math.round(t / step2) * step2;
      if (!solid && !x.root.startsWith("local:") && tt !== tipT) {
        clearTimeout(tip._t);
        tip._t = setTimeout(() => {   // erst wenn die Maus kurz ruht – und nie mehrere Bilder gleichzeitig
          if (tip._busy || tip.hidden) return; tipT = tt; tip._busy = true;
          const im = new Image();
          im.onload = im.onerror = () => {   // kein Bild für diese Stelle: lieber nur die Zeit zeigen als ein falsches Bild
            tip._busy = false;
            if (im.naturalWidth) { img.style.backgroundImage = `url("${im.src}")`; img.style.visibility = ""; } else { img.style.visibility = "hidden"; tipT = -1; }
          };
          img.style.visibility = "hidden";
          im.src = mbase(x.root) + "api/fm/vframe?" + q({ root: x.root, path: x.path, t: tt });
        }, 180);
      }
      img.hidden = solid || x.root.startsWith("local:");
      tip.hidden = false; tip.style.left = Math.max(70, Math.min(prog.clientWidth - 70, p * prog.clientWidth)) + "px";
    };
    prog.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || dragging != null) showTip(e); if (dragging != null) { dragging = at(e); upd(); } });
    prog.addEventListener("pointerleave", () => { if (dragging == null) tip.hidden = true; });
    prog.addEventListener("pointerdown", (e) => { e.stopPropagation(); prog.setPointerCapture(e.pointerId); dragging = at(e); showTip(e); upd(); });
    prog.addEventListener("pointerup", (e) => { if (dragging == null) return; const d = isFinite(m.duration) ? m.duration : 0; const p = at(e); dragging = null; tip.hidden = true; if (d) m.currentTime = p * d; upd(); });
    // Knöpfe
    vol.addEventListener("input", () => { m.muted = false; m.volume = +vol.value; });
    vol.addEventListener("pointerdown", (e) => e.stopPropagation());
    box.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-p],[data-pm]");
      if (!b) return;
      e.stopPropagation(); wake();
      const p = b.dataset.p;
      if (p === "pp") { if (m.paused) m.play().catch(() => {}); else m.pause(); }
      else if (p === "prev") step(-1);
      else if (p === "next") step(1);
      else if (p === "mute") m.muted = !m.muted;
      else if (p === "pip") { try { if (document.pictureInPictureElement) await document.exitPictureInPicture(); else await vid.requestPictureInPicture(); } catch (err) { toast("Bild im Bild geht hier nicht"); } }
      else if (p === "fs") playerScreen();
      else if (p === "menu") openMenu();
      else if (b.dataset.pm) pickMenu(b.dataset.pm, b.dataset.v);
    });
    // Ton/Untertitel/Tempo: breit als Menü über der Leiste, schmal als Blatt von unten, unter Windows mit VLC in der Leiste
    const closeMenu = () => { const o = $(".rpp-menu", el); if (o) o.remove(); box.classList.remove("menu"); if (solid) layout(); };
    const openMenu = async () => {
      if ($(".rpp-menu", el)) return closeMenu();
      if (!m.vlc && !x.plan) { try { x.plan = await api("fm/probe?" + q({ root: x.root, path: x.path, caps: vcaps() || null, a: x.aidx })); } catch (e) { /* nur Tempo/Bild */ } }
      const narrow = box.classList.contains("narrow") && !solid;
      const o = document.createElement("div"); o.className = "rpp-menu" + (narrow ? " sheet" : solid ? " inline" : "");
      o.innerHTML = (narrow ? `<div class="grab"></div>` : "") + playerMenuHtml(m, x, narrow || solid);
      o.addEventListener("click", (e) => { const b = e.target.closest("[data-pm]"); e.stopPropagation(); if (b) pickMenu(b.dataset.pm, b.dataset.v); else if (narrow && e.target === o.firstChild) closeMenu(); });
      if (narrow) $(".fm-viewer", root()).appendChild(o); else if (solid) bar.appendChild(o); else box.appendChild(o);
      box.classList.add("menu"); if (solid) layout();
    };
    const refreshMenu = () => { const o = $(".rpp-menu", el); if (!o) return; const g = o.classList.contains("sheet") ? `<div class="grab"></div>` : ""; o.innerHTML = g + playerMenuHtml(m, x, o.classList.contains("sheet") || solid); if (solid) layout(); };
    m.addEventListener("tracks", refreshMenu);
    const pickMenu = (k, v) => {
      if (k === "r") { m.playbackRate = +v; V.rate = +v; refreshMenu(); return; }
      if (k === "z") { LS.set("vscale", v); const st = $(".fm-vstage", el); if (st) { st.classList.remove(...VSC.map((k) => "vsc-" + k)); st.classList.add("vsc-" + v); } const tb = $("[data-a=v-scale] span", el); if (tb) tb.textContent = VSCALE[v]; layout(); refreshMenu(); return; }
      if (m.vlc) { const id = +v; if (k === "a") { vlcCmd("audio", { id }); m.tracks.a = id; } else { vlcCmd("sub", { id }); m.tracks.s = id; } refreshMenu(); return; }
      if (k === "a") { const i = +v; if (i === (x.aidx != null ? x.aidx : x.plan && x.plan.audio_index)) return; const t = m.currentTime || 0; x.aidx = i; x.plan = null; x.stream = true; closeMenu(); showItem(t); return; }
      if (k === "s") {
        const i = +v; x.sidx = i < 0 ? null : i;
        [...(vid ? vid.querySelectorAll("track") : [])].forEach((tr) => tr.remove());
        if (vid && i >= 0) { const tr = document.createElement("track"); tr.kind = "subtitles"; tr.default = true; tr.src = mbase(x.root) + "api/fm/subs?" + q({ root: x.root, path: x.path, i }); if (mbase(x.root)) vid.crossOrigin = "anonymous"; vid.appendChild(tr); tr.addEventListener("load", () => { tr.track.mode = "showing"; }); tr.track.mode = "showing"; }
        refreshMenu();
      }
    };
    if (!m.vlc && vid && x.sidx != null) pickMenu("s", x.sidx);
    // Ausblenden, wenn nichts passiert; Tippen/Klicken ins Bild
    let idleT = null;
    const wake = () => { box.classList.remove("idle"); clearTimeout(idleT); if (!solid) idleT = setTimeout(() => { if (!m.paused && !$(".rpp-menu", el) && dragging == null) box.classList.add("idle"); }, touch ? 3500 : 2500); };
    box.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") wake(); });
    m.addEventListener("play", wake); m.addEventListener("pause", wake);
    wake();
    const pic2 = $(".rpp-pic", box);
    let lastTap = 0, tapT = null;
    pic2.addEventListener("click", (e) => {
      if ($(".rpp-menu", el)) { closeMenu(); return; }
      const now = Date.now(), r = pic2.getBoundingClientRect(), side = (e.clientX - r.left) / r.width;
      if (touch) {
        if (now - lastTap < 320 && (side < 0.35 || side > 0.65)) {   // doppelt tippen links/rechts: 10 s zurück/vor
          clearTimeout(tapT); const d = side < 0.5 ? -10 : 10; m.currentTime = Math.max(0, Math.min((m.duration || 1e9) - 1, m.currentTime + d));
          hint.innerHTML = `${pic(d < 0 ? "rw" : "ff", 26)}<b>${d < 0 ? "−" : "+"}10 s</b>`; hint.className = "rpp-hint " + (d < 0 ? "l" : "r"); hint.hidden = false;
          clearTimeout(hint._t); hint._t = setTimeout(() => { hint.hidden = true; }, 650); lastTap = 0; return;
        }
        lastTap = now;
        tapT = setTimeout(() => { if (box.classList.contains("idle")) wake(); else if (!m.paused) { clearTimeout(idleT); box.classList.add("idle"); } }, 330);
        return;
      }
      clearTimeout(tapT); tapT = setTimeout(() => { if (m.paused) m.play().catch(() => {}); else m.pause(); }, 230);
    });
    m.addEventListener("vclick", () => { wake(); if ($(".rpp-menu", el)) closeMenu(); else if (m.paused) m.play().catch(() => {}); else m.pause(); });
    m.addEventListener("vdblclick", () => playerScreen());
    pic2.addEventListener("dblclick", (e) => { if (touch) return; clearTimeout(tapT); e.preventDefault(); playerScreen(); });
    layout();
    return { layout, upd };
  }
  // Windows-App: Einstellungen zur Wiedergabe (Video-Unterbau)
  async function playSettings() {
    const seg = (cur) => [["auto", "Automatisch", "empfohlen"], ["vlc", "VLC", "spielt alles direkt"], ["ffmpeg", "ffmpeg", "wandelt bei Bedarf um"]]
      .map(([k, l, n]) => `<button class="${cur === k ? "on" : ""}" data-ve="${k}"><b>${l}</b><small>${n}</small></button>`).join("");
    await modal(`<h3>Wiedergabe</h3>
      <div class="rpp-set"><b>Video-Unterbau</b><p class="muted">Die Bedienung sieht immer gleich aus. Hier wählst du nur, welche Technik das Bild darunter abspielt – alle Formate, auch offline.</p>
        <div class="rpp-seg">${seg(LS.get("vengine", "auto"))}</div>
        <p class="muted small">Automatisch: Dateien auf diesem PC und offline verfügbare Kopien spielt VLC direkt (Leiste unter dem Bild); alles andere kommt wie im Browser vom Server. Ist der Server nicht erreichbar, spielt VLC.</p></div>
      <div class="rpp-set row spread"><span><b>Nächstes Video automatisch abspielen</b><br><span class="muted small">im gleichen Ordner bzw. in der Wiedergabeliste</span></span><label class="fm-switch"><input type="checkbox" data-vn ${LS.get("vnext", false) ? "checked" : ""}><i></i></label></div>
      <div class="fm-mact"><button class="fm-btn primary" data-r="ok">Fertig</button></div>`, (box) => {
      box.addEventListener("click", (e) => {
        const b = e.target.closest("[data-ve]"); if (!b) return;
        LS.set("vengine", b.dataset.ve); box.querySelectorAll("[data-ve]").forEach((y) => y.classList.toggle("on", y === b));
        (V.list || []).forEach((y) => { y.engine = null; });
      });
      const c = box.querySelector("[data-vn]"); if (c) c.addEventListener("change", () => LS.set("vnext", c.checked));
    });
  }
  // Knopf oben: Vollbild im Fenster (Bedienelemente der App/des Browsers bleiben, nur der Player füllt alles)
  function playerFull() {
    const v = $(".fm-viewer", root());
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    diag("vollbild fenster");
    setImmersive(!v.classList.contains("immersive"));
  }
  // Vollbild-Knopf der Bedienleiste (und Doppelklick ins Bild): ganzer Monitor – der Knopf oben ist „Vollbild im Fenster“
  function playerScreen() {
    if (window.rpAndroid) return playerFull();   // Handy/Tablet: Vollbild = Systemleisten aus
    const v = $(".fm-viewer", root());
    if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
    if (v.classList.contains("immersive")) setImmersive(false);
    diag("vollbild monitor");
    (v.requestFullscreen ? v.requestFullscreen() : Promise.reject(new Error("fehlt"))).catch((e) => { diag("vollbild monitor fehler", String(e && e.message || e)); toast("Vollbild wird hier nicht unterstützt"); });
  }
  // VLC: Video öffnen und mit der Leiste verbinden
  function setupVlc(el, x, at) {
    const m = new VlcMedia(); V.vlc = m; V._rect = null;
    m._vol = Math.max(0, Math.min(1, +LS.get("vol", 1))); m._muted = !!LS.get("muted", false); m._rate = V.rate || 1;
    if (VLCHOST() === "android") hole(true);
    const wait = $(".fm-vwait", el), poster = $(".rpp-poster", el);
    m.addEventListener("playing", () => { diag("vlc spielt"); if (wait) wait.hidden = true; if (poster) poster.hidden = true; });
    m.addEventListener("waiting", () => { diag("vlc puffert", { t: Math.round(m.currentTime) }); if (wait) { wait.hidden = false; wait.textContent = "Wird gepuffert …"; } });
    m.addEventListener("volumechange", () => { LS.set("muted", m.muted); if (!m.muted && m.volume > 0) LS.set("vol", m.volume); });
    m.addEventListener("ended", () => { if (V.mode === "player" || V.slide || LS.get("vnext", false)) step(1, true); });
    m.addEventListener("error", () => {
      if (V.list[V.i] !== x) return;
      if (VLCHOST() === "win" && LS.get("vengine", "auto") !== "vlc" && !x.root.startsWith("local:")) { x.engine = "html"; vlcStop(); showItem(at); return; }
      vlcStop(); cantPlay(el, x); const s2 = $(".fm-vfail .muted", el); if (s2) s2.textContent = m.error && m.error.message ? m.error.message : "VLC kann diese Datei nicht abspielen.";
    });
    const ui = rpBar(el, x, m);
    // meldet sich VLC nicht, spielt der Browser (bzw. der Server wandelt um) – nie endlos „wird geladen“
    let alive = false; m.addEventListener("timeupdate", () => { alive = true; }, { once: true });
    setTimeout(() => {
      if (alive || V.vlc !== m || V.list[V.i] !== x) return;
      diag("vlc meldet sich nicht – Rückfall auf Browser", x.name);
      x.engine = "html"; vlcStop(); toast("VLC startet nicht – Wiedergabe über den Browser"); showItem(at);
    }, 8000);
    vlcCmd("open", { root: x.root, path: x.path, name: x.name, at: at || 0, vol: m._vol, muted: m._muted, rate: m._rate });
    if (ui) setTimeout(ui.layout, 50);
  }
  // Was dieser Player selbst abspielen kann – dann verpackt der Server nur um, statt aufwendig umzuwandeln
  let CAPS = null;
  function vcaps() {
    try { if (sessionStorage.getItem("rp-nocaps")) return ""; } catch (e) { /* egal */ }
    const force = LS.get("vcaps", null); if (force != null) return force;   // nur zum Testen
    if (CAPS !== null) return CAPS;
    const MS = window.ManagedMediaSource || window.MediaSource;
    const v = document.createElement("video");
    const ok = (c) => { const t = `video/mp4; codecs="${c}"`; try { return MS ? MS.isTypeSupported(t) : !!v.canPlayType(t); } catch (e) { return false; } };
    const out = [];
    if (ok("hvc1.1.6.L150.B0")) out.push("hevc");
    if (ok("hvc1.2.4.L150.B0")) out.push("hevc10");
    if (ok("vp09.00.50.08")) out.push("vp9");
    if (ok("av01.0.12M.08")) out.push("av1");
    return (CAPS = out.join(","));
  }
  // Gerät meldet HEVC/VP9/AV1, kann es dann aber doch nicht: für diese Sitzung wieder sicher (H.264 vom Server)
  function dropCaps(x) {
    if (!vcaps()) return false;
    diag("gerät kann es doch nicht – Server wandelt um", x.name);
    try { sessionStorage.setItem("rp-nocaps", "1"); } catch (e) { /* egal */ }
    CAPS = ""; x.plan = null; return true;
  }
  async function setupStream(el, m, x, at) {
    const wait = $(".fm-vwait", el);
    if (!x.plan) {
      try { x.plan = await api("fm/probe?" + q({ root: x.root, path: x.path, caps: vcaps() || null, a: x.aidx })); }
      catch (e) { if (V.list[V.i] === x) asImageOr(el, x, e.message); return; }
      if (V.list[V.i] !== x) return;
    }
    if (x.plan.mode === "direct") {
      if (x.directFailed) { if (dropCaps(x)) { setupStream(el, m, x, at); return; } asImageOr(el, x); return; }   // nicht im Kreis drehen
      x.stream = false; x.direct = true; showItem(at); return;
    }
    const dur = x.plan.duration || 0;
    const url = (t) => mbase(x.root) + "api/fm/stream?" + q({ root: x.root, path: x.path, caps: vcaps() || null, a: x.aidx, t: t ? t.toFixed(1) : null });
    const waitTxt = () => (x.plan.mode === "transcode" ? (x.plan.hw ? "Video wird umgewandelt (Grafikeinheit) …" : "Video wird umgewandelt …") : "Video wird vorbereitet …");
    m.addEventListener("playing", () => { wait.hidden = true; });
    m.addEventListener("waiting", () => { wait.hidden = false; wait.textContent = waitTxt(); });
    m.onended = () => { if (V.mode === "player" || V.slide || LS.get("vnext", false)) step(1, true); };
    const MS = window.ManagedMediaSource || window.MediaSource;
    const mime = x.plan.mime || 'video/mp4; codecs="avc1.640028,mp4a.40.2"';
    diag("plan", { modus: x.plan.mode, video: x.plan.video, ton: x.plan.audio, caps: vcaps() });
    if (x.plan.mode === "remux" && x.plan.video !== "h264" && vcaps()) {
      if ((!MS || !MS.isTypeSupported(mime)) && dropCaps(x)) { setupStream(el, m, x, at); return; }
      // nur umverpacktes HEVC/VP9/AV1, das nach einiger Zeit kein Bild zeigt: doch vom Server umwandeln lassen
      setTimeout(() => {
        if (V.list[V.i] === x && el.isConnected && m.isConnected && (!m.videoWidth || m.readyState < 2) && dropCaps(x)) showItem(m.currentTime || at || 0);
      }, 9000);
    }
    if (!MS || !MS.isTypeSupported(mime) || !dur) {
      // ohne Media Source (alte Browser): einfacher Strom ab der gewünschten Stelle
      wait.textContent = waitTxt(); m.src = url(at || 0); m.play().catch(() => {});
      m.onerror = () => { if (V.list[V.i] === x && m.getAttribute("src")) cantPlay(el, x); };
      return;
    }
    // Media Source: der Browser kennt die ganze Länge, Spulen lädt ab der neuen Stelle nach
    const ms = new MS();
    if (window.ManagedMediaSource) m.disableRemotePlayback = true;
    const objUrl = URL.createObjectURL(ms);
    m.src = objUrl;
    let sb = null, ctrl = null, gen = 0;
    V.cleanup = () => { gen++; if (ctrl) ctrl.abort(); try { URL.revokeObjectURL(objUrl); } catch (e) { /* egal */ } };
    const until = (ev) => new Promise((r) => sb.addEventListener(ev, r, { once: true }));
    const settled = async () => { while (sb.updating) await until("updateend"); };
    const buffered = (t) => { for (let k = 0; k < m.buffered.length; k++) if (t >= m.buffered.start(k) - 0.3 && t <= m.buffered.end(k)) return true; return false; };
    const feed = async (t) => {
      const my = ++gen; if (ctrl) ctrl.abort(); ctrl = new AbortController();
      wait.hidden = false; wait.textContent = waitTxt();
      try {
        // laufendes Anhängen abbrechen und den Leser zurücksetzen – sonst steckt er mitten in einem Stück
        // („PARSING_MEDIA_SEGMENT“) und der neue Startpunkt lässt sich nicht setzen
        if (ms.readyState === "open") sb.abort();
        await settled();
        if (my !== gen) return;
        if (m.buffered.length) { sb.remove(0, Infinity); await settled(); }
        if (my !== gen) return;
        if (ms.readyState === "open") sb.abort();
        sb.timestampOffset = t;
        const res = await fetch(url(t), { signal: ctrl.signal, credentials: mbase(x.root) ? "omit" : "same-origin" });
        if (!res.ok) throw new Error((await res.text()).slice(0, 200) || "Fehler " + res.status);
        const rd = res.body.getReader(); let first = true;
        for (;;) {
          const { done, value } = await rd.read();
          if (my !== gen || !el.isConnected) { try { rd.cancel(); } catch (e) { /* egal */ } return; }
          if (done) break;
          // nicht zu weit vorauspuffern (Speicher) – warten, bis die Wiedergabe aufholt
          while (my === gen && el.isConnected && m.buffered.length && m.buffered.end(m.buffered.length - 1) - m.currentTime > 120) await new Promise((r) => setTimeout(r, 1000));
          if (my !== gen) return;
          await settled();
          try { sb.appendBuffer(value); }
          catch (e) {
            if (e.name !== "QuotaExceededError") throw e;
            sb.remove(0, Math.max(0.1, m.currentTime - 10)); await settled(); sb.appendBuffer(value);
          }
          await settled();
          if (first) { first = false; feed.retries = 0; if (Math.abs(m.currentTime - t) > 0.5) m.currentTime = t; m.play().catch(() => { wait.hidden = true; }); }
          // alten Puffer hinter der Wiedergabe freigeben
          if (m.buffered.length && m.currentTime - m.buffered.start(0) > 60) { sb.remove(0, m.currentTime - 30); await settled(); }
        }
        if (my === gen && ms.readyState === "open") { await settled(); const e2 = m.buffered.length ? m.buffered.end(m.buffered.length - 1) : 0; if (e2 >= dur - 2) ms.endOfStream(); }
      } catch (e) {
        if (e.name === "AbortError" || my !== gen || !el.isConnected) return;
        // Stolperer (z. B. nach vielen Sprüngen): zweimal neu ansetzen, bevor eine Fehlermeldung kommt
        if (V.list[V.i] === x && (feed.retries = (feed.retries || 0) + 1) <= 2) { diag("stream neu angesetzt", e.message); setTimeout(() => { if (my === gen) feed(m.currentTime || t); }, 600); return; }
        if (V.list[V.i] === x && x.plan && x.plan.video !== "h264" && dropCaps(x)) { showItem(m.currentTime || at || 0); return; }
        if (V.list[V.i] === x) { diag("stream fehler", e.message); cantPlay(el, x); const s2 = $(".fm-vfail .muted", el); if (s2) s2.textContent = e.message; }
      }
    };
    ms.addEventListener("sourceopen", () => {
      if (sb) return;
      try { ms.duration = dur; sb = ms.addSourceBuffer(mime); sb.mode = "segments"; }
      catch (e) { if (x.plan.video !== "h264" && dropCaps(x)) { showItem(at); return; } cantPlay(el, x); return; }
      // schnelles Springen: erst laden, wenn kurz nicht weiter gesprungen wird (sonst überholen sich die Ladevorgänge)
      let seekT = null;
      m.addEventListener("seeking", () => {
        clearTimeout(seekT);
        if (buffered(m.currentTime)) return;
        gen++; if (ctrl) ctrl.abort();
        wait.hidden = false; wait.textContent = waitTxt();
        seekT = setTimeout(() => { if (!buffered(m.currentTime)) feed(m.currentTime); }, 280);
      });
      feed(at || 0);
    }, { once: true });
  }
  function step(d, auto) {
    let n = V.i + d;
    if (n >= V.list.length) { if (V.repeat || (V.slide && !auto)) n = 0; else if (auto) { if (V.slide) n = 0; else return; } else return; }
    if (n < 0) n = V.repeat ? V.list.length - 1 : 0;
    V.i = n; showItem();
  }
  function toggleSlide() {
    if (V.slide) { clearInterval(V.slide); V.slide = null; } else V.slide = setInterval(() => { const c = V.list[V.i]; if (c && c.kind !== "image" && !c.asImage && ($(".fm-viewer video", root()) || V.vlc)) return; step(1, true); }, LS.get("slideSec", 5) * 1000);
    showItem();
  }
  // „Fenster füllen“: Bild/Video so groß wie das Browserfenster, aber kein echtes Vollbild –
  // im HA-Seitenleisten-Eintrag wird dafür auch der Rahmen von Home Assistant überdeckt
  function setWin(on) {
    V.win = !!on; LS.set("vwin", V.win);
    const el = $(".fm-viewer", root()); if (el) el.classList.toggle("win", V.win);
    document.documentElement.classList.toggle("fm-winfull", V.win);
    const b = el && $("[data-a=v-win]", el); if (b) b.classList.toggle("on", V.win);
    applyQ();
    try { if (window.parent !== window) window.parent.postMessage({ type: "raidpool-winfull", on: V.win }, "*"); } catch (e) { /* egal */ }
  }
  function closeViewer() {
    stopMedia();
    if (V.hist) { V.hist = false; V.skipPop = true; try { history.back(); } catch (e) { V.skipPop = false; } }
    const el = $(".fm-viewer", root()); clearInterval(V.slide); V.slide = null;
    if (el && el.classList.contains("immersive")) setImmersive(false);
    if (V.win) { const keep = V.win; setWin(false); V.win = keep; LS.set("vwin", keep); }
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    el.hidden = true; el.innerHTML = "";
  }

  // ------------------------------------------------------------ Ereignisse
  function bindEvents() {
    const R = root();
    const paneOf = (el) => { const s2 = el.closest("[data-pane-i]"); if (s2) return Number(s2.dataset.paneI); const p = el.closest(".fm-pane"); return p ? Number(p.dataset.pane) : fm.active; };
    const setActive = (i) => {
      if (fm.active === i) return;
      fm.active = i;
      R.querySelectorAll(".fm-pane").forEach((p) => p.classList.toggle("active", Number(p.dataset.pane) === i && fm.split > 1 && !mobile()));
      renderSide(); renderActbar(); loadInfo();
    };

    // Auswahlrechteck wie im Windows-Explorer: auf freier Fläche (oder neben dem Namen) ziehen markiert alles,
    // was das Rechteck berührt; Strg hält die bisherige Auswahl dazu
    R.addEventListener("pointerdown", (e) => {   // Schieber zwischen Bereichen
      const ps = e.target.closest(".fm-psplit"); if (!ps) return;
      e.preventDefault(); e.stopPropagation();
      const box = ps.parentElement; const n = box.querySelectorAll(".fm-pane").length; const k = Number(ps.dataset.ps);
      const panes = [...box.querySelectorAll(".fm-pane")];
      const widths = panes.map((p) => p.getBoundingClientRect().width);
      const left = panes[k].getBoundingClientRect().left, pair = widths[k] + widths[k + 1];
      R.classList.add("resizing");
      const move = (ev) => {
        const a = Math.max(180, Math.min(pair - 180, ev.clientX - left));
        const w = widths.slice(); w[k] = a; w[k + 1] = pair - a;
        const tot = w.reduce((x, y) => x + y, 0);
        LS.set("paneW" + n, w.map((x) => +(x / tot * n).toFixed(3)));
        applyPaneW(box, n);
      };
      const up = () => { R.classList.remove("resizing"); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); fm._justResized = Date.now(); renderAll(); };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
    }, true);
    R.addEventListener("dblclick", (e) => {
      const ps = e.target.closest(".fm-psplit"); if (!ps) return;
      e.stopPropagation(); const n = ps.parentElement.querySelectorAll(".fm-pane").length; LS.set("paneW" + n, null); applyPaneW(ps.parentElement, n); renderAll();
    }, true);
    R.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.pointerType === "touch") return;
      const body = e.target.closest(".fm-body"); if (!body) return;
      if (e.target.closest("[draggable=true], .fm-cb, button, a, input, select, .fm-dh, .fm-colrs, .fm-hd, .fm-more")) return;
      const i = paneOf(body), t = tab(i);
      const base = (e.ctrlKey || e.metaKey) ? new Set(t.sel) : new Set();
      const br0 = body.getBoundingClientRect();
      const sx = e.clientX - br0.left + body.scrollLeft, sy = e.clientY - br0.top + body.scrollTop;   // Startpunkt im Inhalt
      let box = null, cx = e.clientX, cy = e.clientY, raf = 0, scrollT = 0;
      const update = () => {
        const br = body.getBoundingClientRect();
        const x2 = cx - br.left + body.scrollLeft, y2 = cy - br.top + body.scrollTop;
        const L = Math.min(sx, x2), T = Math.min(sy, y2), W = Math.abs(x2 - sx), H = Math.abs(y2 - sy);
        if (!box) {
          if (W < 5 && H < 5) return;
          box = document.createElement("div"); box.className = "fm-lasso"; body.appendChild(box);
          setActive(i); document.body.classList.add("fm-lassoing");
        }
        Object.assign(box.style, { left: L + "px", top: T + "px", width: W + "px", height: H + "px" });
        const sel = new Set(base);
        body.querySelectorAll("[data-rel]").forEach((row) => {
          const r = row.getBoundingClientRect();
          const rl = r.left - br.left + body.scrollLeft, rt = r.top - br.top + body.scrollTop;
          if (rl < L + W && rl + r.width > L && rt < T + H && rt + r.height > T) {
            const rel = row.dataset.rel; if (e.ctrlKey || e.metaKey) { base.has(rel) ? sel.delete(rel) : sel.add(rel); } else sel.add(rel);
          }
        });
        const before = [...t.sel].join("|"), after = [...sel].join("|");
        if (before !== after) { t.sel = sel; updateSel(i); }
      };
      const tick = () => {   // am Rand automatisch weiterscrollen
        const br = body.getBoundingClientRect(); let dy = 0;
        if (cy < br.top + 30) dy = -Math.ceil((br.top + 30 - cy) / 3); else if (cy > br.bottom - 30) dy = Math.ceil((cy - br.bottom + 30) / 3);
        if (dy && box) { body.scrollTop += dy; update(); }
        scrollT = requestAnimationFrame(tick);
      };
      const move = (ev) => { cx = ev.clientX; cy = ev.clientY; if (!raf) raf = requestAnimationFrame(() => { raf = 0; update(); }); };
      const up = () => {
        window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
        cancelAnimationFrame(scrollT); document.body.classList.remove("fm-lassoing");
        if (box) { box.remove(); fm._lassoEnd = Date.now(); const first = [...t.sel][0]; if (first) t.anchor = first; loadInfo(); }
      };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
      scrollT = requestAnimationFrame(tick);
    });
    // Breiten ziehen: Spalten der Detailansicht, Seitenleiste, Infobereich
    R.addEventListener("pointerdown", (e) => {
      const cr = e.target.closest(".fm-colrs"), sp = e.target.closest(".fm-split");
      if (!cr && !sp) return;
      e.preventDefault(); e.stopPropagation();
      const z = (fm.zoom || 100) / 100;
      const x0 = e.clientX;
      let target, start, apply, save;
      if (cr) {
        const col = cr.dataset.col; const cell = cr.parentElement; const det = cell.closest(".fm-det");
        start = cell.offsetWidth;
        const cols = [...det.querySelectorAll(".fm-dh .fm-hc")].map((h) => h.dataset.col).filter((c) => c !== "name");
        apply = (w) => { fm.colW[col] = Math.round(w); det.style.setProperty("--cols", colTpl(cols)); };
        save = () => LS.set("colw", fm.colW);
        target = [col === "name" ? 120 : 50, 900];
      } else {
        const side = sp.dataset.split === "side"; const el = $(side ? ".fm-side" : ".fm-right", R);
        start = el.offsetWidth;
        apply = (w) => { el.style.width = Math.round(w) + "px"; };
        save = () => { LS.set(side ? "sidew" : "rightw", parseInt(el.style.width, 10)); renderAll(); };
        target = side ? [160, 520] : [220, 640];
        sp.dataset.dir = side ? "1" : "-1";
      }
      const dir = sp && sp.dataset.dir === "-1" ? -1 : 1;
      const h = e.target; try { h.setPointerCapture(e.pointerId); } catch (err) { /* egal */ }
      R.classList.add("resizing");
      const move = (ev) => apply(Math.max(target[0], Math.min(target[1], start + dir * (ev.clientX - x0) / z)));
      const up = () => { h.removeEventListener("pointermove", move); h.removeEventListener("pointerup", up); h.removeEventListener("pointercancel", up);
        R.classList.remove("resizing"); save(); fm._justResized = Date.now(); };
      h.addEventListener("pointermove", move); h.addEventListener("pointerup", up); h.addEventListener("pointercancel", up);
    });
    R.addEventListener("dblclick", (e) => {
      const cr = e.target.closest(".fm-colrs"), sp = e.target.closest(".fm-split");
      if (cr) { e.stopPropagation(); delete fm.colW[cr.dataset.col]; LS.set("colw", fm.colW); renderAll(); }
      else if (sp) { LS.set(sp.dataset.split === "side" ? "sidew" : "rightw", null); applyWidths(); renderAll(); }
    }, true);

    // markierte Datei kurz darauf noch einmal anklicken = umbenennen (Doppelklick öffnet weiter)
    R.addEventListener("mousedown", (e) => {
      clearTimeout(fm._renT); fm._renArm = null;
      if (e.button !== 0 || e.ctrlKey || e.shiftKey || e.metaKey) return;
      const dn = e.target.closest(".fm-dn"); const row = dn && dn.closest("[data-rel]"); if (!row) return;
      const t = tab(paneOf(row));
      if (t.sel.size === 1 && t.sel.has(row.dataset.rel) && Date.now() - (fm._selAt || 0) > 500) fm._renArm = { rel: row.dataset.rel, i: paneOf(row) };
    }, true);
    R.addEventListener("dblclick", () => { clearTimeout(fm._renT); fm._renArm = null; }, true);
    // Seitenleiste: geöffneten Ordner (bzw. Favoriten) noch einmal anklicken = umbenennen
    R.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || e.ctrlKey || e.shiftKey) return;
      const tl = e.target.closest(".fm-side .fm-tl"); const a = tl && tl.closest(".fm-tn.on");
      fm._renTree = a && a.dataset.path && Date.now() - (fm._navAt || 0) > 600 ? a : null;
    }, true);
    R.addEventListener("click", (e) => {
      const a = fm._renTree; fm._renTree = null;
      if (!a || !e.target.closest(".fm-tl")) return;
      clearTimeout(fm._renT);
      fm._renT = setTimeout(() => { const cur = $(`.fm-side .fm-tn.on[data-root="${CSS.escape(a.dataset.root)}"][data-path="${CSS.escape(a.dataset.path)}"]${a.dataset.fav ? `[data-fav="${CSS.escape(a.dataset.fav)}"]` : ":not([data-fav])"}`, root()); if (cur) inlineRenameTree(cur); }, 550);
    }, true);
    R.addEventListener("click", (e) => {
      const a = fm._renArm; fm._renArm = null;
      if (!a || !e.target.closest(".fm-dn")) return;
      fm._renT = setTimeout(() => {
        const t = tab(a.i); const one = filesOf(t).find((x) => x.rel === a.rel);
        if (one && t.sel.size === 1 && t.sel.has(a.rel)) inlineRename(a.i, one);
      }, 550);
    }, true);
    R.addEventListener("input", (e) => {   // Bildgröße im Ansichts-Menü
      if (!e.target.matches || !e.target.matches(".fm-menu [data-vp=ts]")) return;
      LS.set("tileSize", +e.target.value); applyDensity();
      clearTimeout(fm._tsT); fm._tsT = setTimeout(() => { for (let j = 0; j < fm.split; j++) if (tab(j) && tab(j).view === "tiles") renderPane(j); }, 250);   // Symbole neu in passender Größe
      const h = e.target.previousElementSibling; if (h && h.lastElementChild) h.lastElementChild.textContent = e.target.value + " px";
    });
    R.addEventListener("click", async (e) => {
      if (e.target.closest(".fm-colrs, .fm-split") || (fm._justResized && Date.now() - fm._justResized < 300)) return;
      if (fm._lassoEnd && Date.now() - fm._lassoEnd < 300) return;   // Ende eines Auswahlrechtecks ist kein Klick
      if (fm.sideOpen && !e.target.closest(".fm-side") && !e.target.closest("[data-a=side]")) { fm.sideOpen = false; applyLook(); return; }
      if (!$(".fm-menu", R).hidden && !e.target.closest(".fm-menu")) closeMenu();
      const vp = e.target.closest(".fm-menu [data-vp]"); if (vp) { if (vp.type !== "range") viewPopAct(vp.dataset.vp, fm._vp ? fm._vp.i : fm.active); return; }
      const m = e.target.closest("[data-m]"); if (m) { closeMenu(m.dataset.m); return; }
      if (e.target.closest(".fm-modal")) return;
      const el = e.target.closest("[data-a]");
      const i = paneOf(e.target);
      const t = tab(i);
      const a = el && el.dataset.a;
      // Klick auf leere Fläche: Auswahl aufheben
      if (!a && e.target.closest(".fm-body") && !e.target.closest("[data-rel]")) { setActive(i); if (t.sel.size) { t.sel.clear(); updateSel(i); } return; }
      const row = e.target.closest("[data-rel]");
      if (row && e.target.closest(".fm-body") && (!a || a === "cb" || a === "ph" || a === "m-play") && !e.target.closest("button:not([data-a=cb])")) {
        setActive(i);
        const rel = row.dataset.rel;
        if (a === "ph" && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.target.closest("[data-a=cb]") && !(mobile() && t.sel.size)) {
          const all = t._mediaOrder || []; const x0 = all[Number(el.dataset.i)];
          const list = t.sel.size > 1 && t.sel.has(rel) ? all.filter((x) => t.sel.has(x.path)) : all;
          return viewer(list.map((x) => Object.assign({ root: t.root, path: x.path, name: x.name, kind: x.kind }, x._raw ? { raw: { path: x._raw.path, name: x._raw.name } } : {})), Math.max(0, list.indexOf(x0)), { mode: "gallery" });
        }
        if (a === "m-play" && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.target.closest("[data-a=cb]") && !(mobile() && t.sel.size)) {
          const all = t._mediaOrder || []; const x0 = all[Number(el.dataset.i)];
          const list = t.sel.size > 1 && t.sel.has(rel) ? all.filter((x) => t.sel.has(x.path)) : [x0];
          return viewer(list.map((x) => ({ root: t.root, path: x.path, name: x.name, kind: x.kind })), Math.max(0, list.indexOf(x0)), { mode: "player" });
        }
        if (a === "cb" || e.ctrlKey || e.metaKey || (mobile() && t.sel.size)) { t.sel.has(rel) ? t.sel.delete(rel) : t.sel.add(rel); t.anchor = rel; }
        else if (e.shiftKey && t.anchor) {
          const order = (t.view === "photos" || t.view === "media" ? (t._mediaOrder || []).map((x) => x.path) : visible(t).filter((x) => !x.head).map((x) => x.rel));
          const a1 = order.indexOf(t.anchor), b1 = order.indexOf(rel);
          if (a1 >= 0 && b1 >= 0) { t.sel = new Set(order.slice(Math.min(a1, b1), Math.max(a1, b1) + 1)); }
        } else if (mobile() && !t.sel.size) { const x = filesOf(t).find((y) => y.rel === rel); if (x) return openItem(t, x, i); }
        else { t.sel = new Set([rel]); t.anchor = rel; }
        updateSel(i); return;
      }
      if (!a) return;
      if (e.target.closest(".fm-pane")) setActive(i);
      switch (a) {
        case "side": fm.sideOpen = !fm.sideOpen; applyLook(); break;
        case "ph-item": { const row = el.closest("[data-rel]"); if (!row) break; const had = t.sel.size; const r = el.getBoundingClientRect();
          await itemMenu({ clientX: r.left, clientY: r.bottom }, i, row.dataset.rel); if (!had && t.sel.size) { t.sel.clear(); updateSel(i); } break; }
        case "ph-share": doAction("ashare", i); break;
        case "ph-more": { const r = el.getBoundingClientRect(); itemMenu({ clientX: r.left, clientY: r.bottom }, i, [...t.sel][0] || null); break; }
        case "drop": fm.drop = el.dataset.v; LS.set("drop", fm.drop); renderAll(); break;
        case "jobs": case "jobs-close": toggleJobs(); break;
        case "job-cancel": await api("fm/cancel", { id: el.dataset.id }).catch(() => {}); pollJobs(true); break;
        case "job-pause": case "job-resume": await api("fm/pause", { id: el.dataset.id, on: a === "job-pause" }).catch(() => {}); pollJobs(true); break;
        case "job-up": await api("fm/move_up", { id: el.dataset.id }).catch(() => {}); pollJobs(true); break;
        case "job-tog": { const id = el.dataset.id; fm.jobOpen[id] = !fm.jobOpen[id]; if (fm.jobOpen[id]) { renderXfer(); await loadJobFiles(id); } renderXfer(); break; }
        case "xfer-min": if (e.target.closest("button")) break; fm.xferMin = !fm.xferMin; LS.set("xferMin", fm.xferMin); renderXfer(); break;
        case "xfer-par": await api("fm/parallel", { on: el.checked }).catch(() => {}); pollJobs(true); break;
        case "xfer-pauseall": case "xfer-resumeall":
          if (HOST && (fm.devJobs || []).some((j) => j.pausable)) HOST.postMessage({ cmd: a === "xfer-pauseall" ? "devpause" : "devresume", id: "" });
          await api("fm/pause", { all: true, on: a === "xfer-pauseall" }).catch(() => {}); pollJobs(true); break;
        case "xfer-page": switchTab("xfer"); break;
        case "ha-menu": window.parent.postMessage({ type: "raidpool-menu" }, "*"); break;
        case "trash": if (selItems(tab(fm.active)).length) doAction("del", fm.active); else toast("Dateien oder Ordner hierher ziehen – oder erst markieren"); break;
        case "term": { const t = tab(); window.fmTermOpen(t ? t.root : null, t ? t.path : "", true); break; }
        case "dev-cancel": if (HOST) HOST.postMessage({ cmd: "devcancel", id: el.dataset.id }); break;
        case "dev-pause": if (HOST) HOST.postMessage({ cmd: "devpause", id: el.dataset.id }); break;
        case "dev-resume": if (HOST) HOST.postMessage({ cmd: "devresume", id: el.dataset.id }); break;
        case "xfer-clear": if (HOST) HOST.postMessage({ cmd: "devclear" }); await api("fm/clear_done", {}).catch(() => {}); fm.uploads = fm.uploads.filter((u) => !u.done); pollJobs(true); break;
        case "zoom": fm.zoom = Math.min(160, Math.max(70, fm.zoom + Number(el.dataset.v))); LS.set("zoom", fm.zoom); applyLook(); renderAll(); break;
        case "split": fm.split = Number(el.dataset.v); LS.set("split", fm.split); for (let k = 0; k < fm.split; k++) if (!tab(k).items.length && !tab(k).error) await load(k); renderAll(); break;
        case "info": fm.info = !fm.info; LS.set("info", fm.info); renderAll(); loadInfo(); break;
        case "theme": fm.theme = R.dataset.theme === "dark" ? "light" : "dark"; if (window.rpSetTheme) window.rpSetTheme(fm.theme); else { LS.set("theme", fm.theme); applyLook(); } renderTop(); break;
        case "tree-tog": { e.stopPropagation(); e.preventDefault(); const k = el.dataset.k; fm.treeOpen.has(k) ? fm.treeOpen.delete(k) : fm.treeOpen.add(k); renderSide(); break; }
        case "mkdir-q": mkdir(i); break;
        case "colgo": go(t.root, el.dataset.path, i); break;
        case "crumbdd": { e.stopPropagation(); const r = el.getBoundingClientRect(); const p0 = el.dataset.path;
          let dirs = []; try { dirs = (await api("fm/tree?" + q({ root: t.root, path: p0 }))).dirs.filter((d) => !isGhost(t.root, d.path)); } catch (er) { /* egal */ }
          if (!dirs.length) { toast("Keine Unterordner"); break; }
          const cur = t.path;
          const v = await menu(r.left, r.bottom + 4, dirs.slice(0, 60).map((d) => [d.path, cur === d.path || cur.startsWith(d.path + "/") ? "check" : "folder", esc(d.name)]));
          if (v) go(t.root, v, i); break; }
        case "recent": { const rec = LS.get("recent", []).filter((r) => fm.roots.some((x) => x.id === r.root)); const r = rec[+el.dataset.k]; if (r) openRecent(r, i); break; }
        case "bin-tog": if (e.target.closest("button")) break; fm.binClosed = Object.assign(fm.binClosed || {}, { [el.dataset.k]: !(fm.binClosed || {})[el.dataset.k] }); renderPane(i); break;
        case "bin-empty": e.stopPropagation(); trashAct("empty", [], el.dataset.k); break;
        case "tr-row": { const id = el.dataset.id; const S = fm.trashSel || (fm.trashSel = new Set()); const ids = [...((fm.ltrash || {}).items || []).map((x) => "L|" + x.id), ...((fm.trash || {}).items || []).map((x) => "S|" + x.id)];
          if (e.shiftKey && fm._trLast) { const a2 = ids.indexOf(fm._trLast), b2 = ids.indexOf(id); for (let k = Math.min(a2, b2); k <= Math.max(a2, b2); k++) S.add(ids[k]); }
          else if (e.ctrlKey || e.metaKey) { if (S.has(id)) S.delete(id); else S.add(id); }
          else { const only = S.size === 1 && S.has(id); S.clear(); if (!only) S.add(id); }
          fm._trLast = id; renderPane(i); break; }
        case "tr-restore": trashAct("restore", [...(fm.trashSel || [])]); break;
        case "tr-purge": trashAct("purge", [...(fm.trashSel || [])]); break;
        case "tree-go": e.preventDefault(); if (e.target.closest("[data-a=unfav]")) break;
          // In der Startseite eingebettet: Mediatheken zeigt sie im selben Fenster in ihrer eigenen Ansicht
          try { if (window.parent !== window && !e.ctrlKey && !e.metaKey && el.closest(".fm-side,.fm-pc") && window.parent.rpsLib && window.parent.rpsLib(el.dataset.root, el.dataset.path)) break; } catch (x) { /* fremde Seite */ }
          go(el.dataset.root, el.dataset.path, fm.active, { leaveMedia: false }); break;
        case "pin": { const k = t.root + "|" + t.path; if (fm.favs.some((f) => f.root + "|" + f.path === k)) fm.favs = fm.favs.filter((f) => f.root + "|" + f.path !== k);
          else fm.favs.push({ root: t.root, path: t.path, name: t.path ? base(t.path) : rootOf(t.root).name }); LS.set("favs", fm.favs); renderSide(); renderPane(i); break; }
        case "unfav": e.preventDefault(); e.stopPropagation(); fm.favs = fm.favs.filter((f) => f.root + "|" + f.path !== el.dataset.k); LS.set("favs", fm.favs); renderSide(); break;
        case "tabs-top": LS.set("tabsSide", false); LS.set("tabPos", "top"); renderAll(); break;
        case "tab": pane(i).cur = Number(el.dataset.k); await load(i, true); saveLast(); renderAll(); loadInfo(); break;
        case "tab-close": { e.stopPropagation(); const p = pane(i); p.tabs.splice(Number(el.dataset.k), 1); p.cur = Math.min(p.cur, p.tabs.length - 1); saveLast(); renderAll(); break; }
        case "tab-new": { const p = pane(i); p.tabs.push(newTab(t.root, t.path)); p.cur = p.tabs.length - 1; await load(i); saveLast(); renderAll(); break; }
        case "back": navBack(i); break;
        case "fwd": navFwd(i); break;
        case "upd": if (!t.path && t.root !== PC) go(PC, "", i); else go(t.root, parent(t.path), i); break;
        case "crumb": go(t.root, el.dataset.path, i); break;
        case "view": t.view = el.dataset.v; t.sel.clear(); renderActbar(); if (!["photos", "media"].includes(t.view)) LS.set("view", t.view); t.media = null; renderPane(i); await load(i, true); saveLast(); renderPane(i); break;
        case "sortmenu": sortMenu(e, i); break;
        case "subtog": { e.stopPropagation(); const r = el.dataset.rel, x = t.subX || (t.subX = new Set()); x.has(r) ? x.delete(r) : x.add(r); renderPane(i); break; }
        case "submode": { LS.set("subMain", el.dataset.v === "main"); for (let k = 0; k < fm.split; k++) { tab(k).subX = new Set(); } renderActbar(); renderAll(); break; }
        case "cbgrp": { e.stopPropagation(); const r = (t._groups || [])[Number(el.dataset.g)] || [];
          if (grpState(t, Number(el.dataset.g)) === "true") r.forEach((x) => t.sel.delete(x)); else r.forEach((x) => t.sel.add(x));
          updateSel(i); break; }
        case "cball": if (allState(t) === "true") { t.sel.clear(); updateSel(i); } else selectAll(i); break;
        case "plreread": e.stopPropagation(); plReread([+el.dataset.doc]); break;
        case "plhf": t._histF = el.dataset.k; renderPane(i); break;
        case "plopen": { e.preventDefault(); e.stopPropagation(); const p = el.dataset.path;
          const y = { name: base(p), rel: p, _root: t.root, size: 0, kind: /\.pdf$/i.test(p) ? "pdf" : /\.(jpe?g|png|gif|webp|bmp|tiff?|heic)$/i.test(p) ? "image" : "doc" };
          openItem(Object.assign({}, t, { sel: new Set(), items: [y], search: null, lib: null }), y, i); break; }
        case "libf": { const k = el.dataset.k, v = el.dataset.v; t.libf = t.libf || {};
          if (!k) t.libf = {}; else { const cur = new Set(t.libf[k] || []); if (cur.has(v)) cur.delete(v); else cur.add(v); t.libf[k] = [...cur]; }
          renderPane(i); break; }
        case "sortcol": if (el.dataset.v) { t.sort = { k: el.dataset.v, d: t.sort.k === el.dataset.v ? -t.sort.d : 1 }; LS.set("sort", t.sort); renderPane(i); } break;
        case "colmenu": colMenu(e); break;
        case "more": t.limit += 3000; renderPane(i); break;
        case "refresh": reloadAll(); break;
        case "rpadmin": if (window.rpHost) window.rpHost.postMessage({ cmd: "admin" }); break;
        case "c-cut": runAct(i, "cut"); break;
        case "c-copy": runAct(i, "copy"); break;
        case "c-rename": runAct(i, "rename"); break;
        case "c-share": runAct(i, "share"); break;
        case "newmenu": { const r = el.getBoundingClientRect(); const v = await menu(r.left, r.bottom + 4, [["mkdir", "plus", "Neuer Ordner"], ["newfile", "filep", "Neue Datei"], "-", ["upload", "upl", "Hochladen …"]]);
          if (v === "mkdir") mkdir(i); else if (v === "newfile") newFile(i); else if (v === "upload") { const inp = $(".fm-upl-input", R); inp.dataset.pane = i; inp.click(); } break; }
        case "viewmenu": if (!PHONE()) { viewPop(el, i); break; } { const r = el.getBoundingClientRect();
          const V = [["list", "list", "Liste"], ["details", "list", "Details"], ["tiles", "two", "Kacheln"], ["photos", "image", "Fotos (Zeitleiste)"], ["media", "play", "Medien"]];
          const v = await menu(r.left, r.bottom + 4, [...V.map(([k, ic, l]) => ["v:" + k, t.view === k ? "check" : ic, l]), "-",
            ["hid", LS.get("hidden", false) ? "check" : "blank", "Versteckte Dateien"], ["ext", LS.get("showExt", true) ? "check" : "blank", "Dateiendungen"], ["loc", LS.get("locOff", false) ? "blank" : "check", "Status (Server/Cloud)"], ["cols", "gear", "Spalten …", t.view !== "details"]]);
          if (!v) break;
          if (v.startsWith("v:")) { t.view = v.slice(2); t.sel.clear(); renderActbar(); if (!["photos", "media"].includes(t.view)) LS.set("view", t.view); t.media = null; renderPane(i); await load(i, true); saveLast(); renderPane(i); }
          else if (v === "hid") { LS.set("hidden", !LS.get("hidden", false)); reloadAll(); }
          else if (v === "loc") { LS.set("locOff", !LS.get("locOff", false)); renderAll(); }
          else if (v === "ext") { LS.set("showExt", !LS.get("showExt", true)); renderAll(); }
          else if (v === "cols") colMenu({ clientX: r.left, clientY: r.bottom + 4 });
          break; }
        case "moremenu": { const r = el.getBoundingClientRect();
          const v = await menu(r.left, r.bottom + 4, [["all", "list", "Alles auswählen (Strg+A)"], ["refresh", "repeat", "Aktualisieren"], ["info", "info", "Eigenschaften"], ...(PHONE() ? [] : [["layout", "edit", "Layout anpassen …"]]),
            ...(termOk() ? [["term", "term", "Terminal hier öffnen"]] : []), "-", ["theme", R.dataset.theme === "dark" ? "sun" : "moon", R.dataset.theme === "dark" ? "Helle Ansicht" : "Dunkle Ansicht"],
            ...(window.rpNativePlayer ? [["vset", "play", "Wiedergabe …"]] : []),
            ...(window.rpAndroid ? [["look", "gear", document.documentElement.dataset.look === "android" ? "RAIDPool-Optik verwenden" : "Android-Optik verwenden"], ...(window.rpAndroid.update ? [["update", "down", "Nach Updates suchen"]] : [])] : [])]);
          if (v === "look") { const L = document.documentElement.dataset.look === "android" ? "raidpool" : "android"; window.rpAppLook(L); if (window.rpNative) window.rpNative("look", { v: L }); renderAll(); break; }
          if (v === "update") { if (window.rpNative) window.rpNative("update", {}); break; }
          if (v === "vset") { playSettings(); break; }
          if (v === "theme") { fm.theme = R.dataset.theme === "dark" ? "light" : "dark"; if (window.rpSetTheme) window.rpSetTheme(fm.theme); else { LS.set("theme", fm.theme); applyLook(); } renderAll(); }
          else if (v) runAct(i, v); break; }
        case "dropmenu": { const r = el.getBoundingClientRect();
          const v = await menu(r.left, r.top - 130, [["copy", "copy", "Ziehen: Kopieren"], ["move", "move", "Ziehen: Verschieben"], ["ask", "info", "Ziehen: Fragen"]].map((x) => [x[0], (fm.drop || "ask") === x[0] ? "check" : x[1], x[2]]));
          if (v) { fm.drop = v; LS.set("drop", v); renderAll(); } break; }
        case "mirchip": { const m = t.mirror; if (!m) break; const r = el.getBoundingClientRect();
          const n = (t.items || []).filter((x) => x.online).length;
          const v = await menu(Math.max(8, r.right - 320), r.bottom + 4, [["", "blank", `<b>Gespiegelt</b> <span class="muted">· ${m.last ? (m.last.ok ? "abgeglichen " + fmtAgo(m.last.t) : "⚠️ " + esc(m.last.msg || "")) : "noch nicht abgeglichen"}</span>`, true],
            ...m.targets.map((x) => ["", "blank", `${rpLoc.G(x.p, "full", 16)} ${esc(x.name)} <span class="muted">${{ both: "⇄ beidseitig", up: "→ nur zur Cloud", down: "← nur von der Cloud" }[x.dir]}</span>`, true]), "-",
            ...(n ? [["", "blank", `<span class="fm-mirw">${n} nur online – Plex, Immich und Suche sehen sie nicht</span>`, true], ["fetchall", "down", "Alle auf den Server holen"]] : []),
            ["sync", "repeat", "Jetzt abgleichen"], ["setup", "gear", "Spiegelung bearbeiten …"]]);
          if (v === "fetchall") mirAct(i, "mirror/fetch", (t.items || []).filter((x) => x.online).map((x) => x.rel));
          else if (v === "sync") mirAct(i, "mirror/sync", [t.path]);
          else if (v === "setup" && window.clMirrorDialog) window.clMirrorDialog({ root: t.root, path: t.path, id: m.id });
          break; }
        case "msync": mirAct(i, "mirror/sync", [t.path]); break;
        case "msetup": if (window.clMirrorDialog) window.clMirrorDialog({ root: t.root, path: t.path, id: t.mirror && t.mirror.id }); break;
        case "mfetchall": mirAct(i, "mirror/fetch", (t.items || []).filter((x) => x.online).map((x) => x.rel)); break;
        case "mkdir": mkdir(i); break;
        case "newfile": newFile(i); break;
        case "upload": { const inp = $(".fm-upl-input", R); inp.dataset.pane = i; inp.click(); break; }
        case "paste": paste(i); break;
        case "hidden": LS.set("hidden", el.checked); reloadAll(); break;
        case "mediasub": LS.set("mediaSub", el.checked); t.media = null; renderPane(i); await load(i, true); renderPane(i); break;
        case "psort": LS.set("photoSort", el.dataset.v); renderPane(i); break;
        case "pgroup": LS.set(pgKey(t), el.dataset.v); renderPane(i); break;
        case "imm-fav": try { await api("immich/fav", { id: el.dataset.id, on: el.dataset.on === "1" }); if (fm.infoData && fm.infoData.immich) fm.infoData.immich.fav = el.dataset.on === "1"; renderInfo(); toast(el.dataset.on === "1" ? "Als Favorit markiert" : "Kein Favorit mehr"); } catch (e) { toast("Fehler: " + e.message); } break;
        case "photoother": LS.set("photoOther", el.checked); renderPane(i); break;
        case "slideshow": { const list = (t._mediaOrder || []).filter((x) => x.kind === "image"); if (list.length) viewer(list.map((x) => Object.assign({ root: t.root, path: x.path, name: x.name, kind: x.kind }, x._raw ? { raw: { path: x._raw.path, name: x._raw.name } } : {})), 0, { slide: true }); break; }
        case "m-all": case "m-shuffle": case "pl-folder": { const list = t._mediaOrder || []; if (list.length) viewer(list.map((x) => ({ root: t.root, path: x.path, name: x.name, kind: x.kind })), 0, { shuffle: a === "m-shuffle", mode: "player" }); break; }
        case "m-queue": { e.stopPropagation(); const x = (t._mediaOrder || [])[Number(el.dataset.i)]; if (!x) break; const it = { root: t.root, path: x.path, name: x.name, kind: x.kind };
          // läuft der Player schon, hinten anhängen – sonst nur sammeln (nichts abspielen)
          const vw = $(".fm-viewer", R);
          if (!vw.hidden && V.mode === "player") { V.list.push(it); showItem(curTime()); toast("An die laufende Warteschlange angehängt"); break; }
          fm.mq = fm.mq || LS.get("mq", []);
          const k2 = fm.mq.findIndex((y) => y.root === it.root && y.path === it.path);
          if (k2 >= 0) { fm.mq.splice(k2, 1); toast("Aus der Playlist entfernt"); } else { fm.mq.push(it); toast(`Zur Playlist hinzugefügt (${fm.mq.length})`); }
          LS.set("mq", fm.mq); renderPane(i); break; }
        case "m-queue-all": { e.stopPropagation(); const its = (t._mediaOrder || []).map((x) => ({ root: t.root, path: x.path, name: x.name, kind: x.kind })); if (!its.length) break;
          fm.mq = fm.mq || LS.get("mq", []);
          const has = (it) => fm.mq.some((y) => y.root === it.root && y.path === it.path);
          const vw = $(".fm-viewer", R);
          if (its.every(has)) { fm.mq = fm.mq.filter((y) => !its.some((it) => it.root === y.root && it.path === y.path)); toast(`${its.length} aus der Playlist entfernt`); }
          else {
            const add = its.filter((it) => !has(it)); fm.mq.push(...add);
            if (!vw.hidden && V.mode === "player") { V.list.push(...add); showItem(curTime()); }
            toast(`${add.length} zur Playlist hinzugefügt (${fm.mq.length})`);
          }
          LS.set("mq", fm.mq); renderPane(i); break; }
        case "mq-del": { e.stopPropagation(); fm.mq.splice(Number(el.dataset.i), 1); LS.set("mq", fm.mq); renderPane(i); break; }
        case "mq-clear": fm.mq = []; LS.set("mq", []); renderPane(i); break;
        case "mq-play": if (fm.mq && fm.mq.length) viewer(fm.mq.slice(), 0, { mode: "player" }); break;
        case "mq-save": {
          if (!fm.mq || !fm.mq.length) break;
          const n = await askText("Name der Playlist", "Meine Playlist", "Speichern"); if (!n) break;
          try { await api("fm/playlist", { name: n, items: fm.mq.map((x) => ({ root: x.root, path: x.path, name: x.name })) });
            fm.playlists = (await api("fm/playlists")).playlists; fm.mq = []; LS.set("mq", []); toast("Playlist gespeichert"); renderPane(i); } catch (err) { toast("Fehler: " + err.message); }
          break; }
        case "pl-play": if (e.target.closest("[data-a=pl-del]")) break; { const p = fm.playlists.find((x) => x.id === el.dataset.id); if (p && p.items.length) viewer(p.items.map((x) => Object.assign({ kind: /\.(mp4|m4v|mov|mkv|webm|avi)$/i.test(x.path) ? "video" : "audio" }, x)), 0, { mode: "player" }); break; }
        case "pl-del": e.stopPropagation(); if (confirm("Playlist löschen?")) { await api("fm/playlist_delete", { id: el.dataset.id }).catch(() => {}); fm.playlists = (await api("fm/playlists")).playlists; renderPane(i); } break;
        case "itab": fm.itab = el.dataset.v; renderInfo(); break;
        case "itabs-cfg": {
          const v = await menu(e.clientX, e.clientY, Object.entries(ITABS).map(([k, l]) => [k, fm.itabs.includes(k) ? "star" : "plus", l]));
          if (v) { fm.itabs = fm.itabs.includes(v) ? fm.itabs.filter((x) => x !== v) : Object.keys(ITABS).filter((k) => fm.itabs.includes(k) || k === v); if (!fm.itabs.length) fm.itabs = ["general"]; LS.set("itabs", fm.itabs); renderInfo(); }
          break;
        }
        case "vrestore": {
          const d = fm.infoData;
          const r = await modal(`<h3>Diese Version wiederherstellen?</h3>
            <div class="fm-mact col"><button class="fm-btn primary" data-r="copy">Als Kopie daneben speichern</button><button class="fm-btn" data-r="replace">Aktuelle Datei ersetzen</button><button class="fm-btn" data-r="cancel">Abbrechen</button></div>`);
          if (!r) break;
          try { await api("versions/restore", { pool: d.root.slice(5), path: d.path, snap: el.dataset.snap, mode: r.v }); toast("Wiederhergestellt"); } catch (err) { toast("Fehler: " + err.message); }
          fm.infoData = null; reloadAll(); loadInfo(); break;
        }
        case "selnone": t.sel.clear(); renderAll(); loadInfo(); break;
        case "v-close": closeViewer(); break;
        case "v-rawshow": { const c = V.list[V.i]; if (c) { c.showRaw = !c.showRaw; showItem(); } break; }
        case "v-toplayer": { const cur = V.list[V.i]; const at = curTime(); V.gallery = { list: V.list, i: V.i }; V.list = [cur]; V.i = 0; V.mode = "player"; clearInterval(V.slide); V.slide = null; showItem(at); break; }
        case "v-togallery": { const cur = V.list[V.i]; const at = curTime(); if (V.gallery) { V.list = V.gallery.list; V.i = Math.max(0, V.list.indexOf(cur)); if (V.i < 0 || V.list[V.i] !== cur) { V.list = [cur]; V.i = 0; } } V.mode = "gallery"; showItem(at); break; }
        case "v-prev": step(-1); break;
        case "v-next": step(1); break;
        case "v-go": V.i = Number(el.dataset.i); showItem(); break;
        case "v-slide": toggleSlide(); break;
        case "v-shuffle": V.shuffle = !V.shuffle; if (V.shuffle) shuffleRest(); showItem(); break;
        case "v-repeat": V.repeat = !V.repeat; showItem(); break;
        case "v-mini": if (V.win) setWin(false); $(".fm-viewer", R).classList.add("mini");
          if (V.hist) { V.hist = false; V.skipPop = true; try { history.back(); } catch (e2) { V.skipPop = false; } } break;
        case "v-max": $(".fm-viewer", R).classList.remove("mini");
          if (!V.hist) { try { history.pushState(Object.assign({}, history.state, { fmViewer: 1 }), ""); V.hist = true; } catch (e2) { /* egal */ } } break;
        case "vs-pp": { const m2 = curMedia(); if (m2) { m2.paused ? m2.play() : m2.pause(); } break; }
        case "v-pp": { const m2 = curMedia(); if (m2) { m2.paused ? m2.play() : m2.pause(); } break; }
        case "v-win": setWin(!V.win); break;
        case "undo": if (window.undoLast) window.undoLast(); break;
        case "v-q": toggleQ(); break;
        case "v-scale": {
          const cur = LS.get("vscale", "fit");
          const nx = VSC[(VSC.indexOf(cur) + 1) % VSC.length]; LS.set("vscale", nx);
          const st = $(".fm-viewer .fm-vstage", R); if (st) { st.classList.remove(...VSC.map((k) => "vsc-" + k)); st.classList.add("vsc-" + nx); }
          el.querySelector("span").textContent = VSCALE[nx]; break;
        }
        case "v-full": playerFull(); break;
        case "v-savepl": {
          const n = await askText("Name der Playlist", "", "Speichern"); if (!n) break;
          try { await api("fm/playlist", { name: n, items: V.list.map((x) => ({ root: x.root, path: x.path, name: x.name })) }); fm.playlists = (await api("fm/playlists")).playlists; toast("Playlist gespeichert"); } catch (err) { toast("Fehler: " + err.message); }
          break;
        }
        default:
          if (a.startsWith("q-")) doAction(a.slice(2), fm.active);
      }
    });
    R.addEventListener("dblclick", (e) => {
      const row = e.target.closest(".fm-body [data-rel]"); if (!row || e.target.closest("[data-a=cb],[data-a=subtog]")) return;
      const i = paneOf(row), t = tab(i);
      const x = filesOf(t).find((y) => y.rel === row.dataset.rel);
      if (x) openItem(t, x, i);
    });
    R.addEventListener("contextmenu", async (e) => {
      if (e.target.closest(".fm-dh")) { e.preventDefault(); colMenu(e); return; }   // Spaltenkopf: Spaltenauswahl
      // Abspiel-Knöpfe (Playlist, „Alle abspielen“, gespeicherte Playlists): in neuem Browser-Tab oder Fenster
      const pb = e.target.closest("[data-a=mq-play], [data-a=m-all], [data-a=m-shuffle], [data-a=pl-play], [data-a=pl-folder]");
      if (pb) {
        e.preventDefault(); e.stopPropagation();
        const i = paneOf(pb), t = tab(i); const a = pb.dataset.a; let list = [];
        if (a === "mq-play") list = (fm.mq || []).slice();
        else if (a === "pl-play") { const p = (fm.playlists || []).find((x) => x.id === pb.dataset.id); list = p ? p.items.map((x) => Object.assign({ kind: /\.(mp4|m4v|mov|mkv|webm|avi)$/i.test(x.path) ? "video" : "audio" }, x)) : []; }
        else if (a === "m-play") { const x = (t._mediaOrder || [])[Number(pb.dataset.i)]; if (x) list = [{ root: t.root, path: x.path, name: x.name, kind: x.kind }]; }
        else list = (t._mediaOrder || []).map((x) => ({ root: t.root, path: x.path, name: x.name, kind: x.kind }));
        if (!list.length) return;
        const v = await menu(e.clientX, e.clientY, [["xtab", "external", "In neuem Browser-Tab abspielen"], ["xwin", "winfull", "In neuem Fenster abspielen"]]);
        if (v) openExtern({ t: "view", list, i: 0, mode: "player", dir: { root: t.root, path: t.path } }, v === "xwin");
        return;
      }
      const tn = e.target.closest(".fm-side [data-root]");
      if (tn) { e.preventDefault(); treeMenu(e, tn.dataset.root, tn.dataset.path); return; }
      const b = e.target.closest(".fm-body"); if (!b) return;
      e.preventDefault();
      const i = paneOf(b); fm.active = i;
      const row = e.target.closest("[data-rel]");
      if (PHONE() && row) { const t = tab(i); t.sel.add(row.dataset.rel); t.anchor = row.dataset.rel; if (navigator.vibrate) navigator.vibrate(15); renderPane(i); updateSel(i); return; }
      itemMenu(e, i, row ? row.dataset.rel : null);
    });
    // Suche (Index für Pools, live für andere Platten)
    R.addEventListener("input", (e) => {
      if (e.target.dataset.a === "vthumb") { LS.set("vthumbMax", +e.target.value); for (let k = 0; k < fm.split; k++) renderPane(k); return; }
      if (e.target.dataset.a !== "search") return;
      const i = paneOf(e.target), t = tab(i), v = e.target.value.trim();
      clearTimeout(t._st);
      t._st = setTimeout(async () => {
        if (!v) { t.search = null; renderPane(i); focusSearch(i); return; }
        try { const r = await api("fm/search?" + q({ root: t.root, path: t.path, q: v })); if (e.target.value.trim() !== v) return; t.search = Object.assign(r, { q: v }); t.sel.clear(); if (t.view === "photos" || t.view === "media") t.view = "details"; } catch (err) { toast("Fehler: " + err.message); }
        renderPane(i); renderActbar(); focusSearch(i);
      }, 300);
    });
    const focusSearch = (i) => { const inp = $(`.fm-pane[data-pane="${i}"] input[data-a=search]`, R) || $(".fm-top input[data-a=search]", R); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } };
    $(".fm-upl-input", R).addEventListener("change", (e) => {
      const i = Number(e.target.dataset.pane || fm.active), t = tab(i);
      const files = [...e.target.files]; e.target.value = "";
      if (files.length) upload(files, { root: t.root, path: t.path });
    });
    layoutDnD(R);
    // Ziehen & Ablegen
    let drag = null, favDrag = null;
    // Spalten im Kopf per Ziehen umsortieren (wie im Explorer)
    // Tabs zwischen den Spalten (oder innerhalb einer Spalte) verschieben
    let tabDrag = null;
    R.addEventListener("dragstart", (e) => {
      const tb = e.target.closest && e.target.closest(".fm-tab[draggable]");
      if (!tb) return;
      tabDrag = { i: paneOf(tb), k: Number(tb.dataset.k) };
      e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/x-rp-tab", "1");
      e.stopImmediatePropagation();
    }, true);
    R.addEventListener("dragover", (e) => {
      if (!tabDrag) return;
      const bar = e.target.closest(".fm-tgrp, .fm-tabs, .fm-pane"); if (!bar) return;
      e.preventDefault(); e.stopImmediatePropagation(); e.dataTransfer.dropEffect = "move";
      R.querySelectorAll(".tab-drop, .tab-before, .tab-dragging, .tab-end").forEach((x) => x.classList.remove("tab-drop", "tab-before", "tab-dragging", "tab-end"));
      const tabs = bar.classList.contains("fm-tabs") ? bar : bar.querySelector(".fm-tabs"); if (tabs) tabs.classList.add("tab-drop");
      const src = R.querySelector(`.fm-pane[data-pane="${tabDrag.i}"] .fm-tab[data-k="${tabDrag.k}"]`); if (src) src.classList.add("tab-dragging");
      // Einfügestelle als Strich vor der Ziel-Registerkarte (wie in Windows), sonst am Ende
      // ganze Zielspalte hervorheben (wie bei Arke)
      const gp = e.target.closest(".fm-tgrp"); const pn = gp ? R.querySelector(`.fm-pane[data-pane="${gp.dataset.paneI}"]`) : e.target.closest(".fm-pane");
      if (pn) pn.classList.add("tab-drop"); if (gp) gp.classList.add("tab-drop");
    }, true);
    R.addEventListener("drop", (e) => {
      if (!tabDrag) return;
      e.preventDefault(); e.stopImmediatePropagation();
      const gp = e.target.closest(".fm-tgrp"); const pn = gp || e.target.closest(".fm-pane"); const from = tabDrag; tabDrag = null;
      R.querySelectorAll(".tab-drop, .tab-before, .tab-dragging, .tab-end").forEach((x) => x.classList.remove("tab-drop", "tab-before", "tab-dragging", "tab-end"));
      if (!pn) return;
      const to = paneOf(pn); const tgt = e.target.closest(".fm-tab");
      const src = pane(from.i), dst = pane(to);
      let at = tgt && paneOf(tgt) === to ? Number(tgt.dataset.k) : dst.tabs.length;
      if (from.i === to && (at === from.k || at === from.k + 1)) return;
      const [t] = src.tabs.splice(from.k, 1);
      if (from.i === to && at > from.k) at--;
      dst.tabs.splice(at, 0, t); dst.cur = at;
      if (!src.tabs.length) src.tabs.push(newTab(t.root, t.path));   // eine Spalte bleibt nie ohne Tab
      src.cur = Math.min(src.cur, src.tabs.length - 1);
      fm.active = to; saveLast(); renderAll(); loadInfo();
    }, true);
    R.addEventListener("dragend", () => { if (tabDrag) { tabDrag = null; R.querySelectorAll(".tab-drop, .tab-before, .tab-dragging, .tab-end").forEach((x) => x.classList.remove("tab-drop", "tab-before", "tab-dragging", "tab-end")); } }, true);
    let colDrag = null;
    R.addEventListener("dragstart", (e) => {
      const hc = e.target.closest && e.target.closest(".fm-hc[draggable]");
      if (!hc) return;
      colDrag = hc.dataset.col; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/x-rp-col", colDrag);
      e.stopImmediatePropagation();
    }, true);
    R.addEventListener("dragover", (e) => {
      if (!colDrag) return;
      const hc = e.target.closest(".fm-hc"); if (!hc) return;
      e.preventDefault(); e.stopImmediatePropagation(); e.dataTransfer.dropEffect = "move";
      R.querySelectorAll(".fm-hc.drop-col").forEach((x) => x !== hc && x.classList.remove("drop-col")); hc.classList.add("drop-col");
    }, true);
    R.addEventListener("drop", (e) => {
      if (!colDrag) return;
      e.preventDefault(); e.stopImmediatePropagation();
      const hc = e.target.closest(".fm-hc"); const to = hc && hc.dataset.col; const from = colDrag; colDrag = null;
      if (!to || to === from) { renderAll(); return; }
      const cols = fm.cols.filter((c) => c !== from);
      const at = to === "name" ? 0 : cols.indexOf(to);
      cols.splice(at < 0 ? cols.length : at, 0, from);
      fm.cols = cols; LS.set("cols", fm.cols); renderAll();
    }, true);
    R.addEventListener("dragend", () => { if (colDrag) { colDrag = null; renderAll(); } }, true);
    R.addEventListener("dragstart", (e) => {
      const fv = e.target.closest && e.target.closest("[data-fav]");
      if (fv) { favDrag = fv.dataset.fav; drag = null; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", favDrag); return; }
      const tn = e.target.closest && e.target.closest(".fm-side [data-root][data-path]");
      if (tn) { drag = { root: tn.dataset.root, items: [tn.dataset.path], pane: fm.active, fromTree: true }; R.classList.add("dragging"); e.dataTransfer.effectAllowed = "copyMove";
        e.dataTransfer.setData("application/x-rp-fm", JSON.stringify(drag)); return; }
      const row = e.target.closest("[data-rel]"); if (!row) return;
      const i = paneOf(row), t = tab(i);
      if (!t.sel.has(row.dataset.rel)) { t.sel = new Set([row.dataset.rel]); t.anchor = row.dataset.rel; updateSel(i); }
      drag = { root: t.root, items: withSubs(t, selItems(t)).map((x) => x.rel), pane: i };
      R.classList.add("dragging");
      e.dataTransfer.effectAllowed = "copyMove";
      e.dataTransfer.setData("application/x-rp-fm", JSON.stringify(drag));
      e.dataTransfer.setData("text/plain", drag.items.map(base).join("\n"));
      // Windows-App: verlässt der Zeiger das Fenster, übernimmt die App und legt echte Dateien ab (wie aus dem Explorer)
      if (window.rpHost) window.rpHost.postMessage({ cmd: "dragout", root: t.root, items: drag.items });
      const ghost = document.createElement("div"); ghost.className = "fm-ghost"; ghost.textContent = drag.items.length === 1 ? base(drag.items[0]) : drag.items.length + " Elemente";
      document.body.appendChild(ghost); e.dataTransfer.setDragImage(ghost, 10, 10); setTimeout(() => ghost.remove(), 0);
    });
    R.addEventListener("dragend", () => { if (window.rpHost) window.rpHost.postMessage({ cmd: "dragend" }); drag = null; favDrag = null; R.classList.remove("dragging"); R.querySelectorAll(".drop-on, .fav-ins").forEach((x) => x.classList.remove("drop-on", "fav-ins")); });
    const dropTarget = (e) => {
      const d = e.target.closest("[data-drop]"); if (!d) return null;
      if (favDrag && d.closest(".fm-favs")) return { el: d.closest(".fm-favs"), fav: true };
      const i = paneOf(d); const t = tab(i);
      const kind = d.dataset.drop;
      if (kind === "item") return { el: d, root: t.root, path: d.dataset.rel };
      if (kind === "pane") return { el: d, root: t.root, path: t.path, same: true, i };
      if (kind === "crumb") return { el: d, root: t.root, path: d.dataset.path };
      if (kind === "tree") return { el: d, root: d.dataset.root, path: d.dataset.path };
      if (kind === "fav") return { el: d, fav: true };
      if (kind === "trash") return { el: d, trash: true };
      if (kind === "tab") { const x = pane(i).tabs[Number(d.dataset.k)]; return { el: d, root: x.root, path: x.path }; }
      return null;
    };
    R.addEventListener("dragover", (e) => {
      const tg = dropTarget(e); if (!tg) return;
      if (tg.trash) { if (!drag) return; e.preventDefault(); e.dataTransfer.dropEffect = "move"; tg.el.classList.add("drop-on"); return; }
      if (tg.fav) {
        if (!drag && !favDrag) return; e.preventDefault(); e.dataTransfer.dropEffect = drag ? "copy" : "move";
        if (favDrag) {   // Reihenfolge ändern: Einfügestrich über dem Favoriten unter dem Zeiger
          const over = e.target.closest("[data-fav]");
          R.querySelectorAll(".fav-ins").forEach((x) => x !== over && x.classList.remove("fav-ins"));
          if (over && over.dataset.fav !== favDrag) over.classList.add("fav-ins");
        } else tg.el.classList.add("drop-on");
        return;
      }
      if (favDrag) return;
      const ext2 = !drag && [...(e.dataTransfer.types || [])].includes("Files");
      if (!drag && !ext2) return;
      if (drag && drag.items.includes(tg.path) && drag.root === tg.root) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = e.ctrlKey || e.altKey ? "copy" : e.shiftKey ? "move" : fm.drop === "move" ? "move" : "copy";
      R.querySelectorAll(".drop-on").forEach((x) => x !== tg.el && x.classList.remove("drop-on"));
      tg.el.classList.add("drop-on");
    });
    R.addEventListener("dragleave", (e) => { const d = e.target.closest("[data-drop]"); if (d && !d.contains(e.relatedTarget)) d.classList.remove("drop-on"); });
    R.addEventListener("drop", async (e) => {
      const tg = dropTarget(e); if (!tg) return;
      e.preventDefault();
      R.querySelectorAll(".drop-on").forEach((x) => x.classList.remove("drop-on"));
      if (tg.trash) {   // auf den roten Papierkorb gezogen: löschen (mit der üblichen Rückfrage)
        const src = drag; drag = null; R.classList.remove("dragging"); if (!src || !src.items.length) return;
        let i = src.pane ?? fm.active;
        if (src.fromTree) { const p0 = src.items[0]; if (!p0) return; await go(src.root, parent(p0), i); }
        const t = tab(i); t.sel = new Set(src.items); t.anchor = src.items[0]; updateSel(i);
        return doAction("del", i);
      }
      if (tg.fav) {   // in den Favoritenbereich gezogen: Ordner anheften (oder Favoriten umsortieren)
        if (favDrag) { drag = null; const from = fm.favs.findIndex((f) => f.root + "|" + f.path === favDrag); const over = e.target.closest("[data-fav]");
          const to = over ? fm.favs.findIndex((f) => f.root + "|" + f.path === over.dataset.fav) : fm.favs.length - 1;
          if (from >= 0 && to >= 0 && from !== to) { const [x] = fm.favs.splice(from, 1); fm.favs.splice(to, 0, x); LS.set("favs", fm.favs); renderSide(); }
          favDrag = null; return; }
        const src = drag || (() => { try { return JSON.parse(e.dataTransfer.getData("application/x-rp-fm") || "null"); } catch (err) { return null; } })();
        drag = null; if (!src) return;
        const t0 = tab(src.pane ?? fm.active);
        let n = 0;
        for (const p of src.items) {
          const it = filesOf(t0).find((x) => x.rel === p);
          if (it && !it.dir) continue;
          if (!fm.favs.some((f) => f.root === src.root && f.path === p)) { fm.favs.push({ root: src.root, path: p, name: p ? base(p) : rootOf(src.root).name }); n++; }
        }
        LS.set("favs", fm.favs); renderSide();
        toast(n ? "An Favoriten angeheftet" : "Nur Ordner lassen sich anheften");
        return;
      }
      if (isLib(tg.root)) {   // auf einen Film, eine Serie oder einen Darsteller gezogen
        let s2 = drag; drag = null;
        if (!s2) { try { s2 = JSON.parse(e.dataTransfer.getData("application/x-rp-fm") || "null"); } catch (err) { s2 = null; } }
        if (!s2) return toast("Bitte die Dateien zuerst auf den Server laden und dann aus dem Dateimanager hierher ziehen");
        if (s2.root === tg.root) return toast("Das liegt schon hier");
        if (rootOf(s2.root).local) return toast("Dateien von diesem Gerät bitte zuerst auf den Server laden (z. B. in Downloads) und dann von dort hierher ziehen");
        return transfer("move", s2.items.map((p) => ({ root: s2.root, path: p })), { root: tg.root, path: tg.path });
      }
      if (!rootOf(tg.root).writable) return toast("Ziel ist schreibgeschützt");
      let src = drag;
      if (!src) { try { src = JSON.parse(e.dataTransfer.getData("application/x-rp-fm") || "null"); } catch (err) { src = null; } }
      if (src) {
        drag = null;
        if (tg.same && src.root === tg.root && src.items.every((p) => parent(p) === tg.path)) return;
        return dropTransfer(src, { root: tg.root, path: tg.path }, e);
      }
      if (e.dataTransfer.files && e.dataTransfer.files.length) {
        const files = await filesFromDrop(e.dataTransfer);
        if (files.length) upload(files, { root: tg.root, path: tg.path });
      }
    });
    // Tastatur im Player: Leertaste/K Start/Pause, ←/→ 5 s springen (J/L 10 s), ↑/↓ Lautstärke, M stumm, 0–9 Position,
    // Bild auf/ab bzw. N/P vorheriger/nächster Titel. Bei Bildern bleiben ←/→ Blättern und Leertaste Diashow.
    function mediaKey(e, vw) {
      const m = curMedia(vw);
      if (e.target.matches && e.target.matches("input,textarea,select")) return false;
      if (e.key === "PageDown" || (!e.ctrlKey && (e.key === "n" || e.key === "N"))) { step(1); return true; }
      if (e.key === "PageUp" || (!e.ctrlKey && (e.key === "p" || e.key === "P"))) { step(-1); return true; }
      if (!m || e.ctrlKey || e.metaKey || e.altKey) return false;
      const k = e.key, dur = isFinite(m.duration) ? m.duration : 0;
      const seek = (d) => { m.currentTime = Math.max(0, Math.min(dur || m.currentTime + d, m.currentTime + d)); osd((d > 0 ? "+" : "−") + Math.abs(d) + " s"); };
      if (k === " " || k === "k" || k === "K") { if (m.paused) m.play().catch(() => {}); else m.pause(); osd(m.paused ? "Pause" : "Wiedergabe"); return true; }
      if (k === "ArrowRight") { if (e.shiftKey) step(1); else seek(5); return true; }
      if (k === "ArrowLeft") { if (e.shiftKey) step(-1); else seek(-5); return true; }
      if (k === "l" || k === "L") { seek(10); return true; }
      if (k === "j" || k === "J") { seek(-10); return true; }
      if (k === "ArrowUp" || k === "ArrowDown") { m.muted = false; m.volume = Math.max(0, Math.min(1, Math.round((m.volume + (k === "ArrowUp" ? 0.05 : -0.05)) * 100) / 100)); osd("Lautstärke " + Math.round(m.volume * 100) + " %"); return true; }
      if (k === "m" || k === "M") { m.muted = !m.muted; osd(m.muted ? "Stumm" : "Ton an"); return true; }
      if (/^[0-9]$/.test(k) && dur) { m.currentTime = dur * Number(k) / 10; osd(k + "0 %"); return true; }
      return false;
    }
    function osd(txt) {
      const vw = $(".fm-viewer", R); if (!vw) return;
      let o = $(".fm-osd", vw); if (!o) { o = document.createElement("div"); o.className = "fm-osd"; vw.appendChild(o); }
      o.textContent = txt; o.classList.add("on"); clearTimeout(o._t); o._t = setTimeout(() => o.classList.remove("on"), 900);
    }
    // Player-Tasten in der Einfangphase: vor den eingebauten Tasten des Video-Elements (sonst doppelt)
    document.addEventListener("keydown", (e) => {
      if (state.tab !== "files" || !fm.inited) return;
      const vw = $(".fm-viewer", R);
      if (!vw || vw.hidden || vw.classList.contains("mini")) return;
      if (mediaKey(e, vw)) { e.preventDefault(); e.stopPropagation(); }
    }, true);
    // Tastatur
    document.addEventListener("keydown", (e) => {
      if (state.tab !== "files" || !fm.inited) return;
      if (window.fmEditorBusy && window.fmEditorBusy()) return;
      const vw = $(".fm-viewer", R);
      if (!vw.hidden && !vw.classList.contains("mini")) {
        if (e.key === "Escape" && $(".fm-viewer.immersive", root())) { setImmersive(false); e.preventDefault(); }
        else if (e.key === "Escape" && !document.fullscreenElement && V.win) { setWin(false); e.preventDefault(); }
        else if (e.key === "Escape" && !document.fullscreenElement) { closeViewer(); e.preventDefault(); }
        else if (e.key === "ArrowRight") step(1); else if (e.key === "ArrowLeft") step(-1);
        else if (e.key === "f" || e.key === "F") $("[data-a=v-full]", vw).click();
        else if (e.key === "w" || e.key === "W") setWin(!V.win);
        else if (e.key === "q" || e.key === "Q") toggleQ();
        else if (e.key === " " && V.list[V.i] && V.list[V.i].kind === "image") { e.preventDefault(); toggleSlide(); }
        return;
      }
      if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.matches("input,textarea")) {
        e.preventDefault(); if (e.key === "ArrowLeft") backAction(fm.active); else fwdAction(fm.active); return;
      }
      if (!$(".fm-modal", R).hidden || e.target.matches("input,select,textarea") || document.querySelector("dialog[open]")) return;
      if (!$(".fm-menu", R).hidden && e.key === "Escape") return closeMenu();
      if (fm.layoutEdit && e.key === "Escape") { e.preventDefault(); return layoutEnd(false); }
      const i = fm.active, t = tab(i); if (!t) return;
      const ctrl = e.ctrlKey || e.metaKey;
      const s = selItems(t);
      if (ctrl && (e.key.toLowerCase() === "p" || (e.key.toLowerCase() === "l" && !e.shiftKey))) { e.preventDefault(); quickJump(); return; }
      if (ctrl && e.key.toLowerCase() === "a") { e.preventDefault(); selectAll(i); }
      else if (ctrl && (e.key.toLowerCase() === "c" || e.key.toLowerCase() === "x") && s.length) {
        e.preventDefault(); const cut = e.key.toLowerCase() === "x" && t.writable;
        fm.clip = { op: cut ? "move" : "copy", root: t.root, items: withSubs(t, s).map((x) => ({ root: t.root, path: x.rel })) };
        toast(cut ? "Ausgeschnitten – mit Strg+V einfügen" : "Kopiert – mit Strg+V einfügen"); renderAll();
      } else if (ctrl && e.key.toLowerCase() === "v") { e.preventDefault(); paste(i); }
      else if (e.key === "Delete" && s.length) { e.preventDefault(); doAction("del", i); }
      else if (e.key === "F2" && s.length === 1) { e.preventDefault(); doAction("rename", i); }
      else if (e.key === "Enter" && s.length === 1) { e.preventDefault(); openItem(t, s[0], i); }
      else if (e.key === "Backspace") { e.preventDefault(); backAction(i); }
      else if (e.altKey && e.key === "ArrowUp") { if (t.path) { e.preventDefault(); go(t.root, parent(t.path), i); } }
      else if (e.key === "Escape") { t.sel.clear(); renderAll(); }
      else if (e.key === "Tab" && fm.split > 1) { e.preventDefault(); fm.active = (i + (e.shiftKey ? fm.split - 1 : 1)) % fm.split; renderAll(); loadInfo(); }
      else if (["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"].includes(e.key) && !["photos", "media"].includes(t.view)) {
        const order = visible(t).filter((x) => !x.head).map((x) => x.rel); if (!order.length) return;
        let step2 = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
        if (t.view === "tiles" && (e.key === "ArrowLeft" || e.key === "ArrowRight")) step2 = e.key === "ArrowRight" ? 1 : -1;
        else if (t.view === "tiles") { const body2 = $(`.fm-pane[data-pane="${i}"] .fm-tiles`, R); const first = body2 && body2.querySelector(".fm-tile"); const per = first ? Math.max(1, Math.floor(body2.clientWidth / first.offsetWidth)) : 1; step2 *= per; }
        if (!step2) return;
        e.preventDefault();
        const cur = order.indexOf(t.anchor); const n = Math.max(0, Math.min(order.length - 1, cur < 0 ? 0 : cur + step2));
        t.sel = e.shiftKey ? new Set([...t.sel, order[n]]) : new Set([order[n]]); t.anchor = order[n];
        updateSel(i);
        const row = $(`.fm-pane[data-pane="${i}"] [data-rel="${CSS.escape(order[n])}"]`, R); if (row) row.scrollIntoView({ block: "nearest" });
      }
      // Buchstaben tippen springt zum passenden Eintrag (wie im Windows-Explorer):
      // schnell getippt = Namensanfang, derselbe Buchstabe mehrmals = nächster Eintrag mit diesem Buchstaben
      else if (!ctrl && !e.altKey && e.key.length === 1 && e.key !== " " && !["photos", "media"].includes(t.view)) {
        const items = visible(t).filter((x) => !x.head); if (!items.length) return;
        const now = Date.now(); const ta = fm.ta || (fm.ta = { s: "", t: 0 });
        ta.s = now - ta.t > 900 ? e.key.toLowerCase() : ta.s + e.key.toLowerCase(); ta.t = now;
        const norm = (x) => x.name.toLocaleLowerCase("de");
        const cur = Math.max(0, items.findIndex((x) => x.rel === t.anchor));
        const same = [...ta.s].every((c) => c === ta.s[0]);
        let hit = -1;
        if (same) {   // gleicher Buchstabe: ab dem nächsten Eintrag weitersuchen
          for (let k = 1; k <= items.length; k++) { const j = (cur + k) % items.length; if (norm(items[j]).startsWith(ta.s[0])) { hit = j; break; } }
        }
        if (hit < 0) for (let k = 0; k < items.length; k++) { const j = (cur + k) % items.length; if (norm(items[j]).startsWith(ta.s)) { hit = j; break; } }
        if (hit < 0) return;
        e.preventDefault();
        const rel = items[hit].rel; t.sel = new Set([rel]); t.anchor = rel; updateSel(i);
        const row = $(`.fm-pane[data-pane="${i}"] [data-rel="${CSS.escape(rel)}"]`, R); if (row) row.scrollIntoView({ block: "nearest" });
        loadInfo();
      }
    });
    const mouseNav = (e) => {
      if (state.tab !== "files" || (e.button !== 3 && e.button !== 4) || (window.fmEditorBusy && window.fmEditorBusy())) return;
      e.preventDefault(); e.stopPropagation();
      if (e.type !== "mouseup") return;
      const p = e.target.closest && e.target.closest(".fm-pane"); const i = p ? Number(p.dataset.pane) : fm.active;
      if (e.button === 3) backAction(i); else fwdAction(i);
    };
    ["mousedown", "mouseup", "auxclick"].forEach((ev) => document.addEventListener(ev, mouseNav, true));
    document.addEventListener("fullscreenchange", () => { const v = $(".fm-viewer", R); if (v) v.classList.toggle("fs", !!document.fullscreenElement); });
  }

  // Klicks auf der Seite „Übertragungen“
  document.addEventListener("click", async (e) => {
    const sec = e.target.closest("#tab-xfer"); if (!sec) return;
    const el = e.target.closest("[data-a]"); if (!el) return;
    const a = el.dataset.a; const id = el.dataset.id;
    if (a === "job-tog") { if (e.target.closest("button")) return; fm.jobOpen[id] = !fm.jobOpen[id]; if (fm.jobOpen[id]) { renderXferPage(); await loadJobFiles(id); } renderXfer(); return; }
    if (a === "pfilt") { fm.pageFilter = el.dataset.v; renderXferPage(); return; }
    if (a === "job-cancel") await api("fm/cancel", { id }).catch(() => {});
    else if (a === "job-pause" || a === "job-resume") await api("fm/pause", { id, on: a === "job-pause" }).catch(() => {});
    else if (a === "job-up") await api("fm/move_up", { id }).catch(() => {});
    else if (a === "xfer-par") await api("fm/parallel", { on: el.checked }).catch(() => {});
    else if (a === "xfer-pauseall" || a === "xfer-resumeall") await api("fm/pause", { all: true, on: a === "xfer-pauseall" }).catch(() => {});
    else if (a === "xfer-clear") { await api("fm/clear_done", {}).catch(() => {}); fm.uploads = fm.uploads.filter((u) => !u.done); }
    else return;
    pollJobs(true);
  });
  window.fmKit = { root, svg, modal, askText, fmtBytes, rootName: (id) => rootOf(id).name };
  window.fmAfterChange = () => settle();
  window.fmOpenRoot = async (root, path = "") => { if (!fm.inited) return; await loadRoots(); if (fm.roots.some((r) => r.id === root)) await go(root, path, fm.active || 0); };
  window.fmReloadAll = () => { if (fm.inited) reloadAll(true, true); };
  window.fmApplyLook = () => { fm.theme = LS.get("theme", null); applyLook(); if (fm.inited && fm.panes && fm.panes.length) try { renderTop(); } catch (e) { /* noch nicht bereit */ } renderXferPage(); };
  window.fmRenderTop = () => { if (fm.inited) renderTop(); };
  window.renderXferPage = () => { renderXferPage(); pollJobs(true); };
  setTimeout(() => pollJobs(), 1500);   // auch ohne geöffneten Dateimanager: Reiter „Übertragungen“ ein-/ausblenden

  // ------------------------------------------------------------ Einstieg aus app.js
  window.renderFiles = async () => {
    if (!fm.inited) { await init(); historyGuard(); return; }
    historyGuard();
    fitHeight();
    const before = JSON.stringify(fm.roots.map((r) => [r.id, r.mounted]));
    await loadRoots();
    if (JSON.stringify(fm.roots.map((r) => [r.id, r.mounted])) !== before) { fm.treeCache = {}; renderSide(); }
    // Ordner still aktualisieren, wenn gerade nichts offen ist (z. B. Änderungen über SMB)
    const busy = !$(".fm-modal", root()).hidden || !$(".fm-menu", root()).hidden || document.querySelector(".fm .drop-on") || document.activeElement && document.activeElement.matches(".fm input");
    if (!busy && !document.hidden && $(".fm-viewer", root()).hidden) { await reloadAll(true, false); revalidateTree(); }
  };
  // Zurück ins Fenster (z. B. nach Löschen/Verschieben im Windows-Explorer): Ordner und Seitenleiste sofort auffrischen
  const onBack = () => { if (!fm.inited || document.hidden || state.tab !== "files") return; if (Date.now() - (fm._backAt || 0) < 3000) return; fm._backAt = Date.now(); reloadAll(true, false).then(revalidateTree); };
  window.addEventListener("focus", onBack);
  document.addEventListener("visibilitychange", onBack);
})();

// Aktionsleiste: Mausrad schiebt sie seitlich, wenn sie nicht ganz passt
document.addEventListener("wheel", (e) => { const ab = e.target.closest && e.target.closest(".fm-actbar"); if (ab && ab.scrollWidth > ab.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) { ab.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });

// Windows-App, Dateimanager ohne Titelleiste: Tab-Zeile ist die Titelleiste, Fensterknöpfe oben rechts (wie im Explorer)
window.rpFrame = (state) => {
  const H = document.documentElement;
  const first = !H.classList.contains("frameless");
  H.classList.add("frameless");
  if (first && window.fmApplyLook) setTimeout(() => window.fmApplyLook(), 0);
  H.dataset.winmax = state === "max" ? "1" : "";
  let c = document.querySelector(".rp-caps");
  if (!c) {
    c = document.createElement("div"); c.className = "rp-caps";
    const b = (a, t, g) => `<button data-win="${a}" title="${t}"><i>${g}</i></button>`;
    c.innerHTML = b("min", "Minimieren", "&#xE921;") + b("max", "Maximieren", "&#xE922;") + b("close", "Schließen", "&#xE8BB;");
    c.addEventListener("click", (e) => { const x = e.target.closest("[data-win]"); if (x && window.chrome && chrome.webview) chrome.webview.postMessage({ cmd: "win", a: x.dataset.win }); });
    document.body.appendChild(c);
    const drag = document.createElement("div"); drag.className = "rp-dragstrip"; document.body.appendChild(drag);
  }
  const mx = c.querySelector('[data-win="max"]');
  mx.title = state === "max" ? "Verkleinern" : "Maximieren";
  mx.querySelector("i").innerHTML = state === "max" ? "&#xE923;" : "&#xE922;";
};
