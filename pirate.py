"""pirate.py — provedor Pirate Filmes (terrafilmes.com, ex-piratefilmetorrent.com).

Cobre o catálogo completo de filmes e séries do site via REST API pública
do WordPress e extrai magnets sob demanda das páginas dos posts.
Cache no mesmo padrão de catalog.py (SQLite catalog_cache).
"""

import re
import html
import json

import requests

import config
from utils import log

BASE = 'https://www.terrafilmes.com'
REST = BASE + '/wp-json/wp/v2'
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'),
}

ROW_TTL = 1800            # linhas da home
SEARCH_TTL = 900          # resultados de busca
POST_TTL = 6 * 3600       # página do post com magnets
CATS_TTL = 24 * 3600      # tabela de categorias

_session = None

_NON_GENRE = frozenset([
    'filmes', 'series', 'colecao', 'sem categoria', '1080p', '720p', '4k',
    'bluray', 'dublado', 'legendado', 'web-dl', 'webrip',
])

_YEAR_RE = re.compile(r'^\d{4}$')
_TITLE_YEAR_RE = re.compile(r'\((\d{4})\)\s*$')
# v1 = hash hex 40 chars; v2 = base32 32 chars (o site mistura os dois)
_MAGNET_HREF_RE = re.compile(r'href="(magnet:\?xt=urn:btih:[0-9A-Za-z]{32,40}[^"]*)"')
_MAGNET_PART_RE = re.compile(r'[?&](xt|dn|xl|tr)=([^&]*)')
_QUALITY_RE = re.compile(r'(2160p|1080p|720p|480p|4k)', re.I)
_SIZE_RE = re.compile(r'([\d.,]+)\s*(GB|MB)', re.I)
_OG_TITLE_RE = re.compile(r'<meta property="og:title" content="([^"]*)"')
_OG_IMAGE_RE = re.compile(r'<meta property="og:image" content="([^"]*)"')
_TRAILER_IFRAME_RE = re.compile(
    r'<iframe[^>]+src="(https://(?:www\.)?(?:youtube\.com|youtube-nocookie'
    r'\.com|youtu\.be|player\.vimeo\.com|(?:www\.|geo\.)?dailymotion\.com)'
    r'/[^"]+)"', re.I)
_P_RE = re.compile(r'<p[^>]*>(.*?)</p>', re.S)
_TAG_RE = re.compile(r'<[^>]+>')
_SYN_BOILER = ('baixar filmes', 'clique', 'baixe', 'compartilhe',
               'assista online', 'torrent completo')


def _ttl():
    try:
        return int(config.get('catalog_ttl'))
    except (TypeError, ValueError):
        return 3600


def _sess():
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(HEADERS)
    return _session


def _cache_get(key, ttl):
    try:
        return config.cache_get(key, ttl)
    except Exception:
        return None


def _cache_set(key, payload):
    try:
        config.cache_set(key, payload)
    except Exception:
        pass


def _get_json(url, params=None, cache_key=None, ttl=None):
    if ttl is None:
        ttl = _ttl()
    if cache_key:
        cached = _cache_get(cache_key, ttl)
        if cached is not None:
            return cached
    r = _sess().get(url, params=params, timeout=30)
    r.raise_for_status()
    data = json.loads(r.text)
    if cache_key:
        _cache_set(cache_key, data)
    return data


def _get_html(url):
    r = _sess().get(url, timeout=30,
                    headers={'User-Agent': HEADERS['User-Agent']})
    r.raise_for_status()
    return r.text


def _fmt_bytes(n):
    if not n:
        return ''
    gb = n / 1073741824.0
    if gb >= 1:
        return '%.2f GB' % gb
    return '%.1f MB' % (n / 1048576.0)


def _norm_title(s):
    s = (s or '').lower()
    s = re.sub(r'\(\d{4}\)', ' ', s)
    s = re.sub(r'[^a-z0-9 ]', ' ', s)
    s = re.sub(r'\b(2160|1080|720|480)p?\b|\bdublado\b|\blegendado\b|\bweb-?dl\b|\bbluray\b|\bhd\b|\btv\b|\bhdrip\b|\bdual\s*audio\b|\b5\.1\b|\bv\d+\b', ' ', s)
    return ' '.join(s.split())


# --------------------------------------------------------------- normalização

def _poster_from_embed(post):
    emb = post.get('_embedded') or {}
    fm = emb.get('wp:featuredmedia') or []
    if fm:
        m = fm[0] or {}
        sizes = (m.get('media_details') or {}).get('sizes') or {}
        for key in ('medium', 'large', 'full', 'thumbnail'):
            s = sizes.get(key)
            if s and s.get('source_url'):
                return s['source_url']
        if m.get('source_url'):
            return m['source_url']
    return ''


def _genres_from_embed(post):
    emb = post.get('_embedded') or {}
    terms = emb.get('wp:term') or []
    out = []
    for group in terms:
        if not isinstance(group, list):
            continue
        for t in group:
            if not isinstance(t, dict):
                continue
            if t.get('taxonomy') not in (None, 'category'):
                continue
            nm = (t.get('name') or '').strip()
            if not nm or nm.lower() in _NON_GENRE or _YEAR_RE.match(nm):
                continue
            if nm not in out:
                out.append(nm)
    return out


def _clean_title(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    s = html.unescape(s)
    return ' '.join(s.split())


def _clean_excerpt(post):
    """Sinopse limpa do excerpt do WP REST (remove boilerplate do título)."""
    exc = (post or {}).get('excerpt') or {}
    txt = html.unescape(re.sub(r'<[^>]+>', ' ', exc.get('rendered') or ''))
    txt = ' '.join(txt.split())
    if not txt:
        return ''
    m = re.match(r'^.{0,160}?[–-]\s+', txt)
    if m:
        txt = txt[m.end():]
    return txt[:600]


def _extract_trailer(page):
    m = _TRAILER_IFRAME_RE.search(page)
    return html.unescape(m.group(1)) if m else ''


def _extract_synopsis(page):
    for pm in _P_RE.finditer(page):
        txt = html.unescape(_TAG_RE.sub(' ', pm.group(1)))
        txt = ' '.join(txt.split())
        if len(txt) < 120:
            continue
        low = txt.lower()
        if any(b in low for b in _SYN_BOILER):
            continue
        if 'download' in low[:160]:
            txt = re.sub(r'^.{0,160}?download\s*[–-]\s*', '', txt,
                         count=1, flags=re.I)
        return txt[:600]
    return ''


def _normalize_post(post):
    rendered = _clean_title((post.get('title') or {}).get('rendered') or '')
    m = _TITLE_YEAR_RE.search(rendered)
    year = m.group(1) if m else ''
    title = rendered[:m.start()].strip() if m else rendered
    if not year:
        year = (post.get('date') or '')[:4]
    return {
        'id': 'pirate-%s' % post.get('id'),
        'title': title,
        'title_long': rendered or title,
        'year': year,
        'rating': 0,
        'votes': 0,
        'genres': _genres_from_embed(post),
        'poster': _poster_from_embed(post),
        'background': '',
        'runtime': '',
        'imdb': '',
        'provider': 'pirate',
        'pirate_link': post.get('link') or '',
        'sinopse': _clean_excerpt(post),
        'torrents': [],
    }


def _parse_magnets(page):
    out = []
    seen = set()
    for chunk in re.split(r'bf-download-item', page):
        hm = _MAGNET_HREF_RE.search(chunk)
        if not hm:
            continue
        href = html.unescape(hm.group(1))
        parts = dict(_MAGNET_PART_RE.findall(href))
        # magnet híbrido (v1+v2) tem dois xt=; o hash canônico é o btih
        hmatch = re.search(r'xt=urn:btih:([0-9A-Za-z]{32,40})', href)
        ihex = hmatch.group(1).lower() if hmatch else ''
        if not ihex or ihex in seen:
            continue
        seen.add(ihex)
        try:
            size_bytes = int(parts.get('xl') or 0)
        except ValueError:
            size_bytes = 0
        qm = re.search(r'bf-download-quality[^>]*>\s*([^<]+?)\s*<', chunk)
        quality = qm.group(1) if qm else ''
        qm2 = _QUALITY_RE.search(quality)
        if qm2:
            q = qm2.group(1).lower()
            quality = '4K' if q == '4k' else q
        else:
            quality = '?'
        mm = re.search(r'bf-download-meta__title[^>]*>\s*([^<]+?)\s*<', chunk)
        meta = mm.group(1) if mm else ''
        size = ''
        sm = _SIZE_RE.search(meta)
        if sm:
            size = '%s %s' % (sm.group(1).replace('.', ','), sm.group(2).upper())
        elif size_bytes:
            size = _fmt_bytes(size_bytes)
        typ = ''
        segs = [s.strip() for s in meta.split('|') if s.strip()]
        if len(segs) > 1:
            typ = segs[-1]
        out.append({
            'quality': quality,
            'type': typ,
            'size': size,
            'size_bytes': size_bytes,
            'seeds': 0,
            'peers': 0,
            'hash': ihex,
            'magnet': href,
        })
    return out


def _page_meta(page):
    title = ''
    poster = ''
    m = _OG_TITLE_RE.search(page)
    if m:
        title = html.unescape(m.group(1)).strip()
    m = _OG_IMAGE_RE.search(page)
    if m:
        poster = html.unescape(m.group(1)).strip()
    return title, poster


# --------------------------------------------------------------- busca/casos de uso

def search_posts(q, limit=24, page=1):
    """Busca por título; q vazio = navegação do catálogo completo (paginada)."""
    q = (q or '').strip()
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    limit = min(max(int(limit or 24), 1), 50)
    key = 'pirate:search:%s:%d:%d' % (q.lower(), limit, page)
    ttl = min(_ttl(), SEARCH_TTL)
    cached = _cache_get(key, ttl)
    if cached:
        return cached
    params = {'per_page': limit, '_embed': '1'}
    if q:
        params['search'] = q
    else:
        params['orderby'] = 'date'
        params['order'] = 'desc'
    if page > 1:
        params['page'] = page
    posts = _get_json(REST + '/posts', params,
                      cache_key='pirate:searchraw:' + key, ttl=ttl)
    out = []
    if isinstance(posts, list):
        for p in posts:
            if not isinstance(p, dict):
                continue
            m = _normalize_post(p)
            if m['title'] and m['pirate_link']:
                out.append(m)
    _cache_set(key, out)
    return out


def home_posts(limit=18):
    key = 'pirate:home:%d' % limit
    ttl = min(_ttl(), ROW_TTL)
    cached = _cache_get(key, ttl)
    if cached:
        return cached
    posts = _get_json(
        REST + '/posts',
        {'per_page': limit, 'orderby': 'date', 'order': 'desc', '_embed': '1'},
        cache_key='pirate:home_raw:%d' % limit, ttl=ttl)
    out = []
    if isinstance(posts, list):
        for p in posts:
            if not isinstance(p, dict):
                continue
            m = _normalize_post(p)
            if m['title'] and m['pirate_link']:
                out.append(m)
            if len(out) >= limit:
                break
    _cache_set(key, out)
    return out


def enrich(base):
    """Complementa um filme pirate com torrents (página do post, cacheada)."""
    base = dict(base or {})
    link = base.get('pirate_link') or ''
    if not link:
        return base
    key = 'pirate:detail:' + link
    cached = _cache_get(key, POST_TTL)
    page = (cached or {}).get('page') or ''
    if not page:
        page = _get_html(link)
    torrents = _parse_magnets(page)
    if not base.get('title'):
        title, poster = _page_meta(page)
        title = re.sub(r'\s*Torrent\s+(Dublado|Legendado)\S*.*$', '',
                       title, flags=re.I).strip(' -–|')
        m = _TITLE_YEAR_RE.search(title)
        year = m.group(1) if m else ''
        base['title'] = title[:m.start()].strip() if m else title
        base['title_long'] = title or base['title']
        if year:
            base['year'] = year
        if not base.get('poster'):
            base['poster'] = poster
    base['torrents'] = torrents
    trailer = _extract_trailer(page)
    if trailer:
        base['trailer'] = trailer
    syn = _extract_synopsis(page)
    if syn:
        base['sinopse'] = syn
    _cache_set(key, {'page': page, 'title': base.get('title', ''),
                     'poster': base.get('poster', '')})
    return base


# --------------------------------------------------------------- integração

def install(server):
    """Monkey-patch em catalog.home/search + rota de magnets on-demand."""
    import catalog
    from flask import request, jsonify

    _orig_home = catalog.home
    _orig_search = catalog.search

    def home(limit=18):
        out = _orig_home(limit)
        try:
            out['pirate'] = home_posts(limit)
        except Exception as e:
            log.warning('pirate: home falhou (%s)', e)
            out['pirate'] = []
        return out

    def search(q, page=1, limit=24, genre=None):
        res = _orig_search(q, page=page, limit=limit, genre=genre)
        try:
            pm = search_posts(q, limit, page)
        except Exception as e:
            log.warning('pirate: search falhou (%s)', e)
            pm = []
        if pm:
            movies = list(res.get('movies') or [])
            pkeys = set(_norm_title(m.get('title_long') or m.get('title'))
                        for m in pm)
            merged = pm + [m for m in movies
                           if _norm_title(m.get('title_long') or m.get('title'))
                           not in pkeys]
            res = dict(res)
            res['movies'] = merged
            res['total'] = len(merged)
            if res.get('provider') == 'tpb':
                res['notice'] = ('YTS indisponível; resultados de Pirate Bay '
                                 '+ Pirate Filmes.')
        return res

    catalog.home = home
    catalog.search = search

    app = getattr(server, 'app', None)
    if app is not None:
        @app.route('/api/pirate/post')
        def pirate_post():
            url = (request.args.get('url') or '').strip()
            if not url:
                return jsonify(ok=False, error='url obrigatória'), 400
            try:
                movie = enrich({'pirate_link': url})
                return jsonify(ok=True, movie=movie)
            except Exception as e:
                return jsonify(ok=False,
                               error='Busca de magnets falhou: %s' % e), 502