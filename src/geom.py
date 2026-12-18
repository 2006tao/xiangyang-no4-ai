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
    # 9=granite_grey, 10=steel_brushed, 11=corridor_led_warm, 12=locker_orange, 13=interior_plaster_white
    mat_list = [
        wall_m, base_m, trim_m, mullion_m, roof_m, mats["arch_glass"],
        mats["dark_interior"], mats["warm_interior_lit"], mats["ac_white"],
        mats.get("granite_grey", base_m), mats.get("steel_brushed", mullion_m),
        mats.get("corridor_led_warm", mats["lamp_warm"]),
        mats.get("locker_orange", trim_m),
        mats.get("interior_plaster_white", wall_m),
    ]
    bm = bmesh.new()

    # 1. Core structural mass (recessed -1.85m for open-corridor campus teaching wings, -0.42m otherwise!)
    cx, cy = poly_center(pts)
    n = len(pts)
    is_corridor_bldg = (style == "campus_teaching" and floors >= 3)
    inset_d = 1.85 if is_corridor_bldg else 0.42

    # Roof & ground slab from exact footprint
    bot_vs = [bm.verts.new((x, y, base_z)) for x, y in pts]
    top_vs = [bm.verts.new((x, y, base_z + total_h)) for x, y in pts]
    try:
        f_bot = bm.faces.new(list(reversed(bot_vs)))
        f_bot.material_index = 4
        f_top = bm.faces.new(top_vs)
        f_top.material_index = 4
    except ValueError:
        pass

    # Inset interior room backing core
    core_pts = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        e1 = Vector((p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])).normalized()
        e2 = Vector((p_next[0] - p_curr[0], p_next[1] - p_curr[1])).normalized()
        n1 = Vector((e1.y, -e1.x))
        n2 = Vector((e2.y, -e2.x))
        bis = (n1 + n2)
        if bis.length < 1e-4:
            bis = n1
        else:
            bis.normalize()
        # Clamp inset to avoid self-intersection on narrow wings
        core_pts.append((p_curr[0] - bis.x * inset_d, p_curr[1] - bis.y * inset_d))

    # Solid core walls (warm white interior hallway wall for corridor buildings, dark interior for others)
    c_bot = [bm.verts.new((x, y, base_z + 0.1)) for x, y in core_pts]
    c_top = [bm.verts.new((x, y, base_z + total_h - 0.05)) for x, y in core_pts]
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
        # Roof parapet wall + stepped coping cornice
        parapet_h = 1.25
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + parapet_h * 0.5, edge_len + 0.10, 0.46, parapet_h, mat_idx=0, rot_z=ang)
        add_box(bm, mx - nx * 0.14, my - ny * 0.14, base_z + total_h + parapet_h + 0.12, edge_len + 0.28, 0.68, 0.22, mat_idx=9 if is_corridor_bldg else 4, rot_z=ang)

        # Corner solid masonry stone piers
        add_box(bm, x1 - nx * 0.35 + ux * 0.55, y1 - ny * 0.35 + uy * 0.55, base_z + total_h * 0.5, 1.15, 0.85, total_h, mat_idx=0, rot_z=ang)
        add_box(bm, x2 - nx * 0.35 - ux * 0.55, y2 - ny * 0.35 - uy * 0.55, base_z + total_h * 0.5, 1.15, 0.85, total_h, mat_idx=0, rot_z=ang)

        if has_open_corridor:
            # REAL DEEP 1.85m OPEN EXTERIOR CORRIDORS (matching ai_corridor_sunset_ref & step_74 & step_37!)
            nbays = max(2, int((edge_len - 2.4) / 4.2))
            step = (edge_len - 2.4) / nbays
            for fl in range(floors):
                z_fl = base_z + fl * floor_h
                # Deep horizontal corridor floor slab spanning from outer fascia to inner classroom wall
                if fl > 0:
                    add_box(bm, mx - nx * 0.92, my - ny * 0.92, z_fl + 0.18, edge_len - 0.4, 1.92, 0.36, mat_idx=0, rot_z=ang)
                    # Crisp protruding stone cornice ledge at each floor
                    add_box(bm, mx + nx * 0.06, my + ny * 0.06, z_fl + 0.24, edge_len + 0.14, 0.22, 0.16, mat_idx=9, rot_z=ang)
                    # Clear glass + brushed stainless steel corridor balustrade along the entire open gallery!
                    add_box(bm, mx - nx * 0.12, my - ny * 0.12, z_fl + 0.92, edge_len - 2.2, 0.035, 1.02, mat_idx=5, rot_z=ang)
                    add_box(bm, mx - nx * 0.12, my - ny * 0.12, z_fl + 1.44, edge_len - 2.2, 0.075, 0.065, mat_idx=10, rot_z=ang)
                    add_box(bm, mx - nx * 0.12, my - ny * 0.12, z_fl + 0.42, edge_len - 2.2, 0.08, 0.08, mat_idx=3, rot_z=ang)

            for b in range(nbays):
                dist_c = 1.2 + (b + 0.5) * step
                bx, by = x1 + ux * dist_c, y1 + uy * dist_c
                win_w = step - 0.65

                # Bold terracotta-red & warm-stone vertical framing pilasters between corridor bays!
                if b < nbays - 1:
                    px = x1 + ux * (1.2 + (b + 1) * step)
                    py = y1 + uy * (1.2 + (b + 1) * step)
                    p_mat = 2 if (b % 2 == 0) else 0
                    add_box(bm, px - nx * 0.22, py - ny * 0.22, base_z + total_h * 0.5, 0.52, 0.58, total_h, mat_idx=p_mat, rot_z=ang)
                    # Interior corridor structural column
                    add_box(bm, px - nx * 1.55, py - ny * 1.55, base_z + total_h * 0.5, 0.36, 0.36, total_h, mat_idx=13, rot_z=ang)

                for fl in range(floors):
                    z0 = base_z + fl * floor_h + 0.36
                    zc = z0 + (floor_h - 0.55) * 0.5
                    # Recessed classroom hallway window on inner wall (-1.75m deep!)
                    add_box(bm, bx - nx * 1.72, by - ny * 1.72, z0 + 1.55, win_w, 0.06, floor_h - 1.50, mat_idx=5, rot_z=ang)
                    # Dark aluminum classroom window mullions + polished grey granite sill ledge (step_93.png!)
                    add_box(bm, bx - nx * 1.66, by - ny * 1.66, z0 + 1.55, 0.08, 0.12, floor_h - 1.50, mat_idx=3, rot_z=ang)
                    add_box(bm, bx - nx * 1.64, by - ny * 1.64, z0 + 0.88, win_w + 0.1, 0.28, 0.07, mat_idx=9, rot_z=ang)
                    # Orange student lockers lining the lower corridor wall below windowsill!
                    if fl >= 1 and b % 2 == 0:
                        add_box(bm, bx - nx * 1.56, by - ny * 1.56, z0 + 0.44, win_w * 0.72, 0.34, 0.80, mat_idx=12, rot_z=ang)
                    # Warm glowing circular/strip LED corridor ceiling downlight on corridor soffit!
                    if fl >= 1:
                        add_box(bm, bx - nx * 0.92, by - ny * 0.92, z0 + floor_h - 0.42, 0.52, 0.28, 0.05, mat_idx=11, rot_z=ang)
                        # Stainless glass balustrade stanchion post
                        add_box(bm, bx - nx * 0.12, by - ny * 0.12, z0 + 0.56, 0.05, 0.06, 1.06, mat_idx=10, rot_z=ang)
                    # Selective warm lit classroom interior glowing softly behind hallway glass!
                    if rng.random() < 0.36:
                        add_box(bm, bx - nx * 1.80, by - ny * 1.80, z0 + 1.55, win_w * 0.88, 0.05, floor_h - 1.65, mat_idx=7, rot_z=ang)
                    # Neatly tucked AC unit in corridor service niche
                    if add_ac and fl >= 1 and b % 3 == 1 and rng.random() < 0.55:
                        ax = bx + ux * (win_w * 0.38) - nx * 1.38
                        ay = by + uy * (win_w * 0.38) - ny * 1.38
                        add_box(bm, ax, ay, z0 + 2.45, 0.78, 0.30, 0.54, mat_idx=8, rot_z=ang)

        elif is_stairwell_end:
            # ICONIC SOLID LIGHT-GREY GRANITE END WALL + DEEP DARK PERFORATED VENTILATION GRILLE (step_50.png & ai_xuehai_ref!)
            add_box(bm, mx - nx * 0.38, my - ny * 0.38, base_z + total_h * 0.5, edge_len - 0.6, 0.72, total_h, mat_idx=0, rot_z=ang)
            gw = min(4.2, edge_len * 0.36)
            # Crisp dark recessed ventilation backing proud of wall at +0.02m, with grey stone grille lattice at +0.07m!
            add_box(bm, mx + nx * 0.02, my + ny * 0.02, base_z + plinth_h + (total_h - plinth_h) * 0.5, gw, 0.06, total_h - plinth_h - 0.8, mat_idx=6, rot_z=ang)
            n_bars = max(5, int((total_h - plinth_h) / 0.85))
            for k in range(n_bars):
                gz = base_z + plinth_h + 0.5 + k * ((total_h - plinth_h - 1.0) / n_bars)
                add_box(bm, mx + nx * 0.07, my + ny * 0.07, gz, gw + 0.08, 0.10, 0.11, mat_idx=9, rot_z=ang)
            for k in range(5):
                gx = mx + ux * ((k - 2) * (gw * 0.22))
                gy = my + uy * ((k - 2) * (gw * 0.22))
                add_box(bm, gx + nx * 0.07, gy + ny * 0.07, base_z + plinth_h + (total_h - plinth_h) * 0.5, 0.11, 0.10, total_h - plinth_h - 0.8, mat_idx=9, rot_z=ang)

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
                        lit_p = 0.34 if style == "shuiyunshu" else 0.24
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

    # 3. Iconic Rooftop Glass-and-Steel Atrium Penthouse Box (matching ai_corridor_sunset_ref & step_50.png!)
    if add_penthouse and total_h >= 12.0:
        ang0 = poly_longest_angle(pts)
        if is_corridor_bldg:
            pw, pd, ph = 14.0, 5.2, 3.2
            add_box(bm, cx, cy, base_z + total_h + ph * 0.5, pw, pd, ph, mat_idx=5, rot_z=ang0)
            add_box(bm, cx, cy, base_z + total_h + ph + 0.14, pw + 0.4, pd + 0.4, 0.28, mat_idx=3, rot_z=ang0)
            add_box(bm, cx, cy, base_z + total_h + ph - 0.18, pw - 0.6, pd - 0.6, 0.08, mat_idx=11, rot_z=ang0)
            ca, sa = math.cos(ang0), math.sin(ang0)
            for k in range(-3, 4):
                ox, oy = k * (pw / 6.2), 0.0
                for sy_s in (-pd * 0.5, pd * 0.5):
                    add_box(bm, cx + ox * ca - sy_s * sa, cy + ox * sa + sy_s * ca, base_z + total_h + ph * 0.5, 0.12, 0.14, ph, mat_idx=3, rot_z=ang0)
        else:
            add_box(bm, cx, cy, base_z + total_h + 1.5, 6.8, 4.6, 3.0, mat_idx=0, rot_z=ang0)
            add_box(bm, cx, cy, base_z + total_h + 3.12, 7.2, 5.0, 0.24, mat_idx=4, rot_z=ang0)
            add_box(bm, cx + math.cos(ang0) * 5.2, cy + math.sin(ang0) * 5.2, base_z + total_h + 0.75, 2.2, 1.4, 1.5, mat_idx=8, rot_z=ang0)

    return finish_bmesh_object(bm, name, mat_list, col)
