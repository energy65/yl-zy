#!/usr/bin/python
import json
import re
from urllib.parse import urljoin, urlparse, quote
import requests
from lxml import etree
from base.spider import Spider

class Spider(Spider):
    def getName(self): return "feikuai.in"
    def init(self, extend=""):
        self.name = "feikuai.in"
        self.host = "https://feikuai.in"
        self.api = self.host + "/api.php/provide/vod/"
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Referer": self.host + "/"}
        self.categories = [{"type_id": "1", "type_name": "电影"}, {"type_id": "2", "type_name": "剧集"}, {"type_id": "3", "type_name": "综艺"}, {"type_id": "4", "type_name": "动漫"}, {"type_id": "6", "type_name": "喜剧片"}, {"type_id": "7", "type_name": "动作片"}, {"type_id": "8", "type_name": "科幻片"}, {"type_id": "9", "type_name": "爱情片"}, {"type_id": "10", "type_name": "战争片"}, {"type_id": "11", "type_name": "恐怖片"}, {"type_id": "12", "type_name": "剧情片"}, {"type_id": "13", "type_name": "内地剧"}, {"type_id": "14", "type_name": "港台剧"}, {"type_id": "15", "type_name": "日韩剧"}, {"type_id": "16", "type_name": "欧美剧"}, {"type_id": "20", "type_name": "大陆综艺"}, {"type_id": "21", "type_name": "港台综艺"}, {"type_id": "22", "type_name": "欧美综艺"}, {"type_id": "23", "type_name": "日韩综艺"}, {"type_id": "24", "type_name": "其它综艺"}, {"type_id": "25", "type_name": "大陆动漫"}, {"type_id": "26", "type_name": "港台动漫"}, {"type_id": "27", "type_name": "日韩动漫"}, {"type_id": "28", "type_name": "欧美动漫"}, {"type_id": "29", "type_name": "其它动漫"}, {"type_id": "30", "type_name": "其它"}, {"type_id": "31", "type_name": "其它剧"}, {"type_id": "32", "type_name": "短剧"}, {"type_id": "33", "type_name": "幕间"}, {"type_id": "34", "type_name": "记录"}]
        self.session = requests.Session(); self.session.headers.update(self.headers)

    def _get(self, url):
        try:
            r = self.session.get(url, headers=self.headers, timeout=15, verify=False, proxies=self.session.proxies or None); r.encoding = r.apparent_encoding or "utf-8"; return r.text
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
    def _resolve_media(self, url, depth=0):
        url = self._fix(url)
        if self._is_media(url): return self._probe_media(url) or url
        if depth > 3: return ""
        body = self._get(url).replace("\/", "/")
        m = re.search(r'player_(?:aaaa|data|json|url|config)\s*=\s*\{', body)
        if m:
            try:
                value = json.JSONDecoder().raw_decode(body, m.end() - 1)[0].get("url", "")
                if value: return self._resolve_media(urljoin(url, value), depth + 1)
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
        order = [self.line_mode] if self.line_mode in ("panel", "tab", "sid") else []
        order += [m for m in ("panel", "tab", "sid") if m not in order]
        for mode in order:
            if mode == "panel":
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
    def _json(self, url, params=None):
        try: return self.session.get(url, params=params or {}, headers=self.headers, timeout=15, verify=False, proxies=self.session.proxies or None).json()
        except Exception: return {}
    def _item(self, v): return {"vod_id": str(v.get("vod_id", "")), "vod_name": v.get("vod_name", ""), "vod_pic": self._fix(v.get("vod_pic", ""))}
    def homeContent(self, filter):
        d = self._json(self.api, {"ac": "list"}); return {"class": d.get("class", []), "list": [], "filters": {}}
    def homeVideoContent(self):
        d = self._json(self.api, {"ac": "detail", "pg": 1}); items = d.get("list", [])
        return {"list": [self._item(v) for v in items]}
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1; d = self._json(self.api, {"ac": "detail", "t": tid, "pg": pg})
        return {"page": pg, "pagecount": int(d.get("pagecount", 1) or 1), "limit": int(d.get("limit", 20) or 20), "total": int(d.get("total", 0) or 0), "list": [self._item(v) for v in d.get("list", [])]}
    def detailContent(self, ids):
        d = self._json(self.api, {"ac": "detail", "ids": ids[0] if isinstance(ids, list) else ids}); out = []
        for v in d.get("list", []): out.append({**self._item(v), "vod_play_from": v.get("vod_play_from", ""), "vod_play_url": v.get("vod_play_url", "")})
        return {"list": out}
    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1; d = self._json(self.api, {"ac": "detail", "wd": key, "pg": pg}); items = d.get("list", [])
        if not items: items = self._json(self.api, {"ac": "list", "wd": key, "pg": pg}).get("list", [])
        return {"page": pg, "list": [self._item(v) for v in items]}
    def playerContent(self, flag, id, vipFlags):
        url = self._resolve_media(id)
        return {"parse": 0 if self._is_media(url) else 1, "url": url, "header": json.dumps(self.headers)}
