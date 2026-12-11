#!/usr/bin/env python3
"""Render "Por qué duermes mal con calor": real Mixkit clips + code motion graphics (Pillow + FFmpeg).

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

# ---------- scenes: por qué duermes mal con calor ----------
HOT, HOT2 = hexrgb("#FF7A3D"), hexrgb("#FF3D68")

def heat_waves(c, x, y, ang, t, a=1.0, col=None, n=3, length=150):
    """Wavy heat lines leaving a point in direction ang (radians)."""
    col = col or HOT
    for j in range(n):
        k = (t * 0.9 + j / n) % 1
        pts = []
        for i in range(9):
            s = i / 8 * length * 0.5 + k * length
            off = 14 * math.sin(i * 1.4 + t * 6)
            pts.append((x + math.cos(ang) * s - math.sin(ang) * off, y + math.sin(ang) * s + math.cos(ang) * off))
        c.line(pts, alpha(col, a * (1 - k) * 0.9), 8)

def s00(c, t, d):
    a = ease(seg(t, 0, 0.35)); ring = ease(seg(t, 0, 0.9)); grow = 1 + 0.04 * seg(t, 0, d)
    c.arc([540 - 230 * grow, 800 - 230 * grow, 540 + 230 * grow, 800 + 230 * grow], -90, -90 + 360 * ring, alpha(SALT, a), 14)
    c.circle(540, 800, 150 * grow, alpha(BASE, a))
    c.poly([(540, 690), (470, 830), (610, 830)], alpha(hexrgb("#FFFFFF"), a))
    c.circle(540, 830, 70, alpha(hexrgb("#FFFFFF"), a))
    c.text(540, 1130, "KE SALUD", 104, alpha(TEXT, a))
    c.text(540, 1245, "HABLE", 104, alpha(SALT, a))

def s01(c, t, d):
    """Hook over the real restless sleeper: warm glow and a rising thermometer."""
    c.glow(540, 900, 520, HOT2, 0.28 * ease(seg(t, 0, 0.8)))
    title(c, "¿DUERMES MAL CON CALOR?", t)
    k = ease(seg(t, 0.3, 0.7)); thermometer(c, 880, 1060, lerp(0.45, 0.95, ease(seg(t, 0.4, d))), k)
    if k > 0: c.text(880, 720, f"{int(lerp(24, 31, ease(seg(t, 0.4, d))))}°C", 46, alpha(TEXT, k))

def s02(c, t, d):
    """Body must cool down: core goes warm -> cool, heat leaves through hands and feet."""
    title(c, "TU CUERPO NECESITA ENFRIARSE", t)
    cool = ease(seg(t, 1.2, 3.4)); out = ease(seg(t, 3.4, 4.0))
    core = tuple(int(lerp(HOT2[i], COOL[i], cool)) for i in range(3)) + (255,)
    hands, feet = body(c, 470, 520, 0.78, core, (HOT, max(out, 0.25 * cool)))
    thermometer(c, 880, 900, lerp(0.8, 0.35, cool), ease(seg(t, 0.5, 1.0)))
    label(c, 830, 1240, "temp. interna ↓", ease(seg(t, 1.6, 2.1)), COOL, 38)
    if out > 0:
        for (x, y), ang in zip(hands + feet, (math.pi, 0, math.pi * 0.75, math.pi * 0.25)):
            heat_waves(c, x, y, ang, t, out)
        label(c, 470, 1300, "calor sale por manos y pies", out, HOT, 38)

def s03(c, t, d):
    """Hot room: the heat has nowhere to go; bounces back; longer to fall asleep and more awakenings."""
    title(c, "HABITACIÓN CALIENTE", t)
    room = ease(seg(t, 0.1, 0.8))
    c.grad("rrect", [130, 560, 950, 1260], hexrgb("#7A1D3A"), hexrgb("#3D0C2A"), 0.75 * room, r=40)
    c.rrect([130, 560, 950, 1260], 40, None, alpha(HOT2, room), 6)
    c.glow(540, 910, 380, HOT2, 0.35 * room)
    hands, feet = body(c, 540, 640, 0.6, HOT2, (HOT, 0.8 * room), room)
    blocked = ease(seg(t, 0.9, 1.6))
    for (x, y), ang in zip(hands + feet, (math.pi, 0, math.pi * 0.75, math.pi * 0.25)):
        heat_waves(c, x, y, ang, t, blocked, HOT, 2, 110)
        bx = 160 if math.cos(ang) < 0 else 920                    # waves hit the wall and bounce back
        c.circle(bx, y, 16 + 6 * math.sin(t * 8), alpha(HOT2, 0.8 * blocked))
    if blocked > 0: label(c, 540, 1180, "el calor no tiene adónde ir", blocked, TEXT, 38)
    k1 = ease(seg(t, 3.4, 3.9)); k2 = ease(seg(t, 4.6, 5.1))
    chip(c, 330, 1310, "tardas más", k1, YELLOW)
    chip(c, 760, 1310, "despiertas más", k2, HOT)

def person_icon(c, x, y, s, col, a=1.0):
    c.circle(x, y - 26 * s, 16 * s, alpha(col, a))
    c.rrect([x - 20 * s, y - 6 * s, x + 20 * s, y + 34 * s], 12 * s, alpha(col, a))

def s04(c, t, d):
    """Study: 47,000 people, nights > 30 °C, -14 min; older adults x2."""
    title(c, "LO QUE DICE LA CIENCIA", t)
    grid = seg(t, 0.2, 2.2); n_show = int(grid * 60)
    for i in range(60):
        if i >= n_show: break
        x, y = 210 + (i % 10) * 73, 600 + (i // 10) * 78
        person_icon(c, x, y, 0.95, BASE, ease(seg(t, 0.2 + i * 0.03, 0.5 + i * 0.03)))
    c1 = ease(seg(t, 0.8, 1.3))
    if c1 > 0: chip(c, 540, 1120, "+47.000 personas · 68 países", c1, TEXT)
    k = ease(seg(t, 3.0, 3.5))
    if k > 0:
        c.grad("rrect", [150, 560, 930, 1080], hexrgb("#1B0A3C"), hexrgb("#0D0420"), 0.82 * k, r=36)
        thermometer(c, 330, 860, 0.9, k); c.text(330, 575, "+30°C", 44, alpha(HOT, k))
        b = ease(seg(t, 5.2, 5.7)); pulse = 1 + 0.04 * math.sin(t * 6)
        if b > 0:
            c.circle(700, 800, 150 * b * pulse, alpha(HOT2, 0.95))
            c.text(700, 770, "−14", 96, alpha(TEXT, b)); c.text(700, 850, "min de sueño", 34, alpha(TEXT, b))
    e = ease(seg(t, 7.4, 7.9))
    if e > 0:
        c.rrect([150, 560, 930, 1080], 36, alpha(hexrgb("#0D0420"), 0.9 * e))
        for j in range(2):
            person_icon(c, 360 + j * 150, 760, 2.2, MOON, e)
            c.line([(330 + j * 150, 840), (310 + j * 150, 880)], alpha(MOON, e), 8)   # cane hint
        c.text(760, 760, "×2", 150, alpha(HOT, e))
        c.text(540, 960, "en adultos mayores", 50, alpha(TEXT, e))

def s05(c, t, d):
    """What to do, over the real room with a ceiling fan: ideal ~18 °C."""
    title(c, "¿QUÉ HACER?", t)
    k = ease(seg(t, 0.9, 1.4)); lvl = lerp(0.85, 0.42, ease(seg(t, 1.0, 3.0)))
    if k > 0:
        c.rrect([300, 980, 780, 1300], 40, alpha(hexrgb("#000000"), 0.45 * k))
        thermometer(c, 420, 1120, lvl, k)
        c.text(640, 1110, f"{int(lerp(30, 18, ease(seg(t, 1.0, 3.0))))}°C", 96, alpha(COOL if lvl < 0.5 else TEXT, k))
        c.text(640, 1190, "ideal", 40, alpha(TEXT, 0.85 * k), "SemiBold")

def tip_row(c, y, icon, s, a, done):
    if a <= 0.01: return
    dy = (1 - a) * 30
    c.rrect([150 + 5, y - 58 + dy + 7, 930 + 5, y + 58 + dy + 7], 30, alpha(hexrgb("#000000"), 0.3 * a))
    c.grad("rrect", [150, y - 58 + dy, 930, y + 58 + dy], hexrgb("#2E1470"), hexrgb("#160838"), 0.92 * a, r=30)
    c.circle(225, y + dy, 38, alpha(GOOD if done > 0 else hexrgb("#4A3A80"), a))
    if done > 0: c.line([(207, y + dy), (220, y + 14 + dy), (245, y - 14 + dy)], alpha(DARK, done * a), 8)
    c.text(295, y + dy, s, 46, alpha(TEXT, a), "Bold", "lm")

def s06(c, t, d):
    """Four tips over the real shower clip, each checked when it is said."""
    title(c, "4 TRUCOS", t)
    tips = [("Cortinas cerradas de día", 0.0), ("Ropa de algodón", 1.6), ("Ventilador", 2.9), ("Ducha tibia 1–2 h antes", 4.0)]
    for i, (s, t0) in enumerate(tips):
        tip_row(c, 700 + i * 150, "", s, ease(seg(t, t0, t0 + 0.35)), ease(seg(t, t0 + 0.5, t0 + 0.9)))

def s07(c, t, d):
    b = ease(seg(t, 0, 0.5)); bounce = math.sin(seg(t, 0.4, 0.9) * math.pi) * 30
    out = 1 - seg(t, d - 0.5, d); k = b * out; x, y = 540, 900 - bounce - 14 * math.sin(t * 3)
    c.circle(x - 30, y - 70, 70, alpha(BASE, k))
    c.ellipse([x - 150, y + 10, x + 90, y + 200], alpha(BASE, k))
    c.circle(x + 130, y + 40, 62, alpha(SALT, k))
    c.rrect([x + 122, y + 5, x + 138, y + 75], 6, alpha(DARK, k)); c.rrect([x + 95, y + 32, x + 165, y + 48], 6, alpha(DARK, k))
    c.text(540, 1190, "SÍGUENOS", 96, alpha(TEXT, k))
    c.text(540, 1285, "para más datos saludables", 46, alpha(TEXT, 0.85 * k), "Regular")

SCENES = {"S00": s00, "S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06, "S07": s07}

# ---------- real footage (Mixkit Stock Video Free License, fetched by get_footage.sh) ----------
# scene -> (clip, start second in the clip, horizontal crop centre 0..1, darkening 0..1)
FOOTAGE = {"S00": ("3111.mp4", 2.0, 0.45, 0.5),
           "S01": ("51399.mp4", 2.0, 0.62, 0.3),
           "S05": ("4046.mp4", 0.5, 0.55, 0.3),
           "S06": ("42914.mp4", 6.0, 0.42, 0.55),
           "S07": ("51383.mp4", 6.0, 0.45, 0.2)}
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
