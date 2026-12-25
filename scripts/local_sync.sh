#!/usr/bin/env bash
# Local daily crawler for card-summary.
# Runs on the local/domestic machine where the shop API is reachable, then
# commits the refreshed data and pushes it to GitHub. GitHub Actions only
# rebuilds the static site from the repo data afterwards.

set -Eeuo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/card-summary-sync"
LOG_FILE="$LOG_DIR/sync.log"
LOCK_FILE="/tmp/card-summary-local-sync.lock"

export HOME="${HOME:-/home/user}"
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export LANG="C.UTF-8"
export TZ="Asia/Shanghai"
export GIT_TERMINAL_PROMPT="0"

mkdir -p "$LOG_DIR"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "[$(date -Is)] another local sync is already running, skip" >> "$LOG_FILE"
  exit 0
fi

log() {
  echo "[$(date -Is)] $*" >> "$LOG_FILE"
}

trap 'log "FAILED at line $LINENO"' ERR

{
  log "start local crawl sync"
  cd "$REPO_DIR"

  # Pick up any rebuild commit from GitHub before applying local crawl results.
  git pull --rebase --autostash origin main

  python3 scripts/crawl.py
  python3 scripts/generate.py

  # 主动推送 URL：Google 之外的 Bing/Yandex 系（ChatGPT 搜索、Copilot 走 Bing 索引）
  python3 scripts/indexnow_push.py || log "indexnow push failed (ignored)"

  git add -A
  if git diff --cached --quiet; then
    log "no changes to commit"
  else
    git commit -m "chore: local crawl sync $(TZ=Asia/Shanghai date +%F)"
    git push origin main
    log "pushed updated data to origin/main"
  fi
  log "done"
} >> "$LOG_FILE" 2>&1