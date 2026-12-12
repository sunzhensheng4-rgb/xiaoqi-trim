#!/usr/bin/env python3
"""小七模块 -> Sun定制模块(精简版)。

在原 patch 基础上(删 YouTube/QUIC、改名、icloud/GitHub/graph 改指)再做精简:
- [Rule] 全部保留(域名级广告拦截不丢)
- [Header Rewrite]/[URL Rewrite]/[Body Rewrite]/[Map Local]/[Script]
  只保留 Sun 手机上装了的 App 相关条目 + 通用广告 SDK(穿山甲/优量汇等,
  开屏广告多走这些 SDK), 其余 App 的脚本/改写全部删除
- [MITM] hostname 只保留与保留条目对应的域名, 解密范围大幅缩小

Sun 的 App(2026-12-12 截图): 微信 QQ 支付宝 淘宝 京东 拼多多 美团 抖音
抖音商城 闲鱼 转转 58同城 BOSS直聘 腾讯视频 QQ音乐 央视影音 高德 滴滴
嘀嗒 携程 12306 交管12123 中国移动 工行 浦发 云闪付 京东金融 米家
海信爱家 萤石云 汽车之家 安居客 美柚 WPS 钉钉 Claude ChatGPT Muse
DeepSeek Telegram TikTok X YouTube Spotify GitHub Gmail 彩云天气
顺丰骑士 美图秀秀 阿里云盘 皮皮虾 等。

用法: python3 scripts/patch.py <上游文件> <输出文件>
任一原 patch 目标未按预期命中时以非零码退出。
"""
import re
import sys

DROP_LINES = {
    "AND,((PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
    "DOMAIN,ads.youtube.com,REJECT",
    "DOMAIN,pagead2.googlevideo.com,REJECT",
    "DOMAIN,s.youtube.com,REJECT",
}
SCRIPT_PREFIX = "YouTube响应体 = type=http-response"
HOSTNAME_PREFIX = "hostname = %APPEND% "
HOSTNAME_DROP = "youtubei.googleapis.com"
NAME_PREFIX = "#!name="
NEW_NAME_LINE = "#!name=Sun定制模块"
REPLACE_LINES = {
    "DOMAIN-SUFFIX,icloud.com,DIRECT": "DOMAIN-SUFFIX,icloud.com,🍎 苹果服务",
    "DOMAIN,raw.githubusercontent.com,DIRECT": "DOMAIN,raw.githubusercontent.com,♻️ 自动选择",
    "DOMAIN,github.com,DIRECT": "DOMAIN,github.com,♻️ 自动选择",
    "DOMAIN,githubusercontent.com,DIRECT": "DOMAIN,githubusercontent.com,♻️ 自动选择",
    "DOMAIN-SUFFIX,github.com,DIRECT": "DOMAIN-SUFFIX,github.com,♻️ 自动选择",
    "DOMAIN-SUFFIX,githubusercontent.com,DIRECT": "DOMAIN-SUFFIX,githubusercontent.com,♻️ 自动选择",
    "DOMAIN-SUFFIX,graph.facebook.com,REJECT": "DOMAIN-SUFFIX,graph.facebook.com,♻️ 自动选择",
}

# Sun 装了的 App 的域名/名称关键词(小写子串匹配, 匹配范围不含 script-path,
# 避免脚本托管在 github 上导致全部误留)
APP_KEYS = [
    # 微信/QQ/腾讯系
    "weixin", "wechat", "servicewechat", "qq.com", "tencentmusic",
    "tencentvideo", "v.qq", "y.qq", "qqmusic",
    # 阿里系: 支付宝/淘宝/闲鱼/菜鸟/阿里云盘
    "alipay", "alicdn", "taobao", "tmall", "xianyu", "goofish",
    "cainiao", "alibaba", "alipan", "adrive", "alimail",
    # 京东/拼多多/美团
    "jd.com", "jingdong", "jd_json", "jingxi", "jd_v2", "jcloud",
    "pinduoduo", "yangkeduo", "pdd", "meituan", "dianping", "sankuai",
    # 抖音/皮皮虾/字节系
    "douyin", "aweme", "amemv", "snssdk", "toutiao", "pstatp",
    "bytedance", "iesdouyin", "byteimg", "ppx",
    # 二手/招聘/生活
    "zhuanzhuan", "58.com", "58cdn", "wuba", "zhipin",
    "autohome", "anjuke", "meiyou", "seeyouyima",
    # 视频/音乐
    "cctv", "yangshipin", "spotify",
    # 出行
    "amap", "autonavi", "didi", "xiaojukeji", "didapinche",
    "ctrip", "12306", "12123", "tmri",
    # 运营商/银行/支付
    "10086", "cmcc", "chinamobile", "mcloud", "139.com",
    "icbc", "spdb", "unionpay", "95516",
    # 智能家居
    "mijia", "xiaomi", "mishop", "miui", "mi.com", "hisense",
    "ezviz", "ys7",
    # 办公/工具
    "wps", "kingsoft", "dingtalk", "caiyun", "shunfeng",
    "sf-express", "meitu",
    # 国外/AI
    "claude", "anthropic", "openai", "chatgpt", "facebook",
    "meta.ai", "deepseek", "telegram", "tiktok", "twitter",
    "github", "gmail",
    # 通用广告 SDK(各 App 开屏多走这些, 保留才去得干净)
    "pangolin", "pglstatp", "gdt.qq", "ads.qq", "e.qq",
    "ksad", "sigmob", "beizi", "mobads", "doubleclick",
    "googleads", "adsense", "adunion", "tanx", "alimama",
]
# 名字明确是 Sun 没装的 App, 即使 pattern 撞上共享域名也删
DENY_NAME_PREFIXES = (
    "zhihu", "mstand", "fliggy", "freshippo", "sexytea", "lawson",
    "manner", "cotti", "eleme", "ddxq", "pupu", "soul", "weibo",
    "xiaohongshu", "bilibili", "coolapk", "smzdm", "qidian",
    "ximalaya", "kuwo", "netease", "163music", "163news",
)
SLIM_SECTIONS = {"Header Rewrite", "URL Rewrite", "Body Rewrite",
                 "Map Local", "Script"}


def split_eol(line):
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    return line, ""


def keep_slim_line(body):
    name = body.split("=", 1)[0].strip().lower()
    if name.startswith(DENY_NAME_PREFIXES):
        return False
    hay = body.lower().split("script-path=")[0]
    return any(k in hay for k in APP_KEYS)


def main():
    if len(sys.argv) != 3:
        print("usage: patch.py <input> <output>", file=sys.stderr)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "r", encoding="utf-8", newline="") as f:
        lines = f.readlines()

    counts = {"domain": 0, "script": 0, "hostname": 0, "name": 0, "quic": 0}
    replace_hits = {k: 0 for k in REPLACE_LINES}
    slim_stats = {}
    out = []
    kept_text = []          # 保留的改写/脚本原文, 供 MITM hostname 对照
    hostname_slots = []     # (out 下标, entries, eol)
    section = ""
    for line in lines:
        body, eol = split_eol(line)
        m = re.match(r"^\[(.+)\]\s*$", body.strip())
        if m:
            section = m.group(1)
            out.append(line)
            continue
        if body.startswith(NAME_PREFIX):
            counts["name"] += 1
            out.append(NEW_NAME_LINE + eol)
            continue
        if body in DROP_LINES:
            counts["quic" if body.startswith("AND,") else "domain"] += 1
            continue
        if body in REPLACE_LINES:
            replace_hits[body] += 1
            out.append(REPLACE_LINES[body] + eol)
            continue
        if body.startswith(SCRIPT_PREFIX):
            counts["script"] += 1
            continue
        if section in SLIM_SECTIONS and body.strip() \
                and not body.strip().startswith("#"):
            st = slim_stats.setdefault(section, [0, 0])
            st[0] += 1
            if keep_slim_line(body):
                st[1] += 1
                kept_text.append(body.lower().replace("\\.", "."))
                out.append(line)
            continue
        if body.startswith(HOSTNAME_PREFIX):
            entries = body[len(HOSTNAME_PREFIX):].split(",")
            if HOSTNAME_DROP in entries:
                entries.remove(HOSTNAME_DROP)
                counts["hostname"] += 1
            hostname_slots.append((len(out), entries, eol))
            out.append(line)  # 占位, 下面按保留条目过滤后回填
            continue
        out.append(line)

    # MITM hostname: 只留与保留条目对应或命中 App 关键词的域名
    blob = "\n".join(kept_text)
    host_total = host_kept = 0
    for idx, entries, eol in hostname_slots:
        kept_entries = []
        for e in entries:
            host_total += 1
            core = e.strip().lstrip("-").lstrip("*").lstrip(".").lower()
            if core and (core in blob
                         or any(k in core for k in APP_KEYS)):
                kept_entries.append(e)
                host_kept += 1
        out[idx] = HOSTNAME_PREFIX + ",".join(kept_entries) + eol

    problems = []
    if counts["quic"] != 1:
        problems.append("QUIC block line hit %d (expected 1)" % counts["quic"])
    if counts["domain"] != 3:
        problems.append("DOMAIN target lines hit %d (expected 3)" % counts["domain"])
    if counts["script"] != 1:
        problems.append("YouTube script lines hit %d (expected 1)" % counts["script"])
    if counts["hostname"] != 1:
        problems.append("hostname entry hit %d (expected 1)" % counts["hostname"])
    if counts["name"] != 1:
        problems.append("name line hit %d (expected 1)" % counts["name"])
    for k, v in replace_hits.items():
        if v != 1:
            problems.append("replace line %r hit %d (expected 1)" % (k, v))
    if problems:
        print("patch did not apply as expected, refusing to write output:",
              file=sys.stderr)
        for p in problems:
            print(" -", p, file=sys.stderr)
        return 1

    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.writelines(out)
    print("done: slim module written")
    for sec, (total, kept) in slim_stats.items():
        print("  [%s] %d -> %d" % (sec, total, kept))
    print("  [MITM hostname] %d -> %d" % (host_total, host_kept))
    return 0


if __name__ == "__main__":
    sys.exit(main())
