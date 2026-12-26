#!/usr/bin/env bash
# Docker Desktop cannot read the physical laptop's /proc from its Linux VM.
set -euo pipefail
export LC_ALL=C
dir="$HOME/.local/share/harvey-host"
mkdir -p "$dir"
{
  awk '/^cpu[0-9]+ / {printf "node_cpu_seconds_total{cpu=\"%s\",mode=\"idle\"} %.2f\n",substr($1,4),$5/100}' /proc/stat
  awk '/^MemAvailable:/ {printf "node_memory_MemAvailable_bytes %.0f\n",$2*1024}' /proc/meminfo
  awk '$3=="sda" || $3=="nvme0n1" {printf "node_disk_io_time_seconds_total{device=\"%s\"} %.3f\n",$3,$13/1000}' /proc/diskstats
  df -B1 --output=target,avail / /mnt/fedei | awk 'NR>1 && !seen[$1]++ {printf "node_filesystem_avail_bytes{mountpoint=\"%s\"} %s\n",$1,$2}'
  docker --context desktop-linux stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemPerc}}' |
    awk '/^(harvey-(backend|frontend|elasticsearch)|freellmapi-freellmapi-1) / {
      printf "harvey_container_cpu_percent{container=\"%s\"} %.2f\n", $1, $2
      printf "harvey_container_memory_percent{container=\"%s\"} %.2f\n", $1, $3
    }' || true
} > "$dir/host.tmp"
mv "$dir/host.tmp" "$dir/host.prom"

# Stage through the Docker-shared home directory. Only move completed snapshots.
outbox="$HOME/.local/share/harvey-monitor/outbox"
archives=/mnt/fedei/linux/observability/archives
if mountpoint -q /mnt/fedei && [[ -w $archives ]]; then
  shopt -s nullglob
  for file in "$outbox"/snapshot-????????T??????Z.jsonl.gz; do
    gzip -t "$file"
    mv -n "$file" "$archives/"
  done
fi
