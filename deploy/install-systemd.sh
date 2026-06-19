#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "${EUID}" -eq 0 ]]; then
  printf 'Run this script as the normal VPS user, not root. It will use sudo when needed.\n' >&2
  exit 1
fi

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_USER="$(id -un)"
SERVICE_TEMPLATE="$PROJECT_DIR/deploy/get-data-trading.service"
TIMER_TEMPLATE="$PROJECT_DIR/deploy/get-data-trading.timer"

command -v systemctl >/dev/null || {
  printf 'systemd is required but systemctl was not found.\n' >&2
  exit 1
}
command -v flock >/dev/null || {
  printf 'flock is required. On Debian/Ubuntu, install the util-linux package.\n' >&2
  exit 1
}

escaped_project_dir=${PROJECT_DIR//&/\\&}
escaped_project_dir=${escaped_project_dir//|/\\|}
escaped_service_user=${SERVICE_USER//&/\\&}
escaped_service_user=${escaped_service_user//|/\\|}

temporary_service="$(mktemp)"
trap 'rm -f "$temporary_service"' EXIT
sed \
  -e "s|__PROJECT_DIR__|$escaped_project_dir|g" \
  -e "s|__SERVICE_USER__|$escaped_service_user|g" \
  "$SERVICE_TEMPLATE" >"$temporary_service"

sudo install -m 0644 "$temporary_service" /etc/systemd/system/get-data-trading.service
sudo install -m 0644 "$TIMER_TEMPLATE" /etc/systemd/system/get-data-trading.timer
sudo systemctl daemon-reload
sudo systemctl enable --now get-data-trading.timer

printf '\nInstalled for user %s and project %s\n' "$SERVICE_USER" "$PROJECT_DIR"
printf 'Test now: sudo systemctl start get-data-trading.service\n'
printf 'View logs: journalctl -u get-data-trading.service -n 100 --no-pager\n'
printf 'View schedule: systemctl list-timers get-data-trading.timer\n'
