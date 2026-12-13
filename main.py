#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot hoists its first (lopsided) sourdough.

Pure stdlib rasterizer: vector shapes drawn at 2x supersampling, box
downscaled to 1024x1024, PNG written with zlib+struct. Deterministic.
"""
import math
import os
import random
import struct
import sys
import zlib

S = 2                # supersampling factor
W = 1024 * S
H = 1024 * S
px = bytearray(W * H * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def put(x, y, col, alpha=1.0):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            px[i] = clamp(col[0]); px[i + 1] = clamp(col[1]); px[i + 2] = clamp(col[2])
        elif alpha > 0:
            a = alpha; b = 1.0 - a
            px[i] = clamp(px[i] * b + col[0] * a)
            px[i + 1] = clamp(px[i + 1] * b + col[1] * a)
            px[i + 2] = clamp(px[i + 2] * b + col[2] * a)


def fill_rows(y0, y1, col_top, col_bot):
    """Vertical gradient band, full width (coords in 1024 space)."""
    Y0, Y1 = int(y0 * S), int(y1 * S)
    for y in range(max(0, Y0), min(H, Y1)):
        t = (y - Y0) / max(1, Y1 - Y0)
        c = mix(col_top, col_bot, t)
        row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2]))) * W
        px[y * W * 3:(y + 1) * W * 3] = row


def ellipse(cx, cy, rx, ry, col, alpha=1.0, rot=0.0, shade=None):
    """Filled ellipse; shade(nx, ny) -> multiplier, nx/ny in -1..1 local."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2) + 2
    exty = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2) + 2
    x0, x1 = int(cx - ext), int(cx + ext)
    y0, y1 = int(cy - exty), int(cy + exty)
    for y in range(max(0, y0), min(H, y1)):
        dy = y - cy
        base = y * W * 3
        for x in range(max(0, x0), min(W, x1)):
            dx = x - cx
            lx = (dx * cr + dy * sr) / rx
            ly = (-dx * sr + dy * cr) / ry
            d = lx * lx + ly * ly
            if d <= 1.0:
                # soft edge
                a = alpha
                if d > 0.94:
                    a *= (1.0 - d) / 0.06
                c = col
                if shade is not None:
                    m = shade(lx, ly)
                    c = (col[0] * m, col[1] * m, col[2] * m)
                i = base + x * 3
                if a >= 0.999:
                    px[i] = clamp(c[0]); px[i + 1] = clamp(c[1]); px[i + 2] = clamp(c[2])
                elif a > 0:
                    b = 1.0 - a
                    px[i] = clamp(px[i] * b + c[0] * a)
                    px[i + 1] = clamp(px[i + 1] * b + c[1] * a)
                    px[i + 2] = clamp(px[i + 2] * b + c[2] * a)


def circle(cx, cy, r, col, alpha=1.0, shade=None):
    ellipse(cx, cy, r, r, col, alpha, 0.0, shade)


def poly(points, col, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(max(0, y0), min(H, y1)):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        base = y * W * 3
        for k in range(0, len(nodes) - 1, 2):
            xa, xb = int(nodes[k]), int(nodes[k + 1])
            for x in range(max(0, xa), min(W, xb)):
                i = base + x * 3
                if alpha >= 0.999:
                    px[i] = clamp(col[0]); px[i + 1] = clamp(col[1]); px[i + 2] = clamp(col[2])
                else:
                    b = 1.0 - alpha
                    px[i] = clamp(px[i] * b + col[0] * alpha)
                    px[i + 1] = clamp(px[i + 1] * b + col[1] * alpha)
                    px[i + 2] = clamp(px[i + 2] * b + col[2] * alpha)


def rrect(x, y, w, h, r, col, alpha=1.0, col_bot=None):
    X, Y, WW, HH, R = x * S, y * S, w * S, h * S, r * S
    for yy in range(max(0, int(Y)), min(H, int(Y + HH))):
        t = (yy - Y) / max(1, HH)
        c = mix(col, col_bot, t) if col_bot else col
        base = yy * W * 3
        for xx in range(max(0, int(X)), min(W, int(X + WW))):
            # distance to inner rect
            qx = max(X + R - xx, 0, xx - (X + WW - R))
            qy = max(Y + R - yy, 0, yy - (Y + HH - R))
            if qx * qx + qy * qy <= R * R:
                i = base + xx * 3
                if alpha >= 0.999:
                    px[i] = clamp(c[0]); px[i + 1] = clamp(c[1]); px[i + 2] = clamp(c[2])
                else:
                    b = 1.0 - alpha
                    px[i] = clamp(px[i] * b + c[0] * alpha)
                    px[i + 1] = clamp(px[i + 1] * b + c[1] * alpha)
                    px[i + 2] = clamp(px[i + 2] * b + c[2] * alpha)


def capsule(x1, y1, x2, y2, r, col, alpha=1.0):
    x1, y1, x2, y2, r = x1 * S, y1 * S, x2 * S, y2 * S, r * S
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy or 1
    xa, xb = int(min(x1, x2) - r - 2), int(max(x1, x2) + r + 2)
    ya, yb = int(min(y1, y2) - r - 2), int(max(y1, y2) + r + 2)
    for y in range(max(0, ya), min(H, yb)):
        base = y * W * 3
        for x in range(max(0, xa), min(W, xb)):
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            ex, ey = x1 + t * dx - x, y1 + t * dy - y
            d2 = ex * ex + ey * ey
            if d2 <= r * r:
                a = alpha
                d = math.sqrt(d2)
                if d > r - S:
                    a *= max(0.0, (r - d) / S)
                i = base + x * 3
                if a >= 0.999:
                    px[i] = clamp(col[0]); px[i + 1] = clamp(col[1]); px[i + 2] = clamp(col[2])
                elif a > 0:
                    b = 1.0 - a
                    px[i] = clamp(px[i] * b + col[0] * a)
                    px[i + 1] = clamp(px[i + 1] * b + col[1] * a)
                    px[i + 2] = clamp(px[i + 2] * b + col[2] * a)


def bezier(p0, p1, p2, p3, r, col, alpha=1.0, steps=40):
    prev = p0
    for i in range(1, steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        capsule(prev[0], prev[1], x, y, r, col, alpha)
        prev = (x, y)


def arc(cx, cy, r, a0, a1, width, col, alpha=1.0, ry=None):
    ry = r if ry is None else ry
    steps = max(8, int(abs(a1 - a0) * r / 4))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + ry * math.sin(a))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], width, col, alpha)
        prev = p


def sparkle(cx, cy, r, col, alpha=0.95):
    poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
          (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
          (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
          (cx - r * 0.22, cy - r * 0.22)], col, alpha)


def glow(cx, cy, rx, ry, col, alpha=0.3):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for y in range(max(0, int(cy - ry)), min(H, int(cy + ry))):
        ly = (y - cy) / ry
        base = y * W * 3
        for x in range(max(0, int(cx - rx)), min(W, int(cx + rx))):
            lx = (x - cx) / rx
            d = lx * lx + ly * ly
            if d < 1.0:
                a = alpha * (1.0 - d) ** 1.6
                i = base + x * 3
                b = 1.0 - a
                px[i] = clamp(px[i] * b + col[0] * a)
                px[i + 1] = clamp(px[i + 1] * b + col[1] * a)
                px[i + 2] = clamp(px[i + 2] * b + col[2] * a)


# palette -----------------------------------------------------------------
TEAL_D = (18, 66, 70)
TEAL = (34, 104, 105)
TEAL_L = (74, 148, 143)
CREAM = (250, 238, 214)
CREAM_D = (232, 210, 175)
WOOD = (154, 102, 58)
WOOD_D = (112, 70, 38)
WOOD_L = (196, 140, 84)
CRUST = (196, 122, 52)
CRUST_D = (146, 80, 34)
CRUST_L = (232, 168, 92)
AMBER = (255, 196, 84)
WHITE = (255, 252, 244)
INK = (24, 44, 48)


def ball_shade(lx, ly):
    # light from upper right
    return 0.72 + 0.42 * max(0.0, 0.55 * lx - 0.75 * ly + 0.35)


def draw():
    rng = random.Random(20261214)

    # ---- wall: teal gradient, warm vignette glow upper right
    fill_rows(0, 1024, (22, 76, 80), (58, 122, 112))
    glow(820, 210, 580, 480, (255, 196, 120), 0.34)
    glow(820, 210, 360, 300, (255, 214, 150), 0.26)
    glow(160, 900, 540, 400, (10, 40, 44), 0.30)

    # ---- window, upper right, late-afternoon light
    rrect(664, 66, 296, 372, 26, (244, 226, 190))
    rrect(682, 84, 260, 336, 18, (255, 214, 150), col_bot=(255, 168, 110))
    circle(858, 196, 62, (255, 240, 196), 0.95)
    circle(858, 196, 44, (255, 250, 224))
    # distant rooftops / hills in window
    poly([(682, 420), (682, 356), (756, 322), (826, 358), (884, 330),
          (942, 362), (942, 420)], (214, 128, 92), 0.75)
    poly([(682, 420), (682, 388), (790, 356), (880, 390), (942, 372),
          (942, 420)], (170, 96, 74), 0.8)
    # window cross bars
    rrect(804, 84, 14, 336, 6, (244, 226, 190))
    rrect(682, 240, 260, 14, 6, (244, 226, 190))
    rrect(650, 436, 324, 22, 10, (226, 198, 152))          # sill
    # little plant on sill
    poly([(700, 436), (708, 404), (740, 404), (748, 436)], (176, 92, 62))
    for ang in (-0.9, -0.45, 0.0, 0.45, 0.9):
        bezier((724, 406), (724 + 26 * math.sin(ang), 380),
               (724 + 44 * math.sin(ang), 356), (724 + 52 * math.sin(ang), 338),
               7, (66, 138, 92), 0.95, 16)

    # light shaft from window across scene
    poly([(700, 120), (950, 300), (760, 830), (360, 700)], (255, 220, 160), 0.055)
    poly([(760, 90), (950, 200), (880, 760), (560, 660)], (255, 228, 176), 0.045)

    # ---- shelf upper left with jars (kept quiet)
    rrect(56, 196, 252, 16, 7, WOOD_D)
    rrect(56, 196, 252, 7, 3, WOOD_L)
    for jx, jw, jh, jc in [(84, 52, 78, (240, 226, 196)), (150, 44, 62, (214, 150, 96)),
                           (208, 58, 86, (238, 232, 214))]:
        rrect(jx, 196 - jh, jw, jh, 12, jc)
        rrect(jx - 3, 196 - jh - 12, jw + 6, 16, 7, WOOD)
        ellipse(jx + jw * 0.32, 196 - jh * 0.55, 7, jh * 0.3, WHITE, 0.35)
    # hanging ladle + whisk silhouettes, left wall
    capsule(96, 250, 96, 330, 5, (16, 52, 56), 0.8)
    ellipse(96, 352, 24, 30, (16, 52, 56), 0.8)
    capsule(160, 250, 160, 318, 5, (16, 52, 56), 0.7)
    for dx in (-18, -9, 0, 9, 18):
        bezier((160, 318), (160 + dx, 348), (160 + dx, 372), (160, 392),
               3.5, (16, 52, 56), 0.7, 18)

    # ---- counter
    fill_rows(806, 1024, (176, 118, 70), (120, 76, 42))
    rrect(0, 792, 1024, 30, 8, (204, 146, 88))
    rrect(0, 792, 1024, 10, 5, (226, 172, 112))
    for i, yy in enumerate((862, 918, 972)):
        capsule(0, yy, 1024, yy + (6 if i % 2 else -4), 3, WOOD_D, 0.35)
    # flour dust patches on counter
    for cx, cy, rx in [(300, 846, 190), (640, 880, 240), (880, 838, 130), (140, 920, 160)]:
        glow(cx, cy, rx, rx * 0.18, WHITE, 0.30)

    # flour sack, right of robot on counter (story prop, small)
    ellipse(896, 852, 74, 30, (60, 34, 20), 0.35)          # shadow
    poly([(838, 866), (846, 770), (876, 744), (922, 744), (950, 772), (956, 866)],
         (238, 226, 198))
    poly([(838, 866), (846, 770), (876, 744), (896, 744), (896, 866)],
         (250, 242, 220), 0.8)
    ellipse(898, 748, 34, 14, WHITE)                        # flour top
    ellipse(898, 744, 22, 9, (255, 255, 250))
    rrect(862, 788, 72, 40, 8, (214, 120, 84))
    capsule(898, 820, 898, 796, 4, CREAM)
    for i in range(3):
        ellipse(890, 806 - i * 7, 8, 4, CREAM, 0.95, rot=-0.7)
        ellipse(906, 806 - i * 7, 8, 4, CREAM, 0.95, rot=0.7)

    # rolling pin resting left
    ellipse(150, 876, 120, 16, (60, 34, 20), 0.3)
    capsule(66, 858, 236, 846, 21, (214, 164, 104))
    capsule(66, 852, 236, 840, 8, (236, 196, 140), 0.8)
    capsule(38, 862, 66, 858, 10, WOOD_D)
    capsule(236, 846, 264, 842, 10, WOOD_D)

    # ================= ROBOT (left of centre, three-quarter) ============
    RX = 392                      # robot centre x
    ellipse(RX + 10, 872, 190, 30, (52, 30, 18), 0.42)   # ground shadow

    # legs + feet (standing on counter, knees bent with effort)
    capsule(RX - 62, 792, RX - 84, 848, 26, TEAL_D)
    capsule(RX + 66, 792, RX + 96, 846, 26, TEAL_D)
    ellipse(RX - 96, 858, 52, 20, (30, 80, 84), shade=ball_shade)
    ellipse(RX + 112, 856, 54, 20, (30, 80, 84), shade=ball_shade)
    ellipse(RX - 110, 850, 30, 10, WHITE, 0.55)          # flour on feet
    ellipse(RX + 96, 848, 34, 10, WHITE, 0.5)

    # body: enamel teal, pear shaped
    ellipse(RX, 702, 168, 150, TEAL, shade=ball_shade)
    ellipse(RX - 62, 640, 52, 78, TEAL_L, 0.45, rot=0.35)
    ellipse(RX + 118, 726, 34, 92, TEAL_D, 0.5, rot=-0.2)

    # apron: cream, flour-dusted, pocket
    poly([(RX - 82, 614), (RX + 86, 614), (RX + 104, 720), (RX + 108, 792),
          (RX + 52, 824), (RX - 52, 824), (RX - 106, 792), (RX - 100, 716)], CREAM)
    poly([(RX - 82, 614), (RX + 86, 614), (RX + 96, 692),
          (RX - 92, 692)], (255, 246, 226), 0.85)
    poly([(RX + 68, 614), (RX + 86, 614), (RX + 104, 720), (RX + 108, 792),
          (RX + 52, 824), (RX + 58, 706)], CREAM_D, 0.7)
    capsule(RX - 82, 614, RX + 86, 614, 7, (214, 120, 84))     # apron top trim
    # apron fold lines + hem stitching
    capsule(RX - 62, 640, RX - 74, 790, 4, CREAM_D, 0.55)
    capsule(RX + 40, 640, RX + 52, 700, 4, CREAM_D, 0.45)
    for i in range(9):
        capsule(RX - 72 + i * 18, 806, RX - 62 + i * 18, 806, 3, (214, 150, 100), 0.8)
    # neck strap
    bezier((RX - 70, 614), (RX - 60, 556), (RX + 62, 556), (RX + 72, 614),
           8, (214, 120, 84), 1.0, 24)
    # pocket + tiny wheat sprig peeking out
    rrect(RX - 52, 726, 104, 72, 14, (240, 222, 188))
    rrect(RX - 52, 726, 104, 16, 8, (214, 120, 84))
    capsule(RX + 28, 730, RX + 44, 688, 4, (196, 150, 70))
    for i in range(4):
        ellipse(RX + 38 + i * 3, 700 - i * 9, 9, 5, (226, 180, 96), 0.95, rot=-0.7)
        ellipse(RX + 48 + i * 3, 702 - i * 9, 9, 5, (214, 164, 82), 0.95, rot=0.7)
    # heart badge on apron
    circle(RX - 66, 668, 13, (216, 96, 84))
    circle(RX - 44, 668, 13, (216, 96, 84))
    poly([(RX - 78, 674), (RX - 32, 674), (RX - 55, 700)], (216, 96, 84))

    # ---- arms raised, hoisting (drawn before board, hands after)
    # left arm: shoulder -> elbow out -> hand under board left
    capsule(RX - 138, 640, RX - 196, 540, 30, TEAL, 1.0)
    capsule(RX - 196, 540, 262, 356, 26, TEAL)
    circle(RX - 196, 540, 34, TEAL_D)
    circle(RX - 196, 540, 20, (96, 170, 162))
    # right arm: stretched long to board right, straining
    capsule(RX + 140, 636, RX + 238, 552, 30, TEAL)
    capsule(RX + 238, 552, 715, 414, 25, TEAL)
    circle(RX + 238, 552, 34, TEAL_D)
    circle(RX + 238, 552, 20, (96, 170, 162))
    # arm highlights + flour smears
    capsule(RX - 150, 628, RX - 202, 544, 9, TEAL_L, 0.7)
    capsule(RX + 152, 624, RX + 240, 548, 9, TEAL_L, 0.7)
    ellipse(RX - 200, 500, 26, 40, WHITE, 0.5, rot=0.4)
    ellipse(RX + 292, 506, 40, 18, WHITE, 0.45, rot=-0.35)

    # ---- head: big cream dome, tilted up proudly
    ellipse(RX + 6, 486, 150, 128, (246, 232, 202), shade=ball_shade)
    ellipse(RX - 84, 430, 44, 66, WHITE, 0.55, rot=0.4)
    ellipse(RX + 128, 520, 30, 74, CREAM_D, 0.55, rot=-0.25)
    # ear caps
    circle(RX - 148, 500, 30, (214, 120, 84), shade=ball_shade)
    circle(RX + 156, 496, 30, (214, 120, 84), shade=ball_shade)
    circle(RX - 148, 500, 14, (238, 168, 120))
    circle(RX + 156, 496, 14, (238, 168, 120))
    # face screen
    ellipse(RX + 8, 492, 116, 96, (22, 52, 58), shade=lambda lx, ly: 0.85 + 0.35 * max(0.0, -ly))
    ellipse(RX - 44, 436, 52, 30, (120, 200, 196), 0.20, rot=0.5)   # screen sheen
    # eyes: left round + hopeful looking up-right at loaf; right squinting proud
    circle(RX - 38, 478, 27, AMBER, 0.35)                 # glow
    circle(RX - 38, 478, 20, AMBER)
    circle(RX - 38, 478, 12, (255, 220, 140))
    circle(RX - 31, 470, 6, (255, 252, 238))
    arc(RX + 58, 486, 30, math.pi * 1.08, math.pi * 1.92, 10, AMBER)   # squint ^ arc
    circle(RX + 58, 466, 22, AMBER, 0.22)
    # raised proud brows (small arcs above)
    arc(RX - 38, 440, 26, math.pi * 1.15, math.pi * 1.85, 6, (140, 220, 208), 0.9, ry=16)
    # mouth: small open proud "ooh" grin
    ellipse(RX + 12, 540, 26, 18, (255, 170, 96))
    ellipse(RX + 12, 546, 18, 11, (160, 70, 52))
    ellipse(RX + 12, 552, 11, 6, (240, 130, 110))
    # rosy cheeks
    ellipse(RX - 82, 528, 24, 14, (244, 140, 110), 0.55)
    ellipse(RX + 98, 524, 22, 13, (244, 140, 110), 0.5)
    # flour dusted over face/dome: white patch + splatter
    ellipse(RX - 96, 402, 62, 34, WHITE, 0.9, rot=0.35)
    ellipse(RX - 60, 386, 40, 24, WHITE, 0.85, rot=0.2)
    ellipse(RX + 88, 404, 44, 22, WHITE, 0.75, rot=-0.3)
    ellipse(RX - 118, 470, 26, 40, WHITE, 0.65, rot=0.25)
    for _ in range(46):
        a = rng.uniform(0, 6.283); rr = rng.uniform(0.55, 1.0)
        circle(RX + 6 + 148 * rr * math.cos(a), 486 + 126 * rr * math.sin(a) - 18,
               rng.uniform(2, 6), WHITE, rng.uniform(0.35, 0.85))
    # chef hat, compact puff tilted on left of dome, floury
    circle(RX - 138, 398, 40, WHITE, shade=ball_shade)
    circle(RX - 96, 382, 44, WHITE, shade=ball_shade)
    circle(RX - 56, 396, 36, (250, 244, 230), shade=ball_shade)
    ellipse(RX - 104, 420, 62, 20, WHITE, rot=0.22)
    ellipse(RX - 104, 428, 62, 13, (236, 224, 198), 0.9, rot=0.22)
    ellipse(RX - 120, 392, 30, 15, (232, 220, 196), 0.65, rot=0.4)

    # ================= BOARD + LOAF (tilted, sliding right) =============
    glow(540, 440, 360, 60, (12, 44, 48), 0.35)          # board shadow
    # board: long plank rotated, right end lower, clearly visible
    poly([(186, 300), (852, 382), (852, 418), (186, 336)], WOOD)
    poly([(186, 300), (852, 382), (852, 396), (186, 314)], WOOD_L)
    poly([(186, 326), (852, 408), (852, 418), (186, 336)], WOOD_D)
    for t in (0.3, 0.62):
        capsule(204, 312 + 20 * t, 836, 392 + 18 * t, 3, WOOD_D, 0.45)
    circle(224, 320, 11, WOOD_D, 0.85)                    # handle hole
    circle(224, 320, 6, (70, 44, 24))
    for cx, cy, rx in [(300, 322, 80), (780, 384, 70)]:
        glow(cx, cy, rx, 16, WHITE, 0.5)

    # hands gripping board underside, fingers over the top edge
    circle(262, 356, 33, (246, 232, 202), shade=ball_shade)
    for fx in (-20, 0, 20):
        capsule(262 + fx, 348, 262 + fx, 314, 11, (246, 232, 202))
    circle(715, 414, 33, (246, 232, 202), shade=ball_shade)
    for fx in (-20, 0, 20):
        capsule(715 + fx, 406, 715 + fx, 372, 11, (246, 232, 202))
    ellipse(250, 342, 24, 13, WHITE, 0.7)
    ellipse(703, 400, 24, 13, WHITE, 0.7)

    # ---- the loaf: huge, lopsided, sagging off the right end
    ellipse(565, 248, 246, 126, CRUST, rot=0.13,
            shade=lambda lx, ly: 0.64 + 0.58 * max(0.0, -0.85 * ly + 0.25 * lx + 0.3))
    ellipse(438, 192, 132, 84, CRUST_L, 0.8, rot=0.25)    # high proud shoulder
    ellipse(702, 290, 120, 88, CRUST, rot=0.35,
            shade=lambda lx, ly: 0.7 + 0.4 * max(0.0, -ly))    # sagging lobe
    ellipse(788, 352, 56, 68, (176, 104, 46), rot=0.2,
            shade=lambda lx, ly: 0.72 + 0.35 * max(0.0, -ly))  # droop over edge
    ellipse(800, 408, 30, 38, (186, 112, 50), shade=ball_shade)  # hanging dough drip
    circle(800, 442, 14, (196, 122, 56))
    # pale fold where the sag creases, kept subtle
    ellipse(648, 344, 104, 24, (238, 196, 140), 0.34, rot=0.16)
    bezier((636, 282), (696, 318), (744, 342), (788, 372), 7, CRUST_D, 0.5, 24)
    bezier((598, 326), (664, 352), (720, 366), (772, 390), 6, CRUST_D, 0.4, 24)
    bezier((384, 258), (424, 296), (474, 320), (532, 332), 6, CRUST_D, 0.3, 24)
    # scoring slashes (cream, opening up)
    for sx, sy, sr in [(424, 190, 0.5), (518, 176, 0.45), (612, 192, 0.55), (690, 230, 0.7)]:
        ellipse(sx, sy, 50, 14, (252, 232, 192), 0.95, rot=sr)
        ellipse(sx, sy - 4, 38, 7, (255, 246, 220), 0.95, rot=sr)
    # flour dust on crust top
    glow(484, 162, 140, 40, WHITE, 0.55)
    glow(624, 184, 96, 30, WHITE, 0.45)
    for _ in range(46):
        a = rng.uniform(math.pi, 2 * math.pi)
        rr = rng.uniform(0.35, 0.98)
        circle(565 + 242 * rr * math.cos(a), 248 + 122 * rr * math.sin(a),
               rng.uniform(2, 5), WHITE, rng.uniform(0.25, 0.65))
    for _ in range(70):
        a = rng.uniform(0, 6.283); rr = math.sqrt(rng.uniform(0, 1))
        circle(565 + 236 * rr * math.cos(a), 250 + 118 * rr * math.sin(a),
               rng.uniform(2, 5), CRUST_D, rng.uniform(0.12, 0.32))
    # steam curls (fine steps so joints do not band)
    for sx, ph in [(436, 0), (562, 1.6), (676, 3.1)]:
        pts = []
        for i in range(61):
            t = i / 60
            pts.append((sx + 24 * math.sin(ph + t * 5.2), 132 - t * 92))
        for i in range(len(pts) - 1):
            capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                    8 - 4.5 * i / 60, WHITE, 0.16)

    # ---- flour flying: motion trail as loaf slides right
    for _ in range(62):
        t = rng.random()
        cx = 300 + t * 560 + rng.uniform(-30, 30)
        cy = 236 + t * 130 + rng.uniform(-90, 40) * (1 - t * 0.4)
        circle(cx, cy, rng.uniform(2, 7), WHITE, rng.uniform(0.3, 0.9))
    for _ in range(14):                                   # soft flour puffs left of loaf
        glow(rng.gauss(292, 42), rng.gauss(238, 36), rng.uniform(22, 44),
             rng.uniform(16, 30), WHITE, rng.uniform(0.10, 0.22))
    # motion arcs near sliding edge
    arc(818, 366, 84, -0.4, 0.65, 5, WHITE, 0.38)

    # pride sparkles
    for sx, sy, sr in [(286, 120, 24), (636, 84, 17), (150, 440, 17),
                       (930, 540, 16), (118, 620, 15), (880, 640, 14)]:
        sparkle(sx, sy, sr, (255, 224, 150), 0.95)
        circle(sx, sy, 4, WHITE)

    # warm foreground vignette corners
    glow(0, 1024, 460, 340, (40, 22, 12), 0.34)
    glow(1024, 1024, 460, 340, (40, 22, 12), 0.34)
    glow(0, 0, 400, 300, (8, 34, 38), 0.36)


def downscale():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3] + 2) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4] + 2) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5] + 2) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    draw()
    write_png(out, downscale())
    print("wrote", out)


if __name__ == "__main__":
    main()
