"""Catálogo de filmes: YTS (mirror API) + fallback Pirate Bay (apibay).

O domínio oficial do YTS (yts.mx) não resolve mais e yts.life está atrás de
challenge JS; usamos mirrors que servem a API v2 sem proteção. Se todos falharem,
`search` cai no Pirate Bay (apibay.org), que devolve resultados sem pôster/sinopse.

Resultados são normalizados para o mesmo formato consumido pelo frontend:
    {id, title, title_long, year, rating, votes, genres, poster, background,
     runtime, imdb, torrents: [{quality, type, size, size_bytes, seeds,
     peers, hash, magnet}]}
"""
import time
from urllib.parse import quote

import requests

import config
from utils import log

YTS_BASES = ["https://yts.rs", "https://yts.mx"]
APIBAY_BASE = "https://apibay.org"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                         "AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}

_session = requests.Session()
DEFAULT_TTL = 3600


def _ttl():
    try:
        return int(config.get("catalog_ttl") or DEFAULT_TTL)
    except (TypeError, ValueError):
        return DEFAULT_TTL


def _yts_get(path, params, cache_key=None):
    """GET na API YTS com failover entre mirrors + cache SQLite."""
    ttl = _ttl()
    if cache_key:
        cached = config.cache_get(cache_key, ttl)
        if cached is not None:
            return cached
    last_err = None
    for base in YTS_BASES:
        for attempt, backoff in enumerate((0.0, 2.0, 5.0)):
            if backoff:
                time.sleep(backoff)
            try:
                r = _session.get(base + path, params=params, timeout=15,
                                 headers=HEADERS)
                if r.status_code != 200:
                    last_err = RuntimeError("HTTP %s em %s" % (r.status_code, base))
                    continue
                try:
                    data = r.json()
                except ValueError:
                    last_err = RuntimeError("resposta não-JSON em %s" % base)
                    continue
                if data.get("status") == "ok" or isinstance(data.get("data"), dict):
                    if cache_key:
                        config.cache_set(cache_key, data)
                    return data
                last_err = RuntimeError("API devolveu status != ok em %s" % base)
            except Exception as e:  # noqa: BLE001
                last_err = e
    if cache_key:
        stale = config.cache_get(cache_key, 10 ** 9)
        if stale is not None:
            log.warning("catalog: YTS fora; usando cache antigo de %s", cache_key)
            return stale
    raise RuntimeError("Catálogo YTS indisponível: %s" % last_err)


def _make_magnet(info_hash, title):
    return "magnet:?xt=urn:btih:%s&dn=%s" % (info_hash, quote(title or ""))


def _normalize_movie(m):
    torrents = []
    for t in m.get("torrents") or []:
        h = t.get("hash")
        if not h:
            continue
        torrents.append({
            "quality": t.get("quality") or "?",
            "type": t.get("type") or "",
            "size": t.get("size") or "",
            "size_bytes": t.get("size_bytes") or 0,
            "seeds": t.get("seeds") or 0,
            "peers": t.get("peers") or 0,
            "hash": h,
            "magnet": _make_magnet(h, m.get("title_long") or m.get("title")),
        })
    return {
        "id": m.get("imdb_code") or m.get("_id") or "",
        "title": m.get("title") or m.get("title_long") or "",
        "title_long": m.get("title_long") or m.get("title") or "",
        "year": m.get("year"),
        "rating": m.get("rating") or 0,
        "votes": m.get("vote_count") or 0,
        "genres": m.get("genres") or [],
        "poster": m.get("large_cover_image") or m.get("medium_cover_image") or "",
        "background": (m.get("background_image_original")
                       or m.get("background_image")
                       or m.get("large_screenshot_image1") or ""),
        "runtime": m.get("runtime") or 0,
        "imdb": m.get("imdb_code") or "",
        "torrents": torrents,
    }


def _movies_from(data):
    return [_normalize_movie(m) for m in (data.get("data") or {}).get("movies") or []]


def trending(limit=20, genre=None):
    params = {"sort_by": "download_count", "minimum_rating": 7, "limit": limit}
    if genre:
        params["genre"] = genre
    key = "yts:trending:%d:%s" % (limit, genre or "")
    return _movies_from(_yts_get("/api/v2/list_movies.json", params, key))


def latest(limit=20, genre=None):
    params = {"sort_by": "date_added", "limit": limit}
    if genre:
        params["genre"] = genre
    key = "yts:latest:%d:%s" % (limit, genre or "")
    return _movies_from(_yts_get("/api/v2/list_movies.json", params, key))


def top_rated(limit=20, genre=None):
    params = {"sort_by": "rating", "minimum_rating": 8, "limit": limit}
    if genre:
        params["genre"] = genre
    key = "yts:top:%d:%s" % (limit, genre or "")
    return _movies_from(_yts_get("/api/v2/list_movies.json", params, key))


def home(limit=18):
    """Linhas da home em uma chamada só (cada uma cacheada individualmente)."""
    out = {"trending": trending(limit)}
    time.sleep(0.5)
    out["latest"] = latest(limit)
    time.sleep(0.5)
    out["top"] = top_rated(limit)
    return out


def _normalize_tpb(item):
    name = item.get("name") or ""
    ihex = (item.get("info_hash") or "").lower()
    size = item.get("size") or "0"
    try:
        size_bytes = int(size)
    except (TypeError, ValueError):
        size_bytes = 0
    quality = ""
    low = name.lower()
    for q in ("2160p", "1080p", "720p", "480p"):
        if q in low:
            quality = q
            break
    return {
        "id": ihex,
        "title": name,
        "title_long": name,
        "year": None,
        "rating": 0,
        "votes": 0,
        "genres": [],
        "poster": "",
        "background": "",
        "runtime": 0,
        "imdb": "",
        "provider": "tpb",
        "torrents": [{
            "quality": quality or "n/d",
            "type": "web",
            "size": "%.1f MB" % (size_bytes / 1048576) if size_bytes else "?",
            "size_bytes": size_bytes,
            "seeds": int(item.get("seeders") or 0),
            "peers": int(item.get("leechers") or 0),
            "hash": ihex,
            "magnet": _make_magnet(ihex, name),
        }],
    }


def tpb_search(q, limit=30):
    """Fallback: busca no Pirate Bay via API pública apibay."""
    r = _session.get(APIBAY_BASE + "/q.php",
                     params={"q": q, "cat": 200}, timeout=15, headers=HEADERS)
    r.raise_for_status()
    items = r.json()
    if not isinstance(items, list):
        raise RuntimeError("Resposta inesperada do Pirate Bay.")
    out = []
    for it in items[:limit]:
        if not it.get("info_hash"):
            continue
        out.append(_normalize_tpb(it))
    return out


def search(q, page=1, limit=20, genre=None):
    """Busca no YTS; se indisponível, cai no Pirate Bay."""
    q = (q or "").strip()
    if not q:
        return {"provider": "yts", "movies": [], "page_count": 1, "total": 0}
    try:
        params = {"query_term": q, "page": page, "limit": limit}
        if genre:
            params["genre"] = genre
        key = "yts:search:%s:%d:%d:%s" % (q.lower(), page, limit, genre or "")
        data = _yts_get("/api/v2/list_movies.json", params, key)
        d = data.get("data") or {}
        return {
            "provider": "yts",
            "movies": _movies_from(data),
            "page_count": d.get("page_count") or 1,
            "total": d.get("movie_count") or 0,
        }
    except Exception as e:  # noqa: BLE001
        log.warning("catalog: YTS falhou (%s); usando Pirate Bay", e)
        movies = tpb_search(q, limit=max(limit, 30))
        return {
            "provider": "tpb",
            "movies": movies,
            "page_count": 1,
            "total": len(movies),
            "notice": "YTS indisponível; resultados do Pirate Bay (sem pôsteres).",
        }