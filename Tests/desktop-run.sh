#!/bin/bash
# Use a private virtual display. This exercises the clipboard and a local video.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp Tests/guiXXXXXXXX)
trap 'rm -f "$tmp"' EXIT
sed -n '1,/^# \/\/\/$/p' MouthKey.py > "$tmp"
cat Tests/desktop.py >> "$tmp"
xvfb-run -a uv run --python 3.12 --script "$tmp" "$1" "$2"
