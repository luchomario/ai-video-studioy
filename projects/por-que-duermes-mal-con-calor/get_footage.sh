#!/usr/bin/env bash
# Downloads the Mixkit clips and music used in this video. All clips are under the
# Mixkit Stock Video Free License (free commercial use, no attribution), which does not allow
# redistributing the raw files, so they are not committed (assets/footage/ is git-ignored).
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p assets/footage; cd assets/footage
get() {  # id, url-1080, url-720
  [ -s "$1.mp4" ] && return 0
  curl -sfL -o "$1.mp4" "$2" || curl -sfL -o "$1.mp4" "$3"
}
for id in 3111 51399 42914 51383 4046; do
  get "$id" "https://assets.mixkit.co/videos/$id/$id-1080.mp4" "https://assets.mixkit.co/videos/$id/$id-720.mp4"
done
# Music bed: "Relax Beat" (Mixkit 588, Mixkit Stock Music Free License)
[ -s music_588.mp3 ] || curl -sfL -o music_588.mp3 "https://assets.mixkit.co/music/588/588.mp3"
ls -la
