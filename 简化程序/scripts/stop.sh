#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR"
PIDFILE="$DIR/.aitc.pid"
if [ -f "$PIDFILE" ]; then
  PID="$(cat "$PIDFILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID"
    echo "AITC stopped: pid $PID"
  else
    echo "AITC process not running"
  fi
  rm -f "$PIDFILE"
else
  echo "no pid file"
fi
