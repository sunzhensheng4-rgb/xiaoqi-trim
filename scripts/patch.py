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
NEW_NAME_LINE = "#!name=Sun定制模块-零隐患"
# 彩云 Map Local 模拟文件下载不了, App 每行跳过并报错, 整行剔除
# (只删这一行, 彩云其他去广告脚本/改写保留)
DROP_SUBSTRINGS = ("mocks/caiyun.json", "iasdkauth", "amdc", "mobiledispatch")
REPLACE_LINES = {
    "DOMAIN-SUFFIX,icloud.com,DIRECT": "DOMAIN-SUFFIX,icloud.com,🍎 苹果",
    "DOMAIN,raw.githubusercontent.com,DIRECT": "DOMAIN,raw.githubusercontent.com,🇯🇵 日本日常",
    "DOMAIN,github.com,DIRECT": "DOMAIN,github.com,🇯🇵 日本日常",
    "DOMAIN,githubusercontent.com,DIRECT": "DOMAIN,githubusercontent.com,🇯🇵 日本日常",
    "DOMAIN-SUFFIX,github.com,DIRECT": "DOMAIN-SUFFIX,github.com,🇯🇵 日本日常",
    "DOMAIN-SUFFIX,githubusercontent.com,DIRECT": "DOMAIN-SUFFIX,githubusercontent.com,🇯🇵 日本日常",
    "DOMAIN-SUFFIX,graph.facebook.com,REJECT": "DOMAIN-SUFFIX,graph.facebook.com,🌐 Muse",
    # v3: 已知国外DoH域名钉日本日常(模块白名单原DIRECT会绕方案DoH钉日本,泄漏解析元数据)
    "DOMAIN,dns.google,DIRECT": "DOMAIN,dns.google,🇯🇵 日本日常",
    "DOMAIN,cloudflare-dns.com,DIRECT": "DOMAIN,cloudflare-dns.com,🇯🇵 日本日常",
    # v3: Sukka集内国外主体钉日本(与方案v3一致,防模块直连绕过)
}

# 策略名对齐现行方案组名(旧组名/通用名会被 App 乱映射到直连组)
POLICY_RENAMES = [
    (",🚀 节点选择-手动备用", ",🚀 手动备用"),
    (",🇯🇵 日本-X·YT·GitHub·Gmail·Spotify", ",🇯🇵 日本日常"),
    (",🤖 AI服务-GPT·Claude·Gemini", ",🤖 AI"),
    (",🌐 Muse港日美-Muse", ",🌐 Muse"),
    (",🇺🇸 美国-TikTok", ",🇺🇸 TikTok"),
    (",🍎 苹果服务-苹果·iCloud", ",🍎 苹果"),
    (",♻️ 自动选择", ",🇯🇵 日本日常"),
    (",🌐 Meta专用", ",🌐 Muse"),
    (",🌐 Muse香港", ",🌐 Muse"),
    (",🇯🇵 日本", ",🇯🇵 日本日常"),
    (",🍎 苹果服务", ",🍎 苹果"),
    (",PROXY", ",🚀 手动备用"),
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
# KL全排除: 微信/QQ/康力不拦截不解密; 先广告后国内直连(与方案一致, gov.cn/edu.cn/ac.cn/org.cn/12306.cn由cn直连覆盖,
# 国内后缀直连排在全部广告 REJECT 之后, 苹果推送直连仍第一)
KL_EXCLUDE_KEYS = ["amdc","alipay","kfc.com.cn","yumchina","weixin","wechat","servicewechat","qq.com","qpic","gtimg","tenpay","canny","idqqimg","qlogo","wechatpay","wxpay","wxs.qq","wxsnsdy","mmbiz"]
KL_DIRECT_RULES = [
 "DOMAIN-SUFFIX,cn,DIRECT",
 "DOMAIN-SUFFIX,tencent.com,DIRECT",
 "DOMAIN-SUFFIX,alipay.com,DIRECT",
 "DOMAIN-SUFFIX,alipayobjects.com,DIRECT",
 "DOMAIN-SUFFIX,taobao.com,DIRECT",
 "DOMAIN-SUFFIX,tmall.com,DIRECT",
 "DOMAIN-SUFFIX,jd.com,DIRECT",
 "DOMAIN-SUFFIX,jdcdn.com,DIRECT",
 "DOMAIN-SUFFIX,baidu.com,DIRECT",
 "DOMAIN-SUFFIX,bdstatic.com,DIRECT",
 "DOMAIN-SUFFIX,bytedance.com,DIRECT",
 "DOMAIN-SUFFIX,douyin.com,DIRECT",
 "DOMAIN-SUFFIX,douyincdn.com,DIRECT",
 "DOMAIN-SUFFIX,toutiao.com,DIRECT",
 "DOMAIN-SUFFIX,snssdk.com,DIRECT",
 "DOMAIN-SUFFIX,bilibili.com,DIRECT",
 "DOMAIN-SUFFIX,biliapi.net,DIRECT",
 "DOMAIN-SUFFIX,hdslb.com,DIRECT",
 "DOMAIN-SUFFIX,xiaohongshu.com,DIRECT",
 "DOMAIN-SUFFIX,xhscdn.com,DIRECT",
 "DOMAIN-SUFFIX,meituan.com,DIRECT",
 "DOMAIN-SUFFIX,meituan.net,DIRECT",
 "DOMAIN-SUFFIX,dianping.com,DIRECT",
 "DOMAIN-SUFFIX,didiglobal.com,DIRECT",
 "DOMAIN-SUFFIX,diditaxi.com.cn,DIRECT",
 "DOMAIN-SUFFIX,163.com,DIRECT",
 "DOMAIN-SUFFIX,netease.com,DIRECT",
 "DOMAIN-SUFFIX,126.net,DIRECT",
 "DOMAIN-SUFFIX,sina.com.cn,DIRECT",
 "DOMAIN-SUFFIX,weibo.com,DIRECT",
 "DOMAIN-SUFFIX,weibo.cn,DIRECT",
 "DOMAIN-SUFFIX,zhihu.com,DIRECT",
 "DOMAIN-SUFFIX,zhimg.com,DIRECT",
 "DOMAIN-SUFFIX,kuaishou.com,DIRECT",
 "DOMAIN-SUFFIX,kwimgs.com,DIRECT",
 "DOMAIN-SUFFIX,pinduoduo.com,DIRECT",
 "DOMAIN-SUFFIX,yangkeduo.com,DIRECT",
 "DOMAIN-SUFFIX,mi.com,DIRECT",
 "DOMAIN-SUFFIX,xiaomi.com,DIRECT",
 "DOMAIN-SUFFIX,huawei.com,DIRECT",
 "DOMAIN-SUFFIX,vmall.com,DIRECT",
 "DOMAIN-SUFFIX,vivo.com.cn,DIRECT",
 "DOMAIN-SUFFIX,oppo.com,DIRECT",
 "DOMAIN-SUFFIX,iqiyi.com,DIRECT",
 "DOMAIN-SUFFIX,youku.com,DIRECT",
 "DOMAIN-SUFFIX,ctrip.com,DIRECT",
 "DOMAIN-SUFFIX,12306.cn,DIRECT",
 "DOMAIN-SUFFIX,bankcomm.com,DIRECT",
 "DOMAIN-SUFFIX,citicbank.com,DIRECT",
 "DOMAIN-SUFFIX,cebbank.com,DIRECT",
 "DOMAIN-SUFFIX,icbc.com.cn,DIRECT",
 "DOMAIN-SUFFIX,ccb.com,DIRECT",
 "DOMAIN-SUFFIX,abchina.com,DIRECT",
 "DOMAIN-SUFFIX,bankofchina.com,DIRECT",
 "DOMAIN-SUFFIX,psbc.com,DIRECT",
 "DOMAIN-SUFFIX,csair.com,DIRECT",
 "DOMAIN-SUFFIX,ceair.com,DIRECT",
 "DOMAIN-SUFFIX,airchina.com.cn,DIRECT",
 "DOMAIN-SUFFIX,hnair.com,DIRECT",
 "DOMAIN-SUFFIX,sf-express.com,DIRECT",
 "DOMAIN-SUFFIX,zto.com,DIRECT",
 "DOMAIN-SUFFIX,yto.net.cn,DIRECT",
 "DOMAIN-SUFFIX,sto.cn,DIRECT",
 "DOMAIN-SUFFIX,yundaex.com,DIRECT",
 "DOMAIN-SUFFIX,jd-express.com,DIRECT",
 "DOMAIN-SUFFIX,qunar.com,DIRECT",
 "DOMAIN-SUFFIX,lenovo.com,DIRECT",
 "DOMAIN-SUFFIX,10086.com,DIRECT",
 "DOMAIN-SUFFIX,ct10000.com,DIRECT",
 "DOMAIN-SUFFIX,chinaunicom.com,DIRECT",
 "DOMAIN-SUFFIX,chinatelecom.com.cn,DIRECT",
 "DOMAIN-SUFFIX,amap.com,DIRECT",
 "DOMAIN-SUFFIX,autonavi.com,DIRECT",
 "DOMAIN-SUFFIX,gaode.com,DIRECT",
 "DOMAIN-SUFFIX,map.baidu.com,DIRECT",
 "DOMAIN-SUFFIX,dingtalk.com,DIRECT",
 "DOMAIN-SUFFIX,feishu.cn,DIRECT",
 "DOMAIN-SUFFIX,larkoffice.com,DIRECT",
 "DOMAIN-SUFFIX,work.weixin.qq.com,DIRECT",
 "DOMAIN-SUFFIX,qqmusic.qq.com,DIRECT",
 "DOMAIN-SUFFIX,kugou.com,DIRECT",
 "DOMAIN-SUFFIX,kuwo.cn,DIRECT",
 "DOMAIN-SUFFIX,migu.cn,DIRECT",
 "DOMAIN-SUFFIX,ximalaya.com,DIRECT",
 "DOMAIN-SUFFIX,douban.com,DIRECT",
 "DOMAIN-SUFFIX,doubanio.com,DIRECT",
 "DOMAIN-SUFFIX,smzdm.com,DIRECT",
 "DOMAIN-SUFFIX,antgroup.com,DIRECT",
 "DOMAIN-SUFFIX,alibaba.com,DIRECT",
 "DOMAIN-SUFFIX,alibabachengdun.com,DIRECT",
 "DOMAIN-SUFFIX,aliapp.org,DIRECT",
 "DOMAIN-SUFFIX,ele.me,DIRECT",
 "DOMAIN-SUFFIX,cainiao.com,DIRECT",
 "DOMAIN-SUFFIX,goofish.com,DIRECT",
 "DOMAIN-SUFFIX,unionpay.com,DIRECT",
 "DOMAIN-SUFFIX,95516.com,DIRECT",
 "DOMAIN-SUFFIX,cmbchina.com,DIRECT",
 "DOMAIN-SUFFIX,kfc.com.cn,DIRECT",
 "DOMAIN-SUFFIX,yumchina.com,DIRECT",
 "DOMAIN-SUFFIX,luckincoffee.com,DIRECT",
 "DOMAIN-SUFFIX,deepseek.com,DIRECT",
 "DOMAIN-SUFFIX,tencentmusic.com,DIRECT",
 "DOMAIN-SUFFIX,xiaojukeji.com,DIRECT",
 "DOMAIN-SUFFIX,didapinche.com,DIRECT",
 "DOMAIN-SUFFIX,hellobike.com,DIRECT",
 "DOMAIN-SUFFIX,meitu.com,DIRECT",
 "DOMAIN-SUFFIX,caiyunapp.com,DIRECT",
 "DOMAIN-SUFFIX,alipan.com,DIRECT",
 "DOMAIN-SUFFIX,ucweb.com,DIRECT",
 "DOMAIN-SUFFIX,sogou.com,DIRECT",
 "DOMAIN-SUFFIX,sohu.com,DIRECT",
 "DOMAIN-SUFFIX,58.com,DIRECT",
 "DOMAIN-SUFFIX,wuba.com,DIRECT",
 "DOMAIN-SUFFIX,zhipin.com,DIRECT",
 "DOMAIN-SUFFIX,ezvizlife.com,DIRECT",
 "DOMAIN-SUFFIX,ys7.com,DIRECT",
 "DOMAIN-SUFFIX,hisense.com,DIRECT",
 "DOMAIN-SUFFIX,kingsoft.com,DIRECT",
 "DOMAIN-SUFFIX,cctv.com,DIRECT",
 "DOMAIN-SUFFIX,139.com,DIRECT",
 "DOMAIN-SUFFIX,jinritemai.com,DIRECT",
 "DOMAIN-SUFFIX,ecombdapi.com,DIRECT",
 "DOMAIN-SUFFIX,bytedance.net,DIRECT",
 "DOMAIN-SUFFIX,byteimg.com,DIRECT",
 "DOMAIN-SUFFIX,pstatp.com,DIRECT",
 "DOMAIN-SUFFIX,amemv.com,DIRECT",
 "DOMAIN-SUFFIX,iesdouyin.com,DIRECT",
 "DOMAIN-SUFFIX,qiyi.com,DIRECT",
 "DOMAIN-SUFFIX,mango.tv,DIRECT",
 "DOMAIN-SUFFIX,hunantv.com,DIRECT",
 "DOMAIN-SUFFIX,le.com,DIRECT",
 "DOMAIN-SUFFIX,pptv.com,DIRECT",
 "DOMAIN-SUFFIX,360.com,DIRECT",
 "DOMAIN-SUFFIX,qihoo.com,DIRECT",
 "DOMAIN-SUFFIX,honor.com,DIRECT",
 "DOMAIN-SUFFIX,miui.com,DIRECT",
 "DOMAIN-SUFFIX,mijia.com,DIRECT",
 "DOMAIN-SUFFIX,huami.com,DIRECT",
 "DOMAIN-SUFFIX,realme.com,DIRECT",
 "DOMAIN-SUFFIX,oneplus.com,DIRECT",
 "DOMAIN-SUFFIX,nubia.com,DIRECT",
 "DOMAIN-SUFFIX,lenovo.com.cn,DIRECT",
 "DOMAIN-SUFFIX,asus.com.cn,DIRECT",
 "DOMAIN-SUFFIX,dell.com.cn,DIRECT",
 "DOMAIN-SUFFIX,hp.com.cn,DIRECT",
 "DOMAIN-SUFFIX,gree.com,DIRECT",
 "DOMAIN-SUFFIX,midea.com,DIRECT",
 "DOMAIN-SUFFIX,haier.com,DIRECT",
 "DOMAIN-SUFFIX,suning.com,DIRECT",
 "DOMAIN-SUFFIX,gome.com,DIRECT",
 "DOMAIN-SUFFIX,vip.com,DIRECT",
 "DOMAIN-SUFFIX,lianjia.com,DIRECT",
 "DOMAIN-SUFFIX,beike.com,DIRECT",
 "DOMAIN-SUFFIX,anjuke.com,DIRECT",
 "DOMAIN-SUFFIX,fang.com,DIRECT",
 "DOMAIN-SUFFIX,autohome.com.cn,DIRECT",
 "DOMAIN-SUFFIX,bitauto.com,DIRECT",
 "DOMAIN-SUFFIX,dongchedi.com,DIRECT",
 "DOMAIN-SUFFIX,che168.com,DIRECT",
 "DOMAIN-SUFFIX,guazi.com,DIRECT",
 "DOMAIN-SUFFIX,renrenche.com,DIRECT",
 "DOMAIN-SUFFIX,weicheche.com,DIRECT",
 "DOMAIN-SUFFIX,shunfeng.com,DIRECT",
 "DOMAIN-SUFFIX,ems.com.cn,DIRECT",
 "DOMAIN-SUFFIX,deppon.com,DIRECT",
 "DOMAIN-SUFFIX,best-inc.com,DIRECT",
 "DOMAIN-SUFFIX,ttky.com,DIRECT",
 "DOMAIN-SUFFIX,annto.com,DIRECT",
 "DOMAIN-SUFFIX,jtexpress.com.cn,DIRECT",
 "DOMAIN-SUFFIX,yunda.com,DIRECT",
 "DOMAIN-SUFFIX,sto.com,DIRECT",
 "DOMAIN-SUFFIX,yto.com,DIRECT",
 "DOMAIN-SUFFIX,sf.com.cn,DIRECT",
 "DOMAIN-SUFFIX,china-post.com.cn,DIRECT",
 "DOMAIN-SUFFIX,post.com.cn,DIRECT",
 "DOMAIN-SUFFIX,bankofbeijing.com.cn,DIRECT",
 "DOMAIN-SUFFIX,spdb.com.cn,DIRECT",
 "DOMAIN-SUFFIX,cmbc.com.cn,DIRECT",
 "DOMAIN-SUFFIX,hxb.com.cn,DIRECT",
 "DOMAIN-SUFFIX,cib.com.cn,DIRECT",
 "DOMAIN-SUFFIX,pab.com.cn,DIRECT",
 "DOMAIN-SUFFIX,pingan.com,DIRECT",
 "DOMAIN-SUFFIX,cpic.com.cn,DIRECT",
 "DOMAIN-SUFFIX,picc.com.cn,DIRECT",
 "DOMAIN-SUFFIX,newchinalife.com,DIRECT",
 "DOMAIN-SUFFIX,taikang.com,DIRECT",
 "DOMAIN-SUFFIX,sunshine.com.cn,DIRECT",
 "DOMAIN-SUFFIX,aia.com.cn,DIRECT",
 "DOMAIN-SUFFIX,prudential.com.cn,DIRECT",
 "DOMAIN-SUFFIX,manulife.com.cn,DIRECT",
 "DOMAIN-SUFFIX,allianz.com.cn,DIRECT",
 "DOMAIN-SUFFIX,axa.com.cn,DIRECT",
 "DOMAIN-SUFFIX,zurich.com.cn,DIRECT",
 "DOMAIN-SUFFIX,chinalife.com.cn,DIRECT",
 "DOMAIN-SUFFIX,xinhuanet.com,DIRECT",
 "DOMAIN-SUFFIX,cgtn.com,DIRECT",
 "DOMAIN-SUFFIX,chinacourt.org,DIRECT",
 "DOMAIN-SUFFIX,peopleapp.com,DIRECT",
 "DOMAIN-SUFFIX,huanqiu.com,DIRECT",
 "DOMAIN-SUFFIX,caixin.com,DIRECT",
 "DOMAIN-SUFFIX,yicai.com,DIRECT",
 "DOMAIN-SUFFIX,jiemian.com,DIRECT",
 "DOMAIN-SUFFIX,36kr.com,DIRECT",
 "DOMAIN-SUFFIX,huxiu.com,DIRECT",
 "DOMAIN-SUFFIX,ithome.com,DIRECT",
 "DOMAIN-SUFFIX,ifeng.com,DIRECT",
 "DOMAIN-SUFFIX,sina.com,DIRECT",
 "DOMAIN-SUFFIX,qweather.com,DIRECT",
 "DOMAIN-SUFFIX,chinamobile.com,DIRECT",
 "DOMAIN-SUFFIX,sinopecgroup.com,DIRECT",
 "DOMAIN-SUFFIX,springairlines.com,DIRECT",
 "DOMAIN-SUFFIX,juneyaoair.com,DIRECT",
 "DOMAIN-SUFFIX,shenzhenair.com,DIRECT",
 "DOMAIN-SUFFIX,sichuanair.com,DIRECT",
 "DOMAIN-SUFFIX,shandongair.com,DIRECT",
 "DOMAIN-SUFFIX,eastmoney.com,DIRECT",
 "DOMAIN-SUFFIX,xueqiu.com,DIRECT",
 "DOMAIN-SUFFIX,stcn.com,DIRECT",
 "DOMAIN-SUFFIX,cnstock.com,DIRECT",
 "DOMAIN-SUFFIX,jrj.com,DIRECT",
 "DOMAIN-SUFFIX,hexun.com,DIRECT",
 "DOMAIN-SUFFIX,webank.com,DIRECT",
 "DOMAIN-SUFFIX,fliggy.com,DIRECT",
 "DOMAIN-SUFFIX,mafengwo.com,DIRECT",
 "DOMAIN-SUFFIX,ly.com,DIRECT",
 "DOMAIN-SUFFIX,tuniu.com,DIRECT",
 "DOMAIN-SUFFIX,dewu.com,DIRECT",
 "DOMAIN-SUFFIX,zhuanzhuan.com,DIRECT",
 "DOMAIN-SUFFIX,freshippo.com,DIRECT",
 "DOMAIN-SUFFIX,pupumall.com,DIRECT",
 "DOMAIN-SUFFIX,nayuki.com,DIRECT",
 "DOMAIN-SUFFIX,heytea.com,DIRECT",
 "DOMAIN-SUFFIX,miniso.com,DIRECT",
 "DOMAIN-SUFFIX,popmart.com,DIRECT",
 "DOMAIN-SUFFIX,vivo.com,DIRECT",
 "DOMAIN-SUFFIX,iqoo.com,DIRECT",
 "DOMAIN-SUFFIX,tcl.com,DIRECT",
 "DOMAIN-SUFFIX,skyworth.com,DIRECT",
 "DOMAIN-SUFFIX,changhong.com,DIRECT",
 "DOMAIN-SUFFIX,supor.com,DIRECT",
 "DOMAIN-SUFFIX,joyoung.com,DIRECT",
 "DOMAIN-SUFFIX,byd.com,DIRECT",
 "DOMAIN-SUFFIX,geely.com,DIRECT",
 "DOMAIN-SUFFIX,saicmotor.com,DIRECT",
 "DOMAIN-SUFFIX,liauto.com,DIRECT",
 "DOMAIN-SUFFIX,xpeng.com,DIRECT",
 "DOMAIN-SUFFIX,nio.com,DIRECT",
 "DOMAIN-SUFFIX,leapmotor.com,DIRECT",
 "DOMAIN-SUFFIX,dji.com,DIRECT",
 "DOMAIN-SUFFIX,insta360.com,DIRECT",
 "DOMAIN-SUFFIX,roborock.com,DIRECT",
 "DOMAIN-SUFFIX,ecovacs.com,DIRECT",
 "DOMAIN-SUFFIX,dreame.tech,DIRECT",
 "DOMAIN-SUFFIX,tineco.com,DIRECT",
 "DOMAIN-SUFFIX,ugreen.com,DIRECT",
 "DOMAIN-SUFFIX,baseus.com,DIRECT",
 "DOMAIN-SUFFIX,lining.com,DIRECT",
 "DOMAIN-SUFFIX,anta.com,DIRECT",
 "DOMAIN-SUFFIX,xtep.com,DIRECT",
 "DOMAIN-SUFFIX,361sport.com,DIRECT",
 "DOMAIN-SUFFIX,bosideng.com,DIRECT",
 "DOMAIN-SUFFIX,semir.com,DIRECT",
 "DOMAIN-SUFFIX,peacebird.com,DIRECT",
 "DOMAIN-SUFFIX,hupu.com,DIRECT",
 "DOMAIN-SUFFIX,qidian.com,DIRECT",
 "DOMAIN-SUFFIX,jjwxc.net,DIRECT",
 "DOMAIN-SUFFIX,fanqienovel.com,DIRECT",
 "DOMAIN-SUFFIX,miguvideo.com,DIRECT",
 "DOMAIN-SUFFIX,douyu.com,DIRECT",
 "DOMAIN-SUFFIX,huya.com,DIRECT",
 "DOMAIN-SUFFIX,mihoyo.com,DIRECT",
 "DOMAIN-SUFFIX,hypergryph.com,DIRECT",
 "DOMAIN-SUFFIX,kurogames.com,DIRECT",
 "DOMAIN-SUFFIX,lilithgames.com,DIRECT",
 "DOMAIN-SUFFIX,immomo.com,DIRECT",
 "DOMAIN-SUFFIX,tantanapp.com,DIRECT",
 "DOMAIN-SUFFIX,coolapk.com,DIRECT",
 "DOMAIN-SUFFIX,csdn.net,DIRECT",
 "DOMAIN-SUFFIX,segmentfault.com,DIRECT",
 "DOMAIN-SUFFIX,gitee.com,DIRECT",
 "DOMAIN-SUFFIX,youdao.com,DIRECT",
 "DOMAIN-SUFFIX,wps.com,DIRECT",
 "DOMAIN-SUFFIX,shimo.im,DIRECT",
 "DOMAIN-SUFFIX,yuque.com,DIRECT",
 "DOMAIN-SUFFIX,mubu.com,DIRECT",
 "DOMAIN-SUFFIX,gaoding.com,DIRECT",
 "DOMAIN-SUFFIX,chuangkit.com,DIRECT",
 "DOMAIN-SUFFIX,xunlei.com,DIRECT",
 "DOMAIN-SUFFIX,lanzoui.com,DIRECT",
 "DOMAIN-SUFFIX,weiyun.com,DIRECT",
 "DOMAIN-SUFFIX,hao123.com,DIRECT",
 "DOMAIN-SUFFIX,qiniu.com,DIRECT",
 "DOMAIN-SUFFIX,upyun.com,DIRECT",
 "DOMAIN-SUFFIX,volcengine.com,DIRECT",
 "DOMAIN-SUFFIX,baishan.com,DIRECT",
 "DOMAIN-SUFFIX,xinnet.com,DIRECT",
 "DOMAIN-SUFFIX,doubao.com,DIRECT",
 "DOMAIN-SUFFIX,kimi.com,DIRECT",
 "DOMAIN-SUFFIX,stepfun.com,DIRECT",
 "DOMAIN-SUFFIX,baichuan-ai.com,DIRECT",
 "DOMAIN-SUFFIX,lagou.com,DIRECT",
 "DOMAIN-SUFFIX,zhaopin.com,DIRECT",
 "DOMAIN-SUFFIX,liepin.com,DIRECT",
 "DOMAIN-SUFFIX,xueersi.com,DIRECT",
 "DOMAIN-SUFFIX,yuanfudao.com,DIRECT",
 "DOMAIN-SUFFIX,zuoyebang.com,DIRECT",
 "DOMAIN-SUFFIX,koolearn.com,DIRECT",
 "DOMAIN-SUFFIX,xuetangx.com,DIRECT",
 "DOMAIN-SUFFIX,icourse163.org,DIRECT",
 "DOMAIN-SUFFIX,haodf.com,DIRECT",
 "DOMAIN-SUFFIX,gotokeep.com,DIRECT",
 "DOMAIN-SUFFIX,boohee.com,DIRECT",
 "DOMAIN-SUFFIX,115.com,DIRECT",
 "DOMAIN-SUFFIX,2345.com,DIRECT",
 "DOMAIN-SUFFIX,so.com,DIRECT",
 "DOMAIN-SUFFIX,51job.com,DIRECT",
 "DOMAIN-SUFFIX,meiyou.com,DIRECT",
 "DOMAIN-SUFFIX,pipix.com,DIRECT",
 "DOMAIN,push.apple.com,DIRECT",
]
# 上游自带的康力/微信/国内云后缀直连, 同样挪到广告拦截之后
DOMESTIC_DEFER_RULES = {
 "DOMAIN-SUFFIX,canny-elevator.com,DIRECT",
 "DOMAIN-SUFFIX,canny-elevator.net,DIRECT",
 "DOMAIN-SUFFIX,canny-elevator.cn,DIRECT",
 "DOMAIN-SUFFIX,cannyelevator.com,DIRECT",
 "DOMAIN-SUFFIX,cannyelevator.cn,DIRECT",
 "DOMAIN-SUFFIX,servicewechat.com,DIRECT",
 "DOMAIN-SUFFIX,weixin.qq.com,DIRECT",
 "DOMAIN-SUFFIX,qq.com,DIRECT",
 "DOMAIN-SUFFIX,wechat.com,DIRECT",
 "DOMAIN-SUFFIX,qpic.cn,DIRECT",
 "DOMAIN-SUFFIX,gtimg.cn,DIRECT",
 "DOMAIN-SUFFIX,idqqimg.com,DIRECT",
 "DOMAIN-SUFFIX,qlogo.cn,DIRECT",
 "DOMAIN-SUFFIX,tenpay.com,DIRECT",
 "DOMAIN-SUFFIX,wechatpay.cn,DIRECT",
 "DOMAIN-SUFFIX,wxpay.com,DIRECT",
 "DOMAIN-SUFFIX,myqcloud.com,DIRECT",
 "DOMAIN-SUFFIX,tencentcloudapi.com,DIRECT",
 "DOMAIN-SUFFIX,qcloud.com,DIRECT",
 "DOMAIN-SUFFIX,aliyuncs.com,DIRECT",
 "DOMAIN-SUFFIX,aliyun.com,DIRECT",
 "DOMAIN-SUFFIX,alicdn.com,DIRECT",
 "DOMAIN-SUFFIX,huaweicloud.com,DIRECT",
 "DOMAIN-SUFFIX,baidubce.com,DIRECT",
 "DOMAIN-SUFFIX,bcebos.com,DIRECT",
 "DOMAIN-SUFFIX,ksyun.com,DIRECT",
 "DOMAIN-SUFFIX,qiniucdn.com,DIRECT",
 "DOMAIN-SUFFIX,cloudbase.net,DIRECT",
 "DOMAIN-SUFFIX,tcb-api.tencentcloudapi.com,DIRECT",
}
KL_MITM_NEG = ["-*.alipay.com","-*.alipayobjects.com","-*.kfc.com.cn","-*.yumchina.com","-*.qq.com","-*.weixin.qq.com","-*.wechat.com","-*.servicewechat.com","-*.qpic.cn","-*.gtimg.cn","-*.idqqimg.com","-*.qlogo.cn","-*.tenpay.com","-*.wechatpay.cn","-*.wxpay.com","-*.canny-elevator.com","-*.canny-elevator.net","-*.canny-elevator.cn","-*.cannyelevator.com","-*.cannyelevator.cn","-*.myqcloud.com"]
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



# --- 零隐患(2026-12-15审计9项) ---
# 脚本钉commit: 2026-12-15核各仓库HEAD; 钉版后上游脚本更新不自动流入, 靠每日审计 bump
SCRIPT_PIN = {
 "EamonKK/RuCu6": "d7a1a8b3fb0fcda501bd23bcdd1713341f156929",
 "ddgksf2013/Scripts": "203e38b7b8dd1082ececbd17de3aeb587ac2826c",
 "fmz200/wool_scripts": "ba0c19e22f5217f010d1e75f15ba74b95970f8ed",
 "kokoryh/Script": "d8afcfab97fbfb3d017cfdc759ac7c9c8d784b0d",
 "qq2519157/adblock-modules": "788eccf8bb6b42d83ddc4bd3deb56e0a3e7ce986",
 "zbsdsb/loon-adblock-plugins": "890f64953efc870d4ca6cc5ec19b048c88ec73bb",
 "zirawell/R-Store": "c3364aa3ca23a104d135edd2d03ea20ff2c2ca59",
}
def pin_script(body):
    def rep(m):
        repo = m.group(1)
        return "raw.githubusercontent.com/%s/%s/" % (repo, SCRIPT_PIN[repo]) if repo in SCRIPT_PIN else m.group(0)
    body = re.sub(r"raw\.githubusercontent\.com/([^/]+/[^/]+)/(?:refs/heads/)?(?:main|master)/", rep, body)
    body = body.replace("timeout=60", "timeout=10")
    if "script-path=" in body and "timeout=" not in body:
        body = body.rstrip() + ", timeout=10"
    return body

ZERO_DROP_RES = [
    re.compile(r"wrapper\.cyapi\.cn", re.I),                      # 彩云wrapper脚本不带回
    re.compile(r"home_launchConfig|jd_json|jingxi|jd_v\d", re.I),  # 京东开屏已放弃
    re.compile(r"data-type=file", re.I),                          # 远程文件MapLocal(银行等)全删
    re.compile(r"icbc|spdb|cmbchina|ccb\.com|unionpay|95516|api\.u51\.com", re.I),  # 银行不解密不改写
]
def zero_drop_slim(body, section=""):
    if any(r.search(body) for r in ZERO_DROP_RES):
        return True
    if section != "Map Local" and re.search(r"caiyunapp.*activity", body, re.I):
        return True  # 彩云activity三重处理只留MapLocal本地应答
    low = body.lower().replace("\\.", ".")
    # 高德只留开屏/广告类, 路线搜索导航等功能接口不改写不解密
    if ("amap.com" in low or "autonavi" in low) and not any(
            k in low for k in ("splash", "optimus-ads", "asa/ads", "uploadimg")):
        return True
    return False

APPLE_DIRECT_RE = re.compile(
    r"^DOMAIN,([^,]*\.)?(apple|icloud|itunes|cdn-apple|itunes-apple)\.com(\.cn)?,DIRECT$", re.I)
def zero_rule_transform(body):
    """返回改写后规则或 None(删除)。"""
    if body == "DOMAIN,push.apple.com,DIRECT":
        return None  # 已由首条后缀规则覆盖
    if body == "DOMAIN,ad.12306.cn,DIRECT":
        return "DOMAIN,ad.12306.cn,REJECT"  # 广告域名不放行
    if body in ("DOMAIN-KEYWORD,httpsdns,REJECT", 'USER-AGENT,"httpsdns*",REJECT'):
        return None  # HTTPDNS泛型收窄, 只留具体域名/IP清单
    if "119.29.29.98" in body and body.startswith("URL-REGEX"):
        return None  # 与IP-CIDR 119.29.29.98/32重复, 二选一留IP段
    if body.startswith("URL-REGEX") and ("(25[0-5]" in body or "[0-9a-fA-F:]+" in body):
        return None  # 任意IP /d|resolve泛型正则收窄
    m = APPLE_DIRECT_RE.match(body)
    if m and "push" not in body.lower():
        return body[:-len(",DIRECT")] + ",🍎 苹果"  # 苹果精确域名不绕固定组
    return body

MITM_DROP_RES = [
    re.compile(r"(^|\.)jd\.com$|wrapper\.cyapi\.cn$|mobile\.12306\.cn$", re.I),
    re.compile(r"icbc|spdb|cmbchina|ccb\.com|unionpay|95516|u51\.com", re.I),
]
def zero_mitm_drop(entry):
    e = entry.strip().lstrip("-").lower()
    if any(r.search(e) for r in MITM_DROP_RES):
        return True
    if e.endswith("amap.com") and e != "m*.amap.com":
        return True  # 高德只留开屏脚本需要的 m*.amap.com
    return False

def keep_rule_line(body):
    """[Rule] 行是否保留。非 REJECT(白名单/push/改指)全留;
    REJECT 只留 YouTube/Google 广告 + 中国相关 + 无法判定者。"""
    low = body.lower().replace("\\.", ".")
    if kl_excluded(body) and ",reject" in low:
        return False
    # 中国软件功能通道不拦: HTTPDNS/AMDC调度拦截会致支付宝/肯德基等网络异常
    if ",reject" in low and any(k in low for k in ("httpdns","amdc","mobiledispatch")):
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


def keep_slim_line(body, section=""):
    if zero_drop_slim(body, section):
        return False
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
    hostname_slots = []
    seen_rules = set()     # (out 下标, entries, eol)
    deferred_rules = []    # 先广告后直连: 国内后缀直连攒到 [Rule] 末尾再放
    suffix_policies = []   # (suffix, policy) 已放行后缀, 遮蔽去重
    shadow_dropped = 0
    def shadowed(rule):
        parts = rule.rsplit(",", 2)
        if len(parts) < 3 or parts[0] not in ("DOMAIN", "DOMAIN-SUFFIX"):
            return False
        host, pol = parts[1].lower(), parts[2]
        if pol == "no-resolve":
            return False
        return any(pol == p and (host == s or host.endswith("." + s))
                   for s, p in suffix_policies)
    def note_suffix(rule):
        parts = rule.rsplit(",", 2)
        if len(parts) == 3 and parts[0] == "DOMAIN-SUFFIX":
            suffix_policies.append((parts[1].lower(), parts[2]))
    section = ""
    for line in lines:
        body, eol = split_eol(line)
        m = re.match(r"^\[(.+)\]\s*$", body.strip())
        if m:
            if section == "Rule" and deferred_rules:
                # [Rule] 结束: 广告 REJECT 已全部在前, 现在放国内直连
                out.append("# --- 先广告后国内直连(与方案一致) ---"
                           + (eol or "\n"))
                for r in deferred_rules:
                    if shadowed(r):
                        shadow_dropped += 1
                        continue
                    note_suffix(r)
                    out.append(r + (eol or "\n"))
                deferred_rules = []
            section = m.group(1)
            out.append(line)
            if section == "Rule":
                # 苹果推送直连第一(与方案一致); 其余国内直连攒到末尾
                push_rule = "DOMAIN-SUFFIX,push.apple.com,DIRECT"
                if push_rule not in seen_rules:
                    seen_rules.add(push_rule)
                    out.append(push_rule + (eol or "\n"))
                for r in KL_DIRECT_RULES:
                    if r != push_rule and r not in seen_rules:
                        seen_rules.add(r)
                        deferred_rules.append(r)
                note_suffix(push_rule)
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
            if body in DOMESTIC_DEFER_RULES:
                if body not in seen_rules:
                    seen_rules.add(body)
                    deferred_rules.append(body)
                continue
            if keep_rule_line(body):
                body = zero_rule_transform(body)
                if body is None:
                    continue
                st[1] += 1
                for old_pol, new_pol in POLICY_RENAMES:
                    if body.endswith(old_pol):
                        body = body[:-len(old_pol)] + new_pol
                        break
                if body in seen_rules:
                    continue
                if shadowed(body):
                    shadow_dropped += 1
                    continue
                seen_rules.add(body)
                note_suffix(body)
                out.append(body + eol)
            continue
        if section in SLIM_SECTIONS and body.strip() \
                and not body.strip().startswith("#"):
            st = slim_stats.setdefault(section, [0, 0])
            st[0] += 1
            if keep_slim_line(body, section):
                st[1] += 1
                if section == "Script":
                    body = pin_script(body)
                    line = body + eol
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

    if deferred_rules:  # 文件以 [Rule] 结尾时的兜底
        out.append("# --- 先广告后国内直连(与方案一致) ---\n")
        for r in deferred_rules:
            out.append(r + "\n")
        deferred_rules = []

    # MITM hostname: 只留与保留条目对应或命中 App 关键词的域名
    blob = "\n".join(kept_text)
    host_total = host_kept = 0
    for idx, entries, eol in hostname_slots:
        kept_entries = []
        for e in entries:
            host_total += 1
            core = e.strip().lstrip("-").lstrip("*").lstrip(".").lower()
            if zero_mitm_drop(e) or kl_excluded(core):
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
    print("  [shadow dedupe] dropped %d" % shadow_dropped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
