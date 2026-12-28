#!/bin/bash
# 自动把 /Users/yongqiang/TowerClaw 的所有改动提交并推送到 GitHub
REPO="/Users/yongqiang/TowerClaw"
LOG="$HOME/Library/Logs/towerclaw-autopush.log"
LOCK="$REPO/.git/towerclaw-autopush.lock"
BRANCH="main"

if ! mkdir "$LOCK" 2>/dev/null; then exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

cd "$REPO" || exit 1
echo "[$(date '+%Y-%m-%d %H:%M:%S')] check" >> "$LOG"

if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git -c user.name=fyqfirst -c user.email=fyqfirst@aliyun.com commit -m "auto sync: $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOG" 2>&1
fi

if [ -n "$(git log origin/$BRANCH..HEAD --oneline 2>/dev/null)" ]; then
  git pull --rebase origin "$BRANCH" >> "$LOG" 2>&1 || { git rebase --abort >> "$LOG" 2>&1; }
  git push origin "$BRANCH" >> "$LOG" 2>&1
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] pushed" >> "$LOG"
fi

# mirror to gmis (best effort; does not block origin sync)
if git remote get-url gmis >/dev/null 2>&1; then
  if [ -n "$(git log gmis/$BRANCH..HEAD --oneline 2>/dev/null || echo unknown)" ]; then
    if GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=10" git push gmis "$BRANCH" >> "$LOG" 2>&1; then
      echo "[$(date '+%Y-%m-%d %H:%M:%S')] pushed gmis" >> "$LOG"
    else
      echo "[$(date '+%Y-%m-%d %H:%M:%S')] gmis push failed" >> "$LOG"
    fi
  fi
fi
