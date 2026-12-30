#!/usr/bin/env python3
"""Synthesise a royalty-free soundtrack (Christmas survey project: bright, festive major key) (music bed + transition whooshes) and mix it under the voice.

  python3 make_sound.py --voice voiceover/narracion_master.m4a --out voiceover/mezcla_v04.m4a

Everything is generated here with numpy, so there are no third-party licences. The music ducks
under the voice (sidechain) and the mix is normalised to -14 LUFS for TikTok/Reels.
"""
import argparse, json, subprocess, sys, tempfile, wave
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SR = 48000

def note(n):  # MIDI number -> Hz
    return 440.0 * 2 ** ((n - 69) / 12)

def env(n, a, r):
    e = np.ones(n, np.float32); ai, ri = min(int(a * SR), n // 2), min(int(r * SR), n // 2)
    e[:ai] = np.linspace(0, 1, ai); e[-ri:] *= np.linspace(1, 0, ri); return e

def lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR); y = np.empty_like(x); acc = 0.0
    for i in range(len(x)): acc = (1 - a) * x[i] + a * acc; y[i] = acc
    return y

def music(total, bpm=112):
    n = int(total * SR); out = np.zeros((n, 2), np.float32); t = np.arange(n) / SR
    beat = 60 / bpm; bar = 4 * beat
    chords = [[48, 52, 55], [45, 48, 52], [41, 45, 48], [43, 47, 50]]  # C Am F G: alegre, navideño
    for b in range(int(total / bar) + 1):
        ch = chords[b % 4]; s0 = int(b * bar * SR); s1 = min(n, int((b + 1) * bar * SR) + int(0.3 * SR))
        if s0 >= n: break
        tt = t[s0:s1] - b * bar; e = env(s1 - s0, 0.4, 0.6)
        for k, m in enumerate(ch):  # warm pad: two detuned sines per voice, panned apart
            for det, pan in ((-0.12, 0.3), (0.12, 0.7)):
                f = note(m + det / 100 * 12)
                w = 0.05 * e * (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt))
                out[s0:s1, 0] += w * (1 - pan); out[s0:s1, 1] += w * pan
        bass = note(ch[0] - 12)
        for q in range(4):  # soft bass pulse on each beat
            p0 = s0 + int(q * beat * SR); p1 = min(n, p0 + int(beat * 0.9 * SR))
            if p0 >= n: break
            tb = np.arange(p1 - p0) / SR
            w = 0.09 * np.exp(-tb * 5) * np.sin(2 * np.pi * bass * tb); out[p0:p1] += w[:, None]
        for q in range(8):  # pluck arpeggio on eighth notes
            p0 = s0 + int(q * beat / 2 * SR); p1 = min(n, p0 + int(0.5 * SR))
            if p0 >= n: break
            m = ch[[0, 1, 2, 1][q % 4]] + 12; tp = np.arange(p1 - p0) / SR
            f0 = note(m + 12)  # glockenspiel-like bell: inharmonic partials, fast decay
            w = 0.05 * np.exp(-tp * 7) * (np.sin(2 * np.pi * f0 * tp) + 0.35 * np.sin(2 * np.pi * f0 * 2.76 * tp) * np.exp(-tp * 12))
            pan = 0.35 if q % 2 else 0.65; out[p0:p1, 0] += w * (1 - pan); out[p0:p1, 1] += w * pan
        for q in range(4):  # very light shaker on off-beats for movement
            p0 = s0 + int((q + 0.5) * beat * SR); p1 = min(n, p0 + int(0.06 * SR))
            if p0 >= n: break
            rng = np.random.default_rng(b * 8 + q)
            nz = rng.standard_normal(p1 - p0); nz = nz - lowpass(nz.astype(np.float32), 6000)  # bright, sleigh-bell-like shake
            out[p0:p1] += (0.05 * nz * np.linspace(1, 0, p1 - p0))[:, None]
    for ch in range(2): out[:, ch] = lowpass(out[:, ch], 9000)
    fade = min(n, int(1.5 * SR)); out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    out[: int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))[:, None]
    return out

def whoosh(dur=0.45, seed=0):
    n = int(dur * SR); rng = np.random.default_rng(seed); x = rng.standard_normal(n).astype(np.float32)
    shape = np.sin(np.linspace(0, np.pi, n)) ** 2
    # sweep a one-pole lowpass upward so the noise "rushes" past
    y = np.empty_like(x); acc = 0.0
    for i in range(n):
        fc = 300 + 5000 * (i / n); a = np.exp(-2 * np.pi * fc / SR); acc = (1 - a) * x[i] + a * acc; y[i] = acc
    y = y / (np.abs(y).max() + 1e-9) * shape * 0.35
    pan = np.linspace(0.2, 0.8, n)
    return np.stack([y * (1 - pan), y * pan], 1)

def write_wav(path, x):
    x = np.clip(x, -1, 1); pcm = (x * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--voice", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--music", help="real music file to use instead of the synthesised bed (e.g. a Mixkit track)")
    ap.add_argument("--music-start", type=float, default=0.0, help="second of the track where the bed starts")
    args = ap.parse_args()
    out = HERE / args.out
    if out.exists(): sys.exit(f"Refusing to overwrite {out}")
    scenes = json.loads((HERE / "scenes.json").read_text(encoding="utf-8"))["scenes"]
    total = sum(s["duration_seconds"] for s in scenes)
    mus = music(total); sfx = np.zeros_like(mus)
    for i, s in enumerate(scenes[1:], 1):  # whoosh centred on each cut
        w = whoosh(seed=i) * 0.7; p0 = max(0, int((s["start_seconds"] - 0.25) * SR)); p1 = min(len(sfx), p0 + len(w))
        sfx[p0:p1] += w[: p1 - p0]
    tmp = Path(tempfile.mkdtemp())
    write_wav(tmp / "sfx.wav", sfx)
    if args.music:  # trim, level to a quiet bed and fade out with the video
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(args.music_start), "-i", str(HERE / args.music),
                        "-t", f"{total:.3f}", "-af", f"acompressor=threshold=-22dB:ratio=4:attack=5:release=200,loudnorm=I=-26:TP=-6,afade=t=in:d=0.3,"
                        f"afade=t=out:st={total - 1.5:.3f}:d=1.5", "-ar", "48000", "-ac", "2", str(tmp / "music.wav")],
                       check=True)
    else:
        write_wav(tmp / "music.wav", mus)
    fc = ("[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[v][sc0];[sc0]apad[sc];"  # padded key so the music keeps going after the voice
          
          "[1:a][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[mduck];"
          "[mduck]volume=0.55[m];[2:a]volume=0.5[s];"
          "[v][m][s]amix=inputs=3:normalize=0:duration=longest,apad,"
          f"loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{total:.3f}[a]")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(HERE / args.voice), "-i", str(tmp / "music.wav"),
           "-i", str(tmp / "sfx.wav"), "-filter_complex", fc, "-map", "[a]", "-c:a", "aac", "-b:a", "192k",
           "-ar", "48000", str(out)]
    subprocess.run(cmd, check=True); print(out)

if __name__ == "__main__":
    main()
