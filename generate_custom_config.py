#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 miserver 定制直播配置：央视全套 + 地方卫视 + 指定频道。

只保留实测返回合法 M3U8 内容的线路，按域名稳定性 / 延迟 / 源站响应时间排序。
依赖：Python 3 标准库。

    python generate_custom_config.py
    python generate_custom_config.py --output custom-config.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlparse
from urllib.request import Request, urlopen

RAW_BASE = "https://raw.githubusercontent.com"
GH_PROXY = "https://gh-proxy.com/"
EPG = "https://epg.112114.xyz/pp.xml"
TIMEZONE = "Asia/Shanghai"
LOGO = "https://live.fanmingming.com/tv/{name}.png"

SOURCES = [
    {
        "label": "CCSH",
        "url": "https://raw.githubusercontent.com/CCSH/IPTV/refs/heads/main/live.m3u",
        "format": "m3u",
        "priority": 0,
    },
    {
        "label": "公共源",
        "url": "https://raw.githubusercontent.com/ly36143614-byte/iptv-pub/main/tv.m3u",
        "format": "m3u",
        "priority": 1,
    },
    {
        "label": "best-fan",
        "url": "https://raw.githubusercontent.com/best-fan/iptv-sources/master/cn_all.m3u8",
        "format": "m3u",
        "priority": 2,
    },
    {
        "label": "TVBox直播",
        "url": "https://raw.githubusercontent.com/Supprise0901/TVBox_live/main/live.txt",
        "format": "txt",
        "priority": 3,
    },
]

CCTV_DESC = {
    1: "综合", 2: "财经", 3: "综艺", 4: "中文国际", 5: "体育", 6: "电影",
    7: "国防军事", 8: "电视剧", 9: "纪录", 10: "科教", 11: "戏曲",
    12: "社会与法", 13: "新闻", 14: "少儿", 15: "音乐", 16: "奥林匹克", 17: "农业农村",
}
CCTV_KEYS = [f"CCTV{i}" for i in range(1, 18)] + ["CCTV5+", "CCTV4欧洲", "CCTV4美洲"]

WEISH_KEYS = [
    "北京卫视", "天津卫视", "河北卫视", "山西卫视", "内蒙古卫视", "辽宁卫视", "吉林卫视",
    "黑龙江卫视", "东方卫视", "江苏卫视", "浙江卫视", "安徽卫视", "东南卫视", "江西卫视",
    "山东卫视", "河南卫视", "湖北卫视", "湖南卫视", "广东卫视", "广西卫视", "海南卫视",
    "重庆卫视", "四川卫视", "贵州卫视", "云南卫视", "西藏卫视", "陕西卫视", "甘肃卫视",
    "青海卫视", "宁夏卫视", "新疆卫视", "兵团卫视", "三沙卫视", "农林卫视", "海峡卫视",
    "厦门卫视", "大湾区卫视", "南方卫视", "延边卫视",
]

SPECIAL_TARGETS = OrderedDict(
    [
        ("TVB翡翠台", ("翡翠台", "中国香港", ["TVB翡翠台", "翡翠台", "TVB Jade", "翡翠台高清"])),
        ("TVBPearl", ("明珠台", "中国香港", ["TVBPearl", "明珠台", "TVB Pearl", "TVB明珠台"])),
        ("华视", ("华视", "中国台湾", ["华视", "华视主频", "CTS"])),
        ("广东珠江", ("广东珠江频道", "广东", ["广东珠江", "广东珠江频道"])),
        ("广东体育", ("广东体育", "广东", ["广东体育", "广东体育频道"])),
        ("五星体育", ("五星体育", "上海", ["五星体育", "五星体育频道"])),
    ]
)

GROUP_ORDER = ["央视", "卫视", "中国香港", "中国台湾", "广东", "上海"]
GOOD_HOSTS = {
    "cdn.qd.je", "cdn6.cc.cd", "cdn15.163189.xyz", "r.jdshipin.com", "php.jdshipin.com",
    "satellitepull.cnr.cn", "ali-xwl.cztv.com", "iptv.catvod.com", "hlsztemgsplive.miguvideo.com",
    "8.138.7.223", "4gtv.cnlive.club", "live.264788.xyz", "tb.zbds.top", "xhyx.gz.cn",
}
EXPIRING_PARAMS = ("usign=", "token=", "_upt=", "auth_key=", "msisdn=", "&time=")

# URL 里与频道名对应的缩写，用来剔除源站错标（例如把香港电台标成 CCTV1）。
GOOD_TOKENS: Dict[str, List[str]] = {
    **{f"CCTV{i}": [f"cctv{i}", f"cctv{i}hd", f"cctv-{i}"] for i in range(1, 18)},
    "CCTV5+": ["cctv5p", "cctv5%2b"],
    "CCTV4欧洲": ["cctv4ou", "cctv4ouhd", "cctv4euro"],
    "CCTV4美洲": ["cctv4mei", "cctv4meihd", "cctv4america"],
    "北京卫视": ["bjws", "btv"],
    "天津卫视": ["tjws"],
    "河北卫视": ["hbws"],
    "山西卫视": ["sxws"],
    "内蒙古卫视": ["nmws", "nmtv"],
    "辽宁卫视": ["lnws"],
    "吉林卫视": ["jlws"],
    "黑龙江卫视": ["hljws", "hjws"],
    "东方卫视": ["dfws", "shws"],
    "江苏卫视": ["jsws"],
    "浙江卫视": ["zjws"],
    "安徽卫视": ["ahws"],
    "东南卫视": ["dnws", "fjws"],
    "江西卫视": ["jxws"],
    "山东卫视": ["sdws"],
    "河南卫视": ["henws", "henanws"],
    "湖北卫视": ["hubws", "hubei"],
    "湖南卫视": ["hnws", "hunws", "hunan"],
    "广东卫视": ["gdws"],
    "广西卫视": ["gxws"],
    "海南卫视": ["hainanws"],
    "重庆卫视": ["cqws"],
    "四川卫视": ["scws"],
    "贵州卫视": ["gzws"],
    "云南卫视": ["ynws"],
    "西藏卫视": ["xzws"],
    "陕西卫视": ["snws", "shanxiws"],
    "甘肃卫视": ["gsws"],
    "青海卫视": ["qhws"],
    "宁夏卫视": ["nxws"],
    "新疆卫视": ["xjws"],
    "兵团卫视": ["btws"],
    "三沙卫视": ["ssws"],
    "农林卫视": ["nlws"],
    "海峡卫视": ["hxws"],
    "厦门卫视": ["xmws"],
    "大湾区卫视": ["dwqws", "gbaws"],
    "南方卫视": ["nfws"],
    "延边卫视": ["ybws"],
    "TVB翡翠台": ["jade", "fct"],
    "TVBPearl": ["mzt", "pearl"],
    "华视": ["cts", "n721fc25a"],
    "广东珠江": ["gdzj"],
    "广东体育": ["gdty"],
    "五星体育": ["wxty"],
}
BAD_TOKENS = (
    "rthk",
    "sign error",
    "没有配置任何服务器",
    "satellitepull.cnr.cn",  # 央广卫星源：实测返回静帧背景图，且签名地址内容不稳定
    "221.226.51.220:50081/newlive/live/hls/5/",  # CCTV5 源：SPS 比例异常（DAR≈1.24），画面被横向压缩
)

ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def parse_m3u(text: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF:"):
            info = line[len("#EXTINF:") :]
            attr_part, _, name = info.partition(",")
            attrs = dict(ATTR_RE.findall(attr_part))
            rt = attrs.get("response-time", "")
            match = re.search(r"(\d+)", rt)
            current = {
                "name": name.strip(),
                "logo": attrs.get("tvg-logo", ""),
                "group": attrs.get("group-title", ""),
                "rt": int(match.group(1)) if match else None,
                "url": "",
            }
        elif line.startswith(("http://", "https://", "udp://")) and current is not None:
            current["url"] = line
            entries.append(current)
            current = None
    return entries


def parse_txt(text: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.endswith("#genre#") or "," not in line:
            continue
        name, url_part = line.split(",", 1)
        for url in url_part.split("#"):
            if url.strip():
                entries.append({"name": name.strip(), "logo": "", "group": "", "rt": None, "url": url.strip()})
    return entries


def fetch(url: str, timeout: float = 30.0) -> str:
    candidates = [url]
    if url.startswith(RAW_BASE + "/"):
        candidates.append(GH_PROXY + url)
    errors = []
    for candidate in dict.fromkeys(candidates):
        try:
            request = Request(candidate, headers={"User-Agent": "Mozilla/5.0 (miserver-custom)"})
            with urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8-sig", errors="replace")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{candidate}: {exc}")
    raise RuntimeError("; ".join(errors))


def clean_name(name: str) -> str:
    return re.sub(r"[\s\-—_]+", "", name or "")


def canonical_target(name: str) -> Optional[Tuple[str, str]]:
    """返回 (目标 key, 频道显示名)。"""
    clean = clean_name(name)

    match = re.match(r"CCTV[\s\-]*(\d{1,2})(\+?)", name or "", re.I)
    if match:
        number = int(match.group(1))
        key = f"CCTV{number}{match.group(2)}"
        if "欧洲" in name:
            key = "CCTV4欧洲"
        elif "美洲" in name:
            key = "CCTV4美洲"
        if key in CCTV_KEYS:
            label = key.replace("CCTV", "CCTV ") if key in ("CCTV5+", "CCTV4欧洲", "CCTV4美洲") else None
            if label is None:
                base = int(key[4:])
                label = f"CCTV{base} {CCTV_DESC.get(base, '')}".strip()
            return key, label
        if number in CCTV_DESC:
            return f"CCTV{number}", f"CCTV{number} {CCTV_DESC[number]}"

    for weish in WEISH_KEYS:
        if clean == weish or (clean.startswith(weish) and len(clean) <= len(weish) + 3):
            return weish, weish
    if clean == "中国农林卫视":
        return "农林卫视", "农林卫视"

    for key, (_, _, aliases) in SPECIAL_TARGETS.items():
        for alias in aliases:
            if clean == clean_name(alias):
                return key, SPECIAL_TARGETS[key][0]
    return None


def is_ip(host: Optional[str]) -> bool:
    return bool(host and re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host))


def relevance(url: str, key: str) -> float:
    lowered = url.lower()
    good = GOOD_TOKENS.get(key, [])
    if any(token in lowered for token in good):
        return 80.0
    for other, tokens in GOOD_TOKENS.items():
        if other == key:
            continue
        if any(token in lowered and token not in good for token in tokens):
            return -80.0
    if any(bad in lowered for bad in BAD_TOKENS):
        return -80.0
    return 0.0


def score(candidate: Dict[str, Any], latency: float, key: str) -> float:
    host = urlparse(candidate["url"]).hostname
    value = 100.0 - min(latency, 3000) / 10.0
    if not is_ip(host):
        value += 40
    if host in GOOD_HOSTS:
        value += 30
    if candidate.get("rt"):
        value -= min(candidate["rt"], 3000) / 100.0
    if any(param in candidate["url"] for param in EXPIRING_PARAMS):
        value -= 25
    value -= candidate.get("priority", 0) * 8
    value += relevance(candidate["url"], key)
    # 画面宽高比异常（明显非 16:9 / 4:3）会导致画面被横向压缩，重度降权
    aspect = candidate.get("aspect")
    if aspect is not None:
        if not (1.30 <= aspect <= 1.90):
            value -= 120
    return value


def identity_ok(url: str, key: str) -> bool:
    """央视线路必须带可核对的频道编号，避免源站错标（如把 CCTV6 标成 CCTV5）。"""
    if not key.startswith("CCTV"):
        return True
    low = url.lower()
    if key == "CCTV4欧洲":
        return "cctv4ou" in low or "cctv4euro" in low
    if key == "CCTV4美洲":
        return "cctv4mei" in low or "cctv4america" in low
    match = re.match(r"CCTV(\d+)(\+?)$", key)
    if not match:
        return True
    number = int(match.group(1))
    if match.group(2) == "+":
        return "cctv5p" in low or "cctv5+" in low or "cctv5%2b" in low
    if re.search(rf"cctv-?0*{number}(?:\D|$)", low):
        return True
    if re.search(rf"_{number:02d}_1\.m3u8", low):  # 酒店源 0010_1 -> CCTV10
        return True
    if re.search(rf"/hls/0*{number}(?:/|_)", low):  # hls/5/live.m3u8 -> CCTV5
        return True
    return False


def audio_only(url: str, key: str) -> bool:
    """剔除音频专用流（播放器常只显示一张静态背景图）。"""
    if key == "CCTV15 音乐" or key == "CCTV15":
        return False
    low = url.lower()
    return "/audio/" in low or "audio_" in low or "/radio/" in low


def read_bytes(url: str, timeout: float, limit: int) -> Tuple[bytes, str]:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (miserver-custom)"})
    with urlopen(request, timeout=timeout) as response:
        return response.read(limit), response.geturl()


def extract_video_payload(data: bytes) -> bytes:
    """从 TS 分片里取数据量最大的视频 PID 的 PES 数据（已去掉时间戳头）。"""
    result: Dict[int, bytearray] = {}
    start = data.find(b"\x47")
    if start < 0:
        return b""
    data = data[start:]
    for offset in range(0, len(data) - 187, 188):
        packet = data[offset : offset + 188]
        if packet[0] != 0x47:
            continue
        pid = ((packet[1] & 0x1F) << 8) | packet[2]
        if pid in (0, 0x1FFF, 20, 21):
            continue
        pusi = (packet[1] >> 6) & 1
        afc = (packet[3] >> 4) & 3
        pos = 4
        if afc & 2:
            pos += 1 + packet[4]
        if pos >= 188:
            continue
        payload = packet[pos:]
        if pusi and payload[:3] == b"\x00\x00\x01":
            header_len = payload[8]
            payload = payload[9 + header_len :]
        result.setdefault(pid, bytearray()).extend(payload)
    if not result:
        return b""
    video_pid = max(result, key=lambda pid: len(result[pid]))
    return bytes(result[video_pid])


def looks_like_h264(payload: bytes) -> bool:
    """视频数据必须含 H.264 NAL 起始码，否则不是可识别的视频编码。"""
    return b"\x00\x00\x01" in payload[:20000]


class _BitReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def bit(self) -> int:
        if self.pos >= len(self.data) * 8:
            raise ValueError("eof")
        value = (self.data[self.pos >> 3] >> (7 - (self.pos & 7))) & 1
        self.pos += 1
        return value

    def bits(self, count: int) -> int:
        value = 0
        for _ in range(count):
            value = (value << 1) | self.bit()
        return value

    def ue(self) -> int:
        zeros = 0
        while self.bit() == 0:
            zeros += 1
            if zeros > 32:
                raise ValueError("bad ue")
        return ((1 << zeros) - 1) + (self.bits(zeros) if zeros else 0)

    def se(self) -> int:
        value = self.ue()
        return (value + 1) // 2 if value & 1 else -(value // 2)


def _rbsp_unescape(data: bytes) -> bytes:
    out = bytearray()
    pos = 0
    while pos < len(data):
        if pos + 2 < len(data) and data[pos : pos + 3] == b"\x00\x00\x03":
            out += data[pos : pos + 2]
            pos += 3
        else:
            out.append(data[pos])
            pos += 1
    return bytes(out)


def _skip_scaling_list(reader: _BitReader, size: int) -> None:
    last = 8
    next_scale = 8
    for _ in range(size):
        if next_scale:
            next_scale = (last + reader.se() + 256) % 256
        if next_scale:
            last = next_scale


def sps_aspect_ratio(payload: bytes) -> Optional[float]:
    """解析 H.264 SPS，返回显示宽高比；失败返回 None。"""
    start = payload.find(b"\x00\x00\x01")
    if start < 0:
        return None
    nal_start = start + 3
    if (payload[nal_start] & 0x1F) != 7:
        return None
    reader = _BitReader(_rbsp_unescape(payload[nal_start + 1 : nal_start + 161]))
    try:
        profile = reader.bits(8)
        reader.bits(8)  # constraints
        reader.bits(8)  # level
        reader.ue()  # sps id
        chroma_format = 1
        if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
            chroma_format = reader.ue()
            if chroma_format == 3:
                reader.bit()
            reader.ue()  # bit depth luma
            reader.ue()  # bit depth chroma
            reader.bit()  # qpprime bypass
            if reader.bit():  # seq scaling matrix present
                for index in range(8 if chroma_format != 3 else 12):
                    if reader.bit():
                        _skip_scaling_list(reader, 16 if index < 6 else 64)
        reader.ue()  # log2_max_frame_num
        poc_type = reader.ue()
        if poc_type == 0:
            reader.ue()
        elif poc_type == 1:
            reader.bit()
            reader.ue()
            reader.ue()
            for _ in range(reader.ue()):
                reader.ue()
        reader.ue()  # max_num_ref_frames
        reader.bit()  # gaps
        width = (reader.ue() + 1) * 16
        height_units = (reader.ue() + 1) * 16
        frame_only = reader.bit()
        height = height_units if frame_only else height_units * 2
        if not frame_only:
            reader.bit()
        reader.bit()  # direct_8x8
        if reader.bit():  # frame cropping
            left = reader.ue()
            right = reader.ue()
            top = reader.ue()
            bottom = reader.ue()
            sub_width = 2 if chroma_format in (1, 2) else 1
            sub_height = 2 if chroma_format == 1 else 1
            width -= (left + right) * sub_width
            height -= (top + bottom) * sub_height * (1 if frame_only else 2)
        sar = (1, 1)
        if reader.bit():  # vui present
            if reader.bit():  # aspect_ratio_info_present
                aspect_id = reader.bits(8)
                table = {
                    0: (1, 1), 1: (1, 1), 2: (12, 11), 3: (10, 11), 4: (16, 11),
                    5: (40, 33), 6: (24, 11), 7: (20, 11), 8: (32, 11), 9: (80, 33),
                    10: (18, 11), 11: (15, 11), 12: (64, 33), 13: (160, 99),
                    14: (4, 3), 15: (3, 2), 16: (2, 1),
                }
                sar = table.get(aspect_id, (1, 1))
                if aspect_id == 255:
                    sar = (reader.bits(16), reader.bits(16))
        if width <= 0 or height <= 0 or sar[0] <= 0 or sar[1] <= 0:
            return None
        return (width * sar[0]) / (height * sar[1])
    except Exception:  # noqa: BLE001
        return None


def video_is_static(first: bytes, second: bytes) -> Optional[bool]:
    """比较两个分片的视频数据；返回 True=静止/异常，False=正常动态，None=无法判断。"""
    a = extract_video_payload(first)
    b = extract_video_payload(second)
    if len(a) < 200 or len(b) < 200:
        return None
    # 两个分片视频数据字节数完全相同，且无法识别为 H.264 -> 静帧/非视频占位
    if abs(len(a) - len(b)) <= 1 and not (looks_like_h264(a) or looks_like_h264(b)):
        return True
    if not (looks_like_h264(a) or looks_like_h264(b)):
        return None
    size = min(len(a), len(b), 24000)
    same = sum(1 for x, y in zip(a[:size], b[:size]) if x == y) / size
    return same > 0.35  # 正常动态画面相似度约 0.005~0.01


def probe(
    candidate: Dict[str, Any], timeout: float, key: str, quick: bool = False
) -> Optional[Tuple[float, str, Optional[float]]]:
    url = candidate["url"]
    if not identity_ok(url, key) or audio_only(url, key):
        return None
    if any(bad in url.lower() for bad in BAD_TOKENS):
        return None  # 已知无效源，直接拒绝（不参与打分）
    start = time.time()
    try:
        # 省流量模式只读 playlist 头部，不下载任何视频分片
        head_size = 2048 if quick else 4096
        raw, final_url = read_bytes(url, timeout, head_size)
        head = raw.decode("utf-8", errors="replace")
        if not ("#EXTM3U" in head or "#EXTINF" in head or "#EXT-X-" in head):
            return None
        lowered = head.lower()
        if "youtube.com/watch" in lowered or "bilibili.com/video" in lowered or "watch?v=" in lowered:
            return None

        # master playlist 跟随一层到真正的 media playlist
        if "#EXT-X-STREAM-INF" in head:
            sub = next(
                (line.strip() for line in head.splitlines() if line.strip() and not line.startswith("#")),
                None,
            )
            if not sub:
                return None
            raw, final_url = read_bytes(urljoin(final_url, sub), timeout, head_size)
            head = raw.decode("utf-8", errors="replace")

        media = [
            line.strip()
            for line in head.splitlines()
            if line.strip() and not line.startswith("#")
        ][:2]
        if not media:
            return None

        if quick:
            # 省流量：只确认 playlist 有媒体地址，不做分片/静帧/比例/指纹检测
            return round((time.time() - start) * 1000, 1), "", None

        # 下载前两个分片做三重校验：
        #   1) TS 包数量足够（排除空壳占位流）
        #   2) 提取视频数据比对相似度（排除静帧背景图，MD5 会因时间戳不同而漏检）
        #   3) 记录指纹用于跨频道去重（排除不同频道共用同一段内容的假源）
        fingerprints = []
        segments_data = []
        for segment in media:
            try:
                chunk, _ = read_bytes(urljoin(final_url, segment), timeout, 200000)
                if chunk[0:1] == b"\x47":
                    packets = chunk.count(b"\x47", 0, len(chunk) - len(chunk) % 188)
                    if packets < 30:  # 空壳占位流（如 catvod 只有几个 TS 包）
                        continue
                elif chunk[4:8] != b"ftyp":
                    continue
                fingerprints.append(hashlib.md5(chunk[:16384]).hexdigest())
                segments_data.append(chunk)
                if len(fingerprints) >= 2:
                    break
            except Exception:  # noqa: BLE001
                continue
        if not fingerprints:
            return None
        if len(fingerprints) == 2 and fingerprints[0] == fingerprints[1]:
            return None  # 相邻两片完全一样 -> 静态背景图
        if len(segments_data) == 2:
            static = video_is_static(segments_data[0], segments_data[1])
            if static is True:
                return None  # 视频画面静止 -> 背景图
        aspect = sps_aspect_ratio(extract_video_payload(segments_data[0])) if segments_data else None
        return round((time.time() - start) * 1000, 1), fingerprints[0], aspect
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 miserver 定制直播配置")
    parser.add_argument("--output", default="custom-config.json", help="输出文件（默认 custom-config.json）")
    parser.add_argument("--timeout", type=float, default=8.0, help="单条线路检测超时秒数")
    parser.add_argument("--workers", type=int, default=24, help="并发检测数")
    parser.add_argument("--per-channel", type=int, default=5, help="每个频道保留的线路数")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="省流量模式：只验证 playlist 可达，不下载视频分片（适合手机/Termux 定时更新）",
    )
    parser.add_argument(
        "--progress-file", default="",
        help="进度文件路径，实时写入 '已完成 总数'，供外部渲染进度条",
    )
    args = parser.parse_args()

    targets: List[str] = CCTV_KEYS + WEISH_KEYS + list(SPECIAL_TARGETS)
    display: Dict[str, str] = {}
    group_of: Dict[str, str] = {}
    for key in CCTV_KEYS:
        base = key.replace("CCTV", "").rstrip("+")
        display[key] = key if key in ("CCTV5+", "CCTV4欧洲", "CCTV4美洲") else f"CCTV{base} {CCTV_DESC.get(int(base), '')}".strip()
        group_of[key] = "央视"
    for key in WEISH_KEYS:
        display[key] = key
        group_of[key] = "卫视"
    for key, (name, group, _) in SPECIAL_TARGETS.items():
        display[key] = name
        group_of[key] = group

    candidates: Dict[str, List[Dict[str, Any]]] = {key: [] for key in targets}
    for source in SOURCES:
        try:
            text = fetch(source["url"])
            entries = parse_txt(text) if source["format"] == "txt" else parse_m3u(text)
        except Exception as exc:  # noqa: BLE001
            log(f"[跳过] {source['label']}: {exc}")
            continue
        found = 0
        for entry in entries:
            target = canonical_target(entry["name"])
            if not target or target[0] not in candidates:
                continue
            key = target[0]
            candidates[key].append(
                {
                    "url": entry["url"],
                    "logo": entry.get("logo", ""),
                    "rt": entry.get("rt"),
                    "label": source["label"],
                    "priority": source["priority"],
                }
            )
            found += 1
        log(f"[源] {source['label']}: {len(entries)} 条记录，命中 {found} 条目标频道")

    # 检测前先按来源优先级和源站响应时间截断，避免无意义地测几千条。
    for key, items in candidates.items():
        items.sort(key=lambda x: (x["priority"], x["rt"] if x["rt"] is not None else 9999))
        candidates[key] = items[: max(args.per_channel * 3, 15)]

    jobs: List[Tuple[str, Dict[str, Any]]] = [
        (key, item) for key, items in candidates.items() for item in items
    ]
    total_jobs = len(jobs)
    log(f"[检测] 共 {total_jobs} 条候选线路")

    progress_file = args.progress_file

    def write_progress(done: int) -> None:
        """把进度写到状态文件，供 svc-updater.sh 渲染进度条。"""
        if not progress_file:
            return
        try:
            Path(progress_file).write_text(f"{done} {total_jobs}\n", encoding="utf-8")
        except OSError:
            pass

    write_progress(0)
    latencies: List[Optional[Tuple[float, str, Optional[float]]]] = [None] * total_jobs
    if total_jobs:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            future_to_index = {
                executor.submit(probe, item, args.timeout, key, args.quick): index
                for index, (key, item) in enumerate(jobs)
            }
            finished = 0
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    latencies[index] = future.result()
                except Exception:  # noqa: BLE001
                    latencies[index] = None
                finished += 1
                if finished % 5 == 0 or finished == total_jobs:
                    write_progress(finished)
                    log(f"[进度] {finished * 100 // total_jobs}% ({finished}/{total_jobs})")
    else:
        write_progress(0)

    alive: Dict[str, List[Tuple[Dict[str, Any], float]]] = {key: [] for key in targets}
    for (key, item), result in zip(jobs, latencies):
        if result is not None:
            item["aspect"] = result[2]  # SPS 显示宽高比，供打分使用
            alive[key].append((item, result[0]))

    # 跨频道内容指纹比对：不同频道若播同一段媒体，说明是占位/假源，整批剔除
    # 省流量模式没有分片指纹，跳过这一步
    fp_owners: Dict[str, set] = {}
    if not args.quick:
        for (key, item), result in zip(jobs, latencies):
            if result is not None and result[1]:
                fp_owners.setdefault(result[1], set()).add(key)
    fake_fps = {fp for fp, owners in fp_owners.items() if len(owners) > 1}

    # 按频道剔除假源线路
    flagged: set = set()
    for (key, item), result in zip(jobs, latencies):
        if result and result[1] in fake_fps:
            flagged.add(id(item))
    for key in targets:
        before = len(alive[key])
        alive[key] = [(item, latency) for item, latency in alive[key] if id(item) not in flagged]
        if before != len(alive[key]):
            log(f"[剔除] {display.get(key, key)}: 命中跨频道重复占位内容，移除 {before - len(alive[key])} 条")
    if fake_fps:
        log(f"[检测] 共发现 {len(fake_fps)} 个跨频道重复的假源内容")

    channels: Dict[str, List[Dict[str, Any]]] = {group: [] for group in GROUP_ORDER}
    for key in targets:
        rows = alive[key]
        rows.sort(key=lambda pair: -score(pair[0], pair[1], key))
        if not rows:
            log(f"[缺失] {display[key]}: 无可用线路")
            continue
        seen_urls = set()
        urls = []
        for item, _ in rows:
            clean = item["url"].split("$", 1)[0]
            if clean in seen_urls:
                continue
            seen_urls.add(clean)
            urls.append(f"{clean}${item['label']}")
            if len(urls) >= args.per_channel:
                break
        logo = next((item["logo"] for item, _ in rows[: args.per_channel] if item.get("logo")), "")
        channel: Dict[str, Any] = {"name": display[key], "urls": urls}
        if key in CCTV_KEYS:
            channel["tvgId"] = key.split("欧洲")[0].split("美洲")[0]
        channel["logo"] = logo or LOGO.replace("{name}", quote(display[key], safe=""))
        channels[group_of[key]].append(channel)
        log(f"[可用] {display[key]}: {len(rows)} 条可用，保留 {len(urls)} 条（首选 {rows[0][1]:.0f}ms {rows[0][0]['label']}）")

    groups = [
        {"name": group, "channel": channels[group]}
        for group in GROUP_ORDER
        if channels[group]
    ]
    lives: List[Dict[str, Any]] = [
        {"name": "定制频道（实测筛选）", "groups": groups, "epg": EPG, "timeZone": TIMEZONE, "boot": False}
    ]
    for name, url in (
        ("CCSH 完整源（直连）", SOURCES[0]["url"]),
        ("CCSH 完整源（镜像）", GH_PROXY + SOURCES[0]["url"]),
        ("公共源（直连）", SOURCES[1]["url"]),
    ):
        lives.append({"name": name, "url": url, "epg": EPG, "timeZone": TIMEZONE, "boot": False})

    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"lives": lives}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total_channels = sum(len(group["channel"]) for group in groups)
    total_urls = sum(len(channel["urls"]) for group in groups for channel in group["channel"])
    log(f"[完成] {output}")
    log(f"分组 {len(groups)} 个，频道 {total_channels} 个，线路 {total_urls} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
