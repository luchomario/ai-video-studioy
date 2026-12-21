#!/usr/bin/env python3
"""Render "¿La creatina sirve o no sirve?": code motion graphics (Pillow + FFmpeg).


  python3 render_motion.py --out renders/v01/master_v01_subtitulado.mp4 \
      --audio voiceover/mezcla_v01.m4a --captions subtitles/narracion.srt --stills renders/v01/stills

Reads scenes.json (timings). Never overwrites an existing render.
"""
import argparse, json, math, random, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

HERE = Path(__file__).resolve().parent
W, H, FPS, SS = 1080, 1920, 30, 2  # SS = supersampling factor for smooth edges
FONT_DIR = Path("/usr/share/fonts/opentype/inter")
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def hexrgb(h, a=255):
    h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

BG1, BG2 = hexrgb("#14213D"), hexrgb("#060914")  # deep navy
WATER, BASE, ACID, SALT = hexrgb("#00B4D8"), hexrgb("#4CC9F0"), hexrgb("#FF3D68"), hexrgb("#06F2A0")
TEXT, SKIN, BACT, SWEAT = hexrgb("#FFFFFF"), hexrgb("#FFB997"), hexrgb("#9D4EDD"), hexrgb("#90E0FF")
YELLOW, DARK = hexrgb("#FFD60A"), hexrgb("#1B0A3C")
_fonts = {}

def font(size, weight="Bold"):
    key = (size, weight)
    if key not in _fonts:
        p = FONT_DIR / f"Inter-{weight}.otf"
        _fonts[key] = ImageFont.truetype(str(p) if p.exists() else FALLBACK, size * SS)
    return _fonts[key]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_io(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def seg(t, a, b): return clamp((t - a) / (b - a)) if b > a else 1.0
def alpha(c, a): return (c[0], c[1], c[2], int(c[3] * clamp(a)))
def lerp(a, b, x): return a + (b - a) * x

class Canvas:
    """Drawing helpers in 1080x1920 coordinates on a supersampled RGB image (RGBA colours blend)."""
    def __init__(self, bg):
        self.img = bg.copy(); self.d = ImageDraw.Draw(self.img, "RGBA")
    def circle(self, x, y, r, fill, outline=None, width=0):
        s = SS; self.d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=fill, outline=outline, width=int(width * s))
    def ellipse(self, box, fill, outline=None, width=0):
        self.d.ellipse([v * SS for v in box], fill=fill, outline=outline, width=int(width * SS))
    def rrect(self, box, r, fill, outline=None, width=0):
        b = [v * SS for v in box]
        if fill is not None: self.d.rounded_rectangle(b, radius=r * SS, fill=fill)
        if outline is not None and width: self.d.rounded_rectangle(b, radius=r * SS, outline=outline, width=int(width * SS))
    def poly(self, pts, fill):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)
    def line(self, pts, fill, width):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=int(width * SS), joint="curve")
    def arc(self, box, start, end, fill, width):
        self.d.arc([v * SS for v in box], start, end, fill=fill, width=int(width * SS))
    def text(self, x, y, s, size, fill=TEXT, weight="Bold", anchor="mm"):
        """Text that really fades: draw into an L mask scaled by the fill alpha, then paste the colour."""
        a = fill[3] if len(fill) > 3 else 255
        if a <= 2: return
        f = font(size, weight)
        if a >= 253: self.d.text((x * SS, y * SS), s, font=f, fill=fill[:3], anchor=anchor); return
        l, t, r, b = self.d.textbbox((x * SS, y * SS), s, font=f, anchor=anchor)
        l, t = int(l) - 2, int(t) - 2; w, h = int(r) - l + 4, int(b) - t + 4
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((x * SS - l, y * SS - t), s, font=f, fill=a, anchor=anchor)
        self.img.paste(Image.new("RGB", (w, h), fill[:3]), (l, t), mask)
    def text_w(self, s, size, weight="Bold"):
        return self.d.textlength(s, font=font(size, weight)) / SS
    def grad(self, kind, geom, c1, c2, a=1.0, angle=90, radial=None, r=0):
        """Fill a shape with a linear (angle in degrees, 90 = top->bottom) or radial gradient.
        kind: 'poly' (list of points), 'ellipse' (box) or 'rrect' (box, radius r). radial=(fx, fy) focus in 0..1."""
        if a <= 0.01: return
        if kind == "poly": xs = [p[0] for p in geom]; ys = [p[1] for p in geom]
        else: xs = [geom[0], geom[2]]; ys = [geom[1], geom[3]]
        x0, y0 = int(min(xs) * SS) - 2, int(min(ys) * SS) - 2; x1, y1 = int(max(xs) * SS) + 3, int(max(ys) * SS) + 3
        w, h = x1 - x0, y1 - y0
        if w <= 2 or h <= 2: return
        mask = Image.new("L", (w, h), 0); md = ImageDraw.Draw(mask)
        if kind == "poly": md.polygon([(x * SS - x0, y * SS - y0) for x, y in geom], fill=int(255 * clamp(a)))
        elif kind == "ellipse": md.ellipse([geom[0] * SS - x0, geom[1] * SS - y0, geom[2] * SS - x0, geom[3] * SS - y0], fill=int(255 * clamp(a)))
        else: md.rounded_rectangle([geom[0] * SS - x0, geom[1] * SS - y0, geom[2] * SS - x0, geom[3] * SS - y0], radius=r * SS, fill=int(255 * clamp(a)))
        gx = np.linspace(0, 1, w, dtype=np.float32)[None, :]; gy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        if radial: tt = np.clip(np.sqrt((gx - radial[0]) ** 2 + (gy - radial[1]) ** 2) / 0.85, 0, 1)
        else:
            ang = math.radians(angle); tt = gx * math.cos(ang) + gy * math.sin(ang)
            tt = (tt - tt.min()) / max(1e-6, tt.max() - tt.min())
        col = np.array(c1[:3], np.float32) * (1 - tt[..., None]) + np.array(c2[:3], np.float32) * tt[..., None]
        self.img.paste(Image.fromarray(col.astype(np.uint8), "RGB"), (x0, y0), mask)
    def shadow(self, cx, cy, rx, ry, a=0.35):
        for i in range(8):
            k = 1 - i / 8; self.ellipse([cx - rx * (0.5 + 0.6 * k), cy - ry * (0.5 + 0.6 * k), cx + rx * (0.5 + 0.6 * k), cy + ry * (0.5 + 0.6 * k)], (0, 0, 0, int(255 * a / 8)))
    def glow(self, x, y, r, col, a=0.5):
        """Smooth radial glow (no banding): solid colour pasted through a soft radial mask."""
        R = int(r * 2.4 * SS); n = 2 * R + 1
        g = np.linspace(-1, 1, n, dtype=np.float32); dd = np.sqrt(g[None, :] ** 2 + g[:, None] ** 2)
        m = (np.clip(1 - dd, 0, 1) ** 2.2 * 255 * clamp(a)).astype(np.uint8)
        self.img.paste(Image.new("RGB", (n, n), col[:3]), (int(x * SS) - R, int(y * SS) - R), Image.fromarray(m, "L"))
    def final(self):
        return self.img.reduce(SS)

def make_background():
    h, w = H * SS, W * SS
    gy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]; gx = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    base = np.array(BG1[:3], np.float32) * (1 - gy) + np.array(BG2[:3], np.float32) * gy
    dist = np.sqrt(((gx - 0.5) * 1.1) ** 2 + ((gy - 0.48) * 0.62) ** 2)
    spot = np.clip(1 - dist / 0.55, 0, 1) ** 2                      # soft spotlight behind the subject
    base = base + spot * np.array([20, 45, 70], np.float32)
    vig = np.clip((dist - 0.35) / 0.5, 0, 1) ** 1.5                 # darker edges
    base = base * (1 - 0.45 * vig)
    rng = np.random.default_rng(7); grain = rng.normal(0, 4.0, (h // 2, w // 2, 1)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    return Image.fromarray(np.clip(base + grain, 0, 255).astype(np.uint8), "RGB")

# ---------- reusable shapes ----------
def title(c, s, t, y=400):
    """Animated title pill, safe area (y 300-500)."""
    a = ease(seg(t, 0.05, 0.45)); size = 68
    while c.text_w(s, size) > 900 and size > 40: size -= 2
    w = c.text_w(s, size) + 80; dy = (1 - a) * 40
    c.rrect([540 - w / 2 + 6, y - 54 + dy, 540 + w / 2 + 6, y + 70 + dy], 62, alpha(hexrgb("#000000"), 0.25 * a))
    c.grad("rrect", [540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], hexrgb("#16305A"), hexrgb("#08142E"), 0.9 * a, r=62)
    c.rrect([540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], 62, None, alpha(hexrgb("#3DDC97"), 0.7 * a), 3)
    c.text(540, y + dy, s, size, alpha(TEXT, a))

def label(c, x, y, s, a=1.0, col=TEXT, size=40):
    w = c.text_w(s, size, "SemiBold") + 44
    c.rrect([x - w / 2, y - 34, x + w / 2, y + 34], 34, alpha(hexrgb("#000000"), 0.4 * a))
    c.text(x, y, s, size, alpha(col, a), "SemiBold")


# ---------- palette for this video: deep navy + mint, power orange, brand yellow ----------
MINT, TEAL, SUN = hexrgb("#3DDC97"), hexrgb("#29B6F6"), hexrgb("#FFD23F")
RED, MOON, INK, LAV = hexrgb("#FF5C6C"), hexrgb("#FFF4C2"), hexrgb("#07142A"), hexrgb("#B39DDB")
POWER = hexrgb("#FF8A3D")
W_ = {}  # word start times, filled in main() from voiceover/narracion_palabras.json

def wt(word, n=1):
    """Start time of the n-th occurrence of a word (scene-relative times are computed by the caller)."""
    return W_[(word, n)]

def chip(c, x, y, s, a=1.0, col=TEXT, size=44, bg=None):
    if a <= 0.01: return
    dy = (1 - a) * 30; w = c.text_w(s, size, "Bold") + 64
    c.rrect([x - w / 2 + 5, y - 40 + dy + 7, x + w / 2 + 5, y + 40 + dy + 7], 40, alpha(hexrgb("#000000"), 0.35 * a))
    if bg: c.rrect([x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], 40, alpha(bg, a))
    else: c.grad("rrect", [x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], hexrgb("#16305A"), hexrgb("#0A1834"), 0.92 * a, r=40)
    c.rrect([x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], 40, None, alpha(MINT, 0.55 * a), 3)
    c.text(x, y + dy, s, size, alpha(col, a), "Bold")

def tt(T, k, dflt=99.0):
    return T.get(k, dflt)

def kidney(c, cx, cy, s, a, side=1):
    """Bean shape; the notch faces the midline (side=+1 -> notch on the right)."""
    pts = []
    for i in range(90):
        u = 2 * math.pi * i / 90; du = math.atan2(math.sin(u), math.cos(u)) if side > 0 else math.atan2(math.sin(u - math.pi), math.cos(u - math.pi))
        notch = 0.42 * math.exp(-du * du / 0.22)
        pts.append((cx + math.cos(u) * 34 * s - side * notch * 34 * s, cy + math.sin(u) * 52 * s))
    c.poly(pts, alpha(hexrgb("#E0607E"), a))

def check(c, x, y, s, col, a):
    c.line([(x - 40 * s, y), (x - 10 * s, y + 32 * s), (x + 46 * s, y - 36 * s)], alpha(col, a), 16 * s)

def cross(c, x, y, s, col, a):
    c.line([(x - 38 * s, y - 38 * s), (x + 38 * s, y + 38 * s)], alpha(col, a), 16 * s)
    c.line([(x + 38 * s, y - 38 * s), (x - 38 * s, y + 38 * s)], alpha(col, a), 16 * s)

def tub(c, cx, cy, s, a):
    """Generic creatine tub (no brand)."""
    w, h = 220 * s, 280 * s
    c.shadow(cx, cy + h / 2 + 10 * s, w * 0.6, 24 * s, 0.4 * a)
    c.grad("rrect", [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], hexrgb("#F4F7FB"), hexrgb("#BFC9D6"), a, angle=0, r=28 * s)
    c.grad("rrect", [cx - w / 2 - 8 * s, cy - h / 2 - 46 * s, cx + w / 2 + 8 * s, cy - h / 2 + 6 * s], POWER, hexrgb("#C9561B"), a, r=16 * s)
    c.rrect([cx - w / 2, cy - 60 * s, cx + w / 2, cy + 70 * s], 0, alpha(INK, a))
    c.text(cx, cy - 12 * s, "CREATINA", 40 * s, alpha(TEXT, a), "Black")
    c.text(cx, cy + 36 * s, "monohidrato", 26 * s, alpha(POWER, a), "SemiBold")

def muscle(c, cx, cy, L, R, a, fill=None, water=0.0):
    """Fusiform muscle (spindle) with tendons and fibre lines; water>0 tints it blue."""
    top, bot = [], []
    for i in range(61):
        u = i / 60; x = cx - L / 2 + L * u; r = R * math.sin(math.pi * u) ** 0.8
        top.append((x, cy - r)); bot.append((x, cy + r))
    c.line([(cx - L / 2 - 70, cy), (cx - L / 2 + 10, cy)], alpha(hexrgb("#F2E6D8"), a), 18)
    c.line([(cx + L / 2 - 10, cy), (cx + L / 2 + 70, cy)], alpha(hexrgb("#F2E6D8"), a), 18)
    c1, c2 = (hexrgb("#E8505B"), hexrgb("#9E1F33")) if fill is None else fill
    c.grad("poly", top + bot[::-1], c1, c2, a)
    if water > 0: c.grad("poly", top + bot[::-1], hexrgb("#4FC3F7"), hexrgb("#0277BD"), a * 0.55 * water)
    for k in (-0.55, -0.2, 0.15, 0.5):
        c.line([(x, cy + k * R * math.sin(math.pi * (x - cx + L / 2) / L) ** 0.8) for x in range(int(cx - L / 2 + 40), int(cx + L / 2 - 40), 12)],
               alpha(hexrgb("#FFB3B8"), 0.45 * a), 4)

def battery(c, cx, cy, w, h, level, a, col=None):
    c.rrect([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], 22, alpha(hexrgb("#0A1222"), 0.8 * a), alpha(TEXT, a), 7)
    c.rrect([cx + w / 2, cy - h / 5, cx + w / 2 + 22, cy + h / 5], 8, alpha(TEXT, a))
    col = col or (MINT if level > 0.5 else SUN if level > 0.25 else RED)
    if level > 0.02: c.rrect([cx - w / 2 + 14, cy - h / 2 + 14, cx - w / 2 + 14 + (w - 28) * level, cy + h / 2 - 14], 12, alpha(col, a))

def bolt(c, x, y, s, col, a):
    c.poly([(x + 10 * s, y - 60 * s), (x - 30 * s, y + 8 * s), (x - 2 * s, y + 8 * s), (x - 12 * s, y + 60 * s), (x + 30 * s, y - 8 * s), (x + 2 * s, y - 8 * s)], alpha(col, a))

def dumbbell(c, cx, cy, s, a):
    c.rrect([cx - 90 * s, cy - 10 * s, cx + 90 * s, cy + 10 * s], 8 * s, alpha(hexrgb("#C9D3E0"), a))
    for sd in (-1, 1):
        c.rrect([cx + sd * 70 * s - 16 * s, cy - 50 * s, cx + sd * 70 * s + 16 * s, cy + 50 * s], 10 * s, alpha(hexrgb("#5B6B82"), a))
        c.rrect([cx + sd * 100 * s - 12 * s, cy - 38 * s, cx + sd * 100 * s + 12 * s, cy + 38 * s], 8 * s, alpha(hexrgb("#5B6B82"), a))

def stopwatch(c, cx, cy, s, a, t):
    c.rrect([cx - 14 * s, cy - 78 * s, cx + 14 * s, cy - 58 * s], 6 * s, alpha(TEXT, a))
    c.circle(cx, cy, 58 * s, alpha(hexrgb("#0A1222"), a), alpha(TEXT, a), 8 * s)
    ang = t * 6; c.line([(cx, cy), (cx + math.sin(ang) * 40 * s, cy - math.cos(ang) * 40 * s)], alpha(POWER, a), 7 * s)

def icon_disc(c, x, y, a):
    c.circle(x, y, 90, alpha(hexrgb("#FFFFFF"), a))

def doctor(c, x, y, a):
    icon_disc(c, x, y, a); c.rrect([x - 20, y - 60, x + 20, y + 60], 8, alpha(RED, a)); c.rrect([x - 60, y - 20, x + 60, y + 20], 8, alpha(RED, a))

def brain(c, cx, cy, s, a, glow=0.0):
    if glow > 0: c.glow(cx, cy, 300 * s, MINT, 0.35 * glow * a)
    c.grad("ellipse", [cx - 260 * s, cy - 190 * s, cx + 10 * s, cy + 170 * s], hexrgb("#F7A8C4"), hexrgb("#C2185B"), a)
    c.grad("ellipse", [cx - 10 * s, cy - 190 * s, cx + 260 * s, cy + 170 * s], hexrgb("#F7A8C4"), hexrgb("#C2185B"), a)
    c.line([(cx, cy - 185 * s), (cx, cy + 160 * s)], alpha(hexrgb("#7A0E3A"), a), 6 * s)
    rnd = random.Random(5)
    for side in (-1, 1):
        for j in range(5):
            y0 = cy - 130 * s + j * 62 * s; x0 = cx + side * 30 * s
            pts = [(x0 + side * i * 10 * s, y0 + math.sin(i * 0.9 + j + rnd.random()) * 14 * s) for i in range(21)]
            c.line(pts, alpha(hexrgb("#8E1240"), 0.75 * a), 5 * s)

def head_hair(c, x, y, a):
    icon_disc(c, x, y, a)
    c.circle(x, y + 12, 44, alpha(hexrgb("#FFB997"), a))
    c.poly([(x - 48, y + 4), (x - 44, y - 34), (x - 20, y - 54), (x + 20, y - 56), (x + 46, y - 34), (x + 48, y + 2), (x + 30, y - 18), (x - 30, y - 20)], alpha(hexrgb("#3E2723"), a))

def card(c, y0, y1, a):
    c.rrect([90, y0, 990, y1], 36, alpha(hexrgb("#000000"), 0.45 * a), alpha(MINT, 0.35 * a), 3)

def s01(c, t, d, T):
    """Hook: does it work or not? -> YES... but not for everything."""
    title(c, "¿SIRVE O NO SIRVE?", t)
    a = ease(seg(t, 0.1, 0.5)); tub(c, 540, 820 + 10 * math.sin(t * 2.2), 1.25, a)
    ks = ease(seg(t, tt(T, "sí") - 0.1, tt(T, "sí") + 0.3))
    if ks < 1:  # flicker between check and cross while the question is asked
        on = int(t * 2.5) % 2 == 0; f = a * (1 - ks)
        c.circle(330, 1170, 80, alpha(MINT if on else hexrgb("#1A2E50"), 0.9 * f)); check(c, 330, 1170, 1.0, alpha(TEXT, 255), f)
        c.circle(750, 1170, 80, alpha(RED if not on else hexrgb("#1A2E50"), 0.9 * f)); cross(c, 750, 1170, 1.0, alpha(TEXT, 255), f)
    if ks > 0:
        sc = 1 + 0.25 * (1 - ks); w = 560 * sc
        c.rrect([540 - w / 2, 1170 - 75 * sc, 540 + w / 2, 1170 + 75 * sc], 40, alpha(MINT, ks))
        c.text(540, 1170, "SÍ SIRVE", int(88 * sc), alpha(INK, ks), "Black")
    chip(c, 540, 1310, "…pero no para todo", ease(seg(t, tt(T, "pero") - 0.1, tt(T, "pero") + 0.3)), SUN, 46, bg=hexrgb("#0A1834"))

def s02(c, t, d, T):
    """Fast battery of the muscle: short intense efforts."""
    title(c, "LA BATERÍA DEL MÚSCULO", t)
    a = ease(seg(t, 0.1, 0.5)); muscle(c, 540, 690, 640, 120, a)
    kb = ease(seg(t, tt(T, "batería") - 0.3, tt(T, "batería") + 0.3))
    if kb > 0:
        charge = ease(seg(t, tt(T, "batería"), tt(T, "batería") + 1.2))
        drain = 0.35 * ease(seg(t, tt(T, "pesas"), tt(T, "pesas") + 0.6)) + 0.35 * ease(seg(t, tt(T, "sprint."), tt(T, "sprint.") + 0.6))
        battery(c, 520, 950, 380, 150, max(0.05, charge - drain), kb)
        bolt(c, 520, 950, 0.9, alpha(TEXT, 255), kb * (0.5 + 0.5 * math.sin(t * 8)) * (1 - drain))
        c.text(540, 1080, "esfuerzos cortos e intensos", 40, alpha(TEXT, ease(seg(t, tt(T, "cortos") - 0.2, tt(T, "cortos") + 0.3))), "Bold")
    kp = ease(seg(t, tt(T, "pesas") - 0.2, tt(T, "pesas") + 0.3))
    if kp > 0: dumbbell(c, 330, 1230 - 20 * abs(math.sin(t * 4)), 1.0, kp); c.text(330, 1320, "pesas", 36, alpha(TEXT, kp), "Bold")
    kr = ease(seg(t, tt(T, "sprint.") - 0.3, tt(T, "sprint.") + 0.2))
    if kr > 0: stopwatch(c, 750, 1230, 1.0, kr, t); c.text(750, 1320, "sprint", 36, alpha(TEXT, kr), "Bold")

def s03(c, t, d, T):
    """Meta-analyses: with weights, more strength and muscle than placebo."""
    title(c, "LO QUE DICEN LOS ESTUDIOS", t)
    a = ease(seg(t, 0.1, 0.5))
    c.rrect([110, 560, 970, 1140], 36, alpha(hexrgb("#000000"), 0.45 * a))
    c.text(540, 615, "Ganancia de fuerza y músculo", 40, alpha(TEXT, a), "Bold")
    g = ease(seg(t, tt(T, "pesas,") - 0.2, tt(T, "pesas,") + 1.4))
    for i, (lab, val, col) in enumerate((("pesas + placebo", 0.5, LAV), ("pesas + creatina", 0.82, MINT))):
        y = 730 + i * 190
        c.text(150, y - 48, lab, 38, alpha(TEXT, a), "SemiBold", "lm")
        c.rrect([150, y, 930, y + 70], 26, alpha(hexrgb("#1A2E50"), a)); c.rrect([150, y, 150 + 780 * val * g, y + 70], 26, alpha(col, a))
    c.text(540, 1100, "varios metaanálisis · con entrenamiento de fuerza", 30, alpha(TEXT, 0.8 * a), "SemiBold")
    chip(c, 360, 1260, "+ fuerza", ease(seg(t, tt(T, "fuerza") - 0.1, tt(T, "fuerza") + 0.3)), MINT, 50, bg=hexrgb("#0A1834"))
    chip(c, 720, 1260, "+ músculo", ease(seg(t, tt(T, "músculo") - 0.1, tt(T, "músculo") + 0.3)), MINT, 50, bg=hexrgb("#0A1834"))

def s04(c, t, d, T):
    """Without training it does no magic."""
    title(c, "OJO", t)
    a = ease(seg(t, 0.05, 0.4))
    S = hexrgb("#6A4C93"); S2 = hexrgb("#4A2F70")
    c.shadow(540, 1020, 360, 30, 0.4 * a)
    c.grad("rrect", [220, 700, 860, 900], S, S2, a, r=50)                # backrest
    c.grad("rrect", [190, 860, 890, 1000], S, S2, a, r=40)                # seat
    for x in (160, 860): c.grad("rrect", [x, 780, x + 60, 1000], S, S2, a, r=30)
    for x in (230, 820): c.rrect([x, 1000, x + 30, 1040], 8, alpha(INK, a))
    tub(c, 640, 790, 0.55, a)
    c.text(540, 1110, "sin entrenar", 56, alpha(TEXT, ease(seg(t, tt(T, "sin") - 0.2, tt(T, "sin") + 0.3))), "Black")
    km = ease(seg(t, tt(T, "magia.") - 0.4, tt(T, "magia.") + 0.1))
    if km > 0:
        star = [(380 + math.cos(i * math.pi / 5 - math.pi / 2) * (46 if i % 2 == 0 else 20), 1240 + math.sin(i * math.pi / 5 - math.pi / 2) * (46 if i % 2 == 0 else 20)) for i in range(10)]
        c.poly(star, alpha(SUN, km)); c.line([(332, 1288), (428, 1192)], alpha(RED, km), 12)
        c.text(450, 1240, "no hace magia", 52, alpha(SUN, km), "Black", "lm")

def s05(c, t, d, T):
    """Brain: memory improvements, but small studies."""
    title(c, "¿Y EL CEREBRO?", t)
    a = ease(seg(t, 0.1, 0.5)); km = ease(seg(t, tt(T, "memoria,") - 0.2, tt(T, "memoria,") + 0.4))
    brain(c, 540, 790 + 8 * math.sin(t * 2), 1.15, a, km)
    c.text(540, 1060, "metaanálisis 2024", 38, alpha(TEXT, 0.85 * ease(seg(t, tt(T, "metaanálisis") - 0.2, tt(T, "metaanálisis") + 0.3))), "SemiBold")
    chip(c, 540, 1160, "▲ mejoras en la memoria", km, MINT, 46, bg=hexrgb("#0A1834"))
    chip(c, 540, 1280, "⚠ estudios pequeños", ease(seg(t, tt(T, "pequeños.") - 0.3, tt(T, "pequeños.") + 0.2)), SUN, 46, bg=hexrgb("#0A1834"))

def s06(c, t, d, T):
    """Myths: hair (DHT) and kidneys."""
    title(c, "LOS MITOS", t)
    k1 = ease(seg(t, tt(T, "En") - 0.3, tt(T, "En") + 0.2))
    if k1 > 0:
        card(c, 560, 850, k1); head_hair(c, 220, 705, k1)
        c.text(350, 660, "MITO: se cae el pelo", 42, alpha(TEXT, k1), "Bold", "lm")
        r1 = ease(seg(t, tt(T, "pelo.") - 0.5, tt(T, "pelo.") + 0.1))
        c.text(350, 730, "ensayo 2025:", 34, alpha(TEXT, 0.8 * r1), "SemiBold", "lm")
        c.text(350, 785, "no subió la hormona DHT", 40, alpha(MINT, r1), "Black", "lm")
    k2 = ease(seg(t, tt(T, "personas") - 0.4, tt(T, "personas") + 0.1))
    if k2 > 0:
        card(c, 900, 1190, k2); icon_disc(c, 220, 1045, k2); kidney(c, 190, 1045, 1.0, k2, 1); kidney(c, 252, 1045, 1.0, k2, -1)
        c.text(350, 1000, "MITO: daña los riñones", 42, alpha(TEXT, k2), "Bold", "lm")
        r2 = ease(seg(t, tt(T, "riñones.") - 0.5, tt(T, "riñones.") + 0.1))
        c.text(350, 1070, "en personas sanas:", 34, alpha(TEXT, 0.8 * r2), "SemiBold", "lm")
        c.text(350, 1125, "sin daño en los estudios", 40, alpha(MINT, r2), "Black", "lm")

def s07(c, t, d, T):
    """What can happen: +1-2 kg, mostly water inside the muscle."""
    title(c, "LO QUE SÍ PUEDE PASAR", t)
    a = ease(seg(t, 0.1, 0.5)); kk = ease(seg(t, tt(T, "kilos,") - 0.6, tt(T, "kilos,") + 0.2))
    c.shadow(540, 860, 260, 26, 0.4 * a)
    c.grad("rrect", [300, 600, 780, 850], hexrgb("#E8EEF6"), hexrgb("#AEB9C8"), a, r=50)
    c.rrect([380, 640, 700, 740], 20, alpha(INK, a))
    c.text(540, 690, "+1–2 kg" if kk > 0.5 else "0,0 kg", 64, alpha(MINT if kk > 0.5 else TEXT, a), "Black")
    kw = ease(seg(t, tt(T, "agua") - 0.4, tt(T, "agua") + 0.8))
    muscle(c, 540, 1130, 600, 110, ease(seg(t, tt(T, "sobre") - 0.4, tt(T, "sobre"))), water=kw)
    for i in range(5):
        p = (t * 0.9 + i * 0.2) % 1.0; x = 360 + i * 90; y = 940 + p * 170
        if kw > 0: c.circle(x, y, 12, alpha(hexrgb("#4FC3F7"), kw * (1 - p))); c.poly([(x - 12, y - 2), (x + 12, y - 2), (x, y - 26)], alpha(hexrgb("#4FC3F7"), kw * (1 - p)))
    c.text(540, 1290, "sobre todo agua dentro del músculo", 40, alpha(TEXT, kw), "Bold")

def scoop(c, cx, cy, s, a):
    c.line([(cx + 70 * s, cy + 10 * s), (cx + 200 * s, cy - 60 * s)], alpha(hexrgb("#E8EEF6"), a), 22 * s)
    bowl = [(cx + math.cos(math.pi * i / 30) * 100 * s, cy - 20 * s + math.sin(math.pi * i / 30) * 90 * s) for i in range(31)]
    c.grad("poly", bowl, hexrgb("#F4F7FB"), hexrgb("#9AA7B8"), a)
    mound = [(cx - 96 * s + 192 * s * i / 30, cy - 20 * s - math.sin(math.pi * i / 30) * 48 * s) for i in range(31)]
    c.poly(mound + [(cx + 96 * s, cy - 18 * s), (cx - 96 * s, cy - 18 * s)], alpha(hexrgb("#FFFFFF"), a))
    for k in range(6): c.circle(cx - 50 * s + k * 20 * s, cy - 40 * s - (k % 3) * 8 * s, 4 * s, alpha(hexrgb("#DDE4EE"), a))

def s08(c, t, d, T):
    """Dose 3-5 g/day; kidney problems -> see a doctor."""
    title(c, "LA DOSIS", t)
    a = ease(seg(t, 0.1, 0.5)); scoop(c, 300, 760, 1.0, a)
    k = ease(seg(t, tt(T, "3") - 0.2, tt(T, "3") + 0.4))
    if k > 0:
        c.text(720, 720, "3–5 g", 110, alpha(SUN, k), "Black"); c.text(720, 810, "al día", 44, alpha(TEXT, k), "SemiBold")
        c.text(540, 920, "la dosis más estudiada", 34, alpha(TEXT, 0.8 * k), "SemiBold")
    k3 = ease(seg(t, tt(T, "riñón,") - 0.5, tt(T, "riñón,") + 0.1))
    if k3 > 0:
        icon_disc(c, 300, 1060, k3); kidney(c, 270, 1060, 1.0, k3, 1); kidney(c, 332, 1060, 1.0, k3, -1)
        c.text(430, 1060, "¿problemas de riñón?", 44, alpha(SUN, k3), "Bold", "lm")
    k2 = ease(seg(t, tt(T, "médico.") - 0.6, tt(T, "médico.")))
    if k2 > 0: doctor(c, 300, 1260, k2); c.text(430, 1260, "consulta antes a un médico", 40, alpha(TEXT, k2), "Bold", "lm")

_logo = {}
def s09(c, t, d):
    """Outro: the channel's closing card (user-provided image) with a slow push-in."""
    if "img" not in _logo:
        _logo["img"] = Image.open(HERE / "assets/brand/ke_salud_hable_cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1 + 0.05 * ease_io(clamp(t / d)); w, h = W * SS, H * SS; cw, ch = w / z, h / z
    frame = _logo["img"].transform((w, h), Image.AFFINE, (cw / w, 0, (w - cw) / 2, 0, ch / h, (h - ch) / 2), Image.BICUBIC)
    c.img.paste(frame); c.d = ImageDraw.Draw(c.img, "RGBA")

SCENES = {"S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06, "S07": s07, "S08": s08, "S09": s09}
NEEDS_T = {"S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"}
FOOTAGE = {}
_footage_cache = {}
def footage_frames(sid, dur):
    """Decode the clip once: vertical 9:16 crop at 1080x1920, 30 fps, graded dark with a green cast."""
    if sid in _footage_cache: return _footage_cache[sid]
    clip, start, cx, dark = FOOTAGE[sid]; path = HERE / "assets/footage" / clip
    if not path.exists(): sys.exit(f"Missing {path}; run ./get_footage.sh first")
    vf = (f"fps={FPS},crop='min(iw,ih*9/16)':ih:'(iw-min(iw,ih*9/16))*{cx}':0,"
          f"scale={W}:{H}:flags=lanczos,eq=saturation=1.12:contrast=1.05")
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start), "-i", str(path), "-t", f"{dur + 0.6:.2f}",
                          "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)
    gy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    shade = 1 - dark * (0.55 + 0.45 * np.abs(gy - 0.45) * 2)          # darker top/bottom keeps text legible
    tint = np.array([4, 28, 8], np.float32)
    _footage_cache[sid] = [np.clip(f * shade * 0.9 + tint, 0, 255).astype(np.uint8) for f in fr]
    return _footage_cache[sid]

def footage_bg(sc, t):
    frames = footage_frames(sc["scene_id"], sc["duration_seconds"])
    f = frames[min(len(frames) - 1, max(0, int(t * FPS)))]
    return Image.fromarray(f, "RGB").resize((W * SS, H * SS), Image.BICUBIC)
def wrap(c, text, size, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if c.text_w(test, size, "SemiBold") <= maxw: cur = test
        else: lines.append(cur); cur = w
    return lines + [cur] if cur else lines

def guide(c, text, label=True):
    """Narration guide for the review copy (not part of the clean master)."""
    lines = wrap(c, text, 40, 860); y0 = 1430
    c.rrect([90, y0 - 40, 990, y0 + len(lines) * 54 + 10], 24, hexrgb("#000000", 150))
    for i, ln in enumerate(lines): c.text(540, y0 + i * 54, ln, 40, TEXT, "SemiBold")
    if label: c.text(540, 220, "BORRADOR · SIN VOZ", 30, YELLOW, "SemiBold")

def load_captions(srt_path, words_path):
    """SRT chunks + word timings -> list of (start, end, [words])."""
    words = json.loads(Path(words_path).read_text(encoding="utf-8"))["words"]
    def sec(x):
        h, m, rest = x.split(":"); s_, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s_) + int(ms) / 1000
    caps, k = [], 0
    for block in Path(srt_path).read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.strip().splitlines(); a, b = (sec(v.strip()) for v in lines[1].split("-->"))
        n = len(" ".join(lines[2:]).split()); caps.append((a, b, words[k:k + n])); k += n
    return caps

def captions(c, caps, gt, size=54):
    """Burned-in caption, current word highlighted; sits in the safe zone (y ~1390-1500)."""
    cur = next((cp for cp in caps if cp[0] <= gt < cp[1]), None)
    if not cur: return
    ws = cur[2]; space = c.text_w(" ", size); maxw = 880; lines, line, lw = [], [], 0
    for w in ws:
        wl = c.text_w(w["text"], size)
        if line and lw + space + wl > maxw: lines.append((line, lw)); line, lw = [], 0
        line.append((w, wl)); lw += (space if len(line) > 1 else 0) + wl
    lines.append((line, lw))
    y0 = 1440 - (len(lines) - 1) * 36
    for li, (line, lw) in enumerate(lines):
        y = y0 + li * 72; x = 540 - lw / 2
        c.rrect([x - 22, y - 40, x + lw + 22, y + 40], 18, hexrgb("#000000", 165))
        for w, wl in line:
            col = hexrgb("#FFD23F") if w["start"] - 0.02 <= gt < w["end"] + 0.05 else TEXT
            c.text(x, y, w["text"], size, col, "Bold", "lm"); x += wl + space

def particles(c, gt):
    """Soft drifting bokeh across the whole video, so no shot is ever fully still."""
    rnd = random.Random(42)
    for i in range(22):
        x0, sp, r = rnd.uniform(0, W), rnd.uniform(25, 60), rnd.uniform(18, 55)
        y = (rnd.uniform(0, H) - gt * sp) % (H + 200) - 100
        x = x0 + 30 * math.sin(gt * 0.7 + i)
        c.circle(x, y, r, alpha(hexrgb("#9FD8FF"), 0.05 + 0.04 * math.sin(gt * 1.3 + i)))

CAMERA = False  # set by --camera
T_GLOBAL = {}  # last start time of each spoken word (text as spoken), from voiceover/narracion_palabras.json
WORDS = []
def load_word_times():
    WORDS.extend(json.loads((HERE / "voiceover/narracion_palabras.json").read_text(encoding="utf-8"))["words"])

def scene_times(sc):
    """Word -> start time relative to the scene, first occurrence inside the scene (so repeated words don't clash)."""
    a, b = sc["start_seconds"] - 0.3, sc["start_seconds"] + sc["duration_seconds"]; T = {}
    for w in WORDS:
        if a <= w["start"] < b: T.setdefault(w["text"], w["start"] - sc["start_seconds"])
    return T
load_word_times() if (HERE / "voiceover/narracion_palabras.json").exists() else None

def camera(img, sc, t):
    """Slow documentary-style push-in/out with a gentle drift; direction alternates per scene."""
    d = sc["duration_seconds"]; k = int(sc["scene_id"][1:])
    x = ease_io(clamp(t / d)); pin = k % 2 == 0
    z = 1.0 + 0.07 * (x if pin else 1 - x) + 0.015 * (1 - ease(clamp(t / 0.35)))  # small punch at the cut
    dx = (0.012 if k % 3 else -0.012) * (x - 0.5); dy = 0.008 * math.sin(k + x * math.pi)
    w, h = img.size; cw, ch = w / z, h / z
    x0 = clamp((w - cw) / 2 + dx * w, 0, w - cw); y0 = clamp((h - ch) / 2 + dy * h, 0, h - ch)  # never show past the edge
    return img.transform((w, h), Image.AFFINE, (cw / w, 0, x0, 0, ch / h, y0), Image.BICUBIC)

def render_scene(bg, sc, t, with_guide, caps=None, gt=0.0):
    real = sc["scene_id"] in FOOTAGE
    c = Canvas(footage_bg(sc, t) if real else bg)
    if not real: particles(c, sc["start_seconds"] + t)
    if sc["scene_id"] in NEEDS_T: SCENES[sc["scene_id"]](c, t, sc["duration_seconds"], scene_times(sc))
    else: SCENES[sc["scene_id"]](c, t, sc["duration_seconds"])
    if CAMERA and sc["scene_id"] != "S09": c.img = camera(c.img, sc, t); c.d = ImageDraw.Draw(c.img, "RGBA")
    if with_guide: guide(c, sc["voiceover"])
    if caps and sc["scene_id"] != "S09": captions(c, caps, gt)  # same caption on both sides of a crossfade; never moved by the camera
    return c

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio"); ap.add_argument("--guide", action="store_true")
    ap.add_argument("--stills", help="also save a PNG per scene into this folder")
    ap.add_argument("--captions", help="SRT to burn in (needs voiceover/narracion_palabras.json for word highlight)")
    ap.add_argument("--camera", action="store_true", help="slow push-in/out camera moves per scene")
    args = ap.parse_args()
    global CAMERA; CAMERA = args.camera
    manifest = json.loads((HERE / "scenes.json").read_text(encoding="utf-8"))
    scenes = manifest["scenes"]; total = sum(s["duration_seconds"] for s in scenes)
    out = (HERE / args.out); out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): sys.exit(f"Refusing to overwrite {out}; choose a new version name.")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if args.audio: cmd += ["-i", str(HERE / args.audio)]
    else: cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    bg = make_background(); XF = 0.2  # crossfade seconds
    caps = load_captions(HERE / args.captions, HERE / "voiceover/narracion_palabras.json") if args.captions else None
    stills = Path(HERE / args.stills) if args.stills else None
    if stills: stills.mkdir(parents=True, exist_ok=True)
    frame_total = round(total * FPS); start = 0.0; idx = 0
    for f in range(frame_total):
        gt = f / FPS
        while idx < len(scenes) - 1 and gt >= start + scenes[idx]["duration_seconds"]:
            start += scenes[idx]["duration_seconds"]; idx += 1
        sc = scenes[idx]; t = gt - start
        keep = {sc["scene_id"], scenes[idx - 1]["scene_id"] if idx else None}
        for k in [k for k in _footage_cache if k not in keep]: del _footage_cache[k]   # keep memory low
        frame = render_scene(bg, sc, t, args.guide, caps, gt).final()
        if idx > 0 and t < XF:
            prev = scenes[idx - 1]
            pf = render_scene(bg, prev, prev["duration_seconds"] + t, args.guide, caps, gt).final()
            frame = Image.blend(pf, frame, ease_io(t / XF))
        if stills and abs(t - sc["duration_seconds"] * 0.75) <= 0.5 / FPS + 1e-6:
            frame.save(stills / f"{sc['scene_id']}.png")
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    if ff.wait(): sys.exit("ffmpeg failed")
    print(out)

if __name__ == "__main__":
    main()
