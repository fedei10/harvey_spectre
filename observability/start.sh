#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mountpoint -q /mnt/fedei
mkdir -p /mnt/fedei/linux/observability/archives "$HOME/.local/share/harvey-host" "$HOME/.config/systemd/user"
install_dir="$HOME/.local/share/harvey-monitor"
mkdir -p "$install_dir/outbox"
cp -R compose.yaml provisioning dashboards config.alloy loki.yaml prometheus.yml archive.py containers.sh "$install_dir/"
cd "$install_dir"
printf "HOST_UID=%s\nHOST_GID=%s\n" "$(id -u)" "$(id -g)" > .env
cat > "$HOME/.config/systemd/user/harvey-host.service" <<UNIT
[Unit]
Description=Ubuntu metrics for Harvey Alloy
[Service]
Type=oneshot
ExecStart=/bin/bash "$PWD/containers.sh"
TimeoutStartSec=20
UNIT
cat > "$HOME/.config/systemd/user/harvey-host.timer" <<'UNIT'
[Unit]
Description=Refresh Harvey hardware metrics
[Timer]
OnStartupSec=5
OnUnitInactiveSec=15
AccuracySec=1
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now harvey-host.timer docker-desktop.service
docker --context desktop-linux compose up -d --force-recreate
