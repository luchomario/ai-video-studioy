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
        self.d.text((x * SS, y * SS), s, font=font(size, weight), fill=fill, anchor=anchor)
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

# ---------- real footage (Mixkit Stock Video Free License, fetched by get_footage.sh) ----------
FOOTAGE_ON = False  # set by --footage
# scene -> (clip, start second in the clip, horizontal crop centre 0..1, darkening 0..1)
FOOTAGE = {"S00": ("41891.mp4", 2.0, 0.55, 0.55),
           "S01": ("40864.mp4", 0.0, 0.30, 0.25),
           "S09": ("40901.mp4", 5.5, 0.50, 0.45)}
_footage_cache = {}

def footage_frames(sid, dur):
    """Decode the clip once: vertical 9:16 crop at 1080x1920, 30 fps, graded toward the brand purple."""
    if sid in _footage_cache: return _footage_cache[sid]
    clip, start, cx, dark = FOOTAGE[sid]; path = HERE / "assets/footage" / clip
    if not path.exists(): sys.exit(f"Missing {path}; run ./get_footage.sh first")
    vf = (f"fps={FPS},crop='min(iw,ih*9/16)':ih:'(iw-min(iw,ih*9/16))*{cx}':0,"
          f"scale={W}:{H}:flags=lanczos,eq=saturation=1.15:contrast=1.05")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(path), "-t", f"{dur + 0.6:.2f}",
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

# ---------- scenes: dolor de trasero tras la bici (t = local seconds, d = duration) ----------
BONE, MUSCLE, NERVE = hexrgb("#F8F4E3"), hexrgb("#FF3D68"), YELLOW
FAT = hexrgb("#FFB997")

def rot(pts, cx, cy, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]

def label(c, x, y, s, a=1.0, col=TEXT, size=40):
    w = c.text_w(s, size, "SemiBold") + 44
    c.rrect([x - w / 2, y - 34, x + w / 2, y + 34], 34, alpha(hexrgb("#000000"), 0.4 * a))
    c.text(x, y, s, size, alpha(col, a), "SemiBold")

BONE_HI, BONE_LO, BONE_EDGE = hexrgb("#FFFDF5"), hexrgb("#CDBB90"), hexrgb("#A8946A")

def inside(px, py, poly):
    n = len(poly); j = n - 1; res = False
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi: res = not res
        j = i
    return res

def bone_poly(c, pts, a=1.0, seed=0, focus=(0.3, 0.25)):
    """Bone with radial light, darker rim, outline and porous speckles."""
    c.grad("poly", [(x + 5, y + 7) for x, y in pts], (0, 0, 0), (0, 0, 0), 0.25 * a)        # contact shadow
    c.grad("poly", pts, BONE_HI, BONE_LO, a, radial=focus)
    c.line(pts + [pts[0]], alpha(BONE_EDGE, 0.7 * a), 3)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; rnd = random.Random(seed)
    for _ in range(int((max(xs) - min(xs)) * (max(ys) - min(ys)) / 1700)):
        x, y = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(ys), max(ys))
        if inside(x, y, pts): c.circle(x, y, rnd.uniform(1.0, 2.4), alpha(BONE_EDGE, 0.28 * a))

def bone_ellipse(c, box, a=1.0, seed=0):
    x0, y0, x1, y1 = box; cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    pts = [(cx + rx * math.cos(k * math.pi / 18), cy + ry * math.sin(k * math.pi / 18)) for k in range(36)]
    bone_poly(c, pts, a, seed)

def pelvis(c, cx, cy, s=1.0, a=1.0, glow=0.0, t=0.0):
    """Shaded pelvis, front/back view. Returns the two ischial tuberosity points."""
    for sd in (-1, 1):
        wing = [(42, -30), (92, -165), (215, -218), (300, -182), (312, -95), (258, 0), (165, 62), (70, 48)]
        bone_poly(c, [(cx + sd * x * s, cy + y * s) for x, y in wing], a, 1 + sd, (0.5 - 0.2 * sd, 0.2))       # iliac wing
        c.grad("ellipse", [cx + sd * 185 * s - 70 * s, cy - 150 * s, cx + sd * 185 * s + 70 * s, cy - 30 * s], BONE_LO, BONE_HI, 0.55 * a, radial=(0.5, 0.35))  # iliac fossa
        ring = [(235, -5), (140, 25), (55, 70), (30, 200), (95, 278), (178, 278), (222, 150)]
        bone_poly(c, [(cx + sd * x * s, cy + y * s) for x, y in ring], a, 5 + sd)                              # ischium + pubis
        c.grad("ellipse", [cx + sd * 125 * s - 42 * s, cy + 125 * s, cx + sd * 125 * s + 42 * s, cy + 215 * s], hexrgb("#12042B"), hexrgb("#2C0D5E"), a, radial=(0.5, 0.3))  # obturator foramen
    sac = [(cx - 80 * s, cy - 150 * s), (cx + 80 * s, cy - 150 * s), (cx + 35 * s, cy + 70 * s), (cx, cy + 105 * s), (cx - 35 * s, cy + 70 * s)]
    bone_poly(c, sac, a, 9, (0.5, 0.2))
    for k in range(4):                                                                               # sacral foramina
        yy = cy + (-110 + k * 45) * s; ww = (55 - k * 10) * s
        c.circle(cx - ww, yy, 7 * s, alpha(BONE_EDGE, 0.8 * a)); c.circle(cx + ww, yy, 7 * s, alpha(BONE_EDGE, 0.8 * a))
    c.grad("rrect", [cx - 34 * s, cy + 165 * s, cx + 34 * s, cy + 225 * s], BONE_HI, BONE_LO, a, r=12 * s)  # pubic symphysis
    pts = [(cx - 140 * s, cy + 272 * s), (cx + 140 * s, cy + 272 * s)]
    for x, y in pts:
        if glow > 0:
            c.glow(x, y, (40 + 8 * math.sin(t * 6)) * s, YELLOW, 0.9 * glow * a)
            c.grad("ellipse", [x - 30 * s, y - 30 * s, x + 30 * s, y + 30 * s], hexrgb("#FFF6B0"), hexrgb("#F2B700"), a * glow, radial=(0.35, 0.3))
        else:
            c.grad("ellipse", [x - 30 * s, y - 30 * s, x + 30 * s, y + 30 * s], BONE_HI, BONE_LO, a, radial=(0.35, 0.3))
    return pts

def saddle_back(c, cx, y, w=440, a=1.0):
    c.shadow(cx, y + 340, 150, 26, 0.35 * a)
    c.grad("rrect", [cx - 22, y + 40, cx + 22, y + 330], hexrgb("#9AA3B5"), hexrgb("#3B4252"), a, angle=0, r=10)   # alloy seat post
    c.line([(cx - 8, y + 50), (cx - 8, y + 320)], alpha(hexrgb("#FFFFFF"), 0.4 * a), 4)
    c.grad("rrect", [cx - w / 2, y - 30, cx + w / 2, y + 60], hexrgb("#3A1E66"), hexrgb("#0C0320"), a, r=45)       # saddle shell
    c.grad("rrect", [cx - w / 2 + 18, y - 30, cx + w / 2 - 18, y - 2], hexrgb("#6B4AA0"), hexrgb("#2A1250"), 0.9 * a, r=14)  # padded top
    for k in range(int((w - 60) / 18)):                                                               # stitching
        x = cx - w / 2 + 30 + k * 18; c.line([(x, y + 6), (x + 9, y + 6)], alpha(hexrgb("#C9B8FF"), 0.55 * a), 2)
    c.line([(cx - w / 2 + 50, y - 24), (cx + w / 2 - 50, y - 24)], alpha(hexrgb("#FFFFFF"), 0.25 * a), 3)     # specular

def tube(c, p, q, w, col, a=1.0):
    c.line([p, q], alpha(hexrgb("#0A0320"), 0.6 * a), w + 6)
    c.line([p, q], alpha(col, a), w)
    dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * w * 0.22, dx / L * w * 0.22
    c.line([(p[0] - nx, p[1] - ny), (q[0] - nx, q[1] - ny)], alpha(hexrgb("#FFFFFF"), 0.45 * a), max(2, int(w * 0.22)))

def wheel(c, wx, wy, r, t, a=1.0):
    c.circle(wx, wy, r, None, alpha(hexrgb("#111018"), a), 22)                                         # tyre
    for k in range(40):                                                                               # tread
        ang = k * math.pi / 20 + t * 6
        c.circle(wx + (r + 1) * math.cos(ang), wy + (r + 1) * math.sin(ang), 3, alpha(hexrgb("#2C2A36"), a))
    c.circle(wx, wy, r - 14, None, alpha(hexrgb("#C9D2DD"), a), 6)                                     # rim
    c.circle(wx, wy, r - 20, None, alpha(hexrgb("#7D8796"), 0.8 * a), 2)
    for k in range(18):                                                                               # spokes
        ang = t * 6 + k * math.pi / 9
        c.line([(wx + 12 * math.cos(ang + 0.3), wy + 12 * math.sin(ang + 0.3)), (wx + (r - 18) * math.cos(ang), wy + (r - 18) * math.sin(ang))], alpha(hexrgb("#D7DEE8"), 0.55 * a), 2)
    c.grad("ellipse", [wx - 16, wy - 16, wx + 16, wy + 16], hexrgb("#F2F5F9"), hexrgb("#5B6575"), a, radial=(0.35, 0.3))

def bike(c, x, y, s, t, a=1.0):
    fr = BASE
    c.shadow(x, y + 160 * s, 430 * s, 30, 0.5 * a)                                                    # ground shadow
    for k in range(7):                                                                                # road dashes moving
        dx = ((k * 210 - t * 420) % 1470) - 200
        c.rrect([dx, y + 165 * s, dx + 110, y + 175 * s], 5, alpha(hexrgb("#FFFFFF"), 0.25 * a))
    rear, front = (x - 240 * s, y), (x + 240 * s, y)
    wheel(c, *rear, 150 * s, t, a); wheel(c, *front, 150 * s, t, a)
    bb = (x - 20 * s, y); st_top = (x - 60 * s, y - 230 * s); head = (x + 170 * s, y - 210 * s)
    tube(c, rear, bb, 10, fr, a); tube(c, rear, st_top, 10, fr, a)                                    # stays
    tube(c, bb, st_top, 16, fr, a); tube(c, bb, head, 18, fr, a); tube(c, st_top, head, 15, fr, a)    # main triangle
    tube(c, head, front, 12, hexrgb("#E6EBF2"), a)                                                     # fork
    tube(c, head, (x + 190 * s, y - 280 * s), 12, hexrgb("#2B2F3A"), a)                               # stem
    c.line([(x + 190 * s, y - 280 * s), (x + 250 * s, y - 272 * s), (x + 262 * s, y - 235 * s), (x + 238 * s, y - 210 * s)], alpha(hexrgb("#1C1C24"), a), 13)  # drop bar with tape
    tube(c, st_top, (x - 75 * s, y - 280 * s), 10, hexrgb("#BFC7D2"), a)                              # seat post
    sad = [(x - 175 * s, y - 298 * s), (x - 10 * s, y - 292 * s), (x + 25 * s, y - 281 * s), (x - 160 * s, y - 268 * s)]
    c.grad("poly", sad, hexrgb("#4A2A80"), hexrgb("#0C0320"), a)
    c.line([sad[0], sad[1]], alpha(hexrgb("#FFFFFF"), 0.3 * a), 3)
    ca = t * 5                                                                                        # drivetrain
    c.circle(bb[0], bb[1], 58 * s, None, alpha(hexrgb("#C9D2DD"), a), 7)
    for k in range(24):
        ang = ca + k * math.pi / 12; c.circle(bb[0] + 62 * s * math.cos(ang), bb[1] + 62 * s * math.sin(ang), 3, alpha(hexrgb("#9AA3B5"), a))
    c.line([(bb[0], bb[1] - 60 * s), (rear[0], rear[1] - 30 * s)], alpha(hexrgb("#8E96A3"), 0.8 * a), 4)   # chain
    c.line([(bb[0], bb[1] + 60 * s), (rear[0], rear[1] + 30 * s)], alpha(hexrgb("#8E96A3"), 0.8 * a), 4)
    for sd in (0, math.pi):
        px, py = bb[0] + 85 * s * math.cos(ca + sd), bb[1] + 85 * s * math.sin(ca + sd)
        tube(c, bb, (px, py), 11, hexrgb("#2B2F3A"), a)
        c.grad("rrect", [px - 30 * s, py - 9 * s, px + 30 * s, py + 9 * s], hexrgb("#4B5260"), hexrgb("#15171C"), a, r=4)
    c.grad("ellipse", [bb[0] - 18, bb[1] - 18, bb[0] + 18, bb[1] + 18], hexrgb("#F2F5F9"), hexrgb("#5B6575"), a, radial=(0.35, 0.3))
    return (x - 80 * s, y - 295 * s)                                                                  # saddle point

def s01(c, t, d):
    if FOOTAGE_ON:  # real rider on the saddle; keep the clock and title
        cx, cy = 830, 690; c.circle(cx, cy, 80, alpha(hexrgb("#000000"), 0.35), TEXT, 6)
        c.line([(cx, cy), (cx + 55 * math.cos(t * 9 - 1.57), cy + 55 * math.sin(t * 9 - 1.57))], TEXT, 8)
        c.line([(cx, cy), (cx + 35 * math.cos(t * 0.8 - 1.57), cy + 35 * math.sin(t * 0.8 - 1.57))], YELLOW, 10)
        p = ease(seg(t, d * 0.35, d * 0.6)); pulse = 0.75 + 0.25 * math.sin(t * 9)
        if p > 0: c.glow(600, 660, 190, MUSCLE, 0.55 * p * pulse)   # pain where the body meets the saddle
        title(c, "¿DOLOR TRAS LA BICI?", t); return
    sp = bike(c, 540, 1180, 1.0, t)
    cx, cy = 830, 690; c.circle(cx, cy, 80, alpha(hexrgb("#FFFFFF"), 0.12), TEXT, 6)   # clock: hours fly by
    c.line([(cx, cy), (cx + 55 * math.cos(t * 9 - 1.57), cy + 55 * math.sin(t * 9 - 1.57))], TEXT, 8)
    c.line([(cx, cy), (cx + 35 * math.cos(t * 0.8 - 1.57), cy + 35 * math.sin(t * 0.8 - 1.57))], YELLOW, 10)
    p = seg(t, d * 0.45, d)
    if p > 0:
        for k in range(8):                                  # pain flash on the saddle
            ang = k * math.pi / 4 + t; r0, r1 = 40, 40 + 70 * ease(p) * (0.8 + 0.2 * math.sin(t * 12 + k))
            c.line([(sp[0] + r0 * math.cos(ang), sp[1] - 20 + r0 * math.sin(ang)), (sp[0] + r1 * math.cos(ang), sp[1] - 20 + r1 * math.sin(ang))], alpha(MUSCLE, ease(p)), 10)
    title(c, "¿DOLOR TRAS LA BICI?", t)

def s02(c, t, d):
    saddle_back(c, 470, 1130)
    for k in range(3):                                      # weight arrows keep falling
        p = (t * 0.9 + k / 3) % 1; y = lerp(560, 1040, ease_io(p)); x = 330 + k * 140
        a = math.sin(p * math.pi)
        c.grad("rrect", [x - 14, y - 120, x + 14, y], hexrgb("#FFFFFF"), hexrgb("#B9A8FF"), a, angle=0, r=8)
        c.grad("poly", [(x - 40, y), (x + 40, y), (x, y + 55)], hexrgb("#FFFFFF"), hexrgb("#B9A8FF"), a, angle=0)
    lvl = ease(seg(t, 0.2, d * 0.8))                        # pressure meter
    c.rrect([830, 640, 900, 1180], 35, alpha(hexrgb("#000000"), 0.3))
    h = 520 * lvl; col = tuple(int(lerp(SALT[i], MUSCLE[i], lvl)) for i in range(3)) + (255,)
    c.grad("rrect", [840, 1170 - h, 890, 1170], tuple(min(255, v + 60) for v in col[:3]), col, 1, angle=0, r=25)
    c.line([(852, 1170 - h + 20), (852, 1150)], alpha(hexrgb("#FFFFFF"), 0.35 if h > 40 else 0), 5)
    c.text(865, 1240, "presión", 36, TEXT, "SemiBold")
    title(c, "ES LA PRESIÓN", t)

def s03(c, t, d):
    z = ease(seg(t, 0, 0.6)); g = ease(seg(t, d * 0.3, d * 0.5))
    saddle_back(c, 540, 1180, 520)
    pts = pelvis(c, 540, 830 + (1 - z) * 60 + 10 * math.sin(t * 2.5), 1.0, z, g, t)
    la = ease(seg(t, d * 0.45, d * 0.65))
    if la > 0:
        for (x, y), lx in zip(pts, (250, 830)):
            c.line([(x, y), (lx, y + 160)], alpha(YELLOW, la), 5)
        c.text(250, 1360, "isquion", 40, alpha(YELLOW, la), "SemiBold"); c.text(830, 1360, "isquion", 40, alpha(YELLOW, la), "SemiBold")
    a2 = ease(seg(t, d * 0.55, d * 0.75))
    c.text(540, 520, "los \"huesos de sentarse\"", 44, alpha(TEXT, a2), "Regular")
    title(c, "TUBEROSIDADES ISQUIÁTICAS", t)

def s04(c, t, d):
    k = ease(seg(t, 0.3, d * 0.45))                         # compression 0 -> 1
    sad_top = 1300; x0, x1 = 130, 950
    c.shadow(540, sad_top + 140, 470, 30, 0.4)
    c.grad("rrect", [x0 - 40, sad_top, x1 + 40, sad_top + 120], hexrgb("#4A2A80"), hexrgb("#0C0320"), 1, r=40)
    c.text(540, sad_top + 60, "sillín", 40, TEXT, "SemiBold")
    layers = [("piel", hexrgb("#F4A27E"), hexrgb("#D9734F"), 40, 0.8), ("grasa", hexrgb("#FFE2A8"), hexrgb("#F4B860"), 170, 0.5),
              ("músculo", hexrgb("#FF5C7C"), hexrgb("#A3102F"), 230, 0.6)]
    y = sad_top; tops = {}
    for name, ca, cb, h, squash in layers:
        hh = h * (1 - squash * k * 0.7); bulge = 50 * k; box = [x0 - bulge, y - hh, x1 + bulge, y + 4]
        c.grad("rrect", box, ca, cb, 1, r=30); tops[name] = (box, y - hh, y)
        if name == "músculo":                                                                          # muscle fibres
            for f in range(9):
                yy = y - hh + (f + 0.5) * hh / 9
                c.line([(box[0] + 30 + 8 * math.sin(f), yy), (box[2] - 30, yy + 4 * math.sin(f * 1.7))], alpha(hexrgb("#FFB3C2"), 0.35), 3)
        elif name == "grasa":                                                                          # fat lobules
            rnd = random.Random(3)
            for _ in range(26):
                lx = rnd.uniform(box[0] + 40, box[2] - 40); ly = rnd.uniform(y - hh + 18, y - 14); lr = min(rnd.uniform(14, 26), hh * 0.4)
                c.circle(lx, ly, lr, alpha(hexrgb("#FFF3D6"), 0.5), alpha(hexrgb("#E0A04A"), 0.55), 2)
        else:
            c.line([(box[0] + 30, y - hh + 6), (box[2] - 30, y - hh + 6)], alpha(hexrgb("#FFD2BF"), 0.6), 3)
        y -= hh
    bone_ellipse(c, [290, y - 230, 790, y + 40], 1, 11)
    c.text(540, y - 100, "hueso (isquion)", 40, DARK, "SemiBold")
    box, ft, fb = tops["grasa"]; vy = ft + (fb - ft) * 0.62
    w = lerp(34, 10, k)
    c.grad("rrect", [x0 - 60, vy - w / 2, x1 + 60, vy + w / 2], hexrgb("#E0234E"), hexrgb("#7A0020"), 1, r=w / 2)   # blood vessel
    c.line([(x0 - 50, vy - w * 0.25), (x1 + 50, vy - w * 0.25)], alpha(hexrgb("#FFFFFF"), 0.3), max(2, int(w * 0.15)))
    speed = lerp(280, 45, k)
    for i in range(9):                                                                                # red blood cells
        px = x0 - 60 + ((t * speed + i * 110) % (x1 - x0 + 120)); rr = w * 0.42 + 2
        c.ellipse([px - rr * 1.2, vy - rr, px + rr * 1.2, vy + rr], hexrgb("#FF6F8E")); c.ellipse([px - rr * 0.5, vy - rr * 0.4, px + rr * 0.5, vy + rr * 0.4], hexrgb("#D6315A"))
    for n in ("músculo", "grasa"):
        _, tt, bb = tops[n]; c.text(x0 + 30, tt + (bb - tt) * (0.5 if n == "músculo" else 0.28), n, 36, DARK, "SemiBold", "lm")
    la = ease(seg(t, d * 0.55, d * 0.7))
    if la > 0:
        label(c, 540, 600, "− flujo de sangre", la, hexrgb("#FF8FA3"), 48)
    title(c, "TEJIDO APLASTADO", t)

def thigh_muscles(c, t, d, a_h, a_g, pts):
    cad = 1.33                                              # ~80 rpm pedalling rhythm
    for i, sd in enumerate((-1, 1)):
        ph = t * cad * 2 * math.pi + i * math.pi
        tx, ty = pts[i]; kx = 540 + sd * 190
        c.grad("ellipse", [kx - 125, ty - 20, kx + 125, 1560], hexrgb("#FFD0B5"), hexrgb("#E08C6A"), 0.45, angle=0 if sd < 0 else 180)   # thigh
        if a_h > 0:                                         # hamstrings: from the tuberosity to the knee
            act = 0.55 + 0.45 * max(0, math.sin(ph))
            poly = [(tx - 18, ty), (tx + 18, ty), (kx + 70, ty + 270), (kx + 28, 1520), (kx - 28, 1520), (kx - 70, ty + 270)]
            c.grad("poly", poly, (int(lerp(200, 255, act)), int(lerp(40, 92, act)), int(lerp(70, 124, act))), hexrgb("#8C0B2A"), a_h, angle=0 if sd < 0 else 180)
            for f in range(-3, 4):                                                                     # fibres
                q = f / 3.6
                c.line([(tx + q * 16, ty + 6), (kx + q * 62, ty + 270), (kx + q * 24, 1510)], alpha(hexrgb("#FFC2CF"), 0.35 * a_h), 2)
            c.line([(tx, ty + 6), (tx + sd * 4, ty + 60)], alpha(hexrgb("#F4F1E6"), a_h), 10)               # tendon at the bone
        if a_g > 0:                                         # gluteus maximus over the back of the pelvis
            act = 0.55 + 0.45 * max(0, math.sin(ph + 1.2))
            box = [540 + sd * 165 - 160, 760, 540 + sd * 165 + 160, 1090]
            c.grad("ellipse", box, (255, int(lerp(90, 130, act)), int(lerp(120, 150, act))), hexrgb("#9E1535"), a_g * 0.72, radial=(0.5 - 0.15 * sd, 0.3))
            for f in range(7):                                                                         # diagonal fibres
                yy = 790 + f * 42
                c.arc([box[0] - 60 + (40 if sd > 0 else 0), yy - 80, box[2] + 60 - (40 if sd < 0 else 0), yy + 120], 200 if sd > 0 else 290, 250 if sd > 0 else 340, alpha(hexrgb("#FFC2CF"), 0.35 * a_g), 2)
            c.ellipse(box, None, alpha(TEXT, a_g * 0.5), 3)

def s05(c, t, d):
    a_h = ease(seg(t, 0.1, 0.6)); a_g = ease(seg(t, d * 0.5, d * 0.62))
    pts = pelvis(c, 540, 720, 0.75, 1, 1.0, t)
    thigh_muscles(c, t, d, a_h, a_g, pts)
    for x, y in pts: c.circle(x, y, 22, YELLOW)
    if a_h > 0: label(c, 230, 1250, "isquiotibiales", a_h, TEXT, 40)
    if a_g > 0: label(c, 850, 1120, "glúteo mayor", a_g, TEXT, 40)
    title(c, "ISQUIOTIBIALES + GLÚTEO MAYOR", t)

def s06(c, t, d):
    tilt = math.radians(8) + ease_io(seg(t, 0.3, d * 0.45)) * math.radians(30)
    c.shadow(560, 1490, 300, 24, 0.35)
    sad = [(250, 1150), (330, 1112), (620, 1125), (870, 1148), (860, 1176), (600, 1185), (290, 1205)]
    c.grad("rrect", [400, 1190, 440, 1480], hexrgb("#9AA3B5"), hexrgb("#3B4252"), 1, angle=0, r=10)
    c.grad("poly", sad, hexrgb("#4A2A80"), hexrgb("#0C0320"), 1)                                       # saddle (side)
    c.line([(330, 1114), (620, 1127), (860, 1150)], alpha(hexrgb("#FFFFFF"), 0.3), 3)
    piv = (470, 1050)
    skin_a, skin_b = hexrgb("#8FE3FF"), hexrgb("#2E7FB8")
    c.line([(470, 1040), (720, 1010), (690, 1380)], alpha(skin_b, 0.45), 100)                         # thigh + shin
    c.line([(470, 1030), (720, 1000), (685, 1370)], alpha(skin_a, 0.35), 60)
    torso = rot([(-120, 0), (90, 0), (70, -430), (-80, -430)], piv[0], piv[1], tilt)
    c.grad("poly", torso, skin_a, skin_b, 0.42, angle=0)                                               # torso leaning forward
    hx, hy = rot([(0, -520)], piv[0], piv[1], tilt)[0]
    c.grad("ellipse", [hx - 70, hy - 70, hx + 70, hy + 70], skin_a, skin_b, 0.45, radial=(0.35, 0.3))  # head
    c.grad("ellipse", [piv[0] - 170, piv[1] - 110, piv[0] + 140, piv[1] + 75], skin_a, skin_b, 0.42, radial=(0.4, 0.3))  # buttock
    pel = [(-90, -150), (30, -170), (95, -75), (85, -10), (30, 30), (-45, 28), (-100, -50)]
    bone_poly(c, rot(pel, piv[0], piv[1], tilt * 0.6), 1, 21)                                          # pelvis rotates with the torso
    ix, iy = rot([(-30, 25)], piv[0], piv[1], tilt * 0.6)[0]
    c.glow(ix, iy, 26, YELLOW, 0.8); c.grad("ellipse", [ix - 26, iy - 26, ix + 26, iy + 26], hexrgb("#FFF6B0"), hexrgb("#F2B700"), 1, radial=(0.35, 0.3))
    squeeze = seg(tilt, math.radians(22), math.radians(38))
    nerve = [rot([(-150, -120)], piv[0], piv[1], tilt * 0.6)[0], (ix + 20, iy + 30), (600, lerp(1095, 1112, squeeze)), (760, 1110), (840, lerp(1060, 1100, squeeze))]
    wN = int(lerp(16, 8, squeeze))
    c.line(nerve, alpha(NERVE, 0.25), wN + 18)                                                          # nerve glow
    c.line(nerve, NERVE, wN); c.line(nerve, alpha(hexrgb("#FFFFFF"), 0.5), max(2, wN // 4))
    if squeeze > 0.2:
        rnd = random.Random(int(t * 15))                                                                # tingling sparks
        for _ in range(8):
            bx, by = 690 + rnd.uniform(-90, 90), 1090 + rnd.uniform(-70, 20); L = 28
            c.line([(bx, by), (bx + 10, by - L / 2), (bx - 6, by - L), (bx + 6, by - 1.4 * L)], alpha(YELLOW, squeeze), 5)
        c.glow(700, 1080, 70, YELLOW, 0.5 * squeeze)
        label(c, 780, 880, "hormigueo", ease(seg(t, d * 0.55, d * 0.7)), YELLOW, 46)
    c.text(300, 1290, "atrás", 34, alpha(TEXT, 0.7), "Regular"); c.text(830, 1290, "adelante", 34, alpha(TEXT, 0.7), "Regular")
    title(c, "NERVIO PUDENDO", t)

def icon_width(c, x, y, a):
    c.circle(x - 30, y, 14, alpha(YELLOW, a)); c.circle(x + 30, y, 14, alpha(YELLOW, a))
    c.line([(x - 55, y + 34), (x + 55, y + 34)], alpha(TEXT, a), 6)
    c.poly([(x - 60, y + 34), (x - 44, y + 24), (x - 44, y + 44)], alpha(TEXT, a)); c.poly([(x + 60, y + 34), (x + 44, y + 24), (x + 44, y + 44)], alpha(TEXT, a))

def icon_shorts(c, x, y, a):
    c.poly([(x - 45, y - 40), (x + 45, y - 40), (x + 55, y + 40), (x + 8, y + 40), (x, y), (x - 8, y + 40), (x - 55, y + 40)], alpha(TEXT, a))
    c.ellipse([x - 22, y - 25, x + 22, y + 15], alpha(SALT, a))

def s07(c, t, d):
    st = (0.0, d * 0.3, d * 0.58)
    step_card(c, 740, "1", "Sillín a tu medida", "del ancho de tus isquiones", ease(seg(t, st[0], st[0] + 0.4)), icon_width)
    step_card(c, 1000, "2", "Short acolchado", "con badana", ease(seg(t, st[1], st[1] + 0.4)), icon_shorts)
    step_card(c, 1260, "3", "Ponte de pie", "cada 10–15 min", ease(seg(t, st[2], st[2] + 0.4)),
              lambda c, x, y, a: icon_timer(c, x, y, a, seg(t, st[2] + 0.3, d)))
    hl = seg(t, st[2] + 0.5, d)
    if hl > 0: c.rrect([110, 1150, 970, 1370], 40, None, alpha(SALT, 0.9 * math.sin(hl * math.pi)), 6)
    title(c, "CÓMO ALIVIARLO", t)

def s08(c, t, d):
    a = ease(seg(t, 0, 0.5)); pr = 85 + 8 * math.sin(t * 4)
    c.circle(540, 790, pr + 30 + 25 * ((t * 0.8) % 1), None, alpha(YELLOW, 0.5 * (1 - (t * 0.8) % 1) * a), 4)
    c.rrect([110, 640, 970, 1260], 50, alpha(hexrgb("#FFFFFF"), 0.08 * a), alpha(YELLOW, a), 5)
    c.circle(540, 790, pr, alpha(YELLOW, a))
    c.rrect([522, 735, 558, 845], 8, alpha(DARK, a)); c.rrect([485, 772, 595, 808], 8, alpha(DARK, a))
    c.text(540, 980, "¿El dolor dura días?", 58, alpha(TEXT, a))
    c.text(540, 1080, "Consulta a un", 46, alpha(TEXT, 0.9 * a), "Regular")
    c.text(540, 1145, "profesional", 46, alpha(TEXT, 0.9 * a), "Regular")
    title(c, "PRECAUCIÓN", t)

def step_card(c, y, num, line1, line2, a, icon):
    if a <= 0: return
    dx = (1 - a) * 80
    c.rrect([118 + dx, y - 98, 978 + dx, y + 122], 40, alpha(hexrgb("#000000"), 0.22 * a))            # card shadow
    c.grad("rrect", [110 + dx, y - 110, 970 + dx, y + 110], hexrgb("#5B2BB0"), hexrgb("#2A0E66"), 0.75 * a, angle=60, r=40)
    c.rrect([110 + dx, y - 110, 970 + dx, y + 110], 40, None, alpha(TEXT, 0.25 * a), 3)
    c.grad("ellipse", [148 + dx, y - 62, 272 + dx, y + 62], hexrgb("#9BE7FF"), hexrgb("#1E8FC9"), a, radial=(0.35, 0.3))
    c.text(210 + dx, y, num, 56, alpha(DARK, a))
    c.text(310 + dx, y - 28, line1, 52, alpha(TEXT, a), "Bold", "lm"); c.text(310 + dx, y + 34, line2, 38, alpha(TEXT, 0.8 * a), "Regular", "lm")
    icon(c, 880 + dx, y, a)

def icon_timer(c, x, y, a, t=0):
    c.circle(x, y, 46, None, alpha(TEXT, a), 6)
    c.arc([x - 46, y - 46, x + 46, y + 46], -90, -90 + 360 * clamp(t), alpha(SALT, a), 10)


def s00(c, t, d):
    """Channel intro card."""
    a = ease(seg(t, 0, 0.35)); ring = ease(seg(t, 0, 0.9)); grow = 1 + 0.04 * seg(t, 0, d)
    c.arc([540 - 230 * grow, 800 - 230 * grow, 540 + 230 * grow, 800 + 230 * grow], -90, -90 + 360 * ring, alpha(SALT, a), 14)
    c.circle(540, 800, 150 * grow, alpha(BASE, a))
    c.poly([(540, 690), (470, 830), (610, 830)], alpha(hexrgb("#FFFFFF"), a))       # simple drop/leaf mark
    c.circle(540, 830, 70, alpha(hexrgb("#FFFFFF"), a))
    c.text(540, 1130, "KE SALUD", 104, alpha(TEXT, a))
    c.text(540, 1245, "HABLE", 104, alpha(SALT, a))


def s09(c, t, d):
    b = ease(seg(t, 0, 0.5)); bounce = math.sin(seg(t, 0.4, 0.9) * math.pi) * 30
    out = 1 - seg(t, d - 0.5, d); k = b * out; x, y = 540, 900 - bounce - 14 * math.sin(t * 3)
    c.circle(x - 30, y - 70, 70, alpha(BASE, k))                                     # follow icon: person + plus
    c.ellipse([x - 150, y + 10, x + 90, y + 200], alpha(BASE, k))
    c.circle(x + 130, y + 40, 62, alpha(SALT, k))
    c.rrect([x + 122, y + 5, x + 138, y + 75], 6, alpha(DARK, k)); c.rrect([x + 95, y + 32, x + 165, y + 48], 6, alpha(DARK, k))
    c.text(540, 1190, "SÍGUENOS", 96, alpha(TEXT, k))
    c.text(540, 1285, "para más datos saludables", 46, alpha(TEXT, 0.85 * k), "Regular")


SCENES = {"S00": s00, "S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05, "S06": s06,
          "S07": s07, "S08": s08, "S09": s09}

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
    real = FOOTAGE_ON and sc["scene_id"] in FOOTAGE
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
    ap.add_argument("--footage", action="store_true", help="use real Mixkit clips for intro, S01 and outro")
    args = ap.parse_args()
    global CAMERA, FOOTAGE_ON; CAMERA = args.camera; FOOTAGE_ON = args.footage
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
