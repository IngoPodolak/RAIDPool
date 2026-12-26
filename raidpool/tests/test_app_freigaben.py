"""Freigaben für andere Apps: Zuordnung zu Benutzern und Pfaden, sicheres Schreiben (neutrale Testdaten).

    python3 raidpool/tests/test_app_freigaben.py
"""
import json, os, shutil, sys, threading, time
R = "/tmp/rp-appshares"
os.environ["NAS_DEV"] = "1"; os.environ["NAS_ROOT"] = R
shutil.rmtree(R, ignore_errors=True)
for a in ("frager", "andere", "boese"): os.makedirs(f"{R}/addon_configs/{a}")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rootfs", "opt", "nas"))
from nas import appshares as A, fileman as F

def sh(name, path, guest="none", enabled=True, pool="p1", **access):
    return {"id": name, "name": name, "pool": pool, "path": path, "enabled": enabled, "guest": guest, "access": access}
shares = [sh("Alles", ""), sh("Filme", "Medien/Filme", anna="rw", max="ro"), sh("Aus", "Aus", enabled=False, anna="rw"),
          sh("Gast", "Gast", guest="rw"), sh("Fremd", "X", pool="p2", anna="rw"), sh("Medien", "Medien", kiosk="rw")]
class S:
    data = {"smb_users": [{"name": "anna"}, {"name": "max"}, {"name": "tablet", "logins": ["kiosk"]}], "smb_shares": shares}
    def pool(self, i): return {"id": i}
shares[-1]["access"] = {"tablet": "rw"}
class App: pass
app = App(); app.settings = S(); app.smb = App(); app.smb.shares = lambda: shares; app.sup_mounts = App()
fm = F.FileManager.__new__(F.FileManager); fm.settings = app.settings; fm.app = app; app.fm = fm
m = lambda name, share, usage="media", state="active": {"name": name, "share": share, "usage": usage, "state": state, "action": None}
a = A.AppShares(app)

app.sup_mounts.last = [m("Pool", "Alles"), m("Sicherung", "Alles", "backup"), m("Weg", "Filme", state="failed")]
u = a.data()
by = lambda i: {f["path"]: f["write"] for f in u.get(i, [])}
assert by("u2") == {"/media/Pool/Medien/Filme": True, "/media/Pool/Gast": True}, u
assert by("u1") == {"/media/Pool/Medien/Filme": False, "/media/Pool/Gast": True}, u
assert by("u3") == {"/media/Pool/Medien": True, "/media/Pool/Gast": True}, u
# Nur ein Teil einer Freigabe ist eingehängt; Unterordner im Netzwerkspeicher; ähnliche Namen zählen nicht
app.sup_mounts.last = [m("Kino", "Medien/Filme", "share")]; u = a.data()
assert by("u3") == {"/share/Kino": True} and by("u2") == {"/share/Kino": True} and by("u1") == {"/share/Kino": False}, u
assert A._inside("Medien2", "Medien") is None and A._inside("Medien/a", "Medien") == "a" and A._inside("a", "") == "a"
app.sup_mounts.last = []; assert a.data() == {}
# Schreiben: nur auf Anfrage, keine Verknüpfungen, erneuern
app.sup_mounts.last = [m("Pool", "Alles")]
C = R + "/addon_configs/"
open(C + "frager/" + A.REQUEST, "w").close(); open(R + "/ziel", "w").write("bleibt")
os.symlink(R + "/ziel", C + "frager/" + A.ANSWER); os.symlink(R + "/ziel", C + "frager/" + A.ANSWER + ".neu")
os.symlink(R + "/ziel", C + "boese/" + A.REQUEST); os.symlink(C + "frager", C + "link")
assert a.check() == 1 and open(R + "/ziel").read() == "bleibt"
p = C + "frager/" + A.ANSWER; j = json.load(open(p))
assert not os.path.islink(p) and os.stat(p).st_mode & 0o777 == 0o600 and set(j["users"]) == {"u1", "u2", "u3"} and j["version"] == 1
assert os.listdir(C + "andere") == [] and not os.path.exists(C + "boese/" + A.ANSWER)
assert a.check() == 0
shares[1]["access"].pop("anna"); assert a.check() == 1 and "Filme" not in json.dumps(json.load(open(p))["users"]["u2"])
a.written["frager"] = (a.written["frager"][0], time.time() - 200); assert a.check() == 1
fm._ha_auth = lambda: (set(), {}); a.written.clear(); assert a.check() == 0
print("Alle Tests bestanden")
