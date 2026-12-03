"use strict";
// RAIDPool – Plattentest (neue Platten vor dem Einsatz prüfen) und SMART-Verlauf

const dt = { trend: {}, open: new Set() };
window.diskExtra = (d) => {
  if (d.network || d.raid) return "";
  const t = state.disktest && state.disktest.running[d.path];
  const used = d.system || d.raid_member || d.partitions.some((p) => p.pool || p.mountpoint);
  const hist = ((state.disktest && state.disktest.history) || []).filter((h) => h.serial && h.serial === d.serial);
  let test = "";
  if (t && t.running) {
    test = `<div class="small" style="margin-top:8px"><div class="row spread"><span><b>Plattentest läuft</b> · ${esc(t.phase)} · ${Number(t.percent || 0).toFixed(1).replace(".", ",")} %
        ${t.errors ? ` · <span style="color:var(--bad)">${t.errors} Fehler</span>` : ""}</span>
      <button class="btn" style="padding:2px 8px;font-size:12px" onclick='act(()=>api("disktest/cancel",{device:${js(d.path)}}),"Test wird abgebrochen")'>Abbrechen</button></div>
      <div class="progress"><div style="width:${t.percent || 0}%"></div></div></div>`;
  } else if (!used) {
    const last = hist[0] || (t && !t.running ? t : null);
    test = `<div class="row spread small" style="margin-top:8px"><span>🧪 Plattentest ${last ? `– zuletzt ${fmtTime(last.finished)}: ${last.result === "ok" ? '<span class="badge ok">bestanden</span>' : `<span class="badge bad">${esc(last.result || "")}</span>`}` : '<span class="muted">– neue Platte vor dem Einsatz prüfen</span>'}</span>
      <button class="btn" style="padding:2px 8px;font-size:12px" onclick='diskTestDialog(${js(d.path)})'>Testen …</button></div>`;
  }
  const key = d.serial || d.path;
  return test + `<details class="small" ${dt.open.has(key) ? "open" : ""} ontoggle='trendToggle(${js(key)}, this.open)'><summary class="muted">SMART-Verlauf</summary><div id="tr-${esc(key.replace(/[^\w-]/g, "_"))}">${dt.trend[key] ? trendHtml(dt.trend[key]) : '<span class="muted">lädt …</span>'}</div></details>`;
};

window.trendToggle = (key, open) => { if (open) { dt.open.add(key); if (!dt.trend[key]) loadTrend(key); } else dt.open.delete(key); };
window.loadTrend = async (key) => {
  try { dt.trend[key] = await api("smart/trend?serial=" + encodeURIComponent(key)); } catch (e) { return; }
  const el = document.getElementById("tr-" + key.replace(/[^\w-]/g, "_"));
  if (el) el.innerHTML = trendHtml(dt.trend[key]);
};
function spark(points, k, color) {
  const v = points.map((p) => p[k]).filter((x) => x != null);
  if (v.length < 2) return "";
  const min = Math.min(...v); const max = Math.max(...v); const w = 160; const h = 28;
  const xs = (i) => (i / (v.length - 1)) * w; const ys = (x) => h - 2 - ((x - min) / (max - min || 1)) * (h - 4);
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${color}" stroke-width="1.5" points="${v.map((x, i) => `${xs(i).toFixed(1)},${ys(x).toFixed(1)}`).join(" ")}"/></svg>`;
}
function trendHtml(tr) {
  const p = tr.points;
  if (!p.length) return '<div class="muted">Noch keine Werte – sie werden ab jetzt regelmäßig aufgezeichnet.</div>';
  const first = p[0]; const last = p[p.length - 1];
  const fv = (k) => { const x = p.find((q) => q[k] != null); return x ? x[k] : null; };
  const lv = (k) => { for (let i = p.length - 1; i >= 0; i--) if (p[i][k] != null) return p[i][k]; return null; };
  const rows = Object.entries(tr.labels).filter(([k]) => lv(k) != null).map(([k, label]) => {
    const a = fv(k); const z = lv(k); const up = z > a;
    return `<tr><td>${esc(label)}</td><td class="num">${fmtNum(a)}</td><td class="num" style="color:${up && k !== "wear" ? "var(--bad)" : "inherit"}">${fmtNum(z)}${up ? " ↑" : ""}</td><td>${spark(p, k, up ? "var(--bad)" : "var(--accent)")}</td></tr>`;
  }).join("");
  return `<div class="muted" style="margin:4px 0">${p.length} Messpunkte seit ${fmtTime(first.t)}</div>
    <div class="table-wrap"><table class="small"><tr><th>Wert</th><th class="num">Anfang</th><th class="num">Jetzt</th><th>Verlauf</th></tr>
    ${last.temp != null ? `<tr><td>Temperatur (°C)</td><td class="num">${first.temp ?? "–"}</td><td class="num">${last.temp}</td><td>${spark(p, "temp", "var(--accent)")}</td></tr>` : ""}
    ${rows}</table></div>`;
}

window.diskTestDialog = async (device) => {
  let h;
  try { h = await api("disktest/hint?device=" + encodeURIComponent(device)); } catch (e) { toast(e.message); return; }
  const d = state.disks.find((x) => x.path === device);
  $("#dlg-body").innerHTML = `<h2>Platte testen: ${esc(d.model || d.name)}</h2>
    <p class="small">Ein gründlicher Test vor dem Einsatz findet Montagefehler und Frühausfälle, bevor Daten auf der Platte liegen.
      Nach dem Oberflächentest läuft automatisch der SMART-Langtest. Das Ergebnis kommt als Meldung in Home Assistant.</p>
    <label class="row"><input type="radio" name="dtm" value="read" checked> <span><b>Nur lesen</b> – Daten bleiben erhalten · ca. ${String(h.read_h).replace(".", ",")} Stunden</span></label>
    <label class="row"><input type="radio" name="dtm" value="write"> <span><b>Gründlich (schreiben und lesen)</b> – <b style="color:var(--bad)">löscht alles auf der Platte</b> · ca. ${String(h.write_h).replace(".", ",")} Stunden</span></label>
    <div class="field" id="dt-conf" hidden><label>Zur Bestätigung die Seriennummer eingeben: <span class="mono">${esc(h.serial)}</span></label><input type="text" id="dt-serial" autocomplete="off"></div>
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" onclick="$('#dlg').close()">Abbrechen</button>
      <button type="button" class="btn primary" id="dt-go">Test starten</button></div>`;
  document.querySelectorAll('input[name="dtm"]').forEach((r) => (r.onchange = () => { $("#dt-conf").hidden = r.value !== "write" || !r.checked; }));
  $("#dt-go").onclick = () => {
    const mode = document.querySelector('input[name="dtm"]:checked').value;
    $("#dlg").close();
    act(() => api("disktest/start", { device, mode, confirm: mode === "write" ? $("#dt-serial").value : "" }), "Plattentest gestartet");
  };
  $("#dlg").showModal();
};
