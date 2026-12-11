#!/usr/bin/env python3
"""Render "Técnicas para dormir mejor": real Mixkit clips + code motion graphics (Pillow + FFmpeg).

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

BG1, BG2 = hexrgb("#3A0CA3"), hexrgb("#7209B7")  # vivid indigo -> violet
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
    base = base + spot * np.array([70, 40, 95], np.float32)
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
    c.grad("rrect", [540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], hexrgb("#2A0E5C"), hexrgb("#13052E"), 0.85 * a, r=62)
    c.rrect([540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], 62, None, alpha(hexrgb("#FFFFFF"), 0.18 * a), 2)
    c.text(540, y + dy, s, size, alpha(TEXT, a))

def label(c, x, y, s, a=1.0, col=TEXT, size=40):
    w = c.text_w(s, size, "SemiBold") + 44
    c.rrect([x - w / 2, y - 34, x + w / 2, y + 34], 34, alpha(hexrgb("#000000"), 0.4 * a))
    c.text(x, y, s, size, alpha(col, a), "SemiBold")


# ---------- palette for this video ----------
WARM, COOL, MOON, GOOD = hexrgb("#FF5D73"), hexrgb("#4CC9F0"), hexrgb("#FFE29A"), hexrgb("#06F2A0")
SKIN = hexrgb("#FFB997")

def chip(c, x, y, s, a=1.0, col=TEXT, size=44, bg=None):
    """Rounded info chip with soft shadow; pops in with a small rise."""
    if a <= 0.01: return
    dy = (1 - a) * 30; w = c.text_w(s, size, "Bold") + 64
    c.rrect([x - w / 2 + 5, y - 40 + dy + 7, x + w / 2 + 5, y + 40 + dy + 7], 40, alpha(hexrgb("#000000"), 0.3 * a))
    c.grad("rrect", [x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], bg or hexrgb("#3B1A7A"), hexrgb("#1B0A3C"), 0.9 * a, r=40)
    c.rrect([x - w / 2, y - 40 + dy, x + w / 2, y + 40 + dy], 40, None, alpha(hexrgb("#FFFFFF"), 0.22 * a), 2)
    c.text(x, y + dy, s, size, alpha(col, a), "Bold")

def clock_icon(c, x, y, r, p, a=1.0, col=YELLOW):
    """Clock whose arc fills with progress p (0..1)."""
    c.circle(x, y, r, alpha(hexrgb("#000000"), 0.35 * a), alpha(TEXT, a), 6)
    if p > 0: c.arc([x - r + 10, y - r + 10, x + r - 10, y + r - 10], -90, -90 + 360 * p, alpha(col, a), 12)
    ang = -math.pi / 2 + 2 * math.pi * p
    c.line([(x, y), (x + (r - 26) * math.cos(ang), y + (r - 26) * math.sin(ang))], alpha(TEXT, a), 7)
    c.circle(x, y, 8, alpha(TEXT, a))

def moon(c, x, y, r, a=1.0, bg=None):
    c.glow(x, y, r * 1.4, MOON, 0.35 * a)
    c.circle(x, y, r, alpha(MOON, a))
    c.circle(x + r * 0.45, y - r * 0.3, r * 0.85, alpha(bg or hexrgb("#3A0CA3"), a))

def zzz(c, x, y, t, a=1.0):
    for i in range(3):
        k = (t * 0.8 + i / 3) % 1
        c.text(x + 40 * i + 20 * k, y - 60 * i - 50 * k, "z", 44 + 14 * i, alpha(TEXT, a * (1 - k) * 0.9))

def body(c, cx, top, s=1.0, core=WARM, extremity=None, a=1.0):
    """Simple front-facing human silhouette with gradient shading."""
    skin_hi, skin_lo = hexrgb("#7B4FD6"), hexrgb("#4A2491")
    c.shadow(cx, top + 900 * s, 220 * s, 34 * s, 0.35 * a)
    c.grad("ellipse", [cx - 85 * s, top, cx + 85 * s, top + 190 * s], skin_hi, skin_lo, a, radial=(0.35, 0.3))       # head
    c.grad("rrect", [cx - 46 * s, top + 175 * s, cx + 46 * s, top + 235 * s], skin_hi, skin_lo, a, r=20 * s)           # neck
    c.grad("rrect", [cx - 165 * s, top + 220 * s, cx + 165 * s, top + 560 * s], skin_hi, skin_lo, a, r=80 * s, radial=(0.4, 0.3))  # torso
    for side in (-1, 1):
        sx = cx + side * 195 * s
        c.grad("rrect", [sx - 40 * s, top + 240 * s, sx + 40 * s, top + 600 * s], skin_hi, skin_lo, a, r=40 * s)       # arm
        c.grad("rrect", [cx + side * 85 * s - 60 * s, top + 540 * s, cx + side * 85 * s + 60 * s, top + 880 * s], skin_hi, skin_lo, a, r=55 * s)  # leg
    core_box = [cx - 110 * s, top + 280 * s, cx + 110 * s, top + 500 * s]
    c.glow(cx, top + 390 * s, 120 * s, core, 0.75 * a)                        # core temperature glow
    c.ellipse(core_box, alpha(core, 0.35 * a))
    hands = [(cx - 195 * s, top + 625 * s), (cx + 195 * s, top + 625 * s)]
    feet = [(cx - 85 * s, top + 905 * s), (cx + 85 * s, top + 905 * s)]
    for (x, y) in hands: c.circle(x, y, 46 * s, alpha(skin_hi, a))
    for (x, y) in feet: c.ellipse([x - 62 * s, y - 34 * s, x + 62 * s, y + 34 * s], alpha(skin_hi, a))
    if extremity:
        col, k = extremity
        for (x, y) in hands + feet:
            c.glow(x, y, 80 * s, col, 0.9 * k * a); c.circle(x, y, 40 * s, alpha(col, 0.85 * k * a))
    return hands, feet

def thermometer(c, x, y, level, a=1.0):
    """Vertical thermometer; level 0..1, colour goes warm -> cool as it drops."""
    col = tuple(int(lerp(COOL[i], WARM[i], level)) for i in range(3)) + (255,)
    c.rrect([x - 34, y - 300, x + 34, y + 80], 34, alpha(hexrgb("#000000"), 0.45 * a), alpha(TEXT, 0.8 * a), 4)
    c.circle(x, y + 100, 58, alpha(hexrgb("#000000"), 0.45 * a), alpha(TEXT, 0.8 * a), 4)
    c.circle(x, y + 100, 44, alpha(col, a))
    top = y + 60 - 330 * level
    c.rrect([x - 18, top, x + 18, y + 90], 18, alpha(col, a))
    for i in range(5): c.line([(x + 40, y - 240 + i * 70), (x + 62, y - 240 + i * 70)], alpha(TEXT, 0.6 * a), 4)

# ---------- scenes (t = local seconds, d = duration) ----------
def s00(c, t, d):
    """Channel intro over the real bedroom shot."""
    a = ease(seg(t, 0, 0.35)); ring = ease(seg(t, 0, 0.9)); grow = 1 + 0.04 * seg(t, 0, d)
    c.arc([540 - 230 * grow, 800 - 230 * grow, 540 + 230 * grow, 800 + 230 * grow], -90, -90 + 360 * ring, alpha(SALT, a), 14)
    c.circle(540, 800, 150 * grow, alpha(BASE, a))
    c.poly([(540, 690), (470, 830), (610, 830)], alpha(hexrgb("#FFFFFF"), a))
    c.circle(540, 830, 70, alpha(hexrgb("#FFFFFF"), a))
    c.text(540, 1130, "KE SALUD", 104, alpha(TEXT, a))
    c.text(540, 1245, "HABLE", 104, alpha(SALT, a))

def s01(c, t, d):
    """Hook over a real person who can't sleep: question + 3 techniques + the best one."""
    title(c, "¿NO PUEDES DORMIR?", t)
    for i in range(3):
        k = ease(seg(t, 1.3 + i * 0.35, 1.7 + i * 0.35)); x = 300 + i * 240
        if k > 0:
            c.circle(x, 1150 + (1 - k) * 30, 74, alpha(hexrgb("#1B0A3C"), 0.85 * k), alpha(BASE, k), 6)
            c.text(x, 1150 + (1 - k) * 30, str(i + 1), 76, alpha(TEXT, k))
    chip(c, 540, 1290, "★ y cuál es la mejor", ease(seg(t, 3.3, 3.8)), YELLOW)

def s02(c, t, d):
    """Technique 1 over the real shower clip."""
    title(c, "1 · DUCHA TIBIA", t)
    clock_icon(c, 300, 1170, 78, ease(seg(t, 1.6, 3.2)) * 0.25, ease(seg(t, 1.5, 1.9)))
    chip(c, 610, 1170, "1–2 h antes de dormir", ease(seg(t, 1.7, 2.2)), TEXT)

def s03(c, t, d):
    """Why it works: blood to hands and feet, core cools, brain gets the sleep signal."""
    title(c, "¿POR QUÉ FUNCIONA?", t)
    heat = ease(seg(t, 1.1, 2.9)); cool = ease(seg(t, 3.3, 4.9)); brain = ease(seg(t, 5.6, 6.4))
    core = tuple(int(lerp(WARM[i], COOL[i], cool)) for i in range(3)) + (255,)
    hands, feet = body(c, 470, 520, 0.78, core, (WARM, heat * (1 - 0.4 * cool)))
    if heat > 0 and cool < 1:                                                        # blood flowing outwards
        for (x, y) in hands + feet:
            for j in range(3):
                k = (t * 0.9 + j / 3) % 1; px, py = lerp(470, x, k), lerp(820, y, k)
                c.circle(px, py, 11, alpha(WARM, heat * (1 - cool) * (1 - abs(k - 0.5) * 1.4)))
    if heat > 0: label(c, 470, 1300, "sangre → manos y pies", heat * (1 - cool) * (1 - brain), WARM, 38)
    thermometer(c, 880, 900, lerp(0.85, 0.35, cool), ease(seg(t, 2.8, 3.3)))
    if cool > 0: label(c, 830, 1240, "temp. interna ↓", cool, COOL, 38)
    if brain > 0:
        c.glow(470, 595, 120, MOON, 0.5 * brain); moon(c, 640, 600, 42, brain, hexrgb("#4A1BA0")); zzz(c, 690, 640, t, brain)
        label(c, 470, 1300, "señal de sueño", brain, MOON, 40)

def s04(c, t, d):
    """Technique 2 over the real writing clip."""
    title(c, "2 · LISTA DE PENDIENTES", t)
    clock_icon(c, 300, 1170, 78, ease(seg(t, 0.9, 1.9)) * (5 / 60), ease(seg(t, 0.8, 1.2)))
    chip(c, 610, 1170, "5 min · lo de mañana", ease(seg(t, 1.0, 1.5)), TEXT)

HEAD = [(-140, -60), (-120, -140), (-60, -185), (20, -190), (90, -160), (130, -100), (140, -40), (178, 12),
        (142, 26), (150, 56), (136, 70), (146, 96), (122, 122), (82, 136), (62, 200), (62, 300), (-82, 300),
        (-82, 180), (-132, 110), (-152, 30)]

def head_profile(c, x, y, a=1.0):
    """Side-view head silhouette facing right, with a soft brain glow."""
    pts = [(x + px, y + py) for px, py in HEAD]
    c.grad("poly", [(px + 8, py + 10) for px, py in pts], (0, 0, 0), (0, 0, 0), 0.25 * a)
    c.grad("poly", pts, hexrgb("#8A60E6"), hexrgb("#3F1D85"), a, radial=(0.45, 0.3))
    c.circle(x + 70, y - 55, 12, alpha(hexrgb("#1B0A3C"), a))                               # eye

def notepad(c, x, y, n_done, a=1.0):
    c.rrect([x - 150 + 8, y - 190 + 10, x + 150 + 8, y + 190 + 10], 22, alpha(hexrgb("#000000"), 0.3 * a))
    c.grad("rrect", [x - 150, y - 190, x + 150, y + 190], hexrgb("#FFFDF5"), hexrgb("#E8E1CC"), a, r=22)
    for i in range(7): c.circle(x - 120 + i * 40, y - 190, 10, alpha(hexrgb("#9A8F7A"), a))
    for i in range(4):
        yy = y - 110 + i * 78; k = clamp(n_done - i)
        c.rrect([x - 115, yy - 20, x - 75, yy + 20], 8, alpha(hexrgb("#FFFFFF"), a), alpha(hexrgb("#7B6FA0"), a), 4)
        if k > 0:
            c.line([(x - 108, yy), (x - 97, yy + 12), (x - 78, yy - 14)], alpha(GOOD, k * a), 7)
            c.rrect([x - 55, yy - 8, x - 55 + 175 * k, yy + 8], 8, alpha(hexrgb("#4A3A80"), 0.8 * k * a))

def s05(c, t, d):
    """Why: worries leave the head and land on the paper; -9 min badge."""
    title(c, "SACAS LO QUE TE PREOCUPA", t)
    a = ease(seg(t, 0.1, 0.5)); head_profile(c, 330, 820, a); notepad(c, 790, 860, 0, a)
    worries = ["!", "?", "✓", "…"]
    move = seg(t, 0.4, 2.2)
    for i, w in enumerate(worries):
        k = ease(clamp(move * 1.4 - i * 0.12))
        bx, by = 330 + 30 * math.sin(t * 2 + i), 700 + (i - 1.5) * 70
        tx, ty = 735, 750 + i * 78
        x, y = lerp(bx, tx, k), lerp(by, ty, k) - math.sin(k * math.pi) * 160
        if k < 1:
            c.circle(x, y, 38, alpha(WARM, a * (1 - k * 0.6))); c.text(x, y, w, 44, alpha(TEXT, a))
    notepad(c, 790, 860, seg(t, 1.0, 2.6) * 4, a)
    if t > 2.0: c.glow(330, 760, 140, GOOD, 0.3 * ease(seg(t, 2.0, 2.6)))
    b = ease(seg(t, 3.6, 4.1)); pulse = 1 + 0.04 * math.sin(t * 6)
    if b > 0:
        c.circle(540, 1210, 120 * b * pulse, alpha(GOOD, 0.95), None)
        c.text(540, 1190, "−9", 92, alpha(DARK, b)); c.text(540, 1262, "min", 40, alpha(DARK, b))

def s06(c, t, d):
    """Technique 3: breathing circle (inhale 4, exhale 6) and a heart that slows down."""
    title(c, "3 · RESPIRACIÓN LENTA", t)
    inh = ease_io(seg(t, 2.05, 3.3)); exh = ease_io(seg(t, 3.35, 4.5))
    later = seg(t, 4.5, d); wave = 0.5 - 0.5 * math.cos(later * 2 * math.pi * 0.6) if later > 0 else 0
    r = 150 + 170 * (inh * (1 - exh)) + 60 * wave * (1 if later > 0 else 0)
    cx, cy = 540, 860
    c.glow(cx, cy, r * 1.1, COOL, 0.45)
    c.circle(cx, cy, r, alpha(COOL, 0.35), alpha(TEXT, 0.7), 5)
    c.circle(cx, cy, r * 0.7, alpha(COOL, 0.35))
    if t < 3.33: word, k = "INHALA · 4", ease(seg(t, 1.9, 2.3))
    elif t < 4.6: word, k = "EXHALA · 6", 1.0
    else: word, k = "", 0
    if word: c.text(cx, cy, word, 60, alpha(TEXT, k))
    # heart: beat interval grows (slower) after "baja el ritmo del corazón"
    slow = ease(seg(t, 4.6, 6.0)); period = lerp(0.62, 1.05, slow)
    beat = math.exp(-((t % period) / 0.12) ** 2) if t > 0.3 else 0
    hx, hy, hs = 540, 1240 if t >= 4.6 else 1240, 1 + 0.12 * beat
    hk = ease(seg(t, 4.5, 4.9))
    if hk > 0:
        c.circle(hx - 28 * hs, hy - 12 * hs, 34 * hs, alpha(WARM, hk)); c.circle(hx + 28 * hs, hy - 12 * hs, 34 * hs, alpha(WARM, hk))
        c.poly([(hx - 60 * hs, hy), (hx + 60 * hs, hy), (hx, hy + 66 * hs)], alpha(WARM, hk))
        label(c, 300, 1240, "ritmo ↓", hk, WARM, 40)
    mk = ease(seg(t, 6.1, 6.5))
    if mk > 0: label(c, 790, 1240, "modo descanso", mk, GOOD, 40)

def s07(c, t, d):
    """The best one, over the real 'can't sleep' clip: 20-minute clock."""
    title(c, "★ LA MEJOR", t)
    k = ease(seg(t, 0.9, 1.3))
    clock_icon(c, 540, 1060, 120, ease(seg(t, 1.0, 2.3)) / 3, k, YELLOW)
    chip(c, 540, 1250, "20 min sin dormir", k, YELLOW)

def s08(c, t, d):
    """Stimulus control steps over the real 'getting up' clip."""
    title(c, "CONTROL DE ESTÍMULOS", t)
    steps = [("1", "levántate", 0.1), ("2", "algo tranquilo", 1.2), ("3", "vuelve con sueño", 1.95)]
    for i, (n, s, t0) in enumerate(steps):
        chip(c, 540, 960 + i * 120, f"{n} · {s}", ease(seg(t, t0, t0 + 0.4)), TEXT if i < 2 else GOOD)

def bed_icon(c, x, y, a=1.0):
    c.shadow(x, y + 120, 200, 26, 0.35 * a)
    c.grad("rrect", [x - 200, y - 10, x + 200, y + 90], hexrgb("#6E8BFF"), hexrgb("#3A4FB8"), a, r=24)
    c.grad("rrect", [x - 210, y - 150, x - 170, y + 120], hexrgb("#8A6E4B"), hexrgb("#5C4630"), a, r=14)
    c.rrect([x - 160, y - 50, x - 60, y + 5], 22, alpha(hexrgb("#FFFFFF"), a))
    c.rrect([x - 210, y + 85, x + 210, y + 120], 14, alpha(hexrgb("#5C4630"), a))

def brain_icon(c, x, y, a=1.0, col=None):
    col = col or hexrgb("#FF8FB1")
    for dx, dy, r in ((-60, -30, 70), (10, -60, 72), (70, -10, 64), (-20, 40, 66), (50, 50, 56)):
        c.circle(x + dx, y + dy, r, alpha(col, a))
    c.line([(x + 5, y - 120), (x - 10, y + 90)], alpha(hexrgb("#C2507A"), a), 6)

def s09(c, t, d):
    """Why it is the best: bed gets linked to sleep again; first-line therapy."""
    title(c, "¿POR QUÉ ES LA MEJOR?", t)
    a = ease(seg(t, 0.1, 0.5)); bed_icon(c, 300, 760, a); brain_icon(c, 790, 720, a)
    link = ease(seg(t, 1.0, 1.8))
    col = tuple(int(lerp(WARM[i], GOOD[i], link)) for i in range(3)) + (255,)
    n = 10
    for i in range(n):                                   # dashed -> solid link between bed and brain
        x0 = lerp(520, 690, i / n); x1 = lerp(520, 690, (i + (0.5 + 0.5 * link)) / n)
        c.line([(x0, 740), (x1, 740)], alpha(col, a), 12)
    if link > 0.2: moon(c, 605, 640, 34, link, hexrgb("#4A1BA0"))
    label(c, 540, 930, "cama = dormir" if link > 0.5 else "cama = desvelo", a, GOOD if link > 0.5 else WARM, 46)
    m = ease(seg(t, 2.75, 3.25))
    if m > 0:
        y = 1130 + (1 - m) * 40
        c.rrect([130 + 6, y - 90 + 8, 950 + 6, y + 90 + 8], 34, alpha(hexrgb("#000000"), 0.3 * m))
        c.grad("rrect", [130, y - 90, 950, y + 90], hexrgb("#2E1470"), hexrgb("#160838"), 0.95 * m, r=34)
        c.rrect([130, y - 90, 950, y + 90], 34, None, alpha(YELLOW, m), 4)
        c.circle(225, y, 56, alpha(YELLOW, m)); c.text(225, y + 2, "★", 60, alpha(DARK, m))
        c.text(590, y - 26, "Terapia de primera línea", 44, alpha(TEXT, m))
        c.text(590, y + 30, "contra el insomnio (TCC-I)", 36, alpha(TEXT, 0.85 * m), "Regular")
    w = ease(seg(t, 4.3, 4.8))
    if w > 0: c.text(540, 1300, "¿Insomnio por semanas? Consulta a un profesional", 34, alpha(TEXT, 0.9 * w), "SemiBold")

def s10(c, t, d):
    """Outro over the real 'falling asleep' clip."""
    b = ease(seg(t, 0, 0.5)); bounce = math.sin(seg(t, 0.4, 0.9) * math.pi) * 30
    out = 1 - seg(t, d - 0.5, d); k = b * out; x, y = 540, 900 - bounce - 14 * math.sin(t * 3)
    c.circle(x - 30, y - 70, 70, alpha(BASE, k))
    c.ellipse([x - 150, y + 10, x + 90, y + 200], alpha(BASE, k))
    c.circle(x + 130, y + 40, 62, alpha(SALT, k))
    c.rrect([x + 122, y + 5, x + 138, y + 75], 6, alpha(DARK, k)); c.rrect([x + 95, y + 32, x + 165, y + 48], 6, alpha(DARK, k))
    c.text(540, 1190, "SÍGUENOS", 96, alpha(TEXT, k))
    c.text(540, 1285, "para más datos saludables", 46, alpha(TEXT, 0.85 * k), "Regular")

SCENES = {"S00": s00, "S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06,
          "S07": s07, "S08": s08, "S09": s09, "S10": s10}

# ---------- real footage (Mixkit Stock Video Free License, fetched by get_footage.sh) ----------
# scene -> (clip, start second in the clip, horizontal crop centre 0..1, darkening 0..1)
FOOTAGE = {"S00": ("3111.mp4", 2.0, 0.45, 0.5),
           "S01": ("51385.mp4", 0.0, 0.62, 0.35),
           "S02": ("42914.mp4", 0.5, 0.42, 0.3),
           "S04": ("42655.mp4", 0.0, 0.55, 0.3),
           "S07": ("51399.mp4", 1.0, 0.62, 0.3),
           "S08": ("51403.mp4", 2.0, 0.40, 0.25),
           "S10": ("51383.mp4", 6.0, 0.45, 0.2)}
_footage_cache = {}

def footage_frames(sid, dur):
    """Decode the clip once: vertical 9:16 crop at 1080x1920, 30 fps, graded toward the brand purple."""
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
    tint = np.array(BG1[:3], np.float32) * 0.18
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
            col = YELLOW if w["start"] - 0.02 <= gt < w["end"] + 0.05 else TEXT
            c.text(x, y, w["text"], size, col, "Bold", "lm"); x += wl + space

def particles(c, gt):
    """Soft drifting bokeh across the whole video, so no shot is ever fully still."""
    rnd = random.Random(42)
    for i in range(22):
        x0, sp, r = rnd.uniform(0, W), rnd.uniform(25, 60), rnd.uniform(18, 55)
        y = (rnd.uniform(0, H) - gt * sp) % (H + 200) - 100
        x = x0 + 30 * math.sin(gt * 0.7 + i)
        c.circle(x, y, r, alpha(hexrgb("#FFFFFF"), 0.07 + 0.05 * math.sin(gt * 1.3 + i)))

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
