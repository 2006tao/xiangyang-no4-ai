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

    # Inset blue waterproof roof membrane (+0.38m above total_h)
    roof_in = geom._inset_poly_miter(pts, 0.72) if hasattr(geom, "_inset_poly_miter") else pts
    rvs = [bm.verts.new((x, y, total_h + 0.38)) for x, y in roof_in]
    try:
        bm.faces.new(rvs).material_index = 5
    except ValueError:
        pass

    # 2. Perimeter Facade Curtain Wall, Stone Piers, Brick Accents & Parapet (leaving 1F south entrance OPEN!)
    n = len(pts)
    ca, sa = math.cos(ang), math.sin(ang)
    # Entrance portal center in world coords: south face midpoint near local (0, -hall_d*0.5)
    ent_wx, ent_wy = _l2w(cx, cy, ang, 0.0, -hall_d * 0.5)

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
            # Structural pier between bays (alternating cream stone & terracotta brick!)
            if b > 0:
                px = x1 + ux * (b * step) - nx * 0.22
                py = y1 + uy * (b * step) - ny * 0.22
                p_mi = 1 if b % 3 == 1 else 0
                geom.add_box(bm, px, py, total_h * 0.5, 0.54, 0.58, total_h, mat_idx=p_mi, rot_z=eang)

            bay_clear = max(0.8, step - 0.54)
            # Check if this bay is right at the main south entrance walk-in doorway
            is_ent_bay = math.hypot(bx - ent_wx, by - ent_wy) < 4.5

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

    # 3. Grand South Entrance Canopy, Granite Stairs, Outdoor Terrace & 3D Signage!
    ey = -hall_d * 0.5
    # Broad stepped granite entrance plaza connecting canteen smoothly toward CampusRoad_CanteenFrontAve
    _lbox(bm, cx, cy, ang, 0.0, ey - 3.6, 0.08, hall_w * 0.85, 7.6, 0.16, 16)
    for st_i in range(3):
        st_z = 0.16 + st_i * 0.11
        _lbox(bm, cx, cy, ang, 0.0, ey - 2.2 + st_i * 0.42, st_z, 13.8 - st_i * 0.4, 0.55, 0.12, 2)
    # Cantilevered steel-and-glass rain canopy at z=4.35m supported by twin granite-base piers
    _lbox(bm, cx, cy, ang, 0.0, ey - 2.4, 4.35, 14.6, 4.8, 0.34, 3)
    _lbox(bm, cx, cy, ang, 0.0, ey - 2.4, 4.54, 14.0, 4.2, 0.04, 4)
    _lbox(bm, cx, cy, ang, 0.0, ey - 2.4, 4.16, 13.8, 0.32, 0.04, 9)  # warm underside entrance LED strip
    for px_c in (-6.2, 6.2):
        _lbox(bm, cx, cy, ang, px_c, ey - 4.1, 2.25, 0.48, 0.48, 4.20, 2)
        _lbox(bm, cx, cy, ang, px_c, ey - 4.1, 0.45, 0.66, 0.66, 0.62, 14)
    # Bronze-framed white marble fascia plaque above entrance canopy for 3D canteen name!
    _lbox(bm, cx, cy, ang, 0.0, ey - 4.82, 4.72, 10.6, 0.12, 1.55, 17)
    _lbox(bm, cx, cy, ang, 0.0, ey - 4.86, 5.52, 10.9, 0.18, 0.10, 14)
    _lbox(bm, cx, cy, ang, 0.0, ey - 4.86, 3.92, 10.9, 0.18, 0.10, 14)

    tx, ty = _l2w(cx, cy, ang, 0.0, ey - 4.92)
    t_main = geom.create_3d_text(f"Sign_{name}_Main", sign_title, tx, ty, 4.88, 1.05, ang, mats["crimson_metal"], col, extrude=0.032)
    t_main.data.space_character = 1.15
    t_sub = geom.create_3d_text(f"Sign_{name}_Sub", sub_title, tx, ty, 4.18, 0.42, ang, mats["gold_metal"], col, extrude=0.020)
    t_sub.data.space_character = 1.12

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


def build_canteens(osm_data, mats):
    """Build bespoke landmark 百味轩（一食堂） and 思味轩（二食堂） with walkable dining halls."""
    col = geom.get_collection("Campus_Canteens")
    cmats = {
        "tile": _make_canteen_tile_mat(),
        "menu": _make_menu_lightbox_mat(),
        "glass": _make_clear_canteen_glass(),
        "led_warm": _make_mat("canteen_led_3500k", (1.0, 0.94, 0.82), rough=0.2, emit_col=(1.0, 0.92, 0.76), emit_str=16.0),
        "stool_orange": _make_mat("canteen_stool_orange", (0.78, 0.34, 0.08), rough=0.35, coat=0.25),
        "stool_blue": _make_mat("canteen_stool_blue", (0.12, 0.38, 0.68), rough=0.35, coat=0.25),
        "table_oak": _make_mat("canteen_table_oak", (0.68, 0.52, 0.32), rough=0.34, coat=0.20),
        "solar_pv": _make_mat("canteen_solar_pv", (0.04, 0.08, 0.16), rough=0.14, metal=0.35, coat=0.65),
    }

    bldg_map = {b["id"]: b for b in osm_data.get("campusBuildings", []) if b["id"] in (823115634, 823115635)}
    ang = 0.149
    built = []

    if 823115634 in bldg_map:
        pts1 = geom.poly_osm_to_bl(bldg_map[823115634]["points"])
        _build_single_canteen(
            "Baiweixuan", "百  味  轩", "第一食堂 · DINING HALL I",
            pts1, 26.0, 213.0, ang, 38.0, 26.0, mats, cmats, col,
        )
        built.append("百味轩（一食堂）")

    if 823115635 in bldg_map:
        pts2 = geom.poly_osm_to_bl(bldg_map[823115635]["points"])
        _build_single_canteen(
            "Siweixuan", "思  味  轩", "第二食堂 · DINING HALL II",
            pts2, 68.0, 224.0, ang, 28.0, 24.0, mats, cmats, col,
        )
        built.append("思味轩（二食堂）")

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
