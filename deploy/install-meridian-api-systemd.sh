#!/usr/bin/env bash
# Cài Meridian Journal API làm systemd service trên VPS.
#
# Xác thực chuyển từ HTTP Basic (dashboard cũ) sang JWT + refresh token trong
# cookie — không còn DASHBOARD_USERNAME/PASSWORD. Bắt buộc duy nhất là
# JWT_SECRET. Xem docs/van-hanh.html § triển khai và § cấu hình.
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_USER="${SERVICE_USER:-$(id -un)}"
SERVICE_TEMPLATE="$PROJECT_DIR/deploy/meridian-api.service"
VENV_BIN="${VENV_BIN:-$PROJECT_DIR/.venv/bin}"
PORT="${PORT:-8000}"

if [[ "$PROJECT_DIR" =~ [[:space:]] ]]; then
  printf 'Project path must not contain spaces for this systemd unit: %s\n' "$PROJECT_DIR" >&2
  exit 1
fi
if [[ -z "${JWT_SECRET:-}" ]]; then
  printf 'Set JWT_SECRET before installing — generate one with:\n' >&2
  printf '  python3 -c "import secrets; print(secrets.token_urlsafe(48))"\n' >&2
  exit 1
fi
if [[ ${#JWT_SECRET} -lt 32 ]]; then
  printf 'JWT_SECRET is too short (need at least 32 bytes of randomness).\n' >&2
  exit 1
fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  printf 'Service user %s does not exist.\n' "$SERVICE_USER" >&2
  exit 1
fi
if [[ ! -x "$VENV_BIN/uvicorn" ]]; then
  printf 'No uvicorn at %s/uvicorn — create the venv and pip install -r requirements.txt first.\n' "$VENV_BIN" >&2
  exit 1
fi

if [[ "${EUID}" -eq 0 ]]; then SUDO=(); else SUDO=(sudo); fi
"${SUDO[@]}" install -d -o "$SERVICE_USER" -m 0750 "$PROJECT_DIR/state"

escape() { local v="$1"; v=${v//&/\&}; v=${v//|/\|}; printf '%s' "$v"; }
escaped_project_dir=$(escape "$PROJECT_DIR")
escaped_service_user=$(escape "$SERVICE_USER")
escaped_venv_bin=$(escape "$VENV_BIN")
escaped_port=$(escape "$PORT")

temporary_service="$(mktemp)"
temporary_environment="$(mktemp)"
trap 'rm -f "$temporary_service" "$temporary_environment"' EXIT

systemd_quote() {
  local value="$1"
  value=${value//\\/\\\\}
  value=${value//\"/\\\"}
  printf '"%s"' "$value"
}

sed \
  -e "s|__PROJECT_DIR__|$escaped_project_dir|g" \
  -e "s|__SERVICE_USER__|$escaped_service_user|g" \
  -e "s|__VENV_BIN__|$escaped_venv_bin|g" \
  -e "s|__PORT__|$escaped_port|g" \
  "$SERVICE_TEMPLATE" >"$temporary_service"

{
  printf 'JWT_SECRET=%s\n' "$(systemd_quote "$JWT_SECRET")"
  printf 'DB_PATH=%s\n' "$(systemd_quote "${DB_PATH:-$PROJECT_DIR/state/meridian.sqlite3}")"
  printf 'COOKIE_SECURE=%s\n' "$(systemd_quote "${COOKIE_SECURE:-true}")"
  printf 'CORS_ORIGINS=%s\n' "$(systemd_quote "${CORS_ORIGINS:-http://localhost:4200}")"
  printf 'ALPHA_VANTAGE_API_KEY=%s\n' "$(systemd_quote "${ALPHA_VANTAGE_API_KEY:-}")"
  printf 'AI_API_KEY=%s\n' "$(systemd_quote "${AI_API_KEY:-}")"
  printf 'AI_MODEL=%s\n' "$(systemd_quote "${AI_MODEL:-deepseek-chat}")"
  printf 'TRANSLATION_API_KEY=%s\n' "$(systemd_quote "${TRANSLATION_API_KEY:-}")"
  printf 'NEWS_RETENTION_DAYS=%s\n' "$(systemd_quote "${NEWS_RETENTION_DAYS:-90}")"
} >"$temporary_environment"

"${SUDO[@]}" install -m 0600 "$temporary_environment" /etc/meridian-api.env
"${SUDO[@]}" install -m 0644 "$temporary_service" /etc/systemd/system/meridian-api.service
"${SUDO[@]}" systemctl daemon-reload
"${SUDO[@]}" systemctl enable --now meridian-api.service

printf '\nMeridian API installed at 127.0.0.1:%s for user %s.\n' "$PORT" "$SERVICE_USER"
printf 'Expose it through an HTTPS reverse proxy; do not expose the HTTP port directly.\n'
printf 'Run migrations/seed once before first start if state/ is empty:\n'
printf '  sudo -u %s %s/python -m app.db.seed\n' "$SERVICE_USER" "$VENV_BIN"
printf 'View logs: journalctl -u meridian-api.service -n 100 --no-pager\n'
