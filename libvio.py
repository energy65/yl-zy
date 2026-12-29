# -*- coding: utf-8 -*-
"""
@header({
  searchable: 1,
  filterable: 1,
  quickSearch: 1,
  title: 'LIBVIO',
  lang: 'hipy',
})
"""
import re
import json
import time
import base64
import hashlib
from urllib.parse import quote, unquote
from base.spider import Spider as BaseSpider

try:
    import requests
except Exception:
    requests = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

CHROME_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

AREA_WORDS = [
    '中国大陆', '中国香港', '中国台湾', '中国', '大陆', '香港', '台湾', '美国', '法国', '英国', '日本',
    '韩国', '德国', '泰国', '印度', '意大利', '西班牙', '加拿大', '新加坡', '其他', '其它', '内地', '港台',
]


class Spider(BaseSpider):
    def init(self, extend=""):
        self.host_list = [
            "https://www.libviohd.com",
            "https://www.libvio.io",
            "https://www.libvio.to",
            "https://libvio.host",
        ]
        self.host = self.host_list[0]
        self.host_index = 0
        self._sessions = {}
        self._host_cookie = {}
        self._pow_cache = {}
        self.wx_text = "微信公众号：源力软件汇"
        self.base_headers = {
            "User-Agent": CHROME_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
        self.headers = dict(self.base_headers)
        self.headers["Referer"] = self.host + "/"

    def getName(self):
        return 'LIBVIO'

    def homeContent(self, filter):
        classes = [
            {'type_id': '1', 'type_name': '电影'},
            {'type_id': '2', 'type_name': '电视剧'},
            {'type_id': '4', 'type_name': '动漫'},
            {'type_id': '3', 'type_name': '综艺'},
            {'type_id': '15', 'type_name': '日韩'},
            {'type_id': '16', 'type_name': '欧美'},
        ]
        return {"class": classes, "filters": self._get_filters()}

    def homeVideoContent(self):
        html = self._fetch('/')
        return {"list": self._parse_video_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._to_page(pg)
        tid = str(tid)
        extend = extend if isinstance(extend, dict) else {}
        if filter and isinstance(filter, dict) and not extend:
            extend = filter

        class_val = str(extend.get('class') or extend.get('type') or '').strip()
        area_val = str(extend.get('area') or '').strip()
        lang_val = str(extend.get('lang') or '').strip()
        year_val = str(extend.get('year') or '').strip()
        by_val = str(extend.get('by') or extend.get('sort') or '').strip()

        if class_val or area_val or lang_val or year_val or by_val:
            url = self._show_url(tid, area_val, by_val, class_val, lang_val, page, year_val)
        elif page <= 1:
            url = '/type/{}.html'.format(tid)
        else:
            url = '/type/{}-{}.html'.format(tid, page)

        html = self._fetch(url)
        items = self._parse_video_list(html)
        return {"list": items, "page": page, "pagecount": self._page_count(html, items, page),
                "limit": 24, "total": 99999}

    def detailContent(self, ids):
        result = {"list": []}
        vid = str(ids[0]) if ids else ''
        if not vid:
            return result
        try:
            html = self._fetch('/detail/{}.html'.format(vid))
            if not html:
                return result

            vod_name = ''
            m_name = re.search(r'<h1[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h1>', html, re.S)
            if m_name:
                vod_name = self._clean(m_name.group(1))
            if not vod_name:
                m_name = re.search(r'<title>([^<]+)</title>', html)
                if m_name:
                    vod_name = m_name.group(1).strip().split('-')[0].strip()

            vod_pic = ''
            for pat in (r'<img[^>]*id="js-poster-img"[^>]*data-original="([^"]+)"',
                        r'<img[^>]*data-original="([^"]+)"',
                        r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"'):
                m_pic = re.search(pat, html)
                if m_pic:
                    vod_pic = m_pic.group(1).strip()
                    break

            vod_director = self._spec_value(html, '导演')
            if not vod_director:
                m_dir = re.search(r'导演[：:]\s*(.*?)</p>', html, re.S)
                if m_dir:
                    vod_director = self._clean(m_dir.group(1))
            vod_actor = self._spec_value(html, '主演')
            if not vod_actor:
                m_act = re.search(r'主演[：:]\s*(.*?)</p>', html, re.S)
                if m_act:
                    vod_actor = self._clean(m_act.group(1))
            vod_actor = self._join_names(vod_actor)
            vod_director = self._join_names(vod_director)

            eyebrow = re.search(r'<div[^>]*class="[^"]*vod-eyebrow[^"]*"[^>]*>(.*?)</div>', html, re.S)
            eyebrow_html = eyebrow.group(1) if eyebrow else ''

            vod_year = ''
            vod_area = ''
            vod_remarks = ''
            if eyebrow_html:
                items = [self._clean(x) for x in re.findall(
                    r'<span[^>]*class="[^"]*vod-eyebrow__item[^"]*"[^>]*>(.*?)</span>', eyebrow_html, re.S)]
                items = [x for x in items if x]
                for it in items:
                    if not vod_year and re.match(r'^(19|20)\d{2}$', it):
                        vod_year = it
                    elif not vod_area and any(w in it for w in AREA_WORDS):
                        vod_area = it
                    if not vod_remarks and '集' in it:
                        vod_remarks = it
            if not vod_year:
                for y in re.findall(r'(19\d{2}|20\d{2})', html):
                    if 1900 < int(y) < 2100:
                        vod_year = y
                        break

            vod_type = ''
            tags = [self._clean(x) for x in re.findall(
                r'<span[^>]*class="[^"]*vod-tag[^"]*"[^>]*>(.*?)</span>', html, re.S)]
            tags = [t for t in tags if t]
            if tags:
                vod_type = ','.join(tags)
            if not vod_type:
                m_type = re.search(r'类型[：:]\s*(.*?)</p>', html, re.S)
                if m_type:
                    vod_type = self._clean(m_type.group(1)).replace(' ', ',')
            if not vod_remarks:
                m_rem = re.search(r'<span[^>]*class="[^"]*pic-text[^"]*"[^>]*>([^<]+)</span>', html)
                if m_rem:
                    vod_remarks = m_rem.group(1).strip()

            vod_content = ''
            for pat in (r'class="[^"]*detail-sketch[^"]*"[^>]*>(.*?)</span>',
                        r'class="[^"]*detail-content[^"]*"[^>]*>(.*?)</span>',
                        r'<meta[^>]*name="description"[^>]*content="([^"]+)"'):
                m_desc = re.search(pat, html, re.S)
                if m_desc:
                    vod_content = self._clean(m_desc.group(1))
                    if vod_content:
                        break
            vod_content = self.wx_text + '\n\n' + vod_content if vod_content else self.wx_text

            play_from, play_url = self._parse_playlist(html, vid)

            result['list'].append({
                "vod_id": vid,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_director": vod_director,
                "vod_actor": vod_actor,
                "vod_year": vod_year,
                "vod_area": vod_area,
                "vod_type": vod_type,
                "vod_remarks": vod_remarks,
                "vod_content": vod_content,
                "vod_play_from": '$$$'.join(play_from),
                "vod_play_url": '$$$'.join(play_url),
            })
        except Exception as e:
            print('detailContent error: {}'.format(e))
        return result

    def playerContent(self, flag, id, vipFlags):
        result = {"parse": 0, "playUrl": "", "url": "", "header": ""}
        parts = str(id).split('__')
        if len(parts) != 3:
            return result
        vid, sid, nid = parts[0], parts[1], parts[2]
        play_page = '/w/{}-{}-{}.html'.format(vid, sid, nid)
        # 非直链源解析用的 token 是一次性的，失败时重新取播放页再试一次
        for _ in range(2):
            try:
                html = self._fetch(play_page)
                if not html:
                    continue

                m_pa = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>', html, re.S)
                if not m_pa:
                    m_pa = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>', html, re.S)
                if not m_pa:
                    m_pa = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*;', html, re.S)
                if not m_pa:
                    continue
                try:
                    pa = json.loads(m_pa.group(1))
                except Exception:
                    continue

                purl = str(pa.get('url') or '')
                pfrom = str(pa.get('from') or '')
                enc = str(pa.get('encrypt') or '')
                if purl and enc == '1':
                    purl = unquote(purl)
                elif purl and enc == '2':
                    try:
                        purl = unquote(base64.b64decode(purl).decode('utf-8', 'ignore'))
                    except Exception:
                        pass
                if not purl:
                    continue

                if not purl.startswith('http'):
                    purl = self._resolve_play_url(purl, pfrom) or ''
                if purl:
                    result["url"] = purl
                    result["parse"] = 0
                    result["header"] = json.dumps({"User-Agent": CHROME_UA, "Referer": self.host + "/"})
                    return result
            except Exception as e:
                print('playerContent error: {}'.format(e))
        return result

    def searchContent(self, key, quick, pg="1"):
        return self.searchContentPage(key, quick, pg)

    def searchContentPage(self, key, quick, pg):
        page = self._to_page(pg)
        url = '/search/-------------.html?wd={}&page={}'.format(quote(key), page)
        html = self._fetch(url)
        items = self._parse_video_list(html)
        pagecount = self._page_count(html, items, page)
        if pagecount == page and items:
            pagecount = page + 1
        return {"list": items, "page": page, "pagecount": pagecount, "limit": 20, "total": 99999}

    def localProxy(self, param=''):
        return {}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    # ------------------------------------------------------------------ 网络层

    def _session(self, host):
        s = self._sessions.get(host)
        if s is None:
            s = requests.Session()
            self._sessions[host] = s
        return s

    def _solve_pow(self, body):
        m = re.search(
            r'var\s+TS\s*=\s*"(\d+)"\s*,\s*SIG\s*=\s*"([0-9a-fA-F]+)"\s*,\s*DIFF\s*=\s*"([0-9a-fA-F]+)"\s*,\s*MODE\s*=\s*"(\w+)"',
            body)
        if not m:
            return ''
        ts, sig, diff, mode = m.groups()
        cache_key = '{}_{}'.format(ts, sig)
        if cache_key in self._pow_cache:
            return self._pow_cache[cache_key]
        target = diff.lower()
        nonce = -1
        for i in range(5000000):
            if hashlib.sha256((sig + str(i)).encode('utf-8')).hexdigest().startswith(target):
                nonce = i
                break
        if nonce < 0:
            return ''
        cookie = '__cdn_pow={}_{}_{}_{}'.format(ts, mode, nonce, sig)
        self._pow_cache[cache_key] = cookie
        return cookie

    def _request(self, url, referer=None, data=None, timeout=20):
        if requests is None:
            return ''
        host = ''
        for h in self.host_list:
            if url.startswith(h):
                host = h
                break
        if not host:
            host = self.host

        session = self._session(host)
        headers = dict(self.base_headers)
        headers["Referer"] = referer or (host + "/")
        if data is not None:
            headers["Accept"] = "*/*"
            headers["Content-Type"] = "application/json"
            headers["Origin"] = host
            headers["sec-fetch-dest"] = "empty"
            headers["sec-fetch-mode"] = "cors"
            headers["sec-fetch-site"] = "same-origin"
            headers.pop("Upgrade-Insecure-Requests", None)
        else:
            headers["sec-fetch-dest"] = "document"
            headers["sec-fetch-mode"] = "navigate"
            headers["sec-fetch-site"] = "same-origin" if referer else "none"
            headers["sec-fetch-user"] = "?1"

        tries = 0
        fails = 0
        while tries < 8 and fails < 3:
            tries += 1
            try:
                if data is None:
                    r = session.get(url, headers=headers, timeout=timeout, verify=False)
                else:
                    r = session.post(url, data=data, headers=headers, timeout=timeout, verify=False)
            except Exception:
                fails += 1
                time.sleep(0.5)
                continue

            text = r.text or ''
            # CDN 的 JS 工作量证明质询：算出 cookie 后由会话携带重试
            if 'var TS' in text and 'SIG' in text:
                solved = self._solve_pow(text)
                if not solved:
                    return ''
                self._host_cookie[host] = solved
                try:
                    name, value = solved.split("=", 1)
                    session.cookies.set(name, value, domain=self._host_name(host), path="/")
                except Exception:
                    pass
                continue
            if r.status_code == 200 and text and 'browser verification required' not in text:
                return text
            if r.status_code in (404, 410):
                return ''
            fails += 1
            # 被 CDN 拦截的 POST：先 GET 一次同源页面换取放行 cookie 再重试
            if data is not None and referer:
                try:
                    prime = dict(self.base_headers)
                    prime["Referer"] = host + "/"
                    prime["sec-fetch-dest"] = "document"
                    prime["sec-fetch-mode"] = "navigate"
                    prime["sec-fetch-site"] = "same-origin"
                    prime["sec-fetch-user"] = "?1"
                    session.get(referer, headers=prime, timeout=timeout, verify=False)
                except Exception:
                    pass
            time.sleep(0.4)
        return ''

    @staticmethod
    def _host_name(host):
        return host.split("//")[-1].split("/")[0]

    def _fetch(self, path):
        if not path:
            return ''
        if path.startswith('http'):
            return self._request(path)
        total = len(self.host_list)
        for i in range(total):
            idx = (self.host_index + i) % total
            host = self.host_list[idx]
            text = self._request(host + path, referer=host + '/')
            if text:
                if idx != self.host_index:
                    self.host_index = idx
                    self.host = host
                    self.headers["Referer"] = host + '/'
                return text
        return ''

    def _resolve_play_url(self, raw, pfrom=''):
        paths = []
        if pfrom:
            js = self._fetch('/static/player/{}.js'.format(pfrom))
            if js:
                m = re.search(r'src="(/vid/[^"?]+)\?', js)
                if m:
                    paths.append(m.group(1))
        for p in ('/vid/yd.php', '/vid/plyr/vr2.php', '/vid/plyr/index3.php', '/vid/ty4.php'):
            if p not in paths:
                paths.append(p)

        for p in paths:
            page_path = '{}?url={}'.format(p, quote(raw, safe=''))
            page = self._fetch(page_path)
            if not page:
                continue
            m = re.search(r'window\.LIBVIO_CFG\s*=\s*(\{[\s\S]*?\});', page)
            if not m:
                continue
            try:
                cfg = json.loads(m.group(1))
            except Exception:
                continue
            api = cfg.get('parseUrl') or ''
            if not api:
                continue
            body = json.dumps({
                "url": cfg.get('rawUrl') or raw,
                "ep": cfg.get('ep') or 'direct',
            })
            text = self._request(self.host + api, referer=self.host + page_path, data=body.encode('utf-8'),
                                 timeout=25)
            if not text:
                continue
            try:
                j = json.loads(text)
            except Exception:
                continue
            url = str(j.get('url') or '')
            if url.startswith('http'):
                return url
        return ''

    # ------------------------------------------------------------------ 解析层

    def _show_url(self, tid, area, by, genre, lang, page, year):
        fields = [tid, area, by, genre, lang, '', '', '', str(page), '', '', year]
        return '/show/' + '-'.join(fields) + '.html'

    def _page_count(self, html, items, page):
        m = re.search(r'class="[^"]*active num[^"]*"[^>]*>\s*<a>\s*\d+\s*/\s*(\d+)\s*</a>', html)
        if m:
            return int(m.group(1))
        return page + 1 if len(items) >= 10 else page

    def _join_names(self, text):
        parts = [x.strip() for x in str(text or '').split(',')]
        return ','.join([x for x in parts if x])

    def _clean(self, text):
        if not text:
            return ''
        text = re.sub(r'<[^>]+>', ' ', text)
        text = text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&quot;', '"')
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def _spec_value(self, html, label):
        m = re.search(r'<dt>\s*{}\s*</dt>\s*<dd>(.*?)</dd>'.format(label), html, re.S)
        if m:
            return self._clean(m.group(1))
        return ''

    def _parse_playlist(self, html, vid):
        tab_map = {}
        tab_order = []
        locked = set()
        for sid, inner in re.findall(
                r'<button[^>]*class="[^"]*detail-source-tab[^"]*"[^>]*data-sid="([^"]*)"[^>]*>(.*?)</button>',
                html, re.S):
            if sid not in tab_order:
                tab_order.append(sid)
            # 带锁图标的线路需要登录，播放页不会下发播放地址
            if '<svg' in inner.lower():
                locked.add(sid)
                continue
            clean = self._clean(inner)
            if clean:
                tab_map[sid] = clean

        groups = {}
        order = []
        seen = set()
        for m in re.finditer(r'<a[^>]*href="[^"]*/w/\d+-(\d+)-(\d+)\.html"[^>]*>(.*?)</a>', html, re.S):
            sid, nid, inner = m.group(1), m.group(2), m.group(3)
            if (sid, nid) in seen or sid in locked:
                continue
            # 封面链接（内含图片且无文字）不是选集项，跳过
            has_img = '<img' in inner.lower()
            text_name = self._clean(inner)
            name = ''
            if not has_img:
                mt = re.search(r'title="([^"]+)"', m.group(0))
                if mt:
                    name = mt.group(1).strip()
            if not name:
                name = text_name
            if not name:
                continue
            seen.add((sid, nid))
            if sid not in groups:
                groups[sid] = []
                order.append(sid)
            groups[sid].append((nid, name))

        play_from = []
        play_url = []
        ordered = [s for s in tab_order if s in groups]
        ordered += [s for s in order if s not in tab_order]
        for sid in ordered:
            eps = groups.get(sid) or []
            if not eps:
                continue
            items = ['{}${}__{}__{}'.format(name, vid, sid, nid) for nid, name in eps]
            play_from.append(tab_map.get(sid) or '线路{}'.format(sid))
            play_url.append('#'.join(items))
        return play_from, play_url

    def _parse_video_list(self, html):
        videos = []
        seen = set()
        if not html:
            return videos
        try:
            for m in re.finditer(r'<a[^>]*class="[^"]*stui-vodlist__thumb[^"]*"[^>]*>', html):
                tag = m.group(0)
                m_href = re.search(r'href="([^"]+)"', tag)
                if not m_href:
                    continue
                m_vid = re.search(r'/detail/(\d+)\.html', m_href.group(1))
                if not m_vid:
                    continue
                vid = m_vid.group(1)
                if vid in seen:
                    continue
                m_title = re.search(r'title="([^"]*)"', tag)
                title = m_title.group(1).strip() if m_title else ''
                m_pic = re.search(r'data-original="([^"]*)"', tag)
                pic = m_pic.group(1).strip() if m_pic else ''
                tail = html[m.end():m.end() + 900]
                m_rem = re.search(r'class="[^"]*pic-text[^"]*"[^>]*>([^<]+)<', tail)
                remarks = m_rem.group(1).strip() if m_rem else ''
                if not title:
                    continue
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remarks,
                })

            if not videos:
                for href, title, pic in re.findall(
                        r'<a[^>]*href="(/detail/\d+\.html)"[^>]*title="([^"]*)"[^>]*data-original="([^"]+)"',
                        html, re.S):
                    m_vid = re.search(r'/detail/(\d+)\.html', href)
                    if not m_vid:
                        continue
                    vid = m_vid.group(1)
                    if vid in seen or not title.strip():
                        continue
                    seen.add(vid)
                    videos.append({
                        "vod_id": vid,
                        "vod_name": title.strip(),
                        "vod_pic": pic.strip(),
                        "vod_remarks": "",
                    })
        except Exception as e:
            print('_parse_video_list error: {}'.format(e))
        return videos

    @staticmethod
    def _to_page(pg):
        try:
            page = int(str(pg).strip())
        except Exception:
            page = 1
        return page if page > 0 else 1

    def _get_filters(self):
        return {
            "1": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "喜剧", "v": "喜剧"}, {"n": "爱情", "v": "爱情"}, {"n": "恐怖", "v": "恐怖"}, {"n": "动作", "v": "动作"}, {"n": "科幻", "v": "科幻"}, {"n": "剧情", "v": "剧情"}, {"n": "战争", "v": "战争"}, {"n": "警匪", "v": "警匪"}, {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"}, {"n": "奇幻", "v": "奇幻"}, {"n": "武侠", "v": "武侠"}, {"n": "冒险", "v": "冒险"}, {"n": "枪战", "v": "枪战"}, {"n": "悬疑", "v": "悬疑"}, {"n": "惊悚", "v": "惊悚"}, {"n": "经典", "v": "经典"}, {"n": "青春", "v": "青春"}, {"n": "文艺", "v": "文艺"}, {"n": "微电影", "v": "微电影"}, {"n": "古装", "v": "古装"}, {"n": "历史", "v": "历史"}, {"n": "运动", "v": "运动"}, {"n": "农村", "v": "农村"}, {"n": "儿童", "v": "儿童"}, {"n": "网络电影", "v": "网络电影"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "中国大陆", "v": "中国大陆"}, {"n": "中国香港", "v": "中国香港"}, {"n": "中国台湾", "v": "中国台湾"}, {"n": "美国", "v": "美国"}, {"n": "法国", "v": "法国"}, {"n": "英国", "v": "英国"}, {"n": "日本", "v": "日本"}, {"n": "韩国", "v": "韩国"}, {"n": "德国", "v": "德国"}, {"n": "泰国", "v": "泰国"}, {"n": "印度", "v": "印度"}, {"n": "意大利", "v": "意大利"}, {"n": "西班牙", "v": "西班牙"}, {"n": "加拿大", "v": "加拿大"}, {"n": "其他", "v": "其他"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "法语", "v": "法语"}, {"n": "德语", "v": "德语"}, {"n": "其它", "v": "其它"}]},
            ],
            "2": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "古装", "v": "古装"}, {"n": "战争", "v": "战争"}, {"n": "青春偶像", "v": "青春偶像"}, {"n": "喜剧", "v": "喜剧"}, {"n": "家庭", "v": "家庭"}, {"n": "犯罪", "v": "犯罪"}, {"n": "动作", "v": "动作"}, {"n": "奇幻", "v": "奇幻"}, {"n": "剧情", "v": "剧情"}, {"n": "历史", "v": "历史"}, {"n": "经典", "v": "经典"}, {"n": "乡村", "v": "乡村"}, {"n": "情景", "v": "情景"}, {"n": "商战", "v": "商战"}, {"n": "网剧", "v": "网剧"}, {"n": "其他", "v": "其他"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "中国大陆", "v": "中国大陆"}, {"n": "中国台湾", "v": "中国台湾"}, {"n": "中国香港", "v": "中国香港"}, {"n": "韩国", "v": "韩国"}, {"n": "日本", "v": "日本"}, {"n": "美国", "v": "美国"}, {"n": "泰国", "v": "泰国"}, {"n": "英国", "v": "英国"}, {"n": "新加坡", "v": "新加坡"}, {"n": "其他", "v": "其他"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "其它", "v": "其它"}]},
            ],
            "3": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "选秀", "v": "选秀"}, {"n": "情感", "v": "情感"}, {"n": "访谈", "v": "访谈"}, {"n": "播报", "v": "播报"}, {"n": "旅游", "v": "旅游"}, {"n": "音乐", "v": "音乐"}, {"n": "美食", "v": "美食"}, {"n": "纪实", "v": "纪实"}, {"n": "曲艺", "v": "曲艺"}, {"n": "生活", "v": "生活"}, {"n": "游戏互动", "v": "游戏互动"}, {"n": "财经", "v": "财经"}, {"n": "求职", "v": "求职"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "内地", "v": "内地"}, {"n": "港台", "v": "港台"}, {"n": "日韩", "v": "日韩"}, {"n": "欧美", "v": "欧美"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "其它", "v": "其它"}]},
            ],
            "4": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "情感", "v": "情感"}, {"n": "科幻", "v": "科幻"}, {"n": "热血", "v": "热血"}, {"n": "推理", "v": "推理"}, {"n": "搞笑", "v": "搞笑"}, {"n": "冒险", "v": "冒险"}, {"n": "萝莉", "v": "萝莉"}, {"n": "校园", "v": "校园"}, {"n": "动作", "v": "动作"}, {"n": "机战", "v": "机战"}, {"n": "运动", "v": "运动"}, {"n": "战争", "v": "战争"}, {"n": "少年", "v": "少年"}, {"n": "少女", "v": "少女"}, {"n": "社会", "v": "社会"}, {"n": "原创", "v": "原创"}, {"n": "亲子", "v": "亲子"}, {"n": "益智", "v": "益智"}, {"n": "励志", "v": "励志"}, {"n": "其他", "v": "其他"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "中国", "v": "中国"}, {"n": "日本", "v": "日本"}, {"n": "欧美", "v": "欧美"}, {"n": "其他", "v": "其他"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "其它", "v": "其它"}]},
            ],
            "15": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "古装", "v": "古装"}, {"n": "战争", "v": "战争"}, {"n": "青春偶像", "v": "青春偶像"}, {"n": "喜剧", "v": "喜剧"}, {"n": "家庭", "v": "家庭"}, {"n": "犯罪", "v": "犯罪"}, {"n": "动作", "v": "动作"}, {"n": "奇幻", "v": "奇幻"}, {"n": "剧情", "v": "剧情"}, {"n": "历史", "v": "历史"}, {"n": "经典", "v": "经典"}, {"n": "乡村", "v": "乡村"}, {"n": "情景", "v": "情景"}, {"n": "商战", "v": "商战"}, {"n": "网剧", "v": "网剧"}, {"n": "惊悚", "v": "惊悚"}, {"n": "其他", "v": "其他"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "日本", "v": "日本"}, {"n": "韩国", "v": "韩国"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "其它", "v": "其它"}]},
            ],
            "16": [
                {"key": "class", "name": "剧情", "value": [{"n": "全部", "v": ""}, {"n": "古装", "v": "古装"}, {"n": "战争", "v": "战争"}, {"n": "青春偶像", "v": "青春偶像"}, {"n": "喜剧", "v": "喜剧"}, {"n": "家庭", "v": "家庭"}, {"n": "犯罪", "v": "犯罪"}, {"n": "动作", "v": "动作"}, {"n": "奇幻", "v": "奇幻"}, {"n": "剧情", "v": "剧情"}, {"n": "历史", "v": "历史"}, {"n": "经典", "v": "经典"}, {"n": "乡村", "v": "乡村"}, {"n": "情景", "v": "情景"}, {"n": "商战", "v": "商战"}, {"n": "网剧", "v": "网剧"}, {"n": "其他", "v": "其他"}]},
                {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}, {"n": "美国", "v": "美国"}, {"n": "英国", "v": "英国"}, {"n": "德国", "v": "德国"}, {"n": "加拿大", "v": "加拿大"}, {"n": "其他", "v": "其他"}]},
                {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"}, {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"}, {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"}, {"n": "2014", "v": "2014"}, {"n": "2013", "v": "2013"}, {"n": "2012", "v": "2012"}, {"n": "2011", "v": "2011"}, {"n": "2010", "v": "2010"}, {"n": "2009", "v": "2009"}, {"n": "2008", "v": "2008"}, {"n": "2007", "v": "2007"}, {"n": "2006", "v": "2006"}, {"n": "2005", "v": "2005"}, {"n": "2004", "v": "2004"}, {"n": "2003", "v": "2003"}, {"n": "2002", "v": "2002"}, {"n": "2001", "v": "2001"}, {"n": "1999", "v": "1999"}, {"n": "1998", "v": "1998"}]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}, {"n": "国语", "v": "国语"}, {"n": "英语", "v": "英语"}, {"n": "粤语", "v": "粤语"}, {"n": "闽南语", "v": "闽南语"}, {"n": "韩语", "v": "韩语"}, {"n": "日语", "v": "日语"}, {"n": "其它", "v": "其它"}]},
            ],
        }
