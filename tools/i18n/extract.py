"""Sammelt sichtbare deutsche Texte aus JS (Template-Literale, Strings), HTML und Python."""
import ast, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "raidpool", "rootfs", "opt", "nas")
S = "\x00"

def js_tokens(src):
    """Liefert (kind, text) für Strings ('"', "'") und Template-Literale (`) mit Ausdrücken als S."""
    out = []
    i, n = 0, len(src)
    def read_template(i):
        # src[i] == '`'
        i += 1; buf = []; nested = []
        while i < n:
            c = src[i]
            if c == "\\":
                buf.append(src[i:i+2]); i += 2; continue
            if c == "`":
                return i + 1, "".join(buf), nested
            if c == "$" and i + 1 < n and src[i+1] == "{":
                j, inner = read_expr(i + 2)
                nested.append(inner)
                buf.append(S); i = j; continue
            buf.append(c); i += 1
        return i, "".join(buf), nested
    def read_expr(i):
        depth = 1; start = i
        while i < n:
            c = src[i]
            if c in "'\"":
                i = skip_str(i); continue
            if c == "`":
                i, _, _ = read_template(i); continue
            if c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1, src[start:i]
            i += 1
        return i, src[start:i]
    def skip_str(i):
        q = src[i]; i += 1
        while i < n and src[i] != q:
            if src[i] == "\\": i += 1
            i += 1
        return i + 1
    while i < n:
        c = src[i]
        if src.startswith("//", i) and (i == 0 or src[i-1] != ":"):
            j = src.find("\n", i); i = n if j < 0 else j; continue
        if src.startswith("/*", i):
            j = src.find("*/", i); i = n if j < 0 else j + 2; continue
        if c in "'\"":
            j = skip_str(i); out.append(("s", src[i+1:j-1])); i = j; continue
        if c == "`":
            j, txt, nested = read_template(i)
            out.append(("t", txt))
            for e in nested:
                out += js_tokens(e)
            i = j; continue
        if c == "/" and i + 1 < n and src[i+1] not in "/*":
            # Regex-Literal grob überspringen, wenn vorher ein Operator steht
            k = i - 1
            while k >= 0 and src[k] in " \t": k -= 1
            if k < 0 or src[k] in "(,=:[!&|?{};":
                j = i + 1
                while j < n and src[j] != "/" and src[j] != "\n":
                    if src[j] == "\\": j += 1
                    if src[j] == "[":
                        while j < n and src[j] != "]": j += 1
                    j += 1
                i = j + 1; continue
        i += 1
    return out

LETTER = re.compile(r"[A-Za-zÄÖÜäöüß]")
def is_text(t):
    t = t.strip()
    if not t or not LETTER.search(t): return False
    if re.fullmatch(r"[\w\-./:#\[\]=*?&%+@]+", t) and not re.search(r"[äöüÄÖÜß]", t) and not re.fullmatch(r"[A-ZÄÖÜ][a-zäöüß]{2,}\w*", t):
        return False  # Bezeichner, Selektoren, Pfade
    if t.startswith(("http", "api/", "#", ".", "/")) and " " not in t: return False
    if re.search(r"^(var|rgba?|calc|linear-gradient|color-mix)\(", t): return False
    if re.fullmatch(r"[\d\s.,:%°×–\-+/()]+", t): return False
    return True

def norm(t):
    t = t.replace(S, "{}")
    t = re.sub(r"\s+", " ", t).strip()
    return t

def html_segments(txt):
    """Text zwischen Tags und Attributwerte (title, placeholder, aria-label, alt)."""
    segs = []
    for m in re.finditer(r'\b(?:title|placeholder|aria-label|alt|label)="([^"]*)"', txt):
        segs.append(m.group(1))
    # Tags entfernen (auch solche mit Ausdrücken)
    plain = re.sub(r"<[^<>]*>", "\x01", txt)
    for part in plain.split("\x01"):
        segs.append(part)
    return segs

def unescape_js(t):
    return t.replace("\\n", "\n").replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\").replace("\\u2026", "…")

keys = {}
def add(t, src):
    t = norm(unescape_js(t))
    if not is_text(t.replace("{}", "")): return
    # Entities
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').strip()
    if not t or t in ("{}",): return
    keys.setdefault(t, set()).add(src)
    if "{}" in t:
        for piece in t.split("{}"):
            piece = piece.strip(" ·,:;()–-")
            if is_text(piece) and len(piece) > 1:
                keys.setdefault(norm(piece), set()).add(src)

for base in ("web", "web/public"):
    for fn in sorted(os.listdir(os.path.join(ROOT, base))):
        p = os.path.join(ROOT, base, fn)
        if fn.endswith(".js") and fn not in ("qr.js", "i18n.js", "i18n-en.js"):
            src = open(p, encoding="utf-8").read()
            for kind, txt in js_tokens(src):
                if kind == "s":
                    if "<" in txt and ">" in txt:
                        for seg in html_segments(txt): add(seg, fn)
                    else:
                        add(txt, fn)
                else:
                    for seg in html_segments(txt): add(seg, fn)
        elif fn.endswith(".html"):
            src = open(p, encoding="utf-8").read()
            src = re.sub(r"<script.*?</script>|<style.*?</style>", "", src, flags=re.S)
            for seg in html_segments(src): add(seg, base + "/" + fn)

# Python: Strings außerhalb von log-Aufrufen und Docstrings
class V(ast.NodeVisitor):
    def __init__(self, fn): self.fn = fn; self.skip = set()
    def visit_Call(self, node):
        f = node.func
        name = (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
        owner = getattr(f.value, "id", "") if isinstance(f, ast.Attribute) else ""
        if owner == "log" or name in ("exception", "debug") or (owner in ("logging",)):
            for a in node.args: self.skip.add(id(a))
        self.generic_visit(node)
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str): self.skip.add(id(node.value))
        self.generic_visit(node)
    def visit_JoinedStr(self, node):
        if id(node) in self.skip: return
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant): parts.append(str(v.value))
            else: parts.append(S)
        t = "".join(parts)
        if re.search(r"[äöüÄÖÜß]|\b(der|die|das|und|nicht|ist|wird|bitte|keine?|für|mit|von|zu|auf|aus|noch|schon)\b", t):
            add(t, self.fn)
    def visit_Constant(self, node):
        if id(node) in self.skip or not isinstance(node.value, str): return
        t = node.value
        if " " in t.strip() or re.search(r"[äöüÄÖÜß]", t):
            if re.search(r"[äöüÄÖÜß]|\b(der|die|das|und|nicht|ist|wird|bitte|keine?|für|mit|von|zu|auf|aus|noch|schon|Platte|Pool|Ordner|Datei|Freigabe|Sicherung)\b", t):
                add(t, self.fn)
pyd = os.path.join(ROOT, "nas")
for fn in sorted(os.listdir(pyd)):
    if fn.endswith(".py"):
        tree = ast.parse(open(os.path.join(pyd, fn), encoding="utf-8").read())
        v = V(fn)
        # zuerst Skip-Menge füllen
        class Pre(ast.NodeVisitor):
            def visit_Call(s, node): V.visit_Call(v, node)
            def visit_Expr(s, node): V.visit_Expr(v, node)
        Pre().visit(tree)
        def walk(node):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.JoinedStr):
                    v.visit_JoinedStr(child)
                    continue
                if isinstance(child, ast.Constant):
                    v.visit_Constant(child)
                walk(child)
        walk(tree)

out = {k: sorted(v) for k, v in sorted(keys.items())}
json.dump(out, open(os.path.join(HERE, "keys.json"), "w"), ensure_ascii=False, indent=0)
print(len(out), "Texte")
