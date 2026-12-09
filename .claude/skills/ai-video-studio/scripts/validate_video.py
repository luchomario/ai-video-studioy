#!/usr/bin/env python3
"""Basic technical validation for a rendered MP4 using ffprobe."""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

def parse_rate(rate):
    """Convert an ffprobe rate such as '30/1' or '30000/1001' to a float."""
    try:
        num, _, den = str(rate).partition("/")
        num, den = float(num), float(den or 1)
        return num / den if den else 0.0
    except ValueError:
        return 0.0

def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", help="Path to rendered video")
    p.add_argument("--min-seconds", type=float, default=20)
    p.add_argument("--max-seconds", type=float, default=60)
    p.add_argument("--fps", type=float, default=30, help="Expected frame rate (default 30)")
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
        fps = parse_rate(video.get("avg_frame_rate")) or parse_rate(video.get("r_frame_rate"))
        if abs(fps - args.fps) > 0.01: errors.append(f"Expected {args.fps:g} fps, got {fps:.3f} fps")
    if not audio: errors.append("No audio stream")
    elif audio.get("codec_name") != "aac": errors.append(f"Expected AAC audio, got {audio.get('codec_name')}")
    if not args.min_seconds <= duration <= args.max_seconds: errors.append(f"Duration {duration:.2f}s outside {args.min_seconds}-{args.max_seconds}s")
    fps_text = f"{parse_rate(video.get('avg_frame_rate')) or parse_rate(video.get('r_frame_rate')):.3f} fps" if video else ""
    print(f"File: {path}\nDuration: {duration:.2f}s\nVideo: {video.get('codec_name') if video else 'MISSING'} {video.get('width') if video else ''}x{video.get('height') if video else ''} {fps_text}\nAudio: {audio.get('codec_name') if audio else 'MISSING'}")
    if errors:
        print("\nQC: NEEDS CORRECTIONS")
        for e in errors: print(f"- {e}")
        sys.exit(1)
    print("\nQC: TECHNICAL CHECKS PASSED (visual/audio review still required)")

if __name__ == "__main__": main()
