"""Configurações persistentes em SQLite + acesso ao banco (zNoXz Stream)."""
import json
import os
import sqlite3
import sys
import threading

APP_NAME = "zNoXz Stream"
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "zNoXz Stream")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "znoxz.db")
os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

DEFAULTS = {
    # streaming de torrents
    "torrent_dir": os.path.join(BASE_DIR, "downloads", "torrents"),
    "vlc_path": "",
    "theme": "dark",
    # catálogo (YTS e afins)
    "catalog_ttl": 3600,  # segundos; cache de resultados de busca
}

_lock = threading.Lock()
_initialized = False


def _conn():
    return sqlite3.connect(DB_PATH, timeout=10)


def init_db():
    global _initialized
    with _lock:
        if _initialized:
            return
        with _conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS catalog_cache (
                cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL,
                created_at REAL NOT NULL)""")
        _initialized = True


def get_all():
    init_db()
    with _lock, _conn() as c:
        rows = dict(c.execute("SELECT key, value FROM settings").fetchall())
    out = dict(DEFAULTS)
    for k, v in rows.items():
        if k in out:
            try:
                out[k] = json.loads(v)
            except (ValueError, TypeError):
                out[k] = v
    try:
        os.makedirs(out["torrent_dir"], exist_ok=True)
    except OSError:
        pass
    return out


def get(key, default=None):
    return get_all().get(key, default if default is not None else DEFAULTS.get(key))


def set_many(data):
    init_db()
    allowed = {k: v for k, v in data.items() if k in DEFAULTS}
    with _lock, _conn() as c:
        for k, v in allowed.items():
            c.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (k, json.dumps(v, ensure_ascii=False)))
    return get_all()


def cache_get(key, ttl):
    """Retorna payload de cache se ainda válido, senão None."""
    import time
    init_db()
    with _lock, _conn() as c:
        row = c.execute("SELECT payload, created_at FROM catalog_cache "
                        "WHERE cache_key = ?", (key,)).fetchone()
    if not row:
        return None
    if time.time() - row[1] > ttl:
        return None
    try:
        return json.loads(row[0])
    except (ValueError, TypeError):
        return None


def cache_set(key, payload):
    import time
    init_db()
    with _lock, _conn() as c:
        c.execute("INSERT INTO catalog_cache (cache_key, payload, created_at) "
                  "VALUES (?, ?, ?) ON CONFLICT(cache_key) DO UPDATE SET "
                  "payload=excluded.payload, created_at=excluded.created_at",
                  (key, json.dumps(payload, ensure_ascii=False), time.time()))


_vlc_cache = {"cfg": "__unset__", "path": None, "ts": 0.0}
_VLC_TTL = 300


def find_vlc():
    """Detecta o VLC: config > PATH > locais comuns.

    Usado pelo botao 'Play no VLC' e para abrir streams HTTP locais.
    """
    import shutil
    import time
    cfg = get("vlc_path")
    now = time.time()
    if (_vlc_cache["cfg"] == cfg
            and now - _vlc_cache["ts"] < _VLC_TTL):
        return _vlc_cache["path"]
    candidates = []
    if cfg:
        candidates.append(cfg)
    which = shutil.which("vlc")
    if which:
        candidates.append(which)
    pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    candidates += [
        os.path.join(pf, "VideoLAN", "VLC", "vlc.exe"),
        os.path.join(pf86, "VideoLAN", "VLC", "vlc.exe"),
        os.path.join(local, "Programs", "VideoLAN", "VLC", "vlc.exe"),
    ]
    result = None
    for path in candidates:
        if path and os.path.isfile(path):
            result = path
            break
    _vlc_cache.update(cfg=cfg, path=result, ts=now)
    return result