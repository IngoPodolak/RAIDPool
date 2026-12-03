# Übersetzungen / translations

The web interface is written in German. `web/public/i18n.js` replaces visible texts at runtime using the
dictionary `web/public/i18n-en.js`; the add-on uses the same dictionary for notifications (`nas/i18n.py`).

- `list.txt` – all German texts (index, text) collected by `extract.py`
- `en_*.tsv` – English translations by index (`=` = unchanged)
- `extra.json` – additional entries (status words, server-side texts)
- `build.py` – writes `web/public/i18n-en.js`

New texts: run `extract.py`, compare the new `keys.json` with `list.txt`, append missing texts to `list.txt`
with the next index, add translations to a new `en_N.tsv` (or to `extra.json`) and run `build.py`.
`{}` stands for a variable part (number, name …).
