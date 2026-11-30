# ===== miserver 服务自启动（由 setup.sh 追加到 ~/.bashrc）=====
# 打开 Termux 时自动拉起三个独立服务，已运行的会跳过（幂等）
if [ -f "$HOME/miserver/start-all.sh" ]; then
    nohup bash "$HOME/miserver/start-all.sh" >/dev/null 2>&1 &
fi
# ===== end miserver 服务自启动 =====
