"use strict";
// RAIDPool – Cloud-Konten (OneDrive, Google Drive …) auf dem Server: als Ort im Dateimanager und Aufträge

const cl = { st: null, draft: null, timer: null };
const CL_ICO = { onedrive: ["cloud", "#2f7fe0"], drive: ["cloud", "#34a853"], dropbox: ["cloud", "#0061fe"], pcloud: ["cloud", "#17bed0"], box: ["cloud", "#0061d5"] };
const CL_SCHED = { manual: "nur von Hand", hourly: "stündlich", daily: "täglich", weekly: "wöchentlich" };

async function clRefresh() {
  const box = $("#cloud-box"); if (!box) return;
  window.setHtml ? window.setHtml(box, await window.cloudHtml()) : (box.innerHTML = await window.cloudHtml());
}

window.cloudHtml = async function () {
  let s;
  try { s = cl.st = await api("cloud/status"); } catch (e) { return ""; }
  clearTimeout(cl.timer);
  if (s.tasks.some((t) => t.running)) cl.timer = setTimeout(clRefresh, 3000);
  const acc = (a) => {
    const [ic, c] = CL_ICO[a.provider] || ["cloud", "#3d9df3"];
    const q = a.quota;
    const state = a.error ? `<span class="badge bad" title="${esc(a.error)}">${/abgelaufen/.test(a.error) ? "Anmeldung abgelaufen" : "Fehler"}</span>`
      : !a.mount ? '<span class="badge">nicht eingehängt</span>' : a.mounted ? '<span class="badge ok">verbunden</span>' : '<span class="badge warn">verbindet …</span>';
    return `<div class="row spread" style="margin:8px 0;gap:10px;flex-wrap:nowrap">
      <div class="row" style="gap:10px;min-width:0;flex-wrap:nowrap">${bico(ic, c, true)}<div style="min-width:0"><b>${esc(a.name)}</b>
        <div class="small muted">${esc(a.provider_name)}${q && q.total ? ` · ${fmtBytes(q.used)} von ${fmtBytes(q.total)} belegt` : ""}${a.error ? ` · ${esc(a.error)}` : ""}</div></div></div>
      <div class="row" style="flex-wrap:nowrap">${state}
        ${a.mounted ? `<button class="btn" onclick="clOpen('${esc(a.root)}')">Öffnen</button>` : ""}
        <button class="btn" onclick="clAccDialog('${esc(a.id)}')">…</button></div></div>`;
  };
  const task = (t) => {
    const a = s.accounts.find((x) => x.id === t.account);
    const r = t.running; const l = t.last;
    const dir = t.direction === "down" ? `${esc(a ? a.name : "?")}${t.remote_path ? " / " + esc(t.remote_path) : ""} → ${esc(clPoolName(t.pool))}${t.path ? " / " + esc(t.path) : ""}`
      : `${esc(clPoolName(t.pool))}${t.path ? " / " + esc(t.path) : ""} → ${esc(a ? a.name : "?")}${t.remote_path ? " / " + esc(t.remote_path) : ""}`;
    return `<div style="margin:8px 0;padding:10px 12px;border-radius:12px;background:var(--bg2, rgba(127,127,127,.08))">
      <div class="row spread" style="flex-wrap:nowrap;gap:8px"><div style="min-width:0"><b>${esc(t.name)}</b>
        <div class="small muted">${dir} · ${t.mode === "mirror" ? "spiegeln" : "kopieren"} · ${CL_SCHED[t.schedule]}${["daily", "weekly"].includes(t.schedule) ? " " + esc(t.time) : ""}${t.enabled === false ? " · pausiert" : ""}</div></div>
        <div class="row" style="flex-wrap:nowrap">${r ? `<button class="btn" onclick="act(()=>api('cloud/task_cancel',{id:'${t.id}'}),'Wird abgebrochen').then(clRefresh)">Abbrechen</button>`
          : `<button class="btn" onclick="act(()=>api('cloud/task_run',{id:'${t.id}'}),'Gestartet').then(clRefresh)">Jetzt</button>`}
          <button class="btn" onclick="clTaskDialog('${t.id}')">…</button></div></div>
      ${r ? `<div class="progress big" style="margin-top:8px"><div style="width:${r.progress || 0}%"></div></div><div class="small muted mono" style="margin-top:4px">${esc(r.line || "Vergleiche …")}</div>`
        : l ? `<div class="small ${l.ok ? "muted" : ""}" style="margin-top:4px">${l.ok ? "✓" : "⚠️"} ${esc(fmtTime(l.t))} · ${esc(l.msg)}</div>` : ""}
    </div>`;
  };
  return `<div class="card" id="cloud-card">
    <div class="row spread"><h2 class="ih" style="margin:0">${bico("cloud", "#3d9df3", true)} Cloud</h2>
      <div class="row">${s.accounts.length ? `<button class="btn" onclick="clTaskDialog()">+ Auftrag</button>` : ""}
      <button class="btn primary" onclick="clConnect()">+ Konto verbinden</button></div></div>
    <p class="muted small" style="margin:6px 0 4px">OneDrive, Google Drive & Co. direkt auf dem Server: im Dateimanager wie ein Ordner (lädt nur, was geöffnet wird)
      und als Auftrag – z. B. jede Nacht eine Kopie der Cloud in den Pool. Funktioniert daheim und unterwegs, ohne dass ein PC laufen muss.</p>
    ${!s.available ? '<div class="small">⚠️ rclone fehlt in dieser Installation.</div>' : ""}
    ${s.accounts.length ? s.accounts.map(acc).join("") : '<div class="empty">Noch kein Cloud-Konto verbunden.</div>'}
    ${s.tasks.length ? `<div class="small" style="margin-top:12px"><b>Aufträge</b></div>${s.tasks.map(task).join("")}` : ""}
    ${(s.mirrors || []).length ? `<div class="small" style="margin-top:12px"><b>Gespiegelte Ordner</b></div>${s.mirrors.map((m) => `<div class="row spread" style="margin:6px 0;flex-wrap:nowrap;gap:8px">
      <div style="min-width:0"><div class="row" style="gap:4px">${window.rpLoc ? rpLoc.G("server", "full", 16) + m.targets.map((t) => rpLoc.G(t.provider, "full", 16)).join("") : ""}
        <b style="margin-left:4px">${esc(m.pool_name)} / ${esc(m.path || "ganzer Pool")}</b></div>
        <div class="small muted">${m.targets.map((t) => esc(t.name) + " " + ({ both: "⇄", up: "→", down: "←" }[t.dir])).join(" · ")} ·
          ${m.running ? "wird abgeglichen …" : m.last ? (m.last.ok ? "abgeglichen " + esc(fmtTime(m.last.t)) : "⚠️ " + esc(m.last.msg)) : "noch nicht abgeglichen"}
          ${(m.online_only || []).length ? ` · ${m.online_only.length} nur online` : ""}</div></div>
      <div class="row" style="flex-wrap:nowrap"><button class="btn" onclick="act(()=>api('mirror/sync',{root:'pool:${esc(m.pool)}',path:${esc(JSON.stringify(m.path))}}),'Abgleich gestartet').then(clRefresh)">Jetzt</button>
        <button class="btn" onclick="clMirrorDialog({id:'${esc(m.id)}'})">…</button></div></div>`).join("")}` : ""}
    ${s.accounts.length ? `<div class="row" style="margin-top:10px"><button class="btn" onclick="clMirrorDialog({})">+ Ordner spiegeln</button><button class="btn" onclick="clIconDialog()">Symbole …</button></div>
    <details class="settings" style="margin-top:10px"><summary>Zwischenspeicher</summary>
      <p class="muted small">Geöffnete Cloud-Dateien bleiben bis zu dieser Größe auf dem Server (Home-Assistant-Datenpartition), damit sie beim nächsten Mal sofort da sind.
        Ältestes wird zuerst entfernt.</p>
      <div class="row"><input type="number" id="cl-cache" min="1" max="500" value="${s.cache_gb}" style="width:90px"> GB
        <button class="btn" onclick="act(()=>api('cloud/cache',{gb:+$('#cl-cache').value}),'Gespeichert').then(clRefresh)">Speichern</button></div></details>` : ""}
  </div>`;
};

function clPoolName(id) {
  const p = ((state.status && state.status.pools) || []).find((x) => x.id === id);
  return p ? p.name : "Pool";
}

window.clOpen = (root) => {
  const b = document.querySelector('nav button[data-tab="files"]'); if (b) b.click();
  setTimeout(() => { if (window.fmOpenRoot) window.fmOpenRoot(root); }, 400);
};

// ---- Anmelden: in der Windows-App automatisch, im Browser per Einfügen der Adresse
window.clConnect = (relogin) => {
  const pv = cl.st.providers;
  $("#dlg-body").innerHTML = `<h2>${relogin ? "Neu anmelden" : "Cloud-Konto verbinden"}</h2>
    ${relogin ? "" : `<div class="field"><label>Name (wie es im Dateimanager heißen soll)</label><input type="text" id="cl-name" placeholder="z. B. OneDrive Privat" maxlength="40"></div>`}
    <div class="row" style="flex-wrap:wrap;margin:10px 0">${Object.entries(pv).filter(([k]) => !relogin || k === relogin.provider)
      .map(([k, v]) => `<button type="button" class="btn ${relogin ? "primary" : ""}" onclick="clLogin('${k}')">${esc(v)}</button>`).join("")}</div>
    <p class="muted small">Die Anmeldung läuft direkt beim Anbieter – RAIDPool sieht das Passwort nicht, nur einen widerrufbaren Zugangsschlüssel.</p>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button></div>`;
  cl.relogin = relogin || null;
  if (!$("#dlg").open) $("#dlg").showModal();
};

window.clLogin = async (provider) => {
  const name = $("#cl-name") ? $("#cl-name").value.trim() : "";
  let r;
  try { r = await api("cloud/login_start", { provider }); } catch (e) { return toast("Fehler: " + e.message); }
  const finish = async (url) => {
    try {
      if (cl.relogin) await api("cloud/relogin", { id: cl.relogin.id, url });
      else await api("cloud/login_finish", { url, name });
      $("#dlg").close(); toast("Verbunden"); clRefresh();
    } catch (e) { toast("Fehler: " + e.message); const b = $("#cl-ok"); if (b) b.disabled = false; }
  };
  const host = window.chrome && window.chrome.webview;
  if (host) {
    // Windows-App: öffnet die Anmeldeseite im Standard-Browser und fängt die Rückleitung selbst ab
    window.rpOAuthDone = (url) => { window.rpOAuthDone = null; if (url) finish(url); else toast("Anmeldung abgebrochen"); };
    host.postMessage({ cmd: "oauth", url: r.login_url });
    $("#dlg-body").innerHTML = `<h2>Anmeldung im Browser</h2><p>Bitte im geöffneten Browserfenster anmelden und den Zugriff erlauben.
      Danach geht es hier automatisch weiter.</p>
      <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="api('backup/cloud_cancel',{});$('#dlg').close()">Abbrechen</button></div>`;
    return;
  }
  $("#dlg-body").innerHTML = `<h2>Mit ${esc(cl.st.providers[provider])} verbinden</h2>
    <ol class="small">
      <li><a class="btn primary" href="${esc(r.login_url)}" target="_blank" rel="noopener">Anmeldeseite öffnen</a> und anmelden bzw. den Zugriff erlauben.</li>
      <li>Danach zeigt der Browser eine <b>Fehlerseite</b> (Adresse beginnt mit <span class="mono">127.0.0.1:53682</span> oder <span class="mono">localhost:53682</span>). Das ist richtig so.</li>
      <li>Die <b>komplette Adresse</b> dieser Seite aus der Adresszeile kopieren und hier einfügen:</li></ol>
    <div class="field"><input type="text" id="cl-url" placeholder="http://127.0.0.1:53682/?state=…&code=…"></div>
    <p class="muted small">Tipp: Mit der RAIDPool-App für Windows geht das ohne Kopieren.</p>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn" onclick="api('backup/cloud_cancel',{});$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="cl-ok">Verbinden</button></div>`;
  $("#cl-ok").onclick = () => { $("#cl-ok").disabled = true; finish($("#cl-url").value); };
};

window.clAccDialog = (id) => {
  const a = cl.st.accounts.find((x) => x.id === id); if (!a) return;
  $("#dlg-body").innerHTML = `<h2>${esc(a.name)}</h2>
    <div class="field"><label>Name</label><input type="text" id="cl-an" value="${esc(a.name)}" maxlength="40"></div>
    <label class="row small"><input type="checkbox" id="cl-am" ${a.mount ? "checked" : ""}> Im Dateimanager zeigen (einhängen)</label>
    ${a.error ? `<div class="small" style="margin-top:8px">⚠️ ${esc(a.error)}</div>` : ""}
    <div class="row spread" style="margin-top:14px">
      <div class="row"><button type="button" class="btn" onclick="clConnect({id:'${a.id}',provider:'${a.provider}'})">Neu anmelden</button>
        <button type="button" class="btn danger" onclick="if(confirm('Konto „${esc(a.name)}“ trennen? Aufträge dazu werden gelöscht. In der Cloud wird nichts gelöscht.')){$('#dlg').close();act(()=>api('cloud/remove',{id:'${a.id}'}),'Getrennt').then(clRefresh)}">Trennen</button></div>
      <div class="row"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
        <button type="button" class="btn primary" onclick="$('#dlg').close();act(()=>api('cloud/update',{id:'${a.id}',name:$('#cl-an').value,mount:$('#cl-am').checked}),'Gespeichert').then(clRefresh)">Speichern</button></div></div>`;
  $("#dlg").showModal();
};

// ---- Aufträge
window.clTaskDialog = (id) => {
  const t = id ? cl.st.tasks.find((x) => x.id === id) : null;
  if (!cl.draft || cl.draft._for !== (id || "new")) {
    const pools = (state.status && state.status.pools) || [];
    cl.draft = Object.assign({ account: cl.st.accounts[0].id, direction: "down", mode: "copy", schedule: "daily", time: "03:00",
      remote_path: "", pool: pools[0] ? pools[0].id : "", path: "Cloud/" + cl.st.accounts[0].name, name: "", enabled: true }, t || {}, { _for: id || "new" });
  }
  const d = cl.draft;
  const accOpts = cl.st.accounts.map((a) => `<option value="${a.id}" ${a.id === d.account ? "selected" : ""}>${esc(a.name)}</option>`).join("");
  const seg = (name, opts) => `<div class="seg">${opts.map(([v, l]) => `<button type="button" class="${d[name] === v ? "active" : ""}" onclick="clSet('${name}','${v}')">${l}</button>`).join("")}</div>`;
  $("#dlg-body").innerHTML = `<h2>${t ? "Auftrag bearbeiten" : "Neuer Cloud-Auftrag"}</h2>
    <div class="settings-grid">
      <div class="field"><label>Konto</label><select id="cl-ta" onchange="clSet('account',this.value)">${accOpts}</select></div>
      <div class="field"><label>Name (optional)</label><input type="text" id="cl-tn" value="${esc(d.name || "")}" maxlength="60" oninput="cl.draft.name=this.value"></div></div>
    <div class="field"><label>Richtung</label>${seg("direction", [["down", "Cloud → RAIDPool"], ["up", "RAIDPool → Cloud"]])}</div>
    <div class="settings-grid">
      <div class="field"><label>Ordner in der Cloud <span class="muted small">(leer = alles)</span></label><input type="text" id="cl-tr" value="${esc(d.remote_path)}" placeholder="z. B. Dokumente" oninput="cl.draft.remote_path=this.value"></div>
      <div class="field"><label>Ordner im Pool</label><div class="row" style="flex-wrap:nowrap"><span class="mono small" style="flex:1;overflow:hidden;text-overflow:ellipsis">${esc(clPoolName(d.pool))}${d.path ? " / " + esc(d.path) : ""}</span>
        <button type="button" class="btn" onclick="clPick()">Wählen …</button></div></div></div>
    <div class="field"><label>Art</label>${seg("mode", [["copy", "Kopieren"], ["mirror", "Spiegeln"]])}
      <div class="muted small" style="margin-top:4px">${d.mode === "copy" ? "Neues und Geändertes wird übertragen, am Ziel wird nie etwas gelöscht."
        : "Das Ziel wird genau wie die Quelle. Was am Ziel gelöscht oder überschrieben wird, wandert in den versteckten Ordner <span class=\"mono\">.raidpool-cloud-alt</span> – nichts geht verloren."}</div></div>
    <div class="field"><label>Wann</label>${seg("schedule", Object.entries(CL_SCHED))}
      ${["daily", "weekly"].includes(d.schedule) ? `<div class="row" style="margin-top:6px">um <input type="time" value="${esc(d.time)}" onchange="cl.draft.time=this.value" style="width:110px"> Uhr
        <span class="muted small">– nachts wecken die Platten am wenigsten</span></div>` : ""}</div>
    <label class="row small"><input type="checkbox" ${d.enabled !== false ? "checked" : ""} onchange="cl.draft.enabled=this.checked"> Aktiv</label>
    <div class="row spread" style="margin-top:14px">
      <div>${t ? `<button type="button" class="btn danger" onclick="if(confirm('Auftrag löschen? Bereits übertragene Dateien bleiben.')){$('#dlg').close();cl.draft=null;act(()=>api('cloud/task_delete',{id:'${t.id}'}),'Gelöscht').then(clRefresh)}">Löschen</button>` : ""}</div>
      <div class="row"><button type="button" class="btn" onclick="cl.draft=null;$('#dlg').close()">Abbrechen</button>
        <button type="button" class="btn primary" onclick="clTaskSave()">Speichern</button></div></div>`;
  if (!$("#dlg").open) $("#dlg").showModal();
};

window.clSet = (k, v) => {
  cl.draft[k] = v;
  if (k === "account" && /^Cloud\//.test(cl.draft.path || "")) { const a = cl.st.accounts.find((x) => x.id === v); if (a) cl.draft.path = "Cloud/" + a.name; }
  clTaskDialog(cl.draft._for === "new" ? null : cl.draft._for);
};

window.clPick = () => {
  const d = cl.draft;
  window.pickFolder({ title: d.direction === "down" ? "Wohin im Pool?" : "Welcher Ordner soll in die Cloud?", pool: d.pool, path: d.path,
    onPick: (pool, path) => { d.pool = pool; d.path = path; clTaskDialog(d._for === "new" ? null : d._for); },
    onCancel: () => clTaskDialog(d._for === "new" ? null : d._for) });
};

window.clTaskSave = async () => {
  const d = Object.assign({}, cl.draft); const fr = d._for; delete d._for;
  if (fr !== "new") d.id = fr;
  try { await api("cloud/task_save", d); cl.draft = null; $("#dlg").close(); toast("Gespeichert"); clRefresh(); }
  catch (e) { toast("Fehler: " + e.message); }
};

// ---- Ordner-Spiegelung: ein Pool-Ordner mit einer oder mehreren Clouds
window.clMirrorDialog = async (o) => {
  let st;
  try { st = cl.st = await api("cloud/status"); } catch (e) { return toast("Fehler: " + e.message); }
  if (!st.accounts.length) { toast("Zuerst unter Freigaben → Cloud ein Konto verbinden"); return; }
  const ex = o.id ? st.mirrors.find((m) => m.id === o.id) : null;
  if (!ex && !o.root && !o.pool) {
    return window.pickFolder({ title: "Welcher Ordner soll gespiegelt werden?", ok: "Diesen Ordner spiegeln",
      onPick: (p, pa) => clMirrorDialog({ root: "pool:" + p, path: pa }) });
  }
  const pool = ex ? ex.pool : (o.root || "").replace(/^pool:/, "") || o.pool;
  const path = ex ? ex.path : o.path || "";
  const d = cl.mdraft = { id: ex ? ex.id : null, pool, path, conflict: ex ? ex.conflict : "both",
    targets: st.accounts.map((a) => { const t = ex && ex.targets.find((x) => x.account === a.id);
      return { account: a.id, on: !!t || (!ex && st.accounts.length === 1), remote_path: t ? t.remote_path : (path ? "RAIDPool/" + path.split("/").pop() : "RAIDPool"), dir: t ? t.dir : "both" }; }) };
  clMirrorRender();
  if (!$("#dlg").open) $("#dlg").showModal();
};

function clMirrorRender() {
  const d = cl.mdraft; const st = cl.st;
  const seg = (cur, opts, on) => `<div class="seg">${opts.map(([v, l]) => `<button type="button" class="${cur === v ? "active" : ""}" onclick="${on}('${v}')">${l}</button>`).join("")}</div>`;
  const G = (p, s) => (window.rpLoc ? rpLoc.G(p, s, 22) : "");
  $("#dlg-body").innerHTML = `<h2>${d.id ? "Ordner-Spiegelung" : "Ordner mit Cloud spiegeln"}</h2>
    <div class="muted small">${esc(clPoolName(d.pool))}${d.path ? " › " + esc(d.path.replace(/\//g, " › ")) : " (ganzer Pool)"}</div>
    <div style="display:flex;align-items:center;margin:12px 0 4px;gap:10px">${G("server", "pin")}<div><b>Server</b><div class="small muted">Hauptort – alles bleibt hier, solange du nichts „nur online“ stellst. Duplizierung bleibt wie eingestellt.</div></div></div>
    ${d.targets.map((t, i) => { const a = st.accounts.find((x) => x.id === t.account);
      return `<div style="border:1.5px solid ${t.on ? "var(--accent)" : "var(--line, #e6e8ee)"};border-radius:16px;padding:10px 12px;margin:8px 0">
        <label class="row" style="gap:10px"><input type="checkbox" ${t.on ? "checked" : ""} onchange="cl.mdraft.targets[${i}].on=this.checked;clMirrorRender()">${G(a.provider, "full")}<b>${esc(a.name)}</b></label>
        ${t.on ? `<div class="settings-grid" style="margin-top:8px"><div class="field"><label>Ordner in der Cloud</label><input type="text" value="${esc(t.remote_path)}" oninput="cl.mdraft.targets[${i}].remote_path=this.value"></div>
          <div class="field"><label>Richtung</label>${seg(t.dir, [["both", "⇄ beidseitig"], ["up", "→ nur zur Cloud"], ["down", "← nur von der Cloud"]], `((v)=>{cl.mdraft.targets[${i}].dir=v;clMirrorRender()})`)}</div></div>` : ""}
      </div>`; }).join("")}
    <div class="field" style="margin-top:10px"><label>Wenn eine Datei an zwei Orten geändert wurde</label>
      ${seg(d.conflict, [["both", "Beide behalten"], ["newer", "Neueste gewinnt"], ["pool", "Server gewinnt"]], "((v)=>{cl.mdraft.conflict=v;clMirrorRender()})")}</div>
    <p class="muted small">Abgleich alle 5 Minuten, aber nur wenn sich etwas geändert hat – schlafende Platten werden für die Prüfung nicht geweckt.
      „Jetzt abgleichen“ startet sofort. Gelöschtes landet im versteckten Ordner <span class="mono">.raidpool-cloud-alt</span> am jeweiligen Ort.
      Der erste Abgleich führt beide Seiten zusammen, ohne etwas zu löschen.</p>
    <div class="row spread" style="margin-top:12px">
      <div>${d.id ? `<button type="button" class="btn danger" onclick="clMirrorDelete()">Spiegelung beenden</button>` : ""}</div>
      <div class="row"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
        <button type="button" class="btn primary" onclick="clMirrorSave()">${d.id ? "Speichern" : "Spiegeln"}</button></div></div>`;
}

window.clMirrorSave = async () => {
  const d = cl.mdraft;
  try {
    await api("mirror/save", { id: d.id, pool: d.pool, path: d.path, conflict: d.conflict,
      targets: d.targets.filter((t) => t.on).map((t) => ({ account: t.account, remote_path: t.remote_path, dir: t.dir })) });
    $("#dlg").close(); toast("Gespiegelt – erster Abgleich startet"); if (window.fmReloadMirror) window.fmReloadMirror(); clRefresh();
  } catch (e) { toast("Fehler: " + e.message); }
};
window.clMirrorDelete = async () => {
  if (!confirm("Spiegelung beenden? Es wird nichts gelöscht – weder auf dem Server noch in der Cloud. Dateien, die nur online liegen, bleiben in der Cloud.")) return;
  try { await api("mirror/delete", { id: cl.mdraft.id }); $("#dlg").close(); toast("Spiegelung beendet"); if (window.fmReloadMirror) window.fmReloadMirror(); clRefresh(); }
  catch (e) { toast("Fehler: " + e.message); }
};

// ---- Eigenes Symbol je Dienst
window.clIconDialog = () => {
  const st = cl.st; const pv = st.providers;
  $("#dlg-body").innerHTML = `<h2>Symbole der Dienste</h2>
    <p class="muted small">Statt der eingebauten Symbole kann je Dienst ein eigenes Bild verwendet werden (SVG oder PNG, quadratisch, bis 200 KB) –
      z. B. das offizielle Icon des Anbieters. „Nur online“ wird dann blasser dargestellt.</p>
    ${Object.entries(pv).map(([k, n]) => `<div class="row spread" style="margin:8px 0"><div class="row" style="gap:10px">${window.rpLoc ? rpLoc.G(k, "full", 26) + rpLoc.G(k, "line", 26) : ""}<b>${esc(n)}</b></div>
      <div class="row"><label class="btn">Bild wählen …<input type="file" accept=".svg,.png,.webp,image/svg+xml,image/png,image/webp" hidden onchange="clIconSet('${k}',this.files[0])"></label>
        ${st.icons && st.icons[k] ? `<button class="btn" onclick="clIconSet('${k}',null)">Standard</button>` : ""}</div></div>`).join("")}
    <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn" onclick="$('#dlg').close()">Fertig</button></div>`;
  if (!$("#dlg").open) $("#dlg").showModal();
};
window.clIconSet = async (k, f) => {
  let data = null;
  if (f) {
    if (f.size > 200 * 1024) return toast("Bitte ein Bild bis 200 KB");
    data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(f); });
  }
  try { await api("cloud/icon", { provider: k, data }); cl.st = await api("cloud/status"); if (window.rpLoc) await rpLoc.load(); clIconDialog(); clRefresh(); }
  catch (e) { toast("Fehler: " + e.message); }
};
