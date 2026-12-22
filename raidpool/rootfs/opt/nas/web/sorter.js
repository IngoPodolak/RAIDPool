"use strict";
// RAIDPool – Reiter „Sortieren“: Ordner nach Regeln aufräumen (Vorschau → Freigabe → Verschieben → Rückgängig)

const sz = { status: null, profId: null, draft: null, dirty: false, plan: null, items: null,
  offset: 0, q: "", rule: "", only: "", editOpen: true };
try { sz.profId = localStorage.getItem("raidpool.sorter.prof"); } catch (e) { /* egal */ }
window.sorterRunning = () => !!(sz.status && ((sz.status.job && sz.status.job.running) ||
  (sz.status.preview_job && sz.status.preview_job.running)));
const szPreviewBusy = () => !!(sz.status && sz.status.preview_job && sz.status.preview_job.running);

const SZ_TYPES = [["image", "Bilder"], ["video", "Videos"], ["audio", "Audio"], ["doc", "Dokumente"], ["other", "Sonstiges"]];
const SZ_KINDS = [["any", "alles"], ["file", "nur Dateien"], ["folder", "nur Ordner"], ["image", "Bilder"], ["video", "Videos"],
  ["audio", "Audio"], ["doc", "Dokumente"], ["other", "Sonstiges"]];
const szJoin = (...p) => p.join("/").split("/").filter((x) => x.trim()).join("/");

function szNewProfile() {
  const d = (sz.status && sz.status.defaults) || {};
  const pools = (state.status && state.status.pools) || [];
  return { id: "", name: "Neues Sortier-Profil", pool: pools.length ? pools[0].id : "", source: "", target: "",
    rules: [], tidy: [], aliases: [], types: Object.assign({}, d.types || {}), ignore: (d.ignore || []).slice(),
    skip_folders: (d.skip_folders || []).slice(), fallback: d.fallback || "", drop_digits: true,
    folder_names: true, descend: 2, flatten: true, image_sets: true };
}

function szRuleLabel(r) {
  if (!r) return "";
  if (r.type === "known") return `Bekannte Namen aus ${r.folders.length ? r.folders.map((f) => "„" + f + "“").join(", ") : "…"}`;
  if (r.type === "parts") return `Mehrteilig → ${r.folder || "Ziel"}`;
  return `${r.pattern ? "„" + r.pattern + "“" : SZ_KINDS.find((k) => k[0] === r.kind)[1]} → ${r.dest || "Ziel"}`;
}
const SZ_CLASSES = { darsteller: "Darsteller", neu: "Neue Darsteller", serie: "Serie", film: "Film",
  zu_entscheiden: "Zu entscheiden", aufraeumen: "Aufräumen" };
function szRuleName(id) {
  if (SZ_CLASSES[id]) return SZ_CLASSES[id];
  if (id === "rest") return "Rest (keine Regel)";
  if (id === "tidy") return "Aufräumen";
  if (id === "hand") return "von Hand geändert";
  const p = sz.status && sz.status.profiles.find((x) => x.id === (sz.plan && sz.plan.profile));
  const r = p && p.rules.find((x) => x.id === id);
  return r ? szRuleLabel(r) : "Regel";
}

async function szLoad() {
  try { sz.inbox = await api("inbox/status"); } catch (e) { sz.inbox = null; }
  sz.status = await api("sorter/status");
  const profs = sz.status.profiles;
  if (sz.profId && !profs.find((p) => p.id === sz.profId)) sz.profId = null;
  if (!sz.profId && profs.length && !sz.dirty) sz.profId = profs[0].id;
  if (!sz.dirty || !sz.draft) {
    const p = profs.find((x) => x.id === sz.profId);
    sz.draft = p ? JSON.parse(JSON.stringify(p)) : szNewProfile();
    sz.dirty = false;
  }
  const plan = sz.status.plan;
  if (plan && (!sz.plan || sz.plan.id !== plan.id)) { sz.offset = 0; sz.items = null; }
  sz.plan = plan;
  if (sz.plan && !sz.items) await szLoadItems();
  if (!sz.plan) sz.items = null;
}
async function szLoadItems() {
  if (!sz.plan) return;
  const q = `plan=${sz.plan.id}&offset=${sz.offset}&limit=100&q=${encodeURIComponent(sz.q)}&rule=${encodeURIComponent(sz.rule)}&only=${sz.only}`;
  sz.items = await api("sorter/items?" + q);
}

window.renderSorter = async function (auto) {
  const el = $("#tab-sorter");
  // Beim automatischen Aktualisieren nicht in ein gerade bearbeitetes Feld hineinzeichnen
  const a = document.activeElement;
  if (auto && a && el.contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)) return;
  try { await szLoad(); } catch (e) { el.innerHTML = `<div class="card">Fehler: ${esc(e.message)}</div>`; return; }
  const st = sz.status; const profs = st.profiles;
  if (szPreviewBusy() && !szPoll) szWatchPreview();
  window.setHtml(el, `
  <div class="card hero">
    <div><div class="big">Sortieren<small>Ordner nach Regeln aufräumen – erst Vorschau, dann verschieben</small></div></div>
    <div>
      <div class="row" style="flex-wrap:wrap;gap:8px">
        <select onchange="szPick(this.value)" style="min-width:200px">
          ${profs.map((p) => `<option value="${esc(p.id)}" ${p.id === sz.profId ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
          ${!sz.draft.id ? `<option selected>${esc(sz.draft.name)} (neu)</option>` : ""}
        </select>
        <button class="btn" onclick="szNew()">+ Neues Profil</button>
        <button class="btn" onclick="szNew('collection')" title="Fest eingeteilt in Darsteller, Serien, Filme und Zu entscheiden – erkennt Namen, Seiten, Releases, Folgen und Teile selbst">+ Sammlung sortieren</button>
        <button class="btn" onclick="szImport()" title="Profil aus einer Datei übernehmen (z. B. von einem anderen RAIDPool)">Importieren …</button>
        ${sz.draft.id ? `<button class="btn" onclick="szExportProfile()" title="Profil als Datei speichern – zum Sichern oder für einen anderen RAIDPool">Exportieren</button>` : ""}
        ${sz.draft.id ? `<button class="btn danger" onclick="szDelete()">Profil löschen</button>` : ""}
      </div>
      <div class="small muted" style="margin-top:8px">Die Vorschau liest nur den Datei-Index – die Platten werden dafür nicht geweckt.
        Verschoben wird erst nach deiner Freigabe; jeder Lauf lässt sich später rückgängig machen.</div>
    </div>
  </div>
  ${ibCard()}
  ${szJobCard(st)}
  ${szPreviewCard(st)}
  ${szEditor()}
  ${szPlanCard()}
  ${szRunsCard(st)}
  ${szListsCard()}`);
};

// ------------------------------------------------------------------ Profil bearbeiten
function szEditor() {
  if (sz.draft && sz.draft.kind === "collection") return szCollectionEditor();
  const d = sz.draft;
  const pools = (state.status && state.status.pools) || [];
  const poolName = (pools.find((p) => p.id === d.pool) || {}).name || "–";
  const loc = (p) => (p ? esc(poolName + " › " + p.replace(/\//g, " › ")) : `<span class="muted">${esc(poolName)} (ganzer Pool)</span>`);
  const rules = d.rules.map((r, i) => `<div class="sugg" style="align-items:flex-start">
      <label class="row small" style="min-width:auto"><input type="checkbox" ${r.on !== false ? "checked" : ""} onchange="szRule(${i},'on',this.checked)"> ${i + 1}.</label>
      <div class="grow">${szRuleEditor(r, i)}</div>
      <div class="row"><button class="btn" title="nach oben" onclick="szRuleMove(${i},-1)" ${i ? "" : "disabled"}>↑</button>
        <button class="btn" title="nach unten" onclick="szRuleMove(${i},1)" ${i < d.rules.length - 1 ? "" : "disabled"}>↓</button>
        <button class="btn danger" title="Regel entfernen" onclick="szRuleDel(${i})">✕</button></div></div>`).join("");
  return `<div class="card"><details class="settings" ${sz.editOpen ? "open" : ""} ontoggle="sz.editOpen=this.open">
    <summary>Profil „${esc(d.name)}“${sz.dirty ? ' <span class="badge warn">nicht gespeichert</span>' : ""}</summary>
    <div class="settings-grid">
      <div class="field"><label>Name</label><input type="text" value="${esc(d.name)}" onchange="szSet('name',this.value)"></div>
      <div class="field"><label>Was soll sortiert werden? (Quelle)</label>
        <div class="row"><span class="small grow">${d.pool ? loc(d.source) : "–"}</span><button class="btn" onclick="szPickDir('source')">Wählen …</button></div></div>
      <div class="field"><label>Wohin? (Zielordner, Regeln beziehen sich darauf)</label>
        <div class="row"><span class="small grow">${d.pool ? loc(d.target) : "–"}</span><button class="btn" onclick="szPickDir('target')">Wählen …</button></div></div>
    </div>

    <h3 style="margin:16px 0 4px">Regeln <span class="small muted">– von oben nach unten, die erste passende gewinnt</span></h3>
    ${rules || '<div class="muted small" style="padding:8px 0">Noch keine Regel.</div>'}
    <div class="row" style="margin-top:8px;flex-wrap:wrap">
      <button class="btn" onclick="szRuleAdd('known')" title="Name enthält den Namen eines vorhandenen Unterordners">+ Bekannte Namen</button>
      <button class="btn" onclick="szRuleAdd('parts')" title="Teil 1, Part 2, Folge 3, S01E04 …">+ Mehrteilige</button>
      <button class="btn" onclick="szRuleAdd('match')" title="Name enthält … / Platzhalter / Dateityp">+ Muster oder Dateityp</button>
    </div>
    <div class="field"><label>Was keine Regel trifft, kommt nach … <span class="muted small">(leer = liegen lassen · {name} = eigener Ordner je Eintrag)</span></label>
      <input type="text" value="${esc(d.fallback)}" placeholder="liegen lassen" onchange="szSet('fallback',this.value)"></div>
    <label class="row small" style="margin-top:6px" title="Rest-Ordner und „Zu entscheiden“ der Serien werden bei jeder Vorschau mit den aktuellen Regeln und Listen nochmal geprüft; was dann passt, wird mit einsortiert, der Rest bleibt liegen"><input type="checkbox" ${d.recheck !== false ? "checked" : ""} onchange="szSet('recheck',this.checked)"> Nicht Erkanntes bei jeder Vorschau nochmal prüfen</label>
    <label class="row small" style="margin-top:4px" title="Nach dem Verschieben werden in Quelle, „Zu entscheiden“, Serien- und Aufräum-Ordnern alle leeren Unterordner entfernt – auch solche, die schon vorher leer waren. Bleiben nur Dateien wie Thumbs.db übrig, kommen sie in den Papierkorb des Pools. Rückgängig stellt alles wieder her."><input type="checkbox" ${d.remove_empty ? "checked" : ""} onchange="szSet('remove_empty',this.checked)"> Leere Ordner entfernen</label>

    <details style="margin-top:12px"><summary class="small" style="cursor:pointer"><b>Aufräumen, Zusatznamen und weitere Einstellungen</b></summary>
      <div class="field"><label>Aufräumen in … <span class="muted small">(in jedem Unterordner lose Dateien und Unterordner in die Typ-Ordner legen, Zusatznamen-Ordner zusammenführen)</span></label>
        <div class="row" style="gap:6px;flex-wrap:wrap">${d.tidy.map((t, i) => `<span class="chip">${esc(t || "(Ziel)")}<button onclick="szTidyDel(${i})">✕</button></span>`).join("")}
        <button class="btn" onclick="szTidyAdd()">+ Ordner</button></div>
        <div class="row small" style="flex-wrap:wrap;gap:12px;margin-top:6px">
          <label class="row" title="Andere Unterordner fallen weg, ihre Dateien kommen in die Typ-Ordner (Bilder, Videos …)"><input type="checkbox" ${d.flatten !== false ? "checked" : ""} onchange="szSet('flatten',this.checked)"> Unterordner auflösen – nur Typ-Ordner bleiben</label>
          <label class="row" title="Ordner, in denen nur Bilder liegen, bleiben als Bilderserie im Bilder-Ordner erhalten"><input type="checkbox" ${d.image_sets !== false ? "checked" : ""} onchange="szSet('image_sets',this.checked)"> Reine Bildordner als Bilderserie behalten</label>
        </div></div>
      <div class="field"><label>Typ-Ordner <span class="muted small">(leer = kein eigener Ordner)</span></label>
        <div class="settings-grid">${SZ_TYPES.map(([k, l]) => `<label class="row small">${l}: <input type="text" style="flex:1" value="${esc(d.types[k] || "")}" onchange="szType('${k}',this.value)"></label>`).join("")}</div></div>
      <div class="field"><label>Zusatznamen <span class="muted small">(anderer Name → Hauptordner, z. B. alte Schreibweise oder zweiter Name derselben Sache)</span></label>
        ${d.aliases.length ? `<div class="table-wrap"><table class="small"><tr><th>Zusatzname</th><th>Hauptordner</th><th></th></tr>
          ${d.aliases.map((a, i) => `<tr><td><input type="text" value="${esc(a.alias)}" onchange="szAlias(${i},'alias',this.value)"></td>
            <td><input type="text" value="${esc(a.main)}" onchange="szAlias(${i},'main',this.value)"></td>
            <td><button class="btn danger" onclick="szAliasDel(${i})">✕</button></td></tr>`).join("")}</table></div>` : ""}
        <div><button class="btn" onclick="szAliasAdd()">+ Zusatzname</button></div></div>
      <div class="settings-grid">
        <div class="field"><label>Ordnernamen nie als bekannten Namen nehmen</label>
          <input type="text" value="${esc(d.skip_folders.join(", "))}" onchange="szList('skip_folders',this.value)"></div>
        <div class="field"><label>Dateien liegen lassen <span class="muted small">(Platzhalter erlaubt)</span></label>
          <input type="text" value="${esc(d.ignore.join(", "))}" onchange="szList('ignore',this.value)"></div>
        <label class="row small" style="margin-top:22px"><input type="checkbox" ${d.drop_digits ? "checked" : ""} onchange="szSet('drop_digits',this.checked)"> Zahlen beim Namensvergleich ignorieren</label>
        <label class="row small" title="Sagt der Dateiname nichts aus (Nummern, Zufallszeichen) oder passt keine Regel, zählt der Name des Ordners darüber"><input type="checkbox" ${d.folder_names !== false ? "checked" : ""} onchange="szSet('folder_names',this.checked)"> Ordnernamen nutzen, wenn der Dateiname nichts ergibt</label>
        <label class="row small" title="Passt ein Ordner als Ganzes nirgends hin, wird sein Inhalt einzeln einsortiert (0 = aus)">Ordner öffnen bis Tiefe <input type="number" min="0" max="5" style="width:60px" value="${d.descend ?? 2}" onchange="szSet('descend',Number(this.value)||0)"></label>
      </div>
    </details>

    <div class="row spread" style="margin-top:14px;flex-wrap:wrap">
      <span class="small muted">${st0()}</span>
      <div class="row"><button class="btn" onclick="szSave()" ${sz.dirty ? "" : "disabled"}>Speichern</button>
      <button class="btn" onclick="szPreview('recheck')" ${window.sorterRunning() ? "disabled" : ""} title="Nur den Rest-Ordner und „Zu entscheiden“ der Serien mit den aktuellen Regeln und Listen nochmal durchgehen">Nicht Erkannte nochmal prüfen</button>
      <button class="btn primary" onclick="szPreview()" ${window.sorterRunning() ? "disabled" : ""}>${szPreviewBusy() ? "Vorschau wird erstellt …" : "Vorschau erstellen"}</button></div>
    </div>
  </details></div>`;
}
function szCollectionEditor() {
  const d = sz.draft;
  const pools = (state.status && state.status.pools) || [];
  const poolName = (pools.find((p) => p.id === d.pool) || {}).name || "–";
  const loc = (p) => (p ? esc(poolName + " › " + p.replace(/\//g, " › ")) : `<span class="muted">${esc(poolName)} (ganzer Pool)</span>`);
  const fld = (k, l) => `<label class="row small">${l}: <input type="text" style="flex:1" value="${esc(d[k] || "")}" onchange="szSet('${k}',this.value.trim())"></label>`;
  return `<div class="card"><details class="settings" ${sz.editOpen ? "open" : ""} ontoggle="sz.editOpen=this.open">
    <summary>Sammlung „${esc(d.name)}“${sz.dirty ? ' <span class="badge warn">nicht gespeichert</span>' : ""}</summary>
    <div class="small muted" style="margin:6px 0 10px">Jeder Eintrag wird erst verstanden – Namen, Seiten/Studios, Datum, Release-Angaben,
      Teile (CD1/CD2, Szene, (1)/(2)), Folgennummern, Länge – und dann eingeordnet: <b>Darsteller</b> (Videos/Bilder),
      <b>Serien</b> (Folgen direkt im Serienordner), <b>Filme</b> (alle Teile in einem Ordner) oder <b>Zu entscheiden</b> mit Grund.
      Was in Darsteller, Serien und Filme liegt, gilt beim nächsten Mal als bekannt.</div>
    <div class="settings-grid">
      <div class="field"><label>Name</label><input type="text" value="${esc(d.name)}" onchange="szSet('name',this.value)"></div>
      <div class="field"><label>Was soll sortiert werden? (Quelle)</label>
        <div class="row"><span class="small grow">${d.pool ? loc(d.source) : "–"}</span><button class="btn" onclick="szPickDir('source')">Wählen …</button></div></div>
      <div class="field"><label>Sammlung (darin liegen die vier Ordner)</label>
        <div class="row"><span class="small grow">${d.pool ? loc(d.target) : "–"}</span><button class="btn" onclick="szPickDir('target')">Wählen …</button></div></div>
    </div>
    <div class="field"><label>Ordner in der Sammlung</label>
      <div class="settings-grid">${fld("performers", "Darsteller")}${fld("series", "Serien")}${fld("films", "Filme")}${fld("undecided", "Zu entscheiden")}</div></div>
    <div class="row small" style="flex-wrap:wrap;gap:14px;margin-top:6px">
      <label class="row" title="Ein einzelnes Video ohne jeden Hinweis gilt ab dieser Länge als Film, sonst kommt es nach „Zu entscheiden“">Film ab <input type="number" min="1" max="600" style="width:70px" value="${d.film_minutes || 40}" onchange="szSet('film_minutes',Number(this.value)||40)"> Minuten</label>
      <label class="row" title="Folgen bekommen einen einheitlichen Namen, z. B. „2014-03-27 Titel.mp4“"><input type="checkbox" ${d.rename_series !== false ? "checked" : ""} onchange="szSet('rename_series',this.checked)"> Serienfolgen einheitlich benennen</label>
      <label class="row" title="„Zu entscheiden“ wird bei jeder Vorschau mit den aktuellen Ordnern und Listen nochmal geprüft"><input type="checkbox" ${d.recheck !== false ? "checked" : ""} onchange="szSet('recheck',this.checked)"> Nicht Erkanntes nochmal prüfen</label>
      <label class="row" title="Nach dem Verschieben leere Ordner entfernen; Rückgängig stellt sie wieder her"><input type="checkbox" ${d.remove_empty ? "checked" : ""} onchange="szSet('remove_empty',this.checked)"> Leere Ordner entfernen</label>
      <label class="row" title="Ab wie vielen Titeln ein wiederkehrender Name als neuer Darsteller gilt">Neuer Name ab <input type="number" min="1" max="50" style="width:60px" value="${d.new_min || 2}" onchange="szSet('new_min',Number(this.value)||2)"> Treffern</label>
    </div>
    <details style="margin-top:12px"><summary class="small" style="cursor:pointer"><b>Zusatznamen und weitere Einstellungen</b></summary>
      <div class="field"><label>Zusatznamen <span class="muted small">(Pseudonym → Darsteller-Ordner)</span></label>
        ${d.aliases.length ? `<div class="table-wrap"><table class="small"><tr><th>Zusatzname</th><th>Hauptordner</th><th></th></tr>
          ${d.aliases.map((a, i) => `<tr><td><input type="text" value="${esc(a.alias)}" onchange="szAlias(${i},'alias',this.value)"></td>
            <td><input type="text" value="${esc(a.main)}" onchange="szAlias(${i},'main',this.value)"></td>
            <td><button class="btn danger" onclick="szAliasDel(${i})">✕</button></td></tr>`).join("")}</table></div>` : ""}
        <div><button class="btn" onclick="szAliasAdd()">+ Zusatzname</button></div></div>
      <div class="field"><label>Gemerkt <span class="muted small">(Kennwort → Serie/Film, aus „Merken als …“ in der Vorschau)</span></label>
        ${(d.learned || []).length ? `<div class="table-wrap"><table class="small"><tr><th>Kennwort</th><th>Art</th><th>Name</th><th></th></tr>
          ${d.learned.map((e, i) => `<tr><td>${esc(e.key)}</td><td>${e.cls === "series" ? "Serie" : "Film"}</td><td>${esc(e.name)}</td>
            <td><button class="btn danger" onclick="szLearnDel(${i})">✕</button></td></tr>`).join("")}</table></div>` : '<div class="muted small">Noch nichts gemerkt.</div>'}</div>
      <div class="field"><label>Typ-Ordner bei Darstellern</label>
        <div class="settings-grid">${SZ_TYPES.map(([k, l]) => `<label class="row small">${l}: <input type="text" style="flex:1" value="${esc(d.types[k] || "")}" onchange="szType('${k}',this.value)"></label>`).join("")}</div></div>
      <div class="settings-grid">
        <div class="field"><label>Frühere Ordner mit nachsortieren <span class="muted small">(relativ zur Sammlung, Komma)</span></label>
          <input type="text" value="${esc((d.legacy || []).join(", "))}" onchange="szList('legacy',this.value)"></div>
        <div class="field"><label>Dateien liegen lassen <span class="muted small">(Platzhalter erlaubt)</span></label>
          <input type="text" value="${esc(d.ignore.join(", "))}" onchange="szList('ignore',this.value)"></div>
        <label class="row small" style="margin-top:22px"><input type="checkbox" ${d.drop_digits ? "checked" : ""} onchange="szSet('drop_digits',this.checked)"> Zahlen beim Namensvergleich ignorieren</label>
        <label class="row small">Ordner öffnen bis Tiefe <input type="number" min="0" max="5" style="width:60px" value="${d.descend ?? 2}" onchange="szSet('descend',Number(this.value)||0)"></label>
      </div>
    </details>
    <div class="row spread" style="margin-top:14px;flex-wrap:wrap">
      <span class="small muted">${st0()}</span>
      <div class="row"><button class="btn" onclick="szSave()" ${sz.dirty ? "" : "disabled"}>Speichern</button>
      <button class="btn" onclick="szPreview('recheck')" ${window.sorterRunning() ? "disabled" : ""} title="Nur „Zu entscheiden“ nochmal durchgehen">Nicht Erkannte nochmal prüfen</button>
      <button class="btn primary" onclick="szPreview()" ${window.sorterRunning() ? "disabled" : ""}>${szPreviewBusy() ? "Vorschau wird erstellt …" : "Vorschau erstellen"}</button></div>
    </div>
  </details></div>`;
}
function st0() {
  const d = sz.draft;
  if (!d.pool) return "Bitte zuerst Quelle und Ziel wählen.";
  if (d.kind !== "collection" && !d.rules.length && !d.tidy.length && !d.fallback) return "Tipp: mit „+ Bekannte Namen“ anfangen.";
  return "";
}

function szRuleEditor(r, i) {
  const pick = (field, j) => `<button class="btn" onclick="szRuleDir(${i},'${field}',${j === undefined ? "null" : j})">…</button>`;
  if (r.type === "known") {
    return `<b>Bekannte Namen</b> <span class="small muted">– Name enthält den Namen eines Unterordners von:</span>
      <div class="row" style="gap:6px;margin:6px 0;flex-wrap:wrap">${(r.folders || []).map((f, j) => `<span class="chip">${esc(f || "(Ziel)")}<button onclick="szRuleFolderDel(${i},${j})">✕</button></span>`).join("")}
        <button class="btn" onclick="szRuleDir(${i},'folders',-1)">+ Ordner</button></div>
      <div class="row small" style="flex-wrap:wrap;gap:12px">
        <label class="row"><input type="checkbox" ${r.typesub !== false ? "checked" : ""} onchange="szRule(${i},'typesub',this.checked)"> in Typ-Ordner (Bilder/Videos …)</label>
        <label class="row">Bei mehreren Namen nach: <input type="text" value="${esc(r.multi || "")}" placeholder="nächste Regel prüfen" onchange="szRule(${i},'multi',this.value)"></label>
      </div>
      <div class="row small" style="flex-wrap:wrap;gap:12px;margin-top:6px">
        <label class="row" title="Namen, die in mehreren Titeln wiederkehren (vorne oder hinten, Schreibweise egal), „name-2024-01-31 …“ und Ordner, die wie ein Name heißen, bekommen einen eigenen Ordner">Neue Namen anlegen in: <input type="text" value="${esc(r.new || "")}" placeholder="aus" onchange="szRule(${i},'new',this.value)">${pick("new")}</label>
        <label class="row">ab <input type="number" min="1" max="50" style="width:60px" value="${r.new_min || 2}" onchange="szRule(${i},'new_min',Number(this.value)||2)"> Treffern</label>
      </div>`;
  }
  if (r.type === "parts") {
    return `<b>Mehrteilige</b> <span class="small muted">– Teil/Part/Pt/Vol/Folge/Episode/Scene/S01E02 …</span>
      <div class="row small" style="flex-wrap:wrap;gap:12px;margin-top:6px">
        <label class="row">Vorhandene Ordner in: <input type="text" value="${esc(r.folder || "")}" onchange="szRule(${i},'folder',this.value)">${pick("folder")}</label>
        <label class="row">Neue nach: <input type="text" value="${esc(r.new || "")}" placeholder="wie links" onchange="szRule(${i},'new',this.value)">${pick("new")}</label>
        <label class="row">Unterordner: <input type="text" value="${esc(r.sub || "Teil {n}")}" style="width:110px" onchange="szRule(${i},'sub',this.value)"></label>
        <label class="row" style="flex:1 1 100%" title="Titel, die mit einem dieser Namen beginnen (oder mit einem vorhandenen Serienordner), sind eine Folge dieser Serie – der Rest des Titels wird der Folgen-Ordner. Kürzel mit | anhängen, z. B. „SeiteA|sa“">Bekannte Seiten/Studios: <input type="text" style="flex:1" value="${esc((r.sites || []).join(", "))}" placeholder="leer = Liste „Seiten/Studios“ aus den eigenen Wortlisten" onchange="szRule(${i},'sites',this.value.split(',').map((x)=>x.trim()).filter(Boolean))"></label>
        <label class="row" title="Szene-Releases wie „Titel.DVDRip.XviD-Gruppe“ oder „Seite.14.04.04.Darsteller.Titel.1080p.MP4-Gruppe“ sind eine Folge: ihr Inhalt kommt direkt in den Folgen-Ordner"><input type="checkbox" ${r.releases !== false ? "checked" : ""} onchange="szRule(${i},'releases',this.checked)"> Releases erkennen</label>
      </div>`;
  }
  return `<b>Muster oder Dateityp</b>
    <div class="row small" style="flex-wrap:wrap;gap:8px;margin-top:6px">
      <select onchange="szRule(${i},'mode',this.value)">${[["contains", "Name enthält"], ["glob", "Platzhalter (*, ?)"], ["regex", "Regulärer Ausdruck"]]
        .map(([v, l]) => `<option value="${v}" ${r.mode === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      <input type="text" value="${esc(r.pattern || "")}" placeholder="leer = jeder Name" onchange="szRule(${i},'pattern',this.value)">
      <select onchange="szRule(${i},'kind',this.value)">${SZ_KINDS.map(([v, l]) => `<option value="${v}" ${r.kind === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      → <input type="text" value="${esc(r.dest || "")}" placeholder="Zielordner" onchange="szRule(${i},'dest',this.value)">${pick("dest")}
    </div><div class="small muted">Im Ziel möglich: {name} = Name des Eintrags, {typ} = Typ-Ordner, {1} … = Gruppen des Ausdrucks</div>`;
}

function szTouch() { sz.dirty = true; window.renderSorter(); }
window.szSet = (k, v) => { sz.draft[k] = v; szTouch(); };
window.szType = (k, v) => { sz.draft.types[k] = v.trim(); szTouch(); };
window.szList = (k, v) => { sz.draft[k] = v.split(",").map((x) => x.trim()).filter(Boolean); szTouch(); };
window.szRule = (i, k, v) => { sz.draft.rules[i][k] = typeof v === "string" ? v.trim() : v; szTouch(); };
window.szRuleAdd = (type) => {
  const r = { type, on: true };
  if (type === "known") Object.assign(r, { folders: [], typesub: true, multi: "", new: "", new_min: 2 });
  if (type === "parts") Object.assign(r, { folder: "", new: "", sub: "Teil {n}", releases: true });
  if (type === "match") Object.assign(r, { mode: "contains", pattern: "", kind: "any", dest: "" });
  sz.draft.rules.push(r); szTouch();
};
window.szRuleDel = (i) => { sz.draft.rules.splice(i, 1); szTouch(); };
window.szRuleMove = (i, d) => { const r = sz.draft.rules; [r[i], r[i + d]] = [r[i + d], r[i]]; szTouch(); };
window.szRuleFolderDel = (i, j) => { sz.draft.rules[i].folders.splice(j, 1); szTouch(); };
window.szTidyDel = (i) => { sz.draft.tidy.splice(i, 1); szTouch(); };
window.szLearnDel = (i) => { sz.draft.learned.splice(i, 1); szTouch(); };
window.szAliasAdd = () => { sz.draft.aliases.push({ alias: "", main: "" }); szTouch(); };
window.szAliasDel = (i) => { sz.draft.aliases.splice(i, 1); szTouch(); };
window.szAlias = (i, k, v) => { sz.draft.aliases[i][k] = v.trim(); szTouch(); };

// Ordner wählen: Quelle/Ziel absolut, alles andere relativ zum Ziel
window.szPickDir = (field) => {
  const d = sz.draft;
  window.pickFolder({ title: field === "source" ? "Welcher Ordner soll sortiert werden?" : "Zielordner", pool: d.pool || null,
    path: d[field] || d.target || "", allowRoot: true,
    onPick: (pool, path) => {
      if (pool !== d.pool) { d.rules = []; d.tidy = []; }
      d.pool = pool; d[field] = path; $("#dlg").close(); szTouch();
    } });
};
function szPickRel(start, cb) {
  const d = sz.draft;
  if (!d.pool) return toast("Bitte zuerst den Zielordner wählen");
  window.pickFolder({ title: "Ordner im Ziel wählen", pool: d.pool, path: szJoin(d.target, start || ""), allowRoot: true,
    onPick: (pool, path) => {
      if (pool !== d.pool || !(path === d.target || !d.target || path.startsWith(d.target + "/"))) return toast("Bitte einen Ordner innerhalb des Zielordners wählen");
      $("#dlg").close(); cb(d.target ? path.slice(d.target.length).replace(/^\//, "") : path);
    } });
}
window.szRuleDir = (i, field, j) => {
  const r = sz.draft.rules[i];
  szPickRel(field === "folders" ? "" : r[field], (rel) => {
    if (field === "folders") { if (!r.folders.includes(rel)) r.folders.push(rel); } else r[field] = rel;
    szTouch();
  });
};
window.szTidyAdd = () => szPickRel("", (rel) => { if (!sz.draft.tidy.includes(rel)) sz.draft.tidy.push(rel); szTouch(); });

window.szPick = (id) => {
  if (sz.dirty && !confirm("Ungespeicherte Änderungen verwerfen?")) return window.renderSorter();
  sz.profId = id; sz.dirty = false; sz.draft = null;
  try { localStorage.setItem("raidpool.sorter.prof", id); } catch (e) { /* egal */ }
  window.renderSorter();
};
window.szNew = (kind) => {
  if (sz.dirty && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
  sz.draft = szNewProfile();
  if (kind === "collection") Object.assign(sz.draft, { kind: "collection", name: "Sammlung sortieren", performers: "Darsteller",
    series: "Serien", films: "Filme", undecided: "Zu entscheiden", film_minutes: 40, rename_series: true, recheck: true });
  sz.profId = null; sz.dirty = true; sz.editOpen = true; window.renderSorter();
};
window.szDelete = () => {
  if (!confirm(`Profil „${sz.draft.name}“ löschen? Dateien werden dabei nicht verändert.`)) return;
  act(async () => { await api("sorter/profile_delete", { id: sz.draft.id }); sz.dirty = false; sz.draft = null; sz.profId = null; window.renderSorter(); }, "Profil gelöscht");
};
// Profil als Datei sichern bzw. aus einer Datei übernehmen
window.szExportProfile = async () => {
  try {
    if (sz.dirty && confirm("Das Profil hat ungespeicherte Änderungen. Vorher speichern?")) await szSaveNow();
    const r = await api("sorter/profile_export?id=" + encodeURIComponent(sz.draft.id));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" }));
    a.download = r.name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { toast("Fehler: " + e.message); }
};
window.szImport = () => {
  if (sz.dirty && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".json,application/json";
  inp.onchange = async () => {
    const f = inp.files && inp.files[0];
    if (!f) return;
    try {
      const text = await f.text();
      const pools = (state.status && state.status.pools) || [];
      const body = { data: text, fallback_pool: (sz.draft && sz.draft.pool) || (pools[0] && pools[0].id) || "" };
      let p;
      try { p = await api("sorter/profile_import", body); } catch (e) {
        if (!/Pool/.test(e.message) || pools.length < 2) throw e;
        const nm = prompt(`${e.message}\n\nName des Pools: ${pools.map((x) => x.name).join(", ")}`, pools[0].name);
        if (!nm) return;
        p = await api("sorter/profile_import", Object.assign(body, { pool: nm.trim() }));
      }
      sz.profId = p.id; sz.draft = null; sz.dirty = false; sz.editOpen = true;
      try { localStorage.setItem("raidpool.sorter.prof", p.id); } catch (e) { /* egal */ }
      toast(`Profil „${p.name}“ importiert – bitte Quelle und Ziel prüfen`);
      window.renderSorter();
    } catch (e) { toast("Fehler: " + e.message); }
  };
  inp.click();
};

async function szSaveNow() {
  const p = await api("sorter/profile", sz.draft);
  sz.profId = p.id; sz.draft = p; sz.dirty = false;
  try { localStorage.setItem("raidpool.sorter.prof", p.id); } catch (e) { /* egal */ }
  return p;
}
window.szSave = async () => { try { await szSaveNow(); toast("Gespeichert"); window.renderSorter(); } catch (e) { toast("Fehler: " + e.message); } };
function szPreviewCard(st) {
  const p = st.preview_job;
  if (!p || !p.running) return "";
  const secs = Math.max(0, Math.round(Date.now() / 1000 - p.started));
  const pct = p.total ? Math.round((100 * p.done) / p.total) : null;
  return `<div class="card" id="sz-busy">
    <div class="row spread"><div class="phase"><div class="spinner"></div><b>Vorschau „${esc(p.profile_name || "")}“ wird erstellt</b></div>
      <span class="small muted">${secs} s</span></div>
    <div class="progress big"><div style="width:${pct === null ? 100 : pct}%" class="${pct === null ? "indeterminate" : ""}"></div></div>
    <div class="small muted" style="margin-top:6px">${esc(p.phase || "")}${p.total ? ` · ${fmtNum(p.done)} / ${fmtNum(p.total)}` : ""}
      · Es wird nur der Datei-Index gelesen, die Platten bleiben in Ruhe. Du kannst die Seite währenddessen verlassen.</div>
  </div>`;
}
let szPoll = null;
function szWatchPreview() {
  clearTimeout(szPoll);
  szPoll = setTimeout(async () => {
    szPoll = null;
    if (state.tab !== "sorter") return;
    const was = szPreviewBusy();
    await window.renderSorter(true);          // plant selbst den nächsten Blick, solange es läuft
    if (szPreviewBusy()) { if (!szPoll) szWatchPreview(); return; }
    const p = sz.status && sz.status.preview_job;
    if (was && p && p.error) toast("Vorschau fehlgeschlagen: " + p.error);
    else if (was) {
      sz.items = null; sz.offset = 0; sz.q = ""; sz.rule = ""; sz.only = ""; sz.editOpen = false;
      await window.renderSorter();
      const c = $("#sz-plan"); if (c) c.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, 1000);
}
window.szPreview = async (mode) => {
  try {
    if (sz.dirty || !sz.draft.id) await szSaveNow();
    await api("sorter/preview", { id: sz.profId, mode: mode || "all" });
    await window.renderSorter();
    const c = $("#sz-busy"); if (c) c.scrollIntoView({ behavior: "smooth", block: "center" });
    szWatchPreview();
  } catch (e) { toast("Fehler: " + e.message); }
};

// ------------------------------------------------------------------ Vorschau
function szPlanCard() {
  const p = sz.plan;
  if (!p) return "";
  const s = p.summary; const it = sz.items || { total: 0, items: [] };
  const rules = Object.entries(s.rules).sort((a, b) => b[1].units - a[1].units);
  const sg = p.suggest || { aliases: [], tokens: [] };
  const old = p.profile !== sz.profId;
  return `<div class="card" id="sz-plan">
    <div class="row spread" style="flex-wrap:wrap"><h3 style="margin:0">${p.mode === "recheck" ? "Nicht Erkannte nochmal geprüft" : "Vorschau"} „${esc(p.profile_name)}“</h3>
      <span class="small muted">erstellt ${fmtTime(p.created)} in ${p.took} s · Index-Stand ${fmtTime(p.index_time)}</span></div>
    ${old ? '<div class="banner warn">Diese Vorschau gehört zu einem anderen Profil.</div>' : ""}
    ${(p.empty_roots || []).length ? `<div class="small muted" style="margin:6px 0">Danach werden leere Ordner entfernt in: ${p.empty_roots.map((x) => `<span class="mono">${esc(x)}</span>`).join(", ")}</div>` : ""}
    <div class="stats">
      <div class="stat"><b>${fmtNum(s.units)}</b><span>Einträge verschieben</span></div>
      <div class="stat"><b>${fmtNum(s.files)}</b><span>Dateien darin</span></div>
      <div class="stat"><b>${fmtBytes(s.bytes)}</b><span>Datenmenge</span></div>
      <div class="stat"><b>${fmtNum(s.new_folders)}</b><span>Zielordner</span></div>
      <div class="stat"><b>${fmtNum(p.skipped)}</b><span>abgewählt</span></div>
    </div>
    <div class="pills">
      <button class="${!sz.rule && !sz.only ? "active" : ""}" onclick="szFilter('','')">Alle</button>
      ${rules.map(([id, r]) => `<button class="${sz.rule === id ? "active" : ""}" onclick="szFilter('${esc(id)}','')">${esc(szRuleName(id))} · ${fmtNum(r.units)}</button>`).join("")}
      ${s.notes ? `<button class="${sz.only === "notes" ? "active" : ""}" onclick="szFilter('','notes')">mit Hinweis · ${fmtNum(s.notes)}</button>` : ""}
      ${p.skipped ? `<button class="${sz.only === "skip" ? "active" : ""}" onclick="szFilter('','skip')">abgewählt · ${fmtNum(p.skipped)}</button>` : ""}
    </div>
    ${szSuggest(sg)}
    <div class="toolbar" style="margin-top:10px">
      <input type="text" placeholder="In alten und neuen Pfaden suchen …" value="${esc(sz.q)}" onchange="szSearch(this.value)">
      ${sz.rule ? `<button class="btn" onclick="szRuleSkip(true)">Alle dieser Regel abwählen</button><button class="btn" onclick="szRuleSkip(false)">Alle dieser Regel wählen</button>` : ""}
      <button class="btn" onclick="szExport()">Liste als Datei (CSV)</button>
    </div>
    <div class="table-wrap"><table class="small">
      <tr><th></th><th>Alter Pfad</th><th>Neuer Ordner</th><th class="num">Dateien</th><th class="num">Größe</th><th></th></tr>
      ${it.items.map((x) => `<tr style="${x.skip ? "opacity:.45" : ""}">
        <td><input type="checkbox" title="übernehmen" ${x.skip ? "" : "checked"} onchange="szItem(${x.i},{skip:!this.checked})"></td>
        <td class="mono">${x.dir ? "📁" : fileIcon(x.name)} ${esc(x.src)}${x.note ? `<div class="muted">${esc(x.note)}</div>` : ""}</td>
        <td class="mono">${esc(x.dst_dir)}${x.rename ? `<div>→ ${esc(x.rename)}</div>` : ""}<div class="muted">${esc(szRuleName(x.rule))}</div></td>
        <td class="num">${fmtNum(x.files)}</td><td class="num">${fmtBytes(x.bytes)}</td>
        <td class="row" style="gap:4px"><button class="btn" title="Ziel ändern" onclick="szEditDst(${x.i}, ${js(x.dst_dir)})">✎</button>
          ${sz.plan && sz.plan.kind === "collection" ? `<select title="Korrektur merken – gilt künftig für alle Einträge mit diesem Kennwort" onchange="szLearn(this.value, ${js(x.src)}); this.value=''">
            <option value="">Merken als …</option><option value="performer">Darsteller</option><option value="series">Serie</option><option value="film">Film</option></select>` : ""}</td></tr>`).join("")}
    </table></div>
    ${it.total > 100 ? `<div class="row spread small" style="margin-top:8px"><span class="muted">${fmtNum(sz.offset + 1)}–${fmtNum(Math.min(it.total, sz.offset + 100))} von ${fmtNum(it.total)}</span>
      <div class="row"><button class="btn" onclick="szPage(-1)" ${sz.offset ? "" : "disabled"}>‹ Zurück</button><button class="btn" onclick="szPage(1)" ${sz.offset + 100 < it.total ? "" : "disabled"}>Weiter ›</button></div></div>` : ""}
    ${!it.total ? '<div class="muted small" style="padding:12px">Keine Einträge in dieser Ansicht.</div>' : ""}
    <div class="row spread" style="margin-top:14px;flex-wrap:wrap">
      <span class="small muted">Gleichnamiges am Ziel wird nicht überschrieben: Dateien bekommen „(2)“, Ordner werden zusammengeführt.</span>
      <button class="btn primary" onclick="szApply()" ${sz.status.read_only || window.sorterRunning() || old ? "disabled" : ""}>Freigeben und verschieben</button>
    </div>
  </div>`;
}

function szSuggest(sg) {
  if (!sg.aliases.length && !sg.tokens.length) return "";
  return `<details style="margin:8px 0"><summary class="small" style="cursor:pointer"><b>Vorschläge</b>
      <span class="muted">${sg.aliases.length ? fmtNum(sg.aliases.length) + " ähnliche Ordnernamen" : ""}${sg.aliases.length && sg.tokens.length ? " · " : ""}${sg.tokens.length ? fmtNum(sg.tokens.length) + " häufige Namensteile im Rest" : ""}</span></summary>
    ${sg.aliases.length ? `<div class="small muted" style="margin-top:8px">Diese Ordner heißen fast gleich. Gehören sie zusammen, wähle den Hauptordner – der andere wird als Zusatzname eingetragen und beim nächsten Lauf zusammengeführt.</div>
      ${sg.aliases.slice(0, 60).map((a, k) => `<div class="sugg"><div class="grow"><b>${esc(a.a)}</b> ↔ <b>${esc(a.b)}</b><div class="muted small">${esc(a.why)}</div></div>
        <button class="btn" onclick="szSugAlias(${k},'a')">Haupt: ${esc(a.a)}</button><button class="btn" onclick="szSugAlias(${k},'b')">Haupt: ${esc(a.b)}</button></div>`).join("")}` : ""}
    ${sg.tokens.length ? `<div class="small muted" style="margin-top:12px">Diese Namensteile kommen bei Einträgen ohne passende Regel mehrfach vor. Als Regel übernehmen, um sie gemeinsam einzusortieren.</div>
      ${sg.tokens.map((t, k) => `<div class="sugg"><div class="grow"><b>${esc(t.token)}</b> <span class="badge">${fmtNum(t.count)}×</span><div class="muted small mono">z. B. ${esc(t.example)}</div></div>
        <button class="btn" onclick="szSugToken(${k})">Als Regel …</button></div>`).join("")}` : ""}
  </details>`;
}
window.szSugAlias = (k, which) => {
  const a = sz.plan.suggest.aliases[k];
  const main = which === "a" ? a.a : a.b; const alias = which === "a" ? a.b : a.a;
  if (sz.draft.id !== sz.plan.profile) return toast("Bitte das Profil der Vorschau öffnen");
  sz.draft.aliases.push({ alias, main }); sz.dirty = true; sz.plan.suggest.aliases.splice(k, 1);
  toast(`„${alias}“ → „${main}“ eingetragen – Vorschau neu erstellen`); window.renderSorter();
};
window.szSugToken = (k) => {
  const t = sz.plan.suggest.tokens[k];
  if (sz.draft.id !== sz.plan.profile) return toast("Bitte das Profil der Vorschau öffnen");
  const dest = prompt(`Einträge mit „${t.token}“ verschieben nach (relativ zum Zielordner):`, t.token);
  if (!dest) return;
  const r = { type: "match", on: true, mode: "contains", pattern: t.token, kind: "any", dest: dest.trim() };
  const rest = sz.draft.rules.length;   // vor „Rest“, also ans Ende der Regeln
  sz.draft.rules.splice(rest, 0, r); sz.dirty = true; sz.plan.suggest.tokens.splice(k, 1);
  toast("Regel ergänzt – Vorschau neu erstellen"); window.renderSorter();
};

window.szFilter = async (rule, only) => { sz.rule = rule; sz.only = only; sz.offset = 0; await szLoadItems(); window.renderSorter(); };
window.szSearch = async (q) => { sz.q = q; sz.offset = 0; await szLoadItems(); window.renderSorter(); };
window.szPage = async (d) => { sz.offset = Math.max(0, sz.offset + d * 100); await szLoadItems(); window.renderSorter(); };
window.szItem = async (i, ch) => {
  try { await api("sorter/item", Object.assign({ plan: sz.plan.id, i }, ch)); await szLoadItems(); await window.renderSorter(); }
  catch (e) { toast("Fehler: " + e.message); }
};
window.szRuleSkip = async (skip) => {
  try { await api("sorter/item", { plan: sz.plan.id, all_rule: sz.rule, skip }); await szLoadItems(); await window.renderSorter(); }
  catch (e) { toast("Fehler: " + e.message); }
};
window.szEditDst = (i, cur) => {
  const v = prompt("Neuer Zielordner (Pfad im Pool):", cur);
  if (v && v.trim() !== cur) window.szItem(i, { dst_dir: v.trim() });
};
// Korrektur merken: Kennwort aus dem Namen vorschlagen, Ziel-Namen abfragen, Vorschau neu erstellen
function szGuessKey(src) {
  let n = src.split("/").pop().replace(/\.[A-Za-z0-9]{2,4}$/, "");
  n = n.split(/\s+-\s+/)[0];
  const w = n.split(/[\s._]+/).filter(Boolean);
  const d = w.findIndex((x, i) => /^\d\d$/.test(x) && /^\d\d$/.test(w[i + 1] || "") && /^\d\d$/.test(w[i + 2] || ""));
  if (d > 0) return w.slice(0, d).join(" ");
  return w.slice(0, Math.min(2, w.length)).join(" ");
}
window.szLearn = async (cls, src) => {
  if (!cls) return;
  const what = { performer: "Darsteller", series: "Serie", film: "Film" }[cls];
  const key = prompt(`Woran erkenne ich das? Kennwort im Namen (z. B. Name, Seite oder Titel):\n\n${src}`, szGuessKey(src));
  if (!key || !key.trim()) return;
  const name = prompt(`Name ${cls === "performer" ? "des Darstellers (vorhandener oder neuer Ordner)" : cls === "series" ? "der Serie" : "des Films"}:`, key.trim());
  if (!name || !name.trim()) return;
  try {
    if (sz.dirty && sz.profId === sz.plan.profile && !confirm("Das Profil hat ungespeicherte Änderungen – verwerfen und merken?")) return;
    const p = await api("sorter/learn", { profile: sz.plan.profile, cls, key: key.trim(), name: name.trim() });
    toast(`Gemerkt: „${key.trim()}“ → ${what} „${name.trim()}“ – Vorschau wird neu erstellt`);
    const mode = sz.plan.mode || "all";
    sz.profId = p.id; sz.draft = JSON.parse(JSON.stringify(p)); sz.dirty = false;
    await window.szPreview(mode);
  } catch (e) { toast("Fehler: " + e.message); }
};

window.szExport = async () => {
  try {
    const r = await api("sorter/export?plan=" + sz.plan.id);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([r.csv], { type: "text/csv;charset=utf-8" }));
    a.download = r.name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { toast("Fehler: " + e.message); }
};
window.szApply = () => {
  if (szPreviewBusy()) return toast("Bitte warten, bis die Vorschau fertig ist");
  const p = sz.plan; const n = p.summary.units - p.skipped;
  const em = (p.empty_roots || []).length ? "\nDanach werden leere Ordner entfernt." : "";
  if (!confirm(`${fmtNum(n)} Einträge jetzt verschieben?${em}\n\nDie Dateien bleiben im selben Pool, es wird nichts gelöscht. Der Lauf lässt sich danach unter „Letzte Läufe“ rückgängig machen.`)) return;
  act(async () => { await api("sorter/apply", { plan: p.id }); sz.plan = null; sz.items = null; }, "Verschieben gestartet");
};

// ------------------------------------------------------------------ Eigene Wortlisten (nur auf diesem Server)
const SZ_LISTS = [
  ["release_marks", "Kennwörter für Releases", "Ein Release (Titel.Kennwort.DVDRip-Gruppe) wird erkannt, wenn eines dieser Wörter vorkommt"],
  ["release_words", "Release-Angaben", "Hier endet der Titel eines Releases"],
  ["sites", "Seiten/Studios", "Titel, die damit beginnen, sind eine Folge dieser Serie – Kürzel mit | anhängen (Name|kurz)"],
  ["generic", "Allerweltswörter", "Nie ein Name"],
  ["common", "Häufige Titelwörter", "Zählen nicht als wiederkehrender Name"],
  ["stop", "Füllwörter", "Werden beim Vergleichen übergangen"]];
sz.lists = null; sz.listsOpen = false;
function szListsCard() {
  const L = sz.lists;
  return `<div class="card"><details class="settings" ${sz.listsOpen ? "open" : ""} ontoggle="szListsToggle(this.open)">
    <summary>Eigene Wortlisten <span class="small muted">– liegen nur auf diesem Server, gelten für alle Profile</span></summary>
    ${!L ? '<div class="small muted" style="padding:8px 0">Wird geladen …</div>' : `
    <div class="settings-grid">${SZ_LISTS.map(([k, l, t]) => `<div class="field"><label title="${esc(t)}">${esc(l)} <span class="muted small">(${fmtNum((L[k] || []).length)})</span></label>
      <textarea id="szl-${k}" rows="5" style="width:100%" placeholder="ein Eintrag pro Zeile" onchange="szListSet('${k}',this.value)">${esc((L[k] || []).join("\n"))}</textarea>
      <div class="small muted">${esc(t)}</div></div>`).join("")}</div>
    <div class="row" style="justify-content:flex-end;gap:8px;margin-top:8px">
      <button class="btn" onclick="szListsImport()">Importieren …</button>
      <button class="btn" onclick="szListsExport()">Exportieren</button>
      <button class="btn primary" onclick="szListsSave()">Speichern</button></div>`}
  </details></div>`;
}
window.szListSet = (k, v) => { sz.lists[k] = v.split("\n").map((x) => x.trim()).filter(Boolean); };
window.szListsToggle = async (open) => {
  sz.listsOpen = open;
  if (open && !sz.lists) { try { sz.lists = await api("sorter/lists"); } catch (e) { toast("Fehler: " + e.message); } window.renderSorter(); }
};
function szListsRead() {
  const d = {};
  SZ_LISTS.forEach(([k]) => { const el = $("#szl-" + k); d[k] = el ? el.value.split("\n").map((x) => x.trim()).filter(Boolean) : (sz.lists[k] || []); });
  return d;
}
window.szListsSave = async () => {
  try { sz.lists = await api("sorter/lists", { data: szListsRead() }); sz.listsDirty = false; toast("Listen gespeichert – gelten ab der nächsten Vorschau"); window.renderSorter(); }
  catch (e) { toast("Fehler: " + e.message); }
};
window.szListsExport = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(sz.lists ? szListsRead() : {}, null, 1)], { type: "application/json" }));
  a.download = "Sortier-Listen.json"; document.body.appendChild(a); a.click(); a.remove();
};
window.szListsImport = () => {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".json,application/json";
  inp.onchange = async () => {
    const f = inp.files && inp.files[0];
    if (!f) return;
    if (!confirm("Die eigenen Listen durch den Inhalt dieser Datei ersetzen?")) return;
    try { sz.lists = await api("sorter/lists", { data: await f.text() }); sz.listsOpen = true; toast("Listen übernommen"); window.renderSorter(); }
    catch (e) { toast("Fehler: " + e.message); }
  };
  inp.click();
};

// ------------------------------------------------------------------ Auftrag und Läufe
function szJobCard(st) {
  const j = st.job;
  if (!j) return "";
  const pct = j.total ? Math.round((100 * j.done) / j.total) : 0;
  return `<div class="card">
    <div class="row spread"><div class="phase">${j.running ? '<div class="spinner"></div>' : ""}<b>${esc(j.undo ? "Rückgängig" : "Sortieren")} „${esc(j.profile || "")}“ – ${esc(j.state)}</b></div>
      ${j.running ? `<button class="btn danger" onclick="act(()=>api('sorter/cancel',{}),'Wird abgebrochen …')">Abbrechen</button>` : `<span class="small muted">${fmtTime(j.finished)}</span>`}</div>
    <div class="progress big"><div style="width:${pct}%"></div></div>
    <div class="small muted" style="margin-top:6px">${fmtNum(j.done)} / ${fmtNum(j.total)} Einträge${j.files ? ` · ${fmtNum(j.files)} Dateien` : ""}${j.removed_dirs ? ` · ${fmtNum(j.removed_dirs)} leere Ordner entfernt` : ""}${j.current ? ` · <span class="mono">${esc(j.current)}</span>` : ""}</div>
    ${j.error_count ? `<details style="margin-top:6px"><summary class="small" style="cursor:pointer;color:var(--bad)">${fmtNum(j.error_count)} nicht verschoben</summary>
      <ul class="warnings">${j.errors.map((e) => `<li class="mono">${esc(e)}</li>`).join("")}</ul></details>` : ""}
  </div>`;
}
function szRunsCard(st) {
  if (!st.runs.length) return "";
  return `<div class="card"><h3 style="margin-top:0">Letzte Läufe</h3>
    <div class="table-wrap"><table class="small"><tr><th>Wann</th><th>Profil</th><th class="num">Verschoben</th><th>Ergebnis</th><th></th></tr>
    ${st.runs.map((r) => `<tr><td>${fmtTime(r.started)}</td><td>${esc(r.profile || "")}</td><td class="num">${fmtNum(r.moves)}</td>
      <td>${esc(r.state || "")}${r.errors ? ` <span class="badge warn">${fmtNum(r.errors)} Fehler</span>` : ""}${r.undone ? ` <span class="badge">${esc(r.undo_state || "rückgängig gemacht")}</span>` : ""}</td>
      <td>${!r.undone && r.moves && !window.sorterRunning() ? `<button class="btn" onclick='szUndo(${js(r.id)}, ${r.moves})'>Rückgängig …</button>` : ""}</td></tr>`).join("")}
    </table></div></div>`;
}
window.szUndo = (id, n) => {
  if (!confirm(`Diesen Lauf rückgängig machen? ${fmtNum(n)} Verschiebungen werden in umgekehrter Reihenfolge zurückgenommen. Was seitdem anderweitig verschoben oder geändert wurde, bleibt, wie es ist.`)) return;
  act(() => api("sorter/undo", { run: id }), "Wird rückgängig gemacht …");
};

// ------------------------------------------------------------------ Download-Eingang
const IB_KINDS = [["movie", "Film"], ["series", "Serie"], ["music", "Musik"], ["xxx", "XXX"], ["doc", "Dokument"], ["image", "Bilder"], ["model", "3D-Modell"], ["rest", "Noch sortieren"]];
const IB_COL = { movie: "#e8833a", series: "#4f8ef7", music: "#a875e8", xxx: "#e5484d", doc: "#2e9e5b", image: "#14a3a3", model: "#c9a227", rest: "#8a8f98" };
const IB_DIRS = [["src", "Download-Ordner (wird beobachtet)"], ["movies", "Filme"], ["series", "Serien"], ["music", "Musik"],
  ["xxx", "XXX (noch sortieren)"], ["docs", "Dokumente, Programme, Firmware (noch sortieren)"], ["images", "Bilder (noch sortieren)"],
  ["models", "3D-Modelle (noch sortieren)"], ["rest", "Alles andere (noch sortieren)"]];
sz.ibOpen = sz.ibOpen || {};
const ibBase = (p) => String(p || "").split("/").pop();
function ibBadge(k, label) { return `<span class="badge" style="background:${IB_COL[k] || "#888"};color:#fff">${esc(label || k)}</span>`; }

function ibCard() {
  const ib = sz.inbox; if (!ib) return "";
  const c = ib.config;
  const pend = ib.pending || [];
  const dirs = `<details ${c.on ? "" : "open"} style="margin-top:10px"><summary class="small">Ordner und Erkennung</summary>
    <div class="settings-grid" style="margin-top:8px">
      ${IB_DIRS.map(([k, lab]) => `<div class="field"><label>${esc(lab)}</label><div class="row" style="gap:6px">
        <input type="text" id="ib-${k}" value="${esc(c[k] || "")}" class="notr" style="flex:1"><button class="btn" onclick="ibPick('${k}')">…</button></div></div>`).join("")}
      <div class="field"><label>Wartezeit nach dem letzten Schreiben (Minuten)</label><input type="number" id="ib-settle" min="1" max="120" value="${esc(c.settle)}"></div>
      <div class="field"><label>TMDB-Schlüssel (optional: deutsche Titel, Jahr, Folgentitel)</label>
        <input type="password" id="ib-tmdb" placeholder="${c.tmdb ? "gespeichert – leer lassen zum Behalten" : "API-Lesezugriffs-Token von themoviedb.org"}"></div>
    </div>
    <label class="small" style="display:flex;gap:6px;align-items:center;margin-top:6px"><input type="checkbox" id="ib-unpack" ${c.unpack ? "checked" : ""}> Archive (RAR, ZIP, 7z) entpacken, danach in den Papierkorb</label>
    ${ibAiBox(ib)}
    <div class="row spread" style="margin-top:8px"><span class="small muted">Film- und Serienordner bekommen eine „Herkunft.txt“ mit Original-Dateiname, Release, Gruppe und Quelle.</span>
      <button class="btn primary" onclick="ibSave()">Speichern</button></div></details>`;
  const ai = ib.ai || {};
  const aiLine = c.ai && c.ai_url ? `<div class="small muted" style="margin-top:6px">Lokale KI: ${ai.ok === false ? `<span style="color:#e5484d">${esc(ai.error || "nicht erreichbar")}</span>`
    : ai.queue ? `prüft noch ${fmtNum(ai.queue)} unklare Vorschläge${ai.current ? ` (gerade: <span class="notr">${esc(ai.current.slice(0, 40))}</span>)` : ""}` : `bereit · ${fmtNum(ai.done || 0)} geprüft`}</div>` : "";
  const list = pend.length ? `<div class="row spread" style="margin:14px 0 6px"><b>${fmtNum(pend.length)} Vorschläge</b>
      <div class="row" style="gap:6px"><button class="btn primary" onclick="ibApply(null)">Alle übernehmen</button></div></div>
    <div class="ib-list">${pend.map(ibItem).join("")}</div>`
    : `<div class="small muted" style="margin-top:12px">${c.on ? (ib.waiting ? `${fmtNum(ib.waiting)} neue Einträge warten, bis der Download fertig ist …` : "Keine neuen Downloads.") : "Ausgeschaltet."}</div>`;
  const logs = (ib.log || []).slice(0, sz.ibAll ? 150 : 12);
  const logHtml = logs.length ? `<details style="margin-top:14px" ${sz.ibLogOpen ? "open" : ""} ontoggle="sz.ibLogOpen=this.open"><summary><b>Protokoll</b> <span class="small muted">was wohin verschoben und umbenannt wurde</span></summary>
    <div class="row" style="gap:6px;margin:8px 0"><button class="btn" onclick="ibCsv()">Als CSV laden</button>${(ib.log || []).length > 12 ? `<button class="btn" onclick="sz.ibAll=!sz.ibAll;renderSorter()">${sz.ibAll ? "Weniger" : "Alle zeigen"}</button>` : ""}</div>
    <div class="table-wrap"><table class="small"><tr><th>Wann</th><th>Art</th><th>Download</th><th>Neu</th><th></th></tr>
    ${logs.map((e) => `<tr style="${e.undone ? "opacity:.5" : ""}"><td>${fmtTime(e.t)}${e.auto ? ` <span class="badge">auto</span>` : ""}</td><td>${ibBadge(e.kind, e.label)}</td>
      <td class="notr" style="max-width:280px;word-break:break-all">${esc(e.name)}</td>
      <td class="notr" style="word-break:break-all">${(e.moves || []).slice(0, 6).map((m) => esc(m.to)).join("<br>")}${(e.moves || []).length > 6 ? `<br>… und ${fmtNum(e.moves.length - 6)} weitere` : ""}${e.trashed ? `<div class="muted">${fmtNum(e.trashed)} Reste in den Papierkorb</div>` : ""}</td>
      <td>${e.undone ? "rückgängig" : `<button class="btn" onclick='ibUndo(${js(e.id)})'>Rückgängig</button>`}</td></tr>`).join("")}
    </table></div></details>` : "";
  return `<div class="card"><div class="row spread" style="flex-wrap:wrap;gap:10px">
      <div><h3 style="margin:0">Download-Eingang</h3><div class="small muted">Neue Downloads erkennen, umbenennen und einsortieren – Filme, Serien, Musik, XXX, Dokumente, Rest.</div></div>
      <div class="row" style="gap:10px;flex-wrap:wrap">
        <select onchange="ibSet({auto: this.value === 'auto'})"><option value="manual" ${c.auto ? "" : "selected"}>Vorschläge zum Freigeben</option><option value="auto" ${c.auto ? "selected" : ""}>Automatisch einsortieren</option></select>
        <label class="fm-switch" title="Download-Ordner beobachten"><input type="checkbox" ${c.on ? "checked" : ""} onchange="ibSet({on: this.checked})"><i></i></label>
      </div></div>
    ${ib.error ? `<div class="banner warn" style="margin-top:8px">${esc(ib.error)}</div>` : ""}
    ${c.on ? `<div class="small muted" style="margin-top:6px">Beobachtet <span class="mono notr">${esc(c.src)}</span>${ib.last_scan ? ` · zuletzt geprüft ${fmtTime(ib.last_scan)}` : ""}${ib.baseline ? ` · ${fmtNum(ib.baseline)} Einträge von vor dem Einschalten bleiben unberührt (<a href="#" onclick="ibExisting();return false">doch einsortieren …</a>)` : ""}
      · <a href="#" onclick="ibScan();return false">jetzt prüfen</a></div>` : ""}
    ${aiLine}${dirs}${list}${logHtml}</div>`;
}

function ibItem(p) {
  const open = !!sz.ibOpen[p.id];
  const moves = (p.actions || []).filter((a) => a.op === "move");
  const trash = (p.actions || []).filter((a) => a.op === "trash").length;
  const unpack = (p.actions || []).some((a) => a.op === "unpack");
  const target = moves.length ? moves[0].to : "";
  const editable = ["movie", "series", "music"].includes(p.kind);
  const ph = p.kind === "movie" ? "Titel (Jahr)" : p.kind === "series" ? "Serienname" : "Interpret - Album";
  return `<div class="ib-item">
    <div class="row spread" style="gap:10px;align-items:flex-start">
      <div style="min-width:0;flex:1">
        <div class="row" style="gap:8px;flex-wrap:wrap"><select onchange='ibReplan(${js(p.id)}, this.value)' title="Art ändern">${IB_KINDS.map(([k, l]) => `<option value="${k}" ${k === p.kind ? "selected" : ""}>${l}</option>`).join("")}</select>
          <span class="small muted">${fmtBytes(p.size)} · ${fmtNum(p.files)} Datei${p.files === 1 ? "" : "en"}</span>${p.error ? `<span class="badge warn">${esc(p.error)}</span>` : ""}</div>
        <div class="notr small" style="margin-top:6px;word-break:break-all;opacity:.8">${esc(p.name)}</div>
        <div class="notr" style="margin-top:4px;word-break:break-all">→ <b>${esc(target || (unpack ? "wird nach dem Entpacken erkannt" : "–"))}</b>${moves.length > 1 ? ` <span class="small muted">und ${fmtNum(moves.length - 1)} weitere</span>` : ""}</div>
        ${p.ai ? `<div class="small" style="margin-top:3px;${p.ai.used ? "" : "opacity:.7"}">${p.ai.used ? "🤖 KI" : "🤖 KI unsicher/abgelehnt"}: ${esc(p.ai.note || "")}${p.ai.conf ? ` (${Math.round(p.ai.conf * 100)} %)` : ""}</div>` : ""}
        <div class="small muted">${unpack ? "Archiv wird entpackt · " : ""}${trash ? `${fmtNum(trash)} Reste in den Papierkorb · ` : ""}<a href="#" onclick='sz.ibOpen[${js(p.id)}]=!sz.ibOpen[${js(p.id)}];renderSorter();return false'>${open ? "weniger" : "alle Schritte"}</a></div>
        ${open ? `<div class="small notr" style="margin-top:6px">${(p.actions || []).map((a) => a.op === "move" ? `<div>↪ ${esc(ibBase(a.from))} → ${esc(a.to)}</div>` : a.op === "trash" ? `<div class="muted">🗑 ${esc(ibBase(a.from))}</div>` : a.op === "unpack" ? `<div>📦 entpacken</div>` : a.op === "note" ? `<div class="muted">✎ Herkunft.txt in ${esc(a.folder)}</div>` : "").join("")}</div>` : ""}
        ${p.need_pw ? `<div class="row" style="gap:6px;margin-top:8px"><span class="small">🔒 Passwort:</span><input type="text" class="notr" id="ibpw-${esc(p.id)}" autocomplete="off" spellcheck="false" placeholder="Passwort des Archivs" style="flex:1;min-width:140px">
          <button class="btn primary" onclick='ibPw(${js(p.id)})'>Entpacken und übernehmen</button></div>
          <div class="small muted" style="margin-top:2px">Die Passwortliste von JDownloader und früher eingegebene Passwörter passten nicht. Ein passendes Passwort wird gemerkt und in die Passwortliste von JDownloader eingetragen.</div>` : ""}
        ${editable ? `<div class="row" style="gap:6px;margin-top:8px"><input type="text" class="notr" id="ibt-${esc(p.id)}" value="${esc(p.title_override || p.title || "")}" placeholder="${ph}" style="flex:1;min-width:160px">
          <button class="btn" onclick='ibReplan(${js(p.id)}, null, $("#ibt-${p.id}").value)' title="Mit diesem Namen neu planen">Name übernehmen</button></div>` : ""}
      </div>
      <div class="row" style="gap:6px;flex-shrink:0"><button class="btn primary" onclick='ibApply([${js(p.id)}])'>Übernehmen</button><button class="btn" onclick='ibSkip(${js(p.id)})' title="Liegen lassen, nicht mehr vorschlagen">Überspringen</button></div>
    </div></div>`;
}

window.ibPw = (id) => {
  const pw = $("#ibpw-" + id).value; if (!pw) return toast("Bitte das Passwort eingeben");
  act(() => api("inbox/password", { id, password: pw }), "Wird entpackt und einsortiert").then(() => renderSorter());
};
window.ibSet = (o) => act(() => api("inbox/config", o), o.on === true ? "Eingeschaltet – was jetzt schon im Download-Ordner liegt, bleibt unberührt" : "Gespeichert").then(() => renderSorter());
window.ibSave = () => {
  const o = { settle: +$("#ib-settle").value || 5, unpack: $("#ib-unpack").checked, ai: $("#ib-ai").checked,
    ai_all: $("#ib-aiall").checked, ai_url: $("#ib-aiurl").value.trim(), ai_model: $("#ib-aimodel").value.trim() || "qwen2.5:3b" };
  for (const [k] of IB_DIRS) o[k] = $("#ib-" + k).value;
  const t = $("#ib-tmdb").value.trim(); if (t) o.tmdb = t;
  return act(() => api("inbox/config", o), "Gespeichert").then(() => renderSorter());
};
window.ibPick = (k) => {
  const c = sz.inbox.config;
  window.pickFolder({ title: "Ordner wählen", pool: c.pool, path: $("#ib-" + k).value || "", allowRoot: true,
    onPick: (pool, path) => { if (pool !== c.pool) return toast("Bitte im selben Pool bleiben"); $("#dlg").close(); $("#ib-" + k).value = path; } });
};
window.ibApply = (ids) => {
  const n = ids ? ids.length : (sz.inbox.pending || []).length;
  return act(() => api("inbox/apply", ids ? { ids } : { all: true }), n === 1 ? "Einsortiert" : `${n} einsortiert`).then(() => renderSorter());
};
window.ibSkip = (id) => act(() => api("inbox/skip", { ids: [id] }), "Bleibt liegen").then(() => renderSorter());
window.ibReplan = (id, kind, title) => act(() => api("inbox/replan", { id, kind, title }), "Neu geplant").then(() => renderSorter());
window.ibUndo = (id) => {
  if (!confirm("Zurück in den Download-Ordner legen? Umbenennungen werden zurückgenommen, die Zeilen in „Herkunft.txt“ entfernt. Gelöschte Reste bleiben im Papierkorb.")) return;
  act(() => api("inbox/undo", { id }), "Zurückgelegt").then(() => renderSorter());
};
window.ibScan = () => act(() => api("inbox/scan", {}), "Wird geprüft …").then(() => setTimeout(renderSorter, 3000));
window.ibExisting = () => {
  if (!confirm("Auch alles, was beim Einschalten schon im Download-Ordner lag, als Vorschläge einsortieren? (Verschoben wird erst, wenn du es übernimmst – außer der Modus steht auf „Automatisch“.)")) return;
  act(() => api("inbox/existing", {}), "Wird geprüft – Vorschläge erscheinen nach und nach").then(() => renderSorter());
};
window.ibCsv = async () => {
  const r = await api("inbox/csv");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([r.csv], { type: "text/csv" })); a.download = r.name; a.click();
};

function ibAiBox(ib) {
  const c = ib.config, ai = ib.ai || {};
  const st = !c.ai_url ? "" : ai.ok === false ? `<span style="color:#e5484d">${esc(ai.error || "nicht erreichbar")}</span>`
    : ai.ok ? (ai.pulling ? `lädt Modell <span class="mono">${esc(ai.pulling)}</span> …` : ai.has_model ? `<span style="color:#2e9e5b">verbunden, Modell vorhanden</span>`
      : `verbunden – Modell <span class="mono">${esc(c.ai_model)}</span> fehlt noch <button class="btn" onclick="ibAiPull()">Modell laden</button>`) : "";
  return `<div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--line, rgba(128,128,128,.25))">
    <label class="small" style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ib-ai" ${c.ai ? "checked" : ""}> <b>Lokale KI</b> für Unklares (Rest, Musik ohne Interpret) – läuft im Heimnetz (Ollama), nichts geht ins Internet</label>
    <label class="small" style="display:flex;gap:6px;align-items:center;margin-top:4px"><input type="checkbox" id="ib-aiall" ${c.ai_all ? "checked" : ""}> KI prüft <b>alle</b> Vorschläge, nicht nur Unklares (eigene Korrekturen bleiben)</label>
    <div class="settings-grid" style="margin-top:8px">
      <div class="field"><label>Adresse des Ollama-Servers</label><input type="text" id="ib-aiurl" class="notr" placeholder="z. B. 192.168.1.50:11434" value="${esc(c.ai_url || "")}"></div>
      <div class="field"><label>Modell</label><input type="text" id="ib-aimodel" class="notr" value="${esc(c.ai_model || "qwen2.5:3b")}"></div>
    </div>
    <div class="small muted">${st}${ai.ok && ai.has_model && c.ai ? ` · <a href="#" onclick="ibAiRun();return false">offene ${c.ai_all ? "" : "unklare "}Vorschläge jetzt prüfen</a> · <a href="#" onclick="ibAiRun(true);return false">KI-Ergebnisse verwerfen und neu prüfen</a>` : ""}${ai.queue ? ` · noch ${ai.queue} in der Warteschlange, ${ai.done || 0} erledigt` : ""}</div></div>`;
}
window.ibAiPull = () => act(() => api("inbox/ai_pull", {}), "Modell wird geladen – das dauert einige Minuten").then(() => renderSorter());
window.ibAiRun = (fresh) => {
  if (fresh && !confirm("Bisherige KI-Ergebnisse verwerfen und alle offenen Vorschläge neu von der KI prüfen lassen? Deine eigenen Korrekturen bleiben.")) return;
  act(() => api("inbox/ai_run", fresh ? { fresh: true } : {}), "Wird geprüft").then(() => renderSorter());
};
