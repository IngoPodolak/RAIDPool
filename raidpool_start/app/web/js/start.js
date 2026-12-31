import { $, ic, bus } from "./core.js";
import { paint } from "./look.js";
import { open, VIEWS, restore, isOpen } from "./shell.js";
import "./files.js"; import "./server.js"; import "./house.js"; import "./settings.js"; import "./drawer.js"; import "./tube.js"; import "./plex.js"; import "./map.js"; import "./mail.js"; import "./cal.js"; import "./mehr.js"; import "./office.js"; import "./device.js";
import { start } from "./home.js";
import { first } from "./show.js";
for (const n of ["cloud-off-outline", "home-assistant", "magnify", "close", "cog", "login", "eye-outline", "eye-off-outline", "web", "keyboard-return", "alert-circle", "star"]) ic(n); // auch ohne Verbindung da
$("#qi").innerHTML = ic("magnify", 26); await first(); bus.dispatchEvent(new Event("set")); paint(); start();
const ein = window.rpFenster !== undefined; if (ein) dispatchEvent(new Event("startklar")); else bus.addEventListener("ready", async () => { for (let i = 0; i < 12 && window.webkit?.messageHandlers?.fenster && !window.rpEcht; i++) await new Promise((r) => setTimeout(r, 100)); const id = location.hash.slice(1); restore(); if (VIEWS[id] && !isOpen(id)) open(id, null, undefined, false); }, { once: true });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
