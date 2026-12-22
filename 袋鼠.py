#!/usr/bin/python
# -*- coding: utf-8 -*-
# TVBox Python 爬虫：袋鼠影视（dsystv.com）
# 分类：电影/电视剧/综艺/动漫/短剧 + 细化类型（科幻片、奇幻片、犯罪片、武侠片、古装、都市、谍战、家庭…）
import json
import re
import time
from urllib.parse import quote, urljoin

import requests

from base.spider import Spider

WECHAT = "源力软件汇"


class Spider(Spider):
    def getName(self):
        return "袋鼠影视"

    def init(self, extend=""):
        ext = (extend or "").strip()
        self.host = ext.rstrip("/") if ext.startswith("http") else "https://dsystv.com"
        self.ua = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.categories = self._categories()

    # ============================ 分类 ============================
    def _categories(self):
        # type_id 形如 "1"（站点频道 tid）或 "2|古装"（tid + 剧情 jq）
        data = [
            ("电影", [
                ("1", "电影"), ("5", "动作片"), ("10", "喜剧片"), ("6", "爱情片"),
                ("7", "科幻片"), ("1|奇幻", "奇幻片"), ("8", "恐怖片"), ("9", "战争片"),
                ("1|犯罪", "犯罪片"), ("1|悬疑", "悬疑片"), ("1|武侠", "武侠片"),
                ("1|历史", "历史片"), ("12", "文艺片"), ("1|动画", "动画电影"),
                ("11", "纪录片"), ("39", "微电影"),
            ]),
            ("电视剧", [
                ("2", "电视剧"), ("13", "国产剧"), ("14", "港台剧"), ("15", "欧美剧"),
                ("16", "日韩剧"), ("42", "海外剧"), ("2|古装", "古装"), ("2|都市", "都市"),
                ("2|历史", "历史"), ("2|谍战", "谍战"), ("2|家庭", "家庭"),
                ("2|悬疑", "悬疑"), ("2|犯罪", "犯罪"), ("2|青春", "青春"),
                ("2|农村", "农村"),
            ]),
            ("综艺", [
                ("3", "综艺"), ("29", "内地综艺"), ("30", "港台综艺"),
                ("32", "欧美综艺"), ("33", "日韩综艺"),
            ]),
            ("动漫", [
                ("4", "动漫"), ("34", "国产动漫"), ("35", "日韩动漫"),
                ("36", "欧美动漫"), ("41", "动画片"),
            ]),
            ("短剧", [
                ("44", "短剧"), ("28", "短剧合集"), ("45", "AI漫剧"),
            ]),
        ]
        out = []
        for _, items in data:
            for tid, name in items:
                out.append({"type_id": tid, "type_name": name})
        return out

    # ============================ 基础请求 ============================
    def _fix(self, url):
        return urljoin(self.host + "/", (url or "").strip())

    def _get(self, url, referer=""):
        url = self._fix(url)
        for _ in range(3):
            try:
                h = dict(self.headers)
                if referer:
                    h["Referer"] = referer
                r = self.session.get(url, headers=h, timeout=15, verify=False)
                r.encoding = "utf-8"
                text = r.text or ""
                if "系统安全验证" in text:
                    # 命中站点防盗链/频率验证，稍等重试
                    time.sleep(2)
                    continue
                if "搜索间隔" in text:
                    # 站点限制搜索间隔 5 秒，等待后重试
                    time.sleep(6)
                    continue
                return text
            except Exception:
                time.sleep(1)
        return ""

    @staticmethod
    def _attr(tag, name):
        m = re.search(r'%s\s*=\s*["\']([^"\']*)' % name, tag or "")
        return m.group(1).strip() if m else ""

    @staticmethod
    def _txt(html):
        s = re.sub(r"<[^>]+>", " ", html or "")
        s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
        return " ".join(s.split())

    # ============================ 列表解析 ============================
    def _cards(self, html):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]*class="videopic[^"]*"[^>]*>(.*?)</a>', html or "", re.S):
            tag = m.group(0)[:m.start(1) - m.start(0)]
            inner = m.group(1)
            href = self._attr(tag, "href")
            vid_m = re.search(r"index(\d+)\.html", href)
            if not vid_m:
                continue
            name = self._attr(tag, "title")
            if not name:
                im = re.search(r"<img[^>]+>", inner)
                name = self._attr(im.group(0), "alt") if im else ""
                name = name.strip("《》 ")
            if not name:
                continue
            pic, im = "", re.search(r"<img[^>]+>", inner)
            if im:
                pic = (self._attr(im.group(0), "data-original") or self._attr(im.group(0), "data-src")
                       or self._attr(im.group(0), "src"))
            if "load.gif" in pic:
                pic = ""
            note = ""
            nm = re.search(r'<span class="note[^"]*"[^>]*>(.*?)</span>', inner, re.S)
            if nm:
                note = self._txt(nm.group(1))
            vid = vid_m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            items.append({"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": note})
        return items

    def _pagecount(self, html, pg=1):
        m = re.search(r'<span class="num">\s*(\d+)\s*/\s*(\d+)\s*</span>', html or "")
        if m:
            return int(m.group(2))
        m = re.search(r'href="[^"]*[?&]page=(\d+)[^"]*"[^>]*>\s*尾页', html or "")
        if m:
            return int(m.group(1))
        nums = [int(x) for x in re.findall(r"[?&]page=(\d+)", html or "")]
        return max(nums) if nums else pg

    # ============================ 首页 ============================
    def homeContent(self, filter):
        return {"class": self.categories, "filters": {}, "list": self._cards(self._get("/"))}

    def homeVideoContent(self):
        return {"list": self._cards(self._get("/"))}

    # ============================ 分类列表 ============================
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid or "")
        jq = ""
        if "|" in tid:
            tid, jq = tid.split("|", 1)
        url = "/search.php?page=%d&searchtype=5&tid=%s" % (pg, quote(tid))
        if jq:
            url += "&jq=" + quote(jq)
        html = self._get(url)
        items = self._cards(html)
        pagecount = self._pagecount(html, pg)
        return {"page": pg, "pagecount": pagecount, "limit": len(items) or 36,
                "total": pagecount * (len(items) or 36), "list": items}

    # ============================ 详情 ============================
    def _eps(self, html):
        eps, seen = [], set()
        for m in re.finditer(r'<a[^>]*href="([^"]*?/play/[^"]+)"[^>]*>(.*?)</a>', html or "", re.S):
            tag = m.group(0)[:m.start(2) - m.start(0)]
            name = self._attr(tag, "title") or self._txt(m.group(2)) or "正片"
            url = self._fix(m.group(1))
            if url in seen:
                continue
            seen.add(url)
            eps.append(name + "$" + url)
        return eps

    def _lines(self, html, vid):
        froms, urls, used = [], [], {}
        blocks = re.split(r'(?=<div class="panel[^>]*data-playlist-name)', html or "")
        for block in blocks[1:]:
            tm = re.search(r"<div class=\"panel[^>]*>", block)
            tag = tm.group(0) if tm else ""
            line = self._attr(tag, "data-playlist-name") or "线路%d" % (len(froms) + 1)
            um = re.search(r'<ul[^>]*data-playlist-url="([^"]*)"[^>]*>(.*?)</ul>', block, re.S)
            lazy, raw, inner = False, "", block
            if um:
                raw = um.group(1).replace("&amp;", "&")
                lazy = "data-ys-fill" in um.group(0)[:um.start(2) - um.start(0)]
                inner = um.group(2)
            eps = self._eps(inner)
            if (lazy or not eps) and raw:
                eps = self._eps(self._get(raw, referer=self._detail_url(vid)))
            if not eps:
                continue
            used[line] = used.get(line, 0) + 1
            if used[line] > 1:
                line = "%s(%d)" % (line, used[line])
            froms.append(line)
            urls.append("#".join(eps))
        return froms, urls

    def _detail_url(self, vid):
        vid = str(vid)
        return vid if vid.startswith("http") else self._fix("/movie/index%s.html" % vid)

    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            url = self._detail_url(vid)
            html = self._get(url)
            if not html:
                continue
            name = ""
            h1 = re.search(r'<h1[^>]*class="[^"]*h4[^"]*"[^>]*>(.*?)</h1>', html, re.S) \
                or re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
            if h1:
                name = self._txt(h1.group(1))
            if not name:
                t = re.search(r"<title>(.*?)</title>", html, re.S)
                name = self._txt(t.group(1)).split("在线观看")[0].strip("《》 ") if t else vid

            pic = ""
            og = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"', html) \
                or re.search(r'<meta[^>]*content="([^"]+)"[^>]*property="og:image"', html)
            if og:
                pic = og.group(1)
            if not pic:
                im = re.search(r'<dt[^>]*>.*?<img[^>]+>', html, re.S)
                if im:
                    pic = (self._attr(im.group(0), "data-original") or self._attr(im.group(0), "data-src")
                           or self._attr(im.group(0), "src"))
            if "load.gif" in pic:
                pic = ""

            def meta(label):
                m = re.search(r'<span class="text-muted">%s：</span>(.*?)</li>' % label, html, re.S)
                return self._txt(m.group(1)) if m else ""

            remark = ""
            rm = re.search(r'<span class="note[^"]*"[^>]*>(.*?)</span>', html, re.S)
            if rm:
                remark = self._txt(rm.group(1))

            content = ""
            cm = re.search(r'<div[^>]*data-video-plot[^>]*>(.*?)</div>', html, re.S)
            if cm:
                content = self._txt(cm.group(1))
            content += "\n\n【温馨提示】更多高清影视资源，请关注微信公众号「%s」。" % WECHAT

            froms, urls = self._lines(html, vid)
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "type_name": meta("类型"),
                "vod_year": meta("年份"),
                "vod_area": meta("地区"),
                "vod_remarks": remark,
                "vod_actor": meta("主演"),
                "vod_director": meta("导演"),
                "vod_content": content,
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            })
        return {"list": result}

    # ============================ 搜索 ============================
    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        html = self._get("/search.php?searchword=%s&page=%d" % (quote(key), pg))
        items = self._cards(html)
        return {"page": pg, "pagecount": self._pagecount(html, pg),
                "limit": len(items) or 10, "total": 0, "list": items}

    # ============================ 播放 ============================
    def playerContent(self, flag, id, vipFlags):
        page = self._fix(id)
        html = self._get(page)
        m = re.search(r'var\s+now\s*=\s*["\']([^"\']+)["\']', html) \
            or re.search(r'["\'](https?://[^"\']+\.(?:m3u8|mp4)[^"\']*)["\']', html, re.I)
        url = page
        if m:
            url = self._fix(m.group(1).replace("\\/", "/").replace("&amp;", "&"))
        parse = 0 if re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", url, re.I) else 1
        return {"parse": parse, "url": url, "header": json.dumps(self.headers)}
