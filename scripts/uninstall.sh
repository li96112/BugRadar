#!/bin/bash
PLIST_NAME="com.bugradar.monitor"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_NAME}.plist"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "卸载 BugRadar 服务..."
launchctl unload "$PLIST_PATH" 2>/dev/null
rm -f "$PLIST_PATH" "$SCRIPT_DIR/.pid"
echo "✅ 已卸载"
