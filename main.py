#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A deterministic, standard-library-only cartoon renderer.
Draws at 2x and box-downsamples to exactly 1024x1024, then writes a PNG
with a hand-rolled encoder (zlib + struct). No randomness, no network.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = H = 1024
CW = CH = W * SS            # canvas size

# ---------------------------------------------------------------- palette
INK      = (58, 36, 28)     # warm dark brown outline
WALL_TOP = (252, 231, 199)
WALL_BOT = (247, 203, 156)
TILE     = (240, 190, 140)
COUNTER  = (168, 104, 62)
COUNTER_D = (138, 82, 46)
COUNTER_L = (196, 132, 82)
MAT      = (38, 128, 128)   # teal mat under the cat
MAT_D    = (28, 102, 104)
CAT      = (240, 144, 56)   # orange tabby
CAT_D    = (214, 112, 36)   # tabby stripes / shading
CAT_L    = (252, 176, 96)
CREAM    = (255, 240, 214)
PINK     = (244, 130, 140)
PINK_D   = (222, 96, 110)
WHITE    = (255, 253, 248)
MUG      = (214, 58, 62)    # bold red mug
MUG_D    = (172, 38, 46)
MUG_L    = (238, 96, 96)
COFFEE   = (92, 50, 26)
COFFEE_D = (66, 34, 16)
COFFEE_L = (140, 88, 48)
STEAM    = (255, 250, 238)
SHADOW   = (120, 70, 40)
LEAF     = (74, 148, 84)
LEAF_D   = (52, 116, 64)
POT      = (196, 96, 64)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def _blend_span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        ia = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = (y * CW + x) * 3
            self.px[i]     = int(self.px[i] * ia + color[0] * alpha)
            self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * alpha)
            self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * alpha)

    # -- shapes (all coords in 1024 space) ------------------------------
    def vgrad(self, y0, y1, top, bot):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            self._span(yy, 0, CW - 1, lerp(top, bot, t))

    def rect(self, x0, y0, x1, y1, color):
        for yy in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(yy, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y_lo, y_hi = int(cy - ry), int(cy + ry)
        for yy in range(y_lo, y_hi + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            if alpha >= 1.0:
                self._span(yy, int(cx - dx), int(cx + dx), color)
            else:
                self._blend_span(yy, int(cx - dx), int(cx + dx), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ring(self, cx, cy, rx, ry, width, color):
        """Ellipse outline: outer ellipse minus inner (drawn as two passes
        would need masking, so scan and keep the band)."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        w = width * SS
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            irx, iry = rx - w, ry - w
            ti = (yy - cy) / iry if iry > 0 else 2
            if abs(ti) <= 1:
                idx = irx * math.sqrt(1 - ti * ti)
                self._span(yy, int(cx - dx), int(cx - idx), color)
                self._span(yy, int(cx + idx), int(cx + dx), color)
            else:
                self._span(yy, int(cx - dx), int(cx + dx), color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    nodes.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def line(self, x0, y0, x1, y1, width, color):
        """Thick round-capped segment."""
        x0, y0, x1, y1 = x0 * SS, y0 * SS, x1 * SS, y1 * SS
        r = width * SS / 2.0
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(int(min(y0, y1) - r), int(max(y0, y1) + r) + 1):
            if yy < 0 or yy >= CH:
                continue
            for xx in range(int(min(x0, x1) - r), int(max(x0, x1) + r) + 1):
                if xx < 0 or xx >= CW:
                    continue
                t = ((xx - x0) * dx + (yy - y0) * dy) / length2
                t = max(0.0, min(1.0, t))
                px, py = x0 + t * dx, y0 + t * dy
                if (xx - px) ** 2 + (yy - py) ** 2 <= r * r:
                    i = (yy * CW + xx) * 3
                    self.px[i:i + 3] = bytes(color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, steps=40):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)


# ---------------------------------------------------------------- text
# Stroke font: each glyph is a list of polylines in a 0..1 box (y down).
GLYPHS = {
    'I': [[(0.15, 0), (0.85, 0)], [(0.5, 0), (0.5, 1)], [(0.15, 1), (0.85, 1)]],
    'W': [[(0, 0), (0.24, 1), (0.5, 0.32), (0.76, 1), (1, 0)]],
    'A': [[(0, 1), (0.5, 0), (1, 1)], [(0.24, 0.64), (0.76, 0.64)]],
    'S': [[(0.86, 0.16), (0.62, 0.02), (0.34, 0.04), (0.16, 0.2), (0.2, 0.4),
           (0.5, 0.5), (0.8, 0.6), (0.84, 0.8), (0.66, 0.98), (0.36, 0.98),
           (0.14, 0.86)]],
    'N': [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    'E': [[(0.92, 0), (0.08, 0), (0.08, 1), (0.92, 1)], [(0.08, 0.5), (0.74, 0.5)]],
    'V': [[(0, 0), (0.5, 1), (1, 0)]],
    'R': [[(0.1, 1), (0.1, 0), (0.62, 0), (0.88, 0.14), (0.88, 0.36),
           (0.62, 0.52), (0.1, 0.52)], [(0.5, 0.52), (0.95, 1)]],
    'T': [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    'H': [[(0.08, 0), (0.08, 1)], [(0.92, 0), (0.92, 1)], [(0.08, 0.5), (0.92, 0.5)]],
    'M': [[(0, 1), (0, 0), (0.5, 0.58), (1, 0), (1, 1)]],
    'U': [[(0.06, 0), (0.06, 0.66), (0.24, 0.92), (0.5, 1), (0.76, 0.92),
           (0.94, 0.66), (0.94, 0)]],
    'G': [[(0.9, 0.2), (0.66, 0.03), (0.36, 0.05), (0.12, 0.28), (0.1, 0.66),
           (0.3, 0.94), (0.62, 0.99), (0.9, 0.86), (0.9, 0.58), (0.58, 0.58)]],
    '.': [],
    ' ': [],
}


def draw_text(c, text, cx, cy, height, color, width=9):
    char_w = height * 0.66
    gap = height * 0.22
    total = len(text) * char_w + (len(text) - 1) * gap
    # spaces count narrower
    total = sum(char_w if ch != ' ' else char_w * 0.55 for ch in text) \
        + (len(text) - 1) * gap
    x = cx - total / 2
    y = cy - height / 2
    for ch in text:
        w = char_w if ch != ' ' else char_w * 0.55
        if ch == '.':
            c.circle(x + w / 2, y + height * 0.94, width * 0.62, color)
        for stroke in GLYPHS.get(ch, []):
            pts = [(x + px * w, y + py * height) for px, py in stroke]
            c.polyline(pts, width, color)
        x += w + gap


# ---------------------------------------------------------------- scene
def pawprint(c, cx, cy, s, color):
    """Pad + four toes. s = overall scale."""
    c.ellipse(cx, cy + 8 * s, 15 * s, 12 * s, color)
    for dx, dy in ((-20, -8), (-7, -15), (7, -15), (20, -8)):
        c.ellipse(cx + dx * s, cy + dy * s, 6.5 * s, 8.5 * s, color)


def draw():
    c = Canvas()

    # ---- kitchen backdrop ---------------------------------------------
    c.vgrad(0, 712, WALL_TOP, WALL_BOT)
    # subtle wall tiles
    for ty in range(150, 700, 92):
        c.rect(0, ty, 1024, ty + 4, TILE)
    for row, ty in enumerate(range(150, 700, 92)):
        offset = 70 if row % 2 else 0
        for tx in range(offset, 1024, 140):
            c.rect(tx, ty, tx + 4, ty + 92, TILE)

    # window, top right, with a plant on the sill
    c.rounded_rect(742, 168, 958, 420, 18, INK)
    c.rounded_rect(756, 182, 944, 406, 12, (196, 228, 238))
    c.circle(892, 238, 34, (252, 214, 110))          # sun
    c.ellipse(812, 300, 62, 26, WHITE)               # cloud
    c.ellipse(856, 284, 46, 24, WHITE)
    c.rect(844, 182, 856, 406, INK)                  # mullions
    c.rect(756, 288, 944, 300, INK)
    c.rect(730, 414, 970, 436, COUNTER_D)            # sill
    # plant pot
    c.polygon([(770, 414), (838, 414), (826, 356), (782, 356)], POT)
    c.rect(776, 342, 832, 360, (172, 78, 52))
    for (lx, ly, lr) in ((778, 322, 26), (806, 296, 30), (834, 320, 26),
                         (792, 336, 22), (822, 338, 22)):
        c.circle(lx, ly, lr, LEAF)
    c.circle(806, 300, 18, LEAF_D)

    # hanging pan, top left corner (kitchen cue, kept small)
    c.line(96, 150, 96, 196, 10, INK)
    c.circle(96, 252, 58, (92, 96, 104))
    c.circle(96, 252, 44, (128, 134, 144))
    c.circle(96, 252, 16, (92, 96, 104))

    # ---- counter --------------------------------------------------------
    c.rect(0, 700, 1024, 1024, COUNTER)
    c.rect(0, 700, 1024, 728, COUNTER_L)
    c.rect(0, 728, 1024, 738, COUNTER_D)
    for gy in (792, 856, 928, 986):
        c.line(0, gy, 1024, gy - 14, 5, COUNTER_D)
    c.line(60, 820, 300, 812, 4, COUNTER_L)
    c.line(700, 960, 980, 946, 4, COUNTER_L)

    # ---- caption plaque -------------------------------------------------
    c.rounded_rect(58, 34, 966, 132, 26, INK)
    c.rounded_rect(68, 44, 956, 122, 20, WHITE)
    draw_text(c, "I WAS NEVER NEAR THAT MUG.", 512, 84, 38, INK, width=7.5)

    # ---- shadows / mat ----------------------------------------------------
    c.ellipse(370, 902, 268, 52, SHADOW, alpha=0.45)
    c.ellipse(370, 894, 252, 48, MAT_D)
    c.ellipse(370, 888, 252, 48, MAT)
    c.ring(370, 888, 222, 38, 5, MAT_D)

    # ---- coffee spill (under mug, over counter, toward viewer) ----------
    c.ellipse(742, 884, 238, 62, COFFEE_D)
    c.ellipse(700, 872, 226, 58, COFFEE)
    c.ellipse(560, 916, 150, 46, COFFEE)
    c.ellipse(838, 922, 150, 44, COFFEE)
    c.ellipse(664, 950, 190, 42, COFFEE)
    c.ellipse(488, 952, 84, 28, COFFEE)
    # glossy streaks
    c.arc(700, 868, 150, 34, 155, 235, 9, COFFEE_L)
    c.arc(620, 934, 110, 24, 160, 230, 8, COFFEE_L)
    c.ellipse(800, 906, 52, 11, COFFEE_L)
    # splash droplets
    for (dx, dy, dr) in ((452, 884, 10), (486, 862, 7), (930, 852, 9),
                         (962, 896, 7), (560, 856, 6), (906, 962, 8),
                         (420, 928, 7), (640, 838, 6)):
        c.circle(dx, dy, dr, COFFEE)

    # pawprints trailing through the spill, straight back to the cat
    pawprint(c, 640, 906, 1.05, (196, 138, 84))
    pawprint(c, 548, 938, 1.15, (196, 138, 84))
    pawprint(c, 462, 902, 1.0, COFFEE_D)
    pawprint(c, 512, 862, 0.8, COFFEE)      # fainter one on the mat edge

    # ---- tail: curled around the base, tip dipping toward the spill -----
    tail = [(548, 812), (620, 852), (642, 898), (596, 928), (516, 934)]
    c.polyline(tail, 56, INK)
    c.polyline(tail, 44, CAT)
    for (tx, ty) in ((600, 840), (632, 886), (586, 920)):
        c.circle(tx, ty, 17, CAT_D)
    c.circle(516, 934, 23, CREAM)           # cream tail tip
    c.circle(500, 946, 10, COFFEE)          # ...with coffee on it

    # ---- cat body ---------------------------------------------------------
    # haunches
    c.ellipse(196, 796, 96, 118, INK)
    c.ellipse(196, 796, 86, 108, CAT)
    c.ellipse(528, 796, 92, 114, INK)
    c.ellipse(528, 796, 82, 104, CAT)
    # torso
    c.ellipse(362, 664, 204, 238, INK)
    c.ellipse(362, 664, 193, 227, CAT)
    c.ellipse(300, 600, 120, 170, CAT_L, alpha=0.55)   # light side
    # belly
    c.ellipse(362, 716, 118, 158, CREAM)
    # body stripes
    for (sx, sy, ex, ey) in ((196, 600, 248, 622), (188, 664, 242, 682),
                             (530, 600, 480, 622), (538, 664, 484, 682)):
        c.line(sx, sy, ex, ey, 17, CAT_D)
    # incriminating pawprint stamped on the belly
    pawprint(c, 408, 776, 0.95, COFFEE)

    # sitting front leg (left) + paw planted on the mat
    c.line(292, 726, 282, 856, 74, INK)
    c.line(292, 726, 282, 856, 60, CAT)
    c.ellipse(282, 872, 56, 30, INK)
    c.ellipse(282, 870, 48, 24, CREAM)
    for tx in (258, 282, 306):
        c.line(tx, 852, tx, 874, 6, INK)
    c.circle(322, 884, 9, COFFEE)           # coffee on the planted paw

    # raised right paw: pointedly casual grooming pose
    c.line(452, 668, 548, 566, 76, INK)
    c.line(452, 668, 548, 566, 62, CAT)
    c.line(500, 622, 534, 584, 16, CAT_D)   # arm stripe
    c.ellipse(566, 540, 58, 66, INK)
    c.ellipse(566, 540, 49, 57, CREAM)
    # toe beans facing the viewer
    c.ellipse(566, 556, 20, 16, PINK)
    for (bx, by) in ((532, 516), (554, 504), (580, 504), (600, 518)):
        c.ellipse(bx, by, 10, 13, PINK)
    # a drip of coffee sliding off the raised paw
    c.ellipse(540, 606, 10, 17, COFFEE)
    c.circle(540, 634, 7, COFFEE)

    # ---- head -------------------------------------------------------------
    # ears, tilted slightly back (guilt, allegedly)
    c.polygon([(196, 318), (168, 168), (312, 226)], INK)
    c.polygon([(206, 306), (186, 192), (298, 234)], CAT)
    c.polygon([(214, 292), (200, 216), (278, 242)], PINK)
    c.polygon([(528, 318), (566, 176), (414, 226)], INK)
    c.polygon([(518, 306), (548, 198), (428, 234)], CAT)
    c.polygon([(510, 292), (532, 222), (450, 242)], PINK)

    c.ellipse(362, 392, 196, 176, INK)
    c.ellipse(362, 392, 185, 165, CAT)
    c.ellipse(292, 330, 110, 96, CAT_L, alpha=0.5)
    # forehead stripes
    for (sx, ex) in ((318, 312), (362, 362), (406, 412)):
        c.line(sx, 238, ex, 292, 16, CAT_D)
    # cheek stripes
    c.line(196, 430, 248, 442, 14, CAT_D)
    c.line(528, 430, 476, 442, 14, CAT_D)

    # muzzle
    c.ellipse(362, 486, 104, 66, CREAM)
    # nose + tiny flat "who, me?" mouth
    c.polygon([(340, 452), (386, 452), (363, 478)], PINK_D)
    c.line(363, 478, 363, 494, 7, INK)
    c.line(338, 500, 388, 500, 8, INK)      # deadpan flat line

    # huge innocent eyes, pupils pointedly looking AWAY from the mug
    for ex in (284, 442):
        c.ellipse(ex, 382, 56, 66, INK)
        c.ellipse(ex, 382, 48, 58, WHITE)
    for ex in (284, 442):
        # iris + pupil shoved to the far (left) side, slightly up
        c.circle(ex - 24, 366, 25, (84, 150, 84))
        c.circle(ex - 26, 366, 15, INK)
        c.circle(ex - 33, 356, 7, WHITE)
        c.circle(ex - 18, 378, 4, WHITE)
    # raised innocent brows
    c.arc(284, 316, 52, 30, 195, 330, 10, INK)
    c.arc(442, 316, 52, 30, 210, 345, 10, INK)
    # blush
    c.ellipse(232, 470, 30, 16, PINK, alpha=0.65)
    c.ellipse(494, 470, 30, 16, PINK, alpha=0.65)

    # whiskers (one has coffee on it)
    for (x0, y0, x1, y1) in ((272, 470, 150, 446), (272, 492, 146, 496),
                             (272, 512, 162, 544)):
        c.line(x0, y0, x1, y1, 6, WHITE)
    for (x0, y0, x1, y1) in ((454, 470, 576, 446), (454, 492, 580, 496),
                             (454, 512, 564, 544)):
        c.line(x0, y0, x1, y1, 6, WHITE)

    # ---- knocked-over mug, foreground right ------------------------------
    c.ellipse(786, 852, 168, 30, SHADOW, alpha=0.45)
    # handle (behind body, sticking up-right)
    c.arc(884, 742, 62, 74, -95, 130, 34, INK)
    c.arc(884, 742, 62, 74, -95, 130, 22, MUG)
    # body lying on its side, mouth facing left toward the spill
    c.rounded_rect(664, 664, 902, 836, 34, INK)
    c.rounded_rect(674, 674, 892, 826, 28, MUG)
    c.rect(674, 674, 892, 712, MUG_L)       # top light band
    c.rect(674, 788, 892, 826, MUG_D)       # base shade
    c.rounded_rect(674, 674, 892, 826, 28, MUG)  # re-cover, keep bands subtle
    c.ellipse(800, 706, 108, 20, MUG_L, alpha=0.8)
    c.ellipse(800, 800, 108, 18, MUG_D, alpha=0.8)
    # paw emblem on the mug (the cat's favourite, obviously)
    pawprint(c, 800, 752, 1.5, WHITE)
    # open mouth of the mug
    c.ellipse(676, 750, 44, 86, INK)
    c.ellipse(676, 750, 36, 78, WHITE)
    c.ellipse(672, 750, 28, 68, COFFEE_D)
    c.ellipse(664, 716, 14, 30, COFFEE_L)   # last coffee sloshing out
    # coffee stream from mouth to spill
    c.polygon([(648, 796), (688, 806), (706, 862), (640, 862)], COFFEE)
    c.ellipse(672, 856, 44, 16, COFFEE)

    # steam curls rising off the spill / mug
    for (sx, sy) in ((700, 648), (788, 636)):
        pts = [(sx + 22 * math.sin(i / 1.6), sy - i * 14) for i in range(8)]
        c.polyline(pts, 9, STEAM)

    return c


# ---------------------------------------------------------------- output
def downsample(c):
    """2x box filter -> 1024x1024 RGB bytes."""
    src = c.px
    out = bytearray(W * H * 3)
    row = CW * 3
    for y in range(H):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * W * 3
        for x in range(W):
            i = x * 6
            j = o + x * 3
            out[j]     = (src[r0 + i]     + src[r0 + i + 3] +
                          src[r1 + i]     + src[r1 + i + 3]) >> 2
            out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                          src[r1 + i + 1] + src[r1 + i + 4]) >> 2
            out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                          src[r1 + i + 2] + src[r1 + i + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)                       # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    # Revision 2026-12-23: the first submission failed grading with
    # exit code 1 because the local entry.png copy was written
    # unconditionally, and the repo directory is read-only in the
    # grading sandbox. /output/entry.png is now the primary write and
    # every local copy is best-effort, so a read-only repo can never
    # fail the program. The rendered image is unchanged.
    data = png_bytes(downsample(draw()))

    here = os.path.dirname(os.path.abspath(__file__))
    written = []

    def write_best_effort(path):
        try:
            with open(path, "wb") as fh:
                fh.write(data)
        except OSError:
            return False
        print("wrote %s (%d bytes, %dx%d)" % (path, len(data), W, H))
        written.append(path)
        return True

    output_writable = os.path.isdir("/output") and os.access("/output", os.W_OK)
    if output_writable:
        write_best_effort("/output/entry.png")
    # Local copy next to the script for preview / upload: best-effort
    # only, the grading sandbox mounts the repo read-only.
    write_best_effort(os.path.join(here, "entry.png"))
    if not output_writable:
        try:
            out_dir = os.path.join(here, "output")
            os.makedirs(out_dir, exist_ok=True)
            write_best_effort(os.path.join(out_dir, "entry.png"))
        except OSError:
            pass
    if not written:
        raise SystemExit("could not write entry.png anywhere")


if __name__ == "__main__":
    main()
