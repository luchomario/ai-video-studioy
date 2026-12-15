#!/usr/bin/env python3
"""Compositor for the "continuous 3D anatomy zoom" style.

Joins the AI clips (assets/ai/C1_01.mp4..C7_01.mp4, 1080x1920) end to end at 30 fps and burns in:
  - anatomy labels (white box + leader line + dot, anchor interpolated across its window),
  - word-highlighted captions from voiceover/narracion_palabras.json (chunks in subtitles/narracion.srt),
  - a small channel bug in the first seconds.
Audio is muxed from the given mix.

  python3 render_zoom.py --out renders/v01/master_v01_subtitulado.mp4 --audio voiceover/mezcla_v01.m4a
  python3 render_zoom.py --out renders/v01/master_v01_limpio.mp4 --audio voiceover/mezcla_v01.m4a --no-captions
  python3 render_zoom.py --still 16.5 --out /tmp/x.png      # one frame, for layout checks
"""
import argparse, json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
CLIPS = [HERE / f"assets/ai/C{i}_01.mp4" for i in range(1, 8)]  # Kling clips as registered by ai_assets.py
FONT = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
YELLOW = (255, 214, 64)

def font(size, bold=False):
    for p in ((FONT_B if bold else FONT), FALLBACK):
        try: return ImageFont.truetype(p, size)
        except OSError: pass
    return ImageFont.load_default()

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3

# (t_in, t_out, text, box_xy (top-left), anchor_start, anchor_end). Global seconds, 1080x1920 coords.
LABELS = []  # filled in from label_positions.json if present
LP = HERE / "label_positions.json"
if LP.exists():
    LABELS = [tuple(x) for x in json.loads(LP.read_text(encoding="utf-8"))]

def draw_label(d, t, lab):
    t0, t1, text, (bx, by), a0, a1 = lab
    if not (t0 <= t < t1): return
    a = min(ease((t - t0) / 0.3), ease((t1 - t) / 0.3))
    k = clamp((t - t0) / max(0.01, t1 - t0))
    ax, ay = a0[0] + (a1[0] - a0[0]) * k, a0[1] + (a1[1] - a0[1]) * k
    f = font(42); tw = d.textlength(text, font=f); pad = 22; bh = 68
    cx, cy = bx + tw / 2 + pad, by + bh / 2
    # leader line from the box edge nearest the anchor
    sx = bx + tw + 2 * pad if ax > bx + tw + 2 * pad else (bx if ax < bx else cx)
    sy = by + bh if ay > by + bh else (by if ay < by else cy)
    A = int(255 * a)
    d.line([(sx, sy), (ax, ay)], fill=(255, 255, 255, A), width=3)
    d.ellipse([ax - 11, ay - 11, ax + 11, ay + 11], outline=(255, 255, 255, A), width=4)
    d.ellipse([ax - 5, ay - 5, ax + 5, ay + 5], fill=(255, 255, 255, A))
    d.rounded_rectangle([bx, by, bx + tw + 2 * pad, by + bh], 14, fill=(246, 244, 238, int(235 * a)))
    d.text((bx + pad, cy), text, font=f, fill=(38, 38, 42, A), anchor="lm")

def load_caps():
    words = json.loads((HERE / "voiceover/narracion_palabras.json").read_text(encoding="utf-8"))
    def sec(x):
        h, m, rest = x.split(":"); s_, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s_) + int(ms) / 1000
    caps, k = [], 0
    for block in (HERE / "subtitles/narracion.srt").read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.strip().splitlines(); a, b = (sec(v.strip()) for v in lines[1].split("-->"))
        n = len(" ".join(lines[2:]).split()); caps.append((a, b, words[k:k + n])); k += n
    assert k == len(words), "SRT words do not match narracion_palabras.json"
    return caps

def draw_caps(d, caps, t, size=56):
    cur = next((c for c in caps if c[0] <= t < c[1]), None)
    if not cur: return
    f = font(size, True); space = d.textlength(" ", font=f)
    ws = [(w, d.textlength(w["text"], font=f)) for w in cur[2]]
    lines, line, lw = [], [], 0
    for w, wl in ws:
        if line and lw + space + wl > 860: lines.append((line, lw)); line, lw = [], 0
        line.append((w, wl)); lw += (space if len(line) > 1 else 0) + wl
    lines.append((line, lw))
    y0 = 1450 - (len(lines) - 1) * 38
    for li, (line, lw) in enumerate(lines):
        y = y0 + li * 76; x = 540 - lw / 2
        d.rounded_rectangle([x - 24, y - 42, x + lw + 24, y + 42], 18, fill=(0, 0, 0, 170))
        for w, wl in line:
            hot = w["start"] - 0.02 <= t < w["end"] + 0.05
            d.text((x, y), w["text"], font=f, fill=YELLOW + (255,) if hot else (255, 255, 255, 255), anchor="lm")
            x += wl + space

def draw_bug(d, t):
    """Channel name, top-left, first 3 s."""
    if t > 3.2: return
    a = min(ease(t / 0.4), ease((3.2 - t) / 0.4)); A = int(255 * a)
    f = font(44, True); tw = d.textlength("Ke salud hable", font=f)
    d.rounded_rectangle([60, 150, 60 + tw + 48, 226], 20, fill=(0, 0, 0, int(150 * a)))
    d.text((84, 188), "Ke salud hable", font=f, fill=(255, 255, 255, A), anchor="lm")

def overlay(frame, t, caps):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for lab in LABELS: draw_label(d, t, lab)
    draw_bug(d, t)
    if caps: draw_caps(d, caps, t)
    return Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")

def base_stream():
    """All clips joined, 30 fps, 1080x1920; C7 slightly zoomed toward the left to hide a stray arm."""
    inputs = sum((["-i", str(c)] for c in CLIPS), [])
    parts = []
    for i in range(len(CLIPS)):
        crop = "crop=iw/1.12:ih/1.12:0:(ih-ih/1.12)/2," if i == 6 else ""
        parts.append(f"[{i}:v]{crop}scale={W}:{H}:flags=lanczos,fps={FPS},setsar=1,format=rgb24[v{i}]")
    fc = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(len(CLIPS))) + f"concat=n={len(CLIPS)}:v=1:a=0[out]"
    return ["ffmpeg", "-nostdin", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--audio")
    ap.add_argument("--no-captions", action="store_true"); ap.add_argument("--still", type=float)
    a = ap.parse_args()
    caps = None if a.no_captions else load_caps()
    src = subprocess.Popen(base_stream(), stdout=subprocess.PIPE)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    enc = None
    if a.still is None:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        if a.audio: cmd += ["-i", a.audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n, size = 0, W * H * 3
    while True:
        buf = src.stdout.read(size)
        if len(buf) < size: break
        t = n / FPS
        if a.still is not None:
            if t >= a.still:
                overlay(Image.frombytes("RGB", (W, H), buf), t, caps).save(out); src.kill(); return
        else:
            enc.stdin.write(overlay(Image.frombytes("RGB", (W, H), buf), t, caps).tobytes())
        n += 1
    src.wait()
    if enc: enc.stdin.close(); enc.wait(); print(out, f"{n} frames, {n / FPS:.2f} s")

if __name__ == "__main__":
    main()
