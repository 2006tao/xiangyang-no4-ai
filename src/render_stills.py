"""Batch Cycles NVIDIA OptiX Multi-Weather & Multi-Camera Renderer v2."""
import argparse
import sys
import time
from pathlib import Path
import bpy

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from world import setup_cycles_optix
from weather import setup_weather
from production import job, render_png, valid_png
from scene_audit import inspect_scene, render_key

SHOTS = [
    ("01_south_gate_clouds",     "Cam_01_SouthGate",            "golden_clouds"),
    ("02_zhishan_sunset",        "Cam_02_ZhishanSquare",        "sunset_glow"),
    ("03_mingde_corridor_sunset","Cam_03_MingdeCorridorSunset", "sunset_glow"),
    ("04_xuehai_pergola_clouds", "Cam_04_XuehaiPergola",        "golden_clouds"),
    ("05_xuehai_dusk_glow",      "Cam_05_XuehaiDuskGlow",       "dusk_bluehour"),
    ("06_west_gate_after_rain",  "Cam_06_WestGateRain",         "after_rain"),
    ("07_yuliangping_sunset",    "Cam_07_YuliangpingSunset",    "sunset_glow"),
    ("08_shuiyunshu_gate_sunset","Cam_08_ShuiyunshuGate",       "sunset_glow"),
    ("09_shuiyunshu_garden",     "Cam_09_ShuiyunshuGarden",     "golden_clouds"),
    ("10_aerial_sunset",         "Cam_10_AerialSunset",         "sunset_glow"),
    ("11_dusk_shuiyunshu",       "Cam_11_DuskShuiyunshu",       "dusk_bluehour"),
    ("12_campus_after_rain",     "Cam_12_CampusAfterRain",      "after_rain"),
]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["proof", "preview", "final"], default="preview")
    p.add_argument("--samples", type=int, default=0)
    p.add_argument("--only", type=str, default="")
    return p.parse_args(argv)


def main(args, report):
    inspect_scene(report)
    scene = bpy.context.scene

    if args.mode == "proof":
        width,height,samples=640,360,4
        out_dir=ROOT / "renders" / "proof"
        if not args.only:
            args.only="02"
    elif args.mode == "final":
        width, height = 1920, 1080
        samples = args.samples or 96
        out_dir = ROOT / "renders" / "final_v2"
    else:
        width, height = 1280, 720
        samples = args.samples or 32
        out_dir = ROOT / "renders" / "preview_v2"

    out_dir.mkdir(parents=True, exist_ok=True)
    setup_cycles_optix(scene, samples=samples, width=width, height=height)
    # Increase transparent bounces for lush alpha-cutout multi-leaf canopies!
    scene.cycles.transparent_max_bounces = 24

    only_set = {s.strip() for s in args.only.split(",") if s.strip()}
    selected = [shot for shot in SHOTS if not only_set or any(shot[0].startswith(k) for k in only_set)]
    if not selected or (args.mode == "proof" and len(selected) != 1):
        raise ValueError('Select one valid --only prefix for proof')
    key = render_key((width,height,samples,scene.cycles.transparent_max_bounces))
    report.update(resolution=[width,height],samples=samples,images=[],rendered=0)
    for fname, cam_name, preset in selected:
        cam = bpy.data.objects.get(cam_name)
        if not cam or cam.type!='CAMERA':
            raise RuntimeError('Missing camera '+cam_name)
        scene.camera = cam
        out_path = out_dir / key / f"{fname}-{cam_name}-{preset}.png"
        report['images'].append(str(out_path))
        if valid_png(out_path,width,height):
            print('[cache]',out_path)
            continue
        setup_weather(scene, preset=preset)
        t0 = time.perf_counter()
        if render_png(scene,out_path):
            report['render_s']=round(report.get('render_s',0)+time.perf_counter()-t0,3)
            report['rendered']+=1
        print('[render]',out_path,flush=True)


if __name__ == "__main__":
    args=parse_args()
    with job('still',output_mib=12*len(SHOTS),label='still-'+args.mode) as report:
        main(args,report)
