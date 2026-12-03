"use strict";
// RAIDPool – Dateisuche über alle Pools (im Datei-Index, ohne die Platten aufzuwecken)

(function () {
  const nav = document.querySelector("header nav");
  const b = document.createElement("button");
  b.className = "nav-search"; b.title = "Dateien suchen"; b.textContent = "🔎 Suchen";
  b.onclick = () => window.searchDialog();
  nav.appendChild(b);
  if (window.langSwitch) document.querySelector("header").appendChild(window.langSwitch());
})();

window.searchDialog = (q) => {
  $("#dlg").classList.add("wide");
  $("#dlg-body").innerHTML = `<h2>Dateien suchen</h2>
    <div class="row"><input type="text" id="sr-q" style="flex:1" placeholder="Name oder Teil des Pfads, z. B. „urlaub 2023“" value="${esc(q || "")}">
      <button type="button" class="btn primary" id="sr-go">Suchen</button></div>
    <div class="muted small" style="margin-top:4px">Sucht im Datei-Index aller Pools – mehrere Wörter müssen alle vorkommen. Die Platten werden dafür nicht geweckt.</div>
    <div id="sr-res" style="margin-top:10px"></div>
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Schließen</button></div>`;
  const run = async () => {
    const v = $("#sr-q").value.trim(); if (!v) return;
    $("#sr-res").innerHTML = '<div class="phase"><div class="spinner"></div> sucht …</div>';
    let r;
    try { r = await api("search?q=" + encodeURIComponent(v)); } catch (e) { $("#sr-res").textContent = "Fehler: " + e.message; return; }
    const res = r.results;
    $("#sr-res").innerHTML = res.length ? `<div class="small muted">${res.length >= 300 ? "Die ersten 300 Treffer" : res.length + " Treffer"}</div>
      <div class="picker" style="max-height:55vh">${res.map((x) => {
        const name = x.path.split("/").pop(); const dir = x.path.split("/").slice(0, -1).join("/");
        return `<div class="picker-row" style="grid-template-columns:1fr auto auto">
          <span class="picker-name" style="min-width:0"><span>${x.dir ? "📁" : "📄"} ${esc(name)}</span>
            <span class="small muted" style="display:block;word-break:break-all">${esc(x.pool_name)}${dir ? " / " + esc(dir) : ""}</span></span>
          <span class="small muted" style="text-align:right">${fmtBytes(x.size)}${x.dir ? ` · ${fmtNum(x.files)} Dateien` : `<br>${fmtTime(x.mtime)}`}</span>
          <span class="row" style="flex-wrap:nowrap">${x.unc ? `<button type="button" class="btn" title="Pfad für den Windows-Explorer kopieren: ${esc(x.unc)}" onclick='copyText(${js(x.unc)}, "Pfad kopiert – im Explorer in die Adresszeile einfügen")'>📋</button>` : ""}${x.dir ? "" : `<a class="btn" title="Herunterladen" href="api/fs/download?pool=${encodeURIComponent(x.pool)}&path=${encodeURIComponent(x.path)}">⬇</a>`}
            <button type="button" class="btn" title="Ordner öffnen" onclick='srOpen(${js(x.pool)}, ${js(x.dir ? x.path : dir)})'>📂</button></span></div>`;
      }).join("")}</div>` : '<div class="muted small">Nichts gefunden.</div>';
  };
  $("#sr-go").onclick = run;
  $("#sr-q").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); run(); } };
  if (!$("#dlg").open) $("#dlg").showModal();
  $("#sr-q").focus();
  if (q) run();
};
window.copyText = async (text, msg) => {
  try { await navigator.clipboard.writeText(text); }
  catch (e) {
    const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    ($("#dlg").open ? $("#dlg") : document.body).appendChild(ta); ta.select();
    try { document.execCommand("copy"); } catch (e2) { /* egal */ }
    ta.remove();
  }
  toast(msg || "Kopiert");
};
window.srOpen = (pool, path) => { $("#dlg").close(); state.dup = { pool, path, mode: "direct" }; switchTab("dup"); };
