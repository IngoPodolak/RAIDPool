// RAIDPool – Eintrag „Dateien“ in der HA-Seitenleiste.
// Bettet den Dateimanager der App über Ingress ein (wie HA es für App-Seiten selbst macht).
const T = {
  de: { load: "Lade Dateimanager …", off: "RAIDPool läuft gerade nicht.", fail: "Dateimanager nicht erreichbar", retry: "Erneut versuchen" },
  en: { load: "Loading file manager …", off: "RAIDPool is not running.", fail: "File manager not reachable", retry: "Try again" },
};
class RaidpoolFilesPanel extends HTMLElement {
  _t(k) { const l = ((this._hass && this._hass.language) || "en").slice(0, 2); return (T[l] || T.en)[k]; }
  set hass(h) { this._hass = h; if (!this._started && this._panel) this._start(); }
  set panel(p) { this._panel = p; if (!this._started && this._hass) this._start(); }
  set narrow(n) { this._narrow = !!n; this._sendNarrow(); }
  set route(_r) {}

  _ensureRoot() {
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>
        :host{display:block;position:relative;height:100vh;height:100dvh;overflow:hidden;background:var(--primary-background-color)}
        iframe{position:absolute;inset:0;border:0;width:100%;height:100%;display:block;background:var(--primary-background-color)}
        iframe.winfull{position:fixed;inset:0;width:100vw;height:100vh;height:100dvh;z-index:9999;background:#000}
        .msg{padding:24px;font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif);color:var(--primary-text-color)}
        button{margin-top:12px;font:inherit;border:0;border-radius:18px;padding:8px 16px;background:var(--primary-color);color:#fff;cursor:pointer}
      </style><div class="msg"></div>`;
    }
  }

  connectedCallback() {
    this._ensureRoot();
    if (this._onMsg) window.removeEventListener("message", this._onMsg);
    this._onMsg = (e) => {
      const f = this._root.querySelector("iframe");
      if (!f || e.source !== f.contentWindow || !e.data) return;
      if (e.data.type === "raidpool-menu") this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
      // Bild/Video „Fenster füllen“: Rahmen und Seitenleiste von Home Assistant überdecken
      if (e.data.type === "raidpool-winfull") f.classList.toggle("winfull", !!e.data.on);
    };
    window.addEventListener("message", this._onMsg);
    if (this._started && !this._timer && this._session) { this._validate(); this._timer = setInterval(() => this._validate(), 60000); }
  }

  disconnectedCallback() {
    window.removeEventListener("message", this._onMsg);
    clearInterval(this._timer); this._timer = null;
  }

  _ws(endpoint, method, data) {
    const msg = { type: "supervisor/api", endpoint, method };
    if (data) msg.data = data;
    return this._hass.callWS(msg);
  }

  async _newSession() {
    const r = await this._ws("/ingress/session", "post");
    this._session = r.session;
    document.cookie = `ingress_session=${r.session};path=/api/hassio_ingress/;SameSite=Strict` +
      (location.protocol === "https:" ? ";Secure" : "");
  }

  async _validate() {
    try { await this._ws("/ingress/validate_session", "post", { session: this._session }); }
    catch (_e) { try { await this._newSession(); } catch (_e2) { /* nächster Versuch in 60 s */ } }
  }

  async _start() {
    this._started = true;
    this._ensureRoot();
    const msg = this._root.querySelector(".msg"); if (msg && !msg.textContent) msg.textContent = this._t("load");
    const cfg = (this._panel && this._panel.config) || {};
    try {
      let url = cfg.ingress_url;
      // Läuft die App? (für Nicht-Admins verweigert HA diese Abfrage evtl. – dann einfach weiter)
      try {
        const info = await this._ws(`/addons/${cfg.slug}/info`, "get");
        if (info.state && info.state !== "started") throw Object.assign(new Error(this._t("off")), { off: true });
        url = info.ingress_url || url;
      } catch (e) { if (e.off || !url) throw e; }
      await this._newSession();
      clearInterval(this._timer);
      this._timer = setInterval(() => this._validate(), 60000);
      const f = document.createElement("iframe");
      f.setAttribute("allow", "fullscreen; autoplay; clipboard-read; clipboard-write");
      f.setAttribute("allowfullscreen", "");
      f.src = url.replace(/\/?$/, "/") + "?solo=files";
      f.addEventListener("load", () => this._sendNarrow());
      const m = this._root.querySelector(".msg"); if (m) m.remove();
      this._root.appendChild(f);
    } catch (e) {
      const m = this._root.querySelector(".msg");
      m.innerHTML = `<b></b><div style="margin-top:6px"></div><button></button>`;
      m.querySelector("b").textContent = this._t("fail");
      m.querySelector("div").textContent = (e && e.message) || String(e);
      m.querySelector("button").textContent = this._t("retry");
      m.querySelector("button").onclick = () => { m.textContent = this._t("load"); this._start(); };
      this._started = false;
    }
  }

  _sendNarrow() {
    const f = this._root && this._root.querySelector("iframe");
    if (f && f.contentWindow) f.contentWindow.postMessage({ type: "raidpool-narrow", narrow: !!this._narrow }, "*");
  }
}
if (!customElements.get("raidpool-files-panel")) customElements.define("raidpool-files-panel", RaidpoolFilesPanel);
