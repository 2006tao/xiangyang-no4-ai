// Local preview from a source ZIP. Use npm's Three.js without copying over desktop vendor files.
import { createServer } from 'node:http';
import { createReadStream, statSync } from 'node:fs';
import { extname } from 'node:path';

const types = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript',
  '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.json': 'application/json',
  '.webp': 'image/webp', '.mp3': 'audio/mpeg',
};

function asset(path) {
  if (path === '/viewer/') return './index.html';
  if (/^\/viewer\/[\w.-]+\.(html|js|css|webp)$/.test(path)) return './' + path.slice(8);
  if (/^\/export\/(campus_normal\.glb|teleport_points\.json)$/.test(path) ||
      /^\/audio\/[^/\\]+\.(json|mp3)$/.test(path)) return '..' + path;
  const three = './node_modules/three/';
  if (/^\/viewer\/vendor\/three\.(module|core)\.js$/.test(path))
    return three + 'build/' + path.split('/').pop();
  if (/^\/viewer\/vendor\/addons\/(loaders|utils|objects|postprocessing|shaders|math|lights|environments)\/\w+\.js$/.test(path))
    return three + 'examples/jsm/' + path.slice('/viewer/vendor/addons/'.length);
  if (/^\/viewer\/vendor\/draco\/\w+\.(js|wasm)$/.test(path))
    return three + 'examples/jsm/libs/draco/gltf/' + path.split('/').pop();
}

createServer((req, res) => {
  const path = req.url.split('?')[0];
  if (path === '/' || path === '/viewer') {
    res.writeHead(302, { Location: '/viewer/' }).end();
    return;
  }
  let file;
  try { file = asset(decodeURIComponent(path)); } catch { res.writeHead(400).end(); return; }
  const url = file && new URL(file, import.meta.url);
  const stat = url && statSync(url, { throwIfNoEntry: false });
  if (!stat?.isFile()) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'Content-Type': types[extname(file)], 'Content-Length': stat.size });
  if (req.method === 'HEAD') res.end();
  else createReadStream(url).on('error', () => res.destroy()).pipe(res);
}).listen(5173, '127.0.0.1', () => console.log('襄阳四中  http://127.0.0.1:5173/viewer/'));
