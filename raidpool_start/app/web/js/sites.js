// Webseiten im Fenster: eigene Seiten im Heimnetz, Downloads und der Bildschirm von Maschinen
import { $, esc, ic, rb, chip, empty, busy, set, change, ha, app, base, q, ask, toast, C, LS } from "./core.js";
import { open, view, act, tools, sub, embed, win, put, seam, trail, quiet } from "./shell.js";
import { facts, cards } from "./server.js";
import { mount, board, dashboards } from "./dash.js";

/** Domain der eigenen Seiten. Auf einem Laptop mit RAIDPool OS läuft die Startseite unter localhost, dann zählt die Adresse von Home Assistant. */
const parent = () => { let h = location.hostname; if (h === "localhost") try { const u = new URL(ha.me.ha); h = u.protocol === "https:" ? u.hostname : ""; } catch { h = ""; } return h.split(".").slice(1).join("."); }, sites = () => set.sites || {};
const save = (k, u) => change({ sites: { ...sites(), [k]: u } });
/** Fragt den Server, ob die Seite antwortet und sich einbetten lässt. */
const probe = (u) => fetch("/x/frame?" + q({ u })).then((r) => (r.ok ? r.json() : {}), () => ({}));
/** Adresse einer eigenen Seite: gemerkt, sonst nach Namen unter derselben Domain gesucht. */
export const find = async (key, names = []) => { if (sites()[key]) return sites()[key]; const p = parent(); if ((location.protocol !== "https:" && location.hostname !== "localhost") || !p.includes(".")) return ""; for (const n of new Set(names.map((x) => x.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-|-$/g, "")).filter(Boolean))) { const u = `https://${n}.${p}/`; if ((await probe(u)).ok) return u; } return ""; };
const tab = (u) => `<a class="rb" style="--s:40px" target="_blank" rel="noopener" href="${esc(u)}" title="In eigenem Tab öffnen" aria-label="In eigenem Tab öffnen">${ic("open-in-new", 20)}</a>`;
const alone = (b, u, n, why) => { b.innerHTML = empty("open-in-new", n, why, `<a class="chip big" style="background:${C.bl};color:#15161a" target="_blank" rel="noopener" href="${esc(u)}">${ic("open-in-new", 20)}<span>Öffnen</span></a>`); };
/** Zeigt eine Seite im Fenster. Geht das nicht, sagt sie warum und bietet einen Tab an. */
export const page = async (b, u, n, live, extra = "", at = "") => { b.innerHTML = busy();
  if (location.protocol === "https:" && !/^https:/i.test(u)) return alone(b, u, n, "Diese Seite hat noch keine sichere Adresse (https). Browser zeigen sie deshalb nur in einem eigenen Tab.");
  const p = await probe(u); if (!live()) return; if (p.ok && p.frame === false) return alone(b, u, n, location.hostname === "localhost" ? "Diese Seite öffnet sich in einem eigenen Browserfenster." : "Diese Seite erlaubt es nicht, in einem Fenster angezeigt zu werden.");
  const to = at ? new URL(at, u).href : u, f = embed(b, to + (extra ? (to.includes("?") ? "&" : "?") + extra : "")); f.classList.add(extra ? "clear" : "web"); };
const address = async (key, n, hint = "") => { const v = await ask({ t: `Webseite von ${n}`, s: "Adresse, unter der du sie im Browser öffnest. Mit https erscheint sie direkt im Fenster.", input: sites()[key] || hint, ok: "Speichern" }); if (v == null) return null; const u = v.trim() && !/^https?:\/\//i.test(v.trim()) ? "https://" + v.trim() : v.trim(); if (u) try { new URL(u); } catch { toast("Das ist keine gültige Adresse", true); return null; } save(key, u); return u; };

// ---------- Bildschirm einer Maschine: ihre Webseite oder die Konsole
const key = (g) => "vm:" + g.vmid, WEB = /umbrel|zima|casa|unraid|truenas|openmediavault|portainer|pi-?hole|adguard|nextcloud|jellyfin|plex|ollama|webui/i;
const CON = "html,body{background:#000!important}#bar{background:transparent!important;position:absolute!important;right:10px;top:8px;z-index:4;height:auto!important;padding:0!important;opacity:.25;transition:opacity .2s}#bar:hover,#bar:focus-within{opacity:1}#bar b,#bar .sp{display:none!important}#screen{top:0!important}#menu{top:46px!important}";
const shell = (d) => { if (!d?.head) return; const s = d.createElement("style"); s.textContent = CON; d.head.append(s); };
const consoleOf = (g) => { const pr = ["rdp", "vnc"].filter((p) => g.remote?.[p]).sort((a, b) => (b === g.remote.default) - (a === g.remote.default))[0]; return pr ? "remote.html?" + q({ ref: g.key, proto: pr, title: g.name }) : g.type === "lxc" ? "term.html?" + q({ type: "lxc", vmid: g.vmid, node: g.node, kind: "term", title: g.name }) : "console.html?" + q({ type: g.type, vmid: g.vmid, node: g.node, kind: "vnc", title: g.name }); };
view("screen", { group: "machines", n: "Maschine", i: "monitor", c: C.he, open: async (b, arg, live) => { const g = facts.guests.find((x) => x.key === arg?.k); if (!g) { open("machines"); return; }
  b.innerHTML = busy(); sub(g.name, "screen"); const u = g.is_ha ? "ha" : await find(key(g), WEB.test(g.name) ? [g.name, g.name.replace(/os$/i, "")] : []); if (!live()) return; const web = arg.m ? arg.m === "web" : !!u;
  tools(`${rb("arrow-left", { a: { a: "back", to: "machines" }, t: "Alle Maschinen" })}<span class="chs tb">${chip("Webseite", { i: "web", on: web ? C.he : "", a: { a: "scr", k: g.key, m: "web" } })}${chip("Konsole", { i: "console", on: web ? "" : C.he, a: { a: "scr", k: g.key, m: "con" } })}</span>${web && u && !g.is_ha ? tab(u) : ""}${g.is_ha ? "" : rb("link-variant", { a: { a: "scraddr", k: g.key }, t: "Adresse der Webseite" })}${rb("cog", { a: { a: "pvx", h: "guest/" + g.key }, t: "Verwalten" })}`, "screen");
  if (!web) { const r = await base(app.proxmox); if (live()) embed(b, r + consoleOf(g), shell); return; }
  if (g.is_ha) { await dashboards().catch(() => {}); if (!live()) return; b.innerHTML = '<div class="dpage"></div>'; mount($(".dpage", b)).go(board()); return; }
  if (!u) { b.innerHTML = empty("web-plus", `${g.name} hat noch keine Webseite`, "Stellt die Maschine eine Oberfläche im Browser bereit? Dann trag ihre Adresse ein.", chip("Adresse eintragen", { i: "link-variant", a: { a: "scraddr", k: g.key } })); return; }
  return page(b, u, g.name, live); } });

// ---------- Downloads: JDownloader und Siteloader mit allen Bereichen in einem Fenster
const slug = (x) => app.all.find((a) => x.test(a.slug + " " + a.name)), jd = () => slug(/jdownloader/i), sl = () => slug(/siteloader/i);
const LOAD = [["overview", "Übersicht", "view-dashboard-outline"], ["creators", "Profile", "account-multiple"], ["media", "Medien", "image-multiple"], ["jobs", "Downloads", "tray-arrow-down"], ["import", "Import", "import"], ["settings", "Einstellungen", "cog"]];
let dl = ""; const D = () => $("#sx", win("downloads"));
const press = (k) => { const d = $("#sx iframe.sl", win("downloads"))?.contentDocument, b = d?.readyState === "complete" && d.querySelector(`header [data-tab="${k}"]`); if (!b) return false; b.click(); return true; };
const dnav = () => put($("#fs", win("downloads")), [...(jd() || sites().jd ? [["jd", "JDownloader", "download-circle"], ...(jd() ? [["old", "Klassische Ansicht", "monitor"]] : [])] : []), ...(sl() ? [null, ...LOAD] : [])].map((x) => (x ? `<button class="li ${x[0] === dl ? "on" : ""}" data-a="dlp" data-k="${x[0]}">${ic(x[2], 20, x[0] === dl ? "var(--ink)" : C.cy)}<span>${x[1]}</span></button>` : '<p class="yr">Siteloader</p>')).join(""));
const dgo = async (k, live = () => !!D()) => { const was = dl; if (was && was !== k && D()?.firstChild) trail("downloads", () => dgo(was)); dl = k; LS.set("dl", k); dnav(); const b = D(), L = LOAD.find((x) => x[0] === k), me = () => live() && dl === k; tools("", "downloads"); sub(L ? "Siteloader: " + L[1] : "JDownloader", "downloads");
  if (L && press(k)) return; b.innerHTML = busy(); const a = L ? sl() : jd();
  if (k === "jd") { const u = await find("jd", ["jdownloader", "jd", "downloads"]); if (!me()) return; tools(`${u ? tab(u) : ""}${rb("link-variant", { a: { a: "jda" }, t: "Adresse ändern" })}`, "downloads"); if (u) { const card = a?.slug ? (await fetch("/x/karte-fuer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug: a.slug }) }).then((r) => r.json()).catch(() => ({}))).karte : ""; if (!me()) return; return page(b, u, "JDownloader", me, q({ karte: card, rahmenlos: 1, design: set.design, alpha: set.alpha }), card ? "von-start" : ""); } return dgo("old", live); }
  if (!a) return void (b.innerHTML = empty("download-off", "Diese App ist nicht installiert", "")); if (a.state !== "started") return open("apps", null, { slug: a.slug, off: 1 });
  const r = await base(a.slug).catch(() => null); if (!me()) return; if (!r) return void (b.innerHTML = empty("application-outline", "Keine Oberfläche gefunden", "")); embed(b, r + (L ? "#" + k : ""), L ? (d) => { seam(d); cards(d); quiet(d.defaultView, "downloads", (x) => { if (x === dl) return true; const p = LOAD.find((y) => y[0] === x); if (!p) return false; const was = dl; trail("downloads", () => dgo(was)); dl = x; LS.set("dl", x); dnav(); sub("Siteloader: " + p[1], "downloads"); return true; }); } : null).classList.add(L ? "sl" : "jd"); };
view("downloads", { n: "Downloads", i: "download", c: C.te, g: ["#57d6f0", "#1487a8"], open: async (b, arg, live) => { b.innerHTML = busy(); tools("", "downloads"); while (!app.done) { await new Promise((r) => setTimeout(r, 200)); if (!live()) return; }
  if (!jd() && !sl() && !sites().jd) { b.innerHTML = empty("download-off", "Noch nichts zum Herunterladen eingerichtet", "Installiere zum Beispiel JDownloader.", chip("Zum Marktplatz", { i: "view-grid-plus", a: { go: "market" } })); return; }
  dl = ""; b.innerHTML = '<nav id="fs" class="nav" data-t="Downloads"></nav><section id="sx"></section>'; const l = LS.get("dl", ""), ok = (k) => (LOAD.some((x) => x[0] === k) ? sl() : ["jd", "old"].includes(k) && (jd() || sites().jd)); await dgo(ok(arg?.m) ? arg.m : ok(l) ? l : jd() || sites().jd ? "jd" : "overview", live); } });

act({ scr: (e) => open("screen", null, { k: e.dataset.k, m: e.dataset.m }), scraddr: async (e) => { const g = facts.guests.find((x) => x.key === e.dataset.k), v = await address(key(g), g.name, g.ips?.[0] ? "http://" + g.ips[0] : ""); if (v != null) open("screen", null, { k: g.key, m: v ? "web" : "con" }); },
  dlp: (e) => dgo(e.dataset.k), jda: async () => { if ((await address("jd", "JDownloader")) != null) dgo("jd"); }, siteset: async (e) => { if ((await address("app:" + e.dataset.slug, e.dataset.n)) != null) open("apps", null, { slug: e.dataset.slug }); } });
