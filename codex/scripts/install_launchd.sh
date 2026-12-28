#!/usr/bin/env bash
# Install weekday launchd jobs: premarket 08:30, postclose 15:15, night 20:30 (Asia/Shanghai).
# Mac restart recovery: launchd reloads these calendar jobs automatically after boot/login.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
TPL="$ROOT/deploy/com.towerclaw.job.plist.template"
DEST="$HOME/Library/LaunchAgents"
mkdir -p "$DEST" "$ROOT/data/logs"
UID_NUM="$(id -u)"

install_one() {
  local job="$1" hour="$2" minute="$3"
  local out="$DEST/com.towerclaw.$job.plist"
  sed -e "s#__JOB__#$job#g" -e "s#__HOUR__#$hour#g" -e "s#__MINUTE__#$minute#g" \
      -e "s#__PYTHON__#$PY#g" -e "s#__ROOT__#$ROOT#g" "$TPL" > "$out"
  launchctl bootout "gui/$UID_NUM/com.towerclaw.$job" 2>/dev/null || true
  launchctl bootstrap "gui/$UID_NUM" "$out"
  echo "installed: $out ($hour:$(printf '%02d' "$minute") weekdays)"
}

install_one premarket 8 30
install_one postclose 15 15
install_one night 20 30

echo "launchd jobs installed. Check: launchctl list | grep towerclaw"
echo "Uninstall: ./scripts/uninstall_launchd.sh"
