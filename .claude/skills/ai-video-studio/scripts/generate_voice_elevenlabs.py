#!/usr/bin/env python3
"""Generate narration with ElevenLabs using environment variables (no SDK required)."""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text_file", help="UTF-8 text file containing the approved narration")
    parser.add_argument("output", help="Output audio path, e.g. voiceover/narration.mp3")
    parser.add_argument("--model", default=os.getenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2"))
    parser.add_argument("--format", default="mp3_44100_128")
    args = parser.parse_args()

    api_key = os.getenv("ELEVENLABS_API_KEY")
    voice_id = os.getenv("ELEVENLABS_VOICE_ID")
    if not api_key or not voice_id:
        sys.exit("Missing ELEVENLABS_API_KEY or ELEVENLABS_VOICE_ID environment variable.")

    text_path = Path(args.text_file)
    if not text_path.is_file():
        sys.exit(f"Narration file not found: {text_path}")
    narration = text_path.read_text(encoding="utf-8").strip()
    if not narration:
        sys.exit("Narration file is empty.")

    query = urllib.parse.urlencode({"output_format": args.format})
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?{query}"
    body = json.dumps({"text": narration, "model_id": args.model}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            audio = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        sys.exit(f"ElevenLabs API error {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        sys.exit(f"Network error: {exc}")

    if not audio:
        sys.exit("ElevenLabs returned an empty audio response.")
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(audio)
    print(f"Saved narration: {output.resolve()} ({len(audio)} bytes)")


if __name__ == "__main__":
    main()
