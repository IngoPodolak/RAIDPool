// Webseiten im Fenster: Google-Suche, eigene Seiten im Heimnetz, Downloads und der Bildschirm von Maschinen
import { $, esc, ic, rb, chip, empty, busy, set, change, ha, app, base, q, ask, toast, C, LS } from "./core.js";
import { open, view, act, tools, sub, embed, win } from "./shell.js";
import { facts } from "./server.js";
import { mount, board, dashboards } from "./dash.js";

const parent = () => location.hostname.split(".").slice(1).join("."), sites = () => set.sites || {};
const save = (k, u) => change({ sites: { ...sites(), [k]: u } });
/** Fragt den Server, ob die Seite antwortet und sich einbetten lässt. */
const probe = (u) => fetch("/x/frame?" + q({ u })).then((r) => (r.ok ? r.json() : {}), () => ({}));
/** Adresse einer eigenen Seite: gemerkt, sonst nach Namen unter derselben Domain gesucht. */
export const find = async (key, names = []) => { if (sites()[key]) return sites()[key]; const p = parent(); if (location.protocol !== "https:" || !p.includes(".")) return ""; for (const n of new Set(names.map((x) => x.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-|-$/g, "")).filter(Boolean))) { const u = `https://${n}.${p}/`; if ((await probe(u)).ok) return u; } return ""; };
const tab = (u) => `<a class="rb" style="--s:40px" target="_blank" rel="noopener" href="${esc(u)}" title="In eigenem Tab öffnen" aria-label="In eigenem Tab öffnen">${ic("open-in-new", 20)}</a>`;
const alone = (b, u, n, why) => { b.innerHTML = empty("open-in-new", n, why, `<a class="chip big" style="background:${C.bl};color:#15161a" target="_blank" rel="noopener" href="${esc(u)}">${ic("open-in-new", 20)}<span>Öffnen</span></a>`); };
/** Zeigt eine Seite im Fenster. Geht das nicht, sagt sie warum und bietet einen Tab an. */
export const page = async (b, u, n, live, extra = "") => { b.innerHTML = busy();
  if (location.protocol === "https:" && !/^https:/i.test(u)) return alone(b, u, n, "Diese Seite hat noch keine sichere Adresse (https). Browser zeigen sie deshalb nur in einem eigenen Tab.");
  const p = await probe(u); if (!live()) return; if (p.ok && p.frame === false) return alone(b, u, n, "Diese Seite erlaubt es nicht, in einem Fenster angezeigt zu werden.");
  const f = embed(b, u + (extra ? (u.includes("?") ? "&" : "?") + extra : "")); f.classList.add("web"); };
const address = async (key, n, hint = "") => { const v = await ask({ t: `Webseite von ${n}`, s: "Adresse, unter der du sie im Browser öffnest. Mit https erscheint sie direkt im Fenster.", input: sites()[key] || hint, ok: "Speichern" }); if (v == null) return null; const u = v.trim() && !/^https?:\/\//i.test(v.trim()) ? "https://" + v.trim() : v.trim(); if (u) try { new URL(u); } catch { toast("Das ist keine gültige Adresse", true); return null; } save(key, u); return u; };

// ---------- Google und andere Seiten
export const google = (t) => "https://www.google.com/search?q=" + encodeURIComponent(t);
view("web", { n: "Google", i: "google", c: C.bl, g: ["#6aa8ff", "#2f6fe0"], open: (b, arg) => { const t = arg?.q || LS.get("gq", ""); if (!t) { tools("", "web"); b.innerHTML = empty("magnify", "Wonach suchst du?", "Tippe oben in die Suche."); return; } LS.set("gq", t); sub(t, "web"); tools(tab(google(t)), "web"); embed(b, "https://www.google.com/search?igu=1&hl=" + (navigator.language || "de").slice(0, 2) + "&q=" + encodeURIComponent(t)).classList.add("web"); } });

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

// ---------- Downloads: die Seite von JDownloader, sonst seine klassische Oberfläche
const jd = () => app.all.find((a) => /jdownloader/i.test(a.slug + a.name));
view("downloads", { n: "Downloads", i: "download", c: C.te, g: ["#57d6f0", "#1487a8"], s: "JDownloader", open: async (b, arg, live) => { b.innerHTML = busy(); tools("", "downloads"); if (!app.done) await new Promise((r) => (function w() { app.done ? r() : setTimeout(w, 200); })()); const a = jd(); if (!live()) return;
  const u = await find("jd", ["jdownloader", "jd", "downloads"]); if (!live()) return; if (!a && !u) { b.innerHTML = empty("download-off", "JDownloader ist nicht eingerichtet", "", chip("Zum Marktplatz", { i: "view-grid-plus", a: { go: "market" } })); return; }
  const old = arg?.m === "old" || !u; tools(`${a && u ? `<span class="chs tb">${chip("Übersicht", { on: old ? "" : C.te, a: { a: "jdm", m: "" } })}${chip("Klassisch", { on: old ? C.te : "", a: { a: "jdm", m: "old" } })}</span>` : ""}${!old ? tab(u) : ""}${rb("link-variant", { a: { a: "jda" }, t: "Adresse ändern" })}`, "downloads");
  if (!old) return page(b, u, "JDownloader", live, q({ rahmenlos: 1, design: set.design, alpha: set.alpha })); if (a.state !== "started") return open("apps", null, { slug: a.slug }); const r = await base(a.slug); if (live()) r ? embed(b, r) : (b.innerHTML = empty("application-outline", "Keine Oberfläche gefunden", "")); } });

act({ scr: (e) => open("screen", null, { k: e.dataset.k, m: e.dataset.m }), scraddr: async (e) => { const g = facts.guests.find((x) => x.key === e.dataset.k), v = await address(key(g), g.name, g.ips?.[0] ? "http://" + g.ips[0] : ""); if (v != null) open("screen", null, { k: g.key, m: v ? "web" : "con" }); },
  jdm: (e) => open("downloads", null, { m: e.dataset.m }), jda: async () => { if ((await address("jd", "JDownloader")) != null) open("downloads", null, {}); }, siteset: async (e) => { if ((await address("app:" + e.dataset.slug, e.dataset.n)) != null) open("apps", null, { slug: e.dataset.slug }); } });
