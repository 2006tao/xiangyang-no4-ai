"""1:1 Architectural Builder for Xiangyang No.4 High School (Huancheng South Rd Campus).
Builds campus grounds, Zhishan Plaza, perimeter fence, photo-exact South Gate, Open Marble
Book, School Crest Stone, Flagpole Podium, West Gate, all 46 buildings + 5 relations,
Zhishan Rotunda, entrance colonnades, 3D gold plaques, banners, and walk-in classroom.
"""
import math
import bmesh
from mathutils import Matrix, Vector

from geom import (
    add_box,
    build_detailed_building,
    create_3d_text,
    create_ground_polygon,
    create_image_quad,
    finish_bmesh_object,
    get_collection,
    poly_center,
    poly_longest_angle,
    poly_osm_to_bl,
)


def _norm_ang(ang):
    while ang > math.pi * 0.5:
        ang -= math.pi
    while ang <= -math.pi * 0.5:
        ang += math.pi
    return ang


def _l2w(cx, cy, rot_z, lx, ly):
    ca, sa = math.cos(rot_z), math.sin(rot_z)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


def _lbox(bm, cx, cy, rot_z, lx, ly, cz, sx, sy, sz, mat_idx=0):
    wx, wy = _l2w(cx, cy, rot_z, lx, ly)
    add_box(bm, wx, wy, cz, sx, sy, sz, mat_idx=mat_idx, rot_z=rot_z)


def _cyl(bm, cx, cy, cz, r1, r2, h, segs=24, mat_idx=0):
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=h, matrix=Matrix.Translation((cx, cy, cz)))
    vs = set(ret["verts"])
    seen = set()
    for v in vs:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                if all(fv in vs for fv in f.verts):
                    f.material_index = mat_idx


def _build_grounds_and_fence(osm_data, mats, col):
    areas = osm_data.get("areas", {})
    campus_pts = poly_osm_to_bl(areas["campus"]["points"])
    create_ground_polygon("Campus_Lawn", campus_pts, 0.02, mats["lawn_grass"], col)
    for pk in ("tuozhanPark", "baiguoGarden", "southWestPark"):
        if pk in areas:
            create_ground_polygon(f"Campus_{pk}", poly_osm_to_bl(areas[pk]["points"]), 0.04, mats["lawn_grass"], col)

    zhishan = next((r for r in osm_data.get("campusRelations", []) if r["id"] == 15034904), None)
    if zhishan:
        for i, outer in enumerate(zhishan["outers"]):
            create_ground_polygon(f"Zhishan_Plaza_{i}", poly_osm_to_bl(outer), 0.08, mats["paver_plaza"], col)
        bm_curb = bmesh.new()
        for i, inner in enumerate(zhishan["inners"]):
            pts = poly_osm_to_bl(inner)
            create_ground_polygon(f"Zhishan_Flowerbed_{i}", pts, 0.16, mats["lawn_grass"], col)
            for j in range(len(pts)):
                x1, y1 = pts[j]
                x2, y2 = pts[(j + 1) % len(pts)]
                elen = math.hypot(x2 - x1, y2 - y1)
                if elen >= 0.3:
                    ang, mx, my = math.atan2(y2 - y1, x2 - x1), (x1 + x2) * 0.5, (y1 + y2) * 0.5
                    add_box(bm_curb, mx, my, 0.13, elen + 0.25, 0.42, 0.10, 0, ang)
                    add_box(bm_curb, mx, my, 0.21, elen + 0.18, 0.28, 0.07, 1, ang)
        finish_bmesh_object(bm_curb, "Zhishan_Flowerbed_Curbs", [mats["granite_warm"], mats["granite_grey"]], col)

    bm_seal = bmesh.new()
    ang_p = 0.136
    for y_loc in (-142.0, -130.0, -70.0, -52.0, -34.0, -16.0):
        add_box(bm_seal, 19.0 - (y_loc + 80.0) * math.sin(ang_p) * 0.15, y_loc, 0.09, 26.0, 0.75, 0.02, 0, ang_p)
    for lx in (-9.5, -3.2, 3.2, 9.5):
        for y0, y1 in ((-148.0, -120.0), (-82.0, -10.0)):
            wx, wy = _l2w(20.0, (y0 + y1) * 0.5, ang_p, lx, 0.0)
            add_box(bm_seal, wx, wy, 0.09, 0.65, y1 - y0, 0.02, 0, ang_p)
    finish_bmesh_object(bm_seal, "Zhishan_Seal_Grid_Pavers", [mats["paver_dark"]], col)

    bm_f = bmesh.new()
    for i in range(len(campus_pts)):
        x1, y1 = campus_pts[i]
        x2, y2 = campus_pts[(i + 1) % len(campus_pts)]
        elen = math.hypot(x2 - x1, y2 - y1)
        if elen < 1.5:
            continue
        ang, nb = math.atan2(y2 - y1, x2 - x1), max(1, int(elen / 3.4))
        step, ux, uy = elen / nb, (x2 - x1) / elen, (y2 - y1) / elen
        for b in range(nb):
            mx, my = x1 + ux * ((b + 0.5) * step), y1 + uy * ((b + 0.5) * step)
            if (-25.0 <= mx <= 88.0 and my < -130.0) or math.hypot(mx - 26.4, my + 156.7) < 42.0 or math.hypot(mx + 227.4, my + 68.6) < 42.0:
                continue
            add_box(bm_f, mx, my, 0.28, step, 0.34, 0.56, 0, ang)
            add_box(bm_f, mx, my, 0.62, step, 0.06, 0.06, 1, ang)
            add_box(bm_f, mx, my, 2.08, step, 0.06, 0.06, 1, ang)
            pk_n = max(3, int(step / 0.24))
            for k in range(pk_n):
                off = -step * 0.48 + (k + 0.5) * (step * 0.96 / pk_n)
                add_box(bm_f, mx + ux * off, my + uy * off, 1.35, 0.04, 0.04, 1.48, 1, ang)
            px, py = x1 + ux * (b * step), y1 + uy * (b * step)
            add_box(bm_f, px, py, 1.12, 0.46, 0.46, 2.24, 0, ang)
            add_box(bm_f, px, py, 2.28, 0.54, 0.54, 0.10, 2, ang)
    finish_bmesh_object(bm_f, "Campus_Perimeter_Fence", [mats["granite_warm"], mats["dark_metal"], mats["granite_grey"]], col)


def _build_south_gate(gate_b, mats, col):
    cx, cy = 26.4, -156.73
    ang = _norm_ang(poly_longest_angle(poly_osm_to_bl(gate_b["points"])))
    bm = bmesh.new()
    mat_list = [mats["granite_warm"], mats["terracotta_red"], mats["dark_roof"], mats["dark_metal"],
                mats["arch_glass"], mats["wood_slat"], mats["dark_interior"], mats["steel_brushed"], mats["granite_grey"]]
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.08, 60.0, 11.0, 0.16, 8)
    # 4 granite columns (2.6m x 3.2m) + outer solid wing walls with 3 slit windows each
    for col_x in (-21.7, -11.3, 11.3, 21.7):
        _lbox(bm, cx, cy, ang, col_x, 0.0, 4.10, 2.6, 3.2, 8.20, 0)
        for rz in (1.1, 2.2, 3.3, 4.4, 5.5, 6.6, 7.7):
            _lbox(bm, cx, cy, ang, col_x, 0.0, rz, 2.68, 3.28, 0.06, 2)
    for side in (-1, 1):
        wx_c, bx = side * 26.2, side * 16.5
        _lbox(bm, cx, cy, ang, wx_c, 0.0, 4.10, 6.4, 3.2, 8.20, 0)
        for rz in (1.1, 2.2, 3.3, 4.4, 5.5, 6.6, 7.7):
            _lbox(bm, cx, cy, ang, wx_c, 0.0, rz, 6.44, 3.26, 0.05, 2)
        for sx in (-1.75, 0.0, 1.75):
            for fy in (-1.62, 1.62):
                _lbox(bm, cx, cy, ang, wx_c + sx, fy, 4.30, 0.68, 0.14, 6.20, 3)
                _lbox(bm, cx, cy, ang, wx_c + sx, fy * 1.025, 4.30, 0.56, 0.06, 6.04, 4)
        # Terracotta perforated lattice transom panels (z=5.4..8.0m) + inner wall returns
        _lbox(bm, cx, cy, ang, bx, 0.0, 6.70, 7.80, 0.12, 2.50, 6)
        _lbox(bm, cx, cy, ang, bx, 0.0, 8.05, 7.90, 0.36, 0.24, 1)
        _lbox(bm, cx, cy, ang, bx, 0.0, 5.38, 7.90, 0.36, 0.22, 1)
        for gz in (5.92, 6.46, 7.00, 7.54):
            for fy in (-0.14, 0.14):
                _lbox(bm, cx, cy, ang, bx, fy, gz, 7.72, 0.10, 0.10, 1)
        for k in range(11):
            for fy in (-0.14, 0.14):
                _lbox(bm, cx, cy, ang, bx - 3.6 + k * 0.72, fy, 6.70, 0.10, 0.10, 2.52, 1)
        for rx in (side * 12.64, side * 20.36):
            _lbox(bm, cx, cy, ang, rx, 0.0, 6.70, 0.12, 3.10, 2.52, 1)
        for tx in (-1.8, 0.0, 1.8):
            _lbox(bm, cx, cy, ang, bx + tx, 0.0, 0.62, 0.22, 1.15, 0.96, 7)

    # Horizontal lintel, stepped dark coping, plaque recesses, timber soffit slats & gate rails
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 9.45, 59.2, 9.50, 2.50, 0)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 10.90, 59.8, 9.90, 0.48, 8)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 11.35, 60.2, 10.2, 0.46, 2)
    for fy in (-4.68, 4.68):
        _lbox(bm, cx, cy, ang, 0.0, fy, 9.50, 16.4, 0.24, 2.75, 1)
    for k in range(25):
        _lbox(bm, cx, cy, ang, 0.0, -4.2 + k * 0.35, 8.15, 20.0, 0.18, 0.08, 5)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.18, 20.0, 0.12, 0.04, 3)
    for sx in (-8.4, 8.4):
        _lbox(bm, cx, cy, ang, sx, 0.0, 0.96, 3.0, 0.36, 1.56, 3)
    finish_bmesh_object(bm, "SouthGate_Main", mat_list, col)

    for sign_y, r_off, suf in ((-4.82, 0.0, "S"), (4.82, math.pi, "N")):
        px, py = _l2w(cx, cy, ang, 0.0, sign_y)
        create_image_quad(f"SouthGate_Plaque_{suf}", px, py, 9.50, 16.0, 2.50, ang + r_off, mats["sign_south_gate_plaque"], col)
    bx, by = _l2w(cx, cy, ang, 0.0, -1.85)
    create_image_quad("SouthGate_Banner_Welcome", bx, by, 6.20, 18.6, 1.95, ang, mats["sign_banner_welcome"], col, double_sided=True)


def _build_open_book(ang, mats, col):
    cx, cy = 31.74, -179.70
    bm = bmesh.new()
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.19, 14.0, 14.0, 0.08, 0)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.21, 12.6, 12.6, 0.08, 1)
    _lbox(bm, cx, cy, ang, 0.0, 6.65, 0.58, 13.8, 0.65, 0.75, 2)
    for sx in (-6.65, 6.65):
        _lbox(bm, cx, cy, ang, sx, 0.0, 0.58, 0.65, 13.8, 0.75, 2)
    for hx in (-4.4, 4.4):
        _lbox(bm, cx, cy, ang, hx, -6.65, 0.58, 5.0, 0.65, 0.75, 2)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.34, 9.2, 7.6, 0.20, 3)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.54, 7.8, 6.2, 0.20, 3)
    for step in range(5):
        f = step / 4.0
        _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.72 + f * 0.62, 6.8 - f * 2.0, 5.2 - f * 1.8, 0.20, 4)
    _lbox(bm, cx, cy, ang, 0.0, 0.2, 1.56, 3.8, 2.2, 0.42, 5)
    finish_bmesh_object(bm, "SouthGate_OpenBook_Base", [mats["paver_dark"], mats["paver_plaza"], mats["leaf_shrub"], mats["granite_warm"], mats["lawn_grass"], mats["white_marble"]], col)

    bm_bk = bmesh.new()
    uv_layer = bm_bk.loops.layers.uv.new("UVMap")
    nx, ny = 24, 10
    tilt = Matrix.Translation((cx, cy, 2.08)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(24.0), 4, "X")
    top_g, bot_g = [], []
    for j in range(ny + 1):
        ly = (j / ny - 0.5) * 3.8
        row_t, row_b = [], []
        for i in range(nx + 1):
            u = i / nx
            s = abs(u - 0.5) * 2.0
            cz = -0.16 + 0.42 * math.sin(s * math.pi * 0.78) + 0.08 * s
            row_t.append(bm_bk.verts.new(tilt @ Vector(((u - 0.5) * 5.8, ly, cz))))
            row_b.append(bm_bk.verts.new(tilt @ Vector(((u - 0.5) * 5.8, ly, cz - 0.36 * (0.65 + 0.35 * (1.0 - s))))))
        top_g.append(row_t)
        bot_g.append(row_b)
    for j in range(ny):
        for i in range(nx):
            f_t = bm_bk.faces.new((top_g[j][i], top_g[j][i + 1], top_g[j + 1][i + 1], top_g[j + 1][i]))
            f_t.material_index = 1
            for loop, uv in zip(f_t.loops, [(i / nx, j / ny), ((i + 1) / nx, j / ny), ((i + 1) / nx, (j + 1) / ny), (i / nx, (j + 1) / ny)]):
                loop[uv_layer].uv = uv
            bm_bk.faces.new((bot_g[j][i], bot_g[j + 1][i], bot_g[j + 1][i + 1], bot_g[j][i + 1])).material_index = 0
    for i in range(nx):
        for j, rev in ((0, False), (ny, True)):
            vs = (bot_g[j][i], bot_g[j][i + 1], top_g[j][i + 1], top_g[j][i])
            bm_bk.faces.new(list(reversed(vs)) if rev else vs).material_index = 0
    for j in range(ny):
        for i, rev in ((0, True), (nx, False)):
            vs = (bot_g[j][i], bot_g[j + 1][i], top_g[j + 1][i], top_g[j][i])
            bm_bk.faces.new(list(reversed(vs)) if rev else vs).material_index = 0
    finish_bmesh_object(bm_bk, "SouthGate_OpenBook_Sculpture", [mats["white_marble"], mats["sign_open_book_pages"]], col)


def _build_crest_flag_westgate(mats, col):
    # 校徽石 (20.83, -106.08)
    bm_c = bmesh.new()
    cx, cy = 20.83, -106.08
    _cyl(bm_c, cx, cy, 0.27, 4.8, 4.8, 0.22, 32, 0)
    _cyl(bm_c, cx, cy, 0.49, 3.8, 3.8, 0.22, 32, 0)
    add_box(bm_c, cx, cy, 2.25, 2.6, 1.05, 3.30, 1, 0.136)
    add_box(bm_c, cx, cy, 3.98, 2.3, 0.90, 0.24, 1, 0.136)
    for dy in (-0.54, 0.54):
        mx, my = _l2w(cx, cy, 0.136, 0.0, dy)
        m = Matrix.Translation((mx, my, 2.55)) @ Matrix.Rotation(0.136, 4, "Z") @ Matrix.Rotation(math.pi * 0.5, 4, "X")
        for rad, dep, mi in ((0.78, 0.10, 2), (0.86, 0.05, 3)):
            ret = bmesh.ops.create_cone(bm_c, cap_ends=True, segments=28, radius1=rad, radius2=rad, depth=dep, matrix=m)
            vs = set(ret["verts"])
            for f in bm_c.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = mi
    finish_bmesh_object(bm_c, "School_Crest_Monolith", [mats["granite_warm"], mats["white_marble"], mats["terracotta_red"], mats["gold_metal"]], col)

    # 升旗台 (4.38, 4.5)
    fx, fy, fang = 4.38, 4.50, 0.145
    bm_fl = bmesh.new()
    for sz_x, sz_y, cz in ((9.2, 7.6, 0.23), (7.4, 5.8, 0.53), (5.6, 4.2, 0.83)):
        _lbox(bm_fl, fx, fy, fang, 0.0, 0.0, cz, sz_x, sz_y, 0.30, 0)
    for st in range(4):
        _lbox(bm_fl, fx, fy, fang, 0.0, -3.5 + st * 0.45, 0.18 + st * 0.20, 3.6, 0.46, 0.20, 1)
    for rx in (-2.6, 2.6):
        _lbox(bm_fl, fx, fy, fang, rx, 0.0, 1.38, 0.06, 4.0, 0.82, 2)
    _cyl(bm_fl, fx, fy, 8.98, 0.11, 0.055, 16.0, 18, 2)
    bmesh.ops.create_icosphere(bm_fl, subdivisions=2, radius=0.14, matrix=Matrix.Translation((fx, fy, 17.08)))
    for f in bm_fl.faces:
        if f.calc_center_median().z > 16.95:
            f.material_index = 3
    nx, ny = 18, 10
    grid = [[bm_fl.verts.new((*_l2w(fx, fy, fang, 0.08 + (i / nx) * 2.88, 0.18 * math.sin((i / nx) * 5.2) * (i / nx)), 14.85 + (j / ny) * 1.92)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            bm_fl.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])).material_index = 3 if (i < 4 and j >= 6) else 4
    finish_bmesh_object(bm_fl, "Flagpole_Podium", [mats["white_marble"], mats["granite_warm"], mats["steel_brushed"], mats["gold_metal"], mats["terracotta_red"]], col)

    # 西门 (-227.39, -68.6) & monument wall 1123911267 (-226.44, -81.56)
    wx, wy, wang = -227.39, -68.60, -math.pi * 0.5 + 0.155
    bm_wg = bmesh.new()
    for sx in (-7.2, 7.2):
        _lbox(bm_wg, wx, wy, wang, sx, 0.0, 2.75, 1.8, 4.4, 5.50, 0)
        _lbox(bm_wg, wx, wy, wang, sx, 0.0, 2.75, 1.92, 0.45, 5.54, 1)
    _lbox(bm_wg, wx, wy, wang, 0.0, 0.0, 6.20, 17.6, 6.2, 1.45, 0)
    _lbox(bm_wg, wx, wy, wang, 0.0, 0.0, 7.05, 18.0, 6.6, 0.30, 1)
    for k in range(13):
        _lbox(bm_wg, wx, wy, wang, 0.0, -2.4 + k * 0.4, 5.44, 13.0, 0.18, 0.08, 2)
    _lbox(bm_wg, wx, wy, wang, 0.0, 0.0, 0.10, 13.0, 0.12, 0.04, 3)
    mx, my, mang = -226.44, -81.56, -math.pi * 0.5 + 0.165
    _lbox(bm_wg, mx, my, mang, 0.0, 0.0, 0.25, 15.2, 2.2, 0.50, 4)
    _lbox(bm_wg, mx, my, mang, 0.0, 0.0, 1.95, 14.2, 1.15, 2.90, 0)
    _lbox(bm_wg, mx, my, mang, 0.0, 0.0, 3.48, 14.5, 1.30, 0.18, 1)
    finish_bmesh_object(bm_wg, "WestGate_Complex", [mats["granite_warm"], mats["bronze_metal"], mats["wood_slat"], mats["dark_metal"], mats["granite_grey"]], col)

    create_image_quad("WestGate_Banner", wx, wy, 5.05, 11.6, 1.25, wang, mats["sign_banner_westgate"], col, double_sided=True)
    qx, qy = _l2w(mx, my, mang, 0.0, -0.60)
    create_image_quad("WestGate_Monument_Plaque", qx, qy, 2.05, 11.2, 2.20, mang, mats["sign_west_gate_plaque"], col)
    tx, ty = _l2w(mx, my, mang, 0.0, -0.68)
    create_3d_text("WestGate_GoldText", "湖北襄阳四中", tx, ty, 2.28, 1.18, mang, mats["gold_metal"], col, extrude=0.06)


def _add_dorm_solar_panels(bm, pts, top_z, ang):
    cx, cy = poly_center(pts)
    for row in (-1.2, 1.2):
        for col_i in range(-2, 3):
            wx, wy = _l2w(cx, cy, ang, col_i * 3.8, row * 2.2)
            _cyl(bm, wx, wy, top_z + 1.15, 0.24, 0.24, 1.9, 12, 0)
            m = Matrix.Translation((wx, wy, top_z + 0.68)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(32.0), 4, "X") @ Matrix.Diagonal((1.8, 1.25, 0.06, 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            vs = set(ret["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = 1


def _build_zhishan_rotunda_and_gym_vault(r_gym, mats, col):
    # 至善楼 Circular Glazed Rotunda at (78.0, -108.5)
    cx, cy = 78.0, -108.5
    bm = bmesh.new()
    _cyl(bm, cx, cy, 0.55, 11.4, 11.4, 1.10, 36, 0)
    _cyl(bm, cx, cy, 4.95, 10.6, 10.6, 7.70, 36, 1)
    _cyl(bm, cx, cy, 5.05, 11.15, 11.15, 0.90, 36, 0)
    _cyl(bm, cx, cy, 9.15, 11.35, 11.35, 0.70, 36, 0)
    for i in range(36):
        a = 2.0 * math.pi * i / 36
        add_box(bm, cx + math.cos(a) * 10.85, cy + math.sin(a) * 10.85, 5.10, 0.22, 0.34, 7.90, 2, a)
    ret = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=10.4, matrix=Matrix.Translation((cx, cy, 9.35)) @ Matrix.Diagonal((1.0, 1.0, 0.36, 1.0)))
    for v in ret["verts"]:
        v.co.z = max(v.co.z, 9.30)
    vs = set(ret["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = 1
    for i in range(12):
        add_box(bm, cx, cy, 11.2, 20.8, 0.14, 0.14, 2, math.pi * i / 12.0)
    finish_bmesh_object(bm, "Zhishan_Circular_Rotunda", [mats["granite_warm"], mats["arch_glass"], mats["dark_metal"]], col)

    # 体育馆 T1 curved silver-grey roof + inner 游泳馆 blue skylight (strictly aligned to gym footprint!)
    if r_gym:
        o_pts = poly_osm_to_bl(r_gym["outers"][0])
        build_detailed_building("Campus_Gym_T1", o_pts, 3, 4.5, mats, col, style="campus_teaching", seed=77, add_penthouse=False)
        gcx, gcy = poly_center(o_pts)
        gang = _norm_ang(poly_longest_angle(o_pts))
        bm_g = bmesh.new()
        for k in range(10):
            s = (k - 4.5) / 4.5
            _lbox(bm_g, gcx, gcy, gang, 0.0, s * 22.0, 13.7 + 2.6 * (1.0 - s * s), 68.0, 5.0, 0.45, 0)
        finish_bmesh_object(bm_g, "Campus_Gym_T1_Roofs", [mats["steel_brushed"], mats["arch_glass"]], col)


def _carve_and_build_classroom(mingde_obj, mats, col):
    bm_m = bmesh.new()
    bm_m.from_mesh(mingde_obj.data)
    # Remove any outer Mingde building shell/core faces intersecting the walk-in classroom volume
    to_del = [
        f for f in bm_m.faces
        if any(-58.0 <= v.co.x <= -39.0 and -39.5 <= v.co.y <= -22.0 and -0.1 <= v.co.z <= 4.35 for v in f.verts)
    ]
    if to_del:
        bmesh.ops.delete(bm_m, geom=to_del, context="FACES")
    bm_m.to_mesh(mingde_obj.data)
    bm_m.free()

    cx, cy, cz, ang = -50.0, -32.0, 0.25, 0.155
    bm = bmesh.new()
    mat_list = [mats["paver_plaza"], mats["interior_plaster_white"], mats["classroom_desk_wood"], mats["dark_metal"], mats["arch_glass"], mats["lamp_warm"], mats["classroom_blackboard"]]
    _lbox(bm, cx, cy, ang, 0.0, 0.0, cz - 0.04, 10.0, 8.5, 0.08, 0)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, cz + 3.70, 10.0, 8.5, 0.10, 1)
    _lbox(bm, cx, cy, ang, 0.0, 4.25, cz + 1.85, 10.0, 0.20, 3.70, 1)
    _lbox(bm, cx, cy, ang, 0.0, -4.25, cz + 1.85, 10.0, 0.20, 3.70, 1)
    _lbox(bm, cx, cy, ang, -5.0, 0.0, cz + 1.85, 0.20, 8.5, 3.70, 1)
    _lbox(bm, cx, cy, ang, 5.0, -0.8, cz + 0.50, 0.20, 6.9, 1.00, 1)
    _lbox(bm, cx, cy, ang, 5.0, 0.0, cz + 3.35, 0.20, 8.5, 0.70, 1)
    for wy in (-2.5, 0.2):
        _lbox(bm, cx, cy, ang, 5.0, wy, cz + 2.0, 0.06, 2.2, 2.0, 4)
        _lbox(bm, cx, cy, ang, 5.0, wy - 1.15, cz + 2.0, 0.16, 0.10, 2.0, 3)
    _lbox(bm, cx, cy, ang, 0.0, 3.45, cz + 0.11, 3.8, 1.35, 0.22, 2)
    _lbox(bm, cx, cy, ang, 1.1, 3.35, cz + 0.72, 0.90, 0.65, 1.00, 2)
    _lbox(bm, cx, cy, ang, 0.0, 4.10, cz + 1.95, 4.40, 0.06, 1.38, 6)
    _lbox(bm, cx, cy, ang, 0.0, 4.05, cz + 1.24, 4.50, 0.14, 0.06, 3)
    for ci in range(4):
        dx = -3.15 + ci * 2.10
        for ri in range(6):
            dy = 1.75 - ri * 0.95
            _lbox(bm, cx, cy, ang, dx, dy, cz + 0.74, 1.25, 0.52, 0.04, 2)
            for lx_o in (-0.54, 0.54):
                _lbox(bm, cx, cy, ang, dx + lx_o, dy, cz + 0.37, 0.05, 0.44, 0.72, 3)
            _lbox(bm, cx, cy, ang, dx, dy - 0.38, cz + 0.44, 0.92, 0.34, 0.04, 2)
            _lbox(bm, cx, cy, ang, dx, dy - 0.54, cz + 0.66, 0.92, 0.04, 0.42, 2)
    for lx in (-2.2, 2.2):
        for ly in (-2.2, 0.0, 2.2):
            _lbox(bm, cx, cy, ang, lx, ly, cz + 3.63, 1.25, 0.36, 0.05, 5)
    finish_bmesh_object(bm, "Mingde_Classroom_1to1", mat_list, col)


def _build_colonnades_plaques_banners(mats, col):
    bm_col = bmesh.new()
    # 0=granite_grey, 1=white_marble(columns), 2=paver_dark(plinths), 3=arch_glass, 4=warm_interior_lit, 5=dark_metal, 6=corridor_led_warm, 7=granite_warm
    col_mats = [
        mats["granite_grey"], mats["white_marble"], mats["paver_dark"],
        mats["arch_glass"], mats["warm_interior_lit"], mats["dark_metal"],
        mats["corridor_led_warm"], mats["granite_warm"],
    ]
    landmarks = [
        ("Mingde", -44.4, -18.5, math.pi * 0.5 + 0.155, "明德楼", True, 5.2, 1.15, "sign_plaque_mingde_red"),
        ("Lide", 52.8, 2.5, -math.pi * 0.5 + 0.153, "立德楼", True, 5.2, 1.15, "sign_plaque_lide_red"),
        ("Houde", 78.0, 74.0, 0.130, "厚德楼", True, 5.2, 1.15, "sign_plaque_houde_red"),
        ("Zhishan", 103.5, -104.8, 0.147, "至善楼", True, 5.2, 1.15, "sign_plaque_zhishan_red"),
        ("Zhizhen", -52.0, -105.5, math.pi + 0.152, "至真楼", True, 5.2, 1.15, None),
        ("Zhimei", 2.0, 15.2, 0.156, "至美楼", True, 5.2, 1.15, None),
        ("Baiweixuan", 4.0, 183.5, 0.148, "百味轩", True, 4.8, 1.10, None),
        ("Siweixuan", 76.0, 207.5, 0.148, "思味轩", True, 4.8, 1.10, None),
        ("Gymnasium", -134.8, -15.0, math.pi * 0.5 + 0.150, "襄阳四中体育馆", False, 10.5, 1.35, None),
    ]
    for lname, x, y, r_z, txt, has_c, pz, tsz, red_sign in landmarks:
        if has_c:
            # Stepped dry-hung grey granite entrance platform & stairs (step_74.png & ai_corridor_sunset_ref!)
            _lbox(bm_col, x, y, r_z, 0.0, -2.0, 0.24, 17.6, 5.4, 0.48, 0)
            _lbox(bm_col, x, y, r_z, 0.0, -4.9, 0.12, 15.0, 1.4, 0.24, 0)
            # Paired tall white cylindrical columns on square dark-grey granite plinth bases (step_109.png!)
            for px in (-7.2, -5.8, -2.4, 2.4, 5.8, 7.2):
                _lbox(bm_col, x, y, r_z, px, -3.7, 0.92, 0.88, 0.88, 1.05, 2)
                cx_p, cy_p = _l2w(x, y, r_z, px, -3.7)
                _cyl(bm_col, cx_p, cy_p, 3.35, 0.34, 0.32, 3.85, 16, 1)
            # Tall stately dry-hung grey granite portico entablature beam + recessed ceiling LEDs
            _lbox(bm_col, x, y, r_z, 0.0, -2.2, 6.05, 18.2, 4.6, 1.85, 0)
            _lbox(bm_col, x, y, r_z, 0.0, -2.2, 7.05, 18.6, 4.9, 0.20, 2)
            for lx in (-5.0, 0.0, 5.0):
                _lbox(bm_col, x, y, r_z, lx, -2.3, 5.10, 0.55, 0.35, 0.06, 6)
            # Warm-lit glazed lobby entrance doors behind the portico
            _lbox(bm_col, x, y, r_z, 0.0, -0.35, 2.25, 8.4, 0.14, 3.55, 3)
            _lbox(bm_col, x, y, r_z, 0.0, -0.12, 2.25, 8.0, 0.10, 3.40, 4)
            for mx_d in (-4.1, -1.4, 1.4, 4.1):
                _lbox(bm_col, x, y, r_z, mx_d, -0.38, 2.25, 0.12, 0.20, 3.60, 5)
            # Red-and-black corridor honor board on inner portico pier (step_93.png)
            if red_sign:
                px, py = _l2w(x, y, r_z, 0.0, -4.53)
                create_image_quad(f"PlaqueRed_{lname}", px, py, 6.05, 9.6, 1.80, r_z, mats[red_sign], col)
                continue
        tx, ty = _l2w(x, y, r_z, 0.0, -4.60 if has_c else -0.45)
        create_3d_text(f"Plaque_{lname}", txt, tx, ty, pz + (0.85 if has_c else 0.0), tsz, r_z, mats["crimson_metal"] if has_c else mats["gold_metal"], col, extrude=0.06)

    # 3 Multi-Story Elevated Covered Skybridges (二至四层连廊, matching ai_xuehai_corridor_clouds_ref!)
    skybridges = [
        (-48.0, -68.0, 0.155, 4.4, 24.0),   # 明德楼 ↔ 至真楼
        (76.0,  -58.0, 0.150, 4.4, 26.0),   # 立德楼 ↔ 至善楼
        (46.0,   44.0, 0.145, 22.0, 4.4),   # 至美楼 ↔ 厚德楼
    ]
    for sx, sy, sang, sw, sd in skybridges:
        for fl in (1, 2, 3):
            zf = fl * 3.8
            _lbox(bm_col, sx, sy, sang, 0.0, 0.0, zf + 0.18, sw, sd, 0.36, 7)
            _lbox(bm_col, sx, sy, sang, 0.0, 0.0, zf + 3.65, sw, sd, 0.24, 7)
            # Clear glass + brushed steel skybridge side guardrails & warm corridor ceiling strip
            if sw > sd:
                for side_y in (-sd * 0.46, sd * 0.46):
                    _lbox(bm_col, sx, sy, sang, 0.0, side_y, zf + 0.90, sw, 0.05, 1.05, 3)
                    _lbox(bm_col, sx, sy, sang, 0.0, side_y, zf + 1.44, sw, 0.08, 0.07, 5)
                _lbox(bm_col, sx, sy, sang, 0.0, 0.0, zf + 3.50, sw * 0.8, 0.24, 0.05, 6)
            else:
                for side_x in (-sw * 0.46, sw * 0.46):
                    _lbox(bm_col, sx, sy, sang, side_x, 0.0, zf + 0.90, 0.05, sd, 1.05, 3)
                    _lbox(bm_col, sx, sy, sang, side_x, 0.0, zf + 1.44, 0.08, sd, 0.07, 5)
                _lbox(bm_col, sx, sy, sang, 0.0, 0.0, zf + 3.50, 0.24, sd * 0.8, 0.05, 6)

    finish_bmesh_object(bm_col, "Campus_Entrance_Colonnades", col_mats, col)

    create_image_quad("Banner_Mingde", -40.6, -38.0, 4.6, 16.0, 1.65, math.pi * 0.5 + 0.155, mats["sign_banner_mingde"], col, double_sided=True)
    create_image_quad("Banner_Lide", 55.6, -24.0, 4.6, 16.0, 1.65, -math.pi * 0.5 + 0.153, mats["sign_banner_lide"], col, double_sided=True)
    create_image_quad("Banner_Sports", 158.0, -54.0, 5.2, 18.0, 1.85, -math.pi * 0.5 + 0.140, mats["sign_banner_sports"], col, double_sided=True)


def build_campus_arch(osm_data, mats):
    col = get_collection("Campus_Arch")
    _build_grounds_and_fence(osm_data, mats, col)
    _build_crest_flag_westgate(mats, col)

    hero_ids = {789820714, 789820715, 789820655, 1123911267, 1124148393}
    dorm_kw = ("玉楼", "兰", "宿舍")
    teach_kw = ("明德楼", "立德楼", "厚德楼", "至善楼", "至真楼", "至美楼", "报告厅", "百味轩", "思味轩")

    bm_solar, bldg_count, mingde_obj = bmesh.new(), 0, None
    for idx, b in enumerate(osm_data.get("campusBuildings", [])):
        bid, name, pts = b["id"], b.get("name") or f"Campus_Bldg_{b['id']}", poly_osm_to_bl(b["points"])
        if bid == 789820714:
            _build_south_gate(b, mats, col)
            _build_open_book(_norm_ang(poly_longest_angle(pts)), mats, col)
            continue
        if bid in hero_ids:
            continue
        is_dorm = b.get("building") == "dormitory" or any(k in name for k in dorm_kw)
        is_teach = any(k in name for k in teach_kw)
        if "报告厅" in name:
            floors, fh, st = 3, 4.1, "campus_teaching"
        elif "百味轩" in name or "思味轩" in name:
            floors, fh, st = 3, 3.8, "campus_teaching"
        elif is_dorm:
            floors, fh, st = int(b.get("levels") or 5), 3.3, "campus_dorm"
        elif b.get("building") == "grandstand":
            floors, fh, st = 2, 3.6, "campus_teaching"
        elif is_teach:
            floors, fh, st = int(b.get("levels") or 5), 3.8, "campus_teaching"
        else:
            floors, fh, st = int(b.get("levels") or 1), 3.6, "campus_teaching"

        obj = build_detailed_building(f"Campus_{bid}_{name}", pts, floors, fh, mats, col, style=st, seed=100 + idx, add_ac=is_dorm or is_teach, add_penthouse=floors >= 4)
        if obj:
            bldg_count += 1
            if "明德楼" in name:
                mingde_obj = obj
            if is_dorm and floors >= 4:
                _add_dorm_solar_panels(bm_solar, pts, floors * fh, _norm_ang(poly_longest_angle(pts)))

    r_gym = None
    for r in osm_data.get("campusRelations", []):
        rid = r["id"]
        if rid == 15030686:
            r_gym = r
            bldg_count += 1
        elif rid == 15030688:
            for j, outer in enumerate(r["outers"]):
                o_pts = poly_osm_to_bl(outer)
                build_detailed_building(f"Campus_BoysAdvDorm_{j}", o_pts, 6, 3.3, mats, col, style="campus_dorm", seed=88 + j)
                _add_dorm_solar_panels(bm_solar, o_pts, 6 * 3.3, _norm_ang(poly_longest_angle(o_pts)))
                bldg_count += 1
        elif rid in (15030685, 15034905):
            create_ground_polygon(f"Campus_Track_{rid}", poly_osm_to_bl(r["outers"][0]), 0.035, mats["track_red"], col)

    finish_bmesh_object(bm_solar, "Dorm_Rooftop_Solar_Heaters", [mats["ac_white"], mats["arch_glass"]], col)
    _build_zhishan_rotunda_and_gym_vault(r_gym, mats, col)
    _build_colonnades_plaques_banners(mats, col)
    if mingde_obj:
        _carve_and_build_classroom(mingde_obj, mats, col)

    return {"campus_buildings": bldg_count, "hero_landmarks": 6, "classroom_desks": 24}
