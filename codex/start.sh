#!/usr/bin/env bash
# TowerClaw V2.0 launcher: FastAPI (serves workbench frontend + Hermes API)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
if [ -f "$ROOT/.env" ]; then set -a; . "$ROOT/.env"; set +a; fi
PORT="${PORT:-8010}"
PID_FILE="$ROOT/.towerclaw.pid"
LOG_FILE="$ROOT/.towerclaw.log"
PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "TowerClaw 已在运行 (PID $(cat "$PID_FILE")): http://127.0.0.1:$PORT/"
  [ "${NO_OPEN:-0}" = "1" ] || (command -v open >/dev/null 2>&1 && open "http://127.0.0.1:$PORT/" || true)
  exit 0
fi

PORT="$PORT" nohup "$PY" -m uvicorn futures_ai.api:app --host 127.0.0.1 --port "$PORT" >"$LOG_FILE" 2>&1 &
NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"

ok=0
for i in $(seq 1 50); do
  if ! kill -0 "$NEW_PID" 2>/dev/null; then break; fi
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 0.4
done
if [ "$ok" = "1" ]; then
  echo "TowerClaw V2.0 已启动: http://127.0.0.1:$PORT/"
  echo "API 文档: http://127.0.0.1:$PORT/docs"
  echo "日志: $LOG_FILE"
  echo "停止: $ROOT/stop.sh"
  [ "${NO_OPEN:-0}" = "1" ] || (command -v open >/dev/null 2>&1 && open "http://127.0.0.1:$PORT/" || true)
else
  echo "启动失败，请查看日志: $LOG_FILE"
  tail -30 "$LOG_FILE" || true
  exit 1
fi
