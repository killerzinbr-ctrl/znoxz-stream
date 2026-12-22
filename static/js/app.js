/* zNoXz Stream — frontend */
"use strict";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

let currentView = "home";
let heroMovie = null;
let currentMovie = null;
let playerState = null;
let playerPoll = null;
let playerStatusPoll = null;
let searchTimer = null;
let listPoll = null;
let searchState = { q: "", page: 0, busy: false };

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(url, opts) {
  const r = await fetch(url, opts);
  let data = null;
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok || !data || data.ok === false) {
    throw new Error((data && data.error) || ("HTTP " + r.status));
  }
  return data;
}

let toastTimer = null;
function toast(msg, kind) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast " + (kind || "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), 4200);
}

function icons() { if (window.lucide) lucide.createIcons(); }

/* ---------------------------------------------------------------- som (Web Audio, sem arquivos) */
let soundOn = localStorage.getItem("znoxz-sound") !== "0";
let audioCtx = null;

function beep(type) {
  if (!soundOn) return;
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
    const t = audioCtx.currentTime;
    const o = audioCtx.createOscillator();
    const g = audioCtx.createGain();
    o.connect(g);
    g.connect(audioCtx.destination);
    let f = 740, f2 = 0, dur = 0.06, vol = 0.05, wave = "sine";
    if (type === "tick") { f = 1500; dur = 0.03; vol = 0.035; }
    else if (type === "blip") { f = 740; dur = 0.07; vol = 0.05; wave = "triangle"; }
    else if (type === "whoosh") { f = 340; f2 = 90; dur = 0.22; vol = 0.04; wave = "sawtooth"; }
    else if (type === "chime") { f = 1046; f2 = 1568; dur = 0.16; vol = 0.05; }
    else if (type === "buzz") { f = 150; dur = 0.12; vol = 0.05; wave = "square"; }
    o.type = wave;
    o.frequency.setValueAtTime(f, t);
    if (f2) o.frequency.exponentialRampToValueAtTime(f2, t + dur);
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.start(t);
    o.stop(t + dur + 0.02);
  } catch (e) { /* áudio indisponível — silencioso */ }
}

function paintSoundBtn() {
  const b = $("#btn-sound");
  if (!b) return;
  b.classList.toggle("off", !soundOn);
  b.innerHTML = '<i data-lucide="' + (soundOn ? "volume-2" : "volume-x") + '"></i>';
  b.title = soundOn ? "Sons ligados (clique para desligar)" : "Sons desligados (clique para ligar)";
  icons();
}

function fmtRate(bps) {
  if (!bps) return "0 KB/s";
  const mb = bps / 1048576;
  return mb >= 1 ? mb.toFixed(1) + " MB/s" : Math.round(bps / 1024) + " KB/s";
}

function movieMeta(m) {
  const parts = [];
  if (m.rating) parts.push('<span class="match">' + Number(m.rating).toFixed(1) + "</span>");
  if (m.year) parts.push("<span>" + esc(m.year) + "</span>");
  if (m.runtime) parts.push('<span class="tag">' + esc(m.runtime) + " min</span>");
  if (m.rating) parts.push('<span class="tag">IMDb</span>');
  if (m.provider === "pirate") parts.push('<span class="tag pirate">Pirate Filmes</span>');
  return parts.join("");
}

/* ---------------------------------------------------------------- views */
function showView(view) {
  if (view !== currentView) beep("whoosh");
  currentView = view;
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $("#view-" + view).classList.remove("hidden");
  $$(".navlink").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  if (view === "list") startListPoll(); else stopListPoll();
  if (view === "favorites") renderFavorites();
  if (view === "categories") loadCategories();
  window.scrollTo(0, 0);
}

/* ---------------------------------------------------------------- home */
function skeletonHtml(n) {
  let h = '<div class="skel-row">';
  for (let i = 0; i < n; i++) h += '<div class="skel-card"></div>';
  return h + "</div>";
}

async function loadHome(silent) {
  if (!silent) {
    $("#home-loading").classList.remove("hidden");
    $("#home-error").classList.add("hidden");
    $("#hero").classList.add("hidden");
    $("#home-rows").innerHTML = skeletonHtml(14);
  }
  try {
    const data = await api("/api/catalog/home?limit=18");
    const rows = data.rows || {};
    if (!silent) $("#home-loading").classList.add("hidden");
    const trending = rows.trending || [];
    if (trending.length) {
      heroMovie = trending[0];
      renderHero(heroMovie);
    }
    const wrap = $("#home-rows");
    wrap.innerHTML = "";
    renderRow(wrap, "flame", "Em Alta", rows.trending || []);
    renderRow(wrap, "sparkles", "Lançamentos", rows.latest || []);
    renderRow(wrap, "trophy", "Top Avaliados", rows.top || []);
    renderRow(wrap, "anchor", "Pirate Filmes", rows.pirate || [], true);
    icons();
  } catch (e) {
    if (!silent) {
      $("#home-loading").classList.add("hidden");
      $("#home-error").classList.remove("hidden");
    }
  }
}

function renderHero(m) {
  $("#hero").classList.remove("hidden");
  $("#hero-bg").style.backgroundImage = m.background
    ? "url('" + m.background.replace(/'/g, "\\'") + "')" : "none";
  $("#hero-title").textContent = m.title_long || m.title;
  $("#hero-meta").innerHTML = movieMeta(m);
}

function posterHtml(m) {
  if (m.poster) {
    return '<img class="card-poster" loading="lazy" src="' + esc(m.poster) +
      '" alt="" onerror="this.outerHTML=fallbackPoster(this)">';
  }
  return fallbackPosterInline(m);
}

function fallbackPosterInline(m) {
  return '<div class="card-fallback"><i data-lucide="clapperboard"></i><span>' +
    esc(m.title || m.title_long || "?") + "</span></div>";
}

window.fallbackPoster = function (img) {
  const div = document.createElement("div");
  div.className = "card-fallback";
  div.innerHTML = '<i data-lucide="clapperboard"></i><span>' +
    esc(img.alt || img.dataset.title || "?") + "</span>";
  return div.outerHTML;
};

function cardMetaHtml(m) {
  return '<div class="card-meta">' +
    (m.rating ? '<span class="rate">' + Number(m.rating).toFixed(1) + "</span>" : "") +
    (m.year ? "<span>" + esc(m.year) + "</span>" : "") +
    (m.provider === "pirate" ? '<span class="prov-tag">PIRATE</span>' : "") +
    "</div>";
}

function fid(m) {
  return (m && (m.id || m.pirate_link || m.title_long || m.title)) || "";
}

function makeCard(m, idx) {
  const card = document.createElement("div");
  card.className = "card";
  card.dataset.fid = fid(m);
  if (typeof idx === "number") {
    card.style.animationDelay = Math.min(idx * 35, 700) + "ms";
  }
  card.innerHTML =
    posterHtml(m) +
    '<button class="card-fav' + (favIds.has(fid(m)) ? " on" : "") +
    '" title="Favoritar"><i data-lucide="heart"></i></button>' +
    '<button class="card-play" title="Assistir"><i data-lucide="play"></i></button>' +
    '<div class="card-info"><div class="card-title">' + esc(m.title || m.title_long) + "</div>" +
    cardMetaHtml(m) + "</div>";
  const img = card.querySelector("img.card-poster");
  if (img) { img.alt = m.title || ""; img.dataset.title = m.title || ""; }
  card.querySelector(".card-play").addEventListener("click", (ev) => {
    ev.stopPropagation();
    quickPlay(m);
  });
  card.querySelector(".card-fav").addEventListener("click", (ev) => {
    ev.stopPropagation();
    toggleFavorite(m);
  });
  card.addEventListener("click", () => openDetail(m));
  return card;
}

function renderRow(wrap, icon, title, movies, seeAll) {
  if (!movies || !movies.length) return;
  const row = document.createElement("div");
  row.className = "row";
  const id = "row-" + Math.random().toString(36).slice(2, 8);
  row.innerHTML =
    '<div class="row-head"><i data-lucide="' + icon + '"></i><h2>' + esc(title) + "</h2>" +
    (seeAll ? '<button class="btn btn-ghost btn-sm row-more">Ver tudo <i data-lucide="chevron-right"></i></button>' : "") +
    "</div>" +
    '<div class="row-scroll-wrap">' +
    '<button class="row-arrow left" data-dir="-1"><i data-lucide="chevron-left"></i></button>' +
    '<div class="row-scroll" id="' + id + '"></div>' +
    '<button class="row-arrow right" data-dir="1"><i data-lucide="chevron-right"></i></button>' +
    "</div>";
  const scroll = row.querySelector(".row-scroll");
  movies.forEach((m, i) => scroll.appendChild(makeCard(m, i)));
  const more = row.querySelector(".row-more");
  if (more) more.addEventListener("click", () => browsePirate());
  row.querySelectorAll(".row-arrow").forEach((btn) => {
    btn.addEventListener("click", () => {
      scroll.scrollBy({ left: Number(btn.dataset.dir) * scroll.clientWidth * 0.9, behavior: "smooth" });
    });
  });
  wrap.appendChild(row);
}

/* ---------------------------------------------------------------- detalhe */
async function ensureTorrents(m) {
  if ((m.torrents || []).length) return m.torrents;
  if (!m.pirate_link) return m.torrents || [];
  const data = await api("/api/pirate/post?url=" + encodeURIComponent(m.pirate_link));
  const mv = data.movie || {};
  m.torrents = mv.torrents || [];
  if (!m.title && mv.title) {
    m.title = mv.title;
    m.title_long = mv.title_long || mv.title;
  }
  if (!m.poster && mv.poster) m.poster = mv.poster;
  if (!m.trailer && mv.trailer) m.trailer = mv.trailer;
  if (!m.sinopse && mv.sinopse) m.sinopse = mv.sinopse;
  return m.torrents;
}

function renderTorrents(m, list) {
  list.innerHTML = "";
  const torrents = (m.torrents || []).slice().sort((a, b) => (b.seeds || 0) - (a.seeds || 0));
  if (!torrents.length) {
    list.innerHTML = '<div class="notice">Sem torrents listados para este título.</div>';
    return;
  }
  torrents.forEach((t) => {
    const row = document.createElement("div");
    row.className = "torrent-row";
    row.innerHTML =
      '<div class="q">' + esc(t.quality) + "<small>" + esc(t.type || "") + "</small></div>" +
      '<div class="sz">' + esc(t.size || "?") + "</div>" +
      '<div class="sd"><i data-lucide="arrow-up-circle"></i>' + esc(t.seeds || 0) + "</div>" +
      '<div class="grow"></div>' +
      '<button class="btn btn-primary btn-sm"><i data-lucide="play"></i> Assistir</button>';
    row.querySelector("button").addEventListener("click", () => {
      closeModal();
      playMagnet(t.magnet, m.title || m.title_long);
    });
    list.appendChild(row);
  });
  icons();
}

function renderModalExtras(m) {
  const synWrap = $("#mv-synopsis-wrap");
  if (m.sinopse) {
    $("#mv-synopsis").textContent = m.sinopse;
    synWrap.classList.remove("hidden");
  } else {
    synWrap.classList.add("hidden");
  }
  const slot = $("#mv-trailer-slot");
  slot.innerHTML = "";
  if (m.trailer) {
    const b = document.createElement("button");
    b.className = "btn btn-ghost btn-sm";
    b.innerHTML = '<i data-lucide="clapperboard"></i> Ver trailer';
    b.addEventListener("click", () => {
      slot.innerHTML = '<div class="mv-trailer"><div class="trailer-frame">' +
        '<iframe src="' + esc(m.trailer) +
        '" allow="autoplay; fullscreen" allowfullscreen></iframe></div></div>';
      beep("whoosh");
    });
    slot.appendChild(b);
  }
}

function updateModalFav() {
  const b = $("#mv-fav");
  if (!b || !currentMovie) return;
  const on = favIds.has(fid(currentMovie));
  b.classList.toggle("on", on);
  b.innerHTML = '<i data-lucide="heart"></i> ' + (on ? "Favoritado" : "Favoritar");
  icons();
}

function openDetail(m) {
  currentMovie = m;
  beep("blip");
  $("#mv-title").textContent = m.title_long || m.title;
  $("#mv-meta").innerHTML = movieMeta(m);
  $("#mv-poster").src = m.poster || "";
  $("#mv-poster").style.display = m.poster ? "" : "none";
  $("#mv-bg").style.backgroundImage = m.background
    ? "url('" + m.background.replace(/'/g, "\\'") + "')" : "none";
  $("#mv-genres").innerHTML = (m.genres || []).map((g) => '<span class="g">' + esc(g) + "</span>").join("");
  renderModalExtras(m);
  updateModalFav();
  const list = $("#mv-torrents");
  renderTorrents(m, list);
  if (m.provider === "pirate" && !(m.torrents || []).length && m.pirate_link) {
    list.innerHTML = '<div class="notice">Buscando magnets no Pirate Filmes...</div>';
    ensureTorrents(m)
      .then(() => {
        if (currentMovie !== m) return;
        renderTorrents(m, list);
        renderModalExtras(m);  // trailer/sinopse chegam junto do enrich
      })
      .catch(() => {
        if (currentMovie === m) {
          list.innerHTML = '<div class="notice">Falha ao buscar magnets. Feche e tente de novo.</div>';
        }
      });
  }
  const modal = $("#movie-modal");
  modal.classList.remove("closing");
  modal.classList.remove("hidden");
  icons();
}

function closeModal() {
  const el = $("#movie-modal");
  if (el.classList.contains("hidden")) return;
  beep("whoosh");
  el.classList.add("closing");
  setTimeout(() => {
    el.classList.add("hidden");
    el.classList.remove("closing");
  }, 200);
  currentMovie = null;
}

async function quickPlay(m) {
  let torrents = (m.torrents || []).slice().sort((a, b) => (b.seeds || 0) - (a.seeds || 0));
  if (!torrents.length && m.provider === "pirate") {
    try {
      torrents = (await ensureTorrents(m)).slice().sort((a, b) => (b.seeds || 0) - (a.seeds || 0));
    } catch (e) { /* cai no aviso abaixo */ }
  }
  if (!torrents.length) { toast("Sem torrents para este título.", "err"); return; }
  playMagnet(torrents[0].magnet, m.title || m.title_long);
}

/* ---------------------------------------------------------------- player */
async function playMagnet(magnet, name) {
  try {
    const data = await api("/api/torrents/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: magnet }),
    });
    toast("Torrent adicionado: " + (name || ""), "ok");
    openPlayer(data.torrent.info_hash, name || data.torrent.name || "");
  } catch (e) {
    toast("Erro ao adicionar torrent: " + e.message, "err");
  }
}

function openPlayer(ihex, name) {
  playerState = {
    ihex, name, fileIdx: -1, ready: false, tries: 0,
    files: [], subUrls: [], trackEls: [], lastSave: 0,
    errCount: 0, retryPos: 0, lastSubTry: 0, subIdx: {},
    audioTracks: [], audioSel: 0, audioDefault: 0, remuxed: false, tracksLoading: false,
    wired: false, abort: new AbortController(),
  };
  $("#player").classList.remove("hidden");
  patchSkinFullscreen();
  $("#player-name").textContent = name || ihex.slice(0, 12);
  $("#player-loading").classList.remove("hidden");
  $("#player-loading-text").textContent = "Baixando metadados do torrent...";
  $("#player-loading-fill").style.width = "0%";
  const video = $("#player-video");
  video.removeAttribute("src");
  $$("#player-video track").forEach((tr) => tr.remove());
  clearInterval(playerPoll);
  clearInterval(playerStatusPoll);
  playerPoll = setInterval(pollForPlayback, 2000);
  playerStatusPoll = setInterval(updatePlayerStatus, 2000);
  pollForPlayback();
}

function mainVideoIndex(info) {
  if (info.selected_file >= 0) return info.selected_file;
  let best = -1, bestSize = -1;
  (info.files || []).forEach((f) => {
    if (f.is_video && f.size > bestSize) { bestSize = f.size; best = f.index; }
  });
  return best;
}

async function pollForPlayback() {
  if (!playerState || playerState.ready) return;
  playerState.tries++;
  let info;
  try {
    const data = await api("/api/torrents/" + playerState.ihex);
    info = data.torrent;
  } catch (e) {
    $("#player-loading-text").textContent = "Erro: " + e.message;
    return;
  }
  $("#player-name").textContent = info.name || playerState.name;
  if (!info.has_metadata) {
    $("#player-loading-text").textContent =
      "Baixando metadados... (" + info.num_peers + " peers)";
    return;
  }
  const idx = mainVideoIndex(info);
  if (idx < 0) {
    $("#player-loading-text").textContent = "Nenhum arquivo de vídeo neste torrent.";
    return;
  }
  const pl = info.piece_length || 262144;
  const fsize = ((info.files || [])[idx] || {}).size || 0;
  const need = Math.min(fsize > 0 ? fsize : Infinity, Math.max(pl * 2, 6 * 1024 * 1024));
  const pct = Math.min(95, Math.round((info.total_done / Math.max(need, 1)) * 100));
  $("#player-loading-fill").style.width = pct + "%";
  if (info.total_done < need) {
    $("#player-loading-text").textContent =
      "Pré-buscando dados... " + pct + "% (" + fmtRate(info.download_rate) + ")";
    if (playerState.tries > 150) {
      $("#player-loading-text").textContent =
        "Demorou demais. Abra no VLC ou tente outro torrent.";
    }
    return;
  }
  playerState.ready = true;
  playerState.fileIdx = idx;
  playerState.files = info.files || [];
  clearInterval(playerPoll);
  const video = $("#player-video");
  const sig = playerState.abort.signal;
  video.src = "/stream/" + playerState.ihex + "/" + idx;
  video.play().catch(() => {});
  $("#player-loading").classList.add("hidden");
  wireVideoEvents(video, sig);
  loadSubtitles(info);
  loadPlayerTracks();
  video.addEventListener("error", () => {
    if (!playerState || !playerState.ready) return;
    playerState.errCount = (playerState.errCount || 0) + 1;
    if (video.currentTime > 2) playerState.retryPos = video.currentTime;
    if (playerState.errCount <= 2) toast("Falha na reprodução; tentando de novo...", "err");
    playerState.ready = false;
    clearInterval(playerPoll);
    const delay = Math.min(3000 * playerState.errCount, 15000);
    setTimeout(() => {
      if (!playerState || playerState.ready) return;
      pollForPlayback();
      playerPoll = setInterval(pollForPlayback, 2000);
    }, delay);
  }, { once: true, signal: sig });
}

async function updatePlayerStatus() {
  if (!playerState) return;
  try {
    const data = await api("/api/torrents/" + playerState.ihex);
    const t = data.torrent;
    const st = t.state === "seeding" || t.is_seeding ? "semeando" :
      t.paused ? "pausado" : t.state || "baixando";
    $("#player-status").textContent =
      st + " · " + t.progress.toFixed(1) + "% · " + fmtRate(t.download_rate) +
      " · " + t.num_seeds + " seeds";
  } catch (e) { /* silencioso */ }
}

/* ---- player: retomada de reprodução, legendas e eventos ---- */
function fmtTime(s) {
  s = Math.max(0, Math.floor(s || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  const p = (n) => String(n).padStart(2, "0");
  return (h ? h + ":" + p(m) : String(m)) + ":" + p(ss);
}

function resumeKey(ihex, idx) { return "znoxz-resume:" + ihex + ":" + idx; }

function saveResume() {
  if (!playerState || !playerState.ready) return;
  const video = $("#player-video");
  if (!video || !isFinite(video.duration) || video.duration <= 0) return;
  const t = video.currentTime;
  const key = resumeKey(playerState.ihex, playerState.fileIdx);
  try {
    if (t < 8 || t > video.duration - 12) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify({ t: t, d: video.duration, ts: Date.now() }));
  } catch (e) { /* storage cheio — sem retomada */ }
}

function loadResumeMeta() {
  if (!playerState || playerState.fileIdx < 0) return null;
  try {
    const raw = localStorage.getItem(resumeKey(playerState.ihex, playerState.fileIdx));
    if (!raw) return null;
    const r = JSON.parse(raw);
    if (!r || typeof r.t !== "number" || r.t <= 0) return null;
    if (r.ts && Date.now() - r.ts > 30 * 86400000) return null;  // expira em 30 dias
    return r;
  } catch (e) { return null; }
}

function wireVideoEvents(video, sig) {
  if (playerState.wired) return;
  playerState.wired = true;
  video.addEventListener("loadedmetadata", () => {
    if (!playerState || !playerState.ready) return;
    const rp = playerState.retryPos || 0;
    if (rp > 2 && isFinite(video.duration) && rp < video.duration - 5) {
      video.currentTime = rp;
      return;
    }
    const r = loadResumeMeta();
    if (r && r.t > 10 && isFinite(video.duration) && r.t < video.duration - 15) {
      video.currentTime = r.t;
      toast("Retomando de " + fmtTime(r.t), "ok");
    }
  }, { signal: sig });
  video.addEventListener("timeupdate", () => {
    if (!playerState || !playerState.ready) return;
    const now = Date.now();
    if (now - playerState.lastSave < 5000) return;
    playerState.lastSave = now;
    saveResume();
  }, { signal: sig });
  video.addEventListener("playing", () => {
    if (!playerState) return;
    playerState.errCount = 0;
    playerState.retryPos = 0;
  }, { signal: sig });
  video.addEventListener("pause", saveResume, { signal: sig });
  video.addEventListener("ended", () => {
    if (!playerState) return;
    try { localStorage.removeItem(resumeKey(playerState.ihex, playerState.fileIdx)); } catch (e) {}
  }, { signal: sig });
}

const SUB_RE = /\.(srt|vtt)$/i;

function srtToVtt(text) {
  let t = String(text).replace(/\r\n?/g, "\n").trim();
  if (/^WEBVTT/.test(t)) return t;
  t = t.replace(/(\d{1,2}:\d{2}:\d{2}),(\d{3})/g, "$1.$2");
  return "WEBVTT\n\n" + t + "\n";
}

function subLabelFromPath(path) {
  const base = String(path).split(/[\\/]/).pop() || String(path);
  const label = base.replace(/\.(srt|vtt)$/i, "").slice(0, 60).trim() || "Legenda";
  let lang = "";
  if (/(^|[^\w])(pt|por|pt-br|brazilian|portugues|legendado)([^\w]|$)/i.test(base)) lang = "pt";
  else if (/(^|[^\w])(en|eng|english)([^\w]|$)/i.test(base)) lang = "en";
  else if (/(^|[^\w])(es|spa|spanish|latino)([^\w]|$)/i.test(base)) lang = "es";
  return { label: label, lang: lang };
}

function decodeSubText(buf) {
  try { return new TextDecoder("utf-8", { fatal: true }).decode(buf); }
  catch (e) {
    try { return new TextDecoder("windows-1252").decode(buf); }
    catch (e2) { return new TextDecoder().decode(buf); }
  }
}

async function loadSubtitles(info) {
  const video = $("#player-video");
  if (!video || !playerState) return;
  const subs = (info.files || []).filter((f) => f && SUB_RE.test(f.path || "")).slice(0, 3);
  const now = Date.now();
  if (playerState.lastSubTry && now - playerState.lastSubTry < 20000) return;
  playerState.lastSubTry = now;
  for (const f of subs) {
    if (!playerState || !playerState.ready) return;
    if (playerState.subIdx && playerState.subIdx[f.index]) continue;
    try {
      const r = await fetch("/stream/" + playerState.ihex + "/" + f.index);
      if (!r.ok) continue;
      const ct = (r.headers.get("content-type") || "").toLowerCase();
      if (ct.indexOf("json") >= 0) continue;
      const text = decodeSubText(await r.arrayBuffer());
      if (!text || text.length < 8) continue;
      const url = URL.createObjectURL(new Blob([srtToVtt(text)], { type: "text/vtt" }));
      playerState.subUrls.push(url);
      const meta = subLabelFromPath(f.path);
      const tr = document.createElement("track");
      tr.kind = "subtitles";
      tr.label = meta.label;
      if (meta.lang) tr.srclang = meta.lang;
      tr.src = url;
      video.appendChild(tr);
      playerState.trackEls.push(tr);
      if (playerState.subIdx) playerState.subIdx[f.index] = true;
    } catch (e) { /* legenda individual falhou — segue o jogo */ }
  }
  preferPortugueseTrack();
}

/* ---- playerfix: trilhas de audio (remux) e legendas embutidas ---- */
function langName(l) {
  const c = String(l || "").toLowerCase();
  if (c.startsWith("pt") || c === "por") return "Português";
  if (c.startsWith("en") || c === "eng") return "Inglês";
  if (c.startsWith("es") || c === "spa") return "Espanhol";
  if (c.startsWith("fr") || c === "fre") return "Francês";
  if (c === "und" || !c) return "";
  return c.toUpperCase();
}
function subLangCode(l) {
  const c = String(l || "").toLowerCase();
  if (c.startsWith("pt") || c === "por") return "pt";
  if (c.startsWith("en") || c === "eng") return "en";
  if (c.startsWith("es") || c === "spa") return "es";
  if (c.startsWith("fr") || c === "fre") return "fr";
  return c.slice(0, 2);
}
function audioLabel(t) {
  const main = t.title || langName(t.lang) || ("Áudio " + (t.n + 1));
  const parts = [main];
  if (t.codec) parts.push(String(t.codec).toUpperCase());
  if (t.channels) parts.push(t.channels > 2 ? t.channels + ".0" : "2.0");
  return parts.join(" · ");
}
async function pollJob(key) {
  for (let i = 0; i < 900; i++) {
    if (!playerState) throw new Error("player fechado");
    const r = await api("/api/player/job/" + encodeURIComponent(key));
    if (r.state === "done") return r.url;
    if (r.state === "error") throw new Error(r.error || "falha no ffmpeg");
    await new Promise((res) => setTimeout(res, 800));
  }
  throw new Error("tempo esgotado preparando");
}
function preferPortugueseTrack() {
  const video = $("#player-video");
  if (!video || !video.textTracks) return;
  for (const t of video.textTracks) {
    if ((t.language || "").toLowerCase().startsWith("pt")) { try { t.mode = "showing"; } catch (e) {} return; }
  }
}
async function extractEmbeddedSub(s) {
  const video = $("#player-video");
  try {
    const r = await api("/api/player/extract-sub/" + playerState.ihex + "/" + playerState.fileIdx + "/" + s.n, { method: "POST" });
    if (!r.ok) return;
    const url = await pollJob(r.job);
    if (!playerState || !playerState.ready) return;
    const fr = await fetch(url);
    if (!fr.ok) return;
    const text = decodeSubText(await fr.arrayBuffer());
    if (!text || text.length < 8) return;
    const burl = URL.createObjectURL(new Blob([text], { type: "text/vtt" }));
    playerState.subUrls.push(burl);
    const tr = document.createElement("track");
    tr.kind = "subtitles";
    tr.label = (s.title || langName(s.lang) || ("Legenda " + (s.n + 1))) + " (embutida)";
    const lc = subLangCode(s.lang);
    if (lc) tr.srclang = lc;
    tr.src = burl;
    video.appendChild(tr);
    playerState.trackEls.push(tr);
    playerState.subIdx["emb" + s.stream] = true;
  } catch (e) { /* embutida falhou — externas seguem */ }
}
async function loadPlayerTracks() {
  if (!playerState || playerState.fileIdx < 0 || playerState.tracksLoading) return;
  playerState.tracksLoading = true;
  try {
    const r = await api("/api/player/tracks/" + playerState.ihex + "/" + playerState.fileIdx);
    if (!r || !r.ok || !playerState) return;
    playerState.audioTracks = r.audio || [];
    const def = playerState.audioTracks.find((t) => t.default);
    playerState.audioDefault = def ? def.n : 0;
    playerState.audioSel = playerState.audioDefault;
    if (playerState.audioTracks.length > 1) { showAudioMenu(); paintAudioMenu(); }
    const emb = (r.subtitles || []).filter((s) => s.text).slice(0, 4);
    for (const s of emb) {
      if (!playerState || !playerState.ready) return;
      if (playerState.subIdx["emb" + s.stream]) continue;
      await extractEmbeddedSub(s);
    }
    preferPortugueseTrack();
  } catch (e) { /* sem sonda de tracks — player segue como antes */ }
  finally { if (playerState) playerState.tracksLoading = false; }
}
function showAudioMenu() {
  const b = $("#btn-audio");
  if (b) b.classList.remove("hidden");
}
function paintAudioMenu() {
  const m = $("#audio-menu");
  if (!m || !playerState) return;
  m.innerHTML = "";
  (playerState.audioTracks || []).forEach((t) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = (t.n === playerState.audioSel ? "✓ " : "") + audioLabel(t);
    if (t.n === playerState.audioSel) btn.classList.add("active");
    btn.addEventListener("click", () => selectAudio(t.n));
    m.appendChild(btn);
  });
}
async function selectAudio(n) {
  const video = $("#player-video");
  const menu = $("#audio-menu");
  if (menu) menu.classList.add("hidden");
  if (!playerState || n === playerState.audioSel) return;
  const wasPlaying = !video.paused;
  const pos = video.currentTime || 0;
  const loading = $("#player-loading");
  const ltext = $("#player-loading-text");
  if (loading) loading.classList.remove("hidden");
  if (ltext) ltext.textContent = "Preparando áudio...";
  try {
    let src;
    if (n === playerState.audioDefault) {
      src = "/stream/" + playerState.ihex + "/" + playerState.fileIdx;
    } else {
      const r = await api("/api/player/remux/" + playerState.ihex + "/" + playerState.fileIdx + "/" + n, { method: "POST" });
      if (!r.ok) throw new Error(r.error || "falha ao preparar áudio");
      src = await pollJob(r.job);
    }
    if (!playerState) return;
    playerState.audioSel = n;
    playerState.remuxed = n !== playerState.audioDefault;
    paintAudioMenu();
    video.src = src;
    video.addEventListener("loadedmetadata", () => {
      try { if (pos > 1 && isFinite(video.duration) && pos < video.duration - 2) video.currentTime = pos; } catch (e) {}
      if (wasPlaying) video.play().catch(() => {});
      if (loading) loading.classList.add("hidden");
    }, { once: true });
  } catch (e) {
    toast("Áudio: " + e.message, "err");
    if (loading) loading.classList.add("hidden");
  }
}

/* ---- fullscreen real: em pywebview a janela inteira vira fullscreen (sem element
   fullscreen — preserva a barra de status/VLC/Fechar sob o video); no browser puro o
   fullscreen nativo do elemento continua valendo. ---- */
function winFsApi() {
  try {
    const a = window.pywebview && window.pywebview.api;
    return a && typeof a.set_window_fullscreen === "function" ? a : null;
  } catch (e) { return null; }
}
function paintFsBar(on) {
  const pl = document.querySelector("#player");
  if (pl) pl.classList.toggle("fs-on", !!on);
}
function winFsToggle(force) {
  const a = winFsApi();
  if (!a) return false;
  const want = force === undefined ? !window.__znoxzWinFs : !!force;
  window.__znoxzWinFs = want;
  paintFsBar(want);
  Promise.resolve(a.set_window_fullscreen(want)).catch(() => { window.__znoxzWinFs = !want; paintFsBar(!want); });
  return true;
}
function patchSkinFullscreen() {
  if (!winFsApi()) return;  // browser puro: mantem o fullscreen nativo do elemento
  try {
    const skin = document.querySelector("video-skin");
    const c = skin && skin.shadowRoot && skin.shadowRoot.querySelector("media-container");
    if (!c || c.__znoxzFsPatched) return;
    c.__znoxzFsPatched = true;
    c.requestFullscreen = function () { winFsToggle(); return Promise.resolve(); };
    c.exitFullscreen = function () { winFsToggle(false); return Promise.resolve(); };
  } catch (e) { /* skin ainda nao renderizada — tenta de novo no proximo openPlayer */ }
}
document.addEventListener("fullscreenchange", () => {
  try {
    const a = window.pywebview && window.pywebview.api;
    if (a && typeof a.set_window_fullscreen === "function") {
      Promise.resolve(a.set_window_fullscreen(!!document.fullscreenElement)).catch(() => {});
    }
  } catch (e) { /* sem pywebview — fullscreen fica só no conteúdo */ }
});

function closePlayer() {
  const video = $("#player-video");
  if (playerState) {
    saveResume();
    (playerState.trackEls || []).forEach((tr) => { try { tr.remove(); } catch (e) {} });
    (playerState.subUrls || []).forEach((u) => { try { URL.revokeObjectURL(u); } catch (e) {} });
    try { playerState.abort.abort(); } catch (e) {}
    if (document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
    if (window.__znoxzWinFs) winFsToggle(false);
  }
  video.pause();
  video.removeAttribute("src");
  video.load();
  clearInterval(playerPoll);
  clearInterval(playerStatusPoll);
  { const b = $("#btn-audio"); if (b) b.classList.add("hidden");
    const m = $("#audio-menu"); if (m) { m.classList.add("hidden"); m.innerHTML = ""; } }
  playerState = null;
  $("#player").classList.add("hidden");
}

async function playInVlc() {
  if (!playerState) return;
  try {
    await api("/api/vlc/play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ info_hash: playerState.ihex, file_idx: playerState.fileIdx }),
    });
    toast("VLC iniciado.", "ok");
  } catch (e) {
    toast("VLC: " + e.message, "err");
  }
}

/* ---------------------------------------------------------------- minha lista */
function startListPoll() {
  loadList();
  clearInterval(listPoll);
  listPoll = setInterval(loadList, 3000);
}
function stopListPoll() { clearInterval(listPoll); listPoll = null; }

function stateLabel(t) {
  if (t.state === "seeding" || t.is_seeding) return ["semeando", "st"];
  if (t.state === "inactive") return ["inativo", ""];
  if (t.paused) return ["pausado", ""];
  if (t.progress >= 100) return ["concluído", "st"];
  if (t.has_metadata) return ["baixando", "st"];
  return ["metadados...", ""];
}

async function loadList() {
  let data;
  try {
    data = await api("/api/torrents");
  } catch (e) { return; }
  const torrents = data.torrents || [];
  $("#list-empty").classList.toggle("hidden", torrents.length > 0);
  const grid = $("#list-grid");
  grid.innerHTML = "";
  torrents.forEach((t) => {
    const card = document.createElement("div");
    card.className = "list-card";
    const [label, cls] = stateLabel(t);
    card.innerHTML =
      "<h4>" + esc(t.name || t.info_hash.slice(0, 12)) + "</h4>" +
      '<div class="list-state"><span class="' + cls + '">' + esc(label) + "</span>" +
      "<span>" + t.progress.toFixed(1) + "%</span>" +
      (t.download_rate ? "<span>" + fmtRate(t.download_rate) + "</span>" : "") +
      "<span>" + t.num_seeds + " seeds</span></div>" +
      '<div class="progress"><div class="progress-fill" style="width:' + t.progress.toFixed(1) + '%"></div></div>' +
      '<div class="list-actions">' +
      '<button class="btn btn-primary btn-sm" data-act="play"><i data-lucide="play"></i> Play</button>' +
      (t.paused
        ? '<button class="btn btn-ghost btn-sm" data-act="resume"><i data-lucide="play-circle"></i></button>'
        : '<button class="btn btn-ghost btn-sm" data-act="pause"><i data-lucide="pause"></i></button>') +
      '<button class="btn btn-danger btn-sm" data-act="remove"><i data-lucide="trash-2"></i></button>' +
      "</div>";
    card.querySelectorAll("[data-act]").forEach((btn) => {
      btn.addEventListener("click", () => listAction(t.info_hash, btn.dataset.act));
    });
    grid.appendChild(card);
  });
  icons();
}

async function listAction(ihex, act) {
  try {
    if (act === "play") {
      const data = await api("/api/torrents/" + ihex);
      openPlayer(ihex, data.torrent.name || "");
      return;
    }
    await api("/api/torrents/" + ihex + "/" + act, { method: "POST" });
    loadList();
  } catch (e) {
    toast("Erro: " + e.message, "err");
  }
}

async function addMagnet() {
  const src = $("#magnet-input").value.trim();
  if (!src) { toast("Cole um magnet link.", "err"); return; }
  try {
    await api("/api/torrents/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: src }),
    });
    $("#magnet-input").value = "";
    toast("Torrent adicionado!", "ok");
    showView("list");
    loadList();
  } catch (e) {
    toast("Erro: " + e.message, "err");
  }
}

async function addTorrentFile(file) {
  const fd = new FormData();
  fd.append("file", file);
  try {
    await api("/api/torrents/add", { method: "POST", body: fd });
    toast("Torrent adicionado!", "ok");
    showView("list");
    loadList();
  } catch (e) {
    toast("Erro: " + e.message, "err");
  }
}

/* ---------------------------------------------------------------- busca */
function runSearch(q) {
  searchState = { q: q, page: 0, busy: false };
  showView("search");
  $("#search-q").textContent = q || "catálogo Pirate Filmes";
  $("#search-grid").innerHTML = "";
  $("#search-empty").classList.add("hidden");
  $("#search-notice").classList.add("hidden");
  $("#search-more-wrap").classList.add("hidden");
  $("#search-loading").classList.remove("hidden");
  api("/api/catalog/search?q=" + encodeURIComponent(q) + "&limit=24")
    .then((data) => {
      $("#search-loading").classList.add("hidden");
      const res = data.result || {};
      const movies = res.movies || [];
      if (res.notice) {
        $("#search-notice").textContent = res.notice;
        $("#search-notice").classList.remove("hidden");
      }
      $("#search-empty").classList.toggle("hidden", movies.length > 0);
      const grid = $("#search-grid");
      movies.forEach((m, i) => grid.appendChild(makeCard(m, i)));
      searchState.page = 1;
      if (movies.length >= 24) {
        $("#search-more").disabled = false;
        $("#search-more-wrap").classList.remove("hidden");
      }
      icons();
    })
    .catch((e) => {
      $("#search-loading").classList.add("hidden");
      $("#search-empty").classList.remove("hidden");
      $("#search-empty").querySelector("h2").textContent = "Erro na busca";
      $("#search-empty").querySelector("p").textContent = e.message;
    });
}

function doSearch() {
  const q = $("#search-input").value.trim();
  if (!q) return;
  runSearch(q);
}

function browsePirate() {
  runSearch("");
  $("#search-notice").textContent =
    "Catálogo completo do Pirate Filmes (filmes e séries dublados/legendados).";
  $("#search-notice").classList.remove("hidden");
}

function loadMore() {
  if (searchState.busy) return;
  searchState.busy = true;
  const btn = $("#search-more");
  btn.disabled = true;
  const next = searchState.page + 1;
  api("/api/catalog/search?q=" + encodeURIComponent(searchState.q) +
      "&limit=24&page=" + next)
    .then((data) => {
      const res = data.result || {};
      const movies = res.movies || [];
      const grid = $("#search-grid");
      movies.forEach((m, i) => grid.appendChild(makeCard(m, i)));
      icons();
      searchState.page = next;
      if (!movies.length) $("#search-more-wrap").classList.add("hidden");
    })
    .catch((e) => toast("Erro ao carregar mais: " + e.message, "err"))
    .finally(() => { searchState.busy = false; btn.disabled = false; });
}

/* ---------------------------------------------------------------- favoritos */
let favIds = new Set();

async function loadFavIds() {
  try {
    const data = await api("/api/favorites");
    favIds = new Set((data.favorites || []).map(fid));
  } catch (e) { /* endpoint indisponível — corações ficam off */ }
}

function paintCardFavs() {
  $$(".card").forEach((c) => {
    const b = c.querySelector(".card-fav");
    if (b) b.classList.toggle("on", favIds.has(c.dataset.fid));
  });
}

async function toggleFavorite(m) {
  const id = fid(m);
  if (!id) return;
  const on = favIds.has(id);
  try {
    if (on) {
      await api("/api/favorites?id=" + encodeURIComponent(id), { method: "DELETE" });
      favIds.delete(id);
      beep("buzz");
      toast("Removido dos favoritos.", "");
    } else {
      await api("/api/favorites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ movie: m }),
      });
      favIds.add(id);
      beep("chime");
      toast("Adicionado aos favoritos!", "ok");
    }
  } catch (e) {
    beep("buzz");
    toast("Erro nos favoritos: " + e.message, "err");
    return;
  }
  paintCardFavs();
  updateModalFav();
  if (currentView === "favorites") renderFavorites();
}

async function renderFavorites() {
  const grid = $("#fav-grid");
  const empty = $("#fav-empty");
  try {
    const data = await api("/api/favorites");
    const favs = data.favorites || [];
    empty.classList.toggle("hidden", favs.length > 0);
    grid.innerHTML = "";
    favs.forEach((m, i) => grid.appendChild(makeCard(m, i)));
    icons();
  } catch (e) {
    toast("Erro ao carregar favoritos: " + e.message, "err");
  }
}

/* ---------------------------------------------------------------- categorias */
const catState = { cat: null, page: 0, busy: false, loaded: false };

async function loadCategories() {
  const chips = $("#cat-chips");
  if (catState.loaded) return;
  chips.innerHTML = '<span class="notice">Carregando categorias...</span>';
  try {
    const data = await api("/api/catalog/categories");
    const cats = data.categories || [];
    chips.innerHTML = "";
    cats.slice(0, 40).forEach((c) => {
      const b = document.createElement("button");
      b.className = "chip";
      b.textContent = c.name + " (" + c.count + ")";
      b.dataset.cat = c.id;
      b.addEventListener("click", () => selectCategory(c.id, b));
      chips.appendChild(b);
    });
    catState.loaded = true;
    if (cats.length) selectCategory(cats[0].id, chips.firstChild);
  } catch (e) {
    chips.innerHTML = '<span class="notice">Categorias indisponíveis: ' +
      esc(e.message) + "</span>";
  }
}

async function fetchCategoryPage(page) {
  const url = "/api/catalog/category?cat=" + encodeURIComponent(catState.cat) +
    "&page=" + page;
  const data = await api(url);
  return data.movies || [];
}

function selectCategory(catId, btn) {
  if (catState.busy) return;
  $$("#cat-chips .chip").forEach((c) => c.classList.remove("active"));
  if (btn) btn.classList.add("active");
  catState.cat = catId;
  catState.page = 0;
  beep("tick");
  $("#cat-grid").innerHTML = "";
  $("#cat-empty").classList.add("hidden");
  $("#cat-more-wrap").classList.add("hidden");
  $("#cat-loading").classList.remove("hidden");
  catState.busy = true;
  fetchCategoryPage(1)
    .then((movies) => {
      $("#cat-loading").classList.add("hidden");
      $("#cat-empty").classList.toggle("hidden", movies.length > 0);
      const grid = $("#cat-grid");
      movies.forEach((m, i) => grid.appendChild(makeCard(m, i)));
      catState.page = 1;
      if (movies.length >= 24) $("#cat-more-wrap").classList.remove("hidden");
      icons();
    })
    .catch((e) => {
      $("#cat-loading").classList.add("hidden");
      toast("Erro na categoria: " + e.message, "err");
    })
    .finally(() => { catState.busy = false; });
}

function loadMoreCat() {
  if (catState.busy || !catState.cat) return;
  catState.busy = true;
  const btn = $("#cat-more");
  btn.disabled = true;
  const next = catState.page + 1;
  fetchCategoryPage(next)
    .then((movies) => {
      const grid = $("#cat-grid");
      movies.forEach((m, i) => grid.appendChild(makeCard(m, next * 24 + i)));
      icons();
      catState.page = next;
      if (!movies.length) $("#cat-more-wrap").classList.add("hidden");
    })
    .catch((e) => toast("Erro ao carregar mais: " + e.message, "err"))
    .finally(() => { catState.busy = false; btn.disabled = false; });
}

/* ------------------------------------------- refresh automático na abertura */
let upWasRunning = false;
let upPolls = 0;

function watchUpdates() {
  if (upPolls++ > 150) return;  // ~4 min de tolerância
  api("/api/updates/status")
    .then((st) => {
      const banner = $("#refresh-banner");
      if (st.running) {
        upWasRunning = true;
        banner.classList.remove("hidden");
      } else if (upWasRunning && st.done) {
        banner.classList.add("hidden");
        upWasRunning = false;
        toast("Catálogo atualizado!", "ok");
        beep("chime");
        if (currentView === "home") loadHome(true);  // re-render silencioso
        return;  // ciclo encerrado
      } else if (upWasRunning && st.error) {
        banner.classList.add("hidden");
        upWasRunning = false;
        return;
      }
      setTimeout(watchUpdates, 1500);
    })
    .catch(() => setTimeout(watchUpdates, 4000));
}

/* ------------------------------------------- update do app (GitHub) */
let updSeenVersion = "";
function watchAppUpdate() {
  api("/api/updates/status")
    .then((st) => {
      const au = st.app_update || {};
      const banner = $("#update-banner");
      if (!banner) return;
      const skipped = localStorage.getItem("znoxz-skip-version") || "";
      if (au.available && au.version && au.version !== skipped) {
        updSeenVersion = au.version;
        banner.classList.remove("hidden");
        $("#update-banner-text").textContent =
          "Nova versão " + au.version + " disponível (atual " + (au.current || "") + ")";
        const dl = st.app_download || {};
        const bd = $("#btn-update-download");
        const bi = $("#btn-update-install");
        if (dl.state === "downloading") {
          bd.textContent = "Baixando... " + (dl.progress || 0) + "%";
          bd.disabled = true;
        } else if (dl.state === "done") {
          bd.textContent = "Baixado ✓";
          bd.disabled = true;
          bi.disabled = false;
        } else if (dl.state === "error") {
          bd.textContent = "Baixar atualização";
          bd.disabled = false;
        }
      }
    })
    .catch(() => {});
  setTimeout(watchAppUpdate, 60000);
}

/* ---------------------------------------------------------------- boot */
function init() {
  icons();
  $("#nav-home").addEventListener("click", () => showView("home"));
  $$(".navlink").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  $("#hero-play").addEventListener("click", () => { if (heroMovie) quickPlay(heroMovie); });
  $("#hero-detail").addEventListener("click", () => { if (heroMovie) openDetail(heroMovie); });
  $("#btn-add-magnet").addEventListener("click", addMagnet);
  $("#magnet-input").addEventListener("keydown", (e) => { if (e.key === "Enter") addMagnet(); });
  $("#torrent-file").addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) addTorrentFile(e.target.files[0]);
    e.target.value = "";
  });
  $("#btn-player-close").addEventListener("click", closePlayer);
  $("#btn-vlc").addEventListener("click", playInVlc);
  $("#movie-modal").querySelectorAll("[data-close]").forEach((el) =>
    el.addEventListener("click", closeModal));
  $("#search-input").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(doSearch, 450);
  });
  $("#search-more").addEventListener("click", loadMore);
  $("#cat-more").addEventListener("click", loadMoreCat);
  $("#mv-fav").addEventListener("click", () => {
    if (currentMovie) toggleFavorite(currentMovie);
  });
  $("#btn-sound").addEventListener("click", () => {
    soundOn = !soundOn;
    localStorage.setItem("znoxz-sound", soundOn ? "1" : "0");
    paintSoundBtn();
    if (soundOn) beep("chime");
  });
  paintSoundBtn();
  $("#btn-audio").addEventListener("click", () => {
    const m = $("#audio-menu");
    if (m) m.classList.toggle("hidden");
  });
  patchSkinFullscreen();
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (document.fullscreenElement) return;  // browser sai do fullscreen primeiro
      if (!$("#player").classList.contains("hidden")) {
        if (window.__znoxzWinFs) { winFsToggle(false); return; }  // 1o Esc: sai do fullscreen da janela
        closePlayer();
      }
      else if (!$("#movie-modal").classList.contains("hidden")) closeModal();
    }
  });
  window.addEventListener("scroll", () => {
    $("#topbar").classList.toggle("scrolled", window.scrollY > 30);
  });
  if (!localStorage.getItem("znoxz-legal-ok")) {
    $("#legal-banner").classList.remove("hidden");
  }
  $("#legal-close").addEventListener("click", () => {
    $("#legal-banner").classList.add("hidden");
    localStorage.setItem("znoxz-legal-ok", "1");
  });
  $("#btn-update-download").addEventListener("click", async () => {
    try {
      await api("/api/updates/download-app", { method: "POST" });
      toast("Baixando atualização...", "ok");
    } catch (e) { toast("Atualização: " + e.message, "err"); }
  });
  $("#btn-update-install").addEventListener("click", async () => {
    try {
      await api("/api/updates/install-app", { method: "POST" });
      toast("Instalador aberto — o app vai fechar para atualizar.", "ok");
    } catch (e) { toast("Atualização: " + e.message, "err"); }
  });
  $("#btn-update-dismiss").addEventListener("click", () => {
    if (updSeenVersion) localStorage.setItem("znoxz-skip-version", updSeenVersion);
    $("#update-banner").classList.add("hidden");
  });
  loadFavIds().then(() => loadHome());
  watchUpdates();
  setTimeout(watchAppUpdate, 8000);
}

document.addEventListener("DOMContentLoaded", init);