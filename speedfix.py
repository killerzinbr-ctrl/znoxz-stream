"""Otimizacao da sessao libtorrent (download): buffers de socket grandes
no Windows, UPnP/NAT-PMP (abre a porta 6881 no roteador -> mais peers
entrantes), IPv6 no listen_interfaces e bootstrap DHT reforçado.
Tudo via apply_settings na sessao compartilhada do torrent_engine,
cada grupo em try/except para nunca derrubar a aplicacao.
"""

import torrent_engine
from utils import log

_EXTRA_ROUTERS = [
    ("dht.libtorrent.org", 25401),   # porta 25401 (o engine usava 6881)
    ("router.bitcoment.com", 6881),
    ("router.bt.ouinet.work", 6881),
    ("dht.aelitis.com", 6881),
]

_SETTINGS_GROUPS = [
    ("buffers", {
        "recv_socket_buffer_size": 1048576,
        "send_socket_buffer_size": 1048576,
    }),
    ("connections-limit", {
        "connections_limit": 600,
    }),
    ("upnp+natpmp", {
        "enable_upnp": True,
        "enable_natpmp": True,
    }),
    ("ipv6-listen", {
        "listen_interfaces": "0.0.0.0:6881,[::]:6881",
    }),
]


def install(server):
    try:
        session = torrent_engine._get_session()
    except Exception as e:
        log.warning("speedfix: sem sessao libtorrent: %s", e)
        return
    for name, settings in _SETTINGS_GROUPS:
        try:
            session.apply_settings(settings)
            log.info("speedfix: settings aplicados (%s)", name)
        except Exception as e:
            log.warning("speedfix: apply_settings %s falhou: %s", name, e)
    added = 0
    for host, port in _EXTRA_ROUTERS:
        try:
            session.add_dht_router(host, port)
            added += 1
        except Exception as e:
            log.warning("speedfix: add_dht_router %s:%s falhou: %s", host, port, e)
    try:
        session.start_dht()
    except Exception:
        pass
    log.info("speedfix: %d routers DHT extras adicionados", added)
