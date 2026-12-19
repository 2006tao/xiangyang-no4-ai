import express from 'express';
import cors from 'cors';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { Readable } from 'node:stream';

const require = createRequire(import.meta.url);
const api = require('@neteasecloudmusicapienhanced/api');

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');
const AUDIO_DIR = path.join(ROOT_DIR, 'audio');
const HOST = process.env.HOST || '127.0.0.1';
const PORT = Number(process.env.PORT || 5174);

const AUDIO_EXTS = new Set(['.mp3', '.wav', '.flac', '.ogg', '.m4a']);
const MIME_BY_EXT = {
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
  '.flac': 'audio/flac',
  '.ogg': 'audio/ogg',
  '.m4a': 'audio/mp4',
};

const app = express();
app.use(cors({ origin: true, credentials: true }));
app.use(express.json({ limit: '2mb' }));

// Static offline audio directory
if (fs.existsSync(AUDIO_DIR)) {
  app.use('/audio', express.static(AUDIO_DIR, {
    setHeaders(res, filePath) {
      const ext = path.extname(filePath).toLowerCase();
      if (MIME_BY_EXT[ext]) res.setHeader('Content-Type', MIME_BY_EXT[ext]);
      res.setHeader('Accept-Ranges', 'bytes');
    },
  }));
}

function getCookie(req) {
  const fromQuery = typeof req.query.cookie === 'string' ? req.query.cookie : '';
  const fromBody = req.body && typeof req.body.cookie === 'string' ? req.body.cookie : '';
  const fromHeader = typeof req.headers['x-netease-cookie'] === 'string'
    ? req.headers['x-netease-cookie']
    : (typeof req.headers.cookie === 'string' ? req.headers.cookie : '');
  return (fromBody || fromQuery || fromHeader || '').trim();
}

function safeCookiePayload(cookie) {
  return cookie ? { cookie } : {};
}

function handleError(res, label, err) {
  const msg = err?.body?.message || err?.body?.msg || err?.message || String(err);
  const status = Number(err?.status) >= 400 && Number(err?.status) < 600 ? Number(err.status) : 500;
  console.error(`[music-server] ${label} error:`, msg);
  res.status(status).json({ ok: false, error: msg, detail: err?.body || null });
}

function isAllowedAudioProxyHost(urlObj) {
  const host = urlObj.hostname.toLowerCase();
  return (
    (urlObj.protocol === 'https:' || urlObj.protocol === 'http:') &&
    (host.endsWith('.music.126.net') ||
      host.endsWith('.126.net') ||
      host.endsWith('.163.com') ||
      host.endsWith('.127.net'))
  );
}

app.get('/api/health', (_req, res) => {
  res.json({
    ok: true,
    engine: 'YesPlayMusic-Compat NeteaseCloudMusicApi',
    port: PORT,
    audioDirExists: fs.existsSync(AUDIO_DIR),
  });
});

app.get('/api/login/qr/key', async (_req, res) => {
  try {
    const r = await api.login_qr_key({ timestamp: Date.now() });
    const unikey = r?.body?.data?.unikey || '';
    if (!unikey) {
      return res.status(502).json({ ok: false, error: 'Failed to obtain unikey', raw: r?.body });
    }
    res.json({ ok: true, unikey });
  } catch (err) {
    handleError(res, 'login/qr/key', err);
  }
});

app.get('/api/login/qr/create', async (req, res) => {
  try {
    const key = String(req.query.key || '').trim();
    if (!key) return res.status(400).json({ ok: false, error: 'Missing query param: key' });
    const r = await api.login_qr_create({ key, qrimg: true, timestamp: Date.now() });
    const data = r?.body?.data || {};
    res.json({
      ok: true,
      qrurl: data.qrurl || '',
      qrimg: data.qrimg || '',
    });
  } catch (err) {
    handleError(res, 'login/qr/create', err);
  }
});

app.get('/api/login/qr/check', async (req, res) => {
  try {
    const key = String(req.query.key || '').trim();
    if (!key) return res.status(400).json({ ok: false, error: 'Missing query param: key' });
    const r = await api.login_qr_check({ key, timestamp: Date.now() });
    const body = r?.body || {};
    res.json({
      ok: true,
      code: body.code,
      message: body.message || '',
      cookie: body.cookie || '',
      nickname: body.nickname || '',
      avatarUrl: body.avatarUrl || '',
    });
  } catch (err) {
    // NetEase API library sometimes rejects on 800/801/802/803 depending on version
    const body = err?.body;
    if (body && typeof body.code === 'number') {
      return res.json({
        ok: true,
        code: body.code,
        message: body.message || '',
        cookie: body.cookie || '',
      });
    }
    handleError(res, 'login/qr/check', err);
  }
});

async function handleLoginStatus(req, res) {
  try {
    const cookie = getCookie(req);
    const r = await api.login_status({ ...safeCookiePayload(cookie), timestamp: Date.now() });
    const data = r?.body?.data || {};
    const profile = data.profile || null;
    const account = data.account || null;
    if (!profile && !account?.id) {
      return res.json({ ok: true, loggedIn: false, profile: null });
    }
    res.json({
      ok: true,
      loggedIn: Boolean(profile),
      uid: profile?.userId || account?.id || null,
      nickname: profile?.nickname || '',
      avatarUrl: profile?.avatarUrl || '',
      signature: profile?.signature || '',
      vipType: profile?.vipType || 0,
      profile,
    });
  } catch (err) {
    handleError(res, 'login/status', err);
  }
}

app.post('/api/login/status', handleLoginStatus);
app.get('/api/login/status', handleLoginStatus);

app.get('/api/user/playlist', async (req, res) => {
  try {
    const uid = String(req.query.uid || '').trim();
    if (!uid) return res.status(400).json({ ok: false, error: 'Missing query param: uid' });
    const cookie = getCookie(req);
    const limit = Math.min(Math.max(Number(req.query.limit || 50), 1), 100);
    const r = await api.user_playlist({ uid, limit, ...safeCookiePayload(cookie), timestamp: Date.now() });
    const playlist = (r?.body?.playlist || []).map((p) => ({
      id: p.id,
      name: p.name,
      coverImgUrl: p.coverImgUrl || '',
      trackCount: p.trackCount || 0,
      creator: p.creator?.nickname || '',
      subscribed: Boolean(p.subscribed),
    }));
    res.json({ ok: true, playlist });
  } catch (err) {
    handleError(res, 'user/playlist', err);
  }
});

app.get('/api/playlist/track/all', async (req, res) => {
  try {
    const id = String(req.query.id || '').trim();
    if (!id) return res.status(400).json({ ok: false, error: 'Missing query param: id' });
    const limit = Math.min(Math.max(Number(req.query.limit || 50), 1), 200);
    const offset = Math.max(Number(req.query.offset || 0), 0);
    const cookie = getCookie(req);
    const r = await api.playlist_track_all({ id, limit, offset, ...safeCookiePayload(cookie) });
    const songs = (r?.body?.songs || []).map((s) => ({
      id: s.id,
      title: s.name || '未知曲目',
      artist: (s.ar || s.artists || []).map((a) => a.name).join(' / ') || '未知歌手',
      album: (s.al || s.album)?.name || '',
      coverUrl: (s.al || s.album)?.picUrl || '',
      duration: Math.round(((s.dt || s.duration || 0) / 1000) * 100) / 100,
      source: 'netease',
    }));
    res.json({ ok: true, songs });
  } catch (err) {
    handleError(res, 'playlist/track/all', err);
  }
});

app.get('/api/search', async (req, res) => {
  try {
    const keywords = String(req.query.keywords || '').trim();
    if (!keywords) return res.json({ ok: true, songs: [] });
    const limit = Math.min(Math.max(Number(req.query.limit || 25), 1), 50);
    const cookie = getCookie(req);
    let r;
    try {
      r = await api.cloudsearch({ keywords, limit, type: 1, ...safeCookiePayload(cookie) });
    } catch {
      r = await api.search({ keywords, limit, type: 1, ...safeCookiePayload(cookie) });
    }
    const rawSongs = r?.body?.result?.songs || [];
    const songs = rawSongs.map((s) => ({
      id: s.id,
      title: s.name || '未知曲目',
      artist: (s.ar || s.artists || []).map((a) => a.name).join(' / ') || '未知歌手',
      album: (s.al || s.album)?.name || '',
      coverUrl: (s.al || s.album)?.picUrl || '',
      duration: Math.round(((s.dt || s.duration || 0) / 1000) * 100) / 100,
      source: 'netease',
    }));
    res.json({ ok: true, songs });
  } catch (err) {
    handleError(res, 'search', err);
  }
});

app.get('/api/song/url', async (req, res) => {
  try {
    const id = String(req.query.id || '').trim();
    if (!id) return res.status(400).json({ ok: false, error: 'Missing query param: id' });
    const cookie = getCookie(req);
    let item = null;
    try {
      const r1 = await api.song_url_v1({ id, level: 'standard', ...safeCookiePayload(cookie) });
      item = r1?.body?.data?.[0] || null;
    } catch {
      item = null;
    }
    if (!item || !item.url) {
      const r2 = await api.song_url({ id, ...safeCookiePayload(cookie) });
      item = r2?.body?.data?.[0] || item;
    }
    res.json({
      ok: true,
      id,
      url: item?.url || '',
      br: item?.br || 0,
      type: item?.type || '',
      freeTrialInfo: item?.freeTrialInfo || null,
    });
  } catch (err) {
    handleError(res, 'song/url', err);
  }
});

app.get('/api/lyric', async (req, res) => {
  try {
    const id = String(req.query.id || '').trim();
    if (!id) return res.status(400).json({ ok: false, error: 'Missing query param: id' });
    const r = await api.lyric({ id });
    res.json({
      ok: true,
      lrc: r?.body?.lrc?.lyric || '',
      tlyric: r?.body?.tlyric?.lyric || '',
    });
  } catch (err) {
    handleError(res, 'lyric', err);
  }
});

app.get('/api/audio-proxy', async (req, res) => {
  try {
    const target = String(req.query.url || '').trim();
    if (!target) return res.status(400).send('Missing url');
    let parsed;
    try {
      parsed = new URL(target);
    } catch {
      return res.status(400).send('Invalid url');
    }
    if (!isAllowedAudioProxyHost(parsed)) {
      return res.status(403).send('Proxy host not allowed');
    }

    const fwdHeaders = {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
      'Referer': 'https://music.163.com/',
    };
    if (req.headers.range) fwdHeaders['Range'] = req.headers.range;

    const upstream = await fetch(parsed.toString(), { headers: fwdHeaders });
    if (!upstream.ok && upstream.status !== 206) {
      return res.status(upstream.status).send(`Upstream error ${upstream.status}`);
    }

    const contentType = upstream.headers.get('content-type') || 'audio/mpeg';
    const contentLength = upstream.headers.get('content-length');
    const contentRange = upstream.headers.get('content-range');
    const acceptRanges = upstream.headers.get('accept-ranges') || 'bytes';

    res.status(upstream.status);
    res.setHeader('Content-Type', contentType);
    res.setHeader('Accept-Ranges', acceptRanges);
    res.setHeader('Access-Control-Allow-Origin', '*');
    if (contentLength) res.setHeader('Content-Length', contentLength);
    if (contentRange) res.setHeader('Content-Range', contentRange);

    if (!upstream.body) return res.end();
    Readable.fromWeb(upstream.body).pipe(res);
  } catch (err) {
    handleError(res, 'audio-proxy', err);
  }
});

app.get('/api/local-tracks', (_req, res) => {
  try {
    if (!fs.existsSync(AUDIO_DIR)) {
      return res.json({ ok: true, tracks: [] });
    }
    let manifestMap = new Map();
    const manifestPath = path.join(AUDIO_DIR, 'manifest.json');
    if (fs.existsSync(manifestPath)) {
      try {
        const parsed = JSON.parse(fs.readFileSync(manifestPath, 'utf-8'));
        for (const item of parsed.tracks || []) {
          if (item.filename) manifestMap.set(item.filename, item);
        }
      } catch {
        // Ignore malformed manifest
      }
    }
    const files = fs.readdirSync(AUDIO_DIR)
      .filter((name) => AUDIO_EXTS.has(path.extname(name).toLowerCase()))
      .sort((a, b) => a.localeCompare(b, 'zh-CN'));

    const tracks = files.map((filename, idx) => {
      const meta = manifestMap.get(filename) || {};
      const stat = fs.statSync(path.join(AUDIO_DIR, filename));
      const cleanName = path.basename(filename, path.extname(filename)).replace(/^\d+[_-]\s*/, '');
      return {
        id: meta.id || `local-${idx + 1}`,
        title: meta.title || cleanName,
        artist: meta.artist || '本地音频文件',
        album: meta.album || '本地音乐库',
        mood: meta.mood || '',
        duration: meta.duration || 0,
        accent: meta.accent || '#f5b963',
        filename,
        size: stat.size,
        url: `http://${HOST}:${PORT}/audio/${encodeURIComponent(filename)}`,
        relativeUrl: `../audio/${encodeURIComponent(filename)}`,
        source: 'offline',
      };
    });
    res.json({ ok: true, tracks });
  } catch (err) {
    handleError(res, 'local-tracks', err);
  }
});

app.listen(PORT, HOST, () => {
  console.log(`[music-server] YesPlayMusic-Compat NetEase API running at http://${HOST}:${PORT}`);
  console.log(`[music-server] Serving offline audio from ${AUDIO_DIR}`);
});
