// Seitenleiste: eine Seite aus Home Assistant gleitet von rechts herein, die Startseite rückt zur Seite.
// Einmal geladen bleibt sie im Hintergrund bereit und öffnet beim nächsten Mal sofort.
import { $, rb, set, ha, bus } from "./core.js";
import { act, open, now } from "./shell.js";
import { mount, picker, tabs, dashboards, board } from "./dash.js";
export { dashboards, board };
const el = () => $("#side"); let on = false, page = null, ready = null;
const paint = async () => { await (ready ??= dashboards()); $("#sideh").innerHTML = `${picker()}<i style="flex:1"></i>${rb("arrow-expand", { a: { a: "sidebig" }, t: "Groß anzeigen" })}${rb("close", { a: { a: "sidex" }, t: "Schließen" })}`; tabs($("#sidet")); (page ??= mount($("#sideb"))).go(board()); };
export const drawer = async (want = !on) => { if (want === on) return; if (want && !ha.me.in) return; if (want && innerWidth >= 860) return void open("house"); on = want; document.body.classList.toggle("side", on); el().inert = !on; $('#dock [data-go="house"]')?.classList.toggle("open", on); if (on) await paint(); };
act({ sidex: () => drawer(false), side: () => drawer(), sidebig: (e) => { drawer(false); open("house", e, { mode: "dash" }); } });
export const isOpen = () => on;
let bd = set.board; bus.addEventListener("set", () => { page?.look(); if (bd !== set.board) { bd = set.board; if (on) paint(); } });
// Vom rechten Rand hereinwischen, zum Schließen nach rechts wegwischen
let x0 = null, dx = 0; const S = () => el();
document.addEventListener("pointerdown", (e) => { const h = e.target.closest?.("#sideh"); if ((!on && ha.me.in && innerWidth - e.clientX < 18 && e.pointerType !== "mouse") || (on && h && !e.target.closest("button"))) { x0 = e.clientX; dx = 0; S().classList.add("drag"); } });
document.addEventListener("pointermove", (e) => { if (x0 == null) return; dx = e.clientX - x0; const w = S().offsetWidth, p = on ? Math.max(0, dx) : Math.max(0, w + dx); S().style.setProperty("--x", p + "px"); });
const end = () => { if (x0 == null) return; x0 = null; S().classList.remove("drag"); S().style.removeProperty("--x"); if (on ? dx > 80 : dx < -60) drawer(!on); }; document.addEventListener("pointerup", end); document.addEventListener("pointercancel", end);
addEventListener("keydown", (e) => { if (e.key === "Escape" && on && !now() && !document.body.classList.contains("find") && !$("dialog[open]")) { e.stopImmediatePropagation(); drawer(false); } }, true);
