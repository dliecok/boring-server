#!/data/data/com.termux/files/usr/bin/bash
# 服务二：HTTP 文件服务（独立，可单独启停）
# 用法：bash svc-fileserver.sh {start|stop|status|restart|ip}
# 配置：环境变量 FILE_PORT（默认 8100）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/fileserver.log"
mkdir -p "$RUN" "$DIR/logs"

PORT="${FILE_PORT:-8100}"
PIDFILE="$RUN/fileserver.pid"

is_running() {
    [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

show_ip() {
    echo "手机局域网 IP："
    (ifconfig 2>/dev/null | awk '/inet /{print $2}' || ip addr 2>/dev/null | grep 'inet ' | awk '{print $2}') | grep -v '127.0.0.1' | head -20
    echo "miserver 配置地址：http://<手机IP>:$PORT/custom-config.json"
}

start() {
    if is_running; then
        echo "文件服务已在运行 (PID $(cat "$PIDFILE"))"
        show_ip
        return 0
    fi
    nohup python -m http.server "$PORT" --bind 0.0.0.0 --directory "$DIR" >> "$LOG" 2>&1 &
    local pid=$!
    sleep 1
    if kill -0 "$pid" 2>/dev/null; then
        echo "$pid" > "$PIDFILE"
        echo "文件服务已启动：0.0.0.0:$PORT (PID $pid)"
        show_ip
    else
        rm -f "$PIDFILE"
        echo "文件服务启动失败，进程已退出（可能端口 $PORT 被占用）。日志末尾："
        tail -n 10 "$LOG" 2>/dev/null || true
        return 1
    fi
}

stop() {
    if is_running; then
        kill "$(cat "$PIDFILE")" 2>/dev/null || true
        rm -f "$PIDFILE"
        echo "文件服务已停止"
    else
        echo "文件服务未运行"
    fi
}

status() {
    if is_running; then
        echo "文件服务运行中 (PID $(cat "$PIDFILE")), 端口 $PORT"
    else
        echo "文件服务未运行"
    fi
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    ip) show_ip ;;
    *) echo "用法: bash $0 {start|stop|status|restart|ip}"; exit 1 ;;
esac
