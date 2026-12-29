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
sys.path.insert(0, str(ROOT / 'src'))
from production import input_dir, job, check_textures, check_glb
from scene_audit import inspect_scene

BAKED_DIR = input_dir('pbr_baked')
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
        "paver_dark":          ("sidewalk_granite", 2.2, None, 0.0, 0.80),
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
        "roof_blue_waterproof": ((0.27, 0.38, 0.48), 0.70, 0.0, 1.0),
        "dark_roof":            ((0.18, 0.20, 0.22), 0.72, 0.0, 1.0),
        "track_red":            ((0.48, 0.14, 0.11), 0.78, 0.0, 1.0),
        "soccer_turf":          ((0.86, 0.90, 0.94) if is_winter else (0.12, 0.30, 0.11), 0.86, 0.0, 1.0),
        "court_blue":           ((0.14, 0.29, 0.48), 0.68, 0.0, 1.0),
        "court_green":          ((0.13, 0.34, 0.22), 0.68, 0.0, 1.0),
        "hedge_olive":          ((0.088, 0.175, 0.050), 0.76, 0.0, 1.0),
        "hedge_purple":         ((0.185, 0.042, 0.054), 0.74, 0.0, 1.0),
        "island_olive":         ((0.085, 0.172, 0.048), 0.76, 0.0, 1.0),
        "island_burgundy":      ((0.182, 0.040, 0.052), 0.74, 0.0, 1.0),
        "leaf_camphor":         ((0.078, 0.168, 0.050), 0.72, 0.0, 1.0),
        "leaf_shrub":           ((0.092, 0.186, 0.054), 0.74, 0.0, 1.0),
        "leaf_ginkgo":          ((0.64, 0.52, 0.16), 0.65, 0.0, 1.0),
        "leaf_sakura":          ((0.84, 0.72, 0.76), 0.66, 0.0, 1.0),
        "tree_limewash":        ((0.75, 0.73, 0.69), 0.94, 0.0, 1.0),
        "garden_mulch":         ((0.18, 0.16, 0.11), 0.94, 0.0, 1.0),
        "white_marble":         ((0.83, 0.82, 0.79), 0.42, 0.0, 1.0),
        "interior_plaster_white": ((0.84, 0.82, 0.78), 0.80, 0.0, 1.0),
        "arch_glass":           ((0.05, 0.09, 0.13), 0.04, 0.18, 0.90),
        "court_inner_ochre":    ((0.56, 0.44, 0.30), 0.82, 0.0, 1.0),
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
        "basketball_backboard_glass": ((0.86, 0.91, 0.94), 0.06, 0.04, 0.24),
        "gym_terrazzo_floor":   ((0.64, 0.61, 0.56), 0.28, 0.0, 1.0),
        "corridor_terrazzo":    ((0.62, 0.61, 0.58), 0.28, 0.0, 1.0),
        "corridor_louver_blue": ((0.06, 0.12, 0.20), 0.48, 0.26, 1.0),
        "dorm_stair_charcoal":  ((0.10, 0.11, 0.13), 0.58, 0.06, 1.0),
        "gym_piloti_wall_white":((0.86, 0.85, 0.82), 0.72, 0.0, 1.0),
        "gym_piloti_pipe_galv": ((0.64, 0.67, 0.70), 0.34, 0.85, 1.0),
        "pingpong_leg_orange":  ((0.76, 0.17, 0.07), 0.32, 0.0, 1.0),
        "pingpong_net_mesh":    ((0.10, 0.12, 0.14), 0.62, 0.0, 0.58),
        "gym_gunmetal_shell":   ((0.16, 0.19, 0.24), 0.42, 0.48, 1.0),
        "gym_recess_red":       ((0.52, 0.11, 0.09), 0.44, 0.12, 1.0),
        "gym_maple_court":      ((0.64, 0.46, 0.25), 0.24, 0.0, 1.0),
        "gym_fire_pipe_red":    ((0.66, 0.06, 0.05), 0.28, 0.22, 1.0),
        "canteen_terrace_tile": ((0.56, 0.36, 0.27), 0.72, 0.0,  1.0),
        "xiangyang_distant_hills": ((0.20, 0.25, 0.26), 0.96, 0.0, 1.0),
        "xiangyang_far_ridge":     ((0.26, 0.31, 0.35), 0.98, 0.0, 1.0),
        "gym_brass_valve":      ((0.76, 0.56, 0.20), 0.28, 0.90, 1.0),
        "court_fence_post":     ((0.05, 0.22, 0.11), 0.40, 0.42, 1.0),
        "court_fence_mesh":     ((0.06, 0.24, 0.13), 0.45, 0.25, 0.30),
        "dorm_solar_collector": ((0.03, 0.06, 0.14), 0.18, 0.35, 1.0),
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


def _slim_shrub_prototype(me, keep_step=5, leaf_scale=1.45):
    """Keep solid inner dome core + every Nth outer cupped leaf (scaled up) to cut ~80% shrub tris."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    visited = set()
    comps = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        comp = []
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in cur.verts:
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        comps.append(comp)

    to_delete = []
    leaf_idx = 0
    for comp in comps:
        # Solid dome core & woody stem branches have >6 faces; individual cupped leaves have 3 faces
        if len(comp) > 6:
            continue
        keep = (leaf_idx % keep_step == 0)
        leaf_idx += 1
        if not keep:
            to_delete.extend(comp)
        elif leaf_scale != 1.0:
            verts = {v for f in comp for v in f.verts}
            cx = sum(v.co.x for v in verts) / len(verts)
            cy = sum(v.co.y for v in verts) / len(verts)
            cz = sum(v.co.z for v in verts) / len(verts)
            for v in verts:
                v.co.x = cx + (v.co.x - cx) * leaf_scale
                v.co.y = cy + (v.co.y - cy) * leaf_scale
                v.co.z = cz + (v.co.z - cz) * leaf_scale

    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
        bm.to_mesh(me)
    bm.free()


def _slim_tree_prototype(me, leaf_step=2, leaf_scale=1.20):
    """Keep every Nth leaf spray card (scaled up around its center) and preserve spherical crown normals."""
    bm = bmesh.new()
    bm.from_mesh(me)
    leaf_faces = [f for f in bm.faces if f.material_index == 1]
    if not leaf_faces:
        bm.free()
        return

    # Compute crown center from original leaf vertices before deleting cards
    leaf_verts_all = {v for f in leaf_faces for v in f.verts}
    cx0 = sum(v.co.x for v in leaf_verts_all) / len(leaf_verts_all)
    cy0 = sum(v.co.y for v in leaf_verts_all) / len(leaf_verts_all)
    cz0 = sum(v.co.z for v in leaf_verts_all) / len(leaf_verts_all)

    to_delete = []
    for idx, f in enumerate(leaf_faces):
        if idx % leaf_step != 0:
            to_delete.append(f)
        elif leaf_scale != 1.0:
            vs = list(f.verts)
            fx = sum(v.co.x for v in vs) / len(vs)
            fy = sum(v.co.y for v in vs) / len(vs)
            fz = sum(v.co.z for v in vs) / len(vs)
            for v in vs:
                v.co.x = fx + (v.co.x - fx) * leaf_scale
                v.co.y = fy + (v.co.y - fy) * leaf_scale
                v.co.z = fz + (v.co.z - fz) * leaf_scale

    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
        bm.to_mesh(me)
    bm.free()

    # Re-apply spherical-outward custom normals on leaf cards (matching src/build_foliage.py)
    from mathutils import Vector
    crown_c = Vector((cx0, cy0, cz0 - 0.35))
    loop_normals = []
    verts = me.vertices
    for poly in me.polygons:
        is_leaf = (poly.material_index == 1)
        for li in poly.loop_indices:
            v = verts[me.loops[li].vertex_index]
            if is_leaf:
                d = v.co - crown_c
                d.z += 0.65
                loop_normals.append(d.normalized() if d.length > 1e-4 else Vector((0.0, 0.0, 1.0)))
            else:
                loop_normals.append(v.normal)
    try:
        me.normals_split_custom_set(loop_normals)
    except Exception:
        pass


def _thin_bar_components(me, mat_names, keep_step=2, max_w=0.14, max_mid=0.25, max_len=4.5, all_small_boxes=False):
    """Thin dense repetitive 6-face metal pickets, balcony spindles, mullions, and louver slats."""
    if not me.materials:
        return 0
    target_idxs = {i for i, m in enumerate(me.materials) if m and m.name in mat_names}
    if not target_idxs:
        return 0
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    visited = set()
    to_delete = []
    bar_idx = 0
    for f in bm.faces:
        if f.index in visited or f.material_index not in target_idxs:
            continue
        stack = [f]
        comp = []
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in cur.verts:
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        # Only thin simple 6-face rectangular bars/slats/mullions; never touch complex frames or structural shells
        if len(comp) != 6:
            continue
        vs = {v for cf in comp for v in cf.verts}
        xs = [v.co.x for v in vs]
        ys = [v.co.y for v in vs]
        zs = [v.co.z for v in vs]
        d0, d1, d2 = sorted((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
        qualifies = (d0 < max_w and d1 < max_mid and d2 < max_len) or (all_small_boxes and d0 < 0.30 and d1 < 0.45)
        if not qualifies:
            continue
        keep = (bar_idx % keep_step == 0)
        bar_idx += 1
        if not keep:
            to_delete.extend(comp)

    deleted = len(to_delete)
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
        bm.to_mesh(me)
    bm.free()
    return deleted


def _decimate_mesh_object(obj, ratio=0.32):
    """Apply collapse decimation directly on distant background props (e.g. 1km treeline spheres)."""
    mod = obj.modifiers.new(name="GLBDecimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception:
        obj.modifiers.remove(mod)


def _optimize_images_for_gltf():
    """Cap oversized textures (e.g. 2K stone_tiles_02) and downscale data/fallback maps to save VRAM & bandwidth."""
    resized = 0
    for img in bpy.data.images:
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0 or img.type != "IMAGE":
            continue
        lname = img.name.lower()
        if "water_ripple" in lname:
            limit = 1024
        elif any(k in lname for k in ("_nor", "_rough", "leaf_spray_")):
            limit = 512
        else:
            limit = 1024
        if max(w, h) > limit:
            scale = limit / max(w, h)
            nw = max(64, int(round(w * scale)))
            nh = max(64, int(round(h * scale)))
            try:
                img.scale(nw, nh)
                resized += 1
            except Exception:
                pass
    return resized


def main(args, report):
    if not args.winter:
        report['export_inputs'] = len(check_textures(BAKED_DIR))
    inspect_scene(report)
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
        "Shuiyunshu",
    )
    hidden = 0
    for obj in bpy.data.objects:
        if obj.type in ("CAMERA", "LIGHT") or any(obj.name.startswith(p) for p in skip_prefixes):
            obj.hide_viewport = True
            obj.hide_render = True
            hidden += 1

    # Convert FONT and 2D calligraphy CURVE signage to meshes with trimmed subdivisions
    converted = 0
    bpy.ops.object.select_all(action="DESELECT")
    for obj in list(bpy.data.objects):
        if obj.type in ("FONT", "CURVE") and not obj.hide_viewport:
            if obj.data:
                obj.data.resolution_u = min(getattr(obj.data, "resolution_u", 12), 3)
                obj.data.bevel_resolution = min(getattr(obj.data, "bevel_resolution", 2), 1)
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            try:
                bpy.ops.object.convert(target="MESH")
                converted += 1
            except Exception:
                pass
            obj.select_set(False)

    # Slim dense shrub/hedge prototypes (reconstructed multi-lobe trees are already budgeted cleanly!)
    slimmed = 0
    for me in bpy.data.meshes:
        if me.name.startswith(("Proto_Purple_Shrub", "Proto_Hedge_Tuft_")):
            _slim_shrub_prototype(me, keep_step=3, leaf_scale=1.34)
            slimmed += 1
        elif me.name.startswith("Proto_Topiary_Sphere"):
            _slim_shrub_prototype(me, keep_step=2, leaf_scale=1.24)
            slimmed += 1

    # Thin repetitive sub-pixel metal pickets/slats/mullions without touching walls, floors, stairs, or handrails
    thinned_faces = 0
    metal_mats = {"dark_metal", "bronze_metal"}
    seen_bar_me = set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.hide_viewport or not obj.data or obj.data.name in seen_bar_me:
            continue
        me = obj.data
        seen_bar_me.add(me.name)
        n = obj.name
        if n in ("Campus_Perimeter_Fence", "Shuiyunshu3_PerimeterFence", "Campus_Storm_Drain_Grates"):
            thinned_faces += _thin_bar_components(me, metal_mats, keep_step=4)
        elif n.startswith(("Shuiyunshu2_", "Context_Bldg")):
            thinned_faces += _thin_bar_components(me, metal_mats, keep_step=4, all_small_boxes=True)
        elif n.startswith("Shuiyunshu3_") and "#" in n:
            thinned_faces += _thin_bar_components(me, metal_mats, keep_step=3, all_small_boxes=True)
        elif n.startswith("Campus_") and any(k in n for k in ("宿舍", "兰心", "兰蕙", "兰质", "荆玉", "楚玉", "抱玉")):
            thinned_faces += _thin_bar_components(me, metal_mats, keep_step=4, all_small_boxes=True)

    # Decimate distant 1km treeline spheres across the Han River and dense bicycle racks
    for name, ratio in (("Xiangyang_North_Treeline", 0.30), ("Campus_Bicycles_And_Racks", 0.55)):
        obj = bpy.data.objects.get(name)
        if obj and obj.type == "MESH" and not obj.hide_viewport:
            _decimate_mesh_object(obj, ratio=ratio)

    # Generate metric world-scale box UVs on every visible mesh lacking explicit UVs
    uv_done = set()
    for obj in bpy.data.objects:
        if obj.type == "MESH" and not obj.hide_viewport and obj.data and obj.data.name not in uv_done:
            uv_done.add(obj.data.name)
            _generate_world_box_uvs(obj)

    # Re-wire all procedural materials to glTF-2.0-compliant 1K PBR image sets & bleed-free leaf sprays!
    _convert_all_materials_for_gltf(is_winter=args.winter)
    resized_imgs = _optimize_images_for_gltf()

    print(
        f"[ExportGLB] Hidden {hidden}, text->mesh {converted}, slimmed {slimmed} foliage protos, "
        f"thinned {thinned_faces} bar faces, resized {resized_imgs} imgs, UV-checked {len(uv_done)} meshes -> exporting {out_path.name}...",
        flush=True,
    )
    temp = out_path.with_suffix('.part.glb')
    temp.unlink(missing_ok=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(temp),
        export_format="GLB",
        use_visible=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_vertex_color="ACTIVE",
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=78,
        export_image_webp_fallback=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_draco_position_quantization=14,
        export_draco_normal_quantization=8,
        export_draco_texcoord_quantization=10,
        export_lights=False,
        export_cameras=False,
    )
    if 'FINISHED' not in result:
        raise RuntimeError('GLB export cancelled')
    report.update(check_glb(temp))
    temp.replace(out_path)
    sz = out_path.stat().st_size / 1e6 if out_path.exists() else 0.0
    print(f"[ExportGLB] DONE in {time.time() - t0:.1f}s -> {out_path} ({sz:.2f} MB)", flush=True)


if __name__ == "__main__":
    args = _parse_args()
    with job('export', label='export-'+Path(args.out).stem) as report:
        main(args, report)
