#!/data/data/com.termux/files/usr/bin/bash
# 看门狗：每 5-10 分钟检查核心服务，崩了就重启并记日志。
# UDP 广播作为"风向标"：任一核心服务异常时先关掉广播，
# 让局域网设备发现不到；全部恢复正常后再重新开启广播。
#
# 用法：
#   bash watchdog.sh             # 由 start-all 后台拉起，循环守护
#   bash watchdog.sh --once      # 只检查一次（手动/测试）
#   bash watchdog.sh status      # 查看看门狗是否运行
#   bash watchdog.sh stop        # 停止看门狗
#
# 配置：WATCHDOG_INTERVAL_MIN（默认 5 分钟）
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/logs/watchdog.log"
PIDFILE="$RUN/watchdog.pid"
INTERVAL_MIN="${WATCHDOG_INTERVAL_MIN:-5}"
INTERVAL_S=$((INTERVAL_MIN * 60))

mkdir -p "$RUN" "$DIR/logs"

# 核心三服务；discovery 是风向标，单独处理
CORE_SERVICES="svc-socks.sh svc-fileserver.sh svc-updater.sh"

log() {
    echo "[$(date '+%F %T')] $*" >> "$LOG"
}

svc_running() {
    local name="$1"
    local pidfile="$RUN/$name.pid"
    [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile" 2>/dev/null)" 2>/dev/null
}

stop_discovery() {
    if svc_running discovery; then
        bash "$DIR/svc-discovery.sh" stop >> "$LOG" 2>&1
        log "风向标已关闭（UDP 广播停止）"
    fi
}

start_discovery() {
    if ! svc_running discovery; then
        bash "$DIR/svc-discovery.sh" start >> "$LOG" 2>&1
        log "风向标已点亮（UDP 广播启动）"
    fi
}

check_once() {
    local down=0
    local svc name short core_down=0

    # 第一步：检查核心三服务。任一崩溃先熄灭风向标，再尝试重启。
    # 不在循环里点亮——点亮统一放到最后，确保"全绿才亮"。
    for svc in $CORE_SERVICES; do
        name="${svc%.sh}"          # svc-socks.sh -> svc-socks
        short="${name#svc-}"       # svc-socks -> socks
        if ! svc_running "$short"; then
            log "检测到 $short 已崩溃，尝试重启"
            core_down=1
            stop_discovery
            bash "$DIR/$svc" restart >> "$LOG" 2>&1
            sleep 2
            if svc_running "$short"; then
                log "$short 重启成功"
            else
                log "$short 重启失败，下次检查重试"
                down=1
            fi
        fi
    done

    # 风向标自身崩了也要拉起
    if ! svc_running discovery; then
        log "检测到 discovery 未运行，尝试重启风向标"
        bash "$DIR/svc-discovery.sh" start >> "$LOG" 2>&1
        sleep 1
        if svc_running discovery; then
            log "discovery 重启成功"
        else
            log "discovery 重启失败"
            down=1
        fi
    fi

    # 第二步：风向标最终状态由核心服务健康度决定（全绿才亮）
    if [ "$down" -eq 0 ]; then
        [ "$core_down" -eq 1 ] && log "核心服务已全部恢复"
        start_discovery
        log "检查完成，全部服务正常"
    else
        stop_discovery   # 仍有服务没恢复：强制熄灭，让外部感知异常
        log "检查完成，仍有服务未恢复，风向标保持熄灭"
    fi
    return "$down"
}

case "${1:-}" in
    --once)
        check_once
        ;;
    status)
        if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
            echo "看门狗运行中 (PID $(cat "$PIDFILE"))，每 $INTERVAL_MIN 分钟检查"
        else
            echo "看门狗未运行"
        fi
        ;;
    stop)
        if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
            kill "$(cat "$PIDFILE")" 2>/dev/null || true
            rm -f "$PIDFILE"
            echo "看门狗已停止"
        else
            echo "看门狗未运行"
        fi
        ;;
    "")
        log "看门狗启动，每 $INTERVAL_MIN 分钟检查一次"
        while true; do
            sleep "$INTERVAL_S"
            check_once || true
        done
        ;;
    *)
        echo "用法: bash $0 [--once|status|stop]"
        exit 1
        ;;
esac
