#!/usr/bin/env python3
"""Render "¿Qué le puede hacer a tu salud el Mapocho contaminado?": code motion graphics (Pillow + FFmpeg).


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
MUD = hexrgb("#A0703A")  # murky, metal-laden water
METAL_COLS = (hexrgb("#FF8A3D"), hexrgb("#B87333"), hexrgb("#9E9E9E"), hexrgb("#C0CA33"))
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
    pts = []
    for i in range(90):
        u = 2 * math.pi * i / 90; du = math.atan2(math.sin(u), math.cos(u)) if side > 0 else math.atan2(math.sin(u - math.pi), math.cos(u - math.pi))
        notch = 0.42 * math.exp(-du * du / 0.22)
        pts.append((cx + math.cos(u) * 34 * s - side * notch * 34 * s, cy + math.sin(u) * 52 * s))
    c.poly(pts, alpha(hexrgb("#E0607E"), a))

def check(c, x, y, s, col, a):
    c.line([(x - 40 * s, y), (x - 10 * s, y + 32 * s), (x + 46 * s, y - 36 * s)], alpha(col, a), 16 * s)

def cross(c, x, y, s, col, a, w=16):
    c.line([(x - 38 * s, y - 38 * s), (x + 38 * s, y + 38 * s)], alpha(col, a), w * s)
    c.line([(x + 38 * s, y - 38 * s), (x - 38 * s, y + 38 * s)], alpha(col, a), w * s)

def icon_disc(c, x, y, a, r=90, col=None):
    c.circle(x, y, r, alpha(col or hexrgb("#FFFFFF"), a))

def brain(c, cx, cy, s, a):
    c.grad("ellipse", [cx - 260 * s, cy - 190 * s, cx + 10 * s, cy + 170 * s], hexrgb("#F7A8C4"), hexrgb("#C2185B"), a)
    c.grad("ellipse", [cx - 10 * s, cy - 190 * s, cx + 260 * s, cy + 170 * s], hexrgb("#F7A8C4"), hexrgb("#C2185B"), a)
    c.line([(cx, cy - 185 * s), (cx, cy + 160 * s)], alpha(hexrgb("#7A0E3A"), a), 6 * s)
    rnd = random.Random(5)
    for side in (-1, 1):
        for j in range(5):
            y0 = cy - 130 * s + j * 62 * s; x0 = cx + side * 30 * s
            c.line([(x0 + side * i * 10 * s, y0 + math.sin(i * 0.9 + j + rnd.random()) * 14 * s) for i in range(21)], alpha(hexrgb("#8E1240"), 0.75 * a), 5 * s)

def metal_tile(c, cx, cy, sym, name, a, s=1.0, col=None):
    col = col or MUD; w = 170 * s
    c.grad("rrect", [cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], hexrgb("#2A3B55"), hexrgb("#121C2E"), a, r=22 * s)
    c.rrect([cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], 22 * s, None, alpha(col, a), 5 * s)
    c.text(cx, cy - 12 * s, sym, 74 * s, alpha(col, a), "Black"); c.text(cx, cy + 52 * s, name, 24 * s, alpha(TEXT, a), "SemiBold")

def lerpc(c1, c2, x):
    return tuple(int(lerp(c1[i], c2[i], clamp(x))) for i in range(3)) + (255,)

def river_path():
    return [(540 + 230 * math.sin(i * 0.11) - 60 + i * 2.2, 560 + i * 9) for i in range(70)]

def water_band(c, pts, width, col, a, t, waves=True):
    c.line(pts, alpha(col, a), width)
    if waves:
        for k in range(0, len(pts) - 6, 6):
            x, y = pts[k]; ph = (t * 2 + k * 0.3) % 1
            c.line([(x - 30, y + 8 * math.sin(ph * 6)), (x + 30, y + 8 * math.sin(ph * 6 + 1))], alpha(hexrgb("#FFFFFF"), 0.18 * a), 4)

def s01(c, t, d, T):
    """Hook: a river turning from blue to murky."""
    title(c, "¿EL MAPOCHO TE PUEDE ENFERMAR?", t)
    a = ease(seg(t, 0.1, 0.6)); mud = ease(seg(t, 0.8, 3.0))
    pts = river_path()
    water_band(c, pts, 170, lerpc(hexrgb("#2E86DE"), MUD, mud), a, t)
    rnd = random.Random(2)
    for i in range(int(40 * mud)):
        k = rnd.randrange(len(pts)); x, y = pts[k]; c.circle(x + rnd.uniform(-60, 60), y + rnd.uniform(-20, 20), rnd.uniform(5, 10), alpha(METAL_COLS[i % 4], 0.85 * a))
    chip(c, 540, 1300, "datos al 21 de diciembre de 2026", ease(seg(t, 1.0, 1.5)), TEXT, 36, bg=hexrgb("#0A1834"))

def s02(c, t, d, T):
    """Map: mine -> San Francisco river -> Mapocho -> Santiago."""
    title(c, "¿QUÉ PASÓ?", t)
    a = ease(seg(t, 0.1, 0.5))
    for x0, h0 in ((500, 300), (700, 380), (880, 280)):  # cordillera
        c.poly([(x0 - 200, 900), (x0, 900 - h0), (x0 + 200, 900)], alpha(hexrgb("#33475F"), a))
        c.poly([(x0 - 60, 900 - h0 + 90), (x0, 900 - h0), (x0 + 60, 900 - h0 + 90)], alpha(hexrgb("#E8EEF6"), a))
    km = ease(seg(t, tt(T, "Bronces") - 0.6, tt(T, "Bronces")))
    if km > 0:
        c.rrect([770, 610, 930, 700], 14, alpha(hexrgb("#5B6B82"), km)); c.rrect([800, 560, 840, 615], 6, alpha(hexrgb("#5B6B82"), km))
        c.text(850, 735, "mina Los Bronces", 34, alpha(TEXT, km), "Bold")
    p1 = [(850 - i * 4.2, 770 + i * 4 + 18 * math.sin(i * 0.15)) for i in range(60)]
    p2 = [(p1[-1][0] - i * 4.5, p1[-1][1] + i * 3.2 + 14 * math.sin(i * 0.2)) for i in range(70)]
    kf = ease(seg(t, tt(T, "metales") - 0.3, tt(T, "Francisco,") + 0.2)); kp = ease(seg(t, tt(T, "Francisco,") - 0.2, tt(T, "Mapocho.") + 0.2))
    if kf > 0: c.line(p1[:max(2, int(len(p1) * kf))], alpha(MUD, a), 26); c.text(800, 960, "río San Francisco", 32, alpha(TEXT, kf), "SemiBold", "lm")
    if kp > 0: c.line(p2[:max(2, int(len(p2) * kp))], alpha(MUD, a), 38); c.text(330, 1060, "río Mapocho", 36, alpha(SUN, kp), "Bold")
    ks = ease(seg(t, tt(T, "Mapocho.") - 0.3, tt(T, "Mapocho.") + 0.3))
    if ks > 0:
        for i, (bw, bh) in enumerate(((60, 120), (50, 180), (70, 90), (45, 150), (60, 110))):
            x = 110 + i * 64; c.rrect([x, 1300 - bh, x + bw, 1300], 6, alpha(hexrgb("#7B8FA8"), ks))
        c.text(270, 1340, "Santiago", 32, alpha(TEXT, ks), "Bold")
    if kf > 0:  # metal particles drifting downstream
        path = p1 + p2; n = int(len(path) * max(kf * 0.46, kp))
        for j in range(14):
            k = int(((t * 0.35 + j / 14) % 1) * max(1, n - 1)); x, y = path[k]
            c.circle(x + 8 * math.sin(j), y, 8, alpha(METAL_COLS[j % 4], a))
    chip(c, 760, 1300, "desde fines de noviembre", ease(seg(t, 0.4, 0.9)), TEXT, 34, bg=hexrgb("#0A1834"))

def s03(c, t, d, T):
    """Seven metals over the irrigation norm; manganese up to 94x."""
    title(c, "7 METALES SOBRE LA NORMA", t)
    ks = seg(t, tt(T, "siete") - 0.2, tt(T, "siete") + 1.0)
    syms = (("Mn", "manganeso"), ("Cu", "cobre"), ("Cd", "cadmio"), ("Fe", "hierro"), ("Co", "cobalto"), ("Al", "aluminio"), ("Zn", "zinc"))
    for i, (sy, nm) in enumerate(syms):
        row, col = divmod(i, 4); n = 4 if row == 0 else 3
        x = 540 + (col - (n - 1) / 2) * 200; y = 600 + row * 200
        metal_tile(c, x, y, sy, nm, ease(seg(ks, i / 8, i / 8 + 0.3)), 0.95, SUN if sy == "Mn" else MUD)
    c.text(540, 840 + 50, "norma chilena de agua de riego (NCh 1333) · estudio Lo Barnechea", 26, alpha(TEXT, 0.8 * ease(ks)), "SemiBold")
    km = ease(seg(t, tt(T, "manganeso") - 0.2, tt(T, "manganeso") + 0.3))
    if km > 0:
        c.rrect([110, 960, 970, 1250], 30, alpha(hexrgb("#000000"), 0.5 * km))
        c.text(150, 1005, "límite", 32, alpha(TEXT, km), "SemiBold", "lm"); c.rrect([380, 990, 389, 1020], 4, alpha(MINT, km))
        g = ease(seg(t, tt(T, "manganeso"), tt(T, "94") + 0.4))
        c.text(150, 1075, "manganeso", 32, alpha(TEXT, km), "SemiBold", "lm"); c.rrect([380, 1058, 380 + 560 * g, 1092], 10, alpha(SUN, km))
        c.text(540, 1170, f"hasta ×{int(round(94 * g))}", 72, alpha(SUN, km), "Black")
        c.text(540, 1225, "medición del Gobierno de Santiago", 26, alpha(TEXT, 0.8 * km), "SemiBold")

def faucet(c, cx, cy, a, t):
    c.rrect([cx - 160, cy - 40, cx + 40, cy + 20], 20, alpha(hexrgb("#C9D3E0"), a))
    c.rrect([cx + 10, cy - 40, cx + 70, cy + 90], 22, alpha(hexrgb("#C9D3E0"), a))
    c.rrect([cx - 90, cy - 90, cx - 40, cy - 40], 10, alpha(hexrgb("#AEB9C8"), a))
    p = (t * 1.3) % 1; y = cy + 110 + p * 120
    c.circle(cx + 40, y, 16, alpha(hexrgb("#4FC3F7"), a * (1 - p))); c.poly([(cx + 24, y - 4), (cx + 56, y - 4), (cx + 40, y - 34)], alpha(hexrgb("#4FC3F7"), a * (1 - p)))

def s04(c, t, d, T):
    """Tap water is safe (authorities); the risk is the river."""
    title(c, "LO IMPORTANTE", t)
    a = ease(seg(t, tt(T, "agua") - 0.4, tt(T, "agua"))); faucet(c, 360, 680, a, t)
    k = ease(seg(t, tt(T, "segura.") - 0.3, tt(T, "segura.") + 0.2))
    if k > 0:
        icon_disc(c, 780, 690, k, 80, MINT); check(c, 780, 690, 1.0, TEXT, k)
        c.text(540, 920, "agua potable de tu casa: segura", 44, alpha(TEXT, k), "Black"); c.text(540, 975, "según las autoridades", 32, alpha(TEXT, 0.8 * k), "SemiBold")
    kr = ease(seg(t, tt(T, "riesgo") - 0.3, tt(T, "riesgo") + 0.2))
    if kr > 0:
        c.rrect([110, 1070, 970, 1290], 30, alpha(hexrgb("#000000"), 0.5 * kr))
        water_band(c, [(170 + i * 8, 1180 + 14 * math.sin(i * 0.4 + t * 3)) for i in range(40)], 60, MUD, kr, t, False)
        c.text(520, 1150, "⚠ el riesgo", 46, alpha(SUN, kr), "Black", "lm"); c.text(520, 1210, "está en el río", 46, alpha(TEXT, kr), "Black", "lm")

def hand(c, cx, cy, a):
    S = hexrgb("#FFB997")
    c.rrect([cx - 90, cy - 40, cx + 90, cy + 150], 60, alpha(S, a))
    for i, (dx, h) in enumerate(((-66, 150), (-22, 185), (22, 175), (66, 140))):
        c.rrect([cx + dx - 20, cy - h, cx + dx + 20, cy + 10], 20, alpha(S, a))
    c.poly([(cx - 90, cy + 40), (cx - 160, cy - 40), (cx - 130, cy - 70), (cx - 70, cy)], alpha(S, a))

def s05(c, t, d, T):
    """Skin contact -> irritation."""
    title(c, "SI LA TOCAS", t)
    a = ease(seg(t, 0.1, 0.5)); hand(c, 540, 820 - 30 * ease(seg(t, 0.2, 1.2)), a)
    water_band(c, [(100 + i * 22, 1020 + 16 * math.sin(i * 0.5 + t * 3)) for i in range(40)], 90, MUD, a, t)
    k = ease(seg(t, tt(T, "irritarte") - 0.2, tt(T, "irritarte") + 0.5)); rnd = random.Random(4)
    for i in range(int(18 * k)):
        c.circle(540 + rnd.uniform(-80, 80), 790 + rnd.uniform(-80, 120), rnd.uniform(7, 13), alpha(RED, 0.8))
    chip(c, 540, 1200, "contacto → irritación de la piel", k, TEXT, 44, bg=hexrgb("#0A1834"))

def stomach(c, cx, cy, a):
    c.rrect([cx + 70, cy - 250, cx + 120, cy - 40], 25, alpha(hexrgb("#F48FB1"), a))           # esophagus
    c.grad("ellipse", [cx - 190, cy - 90, cx + 140, cy + 160], hexrgb("#F48FB1"), hexrgb("#C2185B"), a)
    c.grad("ellipse", [cx - 40, cy - 110, cx + 150, cy + 30], hexrgb("#F48FB1"), hexrgb("#D81B60"), a)
    c.rrect([cx - 230, cy + 60, cx - 140, cy + 110], 25, alpha(hexrgb("#E57FA5"), a))          # duodenum
    for k in range(3): c.arc([cx - 150 + k * 30, cy - 40 + k * 25, cx + 90 - k * 30, cy + 130 - k * 20], 200, 340, alpha(hexrgb("#FFB3CC"), 0.5 * a), 5)
    c.text(cx - 20, cy + 210, "estómago", 34, alpha(TEXT, a), "SemiBold")

def s06(c, t, d, T):
    """Swallowing it: copper -> nausea, vomiting, diarrhoea."""
    title(c, "SI LA TRAGAS", t)
    a = ease(seg(t, 0.1, 0.5)); stomach(c, 420, 780, a)
    metal_tile(c, 800, 700, "Cu", "cobre", ease(seg(t, tt(T, "cobre") - 0.2, tt(T, "cobre") + 0.3)), 1.0, POWER)
    for i, (w, lab) in enumerate((("náuseas,", "náuseas"), ("vómitos", "vómitos"), ("diarrea.", "diarrea"))):
        chip(c, 230 + i * 310, 1160, lab, ease(seg(t, tt(T, w) - 0.1, tt(T, w) + 0.3)), SUN, 46, bg=hexrgb("#0A1834"))

def s07(c, t, d, T):
    """Long-term: manganese -> nervous system; cadmium -> kidneys."""
    title(c, "A LARGO PLAZO", t)
    chip(c, 540, 560, "si se toma o se cocina con ella por mucho tiempo", ease(seg(t, tt(T, "tiempo,") - 0.6, tt(T, "tiempo,"))), TEXT, 32, bg=hexrgb("#0A1834"))
    k1 = ease(seg(t, tt(T, "manganeso") - 0.2, tt(T, "manganeso") + 0.3))
    if k1 > 0:
        brain(c, 330, 830, 0.62, k1); metal_tile(c, 760, 790, "Mn", "manganeso", k1, 0.8, SUN)
        c.text(540, 1000, "sistema nervioso", 46, alpha(TEXT, ease(seg(t, tt(T, "sistema") - 0.2, tt(T, "sistema") + 0.3))), "Black")
    k2 = ease(seg(t, tt(T, "cadmio,") - 0.2, tt(T, "cadmio,") + 0.3))
    if k2 > 0:
        icon_disc(c, 330, 1170, k2, 85); kidney(c, 300, 1170, 1.0, k2, 1); kidney(c, 362, 1170, 1.0, k2, -1)
        metal_tile(c, 760, 1170, "Cd", "cadmio", k2, 0.8, MUD)
        c.text(540, 1300, "riñones", 46, alpha(TEXT, ease(seg(t, tt(T, "riñones.") - 0.2, tt(T, "riñones.") + 0.3))), "Black")

def swimmer(c, x, y, a):
    icon_disc(c, x, y, a, 90, hexrgb("#E3F2FD")); c.circle(x - 10, y - 20, 18, alpha(hexrgb("#FFB997"), a))
    c.line([(x - 60, y + 10), (x - 20, y + 4), (x + 30, y - 30)], alpha(hexrgb("#FFB997"), a), 12)
    c.line([(x - 70 + i * 7, y + 36 + 8 * math.sin(i)) for i in range(21)], alpha(hexrgb("#1E88E5"), a), 9)

def dog(c, x, y, a):
    icon_disc(c, x, y, a, 90, hexrgb("#FFF3E0")); B = hexrgb("#8D6E63")
    c.circle(x, y, 44, alpha(B, a)); c.ellipse([x - 62, y - 40, x - 30, y + 26], alpha(hexrgb("#5D4037"), a)); c.ellipse([x + 30, y - 40, x + 62, y + 26], alpha(hexrgb("#5D4037"), a))
    c.circle(x - 16, y - 8, 6, alpha(INK, a)); c.circle(x + 16, y - 8, 6, alpha(INK, a)); c.ellipse([x - 12, y + 10, x + 12, y + 26], alpha(INK, a))

def can(c, x, y, a):
    icon_disc(c, x, y, a, 90, hexrgb("#E8F5E9")); G = hexrgb("#43A047")
    c.rrect([x - 46, y - 30, x + 30, y + 46], 14, alpha(G, a)); c.line([(x + 26, y - 10), (x + 66, y - 44)], alpha(G, a), 14)
    c.arc([x - 50, y - 70, x + 10, y - 10], 180, 360, alpha(G, a), 9)
    for i in range(3): c.circle(x + 76 + i * 6, y - 40 + i * 16, 5, alpha(hexrgb("#1E88E5"), a))

def s08(c, t, d, T):
    """What to do: don't swim, don't let pets drink, don't use it to water or cook."""
    title(c, "QUÉ HACER", t)
    rows = (("bañes", swimmer, "no te bañes en el río"), ("mascotas", dog, "que tus mascotas no beban"), ("regar", can, "no la uses para regar ni cocinar"))
    for i, (w, ic, lab) in enumerate(rows):
        k = ease(seg(t, tt(T, w) - 0.4, tt(T, w) + 0.1)); y = 640 + i * 230
        if k <= 0: continue
        ic(c, 230, y, k); cross(c, 230, y, 1.55, RED, k * ease(seg(t, tt(T, w), tt(T, w) + 0.3)), 11)
        c.text(360, y, lab, 42, alpha(TEXT, k), "Bold", "lm")

def pot(c, cx, cy, a, t):
    for i in range(3):  # flame
        x = cx - 70 + i * 70; f = 0.8 + 0.2 * math.sin(t * 12 + i)
        c.poly([(x - 26, cy + 170), (x, cy + 170 - 70 * f), (x + 26, cy + 170)], alpha(POWER, a)); c.poly([(x - 12, cy + 170), (x, cy + 170 - 38 * f), (x + 12, cy + 170)], alpha(SUN, a))
    c.grad("rrect", [cx - 170, cy - 60, cx + 170, cy + 140], hexrgb("#B0BEC5"), hexrgb("#546E7A"), a, r=30)
    for sd in (-1, 1): c.rrect([cx + sd * 170 - (40 if sd < 0 else 0), cy - 30, cx + sd * 170 + (0 if sd < 0 else 40), cy + 0], 12, alpha(hexrgb("#455A64"), a))
    c.ellipse([cx - 160, cy - 85, cx + 160, cy - 35], alpha(MUD, a))
    for j in range(8):
        p = (t * 0.8 + j / 8) % 1; x = cx - 120 + j * 34
        c.circle(x, cy - 60 - p * 40, 7 + 6 * p, alpha(hexrgb("#FFFFFF"), 0.6 * a * (1 - p)))
        if j % 3 == 0: c.circle(x + 6, cy - 60, 6, alpha(METAL_COLS[j % 4], a))

def s09(c, t, d, T):
    """Boiling does not remove metals."""
    title(c, "OJO", t)
    a = ease(seg(t, 0.1, 0.5)); pot(c, 540, 800, a, t)
    c.text(540, 1090, "hervir el agua", 54, alpha(TEXT, ease(seg(t, tt(T, "hervir") - 0.2, tt(T, "hervir") + 0.3))), "Black")
    k = ease(seg(t, tt(T, "elimina") - 0.3, tt(T, "elimina") + 0.2))
    if k > 0:
        w = 820; c.rrect([540 - w / 2, 1150, 540 + w / 2, 1270], 40, alpha(RED, k))
        c.text(540, 1210, "NO elimina los metales", 58, alpha(TEXT, k), "Black")

_logo = {}
def s10(c, t, d):
    """Outro: the channel's closing card (user-provided image) with a slow push-in."""
    if "img" not in _logo:
        _logo["img"] = Image.open(HERE / "assets/brand/ke_salud_hable_cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1 + 0.05 * ease_io(clamp(t / d)); w, h = W * SS, H * SS; cw, ch = w / z, h / z
    frame = _logo["img"].transform((w, h), Image.AFFINE, (cw / w, 0, (w - cw) / 2, 0, ch / h, (h - ch) / 2), Image.BICUBIC)
    c.img.paste(frame); c.d = ImageDraw.Draw(c.img, "RGBA")

SCENES = {"S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06, "S07": s07, "S08": s08, "S09": s09, "S10": s10}
NEEDS_T = {"S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09"}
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
    if CAMERA and sc["scene_id"] != "S10": c.img = camera(c.img, sc, t); c.d = ImageDraw.Draw(c.img, "RGBA")
    if with_guide: guide(c, sc["voiceover"])
    if caps and sc["scene_id"] != "S10": captions(c, caps, gt)  # same caption on both sides of a crossfade; never moved by the camera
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
