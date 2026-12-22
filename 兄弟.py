#!/usr/bin/python3
# -*- coding: utf-8 -*-
# 兄弟影视 (m.soocoo360.com) —— TVBox Python 标准库爬虫
# 仅使用 Python 标准库 (urllib / re / gzip / json / html)，无第三方依赖
import re
import sys
import json
import gzip
import io
import html as _html
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import quote, urljoin

sys.path.append('..')
try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        pass


# ============================================================
# 微信公众号文案（运行时 XOR 解密，源码中不出现明文）
# ============================================================
# 密文由 "微信公众号：源力软件汇" 的 UTF-8 字节经密钥 0x5A 逐字节异或得到
_SECRET_KEY = 0x5A
_SECRET_BYTES = [
    191, 228, 244, 190, 229, 251, 191, 223, 246, 190, 230, 205,
    191, 213, 237, 181, 230, 192, 188, 224, 202, 191, 208, 193,
    178, 231, 245, 190, 225, 236, 188, 235, 221,
]


def _decrypt_secret():
    try:
        raw = bytes(b ^ _SECRET_KEY for b in _SECRET_BYTES)
        return raw.decode('utf-8')
    except Exception:
        return ''


# ============================================================
# 影视细分类型规则
# ============================================================
# 电影类细化关键词 -> 细分类型
_MOVIE_TYPE_RULES = [
    (['科幻', '未来', '外星', '宇宙', '星际', '机甲', '机器人', '元宇宙'], '科幻片'),
    (['奇幻', '魔法', '精灵', '妖怪', '仙侠', '修真', '修仙', '玄幻'], '奇幻片'),
    (['战争', '战役', '抗日', '二战', '红军', '抗战', '军旅', '军事'], '战争片'),
    (['犯罪', '悬疑', '警匪', '缉毒', '刑侦', '罪案', '破案', '卧底'], '犯罪片'),
    (['武侠', '功夫', '少林', '武当', '江湖', '剑客', '武林'], '武侠片'),
    (['历史', '古装', '朝代', '帝王', '传记', '史诗', '清朝', '明朝', '唐朝'], '历史片'),
    (['文艺', '爱情', '情感', '青春', '暗恋', '初恋', '婚恋'], '文艺片'),
    (['喜剧', '搞笑', '爆笑'], '喜剧片'),
    (['动作', '武打', '惊险'], '动作片'),
    (['恐怖', '惊悚', '鬼片', '灵异', '僵尸'], '恐怖片'),
    (['纪录', '纪录片'], '纪录片'),
]

# 电视剧类细化关键词 -> 细分类型
_TV_TYPE_RULES = [
    (['古装', '宫廷', '后宫', '王爷', '妃子', '太医', '尚食', '大明', '清朝', '唐朝', '大宋'], '古装剧'),
    (['都市', '职场', '白领', '豪门', '总裁', '创业', '合租', '爱情'], '都市剧'),
    (['历史', '帝王', '王朝', '朝代', '传记', '史诗'], '历史剧'),
    (['谍战', '卧底', '特工', '特务', '地下党', '间谍', '抗战', '潜伏'], '谍战剧'),
    (['家庭', '亲情', '婆媳', '婚姻', '儿女', '祖孙', '邻里'], '家庭剧'),
    (['武侠', '江湖', '功夫', '仙侠', '修真', '武林'], '武侠剧'),
    (['悬疑', '探案', '刑侦', '推理', '罪案'], '悬疑剧'),
    (['青春', '校园', '偶像'], '偶像剧'),
]

# 主分类 -> 细分规则集 / 默认细分名
_MASTER_GROUP = {
    '1': ('电影', _MOVIE_TYPE_RULES, '剧情片'),
    '2': ('电视剧', _TV_TYPE_RULES, '都市剧'),
    '3': ('综艺', None, '综艺'),
    '4': ('动漫', None, '动漫'),
    '5': ('电影', _MOVIE_TYPE_RULES, '动作片'),
    '6': ('电影', _MOVIE_TYPE_RULES, '喜剧片'),
    '7': ('电影', _MOVIE_TYPE_RULES, '文艺片'),
    '8': ('电影', _MOVIE_TYPE_RULES, '科幻片'),
    '9': ('电影', _MOVIE_TYPE_RULES, '恐怖片'),
    '10': ('电影', _MOVIE_TYPE_RULES, '剧情片'),
    '11': ('电影', _MOVIE_TYPE_RULES, '战争片'),
    '12': ('电影', _MOVIE_TYPE_RULES, '纪录片'),
    '13': ('电视剧', _TV_TYPE_RULES, '都市剧'),
    '14': ('电视剧', _TV_TYPE_RULES, '都市剧'),
    '15': ('电视剧', _TV_TYPE_RULES, '都市剧'),
    '16': ('电视剧', _TV_TYPE_RULES, '悬疑剧'),
    '25': ('电视剧', _TV_TYPE_RULES, '偶像剧'),
    '26': ('电视剧', _TV_TYPE_RULES, '偶像剧'),
    '27': ('电视剧', _TV_TYPE_RULES, '都市剧'),
    '28': ('电视剧', _TV_TYPE_RULES, '悬疑剧'),
    '29': ('短剧', None, '短剧'),
    '30': ('综艺', None, '综艺'),
    '31': ('综艺', None, '综艺'),
    '32': ('综艺', None, '综艺'),
    '33': ('综艺', None, '综艺'),
    '34': ('动漫', None, '动漫'),
    '35': ('动漫', None, '动漫'),
    '36': ('动漫', None, '动漫'),
    '37': ('动漫', None, '动漫'),
    '38': ('动漫', None, '动画片'),
}

# 首页导航中抓取到的全部分类（兜底硬编码，站点导航变更时降级）
_FALLBACK_CLASSES = [
    ('2', '电视剧'), ('1', '电影'), ('3', '综艺'), ('4', '动漫'),
    ('5', '动作片'), ('6', '喜剧片'), ('7', '爱情片'), ('8', '科幻片'),
    ('9', '恐怖片'), ('10', '剧情片'), ('11', '战争片'), ('12', '纪录片'),
    ('13', '国产剧'), ('14', '香港剧'), ('15', '台湾剧'), ('16', '欧美剧'),
    ('25', '韩国剧'), ('26', '日本剧'), ('27', '泰国剧'), ('28', '海外剧'),
    ('29', '短剧'),
    ('30', '大陆综艺'), ('31', '港台综艺'), ('32', '日韩综艺'), ('33', '欧美综艺'),
    ('34', '大陆动漫'), ('35', '日本动漫'), ('36', '欧美动漫'),
    ('37', '海外动漫'), ('38', '动画片'),
]


class Spider(Spider):

    def init(self, extend=""):
        self.host = 'https://m.soocoo360.com'
        self.secret = _decrypt_secret()
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) '
                          'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }
        self._classes = None

    # ---------- 基础请求（标准库，自动处理 gzip / 编码） ----------
    def _get(self, url, extra_cookie=''):
        try:
            headers = dict(self.headers)
            if extra_cookie:
                headers['Cookie'] = extra_cookie
            req = Request(url, headers=headers)
            res = urlopen(req, timeout=15)
            raw = res.read()
            enc_header = res.headers.get('Content-Encoding', '')
            if 'gzip' in enc_header:
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            # 优先 utf-8，再回退常见编码
            for code in ('utf-8', 'gbk', 'gb18030'):
                try:
                    return raw.decode(code)
                except Exception:
                    continue
            return raw.decode('utf-8', 'ignore')
        except Exception as e:
            print('[兄弟影视] 请求失败 %s : %s' % (url, e))
            return ''

    # ---------- 搜索反爬挑战自动通过 ----------
    # 站点对 /search.php 设置了多层 JS 浏览器校验（idc_search_browser / sp_v），
    # 这里自动提取挑战 cookie 并拼接 _idc_pass / _c 参数二次重放。
    def _get_search(self, url):
        body = self._get(url)
        if body and 'yydsok/' in body and 'searchList' in body:
            return body
        # 第一层挑战：提取 idc_search_browser=xxx
        m1 = re.search(r'idc_search_browser=([a-f0-9]+)', body or '')
        cookie = ''
        sep = '&' if ('?' in url) else '?'
        u1 = url
        if m1:
            cookie = 'idc_search_browser=%s' % m1.group(1)
            u1 = '%s%s_idc_pass=%s' % (url, sep, 'mt123')
        body = self._get(u1, extra_cookie=cookie)
        if not body:
            return body
        # 第二层挑战：设置 sp_v=1 并追加 _c=1
        if 'sp_v' in body or 'checking your browser' in body:
            sep2 = '&' if ('?' in u1) else '?'
            u2 = '%s%s_c=1' % (u1, sep2)
            body = self._get(u2, extra_cookie=cookie + '; sp_v=1')
        return body

    def getName(self):
        return '兄弟影视'

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass

    # ---------- 全部分类（动态从首页导航抓取） ----------
    def _load_classes(self):
        if self._classes is not None:
            return self._classes
        html_text = self._get(self.host + '/')
        classes = []
        seen = set()
        if html_text:
            for m in re.finditer(
                    r'<a[^>]+href="/yyds/(\d+)\.html"[^>]*>([^<]+)</a>', html_text):
                cid, name = m.group(1), m.group(2).strip()
                if cid not in seen and name:
                    seen.add(cid)
                    classes.append((cid, name))
        if not classes:
            classes = list(_FALLBACK_CLASSES)
        self._classes = classes
        return classes

    def homeContent(self, filter):
        classes = self._load_classes()
        result = {
            'class': [{'type_name': name, 'type_id': cid} for cid, name in classes],
            'filters': {},
            'list': []
        }
        try:
            html_text = self._get(self.host + '/')
            result['list'] = self._parse_list(html_text)
        except Exception as e:
            print('homeContent 错误: %s' % e)
        return result

    def homeVideoContent(self):
        try:
            return self._parse_list(self._get(self.host + '/'))
        except Exception:
            return []

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter, extend):
        result = {'list': [], 'page': pg, 'pagecount': 99, 'limit': 30, 'total': 9999}
        try:
            page = int(pg) if str(pg).isdigit() else 1
            # 站点分页：首页 /yyds/{cid}.html，其后 /yyds/{cid}-{page}.html
            if page <= 1:
                url = '%s/yyds/%s.html' % (self.host, tid)
            else:
                url = '%s/yyds/%s-%s.html' % (self.host, tid, page - 1)
            html_text = self._get(url)
            result['list'] = self._parse_list(html_text)
        except Exception as e:
            print('categoryContent 错误: %s' % e)
        return result

    def _parse_list(self, html_text):
        """解析分类/首页列表卡片"""
        videos = []
        seen = set()
        if not html_text:
            return videos
        # 单个卡片块
        for m in re.finditer(
                r'myui-vodlist__thumb[^>]*href="(/yydsok/(\d+)\.html)"[^>]*'
                r'title="([^"]*)"[^>]*data-original="([^"]*)"(.*?)</a>',
                html_text, re.S):
            href, vid, title, pic, tail = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
            if vid in seen:
                continue
            seen.add(vid)
            remark = ''
            rk = re.search(r'pic-text[^>]*>([^<]*)<', tail)
            if rk:
                remark = rk.group(1).strip()
            videos.append({
                'vod_id': self.host + href,
                'vod_name': _html.unescape(title).strip(),
                'vod_pic': pic.strip(),
                'vod_remarks': remark,
            })
        return videos

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = {'list': []}
        try:
            url = ids[0] if str(ids[0]).startswith('http') else self.host + ids[0]
            html_text = self._get(url)
            if not html_text:
                return result
            vod = {}

            # 标题
            m = re.search(r'<h1[^>]*>(.*?)</h1>', html_text, re.S)
            if not m:
                m = re.search(r'<title>(.*?)</title>', html_text, re.S)
            if m:
                title = re.sub(r'<[^>]+>', '', m.group(1)).strip()
                # 去掉 h1 中混入的备注（如 "时观器 HD中字"）
                title = re.split(r'\s+(HD|已完结|更新至|全\d+集|第\d+集|国语|粤语|中字|国语中字)', title)[0].strip()
                vod['vod_name'] = title

            # 海报
            pics = re.findall(r'data-original="([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', html_text)
            for p in pics:
                p = p.strip()
                if 'logo' not in p and 'load' not in p:
                    vod['vod_pic'] = _html.unescape(p)
                    break

            # 类型（详情页解析到的真实分类名）
            type_name = ''
            mt = re.search(r'分类：</span><a[^>]*>([^<]+)</a>', html_text)
            if mt:
                type_name = mt.group(1).strip()

            # 地区 / 年份
            area = ''
            ma = re.search(r'地区：</span><a[^>]*>([^<]+)</a>', html_text)
            if ma:
                area = ma.group(1).strip()
            year = ''
            my = re.search(r'年份：</span><a[^>]*>([^<]+)</a>', html_text)
            if my:
                year = my.group(1).strip()

            # 导演 / 主演
            director = self._extract_persons(html_text, r'导演：</span>(.*?)</p>')
            actor = self._extract_persons(html_text, r'主演：</span>(.*?)</p>')

            # 简介（取"剧情介绍"正文）
            content = ''
            mc = re.search(r'剧情介绍</h3>.*?<div[^>]*>(.*?)</div>', html_text, re.S)
            if not mc:
                mc = re.search(r'sketch[^>]*>(.*?)</span>', html_text, re.S)
            if mc:
                content = re.sub(r'<[^>]+>', '', mc.group(1))
                content = _html.unescape(re.sub(r'\s+', ' ', content)).strip()

            # ---- 类型细化 ----
            fine_type = self._refine_type(type_name, vod.get('vod_name', ''), content, area, year)
            vod['type_name'] = fine_type
            vod['vod_year'] = year
            vod['vod_area'] = area
            vod['vod_actor'] = actor
            vod['vod_director'] = director

            # 简介处追加公众号文案
            vod['vod_content'] = (content + '　【' + self.secret + '】').strip() \
                if self.secret else content

            # ---- 播放地址：详情页 <a href="/play/{id}-{sid}-{ep}.html">第X集</a> ----
            play_from, play_url = self._extract_play(html_text)
            vod['vod_play_from'] = play_from
            vod['vod_play_url'] = play_url

            result['list'].append(vod)
        except Exception as e:
            print('detailContent 错误: %s' % e)
            import traceback
            traceback.print_exc()
        return result

    def _extract_persons(self, html_text, pattern):
        m = re.search(pattern, html_text, re.S)
        if not m:
            return ''
        block = m.group(1)
        names = re.findall(r'>([^<]+)</a>', block)
        names = [n.strip() for n in names if n.strip() and n.strip() != '未知']
        return ','.join(names)

    def _extract_play(self, html_text):
        # 收集每条线路名称（快播资源 等）
        src_names = re.findall(r'<a[^>]*href="#playlist\d*"[^>]*>([^<]+)</a>', html_text)
        eps = re.findall(
            r'<a[^>]*title="([^"]*)"[^>]*href="/play/(\d+)-(\d+)-(\d+)\.html"', html_text)
        if not eps:
            return '', ''
        # 按线路分组 (sid)
        groups = {}
        order = []
        for name, vid, sid, ep in eps:
            sid = int(sid)
            if sid not in groups:
                groups[sid] = []
                order.append(sid)
            epname = name.strip() or ('第%s集' % str(int(ep) + 1))
            groups[sid].append((int(ep), epname, '/play/%s-%s-%s.html' % (vid, sid, ep)))
        from_list = []
        url_list = []
        for i, sid in enumerate(order):
            sname = src_names[i].strip() if i < len(src_names) else ('线路%s' % (i + 1))
            items = []
            for ep, epname, play_path in sorted(groups[sid], key=lambda x: x[0]):
                items.append('%s$%s' % (epname, self.host + play_path))
            from_list.append(sname or '兄弟影视')
            url_list.append('#'.join(items))
        return '$$$'.join(from_list), '$$$'.join(url_list)

    # ---------- 类型细化核心 ----------
    def _refine_type(self, type_name, name, content, area, year):
        text = (type_name or '') + ' ' + (name or '') + ' ' + (content or '') + ' ' + (area or '')
        # 判断主组
        master = None
        rules = None
        default = ''
        # 根据详情页分类名匹配主组（电影/电视剧/综艺/动漫/短剧）
        for gid, (gname, r, d) in _MASTER_GROUP.items():
            if gname and gname in (type_name or ''):
                master, rules, default = gname, r, d
                break
        if master is None:
            if any(k in (type_name or '') for k in ('剧', '短剧')):
                master, rules, default = '电视剧', _TV_TYPE_RULES, '都市剧'
            elif any(k in (type_name or '') for k in ('片', '电影', '纪录')):
                master, rules, default = '电影', _MOVIE_TYPE_RULES, '剧情片'
            elif '综艺' in (type_name or ''):
                return type_name or '综艺'
            elif '动漫' in (type_name or ''):
                return type_name or '动漫'
            else:
                return type_name or ''
        if rules is None:
            return type_name or default
        # 关键词命中 -> 细分
        for kws, fine in rules:
            for kw in kws:
                if kw in text:
                    return fine
        return default

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        result = {'list': [], 'page': pg, 'pagecount': 99, 'limit': 30, 'total': 999}
        try:
            page = int(pg) if str(pg).isdigit() else 1
            if page <= 1:
                url = '%s/search.php?searchword=%s' % (self.host, quote(key))
            else:
                url = '%s/search.php?page=%s&searchword=%s' % (self.host, page, quote(key))
            # 走反爬挑战通过逻辑
            html_text = self._get_search(url)
            # 搜索卡片结构与分类列表一致，直接复用
            videos = self._parse_list(html_text)
            result['list'] = videos
        except Exception as e:
            print('searchContent 错误: %s' % e)
        return result

    # ---------- 播放：抓取播放页，提取 var now="...m3u8/mp4" 直链 ----------
    def playerContent(self, flag, id, vipFlags):
        result = {'parse': 0, 'url': '', 'header': {}}
        try:
            play_url = id if str(id).startswith('http') else self.host + id
            html_text = self._get(play_url)
            direct = ''
            if html_text:
                m = re.search(r'var\s+now\s*=\s*"([^"]+\.(?:m3u8|mp4|flv)[^"]*)"', html_text)
                if m:
                    direct = m.group(1).strip()
            if direct:
                result['url'] = direct
                result['parse'] = 0
                result['header'] = {
                    'User-Agent': self.headers['User-Agent'],
                    'Referer': self.host + '/',
                }
            else:
                # 兜底：无法解析直链，交播放器 parse=1 处理
                result['url'] = play_url
                result['parse'] = 1
                result['header'] = {'Referer': self.host + '/'}
        except Exception as e:
            print('playerContent 错误: %s' % e)
            result['url'] = id if str(id).startswith('http') else self.host + id
            result['parse'] = 1
        return result

    def localProxy(self, param):
        pass

    def liveContent(self, url):
        pass


if __name__ == '__main__':
    pass
