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


def main():
    scene = bpy.context.scene
    width, height, samples = 1280, 720, 24
    setup_cycles_optix(scene, samples=samples, width=width, height=height)
    scene.cycles.transparent_max_bounces = 20
    scene.render.image_settings.file_format = "PNG"

    frames_dir = ROOT / "film" / "frames_v2"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("frame_*.png"):
        old.unlink()

    cam_data = bpy.data.cameras.new("Film_Weather_Cam")
    cam_data.clip_start = 0.15
    cam_data.clip_end = 6000.0
    cam_obj = bpy.data.objects.new("Film_Weather_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    active_preset = None
    frame_idx = 0
    total_frames = sum(s[1] for s in SHOTS)
    t_all = time.time()

    for sname, n_frames, loc0, loc1, tgt0, tgt1, lens, preset in SHOTS:
        if preset != active_preset:
            setup_weather(scene, preset=preset)
            active_preset = preset
        cam_data.lens = lens
        v_loc0, v_loc1 = Vector(loc0), Vector(loc1)
        v_tgt0, v_tgt1 = Vector(tgt0), Vector(tgt1)

        t_s = time.time()
        for k in range(n_frames):
            frame_idx += 1
            t = smoothstep(k / max(1, n_frames - 1))
            pos = v_loc0.lerp(v_loc1, t)
            tgt = v_tgt0.lerp(v_tgt1, t)
            cam_obj.location = pos
            cam_obj.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
            out_f = frames_dir / f"frame_{frame_idx:04d}.png"
            scene.render.filepath = str(out_f)
            bpy.ops.render.render(write_still=True)
        print(f"[FilmV2] Shot {sname} ({n_frames}f, {preset}) done in {time.time() - t_s:.1f}s ({frame_idx}/{total_frames})", flush=True)

    out_mp4 = ROOT / "film" / "xiangyang_no4_to_shuiyunshu_walkthrough.mp4"
    ffmpeg_bin = "/home/tmz/.local/bin/ffmpeg"
    cmd = [
        ffmpeg_bin, "-y",
        "-framerate", "24",
        "-i", str(frames_dir / "frame_%04d.png"),
        "-c:v", "libx264", "-preset", "slow", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"[FilmV2] COMPLETE in {time.time() - t_all:.1f}s -> {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
