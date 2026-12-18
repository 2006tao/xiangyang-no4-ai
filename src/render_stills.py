"""Batch Cycles NVIDIA OptiX Multi-Camera Renderer for xiangyang_no4_shuiyunshu.blend.

Usage:
  blender -b xiangyang_no4_shuiyunshu.blend --python src/render_stills.py -- --mode preview
  blender -b xiangyang_no4_shuiyunshu.blend --python src/render_stills.py -- --mode final --only 01,07
"""
import argparse
import sys
import time
from pathlib import Path
import bpy

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from world import setup_cycles_optix, setup_world_lighting

SHOTS = [
    ("01_south_gate",        "Cam_01_SouthGate",        "afternoon_gold"),
    ("02_zhishan_square",    "Cam_02_ZhishanSquare",    "afternoon_gold"),
    ("03_classroom_interior","Cam_03_Classroom",        "afternoon_gold"),
    ("04_xuehai_pergola",    "Cam_04_XuehaiPergola",    "afternoon_gold"),
    ("05_west_gate_ginkgo",  "Cam_05_WestGateGinkgo",   "afternoon_gold"),
    ("06_yuliangping_retail","Cam_06_YuliangpingRetail","afternoon_gold"),
    ("07_shuiyunshu_gate",   "Cam_07_ShuiyunshuGate",   "afternoon_gold"),
    ("08_shuiyunshu_garden", "Cam_08_ShuiyunshuGarden", "afternoon_gold"),
    ("09_aerial_hero",       "Cam_09_AerialHero",       "afternoon_gold"),
    ("10_dusk_shuiyunshu",   "Cam_10_DuskShuiyunshu",   "dusk_bluehour"),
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
        out_dir = ROOT / "renders" / "final"
    else:
        width, height = 1280, 720
        samples = args.samples or 32
        out_dir = ROOT / "renders" / "preview"

    out_dir.mkdir(parents=True, exist_ok=True)
    setup_cycles_optix(scene, samples=samples, width=width, height=height)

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
            setup_world_lighting(scene, preset=preset)
            active_preset = preset
            # Boost glowing warm home windows & streetlamps dramatically at blue hour
            is_dusk = (preset == "dusk_bluehour")
            for mname, day_e, dusk_e in (("warm_interior_lit", 3.2, 14.0), ("lamp_warm", 8.5, 20.0)):
                mat = bpy.data.materials.get(mname)
                if mat and mat.use_nodes:
                    for nd in mat.node_tree.nodes:
                        if nd.type == "BSDF_PRINCIPLED":
                            nd.inputs["Emission Strength"].default_value = dusk_e if is_dusk else day_e
        if fname == "03_classroom_interior":
            scene.view_settings.exposure = 0.45
        elif preset == "dusk_bluehour":
            scene.view_settings.exposure = 0.05
        else:
            scene.view_settings.exposure = -0.35

        scene.camera = cam
        out_path = out_dir / f"{fname}.png"
        scene.render.filepath = str(out_path)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[Render] {out_path.name} ({width}x{height} @ {samples}spp) -> {time.time() - t0:.1f}s", flush=True)

    print(f"[Render] Batch complete in {time.time() - t_all:.1f}s", flush=True)


if __name__ == "__main__":
    main()
