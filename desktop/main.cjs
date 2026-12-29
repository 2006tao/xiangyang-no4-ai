/**
 * Electron Desktop Main Process — 湖北省襄阳四中 3D 实时第一人称校园漫游与随身听歌
 *
 * Starts a single self-contained local Express server (ephemeral port on 127.0.0.1) serving:
 *   - /viewer/*  (100% offline Three.js walkthrough + 3D smartphone music player & camera)
 *   - /export/*  (campus_normal.glb + teleport_points.json)
 *   - /api/*     (live NetEase Cloud Music QR login, playlists, search, lyrics & audio-proxy)
 */
const { app, BrowserWindow, shell } = require('electron');
const express = require('express');
const cors = require('cors');
const fs = require('node:fs');
const path = require('node:path');
const { Readable } = require('node:stream');
const api = require('@neteasecloudmusicapienhanced/api');

// Keep hardware WebGL acceleration active on Linux/Windows laptops instead of falling back to software rasterizer
app.commandLine.appendSwitch('ignore-gpu-blocklist');

const AUDIO_EXTS = new Set(['.mp3', '.wav', '.flac', '.ogg', '.m4a']);
const MIME_BY_EXT = {
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
  '.flac': 'audio/flac',
  '.ogg': 'audio/ogg',
  '.m4a': 'audio/mp4',
  '.webp': 'image/webp',
  '.wasm': 'application/wasm',
  '.glb': 'model/gltf-binary',
};

function resolveAssetRoot() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'app_assets');
  }
  return path.resolve(__dirname, '..');
}

function getCookie(req) {
  const fromQuery = typeof req.query.cookie === 'string' ? req.query.cookie : '';
  const fromBody = req.body && typeof req.body.cookie === 'string' ? req.body.cookie : '';
  const fromHeader = typeof req.headers['x-netease-cookie'] === 'string'
    ? req.headers['x-netease-cookie']
    : (typeof req.headers.cookie === 'string' ? req.headers.cookie : '');
  return (fromBody || fromQuery || fromHeader || '').trim();
}

function safeCookie(cookie) {
  return cookie ? { cookie } : {};
}

function isAllowedAudioHost(urlObj) {
  const host = urlObj.hostname.toLowerCase();
  return (
    (urlObj.protocol === 'https:' || urlObj.protocol === 'http:') &&
    (host.endsWith('.music.126.net') ||
      host.endsWith('.126.net') ||
      host.endsWith('.163.com') ||
      host.endsWith('.127.net'))
  );
}

function startEmbeddedServer(assetRoot) {
  const serverApp = express();
  const audioDir = path.join(assetRoot, 'audio');
  const viewerDir = path.join(assetRoot, 'viewer');
  const exportDir = path.join(assetRoot, 'export');

  serverApp.use(cors({ origin: true, credentials: true }));
  serverApp.use(express.json({ limit: '2mb' }));

  const staticOpts = {
    setHeaders(res, filePath) {
      const ext = path.extname(filePath).toLowerCase();
      if (MIME_BY_EXT[ext]) res.setHeader('Content-Type', MIME_BY_EXT[ext]);
      res.setHeader('Accept-Ranges', 'bytes');
    },
  };

  if (fs.existsSync(viewerDir)) serverApp.use('/viewer', express.static(viewerDir, staticOpts));
  if (fs.existsSync(exportDir)) serverApp.use('/export', express.static(exportDir, staticOpts));
  if (fs.existsSync(audioDir)) serverApp.use('/audio', express.static(audioDir, staticOpts));

  const errResp = (res, label, err) => {
    const msg = err?.body?.message || err?.body?.msg || err?.message || String(err);
    const st = Number(err?.status) >= 400 && Number(err?.status) < 600 ? Number(err.status) : 500;
    console.error(`[desktop-api] ${label}:`, msg);
    res.status(st).json({ ok: false, error: msg });
  };

  let boundPort = 0;

  serverApp.get('/api/health', (_req, res) => {
    res.json({ ok: true, engine: 'XiangyangNo4-Embedded-YesPlayMusic', port: boundPort, audioDirExists: fs.existsSync(audioDir) });
  });

  serverApp.get('/api/login/qr/key', async (_req, res) => {
    try {
      const r = await api.login_qr_key({ timestamp: Date.now() });
      const unikey = r?.body?.data?.unikey || '';
      if (!unikey) return res.status(502).json({ ok: false, error: 'Failed to obtain unikey' });
      res.json({ ok: true, unikey });
    } catch (e) { errResp(res, 'qr/key', e); }
  });

  serverApp.get('/api/login/qr/create', async (req, res) => {
    try {
      const key = String(req.query.key || '').trim();
      if (!key) return res.status(400).json({ ok: false, error: 'Missing key' });
      const r = await api.login_qr_create({ key, qrimg: true, timestamp: Date.now() });
      const d = r?.body?.data || {};
      res.json({ ok: true, qrurl: d.qrurl || '', qrimg: d.qrimg || '' });
    } catch (e) { errResp(res, 'qr/create', e); }
  });

  serverApp.get('/api/login/qr/check', async (req, res) => {
    try {
      const key = String(req.query.key || '').trim();
      if (!key) return res.status(400).json({ ok: false, error: 'Missing key' });
      const r = await api.login_qr_check({ key, timestamp: Date.now() });
      const b = r?.body || {};
      res.json({ ok: true, code: b.code, message: b.message || '', cookie: b.cookie || '', nickname: b.nickname || '', avatarUrl: b.avatarUrl || '' });
    } catch (e) {
      if (e?.body && typeof e.body.code === 'number') {
        return res.json({ ok: true, code: e.body.code, message: e.body.message || '', cookie: e.body.cookie || '' });
      }
      errResp(res, 'qr/check', e);
    }
  });

  const handleStatus = async (req, res) => {
    try {
      const r = await api.login_status({ ...safeCookie(getCookie(req)), timestamp: Date.now() });
      const d = r?.body?.data || {};
      const p = d.profile || null;
      const a = d.account || null;
      if (!p && !a?.id) return res.json({ ok: true, loggedIn: false, profile: null });
      res.json({ ok: true, loggedIn: Boolean(p), uid: p?.userId || a?.id || null, nickname: p?.nickname || '', avatarUrl: p?.avatarUrl || '', profile: p });
    } catch (e) { errResp(res, 'login/status', e); }
  };
  serverApp.get('/api/login/status', handleStatus);
  serverApp.post('/api/login/status', handleStatus);

  serverApp.get('/api/user/playlist', async (req, res) => {
    try {
      const uid = String(req.query.uid || '').trim();
      if (!uid) return res.status(400).json({ ok: false, error: 'Missing uid' });
      const r = await api.user_playlist({ uid, limit: 50, ...safeCookie(getCookie(req)), timestamp: Date.now() });
      const playlist = (r?.body?.playlist || []).map((p) => ({
        id: p.id, name: p.name, coverImgUrl: p.coverImgUrl || '', trackCount: p.trackCount || 0,
        creator: p.creator?.nickname || '', subscribed: Boolean(p.subscribed),
      }));
      res.json({ ok: true, playlist });
    } catch (e) { errResp(res, 'user/playlist', e); }
  });

  serverApp.get('/api/playlist/track/all', async (req, res) => {
    try {
      const id = String(req.query.id || '').trim();
      if (!id) return res.status(400).json({ ok: false, error: 'Missing id' });
      const r = await api.playlist_track_all({ id, limit: 80, offset: 0, ...safeCookie(getCookie(req)) });
      const songs = (r?.body?.songs || []).map((s) => ({
        id: s.id, title: s.name || '未知曲目',
        artist: (s.ar || s.artists || []).map((a) => a.name).join(' / ') || '未知歌手',
        album: (s.al || s.album)?.name || '', coverUrl: (s.al || s.album)?.picUrl || '',
        duration: Math.round(((s.dt || s.duration || 0) / 1000) * 100) / 100, source: 'netease',
      }));
      res.json({ ok: true, songs });
    } catch (e) { errResp(res, 'playlist/track/all', e); }
  });

  serverApp.get('/api/search', async (req, res) => {
    try {
      const keywords = String(req.query.keywords || '').trim();
      if (!keywords) return res.json({ ok: true, songs: [] });
      let r;
      try {
        r = await api.cloudsearch({ keywords, limit: 25, type: 1, ...safeCookie(getCookie(req)) });
      } catch {
        r = await api.search({ keywords, limit: 25, type: 1, ...safeCookie(getCookie(req)) });
      }
      const songs = (r?.body?.result?.songs || []).map((s) => ({
        id: s.id, title: s.name || '未知曲目',
        artist: (s.ar || s.artists || []).map((a) => a.name).join(' / ') || '未知歌手',
        album: (s.al || s.album)?.name || '', coverUrl: (s.al || s.album)?.picUrl || '',
        duration: Math.round(((s.dt || s.duration || 0) / 1000) * 100) / 100, source: 'netease',
      }));
      res.json({ ok: true, songs });
    } catch (e) { errResp(res, 'search', e); }
  });

  serverApp.get('/api/song/url', async (req, res) => {
    try {
      const id = String(req.query.id || '').trim();
      if (!id) return res.status(400).json({ ok: false, error: 'Missing id' });
      const ck = safeCookie(getCookie(req));
      let item = null;
      try {
        const r1 = await api.song_url_v1({ id, level: 'standard', ...ck });
        item = r1?.body?.data?.[0] || null;
      } catch { item = null; }
      if (!item || !item.url) {
        const r2 = await api.song_url({ id, ...ck });
        item = r2?.body?.data?.[0] || item;
      }
      res.json({ ok: true, id, url: item?.url || '', br: item?.br || 0, type: item?.type || '' });
    } catch (e) { errResp(res, 'song/url', e); }
  });

  serverApp.get('/api/lyric', async (req, res) => {
    try {
      const id = String(req.query.id || '').trim();
      if (!id) return res.status(400).json({ ok: false, error: 'Missing id' });
      const r = await api.lyric({ id });
      res.json({ ok: true, lrc: r?.body?.lrc?.lyric || '', tlyric: r?.body?.tlyric?.lyric || '' });
    } catch (e) { errResp(res, 'lyric', e); }
  });

  serverApp.get('/api/audio-proxy', async (req, res) => {
    try {
      const target = String(req.query.url || '').trim();
      const parsed = new URL(target);
      if (!isAllowedAudioHost(parsed)) return res.status(403).send('Host not allowed');
      const headers = { 'User-Agent': 'Mozilla/5.0', 'Referer': 'https://music.163.com/' };
      if (req.headers.range) headers.Range = req.headers.range;
      const up = await fetch(parsed.toString(), { headers });
      res.status(up.status);
      res.setHeader('Content-Type', up.headers.get('content-type') || 'audio/mpeg');
      res.setHeader('Accept-Ranges', up.headers.get('accept-ranges') || 'bytes');
      if (up.headers.get('content-length')) res.setHeader('Content-Length', up.headers.get('content-length'));
      if (up.headers.get('content-range')) res.setHeader('Content-Range', up.headers.get('content-range'));
      if (!up.body) return res.end();
      Readable.fromWeb(up.body).pipe(res);
    } catch (e) { errResp(res, 'audio-proxy', e); }
  });

  serverApp.get('/api/local-tracks', (_req, res) => {
    try {
      if (!fs.existsSync(audioDir)) return res.json({ ok: true, tracks: [] });
      let manifestMap = new Map();
      const mp = path.join(audioDir, 'manifest.json');
      if (fs.existsSync(mp)) {
        try {
          for (const it of (JSON.parse(fs.readFileSync(mp, 'utf-8')).tracks || [])) {
            if (it.filename) manifestMap.set(it.filename, it);
          }
        } catch { /* ignore */ }
      }
      const files = fs.readdirSync(audioDir).filter((n) => AUDIO_EXTS.has(path.extname(n).toLowerCase())).sort();
      const tracks = files.map((filename, i) => {
        const meta = manifestMap.get(filename) || {};
        const clean = path.basename(filename, path.extname(filename)).replace(/^\d+[_-]\s*/, '');
        return {
          id: meta.id || `local-${i + 1}`,
          title: meta.title || clean,
          artist: meta.artist || '本地音频文件',
          album: meta.album || '本地音乐库',
          duration: meta.duration || 0,
          accent: meta.accent || '#f5b963',
          filename,
          url: `http://127.0.0.1:${boundPort}/audio/${encodeURIComponent(filename)}`,
          relativeUrl: `../audio/${encodeURIComponent(filename)}`,
          source: 'offline',
        };
      });
      res.json({ ok: true, tracks });
    } catch (e) { errResp(res, 'local-tracks', e); }
  });

  return new Promise((resolve, reject) => {
    const srv = serverApp.listen(0, '127.0.0.1', () => {
      boundPort = srv.address().port;
      console.log(`[XiangyangNo4] Embedded server ready at http://127.0.0.1:${boundPort}`);
      resolve({ server: srv, port: boundPort });
    });
    srv.on('error', reject);
  });
}

let httpServer = null;
let mainWindow = null;

async function createWindow() {
  const assetRoot = resolveAssetRoot();
  const { server, port } = await startEmbeddedServer(assetRoot);
  httpServer = server;

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 640,
    title: '襄阳四中 3D 校园漫游',
    autoHideMenuBar: true,
    backgroundColor: '#12161e',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  await mainWindow.loadURL(`http://127.0.0.1:${port}/viewer/?embedded=1`);
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

app.whenReady().then(createWindow);

app.on('window-all-closed', () => {
  if (httpServer) {
    try { httpServer.close(); } catch { /* ignore */ }
  }
  app.quit();
});
