"""Aerial-to-FPV Straight-Glide Campus Promotional Film (24 fps Cycles OptiX from photographic edition).

7 forward-tracking shots (no classroom interiors, constant forward glide + silky 0.42s cross-dissolves):
  01_aerial_axis    : Drone forward glide over South Gate (Mi Fu plaque), Open Book & Zhishan Plaza
  02_aerial_xuehai  : Drone forward glide over Academic Core, Xuehai Lake & North Canteens
  03_fpv_south_gate : First-person straight walk through South Gate portal toward School Crest Island
  04_fpv_avenue     : First-person straight walk down shaded Tree-Lined Avenue
  05_fpv_corridor   : First-person straight walk down Mingde 2F corridor (orange book lockers & blue louvers)
  06_fpv_pergola    : First-person straight walk inside lakeside Quanxue Timber Pergola
  07_fpv_gym_piloti : First-person straight glide through 1F Gym Piloti Ping-Pong Hall toward outdoor courts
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

from production import job, render_png, valid_png
from studio import open_blend
from world import setup_cycles_optix

FPS = 24
XFADE_S = 0.42

# (name, n_frames, loc0, loc1, tgt0, tgt1, lens_mm, exposure)
SHOTS = [
    ("01_aerial_axis",    72, (31.5, -214.0, 24.0),  (24.5, -162.0, 16.5),  (16.0, -78.0, 6.0),   (11.0, -24.0, 6.0),  26.0, -0.18),
    ("02_aerial_xuehai",  72, (35.0,   18.0, 31.0),  (42.0,  104.0, 27.5),  (44.0, 138.0, 5.5),   (48.0, 218.0, 6.5),  26.0, -0.18),
    ("03_fpv_south_gate", 72, (28.7, -171.5,  1.72), (24.8, -141.5,  1.72), (19.0,-102.0, 2.35),  (16.0, -78.0, 2.25), 24.0, -0.18),
    ("04_fpv_avenue",     72, (-16.8, -81.0,  1.68), (-19.4, -56.5,  1.68), (-22.6,-28.0, 2.50),  (-25.2, -4.0, 2.50), 24.0, -0.18),
    ("05_fpv_corridor",   78, (-51.05,-44.40, 5.58), (-49.35,-55.20, 5.58), (-45.95,-76.80, 5.42),(-44.25,-87.60, 5.42),24.0,  0.95),
    ("06_fpv_pergola",    72, (51.8,   97.9,  1.80), (41.2,   97.3,  1.80), (26.0,  96.2, 1.85),  (16.0,  95.6, 1.85), 24.0, -0.05),
    ("07_fpv_gym_piloti", 78, (-154.5,-21.5,  1.95), (-163.8,-12.6,  1.95), (-176.5, -5.0, 1.88), (-174.5, 13.5, 2.05),24.0,  1.55),
]


def _setup_cam(scene):
    cam_data = bpy.data.cameras.new("Promo_Cam")
    cam_data.clip_start = 0.12
    cam_data.clip_end = 3600.0
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 8.0
    cam = bpy.data.objects.new("Promo_Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def _pose_cam(cam, loc0, loc1, tgt0, tgt1, lens, t):
    p = Vector(loc0).lerp(Vector(loc1), t)
    a = Vector(tgt0).lerp(Vector(tgt1), t)
    cam.location = p
    cam.rotation_euler = (a - p).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = max(1.0, (a - p).length)


def _assemble_video(shot_dirs, out_mp4):
    """Encode each shot and join with silky optical cross-dissolves via ffmpeg xfade."""
    clip_paths = []
    for name, n_frames, *_ in SHOTS:
        sdir = shot_dirs[name]
        clip = sdir / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-framerate", str(FPS),
            "-i", str(sdir / "frame_%04d.png"),
            "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
            str(clip),
        ], check=True)
        clip_paths.append((clip, n_frames / FPS))

    # Build chained xfade filtergraph with constant-momentum fade transitions
    inputs = []
    for clip, _ in clip_paths:
        inputs += ["-i", str(clip)]
    filters = []
    prev_lbl = "[0:v]"
    offset = clip_paths[0][1] - XFADE_S
    for idx in range(1, len(clip_paths)):
        out_lbl = "[vout]" if idx == len(clip_paths) - 1 else f"[v{idx}]"
        filters.append(f"{prev_lbl}[{idx}:v]xfade=transition=fade:duration={XFADE_S:.3f}:offset={offset:.3f}{out_lbl}")
        prev_lbl = out_lbl
        offset += clip_paths[idx][1] - XFADE_S

    tmp_mp4 = out_mp4.with_suffix(".part.mp4")
    subprocess.run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-crf", "18", "-preset", "medium",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(tmp_mp4),
    ], check=True)
    tmp_mp4.replace(out_mp4)
    print(f"[promo] Assembled silky MP4 -> {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["preview", "render", "encode"], default="preview")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--only", type=str, default="", help="Optional comma-separated shot names")
    args = p.parse_args(argv)

    out_root = ROOT / "renders" / "promo"
    out_root.mkdir(parents=True, exist_ok=True)
    shot_dirs = {s[0]: out_root / "frames" / s[0] for s in SHOTS}
    for d in shot_dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    if args.mode == "encode":
        _assemble_video(shot_dirs, out_root / "xiangyang_no4_promo_aerial_fpv.mp4")
        return

    edition = ROOT / "xiangyang_no4_photographic.blend"
    w = 960 if args.mode == "preview" else args.width
    h = w * 9 // 16
    spp = 12 if args.mode == "preview" else args.samples
    only = {x.strip() for x in args.only.split(",") if x.strip()} if args.only else None

    with job("film", output_mib=600, label="promo-" + args.mode) as report:
        open_blend(edition, report)
        scene = bpy.context.scene
        depth = scene.cycles.transparent_max_bounces
        setup_cycles_optix(scene, samples=spp, width=w, height=h)
        scene.cycles.transparent_max_bounces = max(depth, 16)
        cam = _setup_cam(scene)

        t_all = time.perf_counter()
        rendered = 0
        for name, n_frames, loc0, loc1, tgt0, tgt1, lens, exp in SHOTS:
            if only and name not in only:
                continue
            scene.view_settings.exposure = exp
            if args.mode == "preview":
                pdir = out_root / "preview"
                pdir.mkdir(parents=True, exist_ok=True)
                for tag, t in (("0_start", 0.0), ("1_mid", 0.5), ("2_end", 1.0)):
                    _pose_cam(cam, loc0, loc1, tgt0, tgt1, lens, t)
                    render_png(scene, pdir / f"{name}_{tag}.png")
                    rendered += 1
            else:
                sdir = shot_dirs[name]
                for i in range(n_frames):
                    dst = sdir / f"frame_{i+1:04d}.png"
                    if valid_png(dst, w, h):
                        continue
                    # Constant linear forward speed for silky matched-momentum dissolves across cuts
                    t = i / max(1, n_frames - 1)
                    _pose_cam(cam, loc0, loc1, tgt0, tgt1, lens, t)
                    render_png(scene, dst)
                    rendered += 1
                print(f"[promo] Shot {name} ready ({n_frames} frames, elapsed {time.perf_counter()-t_all:.1f}s)", flush=True)

        report["rendered"] = rendered
        report["elapsed_s"] = round(time.perf_counter() - t_all, 1)
        if args.mode == "render" and not only:
            _assemble_video(shot_dirs, out_root / "xiangyang_no4_promo_aerial_fpv.mp4")


if __name__ == "__main__":
    main()
