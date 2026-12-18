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
    p.add_argument("--mode", choices=["preview", "final"], default="preview")
    p.add_argument("--samples", type=int, default=0)
    p.add_argument("--only", type=str, default="")
    return p.parse_args(argv)


def main():
    args = parse_args()
    scene = bpy.context.scene

    if args.mode == "final":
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
    active_preset = None

    t_all = time.time()
    for fname, cam_name, preset in SHOTS:
        if only_set and not any(fname.startswith(k) or k == fname for k in only_set):
            continue
        cam = bpy.data.objects.get(cam_name)
        if not cam:
            print(f"[Render] WARNING: camera {cam_name} missing, skipping", flush=True)
            continue
        if preset != active_preset:
            setup_weather(scene, preset=preset)
            active_preset = preset

        scene.camera = cam
        out_path = out_dir / f"{fname}.png"
        scene.render.filepath = str(out_path)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[Render] {out_path.name} ({width}x{height} @ {samples}spp, {preset}) -> {time.time() - t0:.1f}s", flush=True)

    print(f"[Render] Batch complete in {time.time() - t_all:.1f}s", flush=True)


if __name__ == "__main__":
    main()
