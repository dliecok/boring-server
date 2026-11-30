DIR="$HOME/miserver"
SOCKS_USER="test"
SOCKS_PASS="123"
UPDATE_INTERVAL_H=1
WATCHDOG_INTERVAL_MIN=5

# ===== miserver 服务自启动（由 setup.sh 追加到 ~/.bashrc）=====
# 打开 Termux 时自动拉起三个独立服务，已运行的会跳过（幂等）
if [ -f "$HOME/miserver/start-all.sh" ]; then
    nohup bash "$HOME/miserver/start-all.sh" >/dev/null 2>&1 &
fi
# ===== end miserver 服务自启动 =====

alias la='ls -A'

alias mistatus='
echo "===== miserver 服务状态 ====="
bash "$DIR/svc-socks.sh" status
bash "$DIR/svc-fileserver.sh" status
bash "$DIR/svc-updater.sh" status
bash "$DIR/svc-discovery.sh" status
bash "$DIR/watchdog.sh" status 2>/dev/null || true
echo ""
echo "配置文件: $DIR/custom-config.json"
[ -f "$DIR/custom-config.json" ] && echo "最近更新: $(stat -c '\''%y'\'' "$DIR/custom-config.json" 2>/dev/null || echo null)"
'

alias miupdate='miserver/svc-updater.sh now && miserver/svc-updater.sh progress -f'

alias mistop='
bash "$DIR/svc-socks.sh" stop
bash "$DIR/svc-fileserver.sh" stop
bash "$DIR/svc-updater.sh" stop
bash "$DIR/svc-discovery.sh" stop
bash "$DIR/watchdog.sh" stop
'

alias mirestart='
mistop
sleep 1
bash "$DIR/start-all.sh"
'