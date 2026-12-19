const API_BASE = (typeof window !== 'undefined' && (window.__XIANGYANG_EMBEDDED_API__ || new URLSearchParams(window.location.search).get('embedded') === '1'))
  ? window.location.origin
  : 'http://127.0.0.1:5174';
const STORAGE_COOKIE_KEY = 'xiangyang_netease_cookie';
const STORAGE_THEME_KEY = 'xiangyang_ypm_theme';
const ACCENTS = ['#f5b963', '#e87a4a', '#7cb8f7', '#9b8afb', '#34d399', '#f472b6'];

const DEFAULT_OFFLINE_NOTES = [
  { t: 0, text: '襄阳四中 · 至善四季校园原声' },
  { t: 6, text: '推开明德楼窗棂，微风吹过银杏树梢' },
  { t: 13, text: '戴上耳机，在 1:1 实景校园里自由漫步' },
  { t: 21, text: '随时按下 [M] 举起手机切换曲目或扫码登录网易云' },
  { t: 29, text: '支持直接拖入本地 .mp3 / .flac / .wav / .ogg / .m4a' },
  { t: 36, text: '追求卓越 · 崇尚科学' },
];

function fmtTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function parseLrc(lrcText) {
  if (!lrcText || typeof lrcText !== 'string') return [];
  const lines = lrcText.split(/\r?\n/);
  const out = [];
  const re = /\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]/g;
  for (const raw of lines) {
    const text = raw.replace(re, '').trim();
    if (!text) continue;
    let m;
    re.lastIndex = 0;
    while ((m = re.exec(raw)) !== null) {
      const min = Number(m[1]);
      const sec = Number(m[2]);
      const ms = m[3] ? Number(m[3].padEnd(3, '0')) : 0;
      out.push({ t: min * 60 + sec + ms / 1000, text });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}

function fetchWithTimeout(url, options = {}, timeoutMs = 2400) {
  const ctrl = new AbortController();
  const id = setTimeout(() => ctrl.abort(), timeoutMs);
  return fetch(url, { ...options, signal: ctrl.signal }).finally(() => clearTimeout(id));
}

function encodeRelativeAudioUrl(filenameOrUrl) {
  if (/^(https?:|blob:|data:)/i.test(filenameOrUrl)) return filenameOrUrl;
  if (filenameOrUrl.startsWith('../audio/')) {
    const file = filenameOrUrl.slice('../audio/'.length);
    return `../audio/${encodeURIComponent(decodeURIComponent(file))}`;
  }
  return filenameOrUrl;
}

export class YesPlayMusicApp {
  constructor(callbacks = {}) {
    this.callbacks = callbacks;

    this.audio = new Audio();
    this.audio.preload = 'metadata';
    this.audio.crossOrigin = 'anonymous';
    this.audio.volume = 0.78;

    this.audioCtx = null;
    this.analyser = null;
    this.freqData = null;

    this.offlineTracks = [];
    this.neteaseTracks = [];
    this.searchTracks = [];
    this.queue = [];
    this.currentIndex = -1;
    this.currentTrack = null;
    this.playMode = 'repeat'; // 'repeat' | 'one' | 'shuffle'
    this.lyrics = DEFAULT_OFFLINE_NOTES;
    this.lastActiveLyric = -1;

    this.cookie = localStorage.getItem(STORAGE_COOKIE_KEY) || '';
    this.userProfile = null;
    this.qrTimer = null;
    this.qrKey = '';
    this.serverOnline = false;
    this.isOpen = false;
    this.activeTab = 'local';

    this._cacheDom();
    this._restoreTheme();
    this._bindEvents();
    this._loadOfflineLibrary();
    this._startVisualizerLoop();
  }

  _cacheDom() {
    this.el = {
      overlay: document.getElementById('ypm-overlay'),
      backdrop: document.getElementById('ypm-backdrop'),
      window: document.getElementById('ypm-window'),
      artBg: document.getElementById('ypm-art-bg'),
      dropOverlay: document.getElementById('ypm-drop-overlay'),
      themeToggle: document.getElementById('ypm-theme-toggle'),
      closeBtn: document.getElementById('ypm-close-btn'),
      navBtns: Array.from(document.querySelectorAll('.ypm-nav-btn')),
      tabs: Array.from(document.querySelectorAll('.ypm-tab')),
      playlists: document.getElementById('ypm-playlists'),
      userCard: document.getElementById('ypm-user-card'),
      userAvatar: document.getElementById('ypm-user-avatar'),
      userName: document.getElementById('ypm-user-name'),
      logoutBtn: document.getElementById('ypm-logout-btn'),

      fileInput: document.getElementById('ypm-file-input'),
      dirInput: document.getElementById('ypm-dir-input'),
      localList: document.getElementById('ypm-local-list'),

      qrRefresh: document.getElementById('ypm-qr-refresh'),
      neteaseOffline: document.getElementById('ypm-netease-offline'),
      retryServer: document.getElementById('ypm-retry-server'),
      gotoLocal: document.getElementById('ypm-goto-local'),
      qrWrap: document.getElementById('ypm-netease-qr-wrap'),
      qrImg: document.getElementById('ypm-qr-img'),
      qrOverlayMsg: document.getElementById('ypm-qr-overlay-msg'),
      qrBadge: document.getElementById('ypm-qr-status-badge'),
      neteaseTracksWrap: document.getElementById('ypm-netease-tracks-wrap'),
      plCover: document.getElementById('ypm-pl-cover'),
      plTitle: document.getElementById('ypm-pl-title'),
      plMeta: document.getElementById('ypm-pl-meta'),
      neteaseList: document.getElementById('ypm-netease-list'),

      searchForm: document.getElementById('ypm-search-form'),
      searchInput: document.getElementById('ypm-search-input'),
      searchStatus: document.getElementById('ypm-search-status'),
      searchList: document.getElementById('ypm-search-list'),

      npCover: document.getElementById('ypm-np-cover'),
      npTitle: document.getElementById('ypm-np-title'),
      npArtist: document.getElementById('ypm-np-artist'),
      visualizer: document.getElementById('ypm-visualizer'),
      lyricsScroll: document.getElementById('ypm-lyrics-scroll'),

      seekWrap: document.getElementById('ypm-seek-wrap'),
      seekFill: document.getElementById('ypm-seek-fill'),
      seekThumb: document.getElementById('ypm-seek-thumb'),
      barCover: document.getElementById('ypm-bar-cover'),
      barTitle: document.getElementById('ypm-bar-title'),
      barArtist: document.getElementById('ypm-bar-artist'),
      openLyrics: document.getElementById('ypm-open-lyrics'),
      modeBtn: document.getElementById('ypm-mode-btn'),
      prevBtn: document.getElementById('ypm-prev-btn'),
      playBtn: document.getElementById('ypm-play-btn'),
      nextBtn: document.getElementById('ypm-next-btn'),
      curTime: document.getElementById('ypm-cur-time'),
      durTime: document.getElementById('ypm-dur-time'),
      muteBtn: document.getElementById('ypm-mute-btn'),
      volume: document.getElementById('ypm-volume'),
      sourceBadge: document.getElementById('ypm-source-badge'),

      miniPlayer: document.getElementById('mini-player'),
      miniCover: document.getElementById('mini-cover'),
      miniTitle: document.getElementById('mini-title'),
      miniArtist: document.getElementById('mini-artist'),
      miniEq: document.getElementById('mini-eq'),
      miniPrev: document.getElementById('mini-prev'),
      miniPlay: document.getElementById('mini-play'),
      miniNext: document.getElementById('mini-next'),
    };
  }

  _restoreTheme() {
    const saved = localStorage.getItem(STORAGE_THEME_KEY) || 'dark';
    this.setTheme(saved);
  }

  setTheme(mode) {
    const light = mode === 'light';
    this.el.window.classList.toggle('theme-light', light);
    this.el.window.classList.toggle('theme-dark', !light);
    this.el.themeToggle.textContent = light ? '☀️' : '🌙';
    localStorage.setItem(STORAGE_THEME_KEY, light ? 'light' : 'dark');
  }

  _ensureAudioContext() {
    if (this.audioCtx) {
      if (this.audioCtx.state === 'suspended') this.audioCtx.resume().catch(() => {});
      return;
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      this.audioCtx = new Ctx();
      const src = this.audioCtx.createMediaElementSource(this.audio);
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 128;
      this.analyser.smoothingTimeConstant = 0.82;
      src.connect(this.analyser);
      this.analyser.connect(this.audioCtx.destination);
      this.freqData = new Uint8Array(this.analyser.frequencyBinCount);
    } catch {
      this.analyser = null;
    }
  }

  _bindEvents() {
    this.el.closeBtn.addEventListener('click', () => this.callbacks.onRequestClose?.());
    this.el.backdrop.addEventListener('click', () => this.callbacks.onRequestClose?.());
    this.el.themeToggle.addEventListener('click', () => {
      this.setTheme(this.el.window.classList.contains('theme-light') ? 'dark' : 'light');
    });

    this.el.navBtns.forEach((btn) => {
      btn.addEventListener('click', () => this.switchTab(btn.dataset.tab));
    });
    this.el.openLyrics.addEventListener('click', () => this.switchTab('lyrics'));
    this.el.gotoLocal.addEventListener('click', () => this.switchTab('local'));
    this.el.retryServer.addEventListener('click', () => this._initNeteaseTab(true));
    this.el.qrRefresh.addEventListener('click', () => this._initNeteaseTab(true));
    this.el.logoutBtn.addEventListener('click', () => this._logoutNetease());

    this.el.playlists.addEventListener('click', (e) => {
      const item = e.target.closest('.ypm-playlist-item');
      if (!item) return;
      this.el.playlists.querySelectorAll('.ypm-playlist-item').forEach((el) => el.classList.remove('active'));
      item.classList.add('active');
      if (item.dataset.pl === 'offline') {
        this.switchTab('local');
      } else {
        this.switchTab('netease');
        this._loadNeteasePlaylist(item.dataset.pl, item.dataset.name, item.dataset.cover, item.dataset.count);
      }
    });

    // Local file & directory import
    this.el.fileInput.addEventListener('change', (e) => {
      if (e.target.files?.length) this.importLocalFiles(e.target.files);
      e.target.value = '';
    });
    this.el.dirInput.addEventListener('change', (e) => {
      if (e.target.files?.length) this.importLocalFiles(e.target.files);
      e.target.value = '';
    });

    // Drag and Drop onto YesPlayMusic window
    let dragDepth = 0;
    this.el.window.addEventListener('dragenter', (e) => {
      e.preventDefault();
      dragDepth++;
      this.el.dropOverlay.classList.remove('hidden');
    });
    this.el.window.addEventListener('dragover', (e) => e.preventDefault());
    this.el.window.addEventListener('dragleave', () => {
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) this.el.dropOverlay.classList.add('hidden');
    });
    this.el.window.addEventListener('drop', (e) => {
      e.preventDefault();
      dragDepth = 0;
      this.el.dropOverlay.classList.add('hidden');
      if (e.dataTransfer?.files?.length) {
        this.importLocalFiles(e.dataTransfer.files);
        this.switchTab('local');
      }
    });

    // Search
    this.el.searchForm.addEventListener('submit', (e) => {
      e.preventDefault();
      this._doSearch(this.el.searchInput.value.trim());
    });

    // Playback controls
    this.el.playBtn.addEventListener('click', () => this.togglePlay());
    this.el.prevBtn.addEventListener('click', () => this.prev());
    this.el.nextBtn.addEventListener('click', () => this.next());
    this.el.miniPlay.addEventListener('click', () => this.togglePlay());
    this.el.miniPrev.addEventListener('click', () => this.prev());
    this.el.miniNext.addEventListener('click', () => this.next());
    this.el.modeBtn.addEventListener('click', () => this.cycleMode());

    this.el.volume.addEventListener('input', () => {
      this.audio.volume = Number(this.el.volume.value);
      this.audio.muted = false;
      this._updateMuteIcon();
    });
    this.el.muteBtn.addEventListener('click', () => {
      this.audio.muted = !this.audio.muted;
      this._updateMuteIcon();
    });

    this.el.seekWrap.addEventListener('click', (e) => {
      const rect = this.el.seekWrap.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const dur = this.audio.duration || this.currentTrack?.duration || 0;
      if (dur > 0) this.audio.currentTime = ratio * dur;
    });

    // Audio element events
    this.audio.addEventListener('timeupdate', () => this._syncProgress());
    this.audio.addEventListener('loadedmetadata', () => {
      if (this.currentTrack && Number.isFinite(this.audio.duration)) {
        this.currentTrack.duration = this.audio.duration;
      }
      this._syncProgress();
    });
    this.audio.addEventListener('play', () => this._syncPlayState());
    this.audio.addEventListener('pause', () => this._syncPlayState());
    this.audio.addEventListener('ended', () => {
      if (this.playMode === 'one') {
        this.audio.currentTime = 0;
        this.audio.play().catch(() => {});
      } else {
        this.next();
      }
    });
    this.audio.addEventListener('error', () => {
      this.el.sourceBadge.textContent = '音频加载失败';
    });
  }

  _updateMuteIcon() {
    this.el.muteBtn.textContent = this.audio.muted || this.audio.volume === 0 ? '🔇' : (this.audio.volume < 0.5 ? '🔉' : '🔊');
  }

  openUI() {
    this.isOpen = true;
    this.el.overlay.classList.remove('hidden');
    this.el.overlay.setAttribute('aria-hidden', 'false');
    requestAnimationFrame(() => {
      this.el.overlay.classList.add('open');
    });
    this.el.miniPlayer.classList.add('phone-open');
    if (this.activeTab === 'netease' && !this.userProfile) {
      this._initNeteaseTab(false);
    }
  }

  closeUI() {
    this.isOpen = false;
    this.el.overlay.classList.remove('open');
    this.el.overlay.setAttribute('aria-hidden', 'true');
    this.el.miniPlayer.classList.remove('phone-open');
    this._stopQrPolling();
    setTimeout(() => {
      if (!this.isOpen) this.el.overlay.classList.add('hidden');
    }, 280);
  }

  switchTab(tab) {
    this.activeTab = tab;
    this.el.navBtns.forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
    this.el.tabs.forEach((t) => t.classList.toggle('active', t.id === `tab-${tab}`));
    if (tab === 'netease') {
      if (!this.userProfile) this._initNeteaseTab(false);
    } else {
      this._stopQrPolling();
    }
  }

  async _loadOfflineLibrary() {
    const loaded = [];
    // 1. Always load static offline manifest first (100% offline guaranteed)
    try {
      const resp = await fetch('../audio/manifest.json', { cache: 'no-store' });
      if (resp.ok) {
        const data = await resp.json();
        for (const t of data.tracks || []) {
          loaded.push({
            ...t,
            url: encodeRelativeAudioUrl(t.url || `../audio/${t.filename}`),
            source: 'offline',
          });
        }
      }
    } catch {
      // ignore if manifest missing
    }

    // 2. Optionally merge additional files from local music-server if running
    try {
      const resp = await fetchWithTimeout(`${API_BASE}/api/local-tracks`, {}, 1400);
      if (resp.ok) {
        this.serverOnline = true;
        const data = await resp.json();
        const existingNames = new Set(loaded.map((t) => t.filename));
        for (const t of data.tracks || []) {
          if (!existingNames.has(t.filename)) {
            loaded.push({
              ...t,
              url: t.relativeUrl || t.url,
              source: 'offline',
            });
          }
        }
      }
    } catch {
      this.serverOnline = false;
    }

    this.offlineTracks = loaded;
    this._renderTrackList(this.el.localList, this.offlineTracks, 'local');

    if (this.offlineTracks.length > 0 && !this.currentTrack) {
      this.queue = [...this.offlineTracks];
      this.currentIndex = 0;
      this._setTrackVisuals(this.offlineTracks[0]);
      this.audio.src = this.offlineTracks[0].url;
      this._renderLyrics();
    }
  }

  importLocalFiles(fileList) {
    const validRe = /\.(mp3|flac|wav|ogg|m4a|aac|webm)$/i;
    const files = Array.from(fileList).filter((f) => f.type.startsWith('audio/') || validRe.test(f.name));
    if (!files.length) return;

    let firstAddedIdx = -1;
    files.forEach((file) => {
      const url = URL.createObjectURL(file);
      const cleanName = file.name.replace(/\.[^.]+$/, '');
      const track = {
        id: `import-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        title: cleanName,
        artist: '本地导入音频',
        album: file.webkitRelativePath ? file.webkitRelativePath.split('/')[0] : '本地文件夹',
        mood: `${(file.size / 1048576).toFixed(1)} MB`,
        duration: 0,
        url,
        accent: ACCENTS[(this.offlineTracks.length) % ACCENTS.length],
        source: 'imported',
      };
      if (firstAddedIdx === -1) firstAddedIdx = this.offlineTracks.length;
      this.offlineTracks.push(track);
    });

    this._renderTrackList(this.el.localList, this.offlineTracks, 'local');
    if (firstAddedIdx !== -1) {
      this.playFromQueue(this.offlineTracks, firstAddedIdx);
    }
  }

  _renderTrackList(container, tracks, listKind) {
    container.innerHTML = '';
    if (!tracks.length) {
      container.innerHTML = '<div style="padding:26px;text-align:center;color:var(--y-muted);font-size:13px;">暂无曲目</div>';
      return;
    }
    tracks.forEach((t, idx) => {
      const row = document.createElement('div');
      const isActive = this.currentTrack && this.currentTrack.id === t.id;
      row.className = `ypm-track${isActive ? ' active' : ''}`;
      const coverStyle = t.coverUrl
        ? `background-image:url('${t.coverUrl}')`
        : `background:linear-gradient(135deg, ${t.accent || '#f5b963'}, #335eea)`;
      row.innerHTML = `
        <div class="ypm-track-cover" style="${coverStyle}">${t.coverUrl ? '' : '♪'}</div>
        <div>
          <div class="ypm-track-title">${escapeHtml(t.title)}</div>
          <div class="ypm-track-sub">${escapeHtml(t.artist)}${t.mood ? ` · ${escapeHtml(t.mood)}` : ''}</div>
        </div>
        <div class="ypm-track-album">${escapeHtml(t.album || (listKind === 'local' ? '本地离线' : '网易云音乐'))}</div>
        <div class="ypm-track-dur">${t.duration ? fmtTime(t.duration) : '--:--'}</div>
      `;
      row.addEventListener('click', () => this.playFromQueue(tracks, idx));
      container.appendChild(row);
    });
  }

  async playFromQueue(list, index) {
    if (!list || !list[index]) return;
    this.queue = list;
    this.currentIndex = index;
    const track = list[index];
    this._setTrackVisuals(track);
    this._refreshActiveRows();
    this._ensureAudioContext();

    if (track.source === 'netease') {
      this.el.sourceBadge.textContent = '网易云解析中…';
      try {
        const q = new URLSearchParams({ id: String(track.id) });
        if (this.cookie) q.set('cookie', this.cookie);
        const resp = await fetchWithTimeout(`${API_BASE}/api/song/url?${q}`, {}, 5000);
        const data = await resp.json();
        if (!data?.url) {
          this.el.sourceBadge.textContent = '版权/VIP 受限';
          return;
        }
        const proxied = `${API_BASE}/api/audio-proxy?url=${encodeURIComponent(data.url)}`;
        this.audio.src = proxied;
        await this.audio.play();
        this.el.sourceBadge.textContent = '网易云在线';
        this._fetchLyrics(track.id);
      } catch {
        this.el.sourceBadge.textContent = '播放失败';
      }
    } else {
      this.audio.src = track.url;
      this.lyrics = DEFAULT_OFFLINE_NOTES;
      this.lastActiveLyric = -1;
      this._renderLyrics();
      try {
        await this.audio.play();
        this.el.sourceBadge.textContent = track.source === 'imported' ? '本地导入' : '本地离线';
      } catch {
        // Autoplay policy guard
      }
    }
    this._syncPlayState();
  }

  async _fetchLyrics(songId) {
    try {
      const resp = await fetchWithTimeout(`${API_BASE}/api/lyric?id=${encodeURIComponent(songId)}`, {}, 4000);
      const data = await resp.json();
      const parsed = parseLrc(data?.lrc || '');
      this.lyrics = parsed.length ? parsed : [{ t: 0, text: '纯音乐，请静心欣赏' }];
    } catch {
      this.lyrics = [{ t: 0, text: '暂无歌词' }];
    }
    this.lastActiveLyric = -1;
    this._renderLyrics();
  }

  _renderLyrics() {
    this.el.lyricsScroll.innerHTML = '';
    this.lyrics.forEach((line, idx) => {
      const div = document.createElement('div');
      div.className = 'lyric-line';
      div.dataset.idx = String(idx);
      div.textContent = line.text;
      div.addEventListener('click', () => {
        if (this.audio.duration) this.audio.currentTime = Math.min(line.t, this.audio.duration);
      });
      this.el.lyricsScroll.appendChild(div);
    });
  }

  _setTrackVisuals(track) {
    this.currentTrack = track;
    const coverStyle = track.coverUrl
      ? `url('${track.coverUrl}')`
      : `linear-gradient(135deg, ${track.accent || '#f5b963'}, #335eea)`;

    this.el.barTitle.textContent = track.title;
    this.el.barArtist.textContent = track.artist;
    this.el.miniTitle.textContent = track.title;
    this.el.miniArtist.textContent = track.artist;
    this.el.npTitle.textContent = track.title;
    this.el.npArtist.textContent = `${track.artist}${track.album ? ` · ${track.album}` : ''}`;

    [this.el.barCover, this.el.miniCover, this.el.npCover].forEach((el) => {
      if (track.coverUrl) {
        el.style.backgroundImage = coverStyle;
        el.textContent = '';
      } else {
        el.style.backgroundImage = coverStyle;
        el.textContent = '♪';
      }
    });

    this.el.artBg.style.backgroundImage = coverStyle;
    this.el.durTime.textContent = fmtTime(track.duration || 0);
    this.el.sourceBadge.textContent =
      track.source === 'netease' ? '网易云在线' : (track.source === 'imported' ? '本地导入' : '本地离线');
  }

  _refreshActiveRows() {
    this._renderTrackList(this.el.localList, this.offlineTracks, 'local');
    if (this.neteaseTracks.length) this._renderTrackList(this.el.neteaseList, this.neteaseTracks, 'netease');
    if (this.searchTracks.length) this._renderTrackList(this.el.searchList, this.searchTracks, 'search');
  }

  togglePlay() {
    if (!this.currentTrack && this.offlineTracks.length) {
      this.playFromQueue(this.offlineTracks, 0);
      return;
    }
    this._ensureAudioContext();
    if (this.audio.paused) {
      this.audio.play().catch(() => {});
    } else {
      this.audio.pause();
    }
  }

  prev() {
    if (!this.queue.length) return;
    const nextIdx = (this.currentIndex - 1 + this.queue.length) % this.queue.length;
    this.playFromQueue(this.queue, nextIdx);
  }

  next() {
    if (!this.queue.length) return;
    let nextIdx;
    if (this.playMode === 'shuffle' && this.queue.length > 1) {
      nextIdx = (this.currentIndex + 1 + Math.floor(Math.random() * (this.queue.length - 1))) % this.queue.length;
    } else {
      nextIdx = (this.currentIndex + 1) % this.queue.length;
    }
    this.playFromQueue(this.queue, nextIdx);
  }

  cycleMode() {
    const order = ['repeat', 'one', 'shuffle'];
    const labels = { repeat: '🔁', one: '🔂', shuffle: '🔀' };
    this.playMode = order[(order.indexOf(this.playMode) + 1) % order.length];
    this.el.modeBtn.textContent = labels[this.playMode];
  }

  _syncPlayState() {
    const playing = !this.audio.paused;
    this.el.playBtn.textContent = playing ? '⏸' : '▶';
    this.el.miniPlay.textContent = playing ? '⏸' : '▶';
    this.el.miniCover.classList.toggle('playing', playing);
    this.el.miniEq.classList.toggle('playing', playing);
  }

  _syncProgress() {
    const cur = this.audio.currentTime || 0;
    const dur = this.audio.duration || this.currentTrack?.duration || 0;
    const pct = dur > 0 ? Math.min(100, (cur / dur) * 100) : 0;
    this.el.seekFill.style.width = `${pct}%`;
    this.el.seekThumb.style.left = `${pct}%`;
    this.el.curTime.textContent = fmtTime(cur);
    this.el.durTime.textContent = fmtTime(dur);

    // Sync active scrolling lyric
    if (this.lyrics.length) {
      let active = 0;
      for (let i = 0; i < this.lyrics.length; i++) {
        if (this.lyrics[i].t <= cur + 0.15) active = i;
        else break;
      }
      if (active !== this.lastActiveLyric) {
        this.lastActiveLyric = active;
        const lines = this.el.lyricsScroll.querySelectorAll('.lyric-line');
        lines.forEach((el, i) => el.classList.toggle('active', i === active));
        lines[active]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }
  }

  // -------------------------------------------------------------------------
  // Real NetEase Cloud Music QR Login + Playlists + Search
  // -------------------------------------------------------------------------
  async _initNeteaseTab(forceNewQr) {
    this._stopQrPolling();
    this.el.neteaseOffline.classList.add('hidden');
    try {
      const h = await fetchWithTimeout(`${API_BASE}/api/health`, {}, 2200);
      if (!h.ok) throw new Error('offline');
      this.serverOnline = true;
    } catch {
      this.serverOnline = false;
      this.el.neteaseOffline.classList.remove('hidden');
      this.el.qrWrap.classList.add('hidden');
      this.el.neteaseTracksWrap.classList.add('hidden');
      return;
    }

    if (this.cookie && !forceNewQr) {
      const ok = await this._restoreNeteaseSession();
      if (ok) return;
    }
    this._startQrLogin();
  }

  async _restoreNeteaseSession() {
    try {
      const r = await fetchWithTimeout(`${API_BASE}/api/login/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cookie: this.cookie }),
      }, 4500);
      const data = await r.json();
      if (data?.loggedIn && data.uid) {
        this.userProfile = data;
        this._renderLoggedInUser();
        await this._loadUserPlaylists(data.uid);
        this.el.qrWrap.classList.add('hidden');
        this.el.neteaseTracksWrap.classList.remove('hidden');
        return true;
      }
    } catch {
      // Fall through to QR login
    }
    return false;
  }

  async _startQrLogin() {
    this.el.qrWrap.classList.remove('hidden');
    this.el.neteaseTracksWrap.classList.add('hidden');
    this.el.qrOverlayMsg.classList.add('hidden');
    this.el.qrBadge.className = 'qr-badge';
    this.el.qrBadge.textContent = '正在获取真实网易云二维码…';

    try {
      const kr = await fetchWithTimeout(`${API_BASE}/api/login/qr/key`, {}, 5000);
      const kd = await kr.json();
      if (!kd?.unikey) throw new Error('No unikey');
      this.qrKey = kd.unikey;

      const cr = await fetchWithTimeout(`${API_BASE}/api/login/qr/create?key=${encodeURIComponent(this.qrKey)}`, {}, 5000);
      const cd = await cr.json();
      if (!cd?.qrimg) throw new Error('No qrimg');

      this.el.qrImg.src = cd.qrimg;
      this.el.qrBadge.textContent = '请使用网易云音乐 App 扫码';
      this._pollQrStatus();
    } catch {
      this.el.qrBadge.className = 'qr-badge warn';
      this.el.qrBadge.textContent = '二维码获取失败，请点击刷新';
    }
  }

  _stopQrPolling() {
    if (this.qrTimer) {
      clearInterval(this.qrTimer);
      this.qrTimer = null;
    }
  }

  _pollQrStatus() {
    this._stopQrPolling();
    this.qrTimer = setInterval(async () => {
      if (!this.qrKey || !this.isOpen || this.activeTab !== 'netease') return;
      try {
        const r = await fetchWithTimeout(`${API_BASE}/api/login/qr/check?key=${encodeURIComponent(this.qrKey)}`, {}, 4500);
        const d = await r.json();
        if (d.code === 800) {
          this.el.qrBadge.className = 'qr-badge warn';
          this.el.qrBadge.textContent = '二维码已过期，请刷新';
          this.el.qrOverlayMsg.textContent = '二维码已过期\n点击右上角刷新';
          this.el.qrOverlayMsg.classList.remove('hidden');
          this._stopQrPolling();
        } else if (d.code === 801) {
          this.el.qrBadge.className = 'qr-badge';
          this.el.qrBadge.textContent = '请使用网易云音乐 App 扫码';
        } else if (d.code === 802) {
          this.el.qrBadge.className = 'qr-badge warn';
          this.el.qrBadge.textContent = '已扫码，请在手机端确认登录';
          this.el.qrOverlayMsg.textContent = '扫码成功\n请在手机端点击确认';
          this.el.qrOverlayMsg.classList.remove('hidden');
        } else if (d.code === 803) {
          this._stopQrPolling();
          this.cookie = d.cookie || '';
          localStorage.setItem(STORAGE_COOKIE_KEY, this.cookie);
          this.el.qrBadge.className = 'qr-badge ok';
          this.el.qrBadge.textContent = '登录成功！正在同步歌单…';
          await this._restoreNeteaseSession();
        }
      } catch {
        // transient network error, keep polling
      }
    }, 2200);
  }

  _renderLoggedInUser() {
    if (!this.userProfile) return;
    this.el.userCard.classList.remove('hidden');
    this.el.userName.textContent = this.userProfile.nickname || `UID ${this.userProfile.uid}`;
    this.el.userAvatar.src = this.userProfile.avatarUrl || '';
  }

  _logoutNetease() {
    this.cookie = '';
    this.userProfile = null;
    localStorage.removeItem(STORAGE_COOKIE_KEY);
    this.el.userCard.classList.add('hidden');
    this.el.playlists.querySelectorAll('[data-pl]:not([data-pl="offline"])').forEach((n) => n.remove());
    this._startQrLogin();
  }

  async _loadUserPlaylists(uid) {
    try {
      const q = new URLSearchParams({ uid: String(uid) });
      if (this.cookie) q.set('cookie', this.cookie);
      const r = await fetchWithTimeout(`${API_BASE}/api/user/playlist?${q}`, {}, 5000);
      const d = await r.json();
      const pls = d.playlist || [];
      this.el.playlists.querySelectorAll('[data-pl]:not([data-pl="offline"])').forEach((n) => n.remove());
      pls.forEach((p, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `ypm-playlist-item${idx === 0 ? ' active' : ''}`;
        btn.dataset.pl = String(p.id);
        btn.dataset.name = p.name;
        btn.dataset.cover = p.coverImgUrl || '';
        btn.dataset.count = String(p.trackCount || 0);
        btn.innerHTML = `<span class="pl-dot" style="background:#5b8cff"></span><span class="pl-name">${escapeHtml(p.name)}</span>`;
        this.el.playlists.appendChild(btn);
      });
      if (pls.length > 0) {
        const p0 = pls[0];
        this._loadNeteasePlaylist(p0.id, p0.name, p0.coverImgUrl, p0.trackCount);
      }
    } catch {
      // ignore
    }
  }

  async _loadNeteasePlaylist(id, name, cover, count) {
    this.el.qrWrap.classList.add('hidden');
    this.el.neteaseTracksWrap.classList.remove('hidden');
    this.el.plTitle.textContent = name || '云端歌单';
    this.el.plMeta.textContent = `正在加载曲目（共 ${count || '?'} 首）…`;
    if (cover) this.el.plCover.src = cover;
    try {
      const q = new URLSearchParams({ id: String(id), limit: '50' });
      if (this.cookie) q.set('cookie', this.cookie);
      const r = await fetchWithTimeout(`${API_BASE}/api/playlist/track/all?${q}`, {}, 6000);
      const d = await r.json();
      this.neteaseTracks = (d.songs || []).map((s, i) => ({
        ...s,
        accent: ACCENTS[i % ACCENTS.length],
        source: 'netease',
      }));
      this.el.plMeta.textContent = `已加载 ${this.neteaseTracks.length} 首云端曲目`;
      this._renderTrackList(this.el.neteaseList, this.neteaseTracks, 'netease');
    } catch {
      this.el.plMeta.textContent = '歌单加载失败';
    }
  }

  async _doSearch(keywords) {
    if (!keywords) return;
    this.el.searchStatus.textContent = `正在搜索 “${keywords}”…`;
    try {
      const q = new URLSearchParams({ keywords, limit: '25' });
      if (this.cookie) q.set('cookie', this.cookie);
      const r = await fetchWithTimeout(`${API_BASE}/api/search?${q}`, {}, 5000);
      const d = await r.json();
      this.searchTracks = (d.songs || []).map((s, i) => ({
        ...s,
        accent: ACCENTS[i % ACCENTS.length],
        source: 'netease',
      }));
      this.el.searchStatus.textContent = `找到 ${this.searchTracks.length} 首结果`;
      this._renderTrackList(this.el.searchList, this.searchTracks, 'search');
    } catch {
      this.el.searchStatus.textContent = '未连接本地网易云服务（请运行 bash music-server/start.sh），或切换至“本地离线音乐”。';
    }
  }

  _startVisualizerLoop() {
    const canvas = this.el.visualizer;
    const ctx = canvas.getContext('2d');
    const draw = () => {
      requestAnimationFrame(draw);
      if (!this.isOpen || this.activeTab !== 'lyrics') return;
      const W = canvas.width;
      const H = canvas.height;
      ctx.clearRect(0, 0, W, H);
      const spec = this.getSpectrum();
      const bars = 28;
      const bw = W / bars;
      const playing = !this.audio.paused;
      const t = performance.now() * 0.004;
      for (let i = 0; i < bars; i++) {
        let v = 0.08;
        if (playing) {
          if (spec) v = Math.max(0.1, spec[Math.floor((i / bars) * spec.length * 0.65)] / 255);
          else v = 0.25 + 0.6 * Math.abs(Math.sin(t + i * 0.45));
        }
        const bh = Math.max(4, v * (H - 10));
        ctx.fillStyle = i % 2 ? '#60a5fa' : (this.currentTrack?.accent || '#f5b963');
        ctx.fillRect(i * bw + 2, H - bh - 4, bw - 4, bh);
      }
    };
    requestAnimationFrame(draw);
  }

  getSpectrum() {
    if (!this.analyser || !this.freqData || this.audio.paused) return null;
    this.analyser.getByteFrequencyData(this.freqData);
    return this.freqData;
  }

  getState() {
    const t = this.currentTrack;
    return {
      title: t?.title || '晴日课间钢琴曲',
      artist: t?.artist || '襄阳四中校园原声',
      album: t?.album || '',
      coverUrl: t?.coverUrl || '',
      accent: t?.accent || '#f5b963',
      playing: !this.audio.paused,
      currentTime: this.audio.currentTime || 0,
      duration: this.audio.duration || t?.duration || 0,
      spectrum: this.getSpectrum(),
    };
  }
}

function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}
