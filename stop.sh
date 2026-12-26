#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$ROOT/.towerclaw.pid"
if [ -f "$PID_FILE" ]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null || true
    for i in $(seq 1 24); do
      kill -0 "$PID" 2>/dev/null || break
      sleep 0.25
    done
    if kill -0 "$PID" 2>/dev/null; then kill -9 "$PID" 2>/dev/null || true; fi
    echo "TowerClaw 已停止 (PID $PID)"
  else
    echo "进程不存在 (PID $PID)"
  fi
  rm -f "$PID_FILE"
else
  echo "TowerClaw 未在运行（无 .towerclaw.pid）"
fi
