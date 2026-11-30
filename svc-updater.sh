#!/data/data/com.termux/files/usr/bin/bash
# 服务三：定期更新 miserver JSON（独立，可单独启停）
# 用法：bash svc-updater.sh {start|stop|status|restart|now}
# 配置：UPDATE_INTERVAL_H（默认 6 小时）、WORKERS（默认 8）、TIMEOUT（默认 12）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/updater.log"
mkdir -p "$RUN" "$DIR/logs"

PIDFILE="$RUN/updater.pid"
INTERVAL_H="${UPDATE_INTERVAL_H:-6}"
INTERVAL_S=$((INTERVAL_H * 3600))

is_running() {
    [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

start() {
    if is_running; then
        echo "更新服务已在运行 (PID $(cat "$PIDFILE"))"
        return 0
    fi
    # 后台循环定时调用 update.sh
    nohup bash -c '
        DIR="$HOME/miserver"
        H="$1"
        S=$((H * 3600))
        while true; do
            bash "$DIR/update.sh"
            sleep "$S"
        done
    ' _ "$INTERVAL_H" >> "$LOG" 2>&1 &
    local pid=$!
    sleep 1
    if ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$PIDFILE"
        echo "更新服务启动失败，进程已退出。日志末尾："
        tail -n 10 "$LOG" 2>/dev/null || true
        return 1
    fi
    echo "$pid" > "$PIDFILE"
    echo "更新服务已启动 (PID $pid)，每 $INTERVAL_H 小时更新一次"
    echo "立即执行一次首轮更新..."
    bash "$DIR/update.sh"
}

stop() {
    if is_running; then
        kill "$(cat "$PIDFILE")" 2>/dev/null || true
        # 同时杀掉 sleep 子进程
        pkill -P "$(cat "$PIDFILE")" 2>/dev/null || true
        rm -f "$PIDFILE"
        echo "更新服务已停止"
    else
        echo "更新服务未运行"
    fi
}

status() {
    if is_running; then
        echo "更新服务运行中 (PID $(cat "$PIDFILE"))，每 $INTERVAL_H 小时"
    else
        echo "更新服务未运行"
    fi
}

now() {
    echo "立即更新一次..."
    bash "$DIR/update.sh"
    tail -n 5 "$DIR/update.log"
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    now) now ;;
    *) echo "用法: bash $0 {start|stop|status|restart|now}"; exit 1 ;;
esac
