import glob, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
keys = [l.rstrip("\n").split("\t", 1)[1] for l in open(os.path.join(HERE, "list.txt"), encoding="utf-8")]
tr = {}
for f in sorted(glob.glob(os.path.join(HERE, "en_*.tsv"))):
    for line in open(f, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip():
            continue
        i, t = line.split("\t", 1)
        tr[int(i)] = t
missing = [i for i in range(len(keys)) if i not in tr]
print("fehlend:", len(missing), missing[:20])
extra = json.load(open(os.path.join(HERE, "extra.json"), encoding="utf-8"))
out = {}
for i, k in enumerate(keys):
    t = tr.get(i)
    if not t or t == "=" or t == k:
        continue
    if k.count("{}") != t.count("{}"):
        print("Platzhalter passen nicht:", i, k, "→", t)
        continue
    out[k] = t
out.update(extra)
js = "// Automatisch erzeugt – englische Übersetzungen der Oberfläche (Deutsch → Englisch)\nwindow.I18N_EN = " + json.dumps(out, ensure_ascii=False, indent=0, sort_keys=True) + ";\n"
open(os.path.join(HERE, "..", "..", "raidpool", "rootfs", "opt", "nas", "web", "public", "i18n-en.js"), "w", encoding="utf-8").write(js)
print(len(out), "Einträge")
