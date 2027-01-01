"""Gmail über die offizielle Schnittstelle. Der Zugang liegt auf dem Server, der Browser bekommt nur fertige Texte."""
import asyncio
import base64
import html
import os
import re
import time
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from urllib.parse import quote

import aiohttp
from aiohttp import web

API = os.environ.get("RPS_GMAIL", "https://gmail.googleapis.com/gmail/v1/users/me/")
PEOPLE = os.environ.get("RPS_PEOPLE", "https://people.googleapis.com/v1/people/me/connections")
SCOPE = "https://www.googleapis.com/auth/gmail.modify"   # lesen, ordnen, senden; endgültig löschen gehört nicht dazu
ID = re.compile(r"[0-9a-zA-Z_-]{6,40}")
BOXES = {"INBOX", "UNREAD", "STARRED", "SENT", "DRAFT", "SPAM", "TRASH", "IMPORTANT", "ALL"}
DO = {"archive": ([], ["INBOX"]), "inbox": (["INBOX"], ["SPAM"]), "read": ([], ["UNREAD"]), "unread": (["UNREAD"], []),
      "star": (["STARRED"], []), "unstar": ([], ["STARRED"]), "spam": (["SPAM"], ["INBOX"])}


def raw(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def head(p, name):
    return next((h["value"] for h in p.get("headers", []) if h["name"].lower() == name), "")


def walk(p):
    yield p
    for x in p.get("parts", []):
        yield from walk(x)


def text_of(p, kind):
    """Erster Textteil dieser Art, der kein Anhang ist."""
    for x in walk(p):
        if x.get("mimeType") == kind and not x.get("filename") and x.get("body", {}).get("data"):
            m = re.search(r'charset="?([\w-]+)', head(x, "content-type"), re.I)
            try:
                return raw(x["body"]["data"]).decode(m[1] if m else "utf-8", "replace")
            except LookupError:
                return raw(x["body"]["data"]).decode("utf-8", "replace")
    return ""


def clean(s):
    """Nimmt aus einer HTML-Mail alles, was mehr kann als aussehen. Zusätzlich läuft sie ohne Skripte in einem abgeschotteten Rahmen."""
    s = re.sub(r"(?is)<(script|iframe|object|embed|form|svg|noscript|template)\b.*?(</\1\s*>|$)", "", s)
    s = re.sub(r"(?is)</?(script|meta|base|link|iframe|object|embed|form|input|button|svg)\b[^>]*>", "", s)
    s = re.sub(r"""(?is)\son[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", "", s)
    return re.sub(r"""(?is)((?:href|src|action|background)\s*=\s*["']?\s*)(?:javascript|vbscript|data:text)[^"'\s>]*""", r"\1#", s)


class Mail:
    def __init__(self, app):
        self.app, self.seen, self.books = app, {}, {}

    async def me(self, request):
        s = self.app.session(request)
        u = await self.app.tube.user(s)
        if not u.get("refresh") or not u.get("mail"):
            raise ValueError("Gmail ist noch nicht verbunden")
        return u

    async def call(self, u, path, method="GET", params=None, body=None):
        t = await self.app.tube.token(u)
        async with self.app.http.request(method, API + path, params=params, json=body, headers={"Authorization": "Bearer " + str(t)},
                                         timeout=aiohttp.ClientTimeout(total=40)) as r:
            d = await r.json(content_type=None) if r.status != 204 else {}
        if r.status == 200 or r.status == 204:
            return d
        why = str((d or {}).get("error", {}).get("message", ""))
        if "has not been used" in why or "disabled" in why:
            raise ValueError("Die „Gmail API“ ist im Google-Projekt noch nicht eingeschaltet")
        if r.status == 404:
            raise ValueError("Diese Mail gibt es nicht mehr")
        if r.status == 401 or "insufficient" in why.lower():
            raise ValueError("Google lässt den Zugriff auf Gmail nicht zu. Bitte noch einmal verbinden.")
        if r.status == 429:
            raise ValueError("Zu viele Anfragen an Gmail. Gleich geht es weiter.")
        raise ValueError("Gmail antwortet gerade nicht")

    async def brief(self, u, t):
        """Zeile in der Liste. Unveränderte Unterhaltungen werden nicht noch einmal geholt."""
        k = (u["k"], t["id"])
        hit = self.seen.get(k)
        if hit and hit[0] == t.get("historyId"):
            return hit[1]
        d = await self.call(u, "threads/" + t["id"], params=[("format", "metadata")] + [("metadataHeaders", h) for h in ("From", "To", "Subject", "Date")])
        ms = d.get("messages") or [{}]
        last, labels = ms[-1], {x for m in ms for x in m.get("labelIds", [])}
        who = []
        for m in ms:
            n, a = parseaddr(head(m.get("payload", {}), "to" if {"SENT", "DRAFT"} & set(m.get("labelIds", [])) and len(ms) == 1 else "from"))
            n = n or a.split("@")[0]
            if n and n not in who:
                who.append(n)
        row = {"id": t["id"], "from": who[-3:], "addr": parseaddr(head(ms[0].get("payload", {}), "from"))[1], "subject": head(ms[0].get("payload", {}), "subject") or "(ohne Betreff)",
               "text": html.unescape(last.get("snippet", "")), "at": int(last.get("internalDate", 0)) // 1000, "n": len(ms),
               "new": "UNREAD" in labels, "star": "STARRED" in labels, "file": any(x.get("filename") for m in ms for x in walk(m.get("payload", {})))}
        while len(self.seen) > 3000:
            self.seen.pop(next(iter(self.seen)))
        self.seen[k] = (t.get("historyId"), row)
        return row

    async def contacts(self, u):
        """Google-Kontakte, je Benutzer eine Stunde gemerkt."""
        hit = self.books.get(u["k"])
        if hit and time.time() - hit[0] < 3600:
            return hit[1]
        t, out, page = await self.app.tube.token(u), [], ""
        for _ in range(10):
            p = {"personFields": "names,emailAddresses,phoneNumbers,photos,organizations", "pageSize": "1000"} | ({"pageToken": page} if page else {})
            async with self.app.http.get(PEOPLE, params=p, headers={"Authorization": "Bearer " + str(t)}, timeout=aiohttp.ClientTimeout(total=20)) as r:
                d = await r.json(content_type=None)
            if r.status != 200:
                why = str((d or {}).get("error", {}).get("message", ""))
                raise ValueError("Die „People API“ ist im Google-Projekt noch nicht eingeschaltet" if "has not been used" in why or "disabled" in why else "Google gibt die Kontakte gerade nicht heraus")
            for c in d.get("connections", []):
                first = lambda k, f: next((x[f] for x in c.get(k, []) if x.get(f)), "")  # noqa: E731,B023
                pic = next((x["url"] for x in c.get("photos", []) if x.get("url") and not x.get("default")), "")
                row = {"n": first("names", "displayName") or first("organizations", "name"), "mail": first("emailAddresses", "value"), "tel": first("phoneNumbers", "value"), "org": first("organizations", "name"), "pic": bool(pic)}
                if row["n"] or row["mail"]:
                    out.append(row)
            page = d.get("nextPageToken", "")
            if not page:
                break
        self.books[u["k"]] = (time.time(), out)
        return out

    async def people(self, request):
        """Personen für die Suche: Google-Kontakte und alle, mit denen man Mails schreibt."""
        u, q = await self.app.tube.user(self.app.session(request)), " ".join(request.query.get("q", "").split())[:80]
        words, out, note = q.casefold().split(), {}, ""
        if not words or not u.get("refresh"):
            return web.json_response({"list": []})
        fits = lambda *t: all(w in " ".join(t).casefold() for w in words)  # noqa: E731
        if u.get("people"):
            try:
                for c in await self.contacts(u):
                    if fits(c["n"], c["mail"], c["org"], c["tel"].replace(" ", "")):
                        out[c["mail"].lower() or c["n"]] = {k: c[k] for k in ("n", "mail", "tel", "org")} | {"src": "Kontakt"}
            except ValueError as e:
                note = str(e)
        if u.get("mail") and len(out) < 6:
            safe = re.sub(r'[^\w@.+ -]', " ", q).strip()
            try:
                d = await self.call(u, "messages", params=[("q", f"from:({safe}) -in:spam -in:trash"), ("maxResults", "12")]) if safe else {}
                got = await asyncio.gather(*[self.call(u, "messages/" + m["id"], params=[("format", "metadata"), ("metadataHeaders", "From")]) for m in d.get("messages", [])], return_exceptions=True)
                for m in got:
                    n, a = parseaddr(head(m.get("payload", {}), "from")) if isinstance(m, dict) else ("", "")
                    if a and a.lower() not in out and fits(n, a):
                        out[a.lower()] = {"n": n or a, "mail": a, "tel": "", "org": "", "src": "Aus deinen Mails"}
            except ValueError:
                pass
        return web.json_response({"list": list(out.values())[:12], "note": note}, headers={"Cache-Control": "no-store"})

    async def list(self, request):
        u, q = await self.me(request), request.query
        box = q.get("box", "INBOX")
        p = [("maxResults", str(max(1, min(int(q.get("n", 30)), 50))))]
        if q.get("q"):
            p.append(("q", q["q"][:300]))
        elif box == "ALL":
            p.append(("q", "-in:spam -in:trash"))
        elif box in BOXES or re.fullmatch(r"Label_[\w-]{1,60}", box):
            p.append(("labelIds", box))
        else:
            raise ValueError("Unbekannter Ordner")
        if box in ("SPAM", "TRASH"):
            p.append(("includeSpamTrash", "true"))
        if re.fullmatch(r"[\w-]{1,80}", q.get("page", "")):
            p.append(("pageToken", q["page"]))
        d = await self.call(u, "threads", params=p)
        gate = asyncio.Semaphore(8)

        async def one(t):
            async with gate:
                try:
                    return await self.brief(u, t)
                except ValueError:
                    return None
        rows = await asyncio.gather(*[one(t) for t in d.get("threads", [])])
        return web.json_response({"list": [r for r in rows if r], "next": d.get("nextPageToken", "")}, headers={"Cache-Control": "no-store"})

    async def state(self, request):
        """Verbunden? Wie viele ungelesen? Dazu die eigenen Labels."""
        s = self.app.session(request)
        u, a = await self.app.tube.user(s), self.app.tube.setup()
        if not u.get("refresh") or not u.get("mail"):
            return web.json_response({"on": False, "app": bool(a.get("id")), "boss": s["boss"], "google": bool(u.get("refresh"))}, headers={"Cache-Control": "no-store"})
        if request.query.get("full") or not u.get("labels"):
            u["labels"] = sorted(({"id": x["id"], "n": x["name"]} for x in (await self.call(u, "labels")).get("labels", []) if x.get("type") == "user"), key=lambda x: x["n"].lower())
        if not u.get("addr"):
            u["addr"] = (await self.call(u, "profile")).get("emailAddress", "")
        x = await self.call(u, "labels/INBOX")
        return web.json_response({"on": True, "n": x.get("threadsUnread", 0), "me": u["addr"], "labels": u["labels"]}, headers={"Cache-Control": "no-store"})

    async def thread(self, request):
        u, tid = await self.me(request), request.match_info["id"]
        if not ID.fullmatch(tid):
            raise ValueError("Ungültige Anfrage")
        d, out = await self.call(u, "threads/" + tid, params={"format": "full"}), []
        for m in d.get("messages", []):
            p = m.get("payload", {})
            if "DRAFT" in m.get("labelIds", []) and len(d["messages"]) > 1:
                continue
            h = text_of(p, "text/html")
            out.append({"id": m["id"], "from": parseaddr(head(p, "from")), "to": [x for x in getaddresses([head(p, "to")]) if x[1]], "cc": [x for x in getaddresses([head(p, "cc")]) if x[1]], "reply": parseaddr(head(p, "reply-to"))[1],
                        "at": int(m.get("internalDate", 0)) // 1000, "new": "UNREAD" in m.get("labelIds", []), "sent": "SENT" in m.get("labelIds", []), "html": bool(h),
                        "far": bool(re.search(r"""(?i)(src|background)\s*=\s*["']?https?:|url\(\s*["']?https?:""", h)), "text": "" if h else text_of(p, "text/plain"),
                        "files": [{"p": x.get("partId", ""), "n": x["filename"], "s": x["body"].get("size", 0), "t": x.get("mimeType", "")} for x in walk(p)
                                  if x.get("filename") and not (head(x, "content-id") and head(x, "content-disposition").lower().startswith("inline"))]})
        msgs = d.get("messages") or [{}]
        return web.json_response({"id": tid, "subject": head(msgs[0].get("payload", {}), "subject") or "(ohne Betreff)", "list": out, "labels": sorted({x for m in msgs for x in m.get("labelIds", [])})},
                                 headers={"Cache-Control": "no-store"})

    async def html(self, u, mid, pfad):
        """Der HTML-Teil ohne alles, was mehr kann als aussehen. pfad macht aus (Mail, Teil) die Adresse eines eingebetteten Bildes."""
        if not ID.fullmatch(mid):
            raise ValueError("Ungültige Anfrage")
        p = (await self.call(u, "messages/" + mid, params={"format": "full"})).get("payload", {})
        cids = {head(x, "content-id").strip("<> "): x.get("partId", "") for x in walk(p) if head(x, "content-id")}
        return re.sub(r"""(?i)cid:([^"'\s>)]+)""", lambda m: pfad(mid, cids[m[1]]) if m[1] in cids else "", clean(text_of(p, "text/html")))

    @staticmethod
    def frame(s, img):
        """Eine HTML-Mail als eigene Seite: ohne Skripte, Bilder aus dem Netz nur auf Wunsch."""
        far = "https: http:" if img else ""
        return web.Response(content_type="text/html", headers={
            "Content-Security-Policy": f"sandbox allow-same-origin allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src 'self' data: {far}; style-src 'unsafe-inline'; font-src data:; frame-ancestors 'self'",
            "Referrer-Policy": "no-referrer", "Cache-Control": "private, max-age=600"},
            text=f"""<!doctype html><html><head><meta charset="utf-8"><base target="_blank"><style>html{{background:#fff;color:#1b1d22;overflow:hidden auto}}body{{margin:18px 20px;font:15px/1.5 Roboto,Arial,sans-serif;overflow-wrap:anywhere}}img{{max-width:100%;height:auto}}table{{max-width:100%}}pre{{white-space:pre-wrap}}</style></head><body>{s}</body></html>""")

    async def body(self, request):
        s = await self.html(await self.me(request), request.match_info["id"], lambda m, p: f"/x/mail/f/{m}/{p}?i=1")
        return self.frame(s, request.query.get("img"))

    async def file(self, request):
        u, mid, part = await self.me(request), request.match_info["id"], request.match_info["part"]
        if not ID.fullmatch(mid):
            raise ValueError("Ungültige Anfrage")
        p = (await self.call(u, "messages/" + mid, params={"format": "full"})).get("payload", {})
        x = next((x for x in walk(p) if x.get("partId") == part and part), None)
        if not x:
            raise web.HTTPNotFound()
        b = x.get("body", {})
        data = raw(b["data"]) if b.get("data") else raw((await self.call(u, f"messages/{mid}/attachments/{b['attachmentId']}"))["data"])
        kind, show = x.get("mimeType", ""), request.query.get("i") or request.query.get("v")
        safe = kind in ("image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf")   # nur das darf der Browser selbst öffnen
        return web.Response(body=data, content_type=kind if safe else "application/octet-stream", headers={
            "Content-Disposition": ("inline" if show and safe else "attachment") + "; filename*=UTF-8''" + quote(x.get("filename") or "Anhang", safe=""), "Cache-Control": "private, max-age=600"})

    async def change(self, request):
        u, d = await self.me(request), await request.json()
        ids, what = [str(x) for x in d.get("ids", [])][:100], d.get("do")
        if not ids or not all(ID.fullmatch(x) for x in ids):
            raise ValueError("Ungültige Anfrage")
        for x in ids:
            self.seen.pop((u["k"], x), None)
            if what in ("trash", "untrash"):
                await self.call(u, f"threads/{x}/{what}", "POST")
            elif what in DO:
                add, rem = DO[what]
                await self.call(u, f"threads/{x}/modify", "POST", body={"addLabelIds": add, "removeLabelIds": rem})
            else:
                raise ValueError("Unbekannte Aktion")
        return web.json_response({"ok": True})

    async def build(self, u, d, draft=False):
        """Aus den Eingaben die fertige Mail. Ein Entwurf darf noch unvollständig sein."""
        w = {k: [a for _, a in getaddresses([str(d.get(k, ""))]) if a] for k in ("to", "cc", "bcc")}
        ok = lambda a: re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", a)  # noqa: E731
        if draft:
            w = {k: [a for a in l if ok(a)] for k, l in w.items()}
        elif not any(w.values()) or not all(ok(a) for l in w.values() for a in l):
            raise ValueError("Bitte eine gültige E-Mail-Adresse eintragen")
        m = EmailMessage()
        m["Subject"] = re.sub(r"[\r\n]+", " ", str(d.get("subject", "")))[:300]
        for k in w:
            if w[k]:
                m[k.capitalize()] = ", ".join(w[k])
        out = {}
        if d.get("reply") and ID.fullmatch(str(d["reply"])):
            o = await self.call(u, "messages/" + str(d["reply"]), params=[("format", "metadata"), ("metadataHeaders", "Message-ID"), ("metadataHeaders", "References")])
            if mid := head(o.get("payload", {}), "message-id"):
                m["In-Reply-To"], m["References"] = mid, re.sub(r"\s+", " ", (head(o["payload"], "references") + " " + mid).strip())
                out["threadId"] = o["threadId"]
        m.set_content(str(d.get("text", ""))[:200000])
        size = 0
        for f in d.get("files", [])[:20]:
            data = base64.b64decode(f["d"])
            size += len(data)
            if size > 8_000_000:
                raise ValueError("Die Anhänge sind zusammen größer als 8 MB")
            a, _, b = str(f.get("t") or "application/octet-stream").partition("/")
            m.add_attachment(data, maintype=a, subtype=b or "octet-stream", filename=str(f.get("n", "Anhang"))[:200])
        return {**out, "raw": base64.urlsafe_b64encode(m.as_bytes()).decode()}

    async def send(self, request):
        u, d = await self.me(request), await request.json()
        await self.call(u, "messages/send", "POST", body=await self.build(u, d))
        return web.json_response({"ok": True, "at": int(time.time())})
