"""updates.py — refresh na abertura, favoritos e categorias (Pirate Filmes).

Instalado via desktop.py depois de pirate.install:
  - thread de refresh reaquece caches de home/categorias/favoritos ao abrir;
  - /api/updates/status para o frontend mostrar "Atualizando catalogo...";
  - CRUD de favoritos (tabela `favorites`, criada sob demanda);
  - categorias do site + navegacao paginada por categoria.
"""

import json
import os
import sqlite3
import threading
import time
import urllib.request

import config
from utils import log
import pirate

CATS_TTL = 24 * 3600

APP_VERSION = "1.1.1"
UPDATE_REPO = "killerzinbr-ctrl/znoxz-stream"
_APP_UPDATE = {"checked_at": 0, "latest": "", "url": "", "asset": ""}
_APP_DOWNLOAD = {"state": "idle", "progress": 0, "path": "", "error": ""}

_STATUS = {
    "running": False,
    "done": False,
    "error": "",
    "phase": "",
    "started_at": 0,
    "finished_at": 0,
}

_FAV_DDL = (
    "CREATE TABLE IF NOT EXISTS favorites ("
    " id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " movie_id TEXT NOT NULL UNIQUE,"
    " movie TEXT NOT NULL,"
    " created_at REAL NOT NULL)"
)


def _db_path():
    p = getattr(config, "DB_PATH", None)
    if isinstance(p, str) and p:
        return p
    return os.path.join(os.environ.get("APPDATA", ""), "zNoXz Stream",
                        "data", "znoxz.db")


def _conn():
    con = sqlite3.connect(_db_path(), timeout=10)
    con.execute(_FAV_DDL)
    con.commit()
    return con


# ------------------------------------------------------------------ favoritos

def _fav_id(movie):
    mid = (movie.get("id") or "").strip()
    if mid:
        return mid
    return (movie.get("pirate_link") or movie.get("title_long")
            or movie.get("title") or "").strip()


def favorites_list():
    try:
        con = _conn()
    except Exception as e:
        log.warning("updates: favorites_list (%s)", e)
        return []
    try:
        rows = con.execute(
            "SELECT movie FROM favorites ORDER BY created_at DESC").fetchall()
    finally:
        con.close()
    out = []
    for (raw,) in rows:
        try:
            out.append(json.loads(raw))
        except ValueError:
            pass
    return out


def favorites_add(movie):
    if not isinstance(movie, dict):
        raise ValueError("movie deve ser objeto")
    mid = _fav_id(movie)
    if not mid:
        raise ValueError("movie sem id/titulo")
    con = _conn()
    try:
        con.execute(
            "INSERT OR REPLACE INTO favorites (movie_id, movie, created_at)"
            " VALUES (?, ?, ?)", (mid, json.dumps(movie), time.time()))
        con.commit()
    finally:
        con.close()
    return mid


def favorites_remove(movie_id):
    con = _conn()
    try:
        con.execute("DELETE FROM favorites WHERE movie_id = ?",
                    ((movie_id or ""),))
        con.commit()
    finally:
        con.close()
    return True


# ----------------------------------------------------------------- categorias

def list_categories():
    data = pirate._get_json(
        pirate.REST + "/categories", {"per_page": 100},
        cache_key="pirate:categories", ttl=CATS_TTL)
    out = []
    if isinstance(data, list):
        for c in data:
            if not isinstance(c, dict):
                continue
            nm = (c.get("name") or "").strip()
            if not nm or nm.lower() == "sem categoria":
                continue
            try:
                cnt = int(c.get("count") or 0)
            except (TypeError, ValueError):
                cnt = 0
            out.append({"id": c.get("id"), "name": nm,
                        "slug": c.get("slug") or "", "count": cnt})
    out.sort(key=lambda x: -x["count"])
    return out


def category_posts(cat_id, page=1, limit=24):
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    limit = min(max(int(limit or 24), 1), 50)
    key = "pirate:cat:%s:%d:%d" % (cat_id, limit, page)
    ttl = min(pirate._ttl(), pirate.SEARCH_TTL)
    cached = pirate._cache_get(key, ttl)
    if cached:
        return cached
    params = {"per_page": limit, "categories": cat_id, "_embed": "1",
              "orderby": "date", "order": "desc"}
    if page > 1:
        params["page"] = page
    posts = pirate._get_json(pirate.REST + "/posts", params,
                             cache_key="pirate:catraw:" + key, ttl=ttl)
    out = []
    if isinstance(posts, list):
        for p in posts:
            if not isinstance(p, dict):
                continue
            m = pirate._normalize_post(p)
            if m["title"] and m["pirate_link"]:
                out.append(m)
    pirate._cache_set(key, out)
    return out

# ------------------------------------------------------- refresh na abertura

_INVALIDATE = (
    "yts:trending:%", "yts:latest:%", "yts:top:%",
    "pirate:home:%", "pirate:home_raw:%", "pirate:categories",
)


def _invalidate(patterns):
    try:
        con = sqlite3.connect(_db_path(), timeout=10)
        try:
            for p in patterns:
                con.execute("DELETE FROM catalog_cache WHERE cache_key LIKE ?",
                            (p,))
            con.commit()
        finally:
            con.close()
    except Exception as e:
        log.warning("updates: invalidate (%s)", e)


def _refresh():
    time.sleep(2.0)  # deixa o app renderizar do cache primeiro
    _STATUS["running"] = True
    _STATUS["started_at"] = time.time()
    try:
        _STATUS["phase"] = "home"
        _invalidate(_INVALIDATE)
        import catalog
        catalog.home(18)          # reaquece YTS (trending/latest/top) + pirate
        _STATUS["phase"] = "categorias"
        list_categories()
        _STATUS["phase"] = "favoritos"
        for mv in favorites_list():
            link = mv.get("pirate_link") or ""
            if link:
                _invalidate(("pirate:detail:" + link,))
                try:
                    pirate.enrich(mv)
                except Exception as e:
                    log.warning("updates: enrich favorito (%s)", e)
        _STATUS["done"] = True
        _STATUS["error"] = ""
    except Exception as e:
        _STATUS["error"] = str(e)
        log.warning("updates: refresh falhou (%s)", e)
    finally:
        _STATUS["running"] = False
        _STATUS["phase"] = ""
        _STATUS["finished_at"] = time.time()


# ------------------------------------------------- update do app (GitHub)

def _vtuple(v):
    parts = []
    for p in str(v or "").lstrip("v").split("."):
        num = ""
        for ch in p:
            if ch.isdigit():
                num += ch
            else:
                break
        parts.append(int(num) if num else 0)
    return tuple(parts)


def _check_app_update():
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/%s/releases/latest" % UPDATE_REPO,
            headers={"User-Agent": "zNoXzStream-Updater",
                     "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        tag = str(data.get("tag_name") or "").lstrip("v")
        url = ""
        for a in data.get("assets") or []:
            if str(a.get("name") or "").lower().endswith("setup.exe"):
                url = a.get("browser_download_url") or ""
                _APP_UPDATE["asset"] = a.get("name") or ""
                break
        _APP_UPDATE.update({"checked_at": time.time(), "latest": tag, "url": url})
        log.info("updates: versao app atual=%s latest=%s", APP_VERSION, tag)
    except Exception as e:
        log.warning("updates: check de versao falhou: %s", e)


def _app_update_loop():
    time.sleep(20)
    while True:
        _check_app_update()
        time.sleep(6 * 3600)


def _app_update_view():
    latest = _APP_UPDATE.get("latest") or ""
    newer = bool(latest) and _vtuple(latest) > _vtuple(APP_VERSION)
    return {
        "available": newer,
        "version": latest,
        "current": APP_VERSION,
        "url": _APP_UPDATE.get("url") or "",
        "checked_at": _APP_UPDATE.get("checked_at") or 0,
    }


def _download_app_thread(url):
    path = os.path.join(os.environ.get("TEMP", ""), "zNoXzStream-Setup-novo.exe")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "zNoXzStream-Updater"})
        with urllib.request.urlopen(req, timeout=60) as r:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(path, "wb") as f:
                while True:
                    chunk = r.read(262144)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        _APP_DOWNLOAD["progress"] = int(done * 100 / total)
        _APP_DOWNLOAD.update({"state": "done", "progress": 100, "path": path})
        log.info("updates: instalador baixado em %s", path)
    except Exception as e:
        _APP_DOWNLOAD.update({"state": "error", "error": str(e)})
        log.warning("updates: download do instalador falhou: %s", e)


# --------------------------------------------------------------- integracao

def install(server):
    app = getattr(server, "app", None)
    if app is None:
        return
    from flask import request, jsonify

    @app.route("/api/updates/status")
    def updates_status():
        return jsonify(ok=True, app_version=APP_VERSION,
                       app_update=_app_update_view(),
                       app_download=dict(_APP_DOWNLOAD), **_STATUS)

    @app.route("/api/updates/download-app", methods=["POST"])
    def updates_download_app():
        if _APP_DOWNLOAD.get("state") == "downloading":
            return jsonify(ok=True, state="downloading")
        url = _APP_UPDATE.get("url") or ""
        if not url:
            _check_app_update()
            url = _APP_UPDATE.get("url") or ""
        if not url:
            return jsonify(ok=False, error="instalador não localizado na release"), 503
        _APP_DOWNLOAD.update({"state": "downloading", "progress": 0, "path": "", "error": ""})
        threading.Thread(target=_download_app_thread, args=(url,),
                         name="app-update-download", daemon=True).start()
        return jsonify(ok=True, state="downloading")

    @app.route("/api/updates/install-app", methods=["POST"])
    def updates_install_app():
        path = _APP_DOWNLOAD.get("path") or ""
        if _APP_DOWNLOAD.get("state") != "done" or not os.path.isfile(path):
            return jsonify(ok=False, error="instalador ainda não baixado"), 409
        try:
            os.startfile(path)
            return jsonify(ok=True)
        except Exception as e:
            return jsonify(ok=False, error=str(e)), 500

    @app.route("/api/favorites", methods=["GET", "POST", "DELETE"])
    def favorites_view():
        if request.method == "GET":
            return jsonify(ok=True, favorites=favorites_list())
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            try:
                mid = favorites_add(data.get("movie") or {})
            except ValueError as e:
                return jsonify(ok=False, error=str(e)), 400
            return jsonify(ok=True, id=mid)
        mid = request.args.get("id") or ""
        if not mid:
            body = request.get_json(silent=True) or {}
            mid = body.get("id") or ""
        if not mid:
            return jsonify(ok=False, error="id obrigatório"), 400
        favorites_remove(mid)
        return jsonify(ok=True)

    @app.route("/api/catalog/categories")
    def categories_view():
        try:
            return jsonify(ok=True, categories=list_categories())
        except Exception as e:
            return jsonify(ok=False,
                           error="Categorias indisponíveis: %s" % e), 502

    @app.route("/api/catalog/category")
    def category_view():
        cat = (request.args.get("cat") or "").strip()
        if not cat:
            return jsonify(ok=False, error="cat obrigatória"), 400
        try:
            page = int(request.args.get("page") or 1)
        except (TypeError, ValueError):
            page = 1
        try:
            movies = category_posts(cat, page)
            return jsonify(ok=True, movies=movies, page=page)
        except Exception as e:
            return jsonify(ok=False,
                           error="Categoria indisponível: %s" % e), 502

    threading.Thread(target=_app_update_loop, name="app-update-check", daemon=True).start()
    threading.Thread(target=_refresh, name="cat-refresh", daemon=True).start()
