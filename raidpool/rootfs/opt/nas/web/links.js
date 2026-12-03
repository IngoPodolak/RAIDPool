"use strict";
// RAIDPool – Freigabe-Links (extern, wie Google Drive) im Reiter „Freigaben“

const lnk = { data: null, haUsers: null };
const MODE_TXT = { public: "🌍 Jeder mit Link", ha: "🏠 Home-Assistant-Anmeldung", password: "🔑 Eigenes Login" };
const PERM_TXT = { r: "Lesen", rw: "Lesen + Schreiben", rwd: "Lesen, Schreiben, Löschen" };

window.copyText = window.copyText || ((t) => navigator.clipboard.writeText(t).then(() => toast("Kopiert")));

window.renderLinks = async function () {
  const box = $("#links-box"); if (!box) return;
  window.setHtml(box, await window.linksHtml());
};

window.linksHtml = async function () {
  try { lnk.data = await api("links"); } catch (e) { return `<div class="card">Fehler: ${esc(e.message)}</div>`; }
  const d = lnk.data; const c = d.cfg;
  const pending = d.requests.filter((r) => r.status === "pending");
  const addrOk = !!c.base_url;
  return `
  <div class="row spread" style="margin-top:8px"><h2 class="ih">${bico("link", "#2fb3a1", true)} Externe Links</h2><div class="row">
    <button class="btn" onclick="linkCfgDialog()">Einstellungen</button>
    <button class="btn primary" onclick="linkDialog()">+ Link</button></div></div>
  <div class="muted small" style="margin:-4px 0 10px">Datenweg: ${c.direct_status && c.direct_status.usable ? `⚡ direkt über <span class="mono">${esc(c.direct_status.base)}</span>` : c.direct ? "⚠️ direkter Weg eingeschaltet, aber noch nicht bereit (Einstellungen)" : "☁️ normaler Weg"}${c.p2p && c.p2p_available ? " · 🔗 Peer-to-Peer" : ""}</div>
  ${c.ha_route && c.ha_route.ok === false ? `<div class="banner warn" style="margin:0 0 12px"><b>Links über die HA-Adresse funktionieren noch nicht:</b>
    ${esc(c.ha_route.reason)}${c.integration && !c.integration.installed ? " (Integration nicht installiert – Reiter „Home Assistant“)" : ""}
    <div class="row" style="margin-top:8px"><button class="btn primary" onclick="restartHa()">Home Assistant jetzt neu starten</button></div></div>` : ""}
  ${!c.enabled ? `<div class="card"><b>Externe Links sind ausgeschaltet.</b>
    <p class="muted small">Damit kannst du Ordner per Link nach außen freigeben – wie bei Google Drive. Das öffnet einen Zugang
      aus dem Internet; jeder Link hat aber eigene Rechte, Anmeldung und Ablaufdatum.</p>
    <button class="btn primary" onclick="act(()=>api('links/cfg',{enabled:true}),'Externe Links eingeschaltet')">Externe Links einschalten</button></div>` : ""}
  ${c.enabled && !c.running ? `<div class="banner warn" style="margin:0 0 12px">Link-Server läuft nicht${c.server_error ? ": " + esc(c.server_error) : ""}.</div>`
    : c.server_error ? `<div class="muted small" style="margin:-4px 0 10px">ℹ️ ${esc(c.server_error)}</div>` : ""}
  ${!addrOk ? `<div class="banner warn" style="margin:0 0 12px">Noch keine externe Adresse bekannt – unter <b>Einstellungen</b> festlegen, damit die Links von außen funktionieren.</div>` : ""}
  ${pending.length ? `<div class="card" style="border-color:var(--accent)"><b>🔔 Zugriffsanfragen (${pending.length})</b>
    ${pending.map((r) => `<div class="row spread" style="padding:10px 0;border-bottom:1px solid var(--line)">
      <div><b>${esc(r.name)}</b> ${r.contact ? `<span class="muted small">· ${esc(r.contact)}</span>` : ""}
        <div class="small">${r.link_name ? `für <b>${esc(r.link_name)}</b>` : "ohne bestimmten Ordner"} · möchte ${esc(PERM_TXT[r.want])} · ${fmtTime(r.created)}</div>
        ${r.message ? `<div class="small muted">„${esc(r.message)}“</div>` : ""}</div>
      <div class="row"><button class="btn" onclick='decideDialog(${js(r.id)})'>Erlauben …</button>
        <button class="btn danger" onclick='decide(${js(r.id)}, false)'>Ablehnen</button></div></div>`).join("")}</div>` : ""}
  ${d.transfers.length ? `<div class="card small">${d.transfers.map((t) => `${t.kind === "upload" ? "⬆️" : "⬇️"} <b>${esc(t.link)}</b>: ${esc(t.name)} – ${fmtBytes(t.bytes)} / ${fmtBytes(t.total)}`).join("<br>")}</div>` : ""}
  ${d.links.length ? `<div class="grid">${d.links.map(linkCard).join("")}</div>`
    : `<div class="card empty">Noch kein Link. Mit einem Link kann jemand von außen Dateien ansehen, herunterladen oder hochladen – wie bei Google Drive.
       Lege einen über „+ Link“ an oder über „🔗 Link“ an einer Freigabe.</div>`}
  ${d.requests.some((r) => r.status !== "pending") ? `<details class="card"><summary class="small">Frühere Anfragen</summary>
    ${d.requests.filter((r) => r.status !== "pending").slice(0, 30).map((r) => `<div class="row spread small" style="padding:4px 0">
      <span>${esc(r.name)} · ${r.link_name ? esc(r.link_name) : "–"} · ${fmtTime(r.created)}</span>
      <span>${{ approved: '<span class="badge ok">erlaubt</span>', denied: '<span class="badge bad">abgelehnt</span>', expired: '<span class="badge">abgelaufen</span>' }[r.status] || esc(r.status)}
      <button class="btn" style="padding:1px 8px;font-size:12px" onclick='delRequest(${js(r.id)})'>✕</button></span></div>`).join("")}</details>` : ""}`;
};

function linkCard(l) {
  const lim = l.limits || {}; const u = l.used || {};
  const limTxt = l.perm !== "r" ? [lim.total_mb ? `${fmtBytes(u.bytes)} / ${fmtBytes(lim.total_mb * 1e6)}` : `${fmtBytes(u.bytes)} hochgeladen`,
    lim.files ? `${u.files || 0} / ${lim.files} Dateien` : `${u.files || 0} Dateien`, lim.file_mb ? `max. ${lim.file_mb} MB/Datei` : ""].filter(Boolean).join(" · ") : "";
  const off = !l.enabled || l.expired;
  return `<div class="card" style="${off ? "opacity:.6" : ""}">
    <div class="row spread"><b style="font-size:15px">🔗 ${esc(l.name)}</b>
      <span>${l.expired ? '<span class="badge bad">abgelaufen</span>' : !l.enabled ? '<span class="badge">aus</span>' : ""}</span></div>
    <div class="small muted" style="margin:2px 0 6px">📂 ${esc(l.pool_name)} › ${esc(l.path || "(ganzer Pool)")}</div>
    <div class="row" style="flex-wrap:wrap;gap:6px"><span class="badge info">${MODE_TXT[l.mode]}</span><span class="badge">${PERM_TXT[l.perm]}</span>
      ${l.mode === "password" ? `<span class="badge">Benutzer: ${esc(l.login_user)}</span>` : ""}
      ${l.mode === "ha" && (l.ha_users || []).length ? `<span class="badge">${l.ha_users.length} HA-Benutzer</span>` : ""}
      ${l.listed !== false && l.mode !== "public" ? '<span class="badge">auf der Startseite</span>' : ""}</div>
    <div class="small" style="margin-top:6px">${l.expires ? `gültig bis ${fmtTime(l.expires)}` : "läuft nicht ab"}
      · ${(l.stats || {}).views || 0}× geöffnet · ${(l.stats || {}).downloads || 0} Downloads</div>
    ${limTxt ? `<div class="small muted">${esc(limTxt)}</div>` : ""}
    <div class="row" style="margin-top:8px"><input type="text" readonly value="${esc(l.url)}" style="flex:1;font-size:12px" onclick="this.select()">
      <button class="btn" title="Link kopieren" onclick='copyText(${js(l.url)})'>⧉</button></div>
    <div class="row" style="margin-top:10px;flex-wrap:wrap">
      <button class="btn primary" onclick='shareLink(${js(l.id)})'>📤 Teilen</button>
      <button class="btn" onclick='linkDialog(${js(l.id)})'>Bearbeiten</button>
      <button class="btn" onclick='linkToggle(${js(l.id)}, ${!l.enabled})'>${l.enabled ? "Ausschalten" : "Einschalten"}</button>
      <button class="btn danger" onclick='linkDelete(${js(l.id)}, ${js(l.name)})'>Löschen</button></div>
  </div>`;
}

window.linkToggle = (id, on) => act(() => api("links/update", { id, enabled: on }), on ? "Link eingeschaltet" : "Link ausgeschaltet");
window.linkDelete = (id, name) => { if (confirm(`Link „${name}“ löschen? Wer ihn hat, kommt danach nicht mehr an die Dateien.`)) act(() => api("links/delete", { id }), "Link gelöscht"); };
window.delRequest = (id) => act(() => api("links/request_delete", { id }));
window.decide = (id, allow, extra) => act(() => api("links/decide", Object.assign({ id, allow }, extra || {})), allow ? "Zugriff erlaubt" : "Abgelehnt");

function poolSel(id, sel) {
  return `<select id="${id}">${(state.status.pools || []).map((p) => `<option value="${esc(p.id)}" ${p.id === sel ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>`;
}

window.decideDialog = (id) => {
  const r = lnk.data.requests.find((x) => x.id === id);
  $("#dlg-body").innerHTML = `<h2>Zugriff für ${esc(r.name)} erlauben</h2>
    <p class="muted small">${r.link_name ? `Für den Link „${esc(r.link_name)}“. ` : ""}${esc(r.name)} bekommt einen eigenen Link, der auf der Anfrage-Seite erscheint.</p>
    <div class="settings-grid">
      <div class="field"><label>Rechte</label><select id="dd-perm">${Object.entries(PERM_TXT).map(([k, v]) => `<option value="${k}" ${k === r.want ? "selected" : ""}>${v}</option>`).join("")}</select></div>
      <div class="field"><label>Gültig für Tage (0 = unbegrenzt)</label><input type="number" id="dd-days" min="0" value="${lnk.data.cfg.default_days}"></div>
      ${r.link ? "" : `<div class="field"><label>Pool</label>${poolSel("dd-pool", (state.status.pools[0] || {}).id)}</div>
        <div class="field"><label>Ordner</label><div class="row"><input type="text" id="dd-path" placeholder="z. B. Austausch/${esc(r.name)}" style="flex:1">
          <button type="button" class="btn" id="dd-browse">…</button></div></div>`}
    </div>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="dd-ok">Erlauben</button></div>`;
  const ddb = $("#dd-browse");
  if (ddb) ddb.onclick = () => {
    const keep = { perm: $("#dd-perm").value, days: $("#dd-days").value };
    window.pickFolder({ title: `Ordner für ${r.name}`, pool: $("#dd-pool").value, path: $("#dd-path").value,
      onPick: (pool, path) => { decideDialog(id); $("#dd-pool").value = pool; $("#dd-path").value = path; $("#dd-perm").value = keep.perm; $("#dd-days").value = keep.days; },
      onCancel: () => decideDialog(id) });
  };
  $("#dd-ok").onclick = () => {
    const extra = { perm: $("#dd-perm").value, days: +$("#dd-days").value };
    if (!r.link) { extra.pool = $("#dd-pool").value; extra.path = $("#dd-path").value; }
    $("#dlg").close(); decide(id, true, extra);
  };
  if (!$("#dlg").open) $("#dlg").showModal();
};

window.linkDialog = async (id, preset, draft) => {
  const base = id ? lnk.data.links.find((x) => x.id === id) : Object.assign({ mode: "public", perm: "r", limits: {}, enabled: true, requests: true, listed: true,
    expires: lnk.data.cfg.default_days ? Math.floor(Date.now() / 1000) + lnk.data.cfg.default_days * 86400 : null }, preset || {});
  const l = Object.assign({}, base, draft || {});
  // Neuer Link ohne Ordner: zuerst den Ordner aussuchen
  if (!id && !draft && !l.pool && !l.share) {
    return window.pickFolder({ title: "Welcher Ordner soll geteilt werden?", ok: "Diesen Ordner teilen",
      onPick: (pool, path) => window.linkDialog(null, preset, { pool, path, share: null,
        name: path ? path.split("/").pop() : ((state.status.pools.find((p) => p.id === pool) || {}).name || "") }) });
  }
  if (!lnk.haUsers) { try { lnk.haUsers = await api("links/ha_users"); } catch (e) { lnk.haUsers = []; } }
  const shares = (sh.st && sh.st.shares) || [];
  const expDays = draft && draft.days != null ? draft.days : (l.expires ? Math.max(1, Math.round((l.expires * 1000 - Date.now()) / 86400000)) : 0);
  const lim = l.limits || {};
  const share = l.share ? shares.find((s) => s.id === l.share) : null;
  const poolName = (pid) => ((state.status.pools || []).find((p) => p.id === pid) || {}).name || pid || "–";
  const where = share ? `Freigabe „${share.name}“ (${poolName(share.pool)} › ${share.path || "ganzer Pool"})`
    : `${poolName(l.pool)} › ${l.path || "ganzer Pool"}`;
  $("#dlg-body").innerHTML = `<h2>${id ? "Link bearbeiten" : "Neuer Link"}</h2>
    <div class="field"><label>Ordner</label>
      <div class="row" style="flex-wrap:wrap"><span class="folder-chip">📂 ${esc(where)}</span>
        <button type="button" class="btn" id="ld-browse">Durchsuchen …</button>
        ${shares.length ? `<select id="ld-src" style="max-width:220px"><option value="">… oder Freigabe übernehmen</option>
          ${shares.map((s) => `<option value="${esc(s.id)}" ${l.share === s.id ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select>` : ""}</div></div>
    <div class="field"><label>Name (sieht auch der Empfänger)</label><input type="text" id="ld-name" maxlength="80" value="${esc(l.name || "")}"></div>
    <h3>Wer darf rein?</h3>
    <div class="picker">${Object.entries(MODE_TXT).map(([k, v]) => `<label class="picker-row" style="grid-template-columns:auto 1fr">
      <input type="radio" name="ld-mode" value="${k}" ${l.mode === k ? "checked" : ""}><span><b>${v}</b><br><span class="muted small">${{
        public: "Wer den Link kennt, kommt rein – wie bei Google Drive „Jeder mit dem Link“.",
        ha: "Nur Personen mit Home-Assistant-Konto. Optional nur bestimmte Benutzer.",
        password: "Benutzername und Passwort nur für diesen Link – ideal für Gäste ohne HA-Konto." }[k]}</span></span></label>`).join("")}</div>
    <div id="ld-ha" class="small" style="margin:8px 0">${lnk.haUsers.length ? `Nur diese Benutzer (keiner gewählt = alle):<br>
      ${lnk.haUsers.map((u) => `<label class="row" style="display:inline-flex;margin-right:12px"><input type="checkbox" class="ld-hu" value="${esc(u.id)}" ${(l.ha_users || []).includes(u.id) ? "checked" : ""}> ${esc(u.name)}</label>`).join("")}` : ""}
      </div>
    <label class="row small" id="ld-listedrow"><input type="checkbox" id="ld-listed" ${l.listed !== false ? "checked" : ""}> Auf der Startseite anzeigen
      <span class="muted">– der Name ist für alle sichtbar, hinein kommt man nur mit Anmeldung</span></label>
    <div id="ld-pw" class="settings-grid"><div class="field"><label>Benutzername</label><input type="text" id="ld-user" value="${esc(l.login_user || "")}" autocomplete="off"></div>
      <div class="field"><label>Passwort ${l.has_password ? "(leer = unverändert)" : ""}</label><input type="text" id="ld-pass" value="${esc(l.login_password || "")}" autocomplete="off" placeholder="mind. 6 Zeichen"></div></div>
    <h3>Rechte</h3>
    <div class="seg" id="ld-perm">${Object.entries(PERM_TXT).map(([k, v]) => `<button type="button" data-v="${k}" class="${l.perm === k ? "active" : ""}">${v}</button>`).join("")}</div>
    <p class="muted small" style="margin:4px 0 0">„Lesen + Schreiben“ darf nur hinzufügen – vorhandene Dateien werden nie überschrieben. Gelöschtes landet im Papierkorb des Pools.</p>
    <div id="ld-lim"><h3>Limit fürs Schreiben <span class="muted small">(0 = ohne)</span></h3>
    <div class="settings-grid">
      <div class="field"><label>Insgesamt höchstens (MB)</label><input type="number" id="ld-tmb" min="0" value="${lim.total_mb || 0}"></div>
      <div class="field"><label>Pro Datei höchstens (MB)</label><input type="number" id="ld-fmb" min="0" value="${lim.file_mb || 0}"></div>
      <div class="field"><label>Höchstens Dateien</label><input type="number" id="ld-files" min="0" value="${lim.files || 0}"></div></div>
      ${id ? `<label class="row small"><input type="checkbox" id="ld-reset"> Zähler zurücksetzen (bisher ${fmtBytes((l.used || {}).bytes)}, ${(l.used || {}).files || 0} Dateien)</label>` : ""}</div>
    <h3>Gültigkeit</h3>
    <div class="settings-grid"><div class="field"><label>Gültig für Tage ab jetzt (0 = unbegrenzt)</label><input type="number" id="ld-days" min="0" value="${expDays}"></div>
      <div class="field"><label>Hinweis für den Empfänger (optional)</label><input type="text" id="ld-note" maxlength="300" value="${esc(l.note || "")}"></div></div>
    <label class="row small"><input type="checkbox" id="ld-req" ${l.requests ? "checked" : ""}> „Zugriff anfragen“ auf der Link-Seite anbieten (wenn jemand kein Login hat)</label>
    ${id ? `<label class="row small"><input type="checkbox" id="ld-newtok"> Neue Link-Adresse erzeugen (die alte funktioniert dann nicht mehr)</label>` : ""}
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="ld-ok">${id ? "Speichern" : "Link erstellen"}</button></div>`;
  let perm = l.perm;
  const collect = () => ({ name: $("#ld-name").value, mode: document.querySelector('input[name="ld-mode"]:checked').value, perm,
    share: l.share || null, pool: l.pool, path: l.path || "",
    limits: { total_mb: +$("#ld-tmb").value, file_mb: +$("#ld-fmb").value, files: +$("#ld-files").value },
    days: +$("#ld-days").value, note: $("#ld-note").value, requests: $("#ld-req").checked, listed: $("#ld-listed").checked,
    ha_users: [...document.querySelectorAll(".ld-hu:checked")].map((x) => x.value),
    login_user: $("#ld-user").value, login_password: $("#ld-pass").value });
  const upd = () => {
    const mode = document.querySelector('input[name="ld-mode"]:checked').value;
    const show = (sel, on) => { $(sel).style.display = on ? "" : "none"; };
    show("#ld-ha", mode === "ha"); show("#ld-pw", mode === "password"); show("#ld-lim", perm !== "r");
    show("#ld-listedrow", mode !== "public");
  };
  document.querySelectorAll('input[name="ld-mode"]').forEach((r) => (r.onchange = upd));
  document.querySelectorAll("#ld-perm button").forEach((b) => (b.onclick = () => {
    perm = b.dataset.v; document.querySelectorAll("#ld-perm button").forEach((x) => x.classList.toggle("active", x === b)); upd(); }));
  upd();
  $("#ld-browse").onclick = () => {
    const d = collect();
    const s0 = d.share ? shares.find((s) => s.id === d.share) : null;
    window.pickFolder({ title: "Ordner für den Link", pool: s0 ? s0.pool : d.pool, path: s0 ? s0.path : d.path,
      onPick: (pool, path) => {
        const auto = !d.name || d.name === (l.path ? l.path.split("/").pop() : poolName(l.pool)) || (s0 && d.name === s0.name);
        if (auto) d.name = path ? path.split("/").pop() : poolName(pool);
        window.linkDialog(id, preset, Object.assign(d, { pool, path, share: null }));
      },
      onCancel: () => window.linkDialog(id, preset, d) });
  };
  const src = $("#ld-src");
  if (src) src.onchange = () => {
    const d = collect(); const s = shares.find((x) => x.id === src.value); if (!s) return;
    if (!d.name || !id) d.name = s.name;
    window.linkDialog(id, preset, Object.assign(d, { share: s.id, pool: s.pool, path: s.path }));
  };
  $("#ld-ok").onclick = async () => {
    const d = collect();
    const body = Object.assign({}, d, { expires: d.days ? Math.floor(Date.now() / 1000) + d.days * 86400 : null, enabled: l.enabled !== false });
    delete body.days;
    if (id) { body.id = id; body.reset_usage = $("#ld-reset") && $("#ld-reset").checked; body.new_token = $("#ld-newtok").checked; }
    const btn = $("#ld-ok"); btn.disabled = true;
    try {
      const r = await api(id ? "links/update" : "links/create", body);
      $("#dlg").close();
      toast(id ? "Gespeichert" : "Link erstellt");
      if (!id) { await refresh(); return shareLink(r.id, r); }
    } catch (e) { btn.disabled = false; toast("Fehler: " + e.message); }
    refresh();
  };
  if (!$("#dlg").open) $("#dlg").showModal();
};

function directStatus(d) {
  if (!d || !d.checked) return "";
  const line = (ok, label, txt) => `<div>${ok === true ? "✅" : ok === false ? "⚠️" : "➖"} <b>${label}:</b> ${txt}</div>`;
  return `<div class="card small" style="margin:8px 0;padding:10px 12px">
    ${line(!!d.ipv4, "Öffentliche IP", esc([d.ipv4, d.ipv6].filter(Boolean).join(" · ") || "unbekannt"))}
    ${line(d.dns && d.dns.ok, "DNS", esc(d.dns ? (d.dns.ok ? (d.dns.records || []).join(", ") : d.dns.error) : "–"))}
    ${line(d.cert && d.cert.ok, "Zertifikat", esc(d.cert ? (d.cert.ok ? "gültig bis " + new Date(d.cert.expires * 1000).toLocaleDateString("de-DE") : d.cert.error || "fehlt") : "–"))}
    ${d.upnp ? line(d.upnp.ok, "Router (UPnP)", esc(d.upnp.ok ? `Port ${d.upnp.external_port} → ${d.upnp.local} (${d.upnp.router})` : d.upnp.error)) : ""}
    ${line(d.server && d.server.ok, "Server", esc(d.server ? (d.server.ok ? `läuft auf Port ${d.server.port}` : d.server.error) : "–"))}
    <div class="row spread" style="margin-top:6px"><span class="muted">${d.usable ? `Aktiv: <span class="mono">${esc(d.base)}</span>` : "Noch nicht aktiv"} · geprüft ${fmtTime(d.checked)}</span>
      <button type="button" class="btn" style="padding:2px 10px;font-size:12px" id="lc-check">Jetzt prüfen</button></div></div>`;
}

window.linkCfgDialog = async () => {
  const c = lnk.data.cfg;
  let nt = { available: [], selected: null };
  try { nt = await api("links/notify_targets"); } catch (e) { /* egal */ }
  $("#dlg-body").innerHTML = `<h2>Externe Links – Einstellungen</h2>
    <label class="row"><input type="checkbox" id="lc-en" ${c.enabled ? "checked" : ""}> <b>Externe Links eingeschaltet</b>
      <span class="muted small">– aus: alle Links sind gesperrt, der Link-Server läuft nicht</span></label>
    <h3>Adresse in den Links</h3>
    <div class="picker">
      <label class="picker-row" style="grid-template-columns:auto 1fr"><input type="radio" name="lc-base" value="ha" ${c.base === "ha" ? "checked" : ""}>
        <span><b>Über die Home-Assistant-Adresse</b> <span class="badge ok">empfohlen</span><br><span class="muted small">
        ${c.ha_external ? `<span class="mono">${esc(c.ha_external)}/raidpool-share/…</span>` : "Externe HA-Adresse unbekannt – unten eintragen."}<br>
        Funktioniert mit jedem Fernzugriff von Home Assistant: Cloudflare, Home Assistant Cloud (Nabu Casa), Portfreigabe, Tailscale.
        Voraussetzung: die Integration „RAIDPool“ ist eingerichtet (Reiter „Home Assistant“).</span></span></label>
      <label class="picker-row" style="grid-template-columns:auto 1fr"><input type="radio" name="lc-base" value="own" ${c.base === "own" ? "checked" : ""}>
        <span><b>Eigene Adresse</b><br><span class="muted small">z. B. <span class="mono">https://share.example.de</span> → <span class="mono">http://&lt;Server-IP&gt;:${c.actual_port || c.port}</span><br>
        <b>Cloudflare-Tunnel:</b> im Cloudflare-Dashboard unter Zero Trust → Networks → Tunnels → „Public Hostname“ hinzufügen.<br>
        <b>Ohne Cloudflare:</b> Portfreigabe im Router auf Port ${c.actual_port || c.port} und unten „HTTPS“ einschalten (Zertifikat z. B. vom DuckDNS- oder Let's-Encrypt-Add-on),
        oder über NGINX Proxy Manager.</span></span></label></div>
    <div class="settings-grid">
      <div class="field"><label>Eigene Adresse</label><input type="text" id="lc-own" value="${esc(c.own_url)}" placeholder="https://share.example.de"></div>
      <div class="field"><label>Externe HA-Adresse (leer = aus HA übernehmen)</label><input type="text" id="lc-ha" value="${esc(c.ha_url)}" placeholder="${esc(c.ha_external || "https://ha.example.de")}"></div>
      <div class="field"><label>Port des Link-Servers</label><input type="number" id="lc-port" value="${c.port}"></div>
      <div class="field"><label>Name der Seite</label><input type="text" id="lc-title" value="${esc(c.portal_title)}" placeholder="RAIDPool"></div>
      <div class="field"><label>Neue Links gültig für Tage (0 = unbegrenzt)</label><input type="number" id="lc-days" min="0" value="${c.default_days}"></div>
    </div>
    <label class="row small"><input type="checkbox" id="lc-tls" ${c.tls ? "checked" : ""}> HTTPS direkt im Link-Server (nur bei Portfreigabe ohne Proxy) –
      Zertifikat <input type="text" id="lc-cert" value="${esc(c.tls_cert)}" style="width:190px"> Schlüssel <input type="text" id="lc-key" value="${esc(c.tls_key)}" style="width:170px"></label>
    <label class="row small"><input type="checkbox" id="lc-req" ${c.requests ? "checked" : ""}> Besucher dürfen „Zugriff anfragen“</label>
    <h3>Daten direkt – ohne Cloudflare</h3>
    <p class="muted small" style="margin-top:0">Link-Seite und Anmeldung laufen weiter wie oben; nur die Dateien selbst fließen direkt zum Server.
      Klappt das beim Empfänger nicht, geht es automatisch über den normalen Weg.</p>
    <label class="row small"><input type="checkbox" id="lc-dir" ${c.direct ? "checked" : ""}> <b>Direkter Weg</b> (Portfreigabe, volle Geschwindigkeit)</label>
    <div class="settings-grid">
      <div class="field"><label>Direkte Adresse (eigener Name, „DNS only“)</label><input type="text" id="lc-dhost" value="${esc(c.direct_host)}" placeholder="direkt.example.de"></div>
      <div class="field"><label>Port (von außen und innen)</label><input type="number" id="lc-dport" value="${c.direct_port}"></div>
      <div class="field"><label>Cloudflare-API-Token (DNS bearbeiten)</label><input type="password" style="width:100%" id="lc-cft" value="${esc(c.cf_token)}" placeholder="für DNS-Eintrag und Zertifikat" autocomplete="off"></div>
      <div class="field"><label>Zertifikat</label><select id="lc-dcert"><option value="auto" ${c.direct_cert === "auto" ? "selected" : ""}>Automatisch (Let's Encrypt über Cloudflare)</option>
        <option value="ssl" ${c.direct_cert === "ssl" ? "selected" : ""}>Vorhandenes aus /ssl (siehe oben)</option></select></div>
    </div>
    <label class="row small"><input type="checkbox" id="lc-upnp" ${c.direct_upnp ? "checked" : ""}> Portfreigabe im Router automatisch per UPnP einrichten</label>
    <label class="row small"><input type="checkbox" id="lc-v6" ${c.direct_ipv6 ? "checked" : ""}> Auch IPv6 (AAAA-Eintrag)</label>
    <details class="small" style="margin:6px 0"><summary>So richtest du das ein</summary><ol style="padding-left:18px;line-height:1.6">
      <li>Cloudflare: <i>Mein Profil → API-Token → Token erstellen → Vorlage „Zonen-DNS bearbeiten“</i>, deine Domain wählen, Token hier eintragen.
        RAIDPool legt den Eintrag (graue Wolke = nur DNS) selbst an, hält die IP aktuell und holt das HTTPS-Zertifikat.</li>
      <li>Router: Port ${c.direct_port} (TCP) an diesen Server weiterleiten. FritzBox mit UPnP: beim Gerät „Selbstständige Portfreigaben erlauben“ anhaken –
        sonst unter <i>Internet → Freigaben → Portfreigabe</i> von Hand.</li>
      <li>Der Name muss ein eigener sein (nicht der des Cloudflare-Tunnels), z. B. <span class="mono">direkt.example.de</span>.</li></ol></details>
    ${directStatus(c.direct_status)}
    <label class="row small" style="margin-top:10px"><input type="checkbox" id="lc-p2p" ${c.p2p ? "checked" : ""} ${c.p2p_available ? "" : "disabled"}>
      <b>Peer-to-Peer</b> (WebRTC, ohne Portfreigabe – langsamer, nicht in jedem Netz)</label>
    ${c.p2p_available ? "" : `<div class="muted small">Nicht verfügbar: ${esc(c.p2p_error || "aiortc fehlt")}</div>`}
    <div class="field" style="max-width:420px"><label class="small">STUN-Server</label><input type="text" id="lc-stun" value="${esc(c.stun)}"></div>
    <div class="muted small">Reihenfolge beim Empfänger: direkt → Peer-to-Peer → normaler Weg.</div>
    <h3>Push bei Anfragen</h3>
    ${nt.available.length ? nt.available.map((s) => `<label class="row small" style="display:inline-flex;margin-right:14px"><input type="checkbox" class="lc-nt" value="${esc(s)}"
      ${nt.selected === null || (nt.selected || []).includes(s) ? "checked" : ""}> ${esc(s.replace("mobile_app_", ""))}</label>`).join("")
      : '<div class="muted small">Keine Handys mit der Home-Assistant-App gefunden – Anfragen erscheinen dann nur als Benachrichtigung in HA.</div>'}
    <div class="muted small" style="margin-top:4px">Erlauben/Ablehnen geht direkt aus der Benachrichtigung (Status: ${esc(c.push)}).</div>
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="lc-ok">Speichern</button></div>`;
  const chk = $("#lc-check");
  if (chk) chk.onclick = async () => { chk.disabled = true; chk.textContent = "Prüfe … (Zertifikat kann 1–2 Min. dauern)";
    try { await api("links/direct_check", {}); lnk.data = await api("links"); linkCfgDialog(); } catch (e) { toast(e.message); chk.disabled = false; } };
  $("#lc-ok").onclick = async () => {
    const body = { enabled: $("#lc-en").checked, base: document.querySelector('input[name="lc-base"]:checked').value, own_url: $("#lc-own").value, ha_url: $("#lc-ha").value,
      port: +$("#lc-port").value, portal_title: $("#lc-title").value, default_days: +$("#lc-days").value, tls: $("#lc-tls").checked,
      tls_cert: $("#lc-cert").value, tls_key: $("#lc-key").value, requests: $("#lc-req").checked,
      direct: $("#lc-dir").checked, direct_host: $("#lc-dhost").value, direct_port: +$("#lc-dport").value, cf_token: $("#lc-cft").value,
      direct_cert: $("#lc-dcert").value, direct_upnp: $("#lc-upnp").checked, direct_ipv6: $("#lc-v6").checked,
      p2p: $("#lc-p2p").checked, stun: $("#lc-stun").value };
    if (nt.available.length) {
      const sel = [...document.querySelectorAll(".lc-nt:checked")].map((x) => x.value);
      body.notify = sel.length === nt.available.length ? null : sel;
    }
    try { await api("links/cfg", body); $("#dlg").close(); toast("Gespeichert"); refresh(); } catch (e) { toast("Fehler: " + e.message); }
  };
  $("#dlg").showModal();
};

// ---------------------------------------------------------------- Teilen + QR-Code
function shareText(l) {
  let t = `Hier ist der Link zu „${l.name}“:\n${l.url}`;
  if (l.mode === "password") t += `\n\nBenutzername: ${l.login_user}\nDas Passwort bekommst du separat.`;
  if (l.mode === "ha") t += "\n\nAnmeldung mit deinem Home-Assistant-Konto.";
  if (l.expires) t += `\n\nGültig bis ${new Date(l.expires * 1000).toLocaleDateString("de-DE")}.`;
  return t;
}

window.shareLink = (id, fresh) => {
  const l = fresh || lnk.data.links.find((x) => x.id === id);
  if (!l) return;
  const full = l.url && l.url.startsWith("http");
  const text = shareText(l);
  const enc = encodeURIComponent;
  let svg = "";
  try { svg = window.RPQR.toSvg(l.url, { level: "M", border: 3 }); } catch (e) { svg = `<div class="muted small">${esc(e.message)}</div>`; }
  $("#dlg-body").innerHTML = `<h2>„${esc(l.name)}“ teilen</h2>
    ${full ? "" : '<div class="banner warn" style="margin:0 0 10px">Noch keine externe Adresse eingestellt – der Link funktioniert so nur im Heimnetz (Externe Links → Einstellungen).</div>'}
    <div class="share-grid">
      <div class="qr-box">${svg}</div>
      <div>
        <div class="row"><input type="text" readonly id="sh-url" value="${esc(l.url)}" style="flex:1" onclick="this.select()">
          <button type="button" class="btn" id="sh-copy">Kopieren</button></div>
        <div class="share-btns">
          <button type="button" class="btn primary" id="sh-native">📤 Teilen …</button>
          <a class="btn" target="_blank" rel="noopener" href="https://wa.me/?text=${enc(text)}">WhatsApp</a>
          <a class="btn" target="_blank" rel="noopener" href="https://t.me/share/url?url=${enc(l.url)}&text=${enc(text.replace(l.url, "").trim())}">Telegram</a>
          <a class="btn" href="mailto:?subject=${enc("Freigabe: " + l.name)}&body=${enc(text)}">E-Mail</a>
          <a class="btn" href="sms:?&body=${enc(text)}">SMS</a>
          <button type="button" class="btn" id="sh-text">Text kopieren</button>
        </div>
        <div class="share-btns" style="margin-top:8px">
          <button type="button" class="btn" id="sh-png">QR-Code speichern</button>
          <button type="button" class="btn" id="sh-qrcopy">QR-Code kopieren</button>
          <button type="button" class="btn" id="sh-print">QR-Code drucken</button>
        </div>
        <pre class="share-preview">${esc(text)}</pre>
      </div>
    </div>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button></div>`;
  const copy = async (t, msg) => {
    try { await navigator.clipboard.writeText(t); toast(msg); }
    catch (e) { const f = $("#sh-url"); f.value = t; f.select(); document.execCommand("copy"); f.value = l.url; toast(msg); }
  };
  $("#sh-copy").onclick = () => copy(l.url, "Link kopiert");
  $("#sh-text").onclick = () => copy(text, "Text mit Link kopiert");
  $("#sh-native").onclick = async () => {
    const data = { title: l.name, text: text.replace(l.url, "").trim(), url: l.url };
    try {
      const blob = await window.RPQR.toPngBlob(l.url, 800);
      const file = new File([blob], `QR ${l.name}.png`, { type: "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [file] }) && confirm("QR-Code als Bild mitschicken?")) data.files = [file];
    } catch (e) { /* ohne Bild */ }
    if (navigator.share) {
      try { await navigator.share(data); return; } catch (e) { if (e.name === "AbortError") return; }
    }
    copy(text, "Teilen wird hier nicht unterstützt – Text mit Link kopiert");
  };
  $("#sh-png").onclick = async () => {
    const blob = await window.RPQR.toPngBlob(l.url, 1200);
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `QR ${l.name}.png`; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  };
  $("#sh-qrcopy").onclick = async () => {
    try { const blob = await window.RPQR.toPngBlob(l.url, 800); await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]); toast("QR-Code kopiert"); }
    catch (e) { toast("Kopieren von Bildern geht hier nicht – bitte „QR-Code speichern“"); }
  };
  $("#sh-print").onclick = () => {
    const w = window.open("", "_blank");
    if (!w) return toast("Pop-up blockiert");
    w.document.write(`<!DOCTYPE html><html><head><title>${esc(l.name)}</title><style>body{font-family:sans-serif;text-align:center;padding:40px}
      svg{width:340px;height:340px}h1{font-size:26px}p{font-size:14px;word-break:break-all;color:#444}</style></head><body>
      <h1>${esc(l.name)}</h1>${window.RPQR.toSvg(l.url, { border: 2 })}<p>${esc(l.url)}</p>
      ${l.mode === "password" ? `<p>Benutzername: <b>${esc(l.login_user)}</b></p>` : ""}</body></html>`);
    w.document.close(); setTimeout(() => w.print(), 300);
  };
  const dlg = $("#dlg"); dlg.classList.add("wide");
  dlg.addEventListener("close", () => dlg.classList.remove("wide"), { once: true });
  if (!dlg.open) dlg.showModal();
};

window.restartHa = () => {
  if (!confirm("Home Assistant jetzt neu starten? Das dauert etwa 1–2 Minuten. RAIDPool und die Freigaben laufen weiter.")) return;
  act(() => api("links/restart_ha", {}), "Home Assistant startet neu …");
};
