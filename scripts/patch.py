#!/usr/bin/env python3
"""Clean-room module patch generator (v5). Repair v40 Meituan file-MapLocal embed (v39).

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
 4. Apple default-direct (repair v26, 2026-12-18: user ordered Apple group manual-select, DIRECT first/default, proxy only when he switches; v37 adds push-apple.com.akadns.net to the Apple group and drops safebrowsing.apple rejects): every Apple suffix
    (apple.com/icloud.com/mzstatic/aaplimg/itunes/cdn-apple/
    icloud-content/me.com/mac.com/apple-dns.net/apple-cloudkit.com/
    apple-mapkit.com/cloudkit.com/apple.com.cn/icloud.com.cn/
    apple.news/shazam.com/appsto.re/apple.cn/icloud.cn/
    apple.com.edgekey.net) -> Apple group (manual, DIRECT
    default); push first. Apple REJECT
    rules (ads/analytics subdomains) are dropped, Apple
    script/rewrite/MapLocal/header lines are dropped, and Apple
    hosts are removed from MITM with explicit exclusions, so the
    module can neither reject, proxy, decrypt nor rewrite Apple
    system traffic. Trade-off accepted by user: Apple ads/
    analytics go direct unblocked.
 5. Rule order: push first, upstream whitelist DIRECT exceptions
    (WeChat/push/DRM/SMS) next, then REJECT before domestic
    DIRECT (kill domestic ads first, then direct). v37 audit
    cleanup: SF MapLocal quote escape, core-kill whole-subdomain
    rejects dropped, unreachable/shadowed rejects dropped.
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
16. Domain-only gap fill (repair v11, 2026-12-17): new-inventory apps
    get pure DOMAIN REJECTs only -- no MITM, no script, no Body/URL
    rewrite, so decryption surface and memory cost are unchanged.
    Every added domain is an ad/stats subdomain with public rule-set
    evidence (named beside each entry in EXTRA_REJECTS); no main
    business/login/payment/API host is touched, and banks/government/
    elevator-work apps are untouched. Anjuke gets nothing new: no
    anjuke-specific ad subdomain exists in upstream, the kelee set, or
    the public sets checked, and its 58-group ad/stats domains
    (tracklog/track/adshow/brandshow.58.com etc.) are already REJECT
    upstream. Dida (didapinche) gets nothing: blackmatrix7 shows its
    ads are /ad/* paths on the core capis*.didapinche.com API host
    (and /app/adstat/ on www), so a domain REJECT would kill the
    business API; path-level blocking would need MITM+URL rewrite,
    which this repair deliberately does not add. Hisense TV domains
    (hismarttv.com/vidaahub.com) are likewise not added: they serve
    the TV, not the Hisense Aijia phone app.
17. Full merge (repair v12, 2026-12-17): common-app collection v2 +
    Tencent Video full-clean merged in whole at user instruction,
    incl. WeChat mini-program scripts and bank MITM hosts; see
    _merge_extras for dedupe/pre-matching/DIRECT handling. This
    supersedes the v11 no-WeChat/no-bank scope for merged lines.
18. Gaode kelee script dead (repair v13, 2026-12-17): after v12 sync
    the phone skipped 4 lines whose script-path
    kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js returns
    404 on device (403 from sandbox). No live kelee replacement
    exists: kelee-one/Tool Amap_remove_ads.sgmodule and the
    kobelalala/adblock-scripts mirror of the same path are also
    404, hub.kelee.one exposes no plugin file URL, and
    luestr/ProxyResource no longer carries the file. The 4
    surviving lines are therefore handled against the upstream
    Gaode script already running in this module (zirawell
    R-Store amap.js, upstream lines amap_10..amap_23), whose
    url.includes branches cover all 4 endpoints
    (search_bff/hotword, dsp/profile nodefaasv3,
    valueadded/alimama/splash_screen, search coupon/info +
    poi/detail): search-bar line is repointed to it (no upstream
    pattern triggered that branch before); navigation-detail
    line is repointed and narrowed to info.amap.com (the m5
    branch is already upstream amap_17 with the same script);
    profile and splash lines are dropped as exact duplicates
    (amap_16 zirawell nodefaasv\\d + amap_5 ddgksf nodefaas;
    ddgksf amap splash_screen + splash reject-200 rewrites).
    Drops/narrowing are conditional on that upstream coverage
    still being present, so if upstream ever removes it the
    repointed kelee lines come back instead of leaving a gap.
    The other 10 kelee Gaode lines in the merged data were
    already deduped against upstream in v12; the repoint below
    also covers them if they ever survive dedupe again. No
    other line changes.
20. CMCC splash v16: log 2026-12-17 11:46-48 startInit script unchanged x6, other ad endpoints zero traffic; public modules reject startInit+getAdverList. Add init/startInit reject-200.
21. CMCC splash v17 (2026-12-17 log 11:53-56): v16 empty reject-200 on
    startInit made the app retry every ~2s (33 hits/3min) and keep
    showing the cached splash; no material-CDN traffic at all in log
    (res.coc.10086.cn zero, only client/h.app.coc.10086.cn), so the
    image is local cache, not QUIC bypass. Keywos noAdrule notes direct
    reject causes violent retry/cache use and Map-Locals startInit+
    getAdverList to an empty dict instead. v17: startInit leaves the
    reject-200 rewrite, gets Map Local {} success-empty; splash
    material images on res.coc.10086.cn reject-200 (image extensions
    only, canvas json untouched), ad.mcloud.139.com DOMAIN REJECT,
    and QUIC/UDP-443 AND-reject on client/h/res.coc + ad.mcloud to
    force TCP so MITM sees paths (Tencent/SPDB mechanism). Cached
    splash may show until its local expiry; no new material can land.
22. Caiyun fix v18 (2026-12-17 log 13:15-13:16): biz.cyapi.cn TLS
    clientWentAway x110 in 23s (app rejects MITM on its user/auth
    API), starplucker.cyapi.cn then returns 401 (message_center,
    config/cypage), operation/features script aborts on missing
    data, no weather-API traffic at all -- app hangs at auth.
    Strip caiyun_json9/10 (biz user/user_detail VIP scripts) and
    biz.cyapi.cn from MITM hostname; starplucker/ad.cyapi.cn
    ad-cleaning untouched. Trade-off: fake-VIP unlock via biz gone,
    app function restored.
19. SPDB splash full block (repair v15, 2026-12-17): v13 output
    contained ZERO spdb lines -- upstream XiaoQi and the merged
    collection carry no SPDB rule at all, so the splash was never
    intercepted (phone log: zero SPDB traffic, cached material).
    Public evidence: blackmatrix7 ios_rule_script Advertising/
    AdvertisingLite reject lban.spdb.com.cn
    /mspmk-web-component/(getAdvList|prefetchAdvList).ah with
    lban.spdb.com.cn in MITM; bai1zi AD.sgmodule rejects the
    splash material CDNs cdnmlmda.res.spdb.com.cn and
    mlmdacdn.spdb.com.cn under /oss/product-mm/app/default/
    (sized png + jpg/gif/jpeg). v15 adds exactly those URL
    rewrites (reject-200), adds the three hosts to MITM (SPDB
    decryption retained at user instruction: full intercept),
    and AND-rejects QUIC/UDP-443 on the three hosts to force
    TCP so MITM sees the request (same mechanism that fixed
    Tencent Video). No whole-domain REJECT, no wap.spdb.com.cn
    (mobile-banking main host) touched. Cached splash material
    may still show until the app refreshes its cache; no
    reinstall of the banking app is required or advised.
23. Splash fill v27 (2026-12-18 log 09:03-09:08): PDD/Dida/DingTalk/
    1688 zero traffic in log (cached splash); JD script ran unchanged
    (splash functionId in body). Public evidence adds only: 1688
    mtop.alibaba.mos.app.homepage.launch MapLocal {} (blackmatrix7
    Advertising reject-200), Dida capis*.didapinche.com /ad/boot,
    /ad/cx/startup, /adbase URL-reject (blackmatrix7 AdvertisingLite
    + fmz200 cleanup; MITM host already merged, QUIC forced TCP).
    DingTalk: only adashx stats rejects exist publicly, no splash
    endpoint evidence -- nothing guessed, office hosts untouched.
24. PDD QUIC v28 (2026-12-18 log 09:16): v27 synced 09:14:27
    (rewrites 864->867), JD/Dida hits after, PDD still zero module
    hits. Generated module audit: cappuccino/splash triple-covered
    (reject-200 + reject + MapLocal {}) and MITM hosts present, but
    upstream QUIC reject covers only api.pinduoduo.com, not
    api.yangkeduo.com -- splash over yangkeduo QUIC bypasses MITM
    entirely. Add UDP/443 AND-rejects for api.pinduoduo.com,
    api.yangkeduo.com, mobile.yangkeduo.com to force TCP (same
    mechanism as SPDB/CMCC/Dida/Tencent Video). No domain reject,
    shopping API paths untouched.
25. Full-app purify v29 (2026-12-18 user: every app core-only, e.g.
    PDD shopping only, no video/recommend/live). Audit of generated
    v28 module vs fmz200 blockAds (730 apps): PDD already deep
    (bottom_tabs cut to index/chat/personal, homepage/personal/order
    jq cleaning, splash triple + QUIC), Didi deep (homepage/usercenter
    jq, activity rejects), Taobao/Xianyu/Gaode/Meituan/JD/Zhuanzhuan/
    Caiyun/AliyunDrive/12306 script-cleaned. Real gaps with public
    fmz200 evidence added in PURIFY_REWRITES: Mijia home.mi.com
    recommendation banner/carousel/myTab/openingBanner (device
    control untouched), Meitu mea.meitudata.com/kaiping splash,
    WPS ios.wps.cn/ad-statistics-service, Meituan s3plus linglong
    splash material + ocean-blk config, Xianyu playboy.recommend/1.0
    message-page recommend, Dida /ad/* widened + www adstat (ride
    API untouched). DingTalk alicdn large-image reject NOT added:
    gw/img.alicdn.com also serves Taobao/Xianyu product images,
    dimension-based reject risks killing shopping images. Douyin/
    Pipixia: byte SDK rejects already present, feed itself is the
    product, no public core-only rule. Banks/government/elevator
    apps untouched beyond existing splash lines.
26. Web-wide purify v30 (2026-12-18 user: search whole web, kill all
    killable, core only). Six category searches across fmz200/
    blackmatrix7/kelee/ddgksf2013/ZenmoFeiShi, deduped vs generated
    v29 (8600 lines). Added only evidenced gaps: SPDB OpenScreenAdv
    + getAdvertisementList (fmz200), ICBC v.icbc advertisement
    reject-200 (fmz200), 12123 gab.122 sysquery/adver (fmz200),
    UnionPay switch.cup.com.cn domain reject (fmz200), State Grid
    bootpageoutter MapLocal {} (fmz200, wide cache/selectInfo lines
    NOT added), Mobile Cloud IAdvert/getAdverts/getAdInfos MapLocal
    (fmz200, cardConfig/letter NOT added), 58 app.58 home
    advertising/appadv/popupAdv (fmz200/blackmatrix7), Caiyun
    api.caiyunapp v1/activity MapLocal (fmz200). DingTalk alicdn
    large-image regex still NOT added (kills Taobao/Xianyu product
    images). No-source apps listed in delivery report, nothing
    guessed: QQ/QQ Zone/Douyin body/CCTV/Yuanbao, QQ/Alibaba mail,
    CamScanner, Miaojian, Anjuke/BOSS/SF-knight/charging/driving,
    Hisense/Dingdong/Zhangtong/Yongsheng/ChanganQiyuan/Fengniao/
    Chezhiwang/elevator apps, Aishandong/tax/Shenneng/ChanganFinance/
    AntAfu/Alipay, 1688-specific/DouyinMall/Doushengsheng/JD-Yangche.
27. Deep-audit fill v33 (2026-12-18): fix double-escaped digit class
    in the State Grid / Mobile Cloud mocks (port/version never
    matched); Ezviz api/i.ys7.com forced into MITM (mocks were
    MITM-dead); DOMAIN,m.pinduoduo.net,REJECT dropped (whole-domain
    reject ate the v32 bottom-tab jq branch on
    m.pinduoduo.net/proxy/api); evidenced narrow gaps only, core
    paths untouched: Meituan awp-assets/ddplus reject + img
    goodsawardpic/bizad + rms queryWechatAdvertisement MapLocal
    (+pd/img/ddplus/awp-assets and p*.meituan.net MITM, the
    p-digit bizad/travelcube patterns were MITM-dead); Taobao
    gw.alicdn.com MITM (existing gw|heic splash-size MapLocal was
    half-dead); JD m/img*.360buyimg MITM + babel/mobilecms
    MapLocal + jddjadvertise reject-img; Xianyu ishowshu goofish
    circle.list/nearby.itemdetail scripts + dinamicx
    fish_home_top_kingkong_new reject; 58 beehiveapi adplace/zcm
    MapLocal + 58cdn brandads/log reject-200; Autohome
    app2/img2.autoimg MITM + apppdfs/admdfs reject-img; Ctrip
    mbd.baidu getmobads reject; Dida capis digit-suffix widened
    (adbase + /ad/) + publish/api/upgrade reject-dict; Didi
    didiAds pInTripLayout script (orphan branch in didiAds.js,
    api.udache.com already MITM) + Qingju pt-starimg narrow
    MapLocal/MITM; *.umetrip.com.cn MITM; Meiyou config-service
    scripts (meiyou_ads.js has no $argument; defaults delete
    launch/money-tab/httpdns only) + x.seeyouyima adx reject;
    WPS *.kingsoft-office-service.com/ad reject (not the
    whole-host fmz200 reject); CMCC Shandong m.sd.10086.cn
    welcome + clientaccess.10086.cn startInit MapLocal {};
    CCTV cdn.cmgadx.com/sdk/pool reject. _APP_KEEP gains the
    installed-app keywords (1688/anjuke/58cdn/jinritemai/ecombd/
    temai/lifeservices/dingtalk/intsig/camscanner/zhipin/cctv/
    cntv/cmvideo/cmgadx/yuanbao/hunyuan/miaojian/qzone, plus
    mbd.baidu/kingsoft so the new Ctrip/WPS lines survive trim).
    _merge_extras now applies STRIP/_APP_DROP filtering to merged
    tail lines and MITM hosts (uninstalled bank decryption
    bankcomm/cmbchina/tenpay etc. dropped) with two standing
    exemptions: WeChat mini-program lines (v12 full-intercept
    order) and the v30 v.icbc advertisement line; _norm folds
    case-flag/https-optional/trailing-query/version-digit, but
    dedupe is action-aware (fix before delivery, 2026-12-18
    audit: pattern-only key dropped a Xianyu my.adapter jq whose
    action differed from the upstream same-endpoint line):
    Body jq is exact-line dedupe only (v32 field set kept
    whole), same-section URL/MapLocal/Header drop only on same
    pattern + same action + keep not narrower, URL/MapLocal
    cross-section kill lines and same type+endpoint scripts
    still dedupe as before; exact
    duplicate tail lines (Caiyun v1/activity mock x2) deduped in
    transform. NOT done by design: ByteDance wide MITM, temai
    reject, wide large-image rejects, Mobile Cloud
    cardConfig/letter, QQ Zone comment lines, DIRECT-rule
    overhaul, per-host QUIC dedupe.
28. PDD video stage-1 (2026-12-18, Sun: video tab still present
    on v32; deep-audit conclusion: Titan private long-connection
    bypasses HTTPS, so hub config can arrive off the MITM path).
    Force fallback to HTTPS: Titan/longlink/QUIC/api-ipv6/xg
    host families on pinduoduo/yangkeduo REJECT (wildcard family
    rules, superset of the 17 audited hostnames; exact numbered
    hosts were not in the handoff, no hostnames guessed),
    HTTPDNS IP-CIDR rejects (114.110.96.0/23, 101.35.204.35/32,
    101.35.212.35/32, 81.69.130.131/32, 81.69.130.121/32,
    121.5.84.85/32, no-resolve), /ngrtt/ HTTPDNS URL-REGEX AND
    rules with UA widened to *pinduoduo* (AND-scoped, shopping
    UA traffic untouched), existing httpdns/httpsdns UA prefix
    rules widened to *httpdns*/*httpsdns*. MapLocal hedges on
    the four hub host forms: vlayer_tab_popup/mhu_lucky_prefetch
    and live_red_dot answer {}, gather banner paths answer {}
    (banner slots dead). Bottom-tab jq precise link test
    ^/?(index|chat_list|personal).html([?#]|$), root-level
    bottom_tabs fallback, del bottom_skin/selected, and if the
    filtered tab list would drop below 2 the original is kept
    (never break the tab bar). Stage-2 bare-IP ranges NOT added.
29. PDD bottom-tab jq syntax v36 (2026-12-18 screenshot 10:25:
    module skipped exactly 1 line, generated line 7946, the v32/33
    bottom-tab http-response-jq -- that skip is why the video tab
    survived). Audit vs the 152 accepted jq lines in the same
    generated module: def/as-$ /test/ // /del-multi/|= all appear
    in accepted lines, but >=, the [?#] class and the nested
    non-capturing groups in the host pattern appear ONLY in the
    skipped line. Root cause proven locally with jq 1.7: the old
    test string contains a single-backslash dot escape, which is
    an invalid escape inside a jq double-quoted string (jq needs
    the doubled form); jq rejects the whole expression at parse
    time, matching the app skip. The old expression with only
    that escape doubled parses and cleans correctly. Rewrite in the upstream-proven style of the
    fmz200 hub line already accepted in this module
    (.result.bottom_tabs? |= map(select(...))): four simple
    single-host patterns (no nested groups), jq using only
    if/then/else, |=, map/select, //, test and multi-arg del,
    all constructs
    present in accepted lines. No def, no variable, no >=,
    no [?#]. Link test keeps index/chat_list/personal with any
    query suffix. Trade-off: the >=2-tab guard is dropped; the
    upstream IN-whitelist line has run without it, and a skipped
    line cleans nothing at all.
30. Meituan file-MapLocal embed v40 (2026-12-18): the sole
    data-type=file line (web.meituan.com miniprogram index
    aggregate, remote mt_aggregate.json) is the 1 not-run rewrite
    in the 13:10 log; the engine does not execute file-type
    MapLocal. The remote JSON is embedded verbatim (minified,
    zlib+base64 below only to keep this patch pasteable; source
    sha256 02a6ca02046356740be8975f3e70a57d5f82edf00e11a1926dbf50a86ef85218) and emitted as data-type=text on the same pattern,
    no header added, nothing else changed. Generated module grows
    by ~103KB on that one line.
31. WeChat official-account images v42 (2026-12-19): module
    whitelist already DIRECTs mmbiz.qpic.cn/wx.qlogo.cn/
    mmsns.qpic.cn/res.wx.qq.com and v37 dropped wxs.qq.com
    rejects, but the scheme AWAvenue ad set re-rejects
    wximg.wxs.qq.com + wxsnsdythumb.wxs.qq.com (cover/thumb
    CDN), so covers blank while avatars (qlogo) show. Add
    exact-domain DIRECT whitelist lines for the image hosts
    only (wximg/wxsnsdythumb/mmbiz.qlogo.cn/mmecoa.qpic.cn/
    thirdwx.qlogo.cn); module rules run before scheme rules.
    wxa/wxsmw/wxsnsdy stay rejected; mini-program ad scripts
    untouched.
"""
import base64, pathlib, re, sys, urllib.request, zlib

UPSTREAM = "https://raw.githubusercontent.com/SherryBX/XiaoQi-sgmodule/main/xiaoqi.sgmodule"
OUT = pathlib.Path("xiaoqi.sgmodule")
PROTECTED = ("weixin", "wechat", "servicewechat", "alipay", "kfc",
             "yumchina", "amdc", "mobiledispatch", "canny-elevator")
STRIP = ("wrapper.cyapi.cn", "biz.cyapi.cn", "icbc", "ccb.com", "abchina",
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
# v17: startInit empty reject-200 -> violent retry + cached splash kept.
# Map Local empty dict (Keywos noAdrule) is a valid empty response.
CMCC_STARTINIT_MOCK = (
    r"^https:\/\/client\.app\.coc\.10086\.cn\/biz-orange\/DN\/init\/startInit"
    ' data-type=text data="{}" header="Content-Type:application/json"'
)
# v17: splash material CDN images only (canvas .json on same host kept).
CMCC_MATERIAL = (
    r"^https?:\/\/res\.coc\.10086\.cn\/.*\.(jpg|jpeg|png|gif|webp)(\?.*)?$"
    " - reject-200"
)
CMCC_HOST = "client.app.coc.10086.cn"
CMCC_HOSTS = ("client.app.coc.10086.cn", "h.app.coc.10086.cn",
              "res.coc.10086.cn", "ad.mcloud.139.com")
CMCC_QUIC_RULES = tuple(
    f"AND,((DOMAIN,{h}),(PROTOCOL,QUIC)),REJECT" for h in CMCC_HOSTS
) + tuple(
    f"AND,((DOMAIN,{h}),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT"
    for h in CMCC_HOSTS
)
EXTRA_REJECTS = tuple(f"DOMAIN,{d},REJECT" for d in (
    "trace.seeyouyima.com", "ad.caiyunapp.com",
    "go.10086.cn", "navi.gd.chinamobile.com", "ad.mcloud.139.com",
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
    # --- repair v11 domain-only gap fill (2026-12-17) ---
    # BOSS Zhipin log/stats subdomains (core zhipin.com API untouched):
    # 217heidai adblocksurgelite lists all four; Loyalsoldier
    # clash-rules reject + Sukka reject domainset list logapi,
    # logapi-and and t.
    "logapi.zhipin.com", "logapi-and.zhipin.com",
    "logapi-ios.zhipin.com", "t.zhipin.com",
    # CamScanner (INTSIG) crash/stats: 217heidai adblocksurgelite.
    # Same sentry-stats class as the Meitu/Xiaomi entries above.
    "csbase-sentry-aws-online.intsig.net",
    # Hisense shop analytics (Aijia in-app mall stats; device-control
    # hosts untouched): anti-AD, Loyalsoldier reject, Sukka reject
    # and 217heidai adblocksurgelite all list it.
    "analytics.shop.hisense.com",
    # Tencent Video/QQ Music pure ad/stats domains from the kelee
    # common-app collection (App_____v2-Clash.sgmodule); none was in
    # upstream or the v10 output. iacc.qq.com stays un-rejected so
    # the dedicated Tencent Video script can rewrite its response.
    "info4.video.qq.com", "info6.video.qq.com",
    "monitor.music.qq.com", "stat6.y.qq.com",
    # v30 UnionPay ad switch domain (fmz200)
    "switch.cup.com.cn",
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
    # v27 1688 splash launch (blackmatrix7 Advertising)
    r"^https?:\/\/acs\.m\.taobao\.com\/gw\/mtop\.alibaba\.mos\.app\.homepage\.launch"
    ' data-type=text data="{}" header="Content-Type:application/json"',
)
# v27 Dida splash paths only (blackmatrix7 AdvertisingLite + fmz200);
# core ride API paths untouched, MITM capis* already in merged hosts.
DIDA_SPLASH = (
    r"^https?:\/\/capis(-?\w*)?\.didapinche\.com\/ad\/(boot|cx\/startup)\? - reject",
    r"^https?:\/\/capis(-?\w*)?\.didapinche\.com\/adbase - reject",
)
DIDA_QUIC_RULES = (
    "AND,((DOMAIN-SUFFIX,didapinche.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
)
# v28 PDD: upstream QUIC reject misses api.yangkeduo.com; force TCP on
# the three MITM hosts so splash MapLocal/scripts see the request.
PDD_QUIC_RULES = tuple(
    f"AND,((DOMAIN,{h}),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT"
    for h in ("api.pinduoduo.com", "api.yangkeduo.com",
              "mobile.yangkeduo.com", "m.pinduoduo.net")
)
# v32 PDD bottom tabs (2026-12-18 screenshot 09:29: 多多视频+元旦领券
# still present, log zero PDD traffic, v31 synced 09:28 skip 0).
# Existing bottom-tab cleaning only matches api.pinduoduo.com:
# zirawell pdd.js script pattern + fmz200 jq whitelist both single-host,
# and script filters by title (元旦领券 not in its list). Latest public
# PDDPure module shows homepage/hub also served from api.yangkeduo.com
# and (mobile.yangkeduo.com|m.pinduoduo.net)/proxy/api. Add whitelist
# jq (link index/chat_list/personal only) on all four host forms;
# cached bottom_tabs config may need one reinstall to refetch.
PDD_BODY_REWRITES = (
    # v36: screenshot-proven skip fix. Four simple single-host
    # patterns + upstream-style jq only (if/else, |=, map/select, //,
    # test, multi-arg del -- all in accepted lines). The old
    # def/>=/[?#]/nested-group line was skipped by the app,
    # so the bottom tabs were never cleaned.
    r"http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/alexa\/homepage\/hub "
    r"""'if .result.bottom_tabs then .result.bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .result.buffer_bottom_tabs then .result.buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .bottom_tabs then .bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .buffer_bottom_tabs then .buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | del(.result.bottom_skin, .bottom_skin, .result.selected, .selected)'""",
    r"http-response-jq ^https:\/\/api\.yangkeduo\.com\/api\/alexa\/homepage\/hub "
    r"""'if .result.bottom_tabs then .result.bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .result.buffer_bottom_tabs then .result.buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .bottom_tabs then .bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .buffer_bottom_tabs then .buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | del(.result.bottom_skin, .bottom_skin, .result.selected, .selected)'""",
    r"http-response-jq ^https:\/\/mobile\.yangkeduo\.com\/proxy\/api\/api\/alexa\/homepage\/hub "
    r"""'if .result.bottom_tabs then .result.bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .result.buffer_bottom_tabs then .result.buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .bottom_tabs then .bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .buffer_bottom_tabs then .buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | del(.result.bottom_skin, .bottom_skin, .result.selected, .selected)'""",
    r"http-response-jq ^https:\/\/m\.pinduoduo\.net\/proxy\/api\/api\/alexa\/homepage\/hub "
    r"""'if .result.bottom_tabs then .result.bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .result.buffer_bottom_tabs then .result.buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .bottom_tabs then .bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | if .buffer_bottom_tabs then .buffer_bottom_tabs |= map(select((.link // "") | test("index.html|chat_list.html|personal.html"))) else . end | del(.result.bottom_skin, .bottom_skin, .result.selected, .selected)'""",
)

# v38 JD Yangche splash (log 2026-12-18 10:45: jch_* on
# api.m.jd.com, jd_v2 unchanged on jch_nv_index_config /
# jch_nv_index_tab_skin / jch_nv_index_data; splash config rides
# those responses, no yangche-specific domain exists). jq-clean
# splash/launch/advert/popup keys recursively, core fields kept.
JD_YANGCHE_BODY_REWRITES = (
    r"http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=jch_nv_index_config "
    r"""'walk(if type == "object" then with_entries(select(.key | test("splash|launch|advert|popup|openscreen|kaiping|banner|activity|promotion|marketing|coupon|newcomer|welcome|boot|cover|poster|float|dialog|guide|skin|floor"; "i") | not)) else . end)'""",
    r"http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=jch_nv_index_tab_skin "
    r"""'walk(if type == "object" then with_entries(select(.key | test("splash|launch|advert|popup|openscreen|kaiping|banner|activity|promotion|marketing|coupon|newcomer|welcome|boot|cover|poster|float|dialog|guide|skin|floor"; "i") | not)) else . end)'""",
    r"http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=jch_nv_index_data "
    r"""'walk(if type == "object" then with_entries(select(.key | test("splash|launch|advert|popup|openscreen|kaiping|banner|activity|promotion|marketing|coupon|newcomer|welcome|boot|cover|poster|float|dialog|guide|skin|floor"; "i") | not)) else . end)'""",
    r"http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=jch_nv_index "
    r"""'walk(if type == "object" then with_entries(select(.key | test("splash|launch|advert|popup|openscreen|kaiping|banner|activity|promotion|marketing|coupon|newcomer|welcome|boot|cover|poster|float|dialog|guide|skin|floor"; "i") | not)) else . end)'""",
    r"http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=jch_uniformRecommend "
    r"""'walk(if type == "object" then with_entries(select(.key | test("splash|launch|advert|popup|openscreen|kaiping|banner|activity|promotion|marketing|coupon|newcomer|welcome|boot|cover|poster|float|dialog|guide|skin|floor"; "i") | not)) else . end)'""",
)
# v33 PDD stage-1: Titan private long-connection bypasses HTTPS;
# reject the Titan/longlink/QUIC/api-ipv6/xg host families on both
# PDD domains so config falls back to the MITM-visible HTTPS hub.
# Wildcard families are a superset of the 17 audited hostnames.
PDD_TITAN_RULES = tuple(
    f"DOMAIN-WILDCARD,*{fam}*.{dom},REJECT"
    for fam in ("titan", "longlink", "quic", "api-ipv6")
    for dom in ("pinduoduo.com", "yangkeduo.com")
) + (
    "DOMAIN,xg.yangkeduo.com,REJECT",
    "DOMAIN,xg.pinduoduo.com,REJECT",
    "DOMAIN-WILDCARD,*xg*.yangkeduo.com,REJECT",
)
# v33 PDD HTTPDNS: bare-IP HTTPDNS endpoints + /ngrtt/ path with
# UA widened to *pinduoduo* (AND-scoped: only HTTPDNS-shaped
# requests die, shopping traffic with the same UA untouched).
PDD_HTTPDNS_RULES = tuple(
    f"IP-CIDR,{cidr},REJECT,no-resolve" for cidr in (
        "114.110.96.0/23", "101.35.204.35/32", "101.35.212.35/32",
        "81.69.130.131/32", "81.69.130.121/32", "121.5.84.85/32")
) + (
    r'AND,((URL-REGEX,"^https?:\/\/[^\/]+\/ngrtt\/"),(USER-AGENT,"*pinduoduo*")),REJECT',
    r'AND,((URL-REGEX,"^https?:\/\/[^\/]+\/ngrtt\?"),(USER-AGENT,"*pinduoduo*")),REJECT',
    'USER-AGENT,"*pinduoduo*httpdns*",REJECT',
    # v34: log 2026-12-18 10:02 HTTPDNS went to /v3/d on a bare
    # IP and was answered 502 upstream, not rejected: upstream
    # AND rule only covers /d. Widen to /v2/d and /v3/d (native
    # module HAR evidence), v4 and v6 forms.
    r'AND,((URL-REGEX,"^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/(?:d\d?|v[23]\/d)(?:\?|$)",extended-matching),(USER-AGENT,"*com.xunmeng.pinduoduo*")),REJECT',
    r'AND,((URL-REGEX,"^http:\/\/\[[0-9a-fA-F:]+\]\/(?:d\d?|v[23]\/d)(?:\?|$)",extended-matching),(USER-AGENT,"*com.xunmeng.pinduoduo*")),REJECT',
    # v34 JD: log 10:04 api.m.jd.com sessions with no TLS name
    # (ECH) relayed untouched, jd_v2 unchanged; force TCP so
    # more sessions take the MITM-visible path, splash material
    # mocks widened to any size dir / image ext above.
    "AND,((DOMAIN,api.m.jd.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
    "AND,((DOMAIN,m.360buyimg.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
    # v34 titan exact host REJECT-NO-DROP pre-matching (native
    # module shape: fast fail -> HTTPS fallback, no drop storm)
    # v34 autohome splash material: force TCP so reject-img sees it
    "AND,((DOMAIN-WILDCARD,*autoimg.cn),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
    "AND,((DOMAIN-SUFFIX,autohome.com.cn),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT",
)
# v33 PDD MapLocal hedges on the four hub host forms: popup /
# lucky-prefetch / live red-dot answer empty dict, gather banner
# slots answer empty dict (banner dead, core paths untouched).
_PDD_HUB_HOSTS = (r"(?:api\.(?:pinduoduo|yangkeduo)\.com|"
                  r"(?:mobile\.yangkeduo\.com|m\.pinduoduo\.net)"
                  r"\/proxy\/api)")
PDD_MOCKS = tuple(
    r"^https:\/\/" + _PDD_HUB_HOSTS + r"\/[^?]*" + kw
    + ' data-type=text data="{}" header="Content-Type:application/json"'
    for kw in ("vlayer_tab_popup", "mhu_lucky_prefetch", "live_red_dot")
) + (
    r"^https:\/\/" + _PDD_HUB_HOSTS + r"\/[^?]*gather[^?]*banner"
    ' data-type=text data="{}" header="Content-Type:application/json"',
)
# v29 full-app purify gaps (fmz200 blockAds evidence; core paths untouched)
PURIFY_REWRITES = (
    # Mijia: home recommendation/banner/opening only, device control kept
    r"^https?:\/\/home\.mi\.com\/cgi-op\/api\/v1\/recommendation\/(banner|carousel\/banners|myTab|openingBanner) - reject-dict",
    r"^https?:\/\/home\.mi\.com\/cgi-op\/api\/v1\/resource\/realtime\/openingBanner - reject-dict",
    # Meitu splash
    r"^https?:\/\/mea\.meitudata\.com\/kaiping - reject",
    # WPS: upstream ad-statistics line exists but was trimmed as
    # uninstalled-app; v29 keeps it via _APP_KEEP wps.cn instead.
    # Meituan splash material/config (flowplus domain already REJECT)
    r"^https?:\/\/s3plus\.meituan\.net\/v\d\/\w+\/linglong\/\w+\.(gif|jpg|mp4) - reject-200",
    r"^https?:\/\/s3plus\.meituan\.net\/ocean-blk-index\/index\/blk_conf_\d+\.json - reject-dict",
    # Xianyu message-page recommend (2.0 jq already merged)
    r"^https?:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.playboy\.recommend\/1\.0 - reject",
    # Dida: widen splash paths to all /ad/* + adstat, ride API untouched
    r"^https?:\/\/capis(-?\w*)?\.didapinche\.com\/ad\/ - reject",
    r"^https?:\/\/www\.didapinche\.com\/app\/adstat\/ - reject",
    # --- v30 web-wide gaps (fmz200/blackmatrix7 evidence) ---
    r"^https?:\/\/wap\.spdb\.com\.cn\/mspmk-web-homeassist\/OpenScreenAdv\.ah - reject-200",
    r"^https?:\/\/lban\.spdb\.com\.cn\/mspmk-web-component\/getAdvertisementList\.ah - reject-200",
    r"^https?:\/\/v\.icbc\.com\.cn\/userfiles\/Resources\/WAP\/advertisement\/ - reject-200",
    r"^https?:\/\/gab\.122\.gov\.cn\/eapp\/m\/sysquery\/adver - reject-200",
    r"^https?:\/\/app\.58\.com\/api\/home\/(advertising|appadv)\/ - reject-200",
    r"^https?:\/\/app\.58\.com\/api\/home\/invite\/popupAdv - reject-200",
    # --- v33 deep-audit narrow gaps (fmz200 evidence; core kept) ---
    # Meituan awp/ddplus ad config/material (fmz200 exact)
    r"^https?:\/\/awp-assets\.meituan\.net\/hfe\/fep\/\w+\.json - reject",
    r"^https?:\/\/ddplus\.meituan\.net\/v\d\/mss_\w+\/(?:ehc|titansx|ddblue|edfu)\/ - reject",
    # JD ad image path only (product images untouched)
    r"^https?:\/\/img\d*\.360buyimg\.com\/[^?]*jddjadvertise - reject-img",
    # Xianyu home kingkong ad slot on dinamicx CDN
    r"^https?:\/\/dinamicx\.alibabausercontent\.com\/[^?]*fish_home_top_kingkong_new - reject",
    # 58 brand-ad material / log beacon on 58cdn only
    r"^https?:\/\/[^\/]+\.58cdn\.com\.cn\/(brandads|log)\/ - reject-200",
    # Autohome ad image dirs only
    r"^https?:\/\/[^\/]+\.autoimg\.cn\/apppdfs\/ - reject-img",
    r"^https?:\/\/[^\/]+\.autoimg\.cn\/admdfs\/ - reject-img",
    # Ctrip landing-share mobads (fmz200 exact)
    r"^https?:\/\/mbd\.baidu\.com\/newspage\/api\/getmobads\?page\=landingshare - reject",
    # Dida upgrade-ad config (fmz200 MapLocal {} -> reject-dict)
    # Meiyou adx statistics/ad path only
    r"^https?:\/\/x\.seeyouyima\.com\/adx\/ - reject",
    # WPS kingsoft ad path only (fmz200 whole-host reject NOT used)
    r"^https?:\/\/[^\/]+\.kingsoft-office-service\.com\/ad - reject",
    # CCTV ad SDK pool config only
    r"^https?:\/\/cdn\.cmgadx\.com\/sdk\/pool\/\w+\.json - reject",
)
# v31: these four empty-dict mocks are Map Local format (same as
# CMCC startInit mock); v30 put them in PURIFY_REWRITES -> [URL Rewrite]
# and the app skipped all 4 as malformed. They belong in [Map Local].
PURIFY_MOCKS = (
    r"^https?:\/\/(csc|osg)-service\.sgcc\.com\.cn:\d+\/emss-pfa-appset-front\/bootpageoutter\/" ' data-type=text data="{}" header="Content-Type:application/json"', 
    r"^https?:\/\/mcmm\.caiyun\.feixin\.10086\.cn(?::80)?\/mcmm\/api\/(IAdvert|v\d\/getAdverts)" ' data-type=text data="{}" header="Content-Type:application/json"', 
    r"^https?:\/\/ad\.mcloud\.139\.com\/advertapi\/adv-filter\/adv-filter\/AdInfoFilter\/getAdInfos" ' data-type=text data="{}" header="Content-Type:application/json"',
    r"^https?:\/\/api\.caiyunapp\.com\/v1\/activity" ' data-type=text data="{}" header="Content-Type:application/json"',
    # --- v33 MapLocal narrow gaps (fmz200 evidence) ---
    # Meituan award/biz ad images + WeChat-ad query (empty dict)
    r"^https?:\/\/img\.meituan\.net\/goodsawardpic\/\w+\.(gif|jpg|png\.webp)" ' data-type=tiny-gif',
    r"^https?:\/\/img\.meituan\.net\/bizad\/" ' data-type=tiny-gif',
    r"^https?:\/\/rms\.meituan\.com\/api\/v\d\/rmsmina\/c\/queryWechatAdvertisement" ' data-type=text data="{}" header="Content-Type:application/json"',
    # JD splash material dirs only (fmz200 babel/mobilecms)
    r"^https?:\/\/m\.360buyimg\.com\/babel\/jfs\/t1\/[0-9]{6}\/[0-9]{2}\/[0-9]{5}\/[0-9]{6}\/.*\.jpg" ' data-type=text data=" "',
    r"^https?:\/\/m\.360buyimg\.com\/mobilecms\/s(750x1334|828x1792|1125x2436|1170x2532|1179x2556|1206x2622|1242x2688|1284x2778|1290x2796|1320x2868)_jfs\/" ' data-type=text data=" "',
    # 58 beehive ad placement (fmz200 exact, empty dict)
    r"^https?:\/\/beehiveapi\.58\.com\/adplace\/zcm" ' data-type=text data="{}" header="Content-Type:application/json"',
    # Qingju starimg ad images only (fmz200 exact path)
    r"^https?:\/\/pt-starimg\.didistatic\.com\/static\/starimg\/node\/.*\.(jpg|png|gif)" ' data-type=text data=" "',
    # CMCC Shandong welcome + clientaccess startInit (empty dict,
    # same anti-retry shape as the national startInit mock)
    r"^https?:\/\/m\.sd\.10086\.cn\/(?:[^?]*\/)?welcome(?:\/|\?|$)" ' data-type=text data="{}" header="Content-Type:application/json"',
    r"^https?:\/\/clientaccess\.10086\.cn\/biz-orange\/DN\/init\/startInit" ' data-type=text data="{}" header="Content-Type:application/json"',
)
# v33 script gaps: fmz200/ishowshu lines, unique names (duplicate
# script names risk skipped lines), requires-body like upstream.
PURIFY_SCRIPTS = (
    # Xianyu circle headList + nearby recommend (ishowshu goofish.js)
    r"xianyu_circle = type=http-response, pattern=^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.home\.circle\.list\/1\.0, script-path=https://raw.githubusercontent.com/ishowshu/qx/refs/heads/main/script/goofish.js, requires-body=1, max-size=-1, timeout=60",
    r"xianyu_nearby = type=http-response, pattern=^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.nearby\.itemdetail\.enter\/1\.0, script-path=https://raw.githubusercontent.com/ishowshu/qx/refs/heads/main/script/goofish.js, requires-body=1, max-size=-1, timeout=60",
    # Didi in-trip layout casper removal (didiAds.js orphan branch)
    r"didiAds_pInTrip = type=http-response, pattern=^https?:\/\/api\.udache\.com\/gulfstream\/passenger-center\/v\d\/other\/pInTripLayout, script-path=https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/didi/didiAds.js, requires-body=1, max-size=-1, timeout=60",
    # Meiyou config launch/money-tab/httpdns (meiyou_ads.js, no
    # $argument in script; defaults only, verified 2026-12-18)
    r"meiyou_config_batch = type=http-response, pattern=^https:\/\/config-service\.seeyouyima\.com\/api\/configs\/batch\?, script-path=https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/meiyou/meiyou_ads.js, requires-body=1, max-size=-1, timeout=60",
    r"meiyou_config = type=http-response, pattern=^https:\/\/config-service\.seeyouyima\.com\/api\/configs\?, script-path=https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/meiyou/meiyou_ads.js, requires-body=1, max-size=-1, timeout=60",
)
PURIFY_HOSTS = ("home.mi.com", "mea.meitudata.com", "ios.wps.cn",
                "s3plus.meituan.net", "www.didapinche.com",
                "wap.spdb.com.cn", "v.icbc.com.cn", "gab.122.gov.cn",
                "osg-service.sgcc.com.cn", "csc-service.sgcc.com.cn",
                "mcmm.caiyun.feixin.10086.cn", "app.58.com",
                "api.caiyunapp.com", "m.pinduoduo.net",
                # v33 forced MITM hosts (added after narrowing, so
                # they cannot be trimmed away; narrow hosts only)
                "api.ys7.com", "i.ys7.com",
                "pd.meituan.net", "img.meituan.net",
                "ddplus.meituan.net", "awp-assets.meituan.net",
                "p*.meituan.net", "gw.alicdn.com",
                "m.360buyimg.com", "img*.360buyimg.com",
                "dinamicx.alibabausercontent.com",
                "beehiveapi.58.com", "*.58cdn.com.cn",
                "app2.autoimg.cn", "img2.autoimg.cn", "*.autoimg.cn",
                "mbd.baidu.com", "pt-starimg.didistatic.com",
                "*.umetrip.com.cn", "config-service.seeyouyima.com",
                "x.seeyouyima.com", "*.kingsoft-office-service.com",
                "m.sd.10086.cn", "clientaccess.10086.cn",
                "cdn.cmgadx.com")
TENCENT_VIDEO_HOSTS = ("iacc.qq.com", "i.video.qq.com",
                       "config.ab.qq.com", "rdelivery.qq.com")
# --- repair v15: SPDB splash (see docstring item 19) ---
SPDB_SPLASH = (
    # blackmatrix7 Advertising: splash/popup ad list endpoints
    r"^https?:\/\/lban\.spdb\.com\.cn\/mspmk-web-component\/(getAdvList|prefetchAdvList)\.ah"
    " - reject-200",
    # bai1zi AD.sgmodule: splash material CDNs, marketing path only
    r"^https?:\/\/(cdnmlmda\.res|mlmdacdn)\.spdb\.com\.cn\/oss\/product-mm\/app\/default\/.*\.(jpg|gif|jpeg|JPG)"
    " - reject-200",
    r"^https?:\/\/(cdnmlmda\.res|mlmdacdn)\.spdb\.com\.cn\/oss\/product-mm\/app\/default\/[a-z0-9]{8}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{20}_[0-9]{3,4}x[0-9]{3,4}\.png"
    " - reject-200",
)
SPDB_HOSTS = ("lban.spdb.com.cn", "cdnmlmda.res.spdb.com.cn",
              "mlmdacdn.spdb.com.cn")
SPDB_QUIC_RULES = tuple(
    f"AND,((DOMAIN,{h}),(PROTOCOL,{p})),REJECT"
    for h in SPDB_HOSTS for p in ("QUIC",)
) + tuple(
    f"AND,((DOMAIN,{h}),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT"
    for h in SPDB_HOSTS
)


def _remote_urls(ln: str):
    """URLs the app downloads at import: script-path + MapLocal file."""
    urls = re.findall(r"script-path\s*=\s*([^,\s]+)", ln)
    urls += re.findall(r'data-type\s*=\s*file\s+data\s*=\s*"?([^"\s]+)', ln)
    return [u.strip('"') for u in urls]

def _is_dead(ln: str) -> bool:
    return any(u in DEAD_URLS for u in _remote_urls(ln))

def _is_wrapper(ln: str) -> bool:
    # Caiyun wrapper/biz hosts appear regex-escaped (wrapper\.cyapi\.cn),
    # which the plain STRIP substring never matched; normalize first.
    # v18: biz.cyapi.cn is Caiyun's user/auth API; decrypting it (for the
    # caiyun_json9/10 VIP-unlock scripts) makes the app abort TLS
    # (log 2026-12-17 13:15: 110 clientWentAway in 23s, starplucker
    # then 401s, app hangs). Strip biz scripts + MITM host; starplucker
    # ad-cleaning scripts stay.
    norm = ln.lower().replace("\\", "")
    return "wrapper.cyapi.cn" in norm or "biz.cyapi.cn" in norm

GROUP_MAP = {  # any legacy/foreign group reference -> short name
    "Emby": "🚀 手动备用（兜底入口）", "GitHub": "🇯🇵 日本日常（音乐邮件代码）",
    "PROXY": "🚀 手动备用（兜底入口）",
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
    "taxi", "truck", "baidu",
}
_PATTERN_SECTIONS = ("[Header Rewrite]", "[URL Rewrite]",
                     "[Body Rewrite]", "[Map Local]", "[Script]")
# Generic-host patterns whose intended target is only identifiable by
# script name: 555Ad matches any host with /api/vN/movie/index_recommend,
# its target entry is *.weilai555.com. Keep it explicitly.
_GENERIC_PATTERN_HOSTS = {"weilai555.com", "api.ys7.com", "i.ys7.com"}  # v33: Ezviz mocks must stay MITM-live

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
    p = pat.replace("\/", "/")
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
        o = o.replace("\.", ".")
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
    pat_labels = set()
    for hp in host_parts:
        pat_labels |= {x for x in re.split(
            r"[^a-z0-9]+", hp.lower().replace("\\", "")) if x}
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
                        or any(x in pat_labels for x in labels):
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
    "didi", "xiaojukeji", "didapinche",  # Didi/Dida v27                                  # Didi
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
    "wps.cn",                                              # WPS v29
    "icbc", "sgcc", "58.com",                              # v30 ICBC/StateGrid/58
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
    # v33 installed-app keywords (deep audit): rescue upstream
    # lines for apps on the phone whose hosts match none above.
    "1688", "anjuke", "58cdn", "jinritemai", "ecombd", "temai",
    "lifeservices", "dingtalk", "intsig", "camscanner", "zhipin",
    "cctv", "cntv", "cmvideo", "cmgadx", "yuanbao", "hunyuan",
    "miaojian", "qzone",
    "kingsoft",  # v33 WPS kingsoft lines survive trim
)
_APP_DROP = ("weixin", "wechat", "servicewechat", "tenpay",
             "ccb.com", "abchina", "bankcomm",  # icbc removed v30: only v.icbc advertisement line kept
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
            if any(k in probe for k in
                   ("querywechatadvertisement", "getmobads")):
                pass  # v33: Meituan/Ctrip ad endpoints, keep
            elif any(k in probe for k in _APP_DROP) or \
                    not any(k in probe for k in _APP_KEEP):
                continue
        out.append(ln)
    return out


# --- Repair v12: full merge of common-app collection v2 + Tencent Video
# full-clean module into XiaoQi (2026-12-17, user explicitly: merge
# everything incl. WeChat mini-program scripts and bank MITM hosts).
# The three modules together were field-verified to kill the Tencent
# Video splash; this folds them into one module so the other two can
# be switched off. Merged lines are embedded below as data (collection
# kelee/RuCu6 etc. + TomCatXue txvideo r35) and merged AFTER the v11
# transform, so v11 stripping (WeChat/bank) does not eat them -- that
# is the user's explicit instruction for v12, superseding v11 scope.
# Dedupe: exact lines, and simple DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/
# IP-CIDR(6)/USER-AGENT matchers already present with a REJECT-class
# policy (most collection ad domains already exist upstream, differing
# only by the extended-matching flag). Same matcher REJECT vs existing
# DIRECT: REJECT wins and the DIRECT line is dropped, replicating the
# field combo where collection pre-matching REJECTs beat XiaoQi DIRECT
# (qzs.qq.com, lives.l.qq.com). push.apple.com is never touched.
# pre-matching: stripped from all merged rules. It made collection
# rules jump ahead of the scheme AND of this module's own order
# (push first, rejects before domestic DIRECT); inside one module the
# sorted order already gives rejects priority, so stripping preserves
# the combo's net effect without breaking push-first. extended-matching
# is kept as-is (client already parsed it standalone).
# The one merged DIRECT rule (ByteDance tnc AND-rule) is kept but
# sorted into the DIRECT block after all REJECTs, no pre-matching:
# domestic ByteDance traffic is DIRECT in the scheme anyway, so it
# cannot leak foreign traffic; it only short-circuits tnc config hosts.
# iacc.qq.com: no plain DOMAIN REJECT is merged (Tencent module has
# none; only QUIC/UDP-443 AND-rejects, kept -- they force TCP so the
# binary-mode script sees the tRPC body, the actual splash fix).
# iasdkauth: absent from both sources and still stripped upstream.
# Functional dedupe detail: see tail merge below.
# Script name collisions are renamed with a -v12 suffix; MITM hostnames
# are unioned case-insensitively, exclusions kept.
_EXTRA_SECTIONS = {'[Rule]': ['DOMAIN-KEYWORD,adstrategy,REJECT,extended-matching,pre-matching', 'AND,((DOMAIN-KEYWORD,tnc,extended-matching),(OR,((DOMAIN-SUFFIX,capcutapi.com,extended-matching),(DOMAIN-SUFFIX,zijieapi.com,extended-matching),(DOMAIN-SUFFIX,isnssdk.com,extended-matching),(DOMAIN-SUFFIX,toutiaoapi.com,extended-matching),(DOMAIN-SUFFIX,bytedance.com,extended-matching),(DOMAIN-SUFFIX,snssdk.com,extended-matching),(DOMAIN-SUFFIX,sgsnssdk.com,extended-matching)))),DIRECT', 'AND,((DOMAIN-KEYWORD,-ad-,extended-matching),(DOMAIN-SUFFIX,byteimg.com,extended-matching)),REJECT,pre-matching', 'AND,((DOMAIN-KEYWORD,ads,extended-matching),(DOMAIN-KEYWORD,-normal.zijieapi.com,extended-matching)),REJECT,pre-matching', 'DOMAIN,lf-ad-ies.bytecdn.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,dig.bdurl.net,REJECT,extended-matching,pre-matching', 'DOMAIN,extlog.snssdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mcs.snssdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,bds.snssdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,byteadverts.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ctobsnssdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,pangle.io,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,pangolin,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,pglstatp,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,panplayable-toutiao,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,-ad-sign.byteimg.com,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,-ad.byteoversea.com,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,asiad.byteactivity,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,iflyad.bj.openstorage.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,bjimp.voiceads.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,1rtb.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,1rtb.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,halomobi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,hubcloud.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,inmobi.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,uyunad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,puata.info,REJECT,extended-matching,pre-matching', 'DOMAIN,gdfp.gifshow.com,REJECT,extended-matching,pre-matching', 'DOMAIN,open.e.kuaishou.com,REJECT,extended-matching,pre-matching', 'DOMAIN,open.e.kuaishou.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,adtrack.e.kuaishou.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,partner.gifshow.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adukwai.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adkwai.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,supersonicads.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,appsad.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,beizi.biz,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ad-scope.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adn-plus.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adhub.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adnplus.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adscope.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adscope.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adscope.xyz,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,beizi.info,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,beizi.online,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,miaozhen.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,admobile.top,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,tianmu.mobi,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,admobile.mobi,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,admobile.net.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,popadshop.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,admobile.vip,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,yksdks.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,dutils.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,mob.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,jiguang.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,jpush.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,jpush.io,REJECT,extended-matching,pre-matching', 'DOMAIN,afd.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,als.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,bgg.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,cpro.baidustatic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,feed-image.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,click-bes.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,eclick.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mobads-logs.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mobads-pre-config.cdn.bcebos.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mobads.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,nadvideo2.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,wn.pos.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,miniapp-ad.cdn.bcebos.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,union.baidu.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,union.baidu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adsmind.gdtimg.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adsmind.ugdtimg.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ads.privacy.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,huatuocode.huatuo.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,info4.video.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,info6.video.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ios.bugly.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,pro.bugly.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ios.video.mpush.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,otheve.beacon.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,pgdt.gtimg.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,pgdt.ugdtimg.com,REJECT,extended-matching,pre-matching', 'DOMAIN,qzs.gdtimg.com,REJECT,extended-matching,pre-matching', 'DOMAIN,qzs.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,rmonitor.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,sdkconfig.video.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tmead.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tmeadbak.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tmeadcomm.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tpns.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,wup.imtt.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tpstelemetry.tencent.com,REJECT,extended-matching,pre-matching', 'DOMAIN,stat.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,stat6.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,oth.str.mdt.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,h.trace.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,sdk.e.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tangram.e.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,trace.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,trace.video.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN-KEYWORD,ad.hunyuan.tencent.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,gdt.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,l.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,imtmp.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ugdtimg.com,REJECT,extended-matching,pre-matching', 'IP-CIDR,47.110.187.87/32,REJECT,no-resolve,pre-matching', 'DOMAIN-SUFFIX,opadlink.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,staevent.work,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,openinstall.online,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,statchannel.store,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,oplinking.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,deepinstall.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,openinstall.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,installtongji.top,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,openlink.cc,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,opstatistics.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,installtongji.online,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,statschannel.xyz,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,staevent.xyz,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,opstatistics.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,openinstall.top,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,openinstall.io,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,statsinstall.xyz,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,statchannel.top,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,getui.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,getui.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,igexin.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umtrack.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umeng.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umsns.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydass.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydass.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydaas.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydass.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydaas.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydaas.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,fwosapp.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,rhinokeen.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lydaas.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,xixikf.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,wrating.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,mobmore.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,um0.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umv0.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umtrack1.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,eshiqi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umv5.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,dratio.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umtrack0.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,whalecloud.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umtrack2.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,umengcloud.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,um1.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adfunlink.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ubixioe.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ossgw.alicdn.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ems.youku.com,REJECT,extended-matching,pre-matching', 'DOMAIN,hudong.alicdn.com,REJECT,extended-matching,pre-matching', 'DOMAIN,et.tanx.com,REJECT,extended-matching,pre-matching', 'DOMAIN,df.tanx.com,REJECT,extended-matching,pre-matching', 'DOMAIN,opehs.tanx.com,REJECT,extended-matching,pre-matching', 'DOMAIN,beacon-api.aliyuncs.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adash.man.aliyuncs.com,REJECT,extended-matching,pre-matching', 'DOMAIN,applog.uc.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,atoken.m.taobao.com,REJECT,extended-matching,pre-matching', 'AND,((DOMAIN-KEYWORD,adash,extended-matching),(DOMAIN-SUFFIX,ut.taobao.com,extended-matching)),REJECT,pre-matching', 'URL-REGEX,"^http:\/\/.+\/amdc\/mobileDispatch",REJECT,extended-matching', 'DOMAIN,baichuan-sdk.alicdn.com,REJECT,extended-matching,pre-matching', 'DOMAIN,acs4baichuan.m.taobao.com,REJECT,extended-matching,pre-matching', 'DOMAIN,api.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,c.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,content-understand-strategy.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,hc-ssp.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,sdk-log.partner.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,partner.uc.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,cpc-service-square.aiclk.com,REJECT,extended-matching,pre-matching', 'DOMAIN,logrcv.aiclk.com,REJECT,extended-matching,pre-matching', 'DOMAIN,acjs.aliyun.com,REJECT,extended-matching,pre-matching', 'DOMAIN,retcode.alicdn.com,REJECT,extended-matching,pre-matching', 'DOMAIN,arms-retcode.aliyuncs.com,REJECT,extended-matching,pre-matching', 'DOMAIN,huichuan.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,huichuan-mc.sm.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,nex.163.com,REJECT,extended-matching,pre-matching', 'DOMAIN,iad.g.163.com,REJECT,extended-matching,pre-matching', 'DOMAIN,gorgon.youdao.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ad.xiaomi.com,REJECT,extended-matching,pre-matching', 'DOMAIN,al-log.d.meituan.net,REJECT,extended-matching,pre-matching', 'DOMAIN,babel-statistics-android.d.meituan.net,REJECT,extended-matching,pre-matching', 'DOMAIN,maplocatesdksnapshot.d.meituan.net,REJECT,extended-matching,pre-matching', 'DOMAIN,metrics-picture.d.meituan.net,REJECT,extended-matching,pre-matching', 'DOMAIN,route-stats.d.meituan.net,REJECT,extended-matching,pre-matching', 'DOMAIN,dsp-x.jd.com,REJECT,extended-matching,pre-matching', 'DOMAIN,im-x.jd.com,REJECT,extended-matching,pre-matching', 'DOMAIN,xlog.jd.com,REJECT,extended-matching,pre-matching', 'DOMAIN,janapi.jd.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,toponadss.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,motowoo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,guide2.bianxianmao.com,REJECT,extended-matching,pre-matching', 'DOMAIN,sdk.zhangyuyidong.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,sdklog.zhangyuyidong.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adintl.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adtaipo.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adx.yixin.im,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,kuaiyiad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adtianmai.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,readgps.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,fanglinad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,17admob.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,slyxmobi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,mobrtb.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,maplehaze.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,lnk0.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,bridgeoos.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,anythinktech.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,birdgesdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,anyrtb.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,combocn.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,beanxin.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,letway.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,newitai.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,fireluck.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,setway.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,artcto.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,wayio.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,iaddata.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ad-evods.tianya.tv,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,tuia.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,66mobi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,xdplt.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ads.cup.com.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adjust.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adjust.net.in,REJECT,extended-matching,pre-matching', 'DOMAIN,app-analytics-services.com,REJECT,extended-matching,pre-matching', 'DOMAIN,odm.app-ads-services.com,REJECT,extended-matching,pre-matching', 'DOMAIN,firebaselogging-pa.googleapis.com,REJECT,extended-matching,pre-matching', 'DOMAIN,firebaseinappmessaging.googleapis.com,REJECT,extended-matching,pre-matching', 'DOMAIN,fundingchoicesmessages.google.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,doubleclick.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,doubleclick-cn.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,googlesyndication-cn.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,xinduoad.com,REJECT,extended-matching,pre-matching', 'DOMAIN,statis.miwuad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,sigmob.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,richmob.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,ad.shunchangzhixing.com,REJECT,extended-matching,pre-matching', 'DOMAIN,redirect.shunchangzhixing.com,REJECT,extended-matching,pre-matching', 'DOMAIN,api.touch-moblie.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,api.touch-moblie.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mercury-gateway.ixiaochuan.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,adapi.izuiyou.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,domob.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adwangmai.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,bxsnews.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ranfenghd.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,qchannel01.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ad.xelements.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adsrvr.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adsrvr.org,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,fancydsp.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,xcultur.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,bayescom.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,etoolads.cn,REJECT,extended-matching,pre-matching', 'DOMAIN,ad.aggrxinc.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,mentamob.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,advlion.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,shanghailingye.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,shenshiads.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,tradplusad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,fancyapi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,medproad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,applovin.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,iads.unity3d.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,unityads.unitychina.cn,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,tapjoy.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,ads.vungle.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adsmoloco.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,smadex.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,tapad.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,adsappier.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,inmobi.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,inmobicdn.net,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,appsflyersdk.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,applvn.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,moloco.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,rayjump.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,rixengine.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,amazon-adsystem.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adashx.m.taobao.com,REJECT,extended-matching,pre-matching', 'DOMAIN,h-adashx.ut.taobao.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ut.taobao.com,REJECT,extended-matching,pre-matching', 'AND,((URL-REGEX,"^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/d(\\d)?",extended-matching),(USER-AGENT,"*com.xunmeng.pinduoduo*")),REJECT', 'AND,((URL-REGEX,"^http:\/\/\\[[0-9a-fA-F:]+\\]\/d(\\d)?\?",extended-matching),(USER-AGENT,"*com.xunmeng.pinduoduo*")),REJECT', 'AND,((DOMAIN,api.pinduoduo.com,extended-matching),(PROTOCOL,QUIC)),REJECT', 'DOMAIN,titan.pinduoduo.com,REJECT-NO-DROP,extended-matching,pre-matching', 'DOMAIN,xg.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,cdl-1.pddpic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,titan.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,cdl-p2.pddpic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,cd-1.pddpic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,apm.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,th-b.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ta.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,th.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,th-a.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ta-a.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,meta.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,apm-a.pinduoduo.com,REJECT,extended-matching,pre-matching', 'DOMAIN,amap-aos-info-nogw.amap.com,REJECT,extended-matching,pre-matching', 'DOMAIN,free-aos-cdn-image.amap.com,REJECT,extended-matching,pre-matching', 'DOMAIN-SUFFIX,v.smtcdns.com,REJECT,extended-matching,pre-matching', 'DOMAIN,gwp.xiaojukeji.com,REJECT,extended-matching,pre-matching', 'AND,((IP-ASN,45090,no-resolve),(DEST-PORT,25641),(PROTOCOL,TCP)),REJECT', 'AND,((IP-ASN,55990,no-resolve),(DEST-PORT,25641),(PROTOCOL,TCP)),REJECT', 'AND,((IP-ASN,63646,no-resolve),(DEST-PORT,25641),(PROTOCOL,TCP)),REJECT', 'DOMAIN,adstats.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ad.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adcdn.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adcdn6.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adexpo.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adclick.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,mc.tencentmusic.com,REJECT,extended-matching,pre-matching', 'DOMAIN,monitor.music.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,tmeadquic.y.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,adui.tg.meitu.com,REJECT,extended-matching,pre-matching', 'DOMAIN,wxsnsdy.wxs.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,wxsmsdy.video.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,wxsnsdythumb.wxs.qq.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ads-shopping.shouqianba.com,REJECT,extended-matching,pre-matching', 'DOMAIN,ad.maoyan.com,REJECT,extended-matching,pre-matching', 'DOMAIN,e.jparking.cn,REJECT,extended-matching,pre-matching', 'URL-REGEX,"^http:\/\/\\w{32}\.jddebug\.com\/diagnose\?",REJECT,extended-matching', 'DOMAIN-SUFFIX,cmicapm.com,REJECT', 'DOMAIN-SUFFIX,dc.cmicapm.com,REJECT', 'DOMAIN-SUFFIX,jiguang.coc.10086.cn,REJECT', 'DOMAIN-SUFFIX,uba.cmft.com.cn,REJECT', 'DOMAIN-SUFFIX,yxfk.market.chinamobile.com,REJECT', 'DOMAIN-SUFFIX,uem.migu.cn,REJECT', 'DOMAIN-SUFFIX,da.mmarket.com,REJECT', 'DOMAIN-SUFFIX,dfp.cmft.com.cn,REJECT', 'DOMAIN-SUFFIX,mtm.online-cmcc.cn,REJECT', 'DOMAIN,ad.mcloud.139.com,REJECT', 'DOMAIN-SUFFIX,gdt.qq.com,REJECT', 'DOMAIN-SUFFIX,e.qq.com,REJECT', 'DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT', 'DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT', 'DOMAIN-SUFFIX,bytegoofy.com,REJECT', 'DOMAIN,cfgc.zztfly.com,REJECT', 'DOMAIN,cfgc.flysleep.cn,REJECT', 'DOMAIN,iacc.stgw.qq.com,REJECT', 'DOMAIN,tacc.video.qq.com,REJECT', 'DOMAIN,accvideo.wns.qq.com,REJECT', 'DOMAIN,v6-accvideo.wns.qq.com,REJECT', 'DOMAIN,disp-qryapi.3g.qq.com,REJECT', 'DOMAIN-SUFFIX,gdt.qq.com,REJECT', 'DOMAIN,pgdt.gtimg.cn,REJECT', 'DOMAIN,p.l.qq.com,REJECT', 'DOMAIN,dp3.qq.com,REJECT', 'DOMAIN,otheve.beacon.qq.com,REJECT', 'DOMAIN,lives.l.qq.com,REJECT', 'DOMAIN,news.l.qq.com,REJECT', 'AND,((DOMAIN,i.video.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,i.video.qq.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT', 'AND,((DOMAIN,pre.video.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,pre.video.qq.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT', 'AND,((DOMAIN,iacc.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,iacc.qq.com),(PROTOCOL,UDP),(DEST-PORT,443)),REJECT', 'AND,((DOMAIN,bypass.video.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,news.l.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,lives.l.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN,pgdt.gtimg.cn),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN-SUFFIX,gdt.qq.com),(PROTOCOL,QUIC)),REJECT', 'AND,((DOMAIN-SUFFIX,l.qq.com),(NOT,((DOMAIN,fairplay.l.qq.com))),(PROTOCOL,QUIC)),REJECT'], '[URL Rewrite]': ['^https:\/\/video-dsp\.pddpic\.com\/market-dsp-video\/ - reject', '^https:\/\/t-dsp\.pinduoduo\.com\/dspcb\/i\/mrk_ - reject', '^https:\/\/images\.pinduoduo\.com\/mrk\/ - reject', '^https:\/\/images\.pinduoduo\.com\/marketing_api\/ - reject', '^https:\/\/webapi\.qmai\.cn\/web\/cmk-center\/marketing\/canvas\/advert-reach - reject', '^https:\/\/creditcardapp\.bankcomm\.com\/cnsvPmpaMdbcardWeb\/page\/getGuidePageAds - reject', '^https:\/\/mbmodule-openapi\.paas\.cmbchina\.com\/graphic\/v2\/module\/graphic - reject', '^https:\/\/app\.95504\.net\/app\/json\/page_ad\/initPageAd\?ver= - reject', '^https:\/\/minipro\.95504\.net\/app\/json\/ad\/getPopAdData - reject', '^https:\/\/minipro\.95504\.net\/app\/json\/ad\/getIndexAdData - reject', '^https:\/\/flow\.dmall\.com\/app\/home\/pops - reject', '^https:\/\/api\.yonghuivip\.com\/api\/fp\/homepage\/pop - reject', '^https:\/\/activity\.yonghuivip\.com\/api\/app\/fp\/homepage\/pop - reject', '^https:\/\/activity\.yonghuivip\.com\/api\/\/web\/shensuan\/ad - reject', '^https:\/\/sauron-report\.yonghuivip\.com\/collect - reject', '^https:\/\/ump\.ems\.com\.cn\/mailAd$ - reject', '^https:\/\/hdgateway\.zto\.com\/getApolloConfig - reject', '^https:\/\/hdgateway\.zto\.com\/track - reject', '^https:\/\/hdgateway\.zto\.com\/getAdInfo - reject', '^https:\/\/hdgateway\.zto\.com\/listJumperShow - reject', '^https:\/\/fscdn\.zto\.com\/fs1 - reject', '^https:\/\/aag\.enmonster\.com\/apa\/index\/advert\/skin - reject', '^https:\/\/ad\.xiaotucc\.com\/advert - reject', '^https:\/\/api-marketing\.zhinengxiyifang\.cn\/api\/v2\/cloudcode\/wechat\/bid - reject', '^https:\/\/ccmsupport-sz\.tenpay\.com\/cgi-bin\/common\/ccm_page_element.cgi - reject', '^https:\/\/api\.pinduoduo\.com\/api\/ktt_gateway\/activity\/feeds\/personal_home_page\/ - reject', '^https:\/\/api\.szbgcx\.cn\/account\/adv\/ - reject'], '[Body Rewrite]': ['http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/alexa\/homepage\/hub\? \'delpaths([["result","dy_module","irregular_banner_dy"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/alexa\/homepage\/hub\? \'delpaths([["result","icon_set"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/alexa\/homepage\/hub\? \'delpaths([["result","search_bar_hot_query"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/alexa\/homepage\/hub\? \'.result.bottom_tabs? |= map(select(.link | IN("index.html", "chat_list.html", "personal.html"))) | .result.buffer_bottom_tabs? |= map(select(.link | IN("index.html", "chat_list.html", "personal.html"))) | .result.all_top_opts |= map(del(.selected_image, .image, .height, .width))\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/search\? \'delpaths([["expansion"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/philo\/personal\/hub\? \'delpaths([["monthly_card_entrance"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/philo\/personal\/hub\? \'delpaths([["personal_center_style_v2_vo"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/philo\/personal\/hub\? \'delpaths([["icon_set","icons"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/philo\/personal\/hub\? \'delpaths([["icon_set","top_personal_icons"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/oak\/integration\/render\? \'delpaths([["bottom_section_list"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/oak\/integration\/render\? \'delpaths([["ui","bottom_section"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/oak\/integration\/render\? \'delpaths([["ui","live_section","float_info"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/order_detail_group\? \'delpaths([["data","goods_list"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/order\/ \'delpaths([["marketing_banner_vo"]])\'', 'http-response-jq ^https:\/\/api\.pinduoduo\.com\/order\/ \'delpaths([["shipping","banner_above_recommend"]])\'', "http-response-jq ^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/order_list_v4\? '.orders |= map(.order_buttons |= map(del(.order_growth_tip)))'", 'http-response-jq ^https:\/\/m5\.amap\.com\/ws\/shield\/search_business\/process\/marketingOperationStructured\? \'delpaths([["data","commonMaterial"]])\'', 'http-response-jq ^https:\/\/m5\.amap\.com\/ws\/shield\/search_business\/process\/marketingOperationStructured\? \'delpaths([["data","tipsOperationLocation"]])\'', 'http-response-jq ^https:\/\/m5\.amap\.com\/ws\/shield\/search_business\/process\/marketingOperationStructured\? \'delpaths([["data","resourcePlacement"]])\'', 'http-response-jq ^https:\/\/m5\.amap\.com\/ws\/shield\/search_poi\/homepage\? \'delpaths([["history_tags"]])\'', 'http-response-jq ^https:\/\/m5-zb\.amap\.com\/ws\/sharedtrip\/taxi\/order_detail_car_tips\? \'delpaths([["data","carTips","data","popupInfo"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/core\? \'.data.disorder_cards.bottom_nav_list.data |= map(select(.id == "home_page" or .id == "user_center")) | .data.order_cards.nav_list_card.data |= map(select(.nav_id == "dache_anycar" or .nav_id == "carmate" or .nav_id == "driverservice" or .nav_id == "zhandianbashi" or .nav_id == "yuancheng" or .nav_id == "pincheche" or .nav_id == "bike" or .nav_id == "special_ride" or .nav_id == "nav_more_v3"))\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","disorder_cards","communicate_card"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","disorder_cards","not_login_bottom_bar"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","disorder_cards","riding_code_card"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","order_cards","car_owner_widget_card"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","order_cards","marketing_card"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","order_cards","super_banner_card"]])\'', 'http-response-jq ^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast\? \'delpaths([["data","disorder_cards","car_icon","data","icon_info_new_agreement"]])\'', 'http-response-jq ^https:\/\/res\.xiaojukeji\.com\/resapi\/activity\/mget\? \'delpaths([["data","mult_home_banner"]])\'', 'http-response-jq ^https:\/\/common\.diditaxi\.com\.cn\/common\/v5\/usercenter\/layout$ \'.data |= (.instances |= (to_entries | map(select(.key as $k | ["center_base_info_card", "center_tool_card", "center_wallet_finance_card", "center_order_related_card"] | index($k))) | from_entries)) | .data.instances.center_wallet_finance_card.data.view_info |= map(select(.title == "优惠卡券" or .title == "余额" or .title == "福利金"))\'', 'http-response-jq ^https:\/\/api\.udache\.com\/gulfstream\/porsche\/v1\/dache_homepage_layout\? \'.data |= (.instances |= (to_entries | map(select(.key | test("feed_back_|dache_main_member|order_container_|dache_main_core_icon|dache_main_card_"))) | from_entries))\'', 'http-response-jq ^https:\/\/api\.udache\.com\/gulfstream\/porsche\/v1\/pSFCHomePage\? \'.data |= (if . == null then null else {hot_route_info, legal_info} end) | . as $root | .data.tab_list = ($root.data.tab_list | map(select(.tab_id == "passenger")))\'', 'http-response-jq ^https:\/\/daijia\.kuaidadi\.com:443\/gateway\? \'delpaths([["data","variantInfo"]])\'', "http-response-jq ^https:\/\/daijia\.kuaidadi\.com:443\/gateway\? '.data |= with_entries(select(.value.isAd != 1))'", 'http-response-jq ^https:\/\/api\.udache\.com\/intercity\/ticket\/api\/v1\/core\/getFullPageInfoLayout\? \'.data.disorder_components |= (map(select(.name == "history_order_card" or .name == "inprogress_order_card" or .name == "station_calendar" or .name == "main_card_v2" or .name == "user_history_order")))\'', 'http-response-jq ^https:\/\/htwkop\.xiaojukeji\.com:443\/gateway\? \'delpaths([["data","didi-bike-homepage-popup"]])\'', 'http-response-jq ^https:\/\/htwkop\.xiaojukeji\.com:443\/gateway\? \'delpaths([["data","variantInfo"]])\'', 'http-response-jq ^https:\/\/as\.xiaojukeji\.com\/ep\/as\/toggles\? \'.data |= map(if .name|IN("daijia_journey_new_tcp_switch","daijia_tcp_init","daijia_tcp_msg_encrypt","daijia_tcp_site_info","daijia_tcp_site_report")then.allow=false else. end)\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.home\.nextfresh\/ \'.data.homeTopList |= map(select(.sectionType == "kingkongDo")) | .data.sections |= map(select(.data.clickParam.args.cardType as $ct | $ct != "homeMultiBanner" and $ct != "mamaAD")) | .data.sections |= map(select((.template.name|type=="string")and(.template.name=="idlefish_home_new_commodity_card"or(.template.name|contains("fish_home_tags_item_card")))))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.widget\.refresh\.get\/ \'.data.homeTopList |= map(select(.sectionType == "kingkongDo"))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.home\.whale\.modulet\/ \'.data.container.sections |= map(select(.template.name == "fish_home_miniapp"))\'', "http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.fun\.follow\.feed\.list\/ '.data.sections|=map(select(.cardType==2001))'", 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.home\.community\/ \'.data.feedsList |= map(select(.template.name == "idlefish_home_new_commodity_card" or .template.name == "idlefish_home_new_content_card"))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.home\.newitem\.page\/ \'.data.sections |= map(select(.data.clickParam.args.cardType as $ct | $ct != "banner" and $ct != "mamaAD"))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.flow\.plat\.section\/ \'.data.data.components |= map(select(.data and (.data|type=="object") and .data.template and (.data.template|type=="object") and .data.template.name and (.data.template.name|type=="string") and (.data.template.name|contains("fish_city_kingkong"))))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.home\.top\/ \'.data.data.components |= map(select(.key == "fish_home_second_stage_top_cardV3"))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.home\/ \'.data.sections |= map(select((.template.cardEnum != "ads") and (.cardType == "common")))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.idle\.user\.page\.my\.adapter\/ \'.data.container.sections |= map(select(.template.name | test("^my_fy[0-9]+_(header|user_info|trade|appraise|tools)$"))) | .data.container.sections |= map(.item |= (if .level and .level.exContent and (.level.exContent | has("tips")) then del(.level) else . end))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.idle\.user\.page\.my\.adapter\/ \'  .data.container.sections[] |= (   if .item.tool then     .item.tool.exContent.tools = [       [         {           "targetUrl": "https://h5.m.goofish.com/wow/moyu/moyu-project/fish-ad/pages/home?kun=true&fromScene=myPage",           "exContent": {             "title": "超级擦亮",             "icon": "https://gw.alicdn.com/imgextra/i2/O1CN01bVNpPu1eGbSDs0GSR_!!6000000003844-2-tps-84-84.png",             "toolId": 23           },           "clickParam": {             "args": {               "toolId": "23"             },             "arg1": "Function"           }         },         {           "targetUrl": "https://h5.m.goofish.com/wow/moyu/moyu-project/moyu-tb-resell/pages/newResell?isNeedRefresh=0&setTab=1",           "exContent": {             "title": "淘宝转卖",             "icon": "https://gw.alicdn.com/imgextra/i2/O1CN01JTbPcx1Qrn3n9w03n_!!6000000002030-2-tps-84-84.png",             "toolId": 11           },           "clickParam": {             "args": {               "toolId": "11"             },             "arg1": "Function"           }         },         {           "targetUrl": "https://h5.m.goofish.com/wow/moyu/moyu-project/experience-officer/pages/home?kun=true",           "exContent": {             "title": "闲鱼体验官",             "icon": "https://gw.alicdn.com/imgextra/i1/O1CN016leRFv1N0Fprgaghl_!!6000000001507-2-tps-84-84.png",             "toolId": 2           },           "clickParam": {             "args": {               "toolId": "2"             },             "arg1": "Function"           }         },         {           "targetUrl": "https://h5.m.goofish.com/wow/moyu/moyu-project/seafood-qa/pages/my-content?useCusFont=true&loadingVisible=false",           "exContent": {             "title": "帖子中心",             "icon": "https://gw.alicdn.com/imgextra/i1/O1CN01Cge0QO1R2K5RfoaOw_!!6000000002053-2-tps-84-84.png",             "toolId": 13           },           "clickParam": {             "args": {               "toolId": "13"             },             "arg1": "Function"           }         }       ],       [         {           "targetUrl": "https://h5.m.goofish.com/app/msd/buyer-aqcenter/index.html?source=316#/notice",           "exContent": {             "title": "闲鱼公约",             "icon": "https://img.alicdn.com/imgextra/i4/O1CN01A9ofQ51t1EOZfykDn_!!6000000005841-2-tps-84-84.png",             "toolId": 20           },           "clickParam": {             "args": {               "toolId": "20"             },             "arg1": "Function"           }         },         {           "targetUrl": "https://h5.m.goofish.com/wow/moyu/moyu-project/cro-security-center/pages/security-center",           "exContent": {             "title": "安全中心",             "icon": "https://gw.alicdn.com/imgextra/i4/O1CN013kllih1NlQd6e3sRv_!!6000000001610-2-tps-84-84.png",             "toolId": 1           },           "clickParam": {             "args": {               "toolId": "1"             },             "arg1": "Function"           }         }       ]     ]   else     .   end )\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlehome\.home\.circle\.list\/ \'.data.circleList[].showInfo.titleImage |= (.lightUrl="" | .url="" | del(.width, .height))\'', 'http-response-jq ^https:\/\/g-acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\/ \'.data.resultList |= map(if .data.item.main.exContent.dislikeFeedback.clickParam.args.bizType == "ad" then empty else . end)\'', 'http-response-jq ^https:\/\/g-acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\/ \'delpaths([["data","resultPrefixBar"]])\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\.discover\/ \'.data.resultList |= map(select(.type != "MarketHotSpot"))\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.item\.search\.activate\/ \'.data.cardList |= map(if has("cardData") and (.cardData | has("hotwords")) then .cardData |= del(.hotwords) else . end)\'', 'http-response-jq ^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.trade\.full\.info\/ \'.data.components |= map(select(.render | . == "orderStatusVO" or . == "addressInfoVO" or . == "orderInfoVO"))\'', "http-response-jq ^https:\/\/ccsp-egmas\.sf-express\.com\/cx-app-base\/base\/app\/appHomeConfig\/query$ '.obj |= map(select(.position != 2))'", 'http-response-jq ^https:\/\/api\.posters\.meitu\.com\/common\/init\.json \'delpaths([["data","vip"]])\'', 'http-response-jq ^https:\/\/mcsp\.cloudpnr\.com\/api\/miniapp\/popular\/T_MINIAPP$ \'delpaths([["data"]])\'', 'http-response-jq ^https:\/\/saas-ad\.cloudpnr\.com\/huifuad-base-api\/api\/tactics\/ad$ \'delpaths([["data",0]])\'', 'http-response-jq ^https:\/\/saas-ad\.cloudpnr\.com\/huifuad-base-api\/api\/tactics\/ad$ \'delpaths([["data",1]])\'', 'http-response-jq ^https:\/\/saas-ad\.cloudpnr\.com\/huifuad-base-api\/api\/tactics\/ad$ \'delpaths([["data",2]])\'', 'http-response-jq ^https:\/\/rms\.meituan\.com\/api\/v1\/rmsmina\/c\/queryShopPortalInfo\? \'delpaths([["data","popUpWindows"]])\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/wxmobile\/GetProduct4App\? \'del(.respInfo.reserveProductList) | .respInfo.shortcut |= map(select(.name != "充流量" and .name != "领话费券"))\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/wxmobile4app\/GetSecondProduct\? \'del(.respInfo.productList) | .respInfo.shortcut |= map(select(.name != "充流量" and .name != "领话费券"))\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/usernumberinfo\/GetUserInfo\? \'delpaths([["data","request","number","markSeat","servicehallOperList"]])\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/usernumberinfo\/GetUserInfo\? \'delpaths([["data","request","number","servicehallOperList"]])\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/usernumberinfo\/GetUserInfo\? \'delpaths([["data","request","number","markSeat","servicehallFuncList"]])\'', 'http-response-jq ^https:\/\/chong\.qq\.com\/tws\/usernumberinfo\/GetUserInfo\? \'delpaths([["data","request","number","servicehallFuncList"]])\'', 'http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=basicConfig \'if (getpath(["data","JDMessage","socketmonitor"]) | has("isSocketEstablishedAhead")) then (setpath(["data","JDMessage","socketmonitor","isSocketEstablishedAhead"]; 0)) else . end\'', 'http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=basicConfig \'if (getpath(["data","JDMessage","socketmonitor"]) | has("isSocketReport")) then (setpath(["data","JDMessage","socketmonitor","isSocketReport"]; 0)) else . end\'', 'http-response-jq ^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=basicConfig \'if (getpath(["data","JDHttpToolKit","httpdns"]) | has("httpdns")) then (setpath(["data","JDHttpToolKit","httpdns","httpdns"]; 0)) else . end\'', 'http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.vip_ad_promotion\.accessor\.Accessor\/Access \'.trace_id = "" | .map_ads = {} | .ext_info = ""\'', "http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.vip_price_group\.svip_price_logic\.SvipPriceLogic\/GetSvipPrices '.prices = {}'", "http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.svip_proj\.trpc_vip_update\.GetVipUpdateInfos\/GetVipUpdateInfos '.update_infos = {}'", "http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.vipcontent\.vip_area_channel\.VIPAreaChannelRPC\/LevelBenefits '.level_infos = [] | .full_level_infos = [] | .level_benefits = [] | .welfare_benefits = []'", "http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.vipcontent\.vip_area_channel\.VIPAreaChannelRPC\/SKUBenefits '.modules = []'", "http-response-jq ^https?:\/\/vip\.video\.qq\.com\/rpc\/trpc\.vipcontent\.vip_area_channel\.VIPAreaChannelRPC\/VMall '{}'", 'http-response ^https?:\/\/rdelivery\.qq\.com\/v1\/sdkconfig\/get "tab_gray":true "tab_gray":false'], '[Map Local]': ['^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.fliggy\.crm\.screen\.(allresource|predict) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.alibaba\.advertisementservice\.getadv data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.alimama\.etao\.config\.query\/.+?etao_advertise data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.alimusic\.common\.mobileservice\.startinit data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.etao\.noah\.query\/.+tao_splash data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.film\.mtopadvertiseapi\.queryadvertise data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.o2o\.ad\.gateway\.get data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.taobao\.idle\.home\.welcome data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.trip\.activity\.querytmsresources data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/(?:gw|heic)\.alicdn\.com\/imgextra\/i\\d\/\\d*\/?[\\w!]+-\\d-(?:octopus|tps)-(?:1080|1125)-\\d{4}\.(?:jpg|png)_(?:1\\d{3}|9\\d{2})x(?:\\d|1\\d{3}|9\\d{2})q[59]0 data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.taobao\.(volvo\.secondfloor\.getconfig|wireless\.home\.newface\.awesome\.get) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/unrated_order_for_unreceived_tab\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/query_order_list_tabs_element\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/aquarius\/hungary\/global\/homepage\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/order_express_group\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/search_hotquery\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/zaire_biz\/chat\/resource\/get_list_data\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/new_chat_group\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/alexa\/goods\/back_up\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/personal\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/brand-olay\/goods_detail\/bybt_guide\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/engels\/reviews\/require\/append\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/my_order_group\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/likes\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/phantom\/gbdbpdv\/extra\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/manufacturer\/cross\/shortcut\/list\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/dunkirk\/liveactivity\/push\/create\/url\/report\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/growth\/nagato\/app\/index\/gather\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/engels\/wait\/receive\/review\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.pinduoduo\.com\/api\/buffon\/nasus\/recommend\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5-zb\.amap\.com\/ws\/ride\/home\/page\/get_commuting_card\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/shield\/search_business\/process\/orderList\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/shield\/search\/new_hotword\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/card-service-(?:car-end|route-plan) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/shield\/search_poi\/tips_adv\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/oss\.amap\.com\/ws\/banner\/lists\/\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ai\.amap\.com\/v1\/ai_rec\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/aos\/main\/page\/product\/list\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/(?:main-page-assets|main-page-location|ridewalk-end-fc|usr-profile-fc\/homeV2) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/(?:mapapi\/hint_text\/offline_data|message\/notice\/list|shield\/search\/new_hotword) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/shield\/scene\/recommend\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5\.amap\.com\/ws\/valueadded\/weather\/v2\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/sns\.amap\.com\/ws\/msgbox\/pull_mp\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5-zb\.amap\.com\/ws\/boss\/(?:order\/car\/(?:feedback\/get_card_questions|feedback\/viptips|king_toolbox_car_bubble|remark\/satisfactionConf|rights_information)|tips\/onscene_visual_optimization) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m5-zb\.amap\.com\/ws\/boss\/(?:pay\/web\/paySuccess\/info\/request|transportation\/diversion\/resource\/driving) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/res\.xiaojukeji\.com\/resapi\/activity\/mget data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/lion\.didialift\.com\/broker\/\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/slow\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ct\.xiaojukeji\.com\/agent\/v3\/feeds\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/conf\.diditaxi\.com\.cn\/dynamic\/conf data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/poi\.map\.xiaojukeji\.com\/mapapi\/recommend\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlecommerce\.splash\.ads\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.user\.strategy\.list\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.item\.recommend\.list\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.local\.near\.by\.corner\.info\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.item\.buy\.feeds\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.search\.shade\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.playboy\.recommend\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ccsp-egmas\.sf-express\.com\/cx-app-base\/base\/app\/ad\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ucmp\.sf-express\.com\/proxy\/esgcempcore\/memberGoods\/pointMallService\/goodsList$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ucmp(-static)?\.sf-express\.com\/proxy\/ccspBase\/module-config\/(login\/)?query\? data-type=text data="{"version":"2.0","success":true,"obj":[{"positionName":"APP2025","positionChannel":"app","sceneList":[{"urlType":"webview","sceneCode":"ddcb36295d5d2939ba4bbe2e5e02a4d8","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29130,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":0,"sceneName":"寄快递","updateTime":"2026-02-06 18:55:15","url":"{ \\"needLogin\\": true, \\"classify\\": \\"MY_SERVICE\\", \\"params\\": { \\"jumpName\\": \\"快速寄件\\" } }","positionId":"app-index-2025","createTime":"2026-02-06 18:55:15","background":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/15FF24D0AC094758ACD2600331214A1A.png","typeId":"primary","typeLabel":"一级入口","status":1},{"urlType":"webview","sceneCode":"71e3cad43945360ffa6299644d9fbce0","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29132,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":2,"sceneName":"校园一级","updateTime":"2026-02-06 18:55:16","url":"{\\"needLogin\\":true,\\"clientVersionCode\\": \\"1096920\\",\\"params\\":{\\"isEncode\\":true,\\"domain\\":\\"mcs-mimp-web.sf-express.com\\",\\"extendNoSign\\":\\"&source=SFAPP&bizCode=6196@UHB1a1hjd0V1RDR4a3RTRnJhMmJVMTA1SnhreUh6Vk43U0xYMWZ6aWk4Wk1XclA3MXFRT3dhUjZnK29KY2lSZg==\\",\\"isLanguage\\":true,\\"needReqTime\\":\\"1\\",\\"needSign\\":true,\\"source\\":{\\"uri\\":\\"https://mcs-mimp-web.sf-express.com/mcs-mimp/share/app/shareRedirect\\"},\\"mustUserInfo\\":true},\\"pageRoute\\":\\"WedViewPage\\"}","positionId":"app-index-2025","createTime":"2026-02-06 18:55:16","background":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/04560114349E4DCF9F9C82348D5FD5B8.png","typeId":"primary","typeLabel":"一级入口","status":1},{"urlType":"webview","sceneCode":"d3cf8b8a7be155edc8d507b21a491401","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29134,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":4,"sceneName":"寄大件","updateTime":"2026-02-06 18:55:17","url":"{ \\"params\\": { \\"source\\": { \\"uri\\": \\"https://ucmp.sf-express.com/we/cxmodules/large-items-aggregation\\" }, \\"needSign\\": true, \\"isEncode\\": true }, \\"needLogin\\": true, \\"pageRoute\\": \\"WedViewPage\\", \\"clientVersionCode\\": 1095600 }","positionId":"app-index-2025","createTime":"2026-02-06 18:55:17","background":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/A234EFA247C04A6A91DEBD06E91BA24B.png","typeId":"primary","typeLabel":"一级入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/781D64D298F148F7892A7E705D8C2B1D.png","urlType":"webview","sceneCode":"b83fbeb018acfafc5ad8b38362cf684a","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29136,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":6,"sceneName":"同城急送","subjectTagContent":"低至3折","updateTime":"2025-11-10 10:45:03","url":"{ \\"params\\": { \\"title\\": \\"同城急送\\", \\"source\\": { \\"uri\\": \\"https://shopic.sf-express.com/crm/webapp?platform=syapp\\" }, \\"domain\\": \\"shopic.sf-express.com\\", \\"launch\\": { \\"text\\": \\"服务提示：深圳市顺丰同城物流有限公司向您提供相关服务并承担法律责任\\", \\"onlyOne\\": true, \\"delayTime\\": 2, \\"iconUrl\\": \\"https://ucmp-static.sf-express.com/appmsoss/app-ms/manage/f082fcd320254d5aaca06316fff9ef8c.jpeg\\" } }, \\"needLogin\\": true, \\"pageRoute\\": \\"WedViewPage\\" }","subjectContent":"同城急送","positionId":"app-index-2025","createTime":"2025-11-10 10:45:03","typeId":"business","typeLabel":"BU业务入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/52B9DF2E9E6742DFAD64EF4F786CBDE5.png","urlType":"webview","sceneCode":"eabfae966908cdf6947f67bd58618b80","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29137,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":7,"sceneName":"港澳台寄递聚合","updateTime":"2025-11-10 10:45:07","url":"{ \\"params\\": { \\"source\\": { \\"uri\\": \\"https://ucmp.sf-express.com/wxaccess/app/auth/CX_REGION_APP\\" }, \\"needSign\\": true, \\"extendNoSign\\": \\"&reserved=scene%3Dhmt%26source%3Dsfapp\\", \\"isEncode\\": true }, \\"needLogin\\": true, \\"pageRoute\\": \\"WedViewPage\\", \\"clientVersionCode\\": 1092600 }","subjectContent":"港澳台寄递","positionId":"app-index-2025","createTime":"2025-11-10 10:45:07","typeId":"business","typeLabel":"BU业务入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/6392EB5E406C4815AC447454FE22AED6.png","urlType":"webview","sceneCode":"51473b493e2e6fdf6ad5be62a816e34b","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29138,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":8,"sceneName":"国际寄递聚合","updateTime":"2025-11-10 10:45:08","url":"{ \\"params\\": { \\"source\\": { \\"uri\\": \\"https://ucmp.sf-express.com/wxaccess/app/auth/CX_REGION_APP\\" }, \\"needSign\\": true, \\"extendNoSign\\": \\"&reserved=scene%3Dinternational%26source%3Dsfapp\\", \\"isEncode\\": true }, \\"needLogin\\": true, \\"pageRoute\\": \\"WedViewPage\\", \\"clientVersionCode\\": 1092600 }","subjectContent":"国际寄递","positionId":"app-index-2025","createTime":"2025-11-10 10:45:08","typeId":"business","typeLabel":"BU业务入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/FD5BD3BB180F4144BA66DAF9206407DA.png","urlType":"webview","sceneCode":"7a41415450ee35202fb1c9788ea8451f","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29139,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":9,"sceneName":"冷链服务","updateTime":"2025-11-10 10:47:57","url":"{\\n \\"routeName\\":\\"WedViewPage\\",\\n \\"params\\":{\\n  \\"source\\":{\\n   \\"uri\\":\\"https://ucmp.sf-express.com/wxaccess/app/auth/COLD_ENTRY\\"\\n  },\\n  \\"needSign\\":true,\\n  \\"extendNoSign\\":\\"&reserved=source%3Dsfapp\\",\\n  \\"isEncode\\":true\\n },\\n \\"needLogin\\":true\\n}","subjectContent":"冷链服务","positionId":"app-index-2025","createTime":"2025-11-10 10:47:57","typeId":"business","typeLabel":"BU业务入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/905E0C4475AF44FB94AB9D3BDD5E52AD.png","urlType":"webview","sceneCode":"4b7e32005e03a27212dcb65130261768","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29140,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":10,"sceneName":"货运用车","updateTime":"2025-11-26 17:38:32","url":"{\\"needLogin\\":true,\\"params\\":{\\"isEncode\\":true,\\"signOption\\":{\\"header\\":true},\\"source\\":{\\"uri\\":\\"https://ucmp.sf-express.com/wxaccess/weixin/activity/acsp-tc-h5?channelCode=cx_app\\"}},\\"pageRoute\\":\\"WedViewPage\\", \\"clientVersionCode\\": 1098500}","subjectContent":"货运用车","positionId":"app-index-2025","createTime":"2025-11-26 17:38:32","typeId":"business","typeLabel":"BU业务入口","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/A3E53FCA8C43433B8357EA57C29DFDAC.png","urlType":"webview","sceneCode":"0df8bc7fe4dd8da1becaa565ae20a853","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29141,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":11,"sceneName":"扫码寄件","updateTime":"2025-11-10 10:45:04","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"OtherScanner\\", \\"params\\":{} }","subjectContent":"扫码寄件","positionId":"app-index-2025","createTime":"2025-11-10 10:45:04","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/23A69EB0535B44E48AD54306ED04B6DA.png","urlType":"webview","sceneCode":"26d1dd3ac7109ae291897706e01dbbe8","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29142,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":12,"sceneName":"批量寄","updateTime":"2025-11-10 10:45:05","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"PlaceOrder\\", \\"params\\":{ \\"jumpName\\":\\"批量寄\\" } }","subjectContent":"批量寄","positionId":"app-index-2025","createTime":"2025-11-10 10:45:05","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/E344425C8BB244D6964FFFB0B108CF2F.png","urlType":"webview","sceneCode":"da6824bb91638c9c71b33ee461b65751","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29143,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":13,"sceneName":"丰巢寄件","updateTime":"2025-11-10 10:45:06","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"PlaceOrder\\", \\"params\\":{ \\"jumpName\\":\\"丰巢寄件\\" } }","subjectContent":"丰巢寄件","positionId":"app-index-2025","createTime":"2025-11-10 10:45:06","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/E1A0E6FC7EE348BB89668ABB8C11ABA0.png","urlType":"webview","sceneCode":"d8c6e0777988662130261992e8723f92","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29144,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":14,"sceneName":"服务点自寄","updateTime":"2025-11-20 18:13:51","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"PlaceOrder\\", \\"params\\":{ \\"orderStyle\\":1,\\"nServicePoint\\" :true}}","subjectContent":"服务点自寄","positionId":"app-index-2025","createTime":"2025-11-20 18:13:51","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/895DB023B42D4E72A69EB59942441B27.png","graySceneId":"ereturn-stop","urlType":"webview","sceneCode":"b43d71308c69324de5010852b7d5a897","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29145,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":15,"sceneName":"网购退货","updateTime":"2026-02-11 19:24:46","url":"{\\"needLogin\\":true,\\"params\\":{\\"isEncode\\":true,\\"domain\\":\\"mcs-mimp-web.sf-express.com\\",\\"extendNoSign\\":\\"&source=SFAPP&bizCode=6107@Mk5hR09FSGJlUXVxVTNSUUtFRWJ4cEpBUzh2U2pUVlVWNGlYdVFmbEhQOGxlV1dYeGMwTWxXL25Pb0lXLzZqdkkrMFI0WDdSWk44MlZhZDk3dGl3NHNYT1hDV1NOS1Z0V2YwcDZLb2c0WGR5Y0pnNUs3bGtibDA1RWdsTkFmbCs=\\",\\"isLanguage\\":true,\\"needReqTime\\":\\"1\\",\\"needSign\\":true,\\"source\\":{\\"uri\\":\\"https://mcs-mimp-web.sf-express.com/mcs-mimp/share/app/shareRedirect\\"},\\"mustUserInfo\\":true},\\"pageRoute\\":\\"WedViewPage\\"}","subjectContent":"网购退货","positionId":"app-index-2025","createTime":"2026-02-11 19:24:46","typeId":"featuredShipping","typeLabel":"特色寄","status":0},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/B6CD5E4A8A034850A85A1ACD08E85321.png","urlType":"webview","sceneCode":"b5c548c150ca439568161a24dc212ade","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29147,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":17,"sceneName":"寄快递二级","updateTime":"2025-11-10 11:03:34","url":"{ \\"needLogin\\":true,\\"clientVersionCode\\": \\"1096920\\", \\"classify\\":\\"MY_SERVICE\\", \\"pageRoute\\":\\"PlaceOrder\\", \\"params\\":{ \\"orderStyle\\":0 } }","subjectContent":"寄快递","positionId":"app-index-2025","createTime":"2025-11-10 11:03:34","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/1C97E1AD956E4BA096E167170A412274.png","graySceneId":"handling-documents","urlType":"webview","sceneCode":"3df254ebeee83568c56308bff1f7e86f","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29148,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":18,"sceneName":"跑腿服务","subjectTagContent":"帮我拿","updateTime":"2025-11-11 15:46:58","url":"{ \\"needLogin\\":true, \\"classify\\":\\"MY_SERVICE\\", \\"pageRoute\\":\\"RunErrands\\", \\"params\\":{ \\"title\\":\\"跑腿服务\\" } }","subjectContent":"跑腿服务","positionId":"app-index-2025","createTime":"2025-11-11 15:46:58","typeId":"featuredShipping","typeLabel":"特色寄","status":0},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/1071250D3EB947C0AFFFFD9514A01F4B.png","urlType":"webview","sceneCode":"5eaa2c330b1fc1a5ed7dab99c6617620","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29149,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":19,"sceneName":"礼物寄递","subjectTagContent":"送心意","updateTime":"2025-11-10 11:01:32","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"PlaceOrder\\", \\"clientVersionCode\\": \\"1094200\\", \\"params\\":{ \\"title\\": \\"\\", \\"jumpName\\":\\"无忧送礼\\" } }","subjectContent":"礼品寄","positionId":"app-index-2025","createTime":"2025-11-10 11:01:32","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/78D77A27A5D149D6B5A514C104DE1112.png","urlType":"webview","sceneCode":"3b2705c751c4e259cab3ddcafdc91302","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29150,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":20,"sceneName":"雪具寄","updateTime":"2025-11-10 10:47:56","url":"{ \\"needLogin\\": true, \\"pageRoute\\": \\"PlaceOrder\\", \\"clientVersionCode\\":1096000,\\"params\\":{ \\"title\\": \\"雪具寄\\", \\"orderStyle\\" : 0, \\"pickupEntranceCode\\": \\"XUEJUJIAPP\\", \\"tabIndex\\": { \\"first\\": -1, \\"second\\": -1 } } }","subjectContent":"雪具寄","positionId":"app-index-2025","createTime":"2025-11-10 10:47:56","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/3A47AF90F705440DA5250D6FCDEB1798.png","urlType":"webview","sceneCode":"3e4fc16a26b75a72a68009c93eef6457","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29151,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":21,"sceneName":"行李寄存","subjectTagContent":"行李管家","updateTime":"2025-11-10 10:47:55","url":"{\\"needLogin\\":true,\\"params\\":{\\"isEncode\\":true,\\"domain\\":\\"ucmp.sf-express.com\\",\\"extendNoSign\\":\\"&source=SFAPP&bizCode=6115@eHg3d1NZT1pPZU9SclhnYkhMUG9rNWRKK2FlZ1l5cklwNXUrbHVnbFYrTFVRRkVoZGRyRTltbjRCeDN6S1dwSQ==\\",\\"isLanguage\\":true,\\"needReqTime\\":\\"1\\",\\"needSign\\":true,\\"source\\":{\\"uri\\":\\"https://ucmp.sf-express.com/wxaccess/app/auth/cultural-tourism-agg\\"},\\"mustUserInfo\\":true},\\"pageRoute\\":\\"WedViewPage\\"}","subjectContent":"轻松行","positionId":"app-index-2025","createTime":"2025-11-10 10:47:55","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/7842459BBA804A3DB3408EB00007AA7C.png","urlType":"webview","sceneCode":"94c646cdbc3e11682dc1fe5232119702","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29152,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":22,"sceneName":"校园专区","updateTime":"2025-12-15 20:46:41","url":"{\\"needLogin\\":true,\\"params\\":{\\"isEncode\\":true,\\"domain\\":\\"mcs-mimp-web.sf-express.com\\",\\"extendNoSign\\":\\"&source=SFAPP&bizCode=%7B%22path%22%3A%22%2Forigin%2Fa%2Fmimp%2Dmember%2Dright%2FcampusZone%22%2C%22linkCode%22%3A%22SFAC20250321142854983%22%2C%22supportShare%22%3A%22YES%22%2C%22from%22%3A%22campuscxapp250321%22%7D\\",\\"isLanguage\\":true,\\"needReqTime\\":\\"1\\",\\"needSign\\":true,\\"source\\":{\\"uri\\":\\"https://mcs-mimp-web.sf-express.com/mcs-mimp/share/app/activityRedirect\\"},\\"mustUserInfo\\":true},\\"pageRoute\\":\\"WedViewPage\\",\\"clientVersionCode\\": \\"1097520\\"}","subjectContent":"校园专享","positionId":"app-index-2025","createTime":"2025-12-15 20:46:41","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/00A17C284C654B17982A619CD6BC6E8C.png","urlType":"webview","sceneCode":"4dfb74ad847240da74ef779a71983e23","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29153,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":23,"sceneName":"代收货款","updateTime":"2025-11-10 11:03:29","url":"{\\n    \\"params\\": {\\n        \\"title\\": \\"代收货款\\"\\n    },\\n    \\"needLogin\\": true,\\n    \\"pageRoute\\": \\"WedViewPage\\",\\n    \\"appId\\": \\"202112031150033323\\",\\n    \\"isFromShare\\": true\\n}","subjectContent":"代收货款","positionId":"app-index-2025","createTime":"2025-11-10 11:03:29","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/2E5BA6994EB748A0B54ABC4E77BC8404.png","urlType":"webview","sceneCode":"61a4cc135ec404643b365081dd07a47b","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29154,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":24,"sceneName":"生鲜寄","updateTime":"2025-11-10 10:47:54","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"PlaceOrder\\", \\"params\\":{ \\"jumpName\\":\\"生鲜\\" }, \\"clientVersionCode\\":\\"1093300\\"}","subjectContent":"生鲜寄","positionId":"app-index-2025","createTime":"2025-11-10 10:47:54","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/EDC51E372833483DA66B148F0CC38E1B.png","graySceneId":"campus_new_combine","urlType":"webview","sceneCode":"b95064ca6295426c4417a37ac1d867e4","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29155,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":25,"sceneName":"新校园专区","updateTime":"2025-11-10 14:26:45","url":"{\\"needLogin\\":true,\\"params\\":{\\"isEncode\\":true,\\"domain\\":\\"mcs-mimp-web.sf-express.com\\",\\"extendNoSign\\":\\"&source=SFAPP&bizCode=%7B%22path%22%3A%22%2Forigin%2Fa%2Fmimp%2Dmember%2Dright%2FcampusZone%22%2C%22linkCode%22%3A%22SFAC20250321142854983%22%2C%22supportShare%22%3A%22YES%22%2C%22from%22%3A%22campuscxapp250321%22%7D\\",\\"isLanguage\\":true,\\"needReqTime\\":\\"1\\",\\"needSign\\":true,\\"source\\":{\\"uri\\":\\"https://mcs-mimp-web.sf-express.com/mcs-mimp/share/app/activityRedirect\\"},\\"mustUserInfo\\":true},\\"pageRoute\\":\\"WedViewPage\\",\\"clientVersionCode\\": \\"1097520\\"}","subjectContent":"校园专享","positionId":"app-index-2025","createTime":"2025-11-10 14:26:45","typeId":"featuredShipping","typeLabel":"特色寄","status":0},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/898C16DD4D044C4AAAC8D6747E46176B.png","urlType":"webview","sceneCode":"18d0097382b3a34785905db39f7e0fbb","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29156,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":26,"sceneName":"顺丰集运","updateTime":"2025-11-10 11:03:30","url":"{\\n    \\"params\\":{\\n        \\"title\\":\\"顺丰集运\\"\\n    },\\n    \\"needLogin\\":true,\\n    \\"pageRoute\\":\\"WedViewPage\\",\\n    \\"appId\\":\\"202112201117443948\\",\\n\\"isFromShare\\":true\\n}","subjectContent":"顺丰集运","positionId":"app-index-2025","createTime":"2025-11-10 11:03:30","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/DF2501714CE24B7888FA3B3B4F3DCBDB.png","urlType":"webview","sceneCode":"357d56bec5fecc0d7aa91c6ed950155a","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29157,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":27,"sceneName":"微友寄","updateTime":"2025-11-10 11:03:31","url":"{\\n\\"params\\": {\\n\\"appInfo\\": {\\n\\"appId\\": \\"__UNI__4148A0B\\",\\n\\"redirectPath\\": \\"\\",\\n\\"version\\": {\\n\\"name\\": \\"1.8.6\\",\\n\\"code\\": \\"186\\"\\n},\\n\\"zipUrl\\": \\"https://ccsp-egmas-static.sf-express.com/sfoss/download/WeFriendMail/CCMAS/微友寄-186.zip\\"\\n},\\n\\"needSign\\": true,\\n\\"mustUserInfo\\": true,\\n\\"isEncode\\": true,\\n\\"extendSign\\": \\"\\",\\n\\"extendNoSign\\": \\"\\"\\n},\\n\\"needLogin\\": true,\\n\\"pageRoute\\": \\"UniAppStartController\\",\\n\\"clientVersionCode\\": \\"1093000\\"\\n}","subjectContent":"微友寄","positionId":"app-index-2025","createTime":"2025-11-10 11:03:31","typeId":"featuredShipping","typeLabel":"特色寄","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/4D055100B7D249FD8BE46667B409ED7D.png","urlType":"webview","sceneCode":"aa5344ca1a2e17ac68a867d47b5eca4c","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":29159,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":29,"sceneName":"球包寄","updateTime":"2026-01-21 18:52:18","url":"{ \\"needLogin\\":true, \\"pageRoute\\":\\"GolfPreOrderPage\\", \\"clientVersionCode\\":1098700,\\"params\\":{ \\"title\\":\\"球包寄\\"}}","subjectContent":"球包寄","positionId":"app-index-2025","createTime":"2026-01-21 18:52:18","typeId":"featuredShipping","typeLabel":"特色寄","status":1}],"id":"app-index-2025"},{"positionName":"跑腿服务聚合页-APP","positionChannel":"app","sceneList":[{"buttonName":"去使用","icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/C463C2F7093A4D1092843F7A1E187E20.png","graySceneId":"handling-documents","urlType":"webview","subSubjectContent":"香港证件代领，专业又安全","sceneCode":"3dc41995434864d883d6627607cf0260","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":28090,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":0,"sceneName":"代领证件","updateTime":"2025-11-28 18:47:05","url":"{\\n \\"params\\": {\\n  \\"source\\": {\\n   \\"uri\\": \\"https://ucmp.sf-express.com/wechat-act/weixin/activity/ibu-cios-h5-scan?originCode=HK_DBZJ\\"\\n  },\\n\\"signOption\\": {\\n        \\"header\\": true\\n      },\\n  \\"isEncode\\": true\\n },\\n \\"needLogin\\": true,\\n \\"pageRoute\\": \\"WedViewPage\\"\\n}","subjectContent":"代领证件","positionId":"run-errands-app","createTime":"2025-11-28 18:47:05","status":0},{"buttonName":"去使用","icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/9EADDED6E6EA4FDCAF3AA138CBDA52D6.png","urlType":"webview","subSubjectContent":"附近物品代取代送","sceneCode":"3af8615506597215e3051ddb9704604f","extendField1":"{\\"boundApp\\":\\"Android,iOS\\"}","id":28091,"extendFieldOneDTO":{"boundApp":"Android,iOS"},"seq":1,"sceneName":"帮我拿","updateTime":"2025-12-18 16:29:14","url":"{\\n \\"params\\": {\\n  \\"source\\": {\\n   \\"uri\\": \\"https://ucmp.sf-express.com/wxaccess/weixin/auth2?state=CARRY-H5&source=APP\\"\\n  },\\n\\"signOption\\": {\\n        \\"header\\": true\\n      },\\n  \\"isEncode\\": true\\n },\\n \\"needLogin\\": true,\\n \\"pageRoute\\": \\"WedViewPage\\"\\n}","subjectContent":"帮我拿","positionId":"run-errands-app","createTime":"2025-12-18 16:29:14","status":1}],"id":"run-errands-app"},{"positionName":"文旅专区聚合页-APP","positionChannel":"app","sceneList":[{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/9FD5B3B79E494E54A5440CE858DB6764.png","urlType":"webview","subSubjectContent":"一键下单，上门取送","sceneCode":"7c53ff994fecf766d5122ae78a43bba3","id":28809,"authType":1,"seq":0,"sceneName":"行李寄递","updateTime":"2026-02-09 09:39:55","subjectContent":"行李寄递","positionId":"travel_aggregation_page-app","createTime":"2026-02-09 09:39:55","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/49FB62B6CFAE46BA8054E07C784C077E.png","urlType":"webview","subSubjectContent":"随存随取，安全省心","sceneCode":"ff1ad1f975a57617c6347a843f7f464c","id":28810,"authType":1,"seq":1,"sceneName":"行李寄存","updateTime":"2025-12-18 11:30:10","url":"https://ucmp.sf-express.com/wxaccess/weixin/auth2?state=cx_luggage_storage","subjectContent":"行李寄存","positionId":"travel_aggregation_page-app","createTime":"2025-12-18 11:30:10","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/2DD4F459D6274638B894FC7CD07AF6EF.png","urlType":"webview","subSubjectContent":"专业加固，整装待发","sceneCode":"bcdb757976b8b9c57f008c3c9a65575c","id":28811,"authType":1,"seq":2,"sceneName":"行李打包","updateTime":"2025-12-18 11:30:44","url":"https://ucmp.sf-express.com/wxaccess/weixin/auth2?state=ustorage-pack-h5","subjectContent":"行李打包","positionId":"travel_aggregation_page-app","createTime":"2025-12-18 11:30:44","status":1},{"icon":"https://ucmp-static.sf-express.com/sfoss/ad-act/infoflow/AE31889D9E4B4954B8CF98B31FD6FA2C.png","urlType":"webview","subSubjectContent":"直送机场/酒店","sceneCode":"39e72b24e9a6f8b3dea76f374c4ce232","id":28812,"authType":1,"seq":3,"sceneName":"行李托运","updateTime":"2025-12-18 11:31:58","url":"https://ucmp.sf-express.com/wxaccess/weixin/auth2?state=ustorage-consign-h5","subjectContent":"行李托运","positionId":"travel_aggregation_page-app","createTime":"2025-12-18 11:31:58","status":1}],"id":"travel_aggregation_page-app"}]}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webapi\.qmai\.cn\/web\/catering\/advertising\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/images\.qmai\.cn\/s214925\/2023 data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/api\/v2\/clientPage\/modulesAggregated\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/api\/v2\/clientPage\/getHomeLiveInfo$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/dsp\.fcbox\.com\/adSearch\/ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webchatapp\.fcbox\.com\/post\/suggestion\/query$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/marketingEntrance\/v2\/infoWithItems$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/marketingEntrance\/info$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/res\.pizzahut\.com\.cn\/CRM data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.mcd\.cn\/bff\/portal\/home\/hotActivity data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/3pp\.starbucks\.com\.cn\/wxmem\/popup data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/3pp\.starbucks\.com\.cn\/wxmem\/index\/banner data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/3pp\.starbucks\.com\.cn\/wxmem\/index\/global data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wechat-api\.i-xiaoma\.com\.cn\/app\/v1\/bus\/wechat\/content data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/apiproxy\.zuche\.com\/resource\/carrctapi\/home\/marketing data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/apiproxy\.zuche\.com\/resource\/carrctapi\/home\/page\/advertising data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/miniprogram\.ishansong\.com\/cms\/faq\/query data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ads\.ishansong\.com\/advert data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/minicap\.caocaokeji\.cn\/advert-bss\/pullAdvert data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/r2\.gzyct\.com\/qrcode\/advert data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/applets\.jtexpress\.com\.cn data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.hellobike\.com\/api\?adx data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.kuaidihelp\.com\/g_order_core\/v2\/mina\/User\/getBannerList data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wxproj\.seeyouyima\.com\/data\/today_tips data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/suyun-guest\.daojia\.com\/api\/kuaigou\/banjia\/review data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ne\.gdsz\.sinopec\.com\/gateway\/api\/omp\/mt\/appAdvertising data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/qapi\.huolala\.cn\/ads data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/qapi\.huolala\.cn\/home_new_user data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/qapi\.huolala\.cn\/get_service_list data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/appuser-static\.huolala\.cn\/imgs data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/apis\.alenable\.com\/mall\/v1\/api\/mall\/skin\/user\/get data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/apis\.alenable\.com\/ycx\/v1\/api\/adPut data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/dock\.tenchii\.com\/DockCard\/api\/mini\/card\/list data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/customer-app\.sto\.cn\/api\/app\/banner\/banner data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/sto-customer-app\.oss-cn-shanghai\.aliyuncs\.com\/images data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/supplier-api\.imdada\.cn\/fe\/public\/ad\/spot\?forwardServiceName=growth-activity data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mobile-api\.imlaidian\.com\/api\/args data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wxs-weixin\.sd\.zhumanggroup\.com\/api\/v2\/ad data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/s\.jiediankeji\.com\/adv data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/smarket\.dian\.so data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/file\.dian\.so\/c\/leto data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.songguo7\.com\/(\\w{3})?mp\/v2\/misc\/(toast|user_operate_info|unlock_without_order|unlock_operate_info) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/tm-api\.pin-dao\.cn\/home\/api\/index\/activeConfig\/v2 data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/tm-api\.pin-dao\.cn\/home\/api\/resource\/config\/homeBannerNodes data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api-fouth-mem\.huazhu\.com\/api\/rights\/bannerList data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wxapp\.bestwehotel\.com\/gw3\/app-mini\/trip-hotel-banner\/activity\/getActivityInfo data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.bthhotels\.com\/miniapp\/weixin\/v1\/home\/index_banner data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/app\.homeinns\.com\/api\/v6\/indexs data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/app\.homeinns\.com\/api\/v5\/local data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/app\.homeinns\.com\/api\/v5\/index data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mxsa\.mxbc\.net\/api\/v1\/adinfo\/adplace\/query data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/htwkop\.xiaojukeji\.com\/gateway\?api=cms\.htw\.delivery data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/htwkop\.xiaojukeji\.com\/gateway\?api=hm\.fa\.combineHomepageInfo data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/htwkop\.xiaojukeji\.com\/gateway\?api=hm\.fa\.mallRecommend data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/lawsonapi\.yorentown\.com\/area\/sh-lawson\/app\/v1\/mina\/systemSetting data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/plt\.yorentown\.com\/pltapp\/v1\/banner data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/member\.lxjchina\.com\.cn\/mini-server\/home\/page\/banner data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/cbd-gateway-service-applets\.hualala\.com\/arch\/api\/banner\/QueryBannerImgList data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/alittle-tea\.oss-cn-shanghai\.aliyuncs\.com\/images\/platform\/alittle data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.prod\.dj\.mstand\.cn\/scrm\/app\/mdm\/index\/listAdv\?types data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/gw-passenger-wap\.01zhuanche\.com\/gw-passenger-wap\/zhuanche-passenger-token\/commonSkipToken\/common\/getAdList data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/www\.deppon\.com\/gwapi\/memberService\/eco\/member\/grade\/commonInterface data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/passengerapi\.saicmobility\.com\/(ad\/requestAd|pay\/v1\/queryOpenedCouponPackages) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/passenger\.t3go\.cn\/passenger-activity-api\/notoken\/api\/v1\/resource\/getSource data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m\.ctrip\.com\/restapi\/soa2\/13916\/tripAds data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/m\.ctrip\.com\/restapi\/soa2\/12673\/queryWeChatHotEvent data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ad\.maoyan\.com\/api\/position\/detail data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/api\/mobile\/(hotMatchList|eSportsIps) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/vod-movie\.maoyan\.com\/vod\/video\/onlineMovies\.json data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/movie\/wonderShow data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/performances\/calendar\/0 data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/performances\/rob\/main data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/celebrityBasicList\/query data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/recommend\/performances data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.maoyan\.com\/sns\/common\/feed\/channel\/v2\/list\.json data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.maoyan\.com\/maoyansh\/myshow\/ajax\/ad\/detail data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mkt-gateway\.tuhu\.cn\/mkt-scene-marketing-service\/api\/scene\/queryScheme data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.hengdianfilm\.com\/\/cinema\/queryAvailableBannerInfo\/2\?cid= data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.hengdianfilm\.com\/\/cinema\/queryAvailableBannerInfo\/4\?cid= data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/tbgapplet\.carlsberg\.asia\/tuborg\/banner\/(loading|index) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ucmp\.sf-express\.com\/proxy\/operation-platform\/info-flow-adver\/query data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/ucmp\.sf-express\.com\/proxy\/esgcempcore\/memberGoods\/pointMallService\/goodsList data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/as\.xiaojukeji\.com\/ep\/as\/conf\?ns=daijia-front&name= data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/daijia\.kuaidadi\.com\/gateway\?api=prado\.cms\.delivery\.batch&apiVe data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mobile\.12306\.cn\/wxxcx\/openplatform-inner\/miniprogram\/wifiapps\/appFrontEnd\/v2\/lounge\/open-smooth-common\/qrCode\/getAdvInfo$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mobile\.12306\.cn\/wxxcx\/openplatform-inner\/miniprogram\/wifiapps\/tourism\/tourismBase\/api\/scenic\/getThemeProduct? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/mobile\.12306\.cn\/wxxcx\/openplatform-inner\/miniprogram\/wifiapps\/appFrontEnd\/v2\/lounge\/open-smooth-common\/carService\/getCivilzedSlogan data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.online-cmcc\.cn\/contactpoint\/customer\/api\/list\? data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/wx\.10086\.cn\/qwhdhub\/activity\/info data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=(searchBoxWord|stationPullService|uniformRecommend[06]) data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https?:\/\/(?:client\.app\.coc|app)\.10086\.cn\/biz-orange\/(?:DN|DA)\/(?:explorePage\/.*|emotionMarket)(?:\?.*)?$ data-type=text data="" status-code=200 header="Content-Type:application/json"', '^https?:\/\/client\.app\.coc\.10086\.cn\/biz-orange\/(?:DN\/(?:dropsAdver.*|homepagePopup\/getSortInfo|homePage\/getPopupInfo|detainment\/.*)|DH\/(?:detainment\/.*|facePopup\/.*|livePopup\/.*)|DA\/liveSuspension\/getPageCode)(?:\?.*)?$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"', '^https?:\/\/app\.jf\.10086\.cn\/cmcc-h5-shop\/cms\/(?:advertisePosition|advertisePage|globalIcon)(?:\?.*)?$ data-type=text data="{}" status-code=200 header="Content-Type:application/json"'], '[Script]': ['淘宝-移除淘宝开屏广告 = type=http-response, pattern=^https:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.taobao\.(cloudvideo\.video\.query|wireless\.home\.splash\.awesome\.get), script-path=https://kelee.one/Resource/JavaScript/Taobao/Taobao_remove_ads.js, requires-body=true', '淘宝-移除淘宝开屏广告2 = type=http-response, pattern=^https:\/\/poplayer\.template\.alibaba\.com\/\\w+\.json, script-path=https://kelee.one/Resource/JavaScript/Taobao/Taobao_remove_ads.js, requires-body=true', '高德地图-移除路线规划推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/aos\/perception\/publicTravel\/beforeNavi\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除路线规划、导航结束页推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/bus\/plan\/integrate\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除导航详情页底部酒店、处理附近页 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/c3frontend\/(?:af-(?:hotel|launch)\/page\/main|af-nearby\/nearby), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除路线规划推广2 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/perception\/drive\/(?:routeInfo|routePlan), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除搜索栏推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/shield\/search_bff\/hotword\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除搜索详情页推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/shield\/search_poi\/(?:mps|search\/sp|sug|tips_operation_location), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除首页推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/(?:card-service-plan-home|main-page), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除首页推广2 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/shield\/frogserver\/aocs\/updatable\/1\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除我的页面推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/shield\/dsp\/profile\/index\/nodefaasv3\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除附近页推广 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/shield\/search\/nearbyrec_smart\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除开屏广告 = type=http-response, pattern=^https:\/\/m5\.amap\.com\/ws\/valueadded\/alimama\/splash_screen\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除打车页推广卡片、弹窗 = type=http-response, pattern=^https:\/\/m5-zb\.amap\.com\/ws\/boss\/(?:car\/order\/content_info|order_web\/friendly_information), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除打车页红点角标、天气图标 = type=http-response, pattern=^https:\/\/m5-zb\.amap\.com\/ws\/promotion-web\/resource(\/home)?\?, script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '高德地图-移除导航详情页推广 = type=http-response, pattern=^https:\/\/(?:info|m5)\.amap\.com\/ws\/shield\/search\/(?:common\/coupon\/info|poi\/detail), script-path=https://kelee.one/Resource/JavaScript/Amap/Amap_remove_ads.js, requires-body=true', '微信小程序-企迈点单系统去广告 = type=http-response, pattern=^https:\/\/webapi\.qmai\.cn\/web\/catering\/design\/homePage-Config, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/kff/kff.js, requires-body=true', '微信小程序-EMS中国邮政物流速递去广告 = type=http-response, pattern=^https:\/\/ump\.ems\.com\.cn\/new-generation-extend\/redis\/pageInfoByChannel, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/ems/ems.js, requires-body=true', '微信小程序-小兔充充去广告 = type=http-response, pattern=^https:\/\/mapi\.xiaotucc\.com\/(mall\/main|main_page\/index\/getActivity), script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/xiaotucc/xiaotucc.js, requires-body=true', '微信小程序-全家微会员去广告 = type=http-response, pattern=^https:\/\/minifm\.maxxipoint\.com\/banner\/list, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/FamilyMart/FamilyMart.js, requires-body=true', '微信小程序-罗森点点去广告 = type=http-response, pattern=^https:\/\/lawsonapi\.yorentown\.com\/area\/sh-lawson\/app\/v1\/home, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/lawson/lawson.js, requires-body=true', '微信小程序-茶颜悦色去广告 = type=http-response, pattern=^https:\/\/miniapp\.sexytea2013\.com\/cms\/slot\/queryByCodes\?codes=INDEX_TOP_BANNER, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/chayanyuese/chayanyuese_remove_ads.js, requires-body=true', '微信小程序-COCO点单去广告 = type=http-response, pattern=^https:\/\/coco-com\.e\.verystar\.net\/v1\/home\/info, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/coco/coco.js, requires-body=true', '微信小程序-滴滴青桔去广告 = type=http-response, pattern=^https:\/\/htwkop\.xiaojukeji\.com\/gateway\?api=hm\.fa\.homeConfig, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/qingju/qingju.js, requires-body=true', '微信小程序-一点点+去广告 = type=http-response, pattern=^https:\/\/cappapi\.alittle-tea\.com\/open\?method=catering\.set\.ad, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/alittle-tea/alittle-tea.js, requires-body=true', '微信小程序-M Stand去广告 = type=http-response, pattern=^https:\/\/api\.prod\.dj\.mstand\.cn\/scrm\/mini\/app\/index\/info, script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/M_Stand/M_Stand.js, requires-body=true', '微信小程序-T3出行去广告 = type=http-response, pattern=^https:\/\/passenger\.t3go\.cn\/(solution\\-|common\\-)?(passenger\\-)?(activity\\-|app\\-)?api\/notoken\/(trip\/)?api\/(home\/|common\/)?(v[1-3]\/)?(ad\/getNegativescreen|solution\/passenger\/open\/getHomeMenu|leftmenu|getHomeInfoGlobal), script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/T3/T3.js, requires-body=true', '微信小程序-古茗去广告 = type=http-response, pattern=^https:\/\/newton\.gumingnc\.com\/newton-buyer\/newton\/buyer\/(ump|touch|external\/front), script-path=https://kelee.one/Resource/JavaScript/WexinMiniPrograms/ming/ming.js, requires-body=true', '京东-移除京东广告 = type=http-response, pattern=^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=(deliverLayer|getTabHomeInfo|myOrderInfo|orderTrackBusiness|personinfoBusiness|start|welcomeHome), script-path=https://kelee.one/Resource/JavaScript/JD/JD_remove_ads.js, requires-body=true', '移动-页面与轮播净化 = type=http-response,pattern=^https:\/\/(?:client\.app\.coc\.10086\.cn\/biz-orange\/(?:DN\/(?:homePage\/getTopAreaList|myPageNew\/getMyPageNew|multipleInterfaces\/aggregationData|init\/(?:getNavigation|startInit)|searchWord\/getSearchWordInfo|titleBar\/getIcon)|DH\/toast\/august\/getToast|DA\/baseServiceFunction\/getAdverList)|h\.app\.coc\.10086\.cn\/biz-orange\/(?:DA\/baseServiceFunction\/getAdverList|DH\/MyPage\/getFamilyCube))(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-底栏净化 = type=http-response,pattern=^https:\/\/client\.app\.coc\.10086\.cn\/biz-orange\/DN\/bottomNavigationService\/getNavigationInfo(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-消息与卡券横幅净化 = type=http-response,pattern=^https:\/\/h\.app\.coc\.10086\.cn\/biz-orange\/DH\/(?:message_query\/message\/query\/list|myCardVoucher\/getBannerList)(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-横幅看板净化 = type=http-response,pattern=^https:\/\/app\.10086\.cn\/biz-orange\/DA\/commonBoard\/getCommonBoard(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-我的钱包与充话费净化 = type=http-response,pattern=^https:\/\/app\.jf\.10086\.cn\/cmcc-h5-shop\/(?:cms\/(?:contents|yourFavorite)|hePay\/all)(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-发现页视频与文章净化 = type=http-response,pattern=^https?:\/\/display-sc\.miguvideo\.com\/display\/v3\/static(?:\/.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '移动-智能专区与爱家画布净化 = type=http-response,pattern=^https:\/\/res\.coc\.10086\.cn\/res\/cdn\/coc1\/fixedPath\/production\.rightsmarket-h5-canvas\.online\.layout\..*\.json(?:\?.*)?$,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/main/scripts/cmcc/remove_ads.js?v=978fc34a,argument="HideCarousel=true&HomeBasicClean=true&ServicePageClean=true&WalletClean=true&DiscoverClean=true&SmartPageClean=true&AggregationAdClean=true&HideTopFamily=false&HideTopAge=false&HideTopPhone=false&HideTopNearby=false&HideTopAI=false&HideTopEnterprise=false&HideMyHeaderEntry=false&HideMyCheckIn=false&HideMyServices=false&HideMyFamilyCube=false&HideMyDevicesCube=false&HideMyMiniProgram=false&HideMyDigitalHuman=false&HideMySelections=false&HideMyGroup=false&HideMyRingtone=false&HideMyCloudDrive=false&HideMyToolbox=false&HideMyLifeServices=false&HideMySpecialServices=false&HideMyVideo=false&HideMyExclusiveServices=false&HideMyNewCall=false&HideBottomVideo=false",requires-body=1,timeout=10', '腾讯视频-请求拦截 = type=http-request,pattern=^https?:\/\/(?:i|pre)\.video\.qq\.com\/(?:\?.*)?$,requires-body=1,binary-body-mode=1,max-size=0,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/refs/heads/main/scripts/tools/txvideo/tencent_video_ad_clean.js', '腾讯视频-tRPC净化 = type=http-response,pattern=^https?:\/\/(?:i|pre)\.video\.qq\.com\/(?:\?.*)?$,requires-body=1,binary-body-mode=1,max-size=0,argument="HideShortDrama=true&HideGoods=true",script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/refs/heads/main/scripts/tools/txvideo/tencent_video_ad_clean.js', '腾讯视频-JCE净化 = type=http-response,pattern=^https?:\/\/iacc\.qq\.com\/(?:\?.*)?$,requires-body=1,binary-body-mode=1,max-size=0,script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/refs/heads/main/scripts/tools/txvideo/tencent_video_ad_clean.js', '腾讯视频-AB配置 = type=http-response,pattern=^https?:\/\/(?:config|tconfig)\.ab\.qq\.com\/tab\/GetTab(?:RemoteConfig|Toggle)(?:\?|$),requires-body=1,binary-body-mode=1,max-size=0,argument="HideShortDrama=true&HideGoods=true",script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/refs/heads/main/scripts/tools/txvideo/tencent_video_ad_clean.js', '腾讯视频-播放器配置 = type=http-response,pattern=^https?:\/\/tab\.video\.qq\.com\/tab\/GetTabRemoteConfig(?:\?|$),requires-body=1,binary-body-mode=1,max-size=0,argument="HideShortDrama=true&HideGoods=true",script-path=https://raw.githubusercontent.com/TomCatXue/MyCookieCenter/refs/heads/main/scripts/tools/txvideo/tencent_video_ad_clean.js'], '[MITM]': ['hostname = %APPEND% video-dsp.pddpic.com, t-dsp.pinduoduo.com, images.pinduoduo.com, acs.m.taobao.com, heic.alicdn.com, guide-acs.m.taobao.com, poplayer.template.alibaba.com, api.pinduoduo.com, *.amap.com, as.xiaojukeji.com, common.diditaxi.com.cn, conf.diditaxi.com.cn, lion.didialift.com, api.udache.com, ct.xiaojukeji.com, res.xiaojukeji.com, 112.53.55.225, 139.199.240.84, 113.46.225.*, 162.14.157.*, 123.207.209.*, 120.241.142.*, 120.241.143.*, 116.85.*, acs.m.goofish.com, g-acs.m.goofish.com, ccsp-egmas.sf-express.com, ucmp.sf-express.com, ucmp-static.sf-express.com, api.posters.meitu.com, 3pp.starbucks.com.cn, aag.enmonster.com, activity.yonghuivip.com, ad.maoyan.com, ad.xiaotucc.com, ads.ishansong.com, alittle-tea.oss-cn-shanghai.aliyuncs.com, api-fouth-mem.huazhu.com, api-marketing.zhinengxiyifang.cn, api.hellobike.com, api.hengdianfilm.com, api.hongyibo.com.cn, api.kuaidihelp.com, api.maoyan.com, api.mcd.cn, api.prod.dj.mstand.cn, api.songguo7.com, api.yonghuivip.com, apiproxy.zuche.com, apis.alenable.com, app.95504.net, app.homeinns.com, applets.jtexpress.com.cn, appuser-static.huolala.cn, capis*.didapinche.com, cappapi.alittle-tea.com, cbd-gateway-service-applets.hualala.com, ccmsupport-sz.tenpay.com, coco-com.e.verystar.net, creditcardapp.bankcomm.com, customer-app.sto.cn, daijia.kuaidadi.com, dock.tenchii.com, dsp.fcbox.com, file.dian.so, flow.dmall.com, fscdn.zto.com, gw-passenger-wap.01zhuanche.com, hdgateway.zto.com, htwkop.xiaojukeji.com, images.qmai.cn, lawsonapi.yorentown.com, m.ctrip.com, mapi.xiaotucc.com, mbmodule-openapi.paas.cmbchina.com, member.lxjchina.com.cn, miniapp.sexytea2013.com, minicap.caocaokeji.cn, minifm.maxxipoint.com, minipro.95504.net, miniprogram.ishansong.com, mkt-gateway.tuhu.cn, mobile-api.imlaidian.com, mxsa.mxbc.net, newton.gumingnc.com, passenger.t3go.cn, passengerapi.saicmobility.com, plt.yorentown.com, qapi.huolala.cn, r2.gzyct.com, res.hongyibo.com.cn, res.pizzahut.com.cn, s.jiediankeji.com, saas-ad.cloudpnr.com, sauron-report.yonghuivip.com, smarket.dian.so, sto-customer-app.oss-cn-shanghai.aliyuncs.com, supplier-api.imdada.cn, suyun-guest.daojia.com, tbgapplet.carlsberg.asia, tm-api.pin-dao.cn, ump.ems.com.cn, vod-movie.maoyan.com, webapi.qmai.cn, webchatapp.fcbox.com, wechat-api.i-xiaoma.com.cn, www.deppon.com, wx.bthhotels.com, wx.maoyan.com, wxapp.bestwehotel.com, wxproj.seeyouyima.com, wxs-weixin.sd.zhumanggroup.com, mcsp.cloudpnr.com, api.szbgcx.cn, rms.meituan.com, chong.qq.com, wx.online-cmcc.cn, wx.10086.cn, ne.gdsz.sinopec.com, mobile.12306.cn, api.m.jd.com, client.app.coc.10086.cn, h.app.coc.10086.cn, app.10086.cn, ad.mcloud.139.com, app.jf.10086.cn, display-sc.miguvideo.com, res.coc.10086.cn', 'hostname = %APPEND% i.video.qq.com, pre.video.qq.com, iacc.qq.com, config.ab.qq.com, tconfig.ab.qq.com, tab.video.qq.com, rdelivery.qq.com, vip.video.qq.com'], '[Header Rewrite]': ['http-response ^https?:\/\/(?:i|pre)\.video\.qq\.com\/ header-replace Alt-Svc clear', 'http-response ^https?:\/\/iacc\.qq\.com\/ header-replace Alt-Svc clear']}

def _simple_matcher(ln):
    p = [x.strip() for x in ln.split(",")]
    if len(p) >= 3 and p[0] in ("DOMAIN", "DOMAIN-SUFFIX",
            "DOMAIN-KEYWORD", "IP-CIDR", "IP-CIDR6", "USER-AGENT"):
        pol = [x for x in p[2:] if x not in
               ("extended-matching", "pre-matching", "no-resolve")]
        return (p[0], p[1].lower()), (pol[0] if pol else "")
    return None, ""

# v40: mt_aggregate.json embedded verbatim (see note 30).
_MT_AGGREGATE_B64 = (
    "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"
)
def _embed_meituan_aggregate(text):
    body = zlib.decompress(base64.b64decode(_MT_AGGREGATE_B64)).decode()
    esc = body.replace("\\", "\\\\").replace('"', '\\"')
    pat = re.compile(
        r'(?m)^(\^https\?:\\/\\/web\\.meituan\\.com\\/api\\/miniprogram'
        r'\\/index\\/aggregate) data-type=file data="[^"]*"$')
    text, n = pat.subn(lambda m: m.group(1) + ' data-type=text data="' + esc + '"', text)
    if n != 1:
        raise SystemExit(f"meituan aggregate line: expected 1, got {n}")
    return text

def _merge_extras(text):
    # v33: merged extras bypassed STRIP/_APP_DROP (v12 merged after
    # trim), so uninstalled-bank decryption (bankcomm/cmbchina/
    # tenpay hosts + lines) rode along. Apply both lists to merged
    # rules, tail patterns and MITM hosts, with two standing
    # exemptions: WeChat mini-program lines (v12 full-intercept
    # order, incl. wx/weixin merchant hosts) and icbc (v30 keeps
    # only the v.icbc advertisement line). Probe is the pattern,
    # not the whole line, so payload text cannot false-trigger.
    _MERGE_DROP = tuple(k for k in STRIP + _APP_DROP
                        if k not in ("weixin", "wechat", "icbc"))
    def _merge_dropped(probe):
        low = probe.lower().replace("\\", "")
        return any(k in low for k in _MERGE_DROP)
    lines = text.splitlines()
    head, order, secs, cur = [], [], {}, None
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            cur = s
            if cur not in secs:
                secs[cur] = []
                order.append(cur)
            continue
        if cur is None:
            head.append(ln)
        else:
            secs[cur].append(ln)
    # --- rules ---
    rules = [ln for ln in secs.get("[Rule]", []) if ln.strip()]
    exact = set(rules)
    matcher_pol = {}
    for ln in rules:
        k, pol = _simple_matcher(ln)
        if k:
            matcher_pol.setdefault(k, set()).add(pol)
    drop_direct = set()
    added_rules = []
    for ln in _EXTRA_SECTIONS.get("[Rule]", []):
        ln = ln.replace(",pre-matching", "")
        if _is_apple(ln):  # v24: push too -> Apple group (home head), still sorted first
            _k, _p = _simple_matcher(ln)
            if _p.startswith("REJECT"):
                continue  # v19: merged extras must not reject Apple
            ln = ln.rsplit(",", 1)[0] + ",🍎 苹果系统（默认直连）"
        if ln.lower().replace(" ", "") == "domain,iacc.qq.com,reject":
            continue
        if ln.lower().replace(" ", "") == "domain,m.pinduoduo.net,reject":
            continue  # v33: see transform (bottom-tab jq branch)
        if _merge_dropped(ln):
            continue  # v33: uninstalled bank/STRIP merged rule
        if "wxs.qq.com" in ln or "mobileDispatch" in ln:
            continue  # v37: WeChat CDN / protected amdc
        if "iasdkauth" in ln.lower():
            continue
        if ln in exact:
            continue
        k, pol = _simple_matcher(ln)
        if k and k in matcher_pol:
            exist = matcher_pol[k]
            if pol.startswith("REJECT") and any(
                    p.startswith("REJECT") for p in exist):
                continue  # already rejected upstream
            if pol.startswith("REJECT") and exist == {"DIRECT"}:
                drop_direct.add(k)  # combo effect: REJECT wins
            elif pol == "DIRECT" and any(
                    p.startswith("REJECT") for p in exist):
                continue
        exact.add(ln)
        if k:
            matcher_pol.setdefault(k, set()).add(pol)
        added_rules.append(ln)
    if drop_direct:
        rules = [ln for ln in rules
                 if _simple_matcher(ln)[0] not in drop_direct
                 or "push.apple.com" in ln]
    def _pol(ln):
        k, pol = _simple_matcher(ln)
        if pol:
            return pol
        parts = [x.strip() for x in ln.split(",")]
        for x in parts:
            if x.startswith("REJECT") or x == "DIRECT":
                return x
        return parts[-1] if parts else ""
    all_rules = rules + added_rules
    push = [ln for ln in all_rules if "push.apple.com" in ln]
    # v37: whitelist DIRECTs (before first REJECT in the input
    # order from transform) stay in front; see transform.
    _wl, _sr = [], False
    for ln in rules:
        if _pol(ln).startswith("REJECT"):
            _sr = True
        elif _pol(ln) == "DIRECT" and not _sr and ln not in push:
            _wl.append(ln)
    rejects = [ln for ln in all_rules
               if _pol(ln).startswith("REJECT") and ln not in push]
    directs = [ln for ln in all_rules
               if _pol(ln) == "DIRECT" and ln not in push
               and ln not in _wl]
    others = [ln for ln in all_rules if ln not in push
              and not _pol(ln).startswith("REJECT")
              and _pol(ln) != "DIRECT"]
    _suf2, _rej3, _seen_norm, _kw2, _cidr = set(), [], set(), [], []
    for _ln in rejects:
        _norm_ln = _ln.replace(",extended-matching", "")
        if _norm_ln in _seen_norm:
            continue  # v37 semantic duplicate (extended flag only)
        _seen_norm.add(_norm_ln)
        _p0 = [x.strip() for x in _ln.split(",")]
        if len(_p0) >= 3 and _p0[0] == "DOMAIN-KEYWORD":
            if any(_k in _p0[1].lower() for _k in _kw2):
                continue
            _kw2.append(_p0[1].lower())
        if len(_p0) >= 3 and _p0[0] in ("IP-CIDR", "IP-CIDR6"):
            import ipaddress as _ip
            try:
                _net = _ip.ip_network(_p0[1], strict=False)
            except ValueError:
                _net = None
            if _net is not None:
                if any(_net.subnet_of(_n) for _n in _cidr
                       if _n.version == _net.version):
                    continue
                _cidr.append(_net)
        _p = [x.strip() for x in _ln.split(",")]
        if len(_p) >= 3 and _p[0] in ("DOMAIN", "DOMAIN-SUFFIX"):
            _d = _p[1].lower()
            if any(_d == _s or _d.endswith("." + _s)
                   for _s in _suf2):
                continue
            if _p[0] == "DOMAIN-SUFFIX":
                _suf2.add(_d)
        _rej3.append(_ln)
    secs["[Rule]"] = push + _wl + _rej3 + others + directs
    # --- tail sections ---
    # Functional dedupe, action-aware (see _is_dup below):
    # normalization folds m\d->m5, https?->https, (?:->( so kelee
    # m5.amap scripts match upstream m\d.amap scripts on the same
    # endpoint, but a merged line drops only when an existing line
    # already does the same action on that endpoint. Same-pattern
    # Body jq lines are complementary, not duplicates, and are
    # kept whole (exact-line dedupe only).
    def _pat(sec, ln):
        if sec == "[Script]":
            m = re.search(r'pattern\s*=\s*"?([^",]+)', ln)
            return m.group(1) if m else ln
        toks = ln.split()
        if toks and toks[0].startswith("http-"):
            return toks[1] if len(toks) > 1 else ln
        return toks[0] if toks else ln
    def _norm(p):
        # v33 folds: case flag, version digit (v1/v2 vs v-digit),
        # trailing query/end anchors -- same endpoint written
        # differently across upstream/collection is one duplicate.
        p = p.replace(r"m\d", "m5").replace("https?", "https") \
            .replace("(?:", "(").replace("(?i)", "")
        p = re.sub(r"v\\d\+?", "vN", p)
        p = re.sub(r"v\d+(?=[\/\.\?])", "vN", p)
        p = p.rstrip("$")
        if p.endswith(r"\?"):
            p = p[:-2]
        elif p.endswith("?"):
            p = p[:-1]
        return p
    # v33 fix (before delivery): dedupe key includes the ACTION,
    # not just the normalized endpoint. Pattern-only key dropped
    # merged Body jq whose action differed from the upstream
    # same-endpoint line (Xianyu my.adapter tool-grid rewrite).
    # Rules: Body jq never pattern-deduped (exact line only via
    # `seen` below; complementary by design, v32 field set kept
    # whole); same-section URL/MapLocal/Header drop only on same
    # normalized pattern + same canonical action + keep pattern
    # not narrower ($-anchored / query-requiring keep does not
    # cover an unanchored merged pattern); URL/MapLocal
    # cross-section kill lines (reject vs mock on one endpoint)
    # and same type+endpoint scripts still dedupe as in v33, so
    # no line that was absent in v32 is introduced.
    def _action(sec, ln):
        _rest = ln.replace(_pat(sec, ln), "", 1).strip()
        if sec == "[Map Local]":
            if 'data="{}"' in _rest and "data-type=text" in _rest:
                return ("mock-dict",)  # status 200/header are default
            _rest = re.sub(r"\s*status-code=200(?=\s|$)", "", _rest)
            return ("mock", " ".join(_rest.split()))
        if sec == "[URL Rewrite]" and _rest == "- reject-dict":
            return ("mock-dict",)
        return (sec, " ".join(_rest.split()))
    def _narrower(keep_pat, new_pat):
        if keep_pat.endswith("$") and not new_pat.endswith("$"):
            return True
        if keep_pat.endswith(r"\?") and not new_pat.endswith(r"\?"):
            return True
        return False
    _exist_pats = set()  # all sections, for coverage probes below
    _exist_entries = []  # (sec, norm_pat, action, raw_pat)
    _exist_script_pats = []
    _exist_script_keys = set()  # (type, norm_pat)
    def _register(sec, ln):
        _exist_pats.add(_norm(_pat(sec, ln)))
        _exist_entries.append((sec, _norm(_pat(sec, ln)),
                               _action(sec, ln), _pat(sec, ln)))
        if sec == "[Script]":
            _exist_script_pats.append(_norm(_pat(sec, ln)))
            _m = re.search(r"type\s*=\s*([a-z-]+)", ln)
            _exist_script_keys.add(
                ((_m.group(1) if _m else ""),
                 _norm(_pat(sec, ln))))
    for _sec in ("[Header Rewrite]", "[URL Rewrite]", "[Body Rewrite]",
                 "[Map Local]", "[Script]"):
        for _ln in secs.get(_sec, []):
            if _ln.strip():
                _register(_sec, _ln)
    def _is_dup(sec, ln):
        if sec == "[Body Rewrite]":
            return False  # exact-line dedupe only (seen, below)
        _np = _norm(_pat(sec, ln))
        if sec == "[Script]":
            _m = re.search(r"type\s*=\s*([a-z-]+)", ln)
            return ((_m.group(1) if _m else ""), _np) \
                in _exist_script_keys
        _act, _raw = _action(sec, ln), _pat(sec, ln)
        for _s, _p, _a, _r in _exist_entries:
            if _p != _np:
                continue
            if _s == sec and _a == _act \
                    and not _narrower(_r, _raw):
                return True  # same endpoint + same action runs
            if {_s, sec} == {"[URL Rewrite]", "[Map Local]"}:
                return True  # kill line already covers endpoint
        return False
    def _script_subset(ln):
        p = _norm(_pat("[Script]", ln))
        core = re.sub(r"\(.*?\).*", "", p).rstrip("\?.$")
        return len(core) > 25 and any(core in ep
                                      for ep in _exist_script_pats)
    # Repair v13: kelee Gaode script is 404 on device; repoint to the
    # zirawell amap.js already running upstream (amap_10..amap_23),
    # whose branches cover these endpoints. Profile/splash kelee
    # lines duplicate upstream coverage the v12 normalization missed
    # (nodefaasv3 vs nodefaasv\d; m5 splash vs .* splash), so drop
    # them only while that coverage is present; navigation-detail
    # narrows to info.amap.com only while upstream amap_17 covers
    # the m5 branch with the same script. See docstring item 18.
    _AMAP_DEAD = ("https://kelee.one/Resource/JavaScript/Amap/"
                  "Amap_remove_ads.js")
    _AMAP_LIVE = ("https://raw.githubusercontent.com/zirawell/"
                  "R-Store/main/Res/Scripts/AntiAd/amap.js")
    _amap_profile_covered = any("nodefaas" in p
                                for p in _exist_script_pats)
    _amap_splash_covered = any("amap" in p and "splash_screen" in p
                               for p in _exist_pats)
    _amap_detail_m5_covered = any(
        r"m5\.amap" in p and r"poi\/detail" in p
        for p in _exist_script_pats)
    _AMAP_DROP = set()
    if _amap_profile_covered:
        _AMAP_DROP.add("高德地图-移除我的页面推广")
    if _amap_splash_covered:
        _AMAP_DROP.add("高德地图-移除开屏广告")
    for sec, extra_lines in _EXTRA_SECTIONS.items():
        if sec in ("[Rule]", "[MITM]"):
            continue
        cur_lines = [ln for ln in secs.get(sec, []) if ln.strip()]
        seen = set(cur_lines)
        names = set()
        if sec == "[Script]":
            names = {ln.split("=")[0].strip() for ln in cur_lines}
        for ln in extra_lines:
            if _is_apple(ln):
                continue  # v19: merged extras must not touch Apple
            if _merge_dropped(_pat(sec, ln)):
                continue  # v33: uninstalled bank/STRIP merged line
            if "sf-express" in ln and "module-config" in ln \
                    and 'data="{"' in ln:
                _a, _b = ln.split('data="', 1)
                _body, _rest = _b.rsplit('" status-code', 1)
                _body = _body.replace('\\"', "\x00").replace(
                    '"', '\\"').replace("\x00", '\\"')
                ln = _a + 'data="' + _body + '" status-code' + _rest
            if sec == "[Script]" and \
                    ln.split("=")[0].strip() in _AMAP_DROP:
                continue  # v13: exact duplicate of upstream coverage
            if _AMAP_DEAD in ln:
                ln = ln.replace(_AMAP_DEAD, _AMAP_LIVE)
                if _amap_detail_m5_covered:
                    ln = ln.replace(r"(?:info|m5)\.amap\.com",
                                    r"info\.amap\.com")
            if "iasdkauth" in ln.lower() or ln in seen:
                continue
            if _is_dup(sec, ln):
                continue  # same endpoint + same action already runs
            if sec == "[Script]" and _script_subset(ln):
                continue  # endpoint subset of existing script
            if sec == "[Script]":
                name = ln.split("=")[0].strip()
                if name in names:
                    ln = ln.replace(name, name + "-v12", 1)
                    name = name + "-v12"
                names.add(name)
            seen.add(ln)
            cur_lines.append(ln)
            # Later merged copies of this endpoint+action drop
            # too; Body jq and different-action lines stay.
            _register(sec, ln)
        secs[sec] = cur_lines
        if sec not in order:
            order.append(sec)
    # --- MITM union ---
    mitm = [ln for ln in secs.get("[MITM]", []) if ln.strip()]
    hosts, seen_h = [], set()
    for ln in mitm + _EXTRA_SECTIONS.get("[MITM]", []):
        if not ln.strip().lower().startswith("hostname"):
            continue
        vals = ln.split("=", 1)[1].replace("%APPEND%", " ")
        for v in (x.strip() for x in vals.split(",")):
            if v and not v.startswith("-") and _apple_host(v):
                continue  # v19: Apple never decrypted (keep exclusions)
            if v and not v.startswith("-") and _merge_dropped(v):
                continue  # v33: no uninstalled-bank/STRIP decryption
            if v and v.lower() not in seen_h:
                seen_h.add(v.lower())
                hosts.append(v)
    _wild = [h[2:].lower() for h in hosts if h.startswith("*.")]
    hosts = [h for h in hosts if h.startswith("-")
             or h.startswith("*")
             or not any(h.lower().endswith("." + w) for w in _wild)]
    secs["[MITM]"] = ["hostname = %APPEND% " + ", ".join(hosts)]
    out = head
    for sec in order:
        out.append(sec)
        out.extend(secs[sec])
    return "\n".join(out) + "\n"


APPLE_SUFFIXES = ("apple.com", "icloud.com", "icloud-content.com",
                  "mzstatic.com", "aaplimg.com", "cdn-apple.com",
                  "itunes.com", "me.com", "mac.com", "apple-dns.net",
                  "apple-cloudkit.com", "apple-mapkit.com",
                  "cloudkit.com", "apple.com.cn", "icloud.com.cn",
                  "apple.news", "shazam.com", "appsto.re",
                  "apple.cn", "icloud.cn", "apple.com.edgekey.net",
                   "push-apple.com.akadns.net", "safebrowsing.apple")

def _is_apple(ln):
    # v37: label-boundary match; substring match false-positived
    # on foo.me.com.evil.com
    low = ln.lower().replace("\\", "")
    return any(re.search(r"(?<![a-z0-9-])" + re.escape(s) +
                         r"(?![a-z0-9.-])", low)
               for s in APPLE_SUFFIXES)

def _apple_host(v):
    v = v.strip().lower().lstrip("-").lstrip("*.")
    return any(v == s or v.endswith("." + s) for s in APPLE_SUFFIXES)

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
    _whitelist, _seen_reject = [], False
    for ln in rules:
        low = ln.lower()
        parts = [p.strip() for p in ln.split(",")]
        policy = parts[-1] if parts else ""
        if any(k in low for k in STRIP) or _is_dead(ln) or _is_wrapper(ln):
            continue
        if policy == "REJECT" and any(k in low for k in PROTECTED):
            continue
        if policy.startswith("REJECT") and "wxs.qq.com" in low:
            continue  # v37: WeChat moments CDN, never reject
        # v37 core-kill audit: whole-subdomain REJECTs of installed
        # apps with no ad evidence (WPS update/config/resource,
        # 58 image CDN + push, CNTV/CCTV distribution, Taobao Temai
        # shopping, UnionPay switch, Autohome idm, CMCC shortlink).
        # Removing a REJECT only lets domestic traffic go DIRECT
        # via the scheme; it cannot leak foreign traffic.
        if policy.startswith("REJECT") and any(
                d in low for d in (
                    "moupdate10332052.wps.cn", "ic.wps.cn", "1.wps.cn",
                    "minfo.wps.cn", "pcfg.wps.cn",
                    "android-lrcresource.wps.cn", "mo.res.wpscdn.cn",
                    "t1.58cdn.com.cn", "t2.58cdn.com.cn",
                    "t3.58cdn.com.cn", "zzpush.58.com",
                    "d.cntv.cn", "a.cctv.com", "temai.taobao.com",
                    "switch.cup.com.cn", "idm.api.autohome.com.cn",
                    "go.10086.cn")):
            continue
        if low.replace(" ","") == "domain,iacc.qq.com,reject":
            continue  # Tencent Video script must see iacc response
        if ln.strip() == 'USER-AGENT,"httpdns*",REJECT':
            ln = 'USER-AGENT,"*httpdns*",REJECT'  # v33: UA widened
        if ln.strip() == 'USER-AGENT,"httpsdns*",REJECT':
            ln = 'USER-AGENT,"*httpsdns*",REJECT'
        if low.replace(" ","") == "domain,m.pinduoduo.net,reject":
            continue  # v33: whole-domain reject ate the v32 bottom-
            # tab jq branch on m.pinduoduo.net/proxy/api; QUIC AND-
            # reject + MITM host + jq stay, shopping paths untouched
        if "ad.oceanengine.com" in low and policy == "DIRECT":
            continue  # Douyin ad engine was DIRECT upstream; REJECT via EXTRA
        if policy == "REJECT" and "ys7.com" in low.replace("\\", "") \
                and "/api/ads" in low.replace("\\", ""):
            continue  # Ezviz ad API: Map Local mock below, not a drop
        for old, new in GROUP_MAP.items():
            if policy == old:
                parts[-1] = policy = new
                ln = ",".join(parts)
        if _is_apple(ln):  # v24: push too -> Apple group (home head), still sorted first
            if policy.startswith("REJECT"):
                continue  # v19: module must never reject Apple
            parts[-1] = policy = "🍎 苹果系统（默认直连）"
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
            parts[-1] = policy = "🇯🇵 日本日常（音乐邮件代码）"
            ln = ",".join(parts)
        if policy == "DIRECT" and "facebook.com" in low or "graph.facebook.com" in low and policy in ("REJECT", "DIRECT"):
            # Meta API must reach the Muse group, never module-rejected
            parts[-1] = policy = "🌐 Muse（Meta/Facebook）"
            ln = ",".join(parts)
        if ln in seen:
            continue
        seen.add(ln)
        kept.append((policy, ln))
        # v37: upstream whitelist DIRECTs sit before the first
        # REJECT (global UDP443) on purpose -- WeChat/push/DRM/
        # SMS-verification QUIC exemption. Sorting all REJECTs
        # first silently killed 40 shadowed exceptions + the
        # QUIC exemption. Preserve whitelist position.
        if policy.startswith("REJECT"):
            _seen_reject = True
        elif policy == "DIRECT" and not _seen_reject:
            _whitelist.append(ln)

    for ln in tuple(x for x in EXTRA_REJECTS if not any(
            d in x for d in ("switch.cup.com.cn",
                             "idm.api.autohome.com.cn",
                             "go.10086.cn"))) + SPDB_QUIC_RULES + CMCC_QUIC_RULES + DIDA_QUIC_RULES + PDD_QUIC_RULES + PDD_TITAN_RULES + PDD_HTTPDNS_RULES:
        if ln not in seen:
            seen.add(ln); kept.append(("REJECT", ln))
    push = [ln for pol, ln in kept if "push.apple.com" in ln]
    # v37 apple CDN: push CNAME target must follow the Apple group
    _akadns = "DOMAIN-SUFFIX,push-apple.com.akadns.net,🍎 苹果系统（默认直连）"
    if _akadns not in seen:
        push.append(_akadns)
    rejects = [ln for pol, ln in kept if pol == "REJECT" and ln not in push]
    directs = [ln for pol, ln in kept if pol == "DIRECT" and ln not in push
               and ln not in _whitelist]
    others = [ln for pol, ln in kept
              if pol not in ("REJECT", "DIRECT") and ln not in push]
    # v37: drop REJECTs made unreachable by an earlier broader
    # DOMAIN-SUFFIX REJECT (463 in v36; dead weight, memory).
    _suf, _rej2 = set(), []
    for _ln in rejects:
        _p = [x.strip() for x in _ln.split(",")]
        if len(_p) >= 3 and _p[0] in ("DOMAIN", "DOMAIN-SUFFIX"):
            _d = _p[1].lower()
            if any(_d == _s or _d.endswith("." + _s) for _s in _suf):
                continue
            if _p[0] == "DOMAIN-SUFFIX":
                _suf.add(_d)
        _rej2.append(_ln)
    # v37: exact-domain DIRECT exceptions shadowed by a broader
    # suffix/keyword REJECT (push/DRM/SMS/httpdns, 40 in v36)
    # were dead after sorting; restore them before the rejects.
    _kw = [x.strip().split(",")[1].lower() for x in _rej2
           if x.startswith("DOMAIN-KEYWORD,")]
    _exc = [ln for ln in directs
            if ln.startswith(("DOMAIN,", "DOMAIN-WILDCARD,",
                              "DOMAIN-SUFFIX,"))
            and (any(ln.split(",")[1].lower() == _s or
                     ln.split(",")[1].lower().endswith("." + _s)
                     for _s in _suf)
                 or any(_k in ln.split(",")[1].lower()
                        for _k in _kw))]
    directs = [ln for ln in directs if ln not in _exc]
    # v42: WeChat image CDN exact DIRECTs into the whitelist
    # (before first REJECT) so they beat the scheme AWAvenue
    # ad set; dedupe against existing whitelist lines.
    _wx_img = [f"DOMAIN,{d},DIRECT" for d in (
        "wximg.wxs.qq.com", "wxsnsdythumb.wxs.qq.com",
        "mmbiz.qlogo.cn", "mmecoa.qpic.cn", "thirdwx.qlogo.cn")
        if f"DOMAIN,{d},DIRECT" not in _whitelist]
    ordered = push + _whitelist + _wx_img + _exc + _rej2 + others + directs

    cleaned = []
    section = None
    ys7_banner_done = False
    _tail_seen = set()  # v33: exact duplicate tail lines (Caiyun
    # v1/activity mock was present twice) keep first occurrence only
    for ln in tail:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            cleaned.append(ln)
            if s == "[Map Local]":
                cleaned.append(CMCC_STARTINIT_MOCK)
                cleaned.extend(YS7_MOCKS)
                cleaned.extend(SPLASH_FALLBACKS)
                cleaned.extend(PURIFY_MOCKS)
                cleaned.extend(PDD_MOCKS)
            if s == "[Body Rewrite]":
                cleaned.extend(PDD_BODY_REWRITES)
                cleaned.extend(JD_YANGCHE_BODY_REWRITES)
            if s == "[URL Rewrite]":
                cleaned.append(CMCC_SPLASH)
                cleaned.append(CMCC_MATERIAL)
                cleaned.extend(SPDB_SPLASH)
                cleaned.extend(DIDA_SPLASH)
                cleaned.extend(PURIFY_REWRITES)
            if s == "[Script]":
                cleaned.extend(PURIFY_SCRIPTS)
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
        if "sf-express" in norm and "module-config" in norm \
                and 'data="{"' in ln:
            # v37: upstream SF MapLocal data JSON quotes are
            # unescaped -> line skipped by the app. Escape inner
            # quotes, preserving the mocked module config.
            _a, _b = ln.split('data="', 1)
            _body, _rest = _b.rsplit('" status-code', 1)
            _body = _body.replace('\\"', "\x00").replace(
                '"', '\\"').replace("\x00", '\\"')
            ln = _a + 'data="' + _body + '" status-code' + _rest
        if ln.strip().lower().startswith("hostname"):
            key, _, vals = ln.partition("=")
            keep = [v.strip() for v in vals.split(",")
                    if v.strip() and not any(k in v.lower() for k in STRIP)
                    and (v.strip().startswith("-") or not _apple_host(v))]
            cleaned.append(f"{key.strip()} = {', '.join(keep)}")
        elif _is_apple(ln):
            continue  # v19: no script/rewrite/mock touches Apple
        elif not any(k in ln.lower() for k in STRIP) \
                and not _is_dead(ln) and not _is_wrapper(ln):
            if ln.strip() and not ln.strip().startswith("#"):
                _key = (section, ln)
                # ln in cleaned also catches duplicates of the
                # lines inserted at section heads above (they bypass
                # _tail_seen registration).
                if _key in _tail_seen or ln in cleaned:
                    continue
                _tail_seen.add(_key)
            cleaned.append(ln)
    tail = _narrow_mitm(_trim_apps(cleaned))
    # CMCC splash host must be decrypted for the URL Rewrite path match;
    # upstream hostname list has no 10086 entry, append if narrowing
    # did not already keep it (dedupe: append only when absent).
    def _add_hosts(ln):
        if not ln.strip().lower().startswith("hostname"):
            return ln
        _have = {x.strip().lower() for x in
                 ln.split("=", 1)[1].replace("%APPEND%", " ").split(",")}
        for h in CMCC_HOSTS + TENCENT_VIDEO_HOSTS + SPDB_HOSTS + PURIFY_HOSTS + ("capis*.didapinche.com",):
            if h.lower() not in _have:
                ln += f", {h}"
                _have.add(h.lower())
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
    if "hostname" in text and "-*.apple.com" not in text:
        excl = ", " + ", ".join("-*." + s for s in APPLE_SUFFIXES)
        text = re.sub(r"(hostname\s*=.*)", lambda m: m.group(1) + excl,
                      text, count=1)
    return _embed_meituan_aggregate(_merge_extras(text + "\n"))

if __name__ == "__main__":
    # workflow calls: python3 scripts/patch.py upstream.sgmodule xiaoqi.sgmodule
    src = pathlib.Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else \
        urllib.request.urlopen(UPSTREAM, timeout=30).read().decode()
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    out.write_text(transform(src))
    print(f"wrote {out} {len(out.read_text().splitlines())} lines")
