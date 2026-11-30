#!/data/data/com.termux/files/usr/bin/bash
# 首次安装：进入本目录后运行  bash setup.sh
set -e

echo "== 安装依赖 =="
pkg update -y
pkg install -y python microsocks

echo "== 创建目录 =="
mkdir -p "$HOME/miserver/logs" "$HOME/miserver/run"

echo "== 部署脚本 =="
for f in generate_custom_config.py update.sh \
         svc-socks.sh svc-fileserver.sh svc-updater.sh \
         svc-discovery.py svc-discovery.sh find.py watchdog.sh \
         start-all.sh status-all.sh boot.sh; do
    cp "$f" "$HOME/miserver/"
done
chmod +x "$HOME/miserver/"*.sh

echo "== 配置 .bashrc 自启动 =="
if ! grep -q "miserver/start-all.sh" "$HOME/.bashrc" 2>/dev/null; then
    cp bashrc_snippet.sh "$HOME/miserver/bashrc_snippet.sh"
    cat bashrc_snippet.sh >> "$HOME/.bashrc"
    echo "已追加自启动配置到 ~/.bashrc"
else
    echo "~/.bashrc 已配置过，跳过"
fi

echo "== 配置开机自启（可选，需 Termux:Boot 插件） =="
if [ -d "$HOME/.termux/boot" ]; then
    cp boot.sh "$HOME/.termux/boot/miserver.sh"
    chmod +x "$HOME/.termux/boot/miserver.sh"
    echo "已安装开机自启脚本"
else
    echo "未检测到 Termux:Boot 插件，跳过开机自启。"
    echo "如需开机就启动（不用等打开 Termux）：安装 Termux:Boot 插件后执行"
    echo "  mkdir -p ~/.termux/boot && cp boot.sh ~/.termux/boot/miserver.sh && chmod +x ~/.termux/boot/miserver.sh"
fi

echo "== 首轮生成配置（完整检测，手机约 10-20 分钟） =="
cd "$HOME/miserver"
python generate_custom_config.py --workers 8 --timeout 12 --output custom-config.json

echo ""
echo "========== 安装完成 =========="
echo "服务会在每次打开 Termux 时自动启动："
echo "  1. SOCKS5 代理      端口 1080"
echo "  2. HTTP 文件服务    端口 8100"
echo "  3. JSON 定时更新    每 6 小时"
echo "  4. IP 广播/发现     UDP 9999（风向标，最后启动）"
echo "  5. 看门狗           每 5 分钟巡检，异常时熄灭广播并重启服务"
echo ""
echo "查看状态: bash ~/miserver/status-all.sh"
echo "单独管理: bash ~/miserver/svc-socks.sh {start|stop|status}"
echo "          bash ~/miserver/svc-fileserver.sh {start|stop|status|ip}"
echo "          bash ~/miserver/svc-updater.sh {start|stop|status|now}"
echo "          bash ~/miserver/svc-discovery.sh {start|stop|status}"
echo "立即生效（不用重开 Termux）: bash ~/miserver/start-all.sh"
echo ""
echo "其他设备查 IP：把 find.py 复制到该设备，运行 python find.py"
