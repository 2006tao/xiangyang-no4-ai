"""Cinematic 1:1 Walkthrough Film Renderer (Blender 4.5 + Cycles NVIDIA OptiX + ffmpeg).

Renders a smooth 7-shot, 24fps architectural walkthrough film (420 frames = 17.5 seconds)
following the real school-to-home journey:
  Shot 1 (001-060): Approach 湖北省襄阳市第四中学南大门 & 翻开校训石书 (追求卓越｜崇尚科学)
  Shot 2 (061-120): Stroll through 至善广场 past 校徽石 & Teaching Buildings
  Shot 3 (121-180): Slow dolly inside sunlit 1:1 明德楼 Classroom looking out onto campus
  Shot 4 (181-240): Glide along mirror-reflective 学海 shoreline toward curved 劝学长廊 & sakura
  Shot 5 (241-300): Walk west down golden 银杏路 through 西门 toward 鱼梁坪大道 & 陪读底商
  Shot 6 (301-360): Cross into 冠通·水云墅三期（桃李湾）东主大门 & 中心镜面水池 / 桃李亭
  Shot 7 (361-420): Sweeping golden-hour aerial crane pulling back over BOTH 襄阳四中 & 水云墅三期!
"""
import math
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

from world import setup_cycles_optix, setup_world_lighting

SHOTS = [
    # (name, n_frames, loc0, loc1, tgt0, tgt1, lens, preset, exposure)
    ("01_south_gate",    60, (35.5, -201.0, 2.3),   (30.5, -187.0, 2.5),  (28.5, -160.0, 4.9),  (27.5, -156.0, 5.6),  28.0, "afternoon_gold", -0.35),
    ("02_zhishan_plaza", 60, (24.0, -132.0, 1.72),  (16.0, -112.0, 1.72), (10.0,  -40.0, 7.5),  (4.0,   -18.0, 8.2),  26.0, "afternoon_gold", -0.35),
    ("03_classroom",     60, (-53.0, -35.8, 1.65),  (-51.4, -34.2, 1.62), (-49.2, -29.2, 1.55), (-46.8, -30.5, 1.65), 24.0, "afternoon_gold",  0.42),
    ("04_xuehai_lake",   60, (18.0,   49.5, 2.0),   (32.0,   52.0, 2.1),  (38.0,   99.0, 2.8),  (40.0,   99.0, 2.7),  28.0, "afternoon_gold", -0.35),
    ("05_west_gate",     60, (-182.0, -61.5, 1.72), (-212.0, -66.5, 1.72),(-230.0, -70.0, 4.0),  (-288.0, -90.0, 4.2), 28.0, "afternoon_gold", -0.35),
    ("06_shuiyunshu",    60, (-295.0, -112.0, 1.80),(-316.0, -116.0, 1.80),(-332.0, -119.0, 4.2), (-365.0, -121.0, 4.4),28.0, "afternoon_gold", -0.35),
    ("07_aerial_outro",  60, (-245.0, -415.0, 165.0),(-295.0, -475.0, 210.0),(-185.0, -55.0, 8.0),(-195.0, -65.0, 8.0), 25.0, "afternoon_gold", -0.35),
]


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def main():
    scene = bpy.context.scene
    # 1280x720 24fps @ 24 samples OptiX denoised = crystal smooth & ~2.5 min total on RTX 3080!
    width, height, samples = 1280, 720, 24
    setup_cycles_optix(scene, samples=samples, width=width, height=height)
    scene.render.image_settings.file_format = "PNG"

    frames_dir = ROOT / "film" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("frame_*.png"):
        old.unlink()

    cam_data = bpy.data.cameras.new("Film_Walkthrough_Cam")
    cam_data.clip_start = 0.15
    cam_data.clip_end = 5000.0
    cam_obj = bpy.data.objects.new("Film_Walkthrough_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    active_preset = None
    frame_idx = 0
    total_frames = sum(s[1] for s in SHOTS)
    t_all = time.time()

    for sname, n_frames, loc0, loc1, tgt0, tgt1, lens, preset, exp in SHOTS:
        if preset != active_preset:
            setup_world_lighting(scene, preset=preset)
            active_preset = preset
        scene.view_settings.exposure = exp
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
        print(f"[Film] Shot {sname} ({n_frames}f) done in {time.time() - t_s:.1f}s ({frame_idx}/{total_frames})", flush=True)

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
    print(f"[Film] COMPLETE in {time.time() - t_all:.1f}s -> {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
