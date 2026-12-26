#!/usr/bin/env bash
set -euo pipefail
mountpoint -q /mnt/fedei
dir=/mnt/fedei/linux/observability/archives
mkdir -p "$dir"
# Snapshot the latest local diagnostics. Keep at most one compressed file per day.
file="$dir/harvey-$(date -u +%F).jsonl.gz"
LIMIT=5000 bash "$(dirname "$0")/debug.sh" | gzip > "$file.part"
gzip -t "$file.part"
if [[ $(gzip -dc "$file.part" | wc -c) -gt 0 ]]; then
  mv "$file.part" "$file"
fi
