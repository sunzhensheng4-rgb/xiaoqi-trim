#!/usr/bin/env python3
"""裁剪小七模块中的 YouTube 相关内容, 把模块改名为 Sun定制模块,
删掉模块置顶的 QUIC 拦截行 (它会拦死苹果 PCC relay 的 UDP),
并改写模块自带的直连白名单:
- icloud.com 整域改指「🍎 苹果服务」策略组 (跟随 Clash 方案的总开关)
- GitHub 相关 5 行改指「♻️ 自动选择」 (GitHub 在国内直连不通)
- graph.facebook.com 原被模块 REJECT, 会掐死 Muse/Meta 应用的接口调用,
  改指「🇺🇸 美国故障转移」 (Meta 服务只走美国, 与方案口径一致)

用法: python3 scripts/patch.py <上游文件> <输出文件>
只做 6 处删除、1 处改名 (#!name 行) 和 7 处改写, 其余内容原样保留 (含原有换行符)。
任一目标未按预期命中时以非零码退出, 避免上游改格式后悄悄产出坏文件。
"""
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
    "DOMAIN-SUFFIX,graph.facebook.com,REJECT": "DOMAIN-SUFFIX,graph.facebook.com,🇺🇸 美国故障转移",
}


def split_eol(line):
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    return line, ""


def main():
    if len(sys.argv) != 3:
        print("usage: patch.py <input> <output>", file=sys.stderr)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "r", encoding="utf-8", newline="") as f:
        lines = f.readlines()

    counts = {"domain": 0, "script": 0, "hostname": 0, "name": 0, "quic": 0}
    replace_hits = {k: 0 for k in REPLACE_LINES}
    out = []
    for line in lines:
        body, eol = split_eol(line)
        if body.startswith(NAME_PREFIX):
            counts["name"] += 1
            out.append(NEW_NAME_LINE + eol)
            continue
        if body in DROP_LINES:
            if body.startswith("AND,"):
                counts["quic"] += 1
            else:
                counts["domain"] += 1
            continue
        if body in REPLACE_LINES:
            replace_hits[body] += 1
            out.append(REPLACE_LINES[body] + eol)
            continue
        if body.startswith(SCRIPT_PREFIX):
            counts["script"] += 1
            continue
        if body.startswith(HOSTNAME_PREFIX):
            entries = body[len(HOSTNAME_PREFIX):].split(",")
            if HOSTNAME_DROP in entries:
                entries.remove(HOSTNAME_DROP)
                counts["hostname"] += 1
                line = HOSTNAME_PREFIX + ",".join(entries) + eol
        out.append(line)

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
        print("patch did not apply as expected, refusing to write output:", file=sys.stderr)
        for p in problems:
            print(" -", p, file=sys.stderr)
        return 1

    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.writelines(out)
    print("done: removed QUIC block, 3 domain lines, 1 script line, 1 hostname entry; renamed module; retargeted 1 icloud.com + 5 github whitelist lines + 1 facebook graph line")
    return 0


if __name__ == "__main__":
    sys.exit(main())
