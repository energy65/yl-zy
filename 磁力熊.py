# -*- coding: utf-8 -*-
"""磁力熊：TVBox / FongMi 标准库 Python 蜘蛛，对应 磁力熊.js（drpy2）

站点 https://www.cilixiong.org/ 为帝国CMS + 纯磁力资源站：
详情页只提供 magnet: 链接，无 m3u8/mp4 直链。
播放约定：magnet: 返回 parse=1（由宿主配置的解析线路/本地 BT 引擎播放），
ed2k:/thunder:/tvbox: 返回 parse=0，url 为原始选集链接，playUrl 置空，
不做云解析、不伪造 HTTP 直链。
"""

import gzip
import html
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as _TVBoxSpider
except Exception:
    class _TVBoxSpider(object):
        def init(self, extend=""):
            pass

        def fetch(self, url, **kwargs):
            text, status, _, err = _http(
                url, method=kwargs.get("method", "GET"), data=kwargs.get("data"),
                headers=kwargs.get("headers"), timeout=kwargs.get("timeout", 12),
                encoding=kwargs.get("encoding", "utf-8"),
            )
            if err or status >= 400:
                raise RuntimeError("HTTP %s %s" % (status, err))
            return text

NAME = "磁力熊"
PUB = "更多影视资源请关注微信公众号：源力软件汇"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
DEFAULT_HOST = "https://www.cilixiong.org"
HOSTS = [DEFAULT_HOST, "https://cilixiong.org", "http://www.cilixiong.org"]

SUBJECTS = [
    ("top250", "豆瓣电影Top250"), ("imdbtop250", "IMDB Top250"),
    ("suspense", "高分悬疑片"), ("comedy", "高分喜剧片"), ("biopic", "高分传记片"),
    ("romance", "高分爱情片"), ("crime", "高分犯罪片"), ("horror", "高分恐怖片"),
    ("adventure", "高分冒险片"), ("martial", "高分武侠片"), ("fantasy", "高分奇幻片"),
    ("history", "高分历史片"), ("war", "高分战争片"), ("musical", "高分歌舞片"),
    ("disaster", "高分灾难片"), ("erotic", "高分情色片"), ("west", "高分西部片"),
    ("music", "高分音乐片"), ("sci-fi", "高分科幻片"), ("action", "高分动作片"),
    ("animation", "高分动画片"), ("documentary", "高分纪录片"), ("unpopular", "冷门佳片"),
]
TYPES = ["全部", "剧情", "喜剧", "惊悚", "动作", "爱情", "犯罪", "恐怖", "冒险", "悬疑", "科幻", "家庭", "奇幻", "动画", "战争", "历史", "传记", "音乐", "歌舞", "运动", "西部", "灾难", "古装", "情色", "同性", "儿童", "纪录片"]
AREAS = ["全部", "大陆", "香港", "台湾", "美国", "日本", "韩国", "英国", "法国", "德国", "印度", "泰国", "丹麦", "瑞典", "巴西", "加拿大", "俄罗斯", "意大利", "比利时", "爱尔兰", "西班牙", "澳大利亚", "波兰", "土耳其", "越南"]

HOME_CLASSES = [("电影全部", "1"), ("剧集全部", "2")] + [(name, tid) for tid, name in SUBJECTS]
MAIN_FILTER = [
    {"key": "type", "name": "类型", "values": [{"v": str(i), "n": n} for i, n in enumerate(TYPES)]},
    {"key": "area", "name": "地区", "values": [{"v": str(i), "n": n} for i, n in enumerate(AREAS)]},
]
FILTERS = {"1": MAIN_FILTER, "2": MAIN_FILTER}


def _short(msg):
    return re.sub(r"\s+", " ", str(msg or "")).strip()[:110]


def _diag(obj, msg):
    try:
        sys.stderr.write("[%s] %s\n" % (NAME, _short(msg)))
    except Exception:
        pass
    obj["error"] = _short(msg)
    return obj


def _http(url, method="GET", data=None, headers=None, timeout=12, encoding="utf-8"):
    """返回 (text, status, final_url, err)。不吞 HTTP 状态码与网络异常。"""
    hdrs = {"User-Agent": UA, "Referer": DEFAULT_HOST + "/"}
    if headers:
        hdrs.update(headers)
    body = None
    if data is not None:
        if isinstance(data, dict):
            body = urllib.parse.urlencode(data, encoding=encoding, errors="replace").encode("ascii")
        elif isinstance(data, str):
            body = data.encode(encoding, errors="replace")
        else:
            body = data
    try:
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        resp = urllib.request.urlopen(req, timeout=timeout, context=CTX)
        raw = resp.read(3 * 1024 * 1024)
        status = resp.getcode()
        final = resp.geturl()
        resp.close()
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(3 * 1024 * 1024)
        except Exception:
            raw = b""
        status = e.code
        final = url
    except Exception as e:
        return "", 0, url, "连接失败:%s:%s" % (type(e).__name__, _short(e))
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except Exception:
            pass
    for enc in (encoding, "utf-8", "gb18030"):
        try:
            return raw.decode(enc), status, final, ""
        except Exception:
            continue
    return raw.decode("utf-8", "replace"), status, final, ""


def _abs_url(base, url):
    u = html.unescape(str(url or "")).strip()
    if not u:
        return ""
    if u.startswith(("magnet:", "ed2k:", "thunder:", "tvbox:", "javascript:", "data:")):
        return u
    return urllib.parse.urljoin(base or DEFAULT_HOST, u)


def _pic(url, referer=""):
    u = str(url or "").strip()
    if not u:
        return ""
    return u + "@Headers=" + json.dumps({"User-Agent": UA, "Referer": referer or DEFAULT_HOST + "/"},
                                        ensure_ascii=False, separators=(",", ":"))


def _enc(url):
    """仅转义 TVBox/FongMi 选集串分隔符 # 与 $，保留 magnet:/ed2k:/thunder: 协议头。"""
    return str(url or "").strip().replace("#", "%23").replace("$", "%24")


def _dec(url):
    """还原选集串分隔符；兼容全量百分号编码的旧选集串。"""
    u = str(url or "").strip()
    if re.match(r"^(magnet|ed2k|thunder|tvbox|https?)%3A", u, re.I):
        return urllib.parse.unquote(u)
    return u.replace("%23", "#").replace("%24", "$")


def _first_id(ids):
    if ids is None:
        return ""
    if isinstance(ids, (list, tuple)):
        return _first_id(ids[0]) if ids else ""
    if isinstance(ids, str):
        t = ids.strip()
        if t.startswith("["):
            try:
                arr = json.loads(t)
                if arr:
                    return _first_id(arr[0])
            except Exception:
                pass
        return t
    try:
        if hasattr(ids, "size") and ids.size() > 0:
            return _first_id(ids[0])
    except Exception:
        pass
    try:
        return _first_id(str(ids))
    except Exception:
        return ""


def _ext_map(extend):
    if not extend:
        return {}
    if isinstance(extend, dict):
        return extend
    try:
        return dict(extend)
    except Exception:
        try:
            return dict((k, extend[k]) for k in extend.keys())
        except Exception:
            return {}


def _parse_ext_host(ext, default):
    t = str(ext or "").strip()
    if t.startswith(("./", "/")) or not t.startswith("http"):
        return default
    return t.rstrip("/")


def _clean_magnet(u, dn=None):
    """清洗磁力：剔除失效 HTTP tracker，保留 xt/dn/xl/UDP tracker；
    btih 统一小写（同一 infohash），缺 dn 时补站点自带的文件名（非伪造，仅标准 magnet 元数据），
    与已真机可播的七味/New6V 磁力格式对齐。"""
    u = html.unescape(_dec(u)).strip()
    if not u.startswith("magnet:"):
        return u
    parts = urllib.parse.urlsplit(u)
    segs = [x for x in parts.query.split("&") if x and
            not re.match(r"^tr=https?://|^tr=https?%3a%2f%2f", x, re.I)]
    out = []
    has_dn = False
    for seg in segs:
        if re.match(r"^xt=urn:btih:", seg, re.I):
            head, _, val = seg.partition("=")
            hm = re.match(r"^(urn:btih:)([0-9a-fA-F]{40})$", val, re.I)
            seg = head + "=" + (hm.group(1) + hm.group(2).lower() if hm else val)
        if seg.lower().startswith("dn="):
            has_dn = True
        out.append(seg)
    if not has_dn and dn:
        name = re.sub(r"\[[\d.]+\s*[KMGT]?B?\]$", "", str(dn).strip(), flags=re.I).strip()
        name = re.sub(r"[^A-Za-z0-9._~-]+", ".", name).replace("..", ".").strip(".")
        if name:
            out.append("dn=" + name)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    "&".join(out), parts.fragment))


def _vod(vid, name="", pic="", play_from="", play_url="", blurb="", **kw):
    d = {
        "vod_id": vid, "vod_name": name, "vod_pic": pic,
        "vod_area": "", "vod_year": "", "vod_type": "",
        "vod_director": "", "vod_actor": "", "vod_remarks": "",
        "vod_blurb": blurb, "vod_content": blurb,
        "vod_play_from": play_from, "vod_play_url": play_url,
    }
    d.update(kw)
    return d


def _cat_result(items, pg, pagecount=999999):
    return {"page": str(pg), "pagecount": pagecount, "limit": len(items),
            "total": 999999 if pagecount == 999999 else pagecount * max(len(items), 1),
            "list": items}


def _class_list(pairs):
    return [{"type_id": tid, "type_name": name} for name, tid in pairs]


def _norm(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(s or "")))).strip()


def _field(text, key):
    m = re.search(re.escape(key) + r"：([^<]*)", text)
    return _norm(m.group(1)) if m else ""


def _parse_cards(text, base):
    out, seen = [], set()
    for chunk in re.split(r'<div class="card card-cover', str(text or ""))[1:]:
        hm = re.search(r'<a\s+href="([^"]+)"', chunk, re.I)
        if not hm:
            continue
        href = html.unescape(hm.group(1)).strip()
        if not re.search(r"/[^/]+/\d+\.html", href):
            continue
        full = _abs_url(base, href)
        if full in seen:
            continue
        seen.add(full)
        pm = re.search(r"background-image\s*:\s*url\(\s*['\"]?([^'\")]+)", chunk, re.I)
        tm = re.search(r"<h2[^>]*>([\s\S]*?)</h2>", chunk, re.I)
        rm = re.search(r'<span class="rank[^"]*"[^>]*>([^<]*)</span>', chunk, re.I)
        ym = re.search(r'<li class="d-flex align-items-center small">([^<]*)</li>', chunk, re.I)
        rank = rm.group(1).strip() if rm else ""
        year = ym.group(1).strip() if ym else ""
        remarks = " · ".join(x for x in [("评分" + rank) if rank else "", year] if x)
        out.append(_vod(
            href, _norm(tm.group(1)) if tm else "",
            _pic(_abs_url(base, pm.group(1)), base + "/") if pm else "",
            blurb="", vod_remarks=remarks, vod_year=year,
        ))
    return out


def _category_pages(text, tid):
    if tid in ("1", "2"):
        m = re.search(r'href="/[12]-[0-9-]+-(\d+)\.html"[^>]*>尾页', text, re.I)
        return int(m.group(1)) + 1 if m else 1
    m = re.search(r'href="[^"]*index_(\d+)\.html"[^>]*>尾页', text, re.I)
    if m:
        return int(m.group(1))
    nums = [int(x) for x in re.findall(r"index_(\d+)\.html", text)]
    return max(nums) if nums else 1


def _search_pages(text):
    m = re.search(r'href="/e/search/result/index\.php\?page=(\d+)(?:&amp;|&)searchid=\d+"[^>]*>尾页', text, re.I)
    if m:
        return int(m.group(1)) + 1
    return 1 if 'class="card card-cover' in text else 0


def _category_url(tid, pg, fl):
    tid = str(tid or "1")
    pg = int(pg or 1)
    fl = fl or {}
    if tid in ("1", "2"):
        tp = str(fl.get("type", "0") or "0")
        ar = str(fl.get("area", "0") or "0")
        tp = tp if tp.isdigit() else "0"
        ar = ar if ar.isdigit() else "0"
        return "/%s-%s-%s-%d.html" % (tid, tp, ar, pg - 1)
    base = "/top250/" if tid == "top250" else "/s/%s/" % tid
    return base if pg == 1 else base + "index_%d.html" % pg


class Spider(_TVBoxSpider):
    def __init__(self):
        self.init("")

    def init(self, extend=""):
        try:
            super(Spider, self).init(extend)
        except Exception:
            pass
        self.host = _parse_ext_host(extend, DEFAULT_HOST)
        self.ua = UA
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}
        self._search_cache = {}

    def getName(self):
        return NAME

    def _candidate_hosts(self):
        out = [self.host] + HOSTS
        seen, res = set(), []
        for h in out:
            h = (h or "").rstrip("/")
            if h and h not in seen:
                seen.add(h)
                res.append(h)
        return res

    def _fetch_path(self, path):
        """逐域名自愈探活，任一可用域名返回即止；同时把 Referer 对齐当前域名。"""
        last = ("", 0, "", "未尝试")
        for host in self._candidate_hosts():
            url = host + path
            hdrs = dict(self.headers)
            hdrs["Referer"] = host + "/"
            text, status, _, err = _http(url, headers=hdrs)
            if not err and status < 400 and text.strip():
                self.host = host
                return text, status, url, ""
            last = (text, status, url, "HTTP %s %s (%s)" % (status, err, host))
        return last

    def homeContent(self, filter=None):
        return {"class": _class_list(HOME_CLASSES), "filters": FILTERS}

    def homeVideoContent(self, *args, **kwargs):
        text, status, url, err = self._fetch_path("/1-0-0-0.html")
        if err:
            return _diag({"list": []}, "首页请求失败 " + err)
        return {"list": _parse_cards(text, self.host)[:16]}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = int(pg or 1)
        fl = _ext_map(extend)
        if filter and isinstance(filter, dict):
            for k, v in filter.items():
                fl.setdefault(k, v)
        path = _category_url(tid, pg, fl)
        text, status, url, err = self._fetch_path(path)
        if err:
            return _diag(_cat_result([], pg), "分类请求失败 " + err)
        items = _parse_cards(text, self.host)
        pages = _category_pages(text, str(tid))
        if not items:
            return _diag(_cat_result([], pg, pages), "分类页无有效条目 (%s)" % url)
        return _cat_result(items, pg, pages)

    def detailContent(self, ids):
        vid = _first_id(ids)
        url = _abs_url(self.host, str(vid))
        path = urllib.parse.urlsplit(url).path or "/"
        text, status, final_url, err = self._fetch_path(path)
        if err:
            return _diag({"list": []}, "详情请求失败 " + err)
        nm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", text, re.I)
        im = re.search(r'<meta property="og:image" content="([^"]+)"', text, re.I) or \
             re.search(r'<img class="rounded-2"[^>]*src="([^"]+)"', text, re.I)
        pm = re.search(r'<div class="mv_card_box">([\s\S]*?)</div>', text, re.I)
        plot = _norm(pm.group(1)) if pm else ""
        rm = re.search(r'<span class="db_rank">([^<]*)</span>', text, re.I)
        rank = rm.group(1).strip() if rm else ""
        date = _field(text, "上映日期")
        typ = _field(text, "类型")
        dur = _field(text, "片长")
        area = _field(text, "上映地区")
        actor = _field(text, "主演")
        ym = re.search(r"(19|20)\d{2}", date)
        year = ym.group(0) if ym else ""
        di = text.find("mv_down")
        down = text[di:] if di >= 0 else text
        eps, seen = [], set()
        for m in re.finditer(r'<div class="border-bottom[^"]*"[^>]*>\s*<a\s+href="(magnet:[^"]+)"[^>]*>([\s\S]*?)</a>', down, re.I):
            u = _clean_magnet(m.group(1), _norm(m.group(2)))
            if not u or u in seen:
                continue
            seen.add(u)
            label = re.sub(r"[#$]", " ", _norm(m.group(2))).strip()[:90] or "磁力下载"
            eps.append(label + "$" + _enc(u))
        if not eps:
            for m in re.finditer(r'<a\s+href="(magnet:[^"]+)"[^>]*>([\s\S]*?)</a>', down, re.I):
                u = _clean_magnet(m.group(1), _norm(m.group(2)))
                if not u or u in seen:
                    continue
                seen.add(u)
                label = re.sub(r"[#$]", " ", _norm(m.group(2))).strip()[:90] or "磁力下载"
                eps.append(label + "$" + _enc(u))
        blurb = PUB + ("\n" + plot if plot else "")
        remarks = " · ".join(x for x in [("评分" + rank) if rank else "", year, dur] if x)
        return {"list": [_vod(
            vid, _norm(nm.group(1)) if nm else "",
            _pic(_abs_url(final_url, im.group(1)), self.host + "/") if im else "",
            "磁力下载", "#".join(eps), blurb,
            vod_type=typ.replace("|", " ").strip(), vod_year=year,
            vod_area=area, vod_actor=actor, vod_remarks=remarks,
        )]}

    def searchContent(self, key, quick=False, pg=1):
        pg = int(pg or 1)
        wd = str(key or "").strip()
        cache = self._search_cache.get(wd)
        searchid, pages = (cache or ("", 0))
        body = "keyboard=%s&classid=1%%2C2&show=title&tempid=1" % urllib.parse.quote_plus(wd, encoding="utf-8")
        if not searchid:
            text, status, final_url, err = _http(
                self.host + "/e/search/index.php", method="POST", data=body, headers=self.headers)
            if err or status >= 400:
                return _diag({"list": [], "page": str(pg), "pagecount": 0, "limit": 0, "total": 0},
                             "搜索请求失败 HTTP %s %s" % (status, err))
            m = re.search(r"searchid=(\d+)", final_url) or re.search(r"searchid=(\d+)", text)
            if not m:
                if "没有搜索到相关的内容" in text:
                    self._search_cache[wd] = ("0", 0)
                    return {"list": [], "page": str(pg), "pagecount": 0, "limit": 0, "total": 0}
                return _diag({"list": [], "page": str(pg), "pagecount": 0, "limit": 0, "total": 0},
                             "搜索无结果页 " + _short(_norm(text)[:80]))
            searchid = m.group(1)
            if 'class="card card-cover' not in text:
                text, status, _, err = self._fetch_path("/e/search/result/?searchid=" + searchid)
            pages = _search_pages(text)
            self._search_cache[wd] = (searchid, pages)
            if pg == 1:
                items = _parse_cards(text, self.host)
                return _cat_result(items, pg, pages) if items else \
                    {"list": [], "page": str(pg), "pagecount": pages, "limit": 0, "total": 0}
        if searchid == "0" or (pages and pg > pages):
            return {"list": [], "page": str(pg), "pagecount": pages, "limit": 0, "total": 0}
        text, status, url, err = self._fetch_path(
            "/e/search/result/index.php?page=%d&searchid=%s" % (pg - 1, searchid))
        if err:
            return _diag({"list": [], "page": str(pg), "pagecount": pages, "limit": 0, "total": 0},
                         "搜索翻页失败 " + err)
        items = _parse_cards(text, self.host)
        return _cat_result(items, pg, pages or 1)

    def playerContent(self, flag, id, vipFlags=None):
        u = _clean_magnet(id)
        # 对齐 New6v.java 真机验证通过的 header：仅 UA，不带 Referer，避免宿主误向站点发请求
        hdr = {"User-Agent": self.ua}
        if u.startswith("magnet:"):
            return {"parse": 1, "flag": flag or "", "playUrl": "", "url": u, "header": hdr}
        if u.startswith(("ed2k:", "thunder:", "tvbox:", "http://", "https://")):
            return {"parse": 0, "flag": flag or "", "playUrl": "", "url": u, "header": hdr}
        return _diag({"parse": 0, "flag": flag or "", "playUrl": "", "url": ""},
                     "无法识别播放地址:" + _short(u))

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(mp4|m3u8|mkv|avi|rmvb|flv|ts|webm)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self, *args, **kwargs):
        return ""

    def getDependence(self):
        return []


# ---------------- 顶层函数兼容包装（供旧版/直接调用宿主使用） ----------------
_INSTANCE = None


def _inst():
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = Spider()
    return _INSTANCE


def init(extend=""):
    return _inst().init(extend)


def getName():
    return _inst().getName()


def homeContent(filter=None):
    return _inst().homeContent(filter)


def homeVideoContent(*args, **kwargs):
    return _inst().homeVideoContent(*args, **kwargs)


def categoryContent(tid, pg, filter=None, extend=None):
    return _inst().categoryContent(tid, pg, filter, extend)


def detailContent(ids):
    return _inst().detailContent(ids)


def searchContent(key, quick=False, pg=1):
    return _inst().searchContent(key, quick, pg)


def playerContent(flag, id, vipFlags=None):
    return _inst().playerContent(flag, id, vipFlags)


def isVideoFormat(url):
    return _inst().isVideoFormat(url)


def manualVideoCheck(*args, **kwargs):
    return _inst().manualVideoCheck(*args, **kwargs)


def getDependence():
    return _inst().getDependence()
