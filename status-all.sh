#!/data/data/com.termux/files/usr/bin/bash
# 查看全部服务状态
DIR="$HOME/miserver"
echo "===== miserver 服务状态 ====="
bash "$DIR/svc-socks.sh" status
bash "$DIR/svc-fileserver.sh" status
bash "$DIR/svc-updater.sh" status
bash "$DIR/svc-discovery.sh" status
bash "$DIR/watchdog.sh" status 2>/dev/null || true
echo ""
echo "配置文件: $DIR/custom-config.json"
[ -f "$DIR/custom-config.json" ] && echo "最近更新: $(stat -c '%y' "$DIR/custom-config.json" 2>/dev/null || echo '?')"


alias mistatus='
echo "===== miserver 服务状态 ====="
bash "$DIR/svc-socks.sh" status
bash "$DIR/svc-fileserver.sh" status
bash "$DIR/svc-updater.sh" status
bash "$DIR/svc-discovery.sh" status
bash "$DIR/watchdog.sh" status 2>/dev/null || true
echo ""
echo "配置文件: $DIR/custom-config.json"
[ -f "$DIR/custom-config.json" ] && echo "最近更新: $(stat -c '\''%y'\'' "$DIR/custom-config.json" 2>/dev/null || echo '\''?'\'')"
'