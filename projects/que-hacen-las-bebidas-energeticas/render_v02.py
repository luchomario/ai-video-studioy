#!/usr/bin/env python3
"""v02 of "Qué le hace una bebida energética a tu cuerpo": the user's Gemini images (assets/gemini/IMG1-11)
as backgrounds with slow Ken Burns moves, plus the v01 neon overlays, a phase label and burned-in captions.

  python3 render_v02.py --out renders/v02/master_v02_subtitulado.mp4 --audio voiceover/mezcla_v01.m4a \
      --captions subtitles/narracion.srt --stills renders/v02/stills

Reuses the drawing engine of render_motion.py (v01). Same timings (scenes.json) and the same narration.
Never overwrites an existing render.
"""
import argparse, json, math, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import render_motion as rm
from render_motion import (W, H, FPS, SS, Canvas, hexrgb, alpha, ease, ease_io, seg, lerp, clamp, title, chip,
                           counter, receptor, tip_row, moon, TEXT, NEON, LIME, AMBER, RED, BLUE, INK)

HERE = Path(__file__).resolve().parent
IMG = HERE / "assets/gemini"
_img = {}

def load(name):
    """Gemini image -> supersampled 9:16 canvas size, 8 % larger so the Ken Burns move never shows an edge."""
    if name not in _img:
        im = Image.open(IMG / f"{name}.jpg").convert("RGB")
        if name == "IMG10":  # soften the tiny monitor brand mark on the stand
            box = (480, 752, 545, 790); im.paste(im.crop(box).filter(ImageFilter.GaussianBlur(6)), box[:2])
        k = 1.08; _img[name] = im.resize((int(W * SS * k), int(H * SS * k)), Image.LANCZOS)
    return _img[name]

def kb(name, p, zin=True, dx=0.0, dy=0.0, dark=0.0):
    """Ken Burns frame of an image at progress p (0..1): slow push-in (or pull-out) plus a small drift."""
    big = load(name); bw, bh = big.size; w, h = W * SS, H * SS
    z = lerp(1.0, 1.07, ease_io(p)) if zin else lerp(1.07, 1.0, ease_io(p))
    cw, ch = bw / 1.08 / z * 1.0, bh / 1.08 / z * 1.0
    cx = bw / 2 + dx * bw * (ease_io(p) - 0.5); cy = bh / 2 + dy * bh * (ease_io(p) - 0.5)
    x0 = clamp(cx - cw / 2, 0, bw - cw); y0 = clamp(cy - ch / 2, 0, bh - ch)
    fr = big.transform((w, h), Image.AFFINE, (cw / w, 0, x0, 0, ch / h, y0), Image.BICUBIC)
    if dark > 0: fr = Image.blend(fr, Image.new("RGB", fr.size, (0, 0, 0)), dark)
    return fr

def shade(img, top=0.55, bottom=0.6):
    """Darken top and bottom bands so titles and captions stay readable over a photo."""
    w, h = img.size; m = Image.new("L", (1, 256))
    for i in range(256):
        y = i / 255; v = max(0, (0.32 - y) / 0.32) * top + max(0, (y - 0.62) / 0.38) * bottom
        m.putpixel((0, i), int(255 * clamp(v)))
    return Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, m.resize((w, h), Image.BILINEAR))

def mix(a, b, k):
    return a if k <= 0 else b if k >= 1 else Image.blend(a, b, ease_io(k))

def phase(c, s, a=1.0):
    """Time-of-effect label, top left, under the platform UI zone."""
    if a <= 0.01: return
    w = c.text_w(s, 36, "Black") + 70
    c.rrect([60, 230, 60 + w, 300], 35, alpha(NEON, a)); c.circle(92, 265, 9, alpha(INK, a))
    c.text(112, 265, s, 36, alpha(INK, a), "Black", "lm")

# ---------------- scenes: (background, overlays) ----------------
def b01(t, d): return shade(kb("IMG1", t / d, True), 0.6, 0.5)
def o01(c, t, d): title(c, "¿QUÉ LE HACE A TU CUERPO?", t)

def b02(t, d):
    a = kb("IMG1", t / d, False, dark=0.25); b = kb("IMG5", seg(t, 3.3, d), True, dark=0.15)
    return shade(mix(a, b, seg(t, 3.3, 3.9)), 0.65, 0.6)
def o02(c, t, d):
    title(c, "1 LATA DE 250 ml", t)
    k1 = ease(seg(t, 1.5, 2.0)); counter(c, 400, 600, 80 * ease(seg(t, 1.5, 2.4)), "mg", "cafeína", k1, NEON)
    k2 = ease(seg(t, 3.4, 3.9)); counter(c, 860, 600, 27 * ease(seg(t, 3.4, 4.3)), "g", "azúcar", k2, AMBER)
    k3 = ease(seg(t, 5.4, 5.9))
    if k3 > 0:
        c.rrect([110, 1220, 970, 1350], 30, alpha(hexrgb("#000000"), 0.7 * k3))
        c.text(140, 1250, "Ideal OMS al día: 25 g", 38, alpha(TEXT, k3), "SemiBold", "lm")
        bx0, bx1, by = 140, 900, 1305; ideal = bx0 + (bx1 - bx0) * 25 / 30
        c.rrect([bx0, by - 18, bx1, by + 18], 18, alpha(hexrgb("#1E2A20"), k3))
        fill = ease(seg(t, 5.8, 7.2)) * 27 / 30
        c.rrect([bx0, by - 18, bx0 + (bx1 - bx0) * fill, by + 18], 18, alpha(AMBER, k3))
        if fill > 25 / 30: c.rrect([ideal, by - 18, bx0 + (bx1 - bx0) * fill, by + 18], 10, alpha(RED, k3))
        c.line([(ideal, by - 34), (ideal, by + 34)], alpha(TEXT, k3), 5)
        over = ease(seg(t, 7.2, 7.7))
        if over > 0: c.text(940, 1250, "¡1 lata lo supera!", 38, alpha(RED, over), "Bold", "rm")

def b03(t, d):
    a = kb("IMG2", seg(t, 0, 2.6), True, dark=0.1); b = kb("IMG6", seg(t, 2.0, d), True, dark=lerp(0.0, 0.35, seg(t, 2.6, 3.2)))
    return shade(mix(a, b, seg(t, 2.0, 2.6)), 0.6, 0.6)
def o03(c, t, d):
    title(c, "EN TU SANGRE", t)
    phase(c, "MINUTO 0", ease(seg(t, 0.2, 0.5)) * (1 - seg(t, 4.0, 4.2)))
    phase(c, "15 MIN – 2 H", ease(seg(t, 4.2, 4.5)))
    a = ease(seg(t, 2.6, 3.0))
    if a <= 0: return
    X0, X1, Y0, Y1 = 150, 940, 1180, 640
    c.rrect([100, 580, 980, 1300], 36, alpha(hexrgb("#000000"), 0.62 * a))
    c.line([(X0, Y1 - 20), (X0, Y0), (X1, Y0)], alpha(TEXT, 0.8 * a), 4)
    c.text(X0 + 10, Y1 - 30, "cafeína en sangre", 32, alpha(TEXT, 0.8 * a), "SemiBold", "lm")
    for hh in range(6): c.text(X0 + (X1 - X0) * hh / 5, Y0 + 40, f"{hh} h", 32, alpha(TEXT, 0.7 * a), "SemiBold")
    def conc(h):
        ka, ke = 3.0, math.log(2) / 5
        return (math.exp(-ke * h) - math.exp(-ka * h)) / 0.82
    k = ease(seg(t, 4.2, 4.8))
    if k > 0:
        xa, xb = X0 + (X1 - X0) * 0.25 / 5, X0 + (X1 - X0) * 2 / 5
        c.rrect([xa, Y1, xb, Y0], 12, alpha(NEON, 0.18 * k)); c.rrect([xa, Y1, xb, Y0], 12, None, alpha(NEON, 0.7 * k), 3)
        c.text((xa + xb) / 2, Y0 - 84, "PICO", 44, alpha(NEON, k), "Black")
        c.text((xa + xb) / 2, Y0 - 34, "15 min – 2 h", 36, alpha(NEON, k), "Bold")
    p = ease(seg(t, 2.8, 4.4)); n = int(120 * p)
    pts = [(X0 + (X1 - X0) * (i / 120), Y0 - (Y0 - Y1 - 60) * conc(5 * i / 120)) for i in range(n + 1)]
    if len(pts) > 1:
        c.line(pts, alpha(NEON, a), 9); c.glow(pts[-1][0], pts[-1][1], 30, NEON, 0.8); c.circle(*pts[-1], 12, alpha(LIME, 1))

def b04(t, d):
    a = kb("IMG7", seg(t, 0, 4.3), True); b = kb("IMG8", seg(t, 3.8, d), True, dark=0.05)
    return shade(mix(a, b, seg(t, 3.8, 4.3)), 0.6, 0.55)
def o04(c, t, d):
    title(c, "EN TU CEREBRO", t); phase(c, "15 MIN – 2 H", 1.0)
    k = ease(seg(t, 0.6, 1.2)) * (1 - seg(t, 3.6, 3.9)); kc = ease(seg(t, 1.0, 1.8))
    if k > 0:
        c.rrect([150, 1150, 930, 1390], 30, alpha(hexrgb("#000000"), 0.7 * k))
        c.text(540, 1185, "receptores de adenosina", 34, alpha(TEXT, 0.9 * k), "SemiBold")
        for x in (300, 460, 620, 780): receptor(c, x, 1290, k, "caf", kc)
        for i, x in enumerate((380, 540, 700)):
            ph = seg(t, 1.6 + 0.3 * i, 3.2 + 0.3 * i); yy = 1268 - 30 * math.sin(ph * math.pi)
            c.circle(x, yy, 20, alpha(BLUE, k * kc * (1 - 0.5 * ph)))
        c.text(230, 1340, "cafeína", 30, alpha(NEON, k * kc), "Bold"); c.text(860, 1340, "adenosina", 30, alpha(BLUE, k * kc), "Bold")
    chip(c, 540, 1300, "ALERTA ↑", ease(seg(t, 4.3, 4.8)), INK, 54, NEON)

def b05(t, d): return shade(kb("IMG9", t / d, False, dy=0.02, dark=0.05), 0.6, 0.6)
def o05(c, t, d):
    title(c, "¿Y EL AZÚCAR?", t); phase(c, "1.ª HORA", ease(seg(t, 0.2, 0.5)))
    chip(c, 540, 1250, "1.ª hora: MÁS cansancio", ease(seg(t, 2.6, 3.1)), AMBER, 50)
    k = ease(seg(t, 3.4, 3.9))
    if k > 0: c.text(540, 1340, "metaanálisis · 31 estudios", 34, alpha(TEXT, 0.9 * k), "SemiBold")

def b06(t, d): return shade(kb("IMG10", t / d, True, dark=0.1), 0.55, 0.6)
def o06(c, t, d):
    title(c, "5 HORAS DESPUÉS", t); phase(c, "5 HORAS", ease(seg(t, 0.2, 0.5)))
    p = ease_io(seg(t, 0.3, 2.3)); a = ease(seg(t, 0.1, 0.5)); lvl = 1 - 0.5 * p; bx0, bx1 = 170, 910
    c.rrect([120, 1110, 960, 1350], 30, alpha(hexrgb("#000000"), 0.65 * a))
    c.rrect([bx0, 1140, bx1, 1220], 40, alpha(hexrgb("#14261A"), a), alpha(NEON, 0.6 * a), 3)
    c.rrect([bx0 + 8, 1148, bx0 + 8 + (bx1 - bx0 - 16) * lvl, 1212], 32, alpha(NEON, a))
    c.rrect([370, 1150, 710, 1210], 30, alpha(hexrgb("#000000"), 0.65 * a))
    c.text(540, 1180, f"cafeína {int(round(100 * lvl))} %", 42, alpha(TEXT, a), "Black")
    k = ease(seg(t, 2.4, 2.9))
    if k > 0: c.text(540, 1295, "≈ la mitad sigue en tu sangre", 42, alpha(TEXT, k), "Bold")

def b07(t, d):
    a = kb("IMG3", seg(t, 0, 2.0), True, dark=0.1)
    if t < 1.5: return shade(a, 0.6, 0.6)
    real = rm.footage_bg({"scene_id": "S07", "duration_seconds": d}, t - 1.5)
    return shade(mix(a, real, seg(t, 1.5, 2.0)), 0.6, 0.6)
def o07(c, t, d):
    phase(c, "NOCHE", ease(seg(t, 0.1, 0.4)))
    k = ease(seg(t, 0.3, 0.8)); moon(c, 900, 560, 60, k * seg(t, 1.6, 2.2))
    chip(c, 540, 400, "por la tarde = menos sueño", k, TEXT, 46)

def b08(t, d):
    beat = 0.012 * max(0, math.sin(t * 2 * math.pi * 1.6)) ** 8
    big = kb("IMG11", t / d, True, dark=0.05); w, h = big.size; z = 1 + beat
    big = big.transform((w, h), Image.AFFINE, (1 / z, 0, w * (1 - 1 / z) / 2, 0, 1 / z, h * (1 - 1 / z) / 2), Image.BICUBIC)
    return shade(big, 0.6, 0.6)
def o08(c, t, d):
    title(c, "EN EXCESO", t, y=330); phase(c, "EN EXCESO", 0)
    chip(c, 540, 460, "≈ 1 litro", ease(seg(t, 1.1, 1.6)), AMBER, 50)
    k = ease(seg(t, 5.6, 6.1))
    if k > 0: c.text(540, 545, "en voluntarios sanos", 38, alpha(TEXT, k), "Bold")
    k1 = ease(seg(t, 2.0, 2.5)) * (1 - seg(t, 3.6, 3.9)); chip(c, 540, 1300, "presión arterial ↑", k1, RED, 48)
    chip(c, 540, 1300, "actividad eléctrica alterada", ease(seg(t, 3.9, 4.4)), NEON, 46)

def b09(t, d): return shade(kb("IMG4", t / d, True), 0.65, 0.55)
def o09(c, t, d):
    title(c, "SI LA TOMAS", t)
    tip_row(c, 600, "Con moderación", ease(seg(t, 1.0, 1.35)), ease(seg(t, 1.4, 1.8)))
    tip_row(c, 760, "Lejos de la noche", ease(seg(t, 1.9, 2.25)), ease(seg(t, 2.3, 2.7)))

def b10(t, d): return shade(kb("IMG1", t / d, False, dark=0.35), 0.75, 0.6)
def o10(c, t, d):
    b = ease(seg(t, 0, 0.5)); out = 1 - seg(t, d - 0.4, d); k = b * out
    c.text(540, 330, "KE SALUD", 110, alpha(TEXT, k), "Black")
    c.text(540, 445, "HABLE", 110, alpha(NEON, k), "Black")
    chip(c, 540, 580, "SÍGUENOS para más datos saludables", ease(seg(t, 1.8, 2.3)) * out, TEXT, 42)

SCENES = {f"S{i:02}": (globals()[f"b{i:02}"], globals()[f"o{i:02}"]) for i in range(1, 11)}

def render_scene(sc, t, caps, gt):
    bgf, ov = SCENES[sc["scene_id"]]; d = sc["duration_seconds"]
    c = Canvas(bgf(t, d)); ov(c, t, d)
    if caps: rm.captions(c, caps, gt)
    return c

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio"); ap.add_argument("--captions"); ap.add_argument("--stills")
    ap.add_argument("--still", type=float, help="only render the frame at this second to --out (PNG)")
    args = ap.parse_args()
    scenes = json.loads((HERE / "scenes.json").read_text(encoding="utf-8"))["scenes"]; total = sum(s["duration_seconds"] for s in scenes)
    caps = rm.load_captions(HERE / args.captions, HERE / "voiceover/narracion_palabras.json") if args.captions else None
    def at(gt):
        st = 0.0
        for i, s in enumerate(scenes):
            if gt < st + s["duration_seconds"] or i == len(scenes) - 1: return i, s, gt - st
            st += s["duration_seconds"]
    out = HERE / args.out; out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): sys.exit(f"Refusing to overwrite {out}; choose a new version name.")
    if args.still is not None:
        i, s, t = at(args.still); render_scene(s, t, caps, args.still).final().save(out); print(out); return
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    cmd += ["-i", str(HERE / args.audio)] if args.audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE); XF = 0.25
    stills = HERE / args.stills if args.stills else None
    if stills: stills.mkdir(parents=True, exist_ok=True)
    for f in range(round(total * FPS)):
        gt = f / FPS; i, sc, t = at(gt)
        frame = render_scene(sc, t, caps, gt).final()
        if i > 0 and t < XF:
            prev = scenes[i - 1]; pf = render_scene(prev, prev["duration_seconds"] + t, caps, gt).final()
            frame = Image.blend(pf, frame, ease_io(t / XF))
        if stills and abs(t - sc["duration_seconds"] * 0.75) <= 0.5 / FPS + 1e-6: frame.save(stills / f"{sc['scene_id']}.png")
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    if ff.wait(): sys.exit("ffmpeg failed")
    print(out)

if __name__ == "__main__":
    main()
