#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户端：在其他设备上运行，自动发现局域网里的 miserver 手机。

用法：
    python find.py                 # 查询一次
    python find.py --watch         # 持续监听，每 30 秒刷新
    python find.py --port 9999     # 指定 UDP 端口（需与手机端一致）

无第三方依赖，Windows / macOS / Linux 都能跑。
"""

import argparse
import json
import socket
import sys
import time

DEFAULT_PORT = 9999
MAGIC_QUERY = b"WHOIS_MISERVER"
PREFIX_REPLY = "REPLY "
PREFIX_ANNOUNCE = "ANNOUNCE "


def parse(raw: bytes):
    text = raw.decode("utf-8", errors="ignore")
    for prefix in (PREFIX_REPLY, PREFIX_ANNOUNCE):
        if text.startswith(prefix):
            try:
                return json.loads(text[len(prefix) :])
            except Exception:
                return None
    return None


def discover(port: int, timeout: float = 2.5):
    """发查询 + 收应答。同一个 socket 绑定临时端口，服务端应答会回到该端口。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind(("0.0.0.0", 0))  # 临时端口，避免与服务端或另一客户端冲突
    sock.settimeout(0.4)

    try:
        sock.sendto(MAGIC_QUERY, ("255.255.255.255", port))
        sock.sendto(MAGIC_QUERY, ("127.0.0.1", port))
    except Exception as exc:  # noqa: BLE001
        print(f"发送查询失败: {exc}", file=sys.stderr)

    found = {}
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            data, _ = sock.recvfrom(4096)
        except socket.timeout:
            continue
        except Exception:
            break
        info = parse(data)
        if info and info.get("ip"):
            found[info["ip"]] = info
    sock.close()
    return found


def show(found: dict) -> bool:
    if not found:
        print("未发现设备。确认：手机与本机在同一局域网、svc-discovery 已启动、防火墙未拦截 UDP。")
        return False
    for ip, info in found.items():
        print(f"  设备名  : {info.get('name', '?')}")
        print(f"  IP      : {ip}")
        print(f"  配置地址: {info.get('config_url', '?')}")
        print(f"  文件端口: {info.get('file_port', '?')}   SOCKS 端口: {info.get('socks_port', '?')}")
        print("  " + "-" * 50)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="自动发现局域网里的 miserver 手机")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"UDP 端口（默认 {DEFAULT_PORT}）")
    parser.add_argument("--watch", action="store_true", help="持续监听，每 30 秒刷新")
    args = parser.parse_args()

    if not args.watch:
        show(discover(args.port))
        return 0

    print("持续发现模式，Ctrl+C 退出")
    try:
        while True:
            print(f"\n[查询 {time.strftime('%H:%M:%S')}]")
            show(discover(args.port, timeout=3.0))
            time.sleep(27)
    except KeyboardInterrupt:
        print("\n已退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
