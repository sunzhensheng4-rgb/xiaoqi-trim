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
 9. Ezviz (ys7.com) ads stay blocked but stop the retry loop
    (2026-12-15 16:07 log: api.ys7.com cycled ~0.7s, 140 module hits
    in 30s, app stuck on startup): the /api/ads REJECT rule and the
    reject/reject-200 URL rewrites become Map Local success-envelope
    empty mocks ({"code":"200","msg":"success","data":{}}), so the app
    gets a valid empty ad response instead of a dropped connection it
    retries. Pure ad domains (ad-material/adx.ys7.com) stay REJECT.
    The station master-config script is stripped: it deleted
    serviceList entries leaving null holes in the main interface
    response; station now passes through untouched.
10. Dead remote resources stripped: every script-path and MapLocal
    remote-file URL in the generated module was HEAD-checked
    (2026-12-15, 185 unique URLs); the two 404s below caused the
    app's 8 skipped lines (7 NetEase wyres script lines + 1 Caiyun
    mock file line). Any line whose script-path / MapLocal file URL
    is in DEAD_URLS is dropped, so import skips nothing.
"""
import pathlib, re, sys, urllib.request

UPSTREAM = "https://raw.githubusercontent.com/SherryBX/XiaoQi-sgmodule/main/xiaoqi.sgmodule"
OUT = pathlib.Path("xiaoqi.sgmodule")
PROTECTED = ("weixin", "wechat", "servicewechat", "alipay", "kfc",
             "yumchina", "amdc", "mobiledispatch", "canny-elevator")
STRIP = ("jd.com", "wrapper.cyapi.cn", "icbc", "ccb.com", "abchina",
         "bankcomm", "cmbchina", "psbc",
         "youtube", "googlevideo", "ytimg", "youtu.be")
DEAD_URLS = (  # HEAD-verified 404 on 2026-12-15; app skips these lines
    "https://raw.githubusercontent.com/Keywos/rule/main/script/wy/js/wyres.js",
    "https://raw.githubusercontent.com/Keywos/rule/main/mocks/caiyun.json",
)
YS7_MOCK_BODY = '{\\"code\\":\\"200\\",\\"msg\\":\\"success\\",\\"data\\":{}}'
YS7_MOCKS = (
    r"(?i)^https:\/\/(api|i)\.ys7\.com\/api\/ads"
    f' data-type=text data="{YS7_MOCK_BODY}" header="Content-Type:application/json"',
    r"(?i)^https:\/\/api\.ys7\.com.*\/getAdvertising"
    f' data-type=text data="{YS7_MOCK_BODY}" header="Content-Type:application/json"',
)

def _remote_urls(ln: str):
    """URLs the app downloads at import: script-path + MapLocal file."""
    urls = re.findall(r"script-path\s*=\s*([^,\s]+)", ln)
    urls += re.findall(r'data-type\s*=\s*file\s+data\s*=\s*"?([^"\s]+)', ln)
    return [u.strip('"') for u in urls]

def _is_dead(ln: str) -> bool:
    return any(u in DEAD_URLS for u in _remote_urls(ln))

def _is_wrapper(ln: str) -> bool:
    # Caiyun wrapper host appears regex-escaped (wrapper\\.cyapi\\.cn),
    # which the plain STRIP substring never matched; normalize first.
    return "wrapper.cyapi.cn" in ln.lower().replace("\\", "")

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
        if any(k in low for k in STRIP) or _is_dead(ln) or _is_wrapper(ln):
            continue
        if policy == "REJECT" and any(k in low for k in PROTECTED):
            continue
        if policy == "REJECT" and "ys7.com" in low.replace("\\", "") \
                and "/api/ads" in low.replace("\\", ""):
            continue  # Ezviz ad API: Map Local mock below, not a drop
        for old, new in GROUP_MAP.items():
            if policy == old:
                parts[-1] = policy = new
                ln = ",".join(parts)
        if policy == "DIRECT" and ("apple.com" in low or "icloud.com" in low) \
                and "push.apple.com" not in low:
            parts[-1] = policy = "🍎 苹果"
            ln = ",".join(parts)
        # Foreign whitelist DIRECT in upstream bypasses the scheme entirely
        # (module rules run first): github.com DIRECT caused 34 dial
        # timeouts on cellular 2026-12-15 12:11-12:12, github unreachable
        # direct. Foreign services must point at their scheme group.
        FOREIGN_DIRECT = ("github.com", "githubusercontent.com",
                          "githubassets.com", "dns.google",
                          "cloudflare-dns.com", "cdnjs.cloudflare.com",
                          "dropbox.com")
        if policy == "DIRECT" and any(k in low for k in FOREIGN_DIRECT):
            parts[-1] = policy = "🇯🇵 日本日常"
            ln = ",".join(parts)
        if policy == "DIRECT" and "facebook.com" in low or "graph.facebook.com" in low and policy in ("REJECT", "DIRECT"):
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
    section = None
    ys7_banner_done = False
    for ln in tail:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            cleaned.append(ln)
            if s == "[Map Local]":
                cleaned.extend(YS7_MOCKS)
            continue
        norm = ln.lower().replace("\\", "")
        if "ys7.com" in norm:
            if section == "[URL Rewrite]" and "- reject" in norm:
                continue  # Ezviz ad rewrites -> Map Local mocks
            if section == "[Script]":
                continue  # station master config passes through untouched
            if section == "[Map Local]" and "/api/ads" in norm:
                continue  # replaced by YS7_MOCKS success-envelope mock
            if section == "[Map Local]" and "bannerinfo" in norm:
                if ys7_banner_done:
                    continue  # upstream has two bannerInfo mocks; keep one
                ys7_banner_done = True
                ln = (r"(?i)^https:\/\/\w+\.ys7\.com\/v\d\/config"
                      r"\/service\/entrance\/bannerInfo"
                      f' data-type=text data="{YS7_MOCK_BODY}"'
                      ' header="Content-Type:application/json"')
        if ln.strip().lower().startswith("hostname"):
            key, _, vals = ln.partition("=")
            keep = [v.strip() for v in vals.split(",")
                    if v.strip() and not any(k in v.lower() for k in STRIP)]
            cleaned.append(f"{key.strip()} = {', '.join(keep)}")
        elif not any(k in ln.lower() for k in STRIP) \
                and not _is_dead(ln) and not _is_wrapper(ln):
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
