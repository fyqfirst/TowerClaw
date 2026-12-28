#!/bin/bash
# 安装/卸载 macOS launchd 定时任务（周一至周五 08:30 / 15:15 / 20:30）
# 用法: bash launchd/install_launchd.sh [install|uninstall]
set -euo pipefail
MODE="${1:-install}"
PROJECT_DIR="/Users/yongqiang/TowerClaw/gemini"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
AGENT_DIR="$HOME/Library/LaunchAgents"

install_one() {
  local label="$1" mode="$2" hour="$3" minute="$4"
  local plist="$AGENT_DIR/$label.plist"
  cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON_BIN</string>
    <string>$PROJECT_DIR/scripts/run_pipeline.py</string>
    <string>$mode</string>
  </array>
  <key>WorkingDirectory</key><string>$PROJECT_DIR</string>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>$minute</integer></dict>
    <dict><key>Weekday</key><integer>2</integer><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>$minute</integer></dict>
    <dict><key>Weekday</key><integer>3</integer><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>$minute</integer></dict>
    <dict><key>Weekday</key><integer>4</integer><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>$minute</integer></dict>
    <dict><key>Weekday</key><integer>5</integer><key>Hour</key><integer>$hour</integer><key>Minute</key><integer>$minute</integer></dict>
  </array>
  <key>StandardOutPath</key><string>$PROJECT_DIR/logs/launchd_${mode}.out</string>
  <key>StandardErrorPath</key><string>$PROJECT_DIR/logs/launchd_${mode}.err</string>
  <key>RunAtLoad</key><false/>
</dict>
</plist>
EOF
  launchctl bootout "gui/$(id -u)" "$plist" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
  echo "已安装 $label ($mode @ $hour:$(printf '%02d' "$minute"))"
}

if [ "$MODE" = "install" ]; then
  mkdir -p "$AGENT_DIR" "$PROJECT_DIR/logs"
  install_one "com.futuresai.team.morning" "morning" 8 30
  install_one "com.futuresai.team.night" "night" 20 30
  install_one "com.futuresai.team.review" "review" 15 15
  echo "提示: 定时时段请保持 Mac 唤醒（避免合盖休眠）；非交易日脚本会自动跳过。"
elif [ "$MODE" = "uninstall" ]; then
  for label in com.futuresai.team.morning com.futuresai.team.night com.futuresai.team.review; do
    plist="$AGENT_DIR/$label.plist"
    launchctl bootout "gui/$(id -u)" "$plist" 2>/dev/null || true
    rm -f "$plist"
    echo "已卸载 $label"
  done
else
  echo "用法: bash launchd/install_launchd.sh [install|uninstall]" >&2
  exit 1
fi
