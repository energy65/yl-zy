#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 作者：最后的夏天

import http.client as _lsp_http
import json
import os
import re
import ssl as _lsp_ssl
# === TVBox/FongMi Chaquopy 纯标准库 HTTP 兼容层（替代 requests） ===
# 仅使用 Python 标准库 urllib / http.cookiejar / gzip / zlib，不依赖第三方包。
import re, json, socket
import urllib.request as _sr_urlopen
import urllib.error as _sr_urlerr
import urllib.parse as _sr_parse
import http.cookiejar as _sr_cj
import gzip as _sr_gzip
import zlib as _sr_zlib

class _SRException(Exception):
    pass

class _SRRequestException(_SRException):
    pass

class _SRHTTPError(_SRRequestException):
    pass

class _SRTimeout(_SRRequestException):
    pass

class _SRConnectionError(_SRRequestException):
    pass

class _SRTooManyRedirects(_SRRequestException):
    pass

class _SRHeaders(dict):
    def __init__(self, initial=None):
        dict.__init__(self)
        if initial:
            for k, v in dict(initial).items():
                self[k] = v

    def __setitem__(self, k, v):
        dict.__setitem__(self, str(k).lower(), str(v))

    def __getitem__(self, k):
        return dict.__getitem__(self, str(k).lower())

    def get(self, k, default=None):
        return dict.get(self, str(k).lower(), default)

    def __contains__(self, k):
        return dict.__contains__(self, str(k).lower())

    def update(self, other=(), **kw):
        items = dict(other, **kw).items() if hasattr(other, 'items') else list(other) + list(kw.items())
        for k, v in items:
            self[k] = v


class _SRNoRedirect(_sr_urlopen.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _SRResponse:
    def __init__(self, status_code, content, headers, url, reason=''):
        self.status_code = int(status_code)
        self.content = content
        self.headers = _SRHeaders(headers)
        self.url = url
        self.reason = reason or ''
        self.encoding = None
        self.cookies = {}
        self.history = []
        self._closed = False

    @property
    def ok(self):
        return self.status_code < 400

    @property
    def text(self):
        enc = self.encoding
        if not enc:
            ct = self.headers.get('content-type', '')
            m = re.search(r'charset\s*=\s*([^\s;]+)', ct, re.I)
            enc = m.group(1).strip('"\'') if m else 'utf-8'
        try:
            return self.content.decode(enc, 'replace')
        except LookupError:
            return self.content.decode('utf-8', 'replace')

    def json(self, **kwargs):
        return json.loads(self.text, **kwargs)

    def iter_content(self, chunk_size=8192, decode_unicode=False):
        chunk_size = max(1, int(chunk_size or 8192))
        data = self.content
        for i in range(0, len(data), chunk_size):
            yield data[i:i + chunk_size]

    def raise_for_status(self):
        if self.status_code >= 400:
            raise _SRHTTPError('HTTP %s @%s' % (self.status_code, self.url))

    def close(self):
        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class _SRSession:
    def __init__(self):
        self.headers = _SRHeaders()
        self.cookies = {}
        self.proxies = {}
        self.trust_env = False
        self.verify = True
        self._closed = False

    def mount(self, prefix, adapter):
        pass

    def close(self):
        self._closed = True

    def request(self, method, url, **kwargs):
        headers = _SRHeaders(self.headers)
        if kwargs.get('headers'):
            headers.update(kwargs['headers'])
        params = kwargs.get('params')
        if params:
            sep = '&' if '?' in url else '?'
            url = url + sep + _sr_parse.urlencode(params)
        data = kwargs.get('data')
        body = None
        if kwargs.get('json') is not None:
            body = json.dumps(kwargs['json'], ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            if 'content-type' not in headers:
                headers['Content-Type'] = 'application/json'
        elif data is not None:
            if isinstance(data, bytes):
                body = data
            elif isinstance(data, str):
                body = data.encode('utf-8')
            else:
                body = _sr_parse.urlencode(data).encode('utf-8')
        if self.cookies:
            ck = '; '.join('%s=%s' % (k, v) for k, v in self.cookies.items())
            if 'cookie' not in headers:
                headers['Cookie'] = ck
        if 'accept-encoding' not in headers:
            headers['Accept-Encoding'] = 'identity'
        timeout = kwargs.get('timeout', 10)
        if isinstance(timeout, (tuple, list)):
            timeout = (timeout[0] or 10, timeout[1] or 10)
        elif timeout is None:
            timeout = 10
        follow = kwargs.get('allow_redirects', True)
        handlers = []
        if not follow:
            handlers.append(_SRNoRedirect())
        opener = _sr_urlopen.build_opener(*handlers)
        req = _sr_urlopen.Request(url, data=body, headers=dict(headers), method=method.upper())
        try:
            r = opener.open(req, timeout=timeout)
            raw = r.read()
            ce = (r.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in ce:
                try:
                    raw = _sr_gzip.decompress(raw)
                except Exception:
                    pass
            elif 'deflate' in ce:
                try:
                    raw = _sr_zlib.decompress(raw)
                except Exception:
                    try:
                        raw = _sr_zlib.decompress(raw, -_sr_zlib.MAX_WBITS)
                    except Exception:
                        pass
            resp = _SRResponse(r.status, raw, r.headers, r.geturl(), r.reason)
            if 'set-cookie' in r.headers:
                for part in r.headers.get_all('Set-Cookie') or [r.headers.get('Set-Cookie')]:
                    if '=' in part:
                        kv = part.split(';', 1)[0].strip()
                        k, v = kv.split('=', 1)
                        self.cookies[k.strip()] = v.strip()
            return resp
        except _sr_urlerr.HTTPError as e:
            try:
                raw = e.read()
            except Exception:
                raw = b''
            return _SRResponse(e.code, raw, e.headers, e.geturl() if hasattr(e, 'geturl') else url, e.reason)
        except _sr_urlerr.URLError as e:
            if isinstance(e.reason, socket.timeout):
                raise _SRTimeout(str(e.reason)) from e
            raise _SRConnectionError(str(e.reason)) from e
        except socket.timeout as e:
            raise _SRTimeout(str(e)) from e
        except OSError as e:
            raise _SRConnectionError(str(e)) from e

    def get(self, url, **kwargs):
        return self.request('GET', url, **kwargs)

    def post(self, url, **kwargs):
        return self.request('POST', url, **kwargs)

    def head(self, url, **kwargs):
        return self.request('HEAD', url, **kwargs)

    def put(self, url, **kwargs):
        return self.request('PUT', url, **kwargs)

    def delete(self, url, **kwargs):
        return self.request('DELETE', url, **kwargs)


class _StdRequests:
    Session = _SRSession
    Response = _SRResponse
    exceptions = type('exceptions', (), {
        'RequestException': _SRRequestException,
        'HTTPError': _SRHTTPError,
        'Timeout': _SRTimeout,
        'ConnectionError': _SRConnectionError,
        'TooManyRedirects': _SRTooManyRedirects,
    })

    @staticmethod
    def request(method, url, **kwargs):
        return _SRSession().request(method, url, **kwargs)

    @staticmethod
    def get(url, **kwargs):
        return _SRSession().get(url, **kwargs)

    @staticmethod
    def post(url, **kwargs):
        return _SRSession().post(url, **kwargs)

    @staticmethod
    def head(url, **kwargs):
        return _SRSession().head(url, **kwargs)


requests = _StdRequests()

import base64
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit as _lsp_urlsplit

HTTPAdapter = None
Retry = None  # TVBox/FongMi Chaquopy 纯标准库 urllib 通道

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        def init(self, extend=""):
            pass

BeautifulSoup = None  # TVBox/FongMi Chaquopy 纯标准库，使用正则解析兜底

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 11; M2007J3SC Build/RKQ1.200826.002; wv) "
             "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/77.0.3865.120 "
             "MQQBrowser/6.2 TBS/045714 Mobile Safari/537.36")
PC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 "
         "Safari/537.36 Channel/pckk_other_ch")
GUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

WOGG_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKlt/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36")

VIDEO_EXT = ('.mp4', '.mkv', '.ts', '.iso', '.rmvb', '.avi', '.mov', '.mpeg', '.mpg',
             '.wmv', '.3gp', '.asf', '.m4v', '.flv', '.vob', '.strm', '.tp', '.f4v',
             '.webm', '.m2ts', '.ogv')

PAN_RES = [
    ("夸克", re.compile(r"https?://pan\.quark\.cn/s/[0-9a-zA-Z]+(?:\?pwd=\w+)?")),
    ("UC", re.compile(r"https?://drive\.uc\.cn/s/[0-9a-zA-Z]+(?:\?[a-zA-Z0-9_=&%-]+)?")),
]

SITE = {'id': '夸克UC聚合',
        'name': '夸克UC聚合',
        'type': 'webshare',
        'site': ['https://tv.yydsys.top', 'https://tv.yydsys.cc', 'https://tv.214521.xyz',
                 'https://www.2xiaopan.top', 'https://2xiaopan.top',
                 'https://www.erxiaozhan.top', 'https://www.2xiaozhan.top', 'https://wexwp.cc',
                 'http://38.76.197.172:12521',
                 'https://123.666291.xyz', 'https://666.666291.xyz',
                 'https://www.muou.site', 'https://www.muou.asia',
                 'https://woog.nxog.eu.org', 'https://woog.nxog.fun', 'https://woog.430520.xyz',
                 'https://www.hjzhencai.top', 'http://38.76.197.172:16969',
                 'https://woggpan.888484.xyz', 'http://edgeong.wogg.333232.xyz',
                 'https://www.wogg.net', 'https://wogg.xxooo.cf', 'https://woggpan.xxooo.cf']}


def make_session(ua=MOBILE_UA):
    s = requests.Session()
    s.headers.update({"User-Agent": ua})
    if HTTPAdapter is not None and Retry is not None:
        try:
            retry = Retry(total=1, backoff_factor=0.2, status_forcelist=[429, 500, 502, 503])
            adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=32)
            s.mount("https://", adapter)
            s.mount("http://", adapter)
        except Exception:
            pass
    return s


def _ensure_url(site):
    """并发探测所有备用域名，取第一个可用地址（避免逐个超时累加）"""
    if site.get("_url_ok"):
        return
    found = []
    event = threading.Event()
    headers = dict(site["session"].headers) if site.get("session") else None

    def probe(u):
        try:
            r = requests.head(u, timeout=1.5, headers=headers, allow_redirects=True)
            if r.status_code >= 400:
                return
            if not event.is_set():
                event.set()
                found.append(u)
        except Exception:
            pass

    threads = [threading.Thread(target=probe, args=(u,), daemon=True) for u in site["site"]]
    for t in threads:
        t.start()
    event.wait(2.0)
    site["_url_ok"] = True
    if found:
        site["url"] = found[0]
    else:
        site["_dead_until"] = time.time() + 300


def http_get(session, url, timeout=8, headers=None, binary=False):
    r = session.get(url, timeout=timeout, headers=headers or {})
    r.encoding = 'utf-8'
    return r.content if binary else r.text


def _abs(base, href):
    if not href:
        return ""
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return base + href
    if href.startswith("http"):
        return href
    return base + "/" + href


PLAY2DETAIL_RE = re.compile(r"/(?:index\.php/)?vod/play/id/(\d+)[^\"']*")


def _to_detail_url(url):
    m = PLAY2DETAIL_RE.search(url or "")
    if not m:
        return url
    base = url.split("/index.php")[0].split("/vod/")[0]
    return f"{base}/index.php/vod/detail/id/{m.group(1)}.html"


def _extract_pans(text):
    found = {}
    for name, rx in PAN_RES:
        for m in rx.finditer(text or ""):
            u = m.group(0).rstrip("\\\"'.,;)")
            if u not in found.setdefault(name, []):
                found[name].append(u)
    return found


class QuarkDrive:
    NAME = "夸克"
    PC_API = "https://drive-pc.quark.cn/1/clouddrive"
    RICH_PREVIEW_URLS = [
        ("https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview", "https://vt.quark.cn"),
    ]
    VIDEO_ATTEMPTS = [
        ("https://drive.quark.cn/1/clouddrive", "h5", "https://vt.quark.cn"),
        ("https://drive.quark.cn/1/clouddrive", "pc", "https://pan.quark.cn"),
        ("https://drive-h.quark.cn/1/clouddrive", "h5", "https://pan.quark.cn"),
    ]
    SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)")
    SHARE_BASE = "https://pan.quark.cn/s/"
    REFERER = "https://pan.quark.cn/"
    PR = "ucpro"
    DL_PR = "pc"
    CDN_HINTS = ("drive.quark.cn", "dl-c-")

    def __init__(self, cookie=""):
        self.cookie = cookie
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": PC_UA if cookie else GUEST_UA,
            "Referer": self.REFERER,
            "Accept": "application/json, text/plain, */*",
        })
        self._stoken_cache = {}

    @classmethod
    def _parse_share(cls, share_url, passcode=""):
        s = (share_url or "").strip()
        m = cls.SHARE_RE.search(s)
        if not m:
            return "", ""
        pwd_id = m.group(1)
        url_pwd = ""
        if "pwd=" in s:
            url_pwd = s.split("pwd=", 1)[1].split("&", 1)[0].split("#", 1)[0]
        return pwd_id, (passcode or url_pwd or "")

    def _headers(self):
        h = {
            "Referer": self.REFERER,
            "User-Agent": PC_UA if self.cookie else GUEST_UA,
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h

    def _cdn_clean_headers(self):
        return {"User-Agent": GUEST_UA, "Accept": "*/*", "Accept-Encoding": "identity"}

    def cookie_header(self):
        parts = []
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                parts += ["%s=%s" % (k, v) for k, v in ck.items()]
            else:
                for c in ck:
                    parts.append("%s=%s" % (c.name, c.value))
        except Exception:
            pass
        if self.cookie:
            parts.append(self.cookie)
        return "; ".join(parts)

    def _post_json(self, url, body, headers=None, timeout=20):
        hdrs = {"User-Agent": PC_UA if self.cookie else GUEST_UA,
                "Content-Type": "application/json; charset=utf-8"}
        if headers:
            hdrs.update(headers)
        resp = self.session.post(url, json=body, headers=hdrs, timeout=timeout)
        resp.encoding = "utf-8"
        return resp.text

    def share_token(self, pwd_id, passcode=""):
        url = f"{self.PC_API}/share/sharepage/token?__t={int(time.time() * 1000)}"
        body = {"pwd_id": pwd_id, "passcode": passcode or ""}
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}, ""
        if data.get("code") != 0:
            return data, ""
        stoken = (data.get("data") or {}).get("stoken", "")
        if stoken:
            self._stoken_cache[pwd_id] = stoken
        return data, stoken

    def _get_stoken(self, pwd_id, passcode=""):
        if pwd_id in self._stoken_cache:
            return self._stoken_cache[pwd_id]
        _, stoken = self.share_token(pwd_id, passcode)
        return stoken

    def list_videos(self, share_url, passcode="", limit=0):
        pwd_id, pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        try:
            stoken = self._get_stoken(pwd_id, pc)
        except Exception:
            return []
        if not stoken:
            return []
        out = []
        self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        return out

    def _walk(self, pwd_id, stoken, pdir_fid, out, depth, limit=0, pdir_token=""):
        if depth > 12 or (limit and len(out) >= limit):
            return
        page = 1
        while True:
            params = {
                "pr": self.PR, "fr": "pc",
                "pwd_id": pwd_id, "stoken": stoken,
                "pdir_fid": pdir_fid, "force": 0,
                "_fetch_banner": 0, "_fetch_share": 0, "_fetch_total": 1,
                "_sort": "file_type:asc,file_name:asc",
                "share_fid_token": pdir_token,
                "_page": page, "_size": 50,
            }
            try:
                r = self.session.get(f"{self.PC_API}/share/sharepage/detail",
                                     params=params, headers=self._headers(), timeout=15)
                r.encoding = "utf-8"
                data = r.json()
            except Exception:
                break
            if data.get("code") != 0:
                break
            items = (data.get("data") or {}).get("list") or []
            if not items:
                break
            for it in items:
                is_dir = bool(it.get("dir")) or it.get("file_type") == 0
                if is_dir:
                    self._walk(pwd_id, stoken, it.get("fid", "0"), out, depth + 1,
                               limit, pdir_token=it.get("share_fid_token", "") or "")
                else:
                    fname = it.get("file_name", "未命名")
                    is_video = (it.get("category") in (1, 2)
                                or fname.lower().endswith(VIDEO_EXT))
                    if (it.get("file") or it.get("file_type") == 1) and is_video:
                        out.append({"fid": it.get("fid", ""),
                                    "file_name": fname,
                                    "size": it.get("size", 0) or 0,
                                    "share_fid_token": it.get("share_fid_token", "") or "",
                                    "pwd_id": pwd_id, "stoken": stoken})
                if limit and len(out) >= limit:
                    return
            meta = data.get("metadata") or {}
            size = meta.get("_size", 50)
            count = meta.get("_count", len(items))
            total = meta.get("_total", len(items))
            if count < size or page * size >= total:
                break
            page += 1

    @staticmethod
    def _iter_video_urls(data):
        if isinstance(data, dict):
            for v in data.values():
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, list):
            for v in data:
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, str) and data.startswith("http"):
            yield data

    def _rich_preview(self, pwd_id, stoken, fid, fid_token):
        for url, site in self.RICH_PREVIEW_URLS:
            headers = {
                "User-Agent": GUEST_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": site + "/",
                "Origin": site,
                "x-clouddrive-st": "null",
            }
            params = {
                "fid": fid, "fid_token": fid_token,
                "fr": "h5", "pr": self.PR,
                "pwd_id": pwd_id, "stoken": stoken,
            }
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=15)
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                dl = (d.get("data") or {}).get("download_url") or ""
                if dl:
                    return dl
            except Exception:
                continue
        return ""

    def _video_preview(self, pwd_id, stoken, fid, fid_token):
        fallback_m3u8 = ""
        for base, fr, site in self.VIDEO_ATTEMPTS:
            headers = {
                "User-Agent": GUEST_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": site + "/",
                "Origin": site,
                "x-clouddrive-st": "null",
            }
            params = {
                "fid": fid, "fid_token": fid_token,
                "fr": fr, "pr": self.PR,
                "pwd_id": pwd_id, "stoken": stoken,
                "resolution": "low,normal,high,super,2k,4k",
                "supports": "fmp4,m3u8,dolby_vision",
            }
            try:
                r = self.session.get(base + "/share/sharepage/video/preview",
                                     params=params, headers=headers, timeout=15)
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                data = d.get("data") or {}
                for v in self._iter_video_urls(data):
                    if any(hint in v for hint in self.CDN_HINTS):
                        if ".m3u8" not in v.lower():
                            return v
                        if not fallback_m3u8:
                            fallback_m3u8 = v
            except Exception:
                continue
        return fallback_m3u8

    def _warm_session(self, pwd_id, stoken):
        names = set()
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                names = set(ck.keys())
            else:
                names = {c.name for c in ck}
        except Exception:
            pass
        if "__pugs" in names:
            return
        try:
            self._walk(pwd_id, stoken, "0", [], depth=0, limit=1)
        except Exception:
            pass

    def _file_download(self, pwd_id, stoken, fid, fid_token):
        self._warm_session(pwd_id, stoken)
        body = {"fids": [fid], "fids_token": [fid_token], "pwd_id": pwd_id, "stoken": stoken}
        url = f"{self.PC_API}/file/download?pr={self.DL_PR}&fr=pc"
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}
        arr = data.get("data") or []
        if not arr:
            return {}
        it = arr[0]
        dl = it.get("download_url", "") or ""
        if not dl:
            return {}
        h = {"User-Agent": PC_UA, "Accept-Encoding": "identity", "Referer": self.REFERER.rstrip("/")}
        ck = self.cookie_header()
        if ck:
            h["Cookie"] = ck
        return {"url": dl, "size": int(it.get("size") or 0),
                "name": it.get("file_name", ""), "headers": h}

    def download_info(self, pwd_id, fid, fid_token):
        try:
            stoken = self._get_stoken(pwd_id) or ""
        except Exception:
            stoken = ""
        if not stoken:
            return {}
        if self.cookie:
            res = self._file_download(pwd_id, stoken, fid, fid_token)
            if res.get("url"):
                return res
        dl = self._rich_preview(pwd_id, stoken, fid, fid_token)
        if not dl:
            dl = self._video_preview(pwd_id, stoken, fid, fid_token)
        if dl:
            return {"url": dl, "size": 0, "name": "", "headers": self._cdn_clean_headers()}
        if not self.cookie:
            return self._file_download(pwd_id, stoken, fid, fid_token)
        return {}

    def download_url_anon(self, pwd_id, fid, fid_token):
        return self.download_info(pwd_id, fid, fid_token).get("url", "") or ""

    def play_anonymous(self, pwd_id, fid, fid_token):
        info = self.download_info(pwd_id, fid, fid_token)
        dl = info.get("url", "") or ""
        if not dl:
            return {"parse": 0, "url": "", "header": self._headers()}
        return {"parse": 0, "url": dl, "header": info.get("headers") or self._cdn_clean_headers()}

    def stream_alive(self, dl, timeout=6, headers=None):
        if not dl:
            return False
        h = dict(headers or self._cdn_clean_headers())
        h["Range"] = "bytes=0-0"
        try:
            try:
                r = requests.get(dl, headers=h, stream=True, timeout=timeout)
            except TypeError:
                r = requests.get(dl, headers=h, timeout=timeout)
            ok = r.status_code in (200, 206)
            try:
                r.close()
            except Exception:
                pass
            return ok
        except Exception:
            return False


class UCDrive(QuarkDrive):
    NAME = "UC"
    PC_API = "https://pc-api.uc.cn/1/clouddrive"
    RICH_PREVIEW_URLS = [
        ("https://pc-api.uc.cn/1/clouddrive/share/sharepage/rich_text/preview", "https://drive.uc.cn"),
        ("https://drive.uc.cn/1/clouddrive/share/sharepage/rich_text/preview", "https://drive.uc.cn"),
    ]
    VIDEO_ATTEMPTS = [
        ("https://pc-api.uc.cn/1/clouddrive", "h5", "https://drive.uc.cn"),
        ("https://pc-api.uc.cn/1/clouddrive", "pc", "https://drive.uc.cn"),
        ("https://drive.uc.cn/1/clouddrive", "h5", "https://drive.uc.cn"),
    ]
    SHARE_RE = re.compile(r"https?://drive\.uc\.cn/s/([0-9a-zA-Z]+)")
    SHARE_BASE = "https://drive.uc.cn/s/"
    REFERER = "https://drive.uc.cn/"
    PR = "UCBrowser"
    DL_PR = "UCBrowser"
    CDN_HINTS = ("drive.uc.cn", "uc.cn", "dl-c-", "quark.cn")


_LSP_TL = threading.local()


class LocalStreamProxy:
    _inst = None
    _tls_ctx = None
    _tls_lock = threading.Lock()

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def __init__(self):
        self._srv = None
        self._port = 0
        self._items = {}
        self._seq = 0
        self._lock = threading.Lock()
        self.thread = 16
        self.block = 512 << 10
        self.preload = 4 << 20
        self.cache_max = 16 << 20
        self._pool = ThreadPoolExecutor(max_workers=40)
        self._warm_pool = ThreadPoolExecutor(max_workers=8)

    def _ensure_server(self):
        if self._srv is not None:
            return True
        try:
            import http.server as _hs
            import socketserver as _ss
            outer = self

            class _Handler(_hs.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"
                timeout = 30

                def log_message(self, *a):
                    pass

                def do_HEAD(self):
                    self.do_GET()

                def do_GET(self):
                    outer._handle(self)

            class _Server(_ss.ThreadingMixIn, _hs.HTTPServer):
                daemon_threads = True
                allow_reuse_address = True

                def handle_error(self, request, client_address):
                    pass

            self._srv = _Server(("127.0.0.1", 0), _Handler)
            self._port = self._srv.server_address[1]
            threading.Thread(target=self._srv.serve_forever,
                             kwargs={"poll_interval": 0.3}, daemon=True).start()
            return True
        except Exception:
            self._srv = None
            return False

    def base_url(self):
        return "http://127.0.0.1:%d" % self._port

    def register(self, url, headers=None, size=0, refresh=None):
        if not url or not self._ensure_server():
            return ""
        it = {"url": url, "headers": dict(headers or {}), "size": int(size or 0),
              "refresh": refresh, "cache": {}, "corder": [], "csize": 0, "busy": {},
              "_clock": threading.Lock()}
        with self._lock:
            self._seq += 1
            sid = "%08x" % ((self._seq * 2654435761) & 0xFFFFFFFF)
            self._items[sid] = it
            if len(self._items) > 96:
                for k in list(self._items.keys())[:48]:
                    self._items.pop(k, None)
        self._start_warm(it)
        return sid

    @staticmethod
    def _tls():
        if LocalStreamProxy._tls_ctx is None:
            with LocalStreamProxy._tls_lock:
                if LocalStreamProxy._tls_ctx is None:
                    try:
                        LocalStreamProxy._tls_ctx = _lsp_ssl._create_unverified_context()
                    except Exception:
                        ctx = _lsp_ssl.create_default_context()
                        ctx.check_hostname = False
                        ctx.verify_mode = _lsp_ssl.CERT_NONE
                        LocalStreamProxy._tls_ctx = ctx
        return LocalStreamProxy._tls_ctx

    @staticmethod
    def _split(url):
        u = _lsp_urlsplit(url)
        scheme = (u.scheme or "https").lower()
        host = u.hostname or ""
        port = u.port or (443 if scheme == "https" else 80)
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        return scheme, host, port, path

    def _conn(self, url):
        scheme, host, port, _p = self._split(url)
        key = (scheme, host, port)
        c = getattr(_LSP_TL, "c", None)
        if c is not None and getattr(_LSP_TL, "k", None) == key:
            return c
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        if scheme == "https":
            c = _lsp_http.HTTPSConnection(host, port, timeout=30, context=self._tls())
        else:
            c = _lsp_http.HTTPConnection(host, port, timeout=30)
        _LSP_TL.c = c
        _LSP_TL.k = key
        return c

    @staticmethod
    def _drop():
        c = getattr(_LSP_TL, "c", None)
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        _LSP_TL.c = None
        _LSP_TL.k = None

    def _maybe_refresh(self, it):
        if not it.get("refresh"):
            return False
        lock = it.setdefault("_rlock", threading.Lock())
        with lock:
            if time.time() - it.get("_refreshed_at", 0) < 15:
                return bool(it.get("url"))
            it["_refreshed_at"] = time.time()
            try:
                url, headers = it["refresh"]() or ("", {})
                if url:
                    it["url"] = url
                    it["headers"] = dict(headers or {})
                    return True
            except Exception:
                pass
            return False

    def _fetch_block(self, it, start, end):
        sh = int(it.get("shift") or 0)
        want = end - start + 1
        if want <= 0:
            return b""
        for attempt in range(3):
            url = it.get("url") or ""
            if not url:
                return b""
            h = dict(it.get("headers") or {})
            h["Range"] = "bytes=%d-%d" % (start + sh, end + sh)
            h["Accept-Encoding"] = "identity"
            h.setdefault("User-Agent", "Mozilla/5.0")
            try:
                _scheme, _host, _port, path = self._split(url)
                c = self._conn(url)
                c.request("GET", path, headers=h)
                r = c.getresponse()
                if r.status not in (200, 206):
                    try:
                        r.read(8192)
                    except Exception:
                        pass
                    self._drop()
                    if self._maybe_refresh(it):
                        continue
                    return b""
                buf, got = [], 0
                while got < want:
                    d = r.read(min(131072, want - got))
                    if not d:
                        break
                    buf.append(d)
                    got += len(d)
                if r.status == 200:
                    # 上游忽略 Range 返回全量流时主动断开连接，避免残留数据污染长连接复用
                    self._drop()
                if got >= want:
                    return b"".join(buf)[:want]
                self._drop()
            except Exception:
                self._drop()
                if attempt < 2 and self._maybe_refresh(it):
                    continue
        return b""

    def _total_size(self, it):
        if it.get("size"):
            return it["size"]
        lock = it.setdefault("_slock", threading.Lock())
        with lock:
            if it.get("size"):
                return it["size"]
            sh = int(it.get("shift") or 0)
            url = it.get("url") or ""
            try:
                h = dict(it.get("headers") or {})
                h["Range"] = "bytes=%d-%d" % (sh, sh)
                h["Accept-Encoding"] = "identity"
                h.setdefault("User-Agent", "Mozilla/5.0")
                _scheme, _host, _port, path = self._split(url)
                c = self._conn(url)
                c.request("GET", path, headers=h)
                r = c.getresponse()
                m = re.search(r"/(\d+)\s*$", r.getheader("Content-Range") or "")
                if m:
                    it["size"] = int(m.group(1))
                ct = r.getheader("Content-Type")
                if ct:
                    it["ctype"] = ct
                try:
                    r.read(4096)
                except Exception:
                    pass
                self._drop()
            except Exception:
                self._drop()
        return it.get("size") or 0

    @staticmethod
    def _parse_range(hdr, total):
        start, end = 0, (total - 1 if total else 0)
        if hdr:
            m = re.search(r"bytes=(\d*)-(\d*)", hdr)
            if m:
                s, e = m.group(1), m.group(2)
                if s == "" and e:
                    n = int(e)
                    start = max(0, total - n)
                    end = total - 1
                else:
                    start = int(s or 0)
                    end = int(e) if e else (total - 1 if total else start)
        if total and end >= total:
            end = total - 1
        if end < start:
            end = start
        return start, end

    def _sniff(self, it):
        lock = it.setdefault("_slock", threading.Lock())
        with lock:
            if "_sniffed" in it:
                return
            it["_sniffed"] = True
            head = b""
            try:
                head = self._fetch_range(it, 0, 511) or b""
            except Exception:
                pass
            it["shift"], it["ctype"] = self._sniff_head(head, it.get("url") or "")

    @staticmethod
    def _sniff_head(head, url):
        shift, ctype = 0, ""
        if head:
            i = head.find(b"\x1a\x45\xdf\xa3", 0, 48)
            j = head.find(b"ftyp", 0, 48)
            if j >= 4 and not (8 <= int.from_bytes(head[j - 4:j], "big") <= 64):
                j = -1
            if i >= 0 and (j < 4 or i <= j - 4):
                shift, ctype = i, "video/x-matroska"
            elif j >= 4:
                shift = j - 4
                ctype = "video/quicktime" if head[j + 4:j + 6] == b"qt" else "video/mp4"
            elif head[:3] == b"FLV":
                ctype = "video/x-flv"
            elif len(head) >= 377 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47:
                ctype = "video/mp2t"
            elif head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
                ctype = "audio/mpeg"
        if not ctype:
            ctype = LocalStreamProxy._ext_mime(url)
        return shift, ctype

    @staticmethod
    def _ext_mime(url):
        ext = os.path.splitext((url or "").split("?")[0].lower())[1]
        return {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".flv": "video/x-flv",
                ".ts": "video/mp2t", ".m3u8": "application/vnd.apple.mpegurl",
                ".avi": "video/x-msvideo", ".mov": "video/quicktime"}.get(ext, "video/mp4")

    def _fetch_range(self, it, start, end):
        return self._fetch_block(it, start, end)

    def _chunk(self, off):
        if off < (16 << 20):
            return 64 << 10
        if off < (64 << 20):
            return 128 << 10
        return max(65536, int(self.block or (256 << 10)))

    def _cache_get(self, it, p, expected_len):
        clock = it.get("_clock")
        if clock is None:
            hit = it.get("cache", {}).get(p)
            return hit if (hit is not None and len(hit) == expected_len) else None
        with clock:
            hit = it.get("cache", {}).get(p)
            return hit if (hit is not None and len(hit) == expected_len) else None

    def _cache_put(self, it, p, d):
        clock = it.setdefault("_clock", threading.Lock())
        with clock:
            cache = it.get("cache")
            if cache is None or p in cache:
                return
            cache[p] = d
            it["csize"] = it.get("csize", 0) + len(d)
            order = it.setdefault("corder", [])
            order.append(p)
            cap = max(4 << 20, int(self.cache_max or (16 << 20)))
            while it["csize"] > cap and order:
                k = order.pop(0)
                old = cache.pop(k, None)
                if old is not None:
                    it["csize"] -= len(old)

    def _queue_block(self, it, p, b, pool=None):
        want_len = b - p + 1
        clock = it.setdefault("_clock", threading.Lock())
        with clock:
            hit = it.get("cache", {}).get(p)
            if hit is not None and len(hit) == want_len:
                return None
            busy = it.setdefault("busy", {})
            cur = busy.get(p)
            if cur is not None and cur[0] == b and not cur[1].cancelled():
                return cur[1]
            f = (pool or self._pool).submit(self._fetch_block, it, p, b)
            busy[p] = (b, f)

        def _done(ff, p=p, b=b):
            d = b""
            if not ff.cancelled():
                try:
                    d = ff.result()
                except Exception:
                    d = b""
            if d and len(d) == b - p + 1:
                self._cache_put(it, p, d)
            with clock:
                cur2 = it.get("busy", {}).get(p)
                if cur2 is not None and cur2[1] is ff:
                    it["busy"].pop(p, None)

        f.add_done_callback(_done)
        return f

    def _start_warm(self, it):
        if it.get("warm") or self.preload <= 0:
            return
        it["warm"] = True

        def run():
            try:
                self._sniff(it)
                total = self._total_size(it) - int(it.get("shift") or 0)
                if total <= 0:
                    return
                top = min(total, self.preload)
                jobs, p = [], 0
                while p < top:
                    b = min(top - 1, p + self._chunk(p) - 1)
                    jobs.append((p, b))
                    p = b + 1
                for a, b in jobs:
                    self._queue_block(it, a, b, pool=self._warm_pool)
            except Exception:
                pass

        try:
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            pass

    def _pump(self, it, handler, start, end):
        total = end - start + 1
        if total <= 0:
            return True
        wfile = handler.wfile
        bounds, pos = [], start
        while pos <= end:
            b = min(end, pos + self._chunk(pos - start) - 1)
            bounds.append((pos, b))
            pos = b + 1
        n = len(bounds)
        W = max(1, int(self.thread or 16))
        look = min(n, W + max(4, W // 2))
        pending = {}
        idx = 0

        def push(i):
            p, b = bounds[i]
            hit = self._cache_get(it, p, b - p + 1)
            if hit is not None:
                pending[p] = hit
                return
            pending[p] = self._queue_block(it, p, b)

        while idx < look:
            push(idx)
            idx += 1

        ok = True
        try:
            for k in range(n):
                p, b = bounds[k]
                v = pending.pop(p, None)
                if v is None:
                    hit = self._cache_get(it, p, b - p + 1)
                    if hit is not None:
                        v = hit
                    else:
                        v = self._queue_block(it, p, b) or self._pool.submit(self._fetch_block, it, p, b)
                if isinstance(v, bytes):
                    d = v
                else:
                    try:
                        d = v.result(timeout=90)
                    except Exception:
                        d = b""
                if not d:
                    ok = False
                    break
                try:
                    wfile.write(d)
                    wfile.flush()
                except Exception:
                    ok = False
                    break
                while idx < n and len(pending) < look:
                    push(idx)
                    idx += 1
        finally:
            if not ok and pending:
                for v in pending.values():
                    if not isinstance(v, bytes) and hasattr(v, "cancel"):
                        try:
                            v.cancel()
                        except Exception:
                            pass
        return ok

    @staticmethod
    def _empty(handler, code):
        try:
            handler.send_response(code)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
        except Exception:
            pass

    def _handle(self, handler):
        try:
            path = handler.path.split("?")[0].strip("/")
            parts = path.split("/")
            if len(parts) != 2 or parts[0] not in ("s", "probe"):
                self._empty(handler, 404)
                return
            mode, sid = parts
            with self._lock:
                it = self._items.get(sid)
            if not it:
                self._empty(handler, 404)
                return
            if mode == "probe":
                body = self._fetch_range(it, 0, 255)
                handler.send_response(200 if body else 502)
                handler.send_header("Content-Type", "application/octet-stream")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                if body:
                    handler.wfile.write(body)
                return
            self._sniff(it)
            total = self._total_size(it) - int(it.get("shift") or 0)
            if total <= 0:
                self._empty(handler, 502)
                return
            raw = handler.headers.get("Range") or ""
            first = re.search(r"bytes=(\d+)", raw)
            if first and total and int(first.group(1)) >= total:
                handler.send_response(416)
                handler.send_header("Content-Range", "bytes */%d" % total)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            start, end = self._parse_range(raw, total)
            length = end - start + 1
            has_range = bool(handler.headers.get("Range"))
            handler.send_response(206 if has_range else 200)
            handler.send_header("Content-Type", it.get("ctype") or self._ext_mime(it.get("url") or ""))
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Content-Length", str(length))
            if has_range:
                handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
            handler.end_headers()
            if handler.command == "HEAD":
                return
            if not self._pump(it, handler, start, end):
                handler.close_connection = True
        except Exception:
            try:
                handler.send_response(500)
                handler.send_header("Content-Length", "0")
                handler.end_headers()
            except Exception:
                pass


FILTERS_WEBSHARE = {
    "cateId": [{"n": "电影", "v": "1"}, {"n": "剧集", "v": "2"}, {"n": "综艺", "v": "3"},
               {"n": "动漫", "v": "4"}, {"n": "纪录片", "v": "5"}, {"n": "短剧", "v": "26"}],
    "class": [{"n": "全部", "v": ""}, {"n": "Netflix", "v": "Netflix"},
              {"n": "惊悚", "v": "惊悚"}, {"n": "悬疑", "v": "悬疑"}, {"n": "剧情", "v": "剧情"},
              {"n": "灾难", "v": "灾难"}, {"n": "冒险", "v": "冒险"}, {"n": "动作", "v": "动作"},
              {"n": "科幻", "v": "科幻"}, {"n": "喜剧", "v": "喜剧"}, {"n": "爱情", "v": "爱情"},
              {"n": "奇幻", "v": "奇幻"}, {"n": "恐怖", "v": "恐怖"}, {"n": "战争", "v": "战争"},
              {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"}, {"n": "古装", "v": "古装"},
              {"n": "武侠", "v": "武侠"}, {"n": "权谋", "v": "权谋"}, {"n": "家庭", "v": "家庭"},
              {"n": "历史", "v": "历史"}, {"n": "传记", "v": "传记"}, {"n": "警匪", "v": "警匪"},
              {"n": "江湖", "v": "江湖"}, {"n": "职场", "v": "职场"}, {"n": "音乐", "v": "音乐"},
              {"n": "歌舞", "v": "歌舞"}, {"n": "运动", "v": "运动"}, {"n": "励志", "v": "励志"},
              {"n": "同xing", "v": "同xing"}, {"n": "换身", "v": "换身"}],
    "area": [{"n": "全部", "v": ""}, {"n": "大陆", "v": "大陆"}, {"n": "香港", "v": "香港"},
             {"n": "台湾", "v": "台湾"}, {"n": "美国", "v": "美国"}, {"n": "韩国", "v": "韩国"},
             {"n": "日本", "v": "日本"}, {"n": "英国", "v": "英国"}, {"n": "泰国", "v": "泰国"},
             {"n": "法国", "v": "法国"}, {"n": "印度", "v": "印度"}, {"n": "西班牙", "v": "西班牙"},
             {"n": "俄罗斯", "v": "俄罗斯"}, {"n": "加拿大", "v": "加拿大"},
             {"n": "澳大利亚", "v": "澳大利亚"}, {"n": "意大利", "v": "意大利"},
             {"n": "德国", "v": "德国"}, {"n": "其他", "v": "其他"}],
    "year": [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(2026, 1999, -1)],
    "by": [{"n": "最新", "v": "time"}, {"n": "最热", "v": "hits"}, {"n": "高分好评", "v": "score"}],
}

FILTERS_WOGG = {
    "cateId": [{"n": "综艺", "v": "zongyi"}, {"n": "动漫", "v": "dongman"},
               {"n": "纪录片", "v": "jilupian"}],
    "class": FILTERS_WEBSHARE["class"],
    "area": FILTERS_WEBSHARE["area"],
    "year": FILTERS_WEBSHARE["year"],
    "by": FILTERS_WEBSHARE["by"],
}
WOGG_CATS = [{"n": "玩偶电影", "v": "1"}, {"n": "玩偶剧集", "v": "2"},
             {"n": "动漫", "v": "3"}, {"n": "综艺", "v": "4"},
             {"n": "音乐", "v": "5"}, {"n": "短漫剧", "v": "6"}]

CAT_ALIASES = {
    "1":  ("电影", "影片"),
    "2":  ("剧集", "电视剧", "连续剧"),
    "3":  ("综艺", "娱乐"),
    "4":  ("动漫", "动画", "卡通"),
    "5":  ("纪录片", "纪录"),
    "26": ("短剧", "微短剧"),
}
_CAT_SKIP_PREFIX = ("更多", "全部", "查看", "首页")


def maccms_categories(site):
    if site.get("type") == "wogg":
        return FILTERS_WOGG["cateId"]
    return FILTERS_WEBSHARE["cateId"]


def webshare_type_map(site):
    if "_typemap" in site:
        return site["_typemap"]
    tmap = None
    try:
        _ensure_url(site)
        pairs = []
        for path in ("/", "/index.php/vod/show/id/1.html"):
            try:
                html = http_get(site["session"], site["url"] + path, timeout=8)
            except Exception:
                continue
            if BeautifulSoup is not None:
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.select("a[href*='/vod/type/id/'], a[href*='/vod/show/id/']"):
                    m = re.search(r"/id/(\d+)", a.get("href", ""))
                    name = (a.get("title") or a.get_text(strip=True) or "").strip()
                    if m and name:
                        pairs.append((m.group(1), name))
            else:
                for m in re.finditer(r'<a[^>]*href="[^"]*/vod/(?:type|show)/id/(\d+)[^"]*"[^>]*>(.*?)</a>',
                                     html, re.S):
                    name = re.sub(r"<[^>]+>", "", m.group(2)).strip()
                    if name:
                        pairs.append((m.group(1), name))
            if pairs:
                break
        clean, seen = [], set()
        for rid, name in pairs:
            name = name.replace("\xa0", "").replace("&nbsp;", "").strip()
            if not name or name.startswith(_CAT_SKIP_PREFIX) or (rid, name) in seen:
                continue
            seen.add((rid, name))
            clean.append((rid, name))
        if clean:
            tmap = {}
            for std, aliases in CAT_ALIASES.items():
                for rid, name in clean:
                    if any(a in name for a in aliases):
                        tmap.setdefault(std, rid)
                        break
            if not tmap:
                ids = {rid for rid, _ in clean}
                if {"1", "2", "3", "4"} <= ids:
                    tmap = {"1": "1", "2": "2", "3": "3", "4": "4"}
    except Exception:
        tmap = None
    site["_typemap"] = tmap
    return tmap


def resolve_webshare_cat(site, std_id):
    tmap = webshare_type_map(site)
    if tmap is None:
        return str(std_id)
    return tmap.get(str(std_id))


def maccms_category_url(site, cat_id, pg, extend):
    extend = extend or {}
    cls = quote(extend.get("class", "") or "")
    area = quote(extend.get("area", "") or "")
    year = extend.get("year", "") or ""
    by = extend.get("by", "") or ""
    if site.get("type") == "wogg":
        return f"{site['url']}/vodshow/{cat_id}-{area}-{by}-{cls}-----{pg}---{year}.html"
    if cls or area or year or by:
        u = f"{site['url']}/index.php/vod/show"
        if area:
            u += f"/area/{area}"
        if by:
            u += f"/by/{by}"
        if cls:
            u += f"/class/{cls}"
        u += f"/id/{cat_id}/page/{pg}"
        if year:
            u += f"/year/{year}"
        return u + ".html"
    return f"{site['url']}/index.php/vod/show/id/{cat_id}/page/{pg}.html"



def _regex_parse_cards(html, base):
    """纯标准库正则兜底：解析 MACCMS 首页/分类/搜索卡片（Chaquopy 无 bs4 时使用）"""
    if not html:
        return []
    vods = []
    seen = set()
    blocks = re.split(r'<div[^>]*class="[^"]*(?:module-item|module-card-item|module-search-item)[^"]*"[^>]*>', html)
    for blk in blocks[1:]:
        blk = blk[:6000]
        m = re.search(r'<a[^>]*href="([^"]+)"[^>]*>', blk)
        if not m:
            continue
        href = m.group(1)
        tm = re.search(r'title="([^"]*)"', m.group(0))
        if not tm or not tm.group(1).strip():
            tm = re.search(r'<h3[^>]*>(.*?)</h3>|<div[^>]*class="[^"]*(?:module-item-title|video-name)[^"]*"[^>]*>(.*?)</div>', blk, re.S)
            title = re.sub(r'<[^>]+>', '', tm.group(1) or tm.group(2) or '').strip() if tm else ''
        else:
            title = tm.group(1).strip()
        if not title or not href:
            continue
        vid = _to_detail_url(_abs(base, href))
        if vid in seen:
            continue
        seen.add(vid)
        pm = re.search(r'<img[^>]*>', blk, re.S)
        pic = ''
        if pm:
            p2 = re.search(r'(?:data-src|data-original|src)="([^"]+)"', pm.group(0))
            pic = p2.group(1) if p2 else ''
        rm = re.search(r'class="[^"]*(?:module-item-text|module-item-note|video-info-aux)[^"]*"[^>]*>(.*?)</', blk, re.S)
        remark = re.sub(r'<[^>]+>', '', rm.group(1)).strip() if rm else ''
        vods.append({'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': remark})
    return vods

def maccms_parse_list(site, html):
    if BeautifulSoup is None:
        return _regex_parse_cards(html, site["url"])
    soup = BeautifulSoup(html, "html.parser")
    vods = []
    for item in soup.select(".module-item"):
        link = item.select_one(".module-item-pic a") or item.select_one("a")
        if link is None and item.name == "a" and item.get("href"):
            link = item
        title = item.select_one(".module-item-title") or item.select_one(".module-poster-item-title")
        pic = item.select_one(".module-item-pic img") or item.select_one("img")
        remark = item.select_one(".module-item-text") or item.select_one(".module-item-note")
        if link and (title or link.get("title")):
            vods.append({
                "vod_id": _to_detail_url(_abs(site["url"], link.get("href", ""))),
                "vod_name": (title.get_text(strip=True) if title else "") or link.get("title", ""),
                "vod_pic": (pic.get("data-src") or pic.get("data-original") or pic.get("src")) if pic else "",
                "vod_remarks": remark.get_text(strip=True) if remark else "",
            })
    if not vods:
        for item in soup.select(".module-card-item, .module-search-item, .module-items .module-item"):
            link = item.select_one("a")
            pic = item.select_one("img")
            if link and link.get("href"):
                name = link.get("title") or (pic.get("alt") if pic else "") or link.get_text(strip=True)
                vods.append({"vod_id": _to_detail_url(_abs(site["url"], link["href"])),
                             "vod_name": name,
                             "vod_pic": (pic.get("data-src") or pic.get("src")) if pic else "",
                             "vod_remarks": ""})
    return vods


def maccms_category_html(site, tid, pg, extend):
    cat_id = (extend or {}).get("cateId") or maccms_categories(site)[0]["v"]
    if site["type"] == "webshare":
        cat_id = resolve_webshare_cat(site, cat_id)
        if cat_id is None:
            return []
    html = http_get(site["session"], maccms_category_url(site, cat_id, pg, extend or {}))
    return maccms_parse_list(site, html)


def maccms_search(site, key, pg, timeout=8):
    if site.get("type") == "wogg":
        url = f"{site['url']}/vodsearch/-------------.html?wd={quote(key)}&submit="
        html = http_get(site["session"], url, timeout=timeout)
        return maccms_parse_list(site, html)
    url = f"{site['url']}/index.php/vod/search/page/{pg}/wd/{quote(key)}.html"
    html = http_get(site["session"], url, timeout=timeout)
    if BeautifulSoup is None:
        return _regex_parse_cards(html, site["url"])
    soup = BeautifulSoup(html, "html.parser")
    vods = []
    for card in soup.select(".module-search-item"):
        link = card.select_one("a")
        title = card.select_one("h3") or card.select_one(".module-item-title")
        pic = card.select_one("img")
        remark = card.select_one(".video-info-aux") or card.select_one(".module-item-text")
        if link and title:
            vods.append({
                "vod_id": _to_detail_url(_abs(site["url"], link.get("href", ""))),
                "vod_name": title.get_text(strip=True),
                "vod_pic": (pic.get("data-src") or pic.get("src")) if pic else "",
                "vod_remarks": remark.get_text(strip=True) if remark else "",
            })
    if not vods:
        vods = maccms_parse_list(site, html)
    return vods


def maccms_detail_pans(site, detail_url, timeout=10):
    html = http_get(site["session"], _to_detail_url(detail_url), timeout=timeout)
    found = {}
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for row in soup.select(".module-row-text"):
            link_elem = row.select_one("[data-clipboard-text]")
            if link_elem:
                url = link_elem.get("data-clipboard-text", "")
                for name, rx in PAN_RES:
                    if rx.search(url):
                        found.setdefault(name, [])
                        if url not in found[name]:
                            found[name].append(url)
    if not found:
        found = _extract_pans(html)
    return found, html


def maccms_api_list(site, cat_id, pg):
    try:
        url = (f"{site['url']}/index.php/ajax/data?mid=1&tid={quote(str(cat_id))}"
               f"&page={pg}&limit=20")
        data = json.loads(http_get(site["session"], url, timeout=8))
    except Exception:
        return [], []
    if not isinstance(data, dict) or str(data.get("code")) not in ("1", "200"):
        return [], []
    items = data.get("list") or []
    vods = []
    for it in items:
        name = (it.get("vod_name") or "").strip()
        if not name:
            continue
        link = it.get("detail_link") or ""
        if not link:
            vid = it.get("vod_id")
            link = f"/index.php/vod/detail/id/{vid}.html" if vid else ""
        if not link:
            continue
        pic = it.get("vod_pic") or ""
        if pic and not pic.startswith("http"):
            pic = _abs(site["url"], pic)
        vods.append({"vod_id": _to_detail_url(_abs(site["url"], link)),
                     "vod_name": name,
                     "vod_pic": pic,
                     "vod_remarks": it.get("vod_remarks") or (it.get("vod_time") or "")[:10]})
    return vods, items


def _maccms_api_match(items, cat_id):
    if len(items) < 3:
        return False
    want = str(cat_id)
    hit = 0
    for it in items:
        if str(it.get("type_id")) == want or str(it.get("type_id_1")) == want:
            hit += 1
    return hit >= len(items) * 0.9


def maccms_category(site, tid, pg, extend):
    ext = dict(extend or {})
    cat_id = ext.get("cateId") or maccms_categories(site)[0]["v"]
    if site["type"] == "webshare":
        real = resolve_webshare_cat(site, cat_id)
        if real is None:
            return []
        cache = site.setdefault("_api_ok", {})
        key = str(real)
        if cache.get(key) is not False:
            vods, raw = maccms_api_list(site, real, pg)
            if vods and _maccms_api_match(raw, real):
                cache[key] = True
                return vods
            if pg == 1:
                cache[key] = False
    return maccms_category_html(site, tid, pg, extend)


# ===== 跨站聚合：详情页并发搜索其他站点的同名夸克资源 =====
AGGREGATE_SITES = [
    {'id': '多多', 'site': ['https://tv.yydsys.top', 'https://tv.yydsys.cc', 'https://tv.214521.xyz']},
    {'id': '二小', 'site': ['https://www.2xiaopan.top', 'https://2xiaopan.top',
                 'https://www.erxiaozhan.top', 'https://www.2xiaozhan.top', 'https://wexwp.cc']},
    {'id': '快映', 'site': ['http://38.76.197.172:12521']},
    {'id': '木偶', 'site': ['https://123.666291.xyz', 'https://666.666291.xyz',
                 'https://www.muou.site', 'https://www.muou.asia']},
    {'id': '欧歌', 'site': ['https://woog.nxog.eu.org', 'https://woog.nxog.fun', 'https://woog.430520.xyz']},
    {'id': '花卷', 'site': ['https://www.hjzhencai.top']},
    {'id': '虎斑', 'site': ['http://38.76.197.172:16969']},
    {'id': '小斑', 'site': ['http://38.76.197.172:12521']},
    {'id': '玩偶', 'type': 'wogg', 'site': ['https://woggpan.888484.xyz',
              'http://edgeong.wogg.333232.xyz', 'https://www.wogg.net',
              'https://wogg.xxooo.cf', 'https://woggpan.xxooo.cf']},
]
AGG_SEARCH_TIMEOUT = 6.0
AGG_HTTP_TIMEOUT = 4.0
MAIN_SITE = AGGREGATE_SITES[0]


def _site_state(site_def):
    st = dict(site_def)
    st.setdefault("type", "webshare")
    st["session"] = make_session(WOGG_UA if st["type"] == "wogg" else MOBILE_UA)
    st["url"] = st["site"][0]
    return st


def _agg_search_vods(site, key, pg, dead_cache):
    """在单个站点搜索，返回带详情链接的 vod 列表"""
    sid = site.get("id", "")
    now = time.time()
    ent = dead_cache.get(sid)
    if ent and now < ent:
        return []
    st = _site_state(site)
    try:
        _ensure_url(st)
        return maccms_search(st, key, pg, timeout=AGG_HTTP_TIMEOUT)
    except Exception:
        dead_cache[sid] = now + 300
        return []

_AGG_NAME_RE = re.compile(r'[\s:：·．.\-—_／/《》【】\[\]()（）"，,。？?！!]+')


def _agg_norm_name(s):
    return _AGG_NAME_RE.sub("", (s or "")).lower()


def _agg_search_site(site, title, dead_cache):
    """在另一个站点搜索片名，命中同名资源后抓取详情页并提取夸克链接"""
    sid = site.get("id", "")
    now = time.time()
    ent = dead_cache.get(sid)
    if ent and now < ent:
        return []
    st = dict(site)
    st["type"] = "webshare"
    st["session"] = make_session()
    st["url"] = st["site"][0]
    try:
        _ensure_url(st)
        vods = maccms_search(st, title, 1, timeout=AGG_HTTP_TIMEOUT)
    except Exception:
        dead_cache[sid] = time.time() + 300
        return []
    want = _agg_norm_name(title)
    hit = None
    for v in vods or []:
        if _agg_norm_name(v.get("vod_name", "")) == want:
            hit = v
            break
    if hit is None:
        for v in vods or []:
            n = _agg_norm_name(v.get("vod_name", ""))
            if n and (want in n or n in want):
                hit = v
                break
    if not hit or not hit.get("vod_id"):
        return []
    try:
        pans, _html = maccms_detail_pans(st, hit["vod_id"], timeout=AGG_HTTP_TIMEOUT)
    except Exception:
        dead_cache[sid] = time.time() + 300
        return []
    return (pans.get("夸克") or []) + (pans.get("UC") or [])


class Spider(Spider):
    def __init__(self):
        self.site = None
        self.quark = None
        self.uc = None
        self.proxy = None
        self.accel_on = True
        self.fast_filter = True
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._agg_cache = {}
        self._agg_dead = {}
        self._site_states = {}
        self._file_cache = {}
        self._prefetch = {}
        self.pan_thread = 8
        self._proxy_ok_at = 0

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend else (extend or {})
        except Exception:
            ext = {}
        site = dict(SITE)
        site["session"] = make_session()
        site["url"] = site["site"][0]
        ck = ext.get(SITE["id"] + "cookie", "")
        if SITE["type"] == "bbs" and ck:
            site["extra_headers"] = {"Cookie": ck}
        self.site = site
        self.quark = QuarkDrive(ext.get("quark_cookie", "") or ext.get("cookie", ""))
        self.uc = UCDrive(ext.get("uc_cookie", ""))
        self.proxy = LocalStreamProxy.instance()
        self.accel_on = str(ext.get("accel", "1")).strip().lower() not in ("0", "false", "no", "off")
        try:
            self.proxy.thread = max(1, min(64, int(ext.get("accel_thread", "16") or 16)))
        except Exception:
            self.proxy.thread = 16
        try:
            blk_kb = int(ext.get("accel_block_kb", "512") or 512)
            self.proxy.block = max(128, min(2048, blk_kb)) << 10
        except Exception:
            self.proxy.block = 512 << 10
        self.fast_filter = str(ext.get("fast", "1")) == "1"
        self._play_cache = {}
        self._slow_cache = {}
        self._link_cache = {}
        self._agg_cache = {}
        self._agg_dead = {}
        self._site_states = {}
        self._file_cache = {}
        self._prefetch = {}
        self.pan_thread = max(1, min(32, int(ext.get("pan_thread", "8") or 8)))
        self._proxy_ok_at = 0

    def getName(self):
        return SITE["name"]

    def homeContent(self, filter):
        classes = [{"type_id": c["v"], "type_name": c["n"]} for c in FILTERS_WEBSHARE["cateId"]]
        res = {"class": classes}
        if filter:
            f = FILTERS_WEBSHARE
            rows = [{"key": "cateId", "name": "分类", "value": f["cateId"]},
                    {"key": "by", "name": "排序", "value": f["by"]},
                    {"key": "class", "name": "类型", "value": f["class"]},
                    {"key": "area", "name": "地区", "value": f["area"]},
                    {"key": "year", "name": "年份", "value": f["year"]},
                    {"key": "quark", "name": "夸克", "value": [{"n": "不限", "v": "0"}, {"n": "仅夸克免登", "v": "1"}]}]
            res["filters"] = {c["type_id"]: rows for c in classes}
        return res

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        _ensure_url(self.site)
        ext = dict(extend or {})
        if str(tid) != str(SITE["id"]) and not ext.get("cateId"):
            ext["cateId"] = tid
        try:
            vods = maccms_category(self.site, tid, pg, ext)
        except Exception:
            vods = []
        if vods:
            self._prefetch_async(vods[0].get("vod_name", ""))
        if vods and str(ext.get("quark")) == "1":
            vods = self._verify_pan(vods, check_play=not self.fast_filter)
        for v in vods:
            v["vod_id"] = MAIN_SITE["id"] + "@" + str(v["vod_id"])
        return {"list": vods, "page": pg, "pagecount": 999, "limit": 90, "total": 999999}

    def _prefetch_async(self, title):
        """浏览搜索/列表时后台预取各站夸克链接，点详情时直接命中"""
        key = _agg_norm_name(title)
        if not key:
            return
        ent = self._prefetch.get(key)
        if ent and time.time() - ent["t"] < 900:
            return
        ent = {"links": {}, "t": time.time()}
        self._prefetch[key] = ent
        for s in AGGREGATE_SITES:
            def task(site=s):
                try:
                    links = _agg_search_site(site, title, self._agg_dead)
                except Exception:
                    links = []
                if links:
                    ent["links"][site["id"]] = links
                ent["t"] = time.time()
            threading.Thread(target=task, daemon=True).start()

    def searchContent(self, key, quick, pg="1"):
        """5 个站点并发搜索，vod_id 前缀标记来源站点"""
        pg = int(pg or 1)
        self._prefetch_async(key)
        box = {}
        threads = []
        for s in AGGREGATE_SITES:
            t = threading.Thread(
                target=lambda s=s: box.__setitem__(s["id"], _agg_search_vods(s, key, pg, self._agg_dead)),
                daemon=True)
            t.start()
            threads.append((s["id"], t))
        deadline = time.time() + AGG_SEARCH_TIMEOUT
        for _sid, t in threads:
            t.join(max(0.1, deadline - time.time()))
        vods, seen = [], set()
        for s in AGGREGATE_SITES:
            for v in box.get(s["id"]) or []:
                k = _agg_norm_name(v.get("vod_name", ""))
                if not k or k in seen:
                    continue
                seen.add(k)
                v["vod_id"] = s["id"] + "@" + str(v["vod_id"])
                vods.append(v)
        return {"list": vods}

    def _site_state_for(self, sid):
        """按来源站点取得带会话的站点状态"""
        st = self._site_states.get(sid)
        if st is None:
            base = next((s for s in AGGREGATE_SITES if s["id"] == sid), MAIN_SITE)
            st = _site_state(base)
            self._site_states[sid] = st
        _ensure_url(st)
        return st

    def detailContent(self, array):
        if not array:
            return {"list": []}
        vod_id = array[0]
        if "@" not in vod_id:
            pans = {}
            for name, rx in PAN_RES:
                if rx.search(vod_id):
                    pans[name] = [vod_id]
            if not pans:
                return {"list": [{"vod_id": vod_id, "vod_name": vod_id, "vod_pic": "",
                                  "vod_play_from": "直连$$$嗅探$$$解析",
                                  "vod_play_url": "播放$%s$$$播放$%s$$$播放$%s" % (vod_id, vod_id, vod_id)}]}
            return {"list": [self._build_vod(vod_id, vod_id, "",
                                             [(MAIN_SITE["id"], (pans.get("夸克") or []) + (pans.get("UC") or []))])]}
        source, real_id = vod_id.split("@", 1)
        st = self._site_state_for(source)
        title, pic, content = "", "", ""
        own_links = []
        try:
            pans, raw_html = maccms_detail_pans(st, real_id)
            soup = BeautifulSoup(raw_html, "html.parser") if BeautifulSoup else None
            title = (soup.select_one("h1") or soup.select_one("title")).get_text(strip=True) if soup else ""
            if soup:
                img = soup.select_one(".module-item-pic img") or soup.select_one(".video-cover img")
                if img:
                    pic = img.get("data-src") or img.get("src", "")
                info = soup.select_one(".module-info-introduction-content") or soup.select_one(".vod_content")
                content = info.get_text(strip=True) if info else ""
            own_links = pans.get("夸克") or []
        except Exception:
            own_links = []
        groups = []
        if own_links:
            groups.append((source, own_links))
        # 后台并发聚合其余 4 个站点的同名夸克资源
        try:
            for sid, links in self._aggregate_quark(title, exclude=source):
                groups.append((sid, links))
        except Exception:
            pass
        if not groups:
            return {"list": [{"vod_id": vod_id, "vod_name": title or source,
                              "vod_play_from": "提示",
                              "vod_play_url": "未找到夸克网盘链接$none"}]}
        return {"list": [self._build_vod(vod_id, title, pic, content, groups)]}

    def _aggregate_quark(self, title, exclude=None):
        """并发搜索其余站点，返回 [(站点名, [夸克分享链接...]), ...]，带缓存与总超时"""
        key = "%s|%s" % (exclude or "", (title or "").strip())
        if not (title or "").strip():
            return []
        ent = self._agg_cache.get(key)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        # 优先使用搜索/列表阶段后台预取的结果，点详情时零等待
        pf = self._prefetch.get(_agg_norm_name(title))
        if pf:
            hits = [(sid, links) for sid, links in pf["links"].items()
                    if sid != exclude and links]
            if hits:
                # 预取可能尚未收齐所有站点，缓存 1 分钟后自动重算
                self._agg_cache[key] = (hits, time.time() - 1740)
                return hits
        others = [s for s in AGGREGATE_SITES if s["id"] != exclude]
        results = []
        if others:
            box = {}
            threads = []
            for s in others:
                t = threading.Thread(
                    target=lambda s=s: box.__setitem__(
                        s["id"], _agg_search_site(s, (title or "").strip(), self._agg_dead)),
                    daemon=True)
                t.start()
                threads.append((s["id"], t))
            deadline = time.time() + AGG_SEARCH_TIMEOUT
            for sid, t in threads:
                t.join(max(0.1, deadline - time.time()))
                links = box.get(sid) or []
                if links:
                    results.append((sid, links))
        self._agg_cache[key] = (results, time.time())
        return results

    def _vod_pan_links(self, real_id):
        ent = self._link_cache.get(real_id)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        try:
            pans, _ = maccms_detail_pans(self.site, real_id)
            links = (pans.get("夸克") or []) + (pans.get("UC") or [])
        except Exception:
            links = []
        self._link_cache[real_id] = (links, time.time())
        return links

    def _quark_playable(self, url):
        ent = self._play_cache.get(url)
        if ent and time.time() - ent[1] < (ent[2] if len(ent) > 2 else 6 * 3600):
            return ent[0]
        ok = False
        try:
            items = self.quark.list_videos(url, limit=1)
            if items:
                it = items[0]
                dl = self.quark.download_url_anon(it["pwd_id"], it["fid"], it["share_fid_token"])
                ok = bool(dl)
        except Exception:
            ok = False
        self._play_cache[url] = (ok, time.time(), 6 * 3600 if ok else 600)
        return ok

    def _verify_pan(self, vods, check_play=True):
        def work(v):
            links = self._vod_pan_links(v["vod_id"])
            if not links:
                return False
            if not check_play:
                return True
            for u in links[:2]:
                if self._quark_playable(u):
                    return True
            return False
        with ThreadPoolExecutor(max_workers=16) as ex:
            keep = list(ex.map(work, vods))
        return [v for v, k in zip(vods, keep) if k]

    def isVideoFormat(self, url):
        return url.lower().endswith(VIDEO_EXT)

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return []

    @staticmethod
    def _fmt_size(sz):
        try:
            sz = int(sz or 0)
        except Exception:
            sz = 0
        if sz >= 1073741824:
            return f"{sz / 1073741824:.1f}G"
        if sz > 0:
            return f"{sz / 1048576:.0f}M"
        return ""

    def _ep_display(self, fname, idx, size=0):
        raw = (fname or "").strip()
        m = re.search(r"\.(mp4|mkv|avi|ts|m2ts|flv|wmv|mov|rmvb|rm|webm|m4v|mpg|mpeg|iso|m3u8)$", raw, re.I)
        ext = m.group(1).upper() if m else ""
        base = raw[:m.start()] if m else raw
        sz = self._fmt_size(size)
        parts = [base or str(idx)]
        if sz:
            parts.append(sz)
        if ext:
            parts.append(ext)
        return " · ".join(parts)

    @staticmethod
    def _episode_no(fname, title=""):
        """从文件名解析集号；SxxExx 文件按片名里的季号过滤，避免混入其他季"""
        raw = (fname or "")
        wanted = None
        m = re.search(r"([一二三四五六七八九十\d]{1,3})季", title or "")
        if m:
            cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
                  "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
            s = m.group(1)
            wanted = int(s) if s.isdigit() else cn.get(s)
        m = re.search(r"[Ss](\d{1,2})\s*[Ee](\d{1,3})", raw)
        if m:
            season, ep = int(m.group(1)), int(m.group(2))
            if wanted is not None and season != wanted:
                return -1  # 异季文件，不进全集
            return ep
        m = re.search(r"第\s*(\d{1,3})\s*集", raw)
        if m:
            return int(m.group(1))
        m = re.search(r"(?:^|[^\w])[Ee][Pp]?(\d{1,3})(?:\W|$)", raw)
        if m:
            return int(m.group(1))
        m = re.match(r"^\[?(\d{1,3})\]?[\s._\-]", raw.strip())
        if m:
            return int(m.group(1))
        return None

    @staticmethod
    def _link_drive(link, quark, uc):
        m = QuarkDrive.SHARE_RE.search(link or "")
        if m:
            return quark, "Q~", m.group(1)
        m = UCDrive.SHARE_RE.search(link or "")
        if m:
            return uc, "U~", m.group(1)
        return None, "", ""

    def _build_vod(self, vod_id, title, pic, content, pan_groups):
        """pan_groups: [(来源站点名, [夸克/UC分享链接...]), ...]
        分享列表并发抓取，输出全集线路（夸克+UC 按集号合并去重）+ 各站点独立线路"""
        play_from, play_url = [], []
        tasks, seen_pwd = [], set()
        for source, links in (pan_groups or []):
            for link in links or []:
                drive, prefix, pwd = self._link_drive(link, self.quark, self.uc)
                if not drive:
                    continue
                ckkey = (prefix, pwd)
                if ckkey in seen_pwd:
                    continue
                seen_pwd.add(ckkey)
                tasks.append((source, link, drive, prefix, ckkey))

        def fetch(task):
            _source, link, drive, _prefix, ckkey = task
            try:
                ck = self._file_cache.get(ckkey)
                if ck and time.time() - ck[1] < 600:
                    return ck[0]
                items = drive.list_videos(link, limit=500)
                self._file_cache[ckkey] = (items, time.time())
                return items
            except Exception:
                return []

        results = {}
        if tasks:
            workers = max(1, min(32, getattr(self, "pan_thread", 8)))
            if workers == 1 or len(tasks) == 1:
                for task in tasks:
                    results[task[4]] = fetch(task)
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(tasks))) as ex:
                    futures = {ex.submit(fetch, task): task[4] for task in tasks}
                    for future, ckkey in futures.items():
                        try:
                            results[ckkey] = future.result(timeout=30)
                        except Exception:
                            results[ckkey] = []

        merged, merged_extra = {}, []
        has_uc = False
        for source, links in (pan_groups or []):
            quark_lines, uc_lines = [], []
            for link in links or []:
                drive, prefix, pwd = self._link_drive(link, self.quark, self.uc)
                if not drive:
                    continue
                ckkey = (prefix, pwd)
                items = results.get(ckkey) or []
                if not items:
                    continue
                if prefix == "U~":
                    has_uc = True
                eps = []
                for i, it in enumerate(items):
                    lb = self._ep_display(it["file_name"], i + 1, it.get("size"))
                    pid = (f"{prefix}{it['file_name']}__{it['fid']}+{it['pwd_id']}"
                           f"+{it['share_fid_token']}")
                    eps.append(f"{lb}${pid}")
                    ep = self._episode_no(it["file_name"], title)
                    if ep == -1:
                        continue
                    if ep is None:
                        merged_extra.append((lb, prefix, pid))
                    else:
                        merged.setdefault(ep, (lb, prefix, pid))
                (quark_lines if prefix == "Q~" else uc_lines).append((len(eps), "#".join(eps)))
            for label, lines in (("夸克无限", quark_lines), ("UC无限", uc_lines)):
                for i, (cnt, urls) in enumerate(sorted(lines, key=lambda x: -x[0])):
                    play_from.append(f"{source}·{label}{cnt}集#{i + 1}")
                    play_url.append(urls)
        all_eps = [f"{lb}${pid}" for _ep, (lb, _pfx, pid) in sorted(merged.items())]
        all_eps += [f"{lb}${pid}" for lb, _pfx, pid in merged_extra]
        if all_eps:
            label = "全集·夸克UC无限" if has_uc else "全集·夸克无限"
            play_from.insert(0, f"{label}{len(all_eps)}集#1")
            play_url.insert(0, "#".join(all_eps))
        if not play_from:
            play_from, play_url = ["提示"], ["夸克/UC分享已失效或未找到可用链接，请返回换一条$none"]
        return {"vod_id": vod_id, "vod_name": title, "vod_pic": pic, "vod_content": content,
                "vod_play_from": "$$$".join(play_from), "vod_play_url": "$$$".join(play_url)}

    def _slow_link(self, url, headers, probe=98304, budget=0.35):
        ent = self._slow_cache.get(url)
        if ent and time.time() - ent[1] < 1800:
            return ent[0]
        slow = True
        try:
            h = dict(headers)
            h["Range"] = "bytes=0-%d" % (probe - 1)
            t0 = time.time()
            r = requests.get(url, headers=h, stream=True, timeout=(6, 10))
            if r.status_code not in (200, 206):
                try:
                    r.close()
                except Exception:
                    pass
            else:
                got = 0
                for c in r.iter_content(32768):
                    if not c:
                        continue
                    got += len(c)
                    if got >= probe:
                        break
                try:
                    r.close()
                except Exception:
                    pass
                slow = got > 0 and (time.time() - t0) > budget
        except Exception:
            pass
        self._slow_cache[url] = (slow, time.time())
        return slow

    def _proxy_alive(self, sid, timeout=5):
        if time.time() - getattr(self, "_proxy_ok_at", 0) < 300:
            return True
        try:
            url = "%s/probe/%s" % (self.proxy.base_url(), sid)
            s = requests.Session()
            s.trust_env = False
            r = s.get(url, timeout=timeout, stream=True)
            ok = r.status_code == 200
            try:
                r.close()
            except Exception:
                pass
            if ok:
                self._proxy_ok_at = time.time()
            return ok
        except Exception:
            return False

    def _pan_fresh_link(self, drive, pwd_id, fid, fid_token=None):
        info = drive.download_info(pwd_id, fid, fid_token) if fid_token else {}
        if not info:
            try:
                for it in drive.list_videos(drive.SHARE_BASE + pwd_id, limit=300):
                    if it.get("fid") == fid:
                        info = drive.download_info(pwd_id, fid, it["share_fid_token"])
                        break
            except Exception:
                pass
        dl = (info or {}).get("url") or ""
        if not dl:
            return "", {}, 0
        h = (info or {}).get("headers") or drive._cdn_clean_headers()
        return dl, h, int((info or {}).get("size") or 0)

    def _pan_play(self, drive, pwd_id, fid, fid_token):
        dl, headers, size = self._pan_fresh_link(drive, pwd_id, fid, fid_token)
        if not dl:
            return {"parse": 0, "msg": f"{drive.NAME}直链获取失败，请重试或换集"}
        direct = {"parse": 0, "url": dl, "header": headers}
        if not self.accel_on or ".m3u8" in dl.lower():
            return direct
        try:
            if drive.cookie and not self._slow_link(dl, headers):
                return direct
            refresh = lambda: self._pan_fresh_link(drive, pwd_id, fid)[:2]
            sid = self.proxy.register(dl, headers, size, refresh=refresh)
            if not sid:
                return direct
            if not self._proxy_alive(sid):
                return direct
            return {"parse": 0, "url": "%s/s/%s" % (self.proxy.base_url(), sid),
                    "header": {"User-Agent": headers.get("User-Agent", GUEST_UA)}}
        except Exception:
            return direct

    def playerContent(self, flag, play_id, vipFlags):
        if flag == "直连":
            return {"parse": 0, "url": play_id}
        if flag == "嗅探":
            return {"parse": 1, "url": play_id}
        if flag == "解析":
            return {"parse": 2, "jx": 1, "url": play_id}
        if play_id.startswith("http"):
            for drive in (self.quark, self.uc):
                if drive.SHARE_RE.search(play_id):
                    try:
                        items = drive.list_videos(play_id)
                    except Exception:
                        items = []
                    if items:
                        it = items[0]
                        return self._pan_play(drive, it["pwd_id"], it["fid"], it["share_fid_token"])
                    return {"parse": 0, "msg": f"{drive.NAME}分享解析失败，请重试"}
            return {"parse": 0, "msg": "仅支持夸克/UC分享免登播放"}
        if play_id.endswith(".htm") or "分享$" in flag + play_id or play_id == "none":
            return {"parse": 0, "msg": "该分享解析失败或未找到可用夸克/UC链接，请重试或换线路"}
        if play_id.startswith(("Q~", "U~")):
            drive = self.quark if play_id.startswith("Q~") else self.uc
            try:
                rest = play_id[2:]
                head, pwd_id, fid_token = rest.rsplit("+", 2)
                fid = head.split("__", 1)[-1] if "__" in head else head
                rst = self._pan_play(drive, pwd_id, fid, fid_token)
                if rst.get("url"):
                    return rst
                return {"parse": 0, "msg": f"{drive.NAME}无限线路获取失败，请重试或换集"}
            except Exception as e:
                return {"parse": 0, "msg": f"{drive.NAME}解析失败: {e}"}
        return {"parse": 0, "msg": "无法识别的播放地址"}
