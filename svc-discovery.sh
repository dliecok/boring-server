#!/data/data/com.termux/files/usr/bin/bash
# 服务四（可选）：局域网服务发现 / IP 广播
# 用法：bash svc-discovery.sh {start|stop|status|restart|ip}
# 配置：DISCOVERY_PORT（默认 9999）、DEVICE_NAME（默认 miserver-phone）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/discovery.log"
mkdir -p "$RUN" "$DIR/logs"

PIDFILE="$RUN/discovery.pid"
PORT="${DISCOVERY_PORT:-9999}"

is_running() {
    [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

start() {
    if is_running; then
        echo "服务发现已在运行 (PID $(cat "$PIDFILE"))"
        return 0
    fi
    DISCOVERY_PORT="$PORT" FILE_PORT="${FILE_PORT:-8100}" SOCKS_PORT="${SOCKS_PORT:-1080}" \
        DEVICE_NAME="${DEVICE_NAME:-miserver-phone}" \
        nohup python "$DIR/svc-discovery.py" >> "$LOG" 2>&1 &
    local pid=$!
    sleep 1
    if kill -0 "$pid" 2>/dev/null; then
        echo "$pid" > "$PIDFILE"
        echo "服务发现已启动 (PID $pid)"
        echo "其他设备运行 find.py 即可自动获取本机 IP"
        grep -m1 '当前 IP' "$LOG" 2>/dev/null || true
    else
        rm -f "$PIDFILE"
        echo "服务发现启动失败，进程已退出（可能 UDP 端口 $PORT 被占用）。日志末尾："
        tail -n 10 "$LOG" 2>/dev/null || true
        return 1
    fi
}

stop() {
    if is_running; then
        kill "$(cat "$PIDFILE")" 2>/dev/null || true
        rm -f "$PIDFILE"
        echo "服务发现已停止"
    else
        echo "服务发现未运行"
    fi
}

status() {
    if is_running; then
        echo "服务发现运行中 (PID $(cat "$PIDFILE")), UDP 端口 $PORT"
    else
        echo "服务发现未运行"
    fi
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    *) echo "用法: bash $0 {start|stop|status|restart}"; exit 1 ;;
esac
