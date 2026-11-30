#!/data/data/com.termux/files/usr/bin/bash
# 服务三：定期更新 miserver JSON（独立，可单独启停）
# 用法：bash svc-updater.sh {start|stop|status|restart|now|progress [-f]}
# 配置：UPDATE_INTERVAL_H（默认 6 小时）、WORKERS（默认 8）、TIMEOUT（默认 12）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/updater.log"
mkdir -p "$RUN" "$DIR/logs"

PIDFILE="$RUN/updater.pid"
PROGRESS_FILE="$RUN/updater.progress"
DONE_FILE="$RUN/updater.done"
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
    # 后台异步执行：日志写入文件，stdin 断开，不阻塞终端
    : > "$PROGRESS_FILE"
    rm -f "$DONE_FILE"
    nohup bash "$DIR/update.sh" >> "$LOG" 2>&1 < /dev/null &
    local pid=$!
    echo "立即更新已在后台启动 (PID $pid)"
    echo "查看实时进度: bash $0 progress -f   （Ctrl+C 退出）"
    echo "日志文件: $DIR/update.log"
}

progress() {
    local pf="$PROGRESS_FILE"
    local df="$DONE_FILE"
    local follow="${2:-}"
    if [ ! -f "$pf" ]; then
        echo "暂无进度记录。先运行: bash $0 now"
        return 0
    fi

    local line done total pct filled blank i bar
    read_progress() {
        line=$(tr -d '\n\r' < "$pf" 2>/dev/null)
        [ -z "$line" ] && line="0 0"
        done=${line%% *}
        total=${line##* }
        case "$done" in ''|*[!0-9]*) done=0 ;; esac
        case "$total" in ''|*[!0-9]*) total=0 ;; esac
    }
    render() {
        read_progress
        if [ "$total" -gt 0 ]; then
            pct=$((done * 100 / total))
        else
            pct=0
        fi
        [ "$pct" -gt 100 ] && pct=100
        [ "$pct" -lt 0 ] && pct=0
        filled=$((pct / 5))
        blank=$((20 - filled))
        bar=""
        i=0
        while [ "$i" -lt "$filled" ]; do bar="${bar}█"; i=$((i + 1)); done
        i=0
        while [ "$i" -lt "$blank" ]; do bar="${bar}░"; i=$((i + 1)); done
        printf '\r[%s] %3d%% (%d/%d)' "$bar" "$pct" "$done" "$total"
    }

    if [ "$follow" = "-f" ] || [ "$follow" = "follow" ]; then
        while true; do
            render
            if [ -f "$df" ]; then
                printf '\n更新已结束（进度 %d/%d），日志: %s\n' "$done" "$total" "$DIR/update.log"
                break
            fi
            sleep 1
        done
    else
        render
        printf '\n'
    fi
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    now) now ;;
    progress) progress "$@" ;;
    *) echo "用法: bash $0 {start|stop|status|restart|now|progress [-f]}"; exit 1 ;;
esac
