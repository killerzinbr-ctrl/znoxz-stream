# zNoXz Stream

[![Versão atual](https://img.shields.io/github/v/release/killerzinbr-ctrl/znoxz-stream?style=for-the-badge&color=e50914)](https://github.com/killerzinbr-ctrl/znoxz-stream/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/killerzinbr-ctrl/znoxz-stream/total?style=for-the-badge&color=e50914)](https://github.com/killerzinbr-ctrl/znoxz-stream/releases)
[![Plataforma](https://img.shields.io/badge/Windows-10%2F11_x64-0f78b7?style=for-the-badge&logo=windows)](https://github.com/killerzinbr-ctrl/znoxz-stream/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

App desktop para Windows, estilo Netflix, para descobrir filmes e assistir via
torrents — sem esperar o download terminar. Catálogos **YTS** e **Pirate Filmes**,
streaming progressivo por libtorrent e player interno completo com **áudio dual**
e **legendas** (externas e embutidas).

![Home do zNoXz Stream](assets/img/home.jpg)

## Índice

- [Recursos](#recursos)
- [Instalação (one-click)](#instalação-one-click)
- [O que o instalador faz](#o-que-o-instalador-faz)
- [Atualizações pelo app](#atualizações-pelo-app)
- [Uso](#uso)
- [Atalhos do player](#atalhos-do-player)
- [Arquitetura](#arquitetura)
- [API (resumo)](#api-resumo)
- [Build e release](#build-e-release)
- [Dados do usuário](#dados-do-usuário)
- [Solucionando problemas](#solucionando-problemas)
- [Aviso legal](#aviso-legal)

## Recursos

### Catálogo
- **Home** com linhas em alta, lançamentos e top (YTS) + linha **Pirate Filmes**
- **Busca** por título e gênero (YTS + Pirate, com paginação "Carregar mais")
- **Categorias** do Pirate Filmes (82 categorias do site)
- **Detalhes** com pôster, sinopse e trailer sob demanda; torrents com
  qualidade, tamanho, seeds e **magnets v1, v2 e híbridos** (btih+btmh)
- **Refresh automático** do catálogo ao abrir (stale-while-revalidate:
  banner de progresso + toast, sem travar a tela)
- **Favoritos** persistentes (banco local) com tela própria

### Player
- **Video.js 10 vendored (offline, sem CDN)**, interface toda em **PT-BR**
- **Seleção de áudio dual**: probe das trilhas via ffprobe + remux ffmpeg
  (vídeo em cópia, áudio escolhido) preservando a posição — contorna a falta
  de troca de áudio no Chromium/WebView2
- **Legendas**: arquivos `.srt`/`.vtt` do próprio torrent (com prioridade
  automática de download) **e** legendas embutidas (MKV/MP4 texto) extraídas
  via ffmpeg; troca pelo menu de legendas da skin; PT selecionada por padrão
- **Tela cheia de janela real** (cobre título e bordas) **sem a barra de
  status** — vídeo de borda a borda; Esc sai do FS, 2º Esc fecha o player
- **Retomada de reprodução** com toast "Retomando de …" (validade de 30 dias)
- Controles modernas: velocidade, Picture-in-Picture, qualidade, volume,
  hotkeys (`k` pause, `m` mudo, setas ±10s, `0–9` %, `f` fullscreen, `c`
  legendas, `i` PiP, `<`/`>` velocidade)
- Erros de streaming tratados sem truncar a resposta (o servidor espera a
  peça chegar em vez de fechar o arquivo no meio)

### Torrents & performance
- Streaming progressivo com **deadlines de peça** (`set_piece_deadline`):
  as peças críticas são buscadas nos peers mais rápidos à frente do playhead
- Sessão otimizada: buffers de socket de 1MB, UPnP/NAT-PMP (abre a porta no
  roteador), IPv4+IPv6, DHT reforçado, limite de conexões
- **Minha Lista**: adicionar magnet ou `.torrent`, pausar/retomar/remover,
  progresso em tempo real e semeadura contínua após concluir
- Botão **VLC** para reprodução externa (todos os codecs nativos)

### Experiência
- Animações respeitando `prefers-reduced-motion`, sons sintetizados (Web Audio,
  sem arquivos) com botão de mudo persistido
- Tema dark/vermelho estilo Netflix, servidor local apenas em `127.0.0.1:8765`

![Player em tela cheia, sem a barra de status](assets/img/player-fullscreen.jpg)

![Menu de áudio dual no player](assets/img/audio-menu.jpg)

## Instalação (one-click)

1. Baixe `zNoXzStream-Setup-<versão>.exe` da
   [página de releases](https://github.com/killerzinbr-ctrl/znoxz-stream/releases)
   (confira o SHA256 no asset `SHA256SUMS.txt`).
2. Execute e siga o assistente (português ou inglês).
3. Opcional: marque **Instalar VLC media player** na tela de tarefas.
4. Concluir → o app abre instalado e atualizado.

### O que o instalador faz

| Componente | Como é tratado |
|---|---|
| **zNoXz Stream** | Instalado em `Program Files\zNoXz Stream` (atalho no Menu Iniciar; área de trabalho opcional) |
| **ffmpeg / ffprobe** | **Embutidos** no setup (`bin\`, build estático gyan.dev, GPLv3 — licença em `bin\LICENSE-FFmpeg.txt`). Usados para áudio dual e legendas embutidas |
| **WebView2 Runtime** | Verificado; se faltar, baixa e instala o oficial da Microsoft |
| **VC++ Redistributable 2015–2022 x64** | Verificado; se faltar, baixa e instala o oficial da Microsoft |
| **VLC media player** | Opcional (caixa na tela de tarefas): baixa o instalador oficial do VideoLAN e instala silencioso |

Uma página de dependências (`DEPENDENCIAS.txt`) resume tudo isso **antes** de
instalar. Ao **atualizar**, o instalador fecha o app automaticamente e os seus
dados (favoritos, downloads, configurações) são preservados.

### Do código-fonte

```bat
install.bat
```

Cria o `.venv` (uv ou `py -3.12`), instala `requirements.txt` + `libtorrent`
+ `pywebview` e verifica as importações. Para o player funcionar do código-fonte,
coloque `ffmpeg.exe`/`ffprobe.exe` em `bin\` (ou no `PATH`).

## Atualizações pelo app

O app verifica novas versões no GitHub Releases ao abrir (e a cada 6h):

- **Nova versão** → banner no canto superior direito com **Baixar atualização**
  (download em background com %), **Instalar e reiniciar** (fecha o app e roda
  o instalador) ou **Depois** (dispensa aquela versão).
- **Sem obrigatoriedade**: nada é baixado ou instalado sem o seu clique.

## Uso

| Arquivo | Efeito |
|---|---|
| `abrir.bat` | abre o app sem console (`pythonw`) |
| `start.bat` | abre com console (debug/logs) |
| direto | `.venv\Scripts\pythonw.exe desktop.py` |
| instalado | atalho do Menu Iniciar / área de trabalho |

O app sobe um servidor Flask local na porta **8765** (apenas 127.0.0.1) e abre
a janela pywebview apontando para ele. Se a porta já estiver em uso por outra
instância, a janela a reutiliza.

## Atalhos do player

| Tecla | Ação |
|---|---|
| `k` ou `Espaço` | pausar / continuar |
| `m` | mudo |
| `←` / `→` ou `j`/`l` | voltar / avançar 10s |
| `0`–`9` | posição percentual |
| `<` / `>` | velocidade −/+ |
| `f` | tela cheia (janela) |
| `c` | legendas liga/desliga |
| `i` | Picture-in-Picture |
| `Esc` | sai do fullscreen → fecha o player |

## Arquitetura

| Arquivo | Papel |
|---|---|
| `desktop.py` | launcher: Flask em thread + janela pywebview (+ API de fullscreen de janela) |
| `app.py` | API Flask (catálogo, torrents, streaming, VLC) |
| `catalog.py` | YTS (`yts.rs`) + fallback apibay.org (TPB) |
| `pirate.py` | provider Pirate Filmes (WP REST): home, busca, categorias, magnets v1/v2/híbrido, sinopse/trailer |
| `updates.py` | refresh na abertura, favoritos, categorias, status e **verificação/download de nova versão** (GitHub Releases) |
| `streamfix.py` | streaming sem truncar (espera de peça), deadlines por peça, prioridade de legendas externas |
| `speedfix.py` | tuning da sessão libtorrent (buffers, UPnP, IPv6, DHT) |
| `playerfix.py` | probe de trilhas (ffprobe), remux de áudio (ffmpeg) e extração de legendas embutidas (WebVTT) |
| `torrent_engine.py` | libtorrent 2.x: add/list/select/progress/stream |
| `config.py` | settings + cache em SQLite |
| `utils.py` | logging, sanitização de nomes, tamanhos |
| `templates/` | `index.html` (SPA) |
| `static/` | CSS/JS/ícones + `vendor/videojs` (Video.js 10.10.0 vendored) |

Dados do usuário (banco, downloads, logs) ficam em `%APPDATA%\zNoXz Stream\` no
modo empacotado, e em `data\`, `downloads\`, `logs\` e `cache\player\` do projeto
no modo fonte.

## API (resumo)

- `GET  /api/catalog/home?limit=N` — linhas trending/latest/top (+ pirate)
- `GET  /api/catalog/search?q=&genre=&sort=&limit=&page=` — busca
- `GET  /api/catalog/categories` · `GET /api/catalog/category?cat=&page=` — categorias Pirate
- `GET  /api/pirate/post?url=` — sinopse/trailer/magnets sob demanda
- `GET/POST/DELETE /api/favorites` — favoritos
- `GET  /api/torrents` — lista de torrents
- `POST /api/torrents/add` — magnet ou upload multipart de `.torrent`
- `POST /api/torrents/<hash>/select` — escolha de arquivos
- `POST /api/torrents/<hash>/<action>` — pause/resume/remove etc.
- `GET  /stream/<hash>/<file_idx>` — streaming com suporte a HTTP Range
- `GET  /api/player/tracks/<hash>/<idx>` — trilhas de áudio/legenda (ffprobe)
- `POST /api/player/remux/<hash>/<idx>/<audio_n>` · `GET /api/player/job/<key>` — remux de áudio (job)
- `POST /api/player/extract-sub/<hash>/<idx>/<sub_n>` — extrai legenda embutida (WebVTT)
- `GET  /api/player/remuxfile/<nome>` · `/api/player/subfile/<nome>` — arquivos gerados
- `GET  /api/updates/status` — refresh do catálogo + versão do app/download
- `POST /api/updates/download-app` · `POST /api/updates/install-app` — update pelo app
- `POST /api/vlc/play` — abre o stream no VLC
- `GET/POST /api/settings`, `GET /api/diagnostics`

## Build e release

```bat
.venv\Scripts\python.exe -m PyInstaller zNoXzStream.spec --noconfirm
:: colocar ffmpeg.exe/ffprobe.exe estáticos em bin\ (+ LICENSE-FFmpeg.txt)
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

Saída: `dist\zNoXzStream\` (app) e `installer\zNoXzStream-Setup-<versão>.exe`.

Para publicar uma nova versão:

1. Atualize `APP_VERSION` em `updates.py` e `MyAppVersion` em `installer.iss`.
2. Registre as mudanças no `CHANGELOG.md`.
3. Build + instalador (comandos acima); gere o `SHA256SUMS.txt`.
4. `git push` e crie a release `v<versão>` no GitHub com o setup + checksums.
   O app detecta a nova versão sozinho na próxima abertura.

## Solucionando problemas

- **"Porta 8765 em uso" / app não abre**: outra instância já está rodando —
  feche-a pela bandeja/janela ou encerre `zNoXzStream.exe` no Gerenciador de Tarefas.
- **Tela preta no player**: codec não suportado pelo WebView2 (ex.: DTS em
  alguns containers) — use o botão **VLC**; o arquivo continua baixando.
- **Sem áudio dual / sem legendas embutidas**: o arquivo pode ter uma única
  trilha ou legendas-imagem (PGS), que não são extraíveis — nesse caso, VLC.
- **ffmpeg não encontrado (modo código-fonte)**: coloque `ffmpeg.exe` e
  `ffprobe.exe` na pasta `bin\` do projeto ou no `PATH`.
- **Update não aparece**: o aviso só surge quando há versão maior que a sua;
  a verificação roda ~20s após abrir e a cada 6h (exige internet).

## Aviso legal

O zNoXz Stream **não hospeda, distribui ou indexa conteúdo**. É uma ferramenta
que consome APIs públicas de metadados de torrents e o protocolo BitTorrent.
A responsabilidade pelo uso e pelo conteúdo acessado é integralmente do
usuário, conforme a lei aplicável em sua jurisdição.

Componentes de terceiros: [libtorrent](https://www.libtorrent.org/) (BSD),
[PyWebView](https://pywebview.flowrl.com/) (BSD-3), [Video.js](https://videojs.org/)
(MIT, vendored em `static/vendor/videojs`), [FFmpeg](https://ffmpeg.org/)
(GPLv3, binários estáticos gyan.dev — ver `bin\LICENSE-FFmpeg.txt`).

---
**Produtor:** zNoXz Productions · **Versão atual:** ver release mais recente acima · [Changelog](CHANGELOG.md)
