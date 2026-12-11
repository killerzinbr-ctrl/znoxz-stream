"""zNoXz Stream — launcher desktop: Flask em thread + janela pywebview (WebView2)."""
import socket
import sys
import threading
import time

import app as server
from utils import log


def _port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _wait_server(port, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _port_free(port):
            return True
        time.sleep(0.2)
    return False


def main():
    port = server.APP_PORT
    server.config.init_db()
    server.init_torrents()

    t = threading.Thread(
        target=lambda: server.app.run(host="127.0.0.1", port=port,
                                      debug=False, threaded=True, use_reloader=False),
        name="flask", daemon=True)
    t.start()
    if not _wait_server(port):
        log.error("Servidor Flask não subiu na porta %d", port)
        sys.exit(1)

    import webview
    win = webview.create_window(
        "zNoXz Stream",
        "http://127.0.0.1:%d" % port,
        width=1280, height=800, min_size=(960, 600),
        background_color="#0b0b10", text_select=True)
    webview.start(debug=False)


if __name__ == "__main__":
    main()