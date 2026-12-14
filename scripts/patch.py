#!/usr/bin/env python3
"""小七模块 -> Sun定制模块(精简版)。

在原 patch 基础上(删 YouTube/QUIC、改名、icloud/GitHub/graph 改指)再做精简:
- [Rule] 只保留中国 App 相关 + YouTube/Google 广告相关; 明确外国广告
  品牌/外国国别域名删除。白名单(DIRECT/PROXY)、push.apple.com 直连、
  icloud/GitHub/graph 改指规则全部保留。无法判定归属的域名保守保留,
  避免误删中国小厂广告 SDK(拼音域名大量存在, 误判代价是开屏广告回来)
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
NEW_NAME_LINE = "#!name=Sun定制模块-去彩云行"
# 彩云 Map Local 模拟文件下载不了, App 每行跳过并报错, 整行剔除
# (只删这一行, 彩云其他去广告脚本/改写保留)
DROP_SUBSTRINGS = ("mocks/caiyun.json",)
REPLACE_LINES = {
    "DOMAIN-SUFFIX,icloud.com,DIRECT": "DOMAIN-SUFFIX,icloud.com,🍎 苹果服务-苹果·iCloud",
    "DOMAIN,raw.githubusercontent.com,DIRECT": "DOMAIN,raw.githubusercontent.com,🇯🇵 日本-X·YT·GitHub·Gmail·Spotify",
    "DOMAIN,github.com,DIRECT": "DOMAIN,github.com,🇯🇵 日本-X·YT·GitHub·Gmail·Spotify",
    "DOMAIN,githubusercontent.com,DIRECT": "DOMAIN,githubusercontent.com,🇯🇵 日本-X·YT·GitHub·Gmail·Spotify",
    "DOMAIN-SUFFIX,github.com,DIRECT": "DOMAIN-SUFFIX,github.com,🇯🇵 日本-X·YT·GitHub·Gmail·Spotify",
    "DOMAIN-SUFFIX,githubusercontent.com,DIRECT": "DOMAIN-SUFFIX,githubusercontent.com,🇯🇵 日本-X·YT·GitHub·Gmail·Spotify",
    "DOMAIN-SUFFIX,graph.facebook.com,REJECT": "DOMAIN-SUFFIX,graph.facebook.com,🌐 Muse港日美-Muse",
}

# 策略名对齐现行方案组名(旧组名/通用名会被 App 乱映射到直连组)
POLICY_RENAMES = [
    (",♻️ 自动选择", ",🇯🇵 日本-X·YT·GitHub·Gmail·Spotify"),
    (",🌐 Meta专用", ",🌐 Muse港日美-Muse"),
    (",🌐 Muse香港", ",🌐 Muse港日美-Muse"),
    (",🇯🇵 日本", ",🇯🇵 日本-X·YT·GitHub·Gmail·Spotify"),
    (",🍎 苹果服务", ",🍎 苹果服务-苹果·iCloud"),
    (",PROXY", ",🚀 节点选择-手动备用"),
]

# Sun 装了的 App 的域名/名称关键词(小写子串匹配, 匹配范围不含 script-path,
# 避免脚本托管在 github 上导致全部误留)
APP_KEYS = [
    # 微信/QQ/腾讯系
    "tencentmusic",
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
    "pangolin", "pglstatp",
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
# KL全排除: 微信/QQ/康力不拦截不解密, 国内直连置顶
KL_EXCLUDE_KEYS = ["weixin","wechat","servicewechat","qq.com","qpic","gtimg","tenpay","canny","idqqimg","qlogo","wechatpay","wxpay","wxs.qq","wxsnsdy","mmbiz"]
KL_DIRECT_RULES = [
 "DOMAIN-SUFFIX,servicewechat.com,DIRECT",
 "DOMAIN-SUFFIX,weixin.qq.com,DIRECT",
 "DOMAIN-SUFFIX,wechat.com,DIRECT",
 "DOMAIN-SUFFIX,qq.com,DIRECT",
 "DOMAIN-SUFFIX,canny-elevator.com,DIRECT",
 "DOMAIN-SUFFIX,cannyelevator.com,DIRECT",
 "DOMAIN-SUFFIX,tenpay.com,DIRECT",
 "DOMAIN-SUFFIX,wxpay.com,DIRECT",
 "DOMAIN,push.apple.com,DIRECT",
]
KL_MITM_NEG = ["-*.qq.com","-*.weixin.qq.com","-*.wechat.com","-*.servicewechat.com","-*.qpic.cn","-*.gtimg.cn","-*.idqqimg.com","-*.qlogo.cn","-*.tenpay.com","-*.wechatpay.cn","-*.wxpay.com","-*.canny-elevator.com","-*.cannyelevator.com","-*.myqcloud.com"]
def kl_excluded(body):
    low=body.lower().replace("\\.",".")
    return any(k in low for k in KL_EXCLUDE_KEYS)


# [Rule] 精简: YouTube/Google 广告基础设施保留(用户明确要求留 YouTube)
RULE_YOUTUBE_KEYS = [
    "youtube", "googlevideo", "ytimg", "ggpht", "doubleclick",
    "googlesyndication", "googleadservices", "googleads.",
    "googleadsserving", "pagead2.", "pagead.", "pagead-",
    "ad.google", "2mdn.net",
]
# 明确外国广告/追踪品牌(子串匹配)。注意不要放 adx/adtech 等通用词,
# 会误杀中国域名(adx.ximalaya.com 等)
RULE_FOREIGN_KEYS = [
    "yahoo", "adobe", "microsoft", "msn.com", "msads", "bing.com",
    "amazon", "cloudfront", "facebook", "twitter", "tiktok",
    "spotify", "snapchat", "instagram", "pinterest", "linkedin",
    "reddit", "twitch", "netflix", "hulu", "duolingo", "viber",
    "truecaller", "waze.com", "zalo", "tumblr", "deviantart",
    "adultfriendfinder", "trafficjunky", "trafficfactory",
    "criteo", "rubiconproject", "moatads", "smartadserver",
    "onetad", "zemanta", "zedo.com", "yieldmanager", "viglink",
    "lycos", "braze", "mgid", "marketgid", "taboola", "outbrain",
    "pubmatic", "openx", "adroll", "quantcast", "scorecardresearch",
    "chartbeat", "hotjar", "mixpanel", "amplitude", "appsflyer",
    "adjust.", "kochava", "singular.net", "ironsource", "chartboost",
    "tapjoy", "fyber", "adcolony", "liftoff", "applovin", "vungle",
    "unity3d", "unityads", "inmobi", "serving-sys", "pangle.io",
    "sgsnssdk", "byteoversea", "algolianet", "appnexus", "adnxs",
    "adsafeprotected", "amazon-adsystem", "bidswitch", "bluekai",
    "casalemedia", "contextweb", "crwdcntrl", "demdex",
    "doubleverify", "everesttech", "eyeota", "flashtalking",
    "freewheel", "google-analytics", "googleanalytics",
    "googletagmanager", "googletagservices", "crashlytics",
    "firebase", "app-measurement", "indexww", "innovid",
    "integralads", "kargo", "krxd", "lotame", "mathtag",
    "mediamath", "narrative", "neustar", "newrelic", "nielsen",
    "onesignal", "openweb", "optimizely", "permutive", "playbuzz",
    "prebid", "pulsepoint", "qualtrics", "revcontent", "rhythmone",
    "rlcdn", "rtbhouse", "sailthru", "seedtag", "sharethrough",
    "smaato", "smartclip", "sovrn", "spotx", "stickyads",
    "teads", "thetradedesk", "triplelift", "undertone", "unruly",
    "verizon", "videoplaza", "vizury", "weborama", "xaxis",
    "yieldlab", "yieldmo", "adform", "adition", "adkernel",
    "admanmedia", "admixer", "adtima", "advertising.com",
    "affilinet", "akamai", "appier", "atdmt", "auditude",
    "conversant", "cpxinteractive", "districtm", "dotomi",
    "exelator", "innovid", "intentiq", "marinsoftware",
    "mediarithmics", "nexage", "oraclecloud", "owneriq",
    "parrable", "polar", "qubit", "retargeter", "richrelevance",
    "rockyou", "salesforce", "sascdn", "segment.io", "segment.com",
    "simpli.fi", "sumo.com", "tapad", "tremor", "turn.com",
    "usabilla", "veinteractive", "vibrant", "viewdeos",
    "viralize", "visiblemeasures", "visualdna", "w55c",
    "yieldoptimizer", "ziffdavis", "adcash", "adnow",
    "flurry", "popads.net", "statcounter", "quantserve", "optimix",
    "aol.com", "leadbolt", "supersonicads", "herokuapp",
    "cachefly", "rovio", "daum.net", "mozilla", "adsrvr",
    "addthis", "cbsi.com", "vidible", "365scores", "presage.io",
    "inner-active", "popin.cc", "ad-stir", "sphdigital",
    "toast.com", "headlines.pw", "b-cdn.net", ".go.com", ",go.com,",
    "madserving", "virtual-nights", "kajicam", "marketo",
    ".apple.com", ",apple.com,", ".icloud.com", ".google.com",
    ",google.com,", ".googleapis.com", ".gstatic.com", "fonts.gstatic", "yandex", "mail.ru", "vk.com", "ok.ru",
    "samsung", "hoyoverse", "garena", "supercell", "zynga",
    "ubisoft", "activision", "epicgames", "roblox", "minecraft",
    "shopee", "lazada", "tokopedia", "flipkart", "paytm",
    "zomato", "swiggy", "kakao", "naver", "rakuten", "mercari",
    "niconico", "pixiv", "booking.com", "expedia", "airbnb",
    "grab.com", "gojek", "uber.com", "lyft.com",
]
# 中国相关关键词(命中则保留, 优先级高于外国国别后缀, 如 ele.me)
RULE_CHINA_KEYS = [
    ".cn", ".hk", ".tw", "china", "chinese", "oss-cn", "-cn.",
    "baidu", "bdimg", "bdstatic", "bcebos", "baidubce", "qq.com",
    "gtimg", "qpic", "tencent", "weixin", "wechat", "alibaba",
    "taobao", "tmall", "alicdn", "aliyuncs", "alipay", "alimama",
    "tanx", "cainiao", "xianyu", "goofish", "jd.com", "jingdong",
    "meituan", "dianping", "sankuai", "douyin", "snssdk", "pstatp",
    "byteimg", "zijieapi", "bytedance", "toutiao", "pangolin",
    "pglstatp", "fqnovel", "ixigua", "qishui", "hongguo", "amemv",
    "bilibili", "bilivideo", "hdslb", "biliapi", "weibo", "sina",
    "zhihu", "xiaohongshu", "xhscdn", "kuaishou", "gifshow",
    "yximgs", "ksapisrv", "iqiyi", "youku", "mgtv", "hunantv",
    "sohu", "netease", "163.com", "126.net", "127.net", "xiaomi",
    "miui", "mi.com", "huawei", "hicloud", "dbankcloud", "honor",
    "oppo", "heytap", "vivo", "meizu", "lenovo", "sogou", "kugou",
    "kuwo", "ximalaya", "douban", "ctrip", "amap", "autonavi",
    "didi", "xiaojukeji", "didapinche", "udache", "pinduoduo",
    "yangkeduo", "ele.me", "autohome", "anjuke", "58.com", "58cdn",
    "zhuanzhuan", "zhipin", "wps", "kingsoft", "dingtalk",
    "feishu", "youdao", "ireader", "qidian", "wtzw", "huya",
    "douyu", "yy.com", "soulapp", "immomo", "umeng", "getui",
    "jpush", "jiguang", "gepush", "mob.com", "youmi", "sigmob",
    "mintegral", "mobvista", "topon", "tradplus", "anythink",
    "adkwai", "adukwai", "gdtimg", "miaozhen", "gridsum",
    "sensorsdata", "talkingdata", "myqcloud", "qcloud", "ksyun",
    "qiniu", "upyun", "cctv", "yangshipin", "miguvideo", "cmvideo",
    "10086", "10010", "icbc", "ccb.com", "cmbchina", "spdb",
    "bankcomm", "unionpay", "95516", "sf-express", "shunfeng",
    "caiyun", "cyapi", "meitu", "ezviz", "ys7.com", "hisense",
    "hismarttv", "haier", "midea", "gree", "tcl", "skyworth",
    "changhong", "konka", "letv", "pptv", "funshion", "baofeng",
    "xunlei", "sandai", "ucweb", "uc.cn", "quark", "sm.cn",
    "360.cn", "qihoo", "ijinshan", "jinshan", "2345", "zol.com",
    "pconline", "eastmoney", "xueqiu", "caixin", "huxiu", "36kr",
    "coolapk", "smzdm", "zuimeitianqi", "inveno", "moji",
    "12306", "12123", "hktvmall", "ettoday", "vpon", "ifeng",
    "babytree", "hupu", "kankan", "gitv", "gameley", "maoyan",
    "suning", "dangdang", "renren", "growingio", "volces",
    "bytescm", "volceapplog", "oceanengine", "huazhu", "eastday",
    "yinyuetai", "csdn", "qznovelvod", "shifen", "zybang",
    "zhangyue", "hellobike", "variflight", "iciba", "ganji",
    "bitauto", "yidianzixun", "fenbi", "manhuaren", "oray",
    "18183", "120ask", "uusee", "qhimg", "leju", "ku6.com",
    "baomihua", "jesgoo", "ykimg", "myzaker", "aipai", "yxdown",
    "51cto", "dianjoy", "dianru", "jxedt", "beijing", "shanghai",
    "shenzhen", "guangzhou", "hangzhou", "chengdu", "wuhan",
    "nanjing", "tianjin", "chongqing", "suzhou", "dongguan",
    "foshan", "ningbo", "qingdao", "dalian", "xiamen", "kunming",
    "harbin", "jinan", "fuzhou", "changsha", "zhengzhou",
    "taiyuan", "hefei", "nanchang", "guiyang", "nanning",
    "lanzhou", "haikou", "yinchuan", "xining", "hohhot",
    "urumqi", "lhasa", "shenyang", "changchun", "wuxi", "zhuhai",
]
# 外国国别后缀(域名以此结尾则删; .io/.me/.co/.pw/.asia 多为外国服务)
RULE_FOREIGN_TLDS = (
    ".vn", ".jp", ".de", ".ru", ".uk", ".cz", ".pl", ".eu", ".it",
    ".nl", ".fr", ".es", ".kr", ".in", ".id", ".th", ".my", ".sg",
    ".au", ".ca", ".br", ".mx", ".tr", ".za", ".ae", ".sa", ".eg",
    ".ng", ".ke", ".ph", ".pk", ".bd", ".lk", ".np", ".mm", ".kh",
    ".la", ".mn", ".kz", ".uz", ".ua", ".by", ".ro", ".hu", ".gr",
    ".pt", ".se", ".no", ".dk", ".fi", ".ie", ".ch", ".at", ".be",
    ".nz", ".ar", ".cl", ".io", ".me", ".co", ".pw", ".asia",
    ".co.jp", ".co.uk", ".com.vn", ".com.br", ".com.mx",
    ".com.au", ".com.sg", ".com.my", ".com.ph", ".com.tr",
    ".com.ar", ".com.co", ".com.pe", ".com.ve", ".com.ec",
)


def keep_rule_line(body):
    """[Rule] 行是否保留。非 REJECT(白名单/push/改指)全留;
    REJECT 只留 YouTube/Google 广告 + 中国相关 + 无法判定者。"""
    low = body.lower().replace("\\.", ".")
    if kl_excluded(body) and ",reject" in low:
        return False
    if ",reject" not in low:
        return True
    if any(k in low for k in RULE_YOUTUBE_KEYS):
        return True
    if any(k in low for k in RULE_FOREIGN_KEYS):
        return False
    if any(k in low for k in RULE_CHINA_KEYS):
        return True
    for tok in re.findall(r"[a-z0-9*_-]+(?:\.[a-z0-9*_-]+)+", low):
        if tok.endswith(RULE_FOREIGN_TLDS):
            return False
    return True


def split_eol(line):
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    return line, ""


def keep_slim_line(body):
    if any(s in body.lower() for s in DROP_SUBSTRINGS):
        return False
    name = body.split("=", 1)[0].strip().lower()
    if name.startswith(DENY_NAME_PREFIXES):
        return False
    hay = body.lower().split("script-path=")[0]
    if kl_excluded(hay):
        return False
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
            if section == "Rule":
                for r in KL_DIRECT_RULES:
                    out.append(r + (eol or "\n"))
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
        if section == "Rule" and body.strip() \
                and not body.strip().startswith("#"):
            st = slim_stats.setdefault("Rule", [0, 0])
            st[0] += 1
            if keep_rule_line(body):
                st[1] += 1
                for old_pol, new_pol in POLICY_RENAMES:
                    if body.endswith(old_pol):
                        body = body[:-len(old_pol)] + new_pol
                        break
                out.append(body + eol)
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
            if kl_excluded(core):
                continue
            if core and (core in blob
                         or any(k in core for k in APP_KEYS)):
                kept_entries.append(e)
                host_kept += 1
        out[idx] = HOSTNAME_PREFIX + ",".join(KL_MITM_NEG + kept_entries) + eol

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
