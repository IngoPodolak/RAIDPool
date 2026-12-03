"""Direkter Weg für Freigabe-Links: Daten fließen ohne Cloudflare direkt zum Server.

Cloudflare bleibt nur Vermittler:
* Die Link-Seite und die Anmeldung laufen wie gehabt (Tunnel oder HA-Adresse).
* Für Up- und Downloads bekommt der Browser ein signiertes Ticket und eine direkte Adresse
  (z. B. https://direkt.example.de:8443). Erreicht er sie, fließen die Daten direkt – sonst
  automatisch über den bisherigen Weg.
* Die direkte Adresse ist ein „DNS only“-Eintrag (graue Wolke) bei Cloudflare. RAIDPool hält ihn mit
  der aktuellen öffentlichen IP aktuell (DynDNS), holt das HTTPS-Zertifikat bei Let's Encrypt über
  Cloudflare-DNS und richtet die Portfreigabe im Router per UPnP ein (FritzBox: „Selbstständige
  Portfreigaben erlauben“).
"""
import json
import logging
import os
import re
import socket
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from xml.etree import ElementTree

from . import config

log = logging.getLogger("nas")

CF_API = "https://api.cloudflare.com/client/v4"
LE_DIR = config.DATA_DIR + "/letsencrypt"
CF_INI = config.DATA_DIR + "/cloudflare.ini"


class DualStackServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


def _get(url, timeout=10, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "RAIDPool"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def cert_expiry(path):
    try:
        info = ssl._ssl._test_decode_cert(path)  # noqa: SLF001
        return int(ssl.cert_time_to_seconds(info["notAfter"]))
    except Exception:  # noqa: BLE001
        return None


class DirectManager:
    def __init__(self, links):
        self.links = links
        self.lock = threading.RLock()
        self.server = None
        self.server_key = None
        self.state = {"ipv4": None, "ipv6": None, "dns": None, "cert": None, "upnp": None, "server": None,
                      "checked": None}
        self._upnp_last = 0
        self._cert_last = 0
        self._wake = threading.Event()

    # ------------------------------------------------------------ Einstellungen
    def cfg(self):
        return self.links.cfg()

    def host(self):
        return (self.cfg().get("direct_host") or "").strip().lower()

    def port(self):
        return int(os.environ.get("NAS_DIRECT_PORT") or self.cfg().get("direct_port") or 8443)

    def public_base(self):
        port = int(self.cfg().get("direct_port") or 8443)
        return f"https://{self.host()}" + ("" if port == 443 else f":{port}")

    def usable(self):
        c = self.cfg()
        return bool(c.get("direct") and self.host() and self.server and (self.state.get("cert") or {}).get("ok"))

    def cert_paths(self):
        if self.cfg().get("direct_cert") == "ssl":
            return config.ROOT + self.cfg()["tls_cert"], config.ROOT + self.cfg()["tls_key"]
        live = os.path.join(LE_DIR, "live", self.host())
        return os.path.join(live, "fullchain.pem"), os.path.join(live, "privkey.pem")

    # ------------------------------------------------------------ öffentliche IP
    def public_ips(self):
        out = {}
        for fam, url in (("ipv4", "https://1.1.1.1/cdn-cgi/trace"),
                         ("ipv6", "https://[2606:4700:4700::1111]/cdn-cgi/trace")):
            try:
                txt = _get(url, timeout=8).decode()
                m = re.search(r"^ip=(.+)$", txt, re.M)
                out[fam] = m.group(1).strip() if m else None
            except Exception:  # noqa: BLE001
                out[fam] = None
        if not self.cfg().get("direct_ipv6", True):
            out["ipv6"] = None
        return out

    # ------------------------------------------------------------ Cloudflare-DNS
    def cf(self, method, path, body=None):
        token = self.cfg().get("cf_token")
        if not token:
            raise RuntimeError("Cloudflare-API-Token fehlt")
        req = urllib.request.Request(CF_API + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as err:
            try:
                data = json.loads(err.read())
            except Exception:  # noqa: BLE001
                raise RuntimeError(f"Cloudflare: HTTP {err.code}") from err
        if not data.get("success"):
            msg = "; ".join(e.get("message", "") for e in data.get("errors") or []) or "Fehler"
            raise RuntimeError(f"Cloudflare: {msg}")
        return data.get("result")

    def zone_id(self, host):
        zones = self.cf("GET", "/zones?per_page=50") or []
        best = None
        for z in zones:
            n = z["name"].lower()
            if host == n or host.endswith("." + n):
                if not best or len(n) > len(best["name"]):
                    best = z
        if not best:
            raise RuntimeError(f"Keine Cloudflare-Zone für {host} (Token braucht Zone:DNS:Bearbeiten)")
        return best["id"]

    def update_dns(self, ips):
        host = self.host()
        zid = self.zone_id(host)
        existing = self.cf("GET", f"/zones/{zid}/dns_records?name={host}&per_page=50") or []
        if any(r["type"] == "CNAME" for r in existing):
            raise RuntimeError(f"{host} ist schon belegt (z. B. vom Cloudflare-Tunnel) – bitte einen eigenen Namen "
                               "wie direkt.example.de nehmen")
        done = []
        for typ, ip in (("A", ips.get("ipv4")), ("AAAA", ips.get("ipv6"))):
            if not ip:
                continue
            rec = next((r for r in existing if r["type"] == typ), None)
            body = {"type": typ, "name": host, "content": ip, "ttl": 120, "proxied": False,
                    "comment": "RAIDPool – direkter Weg für Freigabe-Links"}
            if rec and rec["content"] == ip and not rec.get("proxied"):
                done.append(f"{typ} {ip}")
                continue
            if rec:
                self.cf("PUT", f"/zones/{zid}/dns_records/{rec['id']}", body)
            else:
                self.cf("POST", f"/zones/{zid}/dns_records", body)
            log.info("Direkter Weg: DNS %s %s → %s", typ, host, ip)
            done.append(f"{typ} {ip}")
        return done

    # ------------------------------------------------------------ Zertifikat (Let's Encrypt über Cloudflare-DNS)
    def ensure_cert(self, force=False):
        cert, key = self.cert_paths()
        exp = cert_expiry(cert) if os.path.exists(cert) else None
        if self.cfg().get("direct_cert") == "ssl":
            return {"ok": bool(exp and exp > time.time()), "expires": exp, "source": "ssl",
                    "error": None if exp else f"Zertifikat {cert} nicht lesbar"}
        if exp and exp - time.time() > 30 * 86400 and not force:
            return {"ok": True, "expires": exp, "source": "letsencrypt"}
        if not force and time.time() - self._cert_last < 6 * 3600 and exp:
            return {"ok": exp > time.time(), "expires": exp, "source": "letsencrypt"}
        self._cert_last = time.time()
        if not shutil_which("certbot"):
            return {"ok": False, "error": "certbot fehlt im Add-on", "expires": exp}
        os.makedirs(config.DATA_DIR, exist_ok=True)
        fd = os.open(CF_INI, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(f"dns_cloudflare_api_token = {self.cfg()['cf_token']}\n")
        cmd = ["certbot", "certonly", "--non-interactive", "--agree-tos", "--register-unsafely-without-email",
               "--dns-cloudflare", "--dns-cloudflare-credentials", CF_INI,
               "--dns-cloudflare-propagation-seconds", "30", "-d", self.host(), "--keep-until-expiring",
               "--config-dir", LE_DIR, "--work-dir", "/tmp/le-work", "--logs-dir", "/tmp/le-logs"]
        log.info("Direkter Weg: Zertifikat für %s wird geholt …", self.host())
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        finally:
            try:
                os.unlink(CF_INI)
            except OSError:
                pass
        exp = cert_expiry(cert) if os.path.exists(cert) else None
        if res.returncode != 0 or not exp:
            err = (res.stderr or res.stdout).strip().splitlines()[-3:]
            log.warning("Direkter Weg: Zertifikat fehlgeschlagen: %s", " | ".join(err))
            return {"ok": bool(exp and exp > time.time()), "expires": exp, "error": " ".join(err)[-300:],
                    "source": "letsencrypt"}
        log.info("Direkter Weg: Zertifikat gültig bis %s", time.strftime("%d.%m.%Y", time.localtime(exp)))
        return {"ok": True, "expires": exp, "source": "letsencrypt"}

    # ------------------------------------------------------------ UPnP-Portfreigabe
    @staticmethod
    def _local_ip(target="192.168.1.1"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((target, 1900))
            return s.getsockname()[0]
        finally:
            s.close()

    def _discover_igd(self):
        msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
               "ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n\r\n").encode()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.settimeout(3)
        locations = []
        try:
            s.sendto(msg, ("239.255.255.250", 1900))
            s.sendto(msg.replace(b"InternetGatewayDevice:1", b"InternetGatewayDevice:2"), ("239.255.255.250", 1900))
            end = time.time() + 3
            while time.time() < end:
                try:
                    data, _ = s.recvfrom(4096)
                except socket.timeout:
                    break
                m = re.search(rb"(?im)^location:\s*(\S+)", data)
                if m and m.group(1).decode() not in locations:
                    locations.append(m.group(1).decode())
        finally:
            s.close()
        for loc in locations:
            try:
                xml = _get(loc, timeout=5)
            except Exception:  # noqa: BLE001
                continue
            root = ElementTree.fromstring(xml)
            for svc in root.iter():
                if not svc.tag.endswith("service"):
                    continue
                st = next((c.text for c in svc if c.tag.endswith("serviceType")), "") or ""
                ctl = next((c.text for c in svc if c.tag.endswith("controlURL")), "") or ""
                if "WANIPConnection" in st or "WANPPPConnection" in st:
                    base = re.match(r"^(https?://[^/]+)", loc).group(1)
                    return base + (ctl if ctl.startswith("/") else "/" + ctl), st, loc
        raise RuntimeError("Kein Router mit UPnP gefunden (FritzBox: „Selbstständige Portfreigaben erlauben“)")

    @staticmethod
    def _soap(url, st, action, args):
        body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:{action} xmlns:u="{st}">'
                + "".join(f"<{k}>{v}</{k}>" for k, v in args) + f"</u:{action}></s:Body></s:Envelope>").encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{st}#{action}"'})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return resp.read().decode(errors="replace")
        except urllib.error.HTTPError as err:
            txt = err.read().decode(errors="replace")
            code = re.search(r"<errorCode>(\d+)</errorCode>", txt)
            desc = re.search(r"<errorDescription>([^<]+)</errorDescription>", txt)
            raise RuntimeError(f"UPnP-Fehler {code.group(1) if code else err.code}: "
                               f"{desc.group(1) if desc else ''}") from err

    def upnp_map(self):
        url, st, loc = self._discover_igd()
        router = re.match(r"^https?://([^/:]+)", loc).group(1)
        local = self._local_ip(router)
        port = self.port()
        ext = int(self.cfg().get("direct_port") or port)
        last = None
        for lease in (0, 7200):
            try:
                self._soap(url, st, "AddPortMapping", [
                    ("NewRemoteHost", ""), ("NewExternalPort", ext), ("NewProtocol", "TCP"),
                    ("NewInternalPort", port), ("NewInternalClient", local), ("NewEnabled", 1),
                    ("NewPortMappingDescription", "RAIDPool Links"), ("NewLeaseDuration", lease)])
                last = None
                break
            except RuntimeError as err:
                last = err
        if last:
            raise last
        ext_ip = None
        try:
            ext_ip = re.search(r"<NewExternalIPAddress>([^<]*)<", self._soap(url, st, "GetExternalIPAddress", [])).group(1)
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "router": router, "local": local, "external_port": ext, "external_ip": ext_ip,
                "time": int(time.time())}

    # ------------------------------------------------------------ Server
    def ensure_server(self):
        cert, key = self.cert_paths()
        port = self.port()
        stamp = (port, cert, os.path.getmtime(cert) if os.path.exists(cert) else 0)
        with self.lock:
            if self.server and self.server_key == stamp:
                return {"ok": True, "port": port}
            self.stop_server()
            if not os.path.exists(cert) or not os.path.exists(key):
                return {"ok": False, "error": "Noch kein Zertifikat"}
            from .links import make_public_handler  # noqa: PLC0415
            try:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(cert, key)
                try:
                    srv = DualStackServer(("::", port), make_public_handler(self.links, direct=True))
                except OSError:
                    srv = ThreadingHTTPServer(("0.0.0.0", port), make_public_handler(self.links, direct=True))
                    srv.daemon_threads = True
                srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
                self.server, self.server_key = srv, stamp
                threading.Thread(target=srv.serve_forever, daemon=True, name="direct-server").start()
                log.info("Direkter Weg: HTTPS-Server auf Port %s", port)
                return {"ok": True, "port": port}
            except Exception as err:  # noqa: BLE001
                log.error("Direkter Weg: Server nicht startbar: %s", err)
                return {"ok": False, "error": str(err)}

    def stop_server(self):
        if self.server:
            srv, self.server = self.server, None
            threading.Thread(target=srv.shutdown, daemon=True).start()
            try:
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------ Ablauf
    def check(self, force=False):
        c = self.cfg()
        if not c.get("direct") or not self.host():
            self.stop_server()
            self.state.update(server=None)
            return self.state
        st = self.state
        st["checked"] = int(time.time())
        ips = self.public_ips()
        st["ipv4"], st["ipv6"] = ips.get("ipv4"), ips.get("ipv6")
        if c.get("cf_token"):
            try:
                st["dns"] = {"ok": True, "records": self.update_dns(ips)}
            except Exception as err:  # noqa: BLE001
                st["dns"] = {"ok": False, "error": str(err)}
        else:
            st["dns"] = {"ok": None, "error": "Kein Cloudflare-Token – DNS-Eintrag bitte selbst pflegen"}
        if c.get("direct_upnp", True) and (force or time.time() - self._upnp_last > 3600):
            self._upnp_last = time.time()
            try:
                st["upnp"] = self.upnp_map()
            except Exception as err:  # noqa: BLE001
                st["upnp"] = {"ok": False, "error": str(err)}
        if c.get("direct_cert") == "ssl" or c.get("cf_token"):
            try:
                st["cert"] = self.ensure_cert(force=force)
            except Exception as err:  # noqa: BLE001
                st["cert"] = {"ok": False, "error": str(err)}
        else:
            st["cert"] = {"ok": False, "error": "Für das Zertifikat wird der Cloudflare-Token gebraucht"}
        st["server"] = self.ensure_server()
        return st

    def loop(self, stop):
        stop.wait(30)
        while not stop.is_set():
            try:
                self.check()
            except Exception:  # noqa: BLE001
                log.exception("Direkter Weg")
            self._wake.wait(300)
            self._wake.clear()

    def kick(self):
        self._wake.set()

    def start(self, stop):
        threading.Thread(target=self.loop, args=(stop,), daemon=True, name="direct").start()

    def status(self):
        st = dict(self.state)
        st["running"] = bool(self.server)
        st["usable"] = self.usable()
        st["base"] = self.public_base() if self.host() else None
        return st


def shutil_which(name):
    from shutil import which  # noqa: PLC0415
    return which(name)
