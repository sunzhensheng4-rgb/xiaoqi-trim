#!/usr/bin/env python3
"""裁剪小七模块中的 YouTube 相关内容, 并把模块改名为 Sun定制模块。

用法: python3 scripts/patch.py <上游文件> <输出文件>
只做 5 处删除和 1 处改名 (#!name 行), 其余内容原样保留 (含原有换行符)。
任一目标未按预期命中时以非零码退出, 避免上游改格式后悄悄产出坏文件。
"""
import sys

DROP_LINES = {
    "DOMAIN,ads.youtube.com,REJECT",
    "DOMAIN,pagead2.googlevideo.com,REJECT",
    "DOMAIN,s.youtube.com,REJECT",
}
SCRIPT_PREFIX = "YouTube响应体 = type=http-response"
HOSTNAME_PREFIX = "hostname = %APPEND% "
HOSTNAME_DROP = "youtubei.googleapis.com"
NAME_PREFIX = "#!name="
NEW_NAME_LINE = "#!name=Sun定制模块"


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

    counts = {"domain": 0, "script": 0, "hostname": 0, "name": 0}
    out = []
    for line in lines:
        body, eol = split_eol(line)
        if body.startswith(NAME_PREFIX):
            counts["name"] += 1
            out.append(NEW_NAME_LINE + eol)
            continue
        if body in DROP_LINES:
            counts["domain"] += 1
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
    if counts["domain"] != 3:
        problems.append("DOMAIN target lines hit %d (expected 3)" % counts["domain"])
    if counts["script"] != 1:
        problems.append("YouTube script lines hit %d (expected 1)" % counts["script"])
    if counts["hostname"] != 1:
        problems.append("hostname entry hit %d (expected 1)" % counts["hostname"])
    if counts["name"] != 1:
        problems.append("name line hit %d (expected 1)" % counts["name"])
    if problems:
        print("patch did not apply as expected, refusing to write output:", file=sys.stderr)
        for p in problems:
            print(" -", p, file=sys.stderr)
        return 1

    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.writelines(out)
    print("done: removed 3 domain lines, 1 script line, 1 hostname entry; renamed module")
    return 0


if __name__ == "__main__":
    sys.exit(main())
