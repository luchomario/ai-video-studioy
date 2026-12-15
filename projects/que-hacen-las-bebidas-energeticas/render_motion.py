#!/usr/bin/env python3
"""Render "Qué le hace una bebida energética a tu cuerpo": real Mixkit clips + code motion graphics (Pillow + FFmpeg).

  ./get_footage.sh                                   # downloads the clips (not committed)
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

BG1, BG2 = hexrgb("#07140A"), hexrgb("#020403")  # deep green -> black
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
    base = base + spot * np.array([10, 55, 18], np.float32)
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
    c.grad("rrect", [540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], hexrgb("#0F2A12"), hexrgb("#030704"), 0.88 * a, r=62)
    c.rrect([540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], 62, None, alpha(hexrgb("#39FF14"), 0.6 * a), 3)
    c.text(540, y + dy, s, size, alpha(TEXT, a))

def label(c, x, y, s, a=1.0, col=TEXT, size=40):
    w = c.text_w(s, size, "SemiBold") + 44
    c.rrect([x - w / 2, y - 34, x + w / 2, y + 34], 34, alpha(hexrgb("#000000"), 0.4 * a))
    c.text(x, y, s, size, alpha(col, a), "SemiBold")


# ---------- palette for this video: black + neon green ----------
NEON, NEON2, LIME = hexrgb("#39FF14"), hexrgb("#00E676"), hexrgb("#C6FF00")
RED, BLUE, AMBER, MOON = hexrgb("#FF3D57"), hexrgb("#4FC3F7"), hexrgb("#FFC400"), hexrgb("#E8F5E9")
INK = hexrgb("#050A06")

def chip(c, x, y, s, a=1.0, col=TEXT, size=44, bg=None):
    """Rounded info chip with soft shadow and a neon edge; pops in with a small rise."""
    if a <= 0.01: return
    dy = (1 - a) * 30; w = c.text_w(s, size, "Bold") + 64
    c.rrect([x - w / 2 + 5, y - 40 + dy + 7, x + w / 2 + 5, y + 40 + dy + 7], 40, alpha(hexrgb("#000000"), 0.4 * a))
    if bg: c.rrect([x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], 40, alpha(bg, a))
    else: c.grad("rrect", [x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], hexrgb("#0F2A12"), hexrgb("#050A06"), 0.92 * a, r=40)
    c.rrect([x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], 40, None, alpha(NEON, 0.55 * a), 3)
    c.text(x, y + dy, s, size, alpha(col, a), "Bold")

def bolt_pts(cx, cy, s):
    """Thick, filled lightning bolt centred on (cx, cy); s = height in px."""
    P = [(0.18, -0.5), (-0.30, 0.06), (-0.02, 0.06), (-0.20, 0.5), (0.32, -0.10), (0.04, -0.10), (0.24, -0.5)]
    return [(cx + x * s * 0.62, cy + y * s) for x, y in P]

def sparks(c, cx, cy, s, t, a=1.0, n=6):
    """Flickering electric arcs around the bolt (deterministic per 1/15 s)."""
    rnd = random.Random(int(t * 15))
    for i in range(n):
        ang = rnd.uniform(0, 2 * math.pi); r0 = s * rnd.uniform(0.25, 0.45); L = s * rnd.uniform(0.15, 0.32)
        x, y = cx + r0 * math.cos(ang) * 0.7, cy + r0 * math.sin(ang); pts = [(x, y)]
        for j in range(4):
            x += L / 4 * math.cos(ang) + rnd.uniform(-14, 14); y += L / 4 * math.sin(ang) + rnd.uniform(-14, 14); pts.append((x, y))
        c.line(pts, alpha(LIME, a * rnd.uniform(0.5, 1)), 3)

def can(c, cx, cy, s=1.0, t=0.0, a=1.0, open_=False):
    """Tall black energy can (500 ml look) with a big electric neon-green bolt."""
    w, h = 250 * s, 620 * s; x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    c.shadow(cx, y1 + 10 * s, w * 0.8, 30 * s, 0.5 * a)
    c.glow(cx, cy, 330 * s, NEON, (0.22 + 0.05 * math.sin(t * 7)) * a)
    c.grad("rrect", [x0, y0 + 30 * s, x1, y1], hexrgb("#2A2E2B"), hexrgb("#050605"), a, angle=0, r=34 * s)  # body
    c.grad("rrect", [x0 + w * 0.08, y0 + 40 * s, x0 + w * 0.22, y1 - 20 * s], hexrgb("#6A706B"), hexrgb("#1A1C1A"), 0.5 * a, angle=0, r=10 * s)  # highlight
    c.grad("rrect", [x0 + 14 * s, y0, x1 - 14 * s, y0 + 60 * s], hexrgb("#D8DCD9"), hexrgb("#7C827E"), a, r=26 * s)  # lid
    c.ellipse([x0 + 22 * s, y0 - 14 * s, x1 - 22 * s, y0 + 26 * s], alpha(hexrgb("#BFC5C1"), a), alpha(hexrgb("#8A908C"), a), 3)
    c.rrect([cx - 34 * s, y0 - 6 * s, cx + 34 * s, y0 + 12 * s], 8 * s, alpha(hexrgb("#9CA39F") if not open_ else INK, a))
    c.rrect([x0, y1 - 30 * s, x1, y1], 18 * s, alpha(hexrgb("#9CA39F"), 0.8 * a))  # bottom rim
    flick = 0.85 + 0.15 * math.sin(t * 23) * math.sin(t * 7)
    c.glow(cx, cy + 20 * s, 150 * s, NEON, 0.5 * a * flick)
    c.poly(bolt_pts(cx, cy + 20 * s, 470 * s), alpha(NEON, a))
    c.poly(bolt_pts(cx, cy + 20 * s, 380 * s), alpha(LIME, 0.55 * a * flick))
    sparks(c, cx, cy + 20 * s, 470 * s, t, a)

def counter(c, x, y, val, unit, label_, a, col):
    if a <= 0.01: return
    c.text(x, y, f"{int(round(val))}", 150, alpha(col, a), "Black", "rm")
    c.text(x + 16, y + 18, unit, 64, alpha(col, a), "Bold", "lm")
    c.text(x - 140, y + 100, label_, 44, alpha(TEXT, a), "SemiBold", "lm")

def s01(c, t, d):
    """Hook: hero can with sparks, slight float."""
    a = ease(seg(t, 0, 0.4)); fl = 12 * math.sin(t * 2.2)
    can(c, 540, 1000 + fl + (1 - a) * 120, 1.15, t, a)
    title(c, "¿QUÉ LE HACE A TU CUERPO?", t)

def s02(c, t, d):
    """1 can: 80 mg caffeine, 27 g sugar, WHO ideal 25 g/day bar overflowed."""
    title(c, "1 LATA DE 250 ml", t)
    slide = ease(seg(t, 0.0, 0.6)); can(c, lerp(540, 250, slide), 900, 0.78, t, 1.0)
    k1 = ease(seg(t, 1.5, 2.0)); counter(c, 720, 700, 80 * ease(seg(t, 1.5, 2.4)), "mg", "cafeína", k1, NEON)
    k2 = ease(seg(t, 3.4, 3.9)); counter(c, 720, 1000, 27 * ease(seg(t, 3.4, 4.3)), "g", "azúcar", k2, AMBER)
    k3 = ease(seg(t, 5.4, 5.9))
    if k3 > 0:
        c.rrect([110, 1220, 970, 1350], 30, alpha(hexrgb("#000000"), 0.6 * k3))
        c.text(140, 1250, "Ideal OMS al día: 25 g", 38, alpha(TEXT, k3), "SemiBold", "lm")
        bx0, bx1, by = 140, 900, 1305; ideal = bx0 + (bx1 - bx0) * 25 / 30
        c.rrect([bx0, by - 18, bx1, by + 18], 18, alpha(hexrgb("#1E2A20"), k3))
        fill = ease(seg(t, 5.8, 7.2)) * 27 / 30
        c.rrect([bx0, by - 18, bx0 + (bx1 - bx0) * fill, by + 18], 18, alpha(AMBER, k3))
        if fill > 25 / 30: c.rrect([ideal, by - 18, bx0 + (bx1 - bx0) * fill, by + 18], 10, alpha(RED, k3))
        c.line([(ideal, by - 34), (ideal, by + 34)], alpha(TEXT, k3), 5)
        over = ease(seg(t, 7.2, 7.7))
        if over > 0: c.text(940, 1250, "¡1 lata lo supera!", 38, alpha(RED, over), "Bold", "rm")

def s03(c, t, d):
    """Caffeine in blood: curve rises, peak window 15 min - 2 h highlighted."""
    title(c, "EN TU SANGRE", t)
    X0, X1, Y0, Y1 = 150, 940, 1180, 640           # axes box: x = time 0..5 h, y = concentration
    a = ease(seg(t, 0.2, 0.7))
    c.rrect([100, 580, 980, 1300], 36, alpha(hexrgb("#000000"), 0.55 * a))
    c.line([(X0, Y1 - 20), (X0, Y0), (X1, Y0)], alpha(TEXT, 0.8 * a), 4)
    c.text(X0 + 10, Y1 - 30, "cafeína en sangre", 32, alpha(TEXT, 0.8 * a), "SemiBold", "lm")
    for hh in range(6):
        x = X0 + (X1 - X0) * hh / 5; c.text(x, Y0 + 40, f"{hh} h", 32, alpha(TEXT, 0.7 * a), "SemiBold")
    def conc(h):  # one-compartment shape, peak ~1 h, half-life 5 h
        ka, ke = 3.0, math.log(2) / 5
        return (math.exp(-ke * h) - math.exp(-ka * h)) / 0.82
    k = ease(seg(t, 3.3, 4.0))   # "máximo entre los 15 minutos y las 2 horas"
    if k > 0:
        xa, xb = X0 + (X1 - X0) * 0.25 / 5, X0 + (X1 - X0) * 2 / 5
        c.rrect([xa, Y1, xb, Y0], 12, alpha(NEON, 0.18 * k)); c.rrect([xa, Y1, xb, Y0], 12, None, alpha(NEON, 0.7 * k), 3)
        c.text((xa + xb) / 2, Y0 - 84, "PICO", 44, alpha(NEON, k), "Black")
        c.text((xa + xb) / 2, Y0 - 34, "15 min – 2 h", 36, alpha(NEON, k), "Bold")
    p = ease(seg(t, 0.5, 3.4)); n = int(120 * p)
    pts = [(X0 + (X1 - X0) * (i / 120), Y0 - (Y0 - Y1 - 60) * conc(5 * i / 120)) for i in range(n + 1)]
    if len(pts) > 1:
        c.line(pts, alpha(NEON, a), 9); c.glow(pts[-1][0], pts[-1][1], 30, NEON, 0.8); c.circle(*pts[-1], 12, alpha(LIME, 1))

def receptor(c, x, y, a, occupied=None, k=0.0):
    c.rrect([x - 50, y, x + 50, y + 70], 16, alpha(hexrgb("#1D3B22"), a), alpha(NEON2, a), 4)
    c.rrect([x - 28, y - 4, x + 28, y + 30], 14, alpha(INK, a))
    if occupied and k > 0:
        col = NEON if occupied == "caf" else BLUE
        c.circle(x, y + 8 - 120 * (1 - k), 26, alpha(col, a))

def s04(c, t, d):
    """Brain: caffeine sits in adenosine receptors, adenosine bounces off -> alert."""
    title(c, "EN TU CEREBRO", t)
    a = ease(seg(t, 0.1, 0.6)); cx, cy = 540, 760
    c.glow(cx, cy, 300, NEON, 0.18 * a)
    c.grad("ellipse", [cx - 280, cy - 200, cx + 280, cy + 200], hexrgb("#1C4A24"), hexrgb("#07150A"), a, radial=(0.4, 0.35))
    c.ellipse([cx - 280, cy - 200, cx + 280, cy + 200], None, alpha(NEON, a), 5)
    for i in range(7):  # gyri
        yy = cy - 150 + i * 48; amp = 26
        c.line([(cx - 240 + j * 20, yy + amp * math.sin(j * 0.9 + i)) for j in range(25)], alpha(NEON2, 0.45 * a), 4)
    c.line([(cx, cy - 195), (cx, cy + 195)], alpha(NEON, 0.6 * a), 4)
    c.text(cx, cy + 260, "receptores de adenosina", 36, alpha(TEXT, 0.85 * a), "SemiBold")
    k = ease(seg(t, 0.6, 1.4)); kc = ease(seg(t, 1.0, 1.8))
    for i, x in enumerate((260, 440, 640, 820)):
        receptor(c, x, 1090, k, "caf", kc)
    if kc > 0:  # adenosine tries to land, bounces off
        for i, x in enumerate((350, 540, 730)):
            ph = seg(t, 1.6 + 0.3 * i, 3.2 + 0.3 * i); yy = 1000 - 150 * math.sin(ph * math.pi) - 60
            c.circle(x, yy, 24, alpha(BLUE, kc * (1 - 0.5 * ph)))
        c.text(240, 1200, "cafeína", 34, alpha(NEON, kc), "Bold"); c.text(860, 960, "adenosina", 34, alpha(BLUE, kc), "Bold")
    chip(c, 540, 1300, "ALERTA ↑", ease(seg(t, 4.5, 5.0)), INK, 54, NEON)

def s05(c, t, d):
    """Sugar: over the real tired worker."""
    title(c, "¿Y EL AZÚCAR?", t)
    chip(c, 540, 1080, "1.ª hora: MÁS cansancio", ease(seg(t, 2.6, 3.1)), AMBER, 50)
    k = ease(seg(t, 3.4, 3.9))
    if k > 0: c.text(540, 1180, "metaanálisis · 31 estudios", 34, alpha(TEXT, 0.85 * k), "SemiBold")

def clock_icon(c, x, y, r, p, a=1.0, col=NEON):
    c.circle(x, y, r, alpha(hexrgb("#000000"), 0.5 * a), alpha(TEXT, a), 6)
    if p > 0: c.arc([x - r + 12, y - r + 12, x + r - 12, y + r - 12], -90, -90 + 360 * p, alpha(col, a), 14)
    ang = -math.pi / 2 + 2 * math.pi * p
    c.line([(x, y), (x + (r - 30) * math.cos(ang), y + (r - 30) * math.sin(ang))], alpha(TEXT, a), 8)
    c.circle(x, y, 9, alpha(TEXT, a))

def s06(c, t, d):
    """5 hours later: about half the caffeine is still in the blood."""
    title(c, "5 HORAS DESPUÉS", t)
    p = ease_io(seg(t, 0.3, 2.3)); a = ease(seg(t, 0.1, 0.5))
    clock_icon(c, 540, 790, 190, p * 5 / 12, a)
    c.text(540, 1040, f"+{p * 5:.0f} h", 64, alpha(TEXT, a), "Black")
    lvl = 1 - 0.5 * p; bx0, bx1 = 170, 910
    c.rrect([bx0, 1130, bx1, 1210], 40, alpha(hexrgb("#14261A"), a), alpha(NEON, 0.6 * a), 3)
    c.rrect([bx0 + 8, 1138, bx0 + 8 + (bx1 - bx0 - 16) * lvl, 1202], 32, alpha(NEON, a))
    c.rrect([370, 1140, 710, 1200], 30, alpha(hexrgb("#000000"), 0.65 * a))
    c.text(540, 1170, f"cafeína {int(round(100 * lvl))} %", 42, alpha(TEXT, a), "Black")
    chip(c, 540, 1300, "≈ la mitad sigue en tu sangre", ease(seg(t, 2.4, 2.9)), TEXT, 42)

def moon(c, x, y, r, a=1.0):
    c.glow(x, y, r * 1.5, MOON, 0.3 * a); c.circle(x, y, r, alpha(MOON, a))
    c.circle(x + r * 0.45, y - r * 0.3, r * 0.85, alpha(hexrgb("#0B140D"), a))

def s07(c, t, d):
    """Afternoon can -> no sleep, over the real restless sleeper."""
    k = ease(seg(t, 0.2, 0.7)); moon(c, 840, 520, 70, k)
    chip(c, 540, 400, "por la tarde = menos sueño", k, TEXT, 46)

def heart_pts(cx, cy, s):
    pts = []
    for i in range(80):
        u = 2 * math.pi * i / 80
        x = 16 * math.sin(u) ** 3; y = 13 * math.cos(u) - 5 * math.cos(2 * u) - 2 * math.cos(3 * u) - math.cos(4 * u)
        pts.append((cx + x * s, cy - y * s))
    return pts

def s08(c, t, d):
    """Excess: ~1 litre raised blood pressure and changed the heart's electrical activity."""
    title(c, "EN EXCESO", t)
    chip(c, 540, 560, "≈ 1 litro", ease(seg(t, 1.1, 1.6)), AMBER, 50)
    a = ease(seg(t, 0.2, 0.7)); beat = 1 + 0.07 * max(0, math.sin(t * 2 * math.pi * 1.6)) ** 8
    c.glow(330, 830, 200, RED, 0.35 * a)
    c.poly(heart_pts(330, 830, 9.5 * beat), alpha(RED, a))
    c.poly(heart_pts(318, 815, 6.0 * beat), alpha(hexrgb("#FF6B81"), 0.45 * a))
    g = ease(seg(t, 1.8, 2.4)); gx, gy, R = 770, 880, 150   # pressure gauge
    if g > 0:
        c.arc([gx - R, gy - R, gx + R, gy + R], 180, 360, alpha(hexrgb("#1E2A20"), g), 26)
        c.arc([gx - R, gy - R, gx + R, gy + R], 300, 360, alpha(RED, g), 26)
        ang = math.radians(lerp(210, 320, ease(seg(t, 2.2, 3.2))))
        c.line([(gx, gy), (gx + (R - 30) * math.cos(ang), gy + (R - 30) * math.sin(ang))], alpha(TEXT, g), 9)
        c.circle(gx, gy, 14, alpha(TEXT, g)); c.text(gx, gy + 60, "presión ↑", 40, alpha(TEXT, g), "Bold")
    e = ease(seg(t, 3.3, 3.8))   # ECG trace
    if e > 0:
        c.rrect([110, 1060, 970, 1260], 26, alpha(hexrgb("#000000"), 0.6 * e))
        pts = []
        for i in range(200):
            x = 130 + i * 4.2; ph = (i / 200 * 3 - t * 0.9) % 1
            y = 1170 - (110 * math.exp(-((ph - 0.5) / 0.018) ** 2) - 30 * math.exp(-((ph - 0.56) / 0.02) ** 2) + 26 * math.exp(-((ph - 0.75) / 0.06) ** 2))
            pts.append((x, y))
        c.line(pts, alpha(NEON, e), 6); c.text(540, 1290, "actividad eléctrica alterada", 38, alpha(TEXT, e), "SemiBold")
    k = ease(seg(t, 5.6, 6.1))
    if k > 0: c.text(540, 640, "en voluntarios sanos", 38, alpha(TEXT, k), "SemiBold")

def tip_row(c, y, s, a, done):
    if a <= 0.01: return
    dy = (1 - a) * 30
    c.rrect([150 + 5, y - 58 + dy + 7, 930 + 5, y + 58 + dy + 7], 30, alpha(hexrgb("#000000"), 0.4 * a))
    c.grad("rrect", [150, y - 58 + dy, 930, y + 58 + dy], hexrgb("#12301A"), hexrgb("#060E08"), 0.95 * a, r=30)
    c.rrect([150, y - 58 + dy, 930, y + 58 + dy], 30, None, alpha(NEON, 0.5 * a), 3)
    c.circle(225, y + dy, 38, alpha(NEON if done > 0 else hexrgb("#2B3D2E"), a))
    if done > 0: c.line([(207, y + dy), (220, y + 14 + dy), (245, y - 14 + dy)], alpha(INK, done * a), 8)
    c.text(295, y + dy, s, 50, alpha(TEXT, a), "Bold", "lm")

def s09(c, t, d):
    title(c, "SI LA TOMAS", t)
    can(c, 540, 1170, 0.5, t, ease(seg(t, 0, 0.4)))
    tip_row(c, 760, "Con moderación", ease(seg(t, 1.0, 1.35)), ease(seg(t, 1.4, 1.8)))
    tip_row(c, 920, "Lejos de la noche", ease(seg(t, 1.9, 2.25)), ease(seg(t, 2.3, 2.7)))

def s10(c, t, d):
    """Outro: channel name + follow."""
    b = ease(seg(t, 0, 0.5)); out = 1 - seg(t, d - 0.4, d); k = b * out
    can(c, 540, 640, 0.6, t, k)
    c.text(540, 1010, "KE SALUD", 110, alpha(TEXT, k), "Black")
    c.text(540, 1125, "HABLE", 110, alpha(NEON, k), "Black")
    k2 = ease(seg(t, 1.8, 2.3)) * out
    chip(c, 540, 1260, "SÍGUENOS para más datos saludables", k2, TEXT, 42)

SCENES = {f"S{i:02}": f for i, f in enumerate([None, s01, s02, s03, s04, s05, s06, s07, s08, s09, s10]) if f}

# ---------- real footage (Mixkit Stock Video Free License, fetched by get_footage.sh) ----------
# scene -> (clip, start second in the clip, horizontal crop centre 0..1, darkening 0..1)
FOOTAGE = {"S05": ("23288.mp4", 1.0, 0.52, 0.35),
           "S07": ("51399.mp4", 2.0, 0.62, 0.4)}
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
            col = hexrgb("#39FF14") if w["start"] - 0.02 <= gt < w["end"] + 0.05 else TEXT
            c.text(x, y, w["text"], size, col, "Bold", "lm"); x += wl + space

def particles(c, gt):
    """Soft drifting bokeh across the whole video, so no shot is ever fully still."""
    rnd = random.Random(42)
    for i in range(22):
        x0, sp, r = rnd.uniform(0, W), rnd.uniform(25, 60), rnd.uniform(18, 55)
        y = (rnd.uniform(0, H) - gt * sp) % (H + 200) - 100
        x = x0 + 30 * math.sin(gt * 0.7 + i)
        c.circle(x, y, r, alpha(hexrgb("#39FF14"), 0.05 + 0.04 * math.sin(gt * 1.3 + i)))

CAMERA = False  # set by --camera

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
    SCENES[sc["scene_id"]](c, t, sc["duration_seconds"])
    if CAMERA: c.img = camera(c.img, sc, t); c.d = ImageDraw.Draw(c.img, "RGBA")
    if with_guide: guide(c, sc["voiceover"])
    if caps: captions(c, caps, gt)  # same caption on both sides of a crossfade; never moved by the camera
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
