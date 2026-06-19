#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_USER="${SERVICE_USER:-$(id -un)}"
SERVICE_TEMPLATE="$PROJECT_DIR/deploy/get-data-trading.service"
TIMER_TEMPLATE="$PROJECT_DIR/deploy/get-data-trading.timer"

if [[ "$PROJECT_DIR" =~ [[:space:]] ]]; then
  printf 'Project path must not contain spaces for this systemd unit: %s\n' "$PROJECT_DIR" >&2
  exit 1
fi

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  printf 'Service user %s does not exist. Create it before installing.\n' "$SERVICE_USER" >&2
  exit 1
fi
if [[ "${EUID}" -eq 0 && "$SERVICE_USER" == "root" ]]; then
  printf 'Do not run the data job as root. Set SERVICE_USER to a dedicated user.\n' >&2
  printf 'Example: SERVICE_USER=tradingbot ./deploy/install-systemd.sh\n' >&2
  exit 1
fi

if [[ "${EUID}" -eq 0 ]]; then
  SUDO=()
else
  SUDO=(sudo)
fi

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

"${SUDO[@]}" install -m 0644 "$temporary_service" /etc/systemd/system/get-data-trading.service
"${SUDO[@]}" install -m 0644 "$TIMER_TEMPLATE" /etc/systemd/system/get-data-trading.timer
"${SUDO[@]}" systemctl daemon-reload
"${SUDO[@]}" systemctl enable --now get-data-trading.timer

printf '\nInstalled for user %s and project %s\n' "$SERVICE_USER" "$PROJECT_DIR"
printf 'Test now: sudo systemctl start get-data-trading.service\n'
printf 'View logs: journalctl -u get-data-trading.service -n 100 --no-pager\n'
printf 'View schedule: systemctl list-timers get-data-trading.timer\n'
