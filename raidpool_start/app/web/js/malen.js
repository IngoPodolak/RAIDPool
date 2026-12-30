// Rechnet den Hintergrund fertig: scharf, unscharf für die Glasflächen, abgedunkelt für offene Fenster.
// Läuft als eigener Hintergrundprozess, damit beim Bildwechsel nichts ruckelt. Ohne diesen rechnet look.js damit selbst.
const cover = (x, i, w, h, pad = 0) => { const s = Math.max((w + pad * 2) / i.width, (h + pad * 2) / i.height); x.drawImage(i, (w - i.width * s) / 2, (h - i.height * s) / 2, i.width * s, i.height * s); };
export const malen = async (i, { W, wide, blur, back, inner }, neu, blob) => { const H = Math.round(W / wide), c = neu(W, H); cover(c.getContext("2d"), i, W, H);
  const w = 720, h = Math.round(w / wide), s = neu(w, h), y = s.getContext("2d"), b = Math.max(1, (blur * w) / Math.max(inner, 900)); y.filter = `blur(${b.toFixed(1)}px) saturate(1.3)`; cover(y, c, w, h, b * 2.5);
  const v = back / 100, w2 = v < 0.2 ? 1920 : 720, b2 = (v * w2) / 17, d = neu(w2, Math.round(w2 / wide)), z = d.getContext("2d"); z.filter = b2 < 0.5 ? "none" : `blur(${b2.toFixed(1)}px) saturate(${(1 + v * 0.7).toFixed(2)})`; cover(z, c, d.width, d.height, b2 * 2.8);
  return { sharp: await blob(c, 0.92), ice: await blob(s, 0.9), deep: await blob(d, 0.9) }; };
if (typeof document === "undefined") self.onmessage = async ({ data: { n, url, bild, o } }) => { try { let i = bild; if (!i) { const r = await fetch(url); if (!r.ok) throw new Error("Bild fehlt"); i = await createImageBitmap(await r.blob()); }
  const r = await malen(i, o, (w, h) => new OffscreenCanvas(w, h), (c, quality) => c.convertToBlob({ type: "image/jpeg", quality })); i.close(); self.postMessage({ n, r }); } catch (e) { self.postMessage({ n, e: String(e) }); } };
