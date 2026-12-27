#!/usr/bin/env python3
"""Render «Harry Potter: la serie vs la película» — code motion graphics (Pillow + FFmpeg).

  python3 render_motion.py --out renders/v01/master_v01.mp4 --audio voiceover/mezcla_v01.m4a --stills renders/v01/stills

Reads scenes.json (timings) and voiceover/narracion_palabras.json (word times for sync and captions).
Posters are official images supplied by the user, shown sharp (never blurred) with their credit.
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

BG1, BG2 = hexrgb("#121a33"), hexrgb("#04050b")
GOLD, GOLD2, PARCH = hexrgb("#F2C14E"), hexrgb("#B8862B"), hexrgb("#F6E7C1")
GREEN, RED, TEXT, GREY = hexrgb("#35D07F"), hexrgb("#FF4D5E"), hexrgb("#FFFFFF"), hexrgb("#9AA3B8")
SPELL, INK, CARD = hexrgb("#5CFF8F"), hexrgb("#0A0F20"), hexrgb("#1A2444")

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
    base = base + (np.clip(1 - dist / 0.55, 0, 1) ** 2) * np.array([38, 30, 12], np.float32)  # warm candle-light spot
    base = base * (1 - 0.5 * np.clip((dist - 0.35) / 0.5, 0, 1) ** 1.5)
    rng = np.random.default_rng(3); grain = rng.normal(0, 3.5, (h // 2, w // 2, 1)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    return Image.fromarray(np.clip(base + grain, 0, 255).astype(np.uint8), "RGB")

# ---------- assets ----------
_img = {}
def poster(name, h):
    """Official poster resized (Lanczos, no blur) to height h, with rounded corners, at SS scale."""
    key = (name, h)
    if key not in _img:
        im = Image.open(HERE / "assets/image" / name).convert("RGB")
        hh = int(h * SS); ww = int(im.width * hh / im.height)
        im = im.resize((ww, hh), Image.LANCZOS)
        m = Image.new("L", (ww, hh), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, ww - 1, hh - 1], radius=18 * SS, fill=255)
        im = im.convert("RGBA"); im.putalpha(m); _img[key] = im
    return _img[key]

CREDIT = {"poster-serie.jpg": "póster oficial de HBO", "poster-pelicula.jpg": "póster oficial de Warner Bros. Pictures"}

def poster_card(c, name, x, y, h, a=1.0, scale=1.0, label=None, credit_size=24):
    if a <= 0.01: return
    hh = int(h * scale); im = poster(name, hh); w = im.width / SS
    c.rrect([x - w / 2 - 10, y - hh / 2 - 10, x + w / 2 + 10, y + hh / 2 + 10], 24, alpha(INK, 0.6 * a))
    c.paste_rgba(im, x, y, a)
    c.rrect([x - w / 2 - 4, y - hh / 2 - 4, x + w / 2 + 4, y + hh / 2 + 4], 20, None, alpha(GOLD, 0.9 * a), 4)
    if label: chip(c, x, y - hh / 2 - 52, label, a, size=40)
    c.text(x, y + hh / 2 + 34, CREDIT[name], credit_size, alpha(GREY, a), "Medium")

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

def badge(c, good, a=1.0):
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

# ---------- scenes (t = seconds into scene, d = duration, T = word -> scene-relative start) ----------
def k(T, w, dflt=0.0): return T.get(w, dflt)

def s01(c, t, d, T):
    big(c, 540, 330, "LA NUEVA SERIE", 84, t, -0.3, GOLD)  # already on screen at frame 0
    poster_card(c, "poster-serie.jpg", 540, 930, 760, 1.0, lerp(0.94, 1.0, ease(seg(t, 0.0, 0.5))))
    if t > k(T, "estrenó…", 1.9) - 0.1:
        stamp(c, 540, 1470, "YA SE ESTRENÓ", 64, GOLD, ease(seg(t, k(T, "estrenó…", 1.9) - 0.1, k(T, "estrenó…", 1.9) + 0.25)), -6)

def s02(c, t, d, T):
    a1 = ease(seg(t, 0, 0.3)); a2 = ease(seg(t, k(T, "película!", 0.9) - 0.4, k(T, "película!", 0.9)))
    poster_card(c, "poster-serie.jpg", lerp(540, 285, a1), 880, 560, 1.0, label="SERIE")
    poster_card(c, "poster-pelicula.jpg", lerp(1300, 800, a2), 880, 560, a2, label="PELÍCULA")
    if a2 > 0.3:
        v = back(seg(t, k(T, "película!", 0.9) - 0.1, k(T, "película!", 0.9) + 0.25))
        c.glow(540, 880, 190, GOLD, 0.35 * v); c.circle(540, 880, 78 * v, alpha(RED, 1), GOLD, 5); c.text(540, 880, "VS", 66 * v + 1, TEXT, "Black")
    big(c, 540, 1360, "LA COMPARÉ", 84, t, 0.2, TEXT)

def s03(c, t, d, T):
    big(c, 540, 760, "LA SERIE", 96, t, 0.0, TEXT)
    big(c, 540, 900, "EMPIEZA", 150, t, k(T, "empieza", 0.3) - 0.1, GOLD)
    big(c, 540, 1060, "DISTINTO", 150, t, k(T, "distinto:", 0.7) - 0.1, GOLD)
    u = ease(seg(t, k(T, "distinto:", 0.7) + 0.1, k(T, "distinto:", 0.7) + 0.6))
    if u > 0: c.line([(540 - 330 * u, 1160), (540 + 330 * u, 1160)], GOLD, 10)

def house(c, cx, cy, a):
    body = alpha(hexrgb("#151a2c"), a); roof = alpha(hexrgb("#0d1120"), a)
    c.poly([(cx - 300, cy - 60), (cx, cy - 300), (cx + 300, cy - 60)], roof)
    c.rrect([cx - 260, cy - 70, cx + 260, cy + 260], 6, body)
    c.rrect([cx + 140, cy - 300, cx + 200, cy - 160], 4, roof)  # chimney
    c.rrect([cx - 50, cy + 110, cx + 50, cy + 260], 8, alpha(hexrgb("#2a1d12"), a))  # door

def s04(c, t, d, T):
    a = ease(seg(t, 0, 0.3)); c.circle(820, 520, 70, alpha(PARCH, 0.9 * a)); c.circle(850, 500, 64, alpha(hexrgb("#121a33"), a))
    house(c, 540, 1000, a)
    win = [(400, 1010), (680, 1010)]
    fl = seg(t, k(T, "voldemort", 0.2), k(T, "voldemort", 0.2) + 0.25)
    pulse = fl * (0.7 + 0.3 * math.sin(t * 22))
    for wx, wy in win:
        c.rrect([wx - 60, wy - 60, wx + 60, wy + 60], 6, alpha(lerpc(hexrgb("#e9b85a"), SPELL, fl), a))
        c.line([(wx, wy - 60), (wx, wy + 60)], alpha(hexrgb("#151a2c"), a), 8); c.line([(wx - 60, wy), (wx + 60, wy)], alpha(hexrgb("#151a2c"), a), 8)
        c.glow(wx, wy, 230, SPELL, 0.45 * pulse)
    c.rrect([180, 1260, 900, 1272], 6, alpha(hexrgb("#0a0d18"), a))
    chip(c, 540, 360, "VOLDEMORT", ease(seg(t, k(T, "voldemort", 0.2) - 0.1, k(T, "voldemort", 0.2) + 0.3)), SPELL, 56, border=SPELL)
    chip(c, 540, 1360, "LA CASA DE LOS POTTER", ease(seg(t, k(T, "casa", 1.3) - 0.2, k(T, "casa", 1.3) + 0.2)), size=42)

def lerpc(c1, c2, x): return tuple(int(lerp(c1[i], c2[i], clamp(x))) for i in range(3)) + (255,)

def s05(c, t, d, T):
    p = ease_io(seg(t, 0.0, 1.5)); yr = int(round(lerp(1960, 1981, p)))
    c.glow(540, 900, 420, GOLD, 0.25)
    big(c, 540, 900, str(yr), 250, t, 0.0, GOLD if yr == 1981 else TEXT)
    chip(c, 540, 1130, "GODRIC'S HOLLOW · HALLOWEEN", ease(seg(t, 1.0, 1.4)), size=38)

def section(c, t, good, sub=None):
    p = back(seg(t, 0.0, 0.4)); col = GREEN if good else RED
    c.glow(540, 860, 400, col, 0.35 * p)
    c.circle(540, 860, 190 * p, alpha(col, 1)); c.circle(540, 860, 190 * p, None, TEXT, 6)
    (check if good else cross)(c, 540, 860, 2.4 * p, TEXT, seg(t, 0.25, 0.7))
    big(c, 540, 1180, "LO QUE HIZO", 80, t, 0.1, TEXT)
    big(c, 540, 1310, "BIEN" if good else "MAL", 170, t, 0.25, col)
    if sub: chip(c, 540, 1480, sub, ease(seg(t, 1.0, 1.4)), size=40)

def s06(c, t, d, T): section(c, t, True)

def s07(c, t, d, T):
    badge(c, True)
    for i in range(8):
        col, row = i % 4, i // 4; x = 210 + col * 220; y = 700 + row * 260
        p = back(seg(t, 0.05 + i * 0.09, 0.35 + i * 0.09))
        if p <= 0: continue
        c.rrect([x - 90 * p, y - 110 * p, x + 90 * p, y + 110 * p], 18, alpha(CARD, 1), alpha(GOLD, 0.9), 4)
        c.text(x, y - 30, "EP", 34 * p + 1, GREY, "Bold"); c.text(x, y + 30, str(i + 1), 90 * p + 1, GOLD, "Black")
    big(c, 540, 1160, "8 EPISODIOS", 120, t, k(T, "episodios", 0.3) - 0.1, TEXT)
    chip(c, 540, 1310, "PARA EL PRIMER LIBRO", ease(seg(t, k(T, "libro;", 1.4) - 0.2, k(T, "libro;", 1.4) + 0.2)), size=42)

def clock(c, cx, cy, r, p, a=1.0):
    c.circle(cx, cy, r, alpha(CARD, a), alpha(GOLD, a), 8)
    for i in range(12):
        ang = i / 12 * 2 * math.pi
        c.line([(cx + math.sin(ang) * r * 0.82, cy - math.cos(ang) * r * 0.82), (cx + math.sin(ang) * r * 0.92, cy - math.cos(ang) * r * 0.92)], alpha(GREY, a), 6)
    if p > 0: c.arc([cx - r * 0.7, cy - r * 0.7, cx + r * 0.7, cy + r * 0.7], -90, -90 + 360 * p, alpha(GOLD, 0.5 * a), int(r * 0.12))
    ang = p * 2 * math.pi * 2.5; c.line([(cx, cy), (cx + math.sin(ang) * r * 0.75, cy - math.cos(ang) * r * 0.75)], alpha(TEXT, a), 10)
    c.line([(cx, cy), (cx + math.sin(ang / 12) * r * 0.5, cy - math.cos(ang / 12) * r * 0.5)], alpha(TEXT, a), 14)
    c.circle(cx, cy, 14, alpha(GOLD, a))

def s08(c, t, d, T):
    badge(c, True)
    poster_card(c, "poster-pelicula.jpg", 300, 830, 520, ease(seg(t, 0, 0.3)), label="PELÍCULA")
    clock(c, 790, 780, 190, ease_io(seg(t, k(T, "dos", 1.0) - 0.3, k(T, "media.", 1.6))), ease(seg(t, 0.1, 0.4)))
    big(c, 790, 1060, "2 H 30", 110, t, k(T, "dos", 1.0) - 0.1, GOLD, maxw=440)
    big(c, 540, 1330, "VS 8 EPISODIOS", 76, t, k(T, "media.", 1.6) - 0.1, GREEN)

def s09(c, t, d, T):
    badge(c, True)
    sh = (t * 160) % 220
    cut = ease(seg(t, k(T, "cortó,", 1.2) - 0.1, k(T, "cortó,", 1.2) + 0.3))
    for half, sgn in ((0, -1), (1, 1)):
        off = sgn * 70 * cut
        x0, x1 = (0, 540) if half == 0 else (540, 1080)
        c.rrect([x0 + off - 20 if half == 0 else x0 + off, 760, x1 + off if half == 0 else x1 + off + 20, 1060], 0, alpha(hexrgb("#111111"), 1))
        for i in range(-1, 6):
            fx = x0 + i * 220 - sh + 110
            if x0 - 200 < fx < x1 + 20:
                c.rrect([fx + off - 80, 800, fx + off + 80, 1020], 10, alpha(hexrgb("#3a4466"), 1), alpha(GOLD2, 0.6), 3)
            for hy in (775, 1045):
                for j in range(4):
                    hx = fx + off - 90 + j * 55
                    if x0 <= hx <= x1: c.rrect([hx - 12, hy - 8, hx + 12, hy + 8], 3, alpha(hexrgb("#d9d9d9"), 0.9))
    if cut > 0: c.line([(540, 700), (540, 1120)], alpha(RED, cut), 10)
    big(c, 540, 1240, "ESCENAS QUE", 80, t, 0.0, TEXT)
    big(c, 540, 1350, "EL CINE CORTÓ", 96, t, k(T, "cine", 1.0) - 0.1, RED)
    chip(c, 540, 1480, "VUELVEN EN LA SERIE", ease(seg(t, 0.15, 0.5)), GREEN, 40, border=GREEN)

def s10(c, t, d, T):
    badge(c, True)
    a = ease(seg(t, 0, 0.3))
    c.poly([(140, 1060), (540, 820), (940, 1060)], alpha(hexrgb("#7a2e2e"), a))
    for i in range(6): c.line([(140 + i * 20, 1060 - i * 12), (940 - i * 20, 1060 - i * 12)], alpha(hexrgb("#5e2222"), a), 3)
    c.rrect([180, 1060, 900, 1380], 6, alpha(hexrgb("#d8c7a3"), a))
    for wx in (300, 540, 780): c.rrect([wx - 60, 1130, wx + 60, 1250], 6, alpha(hexrgb("#6f86a8"), a))
    p = back(seg(t, k(T, "apareciendo", 0.5) - 0.1, k(T, "apareciendo", 0.5) + 0.3))
    if p > 0:  # small silhouette that "appears" on the roof with a pop
        cx, cy = 540, 760; c.glow(cx, cy, 160, GOLD, 0.5 * p)
        c.circle(cx, cy - 62 * p, 28 * p, alpha(INK, 1)); c.rrect([cx - 32 * p, cy - 30 * p, cx + 32 * p, cy + 55 * p], 16, alpha(INK, 1))
        c.circle(cx + 10 * p, cy - 66 * p, 9 * p, None, alpha(PARCH, 1), 3)
    chip(c, 540, 560, "¡HARRY EN EL TECHO!", ease(seg(t, k(T, "techo", 1.5) - 0.2, k(T, "techo", 1.5) + 0.2)), GOLD, 48)
    chip(c, 540, 1480, "ESCENA DEL LIBRO", ease(seg(t, k(T, "colegio.", 1.9) - 0.2, k(T, "colegio.", 1.9) + 0.2)), size=40)

def ghost(c, cx, cy, s, a, t):
    pts = [(cx - 150 * s, cy)]
    for i in range(41):
        ang = math.pi + i / 40 * math.pi; pts.append((cx + math.cos(ang) * 150 * s, cy + math.sin(ang) * 170 * s))
    for i in range(9):
        x = cx + 150 * s - i * 300 * s / 8; pts.append((x, cy + 200 * s + (24 * s if i % 2 else -10 * s) + 8 * math.sin(t * 6 + i)))
    c.glow(cx, cy, 300 * s, hexrgb("#bfe8ff"), 0.35 * a)
    c.poly(pts, alpha(hexrgb("#e9f6ff"), 0.92 * a))
    for ex in (-55, 55): c.circle(cx + ex * s, cy - 30 * s, 22 * s, alpha(INK, a))
    c.arc([cx - 60 * s, cy - 10 * s, cx + 60 * s, cy + 70 * s], 20, 160, alpha(INK, a), 10 * s)  # mischievous grin
    c.poly([(cx - 70 * s, cy - 150 * s), (cx, cy - 250 * s), (cx + 70 * s, cy - 150 * s)], alpha(RED, a))  # little hat

def s11(c, t, d, T):
    badge(c, True)
    p = back(seg(t, k(T, "peeves,", 0.9) - 0.4, k(T, "peeves,", 0.9)))
    ghost(c, 540 + 60 * math.sin(t * 2.2), 860 + 30 * math.sin(t * 3.1), 1.15 * max(p, 0.01), clamp(p * 1.3), t)
    big(c, 540, 1240, "PEEVES", 160, t, k(T, "peeves,", 0.9) - 0.1, GOLD)
    chip(c, 540, 1420, "¡POR FIN APARECE!", ease(seg(t, 0.0, 0.3)), size=42)

def reel(c, cx, cy, r, a, t):
    c.circle(cx, cy, r, alpha(hexrgb("#3a4466"), a), alpha(GREY, a), 6); c.circle(cx, cy, r * 0.2, alpha(INK, a))
    for i in range(5):
        ang = t * 1.5 + i / 5 * 2 * math.pi; c.circle(cx + math.cos(ang) * r * 0.58, cy + math.sin(ang) * r * 0.58, r * 0.2, alpha(INK, a))

def s12(c, t, d, T):
    badge(c, True)
    a = ease(seg(t, 0, 0.3)); reel(c, 540, 860, 260, a, t)
    ghost(c, 540, 860, 0.45, 0.6 * a, t)
    st = k(T, "eliminaron.", 1.6) - 0.15
    stamp(c, 540, 870, "ELIMINADO", 96, RED, ease(seg(t, st, st + 0.2)), -10)
    big(c, 540, 1240, "EL POLTERGEIST", 84, t, 0.05, TEXT)
    big(c, 540, 1350, "QUE EL CINE QUITÓ", 70, t, k(T, "películas", 1.1) - 0.2, GREY)

def s13(c, t, d, T):
    badge(c, True)
    big(c, 540, 560, "SNAPE", 150, t, 0.0, TEXT)
    chip(c, 540, 720, "EDAD DEL PERSONAJE", ease(seg(t, k(T, "edad", 1.1) - 0.2, k(T, "edad", 1.1) + 0.2)), size=38)
    a = ease(seg(t, 0.2, 0.5)); y = 1000
    c.rrect([140, y - 8, 940, y + 8], 8, alpha(GREY, 0.6 * a))
    c.text(140, y + 70, "MÁS JOVEN", 30, alpha(GREY, a), "Bold", "lm"); c.text(940, y + 70, "MAYOR", 30, alpha(GREY, a), "Bold", "rm")
    def mark(x, lab, col, aa, up=True):
        if aa <= 0.01: return
        c.circle(x, y, 26, alpha(col, aa), alpha(TEXT, aa), 4)
        chip(c, x, y - 110 if up else y + 150, lab, aa, col, 36, border=col)
    mark(330, "LIBRO", GOLD, ease(seg(t, 0.3, 0.6)))
    mark(820, "PELÍCULA", GREY, ease(seg(t, 0.6, 0.9)), up=False)
    sp = ease_io(seg(t, k(T, "cercana", 1.6) - 0.4, k(T, "cercana", 1.6) + 0.5))
    mark(lerp(820, 410, sp), "SERIE", GREEN, ease(seg(t, 0.9, 1.2)), up=sp < 0.6)
    big(c, 540, 1360, "MÁS CERCA DEL LIBRO", 76, t, k(T, "libro.", 2.4) - 0.3, GREEN)

def s14(c, t, d, T):
    badge(c, True)
    p = back(seg(t, 0.0, 0.4))
    c.rrect([140, 640, 940, 1220], 40, alpha(CARD, 1 * clamp(p)), alpha(GOLD, clamp(p)), 5)
    big(c, 540, 760, "EL NUEVO", 60, t, 0.05, GREY)
    big(c, 540, 900, "HAGRID", 170, t, k(T, "hagrid,", 0.4) - 0.1, GOLD)
    c.line([(260, 1010), (820, 1010)], alpha(GOLD2, ease(seg(t, 0.6, 0.9))), 4)
    big(c, 540, 1110, "NICK FROST", 100, t, k(T, "nick", 1.1) - 0.1, TEXT)

def s15(c, t, d, T):
    badge(c, True)
    big(c, 540, 700, "CONVENCIÓ", 130, t, 0.0, TEXT)
    big(c, 540, 840, "A CASI TODOS", 96, t, k(T, "casi", 0.9) - 0.1, GREEN)
    p = ease_io(seg(t, 0.2, 1.4)); a = ease(seg(t, 0.1, 0.3))
    c.rrect([160, 1040, 920, 1120], 40, alpha(CARD, a), alpha(GREY, 0.6 * a), 3)
    if p > 0: c.rrect([168, 1048, 168 + 744 * 0.9 * p, 1112], 34, alpha(GREEN, a))
    c.text(540, 1200, "reacciones a Hagrid en las críticas", 34, alpha(GREY, a), "Medium")

def s16(c, t, d, T): section(c, t, False, "SEGÚN VARIOS CRÍTICOS")

def s17(c, t, d, T):
    badge(c, False)
    big(c, 540, 600, "RITMO", 150, t, 0.0, TEXT)
    big(c, 540, 750, "LENTO", 150, t, k(T, "lento", 0.66) - 0.1, RED)
    a = ease(seg(t, 0.1, 0.3)); p = 0.12 + 0.18 * ease(seg(t, 0.2, d))  # progress bar that barely moves
    c.rrect([160, 930, 920, 990], 30, alpha(CARD, a), alpha(GREY, 0.6 * a), 3)
    c.rrect([166, 936, 166 + 748 * p, 984], 26, alpha(GOLD, a))
    c.text(540, 1040, "cargando episodio…", 32, alpha(GREY, a), "Medium")
    stamp(c, 540, 1260, "+ RELLENO", 110, RED, ease(seg(t, k(T, "relleno.", 1.46) - 0.15, k(T, "relleno.", 1.46) + 0.15)), 6)

def vault(c, cx, cy, r, ang, a):
    c.circle(cx, cy, r + 30, alpha(hexrgb("#2b2f3d"), a)); c.circle(cx, cy, r, alpha(hexrgb("#8a7340"), a), alpha(GOLD, a), 8)
    c.circle(cx, cy, r * 0.75, None, alpha(GOLD2, a), 6)
    for i in range(6):
        q = ang + i / 6 * 2 * math.pi
        c.line([(cx + math.cos(q) * r * 0.2, cy + math.sin(q) * r * 0.2), (cx + math.cos(q) * r * 0.7, cy + math.sin(q) * r * 0.7)], alpha(hexrgb("#4a3a1a"), a), 22)
    c.circle(cx, cy, r * 0.2, alpha(GOLD, a))

def s18(c, t, d, T):
    badge(c, False)
    vault(c, 540, 850, 260, t * 1.6, ease(seg(t, 0, 0.25)))
    big(c, 540, 1240, "GRINGOTTS", 130, t, k(T, "gringotts", 0.45) - 0.15, GOLD)
    chip(c, 540, 1390, "EL ROBO", ease(seg(t, 0.0, 0.3)), size=44)

def s19(c, t, d, T):
    badge(c, False)
    big(c, 540, 560, "SE ALARGA", 120, t, 0.0, TEXT)
    st = ease_io(seg(t, 0.1, 1.4)); a = ease(seg(t, 0, 0.25))
    x1 = lerp(620, 960, st)
    c.rrect([120, 860, x1, 960], 30, alpha(RED, 0.85 * a), alpha(TEXT, 0.6 * a), 3)
    c.text(140, 820, "SUBTRAMA", 30, alpha(GREY, a), "Bold", "lm")
    for i in range(int((x1 - 140) // 60)): c.line([(160 + i * 60, 880), (160 + i * 60, 940)], alpha(hexrgb("#ffffff"), 0.25 * a), 3)
    big(c, 540, 1160, "EPISODIO 2", 110, t, k(T, "segundo", 0.75) - 0.2, RED)

def s20(c, t, d, T):
    badge(c, False)
    big(c, 540, 560, "INDIEWIRE", 110, t, 0.0, TEXT)
    c.text(540, 670, "crítica de Ben Travers", 34, alpha(GREY, ease(seg(t, 0.3, 0.6))), "Medium")
    st = k(T, "d", 1.64) - 0.15; p = ease(seg(t, st, st + 0.25))
    if p > 0:
        c.glow(540, 1000, 330, RED, 0.35 * p)
        stamp(c, 540, 1000, " D+ ", 280, RED, p, -6)
    chip(c, 540, 1330, "NOTA", ease(seg(t, k(T, "nota", 1.16) - 0.2, k(T, "nota", 1.16) + 0.2)), size=44)

def s21(c, t, d, T):
    badge(c, False)
    a = ease(seg(t, 0, 0.3))
    c.rrect([110, 620, 970, 1260], 40, alpha(PARCH, a))
    c.text(200, 700, "“", 200, alpha(GOLD2, a), "Black", "lm")
    big(c, 540, 860, "MÁS LARGA,", 120, t, k(T, "«más", 0.73) - 0.1, INK, maxw=780)
    big(c, 540, 1010, "NO MÁS", 120, t, k(T, "no", 1.69) - 0.1, INK, maxw=780)
    big(c, 540, 1140, "NOVEDOSA", 120, t, k(T, "novedosa».", 2.05) - 0.1, RED, maxw=780)
    c.text(540, 1330, "— IndieWire", 40, alpha(GREY, ease(seg(t, 0.4, 0.7))), "Bold")

def book(c, cx, cy, s, a):
    c.poly([(cx, cy - 20 * s), (cx - 330 * s, cy - 80 * s), (cx - 330 * s, cy + 240 * s), (cx, cy + 300 * s)], alpha(PARCH, a))
    c.poly([(cx, cy - 20 * s), (cx + 330 * s, cy - 80 * s), (cx + 330 * s, cy + 240 * s), (cx, cy + 300 * s)], alpha(hexrgb("#e7d4a6"), a))
    for i in range(6):
        yy = cy + 10 * s + i * 40 * s
        c.line([(cx - 290 * s, yy - 40 * s + i * 0), (cx - 40 * s, yy)], alpha(hexrgb("#b9a57a"), a), 5)
        c.line([(cx + 40 * s, yy), (cx + 290 * s, yy - 40 * s)], alpha(hexrgb("#b9a57a"), a), 5)
    c.line([(cx, cy - 20 * s), (cx, cy + 300 * s)], alpha(GOLD2, a), 6)

def s22(c, t, d, T):
    badge(c, False)
    book(c, 540, 760, 1.0, ease(seg(t, 0, 0.3)))
    p = back(seg(t, k(T, "agrega", 0.14) - 0.05, k(T, "agrega", 0.14) + 0.3))
    if p > 0: c.circle(820, 640, 80 * p, alpha(RED, 1), TEXT, 5); c.text(820, 636, "+", 120 * p + 1, TEXT, "Black")
    big(c, 540, 1230, "ESCENAS NUEVAS", 96, t, k(T, "escenas", 0.5) - 0.1, TEXT)
    stamp(c, 540, 1390, "NO ESTÁN EN EL LIBRO", 64, RED, ease(seg(t, k(T, "libro,", 2.06) - 0.4, k(T, "libro,", 2.06) - 0.1)), -4)

def s23(c, t, d, T):
    badge(c, False)
    a = ease(seg(t, 0, 0.3)); y = 760
    c.rrect([220, y + 120, 260, 1180], 6, alpha(hexrgb("#2b2f3d"), a)); c.rrect([820, y + 120, 860, 1180], 6, alpha(hexrgb("#2b2f3d"), a))
    c.rrect([150, y - 130, 930, y + 130], 20, alpha(hexrgb("#8b1a1a"), a), alpha(GOLD, a), 6)
    c.text(540, y - 30, "ANDÉN", 110, alpha(TEXT, a), "Black"); c.text(540, y + 75, "9 ¾", 80, alpha(GOLD, a), "Black")
    c.rrect([120, 1180, 960, 1200], 6, alpha(hexrgb("#55607a"), a))
    big(c, 540, 1330, "LUCIUS MALFOY", 96, t, k(T, "lucius", 0.24) - 0.1, TEXT)
    chip(c, 540, 1470, "ESCENA AGREGADA", ease(seg(t, k(T, "andén.", 1.28) - 0.3, k(T, "andén.", 1.28))), RED, 40, border=RED)

def s24(c, t, d, T):
    big(c, 540, 720, "AUN ASÍ…", 150, t, 0.0, GOLD)
    big(c, 540, 960, "ROTTEN", 130, t, k(T, "rotten", 0.78) - 0.1, TEXT)
    big(c, 540, 1100, "TOMATOES", 130, t, k(T, "tomatoes", 1.1) - 0.1, TEXT)
    chip(c, 540, 1280, "CRÍTICA PROFESIONAL", ease(seg(t, 1.0, 1.4)), size=40)

def s25(c, t, d, T):
    p = ease_io(seg(t, 0.1, k(T, "ochenta", 1.28) + 0.2)); a = ease(seg(t, 0, 0.3)); cx, cy, r = 540, 880, 300
    c.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, alpha(CARD, a), 54)
    if p > 0: c.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * 0.83 * p, alpha(GREEN, a), 54)
    c.glow(cx, cy, 260, GREEN, 0.2 * p)
    c.text(cx, cy - 10, f"+{int(round(80 * p))} %", 160, alpha(TEXT, a), "Black")
    c.text(cx, cy + 120, "de reseñas positivas", 34, alpha(GREY, a), "Medium")
    big(c, 540, 1330, "APROBADA POR LA CRÍTICA", 70, t, k(T, "más", 0.76) - 0.1, GREEN)
    c.text(540, 1430, "Rotten Tomatoes · primeros 2 episodios", 30, alpha(GREY, ease(seg(t, 0.8, 1.2))), "Medium")

def s26(c, t, d, T):
    a1 = ease(seg(t, 0, 0.3)); ts, tp = k(T, "serie", 1.26), k(T, "película?", 1.98)
    hs = 1.0 + 0.08 * math.sin(math.pi * seg(t, ts - 0.1, ts + 0.5)); hp = 1.0 + 0.08 * math.sin(math.pi * seg(t, tp - 0.1, tp + 0.5))
    poster_card(c, "poster-serie.jpg", 285, 900, 540, a1, hs, label="SERIE")
    poster_card(c, "poster-pelicula.jpg", 800, 900, 540, a1, hp, label="PELÍCULA")
    q = back(seg(t, 0.1, 0.5)); c.circle(540, 900, 80 * q, alpha(GOLD, 1), TEXT, 5); c.text(540, 905, "?", 110 * q + 1, INK, "Black")
    big(c, 540, 380, "¿CON CUÁL", 110, t, 0.0, TEXT)
    big(c, 540, 1380, "TE QUEDAS?", 110, t, k(T, "quedas:", 0.62) - 0.1, GOLD)

def s27(c, t, d, T):
    p = back(seg(t, 0.0, 0.4)); cx, cy = 540, 760
    if p > 0:
        c.rrect([cx - 260 * p, cy - 170 * p, cx + 260 * p, cy + 130 * p], 60, alpha(TEXT, 1))
        c.poly([(cx - 120 * p, cy + 120 * p), (cx - 170 * p, cy + 220 * p), (cx - 40 * p, cy + 125 * p)], alpha(TEXT, 1))
        for i in range(3): c.circle(cx - 110 * p + i * 110 * p, cy - 20 * p, 28 * p, alpha(INK, 1 if (int(t * 4) % 3) >= i else 0.35))
    big(c, 540, 1100, "COMENTA", 140, t, 0.0, TEXT)
    big(c, 540, 1260, "Y SÍGUEME", 110, t, k(T, "sígueme", 0.76) - 0.1, GOLD)
    chip(c, 540, 1420, "@kedatazo", ease(seg(t, k(T, "datos.", 1.56) - 0.4, k(T, "datos.", 1.56))), size=48)

_logo = None
def s28(c, t, d, T):
    global _logo
    if _logo is None:
        _logo = Image.open(HERE / "assets/brand/logo-kedatazo-cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1.0 + 0.04 * ease(seg(t, 0, d)); im = _logo
    if z > 1.001:
        cw, ch = im.width / z, im.height / z; x0, y0 = (im.width - cw) / 2, (im.height - ch) / 2
        im = im.transform(im.size, Image.AFFINE, (cw / im.width, 0, x0, 0, ch / im.height, y0), Image.BICUBIC)
    c.img.paste(im, (0, 0))

SCENES = {f"S{i:02d}": f for i, f in enumerate([s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12, s13, s14,
                                                 s15, s16, s17, s18, s19, s20, s21, s22, s23, s24, s25, s26, s27, s28], 1)}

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
                col = GOLD if (on and gt < w["end"] + 0.12) else (TEXT if on else hexrgb("#D0D4DE"))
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
    if sc["scene_id"] != "S28": sparkles(c, gt)
    SCENES[sc["scene_id"]](c, t, sc["duration_seconds"], scene_times(sc))
    if sc["scene_id"] != "S28": captions(c, gt)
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
