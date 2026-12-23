/*
 * 6V新版[磁] - FongMi / CatVod JS  spider
 * 数据源：https://www.xb6v.com
 * 入口：export function __jsEvalReturn()
 * 用法：FongMi 配置 sites 中 type:3, api:"./6V新版[磁].js"
 * 原 drpy / 影视仓 版另存为 6V新版[磁]_drpy版.js
 */

const UA = 'Mozilla/5.0 (Linux; Android 11; Pixel 5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36';
let HOST = 'https://www.xb6v.com';
let HEADERS = {'User-Agent': UA, 'Referer': HOST + '/'};

const CLASSES = [
    {type_name: '喜剧片', type_id: 'xijupian'},
    {type_name: '动作片', type_id: 'dongzuopian'},
    {type_name: '爱情片', type_id: 'aiqingpian'},
    {type_name: '科幻片', type_id: 'kehuanpian'},
    {type_name: '恐怖片', type_id: 'kongbupian'},
    {type_name: '剧情片', type_id: 'juqingpian'},
    {type_name: '战争片', type_id: 'zhanzhengpian'},
    {type_name: '纪录片', type_id: 'jilupian'},
    {type_name: '动画片', type_id: 'donghuapian'},
    {type_name: '电视剧', type_id: 'dianshiju'},
    {type_name: '国剧', type_id: 'dianshiju/guoju'},
    {type_name: '短剧', type_id: 'dianshiju/duanju'},
    {type_name: '日韩剧', type_id: 'dianshiju/rihanju'},
    {type_name: '欧美剧', type_id: 'dianshiju/oumeiju'},
    {type_name: '综艺', type_id: 'ZongYi'}
];

async function init(cfg) {
    try {
        let ext = cfg && cfg.ext;
        if (typeof ext === 'string' && /^https?:\/\//i.test(ext.trim())) {
            HOST = ext.trim().replace(/\/+$/, '');
        } else if (ext && typeof ext === 'object' && ext.host) {
            HOST = String(ext.host).trim().replace(/\/+$/, '');
        }
    } catch (e) {}
    HEADERS = {'User-Agent': UA, 'Referer': HOST + '/'};
}

function getLocation(res) {
    if (!res || !res.headers || typeof res.headers !== 'object') return '';
    const keys = Object.keys(res.headers);
    for (let i = 0; i < keys.length; i++) {
        if (keys[i].toLowerCase() === 'location') return String(res.headers[keys[i]] || '');
    }
    return '';
}

// FongMi 注入的全局 req(url, options) -> {content, headers}
async function request(reqUrl, options) {
    let url = reqUrl;
    let opts = Object.assign({}, options || {});
    for (let hop = 0; hop < 3; hop++) {
        try {
            let method = String(opts.method || 'get').toLowerCase();
            let optObj = {
                method: method,
                headers: Object.assign({}, HEADERS, opts.headers || {}),
                timeout: parseInt(opts.timeout, 10) > 0 ? parseInt(opts.timeout, 10) : 15000
            };
            if (method === 'post') {
                let body = opts.data || opts.body || '';
                optObj.data = body;
                optObj.body = body;
                optObj.postType = opts.postType || 'form';
            }
            let res = await req(url, optObj);
            let body = '';
            if (typeof res === 'string') body = res;
            else if (res && typeof res.content === 'string') body = res.content;
            let loc = getLocation(res);
            if (loc && (!body || body.indexOf('对象已移动') >= 0 || body.indexOf('Moved Permanently') >= 0)) {
                url = absUrl(loc, url);
                opts = {method: 'get'};
                continue;
            }
            return body;
        } catch (e) {
            console.error(url + ' 请求失败: ' + e.message);
            return '';
        }
    }
    return '';
}

function absUrl(u, base) {
    if (!u) return '';
    u = String(u).trim().replace(/&amp;/g, '&');
    const root = base || HOST;
    if (u.indexOf('//') === 0) return 'https:' + u;
    if (/^https?:/i.test(u)) return u;
    if (u.charAt(0) === '/') {
        const m = /^(https?:\/\/[^/]+)/i.exec(root);
        return (m ? m[1] : HOST) + u;
    }
    const cleanBase = root.replace(/[?#].*$/, '');
    return cleanBase.replace(/[^/]*$/, '') + u;
}

function cleanRaw(s) {
    if (!s) return '';
    return String(s)
        .replace(/<script[\s\S]*?<\/script>/gi, ' ')
        .replace(/<style[\s\S]*?<\/style>/gi, ' ')
        .replace(/<[^>]+>/g, ' ')
        .replace(/&nbsp;/gi, ' ')
        .replace(/&amp;/gi, '&')
        .replace(/&quot;/gi, '"')
        .replace(/&#39;|&apos;/gi, "'")
        .replace(/&lt;/gi, '<')
        .replace(/&gt;/gi, '>')
        .replace(/&middot;/gi, '·')
        .replace(/&#(\d+);/g, function (_, n) { return String.fromCharCode(parseInt(n, 10)); })
        .replace(/[\r\n\t]+/g, ' ');
}

function clean(s) {
    return cleanRaw(s).replace(/[\u3000\s]+/g, ' ').trim();
}

// 跳过首个标签，兼容 title 属性内嵌 <font> 与 > 的情况
function afterTag(s) {
    let q = '';
    for (let i = 0; i < s.length; i++) {
        const ch = s.charAt(i);
        if (q) { if (ch === q) q = ''; }
        else if (ch === '"' || ch === "'") q = ch;
        else if (ch === '>') return s.substring(i + 1);
    }
    return s;
}

function parseList(html) {
    const out = [];
    if (!html || typeof html !== 'string') return out;
    const si = html.indexOf('id="post_container"');
    if (si < 0) return out;
    const ei = html.indexOf('</ul>', si);
    const body = html.substring(si, ei > si ? ei : html.length);
    const blocks = body.split('<li class="post box');
    const seen = {};
    for (let i = 1; i < blocks.length; i++) {
        const b = blocks[i];
        let hm = /<h2[^>]*>\s*<a[^>]+href=["']([^"']+)["']/i.exec(b);
        if (!hm) hm = /href=["']([^"']+\/\d+\.html)["']/i.exec(b);
        if (!hm) continue;
        const id = absUrl(hm[1]);
        if (seen[id]) continue;
        seen[id] = 1;
        let name = '';
        const tm = /<h2[^>]*>([\s\S]*?)<\/h2>/i.exec(b);
        if (tm) {
            const h2 = afterTag(tm[1].replace(/^\s+/, '')).replace(/<\/?font[^>]*>/gi, '');
            const aEnd = h2.indexOf('</a>');
            name = clean(aEnd >= 0 ? h2.substring(0, aEnd) : h2);
        }
        if (!name) {
            const am = /<a[^>]+title=["']([^"']+)["'][^>]*class=["']zoom/i.exec(b);
            if (am) name = clean(am[1]);
        }
        if (!name) continue;
        const pm = /<img[^>]+src=["']([^"']+)["']/i.exec(b);
        const pic = pm ? absUrl(pm[1]) : '';
        const dm = /<span[^>]*info_date[^>]*>([^<]*)<\/span>/i.exec(b);
        const cm = /<span[^>]*info_category[^>]*>[\s\S]*?<a[^>]*>([^<]*)<\/a>/i.exec(b);
        const remark = (dm ? clean(dm[1]) : '') || (cm ? clean(cm[1]) : '');
        out.push({vod_id: id, vod_name: name, vod_pic: pic, vod_remarks: remark});
    }
    return out;
}

function parseDetail(html, url) {
    const info = {
        vod_id: url, vod_name: '', vod_pic: '', type_name: '', vod_year: '',
        vod_area: '', vod_actor: '', vod_director: '', vod_remarks: '',
        vod_content: '', vod_play_from: '', vod_play_url: ''
    };
    const from = [];
    const urls = [];
    try {
        html = String(html || '');
        const ci = html.indexOf('id="content"');
        const main = ci >= 0 ? html.substring(ci) : html;
        const tm = /<h1[^>]*>([\s\S]*?)<\/h1>/i.exec(main);
        info.vod_name = tm ? clean(tm[1]) : '';
        if (!info.vod_name) {
            const tt = /<title>([\s\S]*?)<\/title>/i.exec(html);
            if (tt) info.vod_name = clean(tt[1]).replace(/\s*[-_|].*$/, '');
        }
        const pi = main.indexOf('id="post_content"');
        const post = pi >= 0 ? main.substring(pi) : main;
        const pm = /<img[^>]+src=["']([^"']+)["']/i.exec(post);
        if (pm) info.vod_pic = absUrl(pm[1]);

        const paras = post.match(/<p[^>]*>[\s\S]*?<\/p>/gi) || [];
        const infoLines = [];
        const intro = [];
        let inIntro = false;
        for (let i = 0; i < paras.length; i++) {
            const raw = cleanRaw(paras[i]);
            const t = clean(raw);
            if (!t) continue;
            if (t.indexOf('【下载地址】') >= 0) break;
            if (raw.indexOf('◉') >= 0) {
                inIntro = false;
                const line = raw.replace(/^[\s◉　]+/, '').trim();
                const kv = /^([^\u3000]+(?:\u3000{2,}[^\u3000]+)*)\u3000([\s\S]*)$/.exec(line);
                const key = kv ? kv[1].replace(/\u3000+/g, '') : clean(line);
                const val = kv ? clean(kv[2]) : '';
                if (val) {
                    infoLines.push(key + '：' + val);
                    if (key.indexOf('年代') >= 0 || key.indexOf('年份') >= 0) info.vod_year = (val.match(/\d{4}/) || [''])[0];
                    else if (key.indexOf('产地') >= 0 || key.indexOf('地区') >= 0) info.vod_area = val;
                    else if (key.indexOf('类别') >= 0 || key.indexOf('类型') >= 0) info.type_name = val.replace(/\s*\/\s*/g, '/');
                    else if (key.indexOf('导演') >= 0) info.vod_director = val;
                    else if (key.indexOf('主演') >= 0) info.vod_actor = val;
                    else if (key.indexOf('集数') >= 0) info.vod_remarks = '共' + val + '集';
                }
            } else if (t.indexOf('简') >= 0 && t.indexOf('介') >= 0 && t.length < 12) {
                inIntro = true;
            } else if (inIntro) {
                intro.push(t);
            }
        }
        let content = infoLines.join('\n');
        if (intro.length) content += (content ? '\n\n简介：' : '简介：') + intro.join('\n');
        info.vod_content = content;

        // 磁力下载
        const magnet = [];
        const seenM = {};
        const magRe = /<a\b[^>]*href=["'](magnet:\?[^"']+)["'][^>]*>([\s\S]*?)<\/a>/gi;
        let mm;
        while ((mm = magRe.exec(main)) !== null) {
            const u = mm[1].replace(/&amp;/g, '&');
            if (seenM[u]) continue;
            seenM[u] = 1;
            const n = clean(mm[2]) || '磁力下载';
            magnet.push(n.replace(/[|$#]/g, ' ') + '$' + u);
        }
        if (magnet.length) {
            from.push('磁力下载');
            urls.push(magnet.join('#'));
        }

        // 在线播放分组
        const grpRe = /<div[^>]*class=["'][^"']*widget box row[^"']*["']\s*>\s*<h3>(播放地址[^<]*)<\/h3>([\s\S]*?)<\/div>/gi;
        let gm;
        let gidx = 0;
        while ((gm = grpRe.exec(main)) !== null) {
            const label = clean(gm[1]);
            const lines = [];
            const aRe = /<a\b[^>]*href=\s*["']([^"']+)["'][^>]*class=["']lBtn[^"']*["'][^>]*>([\s\S]*?)<\/a>/gi;
            let am;
            while ((am = aRe.exec(gm[2])) !== null) {
                const name = clean(am[2]) || '播放';
                const href = absUrl(am[1]);
                if (href) lines.push(name.replace(/[|$#]/g, ' ') + '$' + href);
            }
            if (!lines.length) continue;
            gidx++;
            let gname = '在线' + gidx;
            if (label.indexOf('无插件') >= 0) gname = '在线一';
            else if (label.indexOf('无需安装插件') >= 0) gname = '在线二';
            else if (label.indexOf('三') >= 0) gname = '在线三';
            else if (label.indexOf('四') >= 0) gname = '在线四';
            else if (label.indexOf('五') >= 0) gname = '在线五';
            from.push(gname);
            urls.push(lines.join('#'));
        }
    } catch (e) {}
    if (!from.length) {
        from.push('磁力下载');
        urls.push('暂无资源$');
    }
    info.vod_play_from = from.join('$$$');
    info.vod_play_url = urls.join('$$$');
    return info;
}

function getPageCount(html, cur) {
    let last = cur;
    const re = /\/index_(\d+)\.html/gi;
    let m;
    while ((m = re.exec(html || '')) !== null) {
        const n = parseInt(m[1], 10) || 0;
        if (n > last) last = n;
    }
    const cm = /共\s*(\d+)\s*页/.exec(html || '');
    if (cm) {
        const n = parseInt(cm[1], 10) || 0;
        if (n > last) last = n;
    }
    return last;
}

async function home(filter) {
    return JSON.stringify({class: CLASSES, filters: {}});
}

async function homeVod() {
    try {
        const html = await request(HOST + '/');
        return JSON.stringify({list: parseList(html)});
    } catch (e) {
        return JSON.stringify({list: []});
    }
}

async function category(tid, pg, filter, extend) {
    try {
        let p = parseInt(pg, 10);
        p = p > 0 ? p : 1;
        const cate = String(tid || 'xijupian').replace(/^\/+|\/+$/g, '');
        const url = HOST + '/' + cate + (p > 1 ? '/index_' + p + '.html' : '/');
        const html = await request(url);
        const list = parseList(html);
        const pagecount = getPageCount(html, p);
        return JSON.stringify({list: list, page: p, pagecount: pagecount, limit: 18, total: 18 * pagecount});
    } catch (e) {
        return JSON.stringify({list: [], page: 1, pagecount: 0, limit: 18, total: 0});
    }
}

async function search(wd, quick, pg) {
    try {
        let p = parseInt(pg, 10);
        p = p > 0 ? p : 1;
        const body = 'show=title&tempid=1&tbname=article&mid=1&dopost=search&submit=&keyboard=' + encodeURIComponent(String(wd || ''));
        const headers = {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'};
        let html = await request(HOST + '/e/search/so.php', {method: 'post', data: body, headers: headers});
        let list = parseList(html);
        if (!list.length) {
            const body2 = 'classid=1,2&show=title&tempid=1&tbname=article&mid=1&dopost=search&keyboard=' + encodeURIComponent(String(wd || ''));
            html = await request(HOST + '/e/search/index.php', {method: 'post', data: body2, headers: headers});
            list = parseList(html);
        }
        return JSON.stringify({list: list, page: 1, pagecount: 1, limit: list.length, total: list.length});
    } catch (e) {
        return JSON.stringify({list: [], page: 1, pagecount: 0, limit: 0, total: 0});
    }
}

async function detail(ids) {
    try {
        const raw = Array.isArray(ids) ? ids[0] : ids;
        const url = absUrl(String(raw || ''));
        const html = await request(url);
        return JSON.stringify({list: [parseDetail(html, url)]});
    } catch (e) {
        return JSON.stringify({list: []});
    }
}

async function play(flag, id, flags) {
    try {
        const u = String(id || '').trim().replace(/&amp;/g, '&');
        if (!u) return JSON.stringify({jx: 0, parse: 0, url: '', header: HEADERS});
        if (/^(magnet:|ed2k:)/i.test(u)) return JSON.stringify({jx: 0, parse: 0, url: u, header: HEADERS});
        if (u.indexOf('/e/DownSys/play/') >= 0) {
            const full = absUrl(u);
            const page = await request(full, {headers: {'Referer': HOST + '/'}});
            const fm = /<iframe[^>]+src=["']([^"']+)["']/i.exec(page || '');
            if (fm) {
                const share = absUrl(fm[1]);
                const origin = (share.match(/^(https?:\/\/[^/]+)/i) || [])[1] || HOST;
                const sp = await request(share, {headers: {'Referer': HOST + '/'}});
                const um = /const\s+url\s*=\s*["']([^"']+\.m3u8[^"']*)["']/i.exec(sp || '');
                if (um) {
                    let m3u8 = um[1].replace(/&amp;/g, '&');
                    if (m3u8.charAt(0) === '/') m3u8 = origin + m3u8;
                    else if (!/^https?:/i.test(m3u8)) m3u8 = origin + '/' + m3u8;
                    return JSON.stringify({jx: 0, parse: 0, url: m3u8, header: {'User-Agent': UA, 'Referer': origin + '/'}});
                }
                return JSON.stringify({jx: 1, parse: 1, url: share});
            }
            return JSON.stringify({jx: 1, parse: 1, url: full});
        }
        return JSON.stringify({jx: 0, parse: 0, url: absUrl(u), header: HEADERS});
    } catch (e) {
        return JSON.stringify({jx: 1, parse: 1, url: String(id || '')});
    }
}

export function __jsEvalReturn() {
    return {
        init: init,
        home: home,
        homeVod: homeVod,
        category: category,
        search: search,
        detail: detail,
        play: play,
        proxy: null
    };
}
