#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$SCRIPT_DIR/.pid"
LOG_FILE="$SCRIPT_DIR/monitor.log"
PLIST_NAME="com.bugradar.monitor"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_NAME}.plist"

case "$1" in
  start)
    if launchctl list | grep -q "$PLIST_NAME" 2>/dev/null; then
      launchctl start "$PLIST_NAME"
      echo "✅ 已通过 launchd 启动"
    else
      nohup python3 "$SCRIPT_DIR/monitor.py" > /dev/null 2>&1 &
      echo "✅ 已后台启动 (PID $!)"
    fi
    ;;
  stop)
    if launchctl list | grep -q "$PLIST_NAME" 2>/dev/null; then
      launchctl stop "$PLIST_NAME"
      echo "✅ 已停止"
    elif [ -f "$PID_FILE" ]; then
      kill "$(cat "$PID_FILE")" 2>/dev/null
      rm -f "$PID_FILE"
      echo "✅ 已停止"
    else
      echo "❌ 未运行"
    fi
    ;;
  restart)
    "$0" stop
    sleep 2
    "$0" start
    ;;
  status)
    python3 "$SCRIPT_DIR/monitor.py" --status
    ;;
  logs)
    if [ -f "$LOG_FILE" ]; then
      tail -f "$LOG_FILE"
    else
      echo "日志文件不存在"
    fi
    ;;
  *)
    echo "用法: $0 {start|stop|restart|status|logs}"
    ;;
esac
