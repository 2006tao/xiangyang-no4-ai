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


def _add_cyl(bm, p1, p2, r, mat_idx=0, segs=10):
    d = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    length = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if length < 1e-4:
        return
    from mathutils import Vector
    vec = Vector(d).normalized()
    rot = vec.to_track_quat("Z", "Y").to_matrix().to_4x4()
    mid = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, (p1[2] + p2[2]) * 0.5)
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                                radius1=r, radius2=r, depth=length, matrix=Matrix.Translation(mid) @ rot)
    vs = set(ret["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def _ylp_cx(y):
    """Smooth centerline X of 鱼梁坪大道 along y in [-850..820], keeping east curb clear of campus fence."""
    return -276.2 - 0.162 * (y + 76.0)


def _ylp_ang():
    return math.atan2(1.0, -0.162)  # ~1.731 rad (heading north-northwest)


def _build_terrain_river_horizon(mats, col):
    geom.create_ground_polygon("City_Base_Grass", [(-1800, -1600), (1800, -1600), (1800, 1800), (-1800, 1800)], -0.06, mats["lawn_grass"], col)
    geom.create_ground_polygon("City_Concrete_Skirt", [(-950, -900), (950, -900), (950, 850), (-950, 850)], -0.03, mats["concrete_sidewalk"], col)
    geom.create_ground_polygon("Han_River_Water", [(-2200, 780), (2200, 780), (2200, 1550), (-2200, 1550)], -0.40, mats["water_lake"], col)
    for yb in (776.0, 1554.0):
        geom.create_road_ribbon(f"Han_River_Bank_{int(yb)}", [(-2200, yb), (2200, yb)], 10.0, -0.25, mats["granite_grey"], col, thickness=0.45)

    # 东津大桥 cable-stayed twin A-frame towers & deck at x=-220, y=1100
    bm_br = bmesh.new()
    geom.add_box(bm_br, -220.0, 1165.0, 12.0, 26.0, 900.0, 1.8, mat_idx=0)
    geom.add_box(bm_br, -220.0, 1165.0, 12.95, 22.0, 900.0, 0.2, mat_idx=1)
    for yt in (990.0, 1250.0):
        for sx in (-13.5, 13.5):
            _add_cyl(bm_br, (-220.0 + sx, yt, -2.0), (-220.0 + sx * 0.25, yt, 82.0), 1.65, mat_idx=2, segs=12)
        geom.add_box(bm_br, -220.0, yt, 46.0, 16.0, 3.2, 2.8, mat_idx=2)
        geom.add_box(bm_br, -220.0, yt, 72.0, 9.0, 3.2, 3.2, mat_idx=2)
        for k in range(1, 9):
            dy = k * 14.0
            for dir_y in (-1, 1):
                for sx in (-11.0, 11.0):
                    _add_cyl(bm_br, (-220.0 + sx * 0.28, yt, 60.0 + k * 2.4), (-220.0 + sx, yt + dir_y * dy, 12.8), 0.14, mat_idx=3, segs=6)
    geom.finish_bmesh_object(bm_br, "Dongjin_Bridge", [mats["concrete_sidewalk"], mats["asphalt_worn"], mats["dark_metal"], mats["steel_brushed"]], col)

    # Distant low-poly 襄阳 rolling hills silhouette (y > 1650)
    bm_h = bmesh.new()
    rng = random.Random(42)
    xs = list(range(-2400, 2401, 200))
    ys = [1680.0, 1920.0, 2250.0]
    grid = []
    for r, y in enumerate(ys):
        row = []
        for c, x in enumerate(xs):
            h = 0.0 if r == 0 else (55.0 + 55.0 * abs(math.sin(x * 0.0022 + r)) + rng.uniform(0, 28.0)) * (1.2 if r == 2 else 0.85)
            row.append(bm_h.verts.new((x, y, h - 0.1)))
        grid.append(row)
    for r in range(len(ys) - 1):
        for c in range(len(xs) - 1):
            f = bm_h.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))
            f.material_index = 0 if r == 0 else 1
    geom.finish_bmesh_object(bm_h, "Xiangyang_Distant_Hills", [mats["leaf_camphor"], mats["granite_grey"]], col)


def _build_osm_roads(osm_data, mats, col):
    roads = osm_data.get("cityRoads") or osm_data.get("roads", [])
    for idx, r in enumerate(roads):
        name = r.get("name", "")
        hw = r.get("highway", "")
        if "鱼梁坪" in name:
            continue
        pts_bl = [geom.osm_to_bl(p) for p in r.get("points", [])]
        for ci, chain in enumerate(_clip_polyline(pts_bl)):
            if "环城南路" in name or hw == "trunk":
                w, mk_curb = 20.0, True
            elif "辅路" in name or hw in ("secondary", "secondary_link"):
                w, mk_curb = 12.0, ("辅路" in name or "环城" in name)
            elif hw in ("tertiary", "tertiary_link"):
                w, mk_curb = 11.0, False
            elif hw == "footway":
                w, mk_curb = 3.0, False
            else:
                w, mk_curb = 8.0, False
            geom.create_road_ribbon(f"CityRoad_{idx}_{ci}", chain, w, 0.05, mats["asphalt_worn"], col)
            if w >= 8.0 and hw != "trunk":
                for side in (-1, 1):
                    sw_pts = _offset_poly(chain, side * (w * 0.5 + 1.6))
                    geom.create_road_ribbon(f"CitySW_{idx}_{ci}_{side}", sw_pts, 3.2, 0.05, mats["concrete_sidewalk"], col, thickness=0.09)
                    if mk_curb:
                        cb_pts = _offset_poly(chain, side * (w * 0.5 + 0.11))
                        geom.create_road_ribbon(f"CityCurb_{idx}_{ci}_{side}", cb_pts, 0.22, 0.05, mats["granite_grey"], col, thickness=0.11)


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

    # Roadbed y in [-850..820] along _ylp_cx(y)
    ylp_pts = [(_ylp_cx(y), float(y)) for y in range(-850, 821, 50)]
    geom.create_road_ribbon("Yuliangping_Asphalt", ylp_pts, 18.0, 0.05, mats["asphalt_worn"], col)
    for side in (-1, 1):
        geom.create_road_ribbon(f"Yuliangping_SW_{side}", _offset_poly(ylp_pts, side * 10.6), 3.2, 0.05, mats["concrete_sidewalk"], col, thickness=0.09)
        geom.create_road_ribbon(f"Yuliangping_Curb_{side}", _offset_poly(ylp_pts, side * 9.11), 0.22, 0.05, mats["granite_grey"], col, thickness=0.11)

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
        # Median shrubs
        for sy in range(int(y0) + 4, int(y1) - 3, 6):
            sx = _ylp_cx(sy)
            ret = bmesh.ops.create_icosphere(bm_mark, subdivisions=1, radius=0.52, matrix=Matrix.Translation((sx, sy, 0.52)))
            for f in bm_mark.faces:
                if all(v in set(ret["verts"]) for v in f.verts):
                    f.material_index = 4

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
    for i, b in enumerate(osm_data.get("shuiyunshu2Buildings", [])):
        pts = geom.poly_osm_to_bl(b["points"])
        fl = b.get("levels") or [11, 13, 15, 12, 14][i % 5]
        geom.build_detailed_building(f"Shuiyunshu2_Tower_{i}", pts, int(fl), 3.1, mats, col,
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
    return root
