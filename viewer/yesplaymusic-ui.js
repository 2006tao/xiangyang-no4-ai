const STORAGE_THEME_KEY = 'xiangyang_ypm_theme';
const ACCENTS = ['#f5b963', '#e87a4a', '#7cb8f7', '#9b8afb', '#34d399', '#f472b6'];

const DEFAULT_OFFLINE_NOTES = [
  { t: 0, text: '正在播放本地音频' },
  { t: 8, text: '点击上方按钮即可导入本地音乐文件离线播放' },
];

function fmtTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

export class YesPlayMusicApp {
  constructor(callbacks = {}) {
    this.callbacks = callbacks;

    this.audio = new Audio();
    this.audio.preload = 'metadata';
    this.audio.volume = 0.78;

    this.audioCtx = null;
    this.analyser = null;
    this.freqData = null;

    this.offlineTracks = [];
    this.queue = [];
    this.currentIndex = -1;
    this.currentTrack = null;
    this.playMode = 'repeat'; // 'repeat' | 'one' | 'shuffle'
    this.lyrics = DEFAULT_OFFLINE_NOTES;
    this.lastActiveLyric = -1;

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
      cameraBtn: document.getElementById('ypm-camera-btn'),
      themeToggle: document.getElementById('ypm-theme-toggle'),
      closeBtn: document.getElementById('ypm-close-btn'),
      navBtns: Array.from(document.querySelectorAll('.ypm-nav-btn')),
      tabs: Array.from(document.querySelectorAll('.ypm-tab')),
      playlists: document.getElementById('ypm-playlists'),

      fileInput: document.getElementById('ypm-file-input'),
      dirInput: document.getElementById('ypm-dir-input'),
      localList: document.getElementById('ypm-local-list'),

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
    let saved = 'dark';
    try { saved = localStorage.getItem(STORAGE_THEME_KEY) || 'dark'; } catch { /* ignore */ }
    this.setTheme(saved);
  }

  setTheme(mode) {
    const light = mode === 'light';
    this.el.window.classList.toggle('theme-light', light);
    this.el.window.classList.toggle('theme-dark', !light);
    this.el.themeToggle.textContent = light ? '☀️' : '🌙';
    try { localStorage.setItem(STORAGE_THEME_KEY, light ? 'light' : 'dark'); } catch { /* ignore */ }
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
    this.el.cameraBtn?.addEventListener('click', () => this.callbacks.onOpenCamera?.());
    this.el.themeToggle.addEventListener('click', () => {
      this.setTheme(this.el.window.classList.contains('theme-light') ? 'dark' : 'light');
    });

    this.el.navBtns.forEach((btn) => {
      btn.addEventListener('click', () => this.switchTab(btn.dataset.tab));
    });
    this.el.openLyrics.addEventListener('click', () => this.switchTab('lyrics'));

    this.el.playlists?.addEventListener('click', (e) => {
      const item = e.target.closest('.ypm-playlist-item');
      if (!item) return;
      this.switchTab('local');
    });

    // Local file & directory import
    this.el.fileInput.addEventListener('change', (e) => {
      if (e.target.files?.length) this.importLocalFiles(e.target.files);
      e.target.value = '';
    });
    this.el.dirInput?.addEventListener('change', (e) => {
      if (e.target.files?.length) this.importLocalFiles(e.target.files);
      e.target.value = '';
    });

    // Drag and Drop onto player window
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
  }

  closeUI() {
    this.isOpen = false;
    this.el.overlay.classList.remove('open');
    this.el.overlay.setAttribute('aria-hidden', 'true');
    this.el.miniPlayer.classList.remove('phone-open');
    setTimeout(() => {
      if (!this.isOpen) this.el.overlay.classList.add('hidden');
    }, 280);
  }

  switchTab(tab) {
    this.activeTab = tab === 'lyrics' ? 'lyrics' : 'local';
    this.el.navBtns.forEach((b) => b.classList.toggle('active', b.dataset.tab === this.activeTab));
    this.el.tabs.forEach((t) => t.classList.toggle('active', t.id === `tab-${this.activeTab}`));
  }

  _loadOfflineLibrary() {
    this.offlineTracks = [];
    this._renderTrackList(this.el.localList, this.offlineTracks);
    this._renderLyrics();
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
        album: file.webkitRelativePath ? file.webkitRelativePath.split('/')[0] : '本地音乐',
        mood: `${(file.size / 1048576).toFixed(1)} MB`,
        duration: 0,
        url,
        accent: ACCENTS[this.offlineTracks.length % ACCENTS.length],
        source: 'imported',
      };
      if (firstAddedIdx === -1) firstAddedIdx = this.offlineTracks.length;
      this.offlineTracks.push(track);
    });

    this._renderTrackList(this.el.localList, this.offlineTracks);
    if (firstAddedIdx !== -1) {
      this.playFromQueue(this.offlineTracks, firstAddedIdx);
    }
  }

  _renderTrackList(container, tracks) {
    container.innerHTML = '';
    if (!tracks.length) {
      container.innerHTML = '<div style="padding:26px;text-align:center;color:var(--y-muted);font-size:13px;">尚未导入本地音乐 · 点击上方“导入本地音乐文件”即可离线播放</div>';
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
        <div class="ypm-track-album">${escapeHtml(t.album || '本地离线')}</div>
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
    this._renderTrackList(this.el.localList, this.offlineTracks);
    this._ensureAudioContext();

    this.audio.src = track.url;
    this.lyrics = DEFAULT_OFFLINE_NOTES;
    this.lastActiveLyric = -1;
    this._renderLyrics();
    try {
      await this.audio.play();
      this.el.sourceBadge.textContent = '本地导入';
    } catch {
      // Autoplay policy guard
    }
    this._syncPlayState();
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
      el.style.backgroundImage = coverStyle;
      el.textContent = track.coverUrl ? '' : '♪';
    });

    this.el.artBg.style.backgroundImage = coverStyle;
    this.el.durTime.textContent = fmtTime(track.duration || 0);
    this.el.sourceBadge.textContent = '本地导入';
  }

  togglePlay() {
    if (!this.currentTrack) {
      if (this.offlineTracks.length) this.playFromQueue(this.offlineTracks, 0);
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
      title: t?.title || '未选择音乐',
      artist: t?.artist || '点击导入本地音乐',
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
