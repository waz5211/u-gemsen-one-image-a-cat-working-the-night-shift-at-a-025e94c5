#!/usr/bin/env python3
"""Night Shift Miso - a cat cashier at 3:07 a.m.

Pure-stdlib renderer: draws the scene into a supersampled pixel buffer
with span-based shape rasterisers, box-downsamples to 1024x1024 and
writes a PNG to /output/entry.png (no third-party dependencies).
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S           # internal canvas
OUT = 1024

# ---------------------------------------------------------------- canvas
rows = [bytearray(W * 3) for _ in range(H)]


def _span(y, x0, x1, col, alpha=255):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    r = rows[y]
    if alpha >= 255:
        r[x0 * 3:(x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        cr, cg, cb = col
        for x in range(x0, x1 + 1):
            i = x * 3
            r[i] = int(cr * a + r[i] * ia)
            r[i + 1] = int(cg * a + r[i + 1] * ia)
            r[i + 2] = int(cb * a + r[i + 2] * ia)


def rect(x, y, w, h, col, alpha=255):
    for yy in range(int(y * S), int((y + h) * S)):
        _span(yy, x * S, (x + w) * S - 1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255, y0=None, y1=None):
    top = int((cy - ry) * S)
    bot = int((cy + ry) * S)
    if y0 is not None:
        top = max(top, int(y0 * S))
    if y1 is not None:
        bot = min(bot, int(y1 * S))
    for yy in range(top, bot + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, (cx - dx) * S, (cx + dx) * S, col, alpha)


def ellipse_outline(cx, cy, rx, ry, wdt, col, alpha=255):
    irx, iry = rx - wdt, ry - wdt
    for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        ti = ((yy / S) - cy) / iry if iry > 0 else 2
        if abs(ti) < 1:
            di = irx * math.sqrt(1 - ti * ti)
            _span(yy, (cx - dx) * S, (cx - di) * S, col, alpha)
            _span(yy, (cx + di) * S, (cx + dx) * S, col, alpha)
        else:
            _span(yy, (cx - dx) * S, (cx + dx) * S, col, alpha)


def rrect(x, y, w, h, rad, col, alpha=255):
    rad = min(rad, w / 2, h / 2)
    rect(x + rad, y, w - 2 * rad, h, col, alpha)
    rect(x, y + rad, w, h - 2 * rad, col, alpha)
    for cx, cy in ((x + rad, y + rad), (x + w - rad, y + rad),
                   (x + rad, y + h - rad), (x + w - rad, y + h - rad)):
        ellipse(cx, cy, rad, rad, col, alpha)


def rrect_outline(x, y, w, h, rad, wdt, col, alpha=255):
    rrect(x, y, w, h, rad, col, alpha)
    # caller paints the interior; this helper only used via paint-over


def poly(points, col, alpha=255):
    ys = [p[1] for p in points]
    n = len(points)
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        yv = yy / S
        xs = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= yv < y2) or (y2 <= yv < y1):
                xs.append(x1 + (yv - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, xs[i] * S, xs[i + 1] * S, col, alpha)


def line(x1, y1, x2, y2, wdt, col, alpha=255):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist * S))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                wdt / 2, wdt / 2, col, alpha)


def polyline(points, wdt, col, alpha=255):
    for a, b in zip(points, points[1:]):
        line(a[0], a[1], b[0], b[1], wdt, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, wdt, col, alpha=255):
    steps = 60
    pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
            cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    polyline(pts, wdt, col, alpha)


# ------------------------------------------------------------------- font
FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'X': "10001 10001 01010 00100 01010 10001 10001",
    'W': "10001 10001 10001 10101 10101 11011 10001",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    '0': "01110 10001 10011 10101 11001 10001 01110",
    '1': "00100 01100 00100 00100 00100 00100 01110",
    '2': "01110 10001 00001 00110 01000 10000 11111",
    '3': "11111 00010 00100 00010 00001 10001 01110",
    '4': "00010 00110 01010 10010 11111 00010 00010",
    '5': "11111 10000 11110 00001 00001 10001 01110",
    '6': "00110 01000 10000 11110 10001 10001 01110",
    '7': "11111 00001 00010 00100 01000 01000 01000",
    '8': "01110 10001 10001 01110 10001 10001 01110",
    '9': "01110 10001 10001 01111 00001 00010 01100",
    '.': "00000 00000 00000 00000 00000 01100 01100",
    ':': "00000 01100 01100 00000 01100 01100 00000",
    '$': "00100 01111 10100 01110 00101 11110 00100",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    '-': "00000 00000 00000 01110 00000 00000 00000",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text_width(s, px):
    return len(s) * 6 * px - px


def text(s, cx, y, px, col, alpha=255):
    """Draw text centred horizontally on cx, top edge at y. px = cell size."""
    x = cx - text_width(s, px) / 2
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split()
        for gy, rowbits in enumerate(glyph):
            for gx, bit in enumerate(rowbits):
                if bit == '1':
                    rect(x + gx * px, y + gy * px, px, px, col, alpha)
        x += 6 * px


# ---------------------------------------------------------------- palette
INK = (43, 32, 40)
WALL_TOP = (18, 58, 74)
WALL_BOT = (27, 99, 102)
CREAM = (255, 243, 214)
ORANGE = (245, 154, 62)
ORANGE_D = (214, 110, 38)
ORANGE_L = (255, 190, 110)
PINK = (255, 105, 150)
TEAL = (0, 150, 150)
TEAL_D = (0, 105, 112)
YELLOW = (255, 205, 66)
RED = (232, 64, 64)
WHITE = (255, 255, 255)


def blend(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw():
    # ---- wall gradient + warm light pool
    for yy in range(0, 1024):
        rect(0, yy, 1024, 1, blend(WALL_TOP, WALL_BOT, yy / 1024))
    ellipse(512, 430, 520, 430, (255, 214, 140), alpha=22)
    ellipse(512, 430, 360, 300, (255, 220, 160), alpha=18)

    # ---- ceiling fluorescent tubes
    for tx in (150, 512, 874):
        rect(tx - 4, 0, 8, 34, INK)
        rrect(tx - 130, 34, 260, 26, 13, INK)
        rrect(tx - 122, 39, 244, 16, 8, (255, 250, 220))
        ellipse(tx, 86, 150, 34, (255, 240, 190), alpha=42)

    # ---- hanging sign
    line(430, 60, 430, 96, 5, INK)
    line(594, 60, 594, 96, 5, INK)
    rrect(392, 92, 240, 58, 14, INK)
    rrect(398, 98, 228, 46, 10, (255, 122, 89))
    text("NIGHT MART", 512, 112, 3.4, WHITE)

    # ---- window (left): night street + neon
    rrect(34, 118, 308, 452, 18, INK)
    rrect(46, 130, 284, 428, 12, (16, 28, 66))
    for i in range(28):  # stars
        sx = 62 + (i * 83) % 252
        sy = 148 + (i * 47) % 190
        ellipse(sx, sy, 3, 3, (255, 246, 200))
    ellipse(272, 196, 40, 40, (255, 232, 150))          # moon
    ellipse(292, 182, 36, 36, (16, 28, 66))
    for bx, bw, bh in ((52, 62, 190), (122, 52, 140), (238, 84, 220)):
        rect(bx, 558 - bh, bw, bh, (10, 18, 44))        # buildings
        for wy in range(558 - bh + 16, 540, 30):
            for wx in range(bx + 10, bx + bw - 12, 22):
                if (wx * 7 + wy * 3) % 5:
                    rect(wx, wy, 11, 14, (255, 205, 110))
    rect(46, 516, 284, 42, (24, 34, 74))                # street
    line(60, 540, 316, 540, 5, (255, 220, 130))
    rect(186, 130, 8, 428, INK)                        # mullion
    # neon OPEN sign
    ellipse(188, 316, 128, 86, PINK, alpha=46)
    rrect(96, 262, 184, 108, 16, (30, 16, 44))
    rrect(102, 268, 172, 96, 12, (30, 16, 44))
    for off in (3, -3):
        text("OPEN", 188 + off, 282, 7, PINK, alpha=110)
    text("OPEN", 188, 282, 7, (255, 190, 215))
    text("24H", 188, 340, 4, (140, 240, 255))

    # ---- shelves (right): snacks, bottles, cans
    rrect(682, 118, 308, 452, 18, INK)
    rrect(694, 130, 284, 428, 12, (255, 236, 196))
    rrect(694, 130, 284, 44, 12, TEAL)
    text("SNACKS", 836, 140, 4.2, WHITE)
    palette = [(232, 64, 64), (255, 170, 40), (70, 180, 110), (70, 140, 230),
               (170, 100, 220), (255, 105, 150), (40, 190, 190)]
    for shelf in range(3):
        sy = 286 + shelf * 112
        for i in range(5):
            px = 712 + i * 54
            col = palette[(i + shelf * 2) % len(palette)]
            if shelf == 1:                              # bottles
                rect(px + 14, sy - 78, 16, 20, col)
                rrect(px + 4, sy - 60, 36, 60, 9, col)
                rect(px + 4, sy - 34, 36, 20, WHITE)
                ellipse(px + 22, sy - 24, 8, 6, col)
                rect(px + 15, sy - 86, 14, 10, INK)
            elif shelf == 2:                            # cans
                rrect(px + 3, sy - 56, 38, 56, 7, col)
                ellipse(px + 22, sy - 56, 19, 6, (220, 226, 232))
                rect(px + 3, sy - 34, 38, 16, WHITE)
                ellipse(px + 22, sy - 26, 8, 6, col)
            else:                                       # packets
                rrect(px, sy - 74, 44, 74, 8, col)
                rect(px, sy - 74, 44, 12, blend(col, INK, 0.25))
                ellipse(px + 22, sy - 34, 14, 14, WHITE)
                ellipse(px + 22, sy - 34, 8, 8, YELLOW)
        rect(694, sy, 284, 12, TEAL_D)
    rect(694, 546, 284, 12, TEAL_D)

    # ---- wall clock 3:07
    ellipse(620, 196, 52, 52, INK)
    ellipse(620, 196, 45, 45, CREAM)
    for k in range(12):
        a = math.radians(k * 30)
        line(620 + 36 * math.sin(a), 196 - 36 * math.cos(a),
             620 + 42 * math.sin(a), 196 - 42 * math.cos(a), 4, INK)
    line(620, 196, 646, 196, 8, INK)                    # hour -> 3
    a = math.radians(42)                                # minute -> 7
    line(620, 196, 620 + 36 * math.sin(a), 196 - 36 * math.cos(a), 6, RED)
    ellipse(620, 196, 6, 6, INK)


    # ---- cat body: uniform vest over white shirt
    rrect(352, 556, 320, 210, 70, INK)
    rrect(360, 562, 304, 198, 64, TEAL)
    poly([(462, 562), (562, 562), (512, 668)], WHITE)   # shirt V
    poly([(462, 562), (512, 668), (486, 760), (420, 760), (404, 600)], TEAL_D)
    poly([(562, 562), (512, 668), (538, 760), (604, 760), (620, 600)], TEAL_D)
    for by in (690, 726):
        ellipse(512, by, 8, 8, YELLOW)
    rrect(576, 668, 52, 44, 8, TEAL_D)                  # pocket + pen
    line(608, 676, 620, 646, 8, RED)

    # ---- ears
    for sgn in (-1, 1):
        cx = 512 + sgn * 138
        poly([(cx - 74, 372), (cx + sgn * 26, 196), (cx + 78, 348)], INK)
        poly([(cx - 60, 360), (cx + sgn * 24, 222), (cx + 64, 342)], ORANGE)
        poly([(cx - 34, 348), (cx + sgn * 20, 258), (cx + 40, 336)], PINK)

    # ---- head
    ellipse(512, 446, 196, 172, INK)
    ellipse(512, 446, 186, 162, ORANGE)
    ellipse(512, 522, 104, 74, (255, 232, 196))         # muzzle patch
    for dx, dy in ((-64, -128), (0, -140), (64, -128)):  # forehead stripes
        line(512 + dx, 446 + dy, 512 + dx * 0.9, 446 + dy + 44, 15, ORANGE_D)
    for sgn in (-1, 1):                                 # cheek stripes
        for k in range(2):
            line(512 + sgn * 176, 452 + k * 40,
                 512 + sgn * 132, 462 + k * 40, 13, ORANGE_D)
    # cap between the ears
    ellipse(512, 330, 118, 78, INK, y1=356)
    ellipse(512, 330, 110, 71, TEAL, y1=350)
    ellipse(512, 356, 132, 26, INK)
    ellipse(512, 352, 132, 24, TEAL_D)
    ellipse(512, 318, 30, 30, WHITE)                    # cap badge: fish
    ellipse(506, 318, 15, 10, (255, 122, 89))
    poly([(518, 318), (534, 307), (534, 329)], (255, 122, 89))
    ellipse(499, 315, 3, 3, INK)
    # sleepy eyes: amber, heavy lids, eye bags
    for sgn in (-1, 1):
        ex = 512 + sgn * 78
        ellipse(ex, 448, 40, 44, INK)
        ellipse(ex, 448, 34, 38, (255, 196, 64))
        ellipse(ex, 456, 11, 26, INK)
        ellipse(ex - 12, 432, 8, 8, WHITE)
        ellipse(ex, 418, 46, 38, ORANGE, y1=444)        # drooping lid
        polyline([(ex - 36, 436), (ex - 12, 446), (ex + 12, 446), (ex + 36, 436)], 8, INK)
        arc(ex, 470, 34, 26, 25, 155, 6, ORANGE_D)      # eye bag
        line(ex - 32, 398, ex + 32, 398, 10, ORANGE_D)  # tired brow
    ellipse(512, 512, 17, 12, (232, 92, 120))           # nose
    arc(494, 520, 19, 15, 10, 150, 7, INK)              # mouth (cat w)
    arc(530, 520, 19, 15, 30, 170, 7, INK)
    for sgn in (-1, 1):                                 # whiskers + blush
        for k, dy in enumerate((-14, 4, 22)):
            line(512 + sgn * 62, 508 + dy, 512 + sgn * 168, 492 + dy * 2,
                 5, (255, 250, 238))
        ellipse(512 + sgn * 132, 512, 30, 17, PINK, alpha=110)

    # ---- speech bubble
    poly([(312, 252), (392, 330), (344, 318)], INK)
    poly([(316, 254), (386, 324), (346, 314)], WHITE)
    ellipse(238, 216, 102, 58, INK)
    ellipse(238, 216, 94, 50, WHITE)
    text("NEXT...", 238, 202, 4.2, INK)

    # ---- counter
    rect(0, 742, 1024, 282, (13, 84, 92))
    for px in range(64, 1024, 170):
        rrect(px, 800, 128, 190, 16, (17, 98, 106))
    rect(0, 742, 1024, 14, PINK)
    rrect(-10, 706, 1044, 44, 16, INK)
    rrect(-10, 712, 1044, 32, 14, (255, 238, 205))
    rrect(312, 838, 400, 86, 18, INK)                   # counter sign
    rrect(320, 846, 384, 70, 14, CREAM)
    text("OPEN ALL NIGHT", 512, 872, 4.2, TEAL_D)
    for px, py in ((238, 872), (786, 872)):             # paw prints
        ellipse(px, py + 12, 17, 14, PINK)
        for dx in (-20, -7, 7, 20):
            ellipse(px + dx, py - 10, 7, 9, PINK)

    # ---- arms over the counter
    line(392, 640, 300, 716, 74, INK)                   # left arm to bell
    line(392, 640, 300, 716, 58, ORANGE)
    line(632, 640, 736, 678, 74, INK)                   # right arm to scanner
    line(632, 640, 736, 678, 58, ORANGE)
    for k in range(3):
        line(660 + k * 26, 648 + k * 16, 676 + k * 26, 676 + k * 16, 11, ORANGE_D)

    rrect(540, 606, 88, 42, 8, INK)                     # name tag
    rrect(544, 610, 80, 34, 6, YELLOW)
    text("MISO", 584, 618, 3.4, INK)

    # ---- cash register (left) with the joke on screen
    poly([(206, 706), (224, 560), (330, 560), (316, 706)], INK)
    poly([(216, 700), (232, 572), (320, 572), (308, 700)], (52, 64, 84))
    rrect(238, 584, 76, 62, 8, (18, 46, 40))
    text("TUNA", 276, 594, 2.6, (120, 255, 170))
    text("$0.00", 276, 620, 2.4, (120, 255, 170))
    for r in range(3):
        for c in range(4):
            ellipse(238 + c * 24, 664 + r * 16, 7, 5, (200, 214, 226))
    poly([(226, 590), (198, 516), (232, 506), (258, 582)], INK)   # receipt
    poly([(230, 586), (204, 522), (230, 514), (254, 578)], WHITE)
    for k in range(3):
        line(216 + k * 3, 562 - k * 14, 238 + k * 3, 556 - k * 14, 4, (170, 180, 190))

    # ---- coffee cup + onigiri + service bell
    poly([(116, 640), (176, 640), (168, 716), (124, 716)], INK)
    poly([(122, 646), (170, 646), (163, 710), (129, 710)], WHITE)
    rect(124, 668, 44, 24, (196, 130, 80))
    rrect(112, 628, 68, 16, 7, INK)
    polyline([(136, 622), (128, 604), (140, 588), (132, 570)], 6, (220, 240, 245))
    polyline([(160, 622), (152, 604), (164, 588), (156, 570)], 6, (220, 240, 245))
    poly([(472, 716), (520, 646), (568, 716)], INK)     # onigiri
    poly([(480, 712), (520, 656), (560, 712)], WHITE)
    rrect(502, 682, 36, 32, 5, (28, 60, 52))
    ellipse(286, 712, 40, 10, INK)                      # bell
    ellipse(286, 706, 34, 26, YELLOW, y1=712)
    ellipse(286, 678, 8, 8, INK)
    ellipse(272, 694, 9, 6, (255, 240, 180))

    # ---- tuna can + scanner in paw, red beam
    rrect(812, 640, 96, 76, 10, INK)
    rrect(818, 646, 84, 64, 8, (70, 140, 230))
    ellipse(860, 646, 42, 11, (220, 226, 232))
    ellipse(860, 646, 30, 7, (180, 190, 202))
    ellipse(852, 680, 20, 13, WHITE)                    # fish on label
    poly([(868, 680), (888, 667), (888, 693)], WHITE)
    ellipse(843, 677, 3, 3, INK)
    text("TUNA", 860, 696, 2.2, WHITE)
    poly([(724, 640), (796, 612), (822, 648), (760, 700), (728, 692)], INK)
    poly([(732, 642), (794, 620), (812, 646), (758, 690), (734, 684)],
         (52, 64, 84))
    rrect(786, 622, 26, 20, 5, RED)                     # scanner window
    poly([(812, 632), (902, 640), (902, 668), (812, 646)], RED, alpha=90)
    for k in range(4):
        line(824 + k * 20, 634, 824 + k * 20, 662, 5, RED, alpha=170)
    ellipse(732, 670, 44, 32, INK)                      # paw gripping scanner
    ellipse(732, 666, 38, 27, ORANGE_L)
    ellipse(300, 720, 46, 28, INK)
    ellipse(300, 716, 40, 23, ORANGE_L)
    for px in (282, 300, 318):
        line(px, 702, px, 718, 5, ORANGE_D)
    for px in (716, 732, 748):
        line(px, 652, px, 668, 5, ORANGE_D)

    # ---- soft vignette corners
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        ellipse(cx, cy, 280, 280, (8, 20, 34), alpha=34)


def encode_png():
    """Box-downsample S x S blocks and encode a 1024x1024 RGB PNG."""
    raw = bytearray()
    for y in range(OUT):
        raw.append(0)
        top, bot = rows[y * S], rows[y * S + 1]
        for x in range(OUT):
            i = x * S * 3
            for c in range(3):
                raw.append((top[i + c] + top[i + 3 + c] +
                            bot[i + c] + bot[i + 3 + c] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    draw()
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(encode_png())
    except OSError:
        out = os.path.join(os.getcwd(), "output", "entry.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(encode_png())
    print("wrote", out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
