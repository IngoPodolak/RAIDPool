"""Kleiner QR-Code-Erzeuger ohne Zusatzpakete (Byte-Modus, Fehlerkorrektur M, Version 1–9).
Liefert eine Matrix oder fertiges SVG – reicht für Kopplungs-Links."""

# Version: (Fehlerkorrektur-Bytes je Block, [(Blöcke, Datenbytes je Block), …]) für Stufe M
_M = {
    1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]),
    6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
          9: [6, 26, 46], 10: [6, 28, 50]}

# Galois-Feld GF(256), Polynom 0x11d
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a, b):
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _ec(data, n):
    gen = [1]
    for i in range(n):
        gen = [a ^ b for a, b in zip(gen + [0], [0] + [_mul(c, _EXP[i]) for c in gen])]
    res = list(data) + [0] * n
    for i in range(len(data)):
        c = res[i]
        if c:
            for j in range(1, len(gen)):
                res[i + j] ^= _mul(gen[j], c)
    return res[len(data):]


def _bch(value, poly, bits):
    v = value << bits
    plen = poly.bit_length()
    while v.bit_length() >= plen:
        v ^= poly << (v.bit_length() - plen)
    return (value << bits) | v


def matrix(text):
    data = text.encode("utf-8")
    for ver in range(1, 10):
        ecn, groups = _M[ver]
        cap = sum(b * d for b, d in groups)
        cc = 8 if ver < 10 else 16
        if 4 + cc + 8 * len(data) <= cap * 8:
            break
    else:
        raise ValueError("Text zu lang für den QR-Code")
    # Bitstrom
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(cc - 1, -1, -1)]
    for byte in data:
        bits += [(byte >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad, i = [0xEC, 0x11], 0
    while len(cw) < cap:
        cw.append(pad[i % 2])
        i += 1
    # Blöcke + Fehlerkorrektur, verschränkt
    blocks, k = [], 0
    for b, d in groups:
        for _ in range(b):
            blocks.append(cw[k:k + d])
            k += d
    ecs = [_ec(b, ecn) for b in blocks]
    final = []
    for i in range(max(len(b) for b in blocks)):
        final += [b[i] for b in blocks if i < len(b)]
    for i in range(ecn):
        final += [e[i] for e in ecs]
    size = ver * 4 + 17
    m = [[None] * size for _ in range(size)]

    def finder(r, c):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc_ = r + dr, c + dc
                if 0 <= rr < size and 0 <= cc_ < size:
                    on = 0 <= dr <= 6 and 0 <= dc <= 6 and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                    m[rr][cc_] = 1 if on else 0
    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)
    for i in range(8, size - 8):
        m[6][i] = m[i][6] = 1 if i % 2 == 0 else 0
    al = _ALIGN[ver]
    for r in al:
        for c in al:
            if (r == 6 and c == 6) or (r == 6 and c == al[-1]) or (r == al[-1] and c == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    m[r + dr][c + dc] = 1 if max(abs(dr), abs(dc)) != 1 else 0
    m[size - 8][8] = 1  # dunkles Modul
    # Bereiche für Format- und Versionsinfo reservieren
    for i in range(9):
        if m[8][i] is None:
            m[8][i] = 0
        if m[i][8] is None:
            m[i][8] = 0
    for i in range(8):
        if m[8][size - 1 - i] is None:
            m[8][size - 1 - i] = 0
        if m[size - 1 - i][8] is None:
            m[size - 1 - i][8] = 0
    if ver >= 7:
        vi = _bch(ver, 0x1F25, 12)
        for i in range(18):
            bit = (vi >> i) & 1
            m[i // 3][size - 11 + i % 3] = bit
            m[size - 11 + i % 3][i // 3] = bit
    func = [[v is not None for v in row] for row in m]
    # Daten einsetzen (Zickzack)
    dbits = []
    for byte in final:
        dbits += [(byte >> i) & 1 for i in range(7, -1, -1)]
    idx, up, col = 0, True, size - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(size - 1, -1, -1) if up else range(size)):
            for c in (col, col - 1):
                if not func[r][c]:
                    m[r][c] = dbits[idx] if idx < len(dbits) else 0
                    idx += 1
        up = not up
        col -= 2

    masks = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0,
             lambda r, c: (r + c) % 3 == 0, lambda r, c: (r // 2 + c // 3) % 2 == 0,
             lambda r, c: (r * c) % 2 + (r * c) % 3 == 0, lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
             lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0]

    def place_format(mm, mask):
        f = _bch((0b00 << 3) | mask, 0x537, 10) ^ 0x5412
        fb = [(f >> i) & 1 for i in range(15)]
        for i in range(6):
            mm[i][8] = fb[i]
        mm[7][8], mm[8][8], mm[8][7] = fb[6], fb[7], fb[8]
        for i in range(9, 15):
            mm[8][14 - i] = fb[i]
        for i in range(8):
            mm[8][size - 1 - i] = fb[i]
        for i in range(8, 15):
            mm[size - 15 + i][8] = fb[i]
        mm[size - 8][8] = 1

    def penalty(mm):
        p = 0
        for line in list(mm) + [list(x) for x in zip(*mm)]:
            run, last = 0, None
            for v in line:
                if v == last:
                    run += 1
                else:
                    if run >= 5:
                        p += run - 2
                    run, last = 1, v
            if run >= 5:
                p += run - 2
            s = "".join(map(str, line))
            p += 40 * (s.count("10111010000") + s.count("00001011101"))
        for r in range(size - 1):
            for c in range(size - 1):
                if mm[r][c] == mm[r][c + 1] == mm[r + 1][c] == mm[r + 1][c + 1]:
                    p += 3
        dark = sum(map(sum, mm))
        p += abs(dark * 20 // (size * size) - 10) * 10
        return p

    best = None
    for k_, fn in enumerate(masks):
        mm = [row[:] for row in m]
        for r in range(size):
            for c in range(size):
                if not func[r][c] and fn(r, c):
                    mm[r][c] ^= 1
        place_format(mm, k_)
        sc = penalty(mm)
        if best is None or sc < best[0]:
            best = (sc, mm)
    return best[1]


def svg(text, scale=6, quiet=4, dark="#000", light="#fff"):
    mm = matrix(text)
    n = len(mm) + 2 * quiet
    path = "".join(f"M{c + quiet},{r + quiet}h1v1h-1z" for r, row in enumerate(mm) for c, v in enumerate(row) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n * scale}" height="{n * scale}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="{light}"/><path d="{path}" fill="{dark}"/></svg>')
