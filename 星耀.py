#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 星耀短剧 TVBox 自定义爬虫 (dj991.com)
# 标准 TVBox python 接口 (type=3)，仅使用标准库 urllib，兼容 TVBox 内置 Python 环境
#
# 说明：站点接入了阿里云 ESA AI 验证码（搜索表单提交时弹滑动验证），
# 本爬虫不走会触发滑块的表单流程，而是：
#   1) 复用 acw_tc/acw_sc__v2 会话 Cookie，模拟真实浏览器请求头；
#   2) 搜索优先使用站点自带的无验证码联想 JSON 接口 index.php/label/suggest.html；
#   3) 识别到滑块/JS 挑战页时自动解 acw_sc__v2 或切换 UA 重试；
#   4) 若仍被 ESA 拦下，可在扩展 extend 中填入 captcha_verify_param / cookie。

import json
import re
import ssl
import gzip
import zlib
import time
import base64
import urllib.request
import urllib.parse
import urllib.error
from urllib.parse import quote, unquote

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        def init(self, extend=""):
            pass

        def getName(self):
            return ""

        def homeContent(self, filter):
            return {}

        def homeVideoContent(self):
            return {}

        def categoryContent(self, tid, pg, filter, extend):
            return {}

        def detailContent(self, ids):
            return {}

        def searchContent(self, key, quick, pg="1"):
            return {}

        def playerContent(self, flag, id, vipFlags):
            return {}


SITE = "https://dj991.com"
SUGGEST_API = SITE + "/index.php/label/suggest.html"
UAS = [
    "Mozilla/5.0 (Linux; Android 10; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
]
UA = UAS[0]

# 显示名称 -> 播放类型（新模板线路名与旧模板兼容）
DISPLAY_TO_FROM = {
    "蓝光-q": "qq",
    "蓝光-y": "qiyi",
    "蓝光-k": "youku",
    "蓝光-m": "mgtv",
    "BB-APP独享线路": "bilibili",
    "极速": "jsm3u8",
    "优质": "1080zyk",
    "备用": "wsym3u8",
    "备用-WG": "wsym3u8",
    "备用-SN": "snm3u8",
    "索尼": "snm3u8",
}
# 直链 m3u8 类型（可直接播放，无需解析）
DIRECT_FROM = {"jsmile3u8", "jsm3u8", "1080zyk", "wsym3u8", "snm3u8"}

# 推广信息（影片简介处添加）
PROMO = "微信公众号：源力软件汇\nQ群：1054592152\n伴随更多优质资源尽在源力"

CTX = ssl._create_unverified_context()

CONTENT_MARKERS = (
    "k-card", "k-zitem", "k-li-pic", "k-ep-tab", "player_aaaa",
    "vodlist_thumb", "balist_thumb", "play_list_box", "NumTab",
)


class Spider(BaseSpider):
    # 类级会话状态：TVBox 每次调用可能新建实例，共享 Cookie 可避免反复触发验证
    _cookies = {}
    _captcha_param = ""
    _cookie_override = ""
    _ua = UA
    _ua_idx = 0

    def getName(self):
        return "星耀短剧"

    def init(self, extend=""):
        if not extend:
            return
        try:
            cfg = json.loads(extend) if isinstance(extend, str) and extend.strip().startswith("{") else extend
        except Exception:
            cfg = {}
        if isinstance(cfg, dict):
            cookie = cfg.get("cookie") or cfg.get("Cookie") or ""
            if cookie:
                Spider._cookie_override = str(cookie).strip()
                Spider._cookies = self._parse_cookie_header(Spider._cookie_override)
            param = cfg.get("captcha_verify_param") or cfg.get("verify_param") or ""
            if param:
                Spider._captcha_param = str(param).strip()
            ua = cfg.get("ua") or cfg.get("User-Agent") or ""
            if ua:
                Spider._ua = str(ua).strip()
        elif isinstance(extend, str) and ("=" in extend or len(extend) > 40):
            # 兼容直接把 Cookie 或 captcha_verify_param 填在扩展里
            if "=" in extend and ";" in extend:
                Spider._cookie_override = extend.strip()
                Spider._cookies = self._parse_cookie_header(extend)
            else:
                Spider._captcha_param = extend.strip()

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    # ---------------- 公共请求 / 验证码处理 ----------------
    @staticmethod
    def _parse_cookie_header(raw):
        jar = {}
        for part in str(raw or "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                if k:
                    jar[k.strip()] = v.strip()
        return jar

    @staticmethod
    def _headers(referer=None, extra=None):
        ua = Spider._ua or UAS[Spider._ua_idx % len(UAS)]
        h = {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Referer": referer or (SITE + "/"),
            "Upgrade-Insecure-Requests": "1",
        }
        if Spider._cookies:
            h["Cookie"] = "; ".join("%s=%s" % (k, v) for k, v in Spider._cookies.items())
        if extra:
            h.update(extra)
        return h

    @staticmethod
    def _save_cookies(resp):
        try:
            raw_list = resp.headers.get_all("Set-Cookie") or []
        except Exception:
            raw_list = []
        if not raw_list:
            try:
                raw_list = resp.info().get_all("Set-Cookie") or []
            except Exception:
                raw_list = []
        for raw in raw_list:
            pair = str(raw).split(";", 1)[0].strip()
            if "=" in pair:
                k, v = pair.split("=", 1)
                if k.strip():
                    Spider._cookies[k.strip()] = v.strip()

    @staticmethod
    def _is_challenge(html):
        if not html:
            return False
        low = html.lower()
        if "acw_sc__v2" in low and "arg1" in low:
            return True
        has_captcha = ("aliyuncaptcha" in low or "initaliyun Captcha".replace(" ", "") in low
                       or "captcha-verify" in low or "滑动验证" in html or "请完成安全验证" in html)
        if not has_captcha:
            return False
        # 正常页面头部都会带 SDK 配置；只有「挑战/拦截页」才缺少业务内容标记
        if any(m in html for m in CONTENT_MARKERS):
            return False
        return len(html) < 40000

    @staticmethod
    def _solve_acw_sc_v2(html):
        """解析阿里云 WAF 经典 acw_sc__v2 JS 挑战，生成验证 Cookie"""
        try:
            m = re.search(r"arg1\s*=\s*['\"]([0-9a-fA-F]+)['\"]", html)
            if not m:
                return ""
            arg1 = m.group(1)
            perm = [15, 35, 29, 24, 33, 16, 1, 38, 10, 9, 19, 31, 40, 27, 22, 23,
                    25, 13, 6, 11, 39, 18, 20, 8, 14, 21, 32, 26, 2, 30, 7, 4, 17,
                    5, 3, 28, 34, 37, 12, 36]
            unsbox = []
            for i in range(len(arg1)):
                for j in range(len(perm)):
                    if perm[j] == i + 1:
                        unsbox.append(arg1[j])
                        break
            key = "3000176000856006061501533003690027800375"
            out = []
            for i, ch in enumerate("".join(unsbox)):
                out.append(format(int(ch, 16) ^ int(key[i % len(key)], 16), "x"))
            return "".join(out)
        except Exception:
            return ""

    def _rotate_ua(self):
        Spider._ua_idx = (Spider._ua_idx + 1) % len(UAS)
        Spider._ua = UAS[Spider._ua_idx]
        Spider._cookies.pop("acw_tc", None)

    def _append_verify_param(self, url):
        if not Spider._captcha_param:
            return url
        if "captcha_verify_param=" in url:
            return url
        sep = "&" if "?" in url else "?"
        return url + sep + "captcha_verify_param=" + quote(Spider._captcha_param, safe="")

    def _get(self, url, extra=None, retry=True):
        url = self._append_verify_param(url)
        for attempt in range(3 if retry else 1):
            try:
                req = urllib.request.Request(url, headers=self._headers(extra=extra))
                resp = urllib.request.urlopen(req, timeout=20, context=CTX)
                data = resp.read()
                self._save_cookies(resp)
                if data[:2] == b"\x1f\x8b":
                    data = gzip.decompress(data)
                elif data[:2] == b"\x78\x9c" or data[:2] == b"\x78\xda":
                    data = zlib.decompress(data)
                html = data.decode("utf-8", "ignore")
                if attempt == 0 and self._is_challenge(html):
                    token = self._solve_acw_sc_v2(html)
                    if token:
                        Spider._cookies["acw_sc__v2"] = token
                        continue
                    self._rotate_ua()
                    continue
                return html
            except urllib.error.HTTPError as e:
                if e.code in (403, 405, 408, 429, 503, 522, 524) and attempt < 2:
                    self._rotate_ua()
                    time.sleep(0.3)
                    continue
                try:
                    data = e.read()
                    self._save_cookies(e)
                    html = gzip.decompress(data).decode("utf-8", "ignore") if data[:2] == b"\x1f\x8b" else data.decode("utf-8", "ignore")
                    if self._is_challenge(html):
                        token = self._solve_acw_sc_v2(html)
                        if token:
                            Spider._cookies["acw_sc__v2"] = token
                            continue
                    return html
                except Exception:
                    return ""
            except Exception:
                if attempt < 2:
                    self._rotate_ua()
                    continue
                return ""
        return ""

    def _get_json(self, url, extra=None):
        text = self._get(url, extra=extra)
        if not text:
            return {}
        try:
            return json.loads(text)
        except Exception:
            return {}

    # ---------------- 首页分类 ----------------
    def homeContent(self, filter):
        classes = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "追剧"},
            {"type_id": "4", "type_name": "动漫"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "36", "type_name": "短剧"},
            {"type_id": "6", "type_name": "动作片"},
            {"type_id": "7", "type_name": "喜剧片"},
            {"type_id": "8", "type_name": "爱情片"},
            {"type_id": "9", "type_name": "科幻片"},
            {"type_id": "10", "type_name": "恐怖片"},
            {"type_id": "13", "type_name": "大陆剧"},
            {"type_id": "14", "type_name": "港台剧"},
            {"type_id": "15", "type_name": "日韩剧"},
            {"type_id": "16", "type_name": "欧美剧"},
            {"type_id": "21", "type_name": "马泰剧"},
            {"type_id": "38", "type_name": "爽文短剧"},
            {"type_id": "39", "type_name": "都市短剧"},
            {"type_id": "40", "type_name": "穿越短剧"},
            {"type_id": "41", "type_name": "反转爽剧"},
            {"type_id": "42", "type_name": "女频恋爱"},
            {"type_id": "33", "type_name": "国漫"},
            {"type_id": "34", "type_name": "日韩动漫"},
            {"type_id": "35", "type_name": "海外动漫"},
            {"type_id": "50", "type_name": "漫剧"},
            {"type_id": "27", "type_name": "大陆综艺"},
            {"type_id": "28", "type_name": "港台综艺"},
            {"type_id": "29", "type_name": "日韩综艺"},
            {"type_id": "30", "type_name": "欧美综艺"},
            {"type_id": "31", "type_name": "海外综艺"},
        ]
        return {"class": classes, "filters": {}}

    # ---------------- 首页推荐 ----------------
    def homeVideoContent(self):
        html = self._get(SITE + "/")
        items = self._extract_items(html, include_rank=True)
        return {"list": items, "page": 1, "pagecount": 1, "limit": 90, "total": len(items)}

    # ---------------- 分类列表 ----------------
    def categoryContent(self, tid, pg, filter, extend):
        url = SITE + "/vodtype/%s-%s.html" % (tid, pg)
        html = self._get(url)
        items = self._extract_items(html)
        return {"list": items, "page": int(pg), "pagecount": 9999, "limit": 90, "total": 999999}

    # ---------------- 搜索（绕开触发滑动验证的表单流程） ----------------
    def searchContent(self, key, quick, pg="1"):
        kw = quote(key)
        items = []

        # 首选：站点搜索联想 JSON 接口，无阿里云 ESA 滑块
        data = self._get_json(SUGGEST_API + "?wd=" + kw,
                              extra={"X-Requested-With": "XMLHttpRequest",
                                     "Accept": "application/json, text/plain, */*"})
        if isinstance(data, dict):
            for it in (data.get("list") or []):
                if not isinstance(it, dict):
                    continue
                vid = str(it.get("id") or "")
                if not vid:
                    m = re.search(r"/voddetail/(\d+)", str(it.get("url") or ""))
                    vid = m.group(1) if m else ""
                if not vid:
                    continue
                items.append({
                    "vod_id": vid,
                    "vod_name": str(it.get("name") or ""),
                    "vod_pic": "",
                    "vod_remarks": str(it.get("remarks") or ""),
                })

        # 兜底：直接访问搜索结果页（不走表单 submit，通常不会弹滑块）
        if not items:
            html = self._get(SITE + "/vodsearch/%s-------------.html" % kw)
            items = self._extract_items(html)

        return {"list": items, "page": 1, "pagecount": 1, "limit": 90, "total": len(items)}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) and ids else ids
        html = self._get(SITE + "/voddetail/%s.html" % vid)
        if not html:
            return {"list": []}

        # 标题
        m = re.search(r'<div class="k-d-title">\s*<h1>([^<]+)</h1>', html)
        if not m:
            m = re.search(r"<title>([^_<]+)", html)
        vod_name = self._clean_text(m.group(1)) if m else str(vid)

        # 封面
        pics = re.findall(r'<meta property="og:image" content="([^"]+)"', html)
        if not pics:
            pics = re.findall(r'class="k-d-pic"[^>]*>\s*<img[^>]*src="([^"]+)"', html)
        if not pics:
            pics = re.findall(r'data-original="([^"]+)"', html)
        vod_pic = pics[0] if pics else ""

        # 简介
        desc = ""
        dm = re.search(r'id="descTxt"[^>]*>([\s\S]*?)</div>', html)
        if dm:
            desc = self._clean_text(re.sub(r"<[^>]+>", "", dm.group(1)))
        if not desc:
            dm = re.search(r'class="content_desc[^"]*">([\s\S]*?)</div>', html)
            if dm:
                desc = self._clean_text(re.sub(r"<[^>]+>", "", dm.group(1)))
        if not desc:
            dm = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html)
            if dm:
                desc = re.sub(r"^.*?剧情介绍[：:]\s*", "", self._clean_text(dm.group(1)))
        desc = (desc + "\n\n" + PROMO) if desc else PROMO

        # 播放源（线路）：新模板 k-ep-tab + epListN
        sources = []  # list of (name, from_code, episodes_str)
        tabs = re.findall(
            r'<a[^>]*class="[^"]*k-ep-tab[^"]*"[^>]*data-target="#([^"]+)"[^>]*title="([^"]*)"[^>]*>',
            html,
        )
        if not tabs:
            tabs = re.findall(r'<a[^>]*class="[^"]*k-ep-tab[^"]*"[^>]*>([^<]+)</a>', html)
            tabs = [("epList%d" % (i + 1), self._clean_name(n)) for i, n in enumerate(tabs)]

        for target, name in tabs:
            name = self._clean_name(name)
            block_m = re.search(r'id="%s"[^>]*>([\s\S]*?)</div>' % re.escape(target), html)
            block = block_m.group(1) if block_m else ""
            eps = re.findall(r'href="/vodplay/(\d+)-(\d+)-(\d+)\.html"[^>]*>([^<]*)<', block)
            if not eps:
                eps2 = re.findall(r'/vodplay/(\d+)-(\d+)-(\d+)\.html', block)
                eps = [(a, b, c, "") for a, b, c in eps2]
            ep_list = []
            for pid, sid, nid, epname in eps:
                epname = self._clean_text(epname) or ("第%s集" % nid)
                ep_list.append("%s$%s-%s-%s" % (epname, pid, sid, nid))
            if ep_list:
                sources.append((name, DISPLAY_TO_FROM.get(name, ""), "#".join(ep_list)))

        # 兼容旧模板 NumTab + play_list_box
        if not sources:
            tab_block = re.search(r'id="NumTab"[^>]*>([\s\S]*?)</div>', html)
            old_tabs = re.findall(r'alt="([^"]+)"', tab_block.group(1)) if tab_block else []
            boxes = re.findall(
                r'class="play_list_box[^"]*"[^>]*>([\s\S]*?)(?=<div class="play_list_box|</div>\s*</div>\s*<div class="play_but|</div>\s*</div>\s*</div>)',
                html,
            )
            if len(boxes) < len(old_tabs):
                boxes = ['<div class="play_list_box' + b for b in re.split(r'<div class="play_list_box', html)[1:]]
            for i, name in enumerate(old_tabs or ["默认"]):
                box = boxes[i] if i < len(boxes) else ""
                eps = re.findall(r'href="/vodplay/%s-(\d+)-(\d+)\.html"[^>]*>([^<]*)<' % vid, box)
                if not eps:
                    eps2 = re.findall(r'/vodplay/%s-(\d+)-(\d+)\.html' % vid, box)
                    eps = [(a, b, "") for a, b in eps2]
                ep_list = []
                for sid, nid, epname in eps:
                    epname = self._clean_text(epname) or ("第%s集" % nid)
                    ep_list.append("%s$%s-%s-%s" % (epname, vid, sid, nid))
                if ep_list:
                    name = self._clean_name(name)
                    sources.append((name, DISPLAY_TO_FROM.get(name, ""), "#".join(ep_list)))

        # 直链源优先（保证默认线路可正常播放）
        sources.sort(key=lambda s: 0 if s[1] in DIRECT_FROM else 1)

        if not sources:
            return {"list": []}

        vod = {
            "vod_id": vid,
            "vod_name": vod_name,
            "vod_pic": vod_pic,
            "vod_content": desc,
            "vod_play_from": "$$$".join(s[0] for s in sources),
            "vod_play_url": "$$$".join(s[2] for s in sources),
        }
        return {"list": [vod]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        m = re.match(r"(\d+)-(\d+)-(\d+)", id)
        if not m:
            return {"parse": 0, "playUrl": "", "url": "", "header": {}}
        vid, sid, nid = m.groups()
        url = SITE + "/vodplay/%s-%s-%s.html" % (vid, sid, nid)
        html = self._get(url)
        jm = re.search(r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if not jm:
            jm = re.search(r"player_aaaa\s*=\s*(\{[^}]*\})", html)
        real_url = ""
        from_code = ""
        if jm:
            try:
                data = json.loads(jm.group(1))
                real_url = data.get("url", "")
                from_code = data.get("from", "")
                enc = str(data.get("encrypt", "0"))
                if enc == "1":
                    real_url = unquote(real_url)
                elif enc == "2":
                    real_url = unquote(base64.b64decode(real_url).decode("utf-8", "ignore"))
            except Exception:
                pass

        header = {"User-Agent": self._ua or UA, "Referer": SITE + "/"}
        if (from_code in DIRECT_FROM or ".m3u8" in real_url or ".mp4" in real_url or real_url.endswith(".ts")):
            return {"parse": 0, "playUrl": "", "url": real_url, "header": json.dumps(header, ensure_ascii=False)}
        # 需要解析的源（爱奇艺/腾讯/优酷等），走本站解析接口
        parse_url = "https://jiexi.dj991.com/?url=" + quote(real_url, safe="")
        return {"parse": 1, "playUrl": "", "url": parse_url, "header": json.dumps(header, ensure_ascii=False)}

    # ---------------- 辅助 ----------------
    @staticmethod
    def _clean_text(text):
        return re.sub(r"\s+", " ", str(text or "")).strip()

    @staticmethod
    def _clean_name(name):
        name = Spider._clean_text(name)
        name = re.sub(r"[（(]\s*\d+\s*[）)]\s*$", "", name)
        return name.strip()

    def _extract_items(self, html, include_rank=False):
        if not html:
            return []
        items = []
        seen = set()

        def add(vid, name, pic, remark):
            if not vid or vid in seen:
                return
            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": self._clean_text(name),
                "vod_pic": pic or "",
                "vod_remarks": self._clean_text(remark),
            })

        # 新模板：首页卡片 k-card / 分类列表 k-zitem / 搜索列表 k-li-pic
        for m in re.finditer(
            r'<a[^>]*class="[^"]*\b(?:k-card|k-zitem|k-li-pic)\b[^"]*"[^>]*href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"[^>]*>([\s\S]*?)</a>',
            html,
        ):
            vid, name, body = m.group(1), m.group(2), m.group(3)
            img_m = re.search(r'<img[^>]*src="([^"]+)"', body)
            rem_m = re.search(r'class="[^"]*(?:k-badge|k-zitem-badge|k-li-badge)[^"]*"[^>]*>([^<]*)<', body)
            pic = img_m.group(1) if img_m else ""
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = SITE + pic
            add(vid, name, pic, rem_m.group(1) if rem_m else "")

        # 热搜榜 k-sp-item（仅在首页推荐时纳入，避免污染分类/搜索结果）
        if include_rank or not items:
            for m in re.finditer(
                r'<a[^>]*class="[^"]*k-sp-item[^"]*"[^>]*href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"[^>]*>([\s\S]*?)</a>',
                html,
            ):
                img_m = re.search(r'<img[^>]*src="([^"]+)"', m.group(3))
                sub_m = re.search(r'class="[^"]*k-sp-sub[^"]*"[^>]*>([^<]*)<', m.group(3))
                pic = img_m.group(1) if img_m else ""
                if pic.startswith("//"):
                    pic = "https:" + pic
                elif pic.startswith("/"):
                    pic = SITE + pic
                add(m.group(1), m.group(2), pic, sub_m.group(1) if sub_m else "")

        # 旧模板兜底
        pat = r'class="(?:vodlist_thumb|balist_thumb)[^"]*" href="/voddetail/(\d+)\.html" title="([^"]*)" data-(?:original|background)="([^"]*)"'
        for vid, name, pic in re.findall(pat, html):
            add(vid, name, pic, "")

        return items
