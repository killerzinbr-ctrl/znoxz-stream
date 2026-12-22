# zNoXz Stream

App desktop Windows no estilo Netflix para descobrir filmes (catálogo YTS) e
assistir via torrents — download gerenciado por libtorrent, player interno
(HTML5 com range requests) ou VLC externo.

**Produtor:** zNoXz Productions · **Versão:** 1.1.0

## Recursos

- **Home** — Em alta / Lançamentos / Top (YTS) + linha Pirate Filmes, pôsteres, nota e ano
- **Busca** — por título, gênero, nota mínima e ordenação (YTS + Pirate com paginação)
- **Detalhes** — pôster, sinopse, trailer sob demanda, torrents com qualidade,
  tamanho e nº de seeds (magnets v1/v2/híbridos)
- **Streaming** — selecione o torrent → libtorrent baixa → player interno em
  range streaming (sem esperar o download terminar) ou "Play no VLC"
- **Player** — Video.js 10 (PT-BR): retomada automática, velocidade, PiP, tela
  cheia de janela sem a barra de status, hotkeys; **seleção de áudio dual**
  (remux ffmpeg com a trilha escolhida, posição preservada) e **legendas**
  externas do torrent ou embutidas extraídas (menu da skin)
- **Favoritos** persistentes + tela Favoritos; **Categorias** do Pirate Filmes
- **Refresh automático** do catálogo ao abrir (banner + toast)
- **Minha Lista** — upload de arquivo `.torrent`, adicionar magnet, pausar /
  retomar / remover, progresso e semeadura contínua após concluir
- **Atualizações** — verificação de nova versão via GitHub Releases com banner
  no app (download do instalador opcional, sem obrigatoriedade)
- **Diagnósticos** — conectividade, catálogo e VLC em `/api/diagnostics`

## Requisitos

- Windows 10/11 x64
- **WebView2 Runtime** (pré-instalado no Windows 11 e na maioria dos Windows 10;
  o instalador instala a versão oficial Microsoft se estiver faltando)
- **Microsoft Visual C++ Redistributable 2015–2022 x64** (o instalador instala se faltar)
- **ffmpeg/ffprobe** — embutidos no instalador (`bin\`, build estático gyan.dev, GPLv3)
- VLC (opcional, para reprodução externa — o instalador oferece baixar o oficial)
- Python 3.12 (apenas para rodar do código-fonte; o instalador não precisa)

## Instalação

### Instalador (recomendado)

Execute `installer\zNoXzStream-Setup-1.0.0.exe` e siga o assistente.
O app é instalado em `Program Files\zNoXz Stream` com atalho no Menu Iniciar
e (opcionalmente) na área de trabalho.

### Do código-fonte

```bat
install.bat
```

Cria o `.venv` (uv ou `py -3.12`), instala `requirements.txt` + `libtorrent`
+ `pywebview` e verifica as importações.

## Uso

| Arquivo        | Efeito                                        |
|----------------|-----------------------------------------------|
| `abrir.bat`    | abre o app sem console (`pythonw`)            |
| `start.bat`    | abre com console (debug/logs)                 |
| direto         | `.venv\Scripts\pythonw.exe desktop.py`        |

O app sobe um servidor Flask local na porta **8765** (apenas 127.0.0.1) e
abre a janela pywebview apontando para ele. Se a porta já estiver em uso,
o app reutiliza o servidor existente.

## Arquitetura

| Arquivo             | Papel                                            |
|---------------------|--------------------------------------------------|
| `desktop.py`        | launcher: Flask em thread + janela pywebview     |
| `app.py`            | API Flask (catálogo, torrents, streaming)        |
| `catalog.py`        | YTS (`yts.rs`) + fallback apibay.org (TPB)       |
| `torrent_engine.py` | libtorrent 2.x: add/list/select/progress/stream  |
| `config.py`         | settings + cache em SQLite                       |
| `utils.py`          | logging, sanitização de nomes, tamanhos         |
| `templates/`        | `index.html` (SPA)                               |
| `static/`           | CSS/JS/ícones (tema dark/vermelho estilo Netflix)|

Dados do usuário (banco, downloads, logs) ficam em
`%APPDATA%\zNoXz Stream\` no modo empacotado, e em `data\`, `downloads\` e
`logs\` do projeto no modo fonte.

## API (resumo)

- `GET  /api/catalog/home?limit=N` — linhas trending/latest/top
- `GET  /api/catalog/search?q=&genre=&sort=&limit=` — busca
- `GET  /api/torrents` — lista de torrents
- `POST /api/torrents/add` — upload multipart de `.torrent`
- `POST /api/torrents/<hash>/select` — escolha de arquivos
- `POST /api/torrents/<hash>/<action>` — pause/resume/remove etc.
- `GET  /stream/<hash>/<file_idx>` — streaming com suporte a HTTP Range
- `POST /api/vlc/play` — abre o stream no VLC
- `GET/POST /api/settings`, `GET /api/diagnostics`

## Build / empacotamento

```bat
.venv\Scripts\python.exe -m PyInstaller zNoXzStream.spec --noconfirm
:: copiar ffmpeg/ffprobe estáticos para bin\ (ver DEPENDENCIAS.txt)
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

Saída: `dist\zNoXzStream\` (app) e `installer\zNoXzStream-Setup-<versão>.exe`
(assets da release no GitHub). A verificação de update no app compara
`APP_VERSION` (em `updates.py`) com a tag `v<versão>` do release mais recente.

## Aviso legal

O zNoXz Stream **não hospeda, distribui ou indexa conteúdo**. É uma ferramenta
que consome APIs públicas de metadados de torrents e o protocolo BitTorrent.
A responsabilidade pelo uso e pelo conteúdo acessado é integralmente do
usuário, conforme a lei aplicável em sua jurisdição.