#!/usr/bin/env bash
# Downloads the Mixkit clips used in v05 (intro, S01 and outro) (Mixkit Stock Video Free License: free for commercial use,
# no attribution needed, but the raw clips may not be redistributed, so they are not committed).
set -euo pipefail
cd "$(dirname "$0")/assets/footage"
for id in 40864 41891 40901; do
  [ -s "$id.mp4" ] && continue
  curl -sfL -o "$id.mp4" "https://assets.mixkit.co/videos/$id/$id-1080.mp4" || \
  curl -sfL -o "$id.mp4" "https://assets.mixkit.co/videos/$id/$id-720.mp4"
done
# Music bed for v05: "Motivating Mornings" (Mixkit Stock Music Free License)
[ -s music_729.mp3 ] || curl -sfL -o music_729.mp3 "https://assets.mixkit.co/music/729/729.mp3"
ls -la
