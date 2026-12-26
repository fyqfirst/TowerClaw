#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR"
PORT="${PORT:-8020}"
PIDFILE="$DIR/.aitc.pid"
LOGFILE="$DIR/.aitc.log"
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "AITC already running: pid $(cat "$PIDFILE")"
  exit 0
fi
nohup python3 -m aitc serve --host 127.0.0.1 --port "$PORT" > "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
sleep 1
echo "AITC started: http://127.0.0.1:${PORT}  (pid $(cat "$PIDFILE"), log $LOGFILE)"
