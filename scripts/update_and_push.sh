#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
GIT_REMOTE="${GIT_REMOTE:-origin}"
GIT_BRANCH="${GIT_BRANCH:-$(git -C "$PROJECT_DIR" branch --show-current)}"
TIMEFRAMES="${TIMEFRAMES:-D 4H 1H 15M 5M 1M}"
LOCK_FILE="${LOCK_FILE:-/tmp/get-data-trading.lock}"

log() {
  printf '%s %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
}

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  log "Another update is already running; skipping this run."
  exit 0
fi

cd "$PROJECT_DIR"

if [[ -z "$GIT_BRANCH" ]]; then
  log "The repository is in detached HEAD state; set GIT_BRANCH explicitly."
  exit 1
fi
CURRENT_BRANCH="$(git branch --show-current)"
if [[ "$CURRENT_BRANCH" != "$GIT_BRANCH" ]]; then
  log "Current branch is '$CURRENT_BRANCH', but GIT_BRANCH is '$GIT_BRANCH'."
  exit 1
fi

log "Syncing $GIT_REMOTE/$GIT_BRANCH"
git fetch "$GIT_REMOTE" "$GIT_BRANCH"
git rebase "$GIT_REMOTE/$GIT_BRANCH"

read -r -a timeframe_args <<<"$TIMEFRAMES"
log "Updating timeframes: $TIMEFRAMES"
"$PYTHON_BIN" market_history_export.py --timeframes "${timeframe_args[@]}"

git add -- data/
if git diff --cached --quiet; then
  log "Data is already up to date; checking for a previously unpushed commit."
else
  git commit -m "chore(data): automated market update $(date -u +'%Y-%m-%d %H:%M UTC')"
fi

git push "$GIT_REMOTE" "HEAD:$GIT_BRANCH"
log "Repository is synchronized successfully."
