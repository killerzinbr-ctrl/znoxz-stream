"""zNoXz Stream — servidor Flask: catálogo de filmes + torrents + streaming."""
import mimetypes
import os
import sys
import time

from flask import Flask, Response, jsonify, render_template, request

import catalog
import config
from utils import log, sanitize_filename

try:
    import torrent_engine
    TORRENTS_OK = True
except Exception:  # libtorrent ausente: app segue sem torrents
    torrent_engine = None
    TORRENTS_OK = False

if getattr(sys, "frozen", False):
    _ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
else:
    _ROOT = os.path.dirname(os.path.abspath(__file__))

APP_PORT = 8765
app = Flask(__name__,
            template_folder=os.path.join(_ROOT, "templates"),
            static_folder=os.path.join(_ROOT, "static"))
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # upload de .torrent


# ---------------------------------------------------------------- páginas
@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------- API: diagnóstico
@app.route("/api/diagnostics")
def diagnostics():
    import sys
    out = {"app": "zNoXz Stream", "version": "1.0.0",
           "python": sys.version.split()[0],
           "torrents": TORRENTS_OK,
           "vlc": config.find_vlc() or "",
           "torrent_dir": config.get("torrent_dir"),
           "connectivity": False, "catalog": False}
    try:
        import requests
        r = requests.head("https://www.google.com", timeout=8)
        out["connectivity"] = r.status_code < 500
    except Exception:
        pass
    try:
        catalog.trending(limit=1)
        out["catalog"] = True
    except Exception:
        pass
    return jsonify({"ok": True, "diagnostics": out})


# ---------------------------------------------------------------- API: config
@app.route("/api/settings", methods=["GET"])
def settings_get():
    return jsonify({"ok": True, "settings": config.get_all()})


@app.route("/api/settings", methods=["POST"])
def settings_set():
    data = request.get_json(silent=True) or {}
    cfg = config.set_many(data)
    return jsonify({"ok": True, "settings": cfg})


# ---------------------------------------------------------------- API: catálogo
@app.route("/api/catalog/home")
def catalog_home():
    limit = request.args.get("limit", 18, type=int)
    try:
        return jsonify({"ok": True, "rows": catalog.home(limit)})
    except Exception as e:  # noqa: BLE001
        log.warning("catalog home falhou: %s", e)
        return jsonify({"ok": False, "error": "Catálogo indisponível no momento."}), 502


@app.route("/api/catalog/search")
def catalog_search():
    q = request.args.get("q", "")
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    genre = request.args.get("genre") or None
    try:
        res = catalog.search(q, page=page, limit=limit, genre=genre)
        return jsonify({"ok": True, "result": res})
    except Exception as e:  # noqa: BLE001
        log.warning("catalog search falhou: %s", e)
        return jsonify({"ok": False, "error": "Busca indisponível: %s" % e}), 502


# ---------------------------------------------------------------- API: torrents
def _torrents_unavailable():
    return jsonify({"ok": False,
                    "error": "Suporte a torrents indisponível (libtorrent não instalado)."}), 503


def _mime_for(path):
    mt, _ = mimetypes.guess_type(path)
    return mt or "application/octet-stream"


def _wait_piece(ihex, piece_idx, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if torrent_engine.have_piece(ihex, piece_idx):
            return True
        time.sleep(0.5)
    return torrent_engine.have_piece(ihex, piece_idx)


def _wait_pieces(ihex, first, last, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if all(torrent_engine.have_piece(ihex, p) for p in range(first, last + 1)):
            return True
        time.sleep(0.5)
    return all(torrent_engine.have_piece(ihex, p) for p in range(first, last + 1))


def _parse_range(header, fsize):
    """Retorna (start, end, partial, has_end); None se Range inválido."""
    if fsize <= 0:
        return 0, -1, False, False
    if not header or not header.startswith("bytes="):
        return 0, fsize - 1, False, False
    spec = header[len("bytes="):].strip()
    if "-" not in spec:
        return None
    a, _, b = spec.partition("-")
    a, b = a.strip(), b.strip()
    try:
        if not a:
            if not b:
                return None
            n = int(b)
            if n <= 0:
                return None
            return max(0, fsize - n), fsize - 1, True, True
        start = int(a)
        end = int(b) if b else fsize - 1
    except ValueError:
        return None
    end = min(end, fsize - 1)
    if start > end:
        return None
    return start, end, True, bool(b)


@app.route("/api/torrents")
def torrents_list():
    if not TORRENTS_OK:
        return _torrents_unavailable()
    try:
        return jsonify({"ok": True, "torrents": torrent_engine.list_torrents()})
    except Exception:
        log.exception("Erro ao listar torrents")
        return jsonify({"ok": False, "error": "Erro interno."}), 500


@app.route("/api/torrents/add", methods=["POST"])
def torrents_add():
    if not TORRENTS_OK:
        return _torrents_unavailable()
    source = ""
    uploaded = None
    f = request.files.get("file")
    if f and f.filename:
        if not f.filename.lower().endswith(".torrent"):
            return jsonify({"ok": False, "error": "Envie um arquivo .torrent."}), 400
        tdir = config.get("torrent_dir") or os.path.join(config.BASE_DIR, "downloads", "torrents")
        os.makedirs(tdir, exist_ok=True)
        base = sanitize_filename(os.path.splitext(os.path.basename(f.filename))[0]).strip() or "torrent"
        dest = os.path.join(tdir, base + ".torrent")
        f.save(dest)
        source = dest
        uploaded = dest
    if not source:
        source = ((request.get_json(silent=True) or {}).get("source") or "").strip()
    if not source:
        return jsonify({"ok": False, "error": "Informe um magnet link ou um arquivo .torrent."}), 400
    try:
        info = torrent_engine.add_torrent(source)
        log.info("Torrent adicionado: %s", info.get("info_hash", "")[:12])
        return jsonify({"ok": True, "torrent": info})
    except ValueError as e:
        if uploaded and os.path.isfile(uploaded):
            try:
                os.remove(uploaded)
            except OSError:
                pass
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception:
        log.exception("Erro ao adicionar torrent")
        return jsonify({"ok": False, "error": "Erro ao adicionar torrent."}), 500


@app.route("/api/torrents/<ihex>")
def torrents_get(ihex):
    if not TORRENTS_OK:
        return _torrents_unavailable()
    try:
        info = torrent_engine.get_info(ihex)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 404
    except Exception:
        log.exception("Erro ao obter torrent")
        return jsonify({"ok": False, "error": "Erro interno."}), 500
    if info is None:
        return jsonify({"ok": False, "error": "Torrent não encontrado."}), 404
    return jsonify({"ok": True, "torrent": info})


@app.route("/api/torrents/<ihex>/select", methods=["POST"])
def torrents_select(ihex):
    if not TORRENTS_OK:
        return _torrents_unavailable()
    data = request.get_json(silent=True) or {}
    try:
        file_idx = int(data.get("file_idx"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "file_idx inválido."}), 400
    try:
        torrent_engine.select_file(ihex, file_idx)
        return jsonify({"ok": True})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception:
        log.exception("Erro ao selecionar arquivo do torrent")
        return jsonify({"ok": False, "error": "Erro interno."}), 500


@app.route("/api/torrents/<ihex>/<action>", methods=["POST"])
def torrents_action(ihex, action):
    if not TORRENTS_OK:
        return _torrents_unavailable()
    actions = {"pause": torrent_engine.pause, "resume": torrent_engine.resume,
               "remove": torrent_engine.remove}
    fn = actions.get(action)
    if not fn:
        return jsonify({"ok": False, "error": "Ação inválida."}), 400
    try:
        fn(ihex)
        return jsonify({"ok": True})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 404
    except Exception:
        log.exception("Erro na ação '%s' em torrent", action)
        return jsonify({"ok": False, "error": "Erro interno."}), 500


# ---------------------------------------------------------------- streaming
@app.route("/stream/<ihex>/<int:file_idx>")
def stream_file(ihex, file_idx):
    if not TORRENTS_OK:
        return _torrents_unavailable()
    meta = torrent_engine.get_torrent_meta(ihex)
    if meta is None or file_idx < 0 or file_idx >= len(meta["files"]):
        return jsonify({"ok": False, "error": "Torrent indisponível ou sem metadados."}), 404
    f = meta["files"][file_idx]
    fsize = int(f["size"])
    foff = int(f["offset"])
    pl = int(meta["piece_length"]) or 262144
    try:
        fpath = torrent_engine.get_file_path(ihex, file_idx)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 404
    if not os.path.isfile(fpath):
        return jsonify({"ok": False, "error": "Arquivo ainda não baixado."}), 404
    mime = _mime_for(fpath)
    rng = _parse_range(request.headers.get("Range"), fsize)
    if rng is None:
        resp = jsonify({"ok": False, "error": "Faixa inválida."})
        resp.status_code = 416
        resp.headers["Content-Range"] = "bytes */%d" % fsize
        return resp
    start, end, partial, has_end = rng
    if start >= fsize:
        start = fsize - 1
    served_end = end if has_end else fsize - 1
    served_end = min(served_end, start + 128 * 1024 * 1024 - 1)

    if has_end:
        first = (foff + start) // pl
        last = (foff + served_end) // pl
        if not _wait_pieces(ihex, first, last, timeout=30.0):
            return jsonify({"ok": False,
                            "error": "Partes ainda não baixadas; tente em instantes."}), 503
        with open(fpath, "rb") as fh:
            fh.seek(start)
            data = fh.read(served_end - start + 1)
        resp = Response(data, status=206, mimetype=mime)
        resp.headers["Accept-Ranges"] = "bytes"
        resp.headers["Content-Length"] = str(len(data))
        resp.headers["Content-Range"] = "bytes %d-%d/%d" % (start, served_end, fsize)
        return resp

    def gen():
        pos = start
        with open(fpath, "rb") as fh:
            while pos <= served_end:
                piece = (foff + pos) // pl
                if not _wait_piece(ihex, piece, timeout=30.0):
                    break
                piece_file_end = min(fsize - 1, (piece + 1) * pl - 1 - foff)
                chunk_end = min(served_end, piece_file_end)
                fh.seek(pos)
                chunk = fh.read(chunk_end - pos + 1)
                if not chunk:
                    break
                yield chunk
                pos = chunk_end + 1

    resp = Response(gen(), status=206 if partial else 200, mimetype=mime)
    resp.headers["Accept-Ranges"] = "bytes"
    if partial:
        resp.headers["Content-Range"] = "bytes %d-%d/%d" % (start, served_end, fsize)
    return resp


# ---------------------------------------------------------------- VLC
@app.route("/api/vlc/play", methods=["POST"])
def vlc_play():
    import subprocess
    vlc = config.find_vlc()
    if not vlc:
        return jsonify({"ok": False, "error": "VLC não encontrado. Instale o VLC."}), 404
    data = request.get_json(silent=True) or {}
    if not TORRENTS_OK:
        return _torrents_unavailable()
    ihex = (data.get("info_hash") or "").strip()
    if not ihex:
        return jsonify({"ok": False, "error": "Informe o torrent."}), 400
    try:
        file_idx = int(data.get("file_idx", -1))
        if file_idx >= 0:
            target = torrent_engine.get_file_path(ihex, file_idx)
            if not os.path.isfile(target):
                info = torrent_engine.get_info(ihex)
                if info and info.get("has_metadata"):
                    return jsonify({"ok": False,
                                    "error": "Arquivo ainda não baixado; aguarde o download."}), 404
                target = None
        else:
            info = torrent_engine.get_info(ihex)
            if not info or not info.get("has_metadata"):
                return jsonify({"ok": False, "error": "Metadados indisponíveis."}), 404
            target = None
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 404
    if target:
        url = target
    else:
        url = "http://127.0.0.1:%d/stream/%s/%s" % (APP_PORT, ihex, max(file_idx, 0))
    try:
        subprocess.Popen([vlc, url], close_fds=True)
        log.info("VLC iniciado: %s", url)
        return jsonify({"ok": True, "target": url})
    except OSError as e:
        log.exception("Erro ao iniciar VLC")
        return jsonify({"ok": False, "error": "Falha ao iniciar VLC: %s" % e}), 500


@app.errorhandler(404)
def not_found(e):
    return jsonify({"ok": False, "error": "Não encontrado."}), 404


@app.errorhandler(500)
def server_error(e):
    log.exception("Erro 500")
    return jsonify({"ok": False, "error": "Erro interno do servidor."}), 500


def init_torrents():
    if not TORRENTS_OK:
        return
    try:
        torrent_engine.init_db()
        torrent_engine.restore_all()
        torrent_engine.start_background()
    except Exception:
        log.exception("torrent_engine: falha na inicialização")


if __name__ == "__main__":
    config.init_db()
    init_torrents()
    log.info("zNoXz Stream iniciando em http://127.0.0.1:%d", APP_PORT)
    app.run(host="127.0.0.1", port=APP_PORT, debug=False, threaded=True)