#!/usr/bin/env python3
"""Basic technical validation for a rendered MP4 using ffprobe."""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", help="Path to rendered video")
    p.add_argument("--min-seconds", type=float, default=20)
    p.add_argument("--max-seconds", type=float, default=60)
    args = p.parse_args()
    path = Path(args.video)
    if not path.is_file():
        sys.exit(f"ERROR: file not found: {path}")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        sys.exit("ERROR: ffprobe not found. Install FFmpeg and add it to PATH.")
    cmd = [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        sys.exit(result.stderr or "ffprobe failed")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0))
    errors = []
    if not video: errors.append("No video stream")
    else:
        if (video.get("width"), video.get("height")) != (1080, 1920): errors.append(f"Expected 1080x1920, got {video.get('width')}x{video.get('height')}")
        if video.get("codec_name") != "h264": errors.append(f"Expected H.264, got {video.get('codec_name')}")
    if not audio: errors.append("No audio stream")
    if not args.min_seconds <= duration <= args.max_seconds: errors.append(f"Duration {duration:.2f}s outside {args.min_seconds}-{args.max_seconds}s")
    print(f"File: {path}\nDuration: {duration:.2f}s\nVideo: {video.get('codec_name') if video else 'MISSING'} {video.get('width') if video else ''}x{video.get('height') if video else ''}\nAudio: {audio.get('codec_name') if audio else 'MISSING'}")
    if errors:
        print("\nQC: NEEDS CORRECTIONS")
        for e in errors: print(f"- {e}")
        sys.exit(1)
    print("\nQC: TECHNICAL CHECKS PASSED (visual/audio review still required)")

if __name__ == "__main__": main()
