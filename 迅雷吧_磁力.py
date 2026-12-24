# -*- coding: utf-8 -*-
"""迅雷8：对应 https://xunlei8.cc/（当前实际可用镜像 https://xunlei8.me/）

TVBox / FongMi 标准库 Python 蜘蛛，纯标准库实现，零第三方依赖。
基于已真机验证可播的 迅雷吧_磁力.py（csp_Xunlei8）定制：
- 简介首行固定添加「更多影视资源请关注微信公众号：源力软件汇」，保留原剧情简介
- 默认主站使用实测可用的 https://xunlei8.me，https://xunlei8.cc 作为自愈候选
- 选集 URL 只转义 # / $，完整保留 thunder:/magnet:/ed2k: 协议头
- 播放约定：ed2k:/thunder:/tvbox 返回 parse=0，magnet: 返回 parse=1，
  url 为原始选集链接，playUrl 置空，不做云解析、不伪造 HTTP 直链
"""

import base64
import gzip
import html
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
UA_94 = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36"
UA_131 = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
NAME = "迅雷8"
DEFAULT_HOST = "https://xunlei8.me"
HOSTS = ["https://xunlei8.me", "http://xunlei8.me", "https://xunlei8.cc"]
HOME_CLASSES = [("电影", "list"), ("电视剧", "tv")]

# 筛选值取自 https://xunlei8.me/list-0-0-0-date-1-30.html 与 /tv-0-0-0-date-1-30.html 实际导航链接
_GENRES = ["科幻", "悬疑", "情色", "恐怖", "奇幻", "喜剧", "战争", "动作", "动画", "冒险",
           "爱情", "武侠", "犯罪", "惊悚", "剧情", "纪录片", "运动", "历史", "西部", "家庭", "音乐", "同性"]
_YEARS = [str(y) for y in range(2025, 2007, -1)] + ["更早"]
_AREAS = ["美国", "中国大陆", "韩国", "日本", "英国", "印度", "法国", "俄罗斯", "加拿大",
          "德国", "泰国", "西班牙", "澳大利亚", "意大利", "比利时", "中国台湾", "中国香港"]
_SORTS = [("date", "默认"), ("date", "最近更新"), ("hot", "精彩热播"), ("rating", "高分好评")]


def _opts(vals, key):
    return [{"v": "0", "n": "全部"}] + [{"v": v, "n": v} for v in vals]


def _filter_group():
    return [
        {"name": "类型", "value": _opts(_GENRES, "1"), "key": "1"},
        {"name": "年份", "value": _opts(_YEARS, "2"), "key": "2"},
        {"name": "地区", "value": _opts(_AREAS, "3"), "key": "3"},
        {"name": "排序", "value": [{"v": v, "n": n} for v, n in _SORTS], "key": "4"},
    ]


FILTERS = {"list": _filter_group(), "tv": _filter_group()}


def _short(msg):
    s = str(msg).replace("\n", " ").replace("\r", " ")
    return s[:100]


def _diag(obj, msg):
    try:
        sys.stderr.write("[%s] %s\n" % (NAME, _short(msg)))
    except Exception:
        pass
    obj["error"] = _short(msg)
    obj["msg"] = _short(msg)
    return obj


def _http(url, method="GET", data=None, headers=None, timeout=12, encoding="utf-8"):
    """返回 (text, status, final_url, err)。不吞 HTTP 状态码与网络异常。"""
    hdrs = {"User-Agent": UA_94}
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


def _headers_json(ua, referer=""):
    d = {"User-Agent": ua}
    if referer:
        d["Referer"] = referer
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def _pic(url, ua, referer=""):
    u = (url or "").strip()
    if not u:
        return ""
    return u + "@Headers=" + _headers_json(ua, referer)


def _enc(url):
    """仅转义 TVBox/FongMi 选集串分隔符 # 与 $，保留 magnet:/ed2k:/thunder: 协议头。"""
    return str(url or "").strip().replace("#", "%23").replace("$", "%24")


def _dec(url):
    """还原选集串分隔符；兼容旧版全量百分号编码的选集串。"""
    u = str(url or "").strip()
    if re.match(r"^(magnet|ed2k|thunder|tvbox|https?)%3A", u, re.I):
        return urllib.parse.unquote(u)
    return u.replace("%23", "#").replace("%24", "$")


UDP_TRACKERS = [
    "tr=udp://tracker.opentrackr.org:1337/announce",
    "tr=udp://open.stealth.si:80/announce",
    "tr=udp://tracker.torrent.eu.org:451/announce",
]


def _clean_bare_magnet(u):
    """裸 magnet：剔失效 HTTP tracker，为无 tracker 的裸 btih 补 3 个公共 UDP tracker；
    btih 统一小写（同一 infohash），不合成 dn，已有 UDP tracker 时不重复堆叠。"""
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
    """解析 thunder:// 包壳，返回 (是否合法 AA..ZZ 包壳, 内层原文)。"""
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
    """选集排序：BT 引擎普遍只认 magnet，ed2k 无服务器源通常直接超时，故 magnet 排前。"""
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
    """兼容 Python dict 与宿主传入的 Java Map / 其他映射。"""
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


def _name_from_magnet(href):
    dec = urllib.parse.unquote_plus(href)
    m = re.search(r"(?:^|&)dn=([^&]*)(?:&|$)", dec)
    return html.unescape(m.group(1)).strip() if m else ""


def _name_from_ed2k(href):
    dec = urllib.parse.unquote_plus(href)
    m = re.search(r"\|file\|(.*?)\|", dec)
    return html.unescape(m.group(1)).strip() if m else ""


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
    """从错误页正文提取一句短诊断，便于电视端看清站点真实报错。"""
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
    elif "连接失败" in s:
        title = "站点不可达"
    else:
        title = "站点请求异常"
    vid = "diag://" + urllib.parse.quote(s, safe="")
    return _cat_result([_vod(vid, title, "", blurb=PUB + "\n" + s,
                             vod_remarks="点开看原因")], pg)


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


TOKEN = re.compile(r"([a-zA-Z][\w-]*)|#([\w-]+)|\.([\w-]+)|\[([^\]]+)\]|:has\(([^)]*)\)", re.I)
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
    c = {"tag": "", "id": "", "classes": [], "attrs": [], "has": []}
    for m in TOKEN.finditer(text):
        if m.group(1) and not c["tag"] and not c["id"] and not c["classes"] and not c["attrs"] and not c["has"]:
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
        elif m.group(5):
            c["has"].append(m.group(5))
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
    for sel in c["has"]:
        if not _select(node, sel):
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


class Spider(_TVBoxSpider):
    def __init__(self):
        self.init("")

    def init(self, extend=""):
        try:
            super(Spider, self).init(extend)
        except Exception:
            pass
        self.ua = UA_131
        host = _parse_ext_host(extend, DEFAULT_HOST)
        if host.rstrip("/") != DEFAULT_HOST:
            for cand in [host] + HOSTS:
                _, status, _, err = _http(_enc_path(cand + "/list-0-0-0-date-1-30.html"),
                                          headers={"User-Agent": self.ua}, method="HEAD", timeout=5)
                if not err and 200 <= status < 400:
                    host = cand
                    break
        self.host = host
        self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}

    def _fetch(self, url, encoding="utf-8"):
        url = _enc_path(url)
        text, status, _, err = _http(url, headers=self.headers, encoding=encoding)
        if (err or status >= 400) and self.host != DEFAULT_HOST:
            alt = self.host
            self.host = DEFAULT_HOST
            self.headers = {"User-Agent": self.ua, "Referer": self.host + "/"}
            text, status, _, err = _http(url.replace(alt, self.host, 1),
                                         headers=self.headers, encoding=encoding)
        return text, status, err

    def getName(self):
        return NAME

    def homeContent(self, filter=None):
        return {"class": _class_list(HOME_CLASSES), "filters": FILTERS}

    def homeVideoContent(self, *args, **kwargs):
        text, status, err = self._fetch(self.host + "/")
        if err or status >= 400:
            return {"list": []}
        root = _parse_html(text)
        items = []
        for d0 in _select(root, "div.bc3ba"):
            name = _attr(d0, "a", "title")
            href = _abs_url(self.host, _attr(d0, "a", "href"))
            if not name or not href:
                continue
            items.append(_vod(
                href, name, self._pic(_abs_url(self.host, _attr(d0, "img", "src"))),
                blurb="", vod_remarks=_txt(d0, ".b9b4a"),
            ))
        return {"list": items}

    def _pic(self, url):
        return _pic(url, self.ua, self.host)

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = str(pg or 1)
        arr = [str(tid), "0", "0", "0", "date", pg]
        ext_map = _ext_map(extend)
        if filter and ext_map:
            for k, v in ext_map.items():
                try:
                    idx = int(k)
                    if 0 <= idx <= 5 and v:
                        arr[idx] = str(v)
                except (TypeError, ValueError):
                    pass
        url = self.host + "/" + "-".join(arr) + "-30.html"
        text, status, err = self._fetch(url)
        if err or status >= 400:
            msg = ("分类请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip()
            _diag({}, msg)
            return _err_card(msg, pg)
        root = _parse_html(text)
        items = []
        for d0 in _select(root, "div.bc3ba"):
            name = _attr(d0, "a", "title")
            href = _abs_url(self.host, _attr(d0, "a", "href"))
            if not name or not href:
                continue
            items.append(_vod(
                href, name, self._pic(_abs_url(self.host, _attr(d0, "img", "src"))),
                blurb="", vod_remarks=_txt(d0, ".b9b4a"),
            ))
        return _cat_result(items, pg)

    def detailContent(self, ids):
        vid = _first_id(ids)
        if vid.startswith("diag://"):
            msg = urllib.parse.unquote(vid[7:])
            return {"list": [_vod(vid, "站点请求失败", "", blurb=PUB + "\n" + msg, error=msg, msg=msg)]}
        url = _abs_url(self.host, str(vid))
        text, status, err = self._fetch(url)
        if err or status >= 400:
            return _diag({"list": []}, ("详情请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip())
        root = _parse_html(text)
        pic_n = _sel1(root, "div.ba330 img")
        pic = self._pic(_abs_url(self.host, pic_n.attr("src"))) if pic_n else ""
        name = _txt(root, "div.b586afc9>h1")
        intro = _txt(root, "p.b1f40f7888")
        meta = " / ".join(x for x in [
            _txt(root, "p:has(span.bdc30fd)"),
            _txt(root, "p:has(span.b505ca1)"),
        ] if x)
        blurb = PUB + ("\n" + intro if intro else "")
        if meta:
            blurb += "\n" + meta
        eps = []
        for li in reversed(_select(root, "div.bf8243b9 li")):
            a = _sel1(li, "a")
            if not a:
                continue
            href = a.attr("href")
            if not href or href.startswith("http"):
                continue
            label = a.text()
            if href.startswith("ed2k:"):
                label = _name_from_ed2k(href) or label
            elif href.startswith("magnet:"):
                label = _name_from_magnet(href) or label
            eps.append((_ep_priority(href), label + "$" + _enc(href)))
        eps.sort(key=lambda x: x[0])
        return {"list": [_vod(vid, name, pic, "迅雷电影天堂", "#".join(x[1] for x in eps), blurb)]}

    def searchContent(self, key, quick=False, pg=1):
        url = self.host + "/s/" + urllib.parse.quote(str(key), safe="") + ".html"
        try:
            p = int(pg or 1)
        except (TypeError, ValueError):
            p = 1
        if p > 1:
            url += "?p=%d" % p
        text, status, err = self._fetch(url)
        if err or status >= 400:
            return _diag({"list": []}, ("搜索请求失败 HTTP %s %s %s" % (status, err, _snippet(text))).strip())
        root = _parse_html(text)
        items = []
        for d0 in _select(root, "div.b59a2b64df1"):
            href = _abs_url(self.host, _attr(d0, "a", "href"))
            if not href:
                continue
            items.append(_vod(
                href, _txt(d0, "h2"),
                self._pic(_abs_url(self.host, _attr(d0, "img", "src"))),
                blurb="", vod_remarks="",
            ))
        return {"list": items}

    def playerContent(self, flag, id, vipFlags=None):
        """与已真机可播的 迅雷吧_磁力.py 输出对齐：仅给裸 magnet 与包 magnet 的
        thunder:// 补 UDP tracker；包 ed2k:// 的 thunder:// 原文不动。"""
        u = _clean_magnet(_dec(id))
        if not u:
            return _diag({"parse": 0, "flag": flag or "", "playUrl": "", "url": ""},
                         "选集地址为空，请重新进详情刷新")
        if u.startswith(("tvbox", "ed2k", "thunder")):
            return {"parse": 0, "flag": flag or "", "playUrl": "", "url": u}
        return {"parse": 1, "flag": flag or "", "playUrl": "", "url": u,
                "header": {"User-Agent": self.ua, "Referer": self.host + "/"}}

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
