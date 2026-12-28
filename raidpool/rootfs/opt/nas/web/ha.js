"use strict";
// RAIDPool – Reiter „Home Assistant“: Backup-Ziel, Netzwerkspeicher, Notfall-Wiederherstellung

const haS = { st: null, mounts: null, showToken: false };
const USAGE_LABEL = { backup: "💾 Backup", media: "🎬 Medien", share: "📁 Share" };

function poolOptions(sel) {
  return (state.status.pools || []).map((p) => `<option value="${esc(p.id)}" ${p.id === sel ? "selected" : ""}>${esc(p.name)}</option>`).join("");
}

window.renderHa = async function () {
  const el = $("#tab-ha");
  try {
    [haS.st, haS.mounts, haS.comp] = await Promise.all([api("ha/status"), api("ha/mounts").catch((e) => ({ available: false, mounts: [], error: e.message })), api("companions/status").catch(() => null)]);
  } catch (e) { el.innerHTML = `<div class="card">Fehler: ${esc(e.message)}</div>`; return; }
  const st = haS.st; const b = st.backup; const integ = st.integration; const m = haS.mounts;
  const tr = b.transfer;
  const integBadge = !integ.installed ? '<span class="badge warn">nicht installiert</span>'
    : integ.connected ? '<span class="badge ok">verbunden</span>' : '<span class="badge warn">noch nicht verbunden</span>';
  el.innerHTML = `
  <h2 class="ih">${bico("cloud", "#2fb3a1", true)} Backup-Ziel in Home Assistant</h2>
  <div class="card">
    <div class="row spread"><div><b>Integration „RAIDPool“</b> ${integBadge}
      <div class="muted small">RAIDPool erscheint unter <i>Einstellungen → System → Backups</i> als Speicherort – wie Google Drive.
        Backups gehen direkt an RAIDPool, ohne Netzlaufwerk (beim Neustart kann nichts hängen).</div></div>
      <button class="btn" onclick="haInstall()">${integ.installed ? "Neu installieren" : "Installieren"}</button></div>
    ${!integ.connected ? `<ol class="small" style="margin:10px 0 0 0;padding-left:20px;line-height:1.7">
      <li>Home Assistant einmal <b>neu starten</b> (nach Installation/Update der App).</li>
      <li><i>Einstellungen → Geräte &amp; Dienste</i>: „RAIDPool“ wird als <b>gefunden</b> angezeigt → <b>Hinzufügen</b>.</li>
      <li><i>Einstellungen → System → Backups → Backup-Einstellungen</i>: bei den Speicherorten <b>RAIDPool</b> einschalten.</li></ol>` : ""}
    ${integ.last_contact ? `<div class="muted small" style="margin-top:6px">Letzter Zugriff von Home Assistant: ${fmtTime(integ.last_contact)}${integ.loaded ? ` · geladene Version ${esc(integ.loaded)}` : ""}</div>` : ""}
    ${integ.restart_needed ? `<div class="banner warn" style="margin:10px 0 0">Neue Version ${esc(integ.installed)} installiert, Home Assistant nutzt noch ${esc(integ.loaded)} –
      <button class="btn" onclick="restartHa()">Home Assistant neu starten</button></div>` : ""}
    <div class="settings-grid" style="margin-top:12px">
      <div class="field"><label>Pool</label><select id="hab-pool"><option value="">– wählen –</option>${poolOptions(b.pool)}</select></div>
      <div class="field"><label>Ordner im Pool</label><input type="text" id="hab-path" value="${esc(b.path || "HA-Backups")}"></div>
    </div>
    <div class="row spread"><span class="muted small">Der Ordner wird automatisch 2× gespeichert, wenn der Pool mindestens 2 Platten hat.</span>
      <button class="btn primary" onclick="haSaveBackup()">Speichern</button></div>
    ${b.error ? `<div class="banner warn" style="margin:10px 0 0">${esc(b.error)}</div>` : ""}
    ${tr ? `<div style="margin-top:10px" class="small">${tr.kind === "upload" ? "⬆️ Backup wird gespeichert" : "⬇️ Backup wird gelesen"}: <b>${esc(tr.name || "")}</b> –
      ${fmtBytes(tr.bytes)}${tr.total ? " von " + fmtBytes(tr.total) : ""}
      ${tr.total ? `<div class="bar" style="margin-top:4px"><div style="background:var(--accent);width:${Math.min(100, (100 * tr.bytes) / tr.total).toFixed(1)}%"></div></div>` : ""}</div>` : ""}
    ${b.pool ? `<h3 style="margin-top:14px">Backups im Ordner (${b.backups.length})</h3>
      ${b.backups.length ? `<div class="table-wrap"><table><tr><th>Name</th><th>Datum</th><th>Größe</th><th></th></tr>
        ${b.backups.map((x) => `<tr><td>${esc(x.name)}${x.protected ? " 🔒" : ""}<div class="muted small">${esc(x._file)}</div></td>
          <td class="small">${esc(new Date(x.date).toLocaleString("de-DE"))}</td><td class="small">${fmtBytes(x.size)}</td>
          <td><button class="btn" style="padding:2px 10px;font-size:12px" onclick='haDelBackup(${js(x.backup_id)}, ${js(x.name)})'>Löschen</button></td></tr>`).join("")}</table></div>`
        : '<div class="muted small">Noch keine Backups. Sobald RAIDPool in Home Assistant als Speicherort aktiv ist, landen sie hier.</div>'}` : ""}
    <details style="margin-top:10px"><summary class="small muted">Manuell einrichten (falls RAIDPool nicht gefunden wird)</summary>
      <div class="small" style="margin-top:6px">In Home Assistant <i>Integration hinzufügen → RAIDPool</i>, Adresse <code>127.0.0.1</code>, Port <code>8099</code>, Token:
        <code style="word-break:break-all">${haS.showToken ? esc(st.token || "") : "••••••••"}</code>
        <button class="btn" style="padding:1px 8px;font-size:12px" onclick="haS.showToken=!haS.showToken;renderHa()">${haS.showToken ? "verbergen" : "anzeigen"}</button></div></details>
  </div>

  <h2 class="ih" style="margin-top:8px">${bico("folder", "#e3a008", true)} Dateimanager</h2>
  <div class="card">
    <div class="row spread" style="flex-wrap:nowrap"><div style="flex:1;min-width:0"><b>Home-Assistant-Ordner im Dateimanager</b>
      <div class="muted small">config, share, media, ssl, backup, addons und addon_configs erscheinen im Dateimanager wie ein Pool –
        mit Editor (Syntaxprüfung, Entitäten-Vorschläge, Verlauf), Suche in Dateien und „Konfiguration prüfen / neu laden“.
        Nur für Administratoren.</div></div>
      <label class="fm-switch"><input type="checkbox" ${st.files.ha ? "checked" : ""} onchange="haFiles({ha:this.checked})"><i></i></label></div>
    <div class="row spread" style="margin-top:12px;flex-wrap:nowrap"><div style="flex:1;min-width:0"><b>Eigener Eintrag „Dateien“ in der HA-Seitenleiste</b>
      <div class="muted small">Öffnet den Dateimanager direkt, ohne den Umweg über RAIDPool – für alle Benutzer.
        Wer kein Administrator ist, sieht nur die Freigaben, auf die sein Freigabe-Benutzer Zugriff hat (gleicher Name wie in
        Home Assistant, Reiter „Freigaben“) – lesen oder schreiben wie im Netzwerk, ohne Home-Assistant-Ordner, Terminal, Links und Versionen.
        Braucht die Integration „RAIDPool“ (oben) – der Eintrag erscheint bzw. verschwindet innerhalb einer Minute.</div></div>
      <label class="fm-switch"><input type="checkbox" ${st.files.panel ? "checked" : ""} onchange="haFiles({panel:this.checked})"><i></i></label></div>
    ${st.files.video ? `<div class="muted small" style="margin-top:12px"><b>Videos abspielen:</b> ${!st.files.video.ffmpeg ? "ffmpeg fehlt – nur Formate, die der Browser selbst kann"
      : st.files.video.hw ? `Umwandeln live mit der <b>Grafikeinheit</b> (<span class="notr">${esc(st.files.video.hw)}</span>)`
      : st.files.video.driver === "läuft" ? "Grafiktreiber wird geladen … – bis dahin wandelt der <b>Prozessor</b> um"
      : "Umwandeln live mit dem <b>Prozessor</b> – keine nutzbare Grafikeinheit gefunden (bei Proxmox: Grafikeinheit an die HA-VM durchreichen)"}
      ${(st.files.video.gpus || []).length ? ` · gefunden: <span class="notr">${esc(st.files.video.gpus.join(", "))}</span>` : ""}</div>` : ""}
  </div>

  ${compCard(haS.comp)}

  <div class="row spread" style="margin-top:8px"><h2 class="ih">${bico("net", "#3d9df3", true)} Netzwerkspeicher in Home Assistant</h2>
    <button class="btn primary" ${m.available ? "" : "disabled"} onclick="haMountDialog()">+ Einbinden …</button></div>
  <div class="card">
    <div class="muted small">Ein Ordner aus dem Pool erscheint in Home Assistant als <b>Medien</b> (Medienbrowser, <code>/media</code>),
      <b>Share</b> (<code>/share</code>, für andere Apps wie JDownloader oder Plex) oder <b>Backup</b>-Speicherort.
      RAIDPool legt dafür Freigabe, internen Benutzer und Netzwerkspeicher selbst an – kein Passwort nötig.</div>
    ${m.error ? `<div class="banner warn" style="margin:10px 0 0">${esc(m.error)}</div>` : ""}
    ${m.mounts.length ? `<div class="table-wrap" style="margin-top:10px"><table><tr><th>Name</th><th>Verwendung</th><th>Ordner</th><th>Status</th><th></th></tr>
      ${m.mounts.map((x) => `<tr><td><b>${esc(x.name)}</b><div class="muted small">\\\\${esc(x.server)}\\${esc(x.share)}</div></td>
        <td>${USAGE_LABEL[x.usage] || esc(x.usage)}${x.usage === "backup" && m.default_backup === x.name ? ' <span class="badge">Standard</span>' : ""}</td>
        <td class="small">${x.pool ? esc((state.status.pools.find((p) => p.id === x.pool) || {}).name || x.pool) + " / " + esc(x.path || "(ganzer Pool)") : '<span class="muted">–</span>'}</td>
        <td>${x.state === "active" ? '<span class="badge ok">aktiv</span>' : `<span class="badge warn">${esc(x.state || "?")}</span>`}</td>
        <td><button class="btn" style="padding:2px 10px;font-size:12px" onclick='haUnmount(${js(x.name)}, ${x.auto})'>Entfernen</button></td></tr>`).join("")}</table></div>`
      : '<div class="muted small" style="margin-top:8px">Noch kein Netzwerkspeicher, der auf RAIDPool zeigt.</div>'}
  </div>

  <h2 class="ih" style="margin-top:8px">${bico("photo", "#f2994a", true)} Fotos mit Immich</h2>
  <div class="card" id="imm-card"><div class="muted small">Lädt …</div></div>
  <div class="card" id="lib-card"><div class="muted small">Lädt …</div></div>

  <h2 class="ih" style="margin-top:8px">${bico("lang", "#a875e8", true)} Sprache</h2>
  <div class="card row spread"><div class="small">Sprache für Meldungen in Home Assistant, Push-Nachrichten, den Wochenbericht und die Namen der Entitäten.
    <div class="muted">Die Sprache dieser Oberfläche wählst du oben rechts (wird im Browser gespeichert).</div></div>
    <select onchange="act(()=>api('settings/language',{language:this.value}),'Gespeichert')">
      ${[["auto", "Wie Home Assistant"], ["de", "Deutsch"], ["en", "English"]].map(([v, l]) => `<option value="${v}" ${(state.status.language || "auto") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>

  <h2 class="ih" style="margin-top:8px">${bico("bug", "#e0565b", true)} Probleme melden</h2>
  <div class="card row spread"><div class="small">Bei einem Fehler bitte auf
    <a href="https://github.com/IngoPodolak/RAIDPool/issues" target="_blank" rel="noopener">GitHub</a> melden und die Diagnose-Datei anhängen.
    <div class="muted">Sie enthält Version, Einstellungen, Zustand von Pools/Platten und das Protokoll – aber keine Passwörter, Token, Namen,
      Pfade oder Dateinamen.</div></div>
    <a class="btn" href="api/diag" download>Diagnose herunterladen</a></div>

  <h2 class="ih" style="margin-top:8px">${bico("shield", "#e3a008", true)} Notfall: neue System-SSD</h2>
  <div class="card">
    ${st.rescue.restored_from ? `<div class="banner" style="margin:0 0 10px;background:color-mix(in srgb, var(--ok, #2e7d32) 14%, var(--card))">Diese Installation wurde aus der Notfall-Kopie vom ${fmtTime(st.rescue.restored_from.saved)} wiederhergestellt.
      Passwörter der Freigabe-Benutzer bitte neu setzen – oder ein Home-Assistant-Backup einspielen (dann ist alles wie vorher).</div>` : ""}
    <div class="small">Fällt die System-SSD aus, liegt alles Wichtige auf den Platten:</div>
    <ol class="small" style="margin:6px 0 0 0;padding-left:20px;line-height:1.7">
      <li>Neue SSD einbauen, Home Assistant OS installieren, kurz einrichten (vorläufiger Benutzer reicht).</li>
      <li>RAIDPool-Repository hinzufügen, App installieren, Schutzmodus aus, starten. RAIDPool findet die Platten und stellt
        Pools, Freigaben, RAID und Backup-Ordner aus der <b>Notfall-Kopie</b> wieder her.</li>
      <li>Home Assistant neu starten, die gefundene Integration <b>RAIDPool</b> hinzufügen.</li>
      <li><i>Einstellungen → System → Backups</i>: das neueste Backup bei <b>RAIDPool</b> auswählen → <b>Wiederherstellen</b>.
        Home Assistant lädt es zuerst komplett herunter – dass RAIDPool dabei neu startet, stört nicht.</li></ol>
    <div class="row spread" style="margin-top:10px"><b class="small">Notfall-Kopie der Einstellungen</b>
      <button class="btn" style="padding:2px 10px;font-size:12px" onclick="act(()=>api('ha/rescue_now',{}),'Notfall-Kopie geschrieben')">Jetzt schreiben</button></div>
    ${st.rescue.disks.length ? `<div class="small" style="margin-top:4px">${st.rescue.disks.map((d) => `${d.ok ? "✅" : d.ok === false ? "⚠️" : "⏳"} ${esc(diskName(d.uuid))}
      <span class="muted">${d.ok ? fmtTime(d.time) : d.error ? esc(d.error) : "noch nicht geschrieben"}</span>`).join("<br>")}</div>`
      : '<div class="muted small">Noch kein Pool – nichts zu sichern.</div>'}
    <div class="muted small" style="margin-top:6px">Wird bei jeder Änderung automatisch auf jede Pool-Platte geschrieben (Ordner <code>.raidpool</code>).</div>
  </div>`;  immCard(); libCard();
};

window.haFiles = (o) => act(() => api("ha/files", o), "Gespeichert");
window.haSaveBackup = () => act(() => api("ha/backup_cfg", { pool: $("#hab-pool").value, path: $("#hab-path").value }), "Backup-Ordner gespeichert");
window.haInstall = () => act(async () => { await api("ha/install_integration", {}); }, "Integration bereitgestellt – Home Assistant bitte neu starten");
window.haDelBackup = (id, name) => { if (confirm(`Backup „${name}“ endgültig löschen?`)) act(() => api("ha/backup_delete", { backup_id: id }), "Backup gelöscht"); };
window.haUnmount = (name, auto) => {
  if (!confirm(`Netzwerkspeicher „${name}“ aus Home Assistant entfernen?` + (auto ? "\n\nDie zugehörige Freigabe wird ebenfalls entfernt, die Dateien bleiben erhalten." : ""))) return;
  act(() => api("ha/mount_remove", { name, remove_share: auto }), "Entfernt");
};
window.haMountDialog = () => {
  $("#dlg-body").innerHTML = `<h2>Ordner in Home Assistant einbinden</h2>
    <div class="settings-grid">
      <div class="field"><label>Verwendung</label><select id="hm-usage">
        <option value="media">🎬 Medien – Medienbrowser, /media</option>
        <option value="share">📁 Share – für andere Apps, /share</option>
        <option value="backup">💾 Backup – Speicherort für Backups</option></select></div>
      <div class="field"><label>Name in Home Assistant</label><input type="text" id="hm-name" placeholder="z. B. Filme" maxlength="32"></div>
      <div class="field"><label>Pool</label><select id="hm-pool">${poolOptions((state.status.pools[0] || {}).id)}</select></div>
      <div class="field"><label>Ordner im Pool (leer = ganzer Pool)</label><div class="row"><input type="text" id="hm-path" placeholder="z. B. Filme" style="flex:1">
        <button type="button" class="btn" id="hm-browse">Durchsuchen …</button></div></div>
    </div>
    <p class="muted small">Name: Buchstaben, Ziffern und _ (keine Leerzeichen). Unter diesem Namen wird auch die Freigabe angelegt.
      Für Backups ist das RAIDPool-Backup-Ziel oben meist die bessere Wahl.</p>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="hm-ok">Einbinden</button></div>`;
  $("#hm-path").oninput = () => { if (!$("#hm-name").dataset.touched) $("#hm-name").value = $("#hm-path").value.split("/").pop().replace(/[^A-Za-z0-9_]/g, "_").slice(0, 32); };
  $("#hm-name").oninput = () => { $("#hm-name").dataset.touched = "1"; };
  $("#hm-browse").onclick = () => {
    const keep = { usage: $("#hm-usage").value, name: $("#hm-name").value, touched: $("#hm-name").dataset.touched };
    window.pickFolder({ title: "Ordner für Home Assistant", pool: $("#hm-pool").value, path: $("#hm-path").value,
      onPick: (pool, path) => {
        window.haMountDialog();
        $("#hm-usage").value = keep.usage; $("#hm-pool").value = pool; $("#hm-path").value = path;
        if (keep.touched) { $("#hm-name").value = keep.name; $("#hm-name").dataset.touched = "1"; } else $("#hm-path").oninput();
      },
      onCancel: () => window.haMountDialog() });
  };
  $("#hm-ok").onclick = async () => {
    const btn = $("#hm-ok"); btn.disabled = true; btn.textContent = "Binde ein …";
    try {
      await api("ha/mount_add", { name: $("#hm-name").value, usage: $("#hm-usage").value, pool: $("#hm-pool").value, path: $("#hm-path").value });
      $("#dlg").close(); toast("In Home Assistant eingebunden");
    } catch (e) { btn.disabled = false; btn.textContent = "Einbinden"; toast("Fehler: " + e.message); }
    refresh();
  };
  if (!$("#dlg").open) $("#dlg").showModal();
};

// Kamera-Begleitdateien (LRF, SRT, THM …) zu den von Immich einsortierten Aufnahmen legen
function compCard(cp) {
  if (!cp) return "";
  const c = cp.cfg; const l = cp.last;
  return `<h2 class="ih" style="margin-top:8px">${bico("camera", "#a855f7", true)} Kamera-Begleitdateien</h2>
  <div class="card">
    <div class="row spread" style="flex-wrap:nowrap"><div style="flex:1;min-width:0"><b>Begleitdateien zu ihren Fotos und Videos legen</b>
      <div class="muted small">Kameras und Drohnen schreiben Zusatzdateien neben die Aufnahmen (DJI: .LRF Vorschau, .SRT Flugdaten; .THM, .XML …).
        Immich übernimmt nur die Aufnahmen und benennt sie beim Einsortieren um – die Zusatzdateien bleiben im Import liegen.
        RAIDPool sucht zu jeder die passende Aufnahme im Zielordner und legt sie <b>mit demselben Namen daneben</b>
        (DJI_0042.LRF → 2026-11-12-Urlaub 2026-DJI_0042.LRF). Nichts wird überschrieben; was noch nicht zuzuordnen ist, bleibt liegen.</div></div>
      <label class="fm-switch"><input type="checkbox" ${c.enabled ? "checked" : ""} onchange="compSave({enabled:this.checked})"><i></i></label></div>
    <details class="settings" style="margin-top:10px"><summary>Einstellungen</summary>
      <div class="settings-grid" style="margin-top:8px">
        <div class="field"><label>Pool</label><select id="cp-pool">${poolOptions(c.pool)}</select></div>
        <div class="field"><label>Liegen gebliebene Dateien (Quelle)</label><input id="cp-src" value="${esc(c.source)}"></div>
        <div class="field"><label>Einsortierte Aufnahmen (Ziel)</label><input id="cp-dst" value="${esc(c.target)}"></div>
        <div class="field"><label>Endungen</label><input id="cp-ext" value="${esc((c.ext || []).join(", "))}"></div>
        <div class="field"><label>Prüfen alle … Minuten</label><input type="number" id="cp-int" min="2" max="1440" value="${c.interval_min}"></div>
      </div>
      <div class="row" style="margin-top:8px"><button class="btn primary" onclick="compSave({pool:$('#cp-pool').value,source:$('#cp-src').value,target:$('#cp-dst').value,ext:$('#cp-ext').value,interval_min:+$('#cp-int').value})">Speichern</button></div>
    </details>
    <div class="row spread" style="margin-top:10px"><div class="small muted">${cp.running ? "Läuft gerade …" : l ? `Letzter Lauf ${fmtTime(l.t)}: ${l.moved} zugeordnet${l.waiting ? `, ${l.waiting} warten noch auf ihre Aufnahme` : ""}${l.ambiguous ? `, ${l.ambiguous} nicht eindeutig` : ""}${l.errors.length ? `, ${l.errors.length} Fehler` : ""}${l.note ? " – " + esc(l.note) : ""}` : "Noch nicht gelaufen"}</div>
      <button class="btn" onclick="act(()=>api('companions/run',{}),'Läuft …').then(()=>setTimeout(renderHa,2500))">Jetzt zuordnen</button></div>
    ${l && l.errors.length ? `<div class="small" style="color:var(--bad);margin-top:6px">${l.errors.slice(0, 5).map(esc).join("<br>")}</div>` : ""}
    ${(cp.history || []).length ? `<details style="margin-top:8px"><summary class="small muted">Zuletzt zugeordnet</summary><div class="small notr" style="margin-top:6px">${cp.history.slice(0, 15).map((h) => `${esc(h.from)} → ${esc(h.to)}`).join("<br>")}</div></details>` : ""}
  </div>`;
}
window.compSave = (b) => act(() => api("companions/config", b), "Gespeichert").then(renderHa);

// Immich: Alben, Personen, Orte und Zeitachse als Ordner im Dateimanager
async function immCard() {
  const el = $("#imm-card"); if (!el) return;
  let s; try { s = await api("immich/status"); } catch (e) { el.innerHTML = `<div class="muted small">${esc(e.message)}</div>`; return; }
  const badge = s.off ? '<span class="badge">ausgeschaltet</span>' : !s.enabled ? '<span class="badge warn">nicht eingerichtet</span>'
    : s.ok ? `<span class="badge ok">verbunden${s.version ? " · Immich " + esc(s.version) : ""}</span>` : '<span class="badge warn">nicht erreichbar</span>';
  el.innerHTML = `<div class="row spread"><div><b>Immich im Dateimanager</b> ${badge}
      <div class="muted small">Alben, Personen, Orte, Zeitachse, Favoriten und Papierkorb erscheinen als Ordner unter „Fotos (Immich)“.
        Löschen, Album umbenennen und Fotos in ein anderes Album ziehen laufen über Immich – so bleibt dessen Datenbank stimmig.</div></div>
      <label class="fm-switch"><input type="checkbox" ${s.off ? "" : "checked"} onchange="act(()=>api('immich/config',{off:!this.checked}),'Gespeichert').then(immCard)"><i></i></label></div>
    ${s.auto ? `<div class="muted small" style="margin-top:6px">Automatisch gefunden: Immich-App in Home Assistant (Schlüssel aus deren Einstellungsordner).</div>` : ""}
    ${s.enabled ? `<div class="muted small" style="margin-top:4px">${s.assets ? `${fmtNum(s.assets)} Fotos und Videos abgeglichen${s.synced ? " · " + fmtTime(s.synced) : ""}` : "Noch nicht abgeglichen"}
      ${s.libs && s.libs.length ? ` · Bibliothek im Pool: ${s.libs.map((l) => `<span class="mono">${esc(l.path || "/")}</span>`).join(", ")}` : ""}</div>` : ""}
    ${s.error ? `<div class="banner warn" style="margin:8px 0 0">${esc(s.error)}</div>` : ""}
    <details style="margin-top:10px"><summary class="small">Eigene Adresse und API-Schlüssel</summary>
      <div class="settings-grid" style="margin-top:8px">
        <div class="field"><label>Adresse</label><input type="text" id="imm-url" placeholder="http://immich:2283" value="${esc(s.auto ? "" : s.url)}"></div>
        <div class="field"><label>API-Schlüssel</label><input type="password" id="imm-key" placeholder="${s.has_key ? "gespeichert – leer lassen zum Behalten" : "in Immich unter Kontoeinstellungen → API-Schlüssel"}"></div>
      </div>
      <div class="row spread"><span class="muted small">Leer lassen, wenn Immich als App in Home Assistant läuft – dann findet RAIDPool es selbst.</span>
        <button class="btn primary" onclick="immSave()">Speichern</button></div></details>
    ${s.enabled ? `<div class="bc-actions"><button class="btn" onclick="act(()=>api('immich/sync',{}),'Abgleich gestartet').then(()=>setTimeout(immCard,4000))">Jetzt abgleichen</button></div>` : ""}`;
}
// Plex und Siteloader: Mediatheken im Dateimanager (Filme/Serien mit Covern, Darsteller und Zeitachse)
const LIBTXT = {
  plex: ["Plex im Dateimanager", "Filme und Serien mit Covern, Staffeln und Folgen unter „Mediatheken“ – mit Filtern nach Genre, Jahrzehnt und Gesehen-Status. Dateien auf einen Film oder eine Serie ziehen sortiert sie ein wie der Download-Eingang; Plex liest den Ordner danach neu ein.",
    "http://127.0.0.1:32400", "Plex-Token (X-Plex-Token)", "Leer lassen, wenn Plex als App in Home Assistant läuft – RAIDPool liest den Zugang dann aus deren Einstellungen."],
  siteloader: ["Siteloader im Dateimanager", "Darsteller mit Profilbild, Zeitachse, Neu hinzugefügt, Videos und Bilder unter „Mediatheken“ – mit Filtern nach Art, Jahr, Monat und Herkunft. Dateien auf einen Darsteller ziehen übergibt sie an Siteloader: prüfen, umbenennen, einsortieren.",
    "http://siteloader:8099", "API-Schlüssel (Siteloader → Einstellungen)", "Leer lassen, wenn Siteloader als App in Home Assistant läuft – RAIDPool findet den Schlüssel dann selbst."],
  paperless: ["Paperless im Dateimanager", "Dokumente nach Tags, Korrespondenten, Dokumenttypen und Jahren unter „Mediatheken“, mit Filtern, Volltextsuche, Warteschlange, Scanverlauf und „Neu einlesen“. Dateien hineinziehen übergibt eine Kopie an Paperless.",
    "http://paperless:8000", "API-Schlüssel von Paperless", "Die Adresse findet RAIDPool selbst, wenn Paperless als App in Home Assistant läuft. Den Schlüssel gibt es in Paperless oben rechts beim Benutzer unter „Mein Profil“ (API-Authentifizierungstoken)."],
};
async function libCard() {
  const el = $("#lib-card"); if (!el) return;
  let all; try { all = await api("lib/status"); } catch (e) { el.innerHTML = `<div class="muted small">${esc(e.message)}</div>`; return; }
  el.innerHTML = Object.entries(all).map(([k, s], n) => {
    const [title, text, ph, keyLbl, autoTxt] = LIBTXT[k] || [k, "", "", "Schlüssel", ""];
    const badge = s.off ? '<span class="badge">ausgeschaltet</span>' : s.need_key ? '<span class="badge warn">Schlüssel fehlt</span>' : !s.enabled ? '<span class="badge warn">nicht gefunden</span>'
      : s.ok ? `<span class="badge ok">verbunden${s.version ? " · " + esc(s.version) : ""}</span>` : '<span class="badge warn">nicht erreichbar</span>';
    return `<div ${n ? 'style="margin-top:14px;padding-top:12px;border-top:1px solid var(--line, rgba(128,128,128,.25))"' : ""}>
      <div class="row spread"><div><b>${title}</b> ${badge}<div class="muted small">${text}</div></div>
        <label class="fm-switch"><input type="checkbox" ${s.off ? "" : "checked"} onchange="act(()=>api('lib/config',{lib:'${k}',off:!this.checked}),'Gespeichert').then(libCard)"><i></i></label></div>
      ${s.auto ? `<div class="muted small" style="margin-top:6px">Automatisch gefunden: App in Home Assistant.</div>` : ""}
      ${s.enabled ? `<div class="muted small" style="margin-top:4px">${s.count ? `${fmtNum(s.count)} ${{ plex: "Filme und Folgen", paperless: "Dokumente" }[k] || "Medien"} abgeglichen${s.synced ? " · " + fmtTime(s.synced) : ""}` : "Wird beim ersten Öffnen abgeglichen"}
        ${s.libs && s.libs.length ? ` · im Pool: ${s.libs.map((l) => `<span class="mono">${esc(l.path || "/")}</span>`).join(", ")}` : ""}</div>` : ""}
      ${s.error ? `<div class="banner warn" style="margin:8px 0 0">${esc(s.error)}</div>` : ""}
      ${s.ai && s.ai.url ? `<div class="muted small" style="margin-top:4px">Paperless-AI: ${s.ai.ok ? "verbunden" : s.ai.has_key ? esc(s.ai.error || "nicht erreichbar") : "gefunden, API-Schlüssel fehlt noch (nur nötig für den KI-Verlauf und „Titel und Tags neu vergeben“)"}</div>` : ""}
      <details style="margin-top:8px" ${s.need_key ? "open" : ""}><summary class="small">Eigene Adresse und Zugang</summary>
        <div class="settings-grid" style="margin-top:8px">
          <div class="field"><label>Adresse</label><input type="text" id="lib-url-${k}" placeholder="${ph}" value="${esc(s.auto ? "" : s.url)}"></div>
          <div class="field"><label>${keyLbl}</label><input type="password" id="lib-key-${k}" placeholder="${s.has_key ? "gespeichert – leer lassen zum Behalten" : ""}"></div>
          ${s.ai ? `<div class="field"><label>Adresse von Paperless-AI (freiwillig)</label><input type="text" id="lib-aiurl-${k}" placeholder="${esc(s.ai.auto ? s.ai.url : "http://paperless-ai:3000")}" value="${esc(s.ai.auto ? "" : s.ai.url)}"></div>
          <div class="field"><label>API-Schlüssel von Paperless-AI</label><input type="password" id="lib-aikey-${k}" placeholder="${s.ai.has_key ? "gespeichert – leer lassen zum Behalten" : "in Paperless-AI unter Einstellungen"}"></div>` : ""}
        </div>
        <div class="row spread"><span class="muted small">${autoTxt}</span><button class="btn primary" onclick="libSave('${k}')">Speichern</button></div></details>
      ${s.enabled ? `<div class="bc-actions"><button class="btn" onclick="act(()=>api('lib/sync',{lib:'${k}'}),'Abgleich gestartet').then(()=>setTimeout(libCard,5000))">Jetzt abgleichen</button></div>` : ""}</div>`;
  }).join("");
}
window.libSave = async function (k) {
  const url = $("#lib-url-" + k).value.trim(), token = $("#lib-key-" + k).value.trim();
  const body = { lib: k, url }; if (token) body.token = token;
  if ($("#lib-aiurl-" + k)) { body.ai_url = $("#lib-aiurl-" + k).value.trim(); const ak = $("#lib-aikey-" + k).value.trim(); if (ak) body.ai_token = ak; }
  await act(() => api("lib/config", body), "Gespeichert"); libCard();
};
window.immSave = async function () {
  const url = $("#imm-url").value.trim(), key = $("#imm-key").value.trim();
  const body = { url }; if (key) body.key = key;
  await act(() => api("immich/config", body), "Gespeichert"); immCard();
};
