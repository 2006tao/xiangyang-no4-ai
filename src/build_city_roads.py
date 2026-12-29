"""1:1 City Roads, Han River, Horizon, Streetscape & Surrounding Context Builder."""
import math
import random
import bmesh
import bpy
from mathutils import Matrix

import geom


def _flat_mat(name, col, rough=0.5, metal=0.0, emit=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if emit > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*col, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit
    return m


def _clip_seg(x0, y0, x1, y1, xmin=-950.0, xmax=950.0, ymin=-900.0, ymax=850.0):
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if abs(p) < 1e-9:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return None
                t0 = max(t0, r)
            else:
                if r < t0:
                    return None
                t1 = min(t1, r)
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def _clip_polyline(pts):
    chains, cur = [], []
    for i in range(len(pts) - 1):
        seg = _clip_seg(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        if seg is None:
            if len(cur) >= 2:
                chains.append(cur)
            cur = []
        else:
            a, b = seg
            if not cur:
                cur = [a, b]
            else:
                if math.hypot(a[0] - cur[-1][0], a[1] - cur[-1][1]) > 0.1:
                    if len(cur) >= 2:
                        chains.append(cur)
                    cur = [a, b]
                elif math.hypot(b[0] - cur[-1][0], b[1] - cur[-1][1]) > 0.1:
                    cur.append(b)
    if len(cur) >= 2:
        chains.append(cur)
    return chains


def _offset_poly(pts, dist):
    out = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == len(pts) - 1:
            dx, dy = x - pts[-2][0], y - pts[-2][1]
        else:
            d1x, d1y = x - pts[i - 1][0], y - pts[i - 1][1]
            l1 = math.hypot(d1x, d1y) or 1.0
            d2x, d2y = pts[i + 1][0] - x, pts[i + 1][1] - y
            l2 = math.hypot(d2x, d2y) or 1.0
            dx, dy = d1x / l1 + d2x / l2, d1y / l1 + d2y / l2
        l = math.hypot(dx, dy) or 1.0
        out.append((x + (-dy / l) * dist, y + (dx / l) * dist))
    return out


def _add_cyl(bm, p1, p2, r, mat_idx=0, segs=10, r2=None, smooth=False):
    d = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    length = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if length < 1e-4:
        return
    from mathutils import Vector
    vec = Vector(d).normalized()
    rot = vec.to_track_quat("Z", "Y").to_matrix().to_4x4()
    mid = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, (p1[2] + p2[2]) * 0.5)
    rad2 = r if r2 is None else r2
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                                radius1=r, radius2=rad2, depth=length, matrix=Matrix.Translation(mid) @ rot)
    visited = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            if f not in visited:
                visited.add(f)
                f.material_index = mat_idx
                if smooth:
                    f.smooth = True


def _bridge_deck_top(y):
    """Smooth continuous deck surface Z for far-west Han River bridge across river and both approaches."""
    if 1180.0 <= y <= 1860.0:
        return 12.0
    if y < 1180.0:
        t = max(0.0, min(1.0, (y - 980.0) / 200.0))
        return 0.1 + 11.9 * (0.5 - 0.5 * math.cos(math.pi * t))
    t = max(0.0, min(1.0, (2100.0 - y) / 240.0))
    return 0.1 + 11.9 * (0.5 - 0.5 * math.cos(math.pi * t))


def _bridge_girder_bot(y):
    """Bottom soffit Z of Dongjin Bridge box girder, tapering cleanly near approach touchdowns."""
    top = _bridge_deck_top(y)
    depth = min(1.8, max(0.24, top + 0.14))
    return top - depth


def _add_swept_quad(bm, y_samples, half_w, z_top_fn, z_bot_fn, cx, mat_idx):
    """Extrude a continuous closed rectangular ribbon following z_top_fn(y) and z_bot_fn(y)."""
    rings = []
    for y in y_samples:
        zt, zb = z_top_fn(y), z_bot_fn(y)
        rings.append((
            bm.verts.new((cx - half_w, y, zb)),
            bm.verts.new((cx + half_w, y, zb)),
            bm.verts.new((cx + half_w, y, zt)),
            bm.verts.new((cx - half_w, y, zt)),
        ))
    faces = []
    for i in range(len(rings) - 1):
        a0, a1, a2, a3 = rings[i]
        b0, b1, b2, b3 = rings[i + 1]
        faces.extend((
            bm.faces.new((a3, a2, b2, b3)),  # top
            bm.faces.new((a0, b0, b1, a1)),  # bottom
            bm.faces.new((a1, b1, b2, a2)),  # +X side
            bm.faces.new((a0, a3, b3, b0)),  # -X side
        ))
    faces.append(bm.faces.new((rings[0][0], rings[0][1], rings[0][2], rings[0][3])))
    faces.append(bm.faces.new((rings[-1][0], rings[-1][3], rings[-1][2], rings[-1][1])))
    for f in faces:
        f.material_index = mat_idx


def _get_city_mat(mats, name, fallback_key=None, fallback_rgb=None, rough=0.84, metal=0.0):
    if name in mats:
        return mats[name]
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    if fallback_rgb is not None:
        return _flat_mat(name, fallback_rgb, rough=rough, metal=metal)
    return mats[fallback_key]


def _add_swept_x_quad(bm, x0, x1, y_back, y_front, z_back_top, z_front_top, z_bot, mat_idx=0):
    """Extrude a sloped embankment / riprap prism cleanly along X from x0 to x1."""
    v0 = bm.verts.new((x0, y_back, z_bot))
    v1 = bm.verts.new((x0, y_front, z_bot))
    v2 = bm.verts.new((x0, y_front, z_front_top))
    v3 = bm.verts.new((x0, y_back, z_back_top))
    v4 = bm.verts.new((x1, y_back, z_bot))
    v5 = bm.verts.new((x1, y_front, z_bot))
    v6 = bm.verts.new((x1, y_front, z_front_top))
    v7 = bm.verts.new((x1, y_back, z_back_top))
    for verts in (
        (v3, v2, v6, v7),  # sloped top
        (v0, v4, v5, v1),  # bottom
        (v1, v5, v6, v2),  # river face
        (v0, v3, v7, v4),  # land face
        (v0, v1, v2, v3),  # x0 cap
        (v4, v7, v6, v5),  # x1 cap
    ):
        f = bm.faces.new(verts)
        f.material_index = mat_idx


def _ylp_cx(y):
    """Smooth centerline X of 鱼梁坪大道 along y in [-850..712], keeping east curb clear of campus fence."""
    return -276.2 - 0.162 * (y + 76.0)


def _ylp_ang():
    return math.atan2(1.0, -0.162)  # ~1.731 rad (heading north-northwest)


def _hengyi_y(x):
    """Approximate centerline Y of OSM 横一路 west of campus (x in [-1050..-320])."""
    return 179.8 + (x + 512.0) * 0.160


def _build_terrain_river_horizon(mats, col):
    # Huge circular outer muted ground plain (radius=4850m) so ZERO slab edge cuts across horizon fog
    mat_outer = _flat_mat("horizon_earth_muted", (0.14, 0.17, 0.12), rough=0.96, metal=0.0)
    cx_h, cy_h, r_h, segs_h = 0.0, 450.0, 4850.0, 48
    outer_pts = [
        (cx_h + r_h * math.cos(math.tau * i / segs_h), cy_h + r_h * math.sin(math.tau * i / segs_h))
        for i in range(segs_h)
    ]
    geom.create_ground_polygon("City_Horizon_Ground", outer_pts, -0.15, mat_outer, col)

    # Inner textured grass city base at z=-0.08 (well below Han River z=0.02 and roads z=0.05)
    geom.create_ground_polygon(
        "City_Base_Grass",
        [(-2400.0, -1600.0), (2400.0, -1600.0), (2400.0, 2600.0), (-2400.0, 2600.0)],
        -0.08, mats["lawn_grass"], col,
    )
    # Continuous Han River water plane pushed north to realistic horizon distance (y=1180..1860m) with dedicated hazy river shader
    mat_han_river = _flat_mat("han_river_water", (0.14, 0.19, 0.22), rough=0.28, metal=0.05)
    geom.create_ground_polygon(
        "Han_River_Water",
        [(-4800.0, 1180.0), (4800.0, 1180.0), (4800.0, 1860.0), (-4800.0, 1860.0)],
        0.02, mat_han_river, col,
    )
    # Continuous granite seawalls, sloped concrete/riprap revetments, coping parapets & riverside promenades
    mat_riprap = _flat_mat("han_riprap_stone", (0.30, 0.31, 0.30), rough=0.90, metal=0.0)
    for yb, river_dir in ((1178.0, 1.0), (1862.0, -1.0)):
        bm_bk = bmesh.new()
        # Stepped granite floodwall & seawall core (x in [-4800..4800])
        geom.add_box(bm_bk, 0.0, yb - river_dir * 0.5, 0.34, 9600.0, 7.6, 0.96, mat_idx=0)
        geom.add_box(bm_bk, 0.0, yb + river_dir * 2.95, 1.02, 9600.0, 0.85, 0.44, mat_idx=0)
        geom.add_box(bm_bk, 0.0, yb - river_dir * 6.8, 0.22, 9600.0, 6.4, 0.64, mat_idx=1)
        _add_swept_x_quad(
            bm_bk, -4800.0, 4800.0,
            yb + river_dir * 3.10, yb + river_dir * 10.60,
            0.72, -0.55, -0.85, mat_idx=2,
        )
        geom.add_box(bm_bk, 0.0, yb + river_dir * 5.2, 0.40, 9600.0, 1.35, 0.28, mat_idx=0)
        rng_r = random.Random(int(yb))
        for rx in range(-1600, 1801, 22):
            rw = rng_r.uniform(3.2, 6.8)
            rd = rng_r.uniform(1.8, 3.0)
            ry = yb + river_dir * rng_r.uniform(6.4, 8.8)
            geom.add_box(bm_bk, float(rx), ry, 0.08, rw, rd, rng_r.uniform(0.32, 0.54), mat_idx=2, rot_z=rng_r.uniform(-0.18, 0.18))
        geom.finish_bmesh_object(
            bm_bk, f"Han_River_Bank_{int(yb)}",
            [mats["granite_grey"], mats["concrete_sidewalk"], mat_riprap], col, recalc_normals=False,
        )

    # Far-west Han River cable-stayed bridge shifted to x=-1180 so it never photobombs directly behind 至美楼's flagpole!
    bx = -1180.0
    bm_br = bmesh.new()
    ys_br = list(range(980, 1180, 10)) + list(range(1180, 1860, 20)) + list(range(1860, 2101, 10))

    _add_swept_quad(bm_br, ys_br, 13.0, _bridge_deck_top, _bridge_girder_bot, bx, 0)
    _add_swept_quad(bm_br, ys_br, 11.2, lambda y: _bridge_deck_top(y) + 0.10, lambda y: _bridge_deck_top(y) - 0.02, bx, 1)
    for sx in (-12.55, 12.55):
        _add_swept_quad(bm_br, ys_br, 0.45, lambda y: _bridge_deck_top(y) + 0.92, lambda y: _bridge_deck_top(y) - 0.05, bx + sx, 2)
    _add_swept_quad(bm_br, ys_br, 0.35, lambda y: _bridge_deck_top(y) + 0.62, lambda y: _bridge_deck_top(y) + 0.05, bx, 0)

    for y0, y1 in ((980.0, 1030.0), (2045.0, 2100.0)):
        ys_ab = [float(y) for y in range(int(y0), int(y1) + 1, 10)]
        _add_swept_quad(bm_br, ys_ab, 12.6, lambda y: max(0.05, _bridge_girder_bot(y) + 0.25), lambda y: -0.15, bx, 0)

    # Concrete piers every 65m
    tower_ys = (1380.0, 1660.0)
    for yp in range(1045, 2036, 65):
        if any(abs(yp - yt) < 28.0 for yt in tower_ys):
            continue
        bot = _bridge_girder_bot(float(yp))
        if bot > 1.2:
            geom.add_box(bm_br, bx, float(yp), bot - 0.55, 22.0, 2.8, 1.5, mat_idx=0)
        for sx in (-8.2, 8.2):
            _add_cyl(bm_br, (bx + sx, float(yp), -2.0), (bx + sx, float(yp), bot + 0.35), 1.35, mat_idx=0, segs=12, smooth=True)
        if 1170.0 <= yp <= 1870.0:
            geom.add_box(bm_br, bx, float(yp), -0.58, 22.8, 5.2, 2.84, mat_idx=0)

    def _leg_x_off(z):
        return 14.2 + (2.8 - 14.2) * ((z + 2.0) / 86.0)

    for yt in tower_ys:
        geom.add_box(bm_br, bx, yt, 0.40, 34.0, 11.0, 4.80, mat_idx=0)
        for side in (-1.0, 1.0):
            _add_cyl(bm_br, (bx + side * 14.2, yt, -2.0), (bx + side * 2.8, yt, 84.0),
                     2.15, mat_idx=0, segs=12, r2=1.40, smooth=True)
        geom.add_box(bm_br, bx, yt, 10.1, 27.6, 3.6, 2.4, mat_idx=0)
        geom.add_box(bm_br, bx, yt, 46.0, _leg_x_off(46.0) * 2.0 + 1.2, 3.4, 2.8, mat_idx=0)
        geom.add_box(bm_br, bx, yt, 72.0, _leg_x_off(72.0) * 2.0 + 1.0, 3.2, 3.0, mat_idx=0)
        geom.add_box(bm_br, bx, yt, 83.2, 8.2, 4.2, 2.8, mat_idx=2)
        for k in range(1, 11):
            za = 49.0 + k * 3.1
            lx = _leg_x_off(za)
            dy = k * 13.5
            for dir_y in (-1.0, 1.0):
                ay = yt + dir_y * dy
                az = _bridge_deck_top(ay) + 0.05
                for side in (-1.0, 1.0):
                    _add_cyl(bm_br, (bx + side * lx, yt, za), (bx + side * 11.3, ay, az),
                             0.20, mat_idx=3, segs=6, smooth=True)

    geom.finish_bmesh_object(
        bm_br, "Dongjin_Bridge",
        [mats["concrete_sidewalk"], mats["asphalt_worn"], mats["dark_metal"], mats["steel_brushed"]],
        col, recalc_normals=False,
    )

    # 360-degree smooth hazy distant rolling hills ringing the valley (eliminating flat slab edge in all directions)
    mat_ridge = _flat_mat("horizon_haze_ridge", (0.24, 0.29, 0.30), rough=0.96, metal=0.0)
    bm_h = bmesh.new()
    # North far ridge behind Fancheng skyline (y in [2300..4200], x in [-4400..4400], h <= 46m)
    xs = list(range(-4400, 4401, 160))
    ys = list(range(2300, 4201, 190))
    grid = []
    for y in ys:
        u = (y - 2300.0) / 1900.0
        env_y = math.sin(u * math.pi) ** 1.25
        row = []
        for x in xs:
            wave = (
                0.50
                + 0.24 * math.sin(x * 0.0012 + 0.6)
                + 0.15 * math.sin(x * 0.0026 + y * 0.0015 + 1.9)
                + 0.11 * math.cos(x * 0.00065 - 0.8)
            )
            h = max(0.0, min(46.0, 44.0 * env_y * wave))
            row.append(bm_h.verts.new((float(x), float(y), h - 0.20)))
        grid.append(row)
    for r in range(len(ys) - 1):
        for c in range(len(xs) - 1):
            f = bm_h.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))
            f.material_index = 0
            f.smooth = True

    # Low encircling outer ridge collar (r in [2600..4500]) around west, east & south
    n_ang, n_rad = 64, 5
    ring_grid = []
    for ri in range(n_rad):
        v = ri / (n_rad - 1)
        rad = 2600.0 + v * 1900.0
        env_r = math.sin(v * math.pi) ** 1.3
        row = []
        for ai in range(n_ang):
            ang = math.tau * ai / n_ang
            px = cx_h + rad * math.cos(ang)
            py = cy_h + rad * math.sin(ang)
            if py > 2380.0:
                h = 0.0
            else:
                wave = 0.52 + 0.26 * math.sin(ang * 5.0 + 0.8) + 0.18 * math.cos(ang * 9.0 - v * 2.1)
                h = max(0.0, min(32.0, 30.0 * env_r * wave))
            row.append(bm_h.verts.new((px, py, h - 0.25)))
        ring_grid.append(row)
    for ri in range(n_rad - 1):
        for ai in range(n_ang):
            aj = (ai + 1) % n_ang
            f = bm_h.faces.new((ring_grid[ri][ai], ring_grid[ri + 1][ai], ring_grid[ri + 1][aj], ring_grid[ri][aj]))
            f.material_index = 0
            f.smooth = True

    ridge_obj = geom.finish_bmesh_object(bm_h, "Xiangyang_Distant_Hills", [mat_ridge], col, recalc_normals=False)
    for poly in ridge_obj.data.polygons:
        poly.use_smooth = True


def _add_urban_block(bm, cx, cy, w, d, floors, floor_h, facade_mi, rot_z=0.0, pitched_roof=False, crown=False):
    """Modular urban block: dark podium, recessed dark window-band core, horizontal spandrels,
    pilasters, parapet or pitched terracotta roof, rooftop mechanical bulkhead & optional tower crown."""
    c, s = math.cos(rot_z), math.sin(rot_z)

    def lbox(lx, ly, cz, sx, sy, sz, mi):
        geom.add_box(bm, cx + lx * c - ly * s, cy + lx * s + ly * c, cz, sx, sy, sz, mat_idx=mi, rot_z=rot_z)

    # Material slots: 0=beige, 1=grey, 2=bluegrey, 3=win_dark, 4=roof_dark, 5=podium_slate, 6=roof_terracotta
    total_h = floors * floor_h
    pod_h = min(floor_h * (1.28 if floors >= 12 else 1.12), 4.8)
    # Podium plinth seated cleanly below z=0
    lbox(0.0, 0.0, (pod_h - 0.16) * 0.5, w + 0.9, d + 0.9, pod_h + 0.16, 5)
    # Recessed dark reflective window-band shaft
    lbox(0.0, 0.0, pod_h + (total_h - pod_h) * 0.5, max(2.0, w - 0.72), max(2.0, d - 0.72), max(1.0, total_h - pod_h), 3)
    # Crisp horizontal spandrel ribbons per floor (step by 1 for <=22F, crisp double-rhythm cap above for speed)
    sp_h = floor_h * 0.52
    step_fl = 1 if floors <= 24 else 1
    for fl in range(1, floors + 1, step_fl):
        zf = fl * floor_h
        if zf > pod_h - 0.4:
            lbox(0.0, 0.0, zf - sp_h * 0.34, w, d, sp_h, facade_mi)
    # Slim corner piers & intermediate pilasters framing recessed window ribbons
    shaft_h = max(1.0, total_h - pod_h)
    shaft_zc = pod_h + shaft_h * 0.5
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            lbox(sx * (w * 0.5 - 0.52), sy * (d * 0.5 - 0.52), shaft_zc, 1.25, 1.25, shaft_h, facade_mi)
    if w >= 24.0:
        n_pil = 2 if w >= 40.0 else 1
        for pi in range(1, n_pil + 1):
            px_l = -w * 0.5 + w * (pi / (n_pil + 1))
            for sy in (-1.0, 1.0):
                lbox(px_l, sy * (d * 0.5 - 0.28), shaft_zc, 1.15, 0.72, shaft_h, facade_mi)

    if pitched_roof:
        # Stepped terracotta hipped/gabled roof for 4F-8F residential compounds
        lbox(0.0, 0.0, total_h + 0.22, w + 0.85, d + 0.85, 0.44, facade_mi)
        tiers = 4
        r_h = min(3.4, max(1.8, d * 0.16))
        for ti in range(tiers):
            t0 = ti / tiers
            tw = max(2.2, (w + 0.9) * (1.0 - t0 * 0.28))
            td = max(1.4, (d + 0.9) * (1.0 - t0 * 0.76))
            th = r_h / tiers
            lbox(0.0, 0.0, total_h + 0.44 + (ti + 0.5) * th, tw, td, th + 0.03, 6)
    else:
        # Dark membrane cap + parapet rim
        lbox(0.0, 0.0, total_h + 0.06, max(1.0, w - 0.9), max(1.0, d - 0.9), 0.24, 4)
        p_h = 1.30 if floors >= 14 else 1.05
        for sy in (-1.0, 1.0):
            lbox(0.0, sy * (d * 0.5 - 0.34), total_h + p_h * 0.5, w, 0.68, p_h, facade_mi)
        for sx in (-1.0, 1.0):
            lbox(sx * (w * 0.5 - 0.34), 0.0, total_h + p_h * 0.5, 0.68, max(1.0, d - 1.36), p_h, facade_mi)
        # Rooftop mechanical bulkhead / elevator penthouse
        ph_w, ph_d = max(4.6, w * 0.26), max(4.2, d * 0.32)
        ph_h = 3.8 if floors >= 18 else (2.9 if floors >= 10 else 2.2)
        ph_x = (0.14 if (floors % 2 == 0) else -0.14) * w
        lbox(ph_x, 0.0, total_h + ph_h * 0.5, ph_w, ph_d, ph_h, facade_mi)
        lbox(ph_x, 0.0, total_h + ph_h + 0.14, ph_w + 0.35, ph_d + 0.35, 0.28, 4)
        if crown and floors >= 18:
            # Stepped architectural high-rise crown band + secondary cooling unit
            lbox(0.0, 0.0, total_h + p_h + 1.15, w * 0.72, d * 0.72, 2.1, facade_mi)
            lbox(0.0, 0.0, total_h + p_h + 1.50, w * 0.66, d * 0.66, 0.65, 3)
            lbox(-ph_x * 0.9, 0.0, total_h + 1.1, max(3.0, w * 0.16), max(2.6, d * 0.22), 2.2, 5)


def _add_organic_tree(bm, x, y, h, seed, bark_mi=0, leaf_mi=1, detail="med"):
    """Lightweight smooth multi-cluster tree (bark trunk + optional boughs + icosphere puffs)."""
    rng = random.Random(seed)
    r_base = 0.18 + h * 0.015
    trunk_h = h * rng.uniform(0.32, 0.42)
    lean_x, lean_y = rng.uniform(-0.30, 0.30), rng.uniform(-0.30, 0.30)
    _add_cyl(bm, (x, y, -0.08), (x + lean_x, y + lean_y, trunk_h), r_base, mat_idx=bark_mi, segs=5 if detail == "low" else 6, r2=r_base * 0.55, smooth=True)
    if detail != "low":
        for b in range(3):
            ang = b * (math.tau / 3.0) + rng.uniform(-0.4, 0.4)
            reach = h * rng.uniform(0.18, 0.28)
            bz = h * rng.uniform(0.56, 0.72)
            bx_e, by_e = x + lean_x + math.cos(ang) * reach, y + lean_y + math.sin(ang) * reach
            _add_cyl(bm, (x + lean_x, y + lean_y, trunk_h * 0.85), (bx_e, by_e, bz),
                     r_base * 0.42, mat_idx=bark_mi, segs=5, r2=r_base * 0.18, smooth=True)
    crown_z = h * 0.66
    spread = h * 0.26
    n_puffs = 3 if detail == "low" else 5
    subdiv = 1 if detail == "low" else 2
    for ci in range(n_puffs):
        if ci == 0:
            ox, oy, oz = lean_x, lean_y, h * 0.78
            rad = h * rng.uniform(0.26, 0.31)
        else:
            ang = (ci - 1) * (math.tau / (n_puffs - 1)) + rng.uniform(-0.45, 0.45)
            ox = lean_x + math.cos(ang) * spread * rng.uniform(0.75, 1.15)
            oy = lean_y + math.sin(ang) * spread * rng.uniform(0.75, 1.15)
            oz = crown_z + rng.uniform(-0.08 * h, 0.10 * h)
            rad = h * rng.uniform(0.19, 0.26)
        sx, sy, sz = rad * rng.uniform(0.95, 1.25), rad * rng.uniform(0.95, 1.25), rad * rng.uniform(0.70, 0.92)
        xf = Matrix.Translation((x + ox, y + oy, oz)) @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z") @ Matrix.Diagonal((sx, sy, sz, 1.0))
        ret = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0, matrix=xf)
        visited = set()
        for v in ret["verts"]:
            for f in v.link_faces:
                if f not in visited:
                    visited.add(f)
                    f.material_index = leaf_mi
                    f.smooth = True


def _build_urban_horizon(mats, col):
    """Build dense continuous Xiangyang North Bank skyline (160+ varied blocks, 4F-32F),
    West/NW residential compounds + secondary asphalt streets + Pangong blocks + riverside tree belts."""
    rng = random.Random(2026)

    # Secondary & arterial roads tying Han River banks, West/NW fabric & Dongjin Bridge together
    bm_sr = bmesh.new()
    def _add_road_strip(x0, y0, x1, y1, width):
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        length = math.hypot(x1 - x0, y1 - y0)
        ang = math.atan2(y1 - y0, x1 - x0)
        geom.add_box(bm_sr, cx, cy, 0.03, length, width + 3.0, 0.12, mat_idx=1, rot_z=ang)  # sidewalk/curb apron
        geom.add_box(bm_sr, cx, cy, 0.085, length, width, 0.05, mat_idx=0, rot_z=ang)       # asphalt surface
        # Crisp dashed white centerline
        n_dash = int(length / 18.0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        for di in range(n_dash):
            d = 9.0 + di * 18.0
            geom.add_box(bm_sr, x0 + ux * d, y0 + uy * d, 0.115, 5.5, 0.22, 0.014, mat_idx=2, rot_z=ang)

    # South & North Han River riverside boulevards (aligned to realistic distant riverbanks y=1155 & y=1885)
    _add_road_strip(-1650.0, 1155.0, 1850.0, 1155.0, 14.0)
    _add_road_strip(-1650.0, 1885.0, 1850.0, 1885.0, 16.0)
    # West / Northwest suburban arterial roads (start well west of campus)
    _add_road_strip(-1120.0, 480.0, -450.0, 480.0, 11.0)
    _add_road_strip(-1120.0, 740.0, -450.0, 740.0, 11.0)
    for ax in (-960.0, -760.0):
        _add_road_strip(ax, 200.0, ax, 1155.0, 10.5)

    geom.finish_bmesh_object(
        bm_sr, "Xiangyang_Secondary_Roads",
        [mats["asphalt_worn"], mats["concrete_sidewalk"], mats["road_white"]], col, recalc_normals=False,
    )

    # Muted Xiangyang urban facade palette (NEVER pure white!)
    city_beige = _get_city_mat(mats, "city_facade_beige", "granite_warm", (0.50, 0.46, 0.40), rough=0.84)
    city_grey = _get_city_mat(mats, "city_facade_grey", "granite_grey", (0.40, 0.42, 0.44), rough=0.84)
    city_bluegrey = _get_city_mat(mats, "city_facade_bluegrey", "granite_grey", (0.34, 0.39, 0.44), rough=0.82)
    city_win_dark = _flat_mat("city_win_ribbon_dark", (0.06, 0.08, 0.11), rough=0.14, metal=0.30)
    city_podium = _flat_mat("city_podium_slate", (0.26, 0.27, 0.29), rough=0.80)
    city_terracotta = _flat_mat("city_roof_terracotta", (0.26, 0.19, 0.16), rough=0.88)
    city_roof_dark = mats.get("dark_roof", _flat_mat("city_roof_dark", (0.19, 0.21, 0.23), rough=0.88))

    bm_u = bmesh.new()
    placed = []  # (cx, cy, r_pad)

    def _clear_north_arterials(cx, cy, r_pad):
        if abs(cx - (-220.0)) < r_pad + 24.0:
            return False
        if abs(cy - 1606.0) < r_pad + 14.0 or abs(cy - 1895.0) < r_pad + 17.0:
            return False
        for ax in (-1220.0, -720.0, 320.0, 880.0, 1420.0):
            if abs(cx - ax) < r_pad + 11.5:
                return False
        return True

    def _clear_west_roads(cx, cy, r_pad):
        if abs(cx - (-220.0)) < r_pad + 24.0:
            return False
        if abs(cx - _ylp_cx(cy)) < r_pad + 22.0:
            return False
        if abs(cy - 696.0) < r_pad + 14.0:
            return False
        if cx < -345.0:
            if abs(cy - 388.0) < r_pad + 9.5 or abs(cy - 545.0) < r_pad + 9.5:
                return False
            if cy + r_pad > 196.0:
                for ax in (-960.0, -760.0, -560.0):
                    if abs(cx - ax) < r_pad + 9.0:
                        return False
        if -1120.0 <= cx <= -310.0 and abs(cy - _hengyi_y(cx)) < r_pad + 12.0:
            return False
        # Respect Jingzhou Primary School footprint (X=[-714,-470], Y=[-62,180])
        if -724.0 < cx + r_pad and cx - r_pad < -460.0 and cy - r_pad < 192.0 and cy + r_pad > -72.0:
            return False
        # Respect Xiangyang No.4 campus boundary (east of 鱼梁坪大道 up to y=236)
        if cy - r_pad < 244.0 and cx + r_pad > _ylp_cx(cy) - 8.0:
            return False
        return True

    def _try_place(cx, cy, w, d, floors, floor_h, facade_mi, rot_z=0.0, zone="north", pitched=False, crown=False):
        r_pad = 0.5 * math.hypot(w, d)
        if zone == "north":
            if cy - r_pad < 1900.0 or cy + r_pad > 2560.0:
                return False
        elif zone == "west":
            if cy - r_pad < 120.0 or cy + r_pad > 1080.0 or cx - r_pad < -1180.0 or cx + r_pad > -560.0:
                return False
            if not _clear_west_roads(cx, cy, r_pad):
                return False
        else:  # sparse low rural/suburban village houses across open north valley (step_57_shot_5 & step_57_shot_3!)
            if abs(cx - _ylp_cx(cy)) < r_pad + 34.0:
                return False
            if cy - r_pad < 380.0 or cy + r_pad > 1100.0:
                return False
        for px, py, pr in placed:
            if math.hypot(cx - px, cy - py) < r_pad + pr + 4.5:
                return False
        _add_urban_block(bm_u, cx, cy, w, d, floors, floor_h, facade_mi, rot_z=rot_z, pitched_roof=pitched, crown=crown)
        placed.append((cx, cy, r_pad))
        return True

    # === 1. Authentic Distant Xiangyang Horizon Skyline Clusters (y in [1920..2520], matching step_57_shot_5 & step_65_shot_1!) ===
    # Real aerials show 3 distinct distant high-rise clusters separated by open green/river horizon gaps (NOT an unbroken solid wall!).
    cluster_hubs = (-1080.0, -160.0, 1060.0)
    def _hub_factor(x):
        return max(math.exp(-((x - h) / 210.0) ** 2) for h in cluster_hubs)

    n_count = 0
    for base_y in (1960.0, 2050.0, 2150.0, 2260.0, 2380.0):
        for bx in range(-1520, 1681, 68):
            hf = _hub_factor(float(bx))
            if hf < 0.24:
                continue  # preserve genuine open horizon breathing gaps between distant city clusters!
            if rng.random() > (0.28 + 0.62 * hf):
                continue
            cx = bx + rng.uniform(-16.0, 16.0)
            cy = base_y + rng.uniform(-16.0, 16.0)
            floors = rng.randint(14, 28) if hf > 0.55 else rng.randint(6, 14)
            w, d = rng.uniform(22.0, 38.0), rng.uniform(16.0, 24.0)
            rot = rng.uniform(-0.08, 0.08)
            f_mi = rng.choices((0, 1, 2), weights=(0.30, 0.36, 0.34))[0]
            crown = (floors >= 18 and rng.random() < 0.45)
            if _try_place(cx, cy, w, d, floors, 3.15, f_mi, rot_z=rot, zone="north", pitched=False, crown=crown):
                n_count += 1

    # === 2. Far-West Suburban Compounds (pushed strictly west of x=-580, clear of immediate campus sightlines!) ===
    w_count = 0
    for gy_i, base_y in enumerate(range(220, 980, 74)):
        for bx in range(-1140, -590, 78):
            if rng.random() < 0.38:
                continue
            cx = bx + rng.uniform(-10.0, 10.0)
            cy = base_y + rng.uniform(-10.0, 10.0)
            floors = rng.randint(3, 8)
            w, d = rng.uniform(22.0, 34.0), rng.uniform(12.0, 16.0)
            f_mi = rng.choices((0, 1, 2), weights=(0.48, 0.32, 0.20))[0]
            if _try_place(cx, cy, w, d, floors, 3.10, f_mi, rot_z=rng.uniform(-0.06, 0.06), zone="west", pitched=(floors <= 5)):
                w_count += 1

    # === 3. Authentic Tightly Clustered Hubei Village Hamlets across Immediate North Plain (y in [420..1080], per step_57_shot_5!) ===
    s_count = 0
    village_clusters = ((-210.0, 580.0), (150.0, 500.0), (390.0, 560.0), (-50.0, 820.0), (310.0, 860.0), (610.0, 640.0))
    for vcx, vcy in village_clusters:
        for _ in range(14):
            cx = vcx + rng.gauss(0.0, 38.0)
            cy = vcy + rng.gauss(0.0, 28.0)
            floors = rng.choices((2, 3), weights=(0.68, 0.32))[0]
            w = rng.uniform(10.0, 17.5)
            d = rng.uniform(7.5, 11.5)
            f_mi = rng.choices((0, 1, 2), weights=(0.55, 0.35, 0.10))[0]
            if _try_place(cx, cy, w, d, floors, 2.95, f_mi, rot_z=rng.uniform(-0.24, 0.24), zone="south", pitched=(rng.random() < 0.72)):
                s_count += 1

    # === 4. Far-East Suburban Compounds (pushed strictly east of x=520, keeping immediate eastern campus perimeter open!) ===
    e_count = 0
    for base_y in range(-260, 860, 86):
        for bx in range(540, 1260, 88):
            if rng.random() < 0.42:
                continue
            cx = bx + rng.uniform(-12.0, 12.0)
            cy = base_y + rng.uniform(-12.0, 12.0)
            w, d = rng.uniform(22.0, 38.0), rng.uniform(13.0, 18.0)
            floors = rng.randint(4, 10) if cx < 820.0 else rng.randint(8, 18)
            rot = 0.14 + rng.uniform(-0.07, 0.07)
            f_mi = rng.choices((0, 1, 2), weights=(0.40, 0.36, 0.24))[0]
            r_pad = 0.5 * math.hypot(w, d)
            if any(math.hypot(cx - px, cy - py) < r_pad + pr + 5.0 for px, py, pr in placed):
                continue
            _add_urban_block(bm_u, cx, cy, w, d, floors, 3.15, f_mi, rot_z=rot, pitched_roof=(floors <= 6), crown=(floors >= 15))
            placed.append((cx, cy, r_pad))
            e_count += 1

    # Authentic Hubei peri-urban farmland patchwork, rural lanes & white polytunnel strips north of campus (`step_57_shot_5.png`!)
    mat_field_a = _flat_mat("suburban_field_olive", (0.115, 0.142, 0.078), rough=0.96)
    mat_field_b = _flat_mat("suburban_field_earth", (0.165, 0.145, 0.102), rough=0.96)
    mat_field_c = _flat_mat("suburban_field_tilled", (0.135, 0.125, 0.095), rough=0.97)
    mat_poly = _flat_mat("suburban_polytunnel", (0.58, 0.60, 0.62), rough=0.68)
    bm_fd = bmesh.new()
    for fx, fy, fw, fd, fang, fmi in (
        (-130.0, 540.0, 290.0, 130.0, 0.14, 0),
        ( 190.0, 610.0, 310.0, 150.0, 0.15, 1),
        (-280.0, 790.0, 340.0, 180.0, 0.13, 2),
        (  80.0, 900.0, 380.0, 190.0, 0.14, 0),
        ( 460.0, 790.0, 290.0, 200.0, 0.15, 1),
        (-490.0, 600.0, 240.0, 180.0, 0.12, 2),
        ( -40.0, 690.0, 260.0, 120.0, 0.14, 1),
        ( 350.0, 990.0, 320.0, 150.0, 0.13, 2),
    ):
        geom.add_box(bm_fd, fx, fy, -0.04, fw, fd, 0.04, mat_idx=fmi, rot_z=fang)
    # Narrow agricultural polytunnel greenhouse strips (signature Xiangyang peri-urban detail in step_57_shot_5!)
    for gx_p, gy_p, gn in ((-110.0, 660.0, 5), (220.0, 740.0, 6), (480.0, 510.0, 4)):
        for k_g in range(gn):
            geom.add_box(bm_fd, gx_p + k_g * 9.5, gy_p + k_g * 1.4, 1.05, 6.2, 42.0, 2.1, mat_idx=3, rot_z=0.14)
    geom.finish_bmesh_object(bm_fd, "Xiangyang_Suburban_Fields", [mat_field_a, mat_field_b, mat_field_c, mat_poly], col, recalc_normals=False)

    geom.finish_bmesh_object(
        bm_u, "Xiangyang_Urban_Horizon",
        [city_beige, city_grey, city_bluegrey, city_win_dark, city_roof_dark, city_podium, city_terracotta],
        col, recalc_normals=False,
    )
    print(f"[CityRoads] Urban skyline placed: north={n_count}, west={w_count}, south={s_count}, east={e_count}", flush=True)

    # Continuous perimeter treeline, lush BOTH-bank Han River tree belts & West/NW compound canopies
    bm_tr = bmesh.new()

    def _clear_north_road(xp, yp):
        return (abs(xp - _ylp_cx(yp)) >= 34.0) and (abs(xp - (-220.0)) >= 24.0)

    seg_start = None
    for xi in range(-640, 565, 10):
        xf = float(xi)
        yh = 394.0 + 0.015 * (xf + 200.0)
        ok = _clear_north_road(xf, yh) and xi < 560
        if ok and seg_start is None:
            seg_start = xf
        elif (not ok) and seg_start is not None:
            slen = xf - seg_start
            if slen >= 12.0:
                xm = (seg_start + xf) * 0.5
                ym = 394.0 + 0.015 * (xm + 200.0)
                ang_h = math.atan(0.015)
                geom.add_box(bm_tr, xm, ym, 0.08, slen, 2.8, 0.30, mat_idx=4, rot_z=ang_h)
                geom.add_box(bm_tr, xm, ym, 0.90, slen - 0.6, 2.1, 1.38, mat_idx=3, rot_z=ang_h)
            seg_start = None

    t_seed = 9000
    for xi in range(-635, 560, 17):
        xf = float(xi) + rng.uniform(-3.0, 3.0)
        yt = 398.0 + 0.015 * (xf + 200.0) + rng.uniform(-7.0, 9.0)
        # Skip campus-facing north canteen horizon (-260..320) -> real instanced multi-leaf trees placed in build_foliage.py (zero sphere blobs!)
        if -260.0 <= xf <= 320.0:
            continue
        if not _clear_north_road(xf, yt):
            continue
        th = rng.uniform(8.2, 13.0)
        _add_organic_tree(bm_tr, xf, yt, th, t_seed, bark_mi=0, leaf_mi=1 if rng.random() < 0.72 else 2, detail="med")
        t_seed += 1

    # Continuous lush SOUTH & NORTH bank riverside tree belts + suburban field hedgerows (aligned to y=1168 / y=1875!)
    for xi in range(-1580, 1781, 24):
        xf = float(xi) + rng.uniform(-4.5, 4.5)
        yt = 1168.0 + rng.uniform(-3.0, 3.0)
        if abs(xf - (-1180.0)) < 24.0:
            continue
        det = "med" if -900.0 <= xf <= 600.0 else "low"
        _add_organic_tree(bm_tr, xf, yt, rng.uniform(8.8, 13.2), t_seed, bark_mi=0, leaf_mi=1 if (t_seed % 5) else 2, detail=det)
        t_seed += 1

    for xi in range(-1580, 1781, 26):
        xf = float(xi) + rng.uniform(-5.0, 5.0)
        yt = 1874.0 + rng.uniform(-3.5, 3.5)
        if abs(xf - (-1180.0)) < 24.0:
            continue
        _add_organic_tree(bm_tr, xf, yt, rng.uniform(9.5, 14.5), t_seed, bark_mi=0, leaf_mi=1 if (t_seed % 6) else 2, detail="low")
        t_seed += 1

    # Natural field-boundary tree clumps scattered across open northern suburban valley (matching step_57_shot_5.png!)
    for _ in range(180):
        tx = rng.uniform(-850.0, 720.0)
        ty = rng.uniform(415.0, 1135.0)
        if abs(tx - _ylp_cx(ty)) < 26.0:
            continue
        if any(math.hypot(tx - px, ty - py) < pr + 4.5 for px, py, pr in placed):
            continue
        th = rng.uniform(7.5, 12.8)
        _add_organic_tree(bm_tr, tx, ty, th, t_seed, bark_mi=0, leaf_mi=1 if rng.random() < 0.82 else 2, detail="low")
        t_seed += 1

    geom.finish_bmesh_object(
        bm_tr, "Xiangyang_North_Treeline",
        [mats["bark_dark"], mats["leaf_camphor"], mats["leaf_ginkgo"], mats["leaf_shrub"], mats["granite_grey"]],
        col, recalc_normals=False,
    )

    # Subtle distant Xiangyang Xian Mountain (`岘山 / 远山`) horizon ridges placed strictly BEHIND all city towers & Han River bridge!
    # r = 2420..2980m (well outside North skyline y<=2310m and bridge y<=1895m; camera clip_end raised to 3600m!)
    bm_mt = bmesh.new()
    mt_mat = _flat_mat("xiangyang_distant_hills", (0.24, 0.29, 0.34), rough=0.98)
    mt_mat2 = _flat_mat("xiangyang_far_ridge", (0.28, 0.33, 0.39), rough=0.98)
    for ring_i, (r_in, r_pk, r_out, h_base, h_amp, phase, mi_m) in enumerate((
        (2380.0, 2580.0, 2790.0, 14.0, 34.0, 0.4, 0),
        (2640.0, 2860.0, 3100.0, 22.0, 48.0, 2.1, 1),
    )):
        segs = 144
        v_in, v_pk, v_out = [], [], []
        for s in range(segs):
            a = math.tau * s / segs
            # Multi-octave organic irregular mountain ridgeline (never smooth geometric domes!)
            ridge = (
                0.48
                + 0.24 * math.sin(a * 3.0 + phase)
                + 0.18 * math.cos(a * 7.0 - phase * 1.4)
                + 0.14 * math.sin(a * 17.0 + phase * 0.7)
                + 0.09 * math.cos(a * 31.0 - phase * 2.3)
                + 0.05 * math.sin(a * 53.0 + phase * 1.1)
            )
            dir_w = 0.72 + 0.36 * max(0.0, -math.cos(a - 0.55))
            hz = max(6.0, (h_base + h_amp * max(0.0, ridge)) * dir_w)
            ca, sa = math.cos(a), math.sin(a)
            v_in.append(bm_mt.verts.new((ca * r_in, sa * r_in, -8.0)))
            v_pk.append(bm_mt.verts.new((ca * r_pk, sa * r_pk, hz)))
            v_out.append(bm_mt.verts.new((ca * r_out, sa * r_out, -8.0)))
        for s in range(segs):
            sn = (s + 1) % segs
            for quad in ((v_in[s], v_in[sn], v_pk[sn], v_pk[s]), (v_pk[s], v_pk[sn], v_out[sn], v_out[s])):
                f = bm_mt.faces.new(quad)
                f.material_index = mi_m
                f.smooth = True
    geom.finish_bmesh_object(bm_mt, "Xiangyang_Distant_Hills", [mt_mat, mt_mat2], col, recalc_normals=True)


def _add_ribbon_to_bm(bm, pts_xy, width, z, thickness=0.0):
    if len(pts_xy) < 2:
        return
    hw = width * 0.5
    prev_l = prev_r = None
    faces = []
    for i, (x, y) in enumerate(pts_xy):
        if i == 0:
            dx, dy = pts_xy[1][0] - x, pts_xy[1][1] - y
        elif i == len(pts_xy) - 1:
            dx, dy = x - pts_xy[-2][0], y - pts_xy[-2][1]
        else:
            d1x, d1y = x - pts_xy[i - 1][0], y - pts_xy[i - 1][1]
            l1 = math.hypot(d1x, d1y) or 1.0
            d2x, d2y = pts_xy[i + 1][0] - x, pts_xy[i + 1][1] - y
            l2 = math.hypot(d2x, d2y) or 1.0
            dx, dy = d1x / l1 + d2x / l2, d1y / l1 + d2y / l2
        l = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / l, dx / l
        vl = bm.verts.new((x + nx * hw, y + ny * hw, z))
        vr = bm.verts.new((x - nx * hw, y - ny * hw, z))
        if prev_l is not None:
            try:
                faces.append(bm.faces.new((prev_l, prev_r, vr, vl)))
            except ValueError:
                pass
        prev_l, prev_r = vl, vr
    if thickness > 0.0 and faces:
        ret = bmesh.ops.extrude_face_region(bm, geom=faces)
        ext_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=ext_v, vec=(0.0, 0.0, thickness))


def _build_osm_roads(osm_data, mats, col):
    roads = osm_data.get("cityRoads") or osm_data.get("roads", [])
    bm_rd, bm_sw, bm_cb = bmesh.new(), bmesh.new(), bmesh.new()
    for idx, r in enumerate(roads):
        name = r.get("name", "")
        hw = r.get("highway", "")
        if "鱼梁坪" in name:
            continue
        pts_bl = [geom.osm_to_bl(p) for p in r.get("points", [])]
        for ci, chain in enumerate(_clip_polyline(pts_bl)):
            if "环城南路" in name or hw == "trunk":
                w, mk_curb, z_rd = 20.0, True, 0.056 + (idx % 5) * 0.0007
            elif "辅路" in name or hw in ("secondary", "secondary_link"):
                w, mk_curb, z_rd = 12.0, ("辅路" in name or "环城" in name), 0.052 + (idx % 5) * 0.0007
            elif hw in ("tertiary", "tertiary_link"):
                w, mk_curb, z_rd = 11.0, False, 0.050 + (idx % 5) * 0.0006
            elif hw == "footway":
                w, mk_curb, z_rd = 3.0, False, 0.048 + (idx % 5) * 0.0005
            else:
                w, mk_curb, z_rd = 8.0, False, 0.047 + (idx % 7) * 0.0005
            _add_ribbon_to_bm(bm_rd, chain, w, z_rd, thickness=0.0)
            if w >= 8.0 and hw != "trunk":
                z_sw = 0.050 + (idx % 7) * 0.0008
                for side in (-1, 1):
                    sw_pts = _offset_poly(chain, side * (w * 0.5 + 1.6))
                    _add_ribbon_to_bm(bm_sw, sw_pts, 3.2, z_sw, thickness=0.09)
                    if mk_curb:
                        cb_pts = _offset_poly(chain, side * (w * 0.5 + 0.11))
                        _add_ribbon_to_bm(bm_cb, cb_pts, 0.22, z_sw + 0.001, thickness=0.11)
    if len(bm_rd.faces):
        geom.finish_bmesh_object(bm_rd, "CityRoad_All_Asphalt", [mats["asphalt_worn"]], col, recalc_normals=False)
    else:
        bm_rd.free()
    if len(bm_sw.faces):
        geom.finish_bmesh_object(bm_sw, "CitySW_All_Sidewalks", [mats["concrete_sidewalk"]], col, recalc_normals=False)
    else:
        bm_sw.free()
    if len(bm_cb.faces):
        geom.finish_bmesh_object(bm_cb, "CityCurb_All_Granite", [mats["granite_grey"]], col, recalc_normals=False)
    else:
        bm_cb.free()


def _add_vehicle(bm, cx, cy, rot_z, kind, paint_idx, glass_idx, metal_idx, lamp_idx, red_idx):
    def box(lx, ly, cz, sx, sy, sz, mi):
        c, s = math.cos(rot_z), math.sin(rot_z)
        geom.add_box(bm, cx + lx * c - ly * s, cy + lx * s + ly * c, cz, sx, sy, sz, mat_idx=mi, rot_z=rot_z)

    if kind == "bus":
        L, W, H = 9.8, 2.48, 3.05
        box(0, 0, 1.48, L, W, 2.35, paint_idx)
        box(0.4, 0, 1.95, L - 0.6, W + 0.03, 1.05, glass_idx)
        box(-0.2, 0, 2.75, 2.6, 1.5, 0.25, metal_idx)
        wx_list, wy, wr = (-3.1, 0.0, 3.0), 1.16, 0.46
    elif kind == "suv":
        L, W = 4.75, 1.92
        box(0, 0, 0.62, L, W, 0.62, paint_idx)
        box(-0.35, 0, 1.24, 2.75, 1.66, 0.66, paint_idx)
        box(-0.35, 0, 1.24, 2.55, 1.70, 0.54, glass_idx)
        wx_list, wy, wr = (-1.45, 1.45), 0.90, 0.36
    else:  # sedan
        L, W = 4.65, 1.84
        box(0, 0, 0.54, L, W, 0.54, paint_idx)
        box(-0.2, 0, 1.06, 2.35, 1.56, 0.52, paint_idx)
        box(-0.2, 0, 1.06, 2.15, 1.60, 0.42, glass_idx)
        wx_list, wy, wr = (-1.38, 1.38), 0.86, 0.32

    box(0, 0, 0.28, L + 0.06, W * 0.94, 0.16, metal_idx)
    for dy in (-W * 0.36, W * 0.36):
        box(L * 0.495, dy, 0.58, 0.06, 0.30, 0.16, lamp_idx)
        box(-L * 0.495, dy, 0.62, 0.06, 0.32, 0.16, red_idx)
    c, s = math.cos(rot_z), math.sin(rot_z)
    for wx in wx_list:
        for sy in (-wy, wy):
            px, py = cx + wx * c - sy * s, cy + wx * s + sy * c
            m = Matrix.Translation((px, py, wr)) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(math.pi * 0.5, 4, "X")
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=wr, radius2=wr, depth=0.24, matrix=m)
            vs = set(ret["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = metal_idx


def _build_yuliangping_streetscape(mats, col):
    mat_yellow = _flat_mat("road_yellow", (0.86, 0.66, 0.10), rough=0.68)
    mat_red = _flat_mat("sig_red", (0.95, 0.12, 0.08), rough=0.2, emit=8.0)
    mat_green = _flat_mat("sig_green", (0.10, 0.92, 0.32), rough=0.2, emit=8.0)
    mat_amber = _flat_mat("sig_amber", (0.96, 0.64, 0.08), rough=0.2, emit=6.0)
    paints = [
        _flat_mat("car_silver", (0.64, 0.67, 0.70), rough=0.22, metal=0.75),
        _flat_mat("car_black", (0.06, 0.06, 0.07), rough=0.18, metal=0.55),
        _flat_mat("car_white", (0.84, 0.85, 0.86), rough=0.24, metal=0.25),
        _flat_mat("car_blue_met", (0.11, 0.22, 0.42), rough=0.22, metal=0.72),
        _flat_mat("car_bus_green", (0.12, 0.40, 0.24), rough=0.35, metal=0.30),
    ]

    # Roadbed y in [-850..1155] along _ylp_cx(y), joining the South Han River riverside boulevard cleanly (never dead-ends in grass!)
    ylp_pts = [(_ylp_cx(y), float(y)) for y in list(range(-850, 1151, 50)) + [1155]]
    geom.create_road_ribbon("Yuliangping_Asphalt", ylp_pts, 18.0, 0.060, mats["asphalt_worn"], col)
    # Gap the east sidewalk & curb (side=-1) cleanly across the West Gate driveway throat (y in [-76..-62]) so 银杏路 joins 鱼梁坪大道 flush!
    ylp_east_s = [(_ylp_cx(y), float(y)) for y in list(range(-850, -76, 50)) + [-76]]
    ylp_east_n = [(_ylp_cx(y), float(y)) for y in [-62] + list(range(-50, 1151, 50)) + [1155]]
    for seg_i, e_pts in enumerate((ylp_east_s, ylp_east_n)):
        geom.create_road_ribbon(f"Yuliangping_SW_-1_{seg_i}", _offset_poly(e_pts, -10.6), 3.2, 0.056, mats["concrete_sidewalk"], col, thickness=0.09)
        geom.create_road_ribbon(f"Yuliangping_Curb_-1_{seg_i}", _offset_poly(e_pts, -9.11), 0.22, 0.057, mats["granite_grey"], col, thickness=0.11)
    geom.create_road_ribbon("Yuliangping_SW_1", _offset_poly(ylp_pts, 10.6), 3.2, 0.056, mats["concrete_sidewalk"], col, thickness=0.09)
    geom.create_road_ribbon("Yuliangping_Curb_1", _offset_poly(ylp_pts, 9.11), 0.22, 0.057, mats["granite_grey"], col, thickness=0.11)
    # Flush asphalt driveway apron connecting West Gate campus road (x=-258) smoothly into Yuliangping east lane (x=-272)
    bm_wg_ap = bmesh.new()
    geom.add_box(bm_wg_ap, -264.5, -69.5, 0.055, 16.0, 12.2, 0.024, mat_idx=0, rot_z=0.155)
    geom.finish_bmesh_object(bm_wg_ap, "WestGate_Yuliangping_Apron", [mats["asphalt_worn"]], col, recalc_normals=False)

    ang = _ylp_ang()
    bm_mark = bmesh.new()
    # Raised planted median (gapped at y in [-88..-64] and [-148..-122])
    med_spans = [(-340.0, -148.0), (-122.0, -88.0), (-64.0, 280.0)]
    for y0, y1 in med_spans:
        ym = (y0 + y1) * 0.5
        xm = _ylp_cx(ym)
        slen = math.hypot(_ylp_cx(y1) - _ylp_cx(y0), y1 - y0)
        geom.add_box(bm_mark, xm, ym, 0.14, slen, 1.8, 0.18, mat_idx=2, rot_z=ang)
        geom.add_box(bm_mark, xm, ym, 0.21, slen - 0.4, 1.4, 0.08, mat_idx=3, rot_z=ang)
        # Clipped architectural boxwood median hedge strip (clean modern boulevard look!)
        geom.add_box(bm_mark, xm, ym, 0.52, max(1.0, slen - 1.4), 0.78, 0.56, mat_idx=4, rot_z=ang)

    # Yellow double centerline + white dashed lane lines
    ux, uy = math.cos(ang), math.sin(ang)
    nx, ny = -uy, ux
    for y in range(-336, 276, 6):
        if (-88 <= y <= -64) or (-148 <= y <= -122):
            continue
        cx = _ylp_cx(y)
        for off in (-0.16, 0.16):
            geom.add_box(bm_mark, cx + nx * (1.15 + off), y + ny * (1.15 + off), 0.065, 5.8, 0.12, 0.015, mat_idx=1, rot_z=ang)
            geom.add_box(bm_mark, cx - nx * (1.15 + off), y - ny * (1.15 + off), 0.065, 5.8, 0.12, 0.015, mat_idx=1, rot_z=ang)
        if (y // 6) % 2 == 0:
            for loff in (-4.8, 4.8):
                geom.add_box(bm_mark, cx + nx * loff, y + ny * loff, 0.065, 3.2, 0.14, 0.015, mat_idx=0, rot_z=ang)

    # Zebra crosswalks & stop bars at (-273.4, -76.0) and (cx(-135), -135.0)
    for y_cw in (-76.0, -135.0):
        x_cw = _ylp_cx(y_cw)
        for k in range(-8, 9):
            geom.add_box(bm_mark, x_cw + nx * (k * 0.98), y_cw + ny * (k * 0.98), 0.072, 4.4, 0.44, 0.018, mat_idx=0, rot_z=ang)
        for s_off in (-4.2, 4.2):
            geom.add_box(bm_mark, x_cw + ux * s_off + nx * (4.4 if s_off < 0 else -4.4),
                         y_cw + uy * s_off + ny * (4.4 if s_off < 0 else -4.4), 0.072, 0.40, 7.6, 0.018, mat_idx=0, rot_z=ang)

    geom.finish_bmesh_object(bm_mark, "Yuliangping_Markings_Median",
                             [mats["road_white"], mat_yellow, mats["granite_grey"], mats["lawn_grass"], mats["leaf_shrub"]], col)

    # 2 Cantilevered Traffic Signal Gantries at y=-64 and y=-148
    bm_g = bmesh.new()
    for yg, sname in ((-64.0, "sign_sign_yuliangping"), (-148.0, "sign_sign_huancheng")):
        xg = _ylp_cx(yg)
        for side in (-1, 1):
            px, py = xg + side * 9.4, yg
            _add_cyl(bm_g, (px, py, 0.0), (px, py, 6.4), 0.22, mat_idx=0, segs=10)
            _add_cyl(bm_g, (px, py, 5.9), (xg + side * 1.4, py, 5.9), 0.14, mat_idx=0, segs=8)
            for lx in (xg + side * 3.4, xg + side * 6.4):
                geom.add_box(bm_g, lx, py, 5.45, 0.46, 0.36, 1.32, mat_idx=1)
                for dz, mi in ((0.38, 2), (0.0, 4), (-0.38, 3)):
                    geom.add_box(bm_g, lx, py - 0.19 * side, 5.45 + dz, 0.24, 0.04, 0.24, mat_idx=mi)
        if sname in mats:
            geom.create_image_quad(f"Highway_Sign_{int(abs(yg))}", xg + 3.8, yg, 6.45, 3.6, 1.20, 0.0, mats[sname], col, double_sided=True)
    geom.finish_bmesh_object(bm_g, "Yuliangping_Traffic_Gantries",
                             [mats["steel_brushed"], mats["dark_metal"], mat_red, mat_green, mat_amber], col)

    # 1 Realistic Glass Bus Shelter (襄阳四中西门站) at (-261.8, -104.0) parallel to Yuliangping Ave
    bx, by, brot = -261.8, -104.0, ang
    bm_bs = bmesh.new()
    c, s = math.cos(brot), math.sin(brot)
    def bs_box(lx, ly, cz, sx, sy, sz, mi):
        geom.add_box(bm_bs, bx + lx * c - ly * s, by + lx * s + ly * c, cz, sx, sy, sz, mat_idx=mi, rot_z=brot)
    for lx in (-2.4, 0.0, 2.4):
        bs_box(lx, -0.55, 1.45, 0.12, 0.12, 2.90, 0)
    bs_box(0.0, -0.05, 2.92, 5.40, 1.65, 0.12, 0)
    bs_box(0.0, -0.05, 3.00, 5.25, 1.50, 0.04, 1)
    bs_box(0.0, -0.55, 1.55, 4.65, 0.04, 2.25, 1)
    bs_box(-0.9, -0.22, 0.52, 2.40, 0.45, 0.07, 2)
    for sx in (-1.9, -0.9, 0.1):
        bs_box(sx, -0.22, 0.28, 0.10, 0.36, 0.45, 2)
    bs_box(2.0, -0.15, 1.50, 1.28, 0.22, 2.20, 0)
    geom.finish_bmesh_object(bm_bs, "Bus_Shelter_Ximen", [mats["dark_metal"], mats["arch_glass"], mats["steel_brushed"]], col)
    if "sign_bus_stop" in mats:
        geom.create_image_quad("Bus_Shelter_Sign", bx + 2.0 * c + 0.01 * s, by + 2.0 * s - 0.01 * c, 1.50, 1.12, 1.96, brot + math.pi, mats["sign_bus_stop"], col, double_sided=True)

    # Dual-arm Streetlamps every 34m along 鱼梁坪大道 & 环城南路
    bm_l = bmesh.new()
    lamp_pts = [(_ylp_cx(y), float(y), ang) for y in range(-320, 280, 34)]
    lamp_pts += [(x, -212.0 + 0.16 * x, 0.0) for x in range(-220, 300, 34)]
    for lx, ly, la in lamp_pts:
        _add_cyl(bm_l, (lx, ly, 0.0), (lx, ly, 9.5), 0.13, mat_idx=0, segs=8)
        ca, sa = math.cos(la + math.pi * 0.5), math.sin(la + math.pi * 0.5)
        for side in (-1, 1):
            ax, ay = lx + side * 1.9 * ca, ly + side * 1.9 * sa
            _add_cyl(bm_l, (lx, ly, 8.9), (ax, ay, 9.55), 0.06, mat_idx=0, segs=6)
            geom.add_box(bm_l, ax, ay, 9.48, 0.52, 0.26, 0.10, mat_idx=1, rot_z=la)
    geom.finish_bmesh_object(bm_l, "City_Streetlamps", [mats["steel_brushed"], mats["lamp_warm"]], col)

    # 18 Realistic 3D Vehicles (never overlapping crosswalks!)
    bm_v = bmesh.new()
    car_specs = [
        (-286, "sedan", 0, 1), (-250, "suv", 1, -1), (-212, "bus", 4, 1), (-184, "sedan", 2, -1),
        (-158, "suv", 3, 1), (-112, "sedan", 1, -1), (-96, "sedan", 0, 1), (-52, "suv", 2, 1),
        (-28, "sedan", 3, -1), (6, "bus", 4, -1), (42, "sedan", 0, 1), (78, "suv", 1, -1),
        (114, "sedan", 2, 1), (154, "sedan", 3, -1), (195, "suv", 0, 1), (236, "sedan", 2, -1),
    ]
    for vy, kind, pi, d in car_specs:
        lane_off = (4.4 if d > 0 else -4.4)
        _add_vehicle(bm_v, _ylp_cx(vy) + nx * lane_off, float(vy), ang if d > 0 else ang + math.pi,
                     kind, pi, 5, 6, 7, 8)
    for vx, d in ((45.0, 1), (-65.0, -1)):
        _add_vehicle(bm_v, vx, -214.0 + 0.16 * vx, 0.16 if d > 0 else 0.16 + math.pi, "sedan", 0 if d > 0 else 3, 5, 6, 7, 8)
    geom.finish_bmesh_object(bm_v, "City_Vehicles", paints + [mats["arch_glass"], mats["dark_metal"], mats["lamp_warm"], mat_red], col)


def _build_context_buildings(osm_data, mats, col):
    # Muted reflective low-E fallback for Shuiyunshu Phase 2 towers (eliminates bright yellow/white glowing boxes)
    mats_s2 = dict(mats)
    mats_s2["arch_glass"] = _get_city_mat(mats, "glass_shuiyunshu_dark", "arch_glass", (0.05, 0.08, 0.11), rough=0.06, metal=0.28)
    mats_s2["warm_interior_lit"] = _get_city_mat(mats, "glass_shuiyunshu_warm", "dark_interior", (0.34, 0.27, 0.19), rough=0.16, metal=0.10)
    for i, b in enumerate(osm_data.get("shuiyunshu2Buildings", [])):
        pts = geom.poly_osm_to_bl(b["points"])
        fl = b.get("levels") or [11, 13, 15, 12, 14][i % 5]
        geom.build_detailed_building(f"Shuiyunshu2_Tower_{i}", pts, int(fl), 3.1, mats_s2, col,
                                     style="shuiyunshu", seed=200 + i, add_ac=False, add_penthouse=True)

    jp = osm_data.get("areas", {}).get("jingzhouPrimary")
    if jp:
        jp_pts = geom.poly_osm_to_bl(jp["points"])
        geom.create_ground_polygon("JingzhouPrimary_Ground", jp_pts, 0.03, mats["lawn_grass"], col)
        geom.create_ground_polygon("JingzhouPrimary_Court", [(-635, 18), (-555, 18), (-555, 92), (-635, 92)], 0.06, mats["track_red"], col)
        for k, (bx, by, bw, bd) in enumerate(((-640, 118, 66, 15), (-545, 58, 16, 62), (-640, -12, 62, 15))):
            bpts = [(bx - bw * 0.5, by - bd * 0.5), (bx + bw * 0.5, by - bd * 0.5),
                    (bx + bw * 0.5, by + bd * 0.5), (bx - bw * 0.5, by + bd * 0.5)]
            geom.build_detailed_building(f"JingzhouPrimary_Bldg_{k}", bpts, 4, 3.6, mats, col,
                                         style="campus_teaching", seed=500 + k, add_ac=False, add_penthouse=True)

    for i, b in enumerate(osm_data.get("contextBuildings", [])):
        pts = geom.poly_osm_to_bl(b["points"])
        fl = b.get("levels") or (4 + (i * 3) % 6)
        geom.build_detailed_building(f"Context_Bldg_{i}", pts, int(fl), 3.2, mats, col,
                                     style="context", seed=700 + i, add_ac=False, add_penthouse=True)


def build_city_roads(osm_data, mats):
    root = geom.get_collection("City_Roads_Context")
    c_ter = geom.get_collection("City_Terrain", root)
    c_rd = geom.get_collection("City_Roads", root)
    c_ctx = geom.get_collection("Context_Buildings", root)
    _build_terrain_river_horizon(mats, c_ter)
    _build_osm_roads(osm_data, mats, c_rd)
    _build_yuliangping_streetscape(mats, c_rd)
    _build_context_buildings(osm_data, mats, c_ctx)
    _build_urban_horizon(mats, c_ctx)
    return root
