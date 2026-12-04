# -*- coding: utf-8 -*-
# 腾讯视频（v.qq.com）TVBox Python 源
# 纯标准库 urllib：POST/GET 自己发，不依赖宿主 self.fetch 的方法语义
import sys
import json
import re
import gzip
import random
import urllib.request
import urllib.parse

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

API = {
    'page': 'https://pbaccess.video.qq.com/trpc.vector_layout.page_view.PageService/getPage?video_appid=3000010&vversion_platform=2',
    'mvl': 'https://pbaccess.video.qq.com/trpc.multi_vector_layout.mvl_controller.MVLPageHTTPService/getMVLPage?&vversion_platform=2',
    'vinfo': 'https://node.video.qq.com/x/api/float_vinfo2?cid=',
    'search': 'https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vversion_platform=2',
    'sug': 'https://pbaccess.video.qq.com/trpc.videosearch.smartboxServer.SugRecallHttp/GetSugHttp',
    'union': 'https://union.video.qq.com/fcgi-bin/data?otype=json&tid=1804&appid=20001238&appkey=6c03bbe9658448a4&union_platform=1&idlist=',
    'info': 'https://vv.video.qq.com/getinfo',
}

CHN = {
    'choice': '100101', 'movie': '100173', 'tv': '100113', 'variety': '100109',
    'cartoon': '100119', 'child': '100150', 'doco': '100105',
}

CHN_PATH = {
    'choice': '/channel/choice', 'movie': '/channel/movie', 'tv': '/channel/tv',
    'variety': '/channel/variety', 'cartoon': '/channel/cartoon',
    'child': '/channel/child', 'doco': '/channel/doco',
}


def _f(name, values):
    return {'key': name, 'name': name, 'value': [{'n': a, 'v': b} for a, b in values]}


FILTERS = {
    'movie': [
        _f('类型', [('全部', '-1'), ('动作', '4'), ('喜剧', '3'), ('爱情', '5'), ('科幻', '12'),
                    ('犯罪', '6'), ('冒险', '7'), ('恐怖', '11'), ('动画', '15'), ('战争', '8'),
                    ('悬疑', '10'), ('灾难', '25'), ('青春', '26')]),
        _f('排序', [('最热', '75'), ('最新', '83'), ('高分好评', '81')]),
        _f('地区', [('全部', '-1'), ('内地', '100024'), ('中国香港', '100025'), ('中国台湾', '100026'),
                    ('美国', '100029'), ('日本', '100027'), ('韩国', '100028'), ('泰国', '100031'),
                    ('印度', '100030'), ('英国', '15'), ('法国', '16'), ('德国', '17'),
                    ('加拿大', '18'), ('西班牙', '19'), ('意大利', '20'), ('澳大利亚', '21'), ('其他', '100033')]),
        _f('年份', [('全部', '-1'), ('即将上线', '999'), ('2026', '2026'), ('2025', '2025'), ('2024', '2024'),
                    ('2023', '2023'), ('2022', '2022'), ('2021', '2021'), ('2020', '2020'), ('2019', '20'),
                    ('2018', '2018'), ('2017', '1'), ('2016', '2'), ('2015', '3'), ('2014', '4'),
                    ('2013-2011', '5'), ('2010-2006', '6'), ('2005-2000', '7'), ('90年代', '8'),
                    ('80年代', '9'), ('其他', '10')]),
        _f('资费', [('全部', '-1'), ('免费', '1'), ('会员', '8'), ('付费', '4'), ('限免', '3300')]),
    ],
    'tv': [
        _f('类型', [('全部', '-1'), ('爱情', '1'), ('都市', '2'), ('青春', '3'), ('奇幻', '4'), ('武侠', '5'),
                    ('古装', '6'), ('科幻', '7'), ('猎奇', '8'), ('竞技', '9'), ('传奇', '10'), ('逆袭', '19'),
                    ('军旅', '11'), ('家庭', '12'), ('喜剧', '13'), ('悬疑', '14'), ('权谋', '15'),
                    ('革命', '16'), ('现实', '17'), ('刑侦', '18'), ('民国', '20'), ('IP改编', '21')]),
        _f('排序', [('最热', '75'), ('最新上架', '79'), ('高分好评', '85')]),
        _f('地区', [('全部', '-1'), ('内地', '0'), ('中国香港', '14'), ('中国台湾', '4'), ('美国', '8'),
                    ('泰国', '9'), ('英国', '1'), ('韩国', '5'), ('日本', '10'), ('其他', '9999')]),
        _f('年份', [('全部', '-1'), ('即将上线', '1'), ('2026', '2026'), ('2025', '2025'), ('2024', '2'),
                    ('2023', '3'), ('2022', '4'), ('2021', '5'), ('2020-2016', '6'),
                    ('2015-2011', '7'), ('2010-2000', '8'), ('更早', '9')]),
        _f('剧场', [('全部', '-1'), ('X剧场', '1'), ('板凳单元', '2'), ('萤火单元', '3'), ('十分剧场', '4')]),
        _f('奖项', [('全部', '-1'), ('白玉兰奖', '1'), ('飞天奖', '2'), ('金鹰奖', '3')]),
        _f('资费', [('全部', '-1'), ('免费', '1'), ('限免', '2'), ('会员', '3')]),
    ],
    'variety': [
        _f('类型', [('全部', '-1'), ('游戏', '10'), ('脱口秀', '2'), ('音乐舞台', '11'), ('情感', '12'),
                    ('生活', '22'), ('职场', '20'), ('喜剧', '14'), ('美食', '19'), ('潮流运动', '21'),
                    ('竞技', '24'), ('影视', '16'), ('电竞', '15'), ('推理', '25'), ('访谈', '3'),
                    ('亲子', '17'), ('文化', '26'), ('互动', '23'), ('晚会', '6'), ('资讯', '7')]),
        _f('排序', [('最热', '75'), ('最近更新', '23'), ('高分好评', '85')]),
        _f('地区', [('全部', '-1'), ('国内', '1'), ('海外', '2')]),
        _f('年份', [('全部', '-1'), ('2026', '2026'), ('2025', '2025'), ('2024', '2024'), ('2023', '2023'),
                    ('2022', '2022'), ('2021', '2021'), ('2020', '50'), ('2019', '7'), ('2018', '1'),
                    ('2017', '2'), ('2016', '3'), ('2015', '4'), ('2014', '5'), ('2013', '6'),
                    ('2012', '2012'), ('2011', '2011'), ('2010', '2010'), ('更早', '99')]),
        _f('出品', [('全部', '-1'), ('腾讯自制', '1'), ('独播', '2')]),
        _f('资费', [('全部', '-1'), ('免费', '1'), ('会员', '6')]),
    ],
    'cartoon': [
        _f('类型', [('全部', '-1'), ('玄幻', '9'), ('科幻', '4'), ('奇幻', '21'), ('武侠', '13'), ('仙侠', '23'),
                    ('都市', '24'), ('恋爱', '7'), ('搞笑', '1'), ('冒险', '2'), ('悬疑', '17'), ('竞技', '20'),
                    ('日常', '15'), ('真人', '18'), ('治愈', '25'), ('游戏', '26'), ('异能', '27'),
                    ('历史', '19'), ('古风', '28'), ('智斗', '29'), ('恐怖', '30'), ('美食', '31'),
                    ('音乐', '32'), ('其他', '12')]),
        _f('排序', [('最热', '75'), ('最近更新', '23'), ('高分好评', '85')]),
        _f('地区', [('全部', '-1'), ('内地', '1'), ('日本', '2'), ('欧美', '3'), ('其他', '4')]),
        _f('年份', [('全部', '-1'), ('2026', '2026'), ('2025', '2025'), ('2024', '2024'), ('2023', '2023'),
                    ('2022', '2022'), ('2021', '2021'), ('2020', '50'), ('2019', '11'), ('2018', '2018'),
                    ('2017', '2017'), ('2016', '1'), ('2015', '2'), ('2014', '3'), ('2013', '4'),
                    ('2012', '5'), ('2011', '6'), ('00年代', '7'), ('90年代', '8'), ('80年代', '9'), ('更早', '10')]),
        _f('状态', [('全部', '-1'), ('即将上线', '46'), ('更新中', '44'), ('已完结', '45')]),
        _f('资费', [('全部', '-1'), ('免费', '867'), ('会员', '6'), ('限免', '3300')]),
    ],
    'child': [
        _f('类型', [('全部', '-1'), ('磨耳朵', '22'), ('涨知识', '23'), ('冒险', '10'), ('儿歌', '1'),
                    ('交通工具', '11'), ('益智早教', '2'), ('玩具', '4'), ('魔幻·科幻', '12'),
                    ('动物', '13'), ('真人·特摄', '14'), ('家长甄选', '17'), ('动画电影', '20')]),
        _f('排序', [('最热', '75'), ('最新', '76')]),
        _f('年龄', [('全部', '-1'), ('0-3岁', '1'), ('4-6岁', '2'), ('7-9岁', '3'), ('10岁以上', '4'), ('全年龄', '7')]),
        _f('性别', [('全部', '-1'), ('女孩', '1'), ('男孩', '2')]),
        _f('资费', [('全部', '-1'), ('免费', '1'), ('会员', '2')]),
    ],
    'doco': [
        _f('类型', [('全部', '-1'), ('自然', '4'), ('美食', '10'), ('社会', '3'), ('人文', '6'), ('历史', '1'),
                    ('军事', '2'), ('科技', '8'), ('财经', '14'), ('探险', '15'), ('罪案', '7'),
                    ('竞技', '12'), ('旅游', '11')]),
        _f('排序', [('最热', '75'), ('最新', '74'), ('高分好评', '85')]),
        _f('地区', [('全部', '0'), ('国内', '1'), ('国外', '2')]),
        _f('年份', [('全部', '-1'), ('2026', '2026'), ('2025', '2025'), ('2024', '1'), ('2023', '2'),
                    ('2022', '3'), ('2021', '4'), ('2020', '5'), ('2019-2015', '6'),
                    ('2014-2010', '7'), ('2009-2005', '8'), ('更早', '9')]),
        _f('资费', [('全部', '-1'), ('免费', '1'), ('会员', '2'), ('限免', '3')]),
    ],
}

KEYS = ['itype', 'sort', 'iarea', 'iyear', 'ipay', 'pay', 'theater', 'award',
        'exclusive', 'anime_status', 'gender', 'language', 'iregion', 'producer', 'characteristic']


class Spider(BaseSpider):
    def __init__(self):
        self.host = 'https://v.qq.com'
        self.ua = UA
        self._cache = {}

    def getName(self):
        return '腾云驾雾'

    def init(self, extend=''):
        self.host = 'https://v.qq.com'
        self._cache = {}
        return True

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(url) and ('.m3u8' in url or '.mp4' in url)

    # ---------------- 网络 ----------------
    def _req(self, url, data=None, headers=None, timeout=12):
        h = {
            'User-Agent': self.ua,
            'Referer': 'https://v.qq.com/',
            'Origin': 'https://v.qq.com',
            'Accept': '*/*',
            'Accept-Encoding': 'identity',
        }
        if headers:
            h.update(headers)
        body = None
        if data is not None:
            if not isinstance(data, str):
                data = json.dumps(data)
            body = data.encode('utf-8')
            h['Content-Type'] = h.get('Content-Type', 'application/json;charset=UTF-8')
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            if raw[:2] == b'\x1f\x8b':
                raw = gzip.decompress(raw)
            return raw.decode('utf-8', 'ignore')
        except Exception as e:
            try:
                print('[qq] 请求失败 %s %s' % (url[:90], e))
            except Exception:
                pass
            return ''

    def _json(self, txt):
        if not txt:
            return None
        s = txt.strip().lstrip('\ufeff')
        m = re.match(r'^[A-Za-z_$][\w$.]*\s*=\s*([\s\S]*)$', s)
        if m and m.group(1)[:1] in '[{':
            s = m.group(1)
        m2 = re.match(r'^[\w$.]+\s*\(\s*([\s\S]*?)\s*\)\s*;?$', s)
        if m2 and m2.group(1)[:1] in '[{':
            s = m2.group(1)
        s = s.rstrip().rstrip(';')
        try:
            return json.loads(s)
        except Exception:
            return None

    def _post(self, url, body):
        txt = self._req(url, data=body)
        j = self._json(txt)
        if not isinstance(j, dict):
            return None
        if j.get('ret') not in (None, 0, '0'):
            return None
        return j

    def _get(self, url):
        return self._json(self._req(url))

    # ---------------- 列表 ----------------
    def _guid(self):
        return ''.join(random.choice('0123456789abcdef') for _ in range(16))

    def _page(self, cid, ctx=None):
        g = self._guid()
        body = {
            'page_params': {
                'page_type': 'channel', 'page_id': str(cid), 'scene': 'channel',
                'new_mark_label_enabled': '1', 'ad_exp_ids': '', 'ams_cookies': '',
                'skip_privacy_types': '', 'support_click_scan': '1',
                'ad_trans_data': json.dumps({'ad_request_id': g, 'game_sessions': []}),
            },
            'page_bypass_params': {
                'params': {
                    'platform_id': '2', 'caller_id': '3000010', 'data_mode': 'default',
                    'user_mode': 'default', 'specified_strategy': '', 'page_type': 'channel',
                    'page_id': str(cid), 'scene': 'channel', 'new_mark_label_enabled': '1',
                },
                'scene': 'channel', 'app_version': '', 'abtest_bypass_id': g,
            },
            'page_context': ctx,
        }
        j = self._post(API['page'], body)
        if not j:
            return [], None, False
        data = j.get('data') or {}
        items = []
        for card in data.get('CardList') or []:
            lst = ((card.get('children_list') or {}).get('list') or {}).get('cards') or []
            for c in lst:
                p = c.get('params') or {}
                cidv = p.get('cid')
                if not cidv:
                    continue
                items.append({
                    'cid': cidv,
                    'title': p.get('title') or '',
                    'img': p.get('image_url_vertical') or p.get('image_url') or p.get('new_pic_vt') or '',
                    'desc': ' '.join([str(x) for x in [p.get('areaName'), p.get('year'), p.get('sub_title')] if x]),
                })
        return items, data.get('page_context'), bool(data.get('has_next_page'))

    def _mvl(self, cid, fp, ctx=None):
        pp = {'page_type': 'operation', 'page_id': 'channel_list', 'channel_id': str(cid)}
        if fp:
            pp['filter_params'] = fp
        body = {'page_params': pp}
        if ctx:
            body['page_context'] = ctx
        j = self._post(API['mvl'], body)
        if not j:
            return [], None, False
        data = j.get('data') or {}
        mods = ((data.get('modules') or {}).get('normal') or {}).get('cards') or []
        items = []
        for m in mods:
            arr = ((m.get('children_list') or {}).get('poster_card') or {}).get('cards') or []
            for c in arr:
                p = c.get('params') or {}
                cidv = p.get('cid')
                if not cidv:
                    continue
                items.append({
                    'cid': cidv,
                    'title': p.get('title') or '',
                    'img': p.get('new_pic_vt') or p.get('new_pic_hz') or p.get('pic') or '',
                    'desc': ' '.join([str(x) for x in [p.get('main_genre'), p.get('areaName'), p.get('year')] if x]),
                })
        return items, data.get('page_context'), bool(data.get('has_next_page'))

    def _walk(self, tid, fp, pg):
        key = '%s|%s' % (tid, fp or '')
        st = self._cache.get(key)
        if not st or st.get('pg', 0) > pg:
            st = {'pg': 0, 'ctx': None, 'pages': {}}
            self._cache[key] = st
        if pg in st['pages']:
            return st['pages'][pg]
        cap = min(pg, 12)
        while st['pg'] < cap:
            st['pg'] += 1
            if tid == 'choice':
                items, ctx, hn = self._page(CHN['choice'], st['ctx'])
            else:
                items, ctx, hn = self._mvl(CHN.get(tid, CHN['choice']), fp, st['ctx'])
            st['pages'][st['pg']] = items
            st['ctx'] = ctx
            if not hn:
                break
        return st['pages'].get(pg, [])

    def _html(self, tid):
        path = CHN_PATH.get(tid) or '/channel/choice'
        html = self._req(self.host + path)
        out = []
        seen = set()
        for m in re.finditer(r'cutJumpUrl:"[^"]*?/cover/([a-z0-9]{8,})(?:/[a-z0-9]+)?\.html"', html or ''):
            cid = m.group(1)
            if cid in seen:
                continue
            seen.add(cid)
            anchor = html.find('cid:"%s"' % cid)
            if anchor >= 0:
                w = html[anchor:anchor + 900]
            else:
                w = html[max(0, m.start() - 600):m.start() + 300]
            t = re.search(r'mzTitle:"([^"]{2,40})"', w) or re.search(r'sourceTitle:"([^"]{2,40})"', w) or re.search(r'title:"([^"]{2,40})"', w)
            p = re.search(r'coverPic:"([^"]+)"', w)
            out.append({
                'cid': cid,
                'title': t.group(1) if t else cid,
                'img': p.group(1) if p else '',
                'desc': '',
            })
        if not out and tid != 'movie':
            return self._html('movie')
        return out

    def _item(self, cid, title, img, desc):
        return {
            'vod_id': cid,
            'vod_name': title or cid,
            'vod_pic': img or '',
            'vod_remarks': desc or '',
        }

    def _fp(self, fl, ext):
        d = {}
        for src in (fl, ext):
            if isinstance(src, dict):
                d.update(src)
            elif isinstance(src, str) and src.strip()[:1] in ('{', '['):
                try:
                    j = json.loads(src)
                    if isinstance(j, dict):
                        d.update(j)
                except Exception:
                    pass
        out = []
        for k in KEYS:
            v = d.get(k)
            if v is None or v == '' or str(v) == '-1':
                continue
            out.append('%s=%s' % (k, v))
        return '&'.join(out)

    # ---------------- 宿主接口 ----------------
    def homeContent(self, filter=None):
        classes = [
            {'type_id': 'choice', 'type_name': '精选'},
            {'type_id': 'movie', 'type_name': '电影'},
            {'type_id': 'tv', 'type_name': '电视剧'},
            {'type_id': 'variety', 'type_name': '综艺'},
            {'type_id': 'cartoon', 'type_name': '动漫'},
            {'type_id': 'child', 'type_name': '少儿'},
            {'type_id': 'doco', 'type_name': '纪录片'},
        ]
        return {'class': classes, 'filters': FILTERS}

    def homeVideoContent(self, *args, **kwargs):
        lst = []
        try:
            items, ctx, hn = self._page(CHN['choice'], None)
            self._cache['choice|'] = {'pg': 1, 'ctx': ctx, 'pages': {1: items}}
            lst = [self._item(i['cid'], i['title'], i['img'], i['desc']) for i in items]
        except Exception as e:
            print('[qq] 首页异常 %s' % e)
        if not lst:
            try:
                items = self._html('choice')
                lst = [self._item(i['cid'], i['title'], i['img'], i['desc']) for i in items]
            except Exception as e:
                print('[qq] 首页网页兜底异常 %s' % e)
        return {'list': lst}

    def categoryContent(self, tid='', pg=1, filter=None, extend=None):
        tid = tid or 'choice'
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        fp = self._fp(filter, extend)
        lst = []
        try:
            items = self._walk(tid, fp, pg)
            lst = [self._item(i['cid'], i['title'], i['img'], i['desc']) for i in items]
        except Exception as e:
            print('[qq] 分类异常 %s' % e)
        if not lst and pg == 1:
            try:
                items = self._html(tid)
                lst = [self._item(i['cid'], i['title'], i['img'], i['desc']) for i in items]
            except Exception as e:
                print('[qq] 分类网页兜底异常 %s' % e)
        return {'list': lst, 'page': pg, 'pagecount': 999 if lst else 1, 'limit': 20, 'total': 999 * 20 if lst else 0}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)) and ids:
            cid = str(ids[0])
        else:
            cid = str(ids or '')
        cid = cid.replace('diag://', '').strip()
        if not cid:
            return {'list': []}
        j = self._get(API['vinfo'] + cid) or {}
        c = j.get('c') or {}

        def join(v):
            if not v:
                return ''
            if isinstance(v, str):
                return v
            out = []
            for x in v:
                if isinstance(x, (list, tuple)):
                    out.extend([str(y) for y in x if y])
                elif x:
                    out.append(str(x))
            return ','.join(out)

        vids = c.get('video_ids') or []
        meta = {}
        for i in range(0, len(vids), 30):
            part = vids[i:i + 30]
            uj = self._json(self._req(API['union'] + ','.join(part))) or {}
            for r in uj.get('results') or []:
                f = r.get('fields') or {}
                cm = f.get('category_map') or []
                meta[f.get('vid')] = {
                    'title': f.get('c_title_output') or f.get('title_output') or f.get('title') or '',
                    'type': cm[1] if len(cm) > 1 else '',
                }
        zp, yg = [], []
        for idx, vid in enumerate(vids):
            mm = meta.get(vid) or {}
            t = mm.get('title') or ('第%d集' % (idx + 1))
            ty = mm.get('type') or ''
            one = {'title': t, 'url': '%s@%s' % (vid, cid), 'type': ty}
            if ty and '正片' not in ty:
                yg.append(one)
            else:
                zp.append(one)
        play_from = ['qq'] if not yg else ['qq', 'qq 预告及花絮']
        play_url = [api_pack(zp)]
        if yg:
            play_url.append(api_pack(yg))
        vod = {
            'vod_id': cid,
            'vod_name': c.get('title') or cid,
            'type_name': join(j.get('typ')),
            'vod_year': c.get('year') or '',
            'vod_area': '',
            'vod_remarks': j.get('rec') or '',
            'vod_actor': join(j.get('nam')),
            'vod_director': '',
            'vod_content': c.get('description') or '',
            'vod_pic': c.get('pic') or '',
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join([x for x in play_url if x]),
        }
        return {'list': [vod]}

    def searchContent(self, key='', quick=False, pg='1'):
        key = str(key or '')
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        out = []
        seen = set()

        def add(cid, title, img, desc):
            if not cid or cid in seen:
                return
            seen.add(cid)
            out.append(self._item(cid, title, img, desc))

        body = {
            'version': '26022601', 'clientType': 1, 'filterValue': '', 'uuid': self._guid(),
            'retry': 0, 'query': key, 'pagenum': pg - 1, 'pagesize': 30, 'queryFrom': 0,
            'searchDatakey': '', 'transInfo': '', 'isneedQc': True, 'preQid': '',
            'isPrefetch': False, 'adClientInfo': '',
            'extraInfo': {'isNewMarkLabel': '0', 'multi_terminal_pc': '1', 'themeType': '0',
                          'sugRelatedIds': '{}', 'appVersion': '', 'frontVersion': '26060108'},
            'featureList': ['DEFAULT_FEFEATURE', 'PC_SHORT_VIDEOS_WATERFALL',
                            'PC_WANT_EPISODE_V2', 'PC_WANT_EPISODE'],
        }
        j = self._post(API['search'], body) or {}
        data = j.get('data') or {}
        items = ((data.get('normalList') or {}).get('itemList') or [])
        for it in items:
            doc = it.get('doc') or {}
            vi = it.get('videoInfo') or {}
            if str(doc.get('dataType')) != '2' or not doc.get('id'):
                continue
            desc = ' '.join([str(x) for x in [vi.get('typeName'), vi.get('year'),
                                              re.sub(r'<[^>]+>', '', vi.get('subTitle') or '')] if x])
            add(doc.get('id'), re.sub(r'<[^>]+>', '', vi.get('title') or ''), vi.get('imgUrl') or '', desc)
        if pg == 1 and len(out) < 3:
            sug = {
                'auth_info': {'app_id': '3168', 'app_key': 'Ve3Z02Uwte4AH4tJ'},
                'plat_version': 15, 'version': '26022601', 'page_num': 0, 'page_size': 10,
                'query': key, 'scene': 1,
            }
            sj = self._post(API['sug'], sug) or {}
            rl = (((sj.get('data') or {}).get('result_list') or {}).get('item_list') or [])
            for it in rl:
                doc = it.get('doc') or {}
                view = it.get('view') or {}
                cid = ''
                if str(doc.get('data_type')) == '0' and re.match(r'^(mzc|sdp)', str(doc.get('id') or '')):
                    cid = doc.get('id')
                elif view.get('img_url'):
                    m = re.search(r'/((?:mzc|sdp)[0-9a-z]{9,11})', view.get('img_url') or '')
                    if m:
                        cid = m.group(1)
                if cid:
                    lines = [re.sub(r'<[^>]+>', '', (l.get('text') or '')) for l in (view.get('lines') or [])]
                    add(cid, lines[0] if lines else key, view.get('img_url') or '', ' '.join(lines[1:]))
        return {'list': out}

    def playerContent(self, flag='', ids='', vipFlags=None):
        tok = str(ids or '')
        if '$' in tok:
            tok = tok.split('$')[-1]
        vid = ''
        cid = ''
        if '@' in tok:
            vid, cid = tok.split('@', 1)
        else:
            m = re.search(r'([a-z][0-9a-z]{10})(?![0-9a-z])', tok)
            vid = m.group(1) if m else ''
        header = {'User-Agent': self.ua, 'Referer': 'https://v.qq.com/'}
        for defn in ('fhd', 'shd', 'hd'):
            url = '%s?vids=%s&platform=101001&charge=0&otype=json&defn=%s&sps=1' % (API['info'], vid, defn)
            j = self._get(url) if vid else None
            if not j:
                continue
            vi = ((j.get('vl') or {}).get('vi') or [{}])[0]
            ui = ((vi.get('ul') or {}).get('ui') or [{}])[0]
            if not ui.get('url') or not vi.get('fn') or not vi.get('fvkey'):
                continue
            play = '%s%s?vkey=%s' % (ui['url'], vi['fn'], vi['fvkey'])
            head = self._req(play, headers={'Range': 'bytes=0-63', 'Accept-Encoding': 'identity'})
            low = (head or '').lower()
            if head and 'ftyp' not in head and 'extm3u' not in low and ('<html' in low or '<?xml' in low):
                continue
            return {'parse': 0, 'playUrl': '', 'url': play, 'header': header}
        if vid and cid:
            return {'parse': 1, 'playUrl': '', 'url': 'https://v.qq.com/x/cover/%s/%s.html' % (cid, vid), 'header': header}
        return {'parse': 1, 'playUrl': '', 'url': '', 'header': header}


def api_pack(items):
    return '#'.join(['%s$%s' % (x['title'], x['url']) for x in items])