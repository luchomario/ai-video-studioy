#!/usr/bin/env bash
# Downloads the Mixkit music bed (free licence, not committed).
set -e
cd "$(dirname "$0")" && mkdir -p assets/footage && cd assets/footage
[ -s music_588.mp3 ] || curl -sfL -o music_588.mp3 "https://assets.mixkit.co/music/588/588.mp3"
