// Seitenleiste: die Mobilseite von Home Assistant gleitet von rechts herein, die Startseite rückt zur Seite.
// Einmal geladen bleibt sie im Hintergrund bereit und öffnet beim nächsten Mal sofort.
import { $, esc, ic, rb, set, change, ha, bus, call, C, toast } from "./core.js";
import { act, open, now } from "./shell.js";
const el = () => $("#side"); let boards = [], url = "", on = false;
export const dashboards = async () => { const l = await call("lovelace/dashboards/list").catch(() => []), v = [{ u: "lovelace", n: "Standard-Dashboard" }, ...l.map((d) => ({ u: d.url_path, n: d.title }))]; boards = v; return v; };
const auto = () => boards.find((b) => /mobil|handy|phone/i.test(b.u + " " + b.n))?.u || "lovelace";
export const board = () => set.board || auto();
// Platzhalter statt Zugangsdaten: Den echten Zugang setzt der Server ein
const pass = () => { try { localStorage.setItem("hassTokens", JSON.stringify({ hassUrl: location.origin, clientId: location.origin + "/", access_token: "start", refresh_token: "start", token_type: "Bearer", expires_in: 1e9, expires: Date.now() + 1e12 })); } catch { /* gesperrt */ } };
const load = () => { const u = "/" + board().replace(/^\/+/, ""); if (u === url) return; url = u; pass(); const b = $("#sideb"); b.innerHTML = `<div class="busy"><i></i><i></i><i></i></div><iframe title="Home Assistant" allow="fullscreen; microphone; autoplay"></iframe>`; const f = $("iframe", b); f.onload = () => { $(".busy", b)?.remove(); f.classList.add("in"); }; f.src = u; };
export const drawer = async (want = !on) => { if (want === on) return; if (want && !ha.me.in) return void (location.href = "/auth/login"); on = want; document.body.classList.toggle("side", on); el().inert = !on; const d = $('#dock [data-go="house"]'); d?.classList.toggle("open", on); if (on) { $("#sideh").innerHTML = `<span class="rb" style="--s:42px;color:${C.cy}">${ic("home-assistant", 24)}</span><b>${esc(boards.find((b) => b.u === board())?.n || "Zuhause")}</b>${rb("arrow-expand", { a: { a: "sidebig" }, t: "Groß, nach Räumen" })}${rb("close", { a: { a: "sidex" }, t: "Schließen" })}`; if (!boards.length) await dashboards(); load(); } };
act({ sidex: () => drawer(false), side: () => drawer(), sidebig: (e) => { drawer(false); open("house", e); } });
export const isOpen = () => on;
bus.addEventListener("ready", () => dashboards().catch(() => {}));
let bd = set.board; bus.addEventListener("set", () => { if (bd !== set.board) { bd = set.board; url = ""; if (on) { on = false; drawer(true); } } });
// Vom rechten Rand hereinwischen, zum Schließen nach rechts wegwischen
let x0 = null, dx = 0; const S = () => el();
document.addEventListener("pointerdown", (e) => { const h = e.target.closest?.("#sideh"); if ((!on && ha.me.in && innerWidth - e.clientX < 18 && e.pointerType !== "mouse") || (on && h && !e.target.closest("button"))) { x0 = e.clientX; dx = 0; S().classList.add("drag"); } });
document.addEventListener("pointermove", (e) => { if (x0 == null) return; dx = e.clientX - x0; const w = S().offsetWidth, p = on ? Math.max(0, dx) : Math.max(0, w + dx); S().style.setProperty("--x", p + "px"); });
const end = () => { if (x0 == null) return; x0 = null; S().classList.remove("drag"); S().style.removeProperty("--x"); if (on ? dx > 80 : dx < -60) drawer(!on); }; document.addEventListener("pointerup", end); document.addEventListener("pointercancel", end);
addEventListener("keydown", (e) => { if (e.key === "Escape" && on && !now() && !document.body.classList.contains("find") && !$("dialog[open]")) { e.stopImmediatePropagation(); drawer(false); } }, true);
