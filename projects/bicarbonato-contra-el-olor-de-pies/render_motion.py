#!/usr/bin/env python3
"""Render the code-generated motion graphics for this project with Pillow + FFmpeg.

Reads scenes.json (timings and on-screen text) and writes a versioned MP4.

  python3 render_motion.py --out renders/v01/review_v01.mp4 --guide        # review copy with narration guide
  python3 render_motion.py --out renders/v01/master_v01.mp4 --audio voiceover/narracion.mp3  # clean master

Without --audio a silent AAC track is added so the file matches the delivery spec.
"""
import argparse, json, math, random, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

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
        self.d.text((x * SS, y * SS), s, font=font(size, weight), fill=fill, anchor=anchor)
    def text_w(self, s, size, weight="Bold"):
        return self.d.textlength(s, font=font(size, weight)) / SS
    def final(self):
        return self.img.reduce(SS)

def make_background():
    img = Image.new("RGB", (W * SS, H * SS))
    d = ImageDraw.Draw(img)
    for y in range(H * SS):
        k = y / (H * SS - 1)
        d.line([(0, y), (W * SS, y)], fill=tuple(int(lerp(BG1[i], BG2[i], k)) for i in range(3)))
    return img

# ---------- reusable shapes ----------
def title(c, s, t, y=400):
    """Animated title pill, safe area (y 300-500)."""
    a = ease(seg(t, 0.05, 0.45)); size = 68
    while c.text_w(s, size) > 900 and size > 40: size -= 2
    w = c.text_w(s, size) + 80; dy = (1 - a) * 40
    c.rrect([540 - w / 2, y - 62 + dy, 540 + w / 2, y + 62 + dy], 62, alpha(hexrgb("#000000"), 0.35 * a))
    c.text(540, y + dy, s, size, alpha(TEXT, a))

def molecule(c, x, y, col, r=26, a=1.0, wob=0.0):
    """Small 3-atom cluster used for acid/base/salt molecules."""
    for dx, dy, rr in ((0, 0, r), (r * 1.25, -r * 0.55 + wob, r * 0.72), (-r * 1.1, r * 0.6 - wob, r * 0.62)):
        c.circle(x + dx, y + dy, rr, alpha(col, a))
        c.circle(x + dx - rr * 0.3, y + dy - rr * 0.3, rr * 0.28, alpha(hexrgb("#FFFFFF"), 0.35 * a))

def bacterium_cluster(c, x, y, r, a=1.0, pulse=0.0):
    for dx, dy in ((0, 0), (1.7, 0.3), (0.8, 1.5), (-0.9, 1.3), (-1.6, -0.2), (0.6, -1.4)):
        rr = r * (1 + 0.08 * math.sin(pulse + dx * 3))
        c.circle(x + dx * r, y + dy * r, rr, alpha(BACT, a), outline=alpha(hexrgb("#5A189A"), a), width=3)

def droplet(c, x, y, r, col=SWEAT, a=1.0):
    c.poly([(x, y - r * 1.9), (x - r * 0.86, y - r * 0.45), (x + r * 0.86, y - r * 0.45)], alpha(col, a))
    c.circle(x, y, r, alpha(col, a))
    c.circle(x - r * 0.35, y - r * 0.3, r * 0.25, alpha(hexrgb("#FFFFFF"), 0.6 * a))

def skin_band(c, y0, a=1.0, scale=1.0):
    c.rrect([-40, y0, W + 40, H + 40], 80, alpha(SKIN, a))
    for i in range(9):  # skin texture lines
        yy = y0 + 70 + i * 55 * scale
        if yy > H: break
        c.arc([-200 + (i % 3) * 120, yy - 40, W + 200, yy + 40], 200, 340, alpha(hexrgb("#F08A5D"), 0.55 * a), 4)

def foot(c, x, y, s, a=1.0):
    col = alpha(SKIN, a)
    c.ellipse([x - 135 * s, y - 330 * s, x + 125 * s, y - 20 * s], col)             # ball
    c.ellipse([x - 120 * s, y - 210 * s, x + 80 * s, y + 130 * s], col)              # arch
    c.ellipse([x - 105 * s, y - 40 * s, x + 75 * s, y + 230 * s], col)               # heel
    for dx, dy, rr in ((-85, -380, 52), (-10, -392, 38), (48, -378, 33), (95, -352, 29), (132, -316, 25)):
        c.circle(x + dx * s, y + dy * s, rr * s, col)
        c.circle(x + dx * s, y + (dy - rr * 0.35) * s, rr * 0.45 * s, alpha(hexrgb("#F6D5C2"), a))  # nails

def basin(c, cx, cy, w, h, level=0.55, a=1.0, t=0.0):
    c.ellipse([cx - w / 2, cy - h * 0.18, cx + w / 2, cy + h * 0.18], alpha(hexrgb("#D9E2E6"), a))
    c.rrect([cx - w / 2, cy, cx + w / 2, cy + h], 60, alpha(hexrgb("#D9E2E6"), a))
    wy = cy + h * (1 - level)
    pts = [(cx - w / 2 + 18 + i * (w - 36) / 30, wy + 6 * math.sin(i * 0.7 + t * 4)) for i in range(31)]
    c.poly(pts + [(cx + w / 2 - 18, cy + h - 18), (cx - w / 2 + 18, cy + h - 18)], alpha(WATER, a))

# ---------- scenes (t = local seconds, d = duration) ----------
def s01(c, t, d):
    basin(c, 540, 1000, 640, 330, t=t)
    sy = lerp(560, 820, ease(seg(t, 0, 0.45))); tilt = ease(seg(t, 0.35, 0.7))
    c.line([(860, sy - 230), (680, sy - 10)], hexrgb("#E7ECEF"), 30)
    c.ellipse([520, sy - 45 + tilt * 20, 700, sy + 45 - tilt * 15], hexrgb("#E7ECEF"))
    if tilt < 1: c.ellipse([540, sy - 30, 680, sy + 25], alpha(hexrgb("#FFFFFF"), 1 - tilt))  # heap of powder
    rnd = random.Random(1)
    for i in range(60):  # powder falling and dissolving
        st = 0.4 + rnd.random() * 0.5; p = seg(t, st, st + 0.6)
        if p <= 0: continue
        x = 600 + rnd.uniform(-40, 40) + p * rnd.uniform(-90, 90); y = lerp(sy + 40, 1100, ease(p))
        c.circle(x, y, 7 + 10 * p, alpha(hexrgb("#FFFFFF"), (1 - p) * 0.8 + 0.1))
    title(c, "BICARBONATO", t)

def s02(c, t, d):
    foot(c, 540, 1180, 1.05)
    for i in range(3):  # odour waves
        p = (t * 0.6 + i / 3) % 1
        pts = [(400 + i * 140 + 22 * math.sin(k * 0.5 + t * 5 + i), lerp(820, 520, p) - k * 12) for k in range(14)]
        c.line(pts, alpha(hexrgb("#C6FF00"), math.sin(p * math.pi) * 0.9), 10)
    q = ease(seg(t, 1.0, 1.6)); c.text(830, 760, "?", int(60 + 90 * q), alpha(YELLOW, q))
    title(c, "¿POR QUÉ FUNCIONA?", t)

def s03(c, t, d):
    skin_band(c, 1180)
    droplet(c, 540, 1110 + 6 * math.sin(t * 3), 70 * ease(seg(t, 0, 0.5)) + 1)
    a = ease(seg(t, 0.8, 1.3))
    c.rrect([340, 720, 740, 830], 55, alpha(hexrgb("#000000"), 0.3 * a))
    c.text(540, 775, "olor: casi nulo", 44, alpha(TEXT, a), "SemiBold")
    title(c, "SUDOR ≈ SIN OLOR", t)

def s04(c, t, d):
    z = ease(seg(t, 0, 1.2)); skin_band(c, lerp(1180, 900, z), scale=1 + z)
    rnd = random.Random(4)
    for i in range(5):
        p = ease(seg(t, 0.6 + i * 0.25, 1.1 + i * 0.25))
        if p > 0: bacterium_cluster(c, 180 + i * 180, 1050 + rnd.uniform(-60, 140), 24 * p, 1, t * 3 + i)
    title(c, "BACTERIAS DE LA PIEL", t)

def s05(c, t, d):
    skin_band(c, 900, scale=2)
    rnd = random.Random(5)
    centers = [(180 + i * 180, 1050 + rnd.uniform(-60, 140)) for i in range(5)]
    rnd2 = random.Random(55)
    for cx, cy in centers:
        for k in range(3):
            st = 0.05 + rnd2.random() * 0.4; p = ease(seg(t, st, st + 0.7))
            sx, sy = cx + rnd2.uniform(-140, 140), cy - rnd2.uniform(150, 300)
            if p < 1: droplet(c, lerp(sx, cx, p), lerp(sy, cy, p), 18 * (1 - p) + 2, a=1 - p * 0.5)
        bacterium_cluster(c, cx, cy, 24 * (1 + 0.15 * ease(seg(t, 0.5, 1.2))), 1, t * 4 + cx)
    title(c, "SE ALIMENTAN DEL SUDOR", t)

def s06(c, t, d):
    skin_band(c, 900, scale=2)
    rnd = random.Random(5); centers = [(180 + i * 180, 1050 + rnd.uniform(-60, 140)) for i in range(5)]
    rnd2 = random.Random(6)
    for cx, cy in centers:
        for k in range(3):
            st = 0.2 + rnd2.random() * 1.8; p = seg(t, st, st + 1.6)
            if 0 < p < 1:
                molecule(c, cx + 40 * math.sin(p * 6 + k), lerp(cy - 40, 560, ease_io(p)), ACID, 16, 1 - max(0, p - 0.75) * 4)
        bacterium_cluster(c, cx, cy, 27.6, 1, t * 4 + cx)
    a = ease(seg(t, 0.9, 1.4))
    c.rrect([300, 640, 780, 740], 50, alpha(hexrgb("#000000"), 0.35 * a))
    c.text(540, 690, "el olor a \"pies\"", 44, alpha(ACID, a), "SemiBold")
    title(c, "ÁCIDO ISOVALÉRICO", t)

def s07(c, t, d):
    x0, x1, y = 110, 970, 1020
    for i in range(86):  # pH gradient bar
        k = i / 85
        stops = [(0, (255, 61, 104)), (0.35, (255, 214, 10)), (0.55, (6, 242, 160)), (1, (76, 201, 240))]  # vivid pH scale
        j = max(i for i, (pos, _) in enumerate(stops[:-1]) if k >= pos); (p0, c0), (p1, c1) = stops[j], stops[j + 1]
        col = tuple(int(lerp(c0[n], c1[n], (k - p0) / (p1 - p0))) for n in range(3)) + (255,)
        c.rrect([x0 + i * 10, y - 30, x0 + i * 10 + 12, y + 30], 4, col)
    for v, lab in ((0, "0"), (7, "7"), (14, "14")):
        c.text(x0 + (x1 - x0) * v / 14, y + 80, lab, 40, TEXT, "SemiBold")
    c.text(x0 + 40, y - 90, "ácido", 40, ACID, "SemiBold", "lm"); c.text(x1 - 40, y - 90, "básico", 40, BASE, "SemiBold", "rm")
    v = lerp(7, 8.3, ease(seg(t, 0.6, 1.8))); mx = x0 + (x1 - x0) * v / 14
    c.poly([(mx, y - 40), (mx - 26, y - 90), (mx + 26, y - 90)], TEXT)
    by = 760 + 14 * math.sin(t * 2.2); c.circle(540, by, 110 + 6 * math.sin(t * 3.1), alpha(BASE, ease(seg(t, 0, 0.5))))
    c.circle(mx, y - 112, 10 + 6 * (0.5 + 0.5 * math.sin(t * 6)), alpha(TEXT, 0.7 * ease(seg(t, 1.8, 2.1))))
    c.text(540, by, "NaHCO₃", 46, alpha(DARK, ease(seg(t, 0, 0.5))))
    title(c, "BASE SUAVE · pH ≈ 8", t)

def s08(c, t, d):
    m = ease_io(seg(t, 0.2, 1.5)); flash = seg(t, 1.5, 1.9)
    if t < 1.6:
        molecule(c, lerp(220, 470, m), 980, ACID, 46); molecule(c, lerp(860, 610, m), 980, BASE, 46)
        c.text(lerp(220, 470, m), 1120, "ácido", 40, alpha(ACID, 1 - m), "SemiBold")
        c.text(lerp(860, 610, m), 1120, "bicarbonato", 40, alpha(BASE, 1 - m), "SemiBold")
    if 0 < flash < 1: c.circle(540, 980, 60 + 240 * flash, alpha(hexrgb("#FFFFFF"), 0.6 * (1 - flash)))
    if t >= 1.6:
        a = ease(seg(t, 1.6, 2.1)); molecule(c, 540 + 18 * math.sin(t * 2.5), 980 + 12 * math.sin(t * 3.3), SALT, 54, a, 6 * math.sin(t * 4))
        c.text(540, 1130, "sal (isovalerato de sodio)", 40, alpha(SALT, a), "SemiBold")
        rnd = random.Random(8)
        for i in range(10):  # CO2 bubbles
            st = 1.7 + rnd.random() * 1.2; p = seg(t, st, st + 1.2)
            if 0 < p < 1: c.circle(540 + rnd.uniform(-160, 160), lerp(930, 640, p), 10 + 8 * rnd.random(), alpha(hexrgb("#FFFFFF"), 0.5 * (1 - p)), alpha(hexrgb("#FFFFFF"), 0.8 * (1 - p)), 3)
        c.text(540, 1230, "+ agua + CO₂ (burbujas)", 36, alpha(TEXT, a * 0.8), "Regular")
    title(c, "ÁCIDO + BICARBONATO → SAL", t)

def water_box(c, t, top=880, bottom=1360):
    pts = [(80 + i * 920 / 40, top + 10 * math.sin(i * 0.6 + t * 3)) for i in range(41)]
    c.poly(pts + [(1000, bottom), (80, bottom)], alpha(WATER, 0.9))

def salts_in_water(c, t, top=880, n=7, bob=1.0):
    rnd = random.Random(9)
    for i in range(n):
        x = 160 + i * 125; y = top + 120 + rnd.uniform(0, 260) + 12 * math.sin(t * 2 + i) * bob
        molecule(c, x, y, SALT, 22, 1, 4 * math.sin(t * 3 + i))

def s09(c, t, d):
    water_box(c, t); salts_in_water(c, t)
    a = ease(seg(t, 0.8, 1.3))
    c.line([(540, 840), (540, 620)], alpha(TEXT, a), 12); c.poly([(540, 590), (505, 640), (575, 640)], alpha(TEXT, a))
    c.line([(470, 650), (610, 790)], alpha(ACID, a), 14); c.line([(610, 650), (470, 790)], alpha(ACID, a), 14)
    title(c, "LA SAL SE QUEDA EN EL AGUA", t)

def s10(c, t, d):
    water_box(c, t, 1000, 1400); salts_in_water(c, t, 1000)
    # stylised nose (profile)
    c.poly([(540, 520), (470, 720), (610, 720)], SKIN)
    c.ellipse([440, 680, 640, 790], SKIN)
    c.ellipse([478, 730, 528, 765], hexrgb("#7A4A35")); c.ellipse([552, 730, 602, 765], hexrgb("#7A4A35"))
    rnd = random.Random(10)
    for i in range(6):  # molecules try to rise but fall back
        p = (t * 0.7 + i / 6) % 1; h = math.sin(p * math.pi) * 170
        molecule(c, 170 + i * 150, 1000 - h, SALT, 16, 0.9)
    a = ease(seg(t, 1.4, 1.9))
    c.circle(800, 680, 70, alpha(SALT, a)); c.line([(765, 682), (792, 710), (840, 650)], alpha(DARK, a), 14)
    title(c, "SIN VAPOR, SIN OLOR", t)

def step_card(c, y, num, line1, line2, a, icon):
    if a <= 0: return
    dx = (1 - a) * 80
    c.rrect([110 + dx, y - 110, 970 + dx, y + 110], 40, alpha(hexrgb("#FFFFFF"), 0.10 * a), alpha(TEXT, 0.25 * a), 3)
    c.circle(210 + dx, y, 62, alpha(BASE, a)); c.text(210 + dx, y, num, 56, alpha(DARK, a))
    c.text(310 + dx, y - 28, line1, 52, alpha(TEXT, a), "Bold", "lm"); c.text(310 + dx, y + 34, line2, 38, alpha(TEXT, 0.8 * a), "Regular", "lm")
    icon(c, 880 + dx, y, a)

def icon_spoon(c, x, y, a):
    c.ellipse([x - 40, y - 30, x + 20, y + 10], alpha(TEXT, a)); c.line([(x + 10, y - 5), (x + 55, y + 40)], alpha(TEXT, a), 10)

def icon_timer(c, x, y, a, t=0):
    c.circle(x, y, 46, None, alpha(TEXT, a), 6)
    c.arc([x - 46, y - 46, x + 46, y + 46], -90, -90 + 360 * clamp(t), alpha(SALT, a), 10)

def icon_towel(c, x, y, a):
    c.rrect([x - 45, y - 40, x + 45, y + 40], 14, alpha(TEXT, a))
    for k in range(3): c.line([(x - 45, y - 20 + k * 20), (x + 45, y - 20 + k * 20)], alpha(BASE, a), 5)

def s11(c, t, d):
    step_card(c, 740, "1", "1 cda · 1 L", "agua tibia", ease(seg(t, 0.0, 0.4)), icon_spoon)
    step_card(c, 1000, "2", "15 min", "en remojo", ease(seg(t, 1.6, 2.0)), lambda c, x, y, a: icon_timer(c, x, y, a, seg(t, 2.0, 3.2)))
    step_card(c, 1260, "3", "Sécate bien", "también entre los dedos", ease(seg(t, 3.2, 3.6)),
              lambda c, x, y, a: icon_towel(c, x + 10 * math.sin(t * 7), y, a))
    hl = seg(t, 3.6, d)  # highlight sweeps over the finished checklist
    if hl > 0: c.rrect([110, 1150, 970, 1370], 40, None, alpha(SALT, 0.9 * math.sin(hl * math.pi)), 6)
    title(c, "REMOJO DE PIES", t)

def s12(c, t, d):
    a = ease(seg(t, 0, 0.5)); pr = 85 + 8 * math.sin(t * 4)
    c.circle(540, 790, pr + 30 + 25 * ((t * 0.8) % 1), None, alpha(YELLOW, 0.5 * (1 - (t * 0.8) % 1) * a), 4)
    c.rrect([110, 640, 970, 1260], 50, alpha(hexrgb("#FFFFFF"), 0.08 * a), alpha(YELLOW, a), 5)
    c.circle(540, 790, pr, alpha(YELLOW, a))
    c.rrect([522, 735, 558, 845], 8, alpha(DARK, a)); c.rrect([485, 772, 595, 808], 8, alpha(DARK, a))
    c.text(540, 980, "¿Heridas o diabetes?", 58, alpha(TEXT, a))
    c.text(540, 1080, "Consulta antes", 46, alpha(TEXT, 0.9 * a), "Regular")
    c.text(540, 1145, "a un médico", 46, alpha(TEXT, 0.9 * a), "Regular")
    title(c, "PRECAUCIÓN", t)

def s00(c, t, d):
    """Channel intro card."""
    a = ease(seg(t, 0, 0.35)); ring = ease(seg(t, 0, 0.9)); grow = 1 + 0.04 * seg(t, 0, d)
    c.arc([540 - 230 * grow, 800 - 230 * grow, 540 + 230 * grow, 800 + 230 * grow], -90, -90 + 360 * ring, alpha(SALT, a), 14)
    c.circle(540, 800, 150 * grow, alpha(BASE, a))
    c.poly([(540, 690), (470, 830), (610, 830)], alpha(hexrgb("#FFFFFF"), a))       # simple drop/leaf mark
    c.circle(540, 830, 70, alpha(hexrgb("#FFFFFF"), a))
    c.text(540, 1130, "KE SALUD", 104, alpha(TEXT, a))
    c.text(540, 1245, "HABLÉ", 104, alpha(SALT, a))

def s13(c, t, d):
    b = ease(seg(t, 0, 0.5)); bounce = math.sin(seg(t, 0.4, 0.9) * math.pi) * 30
    out = 1 - seg(t, d - 0.5, d); k = b * out; x, y = 540, 900 - bounce - 14 * math.sin(t * 3)
    c.circle(x - 30, y - 70, 70, alpha(BASE, k))                                     # follow icon: person + plus
    c.ellipse([x - 150, y + 10, x + 90, y + 200], alpha(BASE, k))
    c.circle(x + 130, y + 40, 62, alpha(SALT, k))
    c.rrect([x + 122, y + 5, x + 138, y + 75], 6, alpha(DARK, k)); c.rrect([x + 95, y + 32, x + 165, y + 48], 6, alpha(DARK, k))
    c.text(540, 1190, "SÍGUENOS", 96, alpha(TEXT, k))
    c.text(540, 1285, "para más datos saludables", 46, alpha(TEXT, 0.85 * k), "Regular")

SCENES = {"S00": s00, "S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06, "S07": s07,
          "S08": s08, "S09": s09, "S10": s10, "S11": s11, "S12": s12, "S13": s13}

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

def render_scene(bg, sc, t, with_guide, caps=None, gt=0.0):
    c = Canvas(bg); SCENES[sc["scene_id"]](c, t, sc["duration_seconds"])
    if with_guide: guide(c, sc["voiceover"])
    if caps: captions(c, caps, gt)  # same caption on both sides of a crossfade
    return c

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio"); ap.add_argument("--guide", action="store_true")
    ap.add_argument("--stills", help="also save a PNG per scene into this folder")
    ap.add_argument("--captions", help="SRT to burn in (needs voiceover/narracion_palabras.json for word highlight)")
    args = ap.parse_args()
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
