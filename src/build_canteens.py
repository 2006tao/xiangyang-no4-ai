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
    """Build one complete 1:1 aerial-matched 3-story landmark canteen with open walkable 1F dining hall:
    - Baiweixuan (step_27_shot_4.png): stepped 3F glass setback + open terracotta-tiled roof dining terrace
      with tables/planters/railings, crisp white 2F fascia + angled recessed `百味轩` niche, 1F thick cantilevered
      L-shaped white portal frame with 3 vertical slots, steel-glass east awning & exterior zig-zag staircase!
    - Siweixuan (step_16_shot_4.png): full-roof 6x9 white-ribbed sky-blue waterproof/skylight grid + dense
      white vertical-bar rooftop safety rail, modernist asymmetric white-stone facade (left 65% double-height
      dark-framed glass curtain wall, right 35% clean solid white wall with bold red `思味轩`), 1F projecting
      horizontal white canopy topped by continuous louvered white equipment parapet & spherical plaza bollards!
    """
    pts = geom.ensure_ccw(pts_xy)
    is_bai = (name == "Baiweixuan")
    is_si = (name == "Siweixuan")
    floors = 3
    fl_h = 4.20
    total_h = floors * fl_h  # 12.60m
    floor_z = 0.48           # stepped granite plinth height

    # Material palette:
    # 0=stucco_cream, 1=terracotta_red, 2=granite_grey, 3=dark_metal, 4=canteen_glass,
    # 5=roof_blue_waterproof, 6=canteen_tile, 7=wood_slat, 8=steel_brushed,
    # 9=led_warm, 10=menu_lightbox, 11=stool_orange, 12=stool_blue, 13=table_oak,
    # 14=bronze_metal, 15=crimson_metal, 16=paver_plaza, 17=white_marble, 18=solar_pv,
    # 19=terrace_tile, 20=hedge_olive
    terrace_tile = _make_mat("canteen_terrace_tile", (0.56, 0.36, 0.27), rough=0.72)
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
        terrace_tile,
        mats.get("hedge_olive", mats["lawn_grass"]),
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    ca, sa = math.cos(ang), math.sin(ang)

    def _w2l(wx, wy):
        dx, dy = wx - cx, wy - cy
        return dx * ca + dy * sa, -dx * sa + dy * ca

    # For Baiweixuan, 3F sets back cleanly to a straight south edge at ly=-11.4 (deduped vertices -> ZERO concave roof sliver!)
    pts_3f = []
    if is_bai:
        for wx, wy in pts:
            lx, ly = _w2l(wx, wy)
            if lx > -18.2 and ly < -11.4:
                ly = -11.4
            wp = _l2w(cx, cy, ang, lx, ly)
            if not pts_3f or math.hypot(wp[0] - pts_3f[-1][0], wp[1] - pts_3f[-1][1]) > 0.35:
                pts_3f.append(wp)
        if len(pts_3f) > 2 and math.hypot(pts_3f[0][0] - pts_3f[-1][0], pts_3f[0][1] - pts_3f[-1][1]) < 0.35:
            pts_3f.pop()
    else:
        pts_3f = list(pts)

    # 1. Ground slab + 2F + 3F Terrace/Floor + Roof structural slabs matching exact OSM polygon!
    for z_slab, thick, top_mi, slab_pts in (
        (0.0, floor_z, 6, pts),                  # 1F dining hall tiled floor
        (fl_h, 0.34, 0, pts),                    # 2F floor slab
        (2 * fl_h, 0.34, 19 if is_bai else 0, pts),  # 3F slab (warm terracotta open terrace on Baiweixuan!)
        (total_h, 0.32, 0, pts_3f),              # Roof deck slab (setback on Baiweixuan)
    ):
        bvs = [bm.verts.new((x, y, z_slab)) for x, y in slab_pts]
        tvs = [bm.verts.new((x, y, z_slab + thick)) for x, y in slab_pts]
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
        ns = len(slab_pts)
        for i in range(ns):
            j = (i + 1) % ns
            try:
                fs = bm.faces.new((bvs[i], bvs[j], tvs[j], tvs[i]))
                fs.material_index = 2 if z_slab == 0.0 else 0
            except ValueError:
                pass

    # Inset sky-blue waterproof/skylight roof membrane + crisp white structural grid ribs (step_16_shot_4.png!)
    roof_in = geom._inset_poly_miter(pts_3f, 0.68) if hasattr(geom, "_inset_poly_miter") else pts_3f
    rvs = [bm.verts.new((x, y, total_h + 0.38)) for x, y in roof_in]
    try:
        bm.faces.new(rvs).material_index = 5
    except ValueError:
        pass
    if is_si:
        # Siweixuan iconic full-roof 6x9 white-ribbed sky-blue skylight/waterproof grid (`step_16_shot_4.png`)!
        lx_min_r, lx_max_r = -11.5, 21.2
        ly_min_r, ly_max_r = -16.2, 21.6
        for gx_i in range(8):
            gx_r = lx_min_r + gx_i * (lx_max_r - lx_min_r) / 7.0
            _lbox(bm, cx, cy, ang, gx_r, 0.5 * (ly_min_r + ly_max_r), total_h + 0.45, 0.22, ly_max_r - ly_min_r, 0.16, 17)
        for gy_i in range(9):
            gy_r = ly_min_r + gy_i * (ly_max_r - ly_min_r) / 8.0
            _lbox(bm, cx, cy, ang, 0.5 * (lx_min_r + lx_max_r), gy_r, total_h + 0.45, lx_max_r - lx_min_r, 0.22, 0.16, 17)
        # Subtle brushed-steel rooftop exhaust cowls on corners (zero bright green cubes!)
        for vx_g, vy_g in ((20.6, -15.4), (20.6, 5.5), (-10.6, -15.4)):
            _lbox(bm, cx, cy, ang, vx_g, vy_g, total_h + 0.66, 0.52, 0.52, 0.42, 8)
    else:
        for gx_r in range(-int(hall_w * 0.42), int(hall_w * 0.42) + 1, 5):
            _lbox(bm, cx, cy, ang, float(gx_r), 3.8, total_h + 0.44, 0.18, 29.0, 0.14, 17)
        for gy_r in range(-10, 19, 5):
            _lbox(bm, cx, cy, ang, 0.0, float(gy_r), total_h + 0.44, hall_w * 0.84, 0.18, 0.14, 17)

    # 2. Perimeter Facade Curtain Wall, Clean White Modernist Stone & Parapet!
    n = len(pts)
    ex_f, ey_f = front_ent if front_ent is not None else (0.0, -hall_d * 0.5)
    ent_wx, ent_wy = _l2w(cx, cy, ang, ex_f, ey_f)
    side_doors = side_doors or []

    # Roof parapets & dense vertical-bar white rooftop safety railings around roof polygon (`pts_3f`)
    n_rf = len(pts_3f)
    for i in range(n_rf):
        x1, y1 = pts_3f[i]
        x2, y2 = pts_3f[(i + 1) % n_rf]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < 0.8:
            continue
        eang = math.atan2(dy, dx)
        ux, uy = dx / elen, dy / elen
        nx, ny = dy / elen, -dx / elen
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        par_h = 1.05 if is_si else 0.90
        geom.add_box(bm, mx - nx * 0.24, my - ny * 0.24, total_h + par_h * 0.5 + 0.26, elen + 0.12, 0.44, par_h, mat_idx=17 if is_si else 0, rot_z=eang)
        geom.add_box(bm, mx - nx * 0.24, my - ny * 0.24, total_h + par_h + 0.30, elen + 0.22, 0.56, 0.10, mat_idx=2, rot_z=eang)
        if elen >= 4.0:
            # Dense white vertical picket rooftop guardrails (`step_16_shot_4.png`!)
            zr_top = total_h + par_h + 1.18
            zr_bot = total_h + par_h + 0.40
            geom.add_box(bm, mx - nx * 0.24, my - ny * 0.24, zr_top, elen - 0.08, 0.055, 0.055, mat_idx=17, rot_z=eang)
            geom.add_box(bm, mx - nx * 0.24, my - ny * 0.24, zr_bot, elen - 0.08, 0.045, 0.045, mat_idx=17, rot_z=eang)
            p_step = 0.28 if is_si else 0.55
            n_rp = max(2, int(round(elen / p_step)))
            for rpi in range(n_rp + 1):
                rpx = x1 + ux * (elen * rpi / n_rp) - nx * 0.24
                rpy = y1 + uy * (elen * rpi / n_rp) - ny * 0.24
                geom.add_box(bm, rpx, rpy, 0.5 * (zr_bot + zr_top), 0.032, 0.032, zr_top - zr_bot, mat_idx=17, rot_z=eang)

    # Perimeter walls per OSM edge (custom 1:1 treatment for main South fronts of Baiweixuan & Siweixuan!)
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
        lx1, ly1 = _w2l(x1, y1)
        lx2, ly2 = _w2l(x2, y2)
        lmx, lmy = 0.5 * (lx1 + lx2), 0.5 * (ly1 + ly2)

        # Detect the hero South main facade edge (Baiweixuan v11->v12 at ly=-20.08; Siweixuan v02->v03 at ly=-17.10)
        is_bai_front = is_bai and abs(ly1 + 20.08) < 0.8 and abs(ly2 + 20.08) < 0.8 and elen > 20.0
        is_si_front = is_si and abs(ly1 + 17.10) < 0.8 and abs(ly2 + 17.10) < 0.8 and elen > 20.0
        if is_bai_front or is_si_front:
            continue  # Built with 1:1 bespoke modernist geometry in Section 3 below!

        # For Baiweixuan, edges south of ly=-11.4 on the main east block only rise 2 floors (terrace level 8.4m)
        edge_floors = 2 if (is_bai and lmx > -18.2 and max(ly1, ly2) < -11.6) else floors
        edge_h = edge_floors * fl_h
        # Clean modernist pale stone corner pier (NO brown brick strips!)
        geom.add_box(bm, x1 - nx * 0.30, y1 - ny * 0.30, edge_h * 0.5, 0.68, 0.68, edge_h, mat_idx=17 if is_si else 0, rot_z=eang)

        nbays = max(1, int(round(elen / 4.2)))
        step = elen / nbays
        for b in range(nbays):
            bs = (b + 0.5) * step
            bx = x1 + ux * bs
            by = y1 + uy * bs
            if b > 0:
                px = x1 + ux * (b * step) - nx * 0.22
                py = y1 + uy * (b * step) - ny * 0.22
                in_portal = (
                    math.hypot(px - ent_wx, py - ent_wy) < 1.35
                    or any(math.hypot(px - sd["pos"][0], py - sd["pos"][1]) < 1.25 for sd in side_doors)
                )
                pier_mi = 17 if is_si else 0
                if in_portal:
                    geom.add_box(bm, px, py, fl_h + (edge_h - fl_h) * 0.5, 0.46, 0.54, max(0.2, edge_h - fl_h), mat_idx=pier_mi, rot_z=eang)
                else:
                    geom.add_box(bm, px, py, edge_h * 0.5, 0.46, 0.54, edge_h, mat_idx=pier_mi, rot_z=eang)

            bay_clear = max(0.8, step - 0.48)
            is_ent_bay = (
                math.hypot(bx - ent_wx, by - ent_wy) < 3.8
                or any(math.hypot(bx - sd["pos"][0], by - sd["pos"][1]) < sd.get("bay_r", 4.2) for sd in side_doors)
            )

            for fl in range(edge_floors):
                zb = fl * fl_h + (floor_z if fl == 0 else 0.34)
                zt = (fl + 1) * fl_h
                geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zt - 0.24, step + 0.06, 0.46, 0.48, mat_idx=17 if is_si else 0, rot_z=eang)
                if fl == 0 and is_ent_bay:
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 2.55, bay_clear, 0.10, 0.08, mat_idx=3, rot_z=eang)
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 3.05, bay_clear - 0.06, 0.03, 0.90, mat_idx=4, rot_z=eang)
                else:
                    if fl > 0:
                        # Sleek white/cream stone sill spandrel (NO brown brick strips!)
                        geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 0.32, bay_clear + 0.04, 0.24, 0.64, mat_idx=17 if is_si else 0, rot_z=eang)
                        win_zb = zb + 0.64
                    else:
                        geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, zb + 0.18, bay_clear + 0.04, 0.26, 0.36, mat_idx=2, rot_z=eang)
                        win_zb = zb + 0.36
                    win_h = max(0.6, (zt - 0.48) - win_zb)
                    win_zc = win_zb + win_h * 0.5
                    for m_off in (-bay_clear * 0.25, 0.0, bay_clear * 0.25):
                        geom.add_box(bm, bx + ux * m_off - nx * 0.18, by + uy * m_off - ny * 0.18, win_zc, 0.065, 0.14, win_h, mat_idx=3, rot_z=eang)
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, win_zb + win_h * 0.72, bay_clear, 0.12, 0.06, mat_idx=3, rot_z=eang)
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, win_zc, bay_clear - 0.04, 0.025, win_h - 0.04, mat_idx=4, rot_z=eang)

    # 3. BESPOKE 1:1 HERO SOUTH FACADES, TERRACES, STAIRCASE & SIGNAGE!
    ex, ey = ex_f, ey_f
    if is_bai:
        # ── 百味轩 (step_27_shot_4.png): 1:1 Stepped 2-Tier Modernist Facade + 3F Rooftop Dining Terrace + East Exterior Staircase! ──
        # Corner piers at lx=-17.71 and lx=+14.68 (up to 2F top z=8.74)
        _lbox(bm, cx, cy, ang, -17.45, ey + 0.26, 4.37, 0.62, 0.62, 8.74, 0)
        _lbox(bm, cx, cy, ang,  14.40, ey + 0.26, 4.37, 0.68, 0.68, 8.74, 0)

        # Broad continuous granite entrance terrace & 3 flush grounded steps + striped granite forecourt plaza + curbed east courtyard link!
        _lbox(bm, cx, cy, ang, -1.5, ey - 8.2, 0.055, 39.0, 16.8, 0.11, 16)
        _lbox(bm, cx, cy, ang, -1.5, ey - 18.8, 0.045, 18.0, 8.0, 0.09, 16)
        # Paved granite landing apron & curb beneath the east exterior staircase (ZERO steps landing in grass/shrubs!)
        _lbox(bm, cx, cy, ang, 22.8, ey - 0.8, 0.060, 16.8, 8.6, 0.12, 16)
        _lbox(bm, cx, cy, ang, 18.0, ey - 9.8, 0.075, 0.28, 12.6, 0.15, 2)
        for st_x in (-15.0, -7.8, -0.6, 6.6, 13.8):
            _lbox(bm, cx, cy, ang, st_x, ey - 9.2, 0.064, 1.35, 13.8, 0.096, 2)
        # Trim far-left steps cleanly inside south facade (-17.1..+14.8 -> ZERO rotunda corner clip!)
        for st_h, st_d in ((0.22, 3.10), (0.35, 2.55), (floor_z, 2.00)):
            _lbox(bm, cx, cy, ang, -1.15, ey + 0.16 - st_d * 0.5, st_h * 0.5, 31.9, st_d, st_h, 2)

        # 1F Left connecting storefront bay (lx=-17.0..-10.6) + projecting steel-glass canopy (`step_27_shot_4.png` left!)
        _lbox(bm, cx, cy, ang, -13.8, ey + 0.22, floor_z + 1.85, 6.4, 0.03, 3.65, 4)
        for mx_l in (-16.8, -15.2, -13.6, -12.0, -10.8):
            _lbox(bm, cx, cy, ang, mx_l, ey + 0.22, floor_z + 1.85, 0.07, 0.14, 3.70, 3)
        _lbox(bm, cx, cy, ang, -14.0, ey - 1.35, 3.88, 6.6, 2.9, 0.08, 4)
        for tx_a in (-16.8, -15.0, -13.2, -11.4):
            _lbox(bm, cx, cy, ang, tx_a, ey - 1.35, 3.83, 0.08, 2.95, 0.10, 3)

        # 1F Iconic Thick Cantilevered L-Shaped White Stone Portal Frame (`step_27_shot_4.png` center!)
        # Heavy left vertical stone pier extruded SOLIDLY down to z=-0.25m (ZERO hovering undercut seam!)
        _lbox(bm, cx, cy, ang, -9.95, ey - 0.95, 2.50, 1.65, 2.30, 5.50, 0)
        # Thick cantilevered top white portal canopy slab + parapet fascia (lx=-10.8..+14.1, ly=ey-2.10..ey+0.25)
        _lbox(bm, cx, cy, ang,  1.65, ey - 0.92, 4.58, 24.90, 2.38, 1.34, 0)
        _lbox(bm, cx, cy, ang,  1.65, ey - 2.08, 5.28, 24.96, 0.16, 0.10, 2)
        # Left 1F solid white service wall split around 3 TRUE RECESSED dark vertical window slits (NOT protruding grey bars!)
        _lbox(bm, cx, cy, ang, -6.35, ey + 0.34, floor_z + 1.72, 5.55, 0.16, 3.44, 3)  # recessed dark backing
        for seg_x0, seg_x1 in ((-9.15, -7.80), (-7.56, -6.68), (-6.44, -5.56), (-5.32, -3.55)):
            _lbox(bm, cx, cy, ang, 0.5 * (seg_x0 + seg_x1), ey + 0.08, floor_z + 1.72, seg_x1 - seg_x0, 0.38, 3.44, 0)
        # Right 1F continuous recessed dark-framed glass storefront & multiple paired entrance doors (lx=-3.5..+14.1)!
        # Keeps central entrance lx in [-3.1..+1.8] WIDE OPEN for effortless WebGL walkability!
        _lbox(bm, cx, cy, ang,  5.30, ey + 0.18, floor_z + 2.55, 17.6, 0.12, 0.09, 3)
        _lbox(bm, cx, cy, ang,  5.30, ey + 0.18, floor_z + 3.04, 17.5, 0.03, 0.88, 4)
        for sgn_d, dx_j in ((-1.0, -3.15), (1.0, 1.85)):
            _lbox(bm, cx, cy, ang, dx_j, ey + 0.18, floor_z + 1.28, 0.10, 0.14, 2.55, 3)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.25, 0.05, 1.00, 2.46, 4)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.25, 0.07, 1.02, 0.06, 3)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.12, 0.09, 0.74, 0.04, 8)
        # Right glazed multi-door storefront bays (lx=+1.95..+14.10) with crisp horizontal push-bars & vertical mullions
        _lbox(bm, cx, cy, ang, 8.02, ey + 0.18, floor_z + 1.28, 12.1, 0.03, 2.48, 4)
        for mx_r in (2.0, 3.5, 5.0, 6.5, 8.0, 9.5, 11.0, 12.5, 14.0):
            _lbox(bm, cx, cy, ang, mx_r, ey + 0.18, floor_z + 1.28, 0.08, 0.14, 2.56, 3)
        for pb_x in (6.5, 8.75, 11.0, 13.25):
            _lbox(bm, cx, cy, ang, pb_x, ey + 0.08, floor_z + 1.08, 1.10, 0.06, 0.045, 8)

        # 2F Clean White Horizontal Stone Fascia + Left Ribbon Windows + Right Recessed `百味轩` Wall Niche!
        # Continuous 2F upper parapet fascia band (z=7.45..8.78) & lower sill band (z=4.20..5.35)
        _lbox(bm, cx, cy, ang, -1.5, ey + 0.12, 8.12, 32.5, 0.56, 1.34, 0)
        _lbox(bm, cx, cy, ang, -1.5, ey + 0.18, 4.92, 32.4, 0.44, 0.90, 0)
        # Left-Center 2F recessed dark-framed ribbon windows (lx=-17.1..+5.4, z=5.35..7.45)
        _lbox(bm, cx, cy, ang, -5.85, ey + 0.24, 6.40, 22.5, 0.03, 2.10, 4)
        for wx_2 in (-17.0, -14.2, -11.4, -8.6, -5.8, -3.0, -0.2, 2.6, 5.4):
            _lbox(bm, cx, cy, ang, wx_2, ey + 0.18, 6.40, 0.34, 0.42, 2.16, 0)
            if wx_2 < 5.0:
                _lbox(bm, cx, cy, ang, wx_2 + 1.4, ey + 0.24, 6.40, 0.065, 0.12, 2.10, 3)
        _lbox(bm, cx, cy, ang, -5.85, ey + 0.24, 6.85, 22.5, 0.10, 0.06, 3)
        # Proud dark charcoal LED header band mounted FLUSH on the front of the cantilevered 1F white portal fascia
        # directly beneath '百味轩' (ly=ey-2.16 sits proud of the ey-2.11 canopy face — 1:1 to media_1798523477665_9f379ecc.jpg!)
        _lbox(bm, cx, cy, ang, 8.6, ey - 2.18, 4.62, 11.4, 0.16, 0.88, 3)
        # Bold crimson welcome carpet runner flush across all 3 granite entry steps beside east stair bay!
        for rc_y, rc_d, rc_z in ((-0.75, 1.95, 0.49), (-2.05, 0.65, 0.365), (-2.68, 0.62, 0.235)):
            _lbox(bm, cx, cy, ang, 13.4, ey + rc_y, rc_z, 1.72, rc_d, 0.03, 15)
        # Right 2F Solid White Recessed Signboard Wall Niche (lx=+5.4..+14.5, z=4.80..7.65) with bold red `百味轩`!
        _lbox(bm, cx, cy, ang, 10.0, ey + 0.30, 6.38, 9.1, 0.42, 3.10, 17)
        _lbox(bm, cx, cy, ang, 14.32, ey + 0.12, 6.38, 0.62, 0.56, 3.10, 0)
        _lbox(bm, cx, cy, ang,  5.62, ey + 0.12, 6.38, 0.46, 0.56, 3.10, 0)
        tx, ty = _l2w(cx, cy, ang, 10.0, ey + 0.04)
        # Bold 1:1 calligraphy scale spanning ~68% of the white niche per `step_27_shot_4.png`!
        t_main = geom.create_3d_text(f"Sign_{name}_Main", sign_title, tx, ty, 6.45, 2.85, ang, mats["crimson_metal"], col, extrude=0.055)
        t_main.data.space_character = 1.22

        # 3F Setback Glass Curtain Wall spanning cleanly across full width (lx=-17.5..+30.6, ly=-11.4, z=8.74..12.60)
        _lbox(bm, cx, cy, ang,  6.5, -11.4, 12.26, 48.2, 0.46, 0.72, 0)
        _lbox(bm, cx, cy, ang,  6.5, -11.4, 10.48, 47.8, 0.03, 3.45, 4)
        for px_3 in range(-17, 31, 4):
            _lbox(bm, cx, cy, ang, float(px_3), -11.4, 10.48, 0.34, 0.42, 3.55, 0)
            if px_3 < 28:
                _lbox(bm, cx, cy, ang, float(px_3) + 2.0, -11.4, 10.48, 0.065, 0.14, 3.48, 3)
        _lbox(bm, cx, cy, ang,  6.5, -11.4, 11.20, 47.8, 0.12, 0.07, 3)
        # Continuous 3F Terrace Glass-and-Steel Perimeter Balustrade around BOTH main terrace AND east open terrace deck!
        tz_d = 8.74
        _lbox(bm, cx, cy, ang, -1.5, ey + 0.12, tz_d + 0.56, 32.4, 0.035, 1.08, 4)
        _lbox(bm, cx, cy, ang, -1.5, ey + 0.12, tz_d + 1.12, 32.5, 0.08, 0.065, 8)
        for bx_r in range(-17, 16, 2):
            _lbox(bm, cx, cy, ang, float(bx_r), ey + 0.12, tz_d + 0.56, 0.055, 0.055, 1.12, 8)
        # East open terrace perimeter glass balustrade (lx=+14.55..+30.6 along ly=-16.07, leaving stair opening lx=15.6..17.8!)
        _lbox(bm, cx, cy, ang, 14.55, -18.08, tz_d + 0.56, 0.035, 4.0, 1.08, 4)
        _lbox(bm, cx, cy, ang, 14.55, -18.08, tz_d + 1.12, 0.08, 4.1, 0.065, 8)
        _lbox(bm, cx, cy, ang, 24.3, -16.12, tz_d + 0.56, 12.6, 0.035, 1.08, 4)
        _lbox(bm, cx, cy, ang, 24.3, -16.12, tz_d + 1.12, 12.7, 0.08, 0.065, 8)
        for bx_e in (18.2, 20.4, 22.6, 24.8, 27.0, 29.2, 30.5):
            _lbox(bm, cx, cy, ang, bx_e, -16.12, tz_d + 0.56, 0.055, 0.055, 1.12, 8)
        # Organic rounded shrub clusters inside planter troughs & terracotta pots (ZERO Minecraft green cubes!)
        def _add_bush_puff(lx_b, ly_b, lz_b, rx, ry, rz):
            wx_b, wy_b = _l2w(cx, cy, ang, lx_b, ly_b)
            for dx_p, dy_p, dz_p, sr in ((0.0, 0.0, 0.0, 1.0), (-0.28 * rx, 0.14 * ry, -0.05, 0.78), (0.30 * rx, -0.12 * ry, -0.06, 0.76)):
                ret_p = bmesh.ops.create_icosphere(
                    bm, subdivisions=2, radius=1.0,
                    matrix=Matrix.Translation((wx_b + dx_p, wy_b + dy_p, lz_b + dz_p)) @ Matrix.Diagonal((rx * sr, ry * sr, rz * sr, 1.0)),
                )
                vs_p = set(ret_p["verts"])
                for f in bm.faces:
                    if all(v in vs_p for v in f.verts):
                        f.material_index = 20
                        f.smooth = True
        for pl_x in range(-16, 15, 3):
            _lbox(bm, cx, cy, ang, float(pl_x), ey + 0.56, tz_d + 0.22, 2.55, 0.56, 0.44, 2)
            # Clean trimmed continuous rectangular boxwood hedgerow inside each planter trough (matches step_27_shot_4.png 00:32!)
            _lbox(bm, cx, cy, ang, float(pl_x), ey + 0.56, tz_d + 0.56, 2.40, 0.44, 0.36, 20)
            _lbox(bm, cx, cy, ang, float(pl_x), ey + 0.56, tz_d + 0.76, 2.26, 0.36, 0.08, 20)
        # Outdoor Terrace Wooden Cafe/Picnic Tables along 3F glass wall + Round Bistro Tables + Rounded Potted Plants!
        for ti_x in range(-14, 13, 2):
            _lbox(bm, cx, cy, ang, float(ti_x), -12.45, tz_d + 0.74, 1.10, 0.72, 0.05, 13)
            _lbox(bm, cx, cy, ang, float(ti_x), -12.45, tz_d + 0.36, 0.08, 0.58, 0.72, 3)
            for sb_y in (-11.95, -12.95):
                _lbox(bm, cx, cy, ang, float(ti_x), sb_y, tz_d + 0.44, 1.04, 0.26, 0.04, 7)
        for pt_x in (-12.5, -8.5, -4.5, -0.5, 3.5, 7.5):
            # Tapered cylindrical terracotta planter pot + organic rounded ornamental shrub
            wx_p, wy_p = _l2w(cx, cy, ang, pt_x, -14.6)
            ret_pot = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.22, radius2=0.30, depth=0.50,
                                            matrix=Matrix.Translation((wx_p, wy_p, tz_d + 0.25)))
            vs_pot = set(ret_pot["verts"])
            for f in bm.faces:
                if all(v in vs_pot for v in f.verts):
                    f.material_index = 1; f.smooth = True
            _add_bush_puff(pt_x, -14.6, tz_d + 0.76, 0.42, 0.40, 0.38)
        for rb_x, rb_y in ((-3.5, -17.0), (1.0, -17.2), (5.5, -17.0), (9.8, -17.1), (20.5, -13.8), (25.5, -13.8)):
            _lbox(bm, cx, cy, ang, rb_x, rb_y, tz_d + 0.74, 0.88, 0.88, 0.04, 2)
            _lbox(bm, cx, cy, ang, rb_x, rb_y, tz_d + 0.36, 0.08, 0.08, 0.72, 3)
            for ch_dx in (-0.65, 0.65):
                _lbox(bm, cx, cy, ang, rb_x + ch_dx, rb_y, tz_d + 0.45, 0.38, 0.38, 0.04, 3)

        # Far-right East Side Steel-Glass Canopy + 1:1 Structurally Grounded Exterior Concrete Switchback Grand Staircase (`step_27_shot_4.png`!)
        _lbox(bm, cx, cy, ang, 16.5, -18.2, 4.18, 3.8, 3.8, 0.08, 4)
        for sa_y in (-19.8, -18.6, -17.4, -16.4):
            _lbox(bm, cx, cy, ang, 16.5, sa_y, 4.12, 3.85, 0.09, 0.12, 3)
        # Tall iconic white rectangular architectural portal frame enclosing the open 3-story exterior stair bay (1:1 to real photo!)
        _lbox(bm, cx, cy, ang, 14.85, -18.1, 6.25, 0.90, 4.30, 12.60, 0)  # Continuous full-height left/west white shear wall (ZERO unsupported roof gap!)
        _lbox(bm, cx, cy, ang, 25.95, -18.1, 6.25, 0.95, 4.30, 12.60, 0)  # Thick right/east monumental white pier
        _lbox(bm, cx, cy, ang, 20.40, -18.1, 12.22, 12.00, 4.30, 0.72, 0)  # Top overhanging white cornice roof beam over open stair bay
        # Diagonal tension rods anchoring the cantilevered steel-glass canopy (`media_1798523477665_9f379ecc.jpg`!)
        for rod_y in (-19.5, -17.0):
            p_r0 = (*_l2w(cx, cy, ang, 14.6, rod_y), 5.65)
            p_r1 = (*_l2w(cx, cy, ang, 17.8, rod_y), 4.22)
            geom.add_cyl_along(bm, p_r0, p_r1, 0.045, segs=6, mat_idx=3)
        # Ground-level ADA wheelchair access ramp with stainless handrail tucked under Flight 1!
        _lbox(bm, cx, cy, ang, 20.5, -20.15, 0.36, 7.6, 1.05, 0.56, 0)
        _lbox(bm, cx, cy, ang, 20.5, -20.62, 1.08, 7.7, 0.06, 0.06, 8)
        for bx_ada in (16.8, 18.6, 20.5, 22.4, 24.2):
            _lbox(bm, cx, cy, ang, bx_ada, -20.62, 0.65, 0.045, 0.045, 0.92, 8)
        # Solid structural white concrete columns supporting 2F (z=4.20) & 3F (z=8.40) stair landings down to z=-0.25m!
        for col_sx, col_sy in ((15.4, -19.8), (25.6, -19.8), (25.6, -16.4)):
            _lbox(bm, cx, cy, ang, col_sx, col_sy, 4.15, 0.52, 0.52, 8.80, 0)
        # Intermediate 2F landing slab (lx=23.2..26.0) + 3F upper landing bridge (lx=15.0..18.2) with full glass guardrails!
        _lbox(bm, cx, cy, ang, 24.6, -18.1, 4.20, 3.0, 3.8, 0.34, 0)
        _lbox(bm, cx, cy, ang, 16.6, -18.1, 8.40, 3.4, 3.8, 0.34, 0)
        # Perimeter glass railings around 2F & 3F stair landings
        _lbox(bm, cx, cy, ang, 26.05, -18.1, 4.92, 0.04, 3.8, 1.10, 4)
        _lbox(bm, cx, cy, ang, 26.05, -18.1, 5.48, 0.08, 3.85, 0.06, 8)
        _lbox(bm, cx, cy, ang, 24.6, -19.95, 4.92, 3.0, 0.04, 1.10, 4)
        _lbox(bm, cx, cy, ang, 24.6, -19.95, 5.48, 3.05, 0.08, 0.06, 8)
        _lbox(bm, cx, cy, ang, 16.6, -19.95, 9.12, 3.4, 0.04, 1.10, 4)
        _lbox(bm, cx, cy, ang, 16.6, -19.95, 9.68, 3.45, 0.08, 0.06, 8)
        # Smooth continuous angled concrete stair carriage slabs + solid stringer cheek walls + sloped glass balustrades & stainless handrails!
        def _angled_stair_flight(x0_f, z0_f, x1_f, z1_f, ly_f, w_f, rail_side):
            dx_f, dz_f = x1_f - x0_f, z1_f - z0_f
            flen = math.hypot(dx_f, dz_f)
            pitch = -math.atan2(dz_f, dx_f)
            mx_f, mz_f = 0.5 * (x0_f + x1_f), 0.5 * (z0_f + z1_f)
            def _sbox(off_y, off_z, sx_b, sy_b, sz_b, mi_b):
                wx_f, wy_f = _l2w(cx, cy, ang, mx_f, ly_f + off_y)
                m_f = Matrix.Translation((wx_f, wy_f, mz_f + off_z)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
                ret_f = bmesh.ops.create_cube(bm, size=1.0, matrix=m_f @ Matrix.Diagonal((sx_b, sy_b, sz_b, 1.0)))
                vs_f = set(ret_f["verts"])
                for f in bm.faces:
                    if all(v in vs_f for v in f.verts):
                        f.material_index = mi_b
            # Smooth continuous structural white concrete carriage slab + dark granite top runner
            _sbox(0.0, -0.18, flen + 0.25, w_f, 0.34, 0)
            _sbox(0.0,  0.02, flen + 0.15, w_f - 0.14, 0.06, 2)
            # Crisp sloped white outer concrete stringer cheek beam + continuous frameless glass balustrade + stainless handrail!
            ry_o = rail_side * (w_f * 0.5 + 0.08)
            _sbox(ry_o, 0.18, flen + 0.25, 0.18, 0.72, 0)
            _sbox(ry_o, 0.88, flen + 0.20, 0.04, 0.74, 4)
            _sbox(ry_o, 1.26, flen + 0.25, 0.08, 0.065, 8)
            # Clean grounded flush horizontal steps sitting strictly ON TOP of the continuous angled slab
            n_st = 14
            for ti in range(n_st):
                ft = (ti + 0.5) / n_st
                _lbox(bm, cx, cy, ang, x0_f + ft * dx_f, ly_f, z0_f + ft * dz_f + 0.04, abs(dx_f) / n_st + 0.04, w_f - 0.12, 0.16, 2)
        # Flight 1 (1F plaza -> 2F landing) & Flight 2 (2F landing -> 3F terrace landing)
        _angled_stair_flight(15.6, floor_z, 23.4, 4.20, -19.0, 1.65, -1.0)
        _angled_stair_flight(23.4, 4.20, 18.0, 8.40, -17.2, 1.65,  1.0)

    elif is_si:
        # ── 思味轩 (step_16_shot_4.png): 1:1 Asymmetric Modernist White-Stone & Double-Height Glass + Louvered Canopy! ──
        _lbox(bm, cx, cy, ang, -9.18, ey + 0.26, total_h * 0.5, 0.68, 0.68, total_h, 17)
        _lbox(bm, cx, cy, ang, 21.68, ey + 0.26, total_h * 0.5, 0.72, 0.72, total_h, 17)

        # Broad clean stepped granite forecourt plaza + subtle stripe bands + white spherical bollards along east & south-east edge!
        _lbox(bm, cx, cy, ang,  6.2, ey - 8.8, 0.055, 32.4, 17.6, 0.11, 16)
        _lbox(bm, cx, cy, ang,  6.2, ey - 20.0, 0.045, 16.0, 7.0, 0.09, 16)
        _lbox(bm, cx, cy, ang, -9.85, ey - 8.8, 0.075, 0.26, 17.6, 0.15, 2)  # crisp granite plaza border curb
        for st_x in (-5.5, 2.0, 9.5, 17.0):
            _lbox(bm, cx, cy, ang, st_x, ey - 9.4, 0.064, 1.25, 14.4, 0.096, 2)
        bol_pts = [(21.8, ey - 1.5 - b_i * 1.95) for b_i in range(9)] + [(19.5 - b_i * 2.2, ey - 17.2) for b_i in range(6)]
        for bx_l, by_l in bol_pts:
            bx_s, by_s = _l2w(cx, cy, ang, bx_l, by_l)
            ret_b = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.23, matrix=Matrix.Translation((bx_s, by_s, 0.30)))
            vs_b = set(ret_b["verts"])
            for f in bm.faces:
                if all(v in vs_b for v in f.verts):
                    f.material_index = 17
                    f.smooth = True

        # Grounded continuous 3-step granite entrance threshold stairs (lx=-7.8..+17.2)
        for st_h, st_d in ((0.22, 2.50), (0.35, 1.95), (floor_z, 1.40)):
            _lbox(bm, cx, cy, ang, 4.7, ey + 0.16 - st_d * 0.5, st_h * 0.5, 25.0, st_d, st_h, 2)

        # 2F–3F Modernist Asymmetric Facade (`step_16_shot_4.png`!):
        _lbox(bm, cx, cy, ang, 6.26, ey + 0.16, 12.26, 31.6, 0.52, 1.24, 17)
        _lbox(bm, cx, cy, ang, 0.35, ey + 0.24, 8.04, 18.9, 0.03, 7.25, 4)
        _lbox(bm, cx, cy, ang, 0.35, ey + 0.18, 8.36, 19.0, 0.44, 0.52, 17)
        for px_s in (-9.0, -4.3, 0.4, 5.1, 9.8):
            _lbox(bm, cx, cy, ang, px_s, ey + 0.18, 8.04, 0.44, 0.48, 7.30, 17)
            if px_s < 9.5:
                for dm in (1.18, 2.35, 3.52):
                    _lbox(bm, cx, cy, ang, px_s + dm, ey + 0.24, 8.04, 0.065, 0.14, 7.25, 3)
        for hz_s in (6.15, 7.20, 9.90, 10.95):
            _lbox(bm, cx, cy, ang, 0.35, ey + 0.24, hz_s, 18.9, 0.12, 0.06, 3)
        # Right 35% solid white dry-hung stone wall with BOLD 1:1 scale red calligraphy `思味轩` (`step_16_shot_4.png`!)
        _lbox(bm, cx, cy, ang, 15.9, ey + 0.18, 8.40, 12.1, 0.52, 8.40, 17)
        tx, ty = _l2w(cx, cy, ang, 15.9, ey - 0.12)
        t_main = geom.create_3d_text(f"Sign_{name}_Main", sign_title, tx, ty, 9.65, 3.15, ang, mats["crimson_metal"], col, extrude=0.055)
        t_main.data.space_character = 1.24

        # 1F Projecting Horizontal White-Stone Entrance Canopy + Continuous Louvered White Equipment Parapet (`step_16_shot_4.png`!)
        # Left solid white return cheek wall & right return pier extruded SOLIDLY down to z=-0.25m (ZERO hovering gap over grass!)
        _lbox(bm, cx, cy, ang, -8.40, ey - 1.25, 2.285, 0.78, 3.00, 5.07, 17)
        _lbox(bm, cx, cy, ang,  4.10, ey - 1.25, 4.46, 25.60, 3.02, 0.72, 17)
        _lbox(bm, cx, cy, ang, 16.60, ey - 2.40, 2.285, 0.54, 0.54, 5.07, 17)
        # Signature continuous white vertical-slat louvered AC/equipment parapet along canopy top (z=4.82..6.12)!
        _lbox(bm, cx, cy, ang, 4.10, ey - 2.68, 6.10, 25.50, 0.09, 0.08, 17)
        _lbox(bm, cx, cy, ang, 4.10, ey - 2.68, 5.45, 25.50, 0.07, 0.06, 17)
        n_lv = 88
        for lvi in range(n_lv + 1):
            lvx = -8.60 + lvi * (25.40 / n_lv)
            _lbox(bm, cx, cy, ang, lvx, ey - 2.68, 5.46, 0.045, 0.08, 1.28, 17)
        for lve_x in (-8.60, 16.80):
            _lbox(bm, cx, cy, ang, lve_x, ey - 1.35, 5.46, 0.08, 2.65, 1.28, 17)
        # Left 1F solid white service wall split around 3 TRUE RECESSED dark vertical window slits!
        _lbox(bm, cx, cy, ang, -4.90, ey + 0.34, floor_z + 1.80, 6.20, 0.16, 3.60, 3)
        for seg_x0, seg_x1 in ((-8.02, -6.54), (-6.30, -5.32), (-5.08, -4.12), (-3.88, -1.78)):
            _lbox(bm, cx, cy, ang, 0.5 * (seg_x0 + seg_x1), ey + 0.08, floor_z + 1.80, seg_x1 - seg_x0, 0.38, 3.60, 17)
        # Right 1F wide glazed entrance storefront & double doors centered cleanly on front_ent (lx=+4.02, WIDE OPEN for walkability!)
        _lbox(bm, cx, cy, ang, 9.6, ey + 0.18, floor_z + 2.55, 22.8, 0.12, 0.09, 3)
        _lbox(bm, cx, cy, ang, 9.6, ey + 0.18, floor_z + 3.05, 22.6, 0.03, 0.90, 4)
        for sgn_d in (-1.0, 1.0):
            dx_j = ex + sgn_d * 2.20
            _lbox(bm, cx, cy, ang, dx_j, ey + 0.18, floor_z + 1.28, 0.10, 0.14, 2.55, 3)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.25, 0.05, 1.02, 2.46, 4)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.25, 0.07, 1.04, 0.06, 3)
            _lbox(bm, cx, cy, ang, dx_j - sgn_d * 0.08, ey - 0.34, floor_z + 1.12, 0.09, 0.76, 0.04, 8)
        # Left & right sidelight storefront glass spans flanking the open center portal
        for s0, s1 in ((-1.80, ex - 2.25), (ex + 2.25, 21.30)):
            sw = s1 - s0
            sc = 0.5 * (s0 + s1)
            _lbox(bm, cx, cy, ang, sc, ey + 0.18, floor_z + 1.28, sw, 0.03, 2.48, 4)
            n_m = max(2, int(round(sw / 1.8)))
            for mi_k in range(n_m + 1):
                _lbox(bm, cx, cy, ang, s0 + sw * mi_k / n_m, ey + 0.18, floor_z + 1.28, 0.075, 0.14, 2.55, 3)
    else:
        # Generic fallback
        tx, ty = _l2w(cx, cy, ang, ex, ey - 4.91)
        geom.create_3d_text(f"Sign_{name}_Main", sign_title, tx, ty, 4.94, 1.24, ang, mats["crimson_metal"], col, extrude=0.020)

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

    # 5. Rooftop Kitchen Exhaust Hoods & HVAC strictly north on setback/service deck (keeps Siweixuan blue 6x9 skylight & Baiweixuan 3F terrace 100% spotless!)
    rz = total_h + 0.40
    if is_si:
        # Compact NW corner kitchen exhaust duct matching `step_16_shot_4.png` top-left!
        _lbox(bm, cx, cy, ang, -16.5, 17.5, rz + 0.65, 5.2, 2.6, 1.3, 8)
        _lbox(bm, cx, cy, ang, -12.8, 17.5, rz + 0.55, 2.4, 1.1, 0.9, 8)
    else:
        for hx in (-12.0, 0.0, 12.0):
            _lbox(bm, cx, cy, ang, hx, 12.5, rz + 0.72, 2.4, 1.8, 1.4, 8)
            _lbox(bm, cx, cy, ang, hx, 12.5, rz + 1.65, 0.75, 0.75, 0.60, 3)
        for sx in range(-12, 13, 4):
            _lbox(bm, cx, cy, ang, float(sx), 4.0, rz + 0.52, 3.1, 1.7, 0.08, 18)
            _lbox(bm, cx, cy, ang, float(sx), 4.0, rz + 0.26, 2.8, 0.10, 0.48, 3)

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
    # Flush outer stone cheek piers sealing the 1F store neatly against the host dormitory's adjacent walls (zero vertical slit gap!)
    _lbox(bm, cx, cy, ang, bridge_side * (hw - 0.18), -hd - 0.85, ceil_z * 0.5, 0.88, 2.05, ceil_z + 0.12, 0)
    _lbox(bm, cx, cy, ang, -bridge_side * (hw + 0.65), hd - 0.22, ceil_z * 0.5, 1.55, 0.56, ceil_z + 0.12, 0)
    # Solid rear interior partition bay along Girls' store NW corner so outdoor bushes never show straight through the glass!
    if bridge_side < 0:
        _lbox(bm, cx, cy, ang, -11.5, hd - 0.22, floor_z + (ceil_z - floor_z) * 0.5, 12.6, 0.24, ceil_z - floor_z, 9)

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
    # Solid foundation plinth extending cleanly below grade (-0.18m..+0.20m) under flanking glass bays (zero undercut shadow!)
    _lbox(bm, cx, cy, ang, fx, 0.0, 0.01, 0.56, store_dep + 0.36, 0.42, 1)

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
    # Extra stocked north wall shelves on Girls' store far-side (thin backboard flush to north wall -> colorful snacks 100% visible!)
    if bridge_side < 0:
        for gx_n in (-14.2, -9.8, -5.2):
            _lbox(bm, cx, cy, ang, gx_n, hd - 0.44, floor_z + 0.82, 4.0, 0.08, 1.64, 9)   # thin backboard at north wall
            _lbox(bm, cx, cy, ang, gx_n, hd - 0.72, floor_z + 0.10, 4.0, 0.60, 0.20, 2)   # base kickplate
            for tier in range(4):
                tz = floor_z + 0.38 + tier * 0.36
                _lbox(bm, cx, cy, ang, gx_n, hd - 0.72, tz, 3.9, 0.54, 0.04, 6)
                for pk in range(5):
                    px_g = gx_n - 1.52 + pk * 0.76
                    _lbox(bm, cx, cy, ang, px_g, hd - 0.74, tz + 0.12, 0.62, 0.34, 0.22, (14, 15, 16, 13, 12)[(tier + pk) % 5])
        # Stocked perpendicular end-cap display rack facing straight toward the West entrance door!
        _lbox(bm, cx, cy, ang, -13.6, -1.15, floor_z + 0.82, 0.28, 1.02, 1.64, 9)
        for tier in range(4):
            tz = floor_z + 0.38 + tier * 0.36
            _lbox(bm, cx, cy, ang, -13.78, -1.15, tz, 0.36, 0.96, 0.04, 6)
            for pk in range(3):
                _lbox(bm, cx, cy, ang, -13.80, -1.46 + pk * 0.31, tz + 0.12, 0.28, 0.24, 0.20, (14, 15, 16)[(tier + pk) % 3])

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
            # Real individual beveled 3D transverse deck planks (3 planks per arch bay, 6mm physical shadow joints!)
            wx_s, wy_s = _l2w(cx, cy, ang, seg_cx, 0.0)
            deck_m = 19 if red_bridge_mat else 5
            mat_sub = Matrix.Translation((wx_s, wy_s, seg_cz - 0.072)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
            ret_sub = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_sub @ Matrix.Diagonal((seg_l + 0.04, br_w - 0.12, 0.07, 1.0)))
            vs_sub = set(ret_sub["verts"])
            for f in bm.faces:
                if all(v in vs_sub for v in f.verts):
                    f.material_index = 2
            n_pl = 3
            pl_step = seg_l / n_pl
            for pli in range(n_pl):
                p_off = -seg_l * 0.5 + (pli + 0.5) * pl_step
                px_pl = seg_cx + bridge_side * p_off * math.cos(pitch)
                pz_pl = seg_cz - p_off * math.sin(pitch) * bridge_side
                wx_pl, wy_pl = _l2w(cx, cy, ang, px_pl, 0.0)
                mat_pl = Matrix.Translation((wx_pl, wy_pl, pz_pl - 0.018)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
                ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_pl @ Matrix.Diagonal((pl_step - 0.008, br_w - 0.04, 0.036, 1.0)))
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
        lo.visible_glossy = False  # eliminates specular fireflies on grazing storefront glass!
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
            "Baiweixuan", "百  味  轩", "第 一 食 堂",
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
            front_ent=(-1.51, -20.08),
        )
        built.append("百味轩（一食堂）")

    if 823115635 in bldg_map:
        pts2 = geom.poly_osm_to_bl(bldg_map[823115635]["points"])
        _build_single_canteen(
            "Siweixuan", "思  味  轩", "第 二 食 堂",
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
            front_ent=(4.02, -17.10),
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
