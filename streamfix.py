"""Correcao do streaming (/stream): espera cada peca sem truncar a resposta.

O stream_file original capeava a espera em 30s por peca e, no timeout,
encerrava o corpo da resposta no meio do range — o demuxer do Chromium
recebia MP4 truncado e o decode de audio falhava
(PIPELINE_ERROR_DECODE). Aqui a espera eh por peca: enquanto o download
avancar (total_download mudando) ou a peca nao chegar, a conexao fica
aberta; so desiste se o handle sumir ou se nao houver progresso por 90s
(torrent morto/pausado). O caminho com Range explicito (bytes=a-b) usa
o mesmo gerador incremental em vez de esperar o range inteiro ou 503.
"""

import os
import time

from flask import Response, jsonify, request

import torrent_engine
import app as _appmod

_no_seq_done = set()


def _bump_sub_priority(ihex, file_idx):
    """Legenda externa do torrent: o engine marca nao-video como
    DONT_DOWNLOAD, entao o .srt nunca baixa no streaming. Sobe a
    prioridade e espera a primeira peca criar o arquivo."""
    try:
        h = torrent_engine._get_handle(ihex)
        if h is not None:
            h.file_priority(file_idx, torrent_engine.PRIO_HIGH)
    except Exception:
        pass


def _prepare_stream(ihex):
    """Ao comecar a servir: limpa deadlines antigos e desliga o modo
    sequencial (o piece picker passa a obedecer os deadlines)."""
    try:
        h = torrent_engine._get_handle(ihex)
    except Exception:
        return
    if h is None:
        return
    try:
        h.clear_piece_deadlines()
    except Exception:
        pass
    if ihex not in _no_seq_done:
        _no_seq_done.add(ihex)
        try:
            h.set_sequential_download(False)
        except Exception:
            pass


def _set_deadlines(ihex, first_piece, last_piece, window=24):
    """Janela de deadlines escalonados a partir da peca atual: o picker
    busca as criticas nos peers mais rapidos e cancela os lentos.
    (Deadline de uma peca so derruba a velocidade — janela eh obrigatoria.)"""
    try:
        h = torrent_engine._get_handle(ihex)
    except Exception:
        return
    if h is None:
        return
    end = min(last_piece, first_piece + window - 1)
    for k, p in enumerate(range(first_piece, end + 1)):
        try:
            if torrent_engine.have_piece(ihex, p):
                continue
            h.set_piece_deadline(p, 200 + 200 * k)
        except Exception:
            pass


def _wait_piece_forever(ihex, piece_idx, stall_limit=90.0):
    last_total = None
    last_change = time.monotonic()
    while True:
        try:
            if torrent_engine.have_piece(ihex, piece_idx):
                return True
        except Exception:
            pass
        try:
            h = torrent_engine._get_handle(ihex)
        except Exception:
            h = None
        if h is None:
            return False
        total = None
        try:
            total = h.status().total_download
        except Exception:
            total = None
        now = time.monotonic()
        if total is not None:
            if last_total is None or total != last_total:
                last_total = total
                last_change = now
            elif now - last_change > stall_limit:
                return False
        time.sleep(0.5)


def stream_file(ihex, file_idx):
    if not _appmod.TORRENTS_OK:
        return _appmod._torrents_unavailable()
    meta = torrent_engine.get_torrent_meta(ihex)
    if meta is None or file_idx < 0 or file_idx >= len(meta["files"]):
        return jsonify(ok=False, error="Torrent indisponível ou sem metadados."), 404
    f = meta["files"][file_idx]
    fsize = int(f["size"])
    foff = int(f["offset"])
    pl = int(meta.get("piece_length") or 262144)
    try:
        fpath = torrent_engine.get_file_path(ihex, file_idx)
    except ValueError:
        return jsonify(ok=False, error="Arquivo ainda não baixado."), 404
    if not os.path.isfile(fpath):
        if os.path.splitext(fpath)[1].lower() in (".srt", ".vtt", ".ass", ".ssa"):
            _bump_sub_priority(ihex, file_idx)
            _deadline = time.monotonic() + 20
            while time.monotonic() < _deadline and not os.path.isfile(fpath):
                time.sleep(0.5)
        if not os.path.isfile(fpath):
            return jsonify(ok=False, error="Arquivo ainda não baixado."), 404
    mime = _appmod._mime_for(fpath)
    rng = _appmod._parse_range(request.headers.get("Range"), fsize)
    if rng is None:
        resp = jsonify(ok=False, error="Faixa inválida.")
        resp.status_code = 416
        resp.headers["Content-Range"] = "bytes */%d" % fsize
        return resp
    start, end, partial, has_end = rng
    if start >= fsize:
        start = fsize - 1
    served_end = end if has_end else fsize - 1
    served_end = min(served_end, start + 134217728 - 1)
    try:
        max_piece = int(meta.get("num_pieces") or 0) - 1
    except Exception:
        max_piece = 0
    if max_piece < 0:
        max_piece = (foff + served_end) // pl
    _prepare_stream(ihex)

    def gen():
        pos = start
        with open(fpath, "rb") as fh:
            while pos <= served_end:
                piece = (foff + pos) // pl
                _set_deadlines(ihex, piece, max_piece)
                if not _wait_piece_forever(ihex, piece):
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


def install(server):
    from utils import log

    flask_app = None
    for attr in ("app",):
        cand = getattr(server, attr, None)
        if cand is not None and hasattr(cand, "view_functions"):
            flask_app = cand
            break
    if flask_app is None and hasattr(server, "view_functions"):
        flask_app = server
    if flask_app is None:
        log.warning("streamfix: Flask app nao localizado")
        return
    endpoints = []
    try:
        for rule in flask_app.url_map.iter_rules():
            if str(rule).startswith("/stream/"):
                endpoints.append(rule.endpoint)
    except Exception:
        pass
    if not endpoints and "stream_file" in flask_app.view_functions:
        endpoints = ["stream_file"]
    for ep in endpoints:
        flask_app.view_functions[ep] = stream_file
    log.info("streamfix: rota /stream substituida (%s)", endpoints or "nenhum endpoint")
