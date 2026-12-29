"""至美楼 (789741119) Double-Height Grand Atrium & Library Reading Hall Interior.

Exports:
    build_zhimei_atrium(osm_data, mats) -> dict

Coordinate convention: osm_to_bl([x, z]) -> (x, -z) (X=East, Y=North, Z=Up).
Local atrium frame anchored at 至美楼 Edge 7 (south facade) midpoint:
    lx: East (+) / West (-) along the south facade
    ly: North (+) into 至美楼 / South (-) outward toward 至善广场
    z:  World elevation (1F podium & atrium floor = 1.155m, 2F mezzanine = 4.65m)
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector

from geom import FONT_SERIF, add_box, finish_bmesh_object, get_collection, osm_to_bl

ZHIMEI_ID = 789741119
FLOOR_Z = 3.48
MEZZ_SOFFIT_Z = 6.55
MEZZ_TOP_Z = 6.85
CEIL_BAFFLE_Z = 10.45
CEIL_PLENUM_Z = 10.80


def _l2w(cx, cy, ang, lx, ly):
    ca, sa = math.cos(ang), math.sin(ang)
    return cx + lx * ca - ly * sa, cy + lx * sa + ly * ca


def _w2l(cx, cy, ang, wx, wy):
    dx, dy = wx - cx, wy - cy
    ca, sa = math.cos(ang), math.sin(ang)
    return dx * ca + dy * sa, -dx * sa + dy * ca


def _lbox(bm, cx, cy, ang, lx, ly, z0, z1, sx, sy, mat_idx=0):
    wx, wy = _l2w(cx, cy, ang, lx, ly)
    return add_box(bm, wx, wy, 0.5 * (z0 + z1), sx, sy, z1 - z0, mat_idx=mat_idx, rot_z=ang)


def _locate_zhimei(osm_data):
    """Locate 至美楼 (789741119) south facade midpoint, orientation, width & wing depth."""
    buildings = (osm_data or {}).get("campusBuildings", [])
    entry = next((b for b in buildings if b.get("id") == ZHIMEI_ID), None)
    if not entry or not entry.get("points"):
        return 3.12, 15.72, 0.1542, 35.95, 32.9

    pts = [osm_to_bl(p) for p in entry["points"]]
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05:
        pts.pop()

    # Ensure CCW winding so outward edge normal is (dy, -dx) / len
    area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area2 < 0:
        pts.reverse()

    best = None
    for i, p1 in enumerate(pts):
        p2 = pts[(i + 1) % len(pts)]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        elen = math.hypot(dx, dy)
        if elen < 10.0:
            continue
        nx, ny = dy / elen, -dx / elen
        if ny < -0.75:
            score = elen - 0.15 * (p1[1] + p2[1])
            if best is None or score > best[0]:
                best = (score, 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), math.atan2(dy, dx), elen)

    if best is None:
        return 3.12, 15.72, 0.1542, 35.95, 32.9

    _, cx, cy, ang, width = best
    # Compute south wing clear interior depth along inward normal (-sin, cos)
    in_depths = [max(0.0, _w2l(cx, cy, ang, px, py)[1]) for px, py in pts if abs(_w2l(cx, cy, ang, px, py)[0]) <= width * 0.55]
    depth = min(max(in_depths) if in_depths else 32.9, 32.9)
    return cx, cy, ang, width, depth


def _split_poly_plane(poly, axis, val, keep_ge):
    """Split convex polygon [(Vector(lx,ly,z), uv), ...] by coord[axis] >= val or <= val."""
    if len(poly) < 3:
        return [], []
    ge_pts, le_pts = [], []
    n = len(poly)
    for i in range(n):
        p1, uv1 = poly[i]
        p2, uv2 = poly[(i + 1) % n]
        d1 = p1[axis] - val
        d2 = p2[axis] - val
        in1_ge = d1 >= -1e-6
        in2_ge = d2 >= -1e-6
        in1_le = d1 <= 1e-6
        in2_le = d2 <= 1e-6
        if in1_ge:
            ge_pts.append((p1, uv1))
        if in1_le:
            le_pts.append((p1, uv1))
        if (d1 > 1e-6 and d2 < -1e-6) or (d1 < -1e-6 and d2 > 1e-6):
            t = d1 / (d1 - d2)
            pi = p1.lerp(p2, t)
            uvi = (uv1[0] + (uv2[0] - uv1[0]) * t, uv1[1] + (uv2[1] - uv1[1]) * t)
            ge_pts.append((pi, uvi))
            le_pts.append((pi, uvi))
    return (ge_pts, le_pts) if keep_ge else (le_pts, ge_pts)


def _carve_box_from_object(obj, cx, cy, ang, x0, x1, y0, y1, z0, z1, mat_filter=None):
    """Exact Sutherland-Hodgman polygon subtraction of a local AABB from a mesh object."""
    if obj is None or obj.type != "MESH" or not obj.data:
        return 0
    me = obj.data
    mat_names = [m.name if m else "" for m in me.materials]
    ca, sa = math.cos(ang), math.sin(ang)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.active

    planes = ((0, x0, False), (0, x1, True), (1, y0, False), (1, y1, True), (2, z0, False), (2, z1, True))
    to_remove = []
    to_add = []
    for f in bm.faces:
        if mat_filter is not None:
            mn = mat_names[f.material_index] if f.material_index < len(mat_names) else ""
            if mn not in mat_filter:
                continue
        lpts = []
        xs, ys, zs = [], [], []
        for lp in f.loops:
            co = lp.vert.co
            dx, dy = co.x - cx, co.y - cy
            lx, ly = dx * ca + dy * sa, -dx * sa + dy * ca
            uv = (lp[uv_layer].uv.x, lp[uv_layer].uv.y) if uv_layer else (0.0, 0.0)
            lpts.append((Vector((lx, ly, co.z)), uv))
            xs.append(lx)
            ys.append(ly)
            zs.append(co.z)
        if max(xs) <= x0 + 1e-4 or min(xs) >= x1 - 1e-4:
            continue
        if max(ys) <= y0 + 1e-4 or min(ys) >= y1 - 1e-4:
            continue
        if max(zs) <= z0 + 1e-4 or min(zs) >= z1 - 1e-4:
            continue

        to_remove.append(f)
        rem = lpts
        kept = []
        for axis, val, keep_ge in planes:
            out_p, rem = _split_poly_plane(rem, axis, val, keep_ge)
            if len(out_p) >= 3:
                kept.append(out_p)
            if len(rem) < 3:
                break
        if kept:
            to_add.append((kept, f.material_index, f.smooth))

    if not to_remove:
        bm.free()
        return 0

    for f in to_remove:
        bm.faces.remove(f)
    for pieces, midx, sm in to_add:
        for piece in pieces:
            # Skip slivers / degenerate faces
            area_v = Vector((0.0, 0.0, 0.0))
            p0 = piece[0][0]
            for i in range(1, len(piece) - 1):
                area_v += (piece[i][0] - p0).cross(piece[i + 1][0] - p0)
            if area_v.length < 2e-5:
                continue
            wverts = []
            for p, _uv in piece:
                wx = cx + p.x * ca - p.y * sa
                wy = cy + p.x * sa + p.y * ca
                wverts.append(bm.verts.new((wx, wy, p.z)))
            try:
                nf = bm.faces.new(wverts)
            except ValueError:
                continue
            nf.material_index = midx
            nf.smooth = sm
            if uv_layer:
                for lp, (_p, uv) in zip(nf.loops, piece):
                    lp[uv_layer].uv = uv

    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()
    return len(to_remove)


def _carve_south_entry(cx, cy, ang):
    """Open the south double-height glass lobby so interior reading hall glows through."""
    facade_obj = bpy.data.objects.get("Zhimei_Louvered_Facade")
    removed = 0
    if facade_obj:
        # Remove opaque dark_interior backing behind the south curtain glass (z=FLOOR_Z..CEIL_PLENUM_Z+1.8)
        removed += _carve_box_from_object(
            facade_obj, cx, cy, ang, -11.0, 11.0, -0.52, -0.15, FLOOR_Z - 0.05, 12.60,
            mat_filter={"dark_interior"},
        )
        # Carve open walk-through double-door portal at center (lx in [-1.72, 1.72], z=FLOOR_Z..FLOOR_Z+2.42)
        removed += _carve_box_from_object(
            facade_obj, cx, cy, ang, -1.72, 1.72, -1.08, -0.58, FLOOR_Z + 0.01, FLOOR_Z + 2.42,
            mat_filter={"arch_glass", "dark_metal"},
        )

    bldg_obj = next(
        (o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(f"Campus_{ZHIMEI_ID}_")),
        None,
    )
    if bldg_obj:
        # Carve south corridor wall, slabs & dark backing behind the atrium glass bay
        removed += _carve_box_from_object(
            bldg_obj, cx, cy, ang, -10.70, 10.70, -0.32, 2.12, FLOOR_Z + 0.01, CEIL_BAFFLE_Z - 0.05,
        )
    return removed


def _new_mat(name):
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old, do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def _build_atrium_materials(mats):
    lib = {}
    # 1. Honed pale-grey veined marble/granite floor with subtle 1.2m modular tile grid
    m, nt, bsdf, _ = _new_mat("atrium_marble_floor")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.55
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    mix_v = nt.nodes.new("ShaderNodeMix")
    mix_v.data_type = "RGBA"
    mix_v.inputs["A"].default_value = (0.58, 0.57, 0.55, 1.0)
    mix_v.inputs["B"].default_value = (0.43, 0.42, 0.40, 1.0)
    nt.links.new(ns.outputs["Fac"], mix_v.inputs["Factor"])
    bk = nt.nodes.new("ShaderNodeTexBrick")
    bk.offset = 0.0
    bk.inputs["Scale"].default_value = 0.83
    bk.inputs["Mortar Size"].default_value = 0.008
    bk.inputs["Mortar Smooth"].default_value = 0.25
    bk.inputs["Brick Width"].default_value = 1.0
    bk.inputs["Row Height"].default_value = 1.0
    bk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    bk.inputs["Color2"].default_value = (0.94, 0.94, 0.93, 1.0)
    bk.inputs["Mortar"].default_value = (0.52, 0.50, 0.48, 1.0)
    nt.links.new(tc.outputs["Object"], bk.inputs["Vector"])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 0.55
    nt.links.new(mix_v.outputs["Result"], mul.inputs["A"])
    nt.links.new(bk.outputs["Color"], mul.inputs["B"])
    nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.24
    bsdf.inputs["Coat Weight"].default_value = 0.25
    bsdf.inputs["Coat Roughness"].default_value = 0.14
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.03
    nt.links.new(bk.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    lib["floor"] = m

    # 2. Warm honey-oak architectural timber (bookshelves, tables, slats, baffles, stair treads)
    m, nt, bsdf, _ = _new_mat("atrium_oak_warm")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.8, 0.35, 1.8)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 6.5
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs["A"].default_value = (0.39, 0.22, 0.10, 1.0)
    mx.inputs["B"].default_value = (0.56, 0.35, 0.17, 1.0)
    nt.links.new(ns.outputs["Fac"], mx.inputs["Factor"])
    nt.links.new(mx.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.36
    bsdf.inputs["Coat Weight"].default_value = 0.24
    bsdf.inputs["Coat Roughness"].default_value = 0.22
    bm_n = nt.nodes.new("ShaderNodeBump")
    bm_n.inputs["Strength"].default_value = 0.05
    nt.links.new(ns.outputs["Fac"], bm_n.inputs["Height"])
    nt.links.new(bm_n.outputs["Normal"], bsdf.inputs["Normal"])
    lib["oak"] = m

    # 3. Warm dry-hung cream travertine/limestone wall panels
    m, nt, bsdf, _ = _new_mat("atrium_stone_wall")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    bk = nt.nodes.new("ShaderNodeTexBrick")
    bk.offset = 0.5
    bk.inputs["Scale"].default_value = 0.85
    bk.inputs["Mortar Size"].default_value = 0.008
    bk.inputs["Brick Width"].default_value = 1.6
    bk.inputs["Row Height"].default_value = 0.72
    bk.inputs["Color1"].default_value = (0.76, 0.71, 0.63, 1.0)
    bk.inputs["Color2"].default_value = (0.71, 0.66, 0.58, 1.0)
    bk.inputs["Mortar"].default_value = (0.42, 0.39, 0.35, 1.0)
    nt.links.new(tc.outputs["Object"], bk.inputs["Vector"])
    nt.links.new(bk.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.58
    bm_s = nt.nodes.new("ShaderNodeBump")
    bm_s.inputs["Strength"].default_value = 0.04
    nt.links.new(bk.outputs["Fac"], bm_s.inputs["Height"])
    nt.links.new(bm_s.outputs["Normal"], bsdf.inputs["Normal"])
    lib["stone"] = m

    # 4. Ultra-clear pure dielectric low-iron tempered balustrade & door glass (ZERO diffuse lobe -> ZERO firefly noise!)
    m, nt, bsdf, out = _new_mat("atrium_glass_rail")
    nt.nodes.remove(bsdf)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.91, 0.96, 0.96, 1.0)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Color"].default_value = (0.96, 0.99, 1.0, 1.0)
    gl.inputs["Roughness"].default_value = 0.02
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.22
    geo_g = nt.nodes.new("ShaderNodeNewGeometry")
    inv_bf = nt.nodes.new("ShaderNodeMath"); inv_bf.operation = "SUBTRACT"; inv_bf.inputs[0].default_value = 1.0
    nt.links.new(geo_g.outputs["Backfacing"], inv_bf.inputs[1])
    fac = nt.nodes.new("ShaderNodeMath"); fac.operation = "MULTIPLY_ADD"
    fac.inputs[1].default_value = 0.42; fac.inputs[2].default_value = 0.04
    nt.links.new(lw.outputs["Fresnel"], fac.inputs[0])
    fac_m = nt.nodes.new("ShaderNodeMath"); fac_m.operation = "MULTIPLY"
    nt.links.new(inv_bf.outputs["Value"], fac_m.inputs[0])
    nt.links.new(fac.outputs["Value"], fac_m.inputs[1])
    mx1 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac_m.outputs["Value"], mx1.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx1.inputs[1])
    nt.links.new(gl.outputs["BSDF"], mx1.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr_s = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_s.inputs["Color"].default_value = (0.98, 0.99, 1.0, 1.0)
    mx2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mx2.inputs["Fac"])
    nt.links.new(mx1.outputs["Shader"], mx2.inputs[1])
    nt.links.new(tr_s.outputs["BSDF"], mx2.inputs[2])
    nt.links.new(mx2.outputs["Shader"], out.inputs["Surface"])
    lib["glass"] = m

    # 5. Recessed LED trough, desk lamp shade, brushed brass, chair fabric, dark bronze, mat
    for key, mname, col, rgh, met, em_col, em_str in (
        ("led", "atrium_led_panel", (1.0, 0.94, 0.82), 0.3, 0.0, (1.0, 0.88, 0.66), 2.1),
        ("lamp_glow", "atrium_lamp_shade", (1.0, 0.92, 0.72), 0.25, 0.0, (1.0, 0.84, 0.52), 2.4),
        ("brass", "atrium_brass", (0.85, 0.65, 0.28), 0.36, 0.92, (0, 0, 0), 0.0),
        ("fabric", "atrium_seat_fabric", (0.31, 0.29, 0.27), 0.88, 0.0, (0, 0, 0), 0.0),
        ("entry_mat", "atrium_entry_mat", (0.10, 0.10, 0.11), 0.94, 0.0, (0, 0, 0), 0.0),
        ("plenum", "atrium_ceiling_plenum", (0.13, 0.13, 0.14), 0.85, 0.0, (0, 0, 0), 0.0),
    ):
        m, _, bsdf, _ = _new_mat(mname)
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Roughness"].default_value = rgh
        bsdf.inputs["Metallic"].default_value = met
        if em_str > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*em_col, 1.0)
            bsdf.inputs["Emission Strength"].default_value = em_str
        lib[key] = m

    lib["marble_top"] = mats.get("white_marble", lib["stone"])
    lib["bronze"] = mats.get("bronze_metal", lib["brass"])
    lib["dark_metal"] = mats.get("dark_metal", lib["plenum"])
    lib["gold"] = mats.get("gold_metal", lib["brass"])
    lib["cream"] = mats.get("stucco_cream", lib["stone"])

    # 6. Eight varied hardcover book spine materials
    palette = (
        ("book_navy", (0.08, 0.14, 0.26)),
        ("book_crimson", (0.39, 0.08, 0.09)),
        ("book_forest", (0.09, 0.21, 0.14)),
        ("book_ochre", (0.58, 0.37, 0.11)),
        ("book_cream", (0.72, 0.67, 0.56)),
        ("book_terracotta", (0.48, 0.19, 0.11)),
        ("book_slate", (0.18, 0.27, 0.35)),
        ("book_charcoal", (0.12, 0.13, 0.15)),
    )
    lib["books"] = []
    for bname, col in palette:
        m, _, bsdf, _ = _new_mat(f"atrium_{bname}")
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.76
        lib["books"].append(m)
    return lib


def _add_calligraphy(name, text, cx, cy, ang, lx, ly, z, size, mat, col, extrude=0.045):
    wx, wy = _l2w(cx, cy, ang, lx, ly)
    curve = bpy.data.curves.new(name=f"{name}_Curve", type="FONT")
    curve.body = text
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = 0.008
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    try:
        curve.font = bpy.data.fonts.load(FONT_SERIF, check_existing=True)
    except Exception:
        pass
    obj = bpy.data.objects.new(name, curve)
    obj.location = (wx, wy, z)
    obj.rotation_euler = (math.pi * 0.5, 0.0, ang)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _add_shell_and_ceiling(bm, cx, cy, ang):
    # Mat indices: 0=floor, 1=stone, 2=oak, 3=plenum, 4=led, 5=bronze, 6=dark_metal, 7=entry_mat, 8=brass, 9=glass
    # Solid 1F floor slab covering Campus_Lawn cleanly (z=0.05..1.155)
    _lbox(bm, cx, cy, ang, 0.0, 10.35, 0.05, FLOOR_Z, 27.2, 22.30, 0)
    # Recessed entrance walk-off mat + brass inlay strips
    _lbox(bm, cx, cy, ang, 0.0, 0.55, FLOOR_Z - 0.002, FLOOR_Z + 0.008, 4.2, 2.1, 7)
    _lbox(bm, cx, cy, ang, 0.0, -0.80, FLOOR_Z - 0.002, FLOOR_Z + 0.008, 21.4, 0.08, 8)
    for ix in (-7.2, -2.6, 2.6, 7.2):
        _lbox(bm, cx, cy, ang, ix, 10.6, FLOOR_Z - 0.001, FLOOR_Z + 0.004, 0.03, 20.6, 8)
    for iy in (3.6, 9.6, 15.6):
        _lbox(bm, cx, cy, ang, 0.0, iy, FLOOR_Z - 0.001, FLOOR_Z + 0.004, 26.8, 0.03, 8)

    # Open frameless glass double doors hinged at lx=±1.70, ly=-0.82, swung inward 72 deg
    door_w, door_h = 1.66, 2.34
    for side in (-1.0, 1.0):
        hx, hy = side * 1.70, -0.82
        tip_ang = math.radians(72.0) if side < 0 else math.pi - math.radians(72.0)
        mx = hx + 0.5 * door_w * math.cos(tip_ang)
        my = hy + 0.5 * door_w * math.sin(tip_ang)
        wx, wy = _l2w(cx, cy, ang, mx, my)
        add_box(bm, wx, wy, FLOOR_Z + 0.5 * door_h, door_w, 0.03, door_h, mat_idx=9, rot_z=ang + tip_ang)
        # Bronze pull handle near free edge
        px = hx + (door_w - 0.16) * math.cos(tip_ang)
        py = hy + (door_w - 0.16) * math.sin(tip_ang)
        pwx, pwy = _l2w(cx, cy, ang, px, py)
        add_box(bm, pwx, pwy, FLOOR_Z + 1.15, 0.035, 0.14, 1.05, mat_idx=5, rot_z=ang + tip_ang)

    # Exterior-blocking perimeter walls (stone base + oak slats) & thick curtain-wall cheek reveals
    _lbox(bm, cx, cy, ang, -13.75, 10.35, 0.05, CEIL_PLENUM_Z + 0.25, 0.30, 22.30, 1)  # West
    _lbox(bm, cx, cy, ang, 13.75, 10.35, 0.05, CEIL_PLENUM_Z + 0.25, 0.30, 22.30, 1)   # East
    _lbox(bm, cx, cy, ang, 0.0, 21.65, 0.05, CEIL_PLENUM_Z + 0.25, 27.80, 0.30, 1)     # North
    for side in (-1.0, 1.0):
        # Thick south cheek reveal flanking the 21.4m glass facade
        _lbox(bm, cx, cy, ang, side * 12.18, 0.70, FLOOR_Z, CEIL_PLENUM_Z, 2.96, 2.75, 1)
        _lbox(bm, cx, cy, ang, side * 10.68, 0.65, FLOOR_Z, CEIL_BAFFLE_Z, 0.12, 2.92, 1)
        # South flank acoustic slats
        for sy_o in (2.12,):
            sx0 = side * 11.15
            for k in range(6):
                _lbox(bm, cx, cy, ang, sx0 + side * k * 0.36, sy_o, FLOOR_Z, CEIL_BAFFLE_Z, 0.08, 0.10, 2)

    # Monumental north feature wall framing 至美书苑 (center lx in [-4.4, 4.4])
    _lbox(bm, cx, cy, ang, 0.0, 21.38, FLOOR_Z, CEIL_PLENUM_Z, 9.2, 0.24, 1)
    _lbox(bm, cx, cy, ang, 0.0, 21.22, MEZZ_TOP_Z + 0.05, CEIL_BAFFLE_Z - 0.05, 8.2, 0.10, 1)
    for lx_s in (-4.4, 4.4):
        _lbox(bm, cx, cy, ang, lx_s, 21.24, FLOOR_Z, CEIL_PLENUM_Z, 0.10, 0.20, 5)
    # Vertical oak acoustic slat bays behind wall flanks (east/west walls & north upper centerpiece)
    for side in (-1.0, 1.0):
        y = 2.6
        while y <= 20.6:
            _lbox(bm, cx, cy, ang, side * 13.53, y, FLOOR_Z, CEIL_PLENUM_Z, 0.07, 0.10, 2)
            y += 0.34
    x = -3.8
    while x <= 3.801:
        _lbox(bm, cx, cy, ang, x, 21.24, MEZZ_TOP_Z + 0.17, MEZZ_TOP_Z + 1.30, 0.06, 0.07, 2)
        x += 0.24

    # Dark ceiling plenum & opaque top cap blocking unmodelled sky leaks
    _lbox(bm, cx, cy, ang, 0.0, 10.35, CEIL_PLENUM_Z, CEIL_PLENUM_Z + 0.30, 27.80, 22.80, 3)
    # Warm oak vertical acoustic ceiling baffles running N-S (iconic perspective rhythm from outside!)
    bx = -13.0
    while bx <= 13.001:
        _lbox(bm, cx, cy, ang, bx, 10.35, CEIL_BAFFLE_Z, CEIL_PLENUM_Z, 0.065, 21.9, 2)
        bx += 0.56
    # Recessed linear warm-white 3200K LED light troughs between baffles
    for lx_t in (-10.2, -5.8, -2.0, 2.0, 5.8, 10.2):
        _lbox(bm, cx, cy, ang, lx_t, 10.35, CEIL_BAFFLE_Z + 0.05, CEIL_BAFFLE_Z + 0.11, 0.18, 19.6, 4)
        _lbox(bm, cx, cy, ang, lx_t - 0.11, 10.35, CEIL_BAFFLE_Z + 0.04, CEIL_BAFFLE_Z + 0.14, 0.04, 19.6, 6)
        _lbox(bm, cx, cy, ang, lx_t + 0.11, 10.35, CEIL_BAFFLE_Z + 0.04, CEIL_BAFFLE_Z + 0.14, 0.04, 19.6, 6)


def _add_mezzanine_and_stairs(bm, cx, cy, ang):
    # Mat indices: 0=floor, 1=stone, 2=oak, 3=plenum, 4=led, 5=bronze, 6=dark_metal, 7=entry_mat, 8=brass, 9=glass
    # U-shaped cantilevered 2F mezzanine reading gallery (z=4.35..4.65)
    _lbox(bm, cx, cy, ang, -10.70, 10.50, MEZZ_SOFFIT_Z, MEZZ_TOP_Z, 5.80, 22.0, 1)  # West wing
    _lbox(bm, cx, cy, ang, 10.70, 10.50, MEZZ_SOFFIT_Z, MEZZ_TOP_Z, 5.80, 22.0, 1)   # East wing
    _lbox(bm, cx, cy, ang, 0.0, 18.55, MEZZ_SOFFIT_Z, MEZZ_TOP_Z, 15.60, 5.90, 1)    # North bridge
    # Oak floor topping / soffit slats + warm recessed cove LED edge under rim
    for side in (-1.0, 1.0):
        _lbox(bm, cx, cy, ang, side * 10.70, 10.50, MEZZ_SOFFIT_Z - 0.03, MEZZ_SOFFIT_Z, 5.55, 21.4, 2)
        _lbox(bm, cx, cy, ang, side * 7.90, 7.60, MEZZ_SOFFIT_Z - 0.02, MEZZ_SOFFIT_Z + 0.03, 0.12, 16.0, 4)
        # Mezzanine inner rim columns (aligned beneath edge)
        for cy_c in (3.8, 9.4, 15.0):
            _lbox(bm, cx, cy, ang, side * 8.15, cy_c, FLOOR_Z, MEZZ_SOFFIT_Z, 0.56, 0.56, 1)
            _lbox(bm, cx, cy, ang, side * 8.15, cy_c, FLOOR_Z, FLOOR_Z + 0.12, 0.62, 0.62, 5)
    _lbox(bm, cx, cy, ang, 0.0, 18.55, MEZZ_SOFFIT_Z - 0.03, MEZZ_SOFFIT_Z, 15.60, 5.60, 2)
    _lbox(bm, cx, cy, ang, 0.0, 15.72, MEZZ_SOFFIT_Z - 0.02, MEZZ_SOFFIT_Z + 0.03, 15.60, 0.12, 4)

    # Frameless tempered glass railings around U-shaped mezzanine void (gap at central staircase lx in [-2.3, 2.3])
    rail_h = 1.08
    rail_segs = (
        (-7.84, 7.60, 0.04, 16.08),   # West edge
        (7.84, 7.60, 0.04, 16.08),    # East edge
        (-5.07, 15.64, 5.54, 0.04),   # North-west edge
        (5.07, 15.64, 5.54, 0.04),    # North-east edge
    )
    for rx, ry, sx, sy in rail_segs:
        _lbox(bm, cx, cy, ang, rx, ry, MEZZ_TOP_Z, MEZZ_TOP_Z + 0.08, sx + 0.05, sy + 0.05, 5)
        _lbox(bm, cx, cy, ang, rx, ry, MEZZ_TOP_Z + 0.08, MEZZ_TOP_Z + rail_h, sx, sy, 9)
        _lbox(bm, cx, cy, ang, rx, ry, MEZZ_TOP_Z + rail_h, MEZZ_TOP_Z + rail_h + 0.06, sx + 0.06, sy + 0.06, 2)

    def _add_sloped_prism(lx, y0, z0, y1, z1, width_x, height_z, mat_idx):
        hw = 0.5 * width_x
        pts_l = (
            (lx - hw, y0, z0), (lx + hw, y0, z0), (lx + hw, y1, z1), (lx - hw, y1, z1),
            (lx - hw, y0, z0 + height_z), (lx + hw, y0, z0 + height_z),
            (lx + hw, y1, z1 + height_z), (lx - hw, y1, z1 + height_z),
        )
        vs = []
        for px_l, py_l, pz_l in pts_l:
            wx_p, wy_p = _l2w(cx, cy, ang, px_l, py_l)
            vs.append(bm.verts.new((wx_p, wy_p, pz_l)))
        for idx_q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            try:
                f = bm.faces.new([vs[k] for k in idx_q])
                f.material_index = mat_idx
            except ValueError:
                pass

    # Grand Ceremonial Central Staircase (4.6m wide, 22 risers + 1.6m mid-landing, ly=7.20 -> 15.62)
    stair_w = 4.60
    n_half = 11
    tread_d = 0.31
    rise = (MEZZ_TOP_Z - FLOOR_Z) / (2 * n_half)
    y_cur = 7.20
    z_cur = FLOOR_Z
    for flight in range(2):
        y_f0, z_f0 = y_cur, z_cur
        for i in range(n_half):
            w_eff = stair_w + (0.70 if (flight == 0 and i == 0) else (0.35 if (flight == 0 and i == 1) else 0.0))
            z_next = z_cur + rise
            # Stone riser + solid oak tread with bullnose overhang + recessed warm step-nose LED
            _lbox(bm, cx, cy, ang, 0.0, y_cur + 0.5 * tread_d, max(FLOOR_Z, z_cur - 0.14), z_next - 0.045, w_eff, tread_d, 1)
            _lbox(bm, cx, cy, ang, 0.0, y_cur + 0.5 * tread_d - 0.02, z_next - 0.045, z_next, w_eff + 0.04, tread_d + 0.05, 2)
            if i % 2 == 0:
                _lbox(bm, cx, cy, ang, 0.0, y_cur - 0.01, z_next - 0.075, z_next - 0.048, w_eff - 0.40, 0.02, 4)
            # Clean vertical bronze balustrade posts every 3 steps (no stepped floating wood caps!)
            if i % 3 == 0:
                for side in (-1.0, 1.0):
                    _lbox(bm, cx, cy, ang, side * (0.5 * stair_w - 0.04), y_cur + 0.05, z_next - 0.02, z_next + 0.99, 0.048, 0.048, 5)
            y_cur += tread_d
            z_cur = z_next
        y_f1, z_f1 = y_cur, z_cur
        # Continuous smooth sloped dark-bronze side stringers, continuous sloped glass balustrades & continuous oak handrails!
        for side in (-1.0, 1.0):
            _add_sloped_prism(side * (0.5 * stair_w + 0.04), y_f0, z_f0 - 0.24, y_f1, z_f1 - 0.24, 0.11, 0.34, 5)
            _add_sloped_prism(side * (0.5 * stair_w - 0.04), y_f0, z_f0 + 0.04, y_f1, z_f1 + 0.04, 0.032, 0.95, 9)
            _add_sloped_prism(side * (0.5 * stair_w - 0.04), y_f0, z_f0 + 0.98, y_f1, z_f1 + 0.98, 0.082, 0.062, 2)
            _lbox(bm, cx, cy, ang, side * (0.5 * stair_w - 0.04), y_f1 - 0.03, z_f1 - 0.02, z_f1 + 1.04, 0.056, 0.056, 5)
            if flight == 0:
                # Grounded base foot closing bottom stringer cleanly flush onto 1F marble floor!
                _lbox(bm, cx, cy, ang, side * (0.5 * stair_w + 0.04), y_f0 + 0.16, FLOOR_Z, FLOOR_Z + 0.18, 0.12, 0.36, 5)
            else:
                # Dedicated top 2F landing corner newel post joining stair handrail cleanly into 2F mezzanine guardrail!
                _lbox(bm, cx, cy, ang, side * (0.5 * stair_w - 0.04), 15.64, MEZZ_TOP_Z, MEZZ_TOP_Z + 1.14, 0.065, 0.065, 5)
        if flight == 0:
            # Spacious 1.60m mid-landing with under-soffit support piers
            _lbox(bm, cx, cy, ang, 0.0, y_cur + 0.80, z_cur - 0.26, z_cur, stair_w + 0.12, 1.60, 2)
            for side in (-1.0, 1.0):
                _lbox(bm, cx, cy, ang, side * 1.95, y_cur + 0.80, FLOOR_Z, z_cur - 0.26, 0.36, 0.36, 1)
                _lbox(bm, cx, cy, ang, side * (0.5 * stair_w + 0.04), y_cur + 0.80, z_cur - 0.24, z_cur + 0.10, 0.11, 1.62, 5)
                _lbox(bm, cx, cy, ang, side * (0.5 * stair_w - 0.04), y_cur + 0.80, z_cur + 0.04, z_cur + 0.99, 0.032, 1.62, 9)
                _lbox(bm, cx, cy, ang, side * (0.5 * stair_w - 0.04), y_cur + 0.80, z_cur + 0.98, z_cur + 1.042, 0.082, 1.64, 2)
            y_cur += 1.60


def _add_bookshelf_bay(bm_s, bm_b, cx, cy, ang, lx, ly, z0, height, width, depth, facing_axis, rng):
    """Build one tall oak bookcase bay & fill tiers with varied multi-color 3D book blocks.
    facing_axis: ('+x', '-x', '-y') pointing toward atrium interior."""
    tiers = 6
    tier_h = (height - 0.18) / tiers
    is_x = facing_axis in ("+x", "-x")
    sign = 1.0 if facing_axis in ("+x", "+y") else -1.0
    sx = depth if is_x else width
    sy = width if is_x else depth
    # Backboard, side uprights, plinth, top cap
    _lbox(bm_s, cx, cy, ang, lx - (sign * (depth * 0.5 - 0.02) if is_x else 0.0),
          ly - (0.0 if is_x else sign * (depth * 0.5 - 0.02)),
          z0, z0 + height, 0.04 if is_x else width, width if is_x else 0.04, 2)
    _lbox(bm_s, cx, cy, ang, lx, ly, z0, z0 + 0.12, sx, sy, 2)
    _lbox(bm_s, cx, cy, ang, lx, ly, z0 + height - 0.06, z0 + height, sx + 0.02, sy + 0.02, 2)
    for end in (-0.5, 0.5):
        ox = 0.0 if is_x else end * (width - 0.05)
        oy = end * (width - 0.05) if is_x else 0.0
        _lbox(bm_s, cx, cy, ang, lx + ox, ly + oy, z0, z0 + height, depth if is_x else 0.05, 0.05 if is_x else depth, 2)
    for t in range(tiers):
        sz_b = z0 + 0.12 + t * tier_h
        _lbox(bm_s, cx, cy, ang, lx, ly, sz_b, sz_b + 0.032, sx, sy, 2)
        # Populate tier with varied multi-color book blocks (clusters of 1-3 spines for crisp density)
        pos = -0.5 * width + 0.08
        limit = 0.5 * width - 0.08
        while pos < limit - 0.05:
            if rng.random() < 0.12:
                pos += rng.uniform(0.08, 0.22)
                continue
            bw = min(rng.uniform(0.045, 0.14), limit - pos)
            bh = rng.uniform(0.20, min(0.32, tier_h - 0.06))
            bd = rng.uniform(0.19, depth * 0.72)
            jitter_d = sign * rng.uniform(0.0, 0.05)
            mat_i = rng.randrange(8)
            mid_p = pos + 0.5 * bw
            if is_x:
                _lbox(bm_b, cx, cy, ang, lx + jitter_d, ly + mid_p, sz_b + 0.032, sz_b + 0.032 + bh, bd, bw - 0.004, mat_i)
            else:
                _lbox(bm_b, cx, cy, ang, lx + mid_p, ly + jitter_d, sz_b + 0.032, sz_b + 0.032 + bh, bw - 0.004, bd, mat_i)
            pos += bw + 0.003


def _add_desk_and_tables(bm, cx, cy, ang, rng):
    # Mat indices: 0=floor, 1=stone, 2=oak, 3=plenum, 4=led, 5=bronze, 6=dark_metal, 7=entry_mat,
    #              8=brass, 9=glass, 10=marble_top, 11=lamp_glow, 12=fabric
    # 1. Central Library Information / Circulation Desk at (0.0, 4.15)
    dx, dy = 0.0, 4.15
    _lbox(bm, cx, cy, ang, dx, dy, FLOOR_Z + 0.07, FLOOR_Z + 0.84, 4.10, 1.05, 2)
    _lbox(bm, cx, cy, ang, dx, dy, FLOOR_Z, FLOOR_Z + 0.07, 3.86, 0.84, 4)  # warm LED toe-kick
    _lbox(bm, cx, cy, ang, dx, dy, FLOOR_Z + 0.84, FLOOR_Z + 0.90, 4.26, 1.22, 10)  # honed marble counter
    for fx_s in range(-10, 11):
        _lbox(bm, cx, cy, ang, dx + fx_s * 0.19, dy - 0.54, FLOOR_Z + 0.08, FLOOR_Z + 0.84, 0.05, 0.04, 2)
    # Dual sleek library monitors
    for mx_d in (-1.05, 1.05):
        _lbox(bm, cx, cy, ang, dx + mx_d, dy - 0.10, FLOOR_Z + 0.90, FLOOR_Z + 0.98, 0.16, 0.12, 6)
        _lbox(bm, cx, cy, ang, dx + mx_d, dy - 0.10, FLOOR_Z + 0.98, FLOOR_Z + 1.24, 0.44, 0.03, 6)

    # 2. Six Long Warm-Oak Reading Tables (3.6m x 1.2m), 36 Chairs & 12 Glowing Brass Study Lamps
    tables = (
        (-5.2, 5.4, FLOOR_Z),
        (-5.2, 10.8, FLOOR_Z),
        (5.2, 5.4, FLOOR_Z),
        (5.2, 10.8, FLOOR_Z),
        (-10.4, 8.8, MEZZ_TOP_Z),
        (10.4, 8.8, MEZZ_TOP_Z),
    )
    for tx, ty, tz in tables:
        top_z = tz + 0.75
        # Solid thick oak tabletop + recessed central brass cable spine
        _lbox(bm, cx, cy, ang, tx, ty, top_z - 0.055, top_z, 1.20, 3.60, 2)
        _lbox(bm, cx, cy, ang, tx, ty, top_z - 0.002, top_z + 0.008, 0.14, 3.05, 8)
        # Architectural trestle legs with bronze foot ferrules & stretcher bar
        for end in (-1.35, 1.35):
            for lx_l in (-0.42, 0.42):
                _lbox(bm, cx, cy, ang, tx + lx_l, ty + end, tz + 0.06, top_z - 0.055, 0.075, 0.075, 2)
                _lbox(bm, cx, cy, ang, tx + lx_l, ty + end, tz, tz + 0.06, 0.085, 0.085, 5)
            _lbox(bm, cx, cy, ang, tx, ty + end, tz + 0.24, tz + 0.30, 0.90, 0.06, 5)
        _lbox(bm, cx, cy, ang, tx, ty, tz + 0.24, tz + 0.30, 0.07, 2.72, 2)

        # Two sleek chamfered brushed-brass architectural library banker lamps (slim profile, recessed warm diffuser!)
        for ly_o in (-0.95, 0.95):
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z, top_z + 0.020, 0.16, 0.14, 8)
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z + 0.020, top_z + 0.032, 0.13, 0.11, 5)
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z + 0.032, top_z + 0.36, 0.022, 0.022, 8)
            # Sleek tapered 2-tier brass hood + slim recessed warm diffuser lip (eliminates chunky cardboard brick look!)
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z + 0.355, top_z + 0.398, 0.32, 0.16, 8)
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z + 0.398, top_z + 0.418, 0.27, 0.12, 8)
            _lbox(bm, cx, cy, ang, tx, ty + ly_o, top_z + 0.340, top_z + 0.356, 0.28, 0.13, 11)

        # Six matching wooden library chairs with upholstered seat pads & subtle natural jitter
        for side in (-1.0, 1.0):
            for cy_o in (-1.10, 0.0, 1.10):
                jx = rng.uniform(-0.04, 0.05)
                jy = rng.uniform(-0.05, 0.05)
                yaw_j = rng.uniform(-0.10, 0.10)
                chx, chy = tx + side * (0.86 + jx), ty + cy_o + jy
                cwx, cwy = _l2w(cx, cy, ang, chx, chy)
                c_ang = ang + yaw_j
                # Seat + fabric cushion
                add_box(bm, cwx, cwy, tz + 0.45, 0.46, 0.44, 0.04, mat_idx=2, rot_z=c_ang)
                add_box(bm, cwx, cwy, tz + 0.48, 0.42, 0.40, 0.035, mat_idx=12, rot_z=c_ang)
                # Four legs
                for lx_c in (-0.19, 0.19):
                    for ly_c in (-0.18, 0.18):
                        lox = lx_c * math.cos(yaw_j) - ly_c * math.sin(yaw_j)
                        loy = lx_c * math.sin(yaw_j) + ly_c * math.cos(yaw_j)
                        lwx, lwy = _l2w(cx, cy, ang, chx + lox, chy + loy)
                        add_box(bm, lwx, lwy, tz + 0.225, 0.04, 0.04, 0.45, mat_idx=2, rot_z=c_ang)
                # Backrest facing table
                bx_o = side * 0.20
                bwx, bwy = _l2w(cx, cy, ang, chx + bx_o * math.cos(yaw_j), chy + bx_o * math.sin(yaw_j))
                add_box(bm, bwx, bwy, tz + 0.67, 0.035, 0.44, 0.34, mat_idx=2, rot_z=c_ang)

        # Natural study books & stacked volumes on table surface
        if rng.random() < 0.95:
            _lbox(bm, cx, cy, ang, tx + rng.uniform(-0.36, -0.18), ty + rng.uniform(-0.55, 0.45), top_z, top_z + 0.022, 0.26, 0.34, 1)
            _lbox(bm, cx, cy, ang, tx + rng.uniform(0.18, 0.36), ty + rng.uniform(-0.35, 0.55), top_z, top_z + 0.026, 0.22, 0.28, 5)
            _lbox(bm, cx, cy, ang, tx + rng.uniform(0.19, 0.35), ty + rng.uniform(-0.34, 0.54), top_z + 0.026, top_z + 0.048, 0.19, 0.25, 12)


def _add_atrium_lights(cx, cy, ang, col):
    def _mk_area(name, lx, ly, z, sx, sy, energy, color, rot_x=0.0):
        ld = bpy.data.lights.new(name=name, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        wx, wy = _l2w(cx, cy, ang, lx, ly)
        lo.location = (wx, wy, z)
        lo.rotation_euler = (rot_x, 0.0, ang)
        lo.visible_glossy = False  # keeps honed marble floor & glass rails 100% sparkle-free!
        col.objects.link(lo)

    warm_ceil = (1.0, 0.88, 0.66)
    for idx, (lx, ly, sx, sy, eng) in enumerate((
        (-4.8, 5.8, 1.4, 7.2, 340.0),
        (4.8, 5.8, 1.4, 7.2, 340.0),
        (-4.8, 14.0, 1.4, 7.2, 320.0),
        (4.8, 14.0, 1.4, 7.2, 320.0),
    )):
        _mk_area(f"Atrium_CeilArea_{idx}", lx, ly, CEIL_BAFFLE_Z - 0.08, sx, sy, eng, warm_ceil)

    # Mezzanine under-soffit warm book-shelf washes
    for idx, lx in enumerate((-10.8, 10.8)):
        _mk_area(f"Atrium_MezzWash_{idx}", lx, 9.6, MEZZ_SOFFIT_Z - 0.09, 1.8, 11.5, 190.0, (1.0, 0.85, 0.60))

    # North feature wall grazing wash toned down so white limestone wall NEVER clips #FFFFFF!
    for idx, lx in enumerate((-2.4, 2.4)):
        _mk_area(f"Atrium_WallWash_{idx}", lx, 19.6, CEIL_BAFFLE_Z - 0.25, 2.4, 0.8, 92.0, (1.0, 0.90, 0.74), rot_x=0.45)

    # Wide soft cool-daylight (6200K) south glass curtain-wall sky bounce fill so atrium breathes with natural daytime light!
    _mk_area("Atrium_SouthDaylightFill", 0.0, 0.65, MEZZ_TOP_Z, 16.5, 5.4, 520.0, (0.86, 0.93, 1.0), rot_x=-1.45)

    # Subtle golden pools above the 6 reading tables
    for idx, (tx, ty, tz) in enumerate((
        (-5.2, 5.4, FLOOR_Z + 1.16), (-5.2, 10.8, FLOOR_Z + 1.16),
        (5.2, 5.4, FLOOR_Z + 1.16), (5.2, 10.8, FLOOR_Z + 1.16),
        (-10.4, 8.8, MEZZ_TOP_Z + 1.16), (10.4, 8.8, MEZZ_TOP_Z + 1.16),
    )):
        ld = bpy.data.lights.new(name=f"Atrium_TablePool_{idx}", type="POINT")
        ld.energy = 38.0
        ld.shadow_soft_size = 0.25
        ld.color = (1.0, 0.80, 0.48)
        lo = bpy.data.objects.new(f"Atrium_TablePool_{idx}", ld)
        wx, wy = _l2w(cx, cy, ang, tx, ty)
        lo.location = (wx, wy, tz)
        lo.visible_glossy = False
        col.objects.link(lo)


def _create_atrium_camera(cx, cy, ang, col):
    name = "Cam_17_ZhimeiAtrium"
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    cd = bpy.data.cameras.new(name)
    cd.lens = 20.0
    cd.clip_start = 0.12
    cd.clip_end = 4000.0
    cd.dof.use_dof = True
    loc_w = Vector((*_l2w(cx, cy, ang, -6.4, 1.95), FLOOR_Z + 1.80))
    tgt_w = Vector((*_l2w(cx, cy, ang, 2.2, 12.8), FLOOR_Z + 2.85))
    cd.dof.focus_distance = (tgt_w - loc_w).length
    cd.dof.aperture_fstop = 5.6
    co = bpy.data.objects.new(name, cd)
    co.location = loc_w
    co.rotation_euler = (tgt_w - loc_w).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def build_zhimei_atrium(osm_data, mats):
    """Build 至美楼 (789741119) Double-Height Grand Atrium & Library Reading Hall."""
    cx, cy, ang, _width, _depth = _locate_zhimei(osm_data)
    carved = _carve_south_entry(cx, cy, ang)

    col = get_collection("Zhimei_Grand_Atrium")
    for obj in list(col.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    lib = _build_atrium_materials(mats)
    bm_arch = bmesh.new()
    bm_books = bmesh.new()
    rng = random.Random(ZHIMEI_ID)

    _add_shell_and_ceiling(bm_arch, cx, cy, ang)
    _add_mezzanine_and_stairs(bm_arch, cx, cy, ang)

    # 36 Floor-to-Ceiling Warm-Oak Library Bookcase Bays + varied 3D book blocks
    for side, face_ax in ((-1.0, "+x"), (1.0, "-x")):
        # 1F West/East (6 bays each)
        for i in range(6):
            _add_bookshelf_bay(bm_arch, bm_books, cx, cy, ang, side * 13.08, 3.35 + i * 2.15, FLOOR_Z, 3.12, 1.98, 0.56, face_ax, rng)
        # 2F West/East (8 bays each)
        for i in range(8):
            _add_bookshelf_bay(bm_arch, bm_books, cx, cy, ang, side * 13.08, 3.35 + i * 2.22, MEZZ_TOP_Z, 3.22, 2.04, 0.56, face_ax, rng)
    # 1F & 2F North alcove walls flanking 至美书苑 centerpiece (4 + 4 bays)
    for nx in (-10.4, -8.2, -6.0, 6.0, 8.2, 10.4):
        _add_bookshelf_bay(bm_arch, bm_books, cx, cy, ang, nx, 21.05, FLOOR_Z, 3.12, 2.02, 0.56, "-y", rng)
        _add_bookshelf_bay(bm_arch, bm_books, cx, cy, ang, nx, 21.05, MEZZ_TOP_Z, 3.22, 2.02, 0.56, "-y", rng)

    _add_desk_and_tables(bm_arch, cx, cy, ang, rng)

    arch_mats = [
        lib["floor"], lib["stone"], lib["oak"], lib["plenum"], lib["led"],
        lib["bronze"], lib["dark_metal"], lib["entry_mat"], lib["brass"],
        lib["glass"], lib["marble_top"], lib["lamp_glow"], lib["fabric"],
    ]
    finish_bmesh_object(bm_arch, "Zhimei_Atrium_Arch", arch_mats, col, recalc_normals=False)
    finish_bmesh_object(bm_books, "Zhimei_Atrium_Books", lib["books"], col, recalc_normals=False)

    _add_calligraphy("Zhimei_Atrium_Plaque", "至美书苑", cx, cy, ang, 0.0, 21.14, MEZZ_TOP_Z + 2.80, 1.40, lib["gold"], col, extrude=0.056)
    _add_atrium_lights(cx, cy, ang, col)
    _create_atrium_camera(cx, cy, ang, col)

    tp_x, tp_y = _l2w(cx, cy, ang, 0.0, 5.40)
    print(
        f"[Atrium] 至美楼 ({cx:.2f}, {cy:.2f}, ang={math.degrees(ang):.2f}°) | "
        f"carved={carved} | objs={len(col.objects)}",
        flush=True,
    )
    return {
        "collection": "Zhimei_Grand_Atrium",
        "teleport": {
            "name": "至美楼中庭图书馆",
            "pos": [round(tp_x, 3), round(tp_y, 3), round(FLOOR_Z + 1.68, 3)],
            "yaw": round(ang + math.pi * 0.5, 4),
        },
    }
