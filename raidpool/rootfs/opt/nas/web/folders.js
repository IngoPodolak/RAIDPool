"use strict";
// RAIDPool – Ordnerauswahl mit Durchsuchen und „Neuer Ordner“ (echtes Dateisystem des Pools)

window.pickFolder = async function (opts) {
  const o = Object.assign({ title: "Ordner wählen", ok: "Diesen Ordner wählen", pool: null, path: "", allowRoot: true,
    onPick: () => {}, onCancel: null }, opts);
  let pool = o.pool || null; let path = o.path || "";
  const pools = (state.status && state.status.pools) || [];
  if (!pool && pools.length === 1) pool = pools[0].id;
  let data;
  try { data = await api(`fs/dirs?pool=${encodeURIComponent(pool || "")}&path=${encodeURIComponent(path)}`); }
  catch (e) {
    if (path) { return window.pickFolder(Object.assign({}, o, { pool, path: path.split("/").slice(0, -1).join("/") })); }
    toast("Fehler: " + e.message); return;
  }
  const parts = path ? path.split("/") : [];
  const crumbs = [`<a data-pool="" data-p="">Pools</a>`]
    .concat(pool ? [`<a data-pool="${esc(pool)}" data-p="">${esc(data.pool_name)}</a>`] : [])
    .concat(parts.map((x, i) => `<a data-pool="${esc(pool)}" data-p="${esc(parts.slice(0, i + 1).join("/"))}">${esc(x)}</a>`)).join(" / ");
  const sel = pool ? (path ? `${data.pool_name} › ${path}` : `${data.pool_name} (ganzer Pool)`) : "";
  $("#dlg-body").innerHTML = `<h2>${esc(o.title)}</h2>
    <div class="crumbs picker-crumbs">${crumbs}</div>
    <div class="picker" style="max-height:46vh;overflow:auto">
      ${pool && path ? `<div class="picker-row" data-pool="${esc(pool)}" data-p="${esc(parts.slice(0, -1).join("/"))}"><span class="picker-name">↩ Zurück</span><span></span><span></span></div>` : ""}
      ${data.folders.length ? data.folders.map((f) => `<div class="picker-row" data-pool="${esc(f.pool)}" data-p="${esc(f.path)}">
        <span class="picker-name">${pool ? "📁" : "🗄️"} ${esc(f.name)}</span><span></span><span>›</span></div>`).join("")
        : `<div class="muted small" style="padding:12px">${pool ? "Keine Unterordner." : "Noch kein Pool."}</div>`}
    </div>
    ${pool ? `<div class="row" id="fd-newrow" style="margin-top:10px">
      ${data.writable ? `<button type="button" class="btn" id="fd-new">+ Neuer Ordner</button>` : '<span class="muted small">Schreibschutz aktiv – keine neuen Ordner möglich</span>'}</div>` : ""}
    <div class="row spread" style="margin-top:14px">
      <span class="small muted">${pool ? "Ausgewählt: <b>" + esc(sel) + "</b>" : "Pool wählen"}</span>
      <div class="row"><button type="button" class="btn" id="fd-cancel">Abbrechen</button>
      <button type="button" class="btn primary" id="fd-ok" ${pool && (path || o.allowRoot) ? "" : "disabled"}>${esc(o.ok)}</button></div></div>`;
  const dlg = $("#dlg");
  dlg.querySelectorAll("[data-p]").forEach((a) => (a.onclick = () => window.pickFolder(Object.assign({}, o, { pool: a.dataset.pool || null, path: a.dataset.p }))));
  $("#fd-cancel").onclick = () => (o.onCancel ? o.onCancel() : dlg.close());
  $("#fd-ok").onclick = () => o.onPick(pool, path);
  const nb = $("#fd-new");
  if (nb) nb.onclick = () => {
    $("#fd-newrow").innerHTML = `<input type="text" id="fd-name" placeholder="Name des neuen Ordners" style="flex:1" maxlength="120">
      <button type="button" class="btn primary" id="fd-create">Anlegen</button><button type="button" class="btn" id="fd-x">✕</button>`;
    const inp = $("#fd-name"); inp.focus();
    const create = async () => {
      const name = inp.value.trim(); if (!name) return;
      try {
        const r = await api("fs/mkdir", { pool, path, name });
        toast(`Ordner „${name}“ angelegt`);
        window.pickFolder(Object.assign({}, o, { pool, path: r.path }));
      } catch (e) { toast("Fehler: " + e.message); }
    };
    $("#fd-create").onclick = create;
    inp.onkeydown = (ev) => { if (ev.key === "Enter") { ev.preventDefault(); create(); } if (ev.key === "Escape") { ev.preventDefault(); window.pickFolder(Object.assign({}, o, { pool, path })); } };
    $("#fd-x").onclick = () => window.pickFolder(Object.assign({}, o, { pool, path }));
  };
  if (!dlg.open) dlg.showModal();
};
