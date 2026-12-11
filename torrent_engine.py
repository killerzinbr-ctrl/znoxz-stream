"""Motor de torrents (libtorrent) — base do streaming de filmes estilo PopCornTime.

Sessão libtorrent compartilhada, adição de torrents por magnet link ou arquivo
.torrent, metadados, progresso, seleção do arquivo alvo para streaming (download
sequencial, ignorando os demais), pause/resume, cancelamento/remoção, persistência
em SQLite e helpers de leitura de pieces para o servidor de streaming (F2).

Prioridades de arquivo seguem o ``priority_t`` do libtorrent (0=dont_download,
1=low, 2=middle/normal, 3=high, 4=top). O enum não é exportado no binding 2.x,
mas ``torrent_handle.file_priority(idx, int)`` aceita os ints diretamente.

Uso típico:
    import torrent_engine as te
    te.init_db()
    te.start_background()
    te.restore_all()
    te.add_torrent("magnet:?xt=urn:btih:...")   # ou caminho de um .torrent
    te.get_info(info_hash)                      # progresso + lista de arquivos
    te.select_file(info_hash, 0)               # marca o arquivo p/ streaming
"""
import os
import sqlite3
import threading

import libtorrent as lt

import config
from utils import log

DB_PATH = config.DB_PATH

PRIO_DONT_DOWNLOAD = 0
PRIO_LOW = 1
PRIO_NORMAL = 2
PRIO_HIGH = 3
PRIO_TOP = 4

VIDEO_EXTS = {
    ".mp4", ".mkv", ".avi", ".webm", ".mov", ".m4v", ".ts", ".m2ts",
    ".mpg", ".mpeg", ".wmv", ".flv", ".ogv", ".vob", ".strm", ".rm", ".rmvb",
}

_session = None
_session_lock = threading.Lock()
_handles = {}
_handles_lock = threading.Lock()
_selection_applied = set()
_bg_thread = None
_bg_stop = threading.Event()


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    """Cria a tabela ``torrents`` (idempotente)."""
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS torrents (
            info_hash     TEXT PRIMARY KEY,
            name          TEXT,
            magnet        TEXT,
            torrent_path  TEXT,
            save_path     TEXT,
            selected_file INTEGER DEFAULT -1,
            added_at      TEXT DEFAULT (datetime('now','localtime'))
        )""")
        c.commit()


def _db_upsert(ihex, name, magnet, torrent_path, save_path, selected_file):
    with _conn() as c:
        c.execute(
            "INSERT INTO torrents (info_hash, name, magnet, torrent_path, save_path, selected_file) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(info_hash) DO UPDATE SET "
            "name=excluded.name, magnet=excluded.magnet, torrent_path=excluded.torrent_path, "
            "save_path=excluded.save_path, selected_file=excluded.selected_file",
            (ihex, name, magnet, torrent_path, save_path, selected_file))
        c.commit()


def _db_set_selected(ihex, file_idx):
    with _conn() as c:
        c.execute("UPDATE torrents SET selected_file=? WHERE info_hash=?", (file_idx, ihex))
        c.commit()


def _db_set_name(ihex, name):
    with _conn() as c:
        c.execute("UPDATE torrents SET name=? WHERE info_hash=?", (name, ihex))
        c.commit()


def _db_delete(ihex):
    with _conn() as c:
        c.execute("DELETE FROM torrents WHERE info_hash=?", (ihex,))
        c.commit()


def _db_rows():
    with _conn() as c:
        return c.execute("SELECT * FROM torrents ORDER BY added_at DESC").fetchall()


def _db_get_selected(ihex):
    with _conn() as c:
        r = c.execute("SELECT selected_file FROM torrents WHERE info_hash=?", (ihex,)).fetchone()
        return r["selected_file"] if r else None


def _get_session():
    global _session
    with _session_lock:
        if _session is None:
            sp = lt.session_params()
            sp.settings = {
                "user_agent": "zNoXzStream/1.0",
                "enable_dht": True,
                "enable_lsd": True,
                "enable_upnp": False,
                "enable_natpmp": False,
                "listen_interfaces": "0.0.0.0:6881",
                "active_downloads": -1,
                "active_seeds": -1,
                "announce_to_all_trackers": True,
                "announce_to_all_tiers": True,
                "auto_manage_prefer_seeds": True,
            }
            _session = lt.session(sp)
            for router in ("router.bittorrent.com", "dht.transmissionbt.com",
                           "router.utorrent.com", "dht.libtorrent.org"):
                try:
                    _session.add_dht_router(router, 6881)
                except Exception:
                    pass
            try:
                _session.start_dht()
            except Exception:
                pass
            log.info("torrent_engine: sessão libtorrent criada (DHT ativo)")
        return _session


def _hex_info_hash(handle):
    try:
        return handle.info_hash().to_bytes().hex()
    except Exception:
        try:
            return bytes(handle.info_hash()).hex()
        except Exception:
            return str(handle.info_hash())


def _get_handle(ihex):
    with _handles_lock:
        return _handles.get(ihex)


def _file_rel_path(fe):
    p = getattr(fe, "path", "")
    if isinstance(p, (list, tuple)):
        return os.path.join(*[str(x) for x in p]) if p else ""
    return str(p)


def _file_size(fe):
    try:
        return int(getattr(fe, "size", 0) or 0)
    except (TypeError, ValueError):
        return 0


def _file_list(ti):
    """[{index, path, size, is_video}] a partir do torrent_info."""
    out = []
    try:
        files = ti.files()
    except Exception:
        return out
    try:
        for i, fe in enumerate(files):
            rel = _file_rel_path(fe)
            ext = os.path.splitext(rel)[1].lower()
            out.append({"index": i, "path": rel, "size": _file_size(fe),
                        "is_video": ext in VIDEO_EXTS})
    except Exception:
        pass
    return out


def _main_video_index(ti, n):
    """Índice do maior arquivo de vídeo (alvo padrão de streaming)."""
    best_i, best_size = None, -1
    try:
        files = ti.files()
    except Exception:
        return None
    try:
        for i, fe in enumerate(files):
            ext = os.path.splitext(_file_rel_path(fe))[1].lower()
            if ext in VIDEO_EXTS:
                sz = _file_size(fe)
                if sz > best_size:
                    best_size, best_i = sz, i
    except Exception:
        return None
    return best_i


def _drain_alerts():
    """Consome a fila de alerts da sessão (evita crescimento) e loga erros."""
    try:
        for a in _get_session().pop_alerts():
            tn = type(a).__name__.lower()
            if "error" in tn or "fail" in tn:
                try:
                    msg = a.message()
                except Exception:
                    msg = str(a)
                log.warning("torrent_engine: %s: %s" % (type(a).__name__, msg))
    except Exception:
        pass


def add_torrent(source, save_dir=None, selected_file=None):
    """Adiciona torrent por magnet link ou caminho de arquivo .torrent.

    Retorna ``{info_hash, name, save_path, selected_file}``. Lança ``ValueError``
    para fonte inválida ou falha ao adicionar.
    """
    source = (source or "").strip()
    if not source:
        raise ValueError("Fonte vazia (informe um magnet link ou um arquivo .torrent).")

    if save_dir is None:
        save_dir = config.get("torrent_dir") or os.path.join(config.BASE_DIR, "downloads", "torrents")
    try:
        os.makedirs(save_dir, exist_ok=True)
    except OSError as e:
        raise ValueError("Não foi possível criar a pasta de destino: %s" % e)

    session = _get_session()
    ap = None
    magnet_uri = None
    torrent_path = None

    low = source.lower()
    if low.startswith("magnet:"):
        ap = lt.add_torrent_params()
        ap.url = source
        magnet_uri = source
    elif low.endswith(".torrent"):
        if not os.path.isfile(source):
            raise ValueError("Arquivo .torrent não encontrado: %s" % source)
        try:
            ap = lt.load_torrent_file(source)
        except Exception as e:
            raise ValueError("Arquivo .torrent inválido: %s" % e)
        torrent_path = source
    else:
        raise ValueError("Fonte não reconhecida. Use um magnet link (magnet:?) ou um arquivo .torrent.")

    ap.save_path = save_dir
    try:
        handle = session.add_torrent(ap)
    except Exception as e:
        raise ValueError("Falha ao adicionar torrent: %s" % e)

    ihex = _hex_info_hash(handle)
    with _handles_lock:
        _handles[ihex] = handle

    name = handle.name() or ""
    if not name and torrent_path:
        name = os.path.splitext(os.path.basename(torrent_path))[0]
    if not name:
        name = "torrent-%s" % ihex[:12]

    sel = selected_file if isinstance(selected_file, int) and selected_file >= 0 else -1
    _db_upsert(ihex, name, magnet_uri, torrent_path, save_dir, sel)
    log.info("torrent_engine: adicionado %s (%s)" % (name, ihex[:12]))
    return {"info_hash": ihex, "name": name, "save_path": save_dir, "selected_file": sel}


def get_info(ihex):
    """Estado atual: progresso, taxas, peers/seeds, metadados e lista de arquivos."""
    handle = _get_handle(ihex)
    if handle is None:
        return None
    try:
        st = handle.status()
    except Exception:
        return None

    info = {
        "info_hash": ihex,
        "name": "",
        "progress": 0.0,
        "state": "",
        "download_rate": 0,
        "upload_rate": 0,
        "num_peers": 0,
        "num_seeds": 0,
        "total_wanted": 0,
        "total_done": 0,
        "save_path": "",
        "has_metadata": False,
        "paused": False,
        "is_seeding": False,
        "error": "",
        "files": [],
        "num_files": 0,
        "total_size": 0,
        "piece_length": 0,
        "num_pieces": 0,
    }
    try:
        info["name"] = handle.name() or ""
    except Exception:
        pass
    try:
        info["progress"] = float(getattr(st, "progress", 0.0) or 0.0) * 100.0
        info["state"] = str(getattr(st, "state", ""))
        info["download_rate"] = int(getattr(st, "download_rate", 0) or 0)
        info["upload_rate"] = int(getattr(st, "upload_rate", 0) or 0)
        info["num_peers"] = int(getattr(st, "num_peers", 0) or 0)
        info["num_seeds"] = int(getattr(st, "num_seeds", 0) or 0)
        info["total_wanted"] = int(getattr(st, "total_wanted", 0) or 0)
        info["total_done"] = int(getattr(st, "total_done", 0) or 0)
        info["save_path"] = getattr(st, "save_path", "") or ""
        info["has_metadata"] = bool(getattr(st, "has_metadata", False))
        info["error"] = str(getattr(st, "error", "") or "")
    except Exception:
        pass
    try:
        info["paused"] = bool(handle.is_paused())
        info["is_seeding"] = bool(handle.is_seed())
    except Exception:
        pass

    try:
        ti = handle.get_torrent_info()
        if ti is not None and ti.is_valid():
            files = _file_list(ti)
            info["files"] = files
            info["num_files"] = len(files)
            try:
                info["total_size"] = int(ti.total_size())
            except Exception:
                pass
            try:
                info["piece_length"] = int(ti.piece_length())
            except Exception:
                pass
            try:
                info["num_pieces"] = int(ti.num_pieces())
            except Exception:
                pass
            if not info["name"]:
                try:
                    info["name"] = ti.name() or ""
                except Exception:
                    pass
    except Exception:
        pass
    return info


def list_torrents():
    """Todos os torrents do banco; ativos trazem estado ao vivo, inativos um resumo."""
    init_db()
    out = []
    for r in _db_rows():
        ihex = r["info_hash"]
        info = get_info(ihex)
        if info is None:
            info = {
                "info_hash": ihex,
                "name": r["name"] or "",
                "progress": 0.0,
                "state": "inactive",
                "download_rate": 0,
                "upload_rate": 0,
                "num_peers": 0,
                "num_seeds": 0,
                "total_wanted": 0,
                "total_done": 0,
                "save_path": r["save_path"] or "",
                "has_metadata": False,
                "paused": True,
                "is_seeding": False,
                "error": "",
                "files": [],
                "num_files": 0,
                "total_size": 0,
                "piece_length": 0,
                "num_pieces": 0,
            }
        out.append(info)
    return out


def select_file(ihex, file_idx):
    """Marca o arquivo alvo para streaming: baixa só ele, em sequência.

    Prioridade HIGH no alvo e DONT_DOWNLOAD nos demais; ativa download sequencial.
    Persiste a seleção no banco.
    """
    handle = _get_handle(ihex)
    if handle is None:
        raise ValueError("Torrent não encontrado: %s" % ihex[:12])
    ti = handle.get_torrent_info()
    if ti is None or not ti.is_valid():
        raise ValueError("Metadados ainda não disponíveis para este torrent.")
    n = ti.num_files()
    if not isinstance(file_idx, int) or file_idx < 0 or file_idx >= n:
        raise ValueError("Índice de arquivo inválido (0..%d)." % (n - 1))

    skipped = 0
    try:
        for i in range(n):
            if i == file_idx:
                handle.file_priority(i, PRIO_HIGH)
            else:
                handle.file_priority(i, PRIO_DONT_DOWNLOAD)
                skipped += 1
    except Exception as e:
        log.warning("torrent_engine: falha ao definir prioridades em %s: %s" % (ihex[:12], e))
    try:
        handle.set_sequential_download(True)
    except Exception:
        pass
    _db_set_selected(ihex, file_idx)
    _selection_applied.add(ihex)
    log.info("torrent_engine: %s -> arquivo %d selecionado (%d ignorados)" % (ihex[:12], file_idx, skipped))
    return True


def select_main_file(ihex):
    """Atalho: seleciona o maior arquivo de vídeo do torrent."""
    handle = _get_handle(ihex)
    if handle is None:
        raise ValueError("Torrent não encontrado.")
    ti = handle.get_torrent_info()
    if ti is None or not ti.is_valid():
        raise ValueError("Metadados indisponíveis.")
    idx = _main_video_index(ti, ti.num_files())
    if idx is None:
        raise ValueError("Nenhum arquivo de vídeo encontrado neste torrent.")
    return select_file(ihex, idx)


def pause(ihex):
    h = _get_handle(ihex)
    if h is None:
        raise ValueError("Torrent não encontrado.")
    h.pause()
    return True


def resume(ihex):
    h = _get_handle(ihex)
    if h is None:
        raise ValueError("Torrent não encontrado.")
    h.resume()
    return True


def cancel(ihex):
    """Remove da sessão mantendo arquivos no disco e a linha no banco (retomável)."""
    h = _get_handle(ihex)
    if h is None:
        return False
    try:
        _get_session().remove_torrent(h)
    except Exception as e:
        log.warning("torrent_engine: erro ao cancelar %s: %s" % (ihex[:12], e))
    with _handles_lock:
        _handles.pop(ihex, None)
    _selection_applied.discard(ihex)
    return True


def remove(ihex):
    """Remove da sessão e do banco. Os arquivos no disco são mantidos."""
    cancel(ihex)
    _db_delete(ihex)
    return True


def restore_all():
    """Re-adiciona os torrents salvos no banco (chamado no startup do app)."""
    init_db()
    restored = 0
    for r in _db_rows():
        ihex = r["info_hash"]
        if ihex in _handles:
            continue
        src = r["magnet"] or r["torrent_path"]
        if not src:
            continue
        try:
            add_torrent(src, save_dir=r["save_path"], selected_file=r["selected_file"])
            restored += 1
        except Exception as e:
            log.warning("torrent_engine: falha ao restaurar %s: %s" % (ihex[:12], e))
    if restored:
        log.info("torrent_engine: %d torrent(s) restaurados" % restored)
    return restored


def get_file_path(ihex, file_idx):
    """Caminho absoluto do arquivo no disco (VLC / streaming)."""
    handle = _get_handle(ihex)
    if handle is None:
        raise ValueError("Torrent não encontrado.")
    ti = handle.get_torrent_info()
    if ti is None or not ti.is_valid():
        raise ValueError("Metadados indisponíveis.")
    if not isinstance(file_idx, int) or file_idx < 0 or file_idx >= ti.num_files():
        raise ValueError("Índice de arquivo inválido.")
    try:
        fe = ti.file_at(file_idx)
    except Exception:
        fe = ti.files()[file_idx]
    rel = _file_rel_path(fe)
    save = handle.save_path() or ""
    candidates = []
    if rel:
        candidates.append(os.path.join(save, rel))
        tname = ti.name()
        if tname and not rel.lower().startswith(tname.lower()):
            candidates.append(os.path.join(save, tname, rel))
    for c in candidates:
        if os.path.isfile(c):
            return c
    return candidates[0] if candidates else os.path.join(save, rel)


def get_torrent_meta(ihex):
    """Metadados para o streaming: piece_length, num_pieces, arquivos c/ offsets."""
    handle = _get_handle(ihex)
    if handle is None:
        return None
    ti = handle.get_torrent_info()
    if ti is None or not ti.is_valid():
        return None
    files = _file_list(ti)
    offset = 0
    for f in files:
        f["offset"] = offset
        offset += f["size"]
    return {
        "info_hash": ihex,
        "name": ti.name(),
        "total_size": int(ti.total_size()),
        "piece_length": int(ti.piece_length()),
        "num_pieces": int(ti.num_pieces()),
        "files": files,
    }


def have_piece(ihex, piece_idx):
    h = _get_handle(ihex)
    if h is None:
        return False
    try:
        return bool(h.have_piece(piece_idx))
    except Exception:
        return False


def _bg_loop():
    while not _bg_stop.is_set():
        _drain_alerts()
        try:
            with _handles_lock:
                items = list(_handles.items())
            for ihex, handle in items:
                try:
                    ti = handle.get_torrent_info()
                    if ti is None or not ti.is_valid() or ti.num_files() == 0:
                        continue
                    n = ti.num_files()
                    row = _db_get_selected(ihex)
                    if row is None or row < 0:
                        row = _main_video_index(ti, n)
                        if row is None:
                            continue
                        _db_set_selected(ihex, row)
                    if row >= n or ihex in _selection_applied:
                        continue
                    for i in range(n):
                        handle.file_priority(i, PRIO_HIGH if i == row else PRIO_DONT_DOWNLOAD)
                    handle.set_sequential_download(True)
                    _selection_applied.add(ihex)
                    log.info("torrent_engine: seleção aplicada em %s (arquivo %d)" % (ihex[:12], row))
                except Exception:
                    pass
        except Exception:
            pass
        _bg_stop.wait(3.0)


def start_background():
    """Inicia a thread de background (auto-seleção + drain de alerts)."""
    global _bg_thread
    if _bg_thread is not None and _bg_thread.is_alive():
        return
    _bg_stop.clear()
    _bg_thread = threading.Thread(target=_bg_loop, name="torrent-engine-bg", daemon=True)
    _bg_thread.start()


def stop_background():
    _bg_stop.set()