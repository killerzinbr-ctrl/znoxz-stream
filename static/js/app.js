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
  return parts.join("");
}

/* ---------------------------------------------------------------- views */
function showView(view) {
  currentView = view;
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $("#view-" + view).classList.remove("hidden");
  $$(".navlink").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  if (view === "list") startListPoll(); else stopListPoll();
  window.scrollTo(0, 0);
}

/* ---------------------------------------------------------------- home */
async function loadHome() {
  $("#home-loading").classList.remove("hidden");
  $("#home-error").classList.add("hidden");
  $("#hero").classList.add("hidden");
  try {
    const data = await api("/api/catalog/home?limit=18");
    const rows = data.rows || {};
    $("#home-loading").classList.add("hidden");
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
    icons();
  } catch (e) {
    $("#home-loading").classList.add("hidden");
    $("#home-error").classList.remove("hidden");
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

function renderRow(wrap, icon, title, movies) {
  if (!movies || !movies.length) return;
  const row = document.createElement("div");
  row.className = "row";
  const id = "row-" + Math.random().toString(36).slice(2, 8);
  row.innerHTML =
    '<div class="row-head"><i data-lucide="' + icon + '"></i><h2>' + esc(title) + "</h2></div>" +
    '<div class="row-scroll-wrap">' +
    '<button class="row-arrow left" data-dir="-1"><i data-lucide="chevron-left"></i></button>' +
    '<div class="row-scroll" id="' + id + '"></div>' +
    '<button class="row-arrow right" data-dir="1"><i data-lucide="chevron-right"></i></button>' +
    "</div>";
  const scroll = row.querySelector(".row-scroll");
  movies.forEach((m) => {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML =
      posterHtml(m) +
      '<button class="card-play" title="Assistir"><i data-lucide="play"></i></button>' +
      '<div class="card-info"><div class="card-title">' + esc(m.title || m.title_long) + "</div>" +
      '<div class="card-meta">' + (m.rating ? '<span class="rate">' + Number(m.rating).toFixed(1) + "</span>" : "") +
      (m.year ? "<span>" + esc(m.year) + "</span>" : "") + "</div></div>";
    const img = card.querySelector("img.card-poster");
    if (img) { img.alt = m.title || ""; img.dataset.title = m.title || ""; }
    card.querySelector(".card-play").addEventListener("click", (ev) => {
      ev.stopPropagation();
      quickPlay(m);
    });
    card.addEventListener("click", () => openDetail(m));
    scroll.appendChild(card);
  });
  row.querySelectorAll(".row-arrow").forEach((btn) => {
    btn.addEventListener("click", () => {
      scroll.scrollBy({ left: Number(btn.dataset.dir) * scroll.clientWidth * 0.9, behavior: "smooth" });
    });
  });
  wrap.appendChild(row);
}

/* ---------------------------------------------------------------- detalhe */
function openDetail(m) {
  currentMovie = m;
  $("#mv-title").textContent = m.title_long || m.title;
  $("#mv-meta").innerHTML = movieMeta(m);
  $("#mv-poster").src = m.poster || "";
  $("#mv-poster").style.display = m.poster ? "" : "none";
  $("#mv-bg").style.backgroundImage = m.background
    ? "url('" + m.background.replace(/'/g, "\\'") + "')" : "none";
  $("#mv-genres").innerHTML = (m.genres || []).map((g) => '<span class="g">' + esc(g) + "</span>").join("");
  const list = $("#mv-torrents");
  list.innerHTML = "";
  const torrents = (m.torrents || []).slice().sort((a, b) => (b.seeds || 0) - (a.seeds || 0));
  if (!torrents.length) {
    list.innerHTML = '<div class="notice">Sem torrents listados para este título.</div>';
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
  $("#movie-modal").classList.remove("hidden");
  icons();
}

function closeModal() { $("#movie-modal").classList.add("hidden"); }

function quickPlay(m) {
  const torrents = (m.torrents || []).slice().sort((a, b) => (b.seeds || 0) - (a.seeds || 0));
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
  playerState = { ihex, name, fileIdx: -1, ready: false, tries: 0 };
  $("#player").classList.remove("hidden");
  $("#player-name").textContent = name || ihex.slice(0, 12);
  $("#player-loading").classList.remove("hidden");
  $("#player-loading-text").textContent = "Baixando metadados do torrent...";
  $("#player-loading-fill").style.width = "0%";
  const video = $("#player-video");
  video.removeAttribute("src");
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
  const need = pl * 2;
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
  clearInterval(playerPoll);
  const video = $("#player-video");
  video.src = "/stream/" + playerState.ihex + "/" + idx;
  video.play().catch(() => {});
  $("#player-loading").classList.add("hidden");
  video.addEventListener("error", () => {
    if (!playerState || !playerState.ready) return;
    toast("Falha na reprodução; tentando de novo...", "err");
    playerState.ready = false;
    playerPoll = setInterval(pollForPlayback, 3000);
  }, { once: true });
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

function closePlayer() {
  const video = $("#player-video");
  video.pause();
  video.removeAttribute("src");
  video.load();
  clearInterval(playerPoll);
  clearInterval(playerStatusPoll);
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
function doSearch() {
  const q = $("#search-input").value.trim();
  if (!q) return;
  showView("search");
  $("#search-q").textContent = q;
  $("#search-grid").innerHTML = "";
  $("#search-empty").classList.add("hidden");
  $("#search-notice").classList.add("hidden");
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
      movies.forEach((m) => {
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML =
          posterHtml(m) +
          '<button class="card-play" title="Assistir"><i data-lucide="play"></i></button>' +
          '<div class="card-info"><div class="card-title">' + esc(m.title || m.title_long) + "</div>" +
          '<div class="card-meta">' + (m.rating ? '<span class="rate">' + Number(m.rating).toFixed(1) + "</span>" : "") +
          (m.year ? "<span>" + esc(m.year) + "</span>" : "") + "</div></div>";
        const img = card.querySelector("img.card-poster");
        if (img) { img.alt = m.title || ""; img.dataset.title = m.title || ""; }
        card.querySelector(".card-play").addEventListener("click", (ev) => {
          ev.stopPropagation();
          quickPlay(m);
        });
        card.addEventListener("click", () => openDetail(m));
        grid.appendChild(card);
      });
      icons();
    })
    .catch((e) => {
      $("#search-loading").classList.add("hidden");
      $("#search-empty").classList.remove("hidden");
      $("#search-empty").querySelector("h2").textContent = "Erro na busca";
      $("#search-empty").querySelector("p").textContent = e.message;
    });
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
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!$("#player").classList.contains("hidden")) closePlayer();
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
  loadHome();
}

document.addEventListener("DOMContentLoaded", init);