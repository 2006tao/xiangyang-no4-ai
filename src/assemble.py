"""Master Assembler v2 for 湖北省襄阳市第四中学（环城南路校区）↔ 冠通·水云墅三期.

Features:
- Full Physical Weather System (Nishita Sky + Real Sun Disk + 3D Volumetric Cloud Canopy + Wet Puddles)
- Deep 1.85m Open Exterior Teaching Corridors, Twin-Column Porticos, Crimson Calligraphy Plaques & Skybridges
- Real 2K CC0 Poly Haven PBR Maps + Alpha-Cutout Botanical Trees + 3D Tufted Grass + Tulips + Lakeside Reeds
- 12 Architectural & Weather Hero Cameras packed into xiangyang_no4_shuiyunshu.blend
"""
import json
import math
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
from materials import build_material_library
from build_campus_arch import build_campus_arch
from build_campus_grounds import build_campus_grounds
from build_shuiyunshu import build_shuiyunshu
from build_city_roads import build_city_roads
from build_foliage import build_foliage


CAMERA_SPECS = [
    # (name, location, target, lens_mm, weather_preset, dof_fstop)
    ("Cam_01_SouthGate",           (33.5, -196.0, 2.55),  (28.5, -162.0, 5.2),  26.0, "golden_clouds", 5.6),
    ("Cam_02_ZhishanSquare",       (22.0, -124.0, 1.75),  (4.0,  -30.0, 9.0),   24.0, "sunset_glow",   6.3),
    ("Cam_03_MingdeCorridorSunset",(-18.5, -24.5, 2.0),   (-45.5, -18.5, 9.5),  24.0, "sunset_glow",   5.6),
    ("Cam_04_XuehaiPergola",       (20.5,   51.2, 1.85),  (38.5,   99.0, 3.8),  25.0, "golden_clouds", 5.6),
    ("Cam_05_XuehaiDuskGlow",      (19.5,   51.0, 1.85),  (39.0,   99.0, 3.5),  25.0, "dusk_bluehour", 4.0),
    ("Cam_06_WestGateRain",        (-190.0, -63.0, 1.72), (-230.0, -70.0, 4.2), 28.0, "after_rain",    5.6),
    ("Cam_07_YuliangpingSunset",   (-279.0, -83.0, 1.85), (-308.0, -113.0, 4.6),26.0, "sunset_glow",   5.6),
    ("Cam_08_ShuiyunshuGate",      (-298.0, -113.0, 1.78),(-332.0, -119.0, 4.6),26.0, "sunset_glow",   5.6),
    ("Cam_09_ShuiyunshuGarden",    (-446.5, -109.5, 1.85),(-486.0, -110.5, 4.8),25.0, "golden_clouds", 5.6),
    ("Cam_10_AerialSunset",        (-278.0, -455.0, 195.0),(-188.0, -58.0, 8.0),25.0, "sunset_glow",   11.0),
    ("Cam_11_DuskShuiyunshu",      (-294.0, -110.0, 2.0), (-334.0, -119.0, 4.8),26.0, "dusk_bluehour", 4.0),
    ("Cam_12_CampusAfterRain",     (10.0,  -95.0, 9.5),   (4.0,    28.0, 9.0),  24.0, "after_rain",    6.3),
]


def create_aimed_camera(name, loc, target, lens_mm, col, fstop=5.6):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.15
    cam_data.clip_end = 6000.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = (Vector(target) - Vector(loc)).length
    cam_data.dof.aperture_fstop = fstop

    cam_obj = bpy.data.objects.new(name, cam_data)
    col.objects.link(cam_obj)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam_obj


def assemble_scene(save_blend=True, pack_textures=True, default_weather="sunset_glow"):
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    setup_cycles_optix(scene, samples=64, width=1920, height=1080)

    osm_path = ROOT / "data" / "osmData.json"
    with open(osm_path, "r", encoding="utf-8") as f:
        osm_data = json.load(f)

    mats = build_material_library()
    print(f"[Assemble] Materials ready: {len(mats)}", flush=True)

    # Set up physical Nishita sky + 3D volumetric cloud canopy + wet-puddle shader controls!
    setup_weather(scene, preset=default_weather)

    s_arch = build_campus_arch(osm_data, mats)
    print(f"[Assemble] Campus_Arch: {s_arch}", flush=True)

    s_grounds = build_campus_grounds(osm_data, mats)
    print(f"[Assemble] Campus_Grounds: {s_grounds}", flush=True)

    s_sys = build_shuiyunshu(osm_data, mats)
    print(f"[Assemble] Shuiyunshu3: {s_sys}", flush=True)

    s_roads = build_city_roads(osm_data, mats)
    print(f"[Assemble] City_Roads_Context: {s_roads}", flush=True)

    s_foliage = build_foliage(osm_data, mats)
    print(f"[Assemble] Botanical_Foliage: {s_foliage}", flush=True)

    cam_col = bpy.data.collections.new("Cameras_Lighting")
    scene.collection.children.link(cam_col)

    first_cam = None
    for name, loc, target, lens, _preset, fstop in CAMERA_SPECS:
        c = create_aimed_camera(name, loc, target, lens, cam_col, fstop=fstop)
        if first_cam is None:
            first_cam = c
    scene.camera = first_cam

    unique_meshes = set()
    unique_polys = 0
    instanced_polys = 0
    total_objs = len(bpy.data.objects)
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data:
            p = len(obj.data.polygons)
            instanced_polys += p
            if obj.data.name not in unique_meshes:
                unique_meshes.add(obj.data.name)
                unique_polys += p

    print(
        f"[Assemble] DONE in {time.time() - t0:.1f}s | Objects={total_objs} | "
        f"UniquePolys={unique_polys:,} | InstancedPolys={instanced_polys:,}",
        flush=True,
    )

    if pack_textures:
        try:
            bpy.ops.file.pack_all()
        except Exception as exc:
            print(f"[Assemble] pack_all warning: {exc}", flush=True)

    if save_blend:
        blend_path = ROOT / "xiangyang_no4_shuiyunshu.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)
        print(f"[Assemble] Saved master .blend -> {blend_path} ({blend_path.stat().st_size / 1e6:.2f} MB)", flush=True)


if __name__ == "__main__":
    assemble_scene(save_blend=True, pack_textures=True, default_weather="sunset_glow")
