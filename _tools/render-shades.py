"""Renders the Apple Sports cover's soft shadows as pictures (no third-party packages needed).

Under each part lifted off the middle phone lies its shadow, at two softnesses (resting and lifted higher) that
cross-fade as it rises (style.css, .cover-shade). Each is the part's rounded shape in 60% black through a Gaussian
blur, exactly what `filter: blur()` draws. Drawn live, the blur is worked out again whenever the cover is painted,
which is every project switch on the Work page when the computer draws without a graphics card. As a picture it's
blurred once, here, and a blur is so smooth that a small picture stretched to any size looks the same.

Writes images/apple-sports/shade-{list,today,logo}-{rest,up}.png. Sizes are in cqh (the cover's height), as in
style.css: each picture covers its shape plus 3x its blur all round (past that the blur is invisible). Run it again
after changing a shape, its place on the screenshot, or its blur.
"""
import math, os, struct, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "images", "apple-sports")

SCREEN_W = 66 - 2 * 1.3          # .cover-phone: --w minus both bezels
RADIUS = SCREEN_W * 0.0407       # the screen's corner radius
SHADES = {                       # width, height, corner radius (cqh); blurs at rest and lifted (style.css)
    "list":  (SCREEN_W * 0.8779, SCREEN_W * 0.8779 * 774 / 562, RADIUS, 0.675, 1.575),
    "today": (SCREEN_W * 0.8779, SCREEN_W * 0.8779 * 111 / 562, RADIUS, 1.6875, 3.375),
    "logo":  (SCREEN_W * 0.268, SCREEN_W * 0.268, SCREEN_W * 0.268 / 2, 4.05, 6.525),
}
OPACITY = 0.6


def blur_1d(row, kernel, half):
    n = len(row)
    out = [0.0] * n
    for i in range(n):
        s = 0.0
        lo = max(0, i - half)
        hi = min(n - 1, i + half)
        for j in range(lo, hi + 1):
            s += row[j] * kernel[j - i + half]
        out[i] = s
    return out


def render(w, h, r, sigma):
    # resolution: enough that even the sharpest blur spans several pixels, so stretched it stays smooth
    scale = max(3, math.ceil(4 / sigma))   # pixels per cqh
    margin = 3 * sigma
    cols = math.ceil((w + 2 * margin) * scale)
    rows = math.ceil((h + 2 * margin) * scale)
    # the shape, centered in a box exactly (w + 2 margin) x (h + 2 margin), drawn in pixels
    sx = cols / (w + 2 * margin)
    sy = rows / (h + 2 * margin)
    img = []
    for rw in range(rows):
        line = []
        for c in range(cols):
            x = (c + 0.5) / sx - margin
            y = (rw + 0.5) / sy - margin
            # 4x4 samples across this pixel, in cqh
            hits = 0
            for j in range(4):
                for i in range(4):
                    px = x + (i + 0.5 - 2) / (4 * sx)
                    py = y + (j + 0.5 - 2) / (4 * sy)
                    if 0 <= px <= w and 0 <= py <= h:
                        cx = min(max(px, r), w - r)
                        cy = min(max(py, r), h - r)
                        if (px - cx) ** 2 + (py - cy) ** 2 <= r * r:
                            hits += 1
            line.append(OPACITY * hits / 16)
        img.append(line)
    # Gaussian blur, rows then columns (separable), sigma in pixels along each axis
    def kernel(sig):
        half = max(1, math.ceil(3 * sig))
        k = [math.exp(-((i - half) ** 2) / (2 * sig * sig)) for i in range(2 * half + 1)]
        total = sum(k)
        return [v / total for v in k], half
    kx, hx = kernel(sigma * sx)
    ky, hy = kernel(sigma * sy)
    img = [blur_1d(line, kx, hx) for line in img]
    colsv = [blur_1d([img[rw][c] for rw in range(rows)], ky, hy) for c in range(cols)]
    return cols, rows, [[colsv[c][rw] for c in range(cols)] for rw in range(rows)]


def write_png(path, cols, rows, alpha):
    """Black with the given alpha (8-bit gray + alpha), each row filtered the way that packs smallest."""
    raw = bytearray()
    prev = bytes(cols * 2)
    for line in alpha:
        cur = bytearray()
        for a in line:
            cur += bytes((0, max(0, min(255, round(a * 255)))))
        best = None
        for ftype in range(5):
            f = bytearray()
            for i in range(len(cur)):
                left = cur[i - 2] if i >= 2 else 0
                up = prev[i]
                ul = prev[i - 2] if i >= 2 else 0
                if ftype == 0:
                    v = cur[i]
                elif ftype == 1:
                    v = cur[i] - left
                elif ftype == 2:
                    v = cur[i] - up
                elif ftype == 3:
                    v = cur[i] - (left + up) // 2
                else:
                    p = left + up - ul
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - ul)
                    pred = left if pa <= pb and pa <= pc else (up if pb <= pc else ul)
                    v = cur[i] - pred
                f.append(v & 0xFF)
            score = sum(b if b < 128 else 256 - b for b in f)
            if best is None or score < best[0]:
                best = (score, ftype, f)
        raw += bytes((best[1],)) + best[2]
        prev = bytes(cur)

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", cols, rows, 8, 4, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    for name, (w, h, r, rest, up) in SHADES.items():
        for state, sigma in (("rest", rest), ("up", up)):
            cols, rows, alpha = render(w, h, r, sigma)
            path = os.path.join(OUT, f"shade-{name}-{state}.png")
            write_png(path, cols, rows, alpha)
            print(f"{os.path.relpath(path, ROOT)}: {cols}x{rows}, {os.path.getsize(path) // 1024} KB")


if __name__ == "__main__":
    main()
