#!/data/data/com.termux/files/usr/bin/bash
# Termux:Boot 开机自启脚本（可选）
# 安装 Termux:Boot 插件后，放到 ~/.termux/boot/miserver.sh
# 开机后等待网络就绪，然后启动全部三个独立服务

LOG="$HOME/miserver/logs/boot.log"
mkdir -p "$HOME/miserver/logs" "$HOME/miserver/run"

echo "[$(date '+%F %T')] 开机自启开始" >> "$LOG"

# 等待网络就绪（最多 2 分钟）
for i in $(seq 1 24); do
    if ping -c 1 -W 1 223.5.5.5 >/dev/null 2>&1 || ping -c 1 -W 1 1.1.1.1 >/dev/null 2>&1; then
        break
    fi
    sleep 5
done

# 持锁防休眠（需 termux-api）
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock 2>/dev/null || true
fi

# 幂等启动三个独立服务（与 .bashrc 共用同一套逻辑）
bash "$HOME/miserver/start-all.sh" >> "$LOG" 2>&1

echo "[$(date '+%F %T')] 开机自启完成" >> "$LOG"
