"use strict";
// RAIDPool – Datenschutz: Integritätsprüfung, externe Sicherung, Dateiversionen, Bericht

const pz = { open: {}, draft: null, dests: null };
const WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const fmtDur = (s) => { if (s == null) return "–"; s = Math.round(s); if (s < 60) return s + " s"; if (s < 3600) return Math.round(s / 60) + " min"; return (s / 3600).toFixed(1).replace(".", ",") + " h"; };
const det = (id, title, body) => `<details class="settings" id="${id}" style="margin-top:12px" ${pz.open[id] ? "open" : ""}><summary>${title}</summary>${body}</details>`;
document.addEventListener("toggle", (e) => { if (e.target.id && e.target.id.startsWith("pz-")) pz.open[e.target.id] = e.target.open; }, true);

window.renderProtect = async function () {
  const el = $("#tab-protect");
  let ig, bk, vs, rp;
  try {
    [ig, bk, vs, rp] = await Promise.all([api("integrity/status"), api("backup/status"), api("versions/status"),
      api("report/status").catch(() => null)]);
  } catch (e) { setHtml(el, `<div class="card">Fehler: ${esc(e.message)}</div>`); return; }
  pz.ig = ig; pz.bk = bk; pz.vs = vs; pz.rp = rp;
  setHtml(el, `<div class="pr-cols"><div>${backupCard(bk)}</div><div>${integrityCard(ig)}${versionsCard(vs)}${window.reportCard && rp ? window.reportCard(rp) : ""}</div></div>`);
};
window.protectBusy = () => (pz.ig && pz.ig.job && pz.ig.job.running) || (pz.bk && pz.bk.running) || (pz.vs && pz.vs.busy);

// ---------------------------------------------------------------- Integritätsprüfung
function integrityCard(s) {
  const c = s.config; const j = s.job;
  const pct = s.total ? Math.min(100, Math.round((100 * s.checked) / s.total)) : 0;
  const last = s.runs[0];
  const kinds = { repaired: "ok", bitrot: "bad", conflict: "warn", unreadable: "bad" };
  return `<div class="card">
    <div class="bc-head">${bico("shield", "#2fb380")}<div class="grow"><h2>Integritätsprüfung</h2></div>
      <div class="row">${c.enabled ? '<span class="badge ok">nachts aktiv</span>' : '<span class="badge">aus</span>'}
      ${s.problems.length ? `<span class="badge bad">${fmtNum(s.problems.length)} Probleme</span>` : '<span class="badge ok">keine Probleme</span>'}</div></div>
    <p class="muted small">Liest regelmäßig jede Datei und vergleicht sie mit ihrer Prüfsumme und mit den anderen Kopien.
      So fallen schleichend beschädigte Dateien auf, bevor man sie braucht. Eine beschädigte Kopie wird aus einer guten Kopie ersetzt.</p>
    <div class="bc-donut">${donut([{ v: pct, color: s.problems.length ? "var(--warn)" : "var(--ok)" }, { v: 100 - pct, color: "transparent", label: "offen" }], 110, pct + " %", "geprüft")}
    <div class="stats" style="flex:1;margin:0">
      <div class="stat"><b>${c.interval_days} Tage</b><span>für einen ganzen Durchlauf</span></div>
      <div class="stat"><b>${fmtNum(s.checked)}</b><span>von ${fmtNum(s.total)} Dateien</span></div>
      <div class="stat"><b>${last ? fmtTime(last.finished) : "–"}</b><span>letzter Lauf</span></div>
      <div class="stat"><b>${last ? fmtNum(last.repaired) : 0}</b><span>zuletzt repariert</span></div>
    </div></div>
    ${j && j.running ? `<div style="margin-top:10px"><div class="row spread"><div class="phase"><div class="spinner"></div><b>Prüfung läuft</b>
        <span class="small muted">${esc(j.pool || "")} · ${fmtNum(j.files)} Dateien · ${fmtBytes(j.bytes)} gelesen${j.paused ? " · " + esc(j.paused) : ""}</span></div>
        <button class="btn" onclick="act(()=>api('integrity/stop',{}),'Wird angehalten …')">Anhalten</button></div>
        <div class="small muted mono" style="margin-top:4px;word-break:break-all">${esc(j.current || "")}</div></div>`
      : `<div class="row" style="justify-content:flex-end;margin-top:10px">
        <button class="btn" onclick="act(()=>api('integrity/start',{}),'Prüfung gestartet')">Jetzt prüfen</button>
        <button class="btn" title="Auch kürzlich geprüfte Dateien erneut lesen" onclick="act(()=>api('integrity/start',{full:true}),'Vollständige Prüfung gestartet')">Alles neu prüfen</button></div>`}
    ${s.problems.length ? `<h3>Probleme</h3><div class="table-wrap"><table><tr><th>Datei</th><th>Platte</th><th>Befund</th><th></th></tr>
      ${s.problems.map((p) => `<tr><td class="mono small" style="word-break:break-all">${esc(p.pool_name)} / ${esc(p.path)}</td><td class="small">${esc(p.disk_name || "–")}</td>
        <td><span class="badge ${kinds[p.kind] || ""}">${esc(p.kind_text)}</span><div class="small muted">${esc(p.detail)}</div></td>
        <td class="row" style="flex-wrap:nowrap">${p.kind === "conflict" ? `<button class="btn" onclick='resolveDialog(${js(p.pool)}, ${js(p.path)})'>Lösen …</button>` : ""}
          <button class="btn" title="Als erledigt markieren" onclick="act(()=>api('integrity/dismiss',{id:${p.id}}))">✓</button></td></tr>`).join("")}</table></div>
      <div class="row" style="justify-content:flex-end"><button class="btn" onclick="act(()=>api('integrity/dismiss',{}),'Alle als erledigt markiert')">Alle als erledigt markieren</button></div>` : ""}
    ${s.recent.length ? det("pz-ig-log", "Zuletzt repariert", `<div style="max-height:240px;overflow:auto">${s.recent.map((p) => `<div class="small row" style="padding:3px 0;border-bottom:1px solid var(--line)">
        <span class="muted">${fmtTime(p.t)}</span><span class="badge ${kinds[p.kind] || ""}">${esc(p.kind_text)}</span><span class="mono" style="word-break:break-all">${esc(p.path)}</span><span class="muted">${esc(p.disk_name || "")}</span></div>`).join("")}</div>`) : ""}
    ${det("pz-ig-cfg", "Einstellungen Integritätsprüfung", `
      <label class="row small"><input type="checkbox" id="ig-en" ${c.enabled ? "checked" : ""}> Jede Nacht automatisch prüfen</label>
      <label class="row small"><input type="checkbox" id="ig-rep" ${c.auto_repair ? "checked" : ""}> Beschädigte Kopien automatisch aus einer guten Kopie reparieren</label>
      <label class="row small"><input type="checkbox" id="ig-raid" ${c.raid_check ? "checked" : ""}> RAID-Verbünde am 1. jedes Monats prüfen</label>
      <div class="settings-grid">
        <div class="field"><label>Start um</label><input type="time" id="ig-time" value="${esc(c.time)}"></div>
        <div class="field"><label>Höchstens pro Nacht (Stunden)</label><input type="number" id="ig-hours" min="0.5" max="24" step="0.5" value="${c.max_hours}"></div>
        <div class="field"><label>Jede Datei prüfen alle (Tage)</label><input type="number" id="ig-days" min="1" max="365" value="${c.interval_days}"></div>
        <div class="field"><label>Lesegeschwindigkeit max. (MB/s, 0 = unbegrenzt)</label><input type="number" id="ig-mbs" min="0" value="${c.max_mb_s}"></div>
      </div>
      <p class="muted small">Die Prüfung läuft mit niedrigster Priorität und pausiert, solange über die Freigaben viel kopiert wird.
        Schafft sie nicht alles in einer Nacht, macht sie in der nächsten Nacht weiter.</p>
      <div class="row" style="justify-content:flex-end"><button class="btn primary" onclick="saveIgCfg()">Speichern</button></div>`)}
  </div>`;
}
window.saveIgCfg = () => act(() => api("integrity/config", {
  enabled: $("#ig-en").checked, auto_repair: $("#ig-rep").checked, raid_check: $("#ig-raid").checked,
  time: $("#ig-time").value, max_hours: +$("#ig-hours").value, interval_days: +$("#ig-days").value, max_mb_s: +$("#ig-mbs").value,
}), "Einstellungen gespeichert");

// ---------------------------------------------------------------- Externe Sicherung
function backupCard(s) {
  const r = s.running;
  const missing = !s.available.restic;
  const jobLine = (j) => {
    const l = j.last;
    const running = r && r.job === j.id;
    const st = running ? `<span class="badge info">läuft</span>` : !l ? '<span class="badge">noch nie gelaufen</span>'
      : l.ok ? `<span class="badge ok">ok</span>` : `<span class="badge bad">fehlgeschlagen</span>`;
    const when = j.schedule.mode === "connect" ? "beim Anschließen der Platte" : j.schedule.mode === "manual" ? "nur von Hand"
      : `${j.schedule.days.length === 7 ? "täglich" : j.schedule.days.map((d) => WD[d]).join(", ")} um ${esc(j.schedule.time)}`;
    const dk = /usb|platte|disk/i.test(j.dest_text || "") ? "disk" : /sftp|server|nas/i.test(j.dest_text || "") ? "net" : "cloud";
    return `<div class="bk-job">
      <div class="row spread" style="align-items:flex-start"><div class="row" style="flex-wrap:nowrap;align-items:flex-start;gap:10px;min-width:0">${bico(dk, running ? "var(--accent)" : l && !l.ok ? "var(--bad)" : "#8e95a3", true)}<div style="min-width:0"><b>${esc(j.name)}</b> ${st} ${j.enabled ? "" : '<span class="badge">pausiert</span>'}
        <div class="small muted">${j.sources.map((x) => esc(poolName(x.pool) + (x.path ? " / " + x.path : ""))).join(", ")} → ${esc(j.dest_text)}</div>
        <div class="small muted">🕑 ${when}${j.next ? " · nächste: " + fmtTime(j.next) : ""}</div></div></div>
        <div class="row">${running ? `<button class="btn" onclick="act(()=>api('backup/cancel',{}),'Wird abgebrochen …')">Abbrechen</button>`
          : `<button class="btn primary" ${missing ? "disabled" : ""} onclick='act(()=>api("backup/run",{id:${js(j.id)}}),"Sicherung gestartet")'>Jetzt sichern</button>`}
          <button class="btn" ${missing || !j.initialized ? "disabled" : ""} onclick='restoreDialog(${js(j.id)})'>Wiederherstellen …</button>
          <button class="btn" onclick='backupDialog(${js(j.id)})'>Bearbeiten</button></div></div>
      ${running ? `<div style="margin-top:8px"><div class="small">${esc(r.phase || "")}${r.total_bytes ? ` · ${fmtBytes(r.bytes_done)} von ${fmtBytes(r.total_bytes)}` : ""}${r.eta ? " · noch ca. " + fmtDur(r.eta) : ""}</div>
        <div class="progress"><div style="width:${r.percent || 0}%"></div></div><div class="small muted mono" style="word-break:break-all">${esc(r.current || "")}</div></div>` : ""}
      ${l && !running ? `<div class="small ${l.ok ? "muted" : ""}" style="margin-top:6px">Zuletzt ${fmtTime(l.t)} (${fmtDur(l.duration)}):
        ${l.ok ? `${fmtNum(l.files || 0)} Dateien, ${fmtBytes(l.added || 0)} neu übertragen${l.stats && l.stats.snapshots ? ` · ${l.stats.snapshots} Versionen, ${fmtBytes(l.stats.stored)} am Ziel` : ""}${l.warning ? ` · ⚠️ ${esc(l.warning)}` : ""}`
          : `❌ ${esc(l.error)}`}</div>` : ""}
    </div>`;
  };
  return `<div class="card">
    <div class="bc-head">${bico("cloud", "#3d9df3")}<div class="grow"><h2>Externe Sicherung</h2></div>
      <button class="btn primary" ${missing ? "disabled" : ""} onclick="backupDialog()">+ Neue Sicherung</button></div>
    <p class="muted small">Duplizierung schützt vor dem Ausfall einer Platte – aber nicht vor versehentlichem Löschen,
      Verschlüsselungstrojanern, Diebstahl oder Brand. Eine Sicherung legt verschlüsselte Versionen auf einer USB-Platte,
      einem anderen Server oder in der Cloud ab. Es werden nur Änderungen übertragen.</p>
    ${missing ? '<div class="banner warn">Das Sicherungsprogramm (restic) fehlt in dieser Installation.</div>' : ""}
    ${s.jobs.length ? s.jobs.map(jobLine).join("") : '<div class="muted small">Noch keine Sicherung eingerichtet.</div>'}
  </div>`;
}
const poolName = (pid) => { const p = (state.status.pools || []).find((x) => x.id === pid); return p ? p.name : pid; };

window.backupDialog = async (id, keepDraft) => {
  if (!keepDraft) {
    const j = id ? pz.bk.jobs.find((x) => x.id === id) : null;
    pz.draft = j ? JSON.parse(JSON.stringify(j)) : { name: "", sources: [], dest: { type: "disk" }, enabled: true,
      schedule: { mode: "daily", time: "01:30", days: [0, 1, 2, 3, 4, 5, 6] }, keep: { daily: 7, weekly: 4, monthly: 12, yearly: 3 },
      excludes: [], include_settings: true, check_monthly: true };
    if (!j) { try { pz.draft.password = (await api("backup/new_password")).password; } catch (e) { /* egal */ } }
  }
  try { pz.dests = await api("backup/dests"); } catch (e) { toast(e.message); return; }
  renderBackupDialog();
  if (!$("#dlg").open) $("#dlg").showModal();
};

function collectDraft() {
  const d = pz.draft; if (!$("#bk-name")) return d;
  d.name = $("#bk-name").value; d.enabled = $("#bk-en").checked;
  d.schedule.mode = $("#bk-mode").value; d.schedule.time = $("#bk-time") ? $("#bk-time").value : d.schedule.time;
  if ($("#bk-days")) d.schedule.days = [...document.querySelectorAll("#bk-days input:checked")].map((x) => +x.value);
  ["daily", "weekly", "monthly", "yearly"].forEach((k) => { d.keep[k] = +$("#bk-k-" + k).value; });
  d.excludes = $("#bk-ex").value.split("\n"); d.include_settings = $("#bk-set").checked; d.check_monthly = $("#bk-chk").checked;
  const t = d.dest.type;
  const v = (k) => ($("#bkd-" + k) ? $("#bkd-" + k).value.trim() : undefined);
  if (t === "disk") Object.assign(d.dest, { uuid: v("uuid"), path: v("path") });
  if (t === "pool") Object.assign(d.dest, { pool: v("pool"), path: v("path") });
  if (t === "sftp") Object.assign(d.dest, { host: v("host"), port: +v("port") || 22, user: v("user"), path: v("path") });
  if (t === "s3") Object.assign(d.dest, { endpoint: v("endpoint"), bucket: v("bucket"), prefix: v("prefix"), region: v("region"), key_id: v("key_id"), secret: v("secret") });
  if (t === "rest") Object.assign(d.dest, { url: v("url"), user: v("user"), password: v("password") });
  if (t === "rclone") Object.assign(d.dest, { path: v("path") });
  return d;
}

function destFields(d) {
  const ds = pz.dests;
  const f = (k, label, val, extra = "") => `<div class="field"><label>${label}</label><input type="text" id="bkd-${k}" value="${esc(val ?? "")}" ${extra}></div>`;
  if (d.type === "disk") {
    return `<div class="settings-grid"><div class="field"><label>Platte</label><select id="bkd-uuid">
      ${ds.disks.length ? ds.disks.map((x) => `<option value="${esc(x.uuid)}" ${d.uuid === x.uuid ? "selected" : ""}>${esc(x.label)} · ${fmtBytes(x.size)}${x.transport === "usb" ? " · USB" : ""}${x.mounted ? "" : " (nicht eingebunden)"}</option>`).join("")
        : '<option value="">Keine freie Platte gefunden – Platte anschließen</option>'}</select></div>
      ${f("path", "Ordner auf der Platte", d.path || "RAIDPool-Sicherung")}</div>
      <p class="muted small">Am besten eine eigene Platte, die nicht im Pool ist – z. B. eine USB-Platte, die man auch außer Haus lagern kann.</p>`;
  }
  if (d.type === "pool") {
    return `<div class="settings-grid"><div class="field"><label>Pool</label><select id="bkd-pool">${ds.pools.map((p) => `<option value="${esc(p.id)}" ${d.pool === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></div>
      ${f("path", "Ordner im Pool", d.path || "RAIDPool-Sicherung")}</div>
      <p class="muted small">Sinnvoll für einen zweiten Pool auf anderen Platten. Im selben Pool schützt die Sicherung nur vor Löschen, nicht vor Plattenausfall.</p>`;
  }
  if (d.type === "sftp") {
    return `<div class="settings-grid">${f("host", "Server", d.host, 'placeholder="z. B. nas.example.de"')}${f("port", "Port", d.port || 22, 'type="number"')}
      ${f("user", "Benutzer", d.user)}${f("path", "Ordner auf dem Server", d.path || "raidpool")}</div>
      <div class="field"><label>Öffentlicher SSH-Schlüssel von RAIDPool – beim Server unter <span class="mono">~/.ssh/authorized_keys</span> eintragen</label>
        ${ds.ssh_key ? `<textarea readonly rows="2" class="mono small" onclick="this.select()">${esc(ds.ssh_key)}</textarea>` : `<button type="button" class="btn" onclick="bkKey()">Schlüssel erzeugen</button>`}</div>`;
  }
  if (d.type === "s3") {
    return `<div class="settings-grid">${f("endpoint", "Endpunkt", d.endpoint, 'placeholder="z. B. s3.eu-central-003.backblazeb2.com"')}${f("bucket", "Bucket", d.bucket)}
      ${f("prefix", "Ordner im Bucket", d.prefix || "raidpool")}${f("region", "Region (optional)", d.region)}
      ${f("key_id", "Zugangsschlüssel (Key ID)", d.key_id)}${f("secret", "Geheimer Schlüssel", "", `type="password" placeholder="${d.has_secret ? "unverändert" : ""}"`)}</div>
      <p class="muted small">Für Backblaze B2, Wasabi, Hetzner Object Storage, Amazon S3, MinIO und andere S3-kompatible Speicher.</p>`;
  }
  if (d.type === "rest") {
    return `<div class="settings-grid">${f("url", "Adresse", d.url, 'placeholder="https://server:8000/raidpool"')}${f("user", "Benutzer (optional)", d.user)}
      ${f("password", "Passwort (optional)", "", `type="password" placeholder="${d.has_secret ? "unverändert" : ""}"`)}</div>
      <p class="muted small">restic REST-Server, z. B. auf einem zweiten NAS bei Freunden oder Verwandten.</p>`;
  }
  if (d.type === "rclone") {
    return d.remote ? `<div class="settings-grid"><div class="field"><label>Verbunden mit</label><div><span class="badge ok">${esc(ds.clouds[d.provider] || d.provider)}</span>
        <button type="button" class="btn" onclick="bkCloud()">Neu verbinden</button></div></div>${f("path", "Ordner in der Cloud", d.path || "RAIDPool")}</div>`
      : `<div class="row">${Object.entries(ds.clouds).map(([k, v]) => `<button type="button" class="btn" onclick="bkCloud('${k}')">${esc(v)}</button>`).join("")}</div>
        <p class="muted small">Anbieter wählen und anmelden. Die Daten werden vor dem Hochladen verschlüsselt – der Anbieter kann sie nicht lesen.</p>`;
  }
  return "";
}

function renderBackupDialog() {
  const d = pz.draft; const isNew = !d.id;
  const types = [["disk", "USB-/Einzelplatte"], ["pool", "Anderer Pool"], ["sftp", "Server (SFTP)"], ["s3", "S3-Speicher"], ["rest", "REST-Server"], ["rclone", "Cloud"]];
  const k = d.keep;
  $("#dlg").classList.add("wide");
  $("#dlg-body").innerHTML = `<h2>${isNew ? "Neue Sicherung" : "Sicherung bearbeiten"}</h2>
    <div class="settings-grid"><div class="field"><label>Name</label><input type="text" id="bk-name" value="${esc(d.name)}" placeholder="z. B. USB-Platte Keller"></div>
      <div class="field"><label>&nbsp;</label><label class="row small"><input type="checkbox" id="bk-en" ${d.enabled ? "checked" : ""}> eingeschaltet</label></div></div>
    <h3>Was sichern?</h3>
    <div class="row">${d.sources.map((x, i) => `<span class="folder-chip">📁 ${esc(poolName(x.pool))}${x.path ? " / " + esc(x.path) : " (ganzer Pool)"} <a onclick="bkRemoveSrc(${i})" title="entfernen">✕</a></span>`).join("")}
      <button type="button" class="btn" onclick="bkAddSrc()">+ Ordner</button></div>
    <label class="row small"><input type="checkbox" id="bk-set" ${d.include_settings ? "checked" : ""}> RAIDPool-Einstellungen mitsichern (für die Wiederherstellung nach Totalausfall)</label>
    <h3>Wohin?</h3>
    <div class="pills">${types.map(([t, l]) => `<button type="button" class="${d.dest.type === t ? "active" : ""}" onclick="bkType('${t}')">${l}</button>`).join("")}</div>
    ${destFields(d.dest)}
    <div class="row"><button type="button" class="btn" onclick="bkTest()">Verbindung testen</button><span id="bk-test" class="small"></span></div>
    <h3>Wann?</h3>
    <div class="settings-grid"><div class="field"><label>Zeitplan</label><select id="bk-mode" onchange="collectDraft();renderBackupDialog()">
      <option value="daily" ${d.schedule.mode === "daily" ? "selected" : ""}>Nach Zeitplan</option>
      ${d.dest.type === "disk" ? `<option value="connect" ${d.schedule.mode === "connect" ? "selected" : ""}>Sobald die Platte angeschlossen wird</option>` : ""}
      <option value="manual" ${d.schedule.mode === "manual" ? "selected" : ""}>Nur von Hand</option></select></div>
      ${d.schedule.mode === "daily" ? `<div class="field"><label>Uhrzeit</label><input type="time" id="bk-time" value="${esc(d.schedule.time)}"></div>` : ""}</div>
    ${d.schedule.mode === "daily" ? `<div class="row small" id="bk-days">${WD.map((w, i) => `<label class="row"><input type="checkbox" value="${i}" ${d.schedule.days.includes(i) ? "checked" : ""}> ${w}</label>`).join("")}</div>` : ""}
    ${det("pz-bk-adv", "Versionen aufbewahren und Weiteres", `
      <div class="settings-grid">
        <div class="field"><label>Tägliche Versionen</label><input type="number" min="0" id="bk-k-daily" value="${k.daily}"></div>
        <div class="field"><label>Wöchentliche</label><input type="number" min="0" id="bk-k-weekly" value="${k.weekly}"></div>
        <div class="field"><label>Monatliche</label><input type="number" min="0" id="bk-k-monthly" value="${k.monthly}"></div>
        <div class="field"><label>Jährliche</label><input type="number" min="0" id="bk-k-yearly" value="${k.yearly}"></div></div>
      <label class="row small"><input type="checkbox" id="bk-chk" ${d.check_monthly ? "checked" : ""}> Einmal im Monat stichprobenartig prüfen, ob die Sicherung lesbar ist</label>
      <div class="field"><label>Ausnahmen (eine pro Zeile, z. B. <span class="mono">*.iso</span> oder <span class="mono">Downloads</span>)</label>
        <textarea id="bk-ex" rows="3" class="mono small">${esc((d.excludes || []).join("\n"))}</textarea></div>`)}
    ${isNew ? `<div class="banner warn" style="margin-top:12px"><b>Passwort der Sicherung – bitte notieren!</b><br>
      <span class="mono" style="font-size:16px;user-select:all">${esc(d.password || "")}</span>
      <div class="small">Ohne dieses Passwort lässt sich die Sicherung nach einem Totalausfall nicht öffnen. RAIDPool zeigt es später unter „Bearbeiten“ wieder an.</div>
      <label class="row small"><input type="checkbox" id="bk-noted"> Ich habe das Passwort notiert</label></div>`
      : `<div class="row" style="margin-top:12px"><button type="button" class="btn" onclick='bkShowPw(${js(d.id)})'>🔑 Passwort anzeigen</button><span id="bk-pw" class="mono"></span></div>`}
    <div class="row spread" style="margin-top:14px">
      <div>${isNew ? "" : `<button type="button" class="btn danger" onclick='bkDelete(${js(d.id)})'>Löschen</button>`}</div>
      <div class="row"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" onclick="bkSave()">Speichern</button></div></div>`;
}
window.renderBackupDialog = renderBackupDialog; window.collectDraft = collectDraft;
window.bkType = (t) => { collectDraft(); const old = pz.draft.dest; pz.draft.dest = { type: t }; if (t === old.type) pz.draft.dest = old;
  if (t !== "disk" && pz.draft.schedule.mode === "connect") pz.draft.schedule.mode = "daily"; renderBackupDialog(); };
window.bkRemoveSrc = (i) => { collectDraft(); pz.draft.sources.splice(i, 1); renderBackupDialog(); };
window.bkAddSrc = () => { collectDraft(); pickFolder({ title: "Ordner zum Sichern", ok: "Diesen Ordner sichern",
  onPick: (pool, path) => { pz.draft.sources.push({ pool, path }); backupDialog(null, true); }, onCancel: () => backupDialog(null, true) }); };
window.bkKey = async () => { collectDraft(); try { await api("backup/ssh_key", {}); backupDialog(null, true); } catch (e) { toast(e.message); } };
window.bkTest = async () => { const d = collectDraft(); $("#bk-test").textContent = "Prüfe …";
  try { const r = await api("backup/test", { id: d.id, dest: d.dest }); $("#bk-test").textContent = (r.ok ? "✅ " : "❌ ") + r.message; }
  catch (e) { $("#bk-test").textContent = "❌ " + e.message; } };
window.bkShowPw = async (id) => { try { $("#bk-pw").textContent = (await api("backup/password", { id })).password; } catch (e) { toast(e.message); } };
window.bkSave = async () => {
  const d = collectDraft();
  if (!d.id && !$("#bk-noted").checked) { toast("Bitte bestätigen, dass das Passwort notiert ist"); return; }
  try { await api("backup/save", d); $("#dlg").close(); $("#dlg").classList.remove("wide"); toast("Sicherung gespeichert"); refresh(); }
  catch (e) { toast("Fehler: " + e.message); }
};
window.bkDelete = (id) => {
  if (!confirm("Diese Sicherung aus RAIDPool entfernen?\n\nDie bereits gesicherten Daten am Ziel bleiben erhalten und können später mit demselben Passwort wieder eingebunden werden.")) return;
  $("#dlg").close(); act(() => api("backup/delete", { id }), "Sicherung entfernt");
};

window.bkCloud = async (provider) => {
  collectDraft();
  provider = provider || pz.draft.dest.provider;
  let r;
  try { r = await api("backup/cloud_start", { provider }); } catch (e) { toast("Fehler: " + e.message); return; }
  $("#dlg-body").innerHTML = `<h2>Mit ${esc(pz.dests.clouds[provider])} verbinden</h2>
    <ol class="small">
      <li><a class="btn primary" href="${esc(r.login_url)}" target="_blank" rel="noopener">Anmeldeseite öffnen</a> und anmelden bzw. den Zugriff erlauben.</li>
      <li>Danach zeigt der Browser eine <b>Fehlerseite</b> („Diese Seite ist nicht erreichbar“, Adresse beginnt mit <span class="mono">127.0.0.1:53682</span>). Das ist richtig so.</li>
      <li>Die <b>komplette Adresse</b> dieser Fehlerseite aus der Adresszeile kopieren und hier einfügen:</li></ol>
    <div class="field"><input type="text" id="bk-cloud-url" placeholder="http://127.0.0.1:53682/?state=…&code=…"></div>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="api('backup/cloud_cancel',{});backupDialog(null,true)">Abbrechen</button>
      <button type="button" class="btn primary" id="bk-cloud-ok">Verbinden</button></div>`;
  $("#bk-cloud-ok").onclick = async () => {
    $("#bk-cloud-ok").disabled = true;
    try { const x = await api("backup/cloud_finish", { url: $("#bk-cloud-url").value, name: pz.draft.name });
      pz.draft.dest = { type: "rclone", provider: x.provider, remote: x.remote, path: "RAIDPool" }; toast("Verbunden"); backupDialog(null, true); }
    catch (e) { toast("Fehler: " + e.message); $("#bk-cloud-ok").disabled = false; }
  };
};

// ---- Wiederherstellen
window.restoreDialog = async (id) => {
  const j = pz.bk.jobs.find((x) => x.id === id);
  $("#dlg").classList.add("wide");
  $("#dlg-body").innerHTML = `<h2>Wiederherstellen: ${esc(j.name)}</h2><div class="phase"><div class="spinner"></div> Versionen werden geladen …</div>`;
  if (!$("#dlg").open) $("#dlg").showModal();
  let data;
  try { data = await api(`backup/snapshots?job=${encodeURIComponent(id)}`); }
  catch (e) { $("#dlg-body").innerHTML = `<h2>Wiederherstellen</h2><p>Fehler: ${esc(e.message)}</p><div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button></div>`; return; }
  if (!data.snapshots.length) { $("#dlg-body").innerHTML = '<h2>Wiederherstellen</h2><p>Noch keine Version vorhanden.</p><div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$(\'#dlg\').close()">Schließen</button></div>'; return; }
  pz.rs = { id, snaps: data.snapshots, roots: data.roots, snap: data.snapshots[0].id, path: null, sel: new Set() };
  rsRender();
};
async function rsRender() {
  const s = pz.rs;
  let list = null;
  if (s.path) {
    $("#rs-list") && ($("#rs-list").innerHTML = '<div class="phase" style="padding:10px"><div class="spinner"></div> lädt …</div>');
    try { list = await api(`backup/ls?job=${encodeURIComponent(s.id)}&snap=${encodeURIComponent(s.snap)}&path=${encodeURIComponent(s.path)}`); }
    catch (e) { toast(e.message); s.path = null; }
  }
  const root = s.path ? s.roots.find((r) => s.path === r.path || s.path.startsWith(r.path + "/")) : null;
  const rel = root ? s.path.slice(root.path.length).replace(/^\//, "") : "";
  const crumbs = [`<a onclick="rsGo(null)">Übersicht</a>`].concat(root ? [`<a onclick='rsGo(${js(root.path)})'>${esc(root.label)}</a>`] : [])
    .concat(rel ? rel.split("/").map((x, i, a) => `<a onclick='rsGo(${js(root.path + "/" + a.slice(0, i + 1).join("/"))})'>${esc(x)}</a>`) : []).join(" / ");
  const rows = s.path ? (list ? list.items : []).map((it) => `<div class="picker-row" style="grid-template-columns:auto 1fr auto auto">
      <input type="checkbox" ${s.sel.has(it.path) ? "checked" : ""} onclick='event.stopPropagation();rsSel(${js(it.path)}, this.checked)'>
      <span class="picker-name" ${it.dir ? `onclick='rsGo(${js(it.path)})' style="cursor:pointer"` : ""}>${it.dir ? "📁" : "📄"} ${esc(it.name)}</span>
      <span class="muted small">${it.dir ? "" : fmtBytes(it.size)}</span><span class="muted small">${it.mtime ? new Date(it.mtime).toLocaleString("de-DE") : ""}</span></div>`).join("")
    : s.roots.map((r) => `<div class="picker-row" style="grid-template-columns:auto 1fr auto"><input type="checkbox" ${s.sel.has(r.path) ? "checked" : ""} onclick='rsSel(${js(r.path)}, this.checked)'>
      <span class="picker-name" onclick='rsGo(${js(r.path)})' style="cursor:pointer">🗄️ ${esc(r.label)}</span><span>›</span></div>`).join("");
  $("#dlg-body").innerHTML = `<h2>Wiederherstellen</h2>
    <div class="field"><label>Stand vom</label><select id="rs-snap">${s.snaps.map((x) => `<option value="${esc(x.id)}" ${x.id === s.snap ? "selected" : ""}>${new Date(x.time).toLocaleString("de-DE")}${x.summary ? " · " + fmtNum(x.summary.total_files_processed) + " Dateien" : ""}</option>`).join("")}</select></div>
    <div class="crumbs picker-crumbs">${crumbs}</div>
    <div class="picker" id="rs-list" style="max-height:42vh">${rows || '<div class="muted small" style="padding:12px">Leer.</div>'}</div>
    <div class="field" style="margin-top:10px"><label>Wohin?</label><select id="rs-mode">
      <option value="folder">In neuen Ordner „Wiederhergestellt“ im Pool (nichts wird überschrieben)</option>
      <option value="original">An den ursprünglichen Ort (vorhandene Dateien werden überschrieben)</option></select></div>
    <div class="row spread"><span class="small muted">${s.sel.size} ausgewählt</span>
      <div class="row"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button>
      <button type="button" class="btn primary" ${s.sel.size ? "" : "disabled"} onclick="rsGoRestore()">Wiederherstellen</button></div></div>`;
  $("#rs-snap").onchange = (e) => { s.snap = e.target.value; s.sel.clear(); rsRender(); };
}
window.rsGo = (p) => { pz.rs.path = p; rsRender(); };
window.rsSel = (p, on) => { on ? pz.rs.sel.add(p) : pz.rs.sel.delete(p); const b = document.querySelector("#dlg-body .btn.primary"); if (b) b.disabled = !pz.rs.sel.size;
  const c = document.querySelector("#dlg-body .row.spread .small.muted"); if (c) c.textContent = pz.rs.sel.size + " ausgewählt"; };
window.rsGoRestore = () => {
  const s = pz.rs; const mode = $("#rs-mode").value;
  if (mode === "original" && !confirm("Vorhandene Dateien am ursprünglichen Ort werden mit dem gesicherten Stand überschrieben. Fortfahren?")) return;
  $("#dlg").close();
  act(() => api("backup/restore", { id: s.id, snap: s.snap, paths: [...s.sel], mode }), "Wiederherstellung gestartet – Fortschritt in der Karte „Externe Sicherung“");
};

// ---------------------------------------------------------------- Dateiversionen
function versionsCard(s) {
  const c = s.config;
  const totalB = Object.values(s.pools).reduce((a, p) => a + (p.bytes || 0), 0);
  const totalF = Object.values(s.pools).reduce((a, p) => a + (p.files || 0), 0);
  const oldest = Math.min(...Object.values(s.pools).map((p) => p.oldest || Infinity));
  return `<div class="card">
    <div class="bc-head">${bico("clock", "#f2994a")}<div class="grow"><h2>Dateiversionen</h2></div>
      <div class="row">${s.folders.length ? `<span class="badge ok">${s.folders.length} Freigabe${s.folders.length > 1 ? "n" : ""}</span>` : '<span class="badge">aus</span>'}
      ${s.folders.length ? `<button class="btn primary" onclick="vsBrowse()">Datei wiederherstellen …</button>` : ""}</div></div>
    <p class="muted small">Geänderte Dateien werden alle ${c.interval_minutes} Minuten aufgehoben und ${c.keep_days} Tage behalten.
      Unter Windows erscheinen sie per Rechtsklick → <b>Eigenschaften → Vorherige Versionen</b>. Eingeschaltet wird das pro Freigabe
      (Freigabe bearbeiten → „Vorherige Versionen“).</p>
    ${s.folders.length ? `<div class="stats">
      <div class="stat"><b>${fmtNum(totalF)}</b><span>Versionen</span></div>
      <div class="stat"><b>${fmtBytes(totalB)}</b><span>belegt</span></div>
      <div class="stat"><b>${isFinite(oldest) ? fmtTime(oldest) : "–"}</b><span>älteste</span></div>
      <div class="stat"><b>${s.last_run ? fmtTime(s.last_run) : "–"}</b><span>zuletzt</span></div></div>
      <div class="small muted">Freigaben: ${s.shares.filter((x) => x.versions).map((x) => esc(x.name)).join(", ")}</div>` : ""}
    ${s.error ? `<div class="small">⚠️ ${esc(s.error)}</div>` : ""}${s.read_only ? '<div class="small muted">Schreibschutz aktiv – es werden keine Versionen angelegt.</div>' : ""}
    ${det("pz-vs-cfg", "Einstellungen Dateiversionen", `<div class="settings-grid">
      <div class="field"><label>Alle … Minuten nach Änderungen suchen</label><input type="number" id="vs-int" min="5" max="1440" value="${c.interval_minutes}"></div>
      <div class="field"><label>Versionen behalten (Tage)</label><input type="number" id="vs-keep" min="1" max="3650" value="${c.keep_days}"></div>
      <div class="field"><label>Größere Dateien auslassen (MB)</label><input type="number" id="vs-max" min="1" value="${c.max_file_mb}"></div>
      <div class="field"><label>Höchstens Platz (% des Pools)</label><input type="number" id="vs-pct" min="1" max="50" value="${c.max_percent}"></div></div>
      <div class="row" style="justify-content:flex-end"><button class="btn" onclick="act(()=>api('versions/run',{}),'Suche gestartet')">Jetzt suchen</button>
        <button class="btn primary" onclick="saveVsCfg()">Speichern</button></div>`)}
  </div>`;
}
window.saveVsCfg = () => act(() => api("versions/config", { interval_minutes: +$("#vs-int").value, keep_days: +$("#vs-keep").value,
  max_file_mb: +$("#vs-max").value, max_percent: +$("#vs-pct").value }), "Einstellungen gespeichert");

window.vsBrowse = async (pool, path) => {
  const s = pz.vs;
  $("#dlg").classList.add("wide");
  if (!pool) {
    $("#dlg-body").innerHTML = `<h2>Datei wiederherstellen</h2><div class="picker">${s.folders.map((f) => `<div class="picker-row" onclick='vsBrowse(${js(f.pool)}, ${js(f.path)})' style="cursor:pointer">
      <span class="picker-name">📁 ${esc(f.pool_name)}${f.path ? " / " + esc(f.path) : ""}</span><span></span><span>›</span></div>`).join("")}</div>
      <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button></div>`;
    if (!$("#dlg").open) $("#dlg").showModal();
    return;
  }
  let d;
  try { d = await api(`versions/browse?pool=${encodeURIComponent(pool)}&path=${encodeURIComponent(path)}`); } catch (e) { toast(e.message); return; }
  const parts = path ? path.split("/") : [];
  const crumbs = [`<a onclick="vsBrowse()">Übersicht</a>`, `<a onclick='vsBrowse(${js(pool)}, "")'>${esc(poolName(pool))}</a>`]
    .concat(parts.map((x, i) => `<a onclick='vsBrowse(${js(pool)}, ${js(parts.slice(0, i + 1).join("/"))})'>${esc(x)}</a>`)).join(" / ");
  $("#dlg-body").innerHTML = `<h2>Datei wiederherstellen</h2><div class="crumbs picker-crumbs">${crumbs}</div>
    <div class="picker" style="max-height:50vh">${d.items.length ? d.items.map((it) => `<div class="picker-row" style="cursor:pointer;grid-template-columns:1fr auto auto"
        onclick='${it.dir ? `vsBrowse(${js(pool)}, ${js(it.path)})` : `vsFile(${js(pool)}, ${js(it.path)})`}'>
      <span class="picker-name">${it.dir ? "📁" : "📄"} ${esc(it.name)} ${it.deleted ? '<span class="badge warn">gelöscht</span>' : ""}</span>
      <span class="muted small">${it.dir ? "" : it.versions ? it.versions + " Version" + (it.versions > 1 ? "en" : "") : "keine Versionen"}</span><span>›</span></div>`).join("")
      : '<div class="muted small" style="padding:12px">Leer.</div>'}</div>
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button></div>`;
  if (!$("#dlg").open) $("#dlg").showModal();
};
window.vsFile = async (pool, path) => {
  let d;
  try { d = await api(`versions/list?pool=${encodeURIComponent(pool)}&path=${encodeURIComponent(path)}`); } catch (e) { toast(e.message); return; }
  const up = path.split("/").slice(0, -1).join("/");
  $("#dlg-body").innerHTML = `<h2>Versionen</h2><p class="mono small">${esc(path)}</p>
    <div class="picker">${d.versions.length ? d.versions.map((v) => `<div class="picker-row" style="grid-template-columns:1fr auto auto">
      <span class="picker-name">🕘 ${fmtTime(v.t)}</span><span class="muted small">${fmtBytes(v.size)} · geändert ${fmtTime(v.mtime)}</span>
      <span class="row" style="flex-wrap:nowrap"><button type="button" class="btn" onclick='vsRestore(${js(pool)}, ${js(path)}, ${js(v.snap)}, "copy")'>Als Kopie</button>
      <button type="button" class="btn" onclick='vsRestore(${js(pool)}, ${js(path)}, ${js(v.snap)}, "replace")'>Ersetzen</button></span></div>`).join("")
      : '<div class="muted small" style="padding:12px">Keine Versionen.</div>'}</div>
    <p class="muted small">„Als Kopie“ legt die Version neben der Datei ab. „Ersetzen“ überschreibt die aktuelle Datei – deren Stand wird vorher selbst als Version aufgehoben.</p>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick='vsBrowse(${js(pool)}, ${js(up)})'>Zurück</button></div>`;
};
window.vsRestore = async (pool, path, snap, mode) => {
  try { const r = await api("versions/restore", { pool, path, snap, mode }); toast("Wiederhergestellt: " + r.path); vsFile(pool, path); }
  catch (e) { toast("Fehler: " + e.message); }
};

// ---------------------------------------------------------------- Wochenbericht
window.reportCard = (s) => {
  const c = s.config;
  const WDL = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
  return `<div class="card">
    <div class="bc-head">${bico("mail", "#a875e8")}<div class="grow"><h2>Wochenbericht</h2></div>${c.enabled ? `<span class="badge ok">${WDL[c.weekday]}s um ${esc(c.time)}</span>` : '<span class="badge">aus</span>'}</div>
    <p class="muted small">Einmal pro Woche eine Zusammenfassung: Plattenzustand, Speicherplatz, Duplizierung, Integritätsprüfung und Sicherungen.
      Als Push aufs Handy, per E-Mail (wenn in Home Assistant ein E-Mail-Benachrichtigungsdienst eingerichtet ist) oder als Meldung in Home Assistant.</p>
    <pre class="small" style="white-space:pre-wrap;background:var(--bg);padding:10px;border-radius:10px;margin:8px 0">${esc(s.preview)}</pre>
    ${det("pz-rp-cfg", "Einstellungen Wochenbericht", `
      <label class="row small"><input type="checkbox" id="rp-en2" ${c.enabled ? "checked" : ""}> Wochenbericht senden</label>
      <div class="settings-grid"><div class="field"><label>Tag</label><select id="rp-wd">${WDL.map((d, i) => `<option value="${i}" ${c.weekday === i ? "selected" : ""}>${d}</option>`).join("")}</select></div>
        <div class="field"><label>Uhrzeit</label><input type="time" id="rp-tm" value="${esc(c.time)}"></div></div>
      <div class="field"><label>Senden an</label>${s.targets.length ? s.targets.map((t) => `<label class="row small"><input type="checkbox" class="rp-t" value="${esc(t)}" ${c.targets.includes(t) ? "checked" : ""}> ${esc(t)}</label>`).join("")
        : '<span class="muted small">Keine Benachrichtigungsdienste gefunden (z. B. Home-Assistant-App auf dem Handy).</span>'}</div>
      <label class="row small"><input type="checkbox" id="rp-pers" ${c.persistent ? "checked" : ""}> Auch als Meldung in Home Assistant</label>
      <label class="row small"><input type="checkbox" id="rp-only" ${c.only_problems ? "checked" : ""}> Nur senden, wenn es etwas zu beachten gibt</label>
      <div class="row" style="justify-content:flex-end"><button class="btn" onclick="act(()=>api('report/send',{}),'Bericht gesendet')">Jetzt senden</button>
        <button class="btn primary" onclick="saveReport()">Speichern</button></div>`)}
  </div>`;
};
window.saveReport = () => act(() => api("report/config", { enabled: $("#rp-en2").checked, weekday: +$("#rp-wd").value, time: $("#rp-tm").value,
  targets: [...document.querySelectorAll(".rp-t:checked")].map((x) => x.value), persistent: $("#rp-pers").checked, only_problems: $("#rp-only").checked }), "Einstellungen gespeichert");
