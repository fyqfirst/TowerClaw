#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
LA="$HOME/Library/LaunchAgents"
mkdir -p "$LA"
for name in daily weekly; do
  sed "s#__PROJECT_DIR__#$DIR#g" "$DIR/deploy/com.aitc.${name}.plist.template" > "$LA/com.aitc.${name}.plist"
  launchctl unload "$LA/com.aitc.${name}.plist" 2>/dev/null || true
  launchctl load "$LA/com.aitc.${name}.plist"
done
echo "installed: com.aitc.daily (15:30 每交易日) / com.aitc.weekly (周六 16:00)"
