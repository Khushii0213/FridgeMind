#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p models
for asset in yolo11n.pt yolo11n-seg.pt; do
  [ ! -s "models/$asset" ] || continue
  curl --fail --location --retry 2 "https://github.com/ultralytics/assets/releases/download/v8.3.0/$asset" -o "models/$asset.download"
  mv "models/$asset.download" "models/$asset"
done
