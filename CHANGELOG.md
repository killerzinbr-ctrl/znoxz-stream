# Changelog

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