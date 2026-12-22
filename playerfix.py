"""Playerfix: selecao de audio/legendas no player interno.

- Probe de tracks via ffprobe (audio multiplas + legendas embutidas).
- Troca de audio: remux server-side com ffmpeg (video copy + audio
  escolhido -> MP4 temporario seekable em cache). Entrada = arquivo
  local (completo) ou a URL /stream (baixando; o streamfix espera
  as pecas). Resultado servido com Range via send_file.
- Legendas embutidas (texto): extracao ffmpeg -> WebVTT em cache,
  servidas como <track> para o menu nativo da skin.
Sem ffmpeg no PATH, tudo degrada para 503 gracioso.
"""

import json
import os
import re
import shutil
import subprocess
import threading

from flask import jsonify, request, send_file

import sys

import torrent_engine
import app as _appmod
from utils import log


def _tool(name):
    """ffmpeg/ffprobe: PATH do sistema ou bin/ embutido no instalador."""
    w = shutil.which(name)
    if w:
        return w
    cands = []
    try:
        d = os.path.dirname(os.path.abspath(sys.executable))
        cands.append(os.path.join(d, "bin", name + ".exe"))
        cands.append(os.path.join(d, "_internal", "bin", name + ".exe"))
    except Exception:
        pass
    mp = getattr(sys, "_MEIPASS", None)
    if mp:
        cands.append(os.path.join(mp, "bin", name + ".exe"))
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        cands.append(os.path.join(here, "bin", name + ".exe"))
    except Exception:
        pass
    for c in cands:
        if os.path.isfile(c):
            return c
    return None

TEXT_SUB_CODECS = {"subrip", "mov_text", "webvtt", "ass", "ssa", "text"}
_jobs = {}
_jobs_lock = threading.Lock()
_probe_cache = {}


def _cache_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "zNoXz Stream", "cache", "player")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def _port():
    try:
        return int(getattr(_appmod, "APP_PORT", 8765))
    except Exception:
        return 8765


def _local_path(ihex, idx):
    try:
        p = torrent_engine.get_file_path(ihex, idx)
    except Exception:
        return None
    return p if p and os.path.isfile(p) else None


def _is_complete(ihex):
    try:
        info = torrent_engine.get_info(ihex)
        return bool(info) and float(info.get("progress", 0)) >= 99.9
    except Exception:
        return False


def _source(ihex, idx):
    """Caminho local se arquivo completo; senao URL /stream (com espera)."""
    p = _local_path(ihex, idx)
    if p and _is_complete(ihex):
        return p
    return "http://127.0.0.1:%d/stream/%s/%d" % (_port(), ihex, idx)


def _probe(ihex, idx):
    key = (ihex, idx)
    if key in _probe_cache:
        return _probe_cache[key]
    ff = _tool("ffprobe")
    if not ff:
        return None
    srcs = []
    p = _local_path(ihex, idx)
    if p:
        srcs.append(p)
    srcs.append("http://127.0.0.1:%d/stream/%s/%d" % (_port(), ihex, idx))
    for src in srcs:
        try:
            r = subprocess.run(
                [ff, "-v", "error", "-show_streams", "-of", "json", src],
                capture_output=True, text=True, timeout=90)
            data = json.loads(r.stdout or "{}")
            streams = data.get("streams") or []
            if streams:
                _probe_cache[key] = streams
                return streams
        except Exception as e:
            log.warning("playerfix probe falhou (%s): %s", src, e)
    return None


def _track_lists(streams):
    audios, subs, first_video = [], [], None
    for s in streams:
        tags = s.get("tags") or {}
        disp = s.get("disposition") or {}
        lang = str(tags.get("language") or "").lower()
        title = str(tags.get("title") or "")
        if s.get("codec_type") == "audio":
            audios.append({
                "n": len(audios), "stream": s.get("index"),
                "codec": s.get("codec_name"), "channels": s.get("channels"),
                "lang": lang, "title": title, "default": bool(disp.get("default")),
            })
        elif s.get("codec_type") == "subtitle":
            subs.append({
                "n": len(subs), "stream": s.get("index"),
                "codec": s.get("codec_name"), "lang": lang, "title": title,
                "text": s.get("codec_name") in TEXT_SUB_CODECS,
                "default": bool(disp.get("default")),
            })
        elif s.get("codec_type") == "video" and s.get("codec_name") != "mjpeg":
            if first_video is None:
                first_video = s.get("index")
    return first_video, audios, subs


def _run_job(key, cmd, out_final, kind):
    with _jobs_lock:
        _jobs[key] = {"state": "running", "error": "", "kind": kind}
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError((p.stderr or "ffmpeg falhou")[-500:])
        os.replace(cmd[-1], out_final)
        with _jobs_lock:
            _jobs[key] = {"state": "done", "error": "", "kind": kind}
        log.info("playerfix job %s ok -> %s", key, os.path.basename(out_final))
    except Exception as e:
        with _jobs_lock:
            _jobs[key] = {"state": "error", "error": str(e), "kind": kind}
        log.warning("playerfix job %s falhou: %s", key, e)


def _start_job(key, cmd, out_final, kind):
    with _jobs_lock:
        cur = _jobs.get(key)
        if cur and cur.get("state") in ("running", "done"):
            return key
    t = threading.Thread(target=_run_job, args=(key, cmd, out_final, kind), daemon=True)
    t.start()
    return key


def _safe_name(name):
    return os.path.basename(re.sub(r"[^A-Za-z0-9._-]", "_", name or ""))


# ---------------------------------------------------------------- rotas

def player_tracks(ihex, idx):
    if not _tool("ffprobe"):
        return jsonify(ok=False, error="ffprobe não encontrado"), 503
    streams = _probe(ihex, idx)
    if not streams:
        return jsonify(ok=False, error="probe falhou"), 503
    first_video, audios, subs = _track_lists(streams)
    return jsonify(ok=True, audio=audios, subtitles=subs, video=first_video)


def player_remux(ihex, idx, aord):
    ff = _tool("ffmpeg")
    if not ff:
        return jsonify(ok=False, error="ffmpeg não encontrado"), 503
    streams = _probe(ihex, idx)
    if not streams:
        return jsonify(ok=False, error="probe falhou"), 503
    first_video, audios, _subs = _track_lists(streams)
    if aord < 0 or aord >= len(audios):
        return jsonify(ok=False, error="trilha de áudio inválida"), 400
    a = audios[aord]
    key = "%s-%d-a%d" % (ihex, idx, aord)
    out_final = os.path.join(_cache_dir(), key + ".mp4")
    if os.path.isfile(out_final):
        with _jobs_lock:
            _jobs[key] = {"state": "done", "error": "", "kind": "remux"}
        return jsonify(ok=True, job=key, state="done")
    tmp = out_final + ".part"
    cmd = [ff, "-y", "-v", "error", "-i", _source(ihex, idx)]
    if first_video is not None:
        cmd += ["-map", "0:%s" % first_video]
    else:
        cmd += ["-map", "0:v:0"]
    cmd += ["-map", "0:%s" % a["stream"], "-c:v", "copy"]
    if a.get("codec") in ("aac", "mp3"):
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-movflags", "+faststart", "-f", "mp4", tmp]
    _start_job(key, cmd, out_final, "remux")
    return jsonify(ok=True, job=key, state="running")


def player_extract_sub(ihex, idx, sord):
    ff = _tool("ffmpeg")
    if not ff:
        return jsonify(ok=False, error="ffmpeg não encontrado"), 503
    streams = _probe(ihex, idx)
    if not streams:
        return jsonify(ok=False, error="probe falhou"), 503
    _v, _a, subs = _track_lists(streams)
    if sord < 0 or sord >= len(subs):
        return jsonify(ok=False, error="legenda inválida"), 400
    s = subs[sord]
    if not s["text"]:
        return jsonify(ok=False, error="legenda não-texto (imagem) não suportada"), 400
    key = "%s-%d-s%d" % (ihex, idx, sord)
    out_final = os.path.join(_cache_dir(), key + ".vtt")
    if os.path.isfile(out_final):
        with _jobs_lock:
            _jobs[key] = {"state": "done", "error": "", "kind": "sub"}
        return jsonify(ok=True, job=key, state="done")
    tmp = out_final + ".part"
    cmd = [ff, "-y", "-v", "error", "-i", _source(ihex, idx),
           "-map", "0:%s" % s["stream"], "-c:s", "webvtt", "-f", "webvtt", tmp]
    _start_job(key, cmd, out_final, "sub")
    return jsonify(ok=True, job=key, state="running")


def player_job(key):
    with _jobs_lock:
        j = _jobs.get(key)
    if not j:
        return jsonify(ok=False, error="job desconhecido"), 404
    url = None
    if j.get("state") == "done":
        if j.get("kind") == "remux":
            url = "/api/player/remuxfile/" + key + ".mp4"
        else:
            url = "/api/player/subfile/" + key + ".vtt"
    return jsonify(ok=True, state=j.get("state"), error=j.get("error", ""), url=url)


def player_remuxfile(name):
    path = os.path.join(_cache_dir(), _safe_name(name))
    if not os.path.isfile(path):
        return jsonify(ok=False, error="arquivo não encontrado"), 404
    return send_file(path, mimetype="video/mp4", conditional=True)


def player_subfile(name):
    path = os.path.join(_cache_dir(), _safe_name(name))
    if not os.path.isfile(path):
        return jsonify(ok=False, error="arquivo não encontrado"), 404
    return send_file(path, mimetype="text/vtt", conditional=True)


def install(server):
    flask_app = getattr(server, "app", server)
    routes = [
        ("/api/player/tracks/<ihex>/<int:idx>", player_tracks, ["GET"]),
        ("/api/player/remux/<ihex>/<int:idx>/<int:aord>", player_remux, ["POST"]),
        ("/api/player/extract-sub/<ihex>/<int:idx>/<int:sord>", player_extract_sub, ["POST"]),
        ("/api/player/job/<key>", player_job, ["GET"]),
        ("/api/player/remuxfile/<name>", player_remuxfile, ["GET"]),
        ("/api/player/subfile/<name>", player_subfile, ["GET"]),
    ]
    for rule, fn, methods in routes:
        try:
            flask_app.add_url_rule(rule, endpoint=fn.__name__, view_func=fn, methods=methods)
        except Exception as e:
            log.warning("playerfix: rota %s falhou: %s", rule, e)
    log.info("playerfix: rotas do player registradas (ffmpeg=%s)",
             bool(_tool("ffmpeg")))
