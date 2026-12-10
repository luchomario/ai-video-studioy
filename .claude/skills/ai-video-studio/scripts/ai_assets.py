#!/usr/bin/env python3
"""Store, normalise and track AI-generated (or stock) assets for a project.

  # download a generated clip/image, make a 1080x1920 30 fps version and log it
  python3 ai_assets.py add --project projects/<slug> --scene S01 --kind video \\
      --url "<result url>" --model kling-2.5-turbo --credits 2121 \\
      --prompt "..." --flow-url "<flow url>"

  # register a file you already have (e.g. downloaded by hand)
  python3 ai_assets.py add --project projects/<slug> --scene S03 --kind image --file shot.png --model ...

  python3 ai_assets.py list   --project projects/<slug>   # shots, files and credits
  python3 ai_assets.py budget --project projects/<slug>   # total credits spent

Files go to <project>/assets/ai/. The manifest is <project>/assets/ai/manifest.json.
Nothing is overwritten: each new file gets the next free number.
"""
import argparse, datetime, json, shutil, subprocess, sys, urllib.request
from pathlib import Path

W, H, FPS = 1080, 1920, 30
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}

def manifest_path(project):
    return Path(project) / "assets" / "ai" / "manifest.json"

def load(project):
    p = manifest_path(project)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"assets": []}

def save(project, data):
    p = manifest_path(project); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def next_name(folder, stem, ext):
    n = 1
    while (folder / f"{stem}_{n:02d}{ext}").exists(): n += 1
    return folder / f"{stem}_{n:02d}{ext}"

def guess_ext(url, kind):
    suffix = Path(url.split("?")[0]).suffix.lower()
    if suffix in VIDEO_EXT | IMAGE_EXT: return suffix
    return ".mp4" if kind == "video" else ".png"

def vertical_filter(cx):
    """Centre-crop to 9:16 (cx = horizontal centre 0..1), then scale to 1080x1920."""
    return (f"crop='min(iw,ih*9/16)':'min(ih,iw*16/9)':'(iw-min(iw,ih*9/16))*{cx}':'(ih-min(ih,iw*16/9))/2',"
            f"scale={W}:{H}:flags=lanczos,setsar=1")

def normalise(src, kind, cx):
    out = src.with_name(src.stem + "_9x16" + (".mp4" if kind == "video" else ".png"))
    if kind == "video":
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vertical_filter(cx) + f",fps={FPS}",
               "-an", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vertical_filter(cx), "-frames:v", "1", str(out)]
    subprocess.run(cmd, check=True)
    return out

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout); s = j["streams"][0]
        return {"width": s.get("width"), "height": s.get("height"),
                "duration": round(float(j.get("format", {}).get("duration", 0) or 0), 2)}
    except (ValueError, KeyError, IndexError):
        return {}

def cmd_add(a):
    if not shutil.which("ffmpeg"): sys.exit("ERROR: FFmpeg is required")
    folder = Path(a.project) / "assets" / "ai"; folder.mkdir(parents=True, exist_ok=True)
    if a.url:
        dst = next_name(folder, a.scene, guess_ext(a.url, a.kind))
        req = urllib.request.Request(a.url, headers={"User-Agent": "ai-video-studio/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, open(dst, "wb") as f: shutil.copyfileobj(r, f)
    elif a.file:
        src = Path(a.file)
        if not src.is_file(): sys.exit(f"ERROR: file not found: {src}")
        dst = next_name(folder, a.scene, src.suffix.lower()); shutil.copy2(src, dst)
    else:
        sys.exit("ERROR: give --url or --file")
    norm = normalise(dst, a.kind, a.crop_x)
    data = load(a.project)
    entry = {"scene": a.scene, "kind": a.kind, "source": a.source, "model": a.model, "prompt": a.prompt,
             "credits": a.credits, "flow_url": a.flow_url, "licence": a.licence,
             "original": dst.relative_to(a.project).as_posix(), "vertical": norm.relative_to(a.project).as_posix(),
             "probe": probe(norm), "created": datetime.date.today().isoformat()}
    data["assets"].append(entry); save(a.project, data)
    print(json.dumps(entry, indent=2, ensure_ascii=False))

def cmd_list(a):
    for e in load(a.project)["assets"]:
        print(f"{e['scene']:5} {e['kind']:5} {e.get('model') or e.get('source'):28} "
              f"{e.get('credits') or 0:>8} cr  {e['vertical']}")

def cmd_budget(a):
    assets = load(a.project)["assets"]; total = sum(e.get("credits") or 0 for e in assets)
    print(f"{len(assets)} assets, {total:,.0f} credits")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("--project", required=True); p.add_argument("--scene", required=True)
    p.add_argument("--kind", choices=["video", "image"], required=True)
    p.add_argument("--url"); p.add_argument("--file")
    p.add_argument("--source", default="elevenlabs-creative", help="elevenlabs-creative, mixkit, pexels, ...")
    p.add_argument("--model"); p.add_argument("--prompt"); p.add_argument("--credits", type=float)
    p.add_argument("--flow-url"); p.add_argument("--licence", help="licence name, for stock assets")
    p.add_argument("--crop-x", type=float, default=0.5, help="horizontal crop centre 0..1 for landscape sources")
    p.set_defaults(fn=cmd_add)
    for name, fn in (("list", cmd_list), ("budget", cmd_budget)):
        q = sub.add_parser(name); q.add_argument("--project", required=True); q.set_defaults(fn=fn)
    a = ap.parse_args(); a.fn(a)

if __name__ == "__main__":
    main()
