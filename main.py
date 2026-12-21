# SPDX-License-Identifier: MIT
"""One Image: Rain Starts the Second the Laundry Goes Out.

A deterministic, offline, standard-library-only raster illustration.
The sun still shines on the left half of the yard while one small storm
cloud parks itself exactly over the fresh laundry.  The first fat drop
splashes on the white shirt; the owner, empty basket in hand, looks up
with the face of someone the sky has personally betrayed.

Writes one 1024x1024 PNG to /output/entry.png.
"""

import math
import os
import struct
import zlib

W = 1024
SS = 2                      # supersampling factor, downscaled at the end
CW = W * SS                 # canvas width/height in device pixels

# ---------------------------------------------------------------- canvas
canvas = bytearray(CW * CW * 3)


def _blend(x, y, rgb, alpha):
    i = (y * CW + x) * 3
    if alpha >= 255:
        canvas[i] = rgb[0]
        canvas[i + 1] = rgb[1]
        canvas[i + 2] = rgb[2]
    elif alpha > 0:
        inv = 255 - alpha
        canvas[i] = (rgb[0] * alpha + canvas[i] * inv) // 255
        canvas[i + 1] = (rgb[1] * alpha + canvas[i + 1] * inv) // 255
        canvas[i + 2] = (rgb[2] * alpha + canvas[i + 2] * inv) // 255


def _row_span(y, x0, x1, rgb, alpha):
    if y < 0 or y >= CW:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    if alpha >= 255:
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        canvas[i:i + n * 3] = bytes(rgb) * n
    else:
        for x in range(x0, x1 + 1):
            _blend(x, y, rgb, alpha)


def poly(points, rgb, alpha=255):
    """Scanline polygon fill; points are in 1024-space."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y_lo = max(0, int(math.floor(min(ys))))
    y_hi = min(CW - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y_lo, y_hi + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            _row_span(y, int(math.ceil(xs[k] - 0.5)),
                      int(math.floor(xs[k + 1] - 0.5)), rgb, alpha)


def ellipse(cx, cy, rx, ry, rgb, alpha=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y_lo = max(0, int(math.floor(cy - ry)))
    y_hi = min(CW - 1, int(math.ceil(cy + ry)))
    for y in range(y_lo, y_hi + 1):
        t = (y + 0.5 - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _row_span(y, int(math.ceil(cx - dx - 0.5)),
                  int(math.floor(cx + dx - 0.5)), rgb, alpha)


def circle(cx, cy, r, rgb, alpha=255):
    ellipse(cx, cy, r, r, rgb, alpha)


def rect(x0, y0, x1, y1, rgb, alpha=255):
    poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], rgb, alpha)


def rrect(x0, y0, x1, y1, r, rgb, alpha=255):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for a in range(a0, a0 + 91, 15):
            pts.append((cx + r * math.cos(math.radians(a)),
                        cy + r * math.sin(math.radians(a))))
    poly(pts, rgb, alpha)


def line(x1, y1, x2, y2, width, rgb, alpha=255):
    """Thick line segment with round caps."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], rgb, alpha)
    circle(x1, y1, width / 2, rgb, alpha)
    circle(x2, y2, width / 2, rgb, alpha)


def polyline(points, width, rgb, alpha=255):
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        line(x1, y1, x2, y2, width, rgb, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, rgb, alpha=255):
    steps = max(8, int(abs(a1 - a0) / 6))
    pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
            cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    polyline(pts, width, rgb, alpha)


def bez(p0, p1, p2, p3, steps=24):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def shape(points, rgb, outline, width=6, alpha=255):
    poly(points, rgb, alpha)
    polyline(points + [points[0]], width, outline, alpha)


def lerp(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


# ---------------------------------------------------------------- palette
INK = (36, 48, 68)
SKY_TOP = (106, 190, 240)
SKY_LOW = (214, 242, 253)
SUN = (255, 209, 46)
SUN_EDGE = (244, 160, 32)
GRASS_TOP = (96, 190, 105)
GRASS_LOW = (46, 138, 79)
FENCE = (238, 225, 196)
FENCE_D = (206, 188, 150)
CLOUD = (62, 76, 102)
CLOUD_D = (44, 56, 80)
CLOUD_L = (92, 108, 138)
RAIN = (64, 150, 220)
RAIN_L = (150, 205, 245)
WOOD = (150, 104, 62)
WOOD_D = (112, 74, 42)
PIN = (232, 190, 120)
SKIN = (243, 178, 131)
SKIN_D = (222, 150, 104)
HAIR = (52, 36, 30)


def background():
    for y in range(0, 800, 4):
        rect(0, y, W, y + 4, lerp(SKY_TOP, SKY_LOW, y / 800))
    # sun, still shining on the left half of the yard
    for a in range(0, 360, 30):
        r0, r1 = 92, 128 if (a // 30) % 2 == 0 else 112
        line(138 + r0 * math.cos(math.radians(a)),
             140 + r0 * math.sin(math.radians(a)),
             138 + r1 * math.cos(math.radians(a)),
             140 + r1 * math.sin(math.radians(a)), 13, SUN_EDGE)
    circle(138, 140, 84, SUN)
    circle(138, 140, 84, SUN_EDGE, 0)
    arc(138, 140, 84, 84, 0, 360, 6, SUN_EDGE)
    circle(112, 128, 9, INK)
    circle(164, 128, 9, INK)
    arc(138, 146, 34, 26, 15, 165, 7, INK)          # sun smirks
    circle(92, 158, 13, (255, 170, 90), 170)
    circle(184, 158, 13, (255, 170, 90), 170)
    # one innocent white cloud drifting away from the crime scene
    for cx, cy, rx, ry in ((330, 118, 78, 40), (282, 132, 52, 32),
                           (378, 134, 56, 30)):
        ellipse(cx, cy, rx, ry, (255, 255, 255))
    # fence
    rect(0, 688, W, 806, FENCE)
    for x in range(10, W, 86):
        rect(x, 676, x + 64, 806, FENCE)
        poly([(x, 676), (x + 32, 652), (x + 64, 676)], FENCE)
        line(x + 64, 668, x + 64, 806, 4, FENCE_D)
    rect(0, 716, W, 734, FENCE_D)
    rect(0, 772, W, 790, FENCE_D)
    # grass
    for y in range(800, W, 4):
        rect(0, y, W, y + 4, lerp(GRASS_TOP, GRASS_LOW, (y - 800) / 224))
    # the wet patch: only under the little cloud
    ellipse(730, 918, 330, 92, (34, 104, 78), 120)
    ellipse(730, 918, 250, 64, (28, 92, 72), 110)
    for x, y, s in ((90, 880, 1), (210, 950, 1), (340, 872, 1),
                    (470, 968, 1), (150, 1000, 1), (590, 900, 1)):
        for dx in (-12, 0, 12):
            line(x, y, x + dx, y - 30 * s, 6, (38, 128, 70))
    # dry flowers on the sunny side
    for x, y, c in ((120, 916, (255, 120, 150)), (262, 986, (255, 220, 80)),
                    (392, 926, (255, 150, 90)), (60, 990, (255, 220, 80))):
        for a in range(0, 360, 72):
            circle(x + 11 * math.cos(math.radians(a)),
                   y + 11 * math.sin(math.radians(a)), 9, c)
        circle(x, y, 7, (255, 240, 180))


def storm_cloud():
    bumps = [(520, 196, 118, 84), (640, 140, 150, 104), (782, 128, 158, 110),
             (912, 168, 128, 92), (700, 214, 210, 82), (560, 232, 130, 62),
             (880, 232, 140, 62)]
    for cx, cy, rx, ry in bumps:
        ellipse(cx, cy + 10, rx, ry, CLOUD_D)
    for cx, cy, rx, ry in bumps:
        ellipse(cx, cy, rx, ry, CLOUD)
    for cx, cy, rx, ry in ((620, 118, 110, 62), (790, 104, 118, 66),
                           (500, 176, 76, 48)):
        ellipse(cx, cy, rx, ry, CLOUD_L, 200)
    # a grumpy face on the cloud: it waited for this
    arc(700, 176, 30, 20, 200, 340, 9, CLOUD_D)
    arc(812, 176, 30, 20, 200, 340, 9, CLOUD_D)
    line(662, 138, 724, 158, 11, CLOUD_D)
    line(850, 138, 788, 158, 11, CLOUD_D)
    arc(756, 232, 42, 24, 20, 160, 9, CLOUD_D)      # smug little smile


def clothesline():
    for x in (78, 952):
        rect(x - 11, 330, x + 11, 812, WOOD)
        rect(x - 11, 330, x - 3, 812, WOOD_D)
        rect(x - 52, 322, x + 52, 342, WOOD)
        circle(x, 322, 13, WOOD_D)
    pts = bez((78, 338), (360, 398), (660, 398), (952, 338), 40)
    polyline(pts, 6, INK)
    return pts


def pin(x, y):
    rrect(x - 8, y - 16, x + 8, y + 26, 6, PIN)
    line(x, y - 14, x, y + 24, 4, WOOD_D)
    circle(x, y + 2, 5, WOOD_D)


def dress(x, y):
    pts = ([(x, y), (x + 34, y)] + bez((x + 34, y), (x + 44, y + 70),
           (x + 74, y + 120), (x + 88, y + 196)) +
           bez((x + 88, y + 196), (x + 44, y + 222), (x - 44, y + 222),
               (x - 88, y + 196)) +
           bez((x - 88, y + 196), (x - 74, y + 120), (x - 44, y + 70),
               (x - 34, y)) + [(x - 34, y)])
    shape(pts, (255, 107, 107), INK)
    polyline(bez((x - 80, y + 178), (x - 30, y + 202), (x + 30, y + 202),
                 (x + 80, y + 178)), 10, (255, 255, 255))
    for dx, dy in ((-38, 96), (26, 76), (-8, 140), (44, 138)):
        circle(x + dx, y + dy, 11, (255, 255, 255), 220)
    pin(x - 26, y - 4)
    pin(x + 26, y - 4)


def towel(x, y):
    shape([(x, y), (x + 118, y + 8), (x + 112, y + 208), (x - 6, y + 198)],
          (255, 205, 64), INK)
    for i, c in enumerate(((255, 140, 66), (255, 255, 255), (255, 140, 66))):
        yy = y + 146 + i * 20
        poly([(x - 4, yy), (x + 114, yy + 8), (x + 113, yy + 20),
              (x - 5, yy + 12)], c)
    line(x + 38, y + 14, x + 34, y + 140, 5, (226, 170, 40))
    line(x + 80, y + 16, x + 78, y + 142, 5, (226, 170, 40))
    pin(x + 14, y - 4)
    pin(x + 102, y + 2)


def hero_shirt(x, y):
    """The white shirt: hung one second ago, already spotted."""
    pts = ([(x - 58, y), (x + 58, y), (x + 128, y + 52), (x + 104, y + 118),
            (x + 66, y + 96), (x + 66, y + 236), (x - 66, y + 236),
            (x - 66, y + 96), (x - 104, y + 118), (x - 128, y + 52)])
    shape(pts, (252, 253, 255), INK, 7)
    arc(x, y + 2, 40, 26, 8, 172, 7, INK)           # collar
    line(x - 66, y + 96, x - 40, y + 130, 5, (196, 210, 226))
    line(x + 66, y + 96, x + 40, y + 130, 5, (196, 210, 226))
    line(x - 66, y + 218, x + 66, y + 218, 5, (196, 210, 226))
    # wet blotches spreading from the first hits
    for cx, cy, rx, ry, a in ((x + 6, y + 128, 52, 40, 105),
                               (x - 34, y + 104, 30, 24, 90),
                               (x + 42, y + 168, 34, 30, 95),
                               (x - 12, y + 188, 40, 28, 85),
                               (x + 96, y + 84, 24, 18, 90)):
        ellipse(cx, cy, rx, ry, (116, 168, 214), a)
    for dx in (-44, 0, 48):                          # drips off the hem
        line(x + dx, y + 238, x + dx, y + 262, 6, RAIN)
        circle(x + dx, y + 270, 7, RAIN)
    pin(x - 44, y - 6)
    pin(x + 44, y - 6)


def pants(x, y):
    pts = [(x, y), (x + 112, y), (x + 104, y + 226), (x + 62, y + 226),
           (x + 56, y + 104), (x + 48, y + 226), (x + 6, y + 226)]
    shape(pts, (38, 166, 154), INK)
    rect(x + 2, y, x + 110, y + 26, (28, 132, 122))
    line(x + 56, y + 30, x + 56, y + 100, 5, (28, 132, 122))
    for dx, dy in ((26, 90), (82, 130), (30, 176)):
        ellipse(x + dx, y + dy, 17, 13, (90, 190, 205), 150)
    pin(x + 16, y - 6)
    pin(x + 96, y - 6)


def socks(x, y):
    for dx, c in ((0, (255, 140, 180)), (58, (120, 170, 255))):
        pts = [(x + dx, y), (x + dx + 34, y), (x + dx + 34, y + 62),
               (x + dx + 56, y + 84), (x + dx + 50, y + 112),
               (x + dx + 6, y + 108), (x + dx, y + 78)]
        shape(pts, c, INK, 5)
        rect(x + dx + 1, y + 12, x + dx + 33, y + 26, (255, 255, 255))
        pin(x + dx + 17, y - 6)


def owner(cx):
    """Foreground right: empty basket, slumped shoulders, betrayed face."""
    # body: coral top, slumped
    pts = (bez((cx - 118, 1024), (cx - 126, 900), (cx - 104, 828),
               (cx - 52, 792)) +
           bez((cx - 52, 792), (cx, 772), (cx + 52, 792), (cx + 58, 800)) +
           bez((cx + 58, 800), (cx + 112, 836), (cx + 128, 910),
               (cx + 122, 1024)))
    shape(pts, (240, 84, 84), INK, 7)
    polyline(bez((cx - 96, 880), (cx - 40, 906), (cx + 44, 906),
                 (cx + 100, 876)), 6, (204, 60, 60))
    # arms reaching down in front of the body to the basket handles
    for sx, hx in ((-92, -116), (96, 118)):
        arm = bez((cx + sx, 846), (cx + sx * 1.35, 896),
                  (cx + hx, 928), (cx + hx, 956))
        polyline(arm, 46, INK)
        polyline(arm, 34, SKIN)
        circle(cx + hx, 958, 23, SKIN)
        arc(cx + hx, 958, 23, 23, 0, 360, 5, INK)
    # sleeves
    circle(cx - 94, 842, 34, (240, 84, 84))
    circle(cx + 98, 846, 34, (240, 84, 84))
    arc(cx - 94, 842, 34, 34, 0, 360, 6, INK)
    arc(cx + 98, 846, 34, 34, 0, 360, 6, INK)
    # neck + head
    rect(cx - 26, 748, cx + 26, 806, SKIN_D)
    circle(cx - 96, 684, 22, SKIN)                  # ears
    circle(cx + 96, 684, 22, SKIN)
    ellipse(cx, 676, 98, 106, SKIN)
    arc(cx, 676, 98, 106, 0, 360, 6, INK)
    # hair: cap + bun, one strand escaping
    circle(cx + 66, 566, 40, HAIR)
    arc(cx + 66, 566, 40, 40, 0, 360, 6, INK)
    pts = (bez((cx - 98, 668), (cx - 104, 566), (cx - 40, 566), (cx, 578)) +
           bez((cx, 578), (cx + 52, 560), (cx + 100, 596), (cx + 98, 668)) +
           bez((cx + 98, 668), (cx + 60, 612), (cx + 20, 626), (cx - 6, 606)) +
           bez((cx - 6, 606), (cx - 44, 630), (cx - 78, 618), (cx - 98, 668)))
    shape(pts, HAIR, INK, 6)
    polyline(bez((cx - 70, 600), (cx - 104, 576), (cx - 122, 596),
                 (cx - 112, 628)), 9, HAIR)
    # the face: brows up in the middle, eyes on the cloud, flat mouth
    line(cx - 62, 648, cx - 16, 630, 10, HAIR)
    line(cx + 62, 648, cx + 16, 630, 10, HAIR)
    for ex in (cx - 40, cx + 40):
        ellipse(ex, 676, 21, 24, (255, 255, 255))
        arc(ex, 676, 21, 24, 0, 360, 5, INK)
        circle(ex - 5, 664, 10, INK)                # pupils up-left, at it
        circle(ex - 8, 660, 3, (255, 255, 255))
        arc(ex, 668, 22, 18, 190, 350, 6, SKIN_D)   # heavy lids
    polyline([(cx - 4, 692), (cx + 6, 712), (cx - 4, 720)], 6, SKIN_D)
    circle(cx - 66, 722, 17, (244, 140, 120), 150)
    circle(cx + 66, 722, 17, (244, 140, 120), 150)
    polyline([(cx - 34, 752), (cx - 12, 744), (cx + 12, 752),
              (cx + 34, 744)], 8, (150, 70, 60))    # flat wavy mouth
    # one fat drop has already found her forehead
    splash(cx - 62, 608, 0.5)
    # empty laundry basket held in front
    bx, by = cx, 952
    pts = [(bx - 132, by), (bx + 132, by), (bx + 108, by + 78),
           (bx - 108, by + 78)]
    shape(pts, (216, 170, 106), INK, 7)
    ellipse(bx, by - 6, 128, 20, (120, 84, 48))     # empty inside
    ellipse(bx, by - 8, 112, 14, (96, 64, 36))
    rrect(bx - 142, by - 18, bx + 142, by + 10, 12, (232, 190, 120), 0)
    arc(bx, by - 4, 140, 22, 0, 180, 12, (232, 190, 120))
    arc(bx, by - 4, 140, 22, 0, 360, 6, INK)
    polyline([(bx - 142, by - 18), (bx + 142, by - 18), (bx + 142, by + 10),
              (bx - 142, by + 10), (bx - 142, by - 18)], 6, INK)
    for i in range(-4, 5):                          # basket slots
        for j in range(2):
            rrect(bx + i * 28 - 9, by + 18 + j * 28,
                  bx + i * 28 + 9, by + 34 + j * 28, 7, (168, 122, 70))
    pin(bx - 128, by - 30)                          # last pin, unused
    for hx in (bx - 126, bx + 126):                 # hands gripping the rim
        circle(hx, by + 2, 21, SKIN)
        arc(hx, by + 2, 21, 21, 0, 360, 5, INK)
        line(hx - 10, by - 6, hx - 10, by + 12, 4, SKIN_D)
        line(hx + 2, by - 8, hx + 2, by + 14, 4, SKIN_D)


def teardrop(cx, cy, s, rgb=RAIN, alpha=255):
    pts = (bez((cx, cy - 46 * s), (cx + 26 * s, cy - 6 * s),
               (cx + 30 * s, cy + 16 * s), (cx, cy + 34 * s)) +
           bez((cx, cy + 34 * s), (cx - 30 * s, cy + 16 * s),
               (cx - 26 * s, cy - 6 * s), (cx, cy - 46 * s)))
    poly(pts, rgb, alpha)
    ellipse(cx - 10 * s, cy + 12 * s, 7 * s, 12 * s, RAIN_L, 220)


def splash(cx, cy, s=1.0):
    for a in (-70, -40, -12, 16, 44, 72):
        x2 = cx + 52 * s * math.sin(math.radians(a))
        y2 = cy - 46 * s * math.cos(math.radians(a)) - 8 * s
        line(cx, cy, x2, y2, 7 * s, RAIN)
        circle(x2, y2, 8 * s, RAIN)
    ellipse(cx, cy + 4 * s, 34 * s, 10 * s, RAIN_L, 200)


def rain():
    # first rain only: slanted streaks strictly under the little cloud
    drops = []
    seed = 7
    for i in range(64):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = 470 + seed % 520
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 268 + seed % 560
        drops.append((x, y, 34 + (seed >> 8) % 34))
    for x, y, ln in drops:
        if ((x - 828) / 112) ** 2 + ((y - 676) / 122) ** 2 < 1:
            continue                                # keep her face readable
        line(x, y, x - ln * 0.28, y + ln, 6, RAIN, 215)
        line(x - 3, y + 4, x - 3 - ln * 0.28, y + ln - 6, 2, RAIN_L, 200)
    # a few fat first drops, mid-fall
    teardrop(618, 316, 0.85)
    teardrop(880, 380, 0.75)
    teardrop(742, 300, 0.65)
    teardrop(500, 330, 0.6)
    # splashes where they land: shirt, pants, grass
    splash(532, 498, 1.05)                          # the hero hit
    splash(700, 452, 0.55)
    splash(596, 896, 0.8)
    splash(668, 986, 0.6)
    for cx, cy in ((640, 940), (830, 890), (520, 950)):
        arc(cx, cy, 30, 10, 0, 360, 5, RAIN_L, 190)
        arc(cx, cy, 17, 6, 0, 360, 4, RAIN_L, 170)


def draw():
    background()
    clothesline()
    dress(196, 368)
    towel(300, 378)
    hero_shirt(528, 372)
    pants(648, 376)
    socks(806, 356)
    owner(828)
    storm_cloud()
    rain()
    # the single biggest drop, caught a hair above the white shirt
    teardrop(528, 428, 0.95)


def downscale():
    out = bytearray(W * W * 3)
    for y in range(W):
        row0 = (2 * y) * CW * 3
        row1 = (2 * y + 1) * CW * 3
        base = y * W * 3
        for x in range(W):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = base + 3 * x
            out[o] = (canvas[i0] + canvas[i0 + 3] + canvas[i1]
                      + canvas[i1 + 3]) >> 2
            out[o + 1] = (canvas[i0 + 1] + canvas[i0 + 4] + canvas[i1 + 1]
                          + canvas[i1 + 4]) >> 2
            out[o + 2] = (canvas[i0 + 2] + canvas[i0 + 5] + canvas[i1 + 2]
                          + canvas[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    scan = b"".join(b"\x00" + raw[y * W * 3:(y + 1) * W * 3]
                    for y in range(W))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    raw = downscale()
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        probe = os.path.join(out_dir, ".probe")
        with open(probe, "wb") as fh:
            fh.write(b"x")
        os.remove(probe)
    except OSError:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "output")
        os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, raw)
    print(f"wrote {path} {W}x{W} {size} bytes")


if __name__ == "__main__":
    main()
