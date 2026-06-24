#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_USER="${SERVICE_USER:-$(id -un)}"
SERVICE_TEMPLATE="$PROJECT_DIR/deploy/get-data-dashboard.service"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/.venv}"
PYTHON_BIN="${PYTHON_BIN:-/usr/bin/python3}"

if [[ "$PROJECT_DIR" =~ [[:space:]] ]]; then
  printf 'Project path must not contain spaces for this systemd unit: %s\n' "$PROJECT_DIR" >&2
  exit 1
fi
if [[ -z "${DASHBOARD_PASSWORD:-}" ]]; then
  printf 'Set DASHBOARD_PASSWORD before installing the public dashboard.\n' >&2
  exit 1
fi
if [[ "${DASHBOARD_USERNAME:-admin}" == *:* ]]; then
  printf 'DASHBOARD_USERNAME must not contain a colon.\n' >&2
  exit 1
fi
if [[ "${DASHBOARD_USERNAME:-admin}" == *$'\n'* || "$DASHBOARD_PASSWORD" == *$'\n'* ]]; then
  printf 'Dashboard credentials must not contain line breaks.\n' >&2
  exit 1
fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  printf 'Service user %s does not exist.\n' "$SERVICE_USER" >&2
  exit 1
fi

if [[ "${EUID}" -eq 0 ]]; then SUDO=(); else SUDO=(sudo); fi
"${SUDO[@]}" install -d -o "$SERVICE_USER" -m 0750 "$PROJECT_DIR/state" "$PROJECT_DIR/state/model_cache"

if [[ "${INSTALL_YOUTUBE_ASR:-0}" == "1" ]]; then
  if ! command -v python3 >/dev/null 2>&1; then
    printf 'python3 is required to create the virtual environment.\n' >&2
    exit 1
  fi
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/python" -m pip install --upgrade pip
  "$VENV_DIR/bin/python" -m pip install yt-dlp torch torchaudio funasr
  PYTHON_BIN="$VENV_DIR/bin/python"
elif [[ -x "$VENV_DIR/bin/python" ]]; then
  PYTHON_BIN="$VENV_DIR/bin/python"
fi

escaped_project_dir=${PROJECT_DIR//&/\&}
escaped_project_dir=${escaped_project_dir//|/\|}
escaped_service_user=${SERVICE_USER//&/\&}
escaped_service_user=${escaped_service_user//|/\|}
escaped_python_bin=${PYTHON_BIN//&/\&}
escaped_python_bin=${escaped_python_bin//|/\|}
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
  -e "s|__PYTHON_BIN__|$escaped_python_bin|g" \
  "$SERVICE_TEMPLATE" >"$temporary_service"

{
  printf 'DASHBOARD_HOST=%s\n' "$(systemd_quote 127.0.0.1)"
  printf 'DASHBOARD_PORT=%s\n' "$(systemd_quote "${DASHBOARD_PORT:-8080}")"
  printf 'DASHBOARD_USERNAME=%s\n' "$(systemd_quote "${DASHBOARD_USERNAME:-admin}")"
  printf 'DASHBOARD_PASSWORD=%s\n' "$(systemd_quote "$DASHBOARD_PASSWORD")"
  printf 'DASHBOARD_SCAN_ROOTS=%s\n' "$(systemd_quote "${DASHBOARD_SCAN_ROOTS:-/,/var,/home,/opt}")"
  printf 'DASHBOARD_MAX_UPLOAD_SIZE=%s\n' "$(systemd_quote "${DASHBOARD_MAX_UPLOAD_SIZE:-262144000}")"
  printf 'ALPHA_VANTAGE_API_KEY=%s\n' "$(systemd_quote "${ALPHA_VANTAGE_API_KEY:-}")"
  printf 'DEEPSEEK_API_KEY=%s\n' "$(systemd_quote "${DEEPSEEK_API_KEY:-}")"
  printf 'DEEPSEEK_TRANSLATION_MODEL=%s\n' "$(systemd_quote "${DEEPSEEK_TRANSLATION_MODEL:-deepseek-v4-pro}")"
  printf 'DEEPSEEK_TIMEOUT_SECONDS=%s\n' "$(systemd_quote "${DEEPSEEK_TIMEOUT_SECONDS:-120}")"
  printf 'DEEPSEEK_SUMMARY_MODEL=%s\n' "$(systemd_quote "${DEEPSEEK_SUMMARY_MODEL:-${DEEPSEEK_TRANSLATION_MODEL:-deepseek-v4-pro}}")"
  printf 'YOUTUBE_API_KEY=%s\n' "$(systemd_quote "${YOUTUBE_API_KEY:-}")"
  printf 'YOUTUBE_SUMMARY_TIMEOUT_SECONDS=%s\n' "$(systemd_quote "${YOUTUBE_SUMMARY_TIMEOUT_SECONDS:-120}")"
  printf 'FUNASR_MODEL=%s\n' "$(systemd_quote "${FUNASR_MODEL:-iic/SenseVoiceSmall}")"
  printf 'FUNASR_VAD_MODEL=%s\n' "$(systemd_quote "${FUNASR_VAD_MODEL:-fsmn-vad}")"
  printf 'FUNASR_DEVICE=%s\n' "$(systemd_quote "${FUNASR_DEVICE:-cpu}")"
  printf 'MODELSCOPE_CACHE=%s\n' "$(systemd_quote "${MODELSCOPE_CACHE:-$PROJECT_DIR/state/model_cache/modelscope}")"
  printf 'HF_HOME=%s\n' "$(systemd_quote "${HF_HOME:-$PROJECT_DIR/state/model_cache/huggingface}")"
  printf 'XDG_CACHE_HOME=%s\n' "$(systemd_quote "${XDG_CACHE_HOME:-$PROJECT_DIR/state/model_cache/xdg}")"
  printf 'MARKET_NEWS_USER_AGENT=%s\n' "$(systemd_quote "${MARKET_NEWS_USER_AGENT:-auto-trade-dashboard/1.0 nhattvdx2@users.noreply.github.com}")"
  printf 'MARKET_NEWS_RETENTION_DAYS=%s\n' "$(systemd_quote "${MARKET_NEWS_RETENTION_DAYS:-90}")"
} >"$temporary_environment"

"${SUDO[@]}" install -m 0600 "$temporary_environment" /etc/get-data-dashboard.env
"${SUDO[@]}" install -m 0644 "$temporary_service" /etc/systemd/system/get-data-dashboard.service
"${SUDO[@]}" systemctl daemon-reload
"${SUDO[@]}" systemctl enable --now get-data-dashboard.service

printf '\nDashboard installed at 127.0.0.1:%s for user %s.\n' "${DASHBOARD_PORT:-8080}" "$SERVICE_USER"
printf 'Python: %s\n' "$PYTHON_BIN"
printf 'Expose it through an HTTPS reverse proxy; do not expose the HTTP port directly.\n'
printf 'View logs: journalctl -u get-data-dashboard.service -n 100 --no-pager\n'
