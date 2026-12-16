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
10. MITM hostname narrowing (A step): drop only entries no
    Header/URL/Body/MapLocal/Script pattern references (conservative
    pattern-host coverage audit; see _narrow_mitm). The earlier
    1598->298 estimate did not reproduce and would have broken
    path-based URL/MapLocal ad blocking; real unreferenced count
    is ~65. Based on repair v6 (Ezviz mock already live), not v3.
11. Installed-app trim (final): Script/Body/URL/MapLocal/Header entries
    for apps the user does not have are dropped (inventory confirmed
    unchanged 2026-12-16); Rule section untouched. MITM narrowing
    then shrinks hostname to kept patterns only. This, not hostname
    count alone, cuts script/body concurrency memory.
12. Dead remote resources stripped: every script-path and MapLocal
    remote-file URL in the generated module was HEAD-checked
    (2026-12-15, 185 unique URLs); the two 404s below caused the
    app's 8 skipped lines (7 NetEase wyres script lines + 1 Caiyun
    mock file line). Any line whose script-path / MapLocal file URL
    is in DEAD_URLS is dropped, so import skips nothing.
13. China Mobile splash narrow patch (repair v9, 2026-12-17): the
    CMCC app splash survived because only startInit was rejected;
    splash/popup ads come from explorePage/getAdverList, dropsAdver,
    homepagePopup and homePage/getPopupInfo on client.app.coc.10086.cn.
    One URL Rewrite reject-200 covers exactly those ad endpoints
    (business interfaces untouched), and the host is added to MITM
    so the https path is visible. Cached splash material may show
    once until the app cache is cleared.
14. Full installed-app ad audit (repair v10, 2026-12-17): JD section
    restored (was stripped when JD splash was abandoned; user now
    wants every installed app covered incl. splash), Tencent Video
    iacc.qq.com whole-domain REJECT removed so the dedicated script
    module can rewrite its response (hosts added to MITM), Autohome
    already had 24 upstream REJECTs + 3 gap domains, plus gap
    domains from public sets for Meiyou/MobileCloud/CMCC/Meitu/
    Xiaomi/JD, and ad.oceanengine.com flipped DIRECT->REJECT
    (ad.12306.cn stays DIRECT: its script rewrites the request). Pipixia,
    SPDB, Jiaoguan12123, 96333 have no public ad-domain evidence;
    no guessed domains added (Pipixia covered only via ByteDance
    shared SDK rejects). WeChat untouched, banks other than SPDB
    untouched, Ezviz mock kept, push first.
15. Gaode iasdkauth mock stripped (daily audit 2026-12-17): upstream
    Map Local answers dualstack-(arestapi|restios).amap.com
    /v\\d/iasdkauth with an empty body. That endpoint is Gaode's
    auth/config handshake, not an ad; faking an empty response
    risks breaking app auth and violates the standing rule that
    the iasdkauth mock must not be carried back. The line is
    dropped in every tail section; MITM narrowing then removes
    any hostname only that pattern referenced. Gaode splash/ad
    rewrites (splash_screen, startup/init, etc.) are untouched.
"""
import pathlib, re, sys, urllib.request

UPSTREAM = "https://raw.githubusercontent.com/SherryBX/XiaoQi-sgmodule/main/xiaoqi.sgmodule"
OUT = pathlib.Path("xiaoqi.sgmodule")
PROTECTED = ("weixin", "wechat", "servicewechat", "alipay", "kfc",
             "yumchina", "amdc", "mobiledispatch", "canny-elevator")
STRIP = ("wrapper.cyapi.cn", "icbc", "ccb.com", "abchina",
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

CMCC_SPLASH = (
    r"^https:\/\/client\.app\.coc\.10086\.cn\/biz-orange\/DN\/"
    r"(explorePage\/getAdverList|dropsAdver.*|homepagePopup\/.*|homePage\/getPopupInfo)"
    " - reject-200"
)
CMCC_HOST = "client.app.coc.10086.cn"
EXTRA_REJECTS = tuple(f"DOMAIN,{d},REJECT" for d in (
    "trace.seeyouyima.com", "ad.caiyunapp.com",
    "go.10086.cn", "navi.gd.chinamobile.com",
    "analytics.webproxy.idc.chinamobile.com",
    "cloudcollect.meitudata.com", "sentry-26.meitu.com",
    "stats.autohome.com.cn", "alert.autohome.com.cn",
    "idm.api.autohome.com.cn",
    "ccc-x.jd.com", "ads.union.jd.com", "cactus.jd.com",
    "jcm.jd.com", "jrclick.jd.com", "log.jd.com",
    "stat.m.jd.com", "gia.jd.com", "x.jd.com",
    "data.mistat.intl.xiaomi.com", "stats.music.xiaomi.com",
    "tracker.xiaomixiaoai.com", "sentry.d.mi.com",
    "sentry.d.xiaomi.net", "union.mi.com", "ad.duomi.com",
    "ad.oceanengine.com",
))
SPLASH_FALLBACKS = (
    r"^https?:\/\/(guide-)?acs\.m\.taobao\.com\/gw\/mtop\.taobao\.wireless\.home\.splash\.awesome\.get"
    ' data-type=text data="{}" header="Content-Type:application/json"',
    r"^https?:\/\/api\.(pinduoduo|yangkeduo)\.com\/api\/cappuccino\/splash"
    ' data-type=text data="{}" header="Content-Type:application/json"',
    r"^https?:\/\/y\.gtimg\.cn\/music\/common\/upload\/t_splash_info"
    ' data-type=text data="{}" header="Content-Type:application/json"',
    r"^https?:\/\/music\.y\.qq\.com\/maproxy\/getPbCompressAd"
    ' data-type=text data="{}" header="Content-Type:application/json"',
)
TENCENT_VIDEO_HOSTS = ("iacc.qq.com", "i.video.qq.com",
                       "config.ab.qq.com", "rdelivery.qq.com")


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

# --- MITM hostname narrowing (A step, 2026-12-16) ---
# Audit correction: the earlier "only 298 of 1598 hostnames are referenced"
# figure does not reproduce against the live module. URL Rewrite (2397)
# and Map Local (2600) patterns match on URL path, which for https is
# only visible after MITM decryption, so their hosts ARE required.
# Conservative pattern-host coverage audit (literal domains extracted
# from every Header/URL/Body/MapLocal/Script pattern host part, parent/
# child domain relation, plus distinctive-label rescue for generic
# patterns like .*\.xima.*\.com and IP literals) finds only ~65 of
# 1598 entries with no pattern reference at all. Only those are dropped.
# Dropping to 298 would silently kill path-based ad blocking for
# 1200+ referenced hosts. Rules and scripts are untouched; DOMAIN
# REJECT in [Rule] works on SNI and never needed MITM.
_COMMON_LABELS = {
    "com", "cn", "net", "org", "api", "www", "app", "mobile", "static",
    "cdn", "img", "image", "video", "music", "news", "mall", "shop",
    "pay", "bank", "gov", "edu", "top", "xyz", "club", "site", "online",
    "cloud", "data", "service", "services", "gateway", "open", "prod",
    "beta", "release", "default", "config", "update", "download",
    "upload", "file", "files", "media", "content", "platform", "system",
    "center", "global", "china", "main", "home", "index", "portal",
    "client", "server", "host", "domain", "network", "digital", "smart",
    "life", "health", "travel", "hotel", "flight", "train", "movie",
    "game", "games", "play", "live", "stream", "book", "read", "work",
    "car", "auto", "house", "food", "sport", "sports", "weather", "map",
    "maps", "location", "search", "social", "chat", "message", "mail",
    "photo", "camera", "store", "market", "finance", "money", "credit",
    "insurance", "stock", "fund", "tech", "science", "design", "art",
    "fashion", "beauty", "baby", "pet", "office", "school", "hospital",
    "doctor", "ticket", "tickets", "tour", "trip", "world", "city",
    "road", "park", "resort", "song", "songs", "album", "artist",
    "star", "fans", "team", "league", "cup", "race", "bus", "metro",
    "taxi", "truck",
}
_PATTERN_SECTIONS = ("[Header Rewrite]", "[URL Rewrite]",
                     "[Body Rewrite]", "[Map Local]", "[Script]")
# Generic-host patterns whose intended target is only identifiable by
# script name: 555Ad matches any host with /api/vN/movie/index_recommend,
# its target entry is *.weilai555.com. Keep it explicitly.
_GENERIC_PATTERN_HOSTS = {"weilai555.com"}

def _pattern_of(section, ln):
    if section == "[Script]":
        m = re.search(r'pattern\s*=\s*"?([^",]+)', ln)
        return m.group(1) if m else ln
    toks = ln.split()
    if toks and toks[0] in ("http-request", "http-response",
                            "http-response-jq", "http-request-jq"):
        return toks[1] if len(toks) > 1 else ln
    return toks[0] if toks else ln

def _host_part(pat):
    p = pat.replace("\\/", "/")
    m = re.search(r"://", p)
    if not m:
        return None
    rest, depth, inclass, i = p[m.end():], 0, False, 0
    while i < len(rest):
        c = rest[i]
        if c == "\\":
            i += 2
            continue
        if inclass:
            if c == "]":
                inclass = False
        elif c == "[":
            inclass = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        elif c == "/" and depth == 0:
            break
        i += 1
    return rest[:i]

def _expand_alternations(hr, limit=64):
    outs = [hr]
    for _ in range(6):
        new, changed = [], False
        for o in outs:
            m = re.search(r"\((?:\?:)?([a-zA-Z0-9_.-]+(?:\|[a-zA-Z0-9_.-]+)+)\)", o)
            if m:
                changed = True
                new += [o[:m.start()] + a + o[m.end():]
                        for a in m.group(1).split("|")]
            else:
                new.append(o)
        outs = new[:limit]
        if not changed:
            break
    return outs

def _literal_domains(hr):
    doms = set()
    for o in _expand_alternations(hr.lower()):
        o = o.replace("\\.", ".")
        o = re.sub(r"\[[^\]]*\]", " ", o)
        o = re.sub(r"\\[wdsWDS]", " ", o)
        o = re.sub(r"\\(.)", r"\1", o)
        o = re.sub(r"[^a-z0-9.\-]", " ", o)
        for tok in o.split():
            tok = tok.strip(".-")
            if "." in tok and re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", tok) \
                    and re.search(r"[a-z]", tok):
                doms.add(tok)
    return doms

def _host_core(entry):
    h = entry.replace("%APPEND%", "").strip()
    if h.startswith("-"):
        return None  # exclusion entry: always keep
    return h.lstrip("*").lstrip(".").replace("?", "").replace("*", "") \
            .lower().strip(".")

def _narrow_mitm(tail):
    """Drop hostname entries no non-Rule pattern references. Conservative:
    keep on parent/child domain relation to any pattern literal domain,
    on distinctive-label appearance in any pattern host part (generic
    patterns), and always keep exclusions."""
    section, host_parts = None, []
    for ln in tail:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            continue
        if section in _PATTERN_SECTIONS and s and not s.startswith("#"):
            hp = _host_part(_pattern_of(section, s))
            if hp:
                host_parts.append(hp)
    literal = set()
    for hp in host_parts:
        literal |= _literal_domains(hp)
    suffixes = set()
    for d in literal:
        parts = d.split(".")
        suffixes |= {".".join(parts[i:]) for i in range(len(parts) - 1)}
    blob = " ".join(hp.lower().replace("\\", "") for hp in host_parts)
    out = []
    for ln in tail:
        if ln.strip().lower().startswith("hostname"):
            key, _, vals = ln.partition("=")
            keep = []
            for v in (x.strip() for x in vals.split(",")):
                if not v:
                    continue
                core = _host_core(v)
                if core is None:
                    keep.append(v)
                    continue
                parents = [".".join(core.split(".")[i:])
                           for i in range(len(core.split(".")) - 1)]
                labels = [x for x in re.split(r"[.\-]", core)
                          if len(x) >= 4 and x not in _COMMON_LABELS
                          and not x.isdigit()]
                if core in _GENERIC_PATTERN_HOSTS \
                        or core in suffixes or any(p in literal for p in parents) \
                        or core in blob \
                        or any(x in blob for x in labels):
                    keep.append(v)
            out.append(f"{key.strip()} = {', '.join(keep)}")
        else:
            out.append(ln)
    return out


# --- Installed-app trim (final, 2026-12-16) ---
# User confirmed no new apps since the 2026-12-12 inventory. Keep only
# Script/Body/URL/MapLocal/Header entries whose pattern (or script name)
# matches an installed app or a generic ad SDK serving installed apps.
# Rule section untouched: domain REJECT is cheap (SNI, no decrypt) and
# still blocks ads for any app. MITM narrowing then runs on the trimmed
# tail, so hostname shrinks to what kept patterns actually reference.
# WeChat never decrypted/intercepted; JD splash abandoned; Ezviz mock
# kept (ys7); only SPDB among banks (no decrypting other banking).
_APP_KEEP = (
    "amap", "autonavi",                                    # Gaode
    "taobao", "tmall", "cainiao", "goofish", "xianyu",     # Taobao/Cainiao/Xianyu
    "alicdn", "alibaba", "etao", "fliggy", "mmstat",
    "alimama", "tanx",
    "qq.com", "qpic", "gtimg", "tencent", "weiyun",        # QQ/TencentVideo/QQMusic
    "meituan", "dianping", "dpfile", "sankuai",            # Meituan
    "douyin", "snssdk", "pstatp", "byteimg", "toutiao",    # Douyin/Pipixia
    "amemv", "iesdouyin", "pipix", "bytedance", "zijieapi",
    "volcengine", "bytecdn", "pglstatp", "pangolin",
    "pinduoduo", "yangkeduo",                              # Pinduoduo
    "didi", "xiaojukeji",                                  # Didi
    "ctrip", "trip.com", "umetrip",                        # Ctrip
    "12306", "spdb",                                       # 12306 / SPDB only
    "alipay", "antgroup", "antfin",                        # Alipay
    "kfc", "yumchina",                                     # KFC
    "ys7", "ezviz",                                        # Ezviz (mock kept)
    "122.gov", "96333", "ts365",                           # Jiaoguan/96333
    "caiyun", "cyapi", "colorfulclouds",                   # Caiyun
    "aliyundrive", "alipan",                               # Aliyunpan
    "zhuanzhuan", "meiyou", "seeyouyima",                  # Zhuanzhuan/Meiyou
    "sf-express", "sfbuy", "shunfeng",                     # SF
    "139.com", "cmecloud", "chinamobile", "10086",         # Mobile cloud
    "jd.com", "360buy", "jingdong", "autohome", "autoimg",  # JD/Autohome (v10)
    "xiaomi", "mijia", "miui", "huami", "mi.com",          # Xiaomi
    "meitu", "spotify", "tiktok", "musical.ly",            # Meitu/Spotify/TikTok
    "umeng", "getui", "igetui", "gdt.qq", "adview",        # generic ad SDKs
    "jpush", "jiguang", "pangle", "talkingdata",
    "appsflyer", "doubleclick", "googlesyndication",
    "googleadservices", "googletagmanager",
    "google-analytics", "admob", "inmobi", "vungle",
    "unityads", "applovin", "ironsource", "sigmob",
    "cnzz", "pos.baidu", "cpro.baidu", "mediav",
    "admaster", "miaozhen", "analysys", "thinkingdata",
    "sensorsdata", "growingio", "openinstall",
    "sharesdk", "mobpush", "mobtech", "adchina",
    "domob", "adwo", "winads", "sharkmob", "airad",
    "baichuan", "mob.com", "adjust.com", "branch.io",
)
_APP_DROP = ("weixin", "wechat", "servicewechat", "tenpay",
             "icbc", "ccb.com", "abchina", "bankcomm",
             "cmbchina", "psbc", "boc.cn", "citicbank",
             "cebbank", "hxb.com", "cib.com", "pingan.com",
             "dbankcloud")
_TRIM_SECTIONS = ("[Script]", "[Body Rewrite]", "[URL Rewrite]",
                  "[Map Local]", "[Header Rewrite]")

def _trim_apps(tail):
    out, section = [], None
    for ln in tail:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            out.append(ln)
            continue
        if section in _TRIM_SECTIONS and s and not s.startswith("#"):
            pat = _pattern_of(section, s)
            probe = pat.lower().replace("\\", "")
            if section == "[Script]":
                probe = s.split("=")[0].lower() + " " + probe
            if any(k in probe for k in _APP_DROP) or \
                    not any(k in probe for k in _APP_KEEP):
                continue
        out.append(ln)
    return out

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
        if low.replace(" ","") == "domain,iacc.qq.com,reject":
            continue  # Tencent Video script must see iacc response
        if "ad.oceanengine.com" in low and policy == "DIRECT":
            continue  # Douyin ad engine was DIRECT upstream; REJECT via EXTRA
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

    for ln in EXTRA_REJECTS:
        if ln not in seen:
            seen.add(ln); kept.append(("REJECT", ln))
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
                cleaned.extend(SPLASH_FALLBACKS)
            if s == "[URL Rewrite]":
                cleaned.append(CMCC_SPLASH)
            continue
        norm = ln.lower().replace("\\", "")
        if "iasdkauth" in norm:
            continue  # Gaode auth handshake: never fake an empty reply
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
    tail = _narrow_mitm(_trim_apps(cleaned))
    # CMCC splash host must be decrypted for the URL Rewrite path match;
    # upstream hostname list has no 10086 entry, append if narrowing
    # did not already keep it (dedupe: append only when absent).
    def _add_hosts(ln):
        if not ln.strip().lower().startswith("hostname"):
            return ln
        for h in (CMCC_HOST,) + TENCENT_VIDEO_HOSTS:
            if h not in ln:
                ln += f", {h}"
        return ln
    tail = [_add_hosts(ln) for ln in tail]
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
