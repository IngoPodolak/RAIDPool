// Startseite, Leiste unten und Suche
import { $, $$, esc, ic, rb, tile, chip, sep, ring, set, change, ha, app, bus, rp, pvm, q, num, size, C, LS, supApps, debounce, connect, check } from "./core.js";
import { open, close, now, view, VIEWS, act, put, run, sub } from "./shell.js";
import { openFile, thumbOf } from "./files.js";
import { facts } from "./server.js";
import { drawer } from "./drawer.js";

// ---------- Uhr, Datum, Hinweise
const tick = () => { const d = new Date(), t = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }), h = d.getHours(); if ($("#clock").textContent !== t) $("#clock").textContent = t; $("#date").textContent = d.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" }); const n = (ha.user?.name || LS.get("name", "")).split(" ")[0]; $("#hello").textContent = `${h < 5 ? "Gute Nacht" : h < 11 ? "Guten Morgen" : h < 18 ? "Hallo" : "Guten Abend"}${n ? ", " + n : ""}`; };
setInterval(tick, 1000);
const WX = { "clear-night": ["weather-night", "Klar"], cloudy: ["weather-cloudy", "Bewölkt"], fog: ["weather-fog", "Nebel"], hail: ["weather-hail", "Hagel"], lightning: ["weather-lightning", "Gewitter"], "lightning-rainy": ["weather-lightning-rainy", "Gewitter"], partlycloudy: ["weather-partly-cloudy", "Leicht bewölkt"], pouring: ["weather-pouring", "Starkregen"], rainy: ["weather-rainy", "Regen"], snowy: ["weather-snowy", "Schnee"], "snowy-rainy": ["weather-snowy-rainy", "Schneeregen"], sunny: ["weather-sunny", "Sonnig"], windy: ["weather-windy", "Windig"], "windy-variant": ["weather-windy", "Windig"], exceptional: ["alert-circle-outline", "Unwetter"] };
const of = (d) => Object.values(ha.states).filter((x) => x.id.startsWith(d + ".") && !ha.ents[x.id]?.hb);
export const CHIPS = { ok: "Zustand des Servers", pool: "Füllstand der Pools", windows: "Offene Fenster", lights: "Lichter an", weather: "Wetter", updates: "Updates" };
const chips = () => { const o = [], P = facts.pools;
  if (!ha.me.in) return o;
  for (const k of set.chips) {
    if (k === "ok" && P) { const bad = P.filter((p) => p.degraded || p.error || p.members.some((m) => ["warnung", "fehler"].includes(m.smart_state))); o.push(bad.length ? chip(`${bad[0].name}: bitte prüfen`, { i: "alert-circle", ic: C.re, a: { go: "storage" } }) : chip("Alles in Ordnung", { i: "check-circle", ic: C.gr, a: { go: "storage" } })); }
    if (k === "pool" && P) for (const p of P.slice(0, 2)) if (p.space.total) o.push(chip(`${p.name} ${num(100 - (100 * p.space.free) / p.space.total)} %`, { i: "harddisk", a: { go: "storage" } }));
    if (k === "windows") { const n = of("binary_sensor").filter((x) => x.s === "on" && ["window", "door", "garage_door"].includes(x.a.device_class)).length; if (n) o.push(chip(n === 1 ? "1 Fenster oder Tür offen" : `${n} Fenster und Türen offen`, { i: "window-open-variant", ic: C.or, a: { go: "house" } })); }
    if (k === "lights") { const n = of("light").filter((x) => x.s === "on" && !x.a.entity_id).length; if (n) o.push(chip(n === 1 ? "1 Licht an" : `${n} Lichter an`, { i: "lightbulb", ic: C.or, a: { go: "house" } })); }
    if (k === "weather") { const w = of("weather")[0]; if (w && WX[w.s]) o.push(chip(`${num(w.a.temperature)}°, ${WX[w.s][1]}`, { i: WX[w.s][0], a: { go: "house" } })); }
    if (k === "updates") { const n = of("update").filter((x) => x.s === "on").length; if (n) o.push(chip(n === 1 ? "1 Update" : `${n} Updates`, { i: "update", ic: C.vi, a: { go: "market" } })); } }
  return o; };
const widgets = () => { if (set.home !== "widgets" || !ha.me.in) return ""; const p = facts.pools?.[0], n = facts.nodes?.[0], f = facts.photo;
  return `${p ? `<button class="w g" data-go="storage"><h4>${ic("harddisk", 19, C.te)}Speicher</h4><strong>${size(p.space.total - p.space.free)} <small>von ${size(p.space.total)}</small></strong><div class="bar"><i style="width:${100 - (100 * p.space.free) / (p.space.total || 1)}%;background:${C.te}"></i></div></button>` : ""}
  ${n ? `<button class="w g" data-go="load"><h4>${ic("chart-donut", 19, C.gr)}Auslastung</h4><div class="rings">${ring(n.cpu * 100, C.bl, num(n.cpu * 100) + " %", "CPU")}${ring((100 * n.mem) / n.maxmem, C.vi, num((100 * n.mem) / n.maxmem) + " %", "RAM")}${n.temp ? ring(n.temp, C.or, num(n.temp) + "°", "Temp.") : ""}</div></button>` : ""}
  ${f ? `<button class="w ph" data-go="photos"><img src="${esc(f.src)}" alt=""><h4>${esc(f.t)}</h4></button>` : ""}`; };
const home = () => { if (!$("#home")) return; tick(); put($("#chips"), chips().join("")); put($("#widgets"), widgets()); document.body.classList.toggle("wid", set.home === "widgets");
  const off = ha.net === false; document.body.classList.toggle("off", off);
  put($("#note"), off ? `<div class="g note">${ic("cloud-off-outline", 22, C.or)}<span><b>Offline</b> Dein Server ist gerade nicht erreichbar. Die Seite verbindet sich von selbst wieder.</span></div>` : ha.net && !ha.me.in ? (ha.me.ready ? `<button class="chip big" data-a="login" style="background:${C.bl};color:#15161a">${ic("login", 20)}<span>Mit Home Assistant anmelden</span></button>` : `<div class="g note">${ic("cog", 22, C.or)}<span>Bitte zuerst in der Konfiguration der App „public_url“ und „ha_url“ eintragen.</span></div>`) : "");
  const bad = location.hash.startsWith("#anmeldung"); if (bad) { put($("#note"), $("#note").innerHTML + `<p class="m">Die Anmeldung hat nicht geklappt. Bitte noch einmal versuchen.</p>`); }
  $("#net").innerHTML = off ? ic("cloud-off-outline", 19, C.or) : ha.ok ? ic("home-assistant", 19, C.cy) : ic("dots-horizontal", 19); $("#net").title = off ? "Offline" : ha.ok ? "Verbunden" : "Nicht verbunden"; };
for (const e of ["states", "net", "set", "facts", "ready"]) bus.addEventListener(e, home);

// ---------- Leiste: vergrößert sich unter dem Mauszeiger
export const DOCK = { files: ["folder", "Dateien", "#5aa2ff", "#2f6fe0"], photos: ["image-multiple", "Fotos", "#ff9d6c", "#e8517f"], media: ["play-circle", "Medien", "#ffcf5a", "#e58a12"], house: ["home-assistant", "Zuhause", "#4fc6f7", "#1487c9"], storage: ["harddisk", "Speicher", "#38d6c4", "#128c8e"], machines: ["monitor", "Maschinen", "#ff9a4a", "#c95f10"], apps: ["apps", "Apps", "#8fd35f", "#4d9130"], market: ["view-grid-plus", "Marktplatz", "#a98bff", "#6549d1"], load: ["chart-donut", "Auslastung", "#5fd08a", "#23865a"], rewind: ["history", "Rückblick", "#ff7eb0", "#c23a8c"] };
const one = (id, d) => `<button class="di ${id === (now() || "home") ? "act" : ""}" data-go="${id}" aria-label="${esc(d[1])}" style="--a:${d[2]};--z:${d[3]}"><i>${ic(d[0], 28)}</i><em>${esc(d[1])}</em></button>`;
const dock = () => put($("#dock"), one("home", ["home", "Start", "#8a90a0", "#555b6a"]) + "<hr>" + set.dock.filter((x) => DOCK[x]).map((x) => one(x, DOCK[x])).join("") + "<hr>" + one("settings", ["cog", "Einstellungen", "#6b7383", "#3c4250"]));
bus.addEventListener("set", dock);
const D = $("#dock"); if (matchMedia("(hover:hover)").matches) { D.addEventListener("pointermove", (e) => { if (document.documentElement.classList.contains("still")) return; for (const x of $$(".di", D)) { const r = x.getBoundingClientRect(), d = Math.abs(e.clientX - (r.left + r.width / 2)); x.style.setProperty("--m", Math.max(0, 1 - d / 130).toFixed(3)); } }); D.addEventListener("pointerleave", () => $$(".di", D).forEach((x) => x.style.setProperty("--m", 0))); }

// ---------- Suche: das Suchfeld bleibt stehen, die Treffer wachsen darunter heraus
const inp = $("#q"), res = $("#res"); let ctrl, pick = 0, hits = {}, turn = 0;
const google = (t) => "https://www.google.com/search?q=" + encodeURIComponent(t);
const isUrl = (t) => /^https?:\/\/\S+$/i.test(t) || /^([a-z0-9-]+\.)+[a-z]{2,}(:\d+)?(\/\S*)?$/i.test(t);
const SETS = [["Design", "palette"], ["Hintergrund", "image-outline"], ["Leiste", "dock-bottom"], ["Suche", "magnify"], ["Konto und Abmelden", "account-circle"]];
export const search = (on) => { const b = document.body; if (on === b.classList.contains("find")) return; b.classList.toggle("find", on); if (on) { inp.focus(); inp.select(); draw(); } inp.setAttribute("aria-expanded", on); if (!on) { inp.blur(); inp.value = ""; hits = {}; res.innerHTML = ""; res._h = ""; } };
const row = (o) => `<a role="option" tabindex="-1" class="rw" ${o.href ? `href="${esc(o.href)}"` : `href="#" ${Object.entries(o.a).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" ")}`}>${o.img ? `<img src="${esc(o.img)}" alt="" loading="lazy">` : ic(o.i, 20, o.c || "currentColor")}<span>${o.h || esc(o.n)}${o.s ? `<small>${esc(o.s)}</small>` : ""}</span>${ic("keyboard-return", 18)}</a>`;
const draw = () => { const t = inp.value.trim(), l = t.toLowerCase(), H = []; if (!t) { put(res, sep("star", "Schnell öffnen") + `<div class="two">${Object.entries(DOCK).map(([k, d]) => row({ i: d[0], c: d[2], n: d[1], a: { go: k } })).join("")}</div>`); pick = -1; return; }
  const w = isUrl(t) ? [row({ i: "web", n: t, s: "Adresse öffnen", href: /^https?:/i.test(t) ? t : "https://" + t })] : []; w.push(row({ i: "magnify", n: t, s: "Mit Google suchen", href: google(t) }));
  for (const g of (hits.g || []).filter((x) => x.toLowerCase() !== l).slice(0, 4)) w.push(row({ i: "magnify", href: google(g), h: g.toLowerCase().startsWith(l) ? `${esc(g.slice(0, t.length))}<b>${esc(g.slice(t.length))}</b>` : esc(g) }));
  const V = Object.entries(DOCK).filter(([, d]) => d[1].toLowerCase().includes(l)).map(([k, d]) => row({ i: d[0], c: d[2], n: d[1], a: { go: k } }));
  const Ap = app.all.filter((a) => a.name.toLowerCase().includes(l) && a.state === "started").slice(0, 4).map((a) => row({ img: `/api/hassio/addons/${a.slug}/icon`, n: a.name, s: "App", a: { a: "app", slug: a.slug } }));
  const S = SETS.filter((x) => x[0].toLowerCase().includes(l)).map((x) => row({ i: x[1], n: x[0], s: "Einstellungen", a: { go: "settings" } }));
  const E = l.length < 2 ? [] : Object.values(ha.states).filter((x) => /^(light|switch|cover|climate|media_player|vacuum|lock|scene|script|fan)\./.test(x.id) && !ha.ents[x.id]?.hb && (x.a.friendly_name || "").toLowerCase().includes(l)).slice(0, 4).map((x) => row({ i: "home-outline", c: C.cy, n: x.a.friendly_name, s: x.s === "on" ? "An" : x.s === "off" ? "Aus" : "", a: { a: "entity", id: x.id } }));
  H.push(sep("web", "Google") + w.join("")); if (V.length + Ap.length + S.length) H.push(sep("apps", "Apps") + `<div class="two">${[...V, ...Ap, ...S].slice(0, 6).join("")}</div>`); if (E.length) H.push(sep("home-outline", "Zuhause") + `<div class="two">${E.join("")}</div>`);
  if (hits.f?.length) H.push(sep("folder", "Auf dem Server") + `<div class="two">${hits.f.slice(0, 8).map((x, i) => { const p = x.rel.split("/"); return row({ img: ["image", "video"].includes(x.kind) ? thumbOf(x.root, { name: p.at(-1), kind: x.kind }, p.slice(0, -1).join("/")) : "", i: x.kind === "folder" ? "folder" : "file-document-outline", c: C.bl, n: p.at(-1), s: x.excerpt || p.slice(0, -1).join(" › "), a: { a: "hit", n: i } }); }).join("")}</div>`);
  put(res, H.join("")); mark(); };
const opts = () => $$(".rw", res); const mark = () => opts().forEach((x, i) => { x.classList.toggle("pk", i === pick); x.setAttribute("aria-selected", i === pick); });
const kinds = (n) => (/\.(jpe?g|png|webp|gif|heic|avif)$/i.test(n) ? "image" : /\.(mp4|mkv|mov|webm|avi|m4v)$/i.test(n) ? "video" : "file");
const fetchG = debounce(async (t, n) => { if (!set.google || !ha.me.in || isUrl(t)) return; try { const r = await fetch("/x/suggest?" + q({ q: t })); if (r.ok && n === turn) { hits.g = await r.json(); draw(); } } catch { /* offline */ } }, 120);
const fetchF = debounce(async (t, n) => { if (!app.raidpool || t.length < 3) return; try { ctrl?.abort(); ctrl = new AbortController(); const r = await rp("app/search?" + q({ q: t, limit: 30 }), null, { signal: ctrl.signal }), no = set.skip.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean); if (n !== turn) return; hits.f = r.items.filter((x) => !x.rel.toLowerCase().split("/").some((y) => no.includes(y))).map((x) => ({ ...x, kind: kinds(x.rel) })); draw(); } catch { /* abgebrochen */ } }, 320);
inp.addEventListener("input", () => { const t = inp.value.trim(); pick = 0; turn++; hits = { f: hits.f }; if (!t) hits = {}; draw(); if (t) { fetchG(t, turn); fetchF(t, turn); } });
inp.addEventListener("focus", () => search(true));
inp.addEventListener("keydown", (e) => { const o = opts(); if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); pick = (pick + (e.key === "ArrowDown" ? 1 : -1) + o.length) % o.length; mark(); o[pick]?.scrollIntoView({ block: "nearest" }); } if (e.key === "Enter" && o[pick]) { e.preventDefault(); o[pick].click(); } });
addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); search(!document.body.classList.contains("find")); } else if (e.key === "Escape" && !$("dialog[open]") && !$("#view.on")) { document.body.classList.contains("find") ? search(false) : close(); } else if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && !e.target.isContentEditable) { e.preventDefault(); search(true); } });
$("#veil").addEventListener("click", () => search(false));
act({ find: () => search(true), findoff: () => search(false), hit: (e) => { const x = hits.f[+e.dataset.n]; search(false); openFile(x.root, x.rel); }, entity: (e) => { search(false); open("house", null, { entity: e.dataset.id }); }, app: async (e) => { search(false); open("apps", null, { slug: e.dataset.slug }); },
  go: (e) => { search(false); const id = e.dataset.go; id === "home" ? (drawer(false), close()) : id === "house" && set.house === "side" && !e.closest(".chs.big") ? drawer() : id === now() && e.closest("#dock") ? close() : open(id, e); } });
addEventListener("offline", check); addEventListener("online", check);
const place = () => { const h = $("#home"); if (document.body.classList.contains("open") || document.body.classList.contains("side")) return; let y = $("#spot").offsetTop - h.scrollTop; $("#find").style.setProperty("--qy", y + "px"); };
new ResizeObserver(place).observe($("#home")); new ResizeObserver(place).observe($("#mid")); $("#home").addEventListener("scroll", place, { passive: true }); addEventListener("resize", place); bus.addEventListener("set", () => requestAnimationFrame(place));
export const start = () => { dock(); home(); check(); };
