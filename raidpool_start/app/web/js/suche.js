// Eine Suche für alles: Fotos nach Inhalt, Dokumente, Filme, Mails und Termine
import { esc, ic, sep, rp, q, size, day, C, app, here } from "./core.js";
import { act, open } from "./shell.js";
import { thumbOf, viewer, raw } from "./files.js";
import { mail } from "./mail.js";
import { findEvents } from "./cal.js";
let last = {}, ctrl;
/** Fragt alle Quellen gleichzeitig. put(Art, Treffer) kommt je Quelle einmal. */
export const hunt = (t, live, put) => { ctrl?.abort(); ctrl = new AbortController(); const s = { signal: ctrl.signal }, go = (k, p) => p.then((l) => { if (live() && l) { last[k] = l; put(k, l); } }, () => { /* Quelle fehlt oder abgebrochen */ }); last = {};
  if (app.raidpool) { const fm = (root, n) => rp("fm/search?" + q({ root, path: "", q: t, limit: n }), null, s).then((r) => r.results || []); go("p", fm("immich", 14).then((l) => l.slice(0, 14))); go("d", fm("paperless", 8).then((l) => l.filter((x) => !x.dir).slice(0, 6))); go("m", rp("plex/search?" + q({ q: t }), null, s).then((r) => r.groups.filter((g) => ["movie", "show", "episode"].includes(g.k)).flatMap((g) => g.items.slice(0, 5)).slice(0, 8))); }
  if (here.find) go("l", here.find(t, s));
  if (mail.on) go("e", fetch("/x/mail?" + q({ q: t, n: 5 }), s).then((r) => (r.ok ? r.json() : { list: [] })).then((j) => j.list)); go("c", findEvents(t)); };
const mark = (s) => esc(s).replace(/\[\[/g, "<b>").replace(/\]\]/g, "</b>");
/** Baut die Abschnitte der Trefferliste. */
export const found = (x, row, t) => { const H = [];
  if (x.l?.length) H.push(here.rows(x.l, row));
  if (x.p?.length) H.push(sep("image-multiple", "Fotos") + `<div class="sph">${x.p.map((y, i) => `<a role="option" tabindex="-1" class="rw" href="#" data-a="sfoto" data-i="${i}" aria-label="${esc(y.name)}"><img src="${esc(thumbOf("immich", y, "", 250))}" alt="" loading="lazy">${y.kind === "video" ? `<em>${ic("play", 18, "#fff")}</em>` : ""}</a>`).join("")}</div>`);
  if (x.d?.length) H.push(sep("file-document-outline", "Dokumente") + `<div class="two">${x.d.map((y, i) => row({ img: thumbOf("paperless", y, y.path.split("/").slice(0, -1).join("/")), i: "file-document-outline", c: C.gr, h: esc(y.label || y.name.replace(/\.pdf$/i, "")), s: (y.snippet || "").replace(/\[\[|\]\]/g, "").slice(0, 110) || (y.mtime ? day(y.mtime) : ""), a: { a: "sdoc", i } })).join("")}</div>`);
  if (x.m?.length) H.push(sep("movie-open-play", "Filme und Serien") + `<div class="two">${x.m.map((y) => row({ i: y.kind === "movie" ? "movie-open" : "television-classic", c: C.ye, n: y.t, s: [y.s, y.y].filter(Boolean).join(", "), a: { a: "sfilm", rk: y.rk } })).join("")}</div>`);
  if (x.c?.length) H.push(sep("calendar", "Termine") + `<div class="two">${x.c.map((y, i) => row({ i: "calendar", c: C.bl, n: y.n, s: y.s.toLocaleDateString("de-DE", { weekday: "short", day: "numeric", month: "short", year: "numeric" }), a: { a: "scal", i } })).join("")}</div>`);
  if (x.e?.length) H.push(sep("email", "Mails") + x.e.map((y) => row({ i: "email-outline", c: C.re, n: y.subject, s: `${y.from.join(", ")}, ${day(y.at)}`, a: { a: "smail", id: y.id } })).join("") + row({ i: "magnify", n: `Alle Mails mit „${t}“`, a: { a: "smails", q: t } }));
  return H; };
export const foundActs = (shut) => act({ sfoto: (e) => { const l = last.p.map((y) => ({ ...y, p: y.path })); shut(); viewer("immich", l, +e.dataset.i, e.querySelector("img")); }, sdoc: (e) => { const l = last.d.map((y) => ({ ...y, p: y.path })); shut(); viewer("paperless", l, +e.dataset.i); }, sfilm: (e) => { shut(); open("media", null, { rk: e.dataset.rk }); }, scal: (e) => { shut(); open("cal", null, { d: last.c[+e.dataset.i].s }); }, smail: (e) => { shut(); open("mail", null, { id: e.dataset.id }); }, smails: (e) => { shut(); open("mail", null, { q: e.dataset.q }); } });
