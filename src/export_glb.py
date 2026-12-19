"""Export WebGL-optimized Draco-compressed GLB files for the 1:1 Three.js First-Person Viewer.

Usage:
  blender -b xiangyang_no4_shuiyunshu.blend --python src/export_glb.py -- --out export/campus_normal.glb
  blender -b xiangyang_no4_winter.blend     --python src/export_glb.py -- --out export/campus_winter.glb
"""
import argparse
import sys
import time
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parent.parent


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=str, required=True)
    return p.parse_args(argv)


def main():
    args = _parse_args()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    # Hide Cycles-only volumetric clouds, animated WebGL snowflakes, and ultra-high-count tiny confetti scatter
    # so WebGL loads fast while preserving 100% of architecture, classrooms, interiors, trees, hedges, snow & props!
    skip_prefixes = (
        "Weather_3D_Clouds",
        "Winter_Snowflakes",
        "Grass_Tuft",
        "Fallen_",
        "Tulip_Patch",
    )
    hidden = 0
    for obj in bpy.data.objects:
        if obj.type in ("CAMERA", "LIGHT") or any(obj.name.startswith(p) for p in skip_prefixes):
            obj.hide_viewport = True
            obj.hide_render = True
            hidden += 1

    # Convert any FONT curve objects (3D signage like 明德楼 / 冠通·水云墅 / 至美书苑) into meshes so glTF exports them crisply!
    converted = 0
    bpy.ops.object.select_all(action="DESELECT")
    for obj in list(bpy.data.objects):
        if obj.type == "FONT" and not obj.hide_viewport:
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            try:
                bpy.ops.object.convert(target="MESH")
                converted += 1
            except Exception:
                pass
            obj.select_set(False)

    print(f"[ExportGLB] Hidden {hidden} non-WebGL objs, converted {converted} 3D text signs -> exporting {out_path.name}...", flush=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_visible=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=76,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_lights=False,
        export_cameras=False,
    )
    sz = out_path.stat().st_size / 1e6 if out_path.exists() else 0.0
    print(f"[ExportGLB] DONE in {time.time() - t0:.1f}s -> {out_path} ({sz:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
