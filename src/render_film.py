"""Multi-Weather Cinematic Walkthrough Film v2 (Blender 4.5 + Cycles OptiX + Physical Weather & Clouds).

7 continuous shots (420 frames = 17.5s @ 24fps) showcasing a full day-to-sunset-to-dusk weather arc:
  Shot 1 (001-060): Golden Cumulus Clouds — South Gate & Open Marble Book
  Shot 2 (061-120): After-Rain Reflections — Sweeping down wet 至善广场 & open exterior corridors
  Shot 3 (121-180): Golden Sunset Glow — Dolly across 明德楼 portico & glowing open exterior corridors
  Shot 4 (181-240): Twilight Dusk Glow — Gliding across mirror-calm 学海 & illuminated 劝学长廊
  Shot 5 (241-300): After-Rain Reflections — Walking west down wet 银杏路 through 西门 to 鱼梁坪大道
  Shot 6 (301-360): Sunset-to-Dusk Home Arrival — Entering 冠通·水云墅三期 gatehouse & wet forecourt
  Shot 7 (361-420): Fiery Sunset Aerial Outro — Pulling back over BOTH 襄阳四中 & 水云墅三期!
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path
import bpy
from mathutils import Vector

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from world import setup_cycles_optix
from weather import setup_weather
from production import job, render_png, valid_png, fingerprint, hardware, preflight
from scene_audit import inspect_scene, render_key

SHOTS = [
    # (name, n_frames, loc0, loc1, tgt0, tgt1, lens, weather_preset)
    ("01_south_gate_clouds",    60, (35.5, -200.0, 2.35), (30.5, -187.0, 2.55), (28.5, -160.0, 5.0),  (27.5, -156.0, 5.6), 26.0, "golden_clouds"),
    ("02_plaza_after_rain",     60, (12.0, -104.0, 7.5),  (8.0,  -72.0,  6.2),  (4.0,    26.0, 8.5),  (4.0,    34.0, 8.2), 24.0, "after_rain"),
    ("03_mingde_corridor_sun",  60, (-15.0, -28.0, 2.0),  (-22.0, -21.0, 2.2),  (-45.5, -18.5, 8.8),  (-45.5, -18.5, 9.6), 24.0, "sunset_glow"),
    ("04_xuehai_dusk_lantern",  60, (16.5,   50.5, 1.85), (25.5,   51.8, 1.85), (38.5,   99.0, 3.6),  (40.0,   99.0, 3.4), 25.0, "dusk_bluehour"),
    ("05_west_gate_wet_ginkgo", 60, (-182.0, -61.5, 1.72),(-212.0, -66.5, 1.72),(-230.0, -70.0, 4.2),  (-292.0, -92.0, 4.4),28.0, "after_rain"),
    ("06_shuiyunshu_sunset",    60, (-293.0, -110.5, 1.85),(-314.0, -115.5, 1.85),(-332.0, -119.0, 4.6),(-368.0, -121.0, 4.8),26.0, "sunset_glow"),
    ("07_aerial_sunset_outro",  60, (-248.0, -420.0, 170.0),(-295.0, -475.0, 212.0),(-185.0, -55.0, 8.0),(-195.0, -65.0, 8.0),25.0, "sunset_glow"),
]


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def main(args, report):
    scene = bpy.context.scene
    inspect_scene(report)
    width, height, samples = 1280, 720, 24
    total = sum(s[1] for s in SHOTS)
    selected = set(map(int,args.frames.split(','))) if args.frames else set(range(1,total+1))
    if not selected or min(selected)<1 or max(selected)>total:
        raise ValueError('Frame outside the film range')
    key = render_key((width,height,samples,20,'smoothstep-v1'))
    # Each shot has an independent cache. A revised flight path only invalidates its shot.
    root = ROOT/'film'/'cache'/key
    paths = []
    for shot in SHOTS:
        folder = root/fingerprint([],shot)
        paths.extend(folder/f'frame_{i+1:04d}.png' for i in range(shot[1]))
    missing = {i for i,p in enumerate(paths,1) if not valid_png(p,width,height)}
    report.update(cache=str(root), total=total, missing=sorted(missing), rendered=0)
    print(f'[frames] {len(missing)} of {total} missing or damaged',flush=True)
    if not args.approved:
        return
    setup_cycles_optix(scene, samples=samples, width=width, height=height)
    scene.cycles.transparent_max_bounces = 20
    cam_data = bpy.data.cameras.new("Film_Weather_Cam")
    cam_data.clip_start, cam_data.clip_end = .15,6000.
    cam = bpy.data.objects.new("Film_Weather_Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    frame = 0
    active = None
    for name, count, start, end, target, aim, lens, preset in SHOTS:
        if missing.intersection(selected,range(frame+1,frame+count+1)):
            preflight(hardware(),dict(available_mib=1,free_vram_mib=1,disk_free_mib=count*9))
        for k in range(count):
            frame += 1
            if frame not in selected or frame not in missing:
                continue
            if preset != active:
                setup_weather(scene,preset=preset)
                active = preset
            scene.frame_set(frame)
            t = smoothstep(k / max(1,count-1))
            cam_data.lens = lens
            cam.location = Vector(start).lerp(Vector(end),t)
            cam.rotation_euler = (Vector(target).lerp(Vector(aim),t)-cam.location).to_track_quat('-Z','Y').to_euler()
            t0 = time.perf_counter()
            render_png(scene,paths[frame-1])
            report['render_s']=round(report.get('render_s',0)+time.perf_counter()-t0,3)
            report['rendered']+=1
            missing.remove(frame)
    report['missing']=sorted(missing)
    if missing or args.frames:
        return
    dest = root/fingerprint([],SHOTS)
    dest.mkdir(parents=True,exist_ok=True)
    film = dest/'campus.mp4'
    if film.exists() and film.stat().st_size and not report['rendered']:
        return
    # Generated hex keys and numeric filenames only. Keep one copy of each PNG.
    manifest = dest/'frames.txt'
    manifest.write_text(''.join(f"file '../{p.parent.name}/{p.name}'\n" for p in paths))
    tmp = dest/'campus.part.mp4'
    subprocess.run(['ffmpeg','-y','-r','24','-f','concat','-safe','0','-i',str(manifest),
                    '-an','-c:v','libx264','-threads','6','-crf','18','-pix_fmt','yuv420p',
                    '-movflags','+faststart',str(tmp)],check=True)
    tmp.replace(film)
    print('[film]',film)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument('--approved',action='store_true',help='Render only after explicit user approval')
    parser.add_argument('--frames',help='One-based comma-separated frame numbers to repair')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    planned = len(args.frames.split(',')) if args.frames else sum(s[1] for s in SHOTS)
    with job('film' if args.approved else 'audit', output_mib=planned*9 if args.approved else 0,
             label='film' if args.approved else 'frame-check') as report:
        main(args,report)
