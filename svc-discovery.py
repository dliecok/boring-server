#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""局域网服务发现（第五个独立服务）

手机端运行：监听 UDP 端口，其他设备发查询后回复本机 IP 与各服务地址；
同时定期主动广播，方便纯监听型客户端发现。

只用 Python 标准库，无需 pip 安装任何东西。
Android 允许发送 255.255.255.255 广播和监听普通 UDP 端口，不依赖组播锁。

环境变量：
    DISCOVERY_PORT   UDP 端口，默认 9999
    FILE_PORT        文件服务端口，默认 8100
    SOCKS_PORT       代理端口，默认 1080
    DEVICE_NAME      设备名，默认 miserver-phone
"""

import json
import os
import socket
import threading
import time

DISCOVERY_PORT = int(os.environ.get("DISCOVERY_PORT", "9999"))
FILE_PORT = os.environ.get("FILE_PORT", "8100")
SOCKS_PORT = os.environ.get("SOCKS_PORT", "1080")
DEVICE_NAME = os.environ.get("DEVICE_NAME", "miserver-phone")
BROADCAST_ADDR = "255.255.255.255"
MAGIC_QUERY = "WHOIS_MISERVER"
PREFIX_REPLY = "REPLY "
PREFIX_ANNOUNCE = "ANNOUNCE "


def lan_ip() -> str:
    """取本机在局域网中的 IP（不真正发包）。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("223.5.5.5", 80))
        return sock.getsockname()[0]
    except Exception:
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        except Exception:
            return "127.0.0.1"
    finally:
        sock.close()


def payload(now: int) -> bytes:
    ip = lan_ip()
    info = {
        "name": DEVICE_NAME,
        "ip": ip,
        "config_url": f"http://{ip}:{FILE_PORT}/custom-config.json",
        "file_port": int(FILE_PORT),
        "socks_port": int(SOCKS_PORT),
        "ts": now,
    }
    return json.dumps(info, ensure_ascii=False).encode("utf-8")


def announce(sock: socket.socket) -> None:
    """主动广播一次服务信息。"""
    try:
        sock.sendto(PREFIX_ANNOUNCE.encode() + payload(int(time.time())), (BROADCAST_ADDR, DISCOVERY_PORT))
    except Exception as exc:  # noqa: BLE001
        print(f"[discovery] 广播失败: {exc}", flush=True)


def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.bind(("0.0.0.0", DISCOVERY_PORT))
    except OSError as exc:
        print(f"[discovery] 端口 {DISCOVERY_PORT} 绑定失败: {exc}", flush=True)
        raise SystemExit(1)

    print(f"[discovery] 已启动，设备名={DEVICE_NAME}，监听 UDP {DISCOVERY_PORT}", flush=True)
    print(f"[discovery] 当前 IP: {lan_ip()}", flush=True)

    # 启动后立刻广播一次
    threading.Timer(1.0, lambda: announce(sock)).start()

    def periodic() -> None:
        while True:
            time.sleep(30)
            announce(sock)

    threading.Thread(target=periodic, daemon=True).start()

    while True:
        try:
            data, addr = sock.recvfrom(4096)
        except Exception:
            continue
        text = data.decode("utf-8", errors="ignore")
        if MAGIC_QUERY in text or text.strip() == "ANNOUNCE?":
            try:
                sock.sendto(PREFIX_REPLY.encode() + payload(int(time.time())), addr)
                print(f"[discovery] 已应答 {addr[0]}:{addr[1]}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"[discovery] 应答失败: {exc}", flush=True)


if __name__ == "__main__":
    main()
