"""Bespoke Landmark Architecture & Walkable Dining Hall Interiors for
`百味轩（一食堂）` (OSM 823115634) & `思味轩（二食堂）` (OSM 823115635).

Features:
- Exact OSM footprints including 百味轩's iconic SW curved glass rotunda dining bay
- 3-story modern Xiangyang No. 4 canteen facades: dry-hung cream stone piers,
  aged terracotta accents, floor-to-ceiling shadow-transparent dining curtain walls,
  cantilevered steel-and-glass entrance rain canopies, broad granite steps, and
  3D beveled crimson/gold signage (`百味轩 · 第一食堂` & `思味轩 · 第二食堂`)
- Full walkable 1F dining halls inside BOTH canteens: light-grey tiled floor,
  wood-baffle acoustic ceiling with warm 3500K linear LED bars, stainless serving
  counter line (`打饭窗口`) with glass sneeze guards, chafing pans & illuminated
  menu lightbox (`襄阳牛肉面 · 自选营养快餐 · 瓦罐煨汤 · 特色小炒盖饭 · 风味面点早点`),
  36+ school dining tables with fixed molded stools, handwashing station & tray return
- Rooftop kitchen exhaust hoods, HVAC chillers, solar water-heater banks & blue roof
"""
import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix

import geom

ROOT = Path(__file__).resolve().parent.parent
BAKED_DIR = ROOT / "assets" / "pbr_baked"
SIGNS_DIR = ROOT / "assets" / "signs"


def _make_mat(name, col, rough=0.45, metal=0.0, coat=0.0, emit_col=None, emit_str=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
    if emit_col and emit_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
    m.use_backface_culling = False
    return m


def _make_canteen_tile_mat():
    name = "canteen_floor_tile"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.35, 0.35, 0.35)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    diff_p = BAKED_DIR / "canteen_tile_diff.jpg"
    if diff_p.exists():
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(diff_p), check_existing=True)
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.72, 0.72, 0.70, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.25
    m.use_backface_culling = False
    return m


def _make_menu_lightbox_mat():
    name = "canteen_menu_lightbox"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.22
    p = SIGNS_DIR / "canteen_menu_strip.png"
    if p.exists():
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(p), check_existing=True)
        t.extension = "CLIP"
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(t.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 2.6
    else:
        bsdf.inputs["Base Color"].default_value = (0.68, 0.22, 0.16, 1.0)
        bsdf.inputs["Emission Color"].default_value = (0.95, 0.55, 0.30, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 2.0
    m.use_backface_culling = False
    return m


def _make_store_sign_mat():
    name = "campus_store_sign_lightbox"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.24
    p = SIGNS_DIR / "campus_store_sign.png"
    if p.exists():
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(p), check_existing=True)
        t.extension = "CLIP"
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(t.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.6
    else:
        bsdf.inputs["Base Color"].default_value = (0.09, 0.36, 0.24, 1.0)
        bsdf.inputs["Emission Color"].default_value = (0.14, 0.50, 0.32, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.4
    m.use_backface_culling = False
    return m


def _make_clear_canteen_glass():
    name = "canteen_clear_glass"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (0.95, 0.98, 1.0, 1.0)
    gloss = nt.nodes.new("ShaderNodeBsdfPrincipled")
    gloss.inputs["Base Color"].default_value = (0.80, 0.89, 0.94, 1.0)
    gloss.inputs["Roughness"].default_value = 0.05
    gloss.inputs["IOR"].default_value = 1.52
    gloss.inputs["Transmission Weight"].default_value = 0.90
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs["Fac"])
    nt.links.new(gloss.outputs["BSDF"], mix.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    m.use_backface_culling = False
    return m


def _l2w(ox, oy, ang, lx, ly):
    ca, sa = math.cos(ang), math.sin(ang)
    return ox + lx * ca - ly * sa, oy + lx * sa + ly * ca


def _lbox(bm, ox, oy, ang, lx, ly, cz, sx, sy, sz, mi, rz_off=0.0):
    wx, wy = _l2w(ox, oy, ang, lx, ly)
    geom.add_box(bm, wx, wy, cz, sx, sy, sz, mat_idx=mi, rot_z=ang + rz_off)


def _uv_quad_local(bm, uv_layer, ox, oy, ang, p0, p1, p2, p3, mi):
    pts_w = []
    for lx, ly, lz in (p0, p1, p2, p3):
        wx, wy = _l2w(ox, oy, ang, lx, ly)
        pts_w.append(bm.verts.new((wx, wy, lz)))
    try:
        f = bm.faces.new(pts_w)
        f.material_index = mi
        for lp, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            lp[uv_layer].uv = uv
    except ValueError:
        pass


def _build_single_canteen(
    name, sign_title, sub_title, pts_xy, cx, cy, ang,
    hall_w, hall_d, mats, cmats, col,
    side_doors=None, west_rotunda_interior=False, front_ent=None,
):
    """Build one complete 3-story landmark canteen with open walkable 1F dining hall."""
    pts = geom.ensure_ccw(pts_xy)
    floors = 3
    fl_h = 4.20
    total_h = floors * fl_h  # 12.60m
    floor_z = 0.48           # stepped granite plinth height

    # Material palette:
    # 0=stucco_cream, 1=terracotta_red, 2=granite_grey, 3=dark_metal, 4=canteen_glass,
    # 5=roof_blue_waterproof, 6=canteen_tile, 7=wood_slat, 8=steel_brushed,
    # 9=led_warm, 10=menu_lightbox, 11=stool_orange, 12=stool_blue, 13=table_oak,
    # 14=bronze_metal, 15=crimson_metal, 16=paver_plaza, 17=white_marble, 18=solar_pv
    mat_list = [
        mats["stucco_cream"],
        mats["terracotta_red"],
        mats["granite_grey"],
        mats["dark_metal"],
        cmats["glass"],
        mats.get("roof_blue_waterproof", mats["dark_roof"]),
        cmats["tile"],
        mats["wood_slat"],
        mats["steel_brushed"],
        cmats["led_warm"],
        cmats["menu"],
        cmats["stool_orange"],
        cmats["stool_blue"],
        cmats["table_oak"],
        mats["bronze_metal"],
        mats["crimson_metal"],
        mats["paver_plaza"],
        mats["white_marble"],
        cmats["solar_pv"],
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. Ground slab + 2F/3F/Roof structural slabs matching exact OSM polygon!
    for z_slab, thick, top_mi in (
        (0.0, floor_z, 6),       # 1F dining hall tiled floor
        (fl_h, 0.34, 0),         # 2F floor slab
        (2 * fl_h, 0.34, 0),     # 3F floor slab
        (total_h, 0.32, 0),      # Roof deck slab
    ):
        bvs = [bm.verts.new((x, y, z_slab)) for x, y in pts]
        tvs = [bm.verts.new((x, y, z_slab + thick)) for x, y in pts]
        try:
            f_t = bm.faces.new(tvs)
            f_t.material_index = top_mi
        except ValueError:
            pass
        try:
            f_b = bm.faces.new(list(reversed(bvs)))
            f_b.material_index = 0
        except ValueError:
            pass
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            try:
                fs = bm.faces.new((bvs[i], bvs[j], tvs[j], tvs[i]))
                fs.material_index = 2 if z_slab == 0.0 else 0
            except ValueError:
                pass

    # Inset blue waterproof roof membrane (+0.38m above total_h) + crisp white steel roof grid ribs (step_16_shot_4.png)
    roof_in = geom._inset_poly_miter(pts, 0.72) if hasattr(geom, "_inset_poly_miter") else pts
    rvs = [bm.verts.new((x, y, total_h + 0.38)) for x, y in roof_in]
    try:
        bm.faces.new(rvs).material_index = 5
    except ValueError:
        pass
    for gx_r in range(-int(hall_w * 0.42), int(hall_w * 0.42) + 1, 6):
        _lbox(bm, cx, cy, ang, float(gx_r), 0.0, total_h + 0.44, 0.18, hall_d * 0.88, 0.12, 17)
    for gy_r in range(-int(hall_d * 0.40), int(hall_d * 0.40) + 1, 6):
        _lbox(bm, cx, cy, ang, 0.0, float(gy_r), total_h + 0.44, hall_w * 0.86, 0.18, 0.12, 17)

    # 2. Perimeter Facade Curtain Wall, Stone Piers, Brick Accents & Parapet (leaving 1F south entrance OPEN!)
    n = len(pts)
    ca, sa = math.cos(ang), math.sin(ang)
    # Entrance portal centers: main south door aligned to exact OSM south facade + any dorm-facing back/side doors
    ex_f, ey_f = front_ent if front_ent is not None else (0.0, -hall_d * 0.5)
    ent_wx, ent_wy = _l2w(cx, cy, ang, ex_f, ey_f)
    side_doors = side_doors or []

    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < 0.8:
            continue
        eang = math.atan2(dy, dx)
        ux, uy = dx / elen, dy / elen
        nx, ny = dy / elen, -dx / elen  # outward normal
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5

        # Rooftop parapet + dark-metal coping cap
        geom.add_box(bm, mx - nx * 0.25, my - ny * 0.25, total_h + 0.72, elen + 0.12, 0.44, 0.90, mat_idx=0, rot_z=eang)
        geom.add_box(bm, mx - nx * 0.25, my - ny * 0.25, total_h + 1.20, elen + 0.18, 0.56, 0.08, mat_idx=3, rot_z=eang)
        # Corner pier
        geom.add_box(bm, x1 - nx * 0.32, y1 - ny * 0.32, total_h * 0.5, 0.72, 0.72, total_h, mat_idx=0, rot_z=eang)

        # Divide long edges into structural glazing bays (~4.2m each)
        nbays = max(1, int(round(elen / 4.2)))
        step = elen / nbays
        for b in range(nbays):
            bs = (b + 0.5) * step
            bx = x1 + ux * bs
            by = y1 + uy * bs
            # Structural pier between bays (lifted above 1F if centered inside a wide back/side doorway!)
            if b > 0:
                px = x1 + ux * (b * step) - nx * 0.22
                py = y1 + uy * (b * step) - ny * 0.22
                p_mi = 1 if b % 3 == 1 else 0
                in_side_portal = any(math.hypot(px - sd["pos"][0], py - sd["pos"][1]) < 1.25 for sd in side_doors)
                if in_side_portal:
                    geom.add_box(bm, px, py, fl_h + (total_h - fl_h) * 0.5, 0.54, 0.58, total_h - fl_h, mat_idx=p_mi, rot_z=eang)
                else:
                    geom.add_box(bm, px, py, total_h * 0.5, 0.54, 0.58, total_h, mat_idx=p_mi, rot_z=eang)

            bay_clear = max(0.8, step - 0.54)
            # Open 1F doorway bays at south front entrance and any dorm-side back/side doors
            is_ent_bay = (
                math.hypot(bx - ent_wx, by - ent_wy) < 4.5
                or any(math.hypot(bx - sd["pos"][0], by - sd["pos"][1]) < sd.get("bay_r", 4.2) for sd in side_doors)
            )

            for fl in range(floors):
                zb = fl * fl_h + (floor_z if fl == 0 else 0.34)
                zt = (fl + 1) * fl_h
                fh = zt - zb
                # Horizontal spandrel fascia band at top of each floor
                geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zt - 0.22, step + 0.06, 0.44, 0.44, mat_idx=0, rot_z=eang)
                if fl == 0 and is_ent_bay:
                    # OPEN walk-in double-door portal + transom glass above!
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 2.55, bay_clear, 0.10, 0.08, mat_idx=3, rot_z=eang)
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 3.05, bay_clear - 0.06, 0.03, 0.90, mat_idx=4, rot_z=eang)
                else:
                    # Floor-to-ceiling canteen glass curtain wall with bronze mullions!
                    if fl > 0:
                        # Low terracotta/stone spandrel apron on 2F–3F
                        geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 0.38, bay_clear + 0.04, 0.24, 0.76, mat_idx=1 if fl == 1 else 0, rot_z=eang)
                        win_zb = zb + 0.76
                    else:
                        geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 0.18, bay_clear + 0.04, 0.26, 0.36, mat_idx=2, rot_z=eang)
                        win_zb = zb + 0.36
                    win_h = max(0.6, (zt - 0.44) - win_zb)
                    win_zc = win_zb + win_h * 0.5
                    # Vertical & horizontal dark-metal curtain mullions
                    for m_off in (-bay_clear * 0.25, 0.0, bay_clear * 0.25):
                        geom.add_box(bm, bx + ux * m_off - nx * 0.18, by + uy * m_off - ny * 0.18, win_zc, 0.065, 0.14, win_h, mat_idx=3, rot_z=eang)
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, win_zb + win_h * 0.72, bay_clear, 0.12, 0.06, mat_idx=3, rot_z=eang)
                    # Clear reflective dining-hall glass
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, win_zc, bay_clear - 0.04, 0.025, win_h - 0.04, mat_idx=4, rot_z=eang)

    # 3. Grand South Entrance Canopy, Granite Stairs, Connecting Street Promenade & 3D Signage!
    ex, ey = ex_f, ey_f
    # Broad stepped granite entrance plaza + wide 10.6m curbed entry promenade connecting straight south to front avenue!
    _lbox(bm, cx, cy, ang, ex, ey - 3.6, 0.055, hall_w * 0.72, 7.6, 0.11, 16)
    _lbox(bm, cx, cy, ang, ex, ey - 12.8, 0.045, 10.6, 12.0, 0.09, 16)
    for cs_x in (-5.42, 5.42):
        _lbox(bm, cx, cy, ang, ex + cs_x, ey - 12.8, 0.075, 0.24, 12.0, 0.15, 2)
    # 3 crisp granite steps strictly INSIDE canopy column span (±5.4m < ±6.2m columns -> ZERO step-to-column collision!)
    for st_i in range(3):
        st_z = 0.14 + st_i * 0.115
        _lbox(bm, cx, cy, ang, ex, ey - 2.1 + st_i * 0.44, st_z, 10.6 - st_i * 0.3, 0.52, 0.12, 2)
    # Framed glass double entrance doors (propped open 3.6m center walkway + flanking glazed side-lights!)
    for ds_x in (-1.85, 1.85):
        _lbox(bm, cx, cy, ang, ex + ds_x, ey + 0.18, floor_z + 1.28, 0.10, 0.14, 2.55, 3)
        _lbox(bm, cx, cy, ang, ex + ds_x - math.copysign(0.08, ds_x), ey - 0.38, floor_z + 1.25, 0.05, 0.95, 2.46, 4)
        _lbox(bm, cx, cy, ang, ex + ds_x - math.copysign(0.08, ds_x), ey - 0.38, floor_z + 1.25, 0.06, 0.98, 0.06, 3)
    # Cantilevered steel-and-glass rain canopy at z=4.35m cleanly aligned with twin granite-base piers (±6.0m)
    _lbox(bm, cx, cy, ang, ex, ey - 2.4, 4.35, 13.0, 4.8, 0.32, 3)
    _lbox(bm, cx, cy, ang, ex, ey - 2.4, 4.53, 12.4, 4.2, 0.04, 4)
    _lbox(bm, cx, cy, ang, ex, ey - 2.4, 4.17, 11.8, 0.24, 0.04, 17)  # daytime-off recessed matte fixture lens
    for px_c in (-6.0, 6.0):
        _lbox(bm, cx, cy, ang, ex + px_c, ey - 4.1, 2.25, 0.46, 0.46, 4.20, 2)
        _lbox(bm, cx, cy, ang, ex + px_c, ey - 4.1, 0.42, 0.62, 0.62, 0.60, 14)
    # Prominent white-stone fascia plaque spanning cleanly across the canopy front
    _lbox(bm, cx, cy, ang, ex, ey - 4.82, 4.72, 12.2, 0.12, 1.55, 17)
    _lbox(bm, cx, cy, ang, ex, ey - 4.86, 5.52, 12.5, 0.18, 0.10, 14)
    _lbox(bm, cx, cy, ang, ex, ey - 4.86, 3.92, 12.5, 0.18, 0.10, 14)

    tx, ty = _l2w(cx, cy, ang, ex, ey - 4.91)
    t_main = geom.create_3d_text(f"Sign_{name}_Main", sign_title, tx, ty, 4.88, 1.02, ang, mats["crimson_metal"], col, extrude=0.018)
    t_main.data.space_character = 1.32
    t_sub = geom.create_3d_text(f"Sign_{name}_Sub", sub_title, tx, ty, 4.20, 0.36, ang, mats["gold_metal"], col, extrude=0.010)
    t_sub.data.space_character = 1.24

    # 3b. Dorm-facing Back / Side Entrances (食堂后门: granite steps, road walkway, steel-glass canopy, LED & 3D sign!)
    for sd_i, sd in enumerate(side_doors):
        dx_p, dy_p = sd["pos"]
        dnx, dny = sd["norm"]  # outward unit normal from canteen wall
        # Local frame: +X along wall tangent (right when looking from outside), +Y inward (-norm) -> canopy at -Y
        sd_ang = math.atan2(dnx, -dny)
        dw = sd.get("width", 7.8)
        can_d = sd.get("canopy_d", 3.0)
        apr_d = sd.get("apron_d", 4.4)
        # Paved granite walkway apron connecting canteen wall cleanly to adjacent campus road
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -apr_d * 0.5 - 0.2, 0.08, dw + 1.0, apr_d + 0.6, 0.16, 16)
        # 3 gentle broad granite entrance steps rising smoothly from z=0.08 to 1F floor z=0.48
        for st_i in range(3):
            st_z = 0.16 + st_i * 0.11
            _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -1.75 + st_i * 0.46, st_z, dw - st_i * 0.25, 0.56, 0.12, 2)
        # Propped-open glass double door jambs & leaves framing the open walk-in back portal
        for s_j in (-dw * 0.34, dw * 0.34):
            _lbox(bm, dx_p, dy_p, sd_ang, s_j, 0.18, floor_z + 1.28, 0.10, 0.14, 2.55, 3)
            _lbox(bm, dx_p, dy_p, sd_ang, s_j - math.copysign(0.08, s_j), -0.35, floor_z + 1.25, 0.05, 0.95, 2.46, 4)
            _lbox(bm, dx_p, dy_p, sd_ang, s_j - math.copysign(0.08, s_j), -0.35, floor_z + 1.25, 0.06, 0.98, 0.06, 3)
        # Cantilevered steel-and-glass rain canopy + twin columns + warm 3500K underside LED bar
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d * 0.5, 4.24, dw + 0.8, can_d, 0.28, 3)
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d * 0.5, 4.40, dw + 0.2, can_d - 0.4, 0.04, 4)
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d * 0.5, 4.08, dw - 0.4, 0.28, 0.04, 9)
        for col_s in (-dw * 0.44, dw * 0.44):
            _lbox(bm, dx_p, dy_p, sd_ang, col_s, -can_d + 0.38, 2.15, 0.34, 0.34, 4.10, 2)
            _lbox(bm, dx_p, dy_p, sd_ang, col_s, -can_d + 0.38, 0.38, 0.46, 0.46, 0.48, 14)
        # Crisp marble + bronze fascia header plaque + 3D crimson text (`百味轩 · 后门` / `思味轩 · 东门`)
        pl_w = min(6.6, dw - 0.8)
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d - 0.04, 4.60, pl_w, 0.10, 1.08, 17)
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d - 0.07, 5.16, pl_w + 0.2, 0.14, 0.08, 14)
        _lbox(bm, dx_p, dy_p, sd_ang, 0.0, -can_d - 0.07, 4.04, pl_w + 0.2, 0.14, 0.08, 14)
        stx, sty = _l2w(dx_p, dy_p, sd_ang, 0.0, -can_d - 0.13)
        t_sd = geom.create_3d_text(f"Sign_{name}_Side_{sd_i}", sd["label"], stx, sty, 4.44, 0.78, sd_ang, mats["crimson_metal"], col, extrude=0.028)
        t_sd.data.space_character = 1.12

    # 4. Walkable 1F Dining Hall Interior (Serving Counters, Menu Lightbox, Dining Tables, Wood Baffle Ceiling!)
    # Acoustic warm-oak ceiling baffles + warm 3500K linear LED light bars at z=3.92m
    for by in range(-int(hall_d * 0.42), int(hall_d * 0.42), 2):
        _lbox(bm, cx, cy, ang, 0.0, float(by), 3.98, hall_w - 2.4, 0.10, 0.18, 7)
    for lx_l in (-hall_w * 0.28, 0.0, hall_w * 0.28):
        _lbox(bm, cx, cy, ang, lx_l, 0.0, 3.88, 0.22, hall_d - 3.6, 0.05, 9)
    # Structural interior granite columns
    for col_x in (-hall_w * 0.26, hall_w * 0.26):
        for col_y in (-hall_d * 0.18, hall_d * 0.18):
            _lbox(bm, cx, cy, ang, col_x, col_y, floor_z + 1.85, 0.62, 0.62, 3.70, 2)

    # Back-wall Stainless Serving Counter Line (`打饭窗口`) along north side (+Y)
    sy_cnt = hall_d * 0.34
    cnt_w = hall_w - 4.4
    # Counter base + brushed steel top + glass sneeze guard + stainless food chafing pans
    _lbox(bm, cx, cy, ang, 0.0, sy_cnt, floor_z + 0.44, cnt_w, 0.92, 0.88, 2)
    _lbox(bm, cx, cy, ang, 0.0, sy_cnt, floor_z + 0.90, cnt_w + 0.06, 1.02, 0.05, 8)
    _lbox(bm, cx, cy, ang, 0.0, sy_cnt - 0.36, floor_z + 1.32, cnt_w, 0.03, 0.78, 4)  # sneeze guard glass
    # Stainless serving bays & food trays
    n_pans = max(8, int(cnt_w / 1.4))
    for k in range(n_pans):
        px = -cnt_w * 0.46 + k * (cnt_w * 0.92 / max(1, n_pans - 1))
        _lbox(bm, cx, cy, ang, px, sy_cnt + 0.04, floor_z + 0.95, 0.65, 0.42, 0.06, 8)
        _lbox(bm, cx, cy, ang, px, sy_cnt - 0.36, floor_z + 1.32, 0.04, 0.06, 0.80, 8)
    # Illuminated Menu Signboard (`襄阳牛肉面 · 自选营养快餐 · 瓦罐煨汤 · 特色小炒盖饭 · 风味面点早点`)
    _lbox(bm, cx, cy, ang, 0.0, sy_cnt + 0.22, floor_z + 2.62, cnt_w, 0.14, 1.12, 3)
    _uv_quad_local(
        bm, uv_layer, cx, cy, ang,
        (-cnt_w * 0.48, sy_cnt + 0.11, floor_z + 2.12),
        ( cnt_w * 0.48, sy_cnt + 0.11, floor_z + 2.12),
        ( cnt_w * 0.48, sy_cnt + 0.11, floor_z + 3.12),
        (-cnt_w * 0.48, sy_cnt + 0.11, floor_z + 3.12),
        10,
    )
    # Kitchen partition wall behind serving counter
    _lbox(bm, cx, cy, ang, 0.0, sy_cnt + 1.65, floor_z + 1.85, cnt_w + 2.0, 0.20, 3.70, 17)

    # Rows of Authentic Chinese School Canteen 4-Seat Dining Tables with Fixed Molded Stools!
    nx_t = max(4, int((hall_w - 6.0) / 3.4))
    ny_t = max(4, int((hall_d * 0.68) / 2.6))
    for ix in range(nx_t):
        tx_l = -(nx_t - 1) * 1.65 + ix * 3.30
        if abs(tx_l) < 1.35:  # leave wide central entrance walkway aisle!
            continue
        for iy in range(ny_t):
            ty_l = -hall_d * 0.32 + iy * 2.55
            if ty_l > sy_cnt - 2.6:
                continue
            # Table top (1.45m x 0.72m oak/laminate) + brushed steel H-frame
            _lbox(bm, cx, cy, ang, tx_l, ty_l, floor_z + 0.75, 1.48, 0.74, 0.04, 13)
            _lbox(bm, cx, cy, ang, tx_l - 0.54, ty_l, floor_z + 0.37, 0.05, 0.62, 0.72, 8)
            _lbox(bm, cx, cy, ang, tx_l + 0.54, ty_l, floor_z + 0.37, 0.05, 0.62, 0.72, 8)
            _lbox(bm, cx, cy, ang, tx_l, ty_l, floor_z + 0.18, 1.12, 1.18, 0.035, 8)
            # 4 fixed molded stools (alternating warm orange & royal blue per row!)
            st_mi = 11 if (ix + iy) % 2 == 0 else 12
            for sx_s in (-0.36, 0.36):
                for sy_s in (-0.54, 0.54):
                    _lbox(bm, cx, cy, ang, tx_l + sx_s, ty_l + sy_s, floor_z + 0.45, 0.30, 0.30, 0.04, st_mi)
                    _lbox(bm, cx, cy, ang, tx_l + sx_s, ty_l + sy_s, floor_z + 0.30, 0.04, 0.04, 0.28, 8)

    # Handwashing Sink Station (`洗手池`) near west entrance wall
    hw_x = -hall_w * 0.42
    _lbox(bm, cx, cy, ang, hw_x, -hall_d * 0.22, floor_z + 0.45, 0.62, 3.60, 0.86, 2)
    _lbox(bm, cx, cy, ang, hw_x + 0.02, -hall_d * 0.22, floor_z + 0.90, 0.52, 3.40, 0.04, 8)
    _lbox(bm, cx, cy, ang, hw_x - 0.28, -hall_d * 0.22, floor_z + 1.55, 0.04, 3.40, 0.96, 4)  # wall mirror

    # Extend warm ceiling baffles, 3500K LED strips & curved-rotunda dining tables into 百味轩's west wing!
    if west_rotunda_interior:
        for by_w in range(-15, 9, 2):
            _lbox(bm, cx, cy, ang, -24.8, float(by_w), 3.98, 12.0, 0.10, 0.18, 7)
        for lx_w in (-27.8, -21.8):
            _lbox(bm, cx, cy, ang, lx_w, -3.5, 3.88, 0.24, 21.0, 0.05, 9)
        # Dining tables inside SW curved glass rotunda & NW corner (leaving ly in [-4.5..+3.5] wide open for West Back Door!)
        for rtx, rty, ri in (
            (-28.0, -16.8, 0), (-23.8, -16.8, 1),
            (-28.0, -12.6, 1), (-23.8, -12.6, 0),
            (-26.0,  -8.4, 0), (-21.8,  -8.4, 1),
            (-28.0,   5.4, 1), (-23.8,   5.4, 0),
        ):
            _lbox(bm, cx, cy, ang, rtx, rty, floor_z + 0.75, 1.48, 0.74, 0.04, 13)
            _lbox(bm, cx, cy, ang, rtx - 0.54, rty, floor_z + 0.37, 0.05, 0.62, 0.72, 8)
            _lbox(bm, cx, cy, ang, rtx + 0.54, rty, floor_z + 0.37, 0.05, 0.62, 0.72, 8)
            _lbox(bm, cx, cy, ang, rtx, rty, floor_z + 0.18, 1.12, 1.18, 0.035, 8)
            st_mi = 11 if ri == 0 else 12
            for sx_s in (-0.36, 0.36):
                for sy_s in (-0.54, 0.54):
                    _lbox(bm, cx, cy, ang, rtx + sx_s, rty + sy_s, floor_z + 0.45, 0.30, 0.30, 0.04, st_mi)
                    _lbox(bm, cx, cy, ang, rtx + sx_s, rty + sy_s, floor_z + 0.30, 0.04, 0.04, 0.28, 8)

    # 5. Rooftop Kitchen Exhaust Hoods, HVAC Chillers & Solar Water-Heater Arrays!
    rz = total_h + 0.40
    for hx in (-hall_w * 0.25, 0.0, hall_w * 0.25):
        _lbox(bm, cx, cy, ang, hx, hall_d * 0.18, rz + 0.75, 2.4, 1.8, 1.5, 8)
        _lbox(bm, cx, cy, ang, hx, hall_d * 0.18, rz + 1.75, 0.75, 0.75, 0.65, 3)
    for sx in range(-int(hall_w * 0.32), int(hall_w * 0.32), 4):
        _lbox(bm, cx, cy, ang, float(sx), -hall_d * 0.12, rz + 0.55, 3.1, 1.7, 0.08, 18)
        _lbox(bm, cx, cy, ang, float(sx), -hall_d * 0.12, rz + 0.28, 2.8, 0.10, 0.50, 3)

    obj = geom.finish_bmesh_object(bm, f"Canteen_{name}", mat_list, col)

    # Warm interior AREA lighting inside 1F dining hall so it shines through the curtain walls & interior shots!
    for lx_l in (-hall_w * 0.24, hall_w * 0.24):
        wx, wy = _l2w(cx, cy, ang, lx_l, 0.0)
        ld = bpy.data.lights.new(f"Light_Canteen_{name}_{lx_l:.0f}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = hall_w * 0.38
        ld.size_y = hall_d * 0.55
        ld.energy = 2600.0
        ld.color = (1.0, 0.93, 0.80)
        lo = bpy.data.objects.new(ld.name, ld)
        lo.location = Vector((wx, wy, floor_z + 3.45))
        col.objects.link(lo)

    return obj


def _build_convenience_store_and_bridge(
    name, cx, cy, ang, *,
    bridge_side, bridge_span, back_door_lx, back_walk_len,
    red_bridge_mat, mats, cmats, col,
):
    """Build one walkable 1F dorm convenience store (`小卖部/校园超市`) with Front & Back Main Doors
    (`前后大门`) plus its photo-matched arched pedestrian bridge (`小桥`) spanning the lawn swale.
    - bridge_side = +1: East front door + small bridge (Boys' 抱玉楼 1F, OSM 1123911287 超市)
    - bridge_side = -1: West front door + small bridge (Girls' 兰质楼 1F mirror)
    """
    store_len = 35.6
    store_dep = 9.7
    hw, hd = store_len * 0.5, store_dep * 0.5
    floor_z = 0.18
    ceil_z = 3.16
    door_w = 3.4
    door_h = 2.45

    # Material palette:
    # 0=stucco_cream, 1=granite_grey, 2=dark_metal, 3=canteen_glass, 4=canteen_tile,
    # 5=wood_slat, 6=steel_brushed, 7=led_warm, 8=store_sign, 9=white_marble,
    # 10=paver_plaza, 11=paver_dark, 12=table_oak, 13=terracotta_red,
    # 14=stool_orange, 15=stool_blue, 16=court_green, 17=water_lake, 18=crimson_metal
    mat_list = [
        mats["stucco_cream"],
        mats["granite_grey"],
        mats["dark_metal"],
        cmats["glass"],
        cmats["tile"],
        mats["wood_slat"],
        mats["steel_brushed"],
        cmats["led_warm"],
        cmats["store_sign"],
        mats["white_marble"],
        mats["paver_plaza"],
        mats["paver_dark"],
        cmats["table_oak"],
        mats["terracotta_red"],
        cmats["stool_orange"],
        cmats["stool_blue"],
        mats.get("court_green", mats["hedge_olive"]),
        cmats["swale_bed"],
        mats["crimson_metal"],
        cmats["bridge_red"],
    ]

    bm = bmesh.new()
    bm_sign = bmesh.new()
    uv_sign = bm_sign.loops.layers.uv.new("UVMap")

    # 1. Tiled 1F supermarket floor slab + clean acoustic white ceiling slab + dual warm 3500K LED strips
    _lbox(bm, cx, cy, ang, 0.0, 0.0, floor_z * 0.5, store_len, store_dep, floor_z, 4)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, ceil_z, store_len - 0.15, store_dep - 0.15, 0.12, 9)
    for ly_l in (-1.9, 2.3):
        _lbox(bm, cx, cy, ang, 0.0, ly_l, ceil_z - 0.08, store_len - 2.6, 0.26, 0.05, 7)

    # 2. Enclosed interior partition walls on South (back courtyard side) & far opposite dorm end
    _lbox(bm, cx, cy, ang, 0.0, -hd + 0.14, floor_z + (ceil_z - floor_z) * 0.5, store_len + 0.4, 0.28, ceil_z - floor_z, 9)
    _lbox(bm, cx, cy, ang, -bridge_side * (hw - 0.14), 0.0, floor_z + (ceil_z - floor_z) * 0.5, 0.28, store_dep + 0.4, ceil_z - floor_z, 9)
    # Flush outer stone cheek piers sealing the 1F store neatly against the host dormitory's adjacent walls (zero gap!)
    _lbox(bm, cx, cy, ang, bridge_side * (hw - 0.22), -hd - 0.65, ceil_z * 0.5, 0.56, 1.55, ceil_z, 0)
    _lbox(bm, cx, cy, ang, -bridge_side * (hw + 0.65), hd - 0.22, ceil_z * 0.5, 1.55, 0.56, ceil_z, 0)

    # 3. FRONT MAIN DOOR (`前门`) & Glass Storefront at x = bridge_side * hw (meeting the Small Bridge!)
    fx = bridge_side * hw
    # Header fascia beam & transom above front door + side showcase glass windows
    _lbox(bm, cx, cy, ang, fx, 0.0, ceil_z - 0.14, 0.34, store_dep + 0.08, 0.28, 2)
    _lbox(bm, cx, cy, ang, fx, 0.0, floor_z + door_h + 0.04, 0.12, door_w + 0.24, 0.08, 2)
    _lbox(bm, cx, cy, ang, fx, 0.0, floor_z + door_h + 0.34, 0.03, door_w, 0.52, 3)
    for sgn_y in (-1.0, 1.0):
        # Propped-open double glass entrance door leaves + door frame jambs
        jy = sgn_y * (door_w * 0.5)
        _lbox(bm, cx, cy, ang, fx, jy, floor_z + door_h * 0.5, 0.12, 0.10, door_h, 2)
        _lbox(bm, cx, cy, ang, fx + bridge_side * 0.42, jy - sgn_y * 0.06, floor_z + door_h * 0.5, 0.84, 0.04, door_h - 0.06, 3)
        _lbox(bm, cx, cy, ang, fx + bridge_side * 0.42, jy - sgn_y * 0.06, floor_z + door_h * 0.5, 0.86, 0.06, 0.06, 2)
        # Flanking display storefront windows
        side_w = hd - door_w * 0.5 - 0.16
        sy_c = sgn_y * (door_w * 0.5 + side_w * 0.5 + 0.05)
        _lbox(bm, cx, cy, ang, fx, sy_c, floor_z + 0.28, 0.24, side_w, 0.56, 1)
        _lbox(bm, cx, cy, ang, fx, sy_c, floor_z + 0.56 + (ceil_z - floor_z - 0.80) * 0.5, 0.03, side_w - 0.08, ceil_z - floor_z - 0.84, 3)
        _lbox(bm, cx, cy, ang, fx, sy_c, floor_z + 1.55, 0.09, 0.07, ceil_z - floor_z - 0.65, 2)
    # Front cantilevered canopy + recessed matte daytime diffuser + illuminated `校园超市 · 小卖部` signboard!
    can_x = fx + bridge_side * 0.95
    _lbox(bm, cx, cy, ang, can_x, 0.0, ceil_z + 0.04, 1.90, store_dep - 0.6, 0.22, 2)
    _lbox(bm, cx, cy, ang, can_x, 0.0, ceil_z + 0.17, 1.60, store_dep - 1.2, 0.04, 3)
    _lbox(bm, cx, cy, ang, can_x, 0.0, ceil_z - 0.09, 0.22, store_dep - 1.4, 0.04, 9)  # daytime-off frosted fixture (zero glass fireflies!)
    sign_x = fx + bridge_side * 1.92
    _lbox(bm, cx, cy, ang, sign_x - bridge_side * 0.05, 0.0, ceil_z + 0.44, 0.10, 5.20, 1.06, 2)
    if bridge_side > 0:
        _uv_quad_local(
            bm_sign, uv_sign, cx, cy, ang,
            (sign_x + 0.02, -2.52, ceil_z - 0.04),
            (sign_x + 0.02,  2.52, ceil_z - 0.04),
            (sign_x + 0.02,  2.52, ceil_z + 0.92),
            (sign_x + 0.02, -2.52, ceil_z + 0.92),
            0,
        )
    else:
        _uv_quad_local(
            bm_sign, uv_sign, cx, cy, ang,
            (sign_x - 0.02,  2.52, ceil_z - 0.04),
            (sign_x - 0.02, -2.52, ceil_z - 0.04),
            (sign_x - 0.02, -2.52, ceil_z + 0.92),
            (sign_x - 0.02,  2.52, ceil_z + 0.92),
            0,
        )

    # Clean natural granite stone entry terrace outside Front Door (replaces bright cyan tiles -> zero visual glitch!)
    land_x = fx + bridge_side * 0.85
    _lbox(bm, cx, cy, ang, land_x, 0.0, floor_z * 0.5, 1.85, 6.2, floor_z, 10)
    # Solid foundation plinth extending under flanking glass storefront bays cleanly into ground (zero undercut gap!)
    _lbox(bm, cx, cy, ang, fx, 0.0, 0.02, 0.48, store_dep + 0.20, 0.36, 1)

    # 4. BACK MAIN DOOR (`后门`) & Full-Length North Glass Storefront at y = +hd (facing dorm avenue!)
    ny_w = hd
    _lbox(bm, cx, cy, ang, 0.0, ny_w, ceil_z - 0.14, store_len + 0.08, 0.34, 0.28, 2)
    # Split north wall cleanly into bays: open 3.4m Back Main Door centered at x = back_door_lx + glass storefront bays!
    d_lo, d_hi = back_door_lx - door_w * 0.5, back_door_lx + door_w * 0.5
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w, floor_z + door_h + 0.04, door_w + 0.24, 0.12, 0.08, 2)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w, floor_z + door_h + 0.34, door_w, 0.03, 0.52, 3)
    for sgn_x in (-1.0, 1.0):
        jx = back_door_lx + sgn_x * (door_w * 0.5)
        _lbox(bm, cx, cy, ang, jx, ny_w, floor_z + door_h * 0.5, 0.10, 0.12, door_h, 2)
        _lbox(bm, cx, cy, ang, jx - sgn_x * 0.06, ny_w + 0.42, floor_z + door_h * 0.5, 0.04, 0.84, door_h - 0.06, 3)
        _lbox(bm, cx, cy, ang, jx - sgn_x * 0.06, ny_w + 0.42, floor_z + door_h * 0.5, 0.06, 0.86, 0.06, 2)
    for span0, span1 in ((-hw, d_lo), (d_hi, hw)):
        sp_len = span1 - span0
        if sp_len < 0.6:
            continue
        nb = max(1, int(round(sp_len / 3.6)))
        st = sp_len / nb
        for bi in range(nb):
            bx_n = span0 + (bi + 0.5) * st
            _lbox(bm, cx, cy, ang, bx_n, ny_w, floor_z + 0.28, st - 0.06, 0.24, 0.56, 1)
            _lbox(bm, cx, cy, ang, bx_n, ny_w, floor_z + 0.56 + (ceil_z - floor_z - 0.80) * 0.5, st - 0.12, 0.03, ceil_z - floor_z - 0.84, 3)
            if bi > 0:
                _lbox(bm, cx, cy, ang, span0 + bi * st, ny_w, floor_z + (ceil_z - floor_z) * 0.5, 0.14, 0.22, ceil_z - floor_z, 2)
    # Back Main Door canopy, warm underside LED, illuminated `校园超市 · 小卖部` signboard & paved road walkway!
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 0.95, ceil_z + 0.04, 6.2, 1.90, 0.22, 2)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 0.95, ceil_z + 0.17, 5.6, 1.55, 0.04, 3)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 0.95, ceil_z - 0.09, 5.2, 0.24, 0.04, 7)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 1.87, ceil_z + 0.44, 5.0, 0.10, 1.06, 2)
    _uv_quad_local(
        bm_sign, uv_sign, cx, cy, ang,
        (back_door_lx + 2.42, ny_w + 1.94, ceil_z - 0.04),
        (back_door_lx - 2.42, ny_w + 1.94, ceil_z - 0.04),
        (back_door_lx - 2.42, ny_w + 1.94, ceil_z + 0.92),
        (back_door_lx + 2.42, ny_w + 1.94, ceil_z + 0.92),
        0,
    )
    # Smooth granite threshold apron + paved walkway connecting Back Door directly to dorm avenue!
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 0.55, floor_z * 0.5, 4.4, 1.15, floor_z, 10)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 1.35, 0.075, 4.0, 0.65, 0.13, 1)
    _lbox(bm, cx, cy, ang, back_door_lx, ny_w + 1.1 + back_walk_len * 0.5, 0.055, 3.8, back_walk_len, 0.11, 10)

    # 5. Walkable Supermarket Interior: Checkout Counter, Glowing Drink Coolers & Central Gondola Shelves!
    # Main clear shopping aisle runs straight along ly in [+1.2 .. +4.3] from Front Door to Back Door (width > 2.9m!).
    # Checkout counter (`收银台`) positioned south of Front Door entry path
    co_x = bridge_side * (hw - 4.2)
    _lbox(bm, cx, cy, ang, co_x, -2.55, floor_z + 0.48, 3.4, 0.82, 0.96, 12)
    _lbox(bm, cx, cy, ang, co_x, -2.55, floor_z + 0.98, 3.5, 0.92, 0.05, 9)
    for mx_p in (-0.85, 0.85):
        _lbox(bm, cx, cy, ang, co_x + mx_p, -2.45, floor_z + 1.24, 0.42, 0.06, 0.34, 2)
        _lbox(bm, cx, cy, ang, co_x + mx_p, -2.45, floor_z + 1.05, 0.14, 0.18, 0.12, 6)

    # Wall-lined glowing cold-drink refrigerator coolers (`冷饮冰柜`, hollow U-cabinet so colorful drinks shine through glass!)
    for k in range(6):
        cx_fr = -11.5 + k * 4.4
        if abs(cx_fr - co_x) < 2.8:
            continue
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.36, floor_z + 1.05, 2.8, 0.12, 2.10, 6)   # back wall
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.68, floor_z + 0.16, 2.8, 0.76, 0.32, 6)   # base compressor unit
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.68, floor_z + 2.02, 2.8, 0.76, 0.16, 6)   # top canopy header
        for sx_c in (-1.34, 1.34):
            _lbox(bm, cx, cy, ang, cx_fr + sx_c, -hd + 0.68, floor_z + 1.05, 0.12, 0.76, 2.10, 6)
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 1.05, floor_z + 1.14, 2.56, 0.03, 1.62, 3)  # glass door
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 1.06, floor_z + 1.14, 0.05, 0.05, 1.62, 2)  # center glass mullion
        _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.88, floor_z + 1.91, 2.48, 0.12, 0.06, 7)  # bright cooler LED bar
        for sh_i, mi_g in enumerate((14, 15, 16, 13)):
            _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.68, floor_z + 0.42 + sh_i * 0.36, 2.50, 0.52, 0.03, 9)
            _lbox(bm, cx, cy, ang, cx_fr, -hd + 0.72, floor_z + 0.56 + sh_i * 0.36, 2.34, 0.36, 0.22, mi_g)

    # 3 Central Double-Sided Snack & Stationery Gondola Shelves (`零食/文具货架`, ly = -1.15) + extra stocked rack near Girls' west entrance!
    gondola_xs = (-11.2, -3.2, 4.8) if bridge_side > 0 else (-11.2, -4.8, 3.2, 10.6)
    for gi, gx in enumerate(gondola_xs):
        _lbox(bm, cx, cy, ang, gx, -1.15, floor_z + 0.82, 4.6, 0.08, 1.64, 9)  # center spine panel
        _lbox(bm, cx, cy, ang, gx, -1.15, floor_z + 0.10, 4.7, 1.02, 0.20, 2)  # base kickplate
        for tier in range(4):
            tz = floor_z + 0.38 + tier * 0.36
            _lbox(bm, cx, cy, ang, gx, -1.15, tz, 4.6, 0.94, 0.04, 6)
            for sgn_g in (-0.28, 0.28):
                for pk in range(5):
                    px_g = gx - 1.85 + pk * 0.92
                    gm = (14, 15, 16, 13, 12)[(gi + tier + pk) % 5]
                    _lbox(bm, cx, cy, ang, px_g, -1.15 + sgn_g, tz + 0.12, 0.68, 0.26, 0.20, gm)
    # Extra stocked north display shelves on Girls' store far-side so oblique west views show rich stocked interior (zero hollow see-through!)
    if bridge_side < 0:
        for gx_n in (-11.6, -5.2):
            _lbox(bm, cx, cy, ang, gx_n, hd - 0.72, floor_z + 0.82, 4.4, 0.56, 1.64, 9)
            for tier in range(4):
                tz = floor_z + 0.38 + tier * 0.36
                _lbox(bm, cx, cy, ang, gx_n, hd - 0.76, tz, 4.2, 0.60, 0.04, 6)
                for pk in range(5):
                    px_g = gx_n - 1.68 + pk * 0.84
                    _lbox(bm, cx, cy, ang, px_g, hd - 0.78, tz + 0.12, 0.62, 0.32, 0.20, (14, 15, 16, 13, 12)[(tier + pk) % 5])

    # 6. PHOTO-EXACT SMALL PEDESTRIAN BRIDGE (`小桥`) + Landscaped Bioswale Channel!
    # Bridge spans cleanly from store threshold (s_start = 1.05m outside fx) to adjacent road edge (s_end = 1.05 + bridge_span)
    s_start = 1.05
    s_end = s_start + bridge_span
    s_mid = 0.5 * (s_start + s_end)
    br_w = 3.40
    # Shallow landscaped garden swale / natural dark stone-pebble bioswale running N-S underneath the bridge!
    swale_x = fx + bridge_side * s_mid
    swale_w = max(2.6, bridge_span - 1.6)
    _lbox(bm, cx, cy, ang, swale_x, -1.5, 0.022, swale_w, 16.5, 0.036, 17)
    for bank_s in (-1.0, 1.0):
        _lbox(bm, cx, cy, ang, swale_x + bank_s * (swale_w * 0.5 + 0.14), -1.5, 0.055, 0.28, 16.8, 0.10, 1)

    # Gently arched walkable bridge deck (10 smooth segments -> max slope ~13%, 100% walkable without tripping!)
    n_seg = 10
    z_a = floor_z  # store apron side (0.18m)
    z_b = 0.08     # road edge side (0.08m)
    arch_lift = 0.42
    prev_p = None
    for k in range(n_seg + 1):
        t = k / n_seg
        s_k = s_start + t * bridge_span
        bx_k = fx + bridge_side * s_k
        z_k = z_a * (1.0 - t) + z_b * t + arch_lift * (4.0 * t * (1.0 - t))
        if prev_p is not None:
            px_p, pz_p = prev_p
            seg_cx = 0.5 * (px_p + bx_k)
            seg_cz = 0.5 * (pz_p + z_k)
            seg_dx = abs(bx_k - px_p)
            seg_dz = z_k - pz_p
            seg_l = math.hypot(seg_dx, seg_dz)
            pitch = math.atan2(seg_dz, seg_dx) * (-bridge_side)
            # Bridge deck plank slab + subtle side stringer beams
            wx_s, wy_s = _l2w(cx, cy, ang, seg_cx, 0.0)
            deck_m = 19 if red_bridge_mat else 5
            # Build pitched deck segment using bmesh transform so walking surface is continuously sloped!
            mat_xf = Matrix.Translation((wx_s, wy_s, seg_cz - 0.055)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_xf @ Matrix.Diagonal((seg_l + 0.05, br_w, 0.11, 1.0)))
            vs_d = set(ret["verts"])
            for f in bm.faces:
                if all(v in vs_d for v in f.verts):
                    f.material_index = deck_m
            # Timber/granite outer deck edge curbs + curved top & mid handrails along both sides!
            for sgn_y in (-1.0, 1.0):
                ry = sgn_y * (br_w * 0.5 - 0.07)
                wx_r, wy_r = _l2w(cx, cy, ang, seg_cx, ry)
                # Side stringer fascia
                m_st = Matrix.Translation((wx_r, wy_r, seg_cz - 0.06)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
                ret_s = bmesh.ops.create_cube(bm, size=1.0, matrix=m_st @ Matrix.Diagonal((seg_l + 0.04, 0.14, 0.22, 1.0)))
                vs_s = set(ret_s["verts"])
                for f in bm.faces:
                    if all(v in vs_s for v in f.verts):
                        f.material_index = 5
                # Top curved wooden handrail + mid rail
                for r_dz, r_h, r_m in ((0.95, 0.08, 5), (0.50, 0.055, 2)):
                    m_hr = Matrix.Translation((wx_r, wy_r, seg_cz + r_dz)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
                    ret_r = bmesh.ops.create_cube(bm, size=1.0, matrix=m_hr @ Matrix.Diagonal((seg_l + 0.05, 0.08, r_h, 1.0)))
                    vs_r = set(ret_r["verts"])
                    for f in bm.faces:
                        if all(v in vs_r for v in f.verts):
                            f.material_index = r_m
        # Vertical railing stanchions + daytime-unlit frosted polycarbonate cap finials (no glaring white glow cubes!)
        if k % 2 == 0 or k == n_seg:
            for sgn_y in (-1.0, 1.0):
                ry = sgn_y * (br_w * 0.5 - 0.07)
                _lbox(bm, cx, cy, ang, bx_k, ry, z_k + 0.48, 0.09, 0.09, 0.98, 5)
                if k in (0, n_seg):
                    _lbox(bm, cx, cy, ang, bx_k, ry, z_k + 1.01, 0.12, 0.12, 0.10, 9)
        prev_p = (bx_k, z_k)

    # Flush raised granite pedestrian sidewalk landing apron at road end of BOTH bridges (never dumps raw onto asphalt!)
    apr_x = fx + bridge_side * (s_end + 1.05)
    _lbox(bm, cx, cy, ang, apr_x, 0.0, 0.055, 2.25, 13.5, 0.11, 10)
    _lbox(bm, cx, cy, ang, apr_x + bridge_side * 1.15, 0.0, 0.062, 0.18, 13.6, 0.125, 1)

    # Clean curbed architectural micro-details beside the bridges (zero cyan slab glitches, zero bin-to-post collision!)
    if bridge_side > 0:
        # Boys' side (`抱玉楼` east wall just south of store): clean granite landing pad + noticeboards
        _lbox(bm, cx, cy, ang, fx + 0.65, -5.65, 3.12, 1.35, 2.85, 0.24, 9)
        _lbox(bm, cx, cy, ang, fx + 0.65, -5.65, 0.08, 1.50, 2.60, 0.16, 10)
        for nb_y in (-9.2, -12.4):
            _lbox(bm, cx, cy, ang, fx + bridge_side * (s_end - 1.1), nb_y, 1.15, 0.14, 2.4, 1.65, 2)
            _lbox(bm, cx, cy, ang, fx + bridge_side * (s_end - 1.1), nb_y, 1.25, 0.16, 2.1, 1.15, 10)
    else:
        # Girls' side (`兰质楼`): blue + red campus recycling bins cleanly seated on sidewalk pad 2.0m clear of bridge post!
        bin_x = fx + bridge_side * (s_end + 0.72)
        _lbox(bm, cx, cy, ang, bin_x, 3.85, 0.12, 0.90, 1.60, 0.04, 1)    # flush granite bin pad
        _lbox(bm, cx, cy, ang, bin_x, 3.55, 0.50, 0.46, 0.44, 0.80, 15)   # blue recycling bin
        _lbox(bm, cx, cy, ang, bin_x, 3.55, 0.92, 0.50, 0.48, 0.08, 2)    # dark beveled lid
        _lbox(bm, cx, cy, ang, bin_x, 4.15, 0.50, 0.46, 0.44, 0.80, 18)   # red recycling bin
        _lbox(bm, cx, cy, ang, bin_x, 4.15, 0.92, 0.50, 0.48, 0.08, 2)    # dark beveled lid

    obj = geom.finish_bmesh_object(bm, name, mat_list, col)
    geom.finish_bmesh_object(bm_sign, f"{name}_Signs", [cmats["store_sign"]], col)

    # Warm interior AREA lighting inside convenience store (for Cycles & Blender inspection)
    for lx_l in (-9.0, 9.0):
        wx, wy = _l2w(cx, cy, ang, lx_l, 0.5)
        ld = bpy.data.lights.new(f"Light_{name}_{lx_l:.0f}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = 12.0
        ld.size_y = 6.0
        ld.energy = 1200.0
        ld.color = (1.0, 0.94, 0.82)
        lo = bpy.data.objects.new(ld.name, ld)
        lo.location = Vector((wx, wy, ceil_z - 0.18))
        col.objects.link(lo)

    return obj


def build_canteens(osm_data, mats):
    """Build bespoke landmark 百味轩（一食堂）, 思味轩（二食堂）, both 1F dorm convenience stores & small bridges."""
    col = geom.get_collection("Campus_Canteens")
    cmats = {
        "tile": _make_canteen_tile_mat(),
        "menu": _make_menu_lightbox_mat(),
        "store_sign": _make_store_sign_mat(),
        "glass": _make_clear_canteen_glass(),
        "led_warm": _make_mat("canteen_led_3500k", (1.0, 0.94, 0.82), rough=0.2, emit_col=(1.0, 0.92, 0.76), emit_str=16.0),
        "stool_orange": _make_mat("canteen_stool_orange", (0.78, 0.34, 0.08), rough=0.35, coat=0.25),
        "stool_blue": _make_mat("canteen_stool_blue", (0.12, 0.38, 0.68), rough=0.35, coat=0.25),
        "table_oak": _make_mat("canteen_table_oak", (0.68, 0.52, 0.32), rough=0.34, coat=0.20),
        "solar_pv": _make_mat("canteen_solar_pv", (0.04, 0.08, 0.16), rough=0.14, metal=0.35, coat=0.65),
        "swale_bed": _make_mat("dorm_swale_bed", (0.14, 0.17, 0.15), rough=0.84),
        "bridge_red": _make_mat("bridge_runner_red", (0.54, 0.16, 0.16), rough=0.80),
    }

    bldg_map = {b["id"]: b for b in osm_data.get("campusBuildings", []) if b["id"] in (823115634, 823115635)}
    ang = 0.149
    built = []

    if 823115634 in bldg_map:
        pts1 = geom.poly_osm_to_bl(bldg_map[823115634]["points"])
        _build_single_canteen(
            "Baiweixuan", "百  味  轩", "第一食堂 · DINING HALL I",
            pts1, 26.0, 213.0, ang, 38.0, 26.0, mats, cmats, col,
            side_doors=[{
                "pos": (-6.60, 207.55),
                "norm": (-0.9888, -0.1492),
                "label": "百味轩 · 后门",
                "width": 7.6,
                "canopy_d": 3.0,
                "apron_d": 4.2,
                "bay_r": 4.2,
            }],
            west_rotunda_interior=True,
            front_ent=(-1.50, -20.10),
        )
        built.append("百味轩（一食堂）")

    if 823115635 in bldg_map:
        pts2 = geom.poly_osm_to_bl(bldg_map[823115635]["points"])
        _build_single_canteen(
            "Siweixuan", "思  味  轩", "第二食堂 · DINING HALL II",
            pts2, 68.0, 224.0, ang, 28.0, 24.0, mats, cmats, col,
            side_doors=[{
                "pos": (90.58, 221.75),
                "norm": (0.9893, 0.1460),
                "label": "思味轩 · 东门",
                "width": 4.2,
                "canopy_d": 2.8,
                "apron_d": 4.8,
                "bay_r": 2.5,
            }],
            front_ent=(6.23, -17.11),
        )
        built.append("思味轩（二食堂）")

    # Build BOTH 1F dorm convenience stores (`小卖部`) & their photo-matched small pedestrian bridges (`小桥`)!
    _build_convenience_store_and_bridge(
        "Campus_BoysDorm_Store_And_Bridge", -37.55, 191.10, 0.1566,
        bridge_side=1, bridge_span=6.05, back_door_lx=-9.5, back_walk_len=10.2,
        red_bridge_mat=False, mats=mats, cmats=cmats, col=col,
    )
    _build_convenience_store_and_bridge(
        "Campus_GirlsDorm_Store_And_Bridge", 128.65, 196.49, 0.1550,
        bridge_side=-1, bridge_span=5.75, back_door_lx=9.5, back_walk_len=11.6,
        red_bridge_mat=True, mats=mats, cmats=cmats, col=col,
    )
    built.extend(["男寝一楼小卖部+小桥(抱玉楼)", "女寝一楼小卖部+小桥(兰质楼)"])

    # Add dedicated Exterior & Interior Canteen Cameras!
    cam_col = geom.get_collection("Cameras_Lighting")
    for cname, loc, tgt, lens in (
        ("Cam_18_CanteenExterior", (36.0, 162.0, 4.2), (34.0, 206.0, 5.2), 26.0),
        ("Cam_19_CanteenInterior", _l2w(26.0, 213.0, ang, -9.5, -7.8) + (2.35,), _l2w(26.0, 213.0, ang, 6.0, 7.5) + (1.85,), 22.0),
    ):
        cd = bpy.data.cameras.new(cname)
        cd.lens = lens
        cd.clip_start = 0.1
        cd.clip_end = 5000.0
        co = bpy.data.objects.new(cname, cd)
        co.location = Vector(loc)
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam_col.objects.link(co)

    tp_x, tp_y = _l2w(26.0, 213.0, ang, 0.0, -9.0)
    return {
        "canteens": built,
        "teleport": {"name": "百味轩(一食堂)", "pos": [round(tp_x, 2), round(tp_y, 2), 2.18], "yaw": round(ang + math.pi * 0.5, 4)},
    }
