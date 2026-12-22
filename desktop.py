"""zNoXz Stream — launcher desktop: Flask em thread + janela pywebview (WebView2)."""

import socket
import sys
import threading
import time

import app as server
from utils import log

try:
    import pirate
except Exception as _e:  # provedor opcional; app segue funcional sem ele
    pirate = None

try:
    import updates
except Exception as _e:  # refresh/favoritos/categorias opcionais
    updates = None

try:
    import streamfix
except Exception as _e:  # correcao do /stream (espera pecas sem truncar)
    streamfix = None

try:
    import speedfix
except Exception as _e:  # tuning da sessao libtorrent (buffers/UPnP/IPv6/DHT)
    speedfix = None

try:
    import playerfix
except Exception as _e:  # selecao de audio/legendas do player (ffmpeg)
    playerfix = None


def _port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) != 0


def _wait_server(port, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _port_free(port):
            return True
        time.sleep(0.2)
    return False


class _WindowApi:
    """API exposta ao JavaScript (pywebview js_api).

    set_window_fullscreen(on): liga/desliga o fullscreen da janela real
    (titlebar/bordas incluídas). Idempotente — o estado é rastreado aqui
    porque Window.toggle_fullscreen() só alterna, não tem getter.
    """

    def __init__(self):
        self._fullscreen = False

    def _poke_resize(self):
        """Forca o controle WebView2 a redimensionar na hora apos o toggle.

        Sem isso, o Bounds/Dock do controle so propaga alguns segundos
        depois do toggle_fullscreen (janela ja fullscreen mas conteudo
        pequeno/cortado durante a transicao).
        """
        try:
            import webview
            form = getattr(webview.windows[0], "native", None)
            wv = getattr(form, "webview", None) if form is not None else None
            if wv is None and form is not None:
                try:
                    for c in form.Controls:
                        tn = type(c).__name__
                        if "EdgeChrome" in tn or "WebView2" in tn:
                            wv = c
                            break
                except Exception:
                    wv = None
            if form is None or wv is None:
                return

            def _do():
                try:
                    from System.Windows.Forms import DockStyle
                    dock_none = getattr(DockStyle, "None")
                    cr = form.ClientRectangle
                    wv.Dock = dock_none
                    wv.Bounds = cr
                    wv.Dock = DockStyle.Fill
                    form.PerformLayout()
                except Exception as e:
                    log.warning('fs poke resize falhou: %s', e)

            # repete por ~1s: o ClientRectangle pode nao refletir o novo
            # tamanho na primeira leitura (frame ainda aplicando)
            for attempt in range(6):
                try:
                    from System import Action
                    if form.InvokeRequired:
                        form.Invoke(Action(_do))
                    else:
                        _do()
                except Exception as e:
                    log.warning('fs poke invoke falhou: %s', e)
                    try:
                        _do()
                    except Exception:
                        pass
                if attempt == 0:
                    try:
                        log.info('fs poke: form=%s wv=%s cr=%sx%s',
                                 type(form).__name__, type(wv).__name__,
                                 form.ClientRectangle.Width,
                                 form.ClientRectangle.Height)
                    except Exception:
                        pass
                time.sleep(0.15)
        except Exception:
            pass

    def set_window_fullscreen(self, on):
        try:
            want = bool(on)
        except Exception:
            want = False
        if want == self._fullscreen:
            return {"ok": True, "fullscreen": self._fullscreen}
        try:
            import webview
            webview.windows[0].toggle_fullscreen()
            self._fullscreen = want
            self._poke_resize()
            return {"ok": True, "fullscreen": self._fullscreen}
        except Exception as e:
            return {"ok": False, "error": str(e)}


def main():
    port = server.APP_PORT
    server.config.init_db()
    server.init_torrents()

    if pirate is not None:
        try:
            pirate.install(server)
        except Exception as e:
            log.warning('pirate: integração falhou: %s', e)

    if updates is not None:
        try:
            updates.install(server)
        except Exception as e:
            log.warning('updates: integração falhou: %s', e)

    if streamfix is not None:
        try:
            streamfix.install(server)
        except Exception as e:
            log.warning('streamfix: integração falhou: %s', e)

    if speedfix is not None:
        try:
            speedfix.install(server)
        except Exception as e:
            log.warning('speedfix: integração falhou: %s', e)

    if playerfix is not None:
        try:
            playerfix.install(server)
        except Exception as e:
            log.warning('playerfix: integração falhou: %s', e)

    t = threading.Thread(
        target=lambda: server.app.run(
            host='127.0.0.1', port=port,
            debug=False, threaded=True, use_reloader=False),
        name='flask', daemon=True)
    t.start()
    if not _wait_server(port):
        log.error('Servidor Flask não subiu na porta %d', port)
        sys.exit(1)

    import webview
    win = webview.create_window(
        'zNoXz Stream',
        'http://127.0.0.1:%d' % port,
        width=1280, height=800, min_size=(960, 600),
        background_color='#0b0b10', text_select=True,
        js_api=_WindowApi())
    webview.start(debug=False)


if __name__ == '__main__':
    main()