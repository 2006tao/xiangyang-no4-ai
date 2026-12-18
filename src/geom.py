"""1:1 Metric Blender bmesh Geometry Engine — True 3D Recessed Architectural Facades,
Interior Room Depth Boxes, 3D Extruded Chinese Calligraphy, Roads, and Plazas.

Coordinate conversion from osmData.json:
  osmData uses [x = East, z = South].
  Blender uses [X = East, Y = North = -osm_z, Z = Up].
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix

FONT_SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
FONT_SANS = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def osm_to_bl(pt):
    return (float(pt[0]), -float(pt[1]))


def poly_osm_to_bl(pts):
    res = []
    for p in pts:
        q = osm_to_bl(p)
        if not res or math.hypot(q[0] - res[-1][0], q[1] - res[-1][1]) > 0.05:
            res.append(q)
    if len(res) > 1 and math.hypot(res[0][0] - res[-1][0], res[0][1] - res[-1][1]) < 0.05:
        res.pop()
    return res


def ensure_ccw(pts):
    """Ensure 2D polygon is counter-clockwise (outward edge normal = (dy, -dx)/len)."""
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return pts if area2 >= 0 else list(reversed(pts))


def poly_center(pts):
    n = max(1, len(pts))
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)


def poly_longest_angle(pts):
    best_len, best_ang = 0.0, 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        l = math.hypot(x2 - x1, y2 - y1)
        if l > best_len:
            best_len = l
            best_ang = math.atan2(y2 - y1, x2 - x1)
    return best_ang


def get_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(col)
    return col


def link_obj(obj, col):
    col.objects.link(obj)
    return obj


_CUBE_COORDS = (
    (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
    (-0.5, -0.5,  0.5), (0.5, -0.5,  0.5), (0.5, 0.5,  0.5), (-0.5, 0.5,  0.5),
)
_CUBE_FACES = (
    (0, 3, 2, 1), (4, 5, 6, 7),
    (0, 1, 5, 4), (2, 3, 7, 6),
    (1, 2, 6, 5), (3, 0, 4, 7),
)


def add_box(bm, cx, cy, cz, sx, sy, sz, mat_idx=0, rot_z=0.0):
    ca = math.cos(rot_z)
    sa = math.sin(rot_z)
    vs = []
    for ox, oy, oz in _CUBE_COORDS:
        lx, ly = ox * sx, oy * sy
        vs.append(bm.verts.new((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, cz + oz * sz)))
    for fidx in _CUBE_FACES:
        f = bm.faces.new((vs[fidx[0]], vs[fidx[1]], vs[fidx[2]], vs[fidx[3]]))
        f.material_index = mat_idx
    return vs


def add_cyl_along(bm, p1, p2, radius, segs=10, mat_idx=0, smooth=True, cap_ends=True):
    """Fast O(1) oriented cylinder between 3D points p1 and p2 (for tubular steel railings & downlights)."""
    v1 = Vector(p1)
    v2 = Vector(p2)
    dv = v2 - v1
    ln = dv.length
    if ln < 1e-4:
        return
    mid = (v1 + v2) * 0.5
    rot = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=cap_ends, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=ln,
        matrix=Matrix.Translation(mid) @ rot,
    )
    vs = set(ret["verts"])
    seen = set()
    for v in vs:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                if all(fv in vs for fv in f.verts):
                    f.material_index = mat_idx
                    if smooth:
                        f.smooth = True


def _inset_poly_miter(pts, inset_d, max_miter_ratio=1.55):
    """True perpendicular polygon inset using angle-bisector miter scaling (zero slant at 90 deg corners)."""
    n = len(pts)
    out = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        e1 = Vector((p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]))
        e2 = Vector((p_next[0] - p_curr[0], p_next[1] - p_curr[1]))
        if e1.length < 1e-5 or e2.length < 1e-5:
            out.append(p_curr)
            continue
        e1.normalize()
        e2.normalize()
        n1 = Vector((e1.y, -e1.x))
        n2 = Vector((e2.y, -e2.x))
        bis = n1 + n2
        if bis.length < 1e-4:
            bis = n1
            m_len = inset_d
        else:
            bis.normalize()
            denom = max(0.55, abs(n1.dot(bis)))
            m_len = min(inset_d * max_miter_ratio, inset_d / denom)
        out.append((p_curr[0] - bis.x * m_len, p_curr[1] - bis.y * m_len))
    return out


def finish_bmesh_object(bm, name, mats, col, bevel=0.0, recalc_normals=True):
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    if recalc_normals and len(bm.faces) < 3000:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def create_ground_polygon(name, pts_xy, z, mat, col, thickness=0.0):
    pts = ensure_ccw(pts_xy)
    if len(pts) < 3:
        return None
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z)) for x, y in pts]
    try:
        face = bm.faces.new(vs)
    except ValueError:
        bm.free()
        return None
    if thickness > 0.0:
        ret = bmesh.ops.extrude_face_region(bm, geom=[face])
        ext_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=ext_v, vec=(0.0, 0.0, thickness))
    return finish_bmesh_object(bm, name, [mat], col)


def create_road_ribbon(name, pts_xy, width, z, mat, col, thickness=0.0):
    if len(pts_xy) < 2:
        return None
    bm = bmesh.new()
    hw = width * 0.5
    prev_l = prev_r = None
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
                bm.faces.new((prev_l, prev_r, vr, vl))
            except ValueError:
                pass
        prev_l, prev_r = vl, vr
    if thickness > 0.0 and len(bm.faces) > 0:
        ret = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
        ext_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=ext_v, vec=(0.0, 0.0, thickness))
    return finish_bmesh_object(bm, name, [mat], col)


def create_image_quad(name, cx, cy, cz, width, height, rot_z, mat, col, double_sided=False):
    """Creates a UV-mapped vertical architectural sign/banner facing local -Y rotated by rot_z."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hw, hh = width * 0.5, height * 0.5
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(rot_z, 4, "Z")
    def _add_side(sign_y):
        if sign_y < 0:
            coords = [(-hw, sign_y, -hh), (hw, sign_y, -hh), (hw, sign_y, hh), (-hw, sign_y, hh)]
        else:
            coords = [(hw, sign_y, -hh), (-hw, sign_y, -hh), (-hw, sign_y, hh), (hw, sign_y, hh)]
        vs = [bm.verts.new(m @ Vector(c)) for c in coords]
        f = bm.faces.new(vs)
        for loop, uv in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            loop[uv_layer].uv = uv
    _add_side(-0.015)
    if double_sided:
        _add_side(0.015)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def create_3d_text(name, text, cx, cy, cz, size, rot_z, mat, col, extrude=0.06, font_path=FONT_SERIF):
    """Real 3D beveled extruded Chinese architectural calligraphy."""
    curve = bpy.data.curves.new(name=name, type="FONT")
    curve.body = text
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = min(0.012, size * 0.015)
    curve.bevel_resolution = 2
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    try:
        curve.font = bpy.data.fonts.load(font_path, check_existing=True)
    except Exception:
        pass
    curve.materials.append(mat)
    obj = bpy.data.objects.new(name, curve)
    obj.location = (cx, cy, cz)
    # Upright facing -Y when rot_z = 0
    obj.rotation_euler = (math.pi * 0.5, 0.0, rot_z)
    col.objects.link(obj)
    return obj


def build_detailed_building(
    name,
    pts_xy,
    floors,
    floor_h,
    mats,
    col,
    *,
    style="campus_teaching",
    seed=1,
    add_ac=True,
    add_penthouse=True,
    base_z=0.0,
):
    """Builds a TRUE 3D architectural building directly from an OSM footprint polygon:
    - Recessed physical window alcoves (0.38m deep!) with dark mullions & reflective glass
    - 3D darkened & selective warm-lit interior room boxes behind windows
    - Protruding 3D horizontal floor slab stringcourses, stone plinth, vertical pilasters/fins
    - Roof parapet + coping + rooftop elevator/HVAC penthouse + instanced 3D AC condensers!
    """
    pts = ensure_ccw(pts_xy)
    if len(pts) < 3:
        return None
    rng = random.Random(seed)
    total_h = floors * floor_h

    if style == "campus_teaching":
        wall_m = mats["stucco_cream"]
        base_m = mats["granite_warm"]
        trim_m = mats["terracotta_red"]
        mullion_m = mats["dark_metal"]
        roof_m = mats["dark_roof"]
        bay_w = 3.8
        plinth_h = 1.15
        balcony = False
    elif style == "campus_gym":
        wall_m = mats.get("paver_dark", mats["dark_roof"])
        base_m = mats["dark_roof"]
        trim_m = mats["dark_metal"]
        mullion_m = mats["dark_metal"]
        roof_m = mats["dark_roof"]
        bay_w = 5.4
        plinth_h = 1.50
        balcony = False
    elif style == "campus_dorm":
        wall_m = mats["stucco_cream"]
        base_m = mats["granite_grey"]
        trim_m = mats["terracotta_red"]
        mullion_m = mats["dark_metal"]
        roof_m = mats["dark_roof"]
        bay_w = 3.6
        plinth_h = 1.0
        balcony = True
    elif style == "shuiyunshu":
        wall_m = mats["stucco_khaki"]
        base_m = mats["stone_base_tan"]
        trim_m = mats["bronze_metal"]
        mullion_m = mats["dark_metal"]
        roof_m = mats["dark_roof"]
        bay_w = 4.2
        plinth_h = min(6.2, floor_h * 2.0)
        balcony = True
    else:  # retail / context
        wall_m = mats["granite_warm"]
        base_m = mats["stone_base_tan"]
        trim_m = mats["bronze_metal"]
        mullion_m = mats["dark_metal"]
        roof_m = mats["dark_roof"]
        bay_w = 4.4
        plinth_h = 0.85
        balcony = False

    # Material slots:
    # 0=wall, 1=base, 2=trim, 3=mullion, 4=roof, 5=glass, 6=dark_int, 7=warm_int, 8=ac_white,
    # 9=granite_grey, 10=steel_brushed, 11=corridor_led_warm, 12=locker_orange, 13=interior_plaster_white,
    # 14=roof_blue_waterproof, 15=white_marble, 16=wood_slat
    mat_list = [
        wall_m, base_m, trim_m, mullion_m, roof_m, mats["arch_glass"],
        mats["dark_interior"], mats["warm_interior_lit"], mats["ac_white"],
        mats.get("granite_grey", base_m), mats.get("steel_brushed", mullion_m),
        mats.get("corridor_led_warm", mats["lamp_warm"]),
        mats.get("locker_orange", trim_m),
        mats.get("interior_plaster_white", wall_m),
        mats.get("roof_blue_waterproof", roof_m),
        mats.get("white_marble", mats.get("interior_plaster_white", wall_m)),
        mats.get("wood_slat", trim_m),
    ]
    bm = bmesh.new()

    # 1. Core structural mass (true perpendicular -1.92m inset for open-corridor teaching wings, -0.42m otherwise!)
    cx, cy = poly_center(pts)
    n = len(pts)
    is_corridor_bldg = (style == "campus_teaching" and floors >= 3)
    is_blue_roof = style in ("campus_teaching", "campus_dorm")
    inset_d = 1.92 if is_corridor_bldg else 0.42

    # Structural roof & ground deck from exact footprint:
    # ALWAYS cream concrete (mat 13) on top deck underside for blue-roof buildings so ZERO cyan/blue bleeds into corridor ceilings!
    bot_vs = [bm.verts.new((x, y, base_z)) for x, y in pts]
    top_vs = [bm.verts.new((x, y, base_z + total_h)) for x, y in pts]
    try:
        f_bot = bm.faces.new(list(reversed(bot_vs)))
        f_bot.material_index = 4
        f_top = bm.faces.new(top_vs)
        f_top.material_index = 13 if is_blue_roof else 4
    except ValueError:
        pass

    # Recessed roof_blue_waterproof membrane offset +0.08m ABOVE top deck slab & inset 0.78m inside parapet walls!
    roof_z_off = 0.0
    if is_blue_roof and n >= 3:
        min_edge = min(math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]) for i in range(n))
        xs_p = [p[0] for p in pts]
        ys_p = [p[1] for p in pts]
        if (max(xs_p) - min(xs_p)) > 6.0 and (max(ys_p) - min(ys_p)) > 6.0 and min_edge >= 0.4:
            roof_pts = _inset_poly_miter(pts, 0.78, max_miter_ratio=1.50)
            rz_mem_bot = base_z + total_h + 0.02
            rz_mem_top = base_z + total_h + 0.08
            r_bot = [bm.verts.new((x, y, rz_mem_bot)) for x, y in roof_pts]
            r_top = [bm.verts.new((x, y, rz_mem_top)) for x, y in roof_pts]
            try:
                f_mem = bm.faces.new(r_top)
                f_mem.material_index = 14
                for i in range(n):
                    j = (i + 1) % n
                    f_rim = bm.faces.new((r_bot[i], r_bot[j], r_top[j], r_top[i]))
                    f_rim.material_index = 13
                roof_z_off = 0.08
            except ValueError:
                pass

    # True perpendicular miter-inset interior room backing core (-1.92m on every corridor bay!)
    core_pts = _inset_poly_miter(pts, inset_d, max_miter_ratio=1.55)

    # Solid core walls (warm cream interior hallway wall for corridor buildings, dark interior for others)
    c_bot = [bm.verts.new((x, y, base_z + 0.05)) for x, y in core_pts]
    c_top = [bm.verts.new((x, y, base_z + total_h - 0.02)) for x, y in core_pts]
    for i in range(n):
        j = (i + 1) % n
        try:
            f = bm.faces.new((c_bot[i], c_bot[j], c_top[j], c_top[i]))
            f.material_index = 13 if is_corridor_bldg else 6
        except ValueError:
            pass

    # 2. Detailed 3D Bay-by-Bay Architectural Facades + Deep Open Exterior Corridors!
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        edge_len = math.hypot(dx, dy)
        if edge_len < 1.2:
            continue
        ang = math.atan2(dy, dx)
        ux, uy = dx / edge_len, dy / edge_len
        nx, ny = dy / edge_len, -dx / edge_len  # Outward normal for CCW polygon
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5

        has_open_corridor = is_corridor_bldg and edge_len >= 18.0
        is_stairwell_end = is_corridor_bldg and 7.5 <= edge_len < 18.0

        # Stone base plinth along bottom of edge (grey dry-hung granite for Xiangyang No.4!)
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + plinth_h * 0.5, edge_len + 0.06, 0.46, plinth_h, mat_idx=9 if is_corridor_bldg else 1, rot_z=ang)
        # Roof parapet wall + dark charcoal-grey aluminum coping cap (0.08m overhang each side!)
        parapet_h = 1.25
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + parapet_h * 0.5, edge_len + 0.10, 0.46, parapet_h, mat_idx=0, rot_z=ang)
        if is_corridor_bldg:
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + parapet_h + 0.055, edge_len + 0.22, 0.62, 0.11, mat_idx=3, rot_z=ang)
            add_box(bm, mx - nx * 0.14, my - ny * 0.14, base_z + total_h + parapet_h - 0.06, edge_len + 0.20, 0.54, 0.12, mat_idx=9, rot_z=ang)
        else:
            add_box(bm, mx - nx * 0.14, my - ny * 0.14, base_z + total_h + parapet_h + 0.12, edge_len + 0.28, 0.68, 0.22, mat_idx=4, rot_z=ang)
        if is_blue_roof and edge_len >= 2.2:
            # Crisp raised white inner parapet flashing border framing the recessed sky-blue waterproof roof membrane
            add_box(bm, mx - nx * 0.60, my - ny * 0.60, base_z + total_h + 0.19, max(0.4, edge_len - 0.85), 0.38, 0.38, mat_idx=13, rot_z=ang)
            if floors >= 3 and edge_len >= 18.0:
                for hv_i, hv_off in enumerate((-edge_len * 0.24, edge_len * 0.22)):
                    hx = mx + ux * hv_off - nx * 2.85
                    hy = my + uy * hv_off - ny * 2.85
                    if (i + hv_i) % 2 == 0:
                        add_box(bm, hx, hy, base_z + total_h + roof_z_off + 0.48, 1.85, 1.15, 0.96, mat_idx=8, rot_z=ang)
                        add_box(bm, hx + nx * 0.59, hy + ny * 0.59, base_z + total_h + roof_z_off + 0.48, 0.62, 0.05, 0.62, mat_idx=3, rot_z=ang)
                    else:
                        add_box(bm, hx, hy, base_z + total_h + roof_z_off + 0.36, 1.05, 1.05, 0.72, mat_idx=8, rot_z=ang)

        # Corner solid masonry stone piers
        add_box(bm, x1 - nx * 0.35 + ux * 0.55, y1 - ny * 0.35 + uy * 0.55, base_z + total_h * 0.5, 1.15, 0.85, total_h, mat_idx=0, rot_z=ang)
        add_box(bm, x2 - nx * 0.35 - ux * 0.55, y2 - ny * 0.35 - uy * 0.55, base_z + total_h * 0.5, 1.15, 0.85, total_h, mat_idx=0, rot_z=ang)

        if has_open_corridor:
            # REAL DEEP 1.92m OPEN EXTERIOR CORRIDORS with 100% OPEN-AIR dark anthracite steel bar railings (ZERO glass panels!)
            nbays = max(2, int((edge_len - 2.4) / 4.2))
            step = (edge_len - 2.4) / nbays
            rail_s = 1.15
            rail_e = edge_len - 1.15
            n_posts = max(2, int((rail_e - rail_s) / 1.18)) + 1
            post_step = (rail_e - rail_s) / (n_posts - 1)
            r_in = 0.14  # Rail centerline inset from outer edge
            rx1, ry1 = x1 + ux * rail_s - nx * r_in, y1 + uy * rail_s - ny * r_in
            rx2, ry2 = x1 + ux * rail_e - nx * r_in, y1 + uy * rail_e - ny * r_in

            for fl in range(floors):
                z_fl = base_z + fl * floor_h
                if fl > 0:
                    # Deep horizontal corridor floor slab spanning from outer fascia to -1.92m inner wall
                    add_box(bm, mx - nx * 0.96, my - ny * 0.96, z_fl + 0.18, edge_len - 0.35, 1.96, 0.36, mat_idx=0, rot_z=ang)
                    # Crisp protruding stone cornice ledge at each floor
                    add_box(bm, mx + nx * 0.06, my + ny * 0.06, z_fl + 0.24, edge_len + 0.14, 0.22, 0.16, mat_idx=9, rot_z=ang)
                    # Continuous 0.15m raised concrete/stone knee curb (z_fl+0.36 .. z_fl+0.51)
                    add_box(bm, mx - nx * r_in, my - ny * r_in, z_fl + 0.435, rail_e - rail_s, 0.18, 0.15, mat_idx=9, rot_z=ang)
                    # 100% OPEN-AIR dark-anthracite steel tubular railing: Ø45mm top handrail + 2x Ø22mm mid rails!
                    add_cyl_along(bm, (rx1, ry1, z_fl + 1.46), (rx2, ry2, z_fl + 1.46), 0.0225, segs=10, mat_idx=3, smooth=True)
                    add_cyl_along(bm, (rx1, ry1, z_fl + 0.83), (rx2, ry2, z_fl + 0.83), 0.011, segs=8, mat_idx=3, smooth=True)
                    add_cyl_along(bm, (rx1, ry1, z_fl + 1.15), (rx2, ry2, z_fl + 1.15), 0.011, segs=8, mat_idx=3, smooth=True)
                    # Vertical stanchions anchored firmly into knee curb with crisp base flange plates
                    for pk in range(n_posts):
                        p_dist = rail_s + pk * post_step
                        rpx = x1 + ux * p_dist - nx * r_in
                        rpy = y1 + uy * p_dist - ny * r_in
                        add_box(bm, rpx, rpy, z_fl + 0.52, 0.09, 0.09, 0.02, mat_idx=3, rot_z=ang)
                        add_box(bm, rpx, rpy, z_fl + 0.985, 0.036, 0.036, 0.95, mat_idx=3, rot_z=ang)

            # Top-floor solid cream concrete corridor ceiling soffit slab (blocks any roof membrane bleed completely!)
            add_box(bm, mx - nx * 0.96, my - ny * 0.96, base_z + total_h - 0.03, edge_len - 0.35, 1.96, 0.06, mat_idx=13, rot_z=ang)
            add_box(bm, mx + nx * 0.06, my + ny * 0.06, base_z + total_h + 0.04, edge_len + 0.14, 0.22, 0.16, mat_idx=9, rot_z=ang)

            for b in range(nbays):
                bay_d0 = 1.2 + b * step
                dist_c = bay_d0 + 0.5 * step
                bx, by = x1 + ux * dist_c, y1 + uy * dist_c
                bay_clear = step - 0.56

                # Bold terracotta-red & warm-stone vertical framing pilasters between corridor bays
                if b < nbays - 1:
                    p_dist_b = 1.2 + (b + 1) * step
                    px = x1 + ux * p_dist_b
                    py = y1 + uy * p_dist_b
                    p_mat = 2 if (b % 2 == 0) else 0
                    add_box(bm, px - nx * 0.22, py - ny * 0.22, base_z + total_h * 0.5, 0.52, 0.58, total_h, mat_idx=p_mat, rot_z=ang)
                    # Corridor ceiling cross-beams aligned with brick pilasters on EVERY floor (1..floors)!
                    for fl_b in range(1, floors + 1):
                        z_sof = base_z + fl_b * floor_h - (0.06 if fl_b == floors else 0.0)
                        add_box(bm, px - nx * 1.05, py - ny * 1.05, z_sof - 0.12, 0.34, 1.74, 0.24, mat_idx=13, rot_z=ang)

                # Inner classroom wall assembly (strictly proud on corridor-facing side of -1.92m cream wall!)
                has_door = (b % 2 == 0 and bay_clear >= 2.8)
                door_w = 1.08
                if has_door:
                    # Door alcove on +u bay end; 2-pane hallway window fills remaining width
                    door_du = bay_clear * 0.5 - door_w * 0.5 - 0.08
                    win_space = bay_clear - door_w - 0.36
                    win_du = -bay_clear * 0.5 + win_space * 0.5 + 0.12
                else:
                    door_du = 0.0
                    win_space = bay_clear - 0.24
                    win_du = 0.0

                for fl in range(floors):
                    z0 = base_z + fl * floor_h + 0.36
                    z_sof_fl = base_z + (fl + 1) * floor_h - (0.06 if fl == floors - 1 else 0.0)
                    win_z0 = z0 + 0.995
                    win_z1 = z_sof_fl - 0.50
                    win_h = max(1.0, win_z1 - win_z0)
                    win_zc = 0.5 * (win_z0 + win_z1)
                    wx_c = bx + ux * win_du
                    wy_c = by + uy * win_du

                    # --- Multi-pane classroom hallway windows (2 wide panes + transom + granite sill drip edge) ---
                    if win_space >= 1.0:
                        # Matte dark interior backing (-1.885m), reflective glass (-1.855m)
                        add_box(bm, wx_c - nx * 1.885, wy_c - ny * 1.885, win_zc, win_space - 0.06, 0.02, win_h - 0.06, mat_idx=6, rot_z=ang)
                        add_box(bm, wx_c - nx * 1.855, wy_c - ny * 1.855, win_zc, win_space - 0.08, 0.024, win_h - 0.08, mat_idx=5, rot_z=ang)
                        # Dark-charcoal aluminum outer frame (depth 0.11m centered at -1.815m -> [-1.870, -1.760])
                        ft = 0.065
                        add_box(bm, wx_c - nx * 1.815, wy_c - ny * 1.815, win_z1 - ft * 0.5, win_space, 0.11, ft, mat_idx=3, rot_z=ang)
                        add_box(bm, wx_c - nx * 1.815, wy_c - ny * 1.815, win_z0 + ft * 0.5, win_space, 0.11, ft, mat_idx=3, rot_z=ang)
                        # Left, right, and center vertical mullions dividing into 2 wide panes
                        for m_off in (-win_space * 0.5 + ft * 0.5, 0.0, win_space * 0.5 - ft * 0.5):
                            add_box(bm, wx_c + ux * m_off - nx * 1.815, wy_c + uy * m_off - ny * 1.815, win_zc, ft, 0.11, win_h, mat_idx=3, rot_z=ang)
                        # Horizontal upper transom bar (~72% up the window)
                        add_box(bm, wx_c - nx * 1.815, wy_c - ny * 1.815, win_z0 + win_h * 0.72, win_space - ft, 0.105, 0.055, mat_idx=3, rot_z=ang)
                        # Secondary slim vertical pane dividers inside wide non-door windows
                        if win_space >= 2.8:
                            for sm_off in (-win_space * 0.25, win_space * 0.25):
                                add_box(bm, wx_c + ux * sm_off - nx * 1.825, wy_c + uy * sm_off - ny * 1.825, win_zc, 0.04, 0.08, win_h - ft, mat_idx=3, rot_z=ang)
                        # Stone/granite sill drip edge (depth 0.22m projecting proud to -1.68m!)
                        add_box(bm, wx_c - nx * 1.79, wy_c - ny * 1.79, win_z0 - 0.035, win_space + 0.14, 0.22, 0.07, mat_idx=9, rot_z=ang)

                    # --- Recessed classroom doorway alcove + wood door + glazed transom + handle + room plaque ---
                    if has_door:
                        dx_c = bx + ux * door_du
                        dy_c = by + uy * door_du
                        door_h = 2.08
                        trans_h = 0.42
                        alcove_h = door_h + trans_h + 0.08
                        # Dark alcove interior backing (-1.895m)
                        add_box(bm, dx_c - nx * 1.895, dy_c - ny * 1.895, z0 + alcove_h * 0.5, door_w - 0.08, 0.02, alcove_h - 0.04, mat_idx=6, rot_z=ang)
                        # Dark aluminum doorway surround frame (jambs + head + transom rail, depth 0.15m)
                        dj_t = 0.075
                        for s_j in (-1.0, 1.0):
                            jx_d = dx_c + ux * (s_j * (door_w * 0.5 - dj_t * 0.5))
                            jy_d = dy_c + uy * (s_j * (door_w * 0.5 - dj_t * 0.5))
                            add_box(bm, jx_d - nx * 1.825, jy_d - ny * 1.825, z0 + alcove_h * 0.5, dj_t, 0.15, alcove_h, mat_idx=3, rot_z=ang)
                        add_box(bm, dx_c - nx * 1.825, dy_c - ny * 1.825, z0 + alcove_h - 0.035, door_w, 0.15, 0.07, mat_idx=3, rot_z=ang)
                        add_box(bm, dx_c - nx * 1.825, dy_c - ny * 1.825, z0 + door_h + 0.03, door_w - dj_t, 0.14, 0.06, mat_idx=3, rot_z=ang)
                        # Warm wood door slab (mat 16) + slim vertical upper peep window + dark trim rim
                        add_box(bm, dx_c - nx * 1.855, dy_c - ny * 1.855, z0 + door_h * 0.5, door_w - 2.0 * dj_t, 0.05, door_h - 0.02, mat_idx=16, rot_z=ang)
                        add_box(bm, dx_c - nx * 1.825, dy_c - ny * 1.825, z0 + 1.54, 0.28, 0.018, 0.62, mat_idx=3, rot_z=ang)
                        add_box(bm, dx_c - nx * 1.819, dy_c - ny * 1.819, z0 + 1.54, 0.22, 0.012, 0.56, mat_idx=5, rot_z=ang)
                        # Glazed upper transom window above door
                        add_box(bm, dx_c - nx * 1.855, dy_c - ny * 1.855, z0 + door_h + 0.06 + trans_h * 0.5, door_w - 2.0 * dj_t, 0.024, trans_h - 0.02, mat_idx=5, rot_z=ang)
                        # Brushed stainless steel pull handle bar + 2 standoff pins
                        hx_d = dx_c - ux * (door_w * 0.5 - dj_t - 0.14)
                        hy_d = dy_c - uy * (door_w * 0.5 - dj_t - 0.14)
                        add_cyl_along(bm, (hx_d - nx * 1.79, hy_d - ny * 1.79, z0 + 0.84), (hx_d - nx * 1.79, hy_d - ny * 1.79, z0 + 1.24), 0.013, segs=8, mat_idx=10, smooth=True)
                        for hz_p in (0.89, 1.19):
                            add_cyl_along(bm, (hx_d - nx * 1.83, hy_d - ny * 1.83, z0 + hz_p), (hx_d - nx * 1.79, hy_d - ny * 1.79, z0 + hz_p), 0.009, segs=6, mat_idx=10, smooth=True)
                        # Crisp rectangular room-number plaque (0.35 x 0.15m) centered above door!
                        pq_z = min(z_sof_fl - 0.16, z0 + alcove_h + 0.18)
                        add_box(bm, dx_c - nx * 1.885, dy_c - ny * 1.885, pq_z, 0.39, 0.03, 0.19, mat_idx=3, rot_z=ang)
                        add_box(bm, dx_c - nx * 1.862, dy_c - ny * 1.862, pq_z, 0.35, 0.025, 0.15, mat_idx=15, rot_z=ang)

                    # Recessed circular ceiling downlight bezel (small dark bezel + subtle warm disc, NO glowing blobs!)
                    dlx = bx - nx * 0.96
                    dly = by - ny * 0.96
                    add_cyl_along(bm, (dlx, dly, z_sof_fl - 0.020), (dlx, dly, z_sof_fl + 0.004), 0.11, segs=12, mat_idx=3, smooth=True)
                    add_cyl_along(bm, (dlx, dly, z_sof_fl - 0.026), (dlx, dly, z_sof_fl - 0.019), 0.068, segs=12, mat_idx=11, smooth=True)

                    # Neatly tucked AC unit high in service niche on alternating bays
                    if add_ac and fl >= 1 and b % 3 == 1 and rng.random() < 0.45:
                        ax = bx + ux * (bay_clear * 0.34) - nx * 1.56
                        ay = by + uy * (bay_clear * 0.34) - ny * 1.56
                        add_box(bm, ax, ay, z_sof_fl - 0.56, 0.78, 0.30, 0.54, mat_idx=8, rot_z=ang)

        elif is_stairwell_end:
            # ICONIC SOLID END WALL WITH DEEP 0.24m WHITE LATTICE SCREEN + TINTED GLASS + DARK SHAFT
            gw = min(4.2, edge_len * 0.38)
            open_z0 = base_z + plinth_h
            open_z1 = base_z + total_h - 0.85
            open_h = max(1.6, open_z1 - open_z0)
            open_zc = (open_z0 + open_z1) * 0.5
            side_w = max(0.3, (edge_len - 0.6 - gw) * 0.5)
            side_off = gw * 0.5 + side_w * 0.5
            # Left & right masonry piers + bottom spandrel + top lintel framing the deep carved opening
            add_box(bm, mx - ux * side_off - nx * 0.22, my - uy * side_off - ny * 0.22, base_z + total_h * 0.5, side_w, 0.44, total_h, mat_idx=0, rot_z=ang)
            add_box(bm, mx + ux * side_off - nx * 0.22, my + uy * side_off - ny * 0.22, base_z + total_h * 0.5, side_w, 0.44, total_h, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.22, my - ny * 0.22, base_z + plinth_h * 0.5, gw + 0.1, 0.44, plinth_h, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.22, my - ny * 0.22, open_z1 + 0.425, gw + 0.1, 0.44, 0.85, mat_idx=0, rot_z=ang)
            # Deep 0.42m outer stone surround frame (-0.42..0.00m)
            frm_t = 0.22
            add_box(bm, mx - nx * 0.21, my - ny * 0.21, open_z0 + frm_t * 0.5, gw + frm_t * 2.0, 0.42, frm_t, mat_idx=9, rot_z=ang)
            add_box(bm, mx - nx * 0.21, my - ny * 0.21, open_z1 - frm_t * 0.5, gw + frm_t * 2.0, 0.42, frm_t, mat_idx=9, rot_z=ang)
            for s_side in (-1.0, 1.0):
                jx = mx + ux * (s_side * (gw * 0.5 + frm_t * 0.5))
                jy = my + uy * (s_side * (gw * 0.5 + frm_t * 0.5))
                add_box(bm, jx - nx * 0.21, jy - ny * 0.21, open_zc, frm_t, 0.42, open_h, mat_idx=9, rot_z=ang)
            # Deep matte dark_interior shaft backing (-0.38m) + recessed dark tinted glass pane (-0.29m) behind white lattice!
            add_box(bm, mx - nx * 0.38, my - ny * 0.38, open_zc, gw, 0.06, open_h, mat_idx=6, rot_z=ang)
            add_box(bm, mx - nx * 0.29, my - ny * 0.29, open_zc, gw, 0.04, open_h, mat_idx=5, rot_z=ang)
            # Subtle recessed horizontal stair landing / floor-spandrel bands deep behind the glass inside the shaft
            for fl in range(1, floors):
                fz = base_z + fl * floor_h
                if open_z0 + 0.35 < fz < open_z1 - 0.35:
                    add_box(bm, mx - nx * 0.34, my - ny * 0.34, fz, gw - 0.08, 0.10, 0.32, mat_idx=3, rot_z=ang)
                hz = fz - floor_h * 0.5
                if open_z0 + 0.35 < hz < open_z1 - 0.35:
                    add_box(bm, mx - nx * 0.34, my - ny * 0.34, hz, gw - 0.12, 0.08, 0.22, mat_idx=6, rot_z=ang)
            # Deep 0.24m proud white architectural lattice grid (-0.24..0.00m) casting crisp shadow depth into dark shaft!
            n_bars = max(5, int(open_h / 0.85))
            for k in range(1, n_bars):
                gz = open_z0 + k * (open_h / n_bars)
                add_box(bm, mx - nx * 0.12, my - ny * 0.12, gz, gw + 0.04, 0.24, 0.11, mat_idx=15, rot_z=ang)
            for k in range(5):
                gx = mx + ux * ((k - 2) * (gw * 0.21))
                gy = my + uy * ((k - 2) * (gw * 0.21))
                add_box(bm, gx - nx * 0.12, gy - ny * 0.12, open_zc, 0.11, 0.24, open_h - 0.04, mat_idx=15, rot_z=ang)

        else:
            # Standard recessed bay-by-bay facade (Dorms, Shuiyunshu Towers, Retail, Context)
            for fl in range(floors):
                z_fl = base_z + fl * floor_h
                sp_h = 1.05 if fl > 0 else 0.75
                if fl > 0:
                    add_box(bm, mx - nx * 0.18, my - ny * 0.18, z_fl + sp_h * 0.45, edge_len + 0.05, 0.44, sp_h, mat_idx=0, rot_z=ang)
                    ledge_mat = 2 if style == "shuiyunshu" else 1
                    add_box(bm, mx + nx * 0.04, my + ny * 0.04, z_fl + 0.08, edge_len + 0.12, 0.18, 0.14, mat_idx=ledge_mat, rot_z=ang)

            if edge_len >= 4.2:
                nbays = max(1, int((edge_len - 1.2) / bay_w))
                step = (edge_len - 1.2) / nbays
                for b in range(nbays):
                    dist_c = 0.6 + (b + 0.5) * step
                    bx, by = x1 + ux * dist_c, y1 + uy * dist_c
                    win_w = step - 0.58
                    if b < nbays - 1:
                        px = x1 + ux * (0.6 + (b + 1) * step)
                        py = y1 + uy * (0.6 + (b + 1) * step)
                        add_box(bm, px - nx * 0.18, py - ny * 0.18, base_z + total_h * 0.5, 0.56, 0.46, total_h, mat_idx=0, rot_z=ang)
                        if style == "shuiyunshu":
                            add_box(bm, px + nx * 0.08, py + ny * 0.08, base_z + plinth_h + (total_h - plinth_h) * 0.5, 0.14, 0.24, total_h - plinth_h, mat_idx=3, rot_z=ang)

                    for fl in range(floors):
                        z0 = base_z + fl * floor_h + (1.02 if fl > 0 else max(plinth_h + 0.05, 0.95))
                        win_h = max(1.2, floor_h - 1.18)
                        if z0 + win_h > base_z + total_h - 0.25:
                            win_h = max(0.8, base_z + total_h - 0.25 - z0)
                        zc = z0 + win_h * 0.5
                        add_box(bm, bx - nx * 0.26, by - ny * 0.26, zc, win_w, 0.04, win_h, mat_idx=5, rot_z=ang)
                        add_box(bm, bx - nx * 0.14, by - ny * 0.14, z0 - 0.04, win_w + 0.08, 0.34, 0.08, mat_idx=3, rot_z=ang)
                        add_box(bm, bx - nx * 0.20, by - ny * 0.20, z0 + win_h + 0.03, win_w + 0.08, 0.22, 0.07, mat_idx=3, rot_z=ang)
                        add_box(bm, bx - nx * 0.22, by - ny * 0.22, zc, 0.07, 0.10, win_h, mat_idx=3, rot_z=ang)
                        add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + win_h * 0.72, win_w, 0.08, 0.06, mat_idx=3, rot_z=ang)
                        lit_p = 0.16 if style == "campus_teaching" else (0.10 if style == "campus_gym" else (0.28 if style == "shuiyunshu" else 0.18))
                        if rng.random() < lit_p:
                            add_box(bm, bx - nx * 0.31, by - ny * 0.31, zc, win_w * 0.88, 0.04, win_h * 0.84, mat_idx=7, rot_z=ang)
                        if balcony and fl >= 1 and (b % 2 == 0 or style == "shuiyunshu"):
                            rail_z = z0 + 0.55
                            add_box(bm, bx + nx * 0.04, by + ny * 0.04, rail_z + 0.52, win_w + 0.1, 0.08, 0.06, mat_idx=3, rot_z=ang)
                            add_box(bm, bx + nx * 0.04, by + ny * 0.04, rail_z, win_w, 0.03, 0.96, mat_idx=5, rot_z=ang)
                        if add_ac and fl >= 1 and (b % 2 == 1) and rng.random() < 0.65:
                            ax = bx + ux * (win_w * 0.36) + nx * 0.14
                            ay = by + uy * (win_w * 0.36) + ny * 0.14
                            add_box(bm, ax, ay, z0 + 0.34, 0.82, 0.32, 0.58, mat_idx=8, rot_z=ang)
                            add_box(bm, ax + nx * 0.165, ay + ny * 0.165, z0 + 0.34, 0.42, 0.03, 0.42, mat_idx=3, rot_z=ang)
            else:
                add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h * 0.5, edge_len, 0.42, total_h, mat_idx=0, rot_z=ang)

    # 3. Compact Corner Stairwell Skylight Lantern + Mechanical Bulkhead (matching real Xiangyang No.4 aerials!)
    if add_penthouse and total_h >= 12.0:
        ang0 = poly_longest_angle(pts)
        if is_corridor_bldg:
            best_i, best_len = 0, 0.0
            for ei in range(n):
                ex1, ey1 = pts[ei]
                ex2, ey2 = pts[(ei + 1) % n]
                el = math.hypot(ex2 - ex1, ey2 - ey1)
                if el > best_len:
                    best_len, best_i = el, ei
            ex1, ey1 = pts[best_i]
            ex2, ey2 = pts[(best_i + 1) % n]
            el_inv = 1.0 / max(1e-4, best_len)
            ux0, uy0 = (ex2 - ex1) * el_inv, (ey2 - ey1) * el_inv
            nx0, ny0 = (ey2 - ey1) * el_inv, -(ex2 - ex1) * el_inv
            ang_e = math.atan2(uy0, ux0)
            # Tuck cleanly near the wing corner (pts[0] inset toward wing interior, avoiding concave courtyard voids)
            in_u = min(3.8, best_len * 0.28)
            in_d = 3.5
            lx = ex1 + ux0 * in_u - nx0 * in_d
            ly = ey1 + uy0 * in_u - ny0 * in_d
            pw, pd, ph = 5.0, 4.4, 2.6
            rz = base_z + total_h + roof_z_off
            # Low stone curb + recessed dark stairwell shaft core + glazed curtain lantern walls
            add_box(bm, lx, ly, rz + 0.18, pw + 0.16, pd + 0.16, 0.36, mat_idx=9, rot_z=ang_e)
            add_box(bm, lx, ly, rz + 1.05, pw - 1.2, pd - 1.2, 1.45, mat_idx=6, rot_z=ang_e)
            add_box(bm, lx, ly, rz + 0.36 + (ph - 0.36) * 0.5, pw, pd, ph - 0.36, mat_idx=5, rot_z=ang_e)
            # Crisp dark_metal corner posts, intermediate mullions, and overhanging flat lantern roof cap
            ca, sa = math.cos(ang_e), math.sin(ang_e)
            for ox in (-pw * 0.5, -pw * 0.17, pw * 0.17, pw * 0.5):
                for sy_s in (-pd * 0.5, pd * 0.5):
                    px_l = lx + ox * ca - sy_s * sa
                    py_l = ly + ox * sa + sy_s * ca
                    m_w = 0.16 if abs(ox) > pw * 0.4 else 0.10
                    add_box(bm, px_l, py_l, rz + 0.36 + (ph - 0.36) * 0.5, m_w, 0.14, ph - 0.36, mat_idx=3, rot_z=ang_e)
            for ox in (-pw * 0.5, pw * 0.5):
                px_l = lx + ox * ca
                py_l = ly + ox * sa
                add_box(bm, px_l, py_l, rz + 0.36 + (ph - 0.36) * 0.5, 0.14, 0.10, ph - 0.36, mat_idx=3, rot_z=ang_e)
            add_box(bm, lx, ly, rz + ph + 0.11, pw + 0.36, pd + 0.36, 0.22, mat_idx=3, rot_z=ang_e)
            # Small adjacent rooftop mechanical bulkhead (granite_grey)
            if best_len >= 13.5:
                mx_b = ex1 + ux0 * (in_u + 4.9) - nx0 * 3.3
                my_b = ey1 + uy0 * (in_u + 4.9) - ny0 * 3.3
                add_box(bm, mx_b, my_b, rz + 1.00, 3.2, 2.6, 2.0, mat_idx=9, rot_z=ang_e)
                add_box(bm, mx_b, my_b, rz + 2.08, 3.44, 2.84, 0.18, mat_idx=4, rot_z=ang_e)
                add_box(bm, mx_b + nx0 * 1.32, my_b + ny0 * 1.32, rz + 1.05, 1.4, 0.06, 0.9, mat_idx=3, rot_z=ang_e)
        else:
            add_box(bm, cx, cy, base_z + total_h + 1.5, 6.8, 4.6, 3.0, mat_idx=0, rot_z=ang0)
            add_box(bm, cx, cy, base_z + total_h + 3.12, 7.2, 5.0, 0.24, mat_idx=4, rot_z=ang0)
            add_box(bm, cx + math.cos(ang0) * 5.2, cy + math.sin(ang0) * 5.2, base_z + total_h + 0.75, 2.2, 1.4, 1.5, mat_idx=8, rot_z=ang0)

    return finish_bmesh_object(bm, name, mat_list, col)
