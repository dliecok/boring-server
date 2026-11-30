#!/data/data/com.termux/files/usr/bin/bash
# 更新直播配置：生成到临时文件，成功才原子替换，避免设备读到半截 JSON
# 可单独运行，也由 daemon.sh 定时调用
set -u

DIR="$HOME/miserver"
RUN="$DIR/run"
LOG="$DIR/update.log"
TMP="$DIR/config.tmp.json"
OUT="$DIR/custom-config.json"
PROGRESS_FILE="$RUN/updater.progress"
DONE_FILE="$RUN/updater.done"
mkdir -p "$RUN"

cd "$DIR" || { echo 1 > "$DONE_FILE"; exit 1; }
rm -f "$DONE_FILE"
echo "[$(date '+%F %T')] 开始更新" >> "$LOG"

# workers 和 timeout 可用环境变量覆盖，默认适合手机
WORKERS="${WORKERS:-8}"
TIMEOUT="${TIMEOUT:-12}"

if python generate_custom_config.py --workers "$WORKERS" --timeout "$TIMEOUT" --output "$TMP" --progress-file "$PROGRESS_FILE" >> "$LOG" 2>&1; then
    # 校验 JSON 合法且频道数合理，避免源站异常生成空配置
    COUNT=$(python -c "
import json,sys
try:
    d=json.load(open('$TMP',encoding='utf-8'))
    n=sum(len(g['channel']) for l in d['lives'] for g in l.get('groups',[]))
    print(n)
except Exception:
    print(0)
" 2>/dev/null)
    if [ "$COUNT" -ge 50 ]; then
        mv "$TMP" "$OUT"
        echo "[$(date '+%F %T')] 更新成功，频道数 $COUNT" >> "$LOG"
    else
        echo "[$(date '+%F %T')] 生成结果异常（频道数 $COUNT），保留旧配置" >> "$LOG"
        rm -f "$TMP"
    fi
else
    echo "[$(date '+%F %T')] 生成失败，保留旧配置" >> "$LOG"
    rm -f "$TMP"
fi

# 日志最多保留 500 行
if [ -f "$LOG" ]; then
    tail -n 500 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

# 结束标记：progress -f 据此退出刷新
echo 1 > "$DONE_FILE"
