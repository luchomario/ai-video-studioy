#!/usr/bin/env python3
"""Render «¿Cuál es la película de Navidad favorita?» v02 — ke DATAZO style (same engine as the Harry Potter video).

Dark ke DATAZO look (chips, big Inter Black type, gold-framed sharp posters, stamps, gauges) plus a few new pieces
from v01: waving public-domain flags (Wikimedia Commons), cute code-drawn characters and speech bubbles.

  python3 render_motion.py --out renders/v02/master_v02.mp4 --audio voiceover/mezcla_v02.m4a --stills renders/v02/stills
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


def poster_card(c, name, x, y, h, a=1.0, scale=1.0, label=None, credit_size=24, show_credit=True):
    h = int(h)
    if a <= 0.01: return
    hh = int(h * scale); im = poster(name, hh); w = im.width / SS
    c.rrect([x - w / 2 - 10, y - hh / 2 - 10, x + w / 2 + 10, y + hh / 2 + 10], 24, alpha(INK, 0.6 * a))
    c.paste_rgba(im, x, y, a)
    c.rrect([x - w / 2 - 4, y - hh / 2 - 4, x + w / 2 + 4, y + hh / 2 + 4], 20, None, alpha(GOLD, 0.9 * a), 4)
    if label: chip(c, x, y - hh / 2 - 52, label, a, size=40)
    if show_credit: c.text(x, y + hh / 2 + 34, CREDIT[name], credit_size, alpha(GREY, a), "Medium")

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


CREDIT = {"poster-angelito.jpg": "póster oficial de 20th Century Fox", "poster-grinch.jpg": "póster oficial de Universal Pictures",
          "poster-jack.jpg": "póster oficial de Touchstone Pictures", "poster-love-actually.jpg": "póster oficial de Universal Pictures",
          "poster-duro-de-matar.jpg": "póster oficial de 20th Century Fox"}
SNOW = hexrgb("#DDEBFF")

def snow(c, gt, n=34):
    rnd = random.Random(5)
    for i in range(n):
        x0, sp, ph, r = rnd.uniform(20, 1060), rnd.uniform(30, 80), rnd.uniform(0, 6.28), rnd.uniform(2, 5)
        y = ((gt * sp + rnd.uniform(0, 1920)) % 1960) - 20
        c.circle(x0 + 22 * math.sin(gt * 0.8 + ph), y, r, alpha(SNOW, 0.25 + 0.2 * math.sin(gt * 2 + ph)))

# ---------- new elements: flags, cute characters, speech bubbles ----------
_flag = {}
def flag(c, name, x, y, w, a=1.0, t=0.0, wave=True):
    """Public-domain flag (Wikimedia Commons) with a soft wave, white border and shadow."""
    if a <= 0.01: return
    key = (name, int(w))
    if key not in _flag:
        im = Image.open(HERE / "assets/flags" / name).convert("RGB"); ww = int(w * SS); hh = int(im.height * ww / im.width)
        _flag[key] = im.resize((ww, hh), Image.LANCZOS)
    im = _flag[key]; hh = im.height / SS
    if wave:  # vertical sine shift per column strip
        arr = np.array(im); out = np.zeros((arr.shape[0] + 40 * SS, arr.shape[1], 3), np.uint8); m = np.zeros(out.shape[:2], np.uint8)
        for sx in range(0, arr.shape[1], 8 * SS):
            off = int((20 + 14 * math.sin(sx / (90 * SS) - t * 4)) * SS)
            sh = 0.88 + 0.12 * math.sin(sx / (90 * SS) - t * 4 + 1.2)
            out[off:off + arr.shape[0], sx:sx + 8 * SS] = (arr[:, sx:sx + 8 * SS] * sh).astype(np.uint8); m[off:off + arr.shape[0], sx:sx + 8 * SS] = 255
        lay = Image.fromarray(out); lay.putalpha(Image.fromarray(m)); hh += 40
    else: lay = im.convert("RGBA")
    c.rrect([x - w / 2 - 8 + 6, y - hh / 2 - 8 + 10, x + w / 2 + 8 + 6, y + hh / 2 + 8 + 10], 14, alpha(hexrgb("#000000"), 0.35 * a))
    c.paste_rgba(lay, x, y, a)

def bubble(c, x, y, s, a=1.0, size=36, tail=0):
    if a <= 0.01: return
    p = back(a); w = (c.text_w(s, size, "ExtraBold") + 48) * p; h = (size + 34) * p
    c.rrect([x - w / 2, y - h / 2, x + w / 2, y + h / 2], h / 2.3, alpha(TEXT, a))
    c.poly([(x - 14 * p + tail * 30, y + h / 2 - 2), (x + 14 * p + tail * 30, y + h / 2 - 2), (x + tail * 60 * p, y + h / 2 + 26 * p)], alpha(TEXT, a))
    if p > 0.6: c.text(x, y, s, size * p, alpha(INK, a), "ExtraBold")

def eyes(c, x, y, s, mood="happy", look=(0, 0)):
    for ex in (-1, 1):
        cx = x + ex * 26 * s
        c.circle(cx, y, 19 * s, TEXT); c.circle(cx + look[0] * 6 * s, y + 4 * s + look[1] * 6 * s, 9 * s, INK)
        c.circle(cx + look[0] * 6 * s + 3 * s, y + 1 * s, 3 * s, TEXT)
        if mood == "angry": c.line([(cx - 20 * s, y - 30 * s), (cx + 18 * s, y - 22 * s - ex * 8 * s)], INK, 6 * s)
    if mood in ("happy", "proud"): c.arc([x - 22 * s, y + 18 * s, x + 22 * s, y + 46 * s], 10, 170, INK, 5 * s)
    elif mood == "wow": c.circle(x, y + 38 * s, 12 * s, INK)
    else: c.arc([x - 20 * s, y + 32 * s, x + 20 * s, y + 54 * s], 200, 340, INK, 5 * s)

def ornament(c, x, y, s, col, mood="happy", a=1.0, t=0.0):
    if a <= 0.01: return
    y += math.sin(t * 3 + x) * 6 * s
    c.glow(x, y, 150 * s, col, 0.25 * a)
    c.circle(x, y, 92 * s, alpha(col, a)); c.circle(x - 34 * s, y - 40 * s, 20 * s, alpha(TEXT, 0.4 * a))
    c.rrect([x - 26 * s, y - 116 * s, x + 26 * s, y - 86 * s], 6 * s, alpha(GOLD, a))
    c.arc([x - 14 * s, y - 142 * s, x + 14 * s, y - 108 * s], 180, 360, alpha(GOLD, a), 4 * s)
    eyes(c, x, y - 4 * s, s, mood)

def gift(c, x, y, s, open_p=0.0):
    c.glow(x, y, 300 * s, GOLD, 0.35 * open_p)
    c.rrect([x - 110 * s, y - 70 * s, x + 110 * s, y + 110 * s], 16 * s, RED)
    c.rrect([x - 20 * s, y - 70 * s, x + 20 * s, y + 110 * s], 0, GOLD)
    lid = -open_p * 130 * s
    c.rrect([x - 124 * s, y - 112 * s + lid, x + 124 * s, y - 66 * s + lid], 12 * s, RED); c.rrect([x - 20 * s, y - 112 * s + lid, x + 20 * s, y - 66 * s + lid], 0, GOLD)
    eyes(c, x, y + 20 * s, s * 0.8, "wow")

def tree(c, x, y, s, a=1.0, mood="angry"):
    for w, yy in ((150, 0), (120, -80), (85, -150)):
        c.poly([(x - w * s, y + yy * s + 60 * s), (x, y + yy * s - 90 * s), (x + w * s, y + yy * s + 60 * s)], alpha(hexrgb("#2FA35A"), a))
    c.rrect([x - 24 * s, y + 60 * s, x + 24 * s, y + 110 * s], 4, alpha(hexrgb("#7A4E2B"), a))
    c.circle(x, y - 250 * s, 22 * s, alpha(GOLD, a)); c.glow(x, y - 250 * s, 80 * s, GOLD, 0.5 * a)
    eyes(c, x, y - 20 * s, s * 0.9, mood, (-1, 0))

def pumpkin(c, x, y, s, a=1.0, mood="angry"):
    for dx in (-60, 60, 0): c.d.ellipse([(x + dx * s - 90 * s) * SS, (y - 100 * s) * SS, (x + dx * s + 90 * s) * SS, (y + 90 * s) * SS], fill=alpha(hexrgb("#F28C28") if dx == 0 else hexrgb("#D9731A"), a))
    c.rrect([x - 12 * s, y - 140 * s, x + 12 * s, y - 92 * s], 6, alpha(hexrgb("#2FA35A"), a))
    eyes(c, x, y - 10 * s, s * 0.9, mood, (1, 0))

def tv(c, x, y, s, on=1.0, mood="happy"):
    c.line([(x - 40 * s, y - 150 * s), (x, y - 110 * s), (x + 50 * s, y - 165 * s)], GREY, 5 * s)
    c.rrect([x - 170 * s, y - 110 * s, x + 170 * s, y + 120 * s], 30 * s, CARD, GOLD, 5)
    c.rrect([x - 140 * s, y - 85 * s, x + 140 * s, y + 95 * s], 20 * s, lerpc(hexrgb("#0A0F20"), hexrgb("#6FC3FF"), on))
    c.glow(x, y, 260 * s, hexrgb("#6FC3FF"), 0.3 * on)
    eyes(c, x, y, s, mood)

def globe(c, x, y, s, t=0.0):
    c.glow(x, y, 260 * s, hexrgb("#3A8DDE"), 0.4)
    c.circle(x, y, 150 * s, hexrgb("#3A8DDE"))
    for dx, dy, r in ((-60, -60, 50), (50, -20, 60), (-20, 70, 45)):
        ox = math.sin(t) * 8 * s; c.d.ellipse([(x + dx * s - r * s + ox) * SS, (y + dy * s - r * 0.7 * s) * SS, (x + dx * s + r * s + ox) * SS, (y + dy * s + r * 0.7 * s) * SS], fill=hexrgb("#35D07F"))
    eyes(c, x, y - 10 * s, s, "wow")

def critic(c, x, y, s):
    c.circle(x, y, 120 * s, hexrgb("#F2D2A9")); c.d.ellipse([(x - 120 * s) * SS, (y - 150 * s) * SS, (x + 120 * s) * SS, (y - 60 * s) * SS], fill=INK)
    for ex in (-1, 1): c.circle(x + ex * 42 * s, y, 32 * s, None, INK, 5 * s)
    eyes(c, x, y, s * 0.7, "sad")

def gauge(c, val, t, t0, col, y=860, r=280, sub=None):
    p = ease_io(seg(t, t0, t0 + 0.9)); a = ease(seg(t, 0, 0.25))
    c.arc([540 - r, y - r, 540 + r, y + r], 0, 360, alpha(CARD, a), 54)
    if p > 0: c.arc([540 - r, y - r, 540 + r, y + r], -90, -90 + 360 * val / 100 * p, alpha(col, a), 54)
    c.glow(540, y, 240, col, 0.22 * p)
    c.text(540, y - 10, f"{int(round(val * p))} %", 170, alpha(TEXT, a), "Black")
    if sub: c.text(540, y + 120, sub, 34, alpha(GREY, a), "Medium")

def rank_scene(c, t, T, n, name, title, word, extra):
    p = ease(seg(t, k(T, word, 0.3) - 0.35, k(T, word, 0.3)))
    chip(c, 540, 300, f"PUESTO {n}", ease(seg(t, 0, 0.25)), GOLD if n == 1 else TEXT, 46)
    poster_card(c, name, 540, 830, 700, max(p, 0.0), lerp(0.9, 1.0, back(p)))
    big(c, 540, 1330, title, 84, t, k(T, word, 0.3) - 0.1, GOLD)
    if extra: chip(c, 540, 1460, extra, ease(seg(t, 0.6, 1.0)), size=36)

def mini_flag(c, name, t):
    flag(c, name, 540, 190, 120, ease(seg(t, 0, 0.3)), t)

# ---------- scenes ----------
def k(T, w, dflt=0.0): return T.get(w, dflt)

def n01(c, t, d, T):
    big(c, 540, 300, "¿CUÁL ES LA PELÍCULA", 70, t, -0.3, TEXT)
    big(c, 540, 400, "DE NAVIDAD", 110, t, -0.3, GOLD)
    big(c, 540, 1350, "FAVORITA?", 140, t, -0.3, TEXT)
    for i, (nm, x, ang) in enumerate((("poster-grinch.jpg", 270, 0), ("poster-love-actually.jpg", 810, 0), ("poster-angelito.jpg", 540, 0))):
        sc = 1.0 if i == 2 else 0.82; y = 860 + (0 if i == 2 else 40)
        poster_card(c, nm, x if i != 2 else 540, y, 560 * sc, 1.0, lerp(0.95, 1.0, ease(seg(t, 0, 0.6))), show_credit=False)
    c.text(540, 1200, "pósters oficiales de Universal Pictures y 20th Century Fox", 24, GREY, "Medium")

def n02(c, t, d, T):
    big(c, 540, 420, "LAS ENCUESTAS", 100, t, 0.0, TEXT); big(c, 540, 540, "RESPONDEN", 120, t, 0.15, GOLD)
    for i, (h, col) in enumerate(((0.9, GOLD), (0.6, GREEN), (0.35, RED))):
        p = ease_io(seg(t, 0.2 + i * 0.15, 1.0 + i * 0.15)); x = 330 + i * 210
        c.rrect([x - 70, 1250 - 560 * h * p, x + 70, 1250], 18, alpha(col, 1))
    c.rrect([180, 1250, 900, 1262], 6, GREY)
    chip(c, 540, 1400, "MÉXICO · CHILE · EL MUNDO", ease(seg(t, 0.5, 0.9)), size=38)

def n03(c, t, d, T):
    op = back(seg(t, 0.3, 0.8)); gift(c, 540, 1020, 1.6, op)
    stamp(c, 540, 430, "¡HAY SORPRESA!", 92, RED, ease(seg(t, 0.0, 0.25)), -6)

def n04(c, t, d, T):
    flag(c, "Flag_of_Mexico.png", 540, 760, 760, ease(seg(t, 0, 0.3)), t)
    big(c, 540, 1180, "MÉXICO", 170, t, 0.1, TEXT)
    chip(c, 540, 1360, "SEGÚN STATISTA", ease(seg(t, k(T, "statista,", 1.18) - 0.3, k(T, "statista,", 1.18))), GOLD, 44)

def n05(c, t, d, T):
    rank_scene(c, t, T, 1, "poster-angelito.jpg", "MI POBRE ANGELITO", "mi", "GANA POR LEJOS"); mini_flag(c, "Flag_of_Mexico.png", t)

def n06(c, t, d, T):
    mini_flag(c, "Flag_of_Mexico.png", t); chip(c, 540, 300, "MI POBRE ANGELITO", ease(seg(t, 0, 0.25)), GOLD, 44)
    gauge(c, 53, t, k(T, "cincuenta", 0.1) - 0.1, GOLD, sub="la eligen en México")
    big(c, 540, 1330, "1 DE CADA 2", 100, t, k(T, "ciento.", 1.1) - 0.3, TEXT)

def house(c, cx, cy, a, t):
    body = alpha(hexrgb("#151a2c"), a); roof = alpha(hexrgb("#0d1120"), a)
    c.poly([(cx - 300, cy - 60), (cx, cy - 300), (cx + 300, cy - 60)], roof)
    c.rrect([cx - 260, cy - 70, cx + 260, cy + 260], 6, body); c.rrect([cx + 140, cy - 300, cx + 200, cy - 160], 4, roof)
    c.rrect([cx - 50, cy + 110, cx + 50, cy + 260], 8, alpha(hexrgb("#2a1d12"), a))
    for wx in (cx - 150, cx + 150):
        c.rrect([wx - 60, cy - 10, wx + 60, cy + 90], 6, alpha(hexrgb("#e9b85a"), a)); c.glow(wx, cy + 40, 180, GOLD, 0.3 * a)
    for i in range(14):  # Christmas lights on the roof line
        x = cx - 290 + i * 44; y = cy - 60 - (290 - abs(x - cx)) * 240 / 300 + 10
        col = (RED, GREEN, GOLD)[i % 3]; on = 0.5 + 0.5 * math.sin(t * 6 + i)
        c.circle(x, y, 9, alpha(col, a)); c.glow(x, y, 30, col, 0.4 * on * a)

def n07(c, t, d, T):
    house(c, 540, 860, ease(seg(t, 0, 0.3)), t)
    chip(c, 540, 380, "KEVIN, SOLO EN CASA", ease(seg(t, 0, 0.3)), GOLD, 48)
    chip(c, 540, 1300, "LAS TRAMPAS", ease(seg(t, k(T, "trampas,", 1.4) - 0.3, k(T, "trampas,", 1.4))), RED, 44, border=RED)

def n08(c, t, d, T):
    big(c, 540, 420, "LOS LADRONES…", 90, t, 0.0, GREY)
    p = ease_io(seg(t, k(T, "treinta", 1.1) - 0.3, k(T, "después,", 2.1)))
    c.glow(540, 860, 400, GOLD, 0.25)
    big(c, 540, 860, str(int(round(lerp(1990, 2026, p)))), 250, t, 0.1, GOLD if p >= 1 else TEXT)
    chip(c, 540, 1120, "36 AÑOS DESPUÉS", ease(seg(t, k(T, "años", 1.6) - 0.2, k(T, "años", 1.6) + 0.2)), size=44)

def n09(c, t, d, T):
    poster_card(c, "poster-angelito.jpg", 540, 820, 700, 1.0)
    stamp(c, 540, 1300, "¡SIGUE INVICTA!", 84, GREEN, ease(seg(t, 0.1, 0.4)), -6)

def n10(c, t, d, T): rank_scene(c, t, T, 2, "poster-grinch.jpg", "EL GRINCH", "grinch,", "LA DE 2000, CON JIM CARREY"); mini_flag(c, "Flag_of_Mexico.png", t)
def n11(c, t, d, T):
    mini_flag(c, "Flag_of_Mexico.png", t); chip(c, 540, 300, "EL GRINCH", ease(seg(t, 0, 0.25)), GREEN, 44, border=GREEN)
    gauge(c, 47, t, k(T, "cuarenta", 0.2) - 0.1, GREEN, sub="en México")
def n12(c, t, d, T): rank_scene(c, t, T, 3, "poster-jack.jpg", "EL EXTRAÑO MUNDO DE JACK", "extraño", "ESTRENADA EN 1993"); mini_flag(c, "Flag_of_Mexico.png", t)
def n13(c, t, d, T):
    mini_flag(c, "Flag_of_Mexico.png", t); chip(c, 540, 300, "EL EXTRAÑO MUNDO DE JACK", ease(seg(t, 0, 0.25)), hexrgb("#B48CFF"), 40, border=hexrgb("#B48CFF"))
    gauge(c, 21, t, k(T, "veintiuno", 0.3) - 0.1, hexrgb("#B48CFF"), sub="en México")

def n14(c, t, d, T):
    big(c, 540, 380, "¿HALLOWEEN", 110, t, 0.0, hexrgb("#F28C28")); big(c, 540, 500, "O NAVIDAD?", 110, t, k(T, "navidad?", 1.16) - 0.3, GREEN)
    pumpkin(c, 280, 960, 1.2, ease(seg(t, 0.1, 0.4))); tree(c, 800, 980, 1.1, ease(seg(t, k(T, "navidad?", 1.16) - 0.3, k(T, "navidad?", 1.16))))
    q = back(seg(t, 0.4, 0.7)); c.circle(540, 940, 70 * q, RED, GOLD, 5); c.text(540, 940, "VS", 60 * q + 1, TEXT, "Black")

def n15(c, t, d, T):
    pumpkin(c, 280, 1000, 1.0); tree(c, 800, 1020, 0.95)
    for i, (x, y, s, tl) in enumerate(((290, 760, "¡HALLOWEEN!", 0), (790, 700, "¡NAVIDAD!", 0), (540, 560, "¡LAS DOS!", 0))):
        bubble(c, x, y, s, ease(seg(t, 0.2 + i * 0.45, 0.45 + i * 0.45)), 36, tl)
    big(c, 540, 1330, "SE DISCUTE CADA AÑO", 80, t, 0.0, GOLD)

def n16(c, t, d, T):
    flag(c, "Flag_of_Chile.png", 540, 760, 720, ease(seg(t, 0, 0.3)), t)
    big(c, 540, 1180, "CHILE", 190, t, 0.1, TEXT)
    chip(c, 540, 1360, "PASA LO MISMO", ease(seg(t, k(T, "mismo:", 1.03) - 0.3, k(T, "mismo:", 1.03))), GOLD, 44)

def n17(c, t, d, T):
    mini_flag(c, "Flag_of_Chile.png", t)
    big(c, 540, 760, "ENCUESTA", 100, t, 0.0, GREY); big(c, 540, 900, "CADEM", 200, t, k(T, "cadem", 0.7) - 0.1, TEXT)
    big(c, 540, 1100, "2024", 130, t, k(T, "veinticuatro,", 1.4) - 0.3, GOLD)

def n18(c, t, d, T):
    mini_flag(c, "Flag_of_Chile.png", t); chip(c, 540, 300, "MI POBRE ANGELITO", ease(seg(t, 0, 0.25)), GOLD, 44)
    gauge(c, 42, t, k(T, "cuarenta", 1.4) - 0.1, GOLD, sub="la favorita en Chile")
    poster_card(c, "poster-angelito.jpg", 540, 1290, 210, ease(seg(t, 0.2, 0.5)))

def n19(c, t, d, T):
    mini_flag(c, "Flag_of_Chile.png", t)
    tv(c, 540, 860, 1.6, ease(seg(t, 0.3, 0.7)))
    big(c, 540, 450, "NOCHEBUENA", 120, t, 0.0, GOLD); chip(c, 540, 1230, "24 DE DICIEMBRE DE 2026", ease(seg(t, 0.3, 0.7)), size=40)

def n20(c, t, d, T):
    mini_flag(c, "Flag_of_Chile.png", t)
    poster_card(c, "poster-angelito.jpg", 540, 800, 640, 1.0)
    stamp(c, 540, 1260, "LO MÁS VISTO DE LA TELE", 64, GOLD, ease(seg(t, k(T, "visto", 0.5) - 0.2, k(T, "visto", 0.5) + 0.1)), -5)
    chip(c, 540, 1440, "RATING · CANAL 13", ease(seg(t, 0.6, 1.0)), size=36)

def n21(c, t, d, T):
    globe(c, 540, 860, 1.5 * max(back(seg(t, 0.0, 0.5)), 0.01), t)
    big(c, 540, 420, "PERO EN EL MUNDO…", 90, t, 0.0, TEXT)
    bubble(c, 780, 610, "¡OTRA HISTORIA!", ease(seg(t, k(T, "cambia.", 1.42) - 0.3, k(T, "cambia.", 1.42))), 34, -1)

def n22(c, t, d, T):
    globe(c, 540, 820, 0.9, t)
    for i in range(10):
        ang = t * 1.4 + i * 0.628; x, y = 540 + math.cos(ang) * 300, 820 + math.sin(ang) * 230
        c.rrect([x - 24, y - 32, x + 24, y + 32], 6, alpha(PARCH, 0.95)); c.line([(x - 12, y - 8), (x + 12, y - 8)], GREY, 4); c.line([(x - 12, y + 8), (x + 8, y + 8)], GREY, 4)
    big(c, 540, 1230, "ENCUESTA GLOBAL", 96, t, 0.0, GOLD)

def n23(c, t, d, T):
    big(c, 540, 700, "DEUTSCHE", 150, t, 0.0, TEXT); big(c, 540, 860, "BANK", 150, t, 0.1, TEXT)
    chip(c, 540, 1050, "410 PERSONAS", ease(seg(t, 0.3, 0.6)), GOLD, 46)
    chip(c, 540, 1170, "9 AL 15 DE DICIEMBRE DE 2026", ease(seg(t, 0.5, 0.8)), size=36)
    chip(c, 540, 1340, "LA GANADORA FUE…", ease(seg(t, k(T, "ganadora", 1.08) - 0.2, k(T, "ganadora", 1.08) + 0.2)), size=40)

def n24(c, t, d, T):
    c.glow(540, 830, 480, GOLD, 0.35)
    chip(c, 540, 300, "PUESTO 1 · MUNDO", ease(seg(t, 0, 0.25)), GOLD, 46)
    poster_card(c, "poster-love-actually.jpg", 540, 830, 700, 1.0, lerp(0.88, 1.0, back(seg(t, 0.0, 0.4))))
    big(c, 540, 1330, "LOVE ACTUALLY", 100, t, 0.1, GOLD)

def n25(c, t, d, T):
    chip(c, 540, 300, "MI POBRE ANGELITO · MUNDO", ease(seg(t, 0, 0.25)), TEXT, 40)
    gauge(c, 14, t, k(T, "catorce", 1.1) - 0.1, RED, sub="encuesta de Deutsche Bank")
    stamp(c, 540, 1330, "SOLO 14 %", 90, RED, ease(seg(t, k(T, "ciento…", 1.9) - 0.2, k(T, "ciento…", 1.9) + 0.1)), -6)

def n26(c, t, d, T):
    a2 = ease(seg(t, k(T, "duro", 0.78) - 0.4, k(T, "duro", 0.78)))
    poster_card(c, "poster-angelito.jpg", 285, 860, 540, 1.0)
    poster_card(c, "poster-duro-de-matar.jpg", lerp(1300, 800, a2), 860, 540, a2)
    q = back(seg(t, k(T, "duro", 0.78) - 0.1, k(T, "duro", 0.78) + 0.25))
    if q > 0: c.glow(540, 860, 190, GOLD, 0.35 * q); c.circle(540, 860, 76 * q, GOLD, TEXT, 5); c.text(540, 856, "=", 110 * q + 1, INK, "Black")
    stamp(c, 540, 1350, "¡EMPATADAS!", 90, GOLD, ease(seg(t, 0.0, 0.25)), -5)

def n27(c, t, d, T):
    poster_card(c, "poster-duro-de-matar.jpg", 540, 820, 700, 1.0, lerp(0.92, 1.0, ease(seg(t, 0, 0.5))))
    big(c, 540, 1330, "¡LA DE BRUCE WILLIS!", 80, t, 0.0, GOLD)

def n28(c, t, d, T):
    big(c, 540, 400, "PARA LA CRÍTICA", 90, t, 0.0, TEXT); big(c, 540, 530, "ES PEOR", 140, t, k(T, "peor:", 1.32) - 0.3, RED)
    critic(c, 540, 930, 1.5)
    stamp(c, 540, 1300, "👎" if False else "NO LE GUSTÓ TANTO", 60, RED, ease(seg(t, 0.8, 1.1)), -5)

def n29(c, t, d, T):
    big(c, 540, 380, "RANKING", 120, t, 0.0, TEXT); chip(c, 540, 500, "BASADO EN ROTTEN TOMATOES", ease(seg(t, k(T, "rotten", 1.12) - 0.3, k(T, "rotten", 1.12))), GOLD, 40)
    for i in range(5):
        y = 680 + i * 130; p = ease(seg(t, 0.1 + i * 0.1, 0.35 + i * 0.1))
        c.rrect([160, y - 50 + (1 - p) * 30, 920, y + 50 + (1 - p) * 30], 26, alpha(CARD, p), alpha(GOLD, 0.6 * p), 3)
        c.text(230, y + (1 - p) * 30, str(i + 1), 56, alpha(GOLD, p), "Black"); c.rrect([300, y - 10, 300 + (520 - i * 40), y + 10], 10, alpha(GREY, 0.5 * p))

def n30(c, t, d, T):
    p = ease_io(seg(t, 0.1, d))
    for i in range(7):
        yy = 520 + i * 120 - p * 360
        if 380 < yy < 1300: c.rrect([180, yy - 48, 900, yy + 48], 24, alpha(CARD, 0.9), alpha(GREY, 0.4), 2); pass
    poster_card(c, "poster-angelito.jpg", 540, lerp(700, 1000, p), 360, 1.0)
    chip(c, 540, 300, "MI POBRE ANGELITO", ease(seg(t, 0, 0.25)), GOLD, 44)

def n31(c, t, d, T):
    p = ease_io(seg(t, k(T, "cincuenta", 0.08) - 0.1, k(T, "seis.", 0.8) + 0.1))
    big(c, 540, 560, "PUESTO", 110, t, 0.0, GREY)
    c.glow(540, 860, 360, RED, 0.3)
    c.text(540, 860, str(int(round(lerp(1, 56, p)))), 330, RED, "Black")
    chip(c, 540, 1160, "66 % DE LA CRÍTICA", ease(seg(t, 0.4, 0.8)), size=44)

def n32(c, t, d, T):
    big(c, 540, 400, "¿Y EN TU PAÍS", 110, t, 0.0, TEXT); big(c, 540, 520, "CUÁL GANA?", 120, t, k(T, "cuál", 0.72) - 0.3, GOLD)
    flag(c, "Flag_of_Mexico.png", 300, 860, 360, ease(seg(t, 0.1, 0.4)), t)
    flag(c, "Flag_of_Chile.png", 780, 860, 340, ease(seg(t, 0.25, 0.55)), t + 1)
    q = back(seg(t, 0.5, 0.9))
    if q > 0: c.rrect([540 - 170 * q, 1060, 540 + 170 * q, 1060 + 240 * q], 24, CARD, GOLD, 4); c.text(540, 1060 + 120 * q, "?", 160 * q + 1, GOLD, "Black")

def n33(c, t, d, T):
    p = back(seg(t, 0.0, 0.4)); cx, cy = 540, 760
    if p > 0:
        c.rrect([cx - 260 * p, cy - 170 * p, cx + 260 * p, cy + 130 * p], 60, alpha(TEXT, 1))
        c.poly([(cx - 120 * p, cy + 120 * p), (cx - 170 * p, cy + 220 * p), (cx - 40 * p, cy + 125 * p)], alpha(TEXT, 1))
        for i in range(3): c.circle(cx - 110 * p + i * 110 * p, cy - 20 * p, 28 * p, alpha(INK, 1 if (int(t * 4) % 3) >= i else 0.35))
    big(c, 540, 1100, "COMENTA", 140, t, 0.0, TEXT)
    big(c, 540, 1260, "Y SÍGUEME", 110, t, k(T, "sígueme", 1.34) - 0.1, GOLD)
    chip(c, 540, 1420, "@kedatazo4", ease(seg(t, k(T, "datos.", 2.46) - 0.4, k(T, "datos.", 2.46))), size=48)
    ornament(c, 880, 520, 0.55, RED, "happy", 1.0, t); ornament(c, 200, 560, 0.5, GREEN, "happy", 1.0, t)

_logo = None
def n34(c, t, d, T):
    global _logo
    if _logo is None:
        _logo = Image.open(HERE / "assets/brand/logo-kedatazo-cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1.0 + 0.04 * ease(seg(t, 0, d)); im = _logo
    if z > 1.001:
        cw, ch = im.width / z, im.height / z; x0, y0 = (im.width - cw) / 2, (im.height - ch) / 2
        im = im.transform(im.size, Image.AFFINE, (cw / im.width, 0, x0, 0, ch / im.height, y0), Image.BICUBIC)
    c.img.paste(im, (0, 0))

def lerpc(c1, c2, x): return tuple(int(lerp(c1[i], c2[i], clamp(x))) for i in range(3)) + (255,)

SCENES = {f"N{i:02d}": f for i, f in enumerate([n01, n02, n03, n04, n05, n06, n07, n08, n09, n10, n11, n12, n13, n14, n15, n16, n17,
                                                 n18, n19, n20, n21, n22, n23, n24, n25, n26, n27, n28, n29, n30, n31, n32, n33, n34], 1)}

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
    if sc["scene_id"] != "N34": snow(c, gt); sparkles(c, gt, 14)
    SCENES[sc["scene_id"]](c, t, sc["duration_seconds"], scene_times(sc))
    if sc["scene_id"] != "N34": captions(c, gt)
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
