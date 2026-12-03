"use strict";
// RAIDPool – weitere Zugriffsarten: WebDAV, DLNA-Medienserver, NFS

const ax = { open: {}, dlna: null };
document.addEventListener("toggle", (e) => { if (e.target.id && e.target.id.startsWith("ax-")) ax.open[e.target.id] = e.target.open; }, true);

// Neueste Android-App bei GitHub (direkter Download für den QR-Code), sonst die Release-Seite
async function androidApk() {
  if (ax.apk && Date.now() - ax.apk.t < 3600e3) return ax.apk;
  const page = { url: "https://github.com/IngoPodolak/RAIDPool/releases?q=android&expanded=true", v: "", direct: false, t: Date.now() };
  try {
    const c = new AbortController(); setTimeout(() => c.abort(), 4000);
    const r = await fetch("https://api.github.com/repos/IngoPodolak/RAIDPool/releases?per_page=40", { signal: c.signal });
    const l = (await r.json()).filter((x) => /^android-v/.test(x.tag_name) && !x.draft && !x.prerelease);
    const n = (v) => v.replace("android-v", "").split(".").map((x) => +x || 0);
    l.sort((a, b) => { const x = n(a.tag_name), y = n(b.tag_name); return y[0] - x[0] || y[1] - x[1] || y[2] - x[2]; });
    const apks = l.length ? (l[0].assets || []).filter((x) => /\.apk$/.test(x.name) && !/play/.test(x.name)) : [];
    const a = apks.find((x) => /arm64/.test(x.name)) || apks[0];   // fast alle Handys: arm64
    ax.apk = a ? { url: a.browser_download_url, v: l[0].tag_name.replace("android-v", ""), direct: true, t: Date.now() } : page;
  } catch (e) { ax.apk = page; }
  return ax.apk;
}

window.accessHtml = async () => {
  let s;
  try { s = await api("access/status"); } catch (e) { return ""; }
  ax.st = s;
  const w = s.webdav; const d = s.dlna; const n = s.nfs; const mc = s.metacache;
  const badge = (on, run, err) => !on ? '<span class="badge">aus</span>' : err ? `<span class="badge bad" title="${esc(err)}">Fehler</span>` : run ? '<span class="badge ok">läuft</span>' : '<span class="badge warn">startet …</span>';
  const shares = sh.st ? sh.st.shares : [];
  let k = null; try { k = await api("mcp/status"); } catch (e) { /* älteres Backend */ }
  const apk = await androidApk();
  return `<h2 class="ih">${bico("net", "#3d9df3", true)} Weitere Zugriffsarten</h2><div class="card">
    <details class="settings" id="ax-mc" ${ax.open["ax-mc"] ? "open" : ""}><summary>⚡ Ordnerstruktur im Arbeitsspeicher – schneller Explorer ${mc.config.enabled ? '<span class="badge ok">an</span>' : '<span class="badge">aus</span>'}</summary>
      <p class="muted small">RAIDPool liest die Ordnerstruktur der Platten ein, während sie ohnehin laufen, und Linux hält sie bevorzugt im Arbeitsspeicher.
        Durchblättern und die Suche nach Dateinamen im Windows-Explorer kommen dann meist ohne Plattenzugriff aus – schlafende Platten bleiben im Schlaf.
        Nach einem Neustart oder bei knappem Speicher muss einmal neu gelesen werden. Die Suche im Inhalt von Dateien weckt die Platten weiterhin.</p>
      ${mc.disks.length ? `<div class="small">${fmtNum(mc.entries)} Einträge vorgehalten · ${mc.disks.map((x) => `${esc(x.disk)}: ${fmtNum(x.entries)} (${fmtTime(x.t)})`).join(" · ")}</div>` : '<div class="small muted">Noch nichts eingelesen – passiert, sobald die Platten laufen.</div>'}
      ${mc.config.enabled && mc.pressure != null && mc.pressure > 50 ? '<div class="small muted">Hinweis: Die Speicher-Bevorzugung konnte nicht gesetzt werden – es wirkt nur das Einlesen.</div>' : ""}
      <label class="row small"><input type="checkbox" id="ax-mc-en" ${mc.config.enabled ? "checked" : ""}> Ordnerstruktur im Arbeitsspeicher halten</label>
      <div class="row" style="justify-content:flex-end"><button class="btn primary" onclick="act(()=>api('access/metacache',{enabled:$('#ax-mc-en').checked}),'Gespeichert')">Speichern</button></div>
    </details>
    ${k ? `<details class="settings" id="ax-mcp" ${ax.open["ax-mcp"] ? "open" : ""} style="margin-bottom:12px"><summary>🤖 KI-Schnittstelle (MCP) und Windows-Suche ${badge(k.config.enabled, k.running, k.error)}</summary>
      <p class="muted small">Assistenten wie Claude, ChatGPT oder Gemini CLI können dann Dateien suchen („die Excel-Datei von gestern“), Dokumente lesen,
        im Inhalt suchen und den Zustand des NAS abfragen – direkt, ohne Browser. Suchen laufen über den Index, ohne Plattenzugriff. Standard: nur lesen.</p>
      <label class="row small"><input type="checkbox" id="ax-k-en" ${k.config.enabled ? "checked" : ""}> KI-Schnittstelle einschalten</label>
      <label class="row small"><input type="checkbox" id="ax-k-act" ${k.config.actions ? "checked" : ""}> Aktionen erlauben (Links, Aufträge, Einstellungen – Löschen nie)</label>
      <div class="settings-grid"><div class="field"><label>Port</label><input type="number" id="ax-k-port" value="${k.config.port}"></div>
        <div class="field"><label>Öffentliche Adresse (z. B. über Cloudflare-Tunnel)</label><input type="text" id="ax-k-pub" value="${esc(k.config.public_url || "")}" placeholder="https://nas-ki.example.com"></div></div>
      ${k.url_local ? `<div class="small" style="margin-top:6px">Adresse für den Assistenten (enthält den geheimen Schlüssel – nicht weitergeben):</div>
        ${k.url_public ? `<div class="mono small" style="user-select:all;word-break:break-all">${esc(k.url_public)}</div>` : ""}
        <div class="mono small muted" style="user-select:all;word-break:break-all">${esc(k.url_local)} (nur im Heimnetz)</div>
        <div class="small" style="margin-top:8px"><b>Windows-Suche:</b> <a href="${esc(k.opensearch)}" target="_blank" rel="noopener">RAIDPool-Suche herunterladen</a> und öffnen –
          danach steht „RAIDPool-Suche“ links im Explorer: Namen und Dokumentinhalte aus dem Index, Treffer öffnen sich über die Freigaben.</div>` : ""}
      ${k.error ? `<div class="small">⚠️ ${esc(k.error)}</div>` : ""}

      ${k.calls && k.calls.length ? `<div class="small" style="margin-top:8px"><b>Letzte Aufrufe</b></div><div class="small mono" style="max-height:160px;overflow:auto">${k.calls.slice(0, 20).map((c) =>
        `<div>${esc(fmtTime(c.t))} · ${esc(c.tool)} ${esc(c.args)} ${c.ok ? "" : "⚠️ " + esc(c.error || "")} <span class="muted">${c.ms} ms · ${esc(c.ip)}</span></div>`).join("")}</div>` : ""}
      <div class="row" style="justify-content:flex-end"><button class="btn" onclick="if(confirm('Neuen Schlüssel erzeugen? Bisher verbundene Assistenten müssen danach neu verbunden werden.'))act(()=>api('mcp/config',{new_token:true}),'Neuer Schlüssel')">Neuer Schlüssel</button>
        <button class="btn primary" onclick="saveMcp()">Speichern</button></div>
    </details>` : ""}
    ${k ? `<details class="settings" id="ax-app" ${ax.open["ax-app"] !== false ? "open" : ""} style="margin-bottom:12px"><summary>💻 Windows-App, Android-App und Handy ${badge(k.config.app_on || (k.devices || []).length, k.app_running, k.error)}</summary>
      <div class="small">RAIDPool als Programm für Windows (Tray, Schnellsuche, Öffnen in Windows-Programmen, Explorer-Ersatz) und im Handy-Browser – daheim und unterwegs.
        <a href="https://github.com/IngoPodolak/RAIDPool/releases?q=windows&expanded=true" target="_blank" rel="noopener">Installer herunterladen</a> ·
        <a href="${esc(apk.url)}" target="_blank" rel="noopener">Android-App${apk.v ? " " + esc(apk.v) : ""} herunterladen</a></div>
        <details class="small" style="margin:6px 0" ${ax.open["ax-apkqr"] ? "open" : ""} id="ax-apkqr"><summary>📱 Android-App per QR-Code aufs Handy</summary>
          <div class="row" style="gap:14px;align-items:center;flex-wrap:wrap;margin:8px 0">
            <div style="background:#fff;padding:8px;border-radius:12px;line-height:0;width:170px">${(() => { try { return window.RPQR.toSvg(apk.url, { level: "M", border: 2 }); } catch (e) { return ""; } })()}</div>
            <div class="small muted" style="max-width:340px">Mit der Handy-Kamera scannen – lädt ${apk.direct ? "die App direkt herunter" : "die Download-Seite"}.
              Danach die Datei öffnen und „Installieren“ tippen (beim ersten Mal „Unbekannte Apps installieren“ für den Browser erlauben).
              Anschließend in der App mit dem Code von „Gerät koppeln“ verbinden.</div></div></details>
        <div class="small muted">Adresse im Heimnetz: <span class="mono">${esc(k.app_url_local)}</span>${k.app_url_ip ? ` oder <span class="mono">${esc(k.app_url_ip)}</span>` : ""}${k.app_url_public ? ` · unterwegs: <span class="mono">${esc(k.app_url_public)}</span>` : ""}${k.ha_url ? ` · unterwegs über Home Assistant: <span class="mono">${esc(k.ha_url)}</span> (mit HA-Anmeldung)` : ""}</div>
        <div class="small muted">Jedes Gerät hat die Rechte des Benutzers, der es gekoppelt hat – Nicht-Admins sehen nur ihre Freigaben.</div>
        ${k.pair ? `<div style="margin:6px 0;font-size:22px;letter-spacing:6px" class="mono">${esc(k.pair.code)}</div><div class="small muted">Diesen Code in der App eingeben – gültig bis ${esc(fmtTime(k.pair.until))}.</div>
          ${(k.pair.qr || []).length ? `<div class="small" style="margin-top:6px">Oder mit dem Handy scannen – koppelt das Handy und öffnet RAIDPool dort (auch zum Einfügen in der Windows-App):</div>
          <div class="row" style="gap:14px;flex-wrap:wrap;margin:6px 0">${k.pair.qr.map((x) => `<div style="text-align:center"><div style="background:#fff;padding:6px;border-radius:10px;display:inline-block;line-height:0">${x.svg}</div>
            <div class="small muted">${esc(x.label)}</div></div>`).join("")}</div>` : ""}` : ""}
        ${(k.devices || []).map((d) => `<div class="row spread small" style="margin:3px 0"><span>${/handy|iphone|ipad|android|tablet/i.test(d.name) ? "📱" : "💻"} ${esc(d.name)} <span class="muted">${d.user ? `· 👤 ${esc(d.user)} ` : "· 👤 alle Rechte "}· gekoppelt ${esc(fmtTime(d.created))} · zuletzt ${esc(fmtTime(d.last))}</span></span>
          <button class="btn" onclick="if(confirm('Gerät „${esc(d.name)}“ entfernen? Es muss danach neu gekoppelt werden.'))act(()=>api('app/device_delete',{id:'${esc(d.id)}'}),'Gerät entfernt')">Entfernen</button></div>`).join("")}
        <div><button class="btn" onclick="act(()=>api('app/pair_code',{}),'Code erstellt')">Gerät koppeln</button></div>
      ${(k.config.app_on || (k.devices || []).length) ? `<label class="row small" style="margin-top:8px"><input type="checkbox" ${k.config.app_on ? "checked" : ""} onchange="act(()=>api('mcp/config',{app_on:this.checked}),'Gespeichert')"> Zugang eingeschaltet (Port ${k.config.port})</label>` : '<div class="small muted" style="margin-top:6px">„Gerät koppeln“ schaltet den Zugang ein.</div>'}
    </details>` : ""}
    <details class="settings" id="ax-webdav" ${ax.open["ax-webdav"] ? "open" : ""} style="margin-top:12px"><summary>🌐 WebDAV – für Handy-Apps, macOS, Linux ${badge(w.config.enabled, w.running, w.error)}</summary>
      <p class="muted small">Die Freigaben sind dann auch per WebDAV erreichbar – Anmeldung mit den RAIDPool-Benutzern und demselben Passwort,
        Rechte wie bei den Freigaben. Gelöschte Dateien landen im Papierkorb der Freigabe.</p>
      ${w.urls.length ? `<div class="small">Adresse: ${w.urls.map((u) => `<span class="mono">${esc(u)}</span>`).join(" · ")}</div>
        <div class="muted small">HTTPS mit eigenem Zertifikat: Beim ersten Verbinden fragt das Gerät, ob es dem Zertifikat vertrauen soll.
        Windows (Netzlaufwerk verbinden) erfordert HTTPS.</div>` : ""}
      ${w.error ? `<div class="small">⚠️ ${esc(w.error)}</div>` : ""}
      <label class="row small"><input type="checkbox" id="ax-w-en" ${w.config.enabled ? "checked" : ""}> WebDAV einschalten</label>
      <div class="settings-grid"><div class="field"><label>Port (HTTP)</label><input type="number" id="ax-w-port" value="${w.config.port}"></div>
        <div class="field"><label>Port (HTTPS)</label><input type="number" id="ax-w-sport" value="${w.config.https_port}"></div></div>
      <label class="row small"><input type="checkbox" id="ax-w-https" ${w.config.https ? "checked" : ""}> HTTPS anbieten (empfohlen)</label>
      <div class="row" style="justify-content:flex-end"><button class="btn primary" onclick="saveWebdav()">Speichern</button></div>
    </details>
    <details class="settings" id="ax-dlna" ${ax.open["ax-dlna"] ? "open" : ""} style="margin-top:12px"><summary>📺 Medienserver (DLNA) – Filme, Musik und Fotos auf dem Fernseher ${d.available ? badge(d.config.enabled, d.running, d.error) : '<span class="badge">nicht verfügbar</span>'}</summary>
      <p class="muted small">Fernseher, Receiver und Spielkonsolen finden RAIDPool dann automatisch im Netzwerk – ohne Plex oder Jellyfin.
        Neue Dateien erscheinen nach kurzer Zeit von selbst.</p>
      <label class="row small"><input type="checkbox" id="ax-d-en" ${d.config.enabled ? "checked" : ""}> Medienserver einschalten</label>
      <div class="field" style="max-width:360px"><label>Name im Netzwerk</label><input type="text" id="ax-d-name" value="${esc(d.config.name)}" placeholder="RAIDPool ${esc(sh.st ? sh.st.server_name : "")}"></div>
      <div class="field"><label>Ordner</label>
        <div id="ax-d-folders">${(ax.dlna || d.folders).map((f, i) => `<div class="row" style="margin:4px 0"><span class="folder-chip">📁 ${esc(f.pool_name || f.pool)}${f.path ? " / " + esc(f.path) : ""}</span>
          <select onchange="dlnaType(${i}, this.value)">${Object.entries(d.types).map(([k, v]) => `<option value="${k}" ${f.type === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
          <button type="button" class="btn" onclick="dlnaDel(${i})">✕</button></div>`).join("") || '<span class="muted small">Noch keine Ordner.</span>'}</div>
        <div><button type="button" class="btn" onclick="dlnaAdd()">+ Ordner</button></div></div>
      <div class="row" style="justify-content:flex-end"><button class="btn" onclick="saveDlna(true)">Neu einlesen</button><button class="btn primary" onclick="saveDlna(false)">Speichern</button></div>
    </details>
    <details class="settings" id="ax-nfs" ${ax.open["ax-nfs"] ? "open" : ""} style="margin-top:12px"><summary>🐧 NFS – für Linux-Rechner und -Server ${n.available ? badge(n.config.enabled, n.running, n.error) : '<span class="badge">nicht verfügbar</span>'}</summary>
      <p class="muted small">NFS kennt keine Benutzeranmeldung – der Zugriff wird über das Netzwerk beschränkt. Nur für Geräte im eigenen Heimnetz.</p>
      <label class="row small"><input type="checkbox" id="ax-n-en" ${n.config.enabled ? "checked" : ""}> NFS einschalten</label>
      <div class="field" style="max-width:360px"><label>Erlaubtes Netzwerk</label><input type="text" id="ax-n-net" value="${esc(n.config.network)}" placeholder="${esc(n.default_network)}"></div>
      ${shares.length ? `<div class="acc-table">${shares.map((x) => `<div class="row spread acc-row"><span>📁 ${esc(x.name)}</span>
        <select data-share="${esc(x.id)}" class="ax-n-share">${[["", "kein NFS"], ["ro", "nur lesen"], ["rw", "lesen und schreiben"]].map(([v, l]) => `<option value="${v}" ${(n.config.shares[x.id] || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>`).join("")}</div>`
        : '<div class="muted small">Zuerst eine Freigabe anlegen.</div>'}
      ${n.exports.length ? `<div class="small" style="margin-top:8px">Einbinden unter Linux:</div>${n.exports.map((e) => `<div class="mono small" style="user-select:all;word-break:break-all;margin:2px 0">${esc(e.mount)}</div>`).join("")}` : ""}
      ${n.error ? `<div class="small">⚠️ ${esc(n.error)}</div>` : ""}
      <div class="row" style="justify-content:flex-end"><button class="btn primary" onclick="saveNfs()">Speichern</button></div>
    </details>
  </div>`;
};

window.saveMcp = () => act(() => api("mcp/config", { enabled: $("#ax-k-en").checked, actions: $("#ax-k-act").checked,
  port: +$("#ax-k-port").value, public_url: $("#ax-k-pub").value }), "KI-Schnittstelle gespeichert");
window.saveWebdav = () => act(() => api("access/webdav", { enabled: $("#ax-w-en").checked, port: +$("#ax-w-port").value,
  https_port: +$("#ax-w-sport").value, https: $("#ax-w-https").checked }), "WebDAV gespeichert");
const dlnaList = () => (ax.dlna = ax.dlna || JSON.parse(JSON.stringify(ax.st.dlna.folders)));
window.dlnaType = (i, v) => { dlnaList()[i].type = v; };
window.dlnaDel = (i) => { dlnaList().splice(i, 1); refresh(); };
window.dlnaAdd = () => { dlnaList(); pickFolder({ title: "Ordner für den Medienserver", ok: "Diesen Ordner verwenden",
  onPick: (pool, path) => { ax.dlna.push({ pool, path, type: "", pool_name: poolNameOf(pool) }); $("#dlg").close(); ax.open["ax-dlna"] = true; refresh(); } }); };
const poolNameOf = (pid) => { const p = (state.status.pools || []).find((x) => x.id === pid); return p ? p.name : pid; };
window.saveDlna = (rescan) => act(async () => {
  await api("access/dlna", { enabled: $("#ax-d-en").checked, name: $("#ax-d-name").value, folders: dlnaList(), rescan });
  ax.dlna = null;
}, rescan ? "Medienserver liest neu ein" : "Medienserver gespeichert");
window.saveNfs = () => {
  const shares = {}; document.querySelectorAll(".ax-n-share").forEach((x) => { if (x.value) shares[x.dataset.share] = x.value; });
  act(() => api("access/nfs", { enabled: $("#ax-n-en").checked, network: $("#ax-n-net").value, shares }), "NFS gespeichert");
};
