"use strict";
// RAIDPool-App für Android: Brücke zwischen Oberfläche und App (läuft vor allen anderen Skripten)
(() => {
  if (window.__rpa) return; window.__rpa = 1;
  const N = window.RPA; if (!N) return;
  const H = document.documentElement;
  let seq = 0; const cbs = {};
  window.__rpCb = (id, res) => { const c = cbs[id]; delete cbs[id]; if (!c) return; if (res && res.error) c[1](new Error(res.error)); else c[0](res); };
  window.rpNative = (cmd, args) => new Promise((ok, no) => { const id = ++seq; cbs[id] = [ok, no]; N.call(id, cmd, JSON.stringify(args || {})); });
  window.rpAndroid = JSON.parse(N.info());
  window.rpAndroidHost = { postMessage: (m) => N.post(JSON.stringify(m)), addEventListener() {} };
  try { window.__rpHostTheme = JSON.parse(N.theme()); } catch (e) { /* egal */ }
  // Erster Start: Android-Optik (Material You)
  try { if (localStorage.getItem("rp-look-dark") == null) { localStorage.setItem("rp-look-dark", '"android"'); localStorage.setItem("rp-look-light", '"android"'); } } catch (e) { /* egal */ }
  H.classList.add("android");
  if (window.rpAndroid.desk) H.classList.add("desk");

  // POST/PUT: Android reicht den Inhalt einer Anfrage nicht an die App weiter – deshalb vorher übergeben
  const b64 = (u) => { let s = ""; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
  const oFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    init = init || {};
    const m = (init.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
    if (m === "GET" || m === "HEAD" || init.body == null) return oFetch(input, init);
    let body = init.body, type = "";
    if (typeof body === "string") body = new TextEncoder().encode(body);
    else if (body instanceof Blob) { type = body.type || ""; body = new Uint8Array(await body.arrayBuffer()); }
    else if (body instanceof ArrayBuffer) body = new Uint8Array(body);
    else if (ArrayBuffer.isView(body)) body = new Uint8Array(body.buffer, body.byteOffset, body.byteLength);
    else if (body instanceof URLSearchParams) { type = "application/x-www-form-urlencoded"; body = new TextEncoder().encode(body.toString()); }
    else if (body instanceof FormData) { const r = new Response(body); type = r.headers.get("Content-Type") || ""; body = new Uint8Array(await r.arrayBuffer()); }
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2);
    N.stash(id, b64(body), type);
    const h = new Headers(init.headers || {}); h.set("X-RP-Body", id);
    return oFetch(input, Object.assign({}, init, { headers: h, body: null }));
  };

  // Farbe der Status- und Navigationsleiste an die Oberfläche anpassen
  const bars = () => {
    const c = getComputedStyle(H).getPropertyValue("--L-bg").trim();
    N.post(JSON.stringify({ cmd: "bars", color: c, dark: H.dataset.theme === "dark" }));
  };
  new MutationObserver(() => setTimeout(bars, 30)).observe(H, { attributes: true, attributeFilter: ["data-theme", "data-look", "style"] });

  // Navigation: Handy unten, Tablet links, Desktop-Modus keine (dort wie am PC)
  const FILES = new URLSearchParams(location.search).get("solo") === "files";
  const IC = {
    files: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    photos: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9.5h.01",
    backup: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-5",
    pool: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  };
  const ITEMS = [["files", "Dateien"], ["photos", "Fotos"], ["backup", "Sicherung"], ["pool", "RAIDPool"]];
  const PAGE = window.rpAndroid.page;
  let active = FILES ? "files" : PAGE === "backup" ? "backup" : "pool", admin = !FILES, nav = null;
  const svg = (k) => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${IC[k]}"/></svg>`;
  function draw() {
    if (!document.body || window.rpAndroid.page === "setup") return;
    const desk = H.classList.contains("desk");
    const mode = desk ? "" : innerWidth >= 760 ? "rail" : "bottom";
    H.classList.toggle("rpa-bottom", mode === "bottom"); H.classList.toggle("rpa-rail", mode === "rail");
    window.rpNavH = mode === "bottom" && FILES ? 80 : 0;
    if (PAGE === "backup" && mode === "rail") document.body.style.paddingLeft = "96px"; else if (PAGE === "backup") document.body.style.paddingLeft = "";
    if (!mode) { if (nav) nav.hidden = true; return; }
    if (!nav) {
      nav = document.createElement("nav"); nav.className = "rpa-nav";
      nav.addEventListener("click", (e) => {
        const b = e.target.closest("[data-k]"); if (!b) return;
        const k = b.dataset.k;
        if (FILES && (k === "files" || k === "photos")) { if (window.fmPhoneNav) window.fmPhoneNav(k); window.rpNavActive(k); }
        else N.post(JSON.stringify({ cmd: "tab", k }));
      });
      document.body.appendChild(nav);
    }
    nav.hidden = false; nav.className = "rpa-nav " + mode;
    nav.innerHTML = ITEMS.filter(([k]) => k !== "pool" || admin).map(([k, l]) => `<button data-k="${k}" class="${k === active ? "on" : ""}"><span class="pill">${svg(k)}</span>${l}</button>`).join("");
  }
  window.rpNavActive = (k) => { if (!FILES) return; if (active !== k) { active = k; draw(); } };
  window.rpNavAdmin = (a) => { if (admin !== a) { admin = a; draw(); } };
  window.rpSetDesk = (d) => { H.classList.toggle("desk", !!d); window.rpAndroid.desk = !!d; draw(); window.dispatchEvent(new Event("resize")); };
  addEventListener("resize", draw);
  document.addEventListener("DOMContentLoaded", () => { draw(); bars(); });
})();
