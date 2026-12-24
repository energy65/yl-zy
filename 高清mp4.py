# -*- coding: utf-8 -*-
"""高清mp4：对应 https://www.mp4ba.vip/（高清Mp4吧）

TVBox / FongMi 标准库 Python 蜘蛛，纯标准库实现，零第三方依赖。
基于已真机验证的 迅雷8.py / 高清族.py 约定定制：
- 站点为 BT 种子/磁力资源下载站，详情页下载地址全部是裸 magnet:?xt=urn:btih:...，
  因此输出 parse=1 交给宿主 BT/磁力引擎，并为裸 magnet 补 3 个公共 UDP tracker
- 静态内置全部分类（站点 sitemap 的 15 个影视分类 + 全部），零网络出分类
- 分类/首页/搜索均按实测 WordPress 分页链接构造，首页 /page/N、分类 /category/<slug>/page/N、
  搜索 /page/N?s=<keyword>
- 搜索页自带站内算术校验（GET 出题 -> POST result -> GET 结果），脚本按站点自身流程完成校验，
  不登录、不绕付费/DRM；校验形式变化时给可见诊断卡
- 多版本按实测文件体积从小到大排序，尽量把体积小的磁力排第一，降低电视端超时概率
- 选集 URL 只转义 # / $，绝不编码 magnet: 协议头
- playerContent 补 flag 字段、兼容 ids 四种传参；失败分支补 FongMi 认的 msg/error
- 简介首行固定添加「更多影视资源请关注微信公众号：源力软件汇」，保留原简介
- 站点故障时返回短诊断卡，完整原文放详情简介与 msg/error
"""

import base64
import gzip
import html
import http.cookiejar
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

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

PUB = "更多影视资源请关注微信公众号：源力软件汇"
CTX = ssl._create_unverified_context()
UA_131 = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
NAME = "高清mp4"
DEFAULT_HOST = "https://www.mp4ba.vip"
HOSTS = ["https://www.mp4ba.vip", "https://mp4ba.vip"]

# 取自 https://www.mp4ba.vip/sitemap 的 15 个影视分类 + 首页全部
HOME_CLASSES = [
    ("全部", "all"),
    ("必看推荐", "recommend"),
    ("欧美电影", "american-movies"),
    ("国产电影", "domestic-films"),
    ("日韩电影", "japan-and-south-korea-movie"),
    ("动画电影", "animated-movie"),
    ("港台电影", "hong-kong-and-taiwan-movies"),
    ("海外电影", "overseas-movies"),
    ("欧美电视剧", "european-and-american-tv-series"),
    ("国产电视剧", "domestic-drama"),
    ("日韩电视剧", "japanese-and-korean-tv-drama"),
    ("港台电视剧", "rthk-tv"),
    ("纪录片", "documentary"),
    ("电影", "film"),
    ("综艺娱乐", "arts-and-entertainment"),
    ("高清HD", "hd"),
]
CAT_SLUGS = set(tid for _, tid in HOME_CLASSES if tid != "all")
FILTERS = {}

UDP_TRACKERS = [
    "tr=udp://tracker.opentrackr.org:1337/announce",
    "tr=udp://open.stealth.si:80/announce",
    "tr=udp://tracker.torrent.eu.org:451/announce",
]


def _short(msg, limit=100):
    s = str(msg).replace("\n", " ").replace("\r", " ")
    return s[:limit]


def _diag(obj, msg):
    try:
        sys.stderr.write("[%s] %s\n" % (NAME, _short(msg)))
    except Exception:
        pass
    obj["error"] = _short(msg)
    obj["msg"] = _short(msg)
    return obj


def _http(url, method="GET", data=None, headers=None, timeout=12, encoding="utf-8", jar=None):
    """返回 (text, status, final_url, err)。不吞 HTTP 状态码与网络异常。"""
    hdrs = {"User-Agent": UA_131}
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
        if jar is not None:
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPSHandler(context=CTX),
                urllib.request.HTTPHandler(),
            )
            resp = opener.open(req, timeout=timeout)
        else:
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
        return "", 0, url, "连接失败:%s" % type(e).__name__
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
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith(("magnet:", "ed2k:", "thunder:", "tvbox:", "javascript:", "data:")):
        return u
    return urllib.parse.urljoin(base, u)


def _enc_path(url):
    """只把 URL 中的中文/空格等非法字符做百分号编码，保留已编码片段与协议符号。"""
    return urllib.parse.quote(str(url or ""), safe=":/?&=#%+-_.~!,;@'()*")


def _pic(url, ua, referer=""):
    u = (url or "").strip()
    if not u:
        return ""
    hdr = {"User-Agent": ua}
    if referer:
        hdr["Referer"] = referer
    return u + "@Headers=" + json.dumps(hdr, ensure_ascii=False, separators=(",", ":"))


def _enc(url):
    """仅转义 TVBox/FongMi 选集串分隔符 # 与 $，保留 magnet:/ed2k:/thunder: 协议头。"""
    return str(url or "").strip().replace("#", "%23").replace("$", "%24")


def _dec(url):
    """还原选集串分隔符；兼容旧版全量百分号编码的选集串。"""
    u = str(url or "").strip()
    if re.match(r"^(magnet|ed2k|thunder|tvbox|https?)%3A", u, re.I):
        return urllib.parse.unquote(u)
    return u.replace("%23", "#").replace("%24", "$")


def _clean_bare_magnet(u):
    """裸 magnet：剔失效 HTTP tracker，为无 tracker 的裸 btih 补 3 个公共 UDP tracker；
    btih 统一小写（同一 infohash），已有 UDP tracker 时不重复堆叠。"""
    parts = urllib.parse.urlsplit(u)
    segs = [x for x in parts.query.split("&") if x and
            not re.match(r"^tr=https?://|^tr=https?%3a%2f%2f", x, re.I)]
    out = []
    has_udp = False
    for seg in segs:
        if re.match(r"^xt=urn:btih:", seg, re.I):
            head, _, val = seg.partition("=")
            hm = re.match(r"^(urn:btih:)([0-9a-fA-F]{40})$", val, re.I)
            seg = head + "=" + (hm.group(1) + hm.group(2).lower() if hm else val)
        if re.match(r"^tr=udp(%3a|:)", seg, re.I):
            has_udp = True
        out.append(seg)
    if not has_udp:
        out.extend(UDP_TRACKERS)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    "&".join(out), parts.fragment))


def _thunder_inner(u):
    try:
        raw = base64.b64decode(u[10:]).decode("utf-8", "replace")
        if raw.startswith("AA") and raw.endswith("ZZ"):
            return True, raw[2:-2]
    except Exception:
        pass
    return False, ""


def _clean_magnet(url):
    """裸 magnet 与「包着 magnet 的 thunder://」补 3 个公共 UDP tracker；
    包 ed2k:// 的 thunder:// 属于 eD2K 包壳，一个字节都不动。"""
    u = html.unescape(str(url or "")).strip()
    low = u.lower()
    if low.startswith("thunder://"):
        ok, inner = _thunder_inner(u)
        if not ok or not inner.lower().startswith("magnet:"):
            return u
        clean = _clean_bare_magnet(inner)
        if clean == inner:
            return u
        try:
            return "thunder://" + base64.b64encode(("AA" + clean + "ZZ").encode("utf-8")).decode("ascii")
        except Exception:
            return u
    if low.startswith("magnet:"):
        return _clean_bare_magnet(u)
    return u


def _ep_priority(href):
    u = str(href or "").strip()
    if u.lower().startswith("thunder://"):
        try:
            raw = base64.b64decode(u[10:]).decode("utf-8", "replace")
            u = raw[2:-2] if raw.startswith("AA") and raw.endswith("ZZ") else raw
        except Exception:
            return 1
    if u.lower().startswith("magnet:"):
        return 0
    if u.lower().startswith("ed2k:"):
        return 2
    return 1


def _first_id(ids):
    """兼容 Python list/tuple、Java List、JSON 数组字符串与单个 vod_id。"""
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
    """兼容 Python dict、JSON 字符串与宿主传入的 Java Map / 其他映射。"""
    if not extend:
        return {}
    if isinstance(extend, dict):
        return extend
    if isinstance(extend, str):
        s = extend.strip()
        if s.startswith("{"):
            try:
                d = json.loads(s)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}
    try:
        return dict(extend)
    except Exception:
        try:
            return dict((k, extend[k]) for k in extend.keys())
        except Exception:
            return {}


def _vod(vid, name="", pic="", play_from="", play_url="", blurb="", **kw):
    d = {
        "vod_id": vid,
        "vod_name": name,
        "vod_pic": pic,
        "vod_area": "",
        "vod_year": "",
        "vod_type": "",
        "vod_director": "",
        "vod_actors": "",
        "vod_blurb": blurb,
        "vod_content": blurb,
        "vod_play_from": play_from,
        "vod_play_url": play_url,
    }
    d.update(kw)
    return d


def _cat_result(items, pg):
    return {"page": str(pg), "pagecount": 999999, "limit": len(items), "total": 999999, "list": items}


def _class_list(pairs):
    return [{"type_id": tid, "type_name": name} for name, tid in pairs]


def _snippet(text, limit=70):
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", text or "")
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = _norm(s)
    return s[:limit]


def _err_card(msg, pg):
    """站点故障时返回可见诊断卡：标题/备注压短，避免电视端两行截断看不到状态码。"""
    s = _short(msg)
    m = re.search(r"HTTP\s+(\d{3})", s)
    if m:
        title = "HTTP %s 站点故障" % m.group(1)
        remarks = "点开看原因"
    elif "连接失败" in s:
        title = "站点不可达"
        remarks = "超时/断网"
    elif "人机验证" in s or "captcha" in s.lower():
        title = "搜索验证变化"
        remarks = "点开看原因"
    else:
        title = "站点请求异常"
        remarks = "点开看原因"
    vid = "diag://" + urllib.parse.quote(s, safe="")
    return _cat_result([_vod(vid, title, "", blurb=PUB + "\n" + s,
                             vod_remarks=remarks, error=msg, msg=msg)], pg)


# ---------------- 轻量 HTML DOM + CSS 选择器子集 ----------------

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class Node(object):
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []
        self.parent = parent

    def attr(self, key, default=""):
        return self.attrs.get(key.lower(), default)

    def has_attr(self, key):
        return key.lower() in self.attrs

    def text(self):
        return _norm("".join(x for x in self._texts()))

    def _texts(self):
        for c in self.children:
            if isinstance(c, str):
                yield c
            else:
                for t in c._texts():
                    yield t

    def own_text(self):
        return _norm("".join(c for c in self.children if isinstance(c, str)))

    def walk(self):
        for c in self.children:
            if not isinstance(c, str):
                yield c
                for x in c.walk():
                    yield x


def _norm(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


class _DOM(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.root = Node("[document]")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag.lower(), attrs, self.cur)
        self.cur.children.append(n)
        if tag.lower() not in VOID_TAGS:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag.lower(), attrs, self.cur))

    def handle_endtag(self, tag):
        t = tag.lower()
        p = self.cur
        while p is not None and p.tag != "[document]":
            if p.tag == t:
                self.cur = p.parent
                return
            p = p.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def _parse_html(text):
    d = _DOM()
    try:
        d.feed(text or "")
        d.close()
    except Exception:
        pass
    return d.root


TOKEN = re.compile(r"([a-zA-Z][\w-]*)|#([\w-]+)|\.([\w-]+)|\[([^\]]+)\]", re.I)
ATTR_TOKEN = re.compile(r"^([\w:-]+)\s*(?:(\^=|\*=|\$=|=)\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\]]+)))?\s*$")


def _split_top(s, sep=","):
    s = s or ""
    out, buf, depth, quote, i = [], [], 0, None, 0
    while i < len(s):
        ch = s[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth <= 0 and s.startswith(sep, i):
            out.append("".join(buf).strip())
            buf = []
            i += len(sep)
            continue
        buf.append(ch)
        i += 1
    out.append("".join(buf).strip())
    return [x for x in out if x]


def _parse_group(group):
    steps, comp, depth, quote, comb = [], [], 0, None, " "

    def flush(next_comb=" "):
        nonlocal comp, comb
        t = "".join(comp).strip()
        if t:
            steps.append([comb, t])
        comp = []
        comb = next_comb

    for ch in group:
        if quote:
            comp.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            comp.append(ch)
        elif ch in "([":
            depth += 1
            comp.append(ch)
        elif ch in ")]":
            depth -= 1
            comp.append(ch)
        elif depth == 0 and ch == ">":
            flush(">")
        elif depth == 0 and ch.isspace():
            if comp:
                flush(" ")
        else:
            comp.append(ch)
    flush()
    return steps


def _parse_compound(text):
    c = {"tag": "", "id": "", "classes": [], "attrs": []}
    for m in TOKEN.finditer(text):
        if m.group(1) and not c["tag"] and not c["id"] and not c["classes"] and not c["attrs"]:
            c["tag"] = m.group(1).lower()
        elif m.group(2):
            c["id"] = m.group(2)
        elif m.group(3):
            c["classes"].append(m.group(3))
        elif m.group(4):
            am = ATTR_TOKEN.match(m.group(4))
            if am:
                op = am.group(2) or ""
                val = am.group(3) or am.group(4) or am.group(5) or ""
                c["attrs"].append((op, am.group(1).lower(), val))
    return c


def _match_compound(node, c):
    if c["tag"] and node.tag != c["tag"]:
        return False
    if c["id"] and node.attr("id") != c["id"]:
        return False
    if c["classes"]:
        cl = node.attr("class").split()
        for x in c["classes"]:
            if x not in cl:
                return False
    for op, k, v in c["attrs"]:
        val = node.attrs.get(k)
        if val is None:
            return False
        if op == "=" and val != v:
            return False
        if op == "^=" and not val.startswith(v):
            return False
        if op == "*=" and v not in val:
            return False
        if op == "$=" and not val.endswith(v):
            return False
    return True


def _match_group(node, steps):
    if not steps:
        return False
    if not _match_compound(node, _parse_compound(steps[-1][1])):
        return False
    cur = node
    for i in range(len(steps) - 2, -1, -1):
        comb = steps[i + 1][0]
        if comb == ">":
            cur = cur.parent
            if cur is None:
                return False
        else:
            cur = cur.parent
            while cur is not None and cur.tag != "[document]":
                if _match_compound(cur, _parse_compound(steps[i][1])):
                    break
                cur = cur.parent
            if cur is None or cur.tag == "[document]":
                return False
        if not _match_compound(cur, _parse_compound(steps[i][1])):
            return False
    return True


def _select(root, selector, first=False):
    groups = [_parse_group(g) for g in _split_top(selector, ",")]
    out = []
    for node in root.walk():
        if any(_match_group(node, g) for g in groups):
            out.append(node)
            if first:
                return out
    return out


def _sel1(root, selector):
    r = _select(root, selector, first=True)
    return r[0] if r else None


def _txt(root, selector, default=""):
    n = _sel1(root, selector)
    return n.text() if n else default


def _attr(root, selector, key, default=""):
    n = _sel1(root, selector)
    return n.attr(key, default) if n else default


def _parse_ext_host(ext, default):
    """兼容纯 URL、逗号分隔 URL、JSON {"host":..} / {"domains":[...]}；非 URL 回落默认。"""
    s = (ext or "").strip()
    if not s or s.startswith("./") or s.startswith("/"):
        return default
    cand = s.split(",")[0].strip().rstrip("/")
    if s.startswith("{"):
        try:
            d = json.loads(s)
            cand = (d.get("host") or d.get("api_url") or "").strip().rstrip("/")
            if not cand:
                doms = d.get("domains") or []
                cand = str(doms[0]).strip().rstrip("/") if doms else ""
        except Exception:
            return default
    if not re.match(r"^https?://[^\s/]+", cand, re.I):
        return default
    return cand


def _size_gb(text):
    """从文件名/标题解析视频体积（GB），用于把小体积磁力排前；失败返回 None。"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(TB|GB|MB|G|M|T)(?![a-zA-Z])", str(text or ""), re.I)
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    u = m.group(2).upper()
    if u in ("TB", "T"):
        return v * 1024
    if u in ("MB", "M"):
        return v / 1024
    return v


def _title_meta(title):
    q = re.search(r"(2160p|4K|1080p|720p)", str(title or ""), re.I)
    sz = _size_gb(title)
    parts = []
    if q:
        parts.append(q.group(1).upper() if q.group(1).lower() != "4k" else "4K")
    if sz is not None:
        parts.append("%.2fGB" % sz if sz < 10 else "%sGB" % ("%g" % sz))
    return " · ".join(parts)


def _extract_intro(text):
    """提取影片信息与原简介，去掉剧照/广告/下载区，保留站点原有描述行。"""
    m = re.search(r'id="post_content"[^>]*>', text)
    if not m:
        return ""
    seg = text[m.end():]
    cuts = [seg.find(x) for x in ('<h3 id="download-url"', 'id="hacklog_download_list', '<h3>下载地址</h3>')]
    cuts = [c for c in cuts if c > 0]
    if cuts:
        seg = seg[:min(cuts)]
    s = seg.find("◎剧")
    if s > 0:
        seg = seg[:s]
    seg = re.sub(r"(?is)<(script|style|blockquote).*?</\1>", " ", seg)
    seg = re.sub(r"(?i)<div[^>]*class=\"[^\"]*movie-stills[^\"]*\"[^>]*>.*", " ", seg)
    seg = re.sub(r"(?i)<img[^>]*>", " ", seg)
    seg = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>", "\n", seg)
    seg = re.sub(r"(?s)<[^>]+>", " ", seg)
    lines, seen = [], set()
    for ln in seg.splitlines():
        ln = _norm(ln)
        if not ln or ln in seen:
            continue
        if ln.startswith("http") and ("mp4ba.vip" in ln or "bs5.org" in ln or "hdzu.org" in ln):
            continue
        seen.add(ln)
        lines.append(ln)
    out = "\n".join(lines)
    return out[:1800] + "…" if len(out) > 1800 else out


class Spider(_TVBoxSpider):
    def __init__(self):
        self.init("")

    def init(self, extend=""):
        try:
            super(Spider, self).init(extend)
        except Exception:
            pass
        self.ua = UA_131
        self.host = _parse_ext_host(extend, DEFAULT_HOST).rstrip("/")
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}
        self._jar = http.cookiejar.CookieJar()

    def _pic(self, url):
        return _pic(url, self.ua, self.host + "/")

    def _fetch(self, url, encoding="utf-8", jar=None, method="GET", data=None):
        """主站失败时按 www.mp4ba.vip -> mp4ba.vip 自愈，Referer 同步对齐。"""
        url = _enc_path(url)
        text, status, _, err = _http(url, method=method, data=data, headers=self.headers, encoding=encoding, jar=jar)
        if not err and status < 400:
            return text, status, ""
        cur = self.host
        for cand in HOSTS:
            if cand.rstrip("/") == cur:
                continue
            u = cand + url[len(cur):] if url.startswith(cur) else url
            hdr = {"User-Agent": self.ua, "Referer": cand + "/"}
            text, status, _, err = _http(u, method=method, data=data, headers=hdr, encoding=encoding, jar=jar)
            if not err and status < 400:
                self.host = cand
                self.headers = hdr
                return text, status, ""
        return text, status, err

    def getName(self):
        return NAME

    def homeContent(self, filter=None):
        return {"class": _class_list(HOME_CLASSES), "filters": FILTERS}

    def _parse_list(self, root, base):
        items = []
        for li in _select(root, "ul#post_container li.post"):
            a = _sel1(li, "h2 a[href]")
            if not a:
                continue
            href = _abs_url(base, a.attr("href")).strip()
            name = a.text() or a.attr("title")
            if not name or not re.match(r"^/item/\d+$", urllib.parse.urlsplit(href).path):
                continue
            pic = self._pic(_abs_url(base, _attr(li, "div.thumbnail img", "src")))
            cat = _txt(li, "span.info_category a")
            meta = _title_meta(name)
            remarks = meta or cat
            blurb = PUB + ("\n" + cat if cat else "")
            items.append(_vod(href, name, pic, blurb=blurb, vod_remarks=remarks, vod_type=cat))
        return items

    def homeVideoContent(self, *args, **kwargs):
        text, status, err = self._fetch(self.host + "/", jar=self._jar)
        if err or status >= 400:
            msg = ("首页请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip()
            return _diag({"list": []}, msg)
        return {"list": self._parse_list(_parse_html(text), self.host)}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = str(pg or 1)
        try:
            p = max(1, int(pg))
        except (TypeError, ValueError):
            p = 1
        tid = str(tid or "all").strip().lstrip("/")
        if tid not in CAT_SLUGS:
            tid = "all"
        path = "/" if tid == "all" else "/category/" + tid
        url = self.host + path + ("/page/%d" % p if p > 1 else "")
        text, status, err = self._fetch(url, jar=self._jar)
        if err or status >= 400:
            msg = ("分类请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip()
            _diag({}, msg)
            return _err_card(msg, pg)
        return _cat_result(self._parse_list(_parse_html(text), self.host), pg)

    def _search_get(self, url):
        """按站点自身校验流程完成搜索：GET 出题 -> POST 算术结果 -> GET 结果页。"""
        text, status, err = self._fetch(url, jar=self._jar)
        if err or status >= 400:
            return text, status, err
        if "erphp-search-captcha" not in text and "人机验证" not in text:
            return text, status, ""
        m = re.search(r"(\d+)\s*\+\s*(\d+)\s*=", text)
        if not m:
            return text, status, "搜索校验形式已变化:" + _snippet(text, 50)
        ans = str(int(m.group(1)) + int(m.group(2)))
        _, st2, err2 = self._fetch(url, method="POST", data={"result": ans}, jar=self._jar)
        if err2 or st2 >= 400:
            return text, st2, "搜索校验提交失败 HTTP %s %s" % (st2, err2)
        return self._fetch(url, jar=self._jar)

    def searchContent(self, key, quick=False, pg=1):
        try:
            p = max(1, int(pg or 1))
        except (TypeError, ValueError):
            p = 1
        q = urllib.parse.quote(str(key or "").strip(), safe="")
        url = self.host + ("/page/%d?s=%s" % (p, q) if p > 1 else "/?s=" + q)
        text, status, err = self._search_get(url)
        if err or status >= 400:
            msg = ("搜索请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip()
            _diag({}, msg)
            return _err_card(msg, p)
        return {"list": self._parse_list(_parse_html(text), self.host)}

    def detailContent(self, ids):
        vid = _first_id(ids)
        if vid.startswith("diag://"):
            msg = urllib.parse.unquote(vid[7:])
            return {"list": [_vod(vid, "站点请求失败", "", blurb=PUB + "\n" + msg, error=msg, msg=msg)]}
        url = vid if re.match(r"^https?://", vid) else _abs_url(self.host, vid)
        text, status, err = self._fetch(url, jar=self._jar)
        if err or status >= 400:
            return _diag({"list": []}, ("详情请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip())
        root = _parse_html(text)
        h1 = _sel1(root, "div.article_container h1")
        name = h1.text() if h1 else ""
        pic = self._pic(_abs_url(self.host, _attr(root, "div.movie-pic img", "src")))
        intro = _extract_intro(text)
        blurb = PUB + ("\n" + intro if intro else "")

        # 下载信息块：每块一个版本的 torrent，内含该版本裸 magnet 与文件名
        boxes = re.findall(
            r'<div id="hacklog_download_list\d+"[^>]*>(.*?)</div><!-- end hacklog_download_list\d+ -->',
            text, re.S)
        title_size = _size_gb(name)
        eps = []
        seen_hash = set()
        for idx, body in enumerate(boxes):
            nm = re.search(r"名称：(.*?)</p>", body, re.S)
            fname = _norm(re.sub(r"<[^>]+>", " ", nm.group(1))) if nm else ""
            mag = re.search(r"(magnet:\?xt=urn:btih:[0-9a-fA-F]{40})", body, re.I)
            if not mag:
                continue
            u = html.unescape(mag.group(1)).strip()
            key = u.lower()
            if key in seen_hash:
                continue
            seen_hash.add(key)
            label = re.sub(r"(?i)\.torrent\s*$", "", fname)
            label = re.sub(r"(?i)\[mp4ba\.vip\]", "", label).strip(" .\t")
            if not label:
                label = "版本%d" % (idx + 1)
            if len(label) > 70:
                label = label[:26] + "…" + label[-38:]
            size = _size_gb(fname)
            if size is None and len(boxes) == 1:
                size = title_size
            eps.append((size if size is not None else 1e9, idx, _enc(label) + "$" + _enc(u)))
        # 兜底：页面里未被下载信息块覆盖的裸 magnet
        if not eps:
            for idx, u in enumerate(dict.fromkeys(re.findall(r"(magnet:\?xt=urn:btih:[0-9a-fA-F]{40})", text, re.I))):
                key = u.lower()
                if key not in seen_hash:
                    seen_hash.add(key)
                    eps.append((title_size if title_size is not None else 1e9, idx,
                                _enc("版本%d" % (idx + 1)) + "$" + _enc(html.unescape(u).strip())))
        # 体积升序，尽量让小体积种子排第一；全部无体积时保持页面原顺序
        eps.sort(key=lambda x: (x[0], x[1]))
        play_url = "#".join(x[2] for x in eps)
        if not eps:
            blurb += "\n站点暂未列出下载地址"
            _diag({}, "详情无下载地址:" + str(vid))
        return {"list": [_vod(vid, name, pic, "高清MP4", play_url, blurb,
                              vod_remarks=_title_meta(name) or "磁力")]}

    def playerContent(self, flag, id, vipFlags=None):
        """与已真机可播的 迅雷8.py / 高清族.py 逐字段对齐：
        裸 magnet 输出 parse=1，补齐 3 个公共 UDP tracker；
        ed2k:/thunder:/tvbox 与 http(s) 输出 parse=0，不伪造直链。"""
        u = _clean_magnet(_dec(_first_id(id)))
        if not u:
            return _diag({"parse": 0, "flag": flag or "", "playUrl": "", "url": ""},
                         "选集地址为空，请重新进详情刷新")
        hdr = {"User-Agent": self.ua, "Referer": self.host + "/"}
        if u.lower().startswith(("tvbox:", "ed2k:", "thunder:")):
            return {"parse": 0, "flag": flag or "", "playUrl": "", "url": u, "header": hdr}
        if u.lower().startswith(("http://", "https://")):
            return {"parse": 0, "flag": flag or "", "playUrl": "", "url": u, "header": hdr}
        return {"parse": 1, "flag": flag or "", "playUrl": "", "url": u, "header": hdr}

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
