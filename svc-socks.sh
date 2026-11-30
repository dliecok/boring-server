#!/data/data/com.termux/files/usr/bin/bash
# 服务一：microsocks SOCKS5 代理（独立，可单独启停）
# 用法：bash svc-socks.sh {start|stop|status|restart}
# 配置：环境变量 SOCKS_PORT（默认 1080）、SOCKS_USER/SOCKS_PASS（可选认证）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/socks.log"
mkdir -p "$RUN" "$DIR/logs"

PORT="${SOCKS_PORT:-1080}"
PIDFILE="$RUN/socks.pid"

is_running() {
    [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

start() {
    if is_running; then
        echo "SOCKS 代理已在运行 (PID $(cat "$PIDFILE"))"
        return 0
    fi
    if ! command -v microsocks >/dev/null 2>&1; then
        echo "错误：未安装 microsocks，请先 pkg install microsocks"
        return 1
    fi
    ARGS="-i 0.0.0.0 -p $PORT"
    if [ -n "${SOCKS_USER:-}" ] && [ -n "${SOCKS_PASS:-}" ]; then
        ARGS="$ARGS -u $SOCKS_USER -P $SOCKS_PASS"
    fi
    nohup microsocks $ARGS >> "$LOG" 2>&1 &
    local pid=$!
    sleep 1
    if kill -0 "$pid" 2>/dev/null; then
        echo "$pid" > "$PIDFILE"
        echo "SOCKS5 代理已启动：0.0.0.0:$PORT (PID $pid)"
        [ -n "${SOCKS_USER:-}" ] && echo "已启用用户名/密码认证"
    else
        # 进程已退出：不写 PID 文件，并把失败原因打出来
        rm -f "$PIDFILE"
        echo "SOCKS5 代理启动失败，进程已退出（可能端口 $PORT 被占用或参数错误）。"
        echo "日志末尾："
        tail -n 10 "$LOG" 2>/dev/null || true
        return 1
    fi
}

stop() {
    if is_running; then
        kill "$(cat "$PIDFILE")" 2>/dev/null || true
        rm -f "$PIDFILE"
        echo "SOCKS 代理已停止"
    else
        echo "SOCKS 代理未运行"
    fi
}

status() {
    if is_running; then
        echo "SOCKS 代理运行中 (PID $(cat "$PIDFILE")), 端口 $PORT"
    else
        echo "SOCKS 代理未运行"
    fi
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    *) echo "用法: bash $0 {start|stop|status|restart}"; exit 1 ;;
esac
