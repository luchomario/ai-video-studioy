#!/usr/bin/env python3
"""Render «¿Cuál es la película de Navidad favorita? Lo que dicen las encuestas» (Pillow + FFmpeg).

Style: the user's «10 mezclas que sí limpian» video (pastel tiled wall, wooden counter, cream cards
with a label chip, number pill, cute characters with speech bubbles, circle wipes) mixed with
ke DATAZO (voice from frame 0, 1.5-3 s scenes, sharp official posters with credit, Bebas numbers,
logo full screen at «¡Ke datazo!»). All characters are drawn here in code; no logos are drawn.

  python3 render_motion.py --out renders/v01/master_v01.mp4 --audio voiceover/mezcla_v02.m4a --stills renders/v01/stills
"""
import argparse, json, math, random, re, subprocess, sys
from multiprocessing import Pool
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

HERE = Path(__file__).resolve().parent
W, H, FPS, SS = 1080, 1920, 30, 2
FD = HERE / "assets/fonts"

def hexrgb(h, a=255):
    h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

TEXT, INK, NAVY = hexrgb("#FFFFFF"), hexrgb("#2A2140"), hexrgb("#24305E")
CREAM, RED, YEL, TEAL = hexrgb("#FBF3E1"), hexrgb("#E8414F"), hexrgb("#FFD84D"), hexrgb("#2BB5A6")
GREEN, PURPLE, ORANGE, BLUE = hexrgb("#3DBE6A"), hexrgb("#8E5BD8"), hexrgb("#F28C28"), hexrgb("#3A8DDE")
GREY = hexrgb("#6B6478")
WALLS = {"pink": "#F4A6C1", "yellow": "#F5D77A", "blue": "#8EC9F0", "coral": "#F5A88A", "green": "#9EDC9A",
         "lilac": "#C3B4F0", "mint": "#8FE0CF", "red": "#F28B8B", "orange": "#F7B86B"}

_fonts = {}
def font(size, kind="Fredoka"):
    key = (int(size * SS), kind)
    if key not in _fonts:
        if kind == "Bebas": f = ImageFont.truetype(str(FD / "BebasNeue-Regular.ttf"), key[0])
        else:
            f = ImageFont.truetype(str(FD / "Fredoka.ttf"), key[0])
            try: f.set_variation_by_name("SemiBold" if kind == "FredokaSemi" else "Bold")
            except Exception: pass
        _fonts[key] = f
    return _fonts[key]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_io(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def back(x):
    x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def seg(t, a, b): return clamp((t - a) / (b - a)) if b > a else 1.0
def alpha(c, a): return (c[0], c[1], c[2], int(c[3] * clamp(a)))
def lerp(a, b, x): return a + (b - a) * x

class Canvas:
    def __init__(self, bg):
        self.img = bg.copy(); self.d = ImageDraw.Draw(self.img, "RGBA")
    def circle(self, x, y, r, fill=None, outline=None, width=0):
        self.d.ellipse([(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS], fill=fill, outline=outline, width=int(width * SS))
    def ellipse(self, box, fill=None, outline=None, width=0):
        self.d.ellipse([v * SS for v in box], fill=fill, outline=outline, width=int(width * SS))
    def rrect(self, box, r, fill=None, outline=None, width=0):
        b = [v * SS for v in box]
        if fill is not None: self.d.rounded_rectangle(b, radius=r * SS, fill=fill)
        if outline is not None and width: self.d.rounded_rectangle(b, radius=r * SS, outline=outline, width=int(width * SS))
    def poly(self, pts, fill, outline=None, width=0):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)
        if outline is not None and width: self.line(pts + [pts[0]], outline, width)
    def line(self, pts, fill, width):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=int(width * SS), joint="curve")
    def arc(self, box, start, end, fill, width):
        self.d.arc([v * SS for v in box], start, end, fill=fill, width=int(width * SS))
    def text_w(self, s, size, kind="Fredoka"):
        return self.d.textlength(s, font=font(size, kind)) / SS
    def text(self, x, y, s, size, fill=INK, kind="Fredoka", anchor="mm", stroke=0, stroke_fill=NAVY, maxw=None, shadow=0):
        if maxw:
            while self.text_w(s, size, kind) > maxw and size > 18: size -= 2
        a = fill[3] if len(fill) > 3 else 255
        if a <= 3: return
        f = font(size, kind)
        lay = None
        if a < 252:  # fade: draw on a layer and paste with scaled alpha
            l, t, r, b = self.d.textbbox((x * SS, y * SS), s, font=f, anchor=anchor, stroke_width=int(stroke * SS))
            pad = int((shadow + 4) * SS); l, t = int(l) - pad, int(t) - pad; w, h = int(r) - l + pad * 2, int(b) - t + pad * 2
            lay = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); ox, oy = x * SS - l, y * SS - t
        else: d = self.d; ox, oy = x * SS, y * SS
        if shadow: d.text((ox + shadow * SS, oy + shadow * SS * 1.2), s, font=f, anchor=anchor, fill=(0, 0, 0, 70), stroke_width=int(stroke * SS), stroke_fill=(0, 0, 0, 70))
        d.text((ox, oy), s, font=f, anchor=anchor, fill=fill[:3] + (255,), stroke_width=int(stroke * SS), stroke_fill=stroke_fill[:3] + (255,))
        if lay is not None:
            al = lay.split()[3].point(lambda v: int(v * a / 255)); lay.putalpha(al)
            self.img.paste(lay.convert("RGB"), (l, t), al)
    def glow(self, x, y, r, col, a=0.5):
        if a <= 0.01: return
        R = int(r * SS); n = 2 * R + 1
        g = np.linspace(-1, 1, n, dtype=np.float32); dd = np.sqrt(g[None, :] ** 2 + g[:, None] ** 2)
        m = (np.clip(1 - dd, 0, 1) ** 2 * 255 * clamp(a)).astype(np.uint8)
        self.img.paste(Image.new("RGB", (n, n), col[:3]), (int(x * SS) - R, int(y * SS) - R), Image.fromarray(m, "L"))
    def paste_rgba(self, im, x, y, a=1.0):
        al = im.split()[3]
        if a < 1: al = al.point(lambda v: int(v * clamp(a)))
        self.img.paste(im.convert("RGB"), (int(x * SS - im.width / 2), int(y * SS - im.height / 2)), al)
    def final(self):
        return self.img.reduce(SS)

# ---------- set: tiled wall + marble edge + wooden counter (like the cleaning video) ----------
COUNTER_Y = 1235
_bgs = {}
def background(name):
    if name in _bgs: return _bgs[name]
    base = np.array(hexrgb(WALLS[name])[:3], np.float32); h, w = H * SS, W * SS
    img = np.zeros((h, w, 3), np.float32); img[:] = base * 0.82  # grout
    tile = 135 * SS; gap = 7 * SS; rng = np.random.default_rng(len(name))
    yy, xx = np.mgrid[0:tile - gap, 0:tile - gap].astype(np.float32)
    shade = 1.0 + 0.10 * (1 - yy / (tile - gap)) - 0.06 * (xx / (tile - gap))  # glossy tile
    for ty in range(0, COUNTER_Y * SS, tile):
        for tx in range(-tile // 2 * 0, w, tile):
            v = rng.uniform(0.95, 1.04)
            y1, x1 = min(ty + tile - gap, COUNTER_Y * SS), min(tx + tile - gap, w)
            img[ty:y1, tx:x1] = (base * v)[None, None, :] * shade[: y1 - ty, : x1 - tx, None]
    # marble edge
    e0, e1 = (COUNTER_Y - 6) * SS, (COUNTER_Y + 26) * SS
    img[e0:e1] = np.array([236, 232, 226], np.float32)
    img[e1 - 6 * SS:e1] = np.array([200, 192, 182], np.float32)
    # wood planks
    wy = np.arange(e1, h)[:, None].astype(np.float32); wx = np.arange(w)[None, :].astype(np.float32)
    grain = np.sin(wy / (9 * SS) + np.sin(wx / (140 * SS)) * 2.2) * 0.5 + 0.5
    noise = rng.normal(0, 1, (h - e1, w)).astype(np.float32)
    wood = np.array([158, 96, 62], np.float32)[None, None, :] * (0.86 + 0.1 * grain[..., None] + 0.03 * noise[..., None])
    wood *= (1 - 0.25 * ((wy - e1) / (h - e1)))[..., None]  # darker towards the bottom
    for sx in range(0, w, 360 * SS): wood[:, sx:sx + 4 * SS] *= 0.7  # plank seams
    img[e1:] = wood
    gr = rng.normal(0, 3.0, (h // 2, w // 2, 1)).astype(np.float32); gr = np.repeat(np.repeat(gr, 2, 0), 2, 1)
    _bgs[name] = Image.fromarray(np.clip(img + gr, 0, 255).astype(np.uint8), "RGB")
    return _bgs[name]

# ---------- assets ----------
_img = {}
def poster(name, h):
    key = (name, int(h))
    if key not in _img:
        im = Image.open(HERE / "assets/image" / name).convert("RGB")
        hh = int(h * SS); ww = int(im.width * hh / im.height)
        im = im.resize((ww, hh), Image.LANCZOS)  # no blur, ever
        m = Image.new("L", (ww, hh), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, ww - 1, hh - 1], radius=16 * SS, fill=255)
        im = im.convert("RGBA"); im.putalpha(m); _img[key] = im
    return _img[key]

CREDIT = {"poster-angelito.jpg": "póster oficial de 20th Century Fox", "poster-grinch.jpg": "póster oficial de Universal Pictures",
          "poster-jack.jpg": "póster oficial de Touchstone Pictures", "poster-love-actually.jpg": "póster oficial de Universal Pictures",
          "poster-duro-de-matar.jpg": "póster oficial de 20th Century Fox"}

def poster_card(c, name, x, y, h, a=1.0, scale=1.0, rot=0.0, credit=True):
    if a <= 0.01: return
    hh = h * scale; im = poster(name, hh); w = im.width / SS
    c.rrect([x - w / 2 - 8 + 8, y - hh / 2 - 8 + 12, x + w / 2 + 8 + 8, y + hh / 2 + 8 + 12], 22, alpha(hexrgb("#000000"), 0.22 * a))
    c.rrect([x - w / 2 - 10, y - hh / 2 - 10, x + w / 2 + 10, y + hh / 2 + 10], 22, alpha(TEXT, a))
    c.paste_rgba(im, x, y, a)
    if credit: c.text(x, y + hh / 2 + 34, CREDIT[name], 24, alpha(NAVY, 0.85 * a), "FredokaSemi")

# ---------- UI pieces from the cleaning video ----------
def title(c, s, y, size, t, t0=0.0, col=TEXT, maxw=980):
    """White chunky title with a navy outline and soft shadow."""
    a = ease(seg(t, t0, t0 + 0.3)); sc = lerp(0.8, 1.0, back(seg(t, t0, t0 + 0.4)))
    if a <= 0.01: return
    c.text(540, y + (1 - a) * 20, s, size * sc, alpha(col, a), "Fredoka", stroke=size * 0.09, stroke_fill=NAVY, maxw=maxw, shadow=6)

def num_pill(c, n, y, t, t0=0.0, col=RED):
    p = back(seg(t, t0, t0 + 0.35))
    if p <= 0.01: return
    w, h = 130 * p, 76 * p
    c.rrect([540 - w / 2 + 4, y - h / 2 + 6, 540 + w / 2 + 4, y + h / 2 + 6], h / 2, alpha(hexrgb("#000000"), 0.2))
    c.rrect([540 - w / 2, y - h / 2, 540 + w / 2, y + h / 2], h / 2, col, TEXT, 4)
    c.text(540, y + 2, str(n), 56 * p + 1, TEXT, "Fredoka")

def bubble(c, x, y, s, a=1.0, size=34, tail=(0, 1)):
    if a <= 0.01: return
    p = back(seg(a, 0, 1)); w = (c.text_w(s, size) + 44) * p; h = (size + 30) * p
    c.rrect([x - w / 2 + 3, y - h / 2 + 5, x + w / 2 + 3, y + h / 2 + 5], h / 2.4, alpha(hexrgb("#000000"), 0.15 * a))
    c.rrect([x - w / 2, y - h / 2, x + w / 2, y + h / 2], h / 2.4, alpha(TEXT, a), alpha(NAVY, a), 3)
    tx, ty = tail
    if ty: c.poly([(x - 14 * p, y + h / 2 - 3), (x + 14 * p, y + h / 2 - 3), (x + tx * 24 * p, y + h / 2 + 26 * p)], alpha(TEXT, a))
    if p > 0.6: c.text(x, y + 1, s, size * p, alpha(INK, a), "Fredoka")

def counter_card(c, main, sub=None, label=None, t=0.0, t0=0.0, lab_col=TEAL, y=1400, main_size=52):
    """Cream card resting on the counter, with a coloured label chip on top and a yellow note pill below."""
    a = ease(seg(t, t0, t0 + 0.3)); dy = (1 - a) * 40
    if a <= 0.01: return
    lines = main.split("\n"); hh = 70 + 62 * len(lines)
    c.rrect([110 + 6, y - hh / 2 + dy + 10, 970 + 6, y + hh / 2 + dy + 10], 34, alpha(hexrgb("#000000"), 0.18 * a))
    c.rrect([110, y - hh / 2 + dy, 970, y + hh / 2 + dy], 34, alpha(CREAM, a), alpha(hexrgb("#E2D6BC"), a), 3)
    for i, ln in enumerate(lines):
        c.text(540, y - (len(lines) - 1) * 31 + i * 62 + dy, ln, main_size, alpha(NAVY, a), "Fredoka", maxw=820)
    if label:
        w = c.text_w(label, 32) + 50
        c.rrect([540 - w / 2, y - hh / 2 - 26 + dy, 540 + w / 2, y - hh / 2 + 26 + dy], 26, alpha(lab_col, a), alpha(TEXT, a), 3)
        c.text(540, y - hh / 2 + dy, label, 32, alpha(TEXT, a), "Fredoka")
    if sub:
        w = c.text_w(sub, 30, "FredokaSemi") + 50
        c.rrect([540 - w / 2, y + hh / 2 - 22 + dy, 540 + w / 2, y + hh / 2 + 28 + dy], 25, alpha(YEL, a), alpha(hexrgb("#E0B52B"), a), 2)
        c.text(540, y + hh / 2 + 3 + dy, sub, 30, alpha(NAVY, a), "FredokaSemi")

def sparkle(c, x, y, s, a):
    if a <= 0.01: return
    pts = []
    for i in range(8):
        r = 26 * s if i % 2 == 0 else 7 * s; ang = i * math.pi / 4 - math.pi / 2
        pts.append((x + math.cos(ang) * r, y + math.sin(ang) * r))
    c.poly(pts, alpha(TEXT, a))

def sparkles(c, t, seed=1):
    rnd = random.Random(seed)
    for i in range(6):
        x, y, ph = rnd.uniform(80, 1000), rnd.uniform(420, 1180), rnd.uniform(0, 6.28)
        sparkle(c, x, y, rnd.uniform(0.7, 1.3), 0.5 + 0.5 * math.sin(t * 4 + ph))

# ---------- characters (original, drawn in code) ----------
def eyes(c, x, y, s, mood="happy", look=(0, 0)):
    for ex in (-1, 1):
        cx = x + ex * 26 * s
        c.ellipse([cx - 17 * s, y - 21 * s, cx + 17 * s, y + 21 * s], TEXT, NAVY, 3 * s)
        c.circle(cx + look[0] * 6 * s, y + 4 * s + look[1] * 6 * s, 9 * s, NAVY)
        c.circle(cx + look[0] * 6 * s + 3 * s, y + 1 * s + look[1] * 6 * s, 3 * s, TEXT)
        if mood == "angry": c.line([(cx - 20 * s, y - 30 * s + ex * 0), (cx + 18 * s, y - 22 * s - ex * 8 * s)], NAVY, 6 * s)
    if mood in ("happy", "proud"):
        c.arc([x - 22 * s, y + 18 * s, x + 22 * s, y + 46 * s], 10, 170, NAVY, 5 * s)
        c.circle(x - 46 * s, y + 26 * s, 9 * s, alpha(hexrgb("#FF7A9A"), 0.6)); c.circle(x + 46 * s, y + 26 * s, 9 * s, alpha(hexrgb("#FF7A9A"), 0.6))
    elif mood == "wow": c.ellipse([x - 12 * s, y + 24 * s, x + 12 * s, y + 52 * s], NAVY)
    elif mood == "angry": c.arc([x - 20 * s, y + 30 * s, x + 20 * s, y + 52 * s], 200, 340, NAVY, 5 * s)
    elif mood == "sad": c.arc([x - 18 * s, y + 34 * s, x + 18 * s, y + 54 * s], 200, 340, NAVY, 5 * s)

def ornament(c, x, y, s, col, mood="happy", a=1.0, t=0.0):
    if a <= 0.01: return
    y += math.sin(t * 3 + x) * 6 * s
    c.circle(x + 6 * s, y + 10 * s, 92 * s, alpha(hexrgb("#000000"), 0.15 * a))
    c.circle(x, y, 92 * s, alpha(col, a), alpha(NAVY, a), 4 * s)
    c.ellipse([x - 62 * s, y - 70 * s, x - 18 * s, y - 40 * s], alpha(TEXT, 0.45 * a))
    c.rrect([x - 26 * s, y - 116 * s, x + 26 * s, y - 86 * s], 6 * s, alpha(hexrgb("#E7C15A"), a), alpha(NAVY, a), 3 * s)
    c.arc([x - 14 * s, y - 142 * s, x + 14 * s, y - 108 * s], 180, 360, alpha(NAVY, a), 4 * s)
    eyes(c, x, y - 4 * s, s, mood)

def gift(c, x, y, s, open_p=0.0, a=1.0, mood="wow"):
    c.rrect([x - 110 * s, y - 70 * s, x + 110 * s, y + 110 * s], 16 * s, alpha(RED, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 20 * s, y - 70 * s, x + 20 * s, y + 110 * s], 0, alpha(YEL, a))
    lid = -open_p * 120 * s
    c.rrect([x - 124 * s, y - 112 * s + lid, x + 124 * s, y - 66 * s + lid], 12 * s, alpha(RED, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 20 * s, y - 112 * s + lid, x + 20 * s, y - 66 * s + lid], 0, alpha(YEL, a))
    eyes(c, x - 50 * s, y + 20 * s, s * 0.75, mood);

def trophy(c, x, y, s, a=1.0):
    c.poly([(x - 110 * s, y - 140 * s), (x + 110 * s, y - 140 * s), (x + 80 * s, y + 10 * s), (x - 80 * s, y + 10 * s)], alpha(hexrgb("#F2C14E"), a), alpha(NAVY, a), 4 * s)
    for sx in (-1, 1): c.arc([x + sx * 110 * s - 50 * s, y - 120 * s, x + sx * 110 * s + 50 * s, y - 20 * s], 0, 360, alpha(hexrgb("#F2C14E"), a), 14 * s)
    c.rrect([x - 22 * s, y + 10 * s, x + 22 * s, y + 70 * s], 4, alpha(hexrgb("#D9A635"), a))
    c.rrect([x - 80 * s, y + 70 * s, x + 80 * s, y + 110 * s], 10 * s, alpha(hexrgb("#8A5A2B"), a), alpha(NAVY, a), 3 * s)
    eyes(c, x, y - 80 * s, s * 0.9, "proud")

def tree(c, x, y, s, a=1.0, mood="angry"):
    for i, (w, yy) in enumerate(((150, 0), (120, -80), (85, -150))):
        c.poly([(x - w * s, y + yy * s + 60 * s), (x, y + yy * s - 90 * s), (x + w * s, y + yy * s + 60 * s)], alpha(GREEN, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 24 * s, y + 60 * s, x + 24 * s, y + 110 * s], 4, alpha(hexrgb("#8A5A2B"), a))
    sparkle(c, x, y - 250 * s, 1.4 * s, a)
    eyes(c, x, y - 20 * s, s * 0.9, mood, (-1, 0))

def pumpkin(c, x, y, s, a=1.0, mood="angry"):
    for dx in (-60, 60, 0):
        c.ellipse([x + dx * s - 90 * s, y - 100 * s, x + dx * s + 90 * s, y + 90 * s], alpha(ORANGE, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 12 * s, y - 140 * s, x + 12 * s, y - 92 * s], 6, alpha(GREEN, a))
    eyes(c, x, y - 10 * s, s * 0.9, mood, (1, 0))

def tv(c, x, y, s, a=1.0, mood="happy", on=1.0):
    c.line([(x - 40 * s, y - 150 * s), (x, y - 110 * s), (x + 50 * s, y - 165 * s)], alpha(NAVY, a), 5 * s)
    c.rrect([x - 170 * s, y - 110 * s, x + 170 * s, y + 120 * s], 30 * s, alpha(hexrgb("#7C5BC9"), a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 140 * s, y - 85 * s, x + 140 * s, y + 95 * s], 20 * s, alpha(lerpc(hexrgb("#2A2F45"), hexrgb("#9FE4FF"), on), a))
    c.rrect([x - 110 * s, y + 120 * s, x - 80 * s, y + 160 * s], 4, alpha(NAVY, a)); c.rrect([x + 80 * s, y + 120 * s, x + 110 * s, y + 160 * s], 4, alpha(NAVY, a))
    eyes(c, x, y, s, mood)

def globe(c, x, y, s, a=1.0, t=0.0):
    c.circle(x, y, 150 * s, alpha(BLUE, a), alpha(NAVY, a), 5 * s)
    for dx, dy, r in ((-60, -60, 50), (50, -20, 60), (-20, 70, 45)):
        c.ellipse([x + dx * s - r * s + math.sin(t) * 8 * s, y + dy * s - r * 0.7 * s, x + dx * s + r * s + math.sin(t) * 8 * s, y + dy * s + r * 0.7 * s], alpha(GREEN, a))
    eyes(c, x, y - 10 * s, s, "wow")

def critic(c, x, y, s, a=1.0):
    c.circle(x, y, 120 * s, alpha(hexrgb("#F2D2A9"), a), alpha(NAVY, a), 4 * s)
    c.ellipse([x - 120 * s, y - 150 * s, x + 120 * s, y - 60 * s], alpha(NAVY, a))  # beret-ish hat
    c.circle(x, y - 158 * s, 14 * s, alpha(NAVY, a))
    for ex in (-1, 1): c.circle(x + ex * 42 * s, y, 32 * s, None, alpha(NAVY, a), 5 * s)
    c.line([(x - 10 * s, y), (x + 10 * s, y)], alpha(NAVY, a), 5 * s)
    eyes(c, x, y, s * 0.7, "sad")

def thumb(c, x, y, s, a=1.0, down=True):
    k = 1 if down else -1
    c.rrect([x - 50 * s, y - 40 * s, x + 50 * s, y + 50 * s], 20 * s, alpha(hexrgb("#F2D2A9"), a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 18 * s, y + k * 40 * s - (0 if down else 70 * s), x + 18 * s, y + k * 40 * s + (70 * s if down else 0)], 16 * s, alpha(hexrgb("#F2D2A9"), a), alpha(NAVY, a), 4 * s)

def clipboard(c, x, y, s, a=1.0, checks=3):
    c.rrect([x - 150 * s, y - 190 * s, x + 150 * s, y + 190 * s], 20 * s, alpha(hexrgb("#B77A45"), a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 125 * s, y - 160 * s, x + 125 * s, y + 170 * s], 10 * s, alpha(TEXT, a))
    c.rrect([x - 50 * s, y - 210 * s, x + 50 * s, y - 170 * s], 10 * s, alpha(hexrgb("#9AA0AC"), a), alpha(NAVY, a), 3 * s)
    for i in range(3):
        yy = y - 90 * s + i * 90 * s
        c.rrect([x - 100 * s, yy - 22 * s, x - 56 * s, yy + 22 * s], 6, None, alpha(NAVY, a), 4 * s)
        c.rrect([x - 36 * s, yy - 8 * s, x + 100 * s, yy + 8 * s], 6, alpha(hexrgb("#C9CED8"), a))
        if i < checks: c.line([(x - 96 * s, yy), (x - 80 * s, yy + 16 * s), (x - 50 * s, yy - 26 * s)], alpha(GREEN, a), 7 * s)

def ballot(c, x, y, s, a=1.0, t=0.0):
    c.rrect([x - 170 * s, y - 60 * s, x + 170 * s, y + 160 * s], 18 * s, alpha(BLUE, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 90 * s, y - 74 * s, x + 90 * s, y - 50 * s], 8 * s, alpha(NAVY, a))
    p = (t * 1.4) % 1.0; c.rrect([x - 50 * s, y - 200 * s + p * 140 * s, x + 50 * s, y - 120 * s + p * 140 * s], 6 * s, alpha(TEXT, a * (1 - p ** 3)), alpha(NAVY, a), 3 * s)
    eyes(c, x, y + 50 * s, s * 0.9, "happy")

def lerpc(c1, c2, x): return tuple(int(lerp(c1[i], c2[i], clamp(x))) for i in range(3)) + (255,)

def bar(c, pct, y, t, t0, col, a=1.0, x0=160, x1=920):
    p = ease_io(seg(t, t0, t0 + 0.8)); aa = ease(seg(t, t0 - 0.2, t0)) * a
    c.rrect([x0, y - 34, x1, y + 34], 34, alpha(TEXT, 0.95 * aa), alpha(NAVY, aa), 4)
    if p > 0.02: c.rrect([x0 + 8, y - 26, x0 + 8 + (x1 - x0 - 16) * pct / 100 * p, y + 26], 26, alpha(col, aa))
    return p

def big_pct(c, val, y, t, t0, col=TEXT, size=300):
    p = ease_io(seg(t, t0, t0 + 0.8)); a = ease(seg(t, t0 - 0.1, t0 + 0.15))
    if a <= 0.01: return
    s = f"{int(round(val * p))} %"
    c.text(540, y, s, size * lerp(0.85, 1.0, back(seg(t, t0, t0 + 0.4))), alpha(col, a), "Bebas", stroke=12, stroke_fill=NAVY, shadow=8)

# ---------- scenes ----------
def k(T, w, d=0.0): return T.get(w, d)

def n01(c, t, d, T):
    title(c, "¿CUÁL ES LA PELÍCULA", 330, 66, t, -0.3)
    title(c, "DE NAVIDAD", 425, 96, t, -0.3, YEL)
    title(c, "FAVORITA?", 545, 118, t, k(T, "favorita?", 1.36) - 0.3)
    for i, (x, col, md) in enumerate(((250, RED, "happy"), (540, GREEN, "wow"), (830, PURPLE, "happy"))):
        ornament(c, x, 900 + (i % 2) * 60, 1.05, col, md, 1.0, t)
    bubble(c, 540, 700, "¡La mía es la mejor!", ease(seg(t, 0.6, 0.9)))

def n02(c, t, d, T):
    title(c, "LAS ENCUESTAS", 360, 96, t, 0.0); title(c, "RESPONDEN", 470, 96, t, 0.15, YEL)
    ballot(c, 540, 920, 1.5, ease(seg(t, 0, 0.3)), t)
    counter_card(c, "Votó el público", "México · Chile · el mundo", "ENCUESTAS", t, 0.2)

def n03(c, t, d, T):
    title(c, "¡Y HAY SORPRESA!", 400, 100, t, 0.0, YEL)
    op = back(seg(t, 0.3, 0.8)); gift(c, 540, 960, 1.6, op, 1.0, "wow")
    if op > 0.3:
        for i in range(7): sparkle(c, 540 + math.cos(i) * 260 * op, 700 - math.sin(i * 1.3) * 120 * op, 1.4, ease(seg(t, 0.4, 0.6)))
    bubble(c, 760, 640, "¡¿Qué?!", ease(seg(t, 0.5, 0.8)))

def place(c, name, t, sub):
    title(c, name, 520, 170, t, 0.0, TEXT)
    num = name == "MÉXICO"
    c.text(540, 680, "1er país de la lista" if False else "", 30)
    counter_card(c, sub[0], sub[1], "ENCUESTA", t, 0.3, TEAL)

def n04(c, t, d, T):
    title(c, "EN", 380, 70, t, 0.0, YEL)
    title(c, "MÉXICO", 520, 190, t, 0.05)
    clipboard(c, 540, 900, 0.95, ease(seg(t, 0.4, 0.7)), int(clamp(t * 2)) * 3)
    counter_card(c, "Según Statista", "Promedio entre generaciones", "FUENTE", t, k(T, "statista,", 1.18) - 0.3, TEAL)

def rank(c, t, T, n, name, label, word):
    num_pill(c, n, 300, t, 0.0, RED if n == 1 else (BLUE if n == 2 else PURPLE))
    title(c, label, 400, 76, t, 0.05, TEXT, maxw=960)
    p = back(seg(t, k(T, word, 0.4) - 0.4, k(T, word, 0.4)))
    poster_card(c, name, 540, 800, 620, ease(seg(t, k(T, word, 0.4) - 0.4, k(T, word, 0.4) - 0.2)), lerp(0.85, 1.0, p))

def n05(c, t, d, T):
    rank(c, t, T, 1, "poster-angelito.jpg", "MI POBRE ANGELITO", "mi")
    bubble(c, 870, 560, "¡Ganamos!", ease(seg(t, 0.8, 1.1)), 32)
    counter_card(c, "Gana por lejos en México", "Según Statista", "PUESTO 1", t, 0.3, RED)

def pct_scene(c, t, T, val, col, label, word, name, extra=None):
    title(c, label, 330, 70, t, 0.0, TEXT, maxw=960)
    poster_card(c, name, 220, 760, 360, 1.0, credit=True)
    big_pct(c, val, 760, t, k(T, word, 0.1) - 0.1, col, 260) if False else None
    p = ease_io(seg(t, k(T, word, 0.1) - 0.1, k(T, word, 0.1) + 0.7)); a = ease(seg(t, 0, 0.2))
    c.text(700, 720, f"{int(round(val * p))}%", 250 * lerp(0.9, 1.0, back(seg(t, 0, 0.4))), alpha(TEXT, a), "Bebas", stroke=12, stroke_fill=NAVY, shadow=8)
    bar(c, val, 1100, t, k(T, word, 0.1) - 0.1, col)
    if extra: counter_card(c, extra[0], extra[1], extra[2], t, 0.3, col)

def n06(c, t, d, T): pct_scene(c, t, T, 53, RED, "MI POBRE ANGELITO", "cincuenta", "poster-angelito.jpg", ("53 de cada 100 la eligen", "Statista · México", "MÉXICO"))

def house(c, x, y, s, a=1.0):
    c.poly([(x - 170 * s, y - 40 * s), (x, y - 170 * s), (x + 170 * s, y - 40 * s)], alpha(RED, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 140 * s, y - 40 * s, x + 140 * s, y + 150 * s], 6, alpha(CREAM, a), alpha(NAVY, a), 4 * s)
    c.rrect([x - 30 * s, y + 50 * s, x + 30 * s, y + 150 * s], 6, alpha(hexrgb("#8A5A2B"), a))
    for wx in (-90, 90): c.rrect([x + wx * s - 32 * s, y + 0 * s, x + wx * s + 32 * s, y + 60 * s], 6, alpha(YEL, a), alpha(NAVY, a), 3 * s)

def n07(c, t, d, T):
    title(c, "SOLO EN CASA", 340, 100, t, 0.0)
    house(c, 540, 800, 1.6, ease(seg(t, 0, 0.3)))
    tp = ease(seg(t, k(T, "trampas,", 1.42) - 0.3, k(T, "trampas,", 1.42)))
    if tp > 0:  # toy-car trap and a paint can, cartoon style
        c.rrect([180, 1130, 320, 1190], 16, alpha(BLUE, tp), alpha(NAVY, tp), 3); c.circle(210, 1195, 18, alpha(NAVY, tp)); c.circle(290, 1195, 18, alpha(NAVY, tp))
        c.rrect([780, 1080, 900, 1200], 10, alpha(hexrgb("#C9CED8"), tp), alpha(NAVY, tp), 3); c.arc([780, 1020, 900, 1140], 200, 340, alpha(NAVY, tp), 5)
        bubble(c, 840, 990, "¡Cuidado!", tp, 30)
    counter_card(c, "Kevin, las trampas y los ladrones", None, "LA FAVORITA", t, 0.2, RED, main_size=46)

def n08(c, t, d, T):
    title(c, "LOS LADRONES…", 330, 84, t, 0.0)
    p = ease_io(seg(t, k(T, "treinta", 1.1) - 0.2, k(T, "después,", 2.2)))
    c.text(540, 640, f"{int(round(lerp(0, 36, p)))}", 330, alpha(YEL, ease(seg(t, k(T, "treinta", 1.1) - 0.3, k(T, "treinta", 1.1)))), "Bebas", stroke=14, stroke_fill=NAVY, shadow=10)
    c.text(540, 860, "AÑOS", 110, alpha(TEXT, ease(seg(t, k(T, "años", 1.8) - 0.2, k(T, "años", 1.8)))), "Fredoka", stroke=9, stroke_fill=NAVY, shadow=6)
    a = ease(seg(t, 0.2, 0.5))
    c.rrect([160, 1040, 920, 1060], 10, alpha(TEXT, a)); c.circle(160, 1050, 22, alpha(RED, a), NAVY, 3); c.circle(160 + 760 * p, 1050, 22, alpha(GREEN, a), NAVY, 3)
    c.text(160, 1110, "1990", 44, alpha(NAVY, a), "Fredoka"); c.text(920, 1110, "2026", 44, alpha(NAVY, a), "Fredoka")
    counter_card(c, "Se estrenó en 1990", "y sigue arrasando", "DATO", t, 0.4, ORANGE)

def n09(c, t, d, T):
    title(c, "¡SIGUE INVICTA!", 360, 100, t, 0.0, YEL)
    p = back(seg(t, 0.0, 0.5)); trophy(c, 540, 860, 1.7 * max(p, 0.01), clamp(p * 1.5)); sparkles(c, t, 3)
    counter_card(c, "Mi pobre angelito", "La campeona de la Navidad", "PUESTO 1", t, 0.2, RED)

def n10(c, t, d, T):
    rank(c, t, T, 2, "poster-grinch.jpg", "EL GRINCH", "grinch,")
    bubble(c, 850, 560, "¡Bah, Navidad!", ease(seg(t, 0.8, 1.1)), 30)
    counter_card(c, "Segundo lugar en México", "La de 2000, con Jim Carrey", "PUESTO 2", t, 0.3, BLUE)

def n11(c, t, d, T): pct_scene(c, t, T, 47, GREEN, "EL GRINCH", "cuarenta", "poster-grinch.jpg", ("47 de cada 100", "Statista · México", "MÉXICO"))

def n12(c, t, d, T):
    rank(c, t, T, 3, "poster-jack.jpg", "EL EXTRAÑO MUNDO DE JACK", "extraño")
    counter_card(c, "Tercer lugar en México", "Estrenada en 1993", "PUESTO 3", t, 0.3, PURPLE)

def n13(c, t, d, T): pct_scene(c, t, T, 21, PURPLE, "EL EXTRAÑO MUNDO DE JACK", "veintiuno", "poster-jack.jpg", ("21 de cada 100", "Statista · México", "MÉXICO"))

def n14(c, t, d, T):
    title(c, "¿HALLOWEEN", 330, 104, t, 0.0, ORANGE); title(c, "O NAVIDAD?", 450, 104, t, k(T, "navidad?", 1.16) - 0.3, GREEN)
    pumpkin(c, 290, 920, 1.25, ease(seg(t, 0.1, 0.4))); tree(c, 790, 930, 1.15, ease(seg(t, k(T, "navidad?", 1.16) - 0.3, k(T, "navidad?", 1.16))))
    bubble(c, 290, 680, "¡Es mía!", ease(seg(t, 0.4, 0.7)), 34); bubble(c, 790, 640, "¡No, mía!", ease(seg(t, k(T, "navidad?", 1.16), k(T, "navidad?", 1.16) + 0.3)), 34)

def n15(c, t, d, T):
    title(c, "SE DISCUTE", 360, 110, t, 0.0); title(c, "CADA AÑO", 480, 110, t, 0.2, YEL)
    pumpkin(c, 290, 940, 1.05, 1.0); tree(c, 790, 950, 1.0, 1.0)
    for i, (x, y, s) in enumerate(((330, 690, "¡Halloween!"), (760, 660, "¡Navidad!"), (540, 600, "¡Las dos!"))):
        bubble(c, x, y, s, ease(seg(t, 0.2 + i * 0.45, 0.45 + i * 0.45)), 32)

def n16(c, t, d, T):
    title(c, "EN", 380, 70, t, 0.0, YEL); title(c, "CHILE", 520, 200, t, 0.05)
    for i, (x, col) in enumerate(((300, RED), (780, BLUE))): ornament(c, x, 900, 0.95, col, "happy", ease(seg(t, 0.2 + i * 0.1, 0.4 + i * 0.1)), t)
    bubble(c, 540, 780, "¡Pasa lo mismo!", ease(seg(t, k(T, "mismo:", 1.03) - 0.3, k(T, "mismo:", 1.03))), 34)

def n17(c, t, d, T):
    title(c, "ENCUESTA CADEM", 360, 92, t, 0.0)
    clipboard(c, 540, 860, 1.05, ease(seg(t, 0, 0.3)), int(clamp(t / 1.5) * 3))
    counter_card(c, "Encuesta en Chile", "Fines de 2024", "FUENTE", t, 0.3, TEAL)

def n18(c, t, d, T): pct_scene(c, t, T, 42, RED, "MI POBRE ANGELITO", "cuarenta", "poster-angelito.jpg", ("42 % en Chile: la favorita", "Cadem · 2024", "CHILE"))

def n19(c, t, d, T):
    title(c, "Y ESTA", 360, 80, t, 0.0, YEL); title(c, "NOCHEBUENA", 470, 120, t, 0.1)
    tv(c, 540, 900, 1.5, ease(seg(t, 0, 0.3)), "happy", ease(seg(t, 0.4, 0.8)))
    counter_card(c, "24 de diciembre de 2026", "Canal 13", "TELE", t, 0.3, PURPLE)

def n20(c, t, d, T):
    title(c, "¡LO MÁS VISTO", 340, 100, t, 0.0, YEL); title(c, "DE LA TELE!", 460, 100, t, 0.2)
    tv(c, 540, 900, 1.3, 1.0, "proud"); sparkles(c, t, 5)
    poster_card(c, "poster-angelito.jpg", 540, 900, 300, ease(seg(t, 0.3, 0.6)), credit=False)
    counter_card(c, "Lideró el rating en Nochebuena", "Mi pobre angelito · Canal 13", "CHILE", t, 0.4, RED, main_size=46)

def n21(c, t, d, T):
    title(c, "PERO EN", 360, 84, t, 0.0, YEL); title(c, "EL MUNDO…", 480, 120, t, k(T, "mundo", 0.38) - 0.2)
    globe(c, 540, 900, 1.4 * max(back(seg(t, 0.1, 0.6)), 0.01), 1.0, t)
    bubble(c, 820, 680, "¡Otra historia!", ease(seg(t, k(T, "cambia.", 1.42) - 0.3, k(T, "cambia.", 1.42))), 30)

def n22(c, t, d, T):
    title(c, "ENCUESTA", 360, 120, t, 0.0); title(c, "GLOBAL", 490, 120, t, 0.2, YEL)
    globe(c, 540, 920, 1.0, 1.0, t)
    for i in range(10):
        ang = t * 1.5 + i * 0.628; x, y = 540 + math.cos(ang) * 300, 920 + math.sin(ang) * 220
        c.rrect([x - 26, y - 34, x + 26, y + 34], 6, TEXT, NAVY, 3)

def n23(c, t, d, T):
    title(c, "DEUTSCHE BANK", 360, 100, t, 0.0)
    clipboard(c, 540, 860, 1.0, ease(seg(t, 0, 0.3)), 3)
    counter_card(c, "410 personas en el mundo", "9 al 15 de diciembre de 2026", "FUENTE", t, 0.2, TEAL)

def crown(c, x, y, s, a):
    c.poly([(x - 90 * s, y + 40 * s), (x - 100 * s, y - 50 * s), (x - 45 * s, y), (x, y - 70 * s), (x + 45 * s, y), (x + 100 * s, y - 50 * s), (x + 90 * s, y + 40 * s)], alpha(hexrgb("#F2C14E"), a), alpha(NAVY, a), 4 * s)

def n24(c, t, d, T):
    num_pill(c, 1, 270, t, 0.0, RED); title(c, "LOVE ACTUALLY", 370, 96, t, 0.05)
    p = back(seg(t, 0.0, 0.4)); poster_card(c, "poster-love-actually.jpg", 540, 830, 640, 1.0, lerp(0.85, 1.0, p))
    crown(c, 540, 482, 0.6, ease(seg(t, 0.3, 0.6))); sparkles(c, t, 7)

def n25(c, t, d, T):
    pct_scene(c, t, T, 14, ORANGE, "MI POBRE ANGELITO", "catorce", "poster-angelito.jpg", ("En el mundo, solo un 14 %", "Deutsche Bank", "MUNDO"))

def n26(c, t, d, T):
    title(c, "¡EMPATADA!", 340, 110, t, 0.0, YEL)
    poster_card(c, "poster-angelito.jpg", 285, 800, 520, 1.0)
    poster_card(c, "poster-duro-de-matar.jpg", 800, 800, 520, ease(seg(t, k(T, "duro", 0.78) - 0.4, k(T, "duro", 0.78))))
    p = back(seg(t, k(T, "duro", 0.78) - 0.2, k(T, "duro", 0.78) + 0.2))
    if p > 0: c.circle(540, 800, 70 * p, YEL, NAVY, 5); c.text(540, 796, "=", 100 * p + 1, NAVY, "Fredoka")
    counter_card(c, "14 % cada una", "Deutsche Bank", "MUNDO", t, 0.3, ORANGE)

def n27(c, t, d, T):
    title(c, "¡LA DE BRUCE WILLIS!", 340, 84, t, 0.0, YEL)
    poster_card(c, "poster-duro-de-matar.jpg", 540, 820, 640, 1.0, lerp(0.92, 1.0, ease(seg(t, 0, 0.5))))
    bubble(c, 860, 520, "¿Navideña?", ease(seg(t, 0.3, 0.6)), 32)

def n28(c, t, d, T):
    title(c, "PARA LA CRÍTICA", 340, 90, t, 0.0); title(c, "ES PEOR", 460, 120, t, k(T, "peor:", 1.32) - 0.3, RED)
    critic(c, 460, 900, 1.3, ease(seg(t, 0, 0.3))); thumb(c, 760, 960 + math.sin(t * 6) * 10, 1.4, ease(seg(t, 0.4, 0.7)))

def n29(c, t, d, T):
    title(c, "RANKING DE LA CRÍTICA", 340, 76, t, 0.0, TEXT, maxw=960)
    a = ease(seg(t, 0.1, 0.4))
    for i in range(5):
        y = 560 + i * 120; aa = ease(seg(t, 0.1 + i * 0.1, 0.3 + i * 0.1))
        c.rrect([160, y - 48, 920, y + 48], 24, alpha(TEXT, aa), alpha(NAVY, aa), 3)
        c.text(230, y, str(i + 1), 54, alpha(RED, aa), "Bebas"); c.rrect([300, y - 10, 300 + (520 - i * 40), y + 10], 10, alpha(hexrgb("#C9CED8"), aa))
    counter_card(c, "Basado en Rotten Tomatoes", "Opinión de críticos, no del público", "CRÍTICA", t, k(T, "rotten", 1.12) - 0.3, PURPLE)

def n30(c, t, d, T):
    title(c, "MI POBRE ANGELITO", 340, 84, t, 0.0)
    p = ease_io(seg(t, 0.1, d)); y = lerp(700, 1040, p)
    for i in range(6):
        yy = 560 + i * 110 - p * 300
        if 480 < yy < 1180: c.rrect([180, yy - 42, 900, yy + 42], 21, alpha(TEXT, 0.8), alpha(NAVY, 0.6), 2)
    poster_card(c, "poster-angelito.jpg", 540, y, 360, 1.0)
    c.line([(940, 560), (940, 1140)], NAVY, 8); c.poly([(910, 1120), (970, 1120), (940, 1180)], NAVY)

def n31(c, t, d, T):
    title(c, "PUESTO", 360, 120, t, 0.0)
    p = ease_io(seg(t, k(T, "cincuenta", 0.08) - 0.1, k(T, "seis.", 0.8) + 0.2))
    c.text(540, 720, str(int(round(lerp(1, 56, p)))), 380, alpha(RED, ease(seg(t, 0, 0.2))), "Bebas", stroke=16, stroke_fill=NAVY, shadow=10)
    critic(c, 820, 1060, 0.6, ease(seg(t, 0.3, 0.6)))
    counter_card(c, "Con 66 % de la crítica", "Ranking basado en Rotten Tomatoes", "CRÍTICA", t, 0.4, PURPLE)

def n32(c, t, d, T):
    title(c, "¿Y EN TU PAÍS", 340, 104, t, 0.0); title(c, "CUÁL GANA?", 460, 110, t, k(T, "cuál", 0.72) - 0.3, YEL)
    for i, (x, col, s) in enumerate(((220, RED, "¿Perú?"), (540, GREEN, "¿Colombia?"), (860, BLUE, "¿Argentina?"))):
        ornament(c, x, 960, 0.8, col, "wow", 1.0, t); bubble(c, x, 760, s, ease(seg(t, 0.2 + i * 0.25, 0.45 + i * 0.25)), 30)

def n33(c, t, d, T):
    p = back(seg(t, 0.0, 0.4)); cx, cy = 540, 780
    if p > 0:
        c.rrect([cx - 300 * p, cy - 170 * p, cx + 300 * p, cy + 150 * p], 60, TEXT, NAVY, 5)
        c.poly([(cx - 140 * p, cy + 140 * p), (cx - 190 * p, cy + 240 * p), (cx - 50 * p, cy + 146 * p)], TEXT)
        for i in range(3): c.circle(cx - 120 * p + i * 120 * p, cy - 10 * p, 30 * p, alpha(NAVY, 1 if (int(t * 4) % 3) >= i else 0.3))
    title(c, "¡COMENTA!", 340, 120, t, 0.0, YEL)
    ornament(c, 860, 1060, 0.6, RED, "happy", 1.0, t)
    counter_card(c, "Sígueme para más datos", "@kedatazo4", "TU TURNO", t, k(T, "sígueme", 1.34) - 0.3, RED)

_logo = None
def n34(c, t, d, T):
    global _logo
    if _logo is None:
        _logo = Image.open(HERE / "assets/brand/logo-kedatazo-cierre.jpg").convert("RGB").resize((W * SS, H * SS), Image.LANCZOS)
    z = 1.0 + 0.04 * ease(seg(t, 0, d)); im = _logo
    cw, ch = im.width / z, im.height / z; x0, y0 = (im.width - cw) / 2, (im.height - ch) / 2
    c.img.paste(im.transform(im.size, Image.AFFINE, (cw / im.width, 0, x0, 0, ch / im.height, y0), Image.BICUBIC), (0, 0))

SCENES = {f"N{i:02d}": f for i, f in enumerate([n01, n02, n03, n04, n05, n06, n07, n08, n09, n10, n11, n12, n13, n14, n15, n16, n17,
                                                 n18, n19, n20, n21, n22, n23, n24, n25, n26, n27, n28, n29, n30, n31, n32, n33, n34], 1)}
WALL_OF = {"N01": "pink", "N02": "blue", "N03": "yellow", "N04": "mint", "N05": "red", "N06": "red", "N07": "yellow", "N08": "orange",
           "N09": "yellow", "N10": "blue", "N11": "blue", "N12": "lilac", "N13": "lilac", "N14": "orange", "N15": "green",
           "N16": "coral", "N17": "mint", "N18": "red", "N19": "lilac", "N20": "yellow", "N21": "blue", "N22": "mint", "N23": "green",
           "N24": "pink", "N25": "orange", "N26": "coral", "N27": "yellow", "N28": "lilac", "N29": "lilac", "N30": "red", "N31": "red",
           "N32": "green", "N33": "pink", "N34": "pink"}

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
        cur.append(w); nxt = WORDS[i + 1] if i + 1 < len(WORDS) else None
        if re.search(r"[.,;:!?…»]$", w["text"]) or len(cur) >= 3 or (nxt and nxt["start"] - w["end"] > 0.3) or not nxt: groups.append(cur); cur = []
    return [(g[0]["start"], groups[i + 1][0]["start"] if i + 1 < len(groups) else g[-1]["end"] + 0.3, g) for i, g in enumerate(groups)]

CAPS = caption_groups(); CAP_Y, CAP_SIZE = 1690, 58

def captions(c, gt):
    for s, e, g in CAPS:
        if s - 0.02 <= gt < e:
            words = [re.sub(r"[«»]", "", w["text"]).upper() for w in g]; size = CAP_SIZE
            ws = [c.text_w(x, size) for x in words]; sp = c.text_w(" ", size); total = sum(ws) + sp * (len(ws) - 1)
            if total > 960: size = int(size * 960 / total); ws = [c.text_w(x, size) for x in words]; sp = c.text_w(" ", size); total = sum(ws) + sp * (len(ws) - 1)
            x = 540 - total / 2; f = font(size)
            for w, txt, wd in zip(g, words, ws):
                on = w["start"] <= gt + 0.02; col = YEL if (on and gt < w["end"] + 0.12) else (TEXT if on else hexrgb("#E9E2F0"))
                c.d.text((x * SS, CAP_Y * SS), txt, font=f, fill=col[:3], anchor="lm", stroke_width=int(7 * SS), stroke_fill=NAVY[:3])
                x += wd + sp
            return

# ---------- frame assembly (circle wipe like the cleaning video) ----------
MAN = json.loads((HERE / "scenes.json").read_text(encoding="utf-8")); SC = MAN["scenes"]
TOTAL = round(SC[-1]["start_seconds"] + SC[-1]["duration_seconds"], 3); XF = 0.24

def render_scene(sc, t, gt):
    sid = sc["scene_id"]; c = Canvas(background(WALL_OF[sid]))
    SCENES[sid](c, t, sc["duration_seconds"], scene_times(sc))
    if sid != "N34": captions(c, gt)
    return c.final()

_mask = {}
def wipe_mask(p):
    key = round(p, 3)
    if key not in _mask:
        m = Image.new("L", (W, H), 0); r = p * math.hypot(W, H) / 2 * 1.05
        ImageDraw.Draw(m).ellipse([540 - r, 900 - r, 540 + r, 900 + r], fill=255); _mask.clear(); _mask[key] = m
    return _mask[key]

def frame_at(f):
    gt = f / FPS; idx = 0
    while idx < len(SC) - 1 and gt >= SC[idx + 1]["start_seconds"]: idx += 1
    sc = SC[idx]; t = gt - sc["start_seconds"]; fr = render_scene(sc, t, gt)
    if idx > 0 and t < XF:
        pv = SC[idx - 1]; pf = render_scene(pv, gt - pv["start_seconds"], gt)
        fr = Image.composite(fr, pf, wipe_mask(ease_io(t / XF)))
    return fr

def job(f): return f, frame_at(f).tobytes()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio"); ap.add_argument("--stills")
    ap.add_argument("--only"); ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args(); out = HERE / args.out
    if args.only:
        out.mkdir(parents=True, exist_ok=True)
        for s in args.only.split(","): frame_at(round(float(s) * FPS)).save(out / f"t{float(s):05.2f}.png")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): sys.exit(f"Refusing to overwrite {out}; choose a new version name.")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    cmd += ["-i", str(HERE / args.audio)] if args.audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-t", f"{TOTAL:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE); n = round(TOTAL * FPS)
    stills = HERE / args.stills if args.stills else None
    if stills: stills.mkdir(parents=True, exist_ok=True)
    snap = {round((s["start_seconds"] + s["duration_seconds"] * 0.75) * FPS): s["scene_id"] for s in SC}
    with Pool(args.jobs) as pool:
        for f, b in pool.imap(job, range(n), chunksize=6):
            ff.stdin.write(b)
            if stills and f in snap: Image.frombytes("RGB", (W, H), b).save(stills / f"{snap[f]}.png")
    ff.stdin.close()
    if ff.wait(): sys.exit("ffmpeg failed")
    print(out)

if __name__ == "__main__":
    main()
