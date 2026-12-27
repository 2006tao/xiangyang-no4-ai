"""Small Linux production guard shared by Blender's batch entry points."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'renders' / 'perf'
MIB = 1024**2


def hardware():
    mem = {row.split(':')[0]: int(row.split()[1]) // 1024
           for row in Path('/proc/meminfo').read_text().splitlines()
           if row.startswith(('MemTotal:', 'MemAvailable:'))}
    cpu = next(x.split(':')[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines()
               if x.startswith('model name'))
    disk = shutil.disk_usage(ROOT)
    info = dict(cpu=cpu, threads=os.cpu_count(), ram_mib=mem['MemTotal'],
                available_mib=mem['MemAvailable'], disk_free_mib=disk.free//MIB,
                disk_total_mib=disk.total//MIB)
    if shutil.which('nvidia-smi'):
        try:
            line = subprocess.check_output(['nvidia-smi', '-i', '0', '--format=csv,noheader,nounits',
                '--query-gpu=name,memory.total,memory.used,driver_version'], text=True, timeout=5)
            gpu, total, used, driver = line.strip().split(', ')
            info.update(gpu=gpu, driver=driver, vram_mib=int(total), vram_used_mib=int(used))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return info


def budget(kind, previous, output_mib=0):
    # Initial working sets for this campus, adjusted upward using the last measured peak.
    ram, vram = {'sample': (2, 2), 'audit': (5, 0), 'assemble': (7, 0),
                 'bake': (3, 0), 'export': (7, 0), 'still': (8, 6), 'film': (8, 6)}[kind]
    return dict(available_mib=max(ram*1024, int(previous.get('peak_ram_mib', 0)*1.3)),
                free_vram_mib=max(vram*1024, int(previous.get('gpu_delta_mib', 0)*1.3)) if vram else 0,
                disk_free_mib=1024+output_mib)


def preflight(hw, need):
    free = dict(hw)
    if 'vram_mib' in hw:
        free['free_vram_mib'] = hw['vram_mib'] - hw['vram_used_mib']
    for key, reserve in [('available_mib', 5120), ('disk_free_mib', 10240), ('free_vram_mib', 2048)]:
        if key in free and need[key] and free[key] < reserve + need[key]:
            raise RuntimeError(f'{key}={free[key]} MiB, need {need[key]} + reserve {reserve}. Stop before starting.')


def save_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    tmp.replace(path)


def growth(old, new):
    keys = ('objects', 'triangles', 'unique_triangles', 'texture_mib', 'blend_mib',
            'glb_mib', 'peak_ram_mib', 'gpu_delta_mib', 'load_s', 'render_s', 'duplicates')
    return {k: [old[k], new[k]] for k in keys if old.get(k) and new.get(k, 0) > old[k]*1.20 + (0.05 if k.endswith('_s') else 0)}


@contextlib.contextmanager
def job(kind, output_mib=0, *, label=None):
    REPORTS.mkdir(exist_ok=True, parents=True)
    with (REPORTS/'production.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another campus production job is active') from None
        hw = hardware()
        label = label or kind
        latest = REPORTS/f'{label}.json'
        prev = json.loads(latest.read_text()) if latest.exists() else {}
        need = budget(kind, prev, output_mib)
        preflight(hw, need)
        print('[budget MiB]', need, flush=True)
        start = time.perf_counter()
        data = dict(kind=kind, hardware=hw, estimate_mib=need, warnings=[], errors=[])
        sampler = None
        log = REPORTS/f'{label}-gpu.csv'
        if 'gpu' in hw:
            with log.open('w') as f:
                sampler = subprocess.Popen(['nvidia-smi','-i','0','--query-gpu=memory.used',
                    '--format=csv,noheader,nounits','-lms','400'],stdout=f)
        try:
            yield data
            if data['errors']:
                raise RuntimeError(str(data['errors'][:4]))
        except BaseException as e:
            data['failed'] = str(e)
            raise
        finally:
            data.update(elapsed_s=round(time.perf_counter()-start,3),
                        peak_ram_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
            if sampler:
                sampler.terminate()
                sampler.wait(timeout=5)
                peak = max([hw['vram_used_mib']] + [int(v) for v in log.read_text().splitlines() if v.isdigit()])
                data.update(device_peak_mib=peak, gpu_delta_mib=peak-hw['vram_used_mib'])
            # Compare rendered frames with rendered frames, not cheap cache hits.
            if 'render_s' in data:
                data['last_render_s'] = data['render_s']
            elif 'last_render_s' in prev:
                data['last_render_s'] = prev['last_render_s']
            baseline = dict(prev, render_s=prev.get('last_render_s',prev.get('render_s')))
            data['growth_over_20pct'] = growth(baseline, data)
            if data['growth_over_20pct']:
                print('[review growth]', data['growth_over_20pct'])
            if 'failed' in data:
                save_json(REPORTS/f'{label}-failed.json', data)
            else:
                if prev:
                    save_json(REPORTS/f'{label}-previous.json', prev)
                save_json(latest, data)
            print('[production]', kind, data['elapsed_s'], 's | RSS', data['peak_ram_mib'],
                  'MiB | warnings', len(data['warnings']), '| errors', len(data['errors']), flush=True)


def fingerprint(files, settings):
    h = hashlib.sha256(json.dumps(settings, sort_keys=True).encode())
    for path in sorted(set(map(Path, files))):
        h.update(path.name.encode())
        with path.open('rb') as f:
            while chunk := f.read(MIB):
                h.update(chunk)
    return h.hexdigest()[:16]


def valid_png(path, width, height):
    # Header-only validation misses incomplete IDAT writes after a power failure.
    try:
        with path.open('rb') as f:
            if f.read(8) != b'\x89PNG\r\n\x1a\n':
                return False
            size_ok = payload = False
            while True:
                length, tag = struct.unpack('>I4s', f.read(8))
                if length > 128*MIB:
                    return False
                data = f.read(length)
                if len(data) != length or zlib.crc32(tag+data) != struct.unpack('>I', f.read(4))[0]:
                    return False
                if tag == b'IHDR':
                    size_ok = struct.unpack('>II',data[:8]) == (width,height)
                if tag == b'IDAT' and length:
                    payload = True
                if tag == b'IEND':
                    return size_ok and payload and not length
    except (OSError, struct.error):
        return False


def render_png(scene, path):
    import bpy
    size = scene.render.resolution_x, scene.render.resolution_y
    if valid_png(path, *size):
        return False
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix('.part.png')
    tmp.unlink(missing_ok=True)
    scene.render.filepath = str(tmp)
    if 'FINISHED' not in bpy.ops.render.render(write_still=True) or not valid_png(tmp, *size):
        raise RuntimeError(f'Invalid rendered frame {tmp}')
    tmp.replace(path)
    return True


def input_dir(folder):
    """Only for reading. A worktree may share untracked texture caches with its parent."""
    local = ROOT/'assets'/folder
    if not local.exists() and (ROOT/'.git').is_file() and shutil.which('git'):
        common = subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],
                                         cwd=ROOT,text=True).strip()
        shared = Path(common).parent/'assets'/folder
        if shared.is_dir():
            return shared
    return local


def check_textures(baked):
    names = ('asphalt_dark bark_camphor brick_russet canteen_tile dark_granite '
             'dryhung_cream lawn_rich plaza_granite sidewalk_granite').split()
    required = [baked/f'{name}_{layer}.jpg' for name in names for layer in ('diff','nor','rough')]
    required.append(baked/'water_ripple_nor.jpg')
    required += [ROOT/'assets/foliage'/f'leaf_spray_{k}.png'
                 for k in ('camphor','sakura','magnolia','ginkgo','willow')]
    missing = [str(p) for p in required if not p.is_file() or not p.stat().st_size]
    if missing:
        raise RuntimeError(f'Missing {len(missing)} required map(s): {missing[:3]}')
    return required


def check_glb(path):
    size = path.stat().st_size
    with path.open('rb') as f:
        magic, version, length, n, tag = struct.unpack('<4sIII4s',f.read(20))
        if (magic,version,length,tag)!=(b'glTF',2,size,b'JSON') or n>size-20:
            raise ValueError('Invalid GLB header')
        doc=json.loads(f.read(n))
        binary, tag=struct.unpack('<I4s',f.read(8))
        if tag!=b'BIN\0' or binary+f.tell()!=size or not doc.get('meshes'):
            raise ValueError('Empty or truncated binary mesh data')
        for view in doc.get('bufferViews',[]):
            if view.get('byteOffset',0)+view['byteLength']>binary:
                raise ValueError('GLB buffer view out of bounds')
    return dict(glb_mib=round(size/MIB,2), glb_meshes=len(doc['meshes']),
                glb_nodes=len(doc['nodes']), glb_images=len(doc.get('images',[])))
