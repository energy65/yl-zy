#!/usr/bin/python
import base64
import json
import re
from urllib.parse import urljoin, urlparse, quote, unquote
import requests
from lxml import etree
from base.spider import Spider

class Spider(Spider):
    def getName(self): return "八哥网"
    def init(self, extend=""):
        self.name = "八哥网"
        self.host = "https://clyxmyw.com"
        self.cat_url = "/vodtype/{id}/page/{page}.html"
        self.detail_url = "/voddetail/{vid}.html"
        self.line_mode = "panel"
        self.play_mode = "json"
        self.search_url = "/vodsearch/-------------.html?wd={key}&page={page}"
        self.det_name_sel = ""
        self.item_sel = ".myui-vodlist__box"
        self.title_sel = ".myui-vodlist__thumb"
        self.pic_sel = ""
        self.link_sel = "a.myui-vodlist__thumb"
        self.item_sel2 = ".thumb"
        self.title_sel2 = ".myui-vodlist__thumb"
        self.pic_sel2 = "a.myui-vodlist__thumb"
        self.link_sel2 = "a.myui-vodlist__thumb"
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Referer": self.host + "/"}
        self.categories = [{"type_id": "1", "type_name": "电影"}, {"type_id": "2", "type_name": "电视剧"}, {"type_id": "3", "type_name": "综艺"}, {"type_id": "4", "type_name": "动漫"}, {"type_id": "35", "type_name": "动画片"}, {"type_id": "36", "type_name": "短剧"}, {"type_id": "6", "type_name": "动作片"}, {"type_id": "7", "type_name": "喜剧片"}, {"type_id": "8", "type_name": "爱情片"}, {"type_id": "9", "type_name": "科幻片"}, {"type_id": "10", "type_name": "恐怖片"}, {"type_id": "11", "type_name": "剧情片"}, {"type_id": "12", "type_name": "战争片"}, {"type_id": "24", "type_name": "纪录片"}, {"type_id": "13", "type_name": "国产剧"}, {"type_id": "14", "type_name": "港剧"}, {"type_id": "15", "type_name": "台剧"}, {"type_id": "16", "type_name": "日剧"}, {"type_id": "20", "type_name": "泰剧"}, {"type_id": "21", "type_name": "韩剧"}]
        self.session = requests.Session(); self.session.headers.update(self.headers)
    def _get(self, url):
        try:
            self.cf_blocked = False
            r = self.session.get(url, headers=self.headers, timeout=15, verify=False, proxies=self.session.proxies or None)
            # 站点可能只拦电脑 UA（返回 Cloudflare 挑战页/403），自动换手机 UA 重试
            if r.status_code in (403, 405, 429, 503) or "just a moment" in r.text[:4000].lower() or "cf-browser-verification" in r.text[:4000].lower():
                h = {**self.headers, "User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"}
                r = self.session.get(url, headers=h, timeout=15, verify=False, proxies=self.session.proxies or None)
            # 换 UA 后仍是挑战页 → 标记（列表为空时给出诊断条目）
            if r.status_code in (403, 405, 429, 503) or "just a moment" in r.text[:4000].lower() or "cf-browser-verification" in r.text[:4000].lower():
                self.cf_blocked = True
            r.encoding = r.apparent_encoding or "utf-8"; return r.text
        except Exception: return ""
    def _fix(self, url): return urljoin(self.host + "/", url or "")
    def _is_media(self, url): return urlparse(url).scheme in ("http", "https") and bool(re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", urlparse(url).path, re.I))
    def _probe_media(self, url):
        if not self._is_media(url): return ""
        try:
            r = self.session.get(url, headers={**self.headers, "Range": "bytes=0-4095"}, timeout=15, verify=False, stream=True, proxies=self.session.proxies or None); data = next(r.iter_content(4096), b""); ctype = r.headers.get("Content-Type", "").lower(); final = r.url
            if not r.ok: return ""
            if re.search(r"\.m3u8(?:$|[?#])", urlparse(final).path, re.I): return final if b"#EXTM3U" in data else ""
            return final if "video/" in ctype or data[4:12].find(b"ftyp") >= 0 else ""
        except Exception: return ""
    def _decode_url(self, value):
        # MacCMS 播放地址常加密（player_aaaa.url）：base64 → percent 编码多层嵌套；
        # 解不出或解出的不是地址时保持原样，不误伤明文 URL
        v = (value or "").strip(); orig = v
        for _ in range(4):
            if re.fullmatch(r"[A-Za-z0-9+/]{16,}={0,2}", v or ""):
                try: s = base64.b64decode(v + "=" * (-len(v) % 4)).decode("utf-8", "ignore").strip()
                except Exception: s = ""
                if not s or not re.match(r"^(?:https?:)?//|^/|%[0-9A-Fa-f]{2}|m3u8|mp4", s, re.I): break
                v = s
            elif "%" in v and not re.match(r"^https?:", v, re.I) and re.fullmatch(r"[A-Za-z0-9%+/=._?&#:~-]+", v):
                try: s = unquote(v)
                except Exception: s = ""
                if not s or s == v: break
                v = s
            else: break
        return v if v != orig else (value or "")
    def _resolve_media(self, url, depth=0):
        url = self._fix(url)
        if self._is_media(url): return self._probe_media(url) or url
        if depth > 3: return ""
        body = self._get(url).replace("\/", "/")
        m = re.search(r'player_(?:aaaa|data|json|url|config)\s*=\s*\{', body)
        if m:
            try:
                value = json.JSONDecoder().raw_decode(body, m.end() - 1)[0].get("url", "")
                if value: return self._resolve_media(urljoin(url, self._decode_url(value)), depth + 1)
            except Exception: pass
        m = re.search(r'(?:var\s+now|var\s+playurl)\s*=\s*["\']([^"\']+)', body)
        if m: return self._resolve_media(urljoin(url, m.group(1).replace("&amp;", "&")), depth + 1)
        m = re.search(r'(?:const|var)\s+url\s*=\s*["\']([^"\']+\.(?:m3u8|mp4)[^"\']*)', body, re.I)
        if m: return self._resolve_media(urljoin(url, m.group(1).replace("&amp;", "&")), depth + 1)
        frame = re.search(r'<iframe[^>]+src=["\']([^"\']+)', body, re.I)
        if frame: return self._resolve_media(urljoin(url, frame.group(1)), depth + 1)
        scopes = re.findall(r'<(?:script|video|source)[^>]*>.*?</(?:script|video|source)>|<(?:video|source)[^>]*>', body, re.I | re.S)
        haystack = "\n".join(scopes) if scopes else body
        candidates = re.findall(r'https?://[^"\'<>\s]+\.(?:m3u8|mp4)[^"\'<>\s]*', haystack, re.I)
        bad = re.compile(r'(?:^|[/_.-])(ad|ads|advert|preview|trailer|recommend|demo|sample)(?:[/_.-]|$)', re.I)
        candidates = list(dict.fromkeys(x.replace("&amp;", "&") for x in candidates if not bad.search(urlparse(x).path)))
        tokens = re.findall(r'[A-Za-z0-9]{4,}', urlparse(url).path + "?" + urlparse(url).query)
        current_ids = [x for x in tokens if any(c.isdigit() for c in x) and x.lower() not in ("html", "m3u8", "index")]
        candidates.sort(key=lambda x: (not any(i in x for i in current_ids), len(x)))
        return self._resolve_media(candidates[0], depth + 1) if candidates else url
    def _text(self, node): return " ".join("".join(node.xpath(".//text()")).split()) if node is not None else ""
    def _pagecount(self, html, pg):
        tree = etree.HTML(html or ""); nums = []
        if tree is None: return pg
        nodes = tree.xpath('//*[contains(@class,"page") or contains(@class,"pagination") or contains(@class,"pager")]//a')
        for a in nodes:
            href = a.get("href", ""); text = "".join(a.xpath(".//text()")).strip()
            m = re.search(r"(?:[?&]page=|/page/)(\d+)", href, re.I)
            if m: nums.append(int(m.group(1)))
            elif text.isdigit(): nums.append(int(text))
        nxt = tree.xpath('//a[@rel="next" or contains(@class,"next") or contains(normalize-space(.),"下一页")]')
        return max(nums + [pg + 1 if nxt else pg])
    def _lines(self, tree):
        fs = []; us = []
        order = [self.line_mode] if self.line_mode in ("anthology", "panel", "tab", "sid") else []
        order += [m for m in ("anthology", "panel", "tab", "sid") if m not in order]
        for mode in order:
            if mode == "anthology":
                # 资源列表结构（shoutu 类模板）：tab 纯文字、面板按顺序与 tab 一一对应
                tabs = tree.xpath('//div[contains(@class,"anthology-tab")]//a')
                boxes = tree.xpath('//div[contains(@class,"anthology-list-box")]')
                for i, box in enumerate(boxes):
                    links = [self._text(a) + "$" + self._fix(a.get("href"))
                             for a in box.xpath('.//a[@href]') if a.get("href")]
                    if links:
                        name = self._text(tabs[i]).strip() if i < len(tabs) else ""
                        fs.append(name or ("线路%d" % (len(fs) + 1)))
                        us.append("#".join(links))
            elif mode == "panel":
                for panel in tree.xpath('//div[contains(@class,"panel")]') or tree.xpath('//div[contains(@class,"playlist")]'):
                    # 含 tab-pane 的容器是整块线路区（会把所有线路混成一组），交给 tab 模式按锚点分组
                    if panel.xpath('.//div[contains(@class,"tab-pane")]'): continue
                    opt = panel.xpath('.//a[contains(@class,"option")]'); source = (opt[0].get("title") or self._text(opt[0])) if opt else f"线路{len(fs)+1}"
                    eps = panel.xpath('.//ul[contains(@class,"playlistlink")]//a') or panel.xpath('.//ul//a[contains(@href,"play/") or contains(@href,"/video/")]')
                    links = [self._text(a) + "$" + self._fix(a.get("href")) for a in eps if a.get("href")]
                    if links: fs.append(source); us.append("#".join(links))
            elif mode == "tab":
                for t in tree.xpath('//a[starts-with(@href,"#") and string-length(normalize-space(.))>0 and string-length(normalize-space(.))<12]'):
                    panes = tree.xpath('//*[@id=$x]', x=(t.get("href") or "#")[1:])
                    items = [self._text(a) + "$" + self._fix(a.get("href")) for a in (panes[0].xpath('.//a[contains(@href,"play/") or contains(@href,"/video/")]') if panes else []) if a.get("href") and self._text(a)]
                    if items: fs.append(self._text(t) or f"线路{len(fs)+1}"); us.append("#".join(items))
            else:
                groups = {}; sids = []; seen = set()
                for a in tree.xpath('//a[contains(@href,"play/") or contains(@href,"/video/")]'):
                    href = a.get("href") or ""; txt = self._text(a)
                    if not href or not txt or href in seen: continue
                    seen.add(href); m = re.search(r"sid/(\d+)", href); sid = m.group(1) if m else "1"
                    if sid not in groups: groups[sid] = []; sids.append(sid)
                    groups[sid].append(txt + "$" + self._fix(href))
                for sid in sids:
                    if groups[sid]: fs.append(f"线路{len(fs)+1}"); us.append("#".join(groups[sid]))
            if fs: break
        return fs, us

    def _step_xpath(self, tok):
        # 简单选择器片段：tag / .cls / #id / [attr] / [attr=v] 可组合
        m = re.match(r"^([A-Za-z][\w-]*|\*)?", tok)
        tag = (m.group(1) or "") if m else ""
        rest = tok[len(tag):] if tag else tok
        conds = []
        while rest:
            if rest[0] == ".":
                m = re.match(r"^\.([\w-]+)", rest)
                if not m:
                    break
                conds.append("contains(concat(' ', normalize-space(@class), ' '), ' %s ')" % m.group(1))
                rest = rest[m.end():]
            elif rest[0] == "#":
                m = re.match(r"^#([\w-]+)", rest)
                if not m:
                    break
                conds.append("@id='%s'" % m.group(1))
                rest = rest[m.end():]
            elif rest[0] == "[":
                m = re.match(r"^\[([\w-]+)(?:([~|^$*]?=)\"?([^\]\"]*)\"?)?\]", rest)
                if not m:
                    break
                attr, op, val = m.group(1), m.group(2), m.group(3)
                if op == "=":
                    conds.append("@%s='%s'" % (attr, val))
                elif op:
                    conds.append("contains(@%s, '%s')" % (attr, val))
                else:
                    conds.append("@%s" % attr)
                rest = rest[m.end():]
            else:
                break
        name = tag if tag and tag != "*" else ""
        if conds:
            return (name or "*") + "[" + " and ".join(conds) + "]"
        return name or "*"

    def _css_to_xpath(self, sel):
        # 迷你 CSS → XPath（后代/子代/逗号分组），不依赖 cssselect 包
        groups = []
        for chunk in str(sel).split(","):
            chunk = " ".join(chunk.split())
            if not chunk:
                continue
            path = ""
            pending = ""
            for tok in chunk.split():
                if tok == ">":
                    pending = "child::"
                    continue
                step = self._step_xpath(tok)
                if not path:
                    path = "descendant-or-self::" + step
                else:
                    path += "/" + (pending or "descendant::") + step
                pending = ""
            if path:
                groups.append(path)
        if not groups:
            raise ValueError("empty css selector")
        return " | ".join(groups)

    def _sel(self, root, sel):
        if not sel or root is None:
            return []
        try:
            return root.xpath(self._css_to_xpath(sel))
        except Exception:
            return []

    def _one(self, root, sel):
        els = self._sel(root, sel)
        return els[0] if els else None

    def _attr(self, el, *names):
        if el is None:
            return ""
        for n in names:
            v = el.get(n)
            if v:
                return v.strip()
        return ""


    def _list_sel(self, html, item_sel, link_sel, title_sel, pic_sel):
        tree = etree.HTML(html or "")
        out = []
        seen = set()
        if not item_sel:
            return out
        for row in self._sel(tree, item_sel):
            try:
                a = self._one(row, link_sel) if link_sel else row
                if a is None:
                    continue
                href = self._attr(a, "href")
                name = ""
                tel = self._one(row, title_sel) if title_sel else None
                if tel is not None:
                    # 标题元素的 title 属性通常是真实片名（文本可能是「更新HD」角标）
                    name = (self._attr(tel, "title") or self._text(tel)).strip()
                if not name:
                    name = self._text(a).strip() or self._attr(a, "title")
                if not name:
                    # 纯图片卡片：标题在 img[alt]
                    img0 = a.xpath(".//img[@alt]")[0] if a is not None else None
                    if img0 is None and row is not None:
                        imgs = row.xpath(".//img[@alt]")
                        img0 = imgs[0] if imgs else None
                    name = (img0.get("alt") or "").strip() if img0 is not None else ""
                if not href or not name or href.startswith("#") or href.startswith("javascript"):
                    continue
                pic = ""
                if pic_sel:
                    pic = self._attr(self._one(row, pic_sel),
                                     "data-src", "data-original", "data-background",
                                     "content", "src", "href")
                remark = self._text(self._one(row, ".note, .remarks, .tag, .tips")).strip()
                key = href.split("#")[0]
                if key in seen:
                    continue
                seen.add(key)
                m2 = re.search(r"(?:index|detail)?(\d+)\.html", href) or re.search(r"/(\d+)/?$", href)
                out.append({"vod_id": (m2.group(1) if m2 else href), "vod_name": name,
                            "vod_pic": self._fix(pic), "vod_remarks": remark})
            except Exception:
                continue
        return out

    def _list(self, html):
        out = self._list_sel(html, self.item_sel, self.link_sel,
                             self.title_sel, self.pic_sel)
        if not out and getattr(self, "item_sel2", ""):
            out = self._list_sel(html, self.item_sel2, getattr(self, "link_sel2", ""),
                                 getattr(self, "title_sel2", ""), getattr(self, "pic_sel2", ""))
        if not out and getattr(self, "cf_blocked", False):
            # Cloudflare 挑战页拦截：列表里直接给出诊断条目（真机可见，不用猜卡在哪）
            out = [{"vod_id": self.host + "/",
                    "vod_name": "诊断：请求被 Cloudflare 挑战页拦截（Just a moment），换手机UA仍失败",
                    "vod_pic": "", "vod_remarks": "诊断",
                    "vod_content": "站点开启了 Cloudflare 防护，当前网络无法通过人机验证。"
                                   "可稍后重试、更换网络，或改用「Cloudflare 挑战站」模板（带指纹回退）。"}]
        return out

    def homeContent(self, filter): return {"class": self.categories, "list": self._list(self._get(self.host)), "filters": {}}
    def homeVideoContent(self): return {"list": self._list(self._get(self.host))}
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1; html = self._get(self.host + self.cat_url.format(id=tid, page=pg)); items = self._list(html); limit = len(items) or 20; pagecount = self._pagecount(html, pg)
        return {"page": pg, "pagecount": pagecount, "limit": limit, "total": 0, "list": items}
    def detailContent(self, ids):
        out = []
        for vid in ids:
            try:
                tree = etree.HTML(self._get(self.host + self.detail_url.format(vid=vid))); name = ""
                if self.det_name_sel:
                    t0 = self._one(tree, self.det_name_sel)
                    if t0 is not None:
                        name = self._text(t0)
                if not name:
                    name = self._text(tree.xpath("//h1 | //h2")[0]) if tree.xpath("//h1 | //h2") else str(vid)
                pic = self._fix((tree.xpath('//div[contains(@class,"pic")]//img/@data-original') or tree.xpath('//div[contains(@class,"pic")]//img/@data-src') or tree.xpath('//img/@data-original') or tree.xpath('//img/@data-src') or tree.xpath('//meta[@property="og:image"]/@content') or tree.xpath('//*[@data-original]/@data-original') or tree.xpath('//*[@data-src]/@data-src') or tree.xpath('//*[@data-background]/@data-background') or tree.xpath('//div[contains(@class,"pic")]//img/@src') or tree.xpath('//img/@src') or [""])[0])
                fs, us = self._lines(tree)
                out.append({"vod_id": str(vid), "vod_name": name, "vod_pic": pic, "vod_play_from": "$$$".join(fs), "vod_play_url": "$$$".join(us)})
            except Exception: continue
        return {"list": out}
    def searchContent(self, key, quick, pg="1"):
        try: return {"list": self._list(self._get(self.host + self.search_url.format(key=quote(key), page=pg))), "page": int(pg)}
        except Exception: return {"list": [], "page": int(pg)}
    def playerContent(self, flag, id, vipFlags):
        url = self._resolve_media(id)
        return {"parse": 0 if self._is_media(url) else 1, "url": url, "header": json.dumps(self.headers)}
