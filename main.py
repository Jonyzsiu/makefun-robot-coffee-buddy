#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — a program/v1 entry for make.fun.

Draws one square PNG (1024x1024) of the cutest tiny robot buddy holding a
cup of coffee, and writes it to /output/entry.png.

Pure standard library: no network, no randomness, no wall clock, no external
files. The same bytes come out on every run.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"

# ---- palette (warm, cozy) -----------------------------------------------
BG_TOP = (255, 239, 214)
BG_BOTTOM = (255, 214, 168)
GLOW = (255, 251, 240)
CREAM = (255, 251, 242)      # robot body
CREAM_SHADE = (243, 228, 205)
TEAL = (95, 168, 160)         # accents / shoes
TEAL_DARK = (74, 138, 130)
MINT = (168, 216, 206)        # belly panel
CORAL = (232, 112, 79)        # mug / hearts
CORAL_DARK = (205, 88, 56)
COFFEE = (107, 66, 38)
COFFEE_LIGHT = (245, 230, 200)  # latte
INK = (59, 42, 32)            # eyes
OUTLINE = (110, 74, 51)       # warm brown sticker outline
BLUSH = (255, 179, 160)
GOLD = (255, 196, 107)
STEAM = (255, 248, 238)
BEAN = (122, 79, 48)


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend_px(self, x, y, color, alpha):
        """Blend one pixel; alpha 0..1 (coverage * opacity)."""
        if alpha <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha >= 1.0:
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]
            return
        a = alpha
        self.px[i] = int(self.px[i] * (1 - a) + color[0] * a)
        self.px[i + 1] = int(self.px[i + 1] * (1 - a) + color[1] * a)
        self.px[i + 2] = int(self.px[i + 2] * (1 - a) + color[2] * a)

    def span(self, y, x0f, x1f, color, alpha=1.0):
        """Fill a horizontal span [x0f, x1f] on row y with edge coverage."""
        if y < 0 or y >= self.h or alpha <= 0.0:
            return
        x0f = max(x0f, 0.0)
        x1f = min(x1f, float(self.w))
        if x1f <= x0f:
            return
        li = int(math.floor(x0f))
        ri = int(math.floor(x1f))
        if li == ri:
            self.blend_px(li, y, color, alpha * (x1f - x0f))
            return
        self.blend_px(li, y, color, alpha * (li + 1 - x0f))
        if ri < self.w:
            self.blend_px(ri, y, color, alpha * (x1f - ri))
        x_start = li + 1
        x_end = ri  # exclusive
        if x_end > x_start:
            if alpha >= 1.0:
                i = (y * self.w + x_start) * 3
                row = bytes(color) * (x_end - x_start)
                self.px[i:i + (x_end - x_start) * 3] = row
            else:
                for x in range(x_start, x_end):
                    self.blend_px(x, y, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        """Anti-aliased filled ellipse."""
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            t = (y + 0.5 - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self.span(y, cx - dx, cx + dx, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        """Anti-aliased filled rounded rectangle."""
        r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
        yi0 = max(0, int(math.floor(y0)))
        yi1 = min(self.h - 1, int(math.ceil(y1)))
        for y in range(yi0, yi1 + 1):
            yc = y + 0.5
            if yc < y0 + r:  # top corner band
                t = (yc - (y0 + r)) / r
                dx = r * math.sqrt(max(0.0, 1.0 - t * t))
                self.span(y, x0 + r - dx, x1 - r + dx, color, alpha)
            elif yc > y1 - r:  # bottom corner band
                t = (yc - (y1 - r)) / r
                dx = r * math.sqrt(max(0.0, 1.0 - t * t))
                self.span(y, x0 + r - dx, x1 - r + dx, color, alpha)
            else:
                self.span(y, x0, x1, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        """Scanline polygon fill (non-zero), with 2x2 subsampled edge pixels."""
        ys = [p[1] for p in points]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(points)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = points[i]
                x2, y2p = points[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    xs.append(x1 + (yc - y1p) * (x2 - x1) / (y2p - y1p))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa, xb = xs[k], xs[k + 1]
                # full interior
                xi0 = int(math.ceil(xa))
                xi1 = int(math.floor(xb))
                if xi1 >= xi0:
                    self.span(y, float(xi0), float(xi1), color, alpha)
                # edge pixels: 2x2 subsample coverage
                for xe, xf in ((int(math.floor(xa)), xa), (int(math.floor(xb)), xb)):
                    if 0 <= xe < self.w:
                        cov = 0
                        for sy in (0.25, 0.75):
                            for sx in (0.25, 0.75):
                                if xa <= xe + sx <= xb:
                                    cov += 1
                        _ = sy
                        if cov:
                            self.blend_px(xe, y, color, alpha * cov / 4.0)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=1.0, outline=None, owidth=0):
        """Thick rounded line from (x1,y1) to (x2,y2)."""
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1e-6:
            self.circle(x1, y1, width / 2.0, color, alpha)
            return
        nx, ny = -dy / L, dx / L
        hw = width / 2.0
        pts = [
            (x1 + nx * hw, y1 + ny * hw),
            (x2 + nx * hw, y2 + ny * hw),
            (x2 - nx * hw, y2 - ny * hw),
            (x1 - nx * hw, y1 - ny * hw),
        ]
        if outline is not None and owidth > 0:
            hw2 = hw + owidth
            pts2 = [
                (x1 + nx * hw2, y1 + ny * hw2),
                (x2 + nx * hw2, y2 + ny * hw2),
                (x2 - nx * hw2, y2 - ny * hw2),
                (x1 - nx * hw2, y1 - ny * hw2),
            ]
            self.polygon(pts2, outline, alpha)
            self.circle(x1, y1, hw2, outline, alpha)
            self.circle(x2, y2, hw2, outline, alpha)
        self.polygon(pts, color, alpha)
        self.circle(x1, y1, hw, color, alpha)
        self.circle(x2, y2, hw, color, alpha)

    def arc_dots(self, cx, cy, r, a0, a1, width, color, alpha=1.0):
        """Thick arc drawn as overlapping dots (smooth, round caps)."""
        steps = max(8, int(abs(a1 - a0) * r / 6.0))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a),
                        width / 2.0, color, alpha)

    def radial_glow(self, cx, cy, r, color, peak_alpha):
        """Soft radial glow: alpha falls off smoothly to 0 at radius r."""
        x0 = max(0, int(cx - r))
        x1 = min(self.w - 1, int(cx + r))
        y0 = max(0, int(cy - r))
        y1 = min(self.h - 1, int(cy + r))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / r
            for x in range(x0, x1 + 1):
                dx = (x + 0.5 - cx) / r
                d2 = dx * dx + dy * dy
                if d2 >= 1.0:
                    continue
                t = 1.0 - d2
                a = peak_alpha * t * t * (3 - 2 * t)
                self.blend_px(x, y, color, a)

    def heart(self, cx, cy, s, color, alpha=1.0):
        """Heart centred at (cx, cy), overall size ~s (width)."""
        r = s * 0.28
        self.circle(cx - r * 0.85, cy - r * 0.35, r, color, alpha)
        self.circle(cx + r * 0.85, cy - r * 0.35, r, color, alpha)
        self.polygon([
            (cx - r * 1.85, cy - r * 0.1),
            (cx + r * 1.85, cy - r * 0.1),
            (cx, cy + s * 0.62),
        ], color, alpha)

    def star4(self, cx, cy, s, color, alpha=1.0):
        """Four-point sparkle star."""
        w = s * 0.16
        self.polygon([
            (cx, cy - s), (cx + w, cy - w),
            (cx + s, cy), (cx + w, cy + w),
            (cx, cy + s), (cx - w, cy + w),
            (cx - s, cy), (cx - w, cy - w),
        ], color, alpha)


def vertical_gradient(cv):
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3))
        i = y * W * 3
        cv.px[i:i + W * 3] = bytes(c) * W


def draw(cv):
    vertical_gradient(cv)

    # --- backdrop: warm glow, bokeh, ground shadow -----------------------
    cv.radial_glow(512, 480, 430, GLOW, 0.55)
    for (x, y, r, a) in [
        (205, 235, 46, 0.20), (815, 210, 58, 0.18), (860, 470, 38, 0.16),
        (165, 520, 34, 0.16), (880, 760, 52, 0.14), (150, 790, 44, 0.14),
        (700, 130, 30, 0.18), (320, 130, 26, 0.16),
    ]:
        cv.radial_glow(x, y, r, (255, 244, 214), a)
    cv.radial_glow(512, 888, 260, (146, 98, 62), 0.20)  # ground shadow

    # --- sparkles ---------------------------------------------------------
    for (x, y, s) in [(252, 300, 24), (782, 282, 28), (812, 622, 20), (206, 640, 22)]:
        cv.star4(x, y, s, GOLD, 0.95)
    cv.star4(700, 880, 14, GOLD, 0.85)
    cv.star4(330, 905, 12, GOLD, 0.8)

    # --- coffee beans resting by the feet ---------------------------------
    for (x, y) in [(296, 872), (730, 876)]:
        cv.ellipse(x, y, 34, 22, BEAN)
        cv.ellipse(x, y, 34, 22, OUTLINE, 0.0)  # (kept: shape only)
        cv.arc_dots(x, y, 12, math.radians(115), math.radians(245), 6, (245, 230, 205), 0.9)

    # --- feet (teal shoes) -------------------------------------------------
    for (x, y) in [(428, 852), (596, 852)]:
        cv.ellipse(x, y, 62, 34, OUTLINE)
        cv.ellipse(x, y, 53, 26, TEAL)

    # --- body ---------------------------------------------------------------
    cv.rrect(370, 520, 654, 845, 82, OUTLINE)
    cv.rrect(379, 529, 645, 836, 74, CREAM)
    # belly panel with a little heart
    cv.rrect(424, 560, 600, 700, 52, MINT)
    cv.rrect(424, 560, 600, 700, 52, (255, 255, 255), 0.12)
    cv.heart(512, 622, 46, CORAL)

    # --- right arm behind the mug (holds the handle) ------------------------
    cv.capsule(648, 640, 606, 716, 46, CREAM, outline=OUTLINE, owidth=9)

    # --- head ----------------------------------------------------------------
    # ears
    for x in (348, 676):
        cv.circle(x, 402, 36, OUTLINE)
        cv.circle(x, 402, 27, CREAM)
        cv.circle(x, 402, 15, TEAL)
    # antenna: stem + heart tip
    cv.capsule(512, 252, 512, 196, 14, TEAL, outline=OUTLINE, owidth=7)
    cv.heart(512, 168, 52, CORAL)
    # head
    cv.rrect(350, 232, 674, 548, 104, OUTLINE)
    cv.rrect(359, 241, 665, 539, 96, CREAM)
    # soft sheen on the head
    cv.ellipse(438, 300, 74, 34, (255, 255, 255), 0.35)

    # --- face -----------------------------------------------------------------
    for cx in (448, 576):
        cv.ellipse(cx, 420, 37, 47, INK)
        cv.circle(cx - 11, 402, 12, (255, 255, 255))
        cv.circle(cx + 12, 438, 5, (255, 255, 255))
    # blush
    for cx in (406, 618):
        cv.ellipse(cx, 492, 34, 20, BLUSH, 0.9)
    # happy smile
    cv.arc_dots(512, 458, 50, math.radians(25), math.radians(155), 10, OUTLINE)

    # --- the coffee mug, held with both hands -------------------------------
    # mug body
    cv.rrect(436, 656, 588, 800, 26, OUTLINE)
    cv.rrect(444, 664, 580, 792, 20, CORAL)
    cv.rrect(444, 664, 580, 700, 20, (255, 255, 255), 0.18)  # top sheen
    # handle (right side): loop gripped by the right hand
    cv.arc_dots(600, 724, 37, math.radians(-78), math.radians(78), 15, OUTLINE)
    cv.arc_dots(600, 724, 37, math.radians(-78), math.radians(78), 9, CORAL)
    # coffee surface + latte heart
    cv.ellipse(512, 668, 66, 18, COFFEE)
    cv.ellipse(512, 668, 50, 12, COFFEE_LIGHT)
    cv.heart(512, 668, 18, COFFEE)
    # left arm + both hands gripping the mug
    cv.capsule(376, 640, 446, 716, 46, CREAM, outline=OUTLINE, owidth=9)
    for (x, y) in [(446, 724), (600, 724)]:
        cv.circle(x, y, 29, OUTLINE)
        cv.circle(x, y, 21, CREAM)

    # --- steam curls (soft, wavy, flanking the belly heart) --------------------
    for (bx, phase) in [(470, 0.0), (554, 1.6)]:
        for i in range(26):
            t = i / 25.0
            y = 648 - t * 92
            x = bx + math.sin(t * 5.2 + phase) * 16 * (0.4 + 0.6 * t)
            cv.circle(x, y, 7.0, STEAM, 0.38 * (1 - t * 0.7))


def write_png(cv, path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        i = y * W * 3
        raw += cv.px[i:i + W * 3]
    comp = zlib.compress(bytes(raw), 9)
    out = bytearray()
    out += b"\x89PNG\r\n\x1a\n"

    def chunk(tag, data):
        out.extend(struct.pack(">I", len(data)))
        out.extend(tag)
        out.extend(data)
        out.extend(struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    chunk(b"IHDR", ihdr)
    chunk(b"IDAT", comp)
    chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(bytes(out))


def main():
    cv = Canvas(W, H)
    draw(cv)
    write_png(cv, OUT)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
