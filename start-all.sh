#!/data/data/com.termux/files/usr/bin/bash
# 幂等启动全部服务；由 .bashrc 在打开 Termux 时调用
# 每个服务独立，重复调用只会启动未运行的那个
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
mkdir -p "$RUN" "$DIR/logs"

# 防止安卓休眠杀后台（需 termux-api；没装也无所谓）
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock 2>/dev/null || true
fi

# 顺序：核心服务先起，UDP 广播（风向标）最后起，确保广播亮起时服务已就绪
bash "$DIR/svc-socks.sh" start
bash "$DIR/svc-fileserver.sh" start
bash "$DIR/svc-updater.sh" start
bash "$DIR/svc-discovery.sh" start

# 看门狗最后拉起（已运行则跳过）
if [ -f "$DIR/watchdog.sh" ]; then
    if ! { [ -f "$RUN/watchdog.pid" ] && kill -0 "$(cat "$RUN/watchdog.pid" 2>/dev/null)" 2>/dev/null; }; then
        nohup bash "$DIR/watchdog.sh" >> "$DIR/logs/watchdog.log" 2>&1 &
        echo $! > "$RUN/watchdog.pid"
    fi
fi

echo "[$(date '+%F %T')] 服务自启动检查完成" >> "$DIR/logs/autostart.log"
