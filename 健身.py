# coding=utf-8
# 健身 TVBox Python 爬虫 (基于 base.spider 标准)
# 站点: https://www.bilibili.com/
# 数据源: B站官方视频搜索接口 + 视频详情接口
# 分类: 内置健身相关关键词类目(综合健身 / 瑜伽 / 跑步 / 哑铃训练 / 普拉提 / 减脂 / 拉伸 / 居家徒手 / 增肌 / 产后恢复)
# 搜索: 支持按任意关键词搜索B站视频
# 播放: 返回B站视频页面地址(jx=1/parse=1)交由TVBox解析器解析播放
# 进阶: extend 中填入 "SESSDATA=xxxxxxxx" 可解锁大会员清晰度/完整播放
# 公众号: 影片简介处附带 "源力软件汇" 提示

import json
import re
import os

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def __init__(self):
            self.extend = ''

try:
    import requests
except Exception:
    requests = None

API = 'https://api.bilibili.com'
WEB = 'https://www.bilibili.com'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')
HEADERS = {
    'User-Agent': UA,
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Referer': WEB + '/',
}
PLAY_HEADER = {'User-Agent': UA, 'Referer': WEB + '/'}

PROMO = '\n\n关注微信公众号“源力软件汇”，伴随更多优质资源尽在源力。'

# 说明: cookie 由 spider.jar 配置工具扫码获取后, 复制粘贴到本Python源的 ext 字段
# 支持格式:
#   1) 纯Cookie串:  "SESSDATA=xxx; DedeUserID=123456; bili_jct=yyy"
#   2) JSON:        {"cookie":"SESSDATA=xxx; DedeUserID=123456; bili_jct=yyy"}
#   3) 仅SESSDATA:  "xxxx" (自动包成 SESSDATA=xxxx)

# 健身主题分类(关键词类目, 用于搜索接口召回)
CATES = [
    {'type_id': 'all',     'type_name': '综合健身'},
    {'type_id': 'yoga',    'type_name': '瑜伽'},
    {'type_id': 'run',     'type_name': '跑步'},
    {'type_id': 'dumbbell','type_name': '哑铃训练'},
    {'type_id': 'pilates', 'type_name': '普拉提'},
    {'type_id': 'fatloss', 'type_name': '减脂'},
    {'type_id': 'stretch', 'type_name': '拉伸'},
    {'type_id': 'home',    'type_name': '居家徒手'},
    {'type_id': 'muscle',  'type_name': '增肌'},
    {'type_id': 'postpartum', 'type_name': '产后恢复'},
]
CAT_KEY = {
    'all':      '健身',
    'yoga':    '瑜伽 健身',
    'run':     '跑步 训练',
    'dumbbell':'哑铃 健身',
    'pilates': '普拉提',
    'fatloss': '减脂 健身',
    'stretch': '拉伸 运动',
    'home':    '居家 徒手 健身',
    'muscle':  '增肌 训练',
    'postpartum': '产后恢复 健身',
}

ORDERS = [
    {'n': '综合排序', 'v': ''},
    {'n': '最多播放', 'v': 'click'},
    {'n': '最新发布', 'v': 'pubdate'},
    {'n': '弹幕最多', 'v': 'dm'},
    {'n': '收藏最多', 'v': 'stow'},
]


def _strip_tags(s):
    if not s:
        return ''
    return re.sub(r'<[^>]+>', '', str(s)).replace('&amp;', '&').replace('&quot;', '"')


def _pic(u):
    u = u or ''
    if u.startswith('//'):
        return 'https:' + u
    return u


def _play_cnt(n):
    try:
        n = int(n or 0)
    except Exception:
        return ''
    if n >= 10000:
        return '播放%.1f万' % (n / 10000.0)
    return '播放%d' % n


class Spider(_BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.name = '健身(源力)'
        self.session = None
        self._cookie_ok = False

    def getName(self):
        return self.name

    def init(self, extend=''):
        self.extend = extend or ''
        if not self.session and requests:
            self.session = requests.Session()
            self.session.headers.update(HEADERS)
            try:
                from requests.adapters import HTTPAdapter
                ad = HTTPAdapter(max_retries=2, pool_connections=10, pool_maxsize=10)
                self.session.mount('http://', ad)
                self.session.mount('https://', ad)
            except Exception:
                pass
        # cookie 由 spider.jar 配置工具扫码后, 通过 ext 透传
        cookie_str = self._parse_extend_cookie(str(self.extend or '').strip())
        self._has_login = self._inject_cookie(cookie_str)
        return None

    @staticmethod
    def _parse_extend_cookie(raw):
        if not raw:
            return ''
        if raw.startswith('{'):
            try:
                obj = json.loads(raw)
                v = (obj.get('cookie') or obj.get('Cookie')
                     or obj.get('SESSDATA') or obj.get('sessdata') or '')
                if v and '=' not in v:
                    v = 'SESSDATA=' + v
                return v
            except Exception:
                return ''
        # 裸值(无分号无等号) 视作 SESSDATA
        if raw and '=' not in raw and ';' not in raw:
            return 'SESSDATA=' + raw
        return raw

    def _inject_cookie(self, cookie_str):
        has_login = False
        for pair in (cookie_str or '').split(';'):
            pair = pair.strip()
            if not pair or '=' not in pair:
                continue
            k, v = pair.split('=', 1)
            k, v = k.strip(), v.strip()
            if not k or not v:
                continue
            try:
                self.session.cookies.set(k, v, domain='.bilibili.com')
            except Exception:
                pass
            if k.upper() in ('SESSDATA', 'DedeUserID', 'DedeUserID__ckMd5', 'bili_jct'):
                has_login = True
        return has_login

    def destroy(self):
        try:
            if self.session:
                self.session.close()
        except Exception:
            pass

    def _ensure_cookies(self):
        if self._cookie_ok or not self.session:
            return
        try:
            self.session.get(WEB + '/', timeout=10)
        except Exception:
            pass
        try:
            d = self.session.get(API + '/x/frontend/finger/spi', timeout=10).json() or {}
            d = d.get('data') or {}
            if d.get('b_3'):
                self.session.cookies.set('buvid3', d['b_3'], domain='.bilibili.com')
            if d.get('b_4'):
                self.session.cookies.set('buvid4', d['b_4'], domain='.bilibili.com')
        except Exception:
            pass
        self._cookie_ok = True

    def _get_json(self, path, params=None):
        self._ensure_cookies()
        try:
            r = self.session.get(API + path, params=params, timeout=15)
            return r.json()
        except Exception:
            pass
        try:
            import urllib.request
            q = '&'.join('%s=%s' % (k, v) for k, v in (params or {}).items())
            req = urllib.request.Request(API + path + ('?' + q if q else ''), headers=dict(HEADERS))
            ctx_ok = True
            try:
                import ssl
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            except Exception:
                ctx_ok = False
            with urllib.request.urlopen(req, timeout=15, context=ctx if ctx_ok else None) as resp:
                return json.loads(resp.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    # ---------- TVBox 标准方法 ----------
    def homeContent(self, filter):
        filters = {}
        for c in CATES:
            filters[c['type_id']] = [
                {'key': 'order', 'name': '排序', 'value': ORDERS},
            ]
        return {'class': CATES, 'filters': filters}

    def homeVideoContent(self):
        videos = []
        try:
            d = self._get_json('/x/web-interface/search/type',
                               {'search_type': 'video', 'keyword': '健身', 'order': 'click', 'page': 1})
            data = d.get('data') if isinstance(d.get('data'), dict) else {}
            for it in (data.get('result') or [])[:30]:
                bvid = it.get('bvid')
                if not bvid:
                    continue
                videos.append({
                    'vod_id': 'bv' + bvid,
                    'vod_name': _strip_tags(it.get('title')),
                    'vod_pic': _pic(it.get('pic')),
                    'vod_remarks': _play_cnt(it.get('play')),
                })
        except Exception:
            pass
        return {'list': videos}

    def categoryContent(self, cid, pg, filter, ext):
        result = {}
        try:
            pg = int(pg) if pg else 1
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not isinstance(ext, dict):
            try:
                ext = json.loads(ext or '{}')
            except Exception:
                ext = {}
        order = str(ext.get('order', ''))
        keyword = CAT_KEY.get(cid, '健身')
        videos = []
        try:
            params = {'search_type': 'video', 'keyword': keyword, 'page': pg}
            if order:
                params['order'] = order
            d = self._get_json('/x/web-interface/search/type', params)
            data = d.get('data') if isinstance(d.get('data'), dict) else {}
            for it in (data.get('result') or []):
                bvid = it.get('bvid')
                if not bvid:
                    continue
                videos.append({
                    'vod_id': 'bv' + bvid,
                    'vod_name': _strip_tags(it.get('title')),
                    'vod_pic': _pic(it.get('pic')),
                    'vod_remarks': _play_cnt(it.get('play')),
                })
        except Exception:
            pass
        pagecount = pg + 1 if videos else pg
        result.update({
            'list': videos,
            'page': pg,
            'pagecount': pagecount,
            'limit': len(videos),
            'total': 9999 if videos else 0,
        })
        return result

    def detailContent(self, ids):
        did = str(ids[0])
        bvid = did
        if bvid.startswith('bv'):
            bvid = bvid[2:]
        result = {}
        try:
            d = self._get_json('/x/web-interface/view', {'bvid': bvid})
            data = d.get('data') or {}
            pages = data.get('pages') or [{'cid': data.get('cid')}]
            play_urls = []
            for p in pages:
                part = p.get('part') or p.get('title') or '正片'
                label = _strip_tags(part).replace('$', '').replace('#', '')
                play_urls.append('%s$%s_%s' % (label, bvid, p.get('cid')))
            desc = _strip_tags(data.get('desc') or '')
            owner = (data.get('owner') or {}).get('name', '')
            stat = data.get('stat') or {}
            info = []
            if stat.get('view'):
                info.append('播放：%s' % _play_cnt(stat.get('view')))
            if stat.get('like'):
                info.append('点赞：%s' % stat.get('like'))
            if data.get('tname'):
                info.append('分区：%s' % data.get('tname'))
            detail = '　'.join(info) + '\n'
            if desc:
                detail += '简介：' + desc + '\n'
            detail += PROMO
            # 双播放源: 480P(游客免登) / 1080P(需cookie登录)
            urls_480 = []
            urls_1080 = []
            for p in pages:
                part = p.get('part') or p.get('title') or '正片'
                label = _strip_tags(part).replace('$', '').replace('#', '')
                cid = p.get('cid')
                urls_480.append('%s$%s_%s_480' % (label, bvid, cid))
                urls_1080.append('%s$%s_%s_1080' % (label, bvid, cid))
            login_tip = ('已登录' if self._has_login else
                         '未登录, 请在TVBox源配置ext填入B站Cookie')
            result['list'] = [{
                'vod_id': did,
                'vod_name': data.get('title', ''),
                'vod_pic': _pic(data.get('pic')),
                'vod_year': '',
                'vod_area': data.get('tname') or '',
                'vod_remarks': _play_cnt(stat.get('view')),
                'vod_actor': owner,
                'vod_director': owner,
                'vod_content': detail[:1500],
                'vod_play_from': '高清480P[源力软件汇]$$$超清1080P[%s]' % login_tip,
                'vod_play_url': '#'.join(urls_480) + '$$$' + '#'.join(urls_1080),
            }]
        except Exception:
            result['list'] = [{
                'vod_id': did, 'vod_name': '', 'vod_pic': '',
                'vod_content': '获取失败，请重试。' + PROMO.strip(),
                'vod_play_from': '健身视频[源力软件汇]', 'vod_play_url': '',
            }]
        return result

    def _video_page(self, bvid, cid):
        try:
            d = self._get_json('/x/web-interface/view', {'bvid': bvid})
            pages = ((d.get('data') or {}).get('pages')) or []
            for i, p in enumerate(pages):
                if str(p.get('cid')) == str(cid):
                    return '%s/video/%s?p=%d' % (WEB, bvid, i + 1)
        except Exception:
            pass
        return '%s/video/%s' % (WEB, bvid)

    def _resolve_play_url(self, bvid, cid, want='auto'):
        # want: '480' 游客480P, '1080' 登录1080P, 'auto' 自动
        if want == '480':
            qn_list = [64, 32, 16]
        elif want == '1080':
            qn_list = [112, 80, 64, 32, 16]
        else:
            qn_list = [112, 80, 64, 32, 16] if getattr(self, '_has_login', False) else [64, 32, 16]
        for qn in qn_list:
            for fnval in (16, 1):
                try:
                    d = self._get_json('/x/player/playurl', {
                        'bvid': bvid, 'cid': cid, 'qn': qn,
                        'fnval': fnval, 'fnver': 0, 'fourk': 1,
                    })
                    data = d.get('data') or {}
                    dash = data.get('dash')
                    if dash and isinstance(dash, dict):
                        videos = dash.get('video') or []
                        if videos:
                            videos.sort(key=lambda x: int(x.get('bandwidth') or 0), reverse=True)
                            vurl = (videos[0].get('baseUrl')
                                    or videos[0].get('base_url') or '')
                            if vurl:
                                return vurl, 'm4s'
                    durl = data.get('durl') or []
                    if durl and durl[0].get('url'):
                        return durl[0]['url'], 'mp4'
                except Exception:
                    continue
        return '', ''

    def playerContent(self, flag, id, vipFlags):
        # 直出B站视频流地址, 不走TVBox解析器
        # id 格式: bvid_cid_480 或 bvid_cid_1080
        id = str(id)
        header = dict(PLAY_HEADER)
        header['Origin'] = WEB
        header['Accept'] = '*/*'
        want = 'auto'
        if id.endswith('_480'):
            want = '480'
            id = id[:-4]
        elif id.endswith('_1080'):
            want = '1080'
            id = id[:-5]
        if '_' in id:
            bvid, cid = id.rsplit('_', 1)
        else:
            bvid, cid = id, ''
        url, kind = self._resolve_play_url(bvid, cid, want) if cid else ('', '')
        if not url:
            try:
                d = self._get_json('/x/web-interface/view', {'bvid': bvid})
                cid = (d.get('data') or {}).get('cid') or ''
                if cid:
                    url, kind = self._resolve_play_url(bvid, cid, want)
            except Exception:
                pass
        conf = {
            'jx': 0,
            'parse': 0,
            'playUrl': '',
            'url': url or ('%s/video/%s' % (WEB, bvid)),
            'header': header,
        }
        return conf

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    # ---------- 搜索 ----------
    def searchContentPage(self, key, quick, page):
        result = {'list': [], 'page': int(page or 1)}
        try:
            page = int(page or 1)
        except Exception:
            page = 1
        videos = []
        try:
            d = self._get_json('/x/web-interface/search/type',
                               {'search_type': 'video', 'keyword': key, 'page': page})
            data = d.get('data') if isinstance(d.get('data'), dict) else {}
            for it in (data.get('result') or []):
                bvid = it.get('bvid')
                if not bvid:
                    continue
                videos.append({
                    'vod_id': 'bv' + bvid,
                    'vod_name': _strip_tags(it.get('title')),
                    'vod_pic': _pic(it.get('pic')),
                    'vod_remarks': _play_cnt(it.get('play')),
                })
        except Exception:
            pass
        result['list'] = videos
        result['page'] = page
        result['pagecount'] = page + 1 if videos else page
        result['limit'] = len(videos)
        result['total'] = 99999 if videos else 0
        return result

    def searchContent(self, key, quick, pg='1'):
        return self.searchContentPage(key, quick, pg)


if __name__ == '__main__':
    sp = Spider()
    sp.init('')
