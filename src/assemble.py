"""Master Assembler v4 for 湖北省襄阳市第四中学（环城南路校区）↔ 冠通·水云墅三期.

Supports BOTH Normal (`xiangyang_no4_shuiyunshu.blend`) and Dedicated Winter Snow
(`xiangyang_no4_winter.blend`) builds via `--season normal|winter`:
- Per-building Tsinghua-tier structural micro-details (stepped stone window reveals,
  vertical bronze louvers + AC condensers, rain downspouts, fire hydrants, water stations,
  gold-emblem culture pillars, stair-tower crest plaques, winter-only bicycle parking, wayfinding kiosks)
- Walkable Enterable Interiors across ALL 5 teaching buildings (`明德楼`/`立德楼`/`厚德楼`/`至善楼`/`至真楼`:
  Gaokao Classrooms, Teachers' Offices, Physics/Chemistry Science Labs) + `至美楼` Grand Atrium & Library
- Dedicated Winter Snow Season (`src/build_winter.py` + `weather.py` `winter_snow`)
- Writes exact `export/teleport_points.json` for 1:1 First-Person WebGL Walkthrough + Phone YesPlayMusic
"""
import argparse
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
from build_campus_arch import build_campus_arch, PLAZA_OX, PLAZA_OY, PLAZA_ANG
from build_campus_grounds import build_campus_grounds
from build_shuiyunshu import build_shuiyunshu
from build_city_roads import build_city_roads
from build_foliage import build_foliage
from build_atrium import build_zhimei_atrium
from build_classroom import build_classroom
from build_canteens import build_canteens
from build_winter import apply_winter_season


CAMERA_SPECS = [
    # (name, location, target, lens_mm, weather_preset, dof_fstop)
    ("Cam_01_SouthGate",           (33.5, -196.0, 2.55),  (28.5, -162.0, 5.2),  26.0, "golden_clouds", 5.6),
    ("Cam_02_ZhishanSquare",       (26.0, -112.0, 12.5),  (20.0,   22.0, 5.5),  30.0, "golden_clouds", 6.3),
    ("Cam_03_MingdeCorridorSunset",(-15.0, -35.0,  3.2),  (-45.0, -18.0, 8.5),  30.0, "golden_clouds", 5.6),
    ("Cam_04_XuehaiPergola",       (20.5,   51.2, 1.85),  (38.5,   99.0, 3.8),  25.0, "golden_clouds", 5.6),
    ("Cam_05_XuehaiDuskGlow",      (19.5,   51.0, 1.85),  (39.0,   99.0, 3.5),  25.0, "dusk_bluehour", 4.0),
    ("Cam_06_WestGateRain",        (-190.0, -63.0, 1.72), (-230.0, -70.0, 4.2), 28.0, "after_rain",    5.6),
    ("Cam_07_YuliangpingSunset",   (-279.0, -83.0, 1.85), (-308.0, -113.0, 4.6),26.0, "sunset_glow",   5.6),
    ("Cam_08_ShuiyunshuGate",      (-298.0, -113.0, 1.78),(-332.0, -119.0, 4.6),29.0, "sunset_glow",   5.6),
    ("Cam_09_ShuiyunshuGarden",    (-446.5, -109.5, 1.85),(-486.0, -110.5, 4.8),25.0, "golden_clouds", 5.6),
    ("Cam_10_AerialSunset",        (24.0,  -220.0, 74.0), (20.0,   75.0, 4.0),  28.0, "golden_clouds", 11.0),
    ("Cam_11_DuskShuiyunshu",      (-294.0, -110.0, 2.0), (-334.0, -119.0, 4.8),26.0, "dusk_bluehour", 4.0),
    ("Cam_12_CampusAfterRain",     (10.0,  -95.0, 9.5),   (4.0,    28.0, 9.0),  24.0, "after_rain",    6.3),
]


def create_aimed_camera(name, loc, target, lens_mm, col, fstop=5.6):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.12
    cam_data.clip_end = 10000.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = (Vector(target) - Vector(loc)).length
    cam_data.dof.aperture_fstop = fstop

    cam_obj = bpy.data.objects.new(name, cam_data)
    col.objects.link(cam_obj)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam_obj


def _write_teleport_json(s_cls, s_atr, s_cnt=None, s_arch=None, *, daytime):
    export_dir = ROOT / "export"
    export_dir.mkdir(parents=True, exist_ok=True)
    cls_tp = (s_cls.get("teleports") or {}).get("classroom") or {"name": "明德楼2F·高三(29)班教室", "pos": [-56.0, -71.5, 5.8], "yaw": 0.15}
    off_tp = (s_cls.get("teleports") or {}).get("office") or {"name": "明德楼2F·教师办公室", "pos": [-66.0, -73.0, 5.8], "yaw": 0.15}
    lab_tp = (s_cls.get("teleports") or {}).get("lab") or {"name": "厚德楼2F·理化实验室", "pos": [95.0, 62.0, 5.8], "yaw": 0.15}
    atr_tp = (s_atr or {}).get("teleport") or {"name": "至美楼中庭图书馆", "pos": [2.84, 17.55, 2.84], "yaw": 1.72}
    cnt_tp = (s_cnt or {}).get("teleport") or {"name": "百味轩(一食堂)", "pos": [27.3, 204.1, 2.18], "yaw": 1.72}
    gym_tp = (s_arch or {}).get("gym_teleport") or {"name": "体育馆(室内篮球馆)", "pos": [-166.5, -32.4, 2.25], "yaw": 1.71}

    # Shift Mingde corridor spawn just outside hero classroom doorway (strictly along corridor outward normal!)
    cor_pos = [round(cls_tp["pos"][0] + 1.2, 2), round(cls_tp["pos"][1] + 4.4, 2), cls_tp["pos"][2]]

    hero_points = [
        {"key": "1", "name": "南大门广场", "pos": [32.0, -185.0, 1.75], "yaw": 1.65, "zUp": True},
        {"key": "2", "name": "至善广场·校徽岛", "pos": [23.0, -112.0, 1.75], "yaw": 1.72, "zUp": True},
        {"key": "3", "name": "明德楼2F开放走廊", "pos": cor_pos, "yaw": cls_tp["yaw"], "zUp": True},
        {"key": "4", "name": cls_tp["name"], "pos": cls_tp["pos"], "yaw": cls_tp["yaw"], "zUp": True},
        {"key": "5", "name": off_tp["name"], "pos": off_tp["pos"], "yaw": off_tp["yaw"], "zUp": True},
        {"key": "6", "name": lab_tp["name"], "pos": lab_tp["pos"], "yaw": lab_tp["yaw"], "zUp": True},
        {"key": "7", "name": atr_tp["name"], "pos": atr_tp["pos"], "yaw": atr_tp["yaw"], "zUp": True},
        {"key": "8", "name": cnt_tp["name"], "pos": cnt_tp["pos"], "yaw": cnt_tp["yaw"], "zUp": True},
        {"key": "9", "name": gym_tp["name"], "pos": gym_tp["pos"], "yaw": gym_tp["yaw"], "zUp": True},
        {"key": "0", "name": "学海·劝学长廊", "pos": [22.0, 52.0, 1.75], "yaw": 1.25, "zUp": True},
    ]
    if daytime:
        # Keep the approach on paving, clear of both the stone book and the planted island.
        hero_points[0]["pos"] = [28.4, -170.0, 1.75]
        hero_points[1].update(pos=[PLAZA_OX + 20 * math.sin(PLAZA_ANG),
                                   PLAZA_OY - 20 * math.cos(PLAZA_ANG), 1.77],
                              yaw=math.pi / 2 + PLAZA_ANG)
        a = cls_tp["yaw"]
        x, y, z = cls_tp["pos"]
        hero_points[2]["pos"] = [x + 4.56 * math.sin(a), y - 4.56 * math.cos(a), z]
    rooms_list = [{"name": "学海·劝学长廊", "type": "landmark", "pos": [22.0, 52.0, 1.75], "yaw": 1.25}] + (s_cls.get("all_rooms") or [])
    payload = {
        "coordSystem": "blender_z_up",
        "points": hero_points,
        "rooms": rooms_list,
    }
    out_path = export_dir / "teleport_points.json"
    from production import save_json
    save_json(out_path, payload)
    print(f"[Assemble] Wrote {len(hero_points)} hero teleports + {len(payload['rooms'])} enterable rooms -> {out_path}", flush=True)


def assemble_scene(save_blend=True, pack_textures=True, season="normal", default_weather=None, report=None):
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    setup_cycles_optix(scene, samples=64, width=1920, height=1080)
    scene.cycles.transparent_max_bounces = 24

    osm_path = ROOT / "data" / "osmData.json"
    with open(osm_path, "r", encoding="utf-8") as f:
        osm_data = json.load(f)

    mats = build_material_library()
    print(f"[Assemble] Materials ready: {len(mats)}", flush=True)

    preset = default_weather or ("winter_snow" if season == "winter" else "golden_clouds")
    setup_weather(scene, preset=preset)

    daytime = season == "normal"
    s_arch = build_campus_arch(osm_data, mats, daytime=daytime)
    print(f"[Assemble] Campus_Arch: {s_arch}", flush=True)

    s_grounds = build_campus_grounds(osm_data, mats, daytime=daytime)
    print(f"[Assemble] Campus_Grounds: {s_grounds}", flush=True)

    # Build bespoke landmark canteens & enterable interiors AFTER Campus_Arch so portals carve cleanly!
    s_cnt = build_canteens(osm_data, mats)
    print(f"[Assemble] Campus_Canteens: {s_cnt}", flush=True)

    s_atr = build_zhimei_atrium(osm_data, mats)
    print(f"[Assemble] Zhimei_Grand_Atrium: {s_atr}", flush=True)

    s_cls = build_classroom(osm_data, mats, daytime=daytime)
    print(f"[Assemble] Campus_Interiors: total_rooms={s_cls['total_rooms']} counts={s_cls['counts']} carved={s_cls['carved_faces']}", flush=True)

    if not daytime:
        s_sys = build_shuiyunshu(osm_data, mats)
        print(f"[Assemble] Shuiyunshu3: {s_sys}", flush=True)
    else:
        print("[Assemble] Shuiyunshu3: omitted (Xiangyang No.4 campus-only WebGL & Day edition)", flush=True)

    s_roads = build_city_roads(osm_data, mats)
    print(f"[Assemble] City_Roads_Context: {s_roads}", flush=True)

    s_foliage = build_foliage(osm_data, mats, daytime=daytime)
    print(f"[Assemble] Botanical_Foliage: trees={s_foliage.get('trees')} shrubs={s_foliage.get('shrubs')} hedge_tufts={s_foliage.get('hedge_tufts')}", flush=True)

    cam_col = bpy.data.collections.get("Cameras_Lighting")
    if cam_col is None:
        cam_col = bpy.data.collections.new("Cameras_Lighting")
        scene.collection.children.link(cam_col)

    first_cam = None
    for name, loc, target, lens, _preset, fstop in CAMERA_SPECS:
        c = create_aimed_camera(name, loc, target, lens, cam_col, fstop=fstop)
        if first_cam is None:
            first_cam = c
    scene.camera = first_cam

    if season == "winter":
        s_win = apply_winter_season(scene, osm_data, mats)
        setup_weather(scene, preset="winter_snow")
        print(f"[Assemble] Winter_Snow_Season: {s_win}", flush=True)

    if report is not None:
        from scene_audit import inspect_scene
        inspect_scene(report)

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
        f"[Assemble] DONE ({season}) in {time.time() - t0:.1f}s | Objects={total_objs} | "
        f"UniquePolys={unique_polys:,} | InstancedPolys={instanced_polys:,}",
        flush=True,
    )

    if pack_textures:
        try:
            bpy.ops.file.pack_all()
        except Exception as exc:
            print(f"[Assemble] pack_all warning: {exc}", flush=True)

    if save_blend:
        fname = "xiangyang_no4_winter.blend" if season == "winter" else "xiangyang_no4_shuiyunshu.blend"
        blend_path = ROOT / fname
        if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True):
            raise RuntimeError(f'Failed to save {blend_path}')
        print(f"[Assemble] Saved master .blend -> {blend_path} ({blend_path.stat().st_size / 1e6:.2f} MB)", flush=True)
        if report is not None:
            report['blend_mib'] = round(blend_path.stat().st_size / 2**20, 2)
    _write_teleport_json(s_cls, s_atr, s_cnt, s_arch, daytime=daytime)


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--season", choices=["normal", "winter"], default="normal")
    p.add_argument("--weather", type=str, default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    from production import job
    with job('assemble') as report:
        assemble_scene(season=args.season, default_weather=args.weather or None, report=report)
