#!/usr/bin/env python3
"""Render «Ataque de Estados Unidos a Cuba» — sober newsroom motion graphics (Pillow + FFmpeg).

  python3 render_motion.py --out renders/v01/master_v01.mp4 --audio voiceover/mezcla_v01.m4a --stills renders/v01/stills

Reads scenes.json (timings) and voiceover/narracion_palabras.json (word times for sync and captions).
Map outlines: Natural Earth (public domain), assets/map/region.json. No photos, no logos.
Never overwrites an existing render.
"""
import argparse, json, math, random, re, subprocess, sys
from multiprocessing import Pool
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

HERE = Path(__file__).resolve().parent
W, H, FPS, SS = 1080, 1920, 30, 2
FONT_DIR = Path("/usr/share/fonts/opentype/inter")
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def hexrgb(h, a=255):
    h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

BG1, BG2 = hexrgb("#15181F"), hexrgb("#07080B")
RED, RED2, TEXT, GREY = hexrgb("#E63946"), hexrgb("#8E1B24"), hexrgb("#FFFFFF"), hexrgb("#9AA0AC")
INK, CARD, LAND, SEA = hexrgb("#0B0D12"), hexrgb("#1D212B"), hexrgb("#3A404D"), hexrgb("#10141C")
CUBA, USA, AMBER = hexrgb("#C9CED8"), hexrgb("#5A6171"), hexrgb("#F2A541")
GOLD = TEXT  # chips use a white border in this video

_fonts = {}
def font(size, weight="Bold"):
    key = (size, weight)
    if key not in _fonts:
        p = FONT_DIR / f"Inter-{weight}.otf"
        _fonts[key] = ImageFont.truetype(str(p) if p.exists() else FALLBACK, int(size * SS))
    return _fonts[key]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_io(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def back(x):  # overshoot pop
    x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def seg(t, a, b): return clamp((t - a) / (b - a)) if b > a else 1.0
def alpha(c, a): return (c[0], c[1], c[2], int(c[3] * clamp(a)))
def lerp(a, b, x): return a + (b - a) * x

class Canvas:
    def __init__(self, bg):
        self.img = bg.copy(); self.d = ImageDraw.Draw(self.img, "RGBA")
    def circle(self, x, y, r, fill=None, outline=None, width=0):
        self.d.ellipse([(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS], fill=fill, outline=outline, width=int(width * SS))
    def rrect(self, box, r, fill=None, outline=None, width=0):
        b = [v * SS for v in box]
        if fill is not None: self.d.rounded_rectangle(b, radius=r * SS, fill=fill)
        if outline is not None and width: self.d.rounded_rectangle(b, radius=r * SS, outline=outline, width=int(width * SS))
    def poly(self, pts, fill):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)
    def line(self, pts, fill, width):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=int(width * SS), joint="curve")
    def arc(self, box, start, end, fill, width):
        self.d.arc([v * SS for v in box], start, end, fill=fill, width=int(width * SS))
    def text_w(self, s, size, weight="Bold"):
        return self.d.textlength(s, font=font(size, weight)) / SS
    def text(self, x, y, s, size, fill=TEXT, weight="Bold", anchor="mm", maxw=None):
        if maxw:
            while self.text_w(s, size, weight) > maxw and size > 20: size -= 2
        a = fill[3] if len(fill) > 3 else 255
        if a <= 2: return
        f = font(size, weight)
        if a >= 253: self.d.text((x * SS, y * SS), s, font=f, fill=fill[:3], anchor=anchor); return
        l, t, r, b = self.d.textbbox((x * SS, y * SS), s, font=f, anchor=anchor)
        l, t = int(l) - 2, int(t) - 2; w, h = int(r) - l + 4, int(b) - t + 4
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((x * SS - l, y * SS - t), s, font=f, fill=a, anchor=anchor)
        self.img.paste(Image.new("RGB", (w, h), fill[:3]), (l, t), mask)
    def glow(self, x, y, r, col, a=0.5):
        if a <= 0.01: return
        R = int(r * SS); n = 2 * R + 1
        g = np.linspace(-1, 1, n, dtype=np.float32); dd = np.sqrt(g[None, :] ** 2 + g[:, None] ** 2)
        m = (np.clip(1 - dd, 0, 1) ** 2 * 255 * clamp(a)).astype(np.uint8)
        self.img.paste(Image.new("RGB", (n, n), col[:3]), (int(x * SS) - R, int(y * SS) - R), Image.fromarray(m, "L"))
    def paste_rgba(self, im, x, y, a=1.0):
        """Paste an RGBA image (already at SS scale) centred at (x, y)."""
        if a < 1:
            r, g, b, al = im.split(); al = al.point(lambda v: int(v * clamp(a))); im = Image.merge("RGBA", (r, g, b, al))
        self.img.paste(im.convert("RGB"), (int(x * SS - im.width / 2), int(y * SS - im.height / 2)), im.split()[3])
    def final(self):
        return self.img.reduce(SS)

def make_background():
    h, w = H * SS, W * SS
    gy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]; gx = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    base = np.array(BG1[:3], np.float32) * (1 - gy) + np.array(BG2[:3], np.float32) * gy
    dist = np.sqrt(((gx - 0.5) * 1.1) ** 2 + ((gy - 0.42) * 0.6) ** 2)
    base = base + (np.clip(1 - dist / 0.55, 0, 1) ** 2) * np.array([10, 12, 16], np.float32)  # faint cool spot
    base = base * (1 - 0.5 * np.clip((dist - 0.35) / 0.5, 0, 1) ** 1.5)
    rng = np.random.default_rng(3); grain = rng.normal(0, 3.5, (h // 2, w // 2, 1)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    return Image.fromarray(np.clip(base + grain, 0, 255).astype(np.uint8), "RGB")

# ---------- shared pieces ----------
def chip(c, x, y, s, a=1.0, col=TEXT, size=44, bg=None, border=GOLD):
    if a <= 0.01: return
    dy = (1 - a) * 24; w = c.text_w(s, size, "ExtraBold") + 64; hh = size * 0.9 + 26
    c.rrect([x - w / 2 + 5, y - hh / 2 + dy + 7, x + w / 2 + 5, y + hh / 2 + dy + 7], hh / 2, alpha(hexrgb("#000000"), 0.35 * a))
    c.rrect([x - w / 2, y - hh / 2 + dy, x + w / 2, y + hh / 2 + dy], hh / 2, alpha(bg or CARD, 0.95 * a))
    c.rrect([x - w / 2, y - hh / 2 + dy, x + w / 2, y + hh / 2 + dy], hh / 2, None, alpha(border, 0.8 * a), 3)
    c.text(x, y + dy, s, size, alpha(col, a), "ExtraBold")

def big(c, x, y, s, size, t, t0=0.0, col=TEXT, weight="Black", maxw=960):
    a = ease(seg(t, t0, t0 + 0.3)); s_ = lerp(0.85, 1.0, back(seg(t, t0, t0 + 0.35)))
    c.text(x, y + (1 - a) * 30, s, size * s_, alpha(col, a), weight, maxw=maxw)

def _unused_badge(c, good, a=1.0):
    """Section badge at the top: LO QUE HIZO BIEN / MAL."""
    col = GREEN if good else RED
    chip(c, 540, 300, "LO QUE HIZO BIEN" if good else "LO QUE HIZO MAL", a, col=col, size=40, border=col)

def check(c, x, y, s, col, p):
    pts = [(x - 40 * s, y), (x - 10 * s, y + 32 * s), (x + 46 * s, y - 36 * s)]
    if p <= 0: return
    if p < 0.4: q = p / 0.4; c.line([pts[0], (lerp(pts[0][0], pts[1][0], q), lerp(pts[0][1], pts[1][1], q))], col, 16 * s)
    else:
        q = (p - 0.4) / 0.6; c.line([pts[0], pts[1], (lerp(pts[1][0], pts[2][0], q), lerp(pts[1][1], pts[2][1], q))], col, 16 * s)

def cross(c, x, y, s, col, p):
    q1, q2 = clamp(p / 0.5), clamp((p - 0.5) / 0.5)
    if q1 > 0: c.line([(x - 38 * s, y - 38 * s), (x - 38 * s + 76 * s * q1, y - 38 * s + 76 * s * q1)], col, 16 * s)
    if q2 > 0: c.line([(x + 38 * s, y - 38 * s), (x + 38 * s - 76 * s * q2, y - 38 * s + 76 * s * q2)], col, 16 * s)

def sparkles(c, gt, n=26, col=GOLD):
    rnd = random.Random(11)
    for i in range(n):
        x0, sp, ph, r = rnd.uniform(40, 1040), rnd.uniform(18, 50), rnd.uniform(0, 6.28), rnd.uniform(2, 5)
        y = 1820 - ((gt * sp + rnd.uniform(0, 1900)) % 1900)
        tw = 0.35 + 0.35 * math.sin(gt * 2.4 + ph)
        c.circle(x0 + 18 * math.sin(gt * 0.6 + ph), y, r, alpha(col, tw))

def stamp(c, x, y, s, size, col, a, angle=-8):
    """Rubber-stamp text: drawn on its own layer and rotated."""
    if a <= 0.01: return
    f = font(size, "Black"); tmp = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = tmp.textbbox((0, 0), s, font=f); pad = 26 * SS
    lay = Image.new("RGBA", (int(r - l + 2 * pad), int(b - t + 2 * pad)), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.rounded_rectangle([6 * SS, 6 * SS, lay.width - 6 * SS, lay.height - 6 * SS], radius=14 * SS, outline=col[:3] + (255,), width=8 * SS)
    d.text((pad - l, pad - t), s, font=f, fill=col[:3] + (255,))
    lay = lay.rotate(angle, resample=Image.BICUBIC, expand=True)
    sc = lerp(1.6, 1.0, ease(seg(a, 0, 1)))
    if abs(sc - 1) > 0.01: lay = lay.resize((int(lay.width * sc), int(lay.height * sc)), Image.BICUBIC)
    c.paste_rgba(lay, x, y, a)

# ---------- serious style overrides ----------
def big(c, x, y, s, size, t, t0=0.0, col=TEXT, weight="Black", maxw=960):
    a = ease(seg(t, t0, t0 + 0.35))
    c.text(x, y + (1 - a) * 22, s, size, alpha(col, a), weight, maxw=maxw)

def tag(c, s, a=1.0, y=1420):
    """Source attribution line."""
    if a <= 0.01: return
    w = c.text_w(s, 32, "Bold") + 40
    c.rrect([540 - w / 2, y - 26, 540 + w / 2, y + 26], 6, alpha(CARD, 0.95 * a))
    c.rrect([540 - w / 2, y - 26, 540 - w / 2 + 8, y + 26], 3, alpha(RED, a))
    c.text(540 + 4, y, s, 32, alpha(GREY, a), "Bold")

def header(c, gt):
    c.rrect([60, 196, 330, 252], 6, RED)
    c.text(195, 224, "EN DESARROLLO", 28, TEXT, "ExtraBold")
    c.text(356, 224, "EE. UU. · CUBA · 28-12-2026", 28, GREY, "Bold", "lm")
    c.line([(60, 276), (1020, 276)], alpha(hexrgb("#2A2F3A"), 1), 2)

def card(c, box, a=1.0, accent=RED):
    if a <= 0.01: return
    c.rrect(box, 14, alpha(CARD, 0.96 * a)); c.rrect([box[0], box[1], box[0] + 10, box[3]], 4, alpha(accent, a))

# ---------- map (Natural Earth, public domain) ----------
GEO = json.loads((HERE / "assets/map/region.json").read_text(encoding="utf-8"))["polygons"]
PLACES = {"La Habana": (-82.36, 23.13), "Bahía de Cochinos": (-81.13, 22.07), "Miami": (-80.19, 25.76), "Cayo Hueso": (-81.78, 24.55)}
PANEL = (0, 330, 1080, 1340)

def proj(lon, lat, v):
    lon0, lat0, s = v; k = math.cos(math.radians(lat0))
    return 540 + (lon - lon0) * s * k, (PANEL[1] + PANEL[3]) / 2 - (lat - lat0) * s

def draw_map(c, v, a=1.0, cuba_col=None):
    """Map inside the panel: drawn on its own layer so it never spills over header or captions."""
    x0, y0, x1, y1 = PANEL; lay = Canvas(Image.new("RGB", (W * SS, H * SS), SEA[:3]))
    for lon in range(-90, -70, 2):
        p1, p2 = proj(lon, 15, v), proj(lon, 35, v); lay.line([p1, p2], hexrgb("#1A1F29"), 2)
    for lat in range(16, 34, 2):
        p1, p2 = proj(-95, lat, v), proj(-65, lat, v); lay.line([p1, p2], hexrgb("#1A1F29"), 2)
    for name, rings in GEO.items():
        col = (cuba_col or CUBA) if name == "Cuba" else (USA if name == "United States of America" else LAND)
        for r in rings:
            pts = [proj(x, y, v) for x, y in r]
            if len(pts) > 2: lay.poly(pts, col)
    img = lay.img.crop((x0 * SS, y0 * SS, x1 * SS, y1 * SS))
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=0, fill=int(255 * clamp(a)))
    c.img.paste(img, (x0 * SS, y0 * SS), m)

def place(c, name, v, a=1.0, label=None, col=RED, pulse=0.0, side=1):
    if a <= 0.01: return
    x, y = proj(*PLACES[name], v)
    if pulse > 0:
        r = 20 + 60 * (pulse % 1.0); c.circle(x, y, r, None, alpha(col, a * (1 - pulse % 1.0)), 4)
    c.circle(x, y, 13, alpha(col, a), alpha(TEXT, a), 3)
    if label:
        w = c.text_w(label, 34, "ExtraBold") + 36; lx = x + side * (30 + w / 2)
        c.rrect([lx - w / 2, y - 28, lx + w / 2, y + 28], 6, alpha(INK, 0.9 * a)); c.text(lx, y, label, 34, alpha(TEXT, a), "ExtraBold")

V_FULL, V_HAV = (-80.6, 24.6, 78), (-82.36, 23.15, 330)
def vlerp(v1, v2, p): return tuple(lerp(v1[i], v2[i], p) if i < 2 else math.exp(lerp(math.log(v1[2]), math.log(v2[2]), p)) for i in range(3))

# ---------- icons ----------
def jet(c, x, y, s, a, ang=0.0):
    pts = [(0, -60), (8, -40), (8, -10), (55, 15), (55, 25), (8, 12), (6, 40), (22, 52), (22, 58), (0, 52), (-22, 58), (-22, 52), (-6, 40), (-8, 12), (-55, 25), (-55, 15), (-8, -10), (-8, -40)]
    ca, sa = math.cos(ang), math.sin(ang)
    c.poly([(x + (px * ca - py * sa) * s, y + (px * sa + py * ca) * s) for px, py in pts], alpha(TEXT, a))

def warehouse(c, x, y, s, a, hit=0.0):
    col = lerpc(hexrgb("#4A5163"), RED, hit)
    c.poly([(x - 80 * s, y - 30 * s), (x, y - 80 * s), (x + 80 * s, y - 30 * s)], alpha(col, a))
    c.rrect([x - 80 * s, y - 30 * s, x + 80 * s, y + 70 * s], 4, alpha(col, a))
    c.rrect([x - 26 * s, y + 10 * s, x + 26 * s, y + 70 * s], 3, alpha(INK, a))

def lerpc(c1, c2, x): return tuple(int(lerp(c1[i], c2[i], clamp(x))) for i in range(3)) + (255,)

def drone(c, x, y, s, a):
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        c.line([(x, y), (x + dx * 60 * s, y + dy * 40 * s)], alpha(TEXT, a), 8 * s)
        c.circle(x + dx * 60 * s, y + dy * 40 * s, 26 * s, None, alpha(TEXT, a), 5 * s)
    c.rrect([x - 26 * s, y - 16 * s, x + 26 * s, y + 16 * s], 8, alpha(TEXT, a))

def sub(c, x, y, s, a):
    c.rrect([x - 120 * s, y - 30 * s, x + 120 * s, y + 30 * s], 30 * s, alpha(TEXT, a))
    c.rrect([x - 20 * s, y - 62 * s, x + 30 * s, y - 20 * s], 8, alpha(TEXT, a))
    c.poly([(x + 118 * s, y), (x + 150 * s, y - 28 * s), (x + 150 * s, y + 28 * s)], alpha(TEXT, a))

def tanker(c, x, y, s, a):
    c.poly([(x - 200 * s, y), (x + 170 * s, y), (x + 210 * s, y - 50 * s), (x - 210 * s, y - 50 * s)], alpha(hexrgb("#6B7385"), a))
    c.rrect([x - 180 * s, y - 80 * s, x - 100 * s, y - 50 * s], 4, alpha(hexrgb("#D7DBE3"), a))
    for i in range(4): c.circle(x - 60 * s + i * 60 * s, y - 62 * s, 20 * s, alpha(hexrgb("#8C94A6"), a))

def doc(c, x, y, s, a):
    c.rrect([x - 170 * s, y - 220 * s, x + 170 * s, y + 220 * s], 10, alpha(hexrgb("#E9ECF2"), a))
    for i in range(9):
        w = 250 if i % 3 else 180
        c.rrect([x - 130 * s, y - 150 * s + i * 38 * s, x - 130 * s + w * s, y - 136 * s + i * 38 * s], 4, alpha(hexrgb("#9AA0AC"), a))
    c.text(x, y - 185 * s, "CARTA", 40 * s, alpha(INK, a), "Black")

# ---------- scenes ----------
def k(T, w, dflt=0.0): return T.get(w, dflt)

def c01(c, t, d, T):
    draw_map(c, V_FULL, 1.0)
    place(c, "La Habana", V_FULL, 1.0, "LA HABANA", pulse=t * 0.9)
    place(c, "Miami", V_FULL, ease(seg(t, 0.1, 0.4)), "MIAMI", GREY, side=-1)
    card(c, [80, 1180, 1000, 1310], 1.0); c.text(560, 1245, "EE. UU. ATACA A CUBA", 74, TEXT, "Black", maxw=860)

def c02(c, t, d, T):
    big(c, 540, 720, "EL CHOQUE", 140, t, 0.0, TEXT)
    big(c, 540, 870, "MILITAR", 140, t, 0.2, TEXT)
    big(c, 540, 1020, "MÁS DIRECTO", 140, t, k(T, "directo", 1.5) - 0.2, RED)
    big(c, 540, 1170, "entre ambos países", 54, t, k(T, "ambos", 2.0) - 0.2, GREY, "Bold")

def c03(c, t, d, T):
    v = vlerp(V_FULL, (-81.0, 22.6, 170), ease_io(seg(t, 0, d)))
    draw_map(c, v)
    place(c, "Bahía de Cochinos", v, ease(seg(t, 0.2, 0.5)), "BAHÍA DE COCHINOS", AMBER, side=-1)
    card(c, [300, 1180, 780, 1300], 1.0, AMBER); c.text(545, 1240, "ABRIL DE 1961", 58, TEXT, "Black")

def c04(c, t, d, T):
    a = ease(seg(t, 0, 0.3)); p = ease_io(seg(t, 0.2, 1.6)); y = 900
    c.rrect([140, y - 6, 940, y + 6], 6, alpha(hexrgb("#3A404D"), a))
    if p > 0: c.rrect([140, y - 6, 140 + 800 * p, y + 6], 6, alpha(RED, a))
    c.circle(140, y, 20, alpha(AMBER, a)); c.circle(140 + 800 * p, y, 20, alpha(RED, a), TEXT, 3)
    c.text(140, y + 70, "1961", 56, alpha(AMBER, a), "Black"); c.text(940, y + 70, "2026", 56, alpha(TEXT, ease(seg(t, 1.3, 1.6))), "Black")
    big(c, 540, 680, f"{int(round(65 * p))} AÑOS", 150, t, 0.0, TEXT)
    big(c, 540, 1120, "más de seis décadas", 54, t, 0.6, GREY, "Bold")

def c05(c, t, d, T):
    card(c, [240, 560, 840, 900], ease(seg(t, 0, 0.3)))
    big(c, 545, 650, "LUNES", 80, t, 0.0, GREY)
    big(c, 545, 790, "28 DIC", 130, t, 0.05, TEXT)
    big(c, 540, 1080, "DONALD TRUMP", 110, t, k(T, "donald", 0.87) - 0.2, TEXT)
    big(c, 540, 1210, "ANUNCIA", 90, t, k(T, "anunció", 1.39) - 0.2, RED)

def c06(c, t, d, T):
    a = ease(seg(t, 0, 0.3)); card(c, [90, 660, 990, 1120], a)
    c.text(170, 720, "«", 140, alpha(RED, a), "Black", "lm")
    big(c, 545, 840, "ATAQUE DE", 120, t, 0.05, TEXT)
    big(c, 545, 990, "PRECISIÓN", 130, t, k(T, "precisión»", 0.77) - 0.2, TEXT)
    tag(c, "Palabras de Donald Trump", ease(seg(t, 0.4, 0.7)), 1220)

def c07(c, t, d, T):
    p = ease_io(seg(t, 0, d * 0.9)); v = vlerp(V_FULL, V_HAV, p); draw_map(c, v)
    place(c, "La Habana", v, 1.0, "LA HABANA" if p > 0.5 else None, pulse=t * 1.2)
    card(c, [130, 1190, 950, 1300], ease(seg(t, 0.2, 0.5))); c.text(545, 1245, "OBJETIVOS MILITARES", 62, alpha(TEXT, ease(seg(t, 0.2, 0.5))), "Black")

def c08(c, t, d, T):
    for i, (x0, y0) in enumerate(((300, 1000), (540, 900), (780, 1000))):
        p = ease_io(seg(t, 0.05 + i * 0.12, d)); jet(c, x0 + 40 * p, y0 - 260 * p, 1.6, ease(seg(t, i * 0.12, 0.3 + i * 0.12)))
    big(c, 540, 1220, "AVIONES F-35", 110, t, k(T, "aviones", 1.15) - 0.2, TEXT)
    tag(c, "Según el Pentágono", ease(seg(t, 0.0, 0.3)), 480)

def c09(c, t, d, T):
    draw_map(c, V_HAV); x, y = proj(*PLACES["La Habana"], V_HAV)
    r = lerp(220, 70, ease(seg(t, 0, 0.6)))
    c.circle(x, y, r, None, RED, 5); c.line([(x - r - 40, y), (x - r + 30, y)], RED, 5); c.line([(x + r - 30, y), (x + r + 40, y)], RED, 5)
    c.line([(x, y - r - 40), (x, y - r + 30)], RED, 5); c.line([(x, y + r - 30), (x, y + r + 40)], RED, 5)
    f = seg(t, 0.6, 1.3)
    if f > 0: c.glow(x, y, 220, hexrgb("#FF8A3D"), 0.8 * (1 - f)); c.circle(x, y, 30 + 120 * f, None, alpha(TEXT, 1 - f), 6)
    card(c, [190, 1190, 890, 1300], 1.0); c.text(545, 1245, "BOMBARDEO", 70, TEXT, "Black")

def c10(c, t, d, T):
    draw_map(c, V_HAV); place(c, "La Habana", V_HAV, 1.0, None, pulse=t)
    card(c, [110, 1130, 970, 1310], ease(seg(t, 0, 0.3)))
    c.text(545, 1195, "ASTILLERO NAVAL", 76, alpha(TEXT, ease(seg(t, 0, 0.3))), "Black")
    c.text(545, 1265, "en la capital, La Habana", 40, alpha(GREY, ease(seg(t, 0.3, 0.6))), "Bold")

def c11(c, t, d, T):
    big(c, 540, 760, "SEGÚN", 90, t, 0.0, GREY)
    big(c, 540, 900, "FUNCIONARIOS", 110, t, 0.05, TEXT)
    big(c, 540, 1030, "CITADOS POR CBS", 90, t, k(T, "cbs", 1.13) - 0.3, RED)

def c12(c, t, d, T):
    for i in range(4):
        x = 195 + i * 230; hit = seg(t, 0.4 + i * 0.18, 0.6 + i * 0.18)
        warehouse(c, x, 850, 1.25, ease(seg(t, i * 0.08, 0.25 + i * 0.08)), hit)
    big(c, 540, 1130, "4 ALMACENES", 130, t, k(T, "cuatro", 0.55) - 0.2, TEXT)
    tag(c, "Fuente: funcionarios citados por CBS", ease(seg(t, 0.2, 0.5)), 1290)

def c13(c, t, d, T):
    a1 = ease(seg(t, 0, 0.3)); a2 = ease(seg(t, k(T, "submarinos.", 0.56) - 0.2, k(T, "submarinos.", 0.56) + 0.1))
    drone(c, 300, 780 + 14 * math.sin(t * 4), 1.4, a1); c.text(300, 960, "AÉREOS", 50, alpha(TEXT, a1), "Black")
    sub(c, 780, 800, 1.1, a2); c.text(780, 960, "SUBMARINOS", 50, alpha(TEXT, a2), "Black")
    big(c, 540, 1160, "DRONES", 140, t, 0.0, RED)

def c14(c, t, d, T):
    card(c, [90, 600, 990, 1240], ease(seg(t, 0, 0.3)))
    big(c, 545, 690, "VERSIÓN DE TRUMP", 60, t, 0.0, GREY, "ExtraBold")
    big(c, 545, 840, "CUBA FABRICABA", 96, t, k(T, "fabricaba", 1.32) - 0.2, TEXT, maxw=820)
    big(c, 545, 980, "DRONES", 110, t, k(T, "drones", 1.72) - 0.2, TEXT)
    big(c, 545, 1110, "Y MISILES", 110, t, k(T, "misiles", 2.28) - 0.2, RED)

def c15(c, t, d, T):
    draw_map(c, V_FULL)
    h, m = proj(*PLACES["La Habana"], V_FULL), proj(*PLACES["Miami"], V_FULL); p = ease_io(seg(t, 0.1, 1.0))
    if p > 0:
        ex, ey = lerp(h[0], m[0], p), lerp(h[1], m[1], p); c.line([h, (ex, ey)], AMBER, 10)
        ang = math.atan2(m[1] - h[1], m[0] - h[0])
        c.poly([(ex + math.cos(ang) * 30, ey + math.sin(ang) * 30), (ex + math.cos(ang + 2.4) * 30, ey + math.sin(ang + 2.4) * 30), (ex + math.cos(ang - 2.4) * 30, ey + math.sin(ang - 2.4) * 30)], AMBER)
    place(c, "La Habana", V_FULL, 1.0, None); place(c, "Miami", V_FULL, 1.0, "EE. UU.", GREY, side=-1)
    card(c, [110, 1180, 970, 1310], 1.0, AMBER); c.text(545, 1245, "«AMENAZA», SEGÚN TRUMP", 60, TEXT, "Black", maxw=820)

def c16(c, t, d, T):
    p = ease(seg(t, 0.1, 0.5))
    c.circle(540, 820, 170, None, alpha(RED, p), 14); c.line([(420, 700), (660, 940)], alpha(RED, p), 14)
    c.rrect([480, 760, 600, 880], 8, None, alpha(GREY, p), 6); c.circle(540, 820, 18, alpha(GREY, p))
    big(c, 540, 1100, "SIN PRUEBAS", 130, t, k(T, "pruebas", 0.98) - 0.3, TEXT)
    big(c, 540, 1230, "PÚBLICAS", 100, t, k(T, "públicas.", 1.34) - 0.2, RED)

def c17(c, t, d, T):
    big(c, 540, 700, "PERIODISTAS", 120, t, 0.0, TEXT)
    big(c, 540, 840, "DE LA AGENCIA AP", 90, t, k(T, "agencia", 0.89) - 0.2, RED)
    big(c, 540, 990, "EN EL ASTILLERO", 80, t, k(T, "astillero,", 2.06) - 0.2, GREY)

def c18(c, t, d, T):
    a = ease(seg(t, 0, 0.3)); c.rrect([140, 600, 940, 1000], 14, alpha(CARD, a))
    for i in range(5): c.rrect([200 + i * 140, 860 - (i % 3) * 60, 300 + i * 140, 960], 4, alpha(hexrgb("#4A5163"), a))
    c.rrect([140, 960, 940, 1000], 0, alpha(hexrgb("#2B3A55"), a))
    big(c, 540, 1140, "NO VIERON DAÑOS", 100, t, 0.1, TEXT, maxw=900)
    big(c, 540, 1270, "NI HUMO", 110, t, k(T, "humo.", 1.18) - 0.2, RED)
    tag(c, "Testimonio de periodistas de AP", ease(seg(t, 0.4, 0.7)), 1420)

def c19(c, t, d, T):
    card(c, [90, 760, 990, 1140], ease(seg(t, 0, 0.3)))
    big(c, 545, 840, "PRESIDENTE DE CUBA", 52, t, 0.0, GREY, "ExtraBold")
    big(c, 545, 960, "MIGUEL", 100, t, k(T, "miguel", 1.06) - 0.2, TEXT)
    big(c, 545, 1070, "DÍAZ-CANEL", 110, t, k(T, "díaz-canel,", 1.38) - 0.2, TEXT)

def quote(c, t, lines, cols, starts, who):
    a = ease(seg(t, 0, 0.3)); card(c, [90, 640, 990, 1200], a)
    c.text(170, 700, "«", 140, alpha(RED, a), "Black", "lm")
    y0 = 920 - (len(lines) - 1) * 70
    for i, (ln, cl, st) in enumerate(zip(lines, cols, starts)): big(c, 545, y0 + i * 140, ln, 110, t, st, cl, maxw=820)
    tag(c, who, ease(seg(t, 0.3, 0.6)), 1300)

def c20(c, t, d, T): quote(c, t, ["UN ATAQUE", "LIMITADO"], [TEXT, TEXT], [0.0, k(T, "«limitado,", 0.96) - 0.2], "Miguel Díaz-Canel")

def c21(c, t, d, T):
    quote(c, t, ["TOTALMENTE", "INJUSTIFICADO"], [TEXT, RED], [0.0, k(T, "injustificado»,", 0.94) - 0.2], "Miguel Díaz-Canel")
    h = k(T, "herido.", 2.26) - 0.2; a = ease(seg(t, h, h + 0.3))
    if a > 0: c.rrect([330, 1380, 750, 1470], 10, alpha(RED, a)); c.text(540, 1425, "1 HERIDO", 56, alpha(TEXT, a), "Black")

def c22(c, t, d, T):
    big(c, 540, 700, "CUBA NIEGA", 130, t, 0.0, TEXT)
    big(c, 540, 860, "TENER ARMAS", 110, t, k(T, "armas", 0.78) - 0.2, TEXT)
    big(c, 540, 1000, "PARA ATACAR", 90, t, k(T, "atacar", 1.22) - 0.2, GREY)
    big(c, 540, 1120, "A ESTADOS UNIDOS", 90, t, k(T, "estados", 1.6) - 0.2, RED, maxw=900)

def c23(c, t, d, T):
    big(c, 540, 820, "AMNISTÍA", 140, t, 0.0, TEXT)
    big(c, 540, 970, "INTERNACIONAL", 120, t, k(T, "internacional", 0.44) - 0.2, TEXT)
    big(c, 540, 1110, "organización de derechos humanos", 44, t, 0.6, GREY, "Bold")

def c24(c, t, d, T):
    big(c, 540, 800, "PROBABLEMENTE", 110, t, k(T, "probablemente", 0.49) - 0.2, GREY, maxw=960)
    big(c, 540, 980, "VIOLA", 200, t, k(T, "viola", 1.25) - 0.2, RED)

def c25(c, t, d, T):
    doc(c, 540, 820, 1.2, ease(seg(t, 0, 0.3)))
    big(c, 540, 1180, "LA CARTA DE LAS", 80, t, 0.05, TEXT)
    big(c, 540, 1290, "NACIONES UNIDAS", 100, t, k(T, "naciones", 0.58) - 0.2, TEXT)

def c26(c, t, d, T):
    big(c, 540, 660, "TRUMP", 140, t, 0.0, TEXT)
    card(c, [120, 820, 960, 1100], ease(seg(t, 0.2, 0.5)))
    big(c, 545, 900, "NO ESPERA", 100, t, k(T, "espera", 1.33) - 0.2, TEXT)
    big(c, 545, 1020, "NUEVOS ATAQUES", 90, t, k(T, "nuevos", 1.61) - 0.2, TEXT, maxw=800)
    tag(c, "Declaraciones al Wall Street Journal", ease(seg(t, 0.6, 0.9)), 1240)

def c27(c, t, d, T):
    big(c, 540, 760, "PERO ADVIERTE", 90, t, 0.0, GREY)
    big(c, 540, 930, "OFENSIVA", 170, t, k(T, "ofensiva", 0.94) - 0.2, RED)
    big(c, 540, 1090, "MAYOR", 170, t, k(T, "mayor", 1.5) - 0.2, RED)

def c28(c, t, d, T):
    draw_map(c, V_FULL, 1.0, lerpc(CUBA, RED, 0.5 + 0.5 * math.sin(t * 5)))
    card(c, [150, 1180, 930, 1310], 1.0); c.text(545, 1245, "SI CUBA RESPONDE", 70, TEXT, "Black")

def c29(c, t, d, T):
    for i in range(12):
        x, y = 210 + (i % 4) * 220, 640 + (i // 4) * 170; a = ease(seg(t, i * 0.05, 0.2 + i * 0.05))
        c.rrect([x - 90, y - 65, x + 90, y + 65], 10, alpha(CARD, a), alpha(hexrgb("#3A404D"), a), 3)
        c.text(x, y, ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"][i], 44, alpha(RED if i == 11 else GREY, a), "Black")
    big(c, 540, 1220, "MESES DE PRESIÓN", 90, t, 0.3, TEXT, maxw=940)

def c30(c, t, d, T):
    draw_map(c, (-80.0, 23.0, 120))
    x = lerp(900, 720, ease_io(seg(t, 0, 1.0))); tanker(c, x, 760, 0.8, 1.0)
    p = ease(seg(t, 0.8, 1.2))
    if p > 0: c.line([(x - 260, 700), (x - 260, 820)], alpha(RED, p), 12); cross(c, x - 260, 650, 0.9, alpha(RED, 1), p)
    card(c, [130, 1180, 950, 1310], 1.0); c.text(545, 1245, "BLOQUEO PETROLERO", 68, TEXT, "Black", maxw=800)

def c31(c, t, d, T):
    big(c, 540, 900, "¿TERMINA", 160, t, 0.0, TEXT)
    big(c, 540, 1070, "AQUÍ…", 160, t, k(T, "aquí…", 0.53) - 0.2, TEXT)

def c32(c, t, d, T):
    big(c, 540, 820, "¿…O ES", 120, t, 0.0, GREY)
    big(c, 540, 980, "EL COMIENZO", 130, t, k(T, "comienzo", 0.02) - 0.1, TEXT, maxw=980)
    big(c, 540, 1130, "DE ALGO MÁS GRANDE?", 80, t, k(T, "algo", 0.7) - 0.2, RED, maxw=940)

def c33(c, t, d, T):
    a = ease(seg(t, 0, 0.3)); card(c, [90, 520, 990, 1180], a)
    c.text(545, 600, "FUENTES", 52, alpha(RED, a), "Black")
    for i, s in enumerate(["Associated Press (AP)", "Pentágono · CBS News", "NPR · CNBC", "Gobierno de Cuba", "Amnistía Internacional"]):
        c.text(545, 700 + i * 72, s, 44, alpha(TEXT, ease(seg(t, 0.05 * i, 0.3 + 0.05 * i))), "Bold")
    c.text(545, 1100, "Información al 28-12-2026", 38, alpha(GREY, a), "Bold")
    big(c, 540, 1300, "SÍGUEME PARA SEGUIR", 72, t, 0.0, TEXT, maxw=940)
    big(c, 540, 1395, "ESTA NOTICIA", 72, t, k(T, "esta", 1.1) - 0.2, RED)

SCENES = {f"C{i:02d}": f for i, f in enumerate([c01, c02, c03, c04, c05, c06, c07, c08, c09, c10, c11, c12, c13, c14, c15, c16,
                                                 c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, c29, c30, c31, c32, c33], 1)}
# ---------- word timing & captions ----------
def norm(w): return re.sub(r"[¡!¿?.,;:«»…\"]", "", w.lower()) or w.lower()

WORDS = json.loads((HERE / "voiceover/narracion_palabras.json").read_text(encoding="utf-8"))["words"]

def scene_times(sc):
    a, b = sc["start_seconds"] - 0.3, sc["start_seconds"] + sc["duration_seconds"]; T = {}
    for w in WORDS:
        if a <= w["start"] < b:
            T.setdefault(w["text"].lower(), w["start"] - sc["start_seconds"]); T.setdefault(norm(w["text"]), w["start"] - sc["start_seconds"])
    return T

def caption_groups():
    groups, cur = [], []
    for i, w in enumerate(WORDS):
        cur.append(w)
        nxt = WORDS[i + 1] if i + 1 < len(WORDS) else None
        brk = re.search(r"[.,;:!?…»]$", w["text"]) or len(cur) >= 3 or (nxt and nxt["start"] - w["end"] > 0.3)
        if brk or not nxt: groups.append(cur); cur = []
    out = []
    for gi, g in enumerate(groups):
        end = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.3
        out.append((g[0]["start"], end, g))
    return out

CAPS = caption_groups()
CAP_Y, CAP_SIZE = 1600, 60

def captions(c, gt):
    for s, e, g in CAPS:
        if s - 0.02 <= gt < e:
            words = [re.sub(r"[«»]", "", w["text"]).upper() for w in g]
            f = font(CAP_SIZE, "Black"); space = c.text_w(" ", CAP_SIZE, "Black")
            ws = [c.text_w(x, CAP_SIZE, "Black") for x in words]; total = sum(ws) + space * (len(ws) - 1)
            size = CAP_SIZE
            if total > 940: size = int(CAP_SIZE * 940 / total); f = font(size, "Black"); ws = [c.text_w(x, size, "Black") for x in words]; space = c.text_w(" ", size, "Black"); total = sum(ws) + space * (len(ws) - 1)
            x = 540 - total / 2
            for w, txt, wd in zip(g, words, ws):
                on = w["start"] <= gt + 0.02
                col = RED if (on and gt < w["end"] + 0.12) else (TEXT if on else hexrgb("#B9BEC9"))
                c.d.text((x * SS, CAP_Y * SS), txt, font=f, fill=col[:3], anchor="lm", stroke_width=int(7 * SS), stroke_fill=(0, 0, 0))
                x += wd + space
            return

# ---------- frame assembly ----------
MAN = json.loads((HERE / "scenes.json").read_text(encoding="utf-8")); SC = MAN["scenes"]
TOTAL = round(SC[-1]["start_seconds"] + SC[-1]["duration_seconds"], 3); XF = 0.18
_bg = None

def render_scene(sc, t, gt):
    global _bg
    if _bg is None: _bg = make_background()
    c = Canvas(_bg)
    header(c, gt)
    SCENES[sc["scene_id"]](c, t, sc["duration_seconds"], scene_times(sc))
    captions(c, gt)
    return c.final()

def frame_at(f):
    gt = f / FPS; idx = 0
    while idx < len(SC) - 1 and gt >= SC[idx + 1]["start_seconds"]: idx += 1
    sc = SC[idx]; t = gt - sc["start_seconds"]
    fr = render_scene(sc, t, gt)
    if idx > 0 and t < XF:
        pv = SC[idx - 1]; pf = render_scene(pv, gt - pv["start_seconds"], gt)
        fr = Image.blend(pf, fr, ease_io(t / XF))
    return fr

def job(f): return f, frame_at(f).tobytes()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio"); ap.add_argument("--stills")
    ap.add_argument("--only", help="render only stills at these global times, comma separated")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    if args.only:
        out = HERE / args.out; out.mkdir(parents=True, exist_ok=True)
        for s in args.only.split(","): frame_at(round(float(s) * FPS)).save(out / f"t{float(s):05.2f}.png")
        return
    out = HERE / args.out; out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): sys.exit(f"Refusing to overwrite {out}; choose a new version name.")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    cmd += ["-i", str(HERE / args.audio)] if args.audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-t", f"{TOTAL:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = round(TOTAL * FPS); stills = HERE / args.stills if args.stills else None
    if stills: stills.mkdir(parents=True, exist_ok=True)
    snap = {round((s["start_seconds"] + s["duration_seconds"] * 0.75) * FPS): s["scene_id"] for s in SC}
    with Pool(args.jobs) as pool:
        for f, b in pool.imap(job, range(n), chunksize=6):
            ff.stdin.write(b)
            if stills and f in snap: Image.frombytes("RGB", (W, H), b).save(stills / f"{snap[f]}.png")
            if f % 300 == 0: print(f"{f}/{n}", flush=True)
    ff.stdin.close()
    if ff.wait(): sys.exit("ffmpeg failed")
    print(out)

if __name__ == "__main__":
    main()
