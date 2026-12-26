#!/usr/bin/env bash
# 每日定时任务入口：入队并通过持久化 worker 执行（默认自动：有 API Key 用 live，否则 stub）
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR"
KIND="${1:-cycle}"
DATE="${2:-}"
if [ "$KIND" = "review" ]; then
  if [ -n "$DATE" ]; then python3 -m aitc enqueue --kind review --date "$DATE"; else python3 -m aitc enqueue --kind review; fi
else
  if [ -n "$DATE" ]; then python3 -m aitc enqueue --kind cycle --date "$DATE"; else python3 -m aitc enqueue --kind cycle; fi
fi
python3 -m aitc work --once
