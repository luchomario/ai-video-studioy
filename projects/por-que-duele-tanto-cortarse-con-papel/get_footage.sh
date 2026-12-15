#!/usr/bin/env bash
# Downloads the Mixkit music bed (Mixkit Stock Music Free License; raw file not committed).
# The AI images and clips are committed in assets/ai/ (see manifest.json).
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p assets/footage; cd assets/footage
[ -s music_588.mp3 ] || curl -sfL -o music_588.mp3 "https://assets.mixkit.co/music/588/588.mp3"
ls -la
