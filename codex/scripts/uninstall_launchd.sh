#!/usr/bin/env bash
set -euo pipefail
UID_NUM="$(id -u)"
for job in premarket postclose night; do
  launchctl bootout "gui/$UID_NUM/com.towerclaw.$job" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/com.towerclaw.$job.plist"
  echo "removed com.towerclaw.$job"
done
