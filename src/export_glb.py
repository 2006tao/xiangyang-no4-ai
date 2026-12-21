"""Export WebGL-photorealistic Draco-compressed GLB files for the 1:1 Three.js First-Person Viewer.

Automatically converts Blender procedural node graphs (TexBrick/TexNoise/Mix/Translucent)
into 100% glTF-2.0-compliant Image-Texture PBR graphs (assets/pbr_baked/ & assets/foliage/)
with world-scale metric box UVs so roads, granite plazas, lush lawns, dry-hung stone seams,
brickwork, water ripples, and bleed-free sunlit tree canopies render identically crisp in WebGL!

Usage:
  blender -b xiangyang_no4_shuiyunshu.blend --python src/export_glb.py -- --out export/campus_normal.glb
  blender -b xiangyang_no4_winter.blend     --python src/export_glb.py -- --out export/campus_winter.glb --winter
"""
import argparse
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parent.parent
BAKED_DIR = ROOT / "assets" / "pbr_baked"
FOL_DIR = ROOT / "assets" / "foliage"


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=str, required=True)
    p.add_argument("--winter", action="store_true")
    return p.parse_args(argv)


def _load_img(path, is_data=False):
    img = bpy.data.images.load(str(path), check_existing=True)
    try:
        img.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
    except Exception:
        pass
    return img


def _rewire_pbr_tex(mat, prefix, tile_m=3.0, rough_override=None, metal=0.0, nor_str=0.85, base_dir=BAKED_DIR):
    """Replace procedural node graph with clean glTF-2.0-compliant UV -> Mapping -> Image -> Principled BSDF."""
    if not mat:
        return
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metal
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / max(0.2, tile_m)
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    diff_p = base_dir / f"{prefix}_diff.jpg"
    rough_p = base_dir / f"{prefix}_rough.jpg"
    nor_p = base_dir / f"{prefix}_nor.jpg"

    if diff_p.exists():
        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = _load_img(diff_p, is_data=False)
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])
        nt.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])

    if rough_override is not None:
        bsdf.inputs["Roughness"].default_value = rough_override
    elif rough_p.exists():
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = _load_img(rough_p, is_data=True)
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])

    if nor_p.exists():
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img(nor_p, is_data=True)
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nor_str
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def _rewire_alpha_foliage(mat, png_name, rough=0.62, winter_frost=False):
    """Wire bleed-free RGBA leaf cluster straight into Principled Base Color + Alpha (glTF MASK)."""
    if not mat:
        return
    p = FOL_DIR / png_name
    if not p.exists():
        return
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.20
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _load_img(p, is_data=False)
    if winter_frost:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        # Subtle frosted winter tint while preserving glTF image export
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.72
    else:
        # Blender 4.5 glTF recognizes an explicit comparison as MASK, not BLEND.
        clip = nt.nodes.new("ShaderNodeMath")
        clip.operation = "GREATER_THAN"
        clip.inputs[1].default_value = 0.36
        nt.links.new(tex.outputs["Alpha"], clip.inputs[0])
        nt.links.new(clip.outputs[0], bsdf.inputs["Alpha"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    mat.blend_method = "CLIP"
    mat.alpha_threshold = 0.38 if winter_frost else clip.inputs[1].default_value
    mat.use_backface_culling = False


def _rewire_solid(mat, rgb, rough=0.65, metal=0.0, alpha=1.0, emit_rgb=None, emit_str=0.0, nor_file=None, nor_tile=6.0, nor_str=0.5):
    if not mat:
        return
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 0.99:
        mat.blend_method = "BLEND"
    if emit_rgb and emit_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_rgb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
    if nor_file and (BAKED_DIR / nor_file).exists():
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        s = 1.0 / max(0.5, nor_tile)
        mp.inputs["Scale"].default_value = (s, s, s)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img(BAKED_DIR / nor_file, is_data=True)
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nor_str
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])


def _has_real_uvs(me):
    if not me.uv_layers:
        return False
    uv_data = me.uv_layers.active.data
    if not uv_data:
        return False
    # Sample up to 60 UV coords to see if UVs were intentionally authored (not all 0,0)
    step = max(1, len(uv_data) // 60)
    for i in range(0, len(uv_data), step):
        u, v = uv_data[i].uv
        if abs(u) > 1e-4 or abs(v) > 1e-4:
            return True
    return False


def _generate_world_box_uvs(obj):
    """Assign clean metric 1:1 triplanar box UVs to meshes lacking explicit UV coordinates."""
    me = obj.data
    if not me or len(me.polygons) == 0:
        return
    if _has_real_uvs(me):
        return
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.verify()
    sx, sy, sz = obj.scale
    for f in bm.faces:
        nx, ny, nz = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
        for lp in f.loops:
            co = lp.vert.co
            wx, wy, wz = co.x * sx, co.y * sy, co.z * sz
            if nz >= nx and nz >= ny:
                lp[uv_layer].uv = (wx, wy)
            elif nx >= ny:
                lp[uv_layer].uv = (wy, wz)
            else:
                lp[uv_layer].uv = (wx, wz)
    bm.to_mesh(me)
    bm.free()


def _convert_all_materials_for_gltf(is_winter=False):
    mats = bpy.data.materials
    # 1. Baked 1K PBR sets (world-scale tile_m in meters!)
    pbr_map = {
        "asphalt_worn":        ("asphalt_dark",     4.2, 0.45 if is_winter else None, 0.0, 0.85),
        "paver_plaza":         ("dark_granite" if is_winter else "plaza_granite", 2.4, 0.36 if is_winter else None, 0.0, 0.80),
        "paver_light":         ("dark_granite" if is_winter else "plaza_granite", 2.4, 0.36 if is_winter else None, 0.0, 0.80),
        "paver_granite_grid":  ("dark_granite" if is_winter else "plaza_granite", 2.4, None, 0.0, 0.80),
        "stone_light":         ("plaza_granite",    2.4, None, 0.0, 0.75),
        "stone_step":          ("plaza_granite",    2.0, None, 0.0, 0.80),
        "granite_warm":        ("plaza_granite",    2.6, None, 0.0, 0.75),
        "granite_grey":        ("sidewalk_granite", 2.4, None, 0.0, 0.80),
        "paver_dark":          ("dark_granite",     2.2, None, 0.0, 0.85),
        "concrete_sidewalk":   ("sidewalk_granite", 2.4, 0.42 if is_winter else None, 0.0, 0.80),
        "stucco_cream":        ("dryhung_cream",    4.8, None, 0.0, 0.85),
        "wall_cream":          ("dryhung_cream",    4.8, None, 0.0, 0.85),
        "red_brick":           ("brick_russet",     2.2, None, 0.0, 1.05),
        "brick_red":           ("brick_russet",     2.2, None, 0.0, 1.05),
        "terracotta_red":      ("brick_russet",     2.2, None, 0.0, 1.00),
        "bark_camphor":        ("bark_camphor",     1.4, None, 0.0, 1.00),
        "bark_dark":           ("bark_camphor",     1.4, None, 0.0, 1.00),
        "canteen_floor_tile":  ("canteen_tile",     2.4, 0.28, 0.0, 0.55),
        "snow_fresh":          ("snow_fresh",       5.5, 0.55, 0.0, 0.90),
        "snow_packed_slush":   ("snow_fresh",       4.0, 0.42, 0.0, 0.95),
    }
    lawn_prefix = "snow_fresh" if is_winter else "lawn_rich"
    for k in ("lawn_grass", "grass_campus", "grass_park", "lawn_green"):
        pbr_map[k] = (lawn_prefix, 6.0, 0.58 if is_winter else 0.88, 0.0, 0.85)

    for mname, (pref, tm, ro, met, ns) in pbr_map.items():
        if mname in mats:
            _rewire_pbr_tex(mats[mname], pref, tile_m=tm, rough_override=ro, metal=met, nor_str=ns)

    # 2. Bleed-free 1024px RGBA leaf cluster sprays -> glTF MASK (zero dark card boxes!)
    spray_map = {
        "spray_camphor":  "leaf_spray_camphor.png",
        "spray_ginkgo":   "leaf_spray_ginkgo.png",
        "spray_sakura":   "leaf_spray_sakura.png",
        "spray_magnolia": "leaf_spray_magnolia.png",
        "spray_willow":   "leaf_spray_willow.png",
    }
    if not is_winter:
        spray_map["spray_ginkgo_walk"] = spray_map["spray_ginkgo"]
    for mname, png in spray_map.items():
        if mname in mats:
            _rewire_alpha_foliage(mats[mname], png, rough=0.62, winter_frost=is_winter)

    # 3. Clean physical glTF colors for procedural solid / glass / water / sports / hedge materials
    solids = {
        "roof_blue_waterproof": ((0.22, 0.42, 0.60), 0.65, 0.0, 1.0),
        "dark_roof":            ((0.18, 0.20, 0.22), 0.72, 0.0, 1.0),
        "track_red":            ((0.52, 0.14, 0.11), 0.78, 0.0, 1.0),
        "soccer_turf":          ((0.86, 0.90, 0.94) if is_winter else (0.14, 0.34, 0.12), 0.85, 0.0, 1.0),
        "court_blue":           ((0.13, 0.30, 0.54), 0.68, 0.0, 1.0),
        "court_green":          ((0.14, 0.38, 0.24), 0.68, 0.0, 1.0),
        "hedge_olive":          ((0.14, 0.29, 0.11), 0.70, 0.0, 1.0),
        "hedge_purple":         ((0.26, 0.07, 0.10), 0.68, 0.0, 1.0),
        "leaf_camphor":         ((0.14, 0.30, 0.12), 0.65, 0.0, 1.0),
        "leaf_shrub":           ((0.16, 0.34, 0.13), 0.65, 0.0, 1.0),
        "leaf_ginkgo":          ((0.66, 0.54, 0.18), 0.62, 0.0, 1.0),
        "leaf_sakura":          ((0.86, 0.74, 0.78), 0.62, 0.0, 1.0),
        "garden_mulch":         ((0.11, 0.08, 0.05), 0.94, 0.0, 1.0),
        "white_marble":         ((0.84, 0.83, 0.80), 0.38, 0.0, 1.0),
        "interior_plaster_white": ((0.85, 0.83, 0.79), 0.78, 0.0, 1.0),
        "arch_glass":           ((0.20, 0.30, 0.38), 0.08, 0.15, 0.38),
        "classroom_clear_glass":((0.72, 0.82, 0.88), 0.06, 0.08, 0.22),
        "canteen_clear_glass":  ((0.72, 0.82, 0.88), 0.06, 0.08, 0.24),
        "atrium_glass_rail":    ((0.68, 0.80, 0.86), 0.06, 0.08, 0.30),
        "ice_lake_rim":         ((0.78, 0.88, 0.94), 0.16, 0.05, 0.72),
        "city_facade_beige":    ((0.66, 0.62, 0.56), 0.76, 0.0, 1.0),
        "city_facade_grey":     ((0.52, 0.54, 0.57), 0.76, 0.0, 1.0),
        "city_facade_bluegrey": ((0.44, 0.50, 0.56), 0.74, 0.0, 1.0),
        "horizon_earth_muted":  ((0.80, 0.84, 0.88) if is_winter else (0.28, 0.36, 0.24), 0.92, 0.0, 1.0),
        "wood_slat":            ((0.46, 0.28, 0.14), 0.56, 0.0, 1.0),
        "dark_metal":           ((0.12, 0.13, 0.15), 0.35, 0.78, 1.0),
        "bronze_metal":         ((0.36, 0.26, 0.14), 0.32, 0.84, 1.0),
        "gold_metal":           ((0.82, 0.64, 0.24), 0.24, 0.92, 1.0),
        "steel_brushed":        ((0.76, 0.78, 0.80), 0.26, 0.90, 1.0),
        "crimson_metal":        ((0.58, 0.08, 0.07), 0.38, 0.25, 1.0),
        "road_white":           ((0.92, 0.92, 0.90), 0.68, 0.0, 1.0),
        "road_yellow":          ((0.86, 0.66, 0.12), 0.68, 0.0, 1.0),
        "glass_shuiyunshu_dark":((0.10, 0.15, 0.20), 0.08, 0.25, 1.0),
        "glass_shuiyunshu_warm":((0.68, 0.48, 0.26), 0.12, 0.15, 1.0),
    }
    for mname, (rgb, r, met, alp) in solids.items():
        if mname in mats:
            _rewire_solid(mats[mname], rgb, rough=r, metal=met, alpha=alp)

    # Dark interior -> cozy warm amber glow in winter!
    if "dark_interior" in mats:
        if is_winter:
            _rewire_solid(mats["dark_interior"], (0.34, 0.22, 0.12), rough=0.6, emit_rgb=(1.0, 0.70, 0.34), emit_str=1.35)
        else:
            _rewire_solid(mats["dark_interior"], (0.06, 0.07, 0.09), rough=0.85)

    # Rippled reflective water in WebGL!
    for wname in ("water_lake", "water_river", "water_han"):
        if wname in mats:
            wcol = (0.10, 0.20, 0.30) if is_winter else (0.11, 0.25, 0.28)
            _rewire_solid(mats[wname], wcol, rough=0.14, metal=0.18, alpha=0.92, nor_file="water_ripple_nor.jpg", nor_tile=8.0, nor_str=0.55)


def main():
    args = _parse_args()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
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

    # Convert FONT signage to meshes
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

    # Generate metric world-scale box UVs on every visible mesh lacking explicit UVs
    uv_done = set()
    for obj in bpy.data.objects:
        if obj.type == "MESH" and not obj.hide_viewport and obj.data and obj.data.name not in uv_done:
            uv_done.add(obj.data.name)
            _generate_world_box_uvs(obj)

    # Re-wire all procedural materials to glTF-2.0-compliant 1K PBR image sets & bleed-free leaf sprays!
    _convert_all_materials_for_gltf(is_winter=args.winter)

    print(f"[ExportGLB] Hidden {hidden}, text->mesh {converted}, UV-checked {len(uv_done)} meshes -> exporting {out_path.name}...", flush=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_visible=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_image_quality=80,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_lights=False,
        export_cameras=False,
    )
    sz = out_path.stat().st_size / 1e6 if out_path.exists() else 0.0
    print(f"[ExportGLB] DONE in {time.time() - t0:.1f}s -> {out_path} ({sz:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
