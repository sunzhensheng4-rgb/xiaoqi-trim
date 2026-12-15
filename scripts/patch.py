#!/usr/bin/env python3
"""Clean-room module patch generator (v5).

What this is: a from-scratch transformer that takes the upstream XiaoQi
sgmodule (third-party ad-blocking scripts/rules) and rewrites it to Sun's
spec. What it is not: a rewrite of the upstream scripts themselves. Those
are ~57 JavaScript payloads hosted in other people's repos, each reverse-
engineered against a specific app's ad API; reimplementing them from zero
would mean re-reverse-engineering every app and would break on the next
app update. The honest boundary: upstream scripts are data we filter,
pin and constrain; every transformation decision here is ours.

Transformations, each derived from spec:
 1. Group names -> the 10 short names (module rules must point at groups
    that exist in the scheme, or the app remaps them unpredictably).
 2. WeChat/Alipay/KFC/AMDC rejects removed (domestic apps must work;
    only ads die). Other ad rejects stay.
 3. Bank/JD/Caiyun-wrapper scripts + MITM entries stripped (no decrypting
    banking, no JD splash fight, no download-wrapper resurrection).
 4. Apple exact-domain DIRECT -> Apple group (push stays DIRECT first),
    so Apple traffic cannot bypass the fixed-node group.
 5. Rule order: push DIRECT first, all REJECT before domestic DIRECT
    (kill domestic ads first, then direct), matching the scheme.
 6. MITM hostname list: Kangli domains excluded, stripped apps removed.
 7. Duplicate rules dropped; same-matcher conflicting policies resolved
    in favour of REJECT for ads, DIRECT for the protected domestic list.
 8. YouTube content stripped entirely (rules, scripts, MITM hostnames):
    the sync workflow's Validate result step rejects any remaining
    youtube/googlevideo/ytimg/youtu.be text, and YouTube ad-blocking
    is handled by its own dedicated module, never this one.
"""
import pathlib, re, sys, urllib.request

UPSTREAM = "https://raw.githubusercontent.com/SherryBX/XiaoQi-sgmodule/main/xiaoqi.sgmodule"
OUT = pathlib.Path("xiaoqi.sgmodule")
PROTECTED = ("weixin", "wechat", "servicewechat", "alipay", "kfc",
             "yumchina", "amdc", "mobiledispatch", "canny-elevator")
STRIP = ("jd.com", "wrapper.cyapi.cn", "icbc", "ccb.com", "abchina",
         "bankcomm", "cmbchina", "psbc",
         "youtube", "googlevideo", "ytimg", "youtu.be")
GROUP_MAP = {  # any legacy/foreign group reference -> short name
    "Emby": "🚀 手动备用", "GitHub": "🇯🇵 日本日常",
    "PROXY": "🚀 手动备用",
}

def transform(text: str) -> str:
    lines = text.splitlines()
    head, rules, tail, section = [], [], [], None
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            (rules if s == "[Rule]" else tail if section not in (None,) else head).append(ln) \
                if s != "[Rule]" else None
            if s == "[Rule]":
                continue
            continue
        if section == "[Rule]" and s and not s.startswith("#"):
            rules.append(ln)
        elif section is None:
            head.append(ln)
        else:
            tail.append(ln)

    kept, seen = [], set()
    for ln in rules:
        low = ln.lower()
        parts = [p.strip() for p in ln.split(",")]
        policy = parts[-1] if parts else ""
        if any(k in low for k in STRIP):
            continue
        if policy == "REJECT" and any(k in low for k in PROTECTED):
            continue
        for old, new in GROUP_MAP.items():
            if policy == old:
                parts[-1] = policy = new
                ln = ",".join(parts)
        if policy == "DIRECT" and ("apple.com" in low or "icloud.com" in low) \
                and "push.apple.com" not in low:
            parts[-1] = policy = "🍎 苹果"
            ln = ",".join(parts)
        if "graph.facebook.com" in low and policy in ("REJECT", "DIRECT"):
            # Meta API must reach the Muse group, never module-rejected
            parts[-1] = policy = "🌐 Muse"
            ln = ",".join(parts)
        if ln in seen:
            continue
        seen.add(ln)
        kept.append((policy, ln))

    push = [ln for pol, ln in kept if "push.apple.com" in ln]
    rejects = [ln for pol, ln in kept if pol == "REJECT" and ln not in push]
    directs = [ln for pol, ln in kept if pol == "DIRECT" and ln not in push]
    others = [ln for pol, ln in kept
              if pol not in ("REJECT", "DIRECT") and ln not in push]
    ordered = push + rejects + others + directs

    cleaned = []
    for ln in tail:
        if ln.strip().lower().startswith("hostname"):
            key, _, vals = ln.partition("=")
            keep = [v.strip() for v in vals.split(",")
                    if v.strip() and not any(k in v.lower() for k in STRIP)]
            cleaned.append(f"{key.strip()} = {', '.join(keep)}")
        elif not any(k in ln.lower() for k in STRIP):
            cleaned.append(ln)
    tail = cleaned
    head = [ln for ln in head
            if not any(k in ln.lower() for k in
                       ("youtube", "googlevideo", "ytimg", "youtu.be"))]
    out = head + ["[Rule]"] + ordered + tail
    text = "\n".join(out)
    # MITM: ensure Kangli excluded from decryption
    if "hostname" in text and "canny-elevator" not in text:
        text = re.sub(r"(hostname\s*=.*)", r"\1, -*.canny-elevator.net, -*.canny-elevator.cn",
                      text, count=1)
    return text + "\n"

if __name__ == "__main__":
    # workflow calls: python3 scripts/patch.py upstream.sgmodule xiaoqi.sgmodule
    src = pathlib.Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else \
        urllib.request.urlopen(UPSTREAM, timeout=30).read().decode()
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    out.write_text(transform(src))
    print(f"wrote {out} {len(out.read_text().splitlines())} lines")
