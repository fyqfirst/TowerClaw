#!/usr/bin/env bash
# TowerClaw V1.5 一键启动入口：启动后端（同时托管已构建的 React 前端）并打开浏览器
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

# 读取本地 .env（若存在；已被 gitignore；密钥仅留在后端环境）
if [ -f "$ROOT/.env" ]; then set -a; . "$ROOT/.env"; set +a; fi

PORT="${PORT:-8000}"
DB="${TOWERCLAW_DB:-$ROOT/backend/towerclaw.db}"
PID_FILE="$ROOT/.towerclaw.pid"
LOG_FILE="$ROOT/.towerclaw.log"
LARK_NODE="/Users/yongqiang/Library/Application Support/LarkShell/sandbox_runtime/bases/98670218a5f0d8bc9b9ebf3f70881304/bin"

# 如果前端未构建，尝试用本机 Node 构建（存在 dist 则跳过）
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  if command -v npm >/dev/null 2>&1 || [ -x "$LARK_NODE/npm" ]; then
    echo "正在构建前端…"
    ( [ -x "$LARK_NODE/npm" ] && export PATH="$LARK_NODE:$PATH"; cd "$ROOT/frontend" && npm run build )
  else
    echo "提示：未找到 frontend/dist 且未找到 npm；API 仍可用，但主页无前端。"
  fi
fi

open_url() {
  if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:$PORT/" 2>/dev/null || true; fi
}

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "TowerClaw 已在运行 (PID $(cat "$PID_FILE")): http://127.0.0.1:$PORT/"
  open_url
  exit 0
fi

TOWERCLAW_DB="$DB" nohup python3 -m uvicorn backend.api.main:app --host 127.0.0.1 --port "$PORT" >"$LOG_FILE" 2>&1 &
NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"

ok=0
for i in $(seq 1 40); do
  if ! kill -0 "$NEW_PID" 2>/dev/null; then break; fi
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 0.5
done
# 确认进程仍然存活，避免端口抢占竞态导致误报
if [ "$ok" = "1" ]; then
  sleep 0.4
  if ! kill -0 "$NEW_PID" 2>/dev/null || ! curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then ok=0; fi
fi

if [ "$ok" = "1" ]; then
  echo "TowerClaw 已启动: http://127.0.0.1:$PORT/"
  echo "API 文档: http://127.0.0.1:$PORT/docs"
  echo "日志: $LOG_FILE"
  echo "停止: $ROOT/stop.sh"
  open_url
else
  echo "启动失败，请查看日志: $LOG_FILE"
  tail -30 "$LOG_FILE" || true
  exit 1
fi
