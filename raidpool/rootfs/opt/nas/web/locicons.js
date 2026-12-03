"use strict";
// RAIDPool – Symbole für Speicherorte (Server, Clouds, Gerät) und ihren Zustand.
// Eigene, vereinfachte Formen in der Farbe des Anbieters; je Dienst kann ein eigenes Bild hinterlegt werden.
(function () {
  const SV = {
    onedrive: { c: "#0f6cbd", k: "#0a4f8f", n: "OneDrive", o: "M6.3 18.5h11.4a4.3 4.3 0 0 0 .7-8.55A6.2 6.2 0 0 0 6.6 8.6 5 5 0 0 0 6.3 18.5z", d: "M7.4 13.2a3.6 3.6 0 0 1 3.4-2.9M13.3 9.2a4.4 4.4 0 0 1 3.9 2.9" },
    drive: { c: "#1e8e3e", k: "#146c2e", n: "Google Drive", o: "M9 4.5h6l7 12-3 4.5H5l-3-4.5z", d: "M9 4.5l6.2 10.8M15 4.5L8.8 15.3M2.4 16.5h19.2" },
    dropbox: { c: "#0061fe", k: "#0048bd", n: "Dropbox", o: "M3.5 8.5 12 4l8.5 4.5v7L12 20l-8.5-4.5z", d: "M3.5 8.5 12 13l8.5-4.5M12 13v7" },
    pcloud: { c: "#17a2b8", k: "#10798a", n: "pCloud", o: "M6 18.5h12a4 4 0 0 0 .2-8 6 6 0 0 0-11.6-.6A4.4 4.4 0 0 0 6 18.5z", d: "M10.6 17v-5.2M10.6 11.8h1.9a1.6 1.6 0 0 1 0 3.2h-1.9" },
    box: { c: "#0b5fd6", k: "#0846a0", n: "Box", o: "M4 5.5h16v13H4z", d: "M9 8.5v7M9 12.6a2.6 2.6 0 1 0 5.2 0 2.6 2.6 0 1 0-5.2 0" },
    server: { c: "#3d9df3", k: "#1f78c8", n: "Server", o: "M4 4h16v7H4zM4 13h16v7H4z", d: "M7.3 7.5h.01M7.3 16.5h.01M11 7.5h6M11 16.5h6" },
    pc: { c: "#6b7280", k: "#4b5160", n: "Dieser PC", o: "M3.5 4.5h17v11h-17z", d: "M6.5 12.5h11", x: "M8.5 19.5h7M12 15.5v4" },
    mobil: { c: "#6b7280", k: "#4b5160", n: "Mobil", o: "M7 3h10v18H7z", d: "M10.6 18h2.8M10.6 5.5h2.8" },
  };
  const BD = {
    sync: '<circle cx="8" cy="8" r="7.5" fill="#fff"/><path d="M12 7A4.2 4.2 0 0 0 4.6 5.2M4.2 3v2.6h2.6M4 9a4.2 4.2 0 0 0 7.4 1.8M11.8 13v-2.6H9.2" fill="none" stroke="#0f6cbd" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
    pin: '<circle cx="8" cy="8" r="7.6" fill="#13a10e"/><path d="M4.8 8.2l2.1 2.1 4.2-4.3" fill="none" stroke="#fff" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    ok: '<circle cx="8" cy="8" r="7" fill="#fff" stroke="#13a10e" stroke-width="1.4"/><path d="M4.8 8.2l2.1 2.1 4.2-4.3" fill="none" stroke="#13a10e" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
    diff: '<circle cx="8" cy="8" r="7.6" fill="#d13438"/><path d="M8 4.2v4.6M8 11.6h.01" stroke="#fff" stroke-width="1.9" stroke-linecap="round"/>',
    err: '<circle cx="8" cy="8" r="7.6" fill="#f7a400"/><path d="M8 4.2v4.6M8 11.6h.01" stroke="#fff" stroke-width="1.9" stroke-linecap="round"/>',
    wait: '<circle cx="8" cy="8" r="7" fill="#fff" stroke="#8a8f98" stroke-width="1.3"/><path d="M8 4.6V8l2.3 1.4" fill="none" stroke="#8a8f98" stroke-width="1.5" stroke-linecap="round"/>',
    half: '<circle cx="8" cy="8" r="7" fill="#fff" stroke="#c98a00" stroke-width="1.3"/><path d="M8 1a7 7 0 0 1 0 14z" fill="#c98a00"/>',
  };
  const STXT = { full: "vorhanden", line: "nur online", pin: "immer behalten", sync: "wird übertragen", wait: "wartet auf Abgleich", diff: "Abweichung – zwei Fassungen", err: "gerade nicht erreichbar", half: "teilweise" };
  const R = 'stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"';
  const icons = {};   // eigene Bilder je Dienst (Daten-URL)

  function G(s, st, size = 18) {
    const v = SV[s] || SV.onedrive;
    const fill = st === "line" ? "line" : st === "ghost" ? "ghost" : "full";
    const badge = ["pin", "sync", "wait", "diff", "err", "half"].includes(st) ? st : null;
    let inner;
    if (icons[s]) {
      inner = `<img src="${icons[s]}" alt="" style="width:${size}px;height:${size}px;display:block;${fill === "line" ? "opacity:.45;filter:grayscale(.3)" : fill === "ghost" ? "opacity:.2" : ""}">`;
    } else {
      const body = fill === "full" ? `<path d="${v.o}" fill="${v.c}" stroke="${v.k}" ${R}/><path d="${v.d}" fill="none" stroke="#fff" ${R}/>${v.x ? `<path d="${v.x}" fill="none" stroke="${v.k}" ${R}/>` : ""}`
        : fill === "line" ? `<path d="${v.o}" fill="none" stroke="${v.c}" ${R}/><path d="${v.d}" fill="none" stroke="${v.c}" ${R}/>${v.x ? `<path d="${v.x}" fill="none" stroke="${v.c}" ${R}/>` : ""}`
          : `<path d="${v.o} ${v.d} ${v.x || ""}" fill="none" stroke="#c4c8cf" stroke-dasharray="2.2 2" ${R}/>`;
      inner = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" style="display:block">${body}</svg>`;
    }
    const b = badge ? `<svg viewBox="0 0 16 16" style="position:absolute;right:-3px;bottom:-3px;width:${Math.round(size * 0.58)}px;height:${Math.round(size * 0.58)}px">${BD[badge]}</svg>` : "";
    return `<span class="rp-gl" style="position:relative;display:inline-block;width:${size}px;height:${size}px;flex:none">${inner}${b}</span>`;
  }
  function D(st, size = 16) {
    return `<span class="rp-gl" style="display:inline-block;width:${size}px;height:${size}px;flex:none"><svg viewBox="0 0 16 16" width="${size}" height="${size}" style="display:block">${BD[st === "pinned" || st === "pin" ? "pin" : "ok"]}</svg></span>`;
  }
  const names = {};   // Konto-ID → Name (für Erklärungen)

  /** Statusspalte für einen Eintrag: Gerät · Server · Clouds. x.loc (Server) und/oder x.cloud (Windows-App, PC-Cloudordner). */
  // feste Plätze, damit die Symbole untereinander bündig stehen: [Gerät] [Server] [Clouds …]
  function html(x, size = 18) {
    const parts = [];
    const tip = [];
    const gap = (w) => `<span style="display:inline-block;width:${w}px;height:${w}px;flex:none"></span>`;
    const devSlot = !!(x.cloud || window.rpHost);   // „dieses Gerät“ gibt es nur in der Windows-App und bei Cloud-Ordnern hier
    let dev = null;
    if (x.cloud === "local" || x.cloud === "pinned") dev = x.cloud;
    if (x.dev) dev = x.dev;
    if (dev) { parts.push(D(dev, size - 2)); tip.push((x.cloud ? "Dieser PC: " : "Dieses Gerät: ") + (dev === "pinned" ? "immer behalten" : "offline verfügbar")); }
    else if (devSlot) parts.push(gap(size - 2));
    if (x.cloud) {   // Ordner von OneDrive/Google Drive auf diesem PC (Status der jeweiligen App)
      const prov = x.cloudProv || "onedrive";
      parts.push(G(prov, x.cloud === "online" ? "line" : "full", size));
      tip.push((SV[prov] || SV.onedrive).n + (x.cloud === "online" ? ": nur online" : ": vorhanden"));
    }
    const l = x.loc;
    if (l) {
      if (l.s) {
        const st = l.d ? "diff" : l.s === "pin" ? "pin" : l.s === "half" ? "half" : "full";
        parts.push(G("server", st, size));
        tip.push("Server: " + (l.d ? "Abweichung – zwei Fassungen liegen nebeneinander" : l.s === "half" ? "einige Dateien nur online" : l.s === "pin" ? "immer behalten" : "vorhanden"));
      } else parts.push(gap(size));   // nur online: Platz des Servers frei lassen
      for (const c of l.c || []) {
        if (!c.p) { parts.push(gap(size)); continue; }
        parts.push(G(c.p, c.st, size));
        tip.push(`${names[c.a] || (SV[c.p] || {}).n || c.p}: ${STXT[c.st] || c.st}`);
      }
    }
    if (!tip.length) return "";
    return `<span class="rp-loc" title="${tip.join("\n").replace(/"/g, "&quot;")}" style="display:inline-flex;gap:4px;align-items:center;vertical-align:middle">${parts.join("")}</span>`;
  }
  window.rpLoc = { SV, G, D, html, icons, names,
    async load() {
      try {
        const s = await window.api("cloud/status");
        Object.keys(icons).forEach((k) => delete icons[k]); Object.assign(icons, s.icons || {});
        for (const a of s.accounts || []) names[a.id] = a.name;
      } catch (e) { /* ohne Cloud */ }
    } };
})();
