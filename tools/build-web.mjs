#!/usr/bin/env node
// Build a self-contained static web bundle (dist-web/) for Cloudflare Pages / Tencent EdgeOne Pages.
import {
  cpSync, mkdirSync, readdirSync, readFileSync, rmSync,
  statSync, lstatSync, writeFileSync, existsSync,
} from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const VIEWER_SRC = path.join(ROOT, 'viewer');
const EXPORT_SRC = path.join(ROOT, 'export');
const THREE_ROOT = path.join(VIEWER_SRC, 'node_modules', 'three');
const OUT_DIR = path.resolve(ROOT, process.argv[2] || 'dist-web');
const CF_MAX_FILE_BYTES = 25 * 1024 * 1024;

function fail(msg) {
  console.error(`[build-web] ERROR: ${msg}`);
  process.exit(1);
}

if (!existsSync(path.join(THREE_ROOT, 'build', 'three.module.js'))) {
  fail('Missing viewer/node_modules/three. Run `npm --prefix viewer ci` first.');
}
for (const req of ['campus_normal.glb', 'teleport_points.json']) {
  if (!existsSync(path.join(EXPORT_SRC, req))) {
    fail(`Missing export/${req}.`);
  }
}

rmSync(OUT_DIR, { recursive: true, force: true });
mkdirSync(path.join(OUT_DIR, 'viewer', 'vendor', 'addons'), { recursive: true });
mkdirSync(path.join(OUT_DIR, 'viewer', 'vendor', 'draco'), { recursive: true });
mkdirSync(path.join(OUT_DIR, 'export'), { recursive: true });

// 1. Copy viewer runtime assets (skip tests, local dev server, node_modules, symlinks)
const viewerFiles = readdirSync(VIEWER_SRC).filter((name) => {
  if (name === 'start.mjs' || name.endsWith('.test.js')) return false;
  return /\.(html|css|js|webp)$/i.test(name);
});
for (const name of viewerFiles) {
  cpSync(path.join(VIEWER_SRC, name), path.join(OUT_DIR, 'viewer', name));
}

// 2. Copy Three.js core & Draco decoder as real files (zero symlinks)
for (const core of ['three.module.js', 'three.core.js']) {
  cpSync(
    path.join(THREE_ROOT, 'build', core),
    path.join(OUT_DIR, 'viewer', 'vendor', core)
  );
}
for (const draco of ['draco_decoder.js', 'draco_decoder.wasm', 'draco_wasm_wrapper.js']) {
  cpSync(
    path.join(THREE_ROOT, 'examples', 'jsm', 'libs', 'draco', 'gltf', draco),
    path.join(OUT_DIR, 'viewer', 'vendor', 'draco', draco)
  );
}

// 3. Trace and copy only the Three.js JSM addons imported by viewer/*.js (plus transitive deps)
const jsmRoot = path.join(THREE_ROOT, 'examples', 'jsm');
const addonQueue = [];
const addonSeen = new Set();
const addonImportRe = /['"]three\/addons\/([^'"]+)['"]/g;
const relImportRe = /(?:from|import)\s*\(?\s*['"](\.\.?\/[^'"]+)['"]/g;

for (const name of viewerFiles) {
  if (!name.endsWith('.js')) continue;
  const src = readFileSync(path.join(VIEWER_SRC, name), 'utf8');
  for (const m of src.matchAll(addonImportRe)) {
    const rel = path.posix.normalize(m[1]);
    if (!addonSeen.has(rel)) {
      addonSeen.add(rel);
      addonQueue.push(rel);
    }
  }
}

while (addonQueue.length) {
  const rel = addonQueue.shift();
  const srcPath = path.join(jsmRoot, rel);
  if (!existsSync(srcPath)) fail(`Missing Three.js addon: ${rel}`);
  const dstPath = path.join(OUT_DIR, 'viewer', 'vendor', 'addons', rel);
  mkdirSync(path.dirname(dstPath), { recursive: true });
  cpSync(srcPath, dstPath);

  const code = readFileSync(srcPath, 'utf8');
  const baseDir = path.posix.dirname(rel);
  for (const m of code.matchAll(relImportRe)) {
    const dep = path.posix.normalize(path.posix.join(baseDir, m[1]));
    if (!dep.startsWith('..') && !addonSeen.has(dep)) {
      addonSeen.add(dep);
      addonQueue.push(dep);
    }
  }
}

// 4. Copy campus 3D scene & landmarks
for (const asset of ['campus_normal.glb', 'teleport_points.json']) {
  cpSync(path.join(EXPORT_SRC, asset), path.join(OUT_DIR, 'export', asset));
}

// 5. Root redirect + static Pages cache headers (Cloudflare Pages & Tencent EdgeOne Pages)
writeFileSync(
  path.join(OUT_DIR, 'index.html'),
  `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="refresh" content="0;url=./viewer/" />
  <title>襄阳四中 3D 校园漫游</title>
  <style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#080b10;color:#e8edf8;font-family:-apple-system,"PingFang SC",sans-serif}a{color:#60a5fa}</style>
  <script>location.replace('./viewer/' + location.search + location.hash);</script>
</head>
<body>
  <p>正在进入 <a href="./viewer/">襄阳四中 3D 校园漫游</a>…</p>
</body>
</html>
`
);

writeFileSync(
  path.join(OUT_DIR, '_headers'),
  `/export/*.glb
  Cache-Control: public, max-age=31536000, immutable

/viewer/*.webp
  Cache-Control: public, max-age=31536000, immutable

/viewer/vendor/*
  Cache-Control: public, max-age=31536000, immutable

/viewer/index.html
  Cache-Control: no-cache

/index.html
  Cache-Control: no-cache
`
);

// 6. Self-check: zero symlinks, every file < 25 MiB, zero NetEase localhost references
let fileCount = 0;
let totalBytes = 0;
let largest = { rel: '', bytes: 0 };

function verify(dir) {
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    const lst = lstatSync(full);
    if (lst.isSymbolicLink()) fail(`Symlink found in output: ${full}`);
    if (lst.isDirectory()) {
      verify(full);
      continue;
    }
    const st = statSync(full);
    const rel = path.relative(OUT_DIR, full);
    fileCount++;
    totalBytes += st.size;
    if (st.size > largest.bytes) largest = { rel, bytes: st.size };
    if (st.size > CF_MAX_FILE_BYTES) {
      fail(`${rel} is ${(st.size / 1048576).toFixed(2)} MiB (> 25 MiB Cloudflare Pages limit)`);
    }
    if (rel.startsWith('viewer/') && !rel.startsWith('viewer/vendor/') && rel.endsWith('.js')) {
      const txt = readFileSync(full, 'utf8');
      if (txt.includes('127.0.0.1:5174') || /netease/i.test(txt)) {
        fail(`Unexpected NetEase backend reference in ${rel}`);
      }
    }
  }
}

verify(OUT_DIR);
console.log(
  `[build-web] OK -> ${path.relative(ROOT, OUT_DIR)}/ (${fileCount} files, ${(totalBytes / 1048576).toFixed(2)} MiB total, ` +
  `addons: ${addonSeen.size}, largest: ${largest.rel} ${(largest.bytes / 1048576).toFixed(2)} MiB)`
);
