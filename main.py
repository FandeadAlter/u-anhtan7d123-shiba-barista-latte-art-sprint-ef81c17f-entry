#!/usr/bin/env python3
"""A focused Shiba barista pouring a perfect bone in latte foam.

Pure standard library: a tiny scanline rasteriser renders the scene at
twice size, box-downsamples it for anti-aliasing, and writes a
1024x1024 PNG to /output/entry.png (the competition gate).
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S
OUT_W = OUT_H = 1024

# palette
INK = (74, 42, 28)
CREAM = (255, 243, 220)
PAPER = (255, 250, 238)
ORANGE = (222, 128, 52)
ORANGE_D = (190, 96, 36)
ORANGE_L = (240, 160, 84)
TEAL = (24, 116, 110)
TEAL_D = (16, 88, 86)
TEAL_L = (52, 150, 140)
RED = (196, 58, 48)
PINK = (244, 164, 150)
COFFEE = (146, 84, 42)
COFFEE_D = (110, 58, 28)
WOOD = (154, 96, 54)
WOOD_D = (122, 72, 38)
STEEL = (196, 206, 214)
STEEL_D = (128, 142, 152)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[i:i + n * 3] = bytes(col) * n
        else:
            r, g, b = col
            a = alpha
            ia = 1.0 - a
            px = self.px
            for j in range(i, i + n * 3, 3):
                px[j] = int(r * a + px[j] * ia)
                px[j + 1] = int(g * a + px[j + 1] * ia)
                px[j + 2] = int(b * a + px[j + 2] * ia)

    def poly(self, pts, col, alpha=1.0):
        """Scanline polygon fill; pts in 1024-space."""
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(y, xs[k], xs[k + 1], col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
        if rot == 0.0:
            for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
                t = ((yy + 0.5) / S - cy) / ry
                if abs(t) >= 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(yy, (cx - dx) * S, (cx + dx) * S, col, alpha)
        else:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(72):
                a = 2 * math.pi * i / 72
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(pts, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def line(self, pts, width, col, alpha=1.0):
        """Thick polyline with round joints."""
        r = width / 2
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
            for i in range(steps + 1):
                t = i / steps
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, alpha)

    def bezier(self, p0, p1, p2, p3, width, col, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.line(pts, width, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        self.poly([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                   (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)], col, alpha)
        for cx, cy in [(x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)]:
            self.circle(cx, cy, r, col, alpha)

    def outline_ellipse(self, cx, cy, rx, ry, width, col, a0=0.0, a1=2 * math.pi):
        pts = []
        steps = 90
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.line(pts, width, col)

    def vgrad(self, y_top, y_bot, c_top, c_bot):
        for yy in range(int(y_top * S), min(H, int(y_bot * S))):
            t = (yy / S - y_top) / max(1.0, y_bot - y_top)
            col = tuple(int(c_top[k] + (c_bot[k] - c_top[k]) * t) for k in range(3))
            self.span(yy, 0, W - 1, col)


def bone(c, cx, cy, length, knob, rot, col, alpha=1.0):
    """A classic dog-bone silhouette: shaft plus two knobs at each end."""
    ca, sa = math.cos(rot), math.sin(rot)

    def rot_pt(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)

    hl = length / 2
    w = knob * 0.62
    c.poly([rot_pt(-hl, -w), rot_pt(hl, -w), rot_pt(hl, w), rot_pt(-hl, w)], col, alpha)
    for sx in (-1, 1):
        for sy in (-1, 1):
            kx, ky = rot_pt(sx * hl, sy * knob * 0.72)
            c.circle(kx, ky, knob, col, alpha)


def small_cup(c, cx, cy, scale, body, steam=True):
    """A waiting cup on the counter; cy is the coffee surface."""
    rx, ry = 52 * scale, 17 * scale
    c.ellipse(cx, cy + 62 * scale, rx * 1.18, 13 * scale, INK, 0.18)      # shadow
    c.poly([(cx - rx, cy), (cx + rx, cy), (cx + rx * 0.78, cy + 58 * scale),
            (cx - rx * 0.78, cy + 58 * scale)], body)
    c.outline_ellipse(cx + rx + 12 * scale, cy + 28 * scale, 17 * scale, 20 * scale,
                      9 * scale, body, -1.25, 1.25)                        # handle
    c.ellipse(cx, cy, rx, ry, COFFEE)
    c.ellipse(cx - rx * 0.3, cy - 2 * scale, rx * 0.42, ry * 0.55, (196, 132, 76))
    if steam:
        c.bezier((cx - 12 * scale, cy - 16 * scale), (cx - 30 * scale, cy - 44 * scale),
                 (cx + 8 * scale, cy - 58 * scale), (cx - 8 * scale, cy - 88 * scale),
                 7 * scale, WHITE, 0.75)


def draw():
    c = Canvas()

    # ---- cafe wall ----
    c.vgrad(0, 760, (250, 222, 178), (238, 192, 132))
    for x in range(0, 1025, 128):                       # faint wall panels
        c.line([(x, 0), (x, 760)], 3, (226, 176, 118), 0.5)

    # arched window, left
    arch = [(52, 468), (52, 206)] + [(150 + 98 * math.cos(a), 206 + 98 * math.sin(a))
                                     for a in [math.pi + i * math.pi / 24 for i in range(25)]] + [(248, 468)]
    c.poly(arch, (122, 78, 44))
    arch_in = [(64, 456), (64, 206)] + [(150 + 86 * math.cos(a), 206 + 86 * math.sin(a))
                                        for a in [math.pi + i * math.pi / 24 for i in range(25)]] + [(236, 456)]
    c.poly(arch_in, (140, 196, 198))
    c.circle(196, 196, 32, (255, 214, 110))             # sun
    c.ellipse(112, 316, 58, 26, (232, 244, 240))
    c.ellipse(198, 386, 62, 28, (214, 236, 228))
    c.line([(150, 122), (150, 456)], 10, (122, 78, 44))
    c.line([(66, 292), (234, 292)], 10, (122, 78, 44))
    # striped awning over the window
    for i in range(6):
        col = RED if i % 2 == 0 else CREAM
        x = 40 + i * 37
        c.poly([(x, 96), (x + 37, 96), (x + 31, 140), (x + 6, 140)], col)
        c.circle(x + 18.5, 140, 15.5, col)

    # shelf with jars and cups, right
    c.rrect(724, 238, 262, 18, 8, WOOD_D)
    for jx, jcol, jh in [(752, TEAL, 74), (818, RED, 92), (884, (232, 168, 60), 66)]:
        c.rrect(jx, 238 - jh, 52, jh, 10, jcol)
        c.rrect(jx - 3, 238 - jh - 14, 58, 16, 6, WOOD_D)
        c.ellipse(jx + 26, 238 - jh / 2, 15, 20, CREAM, 0.85)
    c.rrect(944, 196, 38, 42, 8, CREAM)
    c.outline_ellipse(988, 217, 13, 15, 7, CREAM, -1.2, 1.2)
    # menu board
    c.rrect(756, 292, 214, 128, 12, (58, 74, 70))
    c.rrect(756, 292, 214, 128, 12, INK, 0.0)
    for i, wd in enumerate([104, 118, 138]):
        c.line([(784, 330 + i * 34), (784 + wd, 330 + i * 34)], 9, CREAM, 0.9)
    bone(c, 922, 330, 34, 10, -0.4, (255, 214, 110))

    # string lights
    pts = []
    for i in range(61):
        t = i / 60
        pts.append((t * 1024, 26 + 58 * math.sin(math.pi * t)))
    c.line(pts, 4, INK, 0.65)
    for i in range(1, 12):
        t = i / 12
        x, y = t * 1024, 26 + 58 * math.sin(math.pi * t)
        c.circle(x, y + 16, 30, (255, 205, 105), 0.30)
        c.circle(x, y + 16, 11, (255, 220, 130))
        c.circle(x - 3, y + 12, 4, WHITE)

    # ---- Shiba body (behind the counter) ----
    c.outline_ellipse(222, 648, 58, 58, 40, ORANGE, -0.4, 4.4)   # curled tail
    c.circle(258, 606, 24, CREAM)
    c.ellipse(425, 716, 216, 178, ORANGE)               # torso
    c.poly([(300, 600), (550, 600), (592, 770), (258, 770)], TEAL)   # apron
    c.poly([(300, 600), (425, 600), (425, 770), (258, 770)], TEAL_D, 0.35)
    c.line([(330, 598), (372, 520)], 20, TEAL_D)        # straps
    c.line([(520, 598), (478, 520)], 20, TEAL_D)
    c.rrect(362, 652, 126, 80, 14, TEAL_L)              # pocket
    bone(c, 425, 692, 62, 17, -0.25, CREAM)
    c.poly([(362, 540), (488, 540), (425, 626)], RED)   # neckerchief
    c.circle(425, 548, 17, (168, 42, 36))

    c.ellipse(425, 592, 150, 34, INK, 0.14)             # chin shadow

    # ears
    c.poly([(252, 268), (282, 92), (398, 196)], ORANGE)
    c.poly([(452, 196), (572, 88), (604, 272)], ORANGE)
    c.poly([(282, 232), (300, 138), (362, 202)], PINK)
    c.poly([(490, 202), (556, 134), (576, 238)], PINK)
    c.line([(252, 268), (282, 92), (398, 196)], 9, ORANGE_D)
    c.line([(452, 196), (572, 88), (604, 272)], 9, ORANGE_D)

    # head
    c.ellipse(425, 382, 218, 198, ORANGE)
    c.ellipse(425, 330, 218, 150, ORANGE_L, 0.45)       # top light
    # cream cheeks / muzzle (the Shiba 'urajiro' marking)
    c.ellipse(425, 470, 168, 122, CREAM)
    c.ellipse(268, 428, 62, 88, CREAM)
    c.ellipse(582, 428, 62, 88, CREAM)
    c.poly([(425, 300), (478, 420), (372, 420)], CREAM, 0.0)
    c.ellipse(425, 496, 104, 78, PAPER)                 # muzzle
    # cheek blush
    c.ellipse(292, 478, 36, 20, PINK, 0.65)
    c.ellipse(558, 478, 36, 20, PINK, 0.65)

    # barista cap between the ears
    c.poly([(300, 238), (330, 168), (520, 168), (552, 238)], TEAL)
    c.ellipse(426, 240, 124, 24, TEAL_D)
    c.circle(426, 172, 15, TEAL_D)
    bone(c, 426, 206, 44, 12, -0.2, CREAM)

    # focused face: brows slanting down, eyes locked on the cup
    c.line([(300, 328), (380, 348)], 16, ORANGE_D)      # brows
    c.line([(550, 328), (470, 348)], 16, ORANGE_D)
    for ex in (348, 502):
        c.ellipse(ex, 392, 27, 34, WHITE)
        c.ellipse(ex + 11, 406, 19, 25, (40, 26, 20))    # pupil, down-right
        c.circle(ex + 17, 396, 6, WHITE)
        c.outline_ellipse(ex, 392, 27, 34, 6, INK, math.pi * 1.05, math.pi * 1.95)
    # nose and mouth, tongue tip of concentration
    c.ellipse(425, 474, 36, 26, (52, 34, 28))
    c.ellipse(412, 464, 12, 7, (120, 92, 82))
    c.line([(425, 500), (425, 524)], 7, INK)
    c.bezier((425, 524), (402, 544), (378, 540), (368, 522), 7, INK)
    c.bezier((425, 524), (448, 546), (476, 542), (486, 520), 7, INK)
    c.ellipse(492, 536, 20, 26, (240, 130, 140))        # tongue tip
    c.line([(492, 518), (492, 548)], 5, (205, 95, 110))

    # ---- counter / tabletop ----
    c.poly([(0, 752), (1024, 752), (1024, 1024), (0, 1024)], WOOD)
    for i in range(7):
        y = 752 + i * 42
        c.line([(0, y), (1024, y)], 4, WOOD_D, 0.38)
    for x in range(-200, 1200, 190):
        c.line([(x, 752), (x - 90, 1024)], 4, WOOD_D, 0.28)
    c.line([(0, 752), (1024, 752)], 10, WOOD_D)
    c.ellipse(712, 962, 252, 34, INK, 0.20)             # main cup shadow

    # queue of waiting cups, left
    small_cup(c, 108, 838, 0.92, TEAL)
    small_cup(c, 222, 852, 1.0, RED)
    small_cup(c, 336, 840, 0.92, (232, 168, 60))

    # left paw steadying on the counter
    c.line([(300, 672), (392, 792)], 60, ORANGE)
    c.ellipse(398, 806, 48, 30, CREAM)
    for dx in (-24, 0, 24):
        c.line([(398 + dx, 790), (398 + dx, 808)], 6, (196, 160, 128))

    # ---- the big cup, foreground right ----
    cx, cy = 712, 742                                    # coffee surface centre
    c.ellipse(cx, 952, 238, 40, PAPER)                   # saucer
    c.ellipse(cx, 944, 238, 40, (226, 214, 196))
    c.outline_ellipse(cx + 212, 842, 58, 66, 34, (206, 188, 164), -1.25, 1.25)
    c.outline_ellipse(cx + 208, 838, 58, 66, 28, PAPER, -1.25, 1.25)  # handle
    c.poly([(cx - 202, cy), (cx + 202, cy), (cx + 158, 928), (cx - 158, 928)], PAPER)
    c.poly([(cx + 60, cy), (cx + 202, cy), (cx + 158, 928), (cx + 40, 928)], (232, 220, 200))
    c.ellipse(cx, 928, 158, 26, PAPER)
    bone(c, cx, 852, 86, 23, -0.22, RED)                 # logo on the cup
    c.ellipse(cx, cy, 202, 74, PAPER)                    # rim
    c.ellipse(cx, cy, 188, 65, COFFEE)                   # coffee
    c.ellipse(cx - 60, cy - 12, 110, 34, COFFEE_D, 0.55)
    # the latte art: one perfect bone
    bone(c, cx + 4, cy + 8, 150, 27, -0.26, (196, 132, 76), 0.8)   # foam shadow
    bone(c, cx, cy + 2, 150, 27, -0.26, (255, 246, 226))
    c.circle(cx - 128, cy + 26, 9, (255, 246, 226), 0.9)  # foam dots
    c.circle(cx + 132, cy - 24, 8, (255, 246, 226), 0.9)
    c.circle(cx + 104, cy + 34, 6, (255, 246, 226), 0.8)

    # steam curls: one strong, one softer companion
    c.bezier((cx + 116, cy - 60), (cx + 70, cy - 118), (cx + 158, cy - 142),
             (cx + 118, cy - 204), 11, WHITE, 0.7)
    c.bezier((cx - 138, cy - 44), (cx - 176, cy - 92), (cx - 104, cy - 116),
             (cx - 140, cy - 166), 8, WHITE, 0.45)

    for bx, by, br in [(470, 946, 0.5), (512, 968, -0.4), (452, 982, 1.1)]:
        c.ellipse(bx, by, 17, 12, COFFEE_D, 1.0, br)
        c.line([(bx - 12 * math.cos(br), by - 12 * math.sin(br)),
                (bx + 12 * math.cos(br), by + 12 * math.sin(br))], 4, (74, 42, 24))

    # ---- right arm + steel pitcher, mid-pour ----
    c.line([(540, 664), (618, 612)], 62, ORANGE)
    # pitcher body, tilted toward the cup
    c.poly([(556, 540), (664, 584), (640, 688), (540, 652)], STEEL)
    c.poly([(610, 562), (664, 584), (640, 688), (596, 672)], STEEL_D, 0.7)
    c.ellipse(610, 562, 62, 24, STEEL_D, 1.0, 0.42)      # pitcher mouth
    c.ellipse(610, 562, 50, 17, (255, 246, 226), 1.0, 0.42)  # milk surface
    c.poly([(638, 586), (698, 634), (694, 646), (646, 652)], STEEL)  # spout
    c.outline_ellipse(552, 596, 34, 44, 15, STEEL_D, math.pi * 0.55, math.pi * 1.5)  # handle
    c.line([(576, 566), (562, 640)], 10, WHITE, 0.75)    # shine
    # paw gripping the handle
    c.ellipse(548, 606, 42, 36, CREAM)
    for dy in (-18, 2, 22):
        c.line([(522, 606 + dy), (548, 606 + dy)], 6, (196, 160, 128))

    # the pour: a steady stream into the bone, with splash ripples
    c.outline_ellipse(710, 736, 34, 12, 5, (255, 246, 226), 0, 2 * math.pi)
    c.outline_ellipse(710, 736, 20, 7, 5, (255, 246, 226), 0, 2 * math.pi)
    c.bezier((694, 640), (700, 676), (706, 700), (710, 732), 15, (246, 228, 196))
    c.bezier((694, 640), (700, 676), (706, 700), (710, 732), 8, (255, 252, 242))
    c.circle(710, 734, 12, (255, 246, 226))
    c.circle(688, 724, 5, (255, 246, 226), 0.9)
    c.circle(732, 722, 4, (255, 246, 226), 0.9)

    return c


def write_png(c, path):
    # box downsample 2x2
    raw = bytearray()
    px = c.px
    row = W * 3
    for y in range(OUT_H):
        raw.append(0)
        r0 = (2 * y) * row
        r1 = r0 + row
        for x in range(OUT_W):
            i = r0 + x * 6
            j = r1 + x * 6
            raw.append((px[i] + px[i + 3] + px[j] + px[j + 3]) >> 2)
            raw.append((px[i + 1] + px[i + 4] + px[j + 1] + px[j + 4]) >> 2)
            raw.append((px[i + 2] + px[i + 5] + px[j + 2] + px[j + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT_W, OUT_H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        size = write_png(canvas, path)
    except OSError:
        path = os.path.join(os.getcwd(), "output", "entry.png")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        size = write_png(canvas, path)
    print(f"wrote {path} {OUT_W}x{OUT_H} {size} bytes")


if __name__ == "__main__":
    main()
