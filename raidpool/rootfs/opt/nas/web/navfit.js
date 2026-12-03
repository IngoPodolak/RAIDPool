"use strict";
// RAIDPool – Hauptleiste: so viele Bereiche wie hineinpassen, der Rest unter „Mehr ▾“ (statt Umbrechen/Abschneiden)
(function () {
  const header = document.querySelector("header"); const nav = header && header.querySelector("nav");
  if (!nav) return;
  const more = document.createElement("button");
  more.className = "nav-more"; more.type = "button"; more.textContent = "Mehr ▾"; more.hidden = true;
  const pop = document.createElement("div"); pop.className = "nav-pop"; pop.hidden = true;
  nav.appendChild(more); document.body.appendChild(pop);
  const items = () => [...nav.querySelectorAll("button")].filter((b) => b !== more && b.dataset.navHide !== "1");
  let busy = false;
  function fit() {
    if (busy || !header.offsetParent && getComputedStyle(header).display === "none") return;
    busy = true;
    const all = [...nav.querySelectorAll("button")].filter((b) => b !== more);
    all.forEach((b) => { b.classList.remove("nav-over"); });
    more.hidden = true;
    const over = [];
    if (nav.scrollWidth > nav.clientWidth + 1) {
      more.hidden = false;
      // von hinten ausblenden – der aktive Bereich bleibt immer sichtbar
      const cand = all.filter((b) => !b.hidden && !b.classList.contains("active")).reverse();
      for (const b of cand) {
        if (nav.scrollWidth <= nav.clientWidth + 1) break;
        b.classList.add("nav-over"); over.unshift(b);
      }
    }
    more.classList.toggle("active", over.some((b) => b.classList.contains("active")));
    nav._over = over;
    busy = false;
  }
  more.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!pop.hidden) { pop.hidden = true; return; }
    pop.innerHTML = "";
    for (const b of nav._over || []) {
      const it = document.createElement("button"); it.type = "button"; it.textContent = b.textContent.trim();
      it.className = b.classList.contains("active") ? "on" : "";
      it.onclick = () => { pop.hidden = true; b.click(); setTimeout(fit, 0); };
      pop.appendChild(it);
    }
    const r = more.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - 240)) + "px"; pop.style.top = (r.bottom + 6 + scrollY) + "px";
    pop.hidden = false;
  });
  document.addEventListener("click", () => { pop.hidden = true; });
  addEventListener("resize", fit);
  new MutationObserver(() => { if (!busy) requestAnimationFrame(fit); }).observe(nav, { attributes: true, subtree: true, attributeFilter: ["class", "hidden"], childList: true });
  if (document.fonts) document.fonts.ready.then(fit);
  setTimeout(fit, 0); setTimeout(fit, 600);
  void items;
})();
