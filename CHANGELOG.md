# Changelog

## 1.1.1 - 2026-12-23

### Corrigido
- **Catálogo vazio / filmes sumindo (Capitão América e todo o provedor Pirate Filmes)**: o domínio piratefilmetorrent.com migrou para **	errafilmes.com** e o /wp-json antigo passou a devolver o HTML da home, quebrando a leitura JSON. O provider agora usa https://www.terrafilmes.com; home, busca, categorias, sinopse e magnets voltam a funcionar.

## 1.1.0 — 2026-12-21

### Adicionado
- Provider **Pirate Filmes** (piratefilmetorrent.com) no catálogo: home, busca,
  paginação, categorias (82), sinopse e trailer sob demanda, magnets v1/v2/híbridos
- **Favoritos** persistentes (tabela no banco) + tela Favoritos
- **Refresh automático do catálogo** ao abrir (banner + toast, stale-while-revalidate)
- Player refeito com **Video.js 10** (vendored offline): controles modernas em PT-BR,
  velocidade, PiP, hotkeys (k/m/setas/`f`/`c`/`i`), retomada de reprodução com toast,
  animações e sons sintetizados (toggle persistido)
- **Seleção de áudio dual** no player interno: probe ffprobe + remux ffmpeg
  (vídeo em cópia, trilha escolhida) com posição preservada — contorna a falta de
  `audioTracks` no Chromium/WebView2
- **Legendas embutidas** (MKV/MP4 texto) extraídas para WebVTT e selecionáveis;
  `.srt` do torrent priorizado no download durante o streaming
- **Fullscreen de janela** no pywebview (cobre título/bordas) com a barra de status
  oculta — vídeo de borda a borda; Esc sai do FS, 2º Esc fecha
- **Otimização de download/streaming**: buffers de socket 1MB, UPnP/NAT-PMP,
  listen IPv4+IPv6, DHT reforçado, `connections_limit` 600 e deadlines de peça
  (`set_piece_deadline`) no streaming

### Corrigido
- Erro `PIPELINE_ERROR_DECODE` ao tocar torrent ainda baixando (resposta do
  `/stream` truncava após timeout de peça; agora espera a peça sem truncar)
- Acentos de legendas em windows-1252

### Instalador
- Setup 1.1.0 one-click: ffmpeg/ffprobe embutidos (GPLv3, licença em `bin\`),
  verificação/instalação automática de WebView2 e VC++ 2015–2022 se faltarem,
  VLC opcional por checkbox, fecha o app ao atualizar
- Verificação de nova versão via GitHub Releases com banner no app
  (download opcional do instalador pelo app)

## 1.0.0 — 2026-12-11

Primeira versão do zNoXz Stream.

### Adicionado
- App desktop (pywebview/WebView2) com servidor Flask local na porta 8765
- Catálogo YTS via `yts.rs` (único mirror funcional) com retries, backoff e
  fallback de cache obsoleto; fallback de busca via apibay.org (TPB)
- Home com três linhas (em alta, lançamentos, top), busca com filtros
- Modal de detalhes com lista de torrents (qualidade, tamanho, seeds)
- Motor de torrents (libtorrent 2.x): add por arquivo/magnet, seleção de
  arquivos, progresso, pause/resume, semeadura contínua
- Streaming HTTP com range requests (`/stream/<hash>/<idx>`), player interno
  HTML5 e integração opcional com VLC
- Minha Lista: upload de `.torrent`, remoção, status em tempo real
- Tema dark/vermelho estilo Netflix, ícone próprio (popcorn bucket)
- Empacotamento: PyInstaller (onedir) + instalador Inno Setup
- Launchers `install.bat`, `abrir.bat`, `start.bat`
- Dados do usuário em `%APPDATA%\zNoXz Stream` no modo empacotado

### Corrigido durante o desenvolvimento
- Catálogo rejeitava respostas do `yts.rs` (ausência do campo `status`)
- Progresso do torrent exposto em 0–100 (libtorrent nativo usa 0–1)
- Rótulo "selemando" → "semeando" na UI
- `make_icon.py`: geração de ICO com múltiplos tamanhos (16–256)