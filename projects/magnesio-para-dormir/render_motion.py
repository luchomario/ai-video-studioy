#!/usr/bin/env python3
"""Render "¿El magnesio de verdad te ayuda a dormir?": code motion graphics (Pillow + FFmpeg).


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

BG1, BG2 = hexrgb("#0E2350"), hexrgb("#050B1E")  # night navy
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


# ---------- palette for this video: night navy + mint/teal, brand yellow ----------
MINT, TEAL, SUN = hexrgb("#3DDC97"), hexrgb("#29B6F6"), hexrgb("#FFD23F")
RED, MOON, INK, LAV = hexrgb("#FF5C6C"), hexrgb("#FFF4C2"), hexrgb("#07142A"), hexrgb("#B39DDB")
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

def moon(c, x, y, r, a=1.0):
    c.glow(x, y, r * 1.6, MOON, 0.3 * a); c.circle(x, y, r, alpha(MOON, a))
    c.circle(x + r * 0.45, y - r * 0.3, r * 0.85, alpha(hexrgb("#0B1A38"), a))

def stars(c, t, a=1.0):
    rnd = random.Random(3)
    for i in range(40):
        x, y = rnd.uniform(40, 1040), rnd.uniform(120, 1300); r = rnd.uniform(2, 5)
        c.circle(x, y, r, alpha(MOON, a * (0.35 + 0.35 * math.sin(t * 2 + i))))

def element(c, cx, cy, s, a=1.0):
    """Periodic-table tile for magnesium."""
    w = 300 * s
    c.glow(cx, cy, 260 * s, MINT, 0.35 * a)
    c.grad("rrect", [cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], hexrgb("#1F4F7A"), hexrgb("#0B1F3E"), a, r=30 * s)
    c.rrect([cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], 30 * s, None, alpha(MINT, a), 6 * s)
    c.text(cx - w / 2 + 30 * s, cy - w / 2 + 40 * s, "12", 40 * s, alpha(TEXT, a), "Bold", "lm")
    c.text(cx, cy, "Mg", 150 * s, alpha(MINT, a), "Black")
    c.text(cx, cy + w / 2 - 45 * s, "Magnesio", 40 * s, alpha(TEXT, a), "SemiBold")

def capsule(c, cx, cy, s, ang=-30, a=1.0):
    """Two-tone capsule drawn as a rotated rounded bar."""
    L, R = 220 * s, 60 * s; th = math.radians(ang); ux, uy = math.cos(th), math.sin(th); px, py = -uy, ux
    def half(k0, k1, col):
        pts = []
        for i in range(21):
            k = k0 + (k1 - k0) * i / 20; pts.append((cx + ux * L * k + px * R, cy + uy * L * k + py * R))
        for i in range(21):
            k = k1 - (k1 - k0) * i / 20; pts.append((cx + ux * L * k - px * R, cy + uy * L * k - py * R))
        c.poly(pts, alpha(col, a))
    half(-0.5, 0, hexrgb("#E8EEF6")); half(0, 0.5, MINT)
    for e, col in ((-0.5, hexrgb("#E8EEF6")), (0.5, MINT)): c.circle(cx + ux * L * e, cy + uy * L * e, R, alpha(col, a))
    c.line([(cx + px * R, cy + py * R), (cx - px * R, cy - py * R)], alpha(hexrgb("#0B1F3E"), 0.5 * a), 4)

def s01(c, t, d):
    """Hook: magnesium tile + capsule under the moon."""
    stars(c, t, ease(seg(t, 0, 0.5))); moon(c, 820, 560, 80, ease(seg(t, 0, 0.5)))
    a = ease(seg(t, 0.1, 0.5)); element(c, 470, 920 + 10 * math.sin(t * 2), 1.15, a)
    capsule(c, 760, 1180, 0.9, -30 + 6 * math.sin(t * 2), ease(seg(t, 0.5, 0.9)))
    title(c, "¿MAGNESIO PARA DORMIR?", t)

def s02(c, t, d):
    """Most searched: search bar typing + rising trend."""
    title(c, "LO QUE MÁS SE BUSCA", t)
    a = ease(seg(t, 0.1, 0.5)); q = "magnesio para dormir"; n = int(len(q) * seg(t, 0.4, 2.0))
    c.rrect([110, 600, 970, 720], 60, alpha(hexrgb("#FFFFFF"), a)); c.circle(180, 660, 26, None, alpha(INK, a), 7)
    c.line([(198, 678), (222, 702)], alpha(INK, a), 8)
    c.text(240, 660, q[:n] + ("|" if int(t * 3) % 2 else ""), 46, alpha(INK, a), "SemiBold", "lm")
    k = ease(seg(t, 1.6, 2.1))
    if k > 0:
        X0, Y0 = 170, 1180; pts = [(X0 + i * 37, Y0 - 300 * (i / 20) ** 1.6 - 18 * math.sin(i * 1.3)) for i in range(int(21 * ease(seg(t, 1.6, 3.0))) + 1)]
        c.rrect([110, 820, 970, 1240], 30, alpha(hexrgb("#000000"), 0.35 * k))
        if len(pts) > 1: c.line(pts, alpha(MINT, k), 9); c.circle(*pts[-1], 14, alpha(SUN, k))
        c.text(150, 860, "interés en búsquedas", 34, alpha(TEXT, 0.8 * k), "SemiBold", "lm")

def s03(c, t, d, T):
    """Hundreds of processes in the body, then a calming nerve wave."""
    title(c, "¿POR QUÉ SE RELACIONA?", t)
    k2 = ease(seg(t, T["calman"] - 0.1, T["calman"] + 0.5))
    a = ease(seg(t, 0.1, 0.5)) * (1 - 0.55 * k2); cx, top = 540, 500
    B1, B2 = hexrgb("#2B5A8C"), hexrgb("#14335C")
    c.grad("ellipse", [cx - 64, top, cx + 64, top + 136], B1, B2, a)
    c.grad("rrect", [cx - 130, top + 152, cx + 130, top + 450], B1, B2, a, r=64)
    for sd in (-1, 1):
        c.grad("rrect", [cx + sd * 162 - 30, top + 168, cx + sd * 162 + 30, top + 450], B1, B2, a, r=30)
        c.grad("rrect", [cx + sd * 64 - 44, top + 430, cx + sd * 64 + 44, top + 660], B1, B2, a, r=40)
    rnd = random.Random(9); k = seg(t, T["cientos"] - 0.2, T["cientos"] + 1.6)
    for i in range(int(70 * k)):
        x = cx + rnd.uniform(-120, 120); y = top + rnd.uniform(165, 640)
        c.circle(x, y, 8, alpha(SUN if i % 3 else MINT, 0.9 * a))
    if k > 0 and t < T["calman"]: chip(c, 540, 1250, "+300 procesos", ease(k * 3), SUN, 46)
    if k2 > 0:  # nerve signal: jagged -> smooth
        c.rrect([110, 1180, 970, 1370], 30, alpha(hexrgb("#000000"), 0.55 * k2))
        calm = ease(seg(t, T["calman"] + 0.2, T["calman"] + 1.6))
        pts = []
        for i in range(160):
            x = 140 + i * 5.1; j = math.sin(i * 1.7 + t * 9) * 60 * (1 - calm) + math.sin(i * 0.12 + t * 2) * 34 * calm
            pts.append((x, 1300 + j * 0.8))
        c.line(pts, alpha(MINT if calm > 0.5 else RED, k2), 7)
        c.text(540, 1218, "sistema nervioso: más calma", 36, alpha(TEXT, k2 * calm), "Bold")

def s04(c, t, d, T):
    """Meta-analysis: ~17 min sooner, but low quality."""
    title(c, "¿QUÉ DICE LA CIENCIA?", t)
    a = ease(seg(t, T["metaanálisis"] - 0.2, T["metaanálisis"] + 0.3))
    if a > 0:
        c.rrect([110, 560, 970, 1180], 36, alpha(hexrgb("#000000"), 0.45 * a))
        c.text(540, 610, "Tiempo en quedarse dormido", 38, alpha(TEXT, a), "Bold")
        g = ease(seg(t, T["17"] - 0.6, T["17"] + 0.4))
        for i, (lab, val, col) in enumerate((("placebo", 1.0, LAV), ("magnesio", 1.0 - 0.45 * g, MINT))):
            y = 760 + i * 170
            c.text(150, y, lab, 40, alpha(TEXT, a), "SemiBold", "lm")
            c.rrect([360, y - 36, 360 + 560 * val * ease(seg(t, T["metaanálisis"], T["metaanálisis"] + 0.8)), y + 36], 24, alpha(col, a))
        k = ease(seg(t, T["17"], T["17"] + 0.4))
        if k > 0: c.text(540, 1100, "≈ 17 min antes", 64, alpha(MINT, k), "Black")
        c.text(540, 1150, "adultos mayores · metaanálisis 2021", 30, alpha(TEXT, 0.8 * a), "SemiBold")
    chip(c, 540, 1290, "⚠ estudios de baja calidad", ease(seg(t, T["baja"] - 0.3, T["baja"] + 0.2)), SUN, 46)

def person_icon(c, x, y, s, col, a=1.0):
    c.circle(x, y - 26 * s, 16 * s, alpha(col, a)); c.rrect([x - 20 * s, y - 6 * s, x + 20 * s, y + 34 * s], 12 * s, alpha(col, a))

def s05(c, t, d, T):
    """2025 trial: 155 poor sleepers, real but small improvement."""
    title(c, "ENSAYO 2025", t)
    grid = seg(t, 0.3, 2.2)
    for i in range(int(grid * 60)):
        x, y = 198 + (i % 10) * 76, 580 + (i // 10) * 94
        person_icon(c, x, y, 0.8, TEAL, ease(seg(t, 0.3 + i * 0.03, 0.6 + i * 0.03)))
    chip(c, 540, 1150, "155 adultos que dormían mal", ease(seg(t, T["155"] - 0.1, T["155"] + 0.4)), TEXT, 42)
    k = ease(seg(t, T["real,"] - 0.3, T["real,"] + 0.3))
    if k > 0:
        c.rrect([110, 1215, 970, 1375], 30, alpha(hexrgb("#000000"), 0.55 * k))
        c.text(150, 1255, "mejora", 36, alpha(TEXT, k), "SemiBold", "lm")
        v = ease(seg(t, T["real,"], T["pequeña."] + 0.3)) * 0.22
        c.rrect([150, 1295, 930, 1345], 25, alpha(hexrgb("#1A2E50"), k)); c.rrect([150, 1295, 150 + 780 * v, 1345], 25, alpha(MINT, k))
        kk = ease(seg(t, T["pequeña."] - 0.1, T["pequeña."] + 0.3))
        if kk > 0: c.text(930, 1255, "REAL, PERO PEQUEÑA", 36, alpha(SUN, kk), "Black", "rm")

def s06(c, t, d, T):
    """Verdict gauge + 'not a sleeping pill'."""
    title(c, "EN RESUMEN", t)
    a = ease(seg(t, 0.2, 0.6)); gx, gy, R = 540, 920, 260
    c.arc([gx - R, gy - R, gx + R, gy + R], 180, 240, alpha(MINT, a), 40)
    c.arc([gx - R, gy - R, gx + R, gy + R], 240, 300, alpha(SUN, a), 40)
    c.arc([gx - R, gy - R, gx + R, gy + R], 300, 360, alpha(RED, a), 40)
    ang = math.radians(lerp(180, 215, ease(seg(t, 0.4, 1.4))) + 2 * math.sin(t * 3) * 0.02)
    c.line([(gx, gy), (gx + (R - 50) * math.cos(ang), gy + (R - 50) * math.sin(ang))], alpha(TEXT, a), 12); c.circle(gx, gy, 20, alpha(TEXT, a))
    c.text(gx - R, gy + 60, "poco", 36, alpha(MINT, a), "Bold"); c.text(gx + R, gy + 60, "mucho", 36, alpha(RED, a), "Bold")
    chip(c, 540, 1060, "ayuda un poco", ease(seg(t, T["ayuda"] - 0.1, T["ayuda"] + 0.3)), MINT, 48)
    k = ease(seg(t, T["quizá"] - 0.1, T["quizá"] + 0.3)) * (1 - seg(t, T["No"] - 0.3, T["No"]))
    if k > 0: c.text(540, 1160, "quizá más si comes poco magnesio", 38, alpha(TEXT, k), "SemiBold")
    k2 = ease(seg(t, T["No"] - 0.1, T["No"] + 0.3))
    if k2 > 0:
        capsule(c, 380, 1210, 0.55, -20, k2); c.circle(380, 1210, 95, None, alpha(RED, k2), 10)
        c.line([(313, 1277), (447, 1143)], alpha(RED, k2), 10)
        c.text(500, 1190, "No es una", 40, alpha(TEXT, k2), "Black", "lm"); c.text(500, 1240, "pastilla para dormir", 40, alpha(TEXT, k2), "Black", "lm")

def seed(c, x, y, a, ang):
    th = math.radians(ang); pts = []
    for i in range(30):
        u = 2 * math.pi * i / 30; px, py = 14 * math.cos(u), 26 * math.sin(u) * (1 - 0.25 * math.cos(u))
        pts.append((x + px * math.cos(th) - py * math.sin(th), y + px * math.sin(th) + py * math.cos(th)))
    c.poly(pts, alpha(hexrgb("#7CB342"), a))

def food(c, kind, cx, cy, a):
    if a <= 0.01: return
    c.circle(cx, cy, 130, alpha(hexrgb("#0F2A52"), a), alpha(MINT, 0.6 * a), 4)
    rnd = random.Random(kind)
    if kind == 1:   # pumpkin seeds
        for i in range(9): seed(c, cx + rnd.uniform(-60, 60), cy + rnd.uniform(-55, 55), a, rnd.uniform(0, 180))
    elif kind == 2: # almonds
        for i in range(6):
            x, y = cx + rnd.uniform(-55, 55), cy + rnd.uniform(-50, 50); ang = math.radians(rnd.uniform(0, 180)); pts = []
            for j in range(30):
                u = 2 * math.pi * j / 30; px, py = 22 * math.cos(u), 38 * math.sin(u) * (1 - 0.3 * math.cos(u))
                pts.append((x + px * math.cos(ang) - py * math.sin(ang), y + px * math.sin(ang) + py * math.cos(ang)))
            c.poly(pts, alpha(hexrgb("#B07A4B"), a))
    elif kind == 3: # spinach leaves
        for i, ang in enumerate((-40, 10, 60)):
            th = math.radians(ang - 90); pts = []
            for j in range(40):
                u = math.pi * j / 39; r = 80 * math.sin(u); s_ = 1 if j < 20 else -1
                pts.append((cx + math.cos(th) * 95 * (u / math.pi) - math.sin(th) * 34 * math.sin(u), cy + math.sin(th) * 95 * (u / math.pi) + math.cos(th) * 34 * math.sin(u)))
            for j in range(40):
                u = math.pi * (39 - j) / 39
                pts.append((cx + math.cos(th) * 95 * (u / math.pi) + math.sin(th) * 34 * math.sin(u), cy + math.sin(th) * 95 * (u / math.pi) - math.cos(th) * 34 * math.sin(u)))
            c.poly(pts, alpha(hexrgb("#2E7D32") if i % 2 else hexrgb("#43A047"), a))
    else:           # black beans
        for i in range(8):
            x, y = cx + rnd.uniform(-60, 60), cy + rnd.uniform(-55, 55)
            c.ellipse([x - 26, y - 17, x + 26, y + 17], alpha(hexrgb("#1B1B24"), a), alpha(hexrgb("#4A4A5A"), a), 3)
            c.circle(x - 6, y - 6, 4, alpha(hexrgb("#8888A0"), a))

def s07(c, t, d, T):
    title(c, "MEJOR, EN LA COMIDA", t)
    items = [(1, "semillas de calabaza", "semillas"), (2, "almendras", "almendras,"), (3, "espinacas", "espinacas"), (4, "frijoles negros", "frijoles")]
    for i, (kind, lab, w) in enumerate(items):
        k = ease(seg(t, T[w] - 0.15, T[w] + 0.3)); cx, cy = (300, 780) if i == 0 else (780, 780) if i == 1 else (300, 1130) if i == 2 else (780, 1130)
        food(c, kind, cx, cy - (1 - k) * 30, k)
        if k > 0: c.text(cx, cy + 165, lab, 36, alpha(TEXT, k), "Bold")

def kidney(c, cx, cy, s, a, side=1):
    """Bean shape; the notch (hilum) faces the body's midline (side=+1 -> notch on the right)."""
    pts = []
    for i in range(90):
        u = 2 * math.pi * i / 90; du = math.atan2(math.sin(u), math.cos(u)) if side > 0 else math.atan2(math.sin(u - math.pi), math.cos(u - math.pi))
        notch = 0.42 * math.exp(-du * du / 0.22)
        x = math.cos(u) * 34 * s - side * notch * 34 * s
        pts.append((cx + x, cy + math.sin(u) * 52 * s))
    c.poly(pts, alpha(hexrgb("#E0607E"), a))

def s08(c, t, d, T):
    title(c, "SI TOMAS SUPLEMENTO", t)
    a = ease(seg(t, 0.1, 0.5)); capsule(c, 320, 760, 0.8, -30, a)
    k = ease(seg(t, T["350"] - 0.2, T["350"] + 0.4))
    if k > 0:
        c.text(700, 730, "máx.", 44, alpha(TEXT, k), "SemiBold"); c.text(700, 820, "350 mg", 96, alpha(SUN, k), "Black")
        c.text(700, 890, "al día (suplementos)", 34, alpha(TEXT, k), "SemiBold")
    k2 = ease(seg(t, T["médico,"] - 0.5, T["médico,"] + 0.1))
    if k2 > 0:
        c.circle(330, 1040, 90, alpha(hexrgb("#FFFFFF"), k2)); c.rrect([310, 980, 350, 1100], 8, alpha(RED, k2)); c.rrect([270, 1020, 390, 1060], 8, alpha(RED, k2))
        c.text(460, 1040, "consulta a un médico", 42, alpha(TEXT, k2), "Bold", "lm")
    k3 = ease(seg(t, T["riñón."] - 0.5, T["riñón."] + 0.1))
    if k3 > 0:
        c.circle(330, 1250, 90, alpha(hexrgb("#FFFFFF"), k3))
        kidney(c, 298, 1250, 1.0, k3, 1); kidney(c, 362, 1250, 1.0, k3, -1)
        c.text(460, 1225, "más cuidado si tienes", 40, alpha(TEXT, k3), "Bold", "lm")
        c.text(460, 1277, "problemas de riñón", 40, alpha(SUN, k3), "Bold", "lm")

_logo = {}
def s09(c, t, d):
    """Outro: the channel's closing card (user-provided image) with a slow push-in."""
    if "img" not in _logo:
        _logo["img"] = Image.open(HERE / "assets/brand/ke_salud_hable_cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1 + 0.05 * ease_io(clamp(t / d)); w, h = W * SS, H * SS; cw, ch = w / z, h / z
    frame = _logo["img"].transform((w, h), Image.AFFINE, (cw / w, 0, (w - cw) / 2, 0, ch / h, (h - ch) / 2), Image.BICUBIC)
    c.img.paste(frame); c.d = ImageDraw.Draw(c.img, "RGBA")

SCENES = {"S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06, "S07": s07, "S08": s08, "S09": s09}
NEEDS_T = {"S03", "S04", "S05", "S06", "S07", "S08"}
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
def load_word_times():
    for w in json.loads((HERE / "voiceover/narracion_palabras.json").read_text(encoding="utf-8"))["words"]:
        T_GLOBAL[w["text"]] = w["start"]  # last occurrence (e.g. "ayuda" in the verdict, not the hook)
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
    if sc["scene_id"] in NEEDS_T: SCENES[sc["scene_id"]](c, t, sc["duration_seconds"], {k: v - sc["start_seconds"] for k, v in T_GLOBAL.items()})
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
