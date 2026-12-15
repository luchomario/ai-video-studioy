#!/usr/bin/env bash
# Downloads the Mixkit clips and music used in this video (Mixkit free licences; raw files are not committed).
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p assets/footage; cd assets/footage
for id in 23288 51399; do
  [ -s "$id.mp4" ] || curl -sfL -o "$id.mp4" "https://assets.mixkit.co/videos/$id/$id-1080.mp4" || curl -sfL -o "$id.mp4" "https://assets.mixkit.co/videos/$id/$id-720.mp4"
done
[ -s music_588.mp3 ] || curl -sfL -o music_588.mp3 "https://assets.mixkit.co/music/588/588.mp3"
ls -la
