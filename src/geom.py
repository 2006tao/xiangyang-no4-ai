"""1:1 Metric Blender bmesh Geometry Engine — True 3D Recessed Architectural Facades,
Interior Room Depth Boxes, 3D Extruded Chinese Calligraphy, Roads, and Plazas.

Coordinate conversion from osmData.json:
  osmData uses [x = East, z = South].
  Blender uses [X = East, Y = North = -osm_z, Z = Up].
"""
import json
import math
import random
from pathlib import Path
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


def _add_uv_wall_quad(bm, uv_layer, cx, cy, cz, width, height, ux, uy, nx, ny, mat_idx, u_repeat=1.0):
    """Creates a clean UV-mapped vertical quad facing outward along (nx, ny) with optional horizontal U repeat."""
    hw, hh = width * 0.5, height * 0.5
    coords = [
        (cx - ux * hw, cy - uy * hw, cz - hh),
        (cx + ux * hw, cy + uy * hw, cz - hh),
        (cx + ux * hw, cy + uy * hw, cz + hh),
        (cx - ux * hw, cy - uy * hw, cz + hh),
    ]
    vs = [bm.verts.new(c) for c in coords]
    try:
        f = bm.faces.new(vs)
        f.material_index = mat_idx
        for loop, uv in zip(f.loops, ((0.0, 0.0), (u_repeat, 0.0), (u_repeat, 1.0), (0.0, 1.0))):
            loop[uv_layer].uv = uv
    except ValueError:
        pass


def _add_stepped_ext_window(bm, bx, by, z0, win_h, win_w, nx, ny, ux, uy, ang, is_lit=False):
    """Double-stepped dry-hung stone exterior classroom window (Tsinghua benchmark):
    0.14m proud outer stone surround + 0.12m recessed dark-bronze mullion frame + arch_glass + dark_interior."""
    zc = z0 + win_h * 0.5
    # Distinct recessed dark_interior backing (-0.33m) or warm_interior_lit (-0.32m), zero z-fight
    add_box(bm, bx - nx * 0.33, by - ny * 0.33, zc, max(0.3, win_w - 0.10), 0.04, max(0.4, win_h - 0.10), mat_idx=7 if is_lit else 6, rot_z=ang)
    # Recessed reflective arch_glass pane (-0.28m)
    add_box(bm, bx - nx * 0.28, by - ny * 0.28, zc, max(0.3, win_w - 0.10), 0.024, max(0.4, win_h - 0.10), mat_idx=5, rot_z=ang)
    # Inner 0.12m deep dark-bronze mullion frame (mat 17, centered at -0.22m -> [-0.28, -0.16])
    bf = 0.06
    add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + win_h - bf * 0.5, win_w, 0.12, bf, mat_idx=17, rot_z=ang)
    add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + bf * 0.5, win_w, 0.12, bf, mat_idx=17, rot_z=ang)
    for sx_m in (-win_w * 0.5 + bf * 0.5, 0.0, win_w * 0.5 - bf * 0.5):
        add_box(bm, bx + ux * sx_m - nx * 0.22, by + uy * sx_m - ny * 0.22, zc, bf, 0.12, win_h, mat_idx=17, rot_z=ang)
    # Upper transom bar at ~72% height
    add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + win_h * 0.72, win_w - bf, 0.115, 0.055, mat_idx=17, rot_z=ang)
    # Outer 0.14m dry-hung stone surround step (mat 9 granite_grey, centered at -0.07m -> [-0.19, +0.05] proud!)
    sw = 0.14
    add_box(bm, bx - nx * 0.07, by - ny * 0.07, z0 + win_h + sw * 0.5, win_w + sw * 2.0 + 0.06, 0.24, sw, mat_idx=9, rot_z=ang)
    # Recessed dark head lintel drip groove (`窗楣滴水线`) cleanly under top stone surround
    add_box(bm, bx + nx * 0.01, by + ny * 0.01, z0 + win_h + 0.012, win_w + 0.04, 0.05, 0.024, mat_idx=3, rot_z=ang)
    for sx_j in (-1.0, 1.0):
        jx = bx + ux * (sx_j * (win_w * 0.5 + sw * 0.5))
        jy = by + uy * (sx_j * (win_w * 0.5 + sw * 0.5))
        add_box(bm, jx - nx * 0.07, jy - ny * 0.07, zc, sw, 0.24, win_h + 0.02, mat_idx=9, rot_z=ang)
    # Projecting stone drip sill (depth 0.34m, proud to +0.11m!) + dark-bronze sheet flashing lip & under-sill drip kerf (`窗台滴水线`)
    add_box(bm, bx - nx * 0.06, by - ny * 0.06, z0 - 0.05, win_w + sw * 2.0 + 0.14, 0.34, 0.10, mat_idx=9, rot_z=ang)
    add_box(bm, bx + nx * 0.07, by + ny * 0.07, z0 - 0.008, win_w + sw * 2.0 + 0.16, 0.09, 0.024, mat_idx=17, rot_z=ang)
    add_box(bm, bx + nx * 0.05, by + ny * 0.05, z0 - 0.105, win_w + sw * 2.0 + 0.10, 0.045, 0.020, mat_idx=3, rot_z=ang)


def _add_ac_unit_with_brackets(bm, ax, ay, zc, nx, ny, ux, uy, ang, wall_dir=-1.0):
    """Realistic bracketed split-AC outdoor condenser unit: galvanized L-brackets bolted into wall,
    white steel cabinet (0.82x0.32x0.58m), recessed circular fan grille + louver slats & insulated conduit."""
    # wall_dir = -1 means wall sits at -nx (exterior facade); +1 means wall sits at +nx
    wd = wall_dir
    # Pair of bolted galvanized steel wall-mount L-brackets directly beneath condenser!
    for s_b in (-0.28, 0.28):
        bx_b = ax + ux * s_b
        by_b = ay + uy * s_b
        # Horizontal support arm under condenser
        add_box(bm, bx_b, by_b, zc - 0.315, 0.045, 0.34, 0.04, mat_idx=10, rot_z=ang)
        # Vertical wall flange bolted into masonry + diagonal angle brace
        add_box(bm, bx_b + nx * (wd * 0.17), by_b + ny * (wd * 0.17), zc - 0.45, 0.05, 0.035, 0.32, mat_idx=10, rot_z=ang)
        add_cyl_along(bm, (bx_b + nx * (wd * 0.15), by_b + ny * (wd * 0.15), zc - 0.56),
                      (bx_b - nx * (wd * 0.11), by_b - ny * (wd * 0.11), zc - 0.315), 0.015, segs=6, mat_idx=10, smooth=False)
    # Main white powder-coated steel condenser housing + top rain lid + service valve panel
    add_box(bm, ax, ay, zc, 0.82, 0.32, 0.58, mat_idx=8, rot_z=ang)
    add_box(bm, ax, ay, zc + 0.295, 0.84, 0.34, 0.025, mat_idx=10, rot_z=ang)
    # Recessed dark circular fan shroud + protective dark horizontal louver grille on outward face (-wd*nx)
    out_n = -wd
    fx_g = ax + ux * (-0.12) + nx * (out_n * 0.162)
    fy_g = ay + uy * (-0.12) + ny * (out_n * 0.162)
    add_cyl_along(bm, (fx_g - nx * (out_n * 0.018), fy_g - ny * (out_n * 0.018), zc),
                  (fx_g + nx * (out_n * 0.014), fy_g + ny * (out_n * 0.014), zc), 0.205, segs=12, mat_idx=6, smooth=True)
    for g_dz in (-0.12, -0.04, 0.04, 0.12):
        add_box(bm, fx_g + nx * (out_n * 0.012), fy_g + ny * (out_n * 0.012), zc + g_dz, 0.36, 0.018, 0.018, mat_idx=3, rot_z=ang)
    # Insulated white copper refrigerant & condensate line curving cleanly into wall
    cx_p = ax + ux * 0.43
    cy_p = ay + uy * 0.43
    add_cyl_along(bm, (cx_p, cy_p, zc - 0.12), (cx_p + nx * (wd * 0.18), cy_p + ny * (wd * 0.18), zc - 0.12), 0.026, segs=6, mat_idx=15, smooth=True)
    add_cyl_along(bm, (cx_p + nx * (wd * 0.16), cy_p + ny * (wd * 0.16), zc - 0.12),
                  (cx_p + nx * (wd * 0.16), cy_p + ny * (wd * 0.16), zc + 0.22), 0.026, segs=6, mat_idx=15, smooth=True)


def _add_louver_ac_slot(bm, lx, ly, z_mid, nx, ny, ux, uy, ang):
    """Vertical recessed dark-bronze horizontal louver slot (0.68m x 1.15m) with tucked AC condenser + fan grille."""
    sw, sh = 0.68, 1.15
    # Deep matte dark recess cavity behind louvers
    add_box(bm, lx - nx * 0.34, ly - ny * 0.34, z_mid, sw - 0.06, 0.06, sh - 0.06, mat_idx=6, rot_z=ang)
    # Realistic white/grey exterior AC condenser box + dark fan grille tucked cleanly behind the bronze slats!
    add_box(bm, lx - nx * 0.24, ly - ny * 0.24, z_mid - 0.18, 0.56, 0.22, 0.56, mat_idx=8, rot_z=ang)
    add_box(bm, lx - nx * 0.125, ly - ny * 0.125, z_mid - 0.18, 0.34, 0.025, 0.34, mat_idx=3, rot_z=ang)
    # Crisp outer dark-bronze perimeter louver frame (mat 17, flush/proud to +0.02m)
    ft = 0.045
    add_box(bm, lx - nx * 0.05, ly - ny * 0.05, z_mid + sh * 0.5 - ft * 0.5, sw, 0.14, ft, mat_idx=17, rot_z=ang)
    add_box(bm, lx - nx * 0.05, ly - ny * 0.05, z_mid - sh * 0.5 + ft * 0.5, sw, 0.14, ft, mat_idx=17, rot_z=ang)
    for sx_l in (-sw * 0.5 + ft * 0.5, sw * 0.5 - ft * 0.5):
        add_box(bm, lx + ux * sx_l - nx * 0.05, ly + uy * sx_l - ny * 0.05, z_mid, ft, 0.14, sh, mat_idx=17, rot_z=ang)
    # 9 crisp horizontal dark-bronze louver blades spaced cleanly so tucked AC condenser subtly shows through!
    n_blades = 9
    for bi in range(n_blades):
        bz = z_mid - sh * 0.5 + 0.11 + bi * ((sh - 0.22) / (n_blades - 1))
        add_box(bm, lx - nx * 0.03, ly - ny * 0.03, bz, sw - ft * 2.0, 0.085, 0.024, mat_idx=17, rot_z=ang)


def _add_rain_downspout(bm, dx_p, dy_p, z_bot, z_top, nx, ny, ang):
    """Crisp Ø0.09m exterior aluminum rain downspout with wall-strap brackets every 3.5m & discharge shoe at z=0.35m."""
    # Collector hopper box just below parapet coping
    add_box(bm, dx_p - nx * 0.02, dy_p - ny * 0.02, z_top - 0.12, 0.18, 0.16, 0.22, mat_idx=10, rot_z=ang)
    # Vertical cylindrical pipe (radius=0.045m -> Ø0.09m)
    add_cyl_along(bm, (dx_p, dy_p, z_bot + 0.48), (dx_p, dy_p, z_top - 0.16), 0.045, segs=8, mat_idx=10, smooth=True)
    # Angled bottom discharge shoe discharging away from plinth at z=0.35m
    add_cyl_along(bm, (dx_p, dy_p, z_bot + 0.50), (dx_p + nx * 0.22, dy_p + ny * 0.22, z_bot + 0.35), 0.046, segs=8, mat_idx=10, smooth=True)
    # Horizontal wall-strap mounting brackets every 3.5m
    zb = z_bot + 1.10
    while zb < z_top - 0.45:
        add_box(bm, dx_p - nx * 0.035, dy_p - ny * 0.035, zb, 0.14, 0.11, 0.045, mat_idx=3, rot_z=ang)
        zb += 3.5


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


def create_calligraphy_curve(name, json_path, cx, cy, cz, rot_z, mat, col,
                             extrude=0.048, bevel=0.008, scale=(1.0, 1.0)):
    """Build a native 2D-filled extruded 3D Blender CURVE from traced calligraphy contour loops."""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    curve = bpy.data.curves.new(name=name, type="CURVE")
    curve.dimensions = "2D"
    curve.fill_mode = "BOTH"
    curve.extrude = extrude
    curve.bevel_depth = bevel
    curve.bevel_resolution = 2
    curve.resolution_u = 2
    for lp in data["loops"]:
        pts = lp["pts"]
        if len(pts) < 3:
            continue
        sp = curve.splines.new("POLY")
        sp.use_cyclic_u = True
        sp.points.add(len(pts) - 1)
        for i, (px, py) in enumerate(pts):
            sp.points[i].co = (px, py, 0.0, 1.0)
    curve.materials.append(mat)
    obj = bpy.data.objects.new(name, curve)
    obj.location = (cx, cy, cz)
    obj.rotation_euler = (math.pi * 0.5, 0.0, rot_z)
    obj.scale = (scale[0], scale[1], 1.0)
    col.objects.link(obj)
    return obj


def _roof_panel_seams(bm, outline, z, angle):
    """Clip pale roof joints to each wing, including the two courtyard cutouts."""
    for axis in (angle, angle + math.pi / 2):
        c, s = math.cos(axis), math.sin(axis)
        local = [(x*c+y*s, y*c-x*s) for x, y in outline]
        lo, hi = min(y for _, y in local), max(y for _, y in local)
        spans = max(1, round((hi-lo) / 5.6))
        for j in range(1, spans):
            v = lo + (hi-lo)*j/spans
            crossings = sorted(x + (v-y)*(xx-x)/(yy-y)
                               for (x, y), (xx, yy) in zip(local, local[1:]+local[:1])
                               if (y <= v) != (yy <= v))
            for start, end in zip(crossings[::2], crossings[1::2]):
                if end-start < 0.3:
                    continue
                u = (start+end)/2
                add_box(bm, u*c-v*s, u*s+v*c, z+0.008, end-start-0.12, 0.10,
                        0.022, mat_idx=15, rot_z=axis)


def _build_plaza_wing_facade(bm, p_north, p_south, nx, ny, floors, floor_h, base_z, add_ac=True):
    """Photo-exact 1:1 sculpted 48m plaza-facing wing for 明德楼 (A5) & 立德楼 (A2).
    Verified from BV17841137KZ step_25 / step_16_shot_3, BV1Ga411x7DX step_65_shot_2 & douyin_collage:
      Zone A [0.0..8.8m]   : Projecting north balcony wing (cantilevered glass rail + vertical cream louvers)
      Zone B [8.8..13.0m]  : Deeply recessed (-1.85m) open balcony/stairwell loggia slot #1
      Zone C [13.0..31.8m] : Main 4-column x 3-row deeply recessed classroom block directly above 1F name portal
      Zone D [31.8..35.8m] : Deeply recessed (-1.85m) open corridor/balcony loggia slot #2
      Zone E [35.8..L]     : Solid cream stone south corner block with twin narrow vertical window slits.
    """
    dx, dy = p_south[0] - p_north[0], p_south[1] - p_north[1]
    L = math.hypot(dx, dy)
    if L < 20.0:
        return
    tx, ty = dx / L, dy / L
    ang = math.atan2(ty, tx)
    total_h = floors * floor_h

    def _box_u(u0, u1, n_off, depth, z0, z1, mi):
        w = u1 - u0
        h = z1 - z0
        if w <= 0.01 or h <= 0.01:
            return
        um = 0.5 * (u0 + u1)
        cx = p_north[0] + tx * um + nx * n_off
        cy = p_north[1] + ty * um + ny * n_off
        add_box(bm, cx, cy, base_z + 0.5 * (z0 + z1), w, depth, h, mat_idx=mi, rot_z=ang)

    # 1F recessed dark-glazed & cool-grey stone wall behind the continuous 1F plaza plinth (z=0..floor_h)
    _box_u(0.0, L, -0.34, 0.24, 0.0, floor_h, 9)
    _box_u(14.0, 30.8, -0.46, 0.06, 0.36, floor_h - 0.12, 6)
    _box_u(14.0, 30.8, -0.36, 0.04, 0.36, floor_h - 0.12, 5)

    # Signature 5-story architecture (step_25.png, step_57_shot_1.png, step_65_shot_2.png):
    # 1F grey stone plinth -> RECESSED 2F (-1.32m) dark-mullioned horizontal glass shadow reveal -> 3F-5F cantilevered cream mass!
    upper_start = 2 if floors >= 5 else 1
    z_up0 = upper_start * floor_h
    if floors >= 5:
        # 2F recessed structural wall & continuous horizontal dark-louvered glass band (n_off=-0.56..-0.68 stays
        # strictly outside build_classroom.py's carving volume so 2F NEVER punches see-through holes to the courtyard!)
        _box_u(0.0, L, -0.62, 0.28, floor_h, floor_h + 0.96, 9)
        _box_u(0.0, L, -0.68, 0.08, floor_h + 0.96, z_up0 - 0.28, 6)
        _box_u(0.0, L, -0.61, 0.04, floor_h + 0.96, z_up0 - 0.28, 5)
        _box_u(0.0, L, -0.56, 0.12, floor_h + 0.94, floor_h + 1.02, 3)
        _box_u(0.0, L, -0.56, 0.12, z_up0 - 0.34, z_up0 - 0.24, 3)
        _box_u(0.0, L, -0.56, 0.10, floor_h + 2.86, floor_h + 2.93, 3)
        # Rhythmic recessed piers & dark mullions across 2F glass ribbon (+ fine vertical louver fins above Zone C!)
        for p_u in (0.45, 8.45, 12.95, 17.68, 22.40, 27.13, 31.85, 35.75, L - 0.45):
            _box_u(p_u - 0.36, p_u + 0.36, -0.50, 0.44, floor_h, z_up0, 0)
        n_m2 = max(12, int(L / 1.55))
        for k_m in range(1, n_m2):
            mu2 = k_m * (L / n_m2)
            _box_u(mu2 - 0.032, mu2 + 0.032, -0.56, 0.12, floor_h + 0.96, z_up0 - 0.28, 3)
        # Vertical slim stone/metal fin louvers across recessed Zone C 2F band (matches step_25.png directly above 立德楼!)
        for kl in range(1, 24):
            lu2 = 13.2 + kl * ((31.6 - 13.2) / 24.0)
            _box_u(lu2 - 0.028, lu2 + 0.028, -0.46, 0.18, floor_h + 0.96, z_up0 - 0.28, 9)
        # Cantilevered cream overhang soffit slab framing the crisp shadow reveal under 3F-5F!
        _box_u(0.0, L, -0.34, 1.12, z_up0 - 0.28, z_up0 + 0.04, 0)
        # Outdoor white AC condenser units perched cleanly on 1F plinth terrace ledge (step_25.png & step_57_shot_1.png!)
        for ac_u in (6.2, 16.4, 21.2, 26.0, 30.6):
            _box_u(ac_u - 0.42, ac_u + 0.42, -0.28, 0.34, floor_h + 0.88, floor_h + 1.56, 8)
            _box_u(ac_u - 0.28, ac_u + 0.28, -0.10, 0.04, floor_h + 0.96, floor_h + 1.48, 3)

    # Roof parapets & coping following articulated massing (recessed at Zones B & D per step_65_shot_2!)
    for za, zb, noff, ph in (
        (0.0, 8.85, -0.18, 1.32),
        (8.85, 12.95, -0.78, 0.88),
        (12.95, 31.85, -0.18, 1.38),
        (31.85, 35.75, -0.78, 0.88),
        (35.75, L, -0.18, 1.32),
    ):
        _box_u(za, zb, noff, 0.44, total_h, total_h + ph, 0)
        _box_u(za - 0.04, zb + 0.04, noff, 0.62, total_h + ph, total_h + ph + 0.11, 3)
        _box_u(za, zb, noff + 0.14, 0.06, total_h + ph - 0.04, total_h + ph, 6)

    # ── ZONE A [0.0 .. 8.8m]: Projecting North Balcony End Wing (3F flush louver, 4F & 5F cantilevered balconies per step_25.png!) ──
    _box_u(0.0, 0.92, -0.22, 0.56, z_up0, total_h, 0)
    _box_u(8.08, 8.85, -0.22, 0.56, z_up0, total_h, 0)
    _box_u(0.0, 8.85, -0.96, 0.18, z_up0, total_h, 0)  # solid inner wall behind balconies
    for fl in range(upper_start, floors):
        zf = fl * floor_h
        is_cant_balc = (fl > upper_start) or (floors < 5)
        balc_front = 0.72 if is_cant_balc else -0.02
        # Cantilevered balcony deck slab (+0.78m proud on 4F/5F; flush on 3F per step_57_shot_1.png!)
        _box_u(0.75, 8.20, -0.10 if is_cant_balc else -0.48, 1.76 if is_cant_balc else 1.00, zf, zf + 0.30, 0)
        _box_u(0.75, 8.20, balc_front + 0.06, 0.08, zf + 0.24, zf + 0.34, 15)
        # Tempered glass safety railing + brushed stainless handrail + corner posts
        _box_u(0.95, 8.05, balc_front, 0.04, zf + 0.30, zf + 1.24, 5)
        _box_u(0.92, 8.08, balc_front, 0.07, zf + 1.24, zf + 1.30, 10)
        for pu in (0.98, 2.75, 4.52, 6.28, 8.02):
            _box_u(pu - 0.025, pu + 0.025, balc_front, 0.06, zf + 0.30, zf + 1.26, 10)
        # South half [4.25..8.05]: recessed sliding glass window/door
        _box_u(4.25, 8.05, -0.92, 0.06, zf + 0.32, zf + floor_h - 0.16, 6)
        _box_u(4.25, 8.05, -0.84, 0.04, zf + 0.32, zf + floor_h - 0.16, 5)
        for mu in (4.28, 5.52, 6.78, 8.02):
            _box_u(mu - 0.04, mu + 0.04, -0.80, 0.12, zf + 0.32, zf + floor_h - 0.16, 3)
        _box_u(4.25, 8.05, -0.80, 0.12, zf + 2.55, zf + 2.63, 3)
        # North half [0.95..4.25]: full-height vertical pale-cream sun-shading louver screen (9 slats!)
        _box_u(0.95, 4.25, -0.88, 0.08, zf + 0.32, zf + floor_h - 0.16, 6)
        _box_u(0.95, 4.25, -0.82, 0.04, zf + 0.32, zf + floor_h - 0.16, 5)
        for k in range(9):
            lu = 1.15 + k * 0.36
            _box_u(lu - 0.032, lu + 0.032, -0.18, 0.28, zf + 0.30, zf + floor_h - 0.02, 0)
    # Top canopy slab closing 5F Zone A balcony cleanly
    _box_u(0.0, 8.85, -0.10, 1.76, total_h - 0.28, total_h, 0)

    # ── ZONES B [8.8..13.0m] & D [31.8..35.8m]: Deeply Recessed (-1.85m) Open Balcony / Corridor Loggia Slots ──
    for ua, ub in ((8.85, 12.95), (31.85, 35.75)):
        # Solid cream side return cheek walls sealing the deep architectural recess
        _box_u(ua - 0.18, ua + 0.14, -0.92, 1.92, z_up0, total_h, 0)
        _box_u(ub - 0.14, ub + 0.18, -0.92, 1.92, z_up0, total_h, 0)
        # Deep shadowed back wall with dark glazing & crisp floor-by-floor balcony slabs + glass rails
        _box_u(ua + 0.10, ub - 0.10, -1.86, 0.12, z_up0, total_h, 6)
        _box_u(ua + 0.14, ub - 0.14, -1.78, 0.04, z_up0, total_h, 5)
        for mu_f in (0.33, 0.67):
            mu = ua + (ub - ua) * mu_f
            _box_u(mu - 0.04, mu + 0.04, -1.74, 0.10, z_up0, total_h, 3)
        for fl in range(upper_start, floors):
            zf = fl * floor_h
            _box_u(ua + 0.06, ub - 0.06, -1.08, 1.56, zf, zf + 0.28, 0)
            _box_u(ua + 0.10, ub - 0.10, -0.38, 0.04, zf + 0.28, zf + 1.22, 5)
            _box_u(ua + 0.08, ub - 0.08, -0.38, 0.07, zf + 1.22, zf + 1.28, 10)
            for pf in (0.25, 0.50, 0.75):
                pu = ua + (ub - ua) * pf
                _box_u(pu - 0.025, pu + 0.025, -0.38, 0.06, zf + 0.28, zf + 1.24, 10)
        _box_u(ua, ub, -1.02, 1.72, total_h - 0.34, total_h, 0)

    # ── ZONE C [12.95 .. 31.85m]: Main 4-Column x 3-Row Classroom Facade (3F-5F) DIRECTLY ABOVE 明德楼 / 立德楼! ──
    zc_u0, zc_u1 = 12.95, 31.85
    bay_p = (zc_u1 - zc_u0) / 4.0  # 4.725m per bay (exact 4 columns x 3 upper rows!)
    # 5 crisp cream-stone vertical piers framing the 4 window columns
    for bi in range(5):
        pu = zc_u0 + bi * bay_p
        pw = 0.86 if bi in (0, 4) else 0.78
        _box_u(pu - pw * 0.5, pu + pw * 0.5, -0.16, 0.56, z_up0, total_h, 0)
    # Rain downspouts tucked neatly against outer Zone C piers
    for ds_u in (zc_u0 + 0.22, zc_u1 - 0.22):
        _add_rain_downspout(bm, p_north[0] + tx * ds_u + nx * 0.16, p_north[1] + ty * ds_u + ny * 0.16,
                            base_z + z_up0, base_z + total_h, nx, ny, ang)
    for fl in range(upper_start, floors):
        zf = fl * floor_h
        # Continuous crisp horizontal cream spandrel band + slim projecting sill + terracotta accent reveal
        _box_u(zc_u0 - 0.10, zc_u1 + 0.10, -0.16, 0.54, zf, zf + 0.94, 0)
        _box_u(zc_u0 - 0.12, zc_u1 + 0.12, 0.14, 0.12, zf + 0.06, zf + 0.22, 15)
        _box_u(zc_u0 - 0.06, zc_u1 + 0.06, 0.11, 0.08, zf + 0.76, zf + 0.94, 2)
        _box_u(zc_u0 - 0.08, zc_u1 + 0.08, -0.16, 0.54, zf + floor_h - 0.28, zf + floor_h, 0)
        win_z0 = zf + 0.96
        win_z1 = zf + floor_h - 0.28
        win_h = win_z1 - win_z0
        for bi in range(4):
            u_a = zc_u0 + bi * bay_p + 0.42
            u_b = zc_u0 + (bi + 1) * bay_p - 0.42
            # Split bay into recessed multi-pane window (2.82m) + compact bronze-louver AC pocket (0.76m)
            w_u0, w_u1 = u_a + 0.12, u_b - 0.88
            l_u0, l_u1 = u_b - 0.78, u_b - 0.06
            # Warm terracotta recessed vertical side cheeks framing the recessed window opening
            _box_u(w_u0 - 0.14, w_u0, -0.06, 0.42, win_z0, win_z1, 2)
            _box_u(w_u1, w_u1 + 0.14, -0.06, 0.42, win_z0, win_z1, 2)
            # Carvable dark interior backing (-0.42m) + recessed reflective Low-E glass (-0.34m) + bronze mullions
            _box_u(w_u0, w_u1, -0.42, 0.04, win_z0 + 0.04, win_z1 - 0.04, 6)
            _box_u(w_u0, w_u1, -0.34, 0.03, win_z0 + 0.04, win_z1 - 0.04, 5)
            _box_u(w_u0, w_u1, -0.28, 0.12, win_z0, win_z0 + 0.06, 17)
            _box_u(w_u0, w_u1, -0.28, 0.12, win_z1 - 0.06, win_z1, 17)
            _box_u(w_u0, w_u1, -0.28, 0.11, win_z0 + win_h * 0.72, win_z0 + win_h * 0.72 + 0.055, 17)
            for mf in (0.0, 0.33, 0.67, 1.0):
                mu = w_u0 + (w_u1 - w_u0) * mf
                _box_u(mu - 0.03, mu + 0.03, -0.28, 0.12, win_z0, win_z1, 17)
            # Projecting stone sill + 2 slim horizontal metallic safety guardrails across lower window
            _box_u(w_u0 - 0.14, w_u1 + 0.14, 0.02, 0.38, win_z0 - 0.08, win_z0, 9)
            for dz_r in (0.20, 0.44):
                _box_u(w_u0, w_u1, -0.10, 0.04, win_z0 + dz_r, win_z0 + dz_r + 0.04, 10)
            # Recessed AC louver pocket beside window (with tucked white AC condenser visible behind slats)
            lu_c = 0.5 * (l_u0 + l_u1)
            lx_p = p_north[0] + tx * lu_c
            ly_p = p_north[1] + ty * lu_c
            lv_zc = win_z0 + win_h * 0.44
            _box_u(l_u0 - 0.04, l_u1 + 0.04, -0.18, 0.44, win_z0, lv_zc - 0.58, 0)
            _box_u(l_u0 - 0.04, l_u1 + 0.04, -0.18, 0.44, lv_zc + 0.58, win_z1, 0)
            _add_louver_ac_slot(bm, lx_p, ly_p, base_z + lv_zc, nx, ny, tx, ty, ang)

    # ── ZONE E [35.75 .. L]: Solid Cream Stone South Corner Block with Twin Narrow Vertical Slits (3F-5F) ──
    ze_u0, ze_u1 = 35.75, L
    slot_w, gap_w = 0.64, 0.40
    s_center = ze_u0 + (ze_u1 - ze_u0) * 0.54
    sl0_a, sl0_b = s_center - gap_w * 0.5 - slot_w, s_center - gap_w * 0.5
    sl1_a, sl1_b = s_center + gap_w * 0.5, s_center + gap_w * 0.5 + slot_w
    for fl in range(upper_start, floors):
        zf = fl * floor_h
        _box_u(ze_u0, ze_u1, -0.18, 0.46, zf, zf + 0.48, 0)
        _box_u(ze_u0, ze_u1, -0.18, 0.46, zf + floor_h - 0.44, zf + floor_h, 0)
        _box_u(ze_u0, sl0_a, -0.18, 0.46, zf + 0.48, zf + floor_h - 0.44, 0)
        _box_u(sl0_b, sl1_a, -0.18, 0.46, zf + 0.48, zf + floor_h - 0.44, 0)
        _box_u(sl1_b, ze_u1, -0.18, 0.46, zf + 0.48, zf + floor_h - 0.44, 0)
        for sa, sb in ((sl0_a, sl0_b), (sl1_a, sl1_b)):
            _box_u(sa, sb, -0.36, 0.05, zf + 0.48, zf + floor_h - 0.44, 6)
            _box_u(sa, sb, -0.28, 0.03, zf + 0.48, zf + floor_h - 0.44, 5)
            _box_u(sa, sb, -0.23, 0.09, zf + 2.38, zf + 2.44, 3)


def _build_front_south_facade(bm, x1, y1, x2, y2, floors, floor_h, base_z, variant):
    """Photo-exact 1:1 South Gate flanking facades for 至真楼 (A6 e04) & 至善楼 (A1 e11).
    Triangulated from BV17841137KZ step_25_shot_2/3/5 & step_57_shot_1 & BV1Ga411x7DX step_65_shot_1:
      - 1F: Cool light-grey dry-hung stone podium with dense rhythmic narrow vertical slit windows
            (+ flush recessed glass entrance on 至善楼 west end, ZERO protruding portico!)
            and crisp continuous dark horizontal shadow reveal band below 2F!
      - 2F-4F: Deeply recessed terracotta-cheeked window bays + crisp cream stone end block with tall vertical slits!
    """
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 10.0:
        return
    ux, uy = dx / L, dy / L
    nx, ny = dy / L, -dx / L
    ang = math.atan2(uy, ux)
    total_h = floors * floor_h

    def _box_u(u0, u1, n_off, depth, z0, z1, mi):
        w, h = u1 - u0, z1 - z0
        if w <= 0.01 or h <= 0.01:
            return
        um = 0.5 * (u0 + u1)
        add_box(bm, x1 + ux * um + nx * n_off, y1 + uy * um + ny * n_off,
                base_z + 0.5 * (z0 + z1), w, depth, h, mat_idx=mi, rot_z=ang)

    # ── 1F Cool Grey Dry-Hung Stone Podium with Dense Vertical Narrow Slit Windows ──
    slit_z0, slit_z1 = 0.58, 3.06
    _box_u(0.0, L, -0.18, 0.52, 0.0, slit_z0, 9)
    _box_u(0.0, L, -0.18, 0.52, slit_z1, floor_h - 0.24, 9)
    # Continuous dark shadow recess band separating 1F grey base from 2F cream stone volume!
    _box_u(0.0, L, -0.34, 0.20, floor_h - 0.24, floor_h, 6)
    _box_u(0.0, L, 0.04, 0.22, floor_h - 0.04, floor_h + 0.08, 15)

    if variant == "zhizhen_south":
        # Photo-exact 1F plinth (ref_zhizhen_0039): 5 west narrow vertical slits + solid stone pier + 8 east-center slits + recessed far-east service bay
        slit_w = 0.60
        slit_centers = [2.2 + k * 2.15 for k in range(5)] + [15.8 + k * 2.12 for k in range(8)]
        cur_u = 0.0
        for sc in slit_centers:
            sa, sb = sc - slit_w * 0.5, sc + slit_w * 0.5
            _box_u(cur_u, sa, -0.18, 0.52, slit_z0, slit_z1, 9)
            _box_u(sa, sb, -0.36, 0.06, slit_z0, slit_z1, 6)
            _box_u(sa, sb, -0.28, 0.03, slit_z0, slit_z1, 5)
            _box_u(sa, sb, -0.22, 0.12, slit_z0, slit_z0 + 0.06, 3)
            _box_u(sa, sb, -0.22, 0.12, slit_z1 - 0.06, slit_z1, 3)
            _box_u(sa, sb, -0.22, 0.10, slit_z0 + 1.80, slit_z0 + 1.86, 3)
            cur_u = sb
        # Recessed dark-glazed far-east doorway bay near SE podium junction (u in [35.4..39.2])
        _box_u(cur_u, 35.4, -0.18, 0.52, slit_z0, slit_z1, 9)
        _box_u(35.4, 39.2, -0.62, 0.14, 0.0, floor_h - 0.24, 6)
        _box_u(35.4, 39.2, -0.52, 0.04, 0.16, slit_z1 + 0.24, 5)
        for mu_z in (35.44, 36.70, 37.94, 39.16):
            _box_u(mu_z - 0.04, mu_z + 0.04, -0.48, 0.12, 0.16, slit_z1 + 0.24, 3)
        _box_u(35.4, 39.2, -0.48, 0.12, 2.46, 2.53, 3)
        _box_u(39.2, L, -0.18, 0.52, slit_z0, slit_z1, 9)
        # Verified across 00:15, 00:17, 00:39: 7 wide recessed terracotta bays + 3 narrow vertical end slits!
        win_u0, win_u1, n_bays = 0.6, 33.4, 7
        end_u0, end_u1, n_end_slits = 33.4, L, 3
    else:
        # 至善楼 A1 e11 (28.88m): verified on BOTH ref_zhishan_0015 & ref_zhishan_0039:
        # 1F: 4 narrow vertical slits left [2.6..10.4] + flush recessed glazed center doorway [11.8..15.8] + 4 slits right [17.2..27.4]
        slit_w = 0.60
        cur_u = 0.0
        for sc in [3.2 + k * 2.15 for k in range(4)]:
            sa, sb = sc - slit_w * 0.5, sc + slit_w * 0.5
            _box_u(cur_u, sa, -0.18, 0.52, slit_z0, slit_z1, 9)
            _box_u(sa, sb, -0.36, 0.06, slit_z0, slit_z1, 6)
            _box_u(sa, sb, -0.28, 0.03, slit_z0, slit_z1, 5)
            _box_u(sa, sb, -0.22, 0.12, slit_z0, slit_z0 + 0.06, 3)
            _box_u(sa, sb, -0.22, 0.12, slit_z1 - 0.06, slit_z1, 3)
            _box_u(sa, sb, -0.22, 0.10, slit_z0 + 1.80, slit_z0 + 1.86, 3)
            cur_u = sb
        # Flush recessed glazed entrance vestibule in center of 1F plinth (u in [11.8..15.8], ZERO protruding canopy!)
        _box_u(cur_u, 11.8, -0.18, 0.52, slit_z0, slit_z1, 9)
        _box_u(11.8, 15.8, -0.68, 0.14, 0.0, floor_h - 0.24, 6)
        _box_u(11.8, 15.8, -0.58, 0.04, 0.18, slit_z1 + 0.18, 5)
        for mu_e in (11.84, 12.84, 13.80, 14.76, 15.76):
            _box_u(mu_e - 0.04, mu_e + 0.04, -0.54, 0.12, 0.18, slit_z1 + 0.18, 3)
        _box_u(11.8, 15.8, -0.54, 0.12, 2.48, 2.55, 3)
        _box_u(11.7, 15.9, -0.22, 0.92, 0.0, 0.18, 9)
        cur_u = 15.8
        for sc in [18.0 + k * 2.55 for k in range(4)]:
            sa, sb = sc - slit_w * 0.5, sc + slit_w * 0.5
            _box_u(cur_u, sa, -0.18, 0.52, slit_z0, slit_z1, 9)
            _box_u(sa, sb, -0.36, 0.06, slit_z0, slit_z1, 6)
            _box_u(sa, sb, -0.28, 0.03, slit_z0, slit_z1, 5)
            _box_u(sa, sb, -0.22, 0.12, slit_z0, slit_z0 + 0.06, 3)
            _box_u(sa, sb, -0.22, 0.12, slit_z1 - 0.06, slit_z1, 3)
            _box_u(sa, sb, -0.22, 0.10, slit_z0 + 1.80, slit_z0 + 1.86, 3)
            cur_u = sb
        _box_u(cur_u, L, -0.18, 0.52, slit_z0, slit_z1, 9)
        # Verified across BOTH 00:15 & 00:39: 3 vertical narrow west end slits + 4 wide recessed terracotta bays!
        end_u0, end_u1, n_end_slits = 0.0, 7.6, 3
        win_u0, win_u1, n_bays = 7.6, L - 0.6, 4

    # ── 2F Recessed Dark Horizontal Window Ribbon + 3F-5F Cantilevered Terracotta-Cheeked Classroom Bays (5-story per step_25_shot_2 & step_25_shot_5!) ──
    upper_start = 2 if floors >= 5 else 1
    z_up0 = upper_start * floor_h
    if floors >= 5:
        # Keep 2F recessed dark ribbon (-0.56m glass / -0.68m solid backing) outside build_classroom.py interior carving volume (eliminates 2F see-through hole!)
        _box_u(0.0, L, -0.56, 0.24, floor_h, floor_h + 0.58, 9)
        _box_u(0.0, L, -0.70, 0.24, floor_h + 0.04, z_up0 - 0.16, 6)
        _box_u(0.0, L, -0.56, 0.04, floor_h + 0.58, z_up0 - 0.28, 5)
        _box_u(0.0, L, -0.50, 0.12, floor_h + 0.56, floor_h + 0.64, 3)
        _box_u(0.0, L, -0.50, 0.12, z_up0 - 0.34, z_up0 - 0.24, 3)
        _box_u(0.0, L, -0.50, 0.10, floor_h + 2.75, floor_h + 2.82, 3)
        n_m2f = max(10, int(L / 1.85))
        for k_m2 in range(1, n_m2f):
            mu2 = k_m2 * (L / n_m2f)
            _box_u(mu2 - 0.042, mu2 + 0.042, -0.48, 0.16, floor_h + 0.58, z_up0 - 0.28, 3)
        bay_p2 = (win_u1 - win_u0) / n_bays
        pier_us = [0.42, L - 0.42] + [win_u0 + bi * bay_p2 for bi in range(n_bays + 1)]
        for p_u in pier_us:
            _box_u(p_u - 0.30, p_u + 0.30, -0.44, 0.44, floor_h, z_up0, 0)
        # Cantilevered overhang soffit closing the 2F horizontal shadow recess under 3F-5F
        _box_u(0.0, L, -0.28, 0.92, z_up0 - 0.28, z_up0 + 0.04, 0)

    bay_p = (win_u1 - win_u0) / n_bays
    for bi in range(n_bays + 1):
        pu = win_u0 + bi * bay_p
        pw = 0.68 if bi in (0, n_bays) else 0.58
        _box_u(pu - pw * 0.5, pu + pw * 0.5, -0.16, 0.54, z_up0, total_h, 0)
    for ds_u in (win_u0 + 0.35, win_u1 - 0.35):
        _add_rain_downspout(bm, x1 + ux * ds_u + nx * 0.14, y1 + uy * ds_u + ny * 0.14,
                            base_z + z_up0, base_z + total_h, nx, ny, ang)
    for fl in range(upper_start, floors):
        zf = fl * floor_h
        _box_u(win_u0 - 0.2, win_u1 + 0.2, -0.16, 0.52, zf, zf + 0.92, 0)
        _box_u(win_u0 - 0.2, win_u1 + 0.2, 0.12, 0.10, zf + 0.06, zf + 0.20, 15)
        _box_u(win_u0 - 0.1, win_u1 + 0.1, 0.09, 0.07, zf + 0.74, zf + 0.92, 2)
        _box_u(win_u0 - 0.2, win_u1 + 0.2, -0.16, 0.52, zf + floor_h - 0.28, zf + floor_h, 0)
        wz0, wz1 = zf + 0.94, zf + floor_h - 0.28
        wh = wz1 - wz0
        for bi in range(n_bays):
            ua = win_u0 + bi * bay_p + 0.32
            ub = win_u0 + (bi + 1) * bay_p - 0.32
            # Deep warm terracotta vertical side reveals framing every recessed window bay!
            _box_u(ua, ua + 0.16, -0.05, 0.42, wz0, wz1, 2)
            _box_u(ub - 0.16, ub, -0.05, 0.42, wz0, wz1, 2)
            wu0, wu1 = ua + 0.16, ub - 0.16
            _box_u(wu0, wu1, -0.38, 0.04, wz0 + 0.04, wz1 - 0.04, 6)
            _box_u(wu0, wu1, -0.31, 0.03, wz0 + 0.04, wz1 - 0.04, 5)
            _box_u(wu0, wu1, -0.25, 0.11, wz0, wz0 + 0.055, 17)
            _box_u(wu0, wu1, -0.25, 0.11, wz1 - 0.055, wz1, 17)
            _box_u(wu0, wu1, -0.25, 0.10, wz0 + wh * 0.72, wz0 + wh * 0.72 + 0.05, 17)
            for mf in (0.0, 0.35, 0.65, 1.0):
                mu = wu0 + (wu1 - wu0) * mf
                _box_u(mu - 0.028, mu + 0.028, -0.25, 0.11, wz0, wz1, 17)
            _box_u(ua, ub, 0.01, 0.36, wz0 - 0.07, wz0, 9)
            for dz_r in (0.18, 0.42):
                _box_u(wu0, wu1, -0.08, 0.04, wz0 + dz_r, wz0 + dz_r + 0.036, 10)

    # ── 3F–5F Solid Cream Stone End Block with Crisp Tall Vertical Slits (3 slits grouped 2+1 on both 至真楼 & 至善楼!) ──
    sl_w = 0.58
    if n_end_slits == 3:
        ec = 0.5 * (end_u0 + end_u1)
        if variant == "zhizhen_south":
            # East end of 至真楼: paired inner slits + wider pier + single outer slit (ref_zhizhen_0039)
            sl_spans = [(ec - 2.05, ec - 1.47), (ec - 1.05, ec - 0.47), (ec + 0.95, ec + 1.53)]
        else:
            # West end of 至善楼: single outer slit + paired inner slits (ref_zhishan_0015 / 0039)
            sl_spans = [(ec - 1.75, ec - 1.17), (ec - 0.25, ec + 0.33), (ec + 0.75, ec + 1.33)]
    else:
        sl_gap = 0.42
        tot_sl = n_end_slits * sl_w + (n_end_slits - 1) * sl_gap
        ec = 0.5 * (end_u0 + end_u1)
        sl_spans = [(ec - tot_sl * 0.5 + k * (sl_w + sl_gap), ec - tot_sl * 0.5 + k * (sl_w + sl_gap) + sl_w)
                    for k in range(n_end_slits)]
    for fl in range(upper_start, floors):
        zf = fl * floor_h
        _box_u(end_u0, end_u1, -0.18, 0.48, zf, zf + 0.46, 0)
        _box_u(end_u0, end_u1, -0.18, 0.48, zf + floor_h - 0.42, zf + floor_h, 0)
        cu = end_u0
        for sa, sb in sl_spans:
            _box_u(cu, sa, -0.18, 0.48, zf + 0.46, zf + floor_h - 0.42, 0)
            _box_u(sa, sb, -0.36, 0.05, zf + 0.46, zf + floor_h - 0.42, 6)
            _box_u(sa, sb, -0.28, 0.03, zf + 0.46, zf + floor_h - 0.42, 5)
            _box_u(sa, sb, -0.22, 0.10, zf + 2.38, zf + 2.44, 3)
            cu = sb
        _box_u(cu, end_u1, -0.18, 0.48, zf + 0.46, zf + floor_h - 0.42, 0)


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
    walkable_court=False,
    plaza_wing=None,
    tower_edge=None,
    store_cutout=None,
    south_facade=None,
    solid_edges=None,
    gable_notch=None,
    stair_tower_pair=None,
    corridor_edges=None,
    custom_edges=None,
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
    # 14=roof_blue_waterproof, 15=white_marble, 16=wood_slat, 17=bronze_metal, 18=crimson_metal, 19=corridor_honor_board,
    # 20=dorm_stair_charcoal, 21=sign_corridor_lockers_orange, 22=corridor_louver_blue, 23=corridor_terrazzo
    dorm_charcoal = bpy.data.materials.get("dorm_stair_charcoal")
    if dorm_charcoal is None:
        dorm_charcoal = bpy.data.materials.new("dorm_stair_charcoal")
        dorm_charcoal.use_nodes = True
        _bsdf = dorm_charcoal.node_tree.nodes.get("Principled BSDF")
        if _bsdf:
            _bsdf.inputs["Base Color"].default_value = (0.145, 0.158, 0.176, 1.0)
            _bsdf.inputs["Roughness"].default_value = 0.66
            _bsdf.inputs["Metallic"].default_value = 0.05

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
        mats.get("bronze_metal", mullion_m),
        mats.get("crimson_metal", trim_m),
        mats.get("sign_corridor_honor_board", mats.get("white_marble", wall_m)),
        dorm_charcoal,
        mats.get("sign_corridor_lockers_orange", mats.get("locker_orange", trim_m)),
        mats.get("corridor_louver_blue", mullion_m),
        mats.get("corridor_terrazzo", mats.get("granite_grey", base_m)),
    ]
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. Core structural mass + Single-Loaded Corridor Classification (photo-exact Xiangyang No.4!)
    cx, cy = poly_center(pts)
    n = len(pts)
    is_corridor_bldg = (style == "campus_teaching" and floors >= 3)
    is_teaching_ext = (style == "campus_teaching")
    is_blue_roof = style in ("campus_teaching", "campus_dorm") and floors >= 3

    # Pre-classify each edge so ONLY courtyard-facing wings get open 1.92m corridors
    # (never double-loaded opposing corridors eating classrooms!), while outer street facades
    # stay flush dry-hung cream stone with 1F silver-grey granite podium & horizontal terracotta stripes!
    edge_flags = []
    any_corridor_edge = False
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < 1.2:
            edge_flags.append((False, False, False))
            continue
        nx, ny = dy / elen, -dx / elen
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        toward_c = (cx - mx) * nx + (cy - my) * ny
        has_corr = (is_corridor_bldg and elen >= 18.0 and (toward_c > 1.0)) or (bool(corridor_edges) and i in corridor_edges)
        # Only true protruding wing end-caps (perpendicular to both neighbors & convex at both corners)
        # get stair towers, never split collinear spine walls or recessed courtyard walls.
        p0, p3 = pts[(i - 1) % n], pts[(i + 2) % n]
        v0x, v0y = x1 - p0[0], y1 - p0[1]
        v2x, v2y = p3[0] - x2, p3[1] - y2
        l0, l2 = math.hypot(v0x, v0y), math.hypot(v2x, v2y)
        perp_ends = (
            l0 > 0.2 and l2 > 0.2
            and abs((dx * v0x + dy * v0y) / (elen * l0)) < 0.35
            and abs((dx * v2x + dy * v2y) / (elen * l2)) < 0.35
        )
        convex_cap = perp_ends and (v0x * dy - v0y * dx > 0.0) and (dx * v2y - dy * v2x > 0.0)
        is_teach_stair = is_corridor_bldg and floors >= 4 and (7.5 <= elen < 18.0) and (toward_c < -8.0) and convex_cap
        is_dorm_stair = (style == "campus_dorm" and floors >= 4 and 8.0 <= elen <= 12.2 and toward_c < -10.0 and perp_ends)
        if has_corr:
            any_corridor_edge = True
        edge_flags.append((has_corr, is_teach_stair, is_dorm_stair))

    # Fallback for simple rectangular 3F+ teaching blocks with no concave courtyard: south-facing edge only
    if is_corridor_bldg and not any_corridor_edge:
        best_si, best_score = -1, -1e9
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            elen = math.hypot(dx, dy)
            if elen >= 18.0:
                ny = -dx / elen
                score = -ny * 10.0 + elen * 0.05
                if score > best_score:
                    best_score, best_si = score, i
        if best_si >= 0:
            _, ts, ds = edge_flags[best_si]
            edge_flags[best_si] = (True, ts, ds)

    # Structural roof & ground deck from exact footprint:
    # ALWAYS cream concrete (mat 13) on top deck underside for blue-roof buildings so ZERO cyan/blue bleeds into corridor ceilings!
    bot_vs = [bm.verts.new((x, y, base_z)) for x, y in pts]
    top_vs = [bm.verts.new((x, y, base_z + total_h)) for x, y in pts]
    try:
        f_bot = bm.faces.new(list(reversed(bot_vs)))
        f_bot.material_index = 4
        f_top = bm.faces.new(top_vs)
        # 1F/2F flat-roof campus podiums & annexes get crisp light-grey concrete decks (not blue waterproof!)
        f_top.material_index = 13 if is_blue_roof else (9 if style in ("campus_teaching", "campus_dorm") else 4)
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
                if plaza_wing or style == "campus_teaching":
                    _roof_panel_seams(bm, roof_pts, rz_mem_top, poly_longest_angle(pts))
            except ValueError:
                pass

    # Optional 1F ground-floor cutout box (cx, cy, ang, half_w, half_d) for embedded 1F dorm convenience stores
    def _in_cutout(px, py, pad=0.55):
        if store_cutout is None:
            return False
        scx, scy, sang, shw, shd = store_cutout
        ca, sa = math.cos(-sang), math.sin(-sang)
        lx = (px - scx) * ca - (py - scy) * sa
        ly = (px - scx) * sa + (py - scy) * ca
        return abs(lx) <= shw + pad and abs(ly) <= shd + pad

    def _clip_outside_cutout(p1, p2, pad=0.55):
        if store_cutout is None:
            return [(0.0, 1.0)]
        scx, scy, sang, shw, shd = store_cutout
        ca, sa = math.cos(-sang), math.sin(-sang)
        x1l = (p1[0] - scx) * ca - (p1[1] - scy) * sa
        y1l = (p1[0] - scx) * sa + (p1[1] - scy) * ca
        x2l = (p2[0] - scx) * ca - (p2[1] - scy) * sa
        y2l = (p2[0] - scx) * sa + (p2[1] - scy) * ca
        dxl, dyl = x2l - x1l, y2l - y1l
        t0, t1 = 0.0, 1.0
        for p0c, dc, lim in ((x1l, dxl, shw + pad), (y1l, dyl, shd + pad)):
            if abs(dc) < 1e-8:
                if abs(p0c) > lim:
                    return [(0.0, 1.0)]
            else:
                a, b = (-lim - p0c) / dc, (lim - p0c) / dc
                if a > b:
                    a, b = b, a
                t0, t1 = max(t0, a), min(t1, b)
                if t0 >= t1:
                    return [(0.0, 1.0)]
        out = []
        if t0 > 0.01:
            out.append((0.0, t0))
        if t1 < 0.99:
            out.append((t1, 1.0))
        return out

    # Per-edge solid structural backing core:
    # -1.92m cream hallway wall on true single-loaded open-corridor edges; -0.42m dark backing on flush exterior edges!
    if is_corridor_bldg:
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            elen = math.hypot(dx, dy)
            if elen < 1.2:
                continue
            ang_e = math.atan2(dy, dx)
            nx_e, ny_e = dy / elen, -dx / elen
            mx_e, my_e = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            has_corr_e, _, _ = edge_flags[i]
            if plaza_wing and i in plaza_wing:
                # Sculpted 1:1 plaza wing emits exact per-zone recessed backing (including -1.85m loggia slots!)
                continue
            if south_facade and i == south_facade[0]:
                continue
            if gable_notch and i == gable_notch[0]:
                continue
            if stair_tower_pair and i in stair_tower_pair:
                continue
            if has_corr_e:
                # Recessed cream corridor wall at -1.92m (cleanly carvable per classroom!)
                add_box(bm, mx_e - nx_e * 1.94, my_e - ny_e * 1.94, base_z + total_h * 0.5, max(0.4, elen - 0.90), 0.06, total_h - 0.08, mat_idx=13, rot_z=ang_e)
            else:
                # Flush exterior window backing at -0.42m
                add_box(bm, mx_e - nx_e * 0.44, my_e - ny_e * 0.44, base_z + total_h * 0.5, max(0.4, elen - 0.45), 0.06, total_h - 0.08, mat_idx=6, rot_z=ang_e)
    else:
        core_pts = _inset_poly_miter(pts, 0.42, max_miter_ratio=1.55)
        if store_cutout is None:
            c_bot = [bm.verts.new((x, y, base_z + 0.05)) for x, y in core_pts]
            c_top = [bm.verts.new((x, y, base_z + total_h - 0.02)) for x, y in core_pts]
            for i in range(n):
                j = (i + 1) % n
                try:
                    f = bm.faces.new((c_bot[i], c_bot[j], c_top[j], c_top[i]))
                    f.material_index = 6
                except ValueError:
                    pass
        else:
            # Keep 2F..top core fully closed while carving 1F cleanly around the embedded convenience store!
            c_mid = [bm.verts.new((x, y, base_z + floor_h)) for x, y in core_pts]
            c_top = [bm.verts.new((x, y, base_z + total_h - 0.02)) for x, y in core_pts]
            for i in range(n):
                j = (i + 1) % n
                try:
                    bm.faces.new((c_mid[i], c_mid[j], c_top[j], c_top[i])).material_index = 6
                except ValueError:
                    pass
                p1c, p2c = core_pts[i], core_pts[j]
                for t0, t1 in _clip_outside_cutout(p1c, p2c, pad=0.45):
                    q1 = (p1c[0] + (p2c[0] - p1c[0]) * t0, p1c[1] + (p2c[1] - p1c[1]) * t0)
                    q2 = (p1c[0] + (p2c[0] - p1c[0]) * t1, p1c[1] + (p2c[1] - p1c[1]) * t1)
                    if math.hypot(q2[0] - q1[0], q2[1] - q1[1]) > 0.15:
                        try:
                            vs = [
                                bm.verts.new((q1[0], q1[1], base_z + 0.05)),
                                bm.verts.new((q2[0], q2[1], base_z + 0.05)),
                                bm.verts.new((q2[0], q2[1], base_z + floor_h)),
                                bm.verts.new((q1[0], q1[1], base_z + floor_h)),
                            ]
                            bm.faces.new(vs).material_index = 6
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

        has_open_corridor, is_stairwell_end, is_dorm_stair_end = edge_flags[i]
        if plaza_wing and i in plaza_wing:
            # Unified 1:1 multi-depth plaza wing (Zone A balcony, B/D recessed loggias, C 4x3 block, E twin slits)
            if i == plaza_wing[0]:
                # Determine exact north & south endpoints of the collinear 3-edge plaza elevation
                e_a, e_c = plaza_wing[0], plaza_wing[2]
                p_start_a, p_end_a = pts[e_a], pts[(e_a + 1) % n]
                p_start_c, p_end_c = pts[e_c], pts[(e_c + 1) % n]
                # North end has larger Y (Lide e07 start=(55.12,-10.00), Mingde e16 end=(-43.42,-27.26))
                if p_start_a[1] > p_end_a[1]:
                    p_north, p_south = p_start_a, p_end_c
                else:
                    p_north, p_south = p_end_a, p_start_c
                _build_plaza_wing_facade(bm, p_north, p_south, nx, ny, floors, floor_h, base_z, add_ac=add_ac)
            continue

        if gable_notch and i == gable_notch[0]:
            # Photo-exact gable end wall with solid cream stone main span + courtyard-side 3-story stacked open loggia notches!
            # Verified on 至真楼 A6 e6 (ref_zhizhen_0015 / 0017 / 0039): south ~4.88m solid, north ~2.95m 3F-5F recessed notches.
            notch_w = gable_notch[1]
            solid_len = max(1.0, edge_len - notch_w)
            # Full-width roof parapet + metal coping cap + under-coping drip reveal
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 0.625, edge_len + 0.10, 0.46, 1.25, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 1.305, edge_len + 0.24, 0.64, 0.11, mat_idx=3, rot_z=ang)
            add_box(bm, mx + nx * 0.08, my + ny * 0.08, base_z + total_h + 1.235, edge_len + 0.16, 0.055, 0.032, mat_idx=6, rot_z=ang)
            # Solid south portion (1F grey plinth + 2F-5F cream stone + crisp horizontal floor reveal grooves)
            sm_u = solid_len * 0.5
            smx, smy = x1 + ux * sm_u, y1 + uy * sm_u
            add_box(bm, smx - nx * 0.18, smy - ny * 0.18, base_z + floor_h * 0.5, solid_len + 0.06, 0.46, floor_h, mat_idx=9, rot_z=ang)
            add_box(bm, smx - nx * 0.18, smy - ny * 0.18, base_z + floor_h + (total_h - floor_h) * 0.5, solid_len + 0.06, 0.46, total_h - floor_h, mat_idx=0, rot_z=ang)
            for fl_g in range(2, floors):
                zg = base_z + fl_g * floor_h
                add_box(bm, smx + nx * 0.055, smy + ny * 0.055, zg, solid_len, 0.03, 0.055, mat_idx=9, rot_z=ang)
            # Courtyard-side notch zone (u in [solid_len .. edge_len]): 1F-2F solid base behind podium + 3F-5F deep open corridor notches!
            nu_mid = solid_len + notch_w * 0.5
            nmx, nmy = x1 + ux * nu_mid, y1 + uy * nu_mid
            z_up0 = (2 if floors >= 5 else 1) * floor_h
            add_box(bm, nmx - nx * 0.18, nmy - ny * 0.18, base_z + z_up0 * 0.5, notch_w + 0.04, 0.46, z_up0, mat_idx=9, rot_z=ang)
            # Deep recessed dark-shadowed corridor back wall & side return cheeks inside the 3F-5F notches (recess=1.95m!)
            recess_d = 1.95
            pier_w = 0.42
            open_w = max(0.8, notch_w - pier_w)
            ou_mid = solid_len + open_w * 0.5
            omx, omy = x1 + ux * ou_mid, y1 + uy * ou_mid
            # Outer courtyard corner framing pier (u in [edge_len - pier_w .. edge_len])
            pu_mid = edge_len - pier_w * 0.5
            pmx, pmy = x1 + ux * pu_mid, y1 + uy * pu_mid
            add_box(bm, pmx - nx * 0.22, pmy - ny * 0.22, base_z + z_up0 + (total_h - z_up0) * 0.5, pier_w + 0.04, 0.54, total_h - z_up0, mat_idx=0, rot_z=ang)
            # Inner solid return cheek on south side of notch + dark recessed corridor back wall
            add_box(bm, x1 + ux * solid_len - nx * (recess_d * 0.5), y1 + uy * solid_len - ny * (recess_d * 0.5),
                    base_z + z_up0 + (total_h - z_up0) * 0.5, 0.24, recess_d, total_h - z_up0, mat_idx=13, rot_z=ang)
            add_box(bm, omx - nx * recess_d, omy - ny * recess_d, base_z + z_up0 + (total_h - z_up0) * 0.5,
                    open_w + 0.45, 0.14, total_h - z_up0, mat_idx=6, rot_z=ang)
            # Solid top roof soffit slab capping the 5F loggia notch cleanly (prevents sky leak from below!)
            add_box(bm, omx - nx * (recess_d * 0.5), omy - ny * (recess_d * 0.5), base_z + total_h - 0.14, open_w + 0.45, recess_d + 0.10, 0.28, mat_idx=0, rot_z=ang)
            for fl in range(2 if floors >= 5 else 1, floors):
                zf = base_z + fl * floor_h
                # Corridor floor slab + low concrete curb + open brushed-steel horizontal safety railing (NO GLASS!)
                add_box(bm, omx - nx * (recess_d * 0.5), omy - ny * (recess_d * 0.5), zf + 0.16, open_w + 0.20, recess_d, 0.32, mat_idx=0, rot_z=ang)
                add_box(bm, omx - nx * 0.18, omy - ny * 0.18, zf + 0.44, open_w + 0.08, 0.18, 0.26, mat_idx=9, rot_z=ang)
                for zr_n in (zf + 0.84, zf + 1.18):
                    add_box(bm, omx - nx * 0.18, omy - ny * 0.18, zr_n, open_w, 0.04, 0.04, mat_idx=10, rot_z=ang)
                for rp_f in (0.25, 0.50, 0.75):
                    ru_p = solid_len + open_w * rp_f
                    add_box(bm, x1 + ux * ru_p - nx * 0.18, y1 + uy * ru_p - ny * 0.18, zf + 0.88, 0.04, 0.04, 0.64, mat_idx=10, rot_z=ang)
            continue

        if stair_tower_pair and i in stair_tower_pair:
            # Unified 2-edge NE/NW corner stair tower monolith (e.g. 至真楼 e11+e12 = 11.49m in ref_zhizhen_0015/0017/0039):
            # Tall light-stone shaft rising +2.65m above main roof + vertical dark recessed stair slot + north perforated lattice screen!
            if i == stair_tower_pair[0]:
                e_a, e_b = stair_tower_pair
                tx1, ty1 = pts[e_a]
                tx2, ty2 = pts[(e_b + 1) % n]
                tdx, tdy = tx2 - tx1, ty2 - ty1
                tlen = math.hypot(tdx, tdy)
                tux, tuy = tdx / tlen, tdy / tlen
                tnx, tny = tdy / tlen, -tdx / tlen
                tang = math.atan2(tuy, tux)
                tmx, tmy = 0.5 * (tx1 + tx2), 0.5 * (ty1 + ty2)
                tower_h = total_h + 2.65
                def _tbox(u0, u1, n_off, dep, z0, z1, mi):
                    w, h = u1 - u0, z1 - z0
                    if w <= 0.01 or h <= 0.01:
                        return
                    um = 0.5 * (u0 + u1)
                    add_box(bm, tx1 + tux * um + tnx * n_off, ty1 + tuy * um + tny * n_off,
                            base_z + 0.5 * (z0 + z1), w, dep, h, mat_idx=mi, rot_z=tang)
                # Tower coping + drip line at top (z = tower_h)
                _tbox(-0.10, tlen + 0.10, -0.18, 0.64, tower_h, tower_h + 0.12, 3)
                _tbox(-0.06, tlen + 0.06, 0.08, 0.06, tower_h - 0.03, tower_h, 6)
                # Left/south vertical dark recessed shadow slot (u in [1.10..2.10], above podium z=5.0..tower_h-1.4)
                slot_a, slot_b = 1.10, 2.10
                # Right/north tall perforated stone lattice screen (u in [tlen-2.95..tlen-0.85], z=1.4..tower_h-1.6)
                lat_a, lat_b = tlen - 2.95, tlen - 0.85
                # Solid flanking & central monolith stone spans
                _tbox(0.0, slot_a, -0.18, 0.52, 0.0, tower_h, 9)
                _tbox(slot_a, slot_b, -0.18, 0.52, 0.0, 4.95, 9)
                _tbox(slot_a, slot_b, -0.18, 0.52, tower_h - 1.40, tower_h, 9)
                _tbox(slot_a, slot_b, -0.46, 0.12, 4.95, tower_h - 1.40, 6)
                _tbox(slot_a, slot_b, -0.34, 0.04, 4.95, tower_h - 1.40, 5)
                for z_sl in range(5, int(tower_h - 1), 2):
                    _tbox(slot_a, slot_b, -0.28, 0.10, z_sl - 0.04, z_sl + 0.04, 3)
                _tbox(slot_b, lat_a, -0.18, 0.52, 0.0, tower_h, 9)
                _tbox(lat_a, lat_b, -0.18, 0.52, 0.0, 1.40, 9)
                _tbox(lat_a, lat_b, -0.18, 0.52, tower_h - 1.60, tower_h, 9)
                _tbox(lat_b, tlen, -0.18, 0.52, 0.0, tower_h, 9)
                # Perforated square-grid stone screen (dark recessed void + vertical & horizontal stone grid bars!)
                _tbox(lat_a, lat_b, -0.44, 0.10, 1.40, tower_h - 1.60, 6)
                for k_v in range(5):
                    uv = lat_a + k_v * ((lat_b - lat_a) / 4.0)
                    _tbox(uv - 0.08, uv + 0.08, -0.14, 0.34, 1.40, tower_h - 1.60, 9)
                n_hr = int((tower_h - 3.0) / 0.52)
                for k_h in range(n_hr + 1):
                    zh = 1.40 + k_h * ((tower_h - 3.0) / max(1, n_hr))
                    _tbox(lat_a, lat_b, -0.14, 0.32, zh - 0.065, zh + 0.065, 9)
                # Subtle horizontal ashlar joints across central stone monolith
                for fl_t in range(1, floors + 1):
                    _tbox(slot_b + 0.05, lat_a - 0.05, 0.085, 0.02, fl_t * floor_h - 0.02, fl_t * floor_h + 0.02, 6)
            continue

        if solid_edges and i in solid_edges:
            # Clean solid cream ashlar end gable (e.g. 至真楼 south-east gable return e5 in step_25_shot_5.png)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + floor_h * 0.5, edge_len + 0.08, 0.46, floor_h, mat_idx=9, rot_z=ang)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + floor_h + (total_h - floor_h) * 0.5, edge_len + 0.08, 0.46, total_h - floor_h, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 0.625, edge_len + 0.10, 0.46, 1.25, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 1.305, edge_len + 0.24, 0.64, 0.11, mat_idx=3, rot_z=ang)
            for fl_s in range(2, floors):
                add_box(bm, mx + nx * 0.055, my + ny * 0.055, base_z + fl_s * floor_h, edge_len, 0.03, 0.055, mat_idx=9, rot_z=ang)
            continue

        if south_facade and i == south_facade[0]:
            # Roof parapet + coping + 1:1 South Gate flanking facade (至真楼 A6 / 至善楼 A1)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 0.625, edge_len + 0.10, 0.46, 1.25, mat_idx=0, rot_z=ang)
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + 1.305, edge_len + 0.24, 0.64, 0.11, mat_idx=3, rot_z=ang)
            add_box(bm, mx + nx * 0.08, my + ny * 0.08, base_z + total_h + 1.235, edge_len + 0.16, 0.055, 0.032, mat_idx=6, rot_z=ang)
            _build_front_south_facade(bm, x1, y1, x2, y2, floors, floor_h, base_z, south_facade[1])
            continue

        if custom_edges and i in custom_edges:
            # Per-building photo-verified custom architectural elevation (never alters generic template!)
            ckind = custom_edges[i]
            def _cbox(u0, u1, n_off, dep, z0, z1, mi):
                w, h = u1 - u0, z1 - z0
                if w <= 0.008 or h <= 0.008:
                    return
                um = 0.5 * (u0 + u1)
                add_box(bm, x1 + ux * um + nx * n_off, y1 + uy * um + ny * n_off,
                        base_z + 0.5 * (z0 + z1), w, dep, h, mat_idx=mi, rot_z=ang)

            if ckind == "houde_sw_west":
                # 厚德楼 A3 SW corner tower WEST face (e12, step_57_shot_4.png 00:35 / 00:37):
                # Tall pale-grey dry-hung granite monolith (+2.20m parapet) with ONLY ONE slim vertical dark
                # stairwell slot near north/courtyard edge (u=1.40..2.12m) — ZERO lattice on west face!
                th = total_h + 2.20
                sl0, sl1 = 1.40, 2.12
                _cbox(-0.08, edge_len + 0.08, -0.18, 0.62, th, th + 0.12, 3)
                _cbox(-0.04, edge_len + 0.04, 0.08, 0.06, th - 0.03, th, 6)
                _cbox(0.0, sl0, -0.18, 0.50, 0.0, th, 9)
                _cbox(sl0, sl1, -0.18, 0.50, 0.0, 4.95, 9)
                _cbox(sl0, sl1, -0.18, 0.50, th - 1.25, th, 9)
                _cbox(sl0, sl1, -0.44, 0.10, 4.95, th - 1.25, 6)
                _cbox(sl0, sl1, -0.34, 0.04, 4.95, th - 1.25, 5)
                for z_m in range(6, int(th - 1), 2):
                    _cbox(sl0, sl1, -0.28, 0.10, z_m - 0.04, z_m + 0.04, 3)
                _cbox(sl1, edge_len, -0.18, 0.50, 0.0, th, 9)
                # Crisp horizontal ashlar stone courses across west monolith
                for fl_c in range(1, floors + 1):
                    _cbox(sl1 + 0.06, edge_len - 0.06, 0.078, 0.016, fl_c * floor_h - 0.016, fl_c * floor_h + 0.016, 6)
                continue

            elif ckind == "houde_sw_south":
                # 厚德楼 A3 SOUTH face (e13, step_57_shot_4.png 00:35 / 00:37):
                # West corner u=[0..10.8m] = tall SW stair tower south return (+2.20m) with 6-col deep square perforated stone lattice!
                # East span u=[10.8..L] = standard 5F classroom bays (1F grey plinth + 2F-5F cream & terracotta bands).
                tw_len = 10.8
                th = total_h + 2.20
                lat0, lat1 = 2.10, 6.30
                oz0, oz1 = 1.40, total_h + 0.90
                _cbox(-0.08, tw_len + 0.06, -0.18, 0.62, th, th + 0.12, 3)
                _cbox(0.0, lat0, -0.18, 0.50, 0.0, th, 9)
                _cbox(lat0, lat1, -0.18, 0.50, 0.0, oz0, 9)
                _cbox(lat0, lat1, -0.18, 0.50, oz1, th, 9)
                _cbox(lat1, tw_len, -0.18, 0.50, 0.0, th, 9)
                # Deep recessed dark shaft + 6-column x ~24-row square perforated stone lattice (mat 9)!
                _cbox(lat0, lat1, -0.44, 0.10, oz0, oz1, 6)
                lw = lat1 - lat0
                pitch = lw / 6.0
                rows = max(12, round((oz1 - oz0) / pitch))
                row_h = (oz1 - oz0) / rows
                hole = 0.46 * min(pitch, row_h)
                for kr in range(rows + 1):
                    zr = oz0 + kr * row_h
                    _cbox(lat0, lat1, -0.12, 0.28, zr - (row_h - hole) * 0.5, zr + (row_h - hole) * 0.5, 9)
                for kc in range(7):
                    uc = lat0 + kc * pitch
                    _cbox(uc - (pitch - hole) * 0.5, uc + (pitch - hole) * 0.5, -0.12, 0.28, oz0, oz1, 9)
                # Standard 5F south classroom elevation along east span u=[tw_len .. edge_len]
                sp_len = edge_len - tw_len
                _cbox(tw_len, edge_len + 0.08, -0.18, 0.46, total_h, total_h + 1.25, 0)
                _cbox(tw_len, edge_len + 0.14, -0.18, 0.62, total_h + 1.25, total_h + 1.36, 3)
                _cbox(tw_len, edge_len, -0.18, 0.48, 0.0, floor_h, 9)
                nb_s = max(4, int((sp_len - 1.2) / 3.8))
                st_s = (sp_len - 1.2) / nb_s
                for fl_s in range(1, floors):
                    zf = fl_s * floor_h
                    _cbox(tw_len, edge_len, -0.18, 0.46, zf, zf + 1.02, 0)
                    _cbox(tw_len, edge_len, 0.04, 0.16, zf + 0.04, zf + 0.18, 9)
                    _cbox(tw_len, edge_len, 0.03, 0.08, zf + 0.74, zf + 0.94, 2)
                    _cbox(tw_len, edge_len, -0.18, 0.46, zf + floor_h - 0.26, zf + floor_h, 0)
                for bi in range(nb_s):
                    u_c = tw_len + 0.6 + (bi + 0.5) * st_s
                    bx_s, by_s = x1 + ux * u_c, y1 + uy * u_c
                    if bi < nb_s - 1:
                        pu = tw_len + 0.6 + (bi + 1) * st_s
                        _cbox(pu - 0.28, pu + 0.28, -0.18, 0.46, floor_h, total_h, 0)
                    _add_stepped_ext_window(bm, bx_s, by_s, base_z + 0.95, floor_h - 1.38, min(1.30, st_s * 0.34), nx, ny, ux, uy, ang, is_lit=False)
                    for fl_s in range(1, floors):
                        zf = base_z + fl_s * floor_h
                        _add_stepped_ext_window(bm, bx_s, by_s, zf + 1.02, floor_h - 1.26, st_s - 0.62, nx, ny, ux, uy, ang, is_lit=((bi + fl_s) % 5 == 0))
                continue

            elif ckind in ("houde_nw_block", "houde_nw_bays"):
                # 厚德楼 A3 North Wing WEST face (e05 + e06, step_57_shot_4.png 00:35 / 00:37 left):
                # Continuous 1F pale-grey dry-hung granite plinth (z=0..4.95m, flush with 1123911309 fascia!)
                # with dense narrow vertical slit windows; e06 south 9.4m = smooth sunlit cream end-block + 3-story recessed loggia notch!
                p_top = 4.95
                _cbox(-0.04, edge_len + 0.04, -0.18, 0.48, total_h, total_h + 1.25, 0)
                _cbox(-0.08, edge_len + 0.08, -0.18, 0.64, total_h + 1.25, total_h + 1.36, 3)
                # 1F continuous pale-grey plinth with dense rhythmic narrow vertical slit windows (matches 00:35!)
                _cbox(0.0, edge_len, -0.18, 0.50, 0.0, 0.62, 9)
                _cbox(0.0, edge_len, -0.18, 0.50, 3.62, p_top, 9)
                _cbox(0.0, edge_len, 0.06, 0.16, p_top - 0.06, p_top + 0.04, 9)
                n_sl1 = max(4, int(round(edge_len / 2.25)))
                st1 = edge_len / n_sl1
                sl_w1 = 0.62
                for ks in range(n_sl1):
                    uc = (ks + 0.5) * st1
                    _cbox(ks * st1, uc - sl_w1 * 0.5, -0.18, 0.50, 0.62, 3.62, 9)
                    _cbox(uc + sl_w1 * 0.5, (ks + 1) * st1, -0.18, 0.50, 0.62, 3.62, 9)
                    _cbox(uc - sl_w1 * 0.5, uc + sl_w1 * 0.5, -0.44, 0.08, 0.62, 3.62, 6)
                    _cbox(uc - sl_w1 * 0.5, uc + sl_w1 * 0.5, -0.34, 0.04, 0.62, 3.62, 5)
                    _cbox(uc - sl_w1 * 0.5, uc + sl_w1 * 0.5, -0.26, 0.10, 2.52, 2.58, 3)
                # 2F..5F upper elevation (starting right above 1F plinth z=4.95..total_h)
                if ckind == "houde_nw_block":
                    # u=[0..2.75m]: 1 terracotta-banded window bay linking e05 (proper spandrels/piers so glass is OPEN!);
                    # u=[2.75..5.65m]: 3-story recessed open loggia notch; u=[5.65..edge_len]: clean solid sunlit cream end-block!
                    n0, n1 = 2.75, 5.65
                    # North 1 bay u=[0..n0]: side piers + floor spandrels + terracotta stripe + open stepped windows
                    _cbox(0.0, 0.36, -0.18, 0.46, p_top, total_h, 0)
                    _cbox(n0 - 0.36, n0, -0.18, 0.46, p_top, total_h, 0)
                    for fl_b in range(1, floors):
                        zf = fl_b * floor_h
                        z_lo = max(p_top, zf)
                        _cbox(0.0, n0, -0.18, 0.46, z_lo, max(z_lo + 0.05, zf + 0.96), 0)
                        _cbox(0.0, n0, 0.04, 0.09, zf + 0.72, zf + 0.92, 2)
                        _cbox(0.0, n0, -0.18, 0.46, zf + floor_h - 0.28, zf + floor_h, 0)
                        wz0 = max(p_top + 0.12, zf + 0.96)
                        wh_b = (zf + floor_h - 0.28) - wz0
                        if wh_b > 0.9:
                            _add_stepped_ext_window(bm, x1 + ux * (0.5 * n0), y1 + uy * (0.5 * n0), base_z + wz0, wh_b, n0 - 0.72, nx, ny, ux, uy, ang, is_lit=(fl_b == 2))
                    # Deeply recessed 3-story open loggia notch column u=[n0..n1] (z=p_top..total_h, NO glass!)
                    recd = 1.95
                    _cbox(n0 - 0.12, n0 + 0.12, -recd * 0.5, recd, p_top, total_h, 13)
                    _cbox(n1 - 0.12, n1 + 0.12, -recd * 0.5, recd, p_top, total_h, 13)
                    _cbox(n0, n1, -recd, 0.14, p_top, total_h, 6)
                    _cbox(n0, n1, -recd * 0.5, recd + 0.10, total_h - 0.28, total_h, 0)
                    for fl_n in range(2, floors):
                        zf = fl_n * floor_h
                        _cbox(n0, n1, -recd * 0.5, recd, zf, zf + 0.30, 0)
                        _cbox(n0 + 0.12, n1 - 0.12, -0.18, 0.18, zf + 0.30, zf + 0.56, 9)
                        for zr_l in (zf + 0.84, zf + 1.18):
                            _cbox(n0 + 0.12, n1 - 0.12, -0.18, 0.04, zr_l - 0.02, zr_l + 0.02, 10)
                    # 2F recessed dark entrance/window notch at base of loggia column
                    _cbox(n0 + 0.12, n1 - 0.12, -0.58, 0.06, p_top, 2 * floor_h, 6)
                    _cbox(n0 + 0.12, n1 - 0.12, -0.50, 0.04, p_top, 2 * floor_h, 5)
                    # Solid pale-cream ashlar end-block u=[n1..edge_len] with crisp horizontal floor grooves!
                    _cbox(n1, edge_len + 0.04, -0.18, 0.48, p_top, total_h, 0)
                    for fl_g in range(2, floors):
                        _cbox(n1 + 0.04, edge_len - 0.02, 0.065, 0.02, fl_g * floor_h - 0.02, fl_g * floor_h + 0.02, 9)
                else:
                    # houde_nw_bays (e05): 3 crisp recessed classroom bays with warm terracotta horizontal stringcourse stripes!
                    nb_w = 3
                    st_w = (edge_len - 0.8) / nb_w
                    for fl_b in range(1, floors):
                        zf = fl_b * floor_h
                        z_lo = max(p_top, zf)
                        _cbox(0.0, edge_len, -0.18, 0.46, z_lo, zf + 0.96, 0)
                        _cbox(0.0, edge_len, 0.04, 0.09, zf + 0.72, zf + 0.92, 2)
                        _cbox(0.0, edge_len, -0.18, 0.46, zf + floor_h - 0.28, zf + floor_h, 0)
                    for bi in range(nb_w + 1):
                        pu = 0.4 + bi * st_w
                        _cbox(pu - 0.28, pu + 0.28, -0.18, 0.46, p_top, total_h, 0)
                    for bi in range(nb_w):
                        uc = 0.4 + (bi + 0.5) * st_w
                        bx_w, by_w = x1 + ux * uc, y1 + uy * uc
                        for fl_b in range(1, floors):
                            zf = fl_b * floor_h
                            wz0 = max(p_top + 0.12, zf + 0.96)
                            wh_w = (zf + floor_h - 0.28) - wz0
                            if wh_w > 0.9:
                                _add_stepped_ext_window(bm, bx_w, by_w, base_z + wz0, wh_w, st_w - 0.62, nx, ny, ux, uy, ang, is_lit=((bi + fl_b) % 4 == 1))
                continue

            elif ckind == "houde_nw_tower_west":
                # 厚德楼 A3 NW Corner Stair Tower WEST face (e00, step_27_shot_1.png 00:24 left foreground!):
                # Outer NW corner (u=0..3.3m): 5-storey protruding full-height glass curtain stairwell shaft + rooftop glass box!
                # Inner span (u=3.8..8.2m): 6-column deep square perforated stone masonry lattice (mat 9)!
                th = total_h + 2.20
                gl_w = 3.10
                lat0, lat1 = 4.10, 8.30
                oz0, oz1 = 1.40, total_h + 0.85
                _cbox(-0.08, edge_len + 0.08, -0.18, 0.62, th, th + 0.12, 3)
                # Solid pale-grey monolith flanking perforated lattice (from u=gl_w-0.2 to edge_len)
                _cbox(gl_w - 0.20, lat0, -0.18, 0.50, 0.0, th, 9)
                _cbox(lat0, lat1, -0.18, 0.50, 0.0, oz0, 9)
                _cbox(lat0, lat1, -0.18, 0.50, oz1, th, 9)
                _cbox(lat1, edge_len, -0.18, 0.50, 0.0, th, 9)
                # Deep 5-col x ~21-row square perforated stone lattice (0.14m screen depth & 0.54 hole ratio so dark squares read crisp even at 60° grazing angle per 00:24!)
                _cbox(lat0, lat1, -0.34, 0.10, oz0, oz1, 6)
                lw = lat1 - lat0
                pitch = lw / 5.0
                rows = max(12, round((oz1 - oz0) / pitch))
                row_h = (oz1 - oz0) / rows
                hole = 0.54 * min(pitch, row_h)
                for kr in range(rows + 1):
                    zr = oz0 + kr * row_h
                    _cbox(lat0, lat1, -0.04, 0.14, zr - (row_h - hole) * 0.5, zr + (row_h - hole) * 0.5, 9)
                for kc in range(6):
                    uc = lat0 + kc * pitch
                    _cbox(uc - (pitch - hole) * 0.5, uc + (pitch - hole) * 0.5, -0.04, 0.14, oz0, oz1, 9)
                # Iconic 5-storey transparent corner glass stairwell shaft + rooftop glass skylight cube at NW corner (u=0..gl_w)!
                sh_top = total_h + 3.25
                _cbox(0.05, gl_w - 0.05, -1.55, 3.10, 0.25, sh_top - 0.14, 5)
                _cbox(0.35, gl_w - 0.35, -1.55, 2.35, 0.25, total_h + 0.60, 6)
                _cbox(-0.08, gl_w + 0.08, -1.55, 3.36, sh_top - 0.14, sh_top + 0.06, 3)
                for um_g in (0.04, gl_w * 0.5, gl_w - 0.04):
                    for nm_g in (-0.02, -1.55, -3.08):
                        _cbox(um_g - 0.05, um_g + 0.05, nm_g, 0.10, 0.25, sh_top, 3)
                for fl_g in range(1, floors + 1):
                    zg = fl_g * floor_h
                    _cbox(0.0, gl_w, -1.55, 3.20, zg - 0.07, zg + 0.07, 3)
                _cbox(0.0, gl_w, -1.55, 3.20, total_h + 1.65, total_h + 1.75, 3)
                continue

            elif ckind in ("houde_north_portal", "houde_north_main"):
                # 厚德楼 A3 North Wing NORTH face (e24 + e23, step_27_shot_1.png 00:24 left foreground!):
                # Continuous 1F pale-grey stone plinth (z=0..4.95m) with wide recessed dark doorway portal next to NW tower;
                # 2F-5F deeply recessed terracotta-cheeked classroom bays with crisp white AC units & stone sills!
                p_top = 4.95
                u_end = edge_len - (3.15 if ckind == "houde_north_portal" else 0.0)
                _cbox(-0.04, u_end + 0.04, -0.18, 0.48, total_h, total_h + 1.25, 0)
                _cbox(-0.08, u_end + 0.08, -0.18, 0.64, total_h + 1.25, total_h + 1.36, 3)
                # 1F continuous pale-grey plinth
                if ckind == "houde_north_portal":
                    # u=[0..4.6]: narrow vertical slits; u=[4.6..u_end]: wide shadowed dark recessed entrance portal (00:24 bottom-left!)
                    _cbox(0.0, u_end, -0.18, 0.50, 3.62, p_top, 9)
                    _cbox(0.0, 4.6, -0.18, 0.50, 0.0, 3.62, 9)
                    for su in (1.2, 3.2):
                        _cbox(su - 0.30, su + 0.30, -0.42, 0.08, 0.65, 3.15, 6)
                        _cbox(su - 0.28, su + 0.28, -0.34, 0.04, 0.65, 3.15, 5)
                    # Wide dark recessed entrance portal u=[4.6..u_end]
                    _cbox(4.6, u_end, -1.65, 0.14, 0.0, 3.62, 6)
                    _cbox(4.6, u_end, -1.45, 0.05, 0.20, 3.55, 5)
                    _cbox(4.6, u_end, -0.82, 1.70, 3.54, 3.66, 9)
                    _cbox(4.45, 4.70, -0.82, 1.70, 0.0, 3.62, 9)
                    for ku in range(4):
                        mu = 4.6 + ku * ((u_end - 4.6) / 3.0)
                        _cbox(mu - 0.04, mu + 0.04, -1.42, 0.10, 0.20, 3.55, 3)
                else:
                    _cbox(0.0, u_end, -0.18, 0.50, 0.0, 0.65, 9)
                    _cbox(0.0, u_end, -0.18, 0.50, 3.62, p_top, 9)
                    n_sl = max(6, int(round(u_end / 2.6)))
                    st_sl = u_end / n_sl
                    for ks in range(n_sl):
                        uc = (ks + 0.5) * st_sl
                        _cbox(ks * st_sl, uc - 0.32, -0.18, 0.50, 0.65, 3.62, 9)
                        _cbox(uc + 0.32, (ks + 1) * st_sl, -0.18, 0.50, 0.65, 3.62, 9)
                        _cbox(uc - 0.32, uc + 0.32, -0.44, 0.08, 0.65, 3.62, 6)
                        _cbox(uc - 0.32, uc + 0.32, -0.34, 0.04, 0.65, 3.62, 5)
                        _cbox(uc - 0.32, uc + 0.32, -0.26, 0.10, 2.52, 2.58, 3)
                # 2F-5F deeply recessed terracotta-cheeked bays matching 00:24 left foreground!
                nb_n = max(2, int(round((u_end - 0.6) / 4.2)))
                st_n = (u_end - 0.6) / nb_n
                for bi in range(nb_n + 1):
                    pu = 0.3 + bi * st_n
                    _cbox(pu - 0.30, pu + 0.30, -0.16, 0.52, p_top, total_h, 0)
                for fl_n in range(1, floors):
                    zf = fl_n * floor_h
                    z_lo = max(p_top, zf)
                    _cbox(0.0, u_end, -0.16, 0.50, z_lo, max(z_lo + 0.05, zf + 0.94), 0)
                    _cbox(0.0, u_end, 0.06, 0.08, zf + 0.74, zf + 0.92, 2)
                    _cbox(0.0, u_end, -0.16, 0.50, zf + floor_h - 0.28, zf + floor_h, 0)
                    wz0 = max(p_top + 0.12, zf + 0.94)
                    wz1 = zf + floor_h - 0.28
                    if wz1 - wz0 > 0.9:
                        for bi in range(nb_n):
                            ua = 0.3 + bi * st_n + 0.30
                            ub = 0.3 + (bi + 1) * st_n - 0.30
                            _cbox(ua, ua + 0.16, -0.06, 0.42, wz0, wz1, 2)
                            _cbox(ub - 0.16, ub, -0.06, 0.42, wz0, wz1, 2)
                            wu0, wu1 = ua + 0.16, ub - 0.16
                            _cbox(wu0, wu1, -0.40, 0.05, wz0, wz1, 6)
                            _cbox(wu0, wu1, -0.32, 0.03, wz0, wz1, 5)
                            for mf in (0.0, 0.35, 0.65, 1.0):
                                mu = wu0 + (wu1 - wu0) * mf
                                _cbox(mu - 0.03, mu + 0.03, -0.26, 0.10, wz0, wz1, 17)
                            _cbox(wu0, wu1, -0.26, 0.10, wz0 + (wz1 - wz0) * 0.72, wz0 + (wz1 - wz0) * 0.72 + 0.05, 17)
                            _cbox(ua, ub, 0.01, 0.36, wz0 - 0.07, wz0, 9)
                            # Neat white AC condenser perched on recessed sill (matches 00:24 left foreground!)
                            _cbox(ub - 0.85, ub - 0.18, -0.14, 0.26, wz0 + 0.04, wz0 + 0.56, 8)
                continue

        # Stone base plinth along bottom of edge (grey dry-hung granite for Xiangyang No.4!)
        if walkable_court and has_open_corridor:
            add_box(bm, mx - nx * 0.96, my - ny * 0.96, base_z + 0.18, edge_len, 1.96, 0.36, mat_idx=9, rot_z=ang)
        else:
            p_mat = 9 if (is_corridor_bldg or style == "campus_dorm") else 1
            for t0, t1 in _clip_outside_cutout((x1, y1), (x2, y2), pad=0.55):
                seg_l = (t1 - t0) * edge_len
                if seg_l > 0.25:
                    tm = 0.5 * (t0 + t1)
                    smx, smy = x1 + dx * tm, y1 + dy * tm
                    add_box(bm, smx - nx * 0.18, smy - ny * 0.18, base_z + plinth_h * 0.5, seg_l + 0.06, 0.46, plinth_h, mat_idx=p_mat, rot_z=ang)
        # Roof parapet wall + overhanging coping cap (`女儿墙压顶`) + crisp under-coping drip reveal (`压顶滴水线`)!
        parapet_h = 2.65 if is_stairwell_end else (2.95 if is_dorm_stair_end else 1.25)
        parapet_mat = 9 if is_stairwell_end else (20 if is_dorm_stair_end else 0)
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + parapet_h * 0.5, edge_len + 0.10, 0.46, parapet_h, mat_idx=parapet_mat, rot_z=ang)
        if is_corridor_bldg or is_dorm_stair_end or style == "campus_dorm":
            # Crisp overhanging metal coping flashing + recessed shadow drip kerf cleanly beneath coping lip
            add_box(bm, mx - nx * 0.18, my - ny * 0.18, base_z + total_h + parapet_h + 0.055, edge_len + 0.24, 0.64, 0.11, mat_idx=3, rot_z=ang)
            add_box(bm, mx + nx * 0.08, my + ny * 0.08, base_z + total_h + parapet_h - 0.015, edge_len + 0.16, 0.055, 0.032, mat_idx=6, rot_z=ang)
            add_box(bm, mx - nx * 0.14, my - ny * 0.14, base_z + total_h + parapet_h - 0.08, edge_len + 0.20, 0.54, 0.11, mat_idx=9 if not is_dorm_stair_end else 20, rot_z=ang)
            # Authentic white tubular rooftop safety guardrails around all 6F dorm parapets (step_27_shot_5.png!)
            if style == "campus_dorm" and not is_dorm_stair_end and edge_len >= 6.0:
                zr_b = base_z + total_h + parapet_h + 0.11
                add_box(bm, mx - nx * 0.18, my - ny * 0.18, zr_b + 0.88, edge_len - 0.20, 0.045, 0.045, mat_idx=15, rot_z=ang)
                add_box(bm, mx - nx * 0.18, my - ny * 0.18, zr_b + 0.46, edge_len - 0.20, 0.035, 0.035, mat_idx=15, rot_z=ang)
                n_rp = max(2, int(round(edge_len / 2.4)))
                for rpi in range(n_rp + 1):
                    d_rp = 0.15 + (edge_len - 0.30) * rpi / n_rp
                    add_box(bm, x1 + ux * d_rp - nx * 0.18, y1 + uy * d_rp - ny * 0.18, zr_b + 0.45, 0.042, 0.042, 0.90, mat_idx=15, rot_z=ang)
        else:
            add_box(bm, mx - nx * 0.14, my - ny * 0.14, base_z + total_h + parapet_h + 0.12, edge_len + 0.28, 0.68, 0.20, mat_idx=4, rot_z=ang)
            add_box(bm, mx + nx * 0.08, my + ny * 0.08, base_z + total_h + parapet_h - 0.01, edge_len + 0.20, 0.06, 0.035, mat_idx=3, rot_z=ang)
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
                        add_box(bm, hx, hy, base_z + total_h + roof_z_off + 0.74, 0.82, 0.82, 0.04, mat_idx=3, rot_z=ang)
                        add_box(bm, hx + nx * 0.54, hy + ny * 0.54, base_z + total_h + roof_z_off + 0.36, 0.68, 0.04, 0.44, mat_idx=3, rot_z=ang)

        # Corner solid masonry stone piers (matching stair tower cladding when applicable; lifted above 1F inside store cutouts)
        corner_m = 9 if is_stairwell_end else (20 if is_dorm_stair_end else 0)
        for cpx, cpy in (
            (x1 - nx * 0.35 + ux * 0.55, y1 - ny * 0.35 + uy * 0.55),
            (x2 - nx * 0.35 - ux * 0.55, y2 - ny * 0.35 - uy * 0.55),
        ):
            if _in_cutout(cpx, cpy, pad=0.65) and floors >= 2:
                add_box(bm, cpx, cpy, base_z + floor_h + (total_h - floor_h) * 0.5, 1.15, 0.85, total_h - floor_h, mat_idx=corner_m, rot_z=ang)
            else:
                add_box(bm, cpx, cpy, base_z + total_h * 0.5, 1.15, 0.85, total_h, mat_idx=corner_m, rot_z=ang)

        if has_open_corridor:
            # REAL 1:1 XIANGYANG NO.4 OPEN CORRIDORS: speckled terrazzo floor with twin dark-grey border strips,
            # continuous 2-tier warm orange book lockers under polished stone counters on BOTH sides (outer parapet &
            # beneath classroom windows), brushed stainless-steel 2-rail balustrade, vertical slate-blue sun-louvers,
            # and overhead galvanized utility cable tray!
            nbays = max(2, int((edge_len - 2.4) / 4.2))
            step = (edge_len - 2.4) / nbays
            rail_s = 1.15
            rail_e = edge_len - 1.15
            rail_len = max(0.8, rail_e - rail_s)
            n_posts = max(2, int(rail_len / 1.45)) + 1
            post_step = rail_len / (n_posts - 1)
            r_in = 0.27  # Brushed stainless-steel 2-rail balustrade centered along stone locker ledge
            rx1, ry1 = x1 + ux * rail_s - nx * r_in, y1 + uy * rail_s - ny * r_in
            rx2, ry2 = x1 + ux * rail_e - nx * r_in, y1 + uy * rail_e - ny * r_in

            for fl in range(floors):
                z_fl = base_z + fl * floor_h
                z_sof_cur = base_z + (fl + 1) * floor_h - (0.06 if fl == floors - 1 else 0.0)
                if fl > 0:
                    # Speckled terrazzo corridor floor slab extending +0.48m into classroom wall (SEALS ceiling sky seam 100%!)
                    add_box(bm, mx - nx * 1.18, my - ny * 1.18, z_fl + 0.18, edge_len - 0.25, 2.46, 0.36, mat_idx=23, rot_z=ang)
                    # Crisp protruding stone cornice ledge at each floor
                    add_box(bm, mx + nx * 0.06, my + ny * 0.06, z_fl + 0.24, edge_len + 0.14, 0.22, 0.16, mat_idx=9, rot_z=ang)
                # Twin dark charcoal terrazzo floor border strips framing the walking aisle on EVERY floor!
                for strip_in in (0.41, 1.54):
                    add_box(bm, mx - nx * strip_in, my - ny * strip_in, z_fl + 0.362, edge_len - 0.60, 0.12, 0.005, mat_idx=20, rot_z=ang)
                if fl > 0:
                    # Outer concrete parapet wall (inward 0.03..0.12m, z = z_fl+0.36 .. z_fl+1.24)
                    add_box(bm, mx - nx * 0.075, my - ny * 0.075, z_fl + 0.80, rail_len + 0.10, 0.10, 0.88, mat_idx=0, rot_z=ang)
                    # Continuous outer 2-tier orange book-storage locker bank facing INTO corridor (inward 0.12..0.33m)
                    add_box(bm, mx - nx * 0.22, my - ny * 0.22, z_fl + 0.38, rail_len, 0.20, 0.04, mat_idx=3, rot_z=ang)
                    add_box(bm, mx - nx * 0.225, my - ny * 0.225, z_fl + 0.82, rail_len, 0.21, 0.84, mat_idx=12, rot_z=ang)
                    # UV-mapped crisp orange locker doors (0.78m = 2 cols x 2 stacked rows) facing inward (-nx, -ny)
                    _add_uv_wall_quad(bm, uv_layer, mx - nx * 0.334, my - ny * 0.334, z_fl + 0.82,
                                      rail_len, 0.84, -ux, -uy, -nx, -ny, mat_idx=21, u_repeat=max(1.0, round(rail_len / 0.78)))
                    # Polished light-grey stone counter ledge capping parapet & outer lockers (inward 0.01..0.37m)
                    add_box(bm, mx - nx * 0.19, my - ny * 0.19, z_fl + 1.27, rail_len + 0.14, 0.36, 0.06, mat_idx=9, rot_z=ang)
                    # Brushed stainless-steel 2-rail safety guardrail above stone counter (z_fl+1.30 .. z_fl+1.64)
                    add_cyl_along(bm, (rx1, ry1, z_fl + 1.62), (rx2, ry2, z_fl + 1.62), 0.019, segs=10, mat_idx=10, smooth=True)
                    add_cyl_along(bm, (rx1, ry1, z_fl + 1.46), (rx2, ry2, z_fl + 1.46), 0.012, segs=8, mat_idx=10, smooth=True)
                    for pk in range(n_posts):
                        p_dist = rail_s + pk * post_step
                        rpx = x1 + ux * p_dist - nx * r_in
                        rpy = y1 + uy * p_dist - ny * r_in
                        add_cyl_along(bm, (rpx, rpy, z_fl + 1.30), (rpx, rpy, z_fl + 1.62), 0.014, segs=8, mat_idx=10, smooth=True)
                        add_box(bm, rpx, rpy, z_fl + 1.308, 0.065, 0.065, 0.016, mat_idx=10, rot_z=ang)
                # Overhead galvanized steel utility cable tray along upper classroom corridor wall (inward 1.66m)
                add_box(bm, mx - nx * 1.66, my - ny * 1.66, z_sof_cur - 0.24, edge_len - 1.2, 0.22, 0.065, mat_idx=10, rot_z=ang)

            # Top-floor solid cream concrete corridor ceiling soffit slab (+0.48m overlap seals classroom wall 100%!)
            add_box(bm, mx - nx * 1.18, my - ny * 1.18, base_z + total_h - 0.03, edge_len - 0.25, 2.46, 0.08, mat_idx=13, rot_z=ang)
            add_box(bm, mx + nx * 0.06, my + ny * 0.06, base_z + total_h + 0.04, edge_len + 0.14, 0.22, 0.16, mat_idx=9, rot_z=ang)

            for b in range(nbays):
                bay_d0 = 1.2 + b * step
                dist_c = bay_d0 + 0.5 * step
                bx, by = x1 + ux * dist_c, y1 + uy * dist_c
                bay_clear = step - 0.56

                # Bold terracotta-red & warm-stone vertical framing pilasters (smooth white plaster wrap on corridor interior!)
                if b < nbays - 1:
                    p_dist_b = 1.2 + (b + 1) * step
                    px = x1 + ux * p_dist_b
                    py = y1 + uy * p_dist_b
                    p_mat = 2 if not plaza_wing and b % 2 == 0 else 0
                    add_box(bm, px - nx * 0.14, py - ny * 0.14, base_z + total_h * 0.5, 0.48, 0.34, total_h, mat_idx=p_mat, rot_z=ang)
                    add_box(bm, px - nx * 0.36, py - ny * 0.36, base_z + total_h * 0.5, 0.46, 0.24, total_h, mat_idx=13, rot_z=ang)
                    # Exterior aluminum rain downspout mounted cleanly on outward pilaster face (every 2nd pilaster)
                    if nbays >= 4 and (b % 2 == 1) and floors >= 2:
                        _add_rain_downspout(bm, px + nx * 0.125, py + ny * 0.125, base_z, base_z + total_h, nx, ny, ang)
                    # Corridor ceiling cross-beams & cable-tray hanger brackets aligned with pilasters on EVERY floor!
                    for fl_b in range(1, floors + 1):
                        z_sof = base_z + fl_b * floor_h - (0.06 if fl_b == floors else 0.0)
                        add_box(bm, px - nx * 1.15, py - ny * 1.15, z_sof - 0.12, 0.34, 1.94, 0.24, mat_idx=13, rot_z=ang)
                        add_box(bm, px - nx * 1.76, py - ny * 1.76, z_sof - 0.28, 0.04, 0.30, 0.035, mat_idx=10, rot_z=ang)

                # Vertical matte slate-blue sun-shading louver fins full-height cleanly into ceiling soffit (media_1798463142708!)
                if bay_clear >= 2.2:
                    for fl_lv in range(1, floors):
                        z_lv0 = base_z + fl_lv * floor_h + 1.28
                        z_lv1 = base_z + (fl_lv + 1) * floor_h + 0.02
                        lv_h = max(0.8, z_lv1 - z_lv0)
                        lv_zc = 0.5 * (z_lv0 + z_lv1)
                        # Airy sunlit spacing (0.28m pitch) so courtyard & diagonal sunbeams stream through cleanly!
                        is_zhishan = ("至善楼" in name)
                        fin_step = 0.34 if is_zhishan else 0.28
                        fin_th = 0.048 if is_zhishan else 0.042
                        u_start = -bay_clear * 0.44
                        u_end = bay_clear * 0.44
                        f_u = u_start
                        while f_u <= u_end:
                            # Crisp open view window between main louver screen and 3-fin accent cluster
                            in_gap = (bay_clear * 0.04 < f_u < bay_clear * 0.28)
                            if not in_gap:
                                fx = bx + ux * f_u - nx * 0.06
                                fy = by + uy * f_u - ny * 0.06
                                add_box(bm, fx, fy, lv_zc, fin_th, 0.13, lv_h, mat_idx=22, rot_z=ang)
                            f_u += fin_step

                # Inner classroom wall assembly (strictly proud on corridor-facing side of -1.92m cream wall!)
                has_door = (b % 2 == 0 and bay_clear >= 2.8)
                is_life_bay = (not has_door) and (b % 3 == 1) and (bay_clear >= 2.8)
                has_dispenser = (not is_life_bay) and (nbays >= 4) and (b == nbays - 1) and (bay_clear >= (3.35 if has_door else 2.95))
                door_w = 1.08
                if has_door:
                    # Door alcove on +u bay end; 2-pane hallway window fills remaining width
                    door_du = bay_clear * 0.5 - door_w * 0.5 - 0.08
                    if has_dispenser:
                        # Reserve 0.86m solid wall pocket at -u end for 1F/2F water dispenser station
                        win_space = bay_clear - door_w - 0.36 - 0.86
                        win_du = -bay_clear * 0.5 + 0.98 + win_space * 0.5
                    else:
                        win_space = bay_clear - door_w - 0.36
                        win_du = -bay_clear * 0.5 + win_space * 0.5 + 0.12
                elif is_life_bay:
                    # Reserve 0.96m solid wall pier on +u bay end for Fire Hydrant Cabinet / Honor Showcase Board
                    door_du = 0.0
                    win_space = bay_clear - 1.20
                    win_du = -0.48
                elif has_dispenser:
                    # Reserve 0.86m solid wall pocket at +u corridor end for 1F/2F drinking-water dispenser
                    door_du = 0.0
                    win_space = bay_clear - 1.10
                    win_du = -0.43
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
                        # Deep polished grey stone window counter + built-in 2-tier orange student book lockers underneath!
                        add_box(bm, wx_c - nx * 1.755, wy_c - ny * 1.755, win_z0 - 0.035, win_space + 0.14, 0.33, 0.07, mat_idx=9, rot_z=ang)
                        lk_w = max(0.6, win_space - 0.04)
                        lk_h = max(0.55, (win_z0 - 0.07) - (z0 + 0.04))
                        lk_zc = z0 + 0.04 + lk_h * 0.5
                        # Dark recessed toe-kick + locker cabinet body + UV-mapped orange doors facing corridor (+nx, +ny)
                        add_box(bm, wx_c - nx * 1.78, wy_c - ny * 1.78, z0 + 0.02, lk_w, 0.26, 0.04, mat_idx=3, rot_z=ang)
                        add_box(bm, wx_c - nx * 1.775, wy_c - ny * 1.775, lk_zc, lk_w, 0.27, lk_h, mat_idx=12, rot_z=ang)
                        _add_uv_wall_quad(bm, uv_layer, wx_c - nx * 1.636, wy_c - ny * 1.636, lk_zc,
                                          lk_w, lk_h, ux, uy, nx, ny, mat_idx=21, u_repeat=max(1.0, round(lk_w / 0.78)))
                        # Plastered concrete end cheeks framing the classroom locker bank cleanly
                        for s_ck in (-1.0, 1.0):
                            add_box(bm, wx_c + ux * (s_ck * (lk_w * 0.5 + 0.035)) - nx * 1.77,
                                    wy_c + uy * (s_ck * (lk_w * 0.5 + 0.035)) - ny * 1.77,
                                    z0 + (win_z0 - z0) * 0.5, 0.07, 0.30, win_z0 - z0, mat_idx=9, rot_z=ang)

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

                    # --- Recessed red-steel Fire Hydrant Cabinet (消火栓箱) OR Glass-Fronted Honor Showcase Board ---
                    if is_life_bay:
                        lf_du = bay_clear * 0.5 - 0.50
                        lx_c = bx + ux * lf_du
                        ly_c = by + uy * lf_du
                        if (b + i) % 2 == 1:
                            # Recessed crimson-steel Fire Hydrant Cabinet (0.65m x 0.85m x 0.14m, proud of -1.92m!)
                            hz_c = z0 + 1.32
                            add_box(bm, lx_c - nx * 1.85, ly_c - ny * 1.85, hz_c, 0.65, 0.14, 0.85, mat_idx=18, rot_z=ang)
                            # Recessed dark viewing pane + chrome handle + slim crimson center divider frame
                            add_box(bm, lx_c - nx * 1.775, ly_c - ny * 1.775, hz_c + 0.08, 0.49, 0.02, 0.50, mat_idx=6, rot_z=ang)
                            add_box(bm, lx_c - nx * 1.762, ly_c - ny * 1.762, hz_c + 0.08, 0.49, 0.014, 0.50, mat_idx=5, rot_z=ang)
                            add_box(bm, lx_c - nx * 1.756, ly_c - ny * 1.756, hz_c - 0.27, 0.46, 0.018, 0.09, mat_idx=15, rot_z=ang)
                            add_cyl_along(bm, (lx_c + ux * 0.24 - nx * 1.755, ly_c + uy * 0.24 - ny * 1.755, hz_c - 0.08),
                                          (lx_c + ux * 0.24 - nx * 1.755, ly_c + uy * 0.24 - ny * 1.755, hz_c + 0.08), 0.011, segs=6, mat_idx=10, smooth=True)
                        else:
                            # Glass-fronted corridor honor showcase board (0.80m x 1.12m x 0.08m, UV-mapped honor board!)
                            bz_c = z0 + 1.48
                            add_box(bm, lx_c - nx * 1.88, ly_c - ny * 1.88, bz_c, 0.84, 0.08, 1.16, mat_idx=17, rot_z=ang)
                            _add_uv_wall_quad(bm, uv_layer, lx_c - nx * 1.832, ly_c - ny * 1.832, bz_c, 0.74, 1.04, ux, uy, nx, ny, mat_idx=19)
                            add_box(bm, lx_c - nx * 1.820, ly_c - ny * 1.820, bz_c, 0.76, 0.014, 1.06, mat_idx=5, rot_z=ang)

                    # --- Compact Brushed-Steel Hallway Drinking-Water Dispenser (直饮水机) on 1F & 2F corridor ends ---
                    if has_dispenser and fl in (0, 1):
                        wd_du = (-bay_clear * 0.5 + 0.46) if has_door else (bay_clear * 0.5 - 0.46)
                        wx_d = bx + ux * wd_du
                        wy_d = by + uy * wd_du
                        # Recessed dark toe-kick + stainless cabinet body (0.68m x 0.42m x 1.28m)
                        add_box(bm, wx_d - nx * 1.73, wy_d - ny * 1.73, z0 + 0.05, 0.64, 0.36, 0.10, mat_idx=3, rot_z=ang)
                        add_box(bm, wx_d - nx * 1.71, wy_d - ny * 1.71, z0 + 0.44, 0.68, 0.42, 0.68, mat_idx=10, rot_z=ang)
                        add_box(bm, wx_d - nx * 1.76, wy_d - ny * 1.76, z0 + 1.14, 0.68, 0.32, 0.28, mat_idx=10, rot_z=ang)
                        # Recessed dark drip basin & backsplash + 2 chrome faucets + temperature status panel
                        add_box(bm, wx_d - nx * 1.62, wy_d - ny * 1.62, z0 + 0.89, 0.58, 0.14, 0.24, mat_idx=3, rot_z=ang)
                        add_box(bm, wx_d - nx * 1.56, wy_d - ny * 1.56, z0 + 0.78, 0.60, 0.22, 0.03, mat_idx=3, rot_z=ang)
                        add_box(bm, wx_d - nx * 1.59, wy_d - ny * 1.59, z0 + 1.16, 0.22, 0.02, 0.10, mat_idx=6, rot_z=ang)
                        for f_off in (-0.16, 0.16):
                            fx_s = wx_d + ux * f_off - nx * 1.60
                            fy_s = wy_d + uy * f_off - ny * 1.60
                            add_cyl_along(bm, (fx_s, fy_s, z0 + 0.94), (fx_s, fy_s, z0 + 1.03), 0.012, segs=6, mat_idx=10, smooth=True)
                            add_cyl_along(bm, (fx_s, fy_s, z0 + 1.03), (fx_s + nx * 0.07, fy_s + ny * 0.07, z0 + 0.98), 0.010, segs=6, mat_idx=10, smooth=True)

                    # Recessed circular ceiling downlight bezel (small dark bezel + subtle warm disc, NO glowing blobs!)
                    dlx = bx - nx * 0.96
                    dly = by - ny * 0.96
                    add_cyl_along(bm, (dlx, dly, z_sof_fl - 0.020), (dlx, dly, z_sof_fl + 0.004), 0.11, segs=12, mat_idx=3, smooth=True)
                    add_cyl_along(bm, (dlx, dly, z_sof_fl - 0.026), (dlx, dly, z_sof_fl - 0.019), 0.068, segs=12, mat_idx=11, smooth=True)

                    # Neatly bracket-mounted AC condenser unit high in open-corridor service niche on alternating bays
                    if add_ac and fl >= 1 and b % 3 == 1 and rng.random() < 0.55:
                        ax = bx + ux * (bay_clear * 0.34) - nx * 1.56
                        ay = by + uy * (bay_clear * 0.34) - ny * 1.56
                        _add_ac_unit_with_brackets(bm, ax, ay, z_sof_fl - 0.56, nx, ny, ux, uy, ang, wall_dir=-1.0)

        elif plaza_wing and i == plaza_wing[2]:
            # A2 and A5: paired slim vertical lights in the solid end (00:17, 00:23).
            # Preserve the first-storey base and align the recesses to existing floors.
            def wall(u, z, width, height, depth=0.44, inset=0.19, material=0):
                add_box(bm, mx + ux*u - nx*inset, my + uy*u - ny*inset, base_z+z,
                        width, depth, height, mat_idx=material, rot_z=ang)

            wall(0, floor_h/2, edge_len, floor_h, material=9)
            slot, gap = 0.66, 0.38
            cheek = (edge_len - 2*slot - gap)/2
            for fl in range(1, floors):
                bottom = fl*floor_h
                z = bottom + floor_h/2
                wall(0, bottom+0.24, edge_len, 0.48)
                wall(0, bottom+floor_h-0.24, edge_len, 0.48)
                wall(0, z, gap, floor_h-0.96)
                for side in (-1, 1):
                    wall(side*(edge_len-cheek)/2, z, cheek, floor_h-0.96)
                    u = side*(slot+gap)/2
                    wall(u, z, slot, floor_h-0.96, 0.04, 0.34, 6)
                    wall(u, z, slot, floor_h-0.96, 0.03, 0.27, 5)
                    wall(u, z+0.52, slot, 0.05, 0.09, 0.22, 3)

        elif is_stairwell_end or is_dorm_stair_end:
            # ICONIC PHOTO-EXACT CORNER STAIR TOWER:
            # Automatically orients outer vs courtyard side via vertex distance to building centroid (outer_sign):
            # - Teaching towers (00:20 / 00:23): perforated masonry lattice on OUTER side (+outer_sign), vertical dark slot on COURTYARD side (-outer_sign)!
            # - Dorm towers (00:30 / 00:34): full-height glass corner shaft on OUTER corner (+outer_sign), deep square perforated cool-grey stone lattice on INNER/COURTYARD side (-outer_sign)!
            tower_mat = 20 if is_dorm_stair_end else 9
            tower_h = total_h + (1.65 if is_dorm_stair_end else 1.35)
            d1_c = math.hypot(x1 - cx, y1 - cy)
            d2_c = math.hypot(x2 - cx, y2 - cy)
            outer_sign = 1.0 if d2_c >= d1_c else -1.0
            gw = min(4.1 if is_dorm_stair_end else 3.8, edge_len * (0.44 if is_dorm_stair_end else 0.42))
            slot_w = 0.46 if is_dorm_stair_end else 0.52
            open_z0 = base_z + (1.20 if is_dorm_stair_end else plinth_h)
            open_z1 = base_z + total_h - 0.55
            open_h = max(1.6, open_z1 - open_z0)
            open_zc = (open_z0 + open_z1) * 0.5

            if is_dorm_stair_end:
                # Perforated stone lattice cleanly on INNER/COURTYARD half; slim dark slot on OUTER half beside glass corner!
                lat_du = -outer_sign * min(edge_len * 0.20, max(0.0, edge_len * 0.5 - gw * 0.5 - 0.72))
                slot_du = outer_sign * min(edge_len * 0.19, edge_len * 0.5 - 2.65)
            else:
                # Teaching towers (Mingde 00:20 & Lide 00:23): perforated lattice on OUTER side, slim dark slot on COURTYARD side!
                lat_du = outer_sign * min(edge_len * 0.22, max(0.0, edge_len * 0.5 - gw * 0.5 - 0.85))
                slot_du = -outer_sign * min(edge_len * 0.30, edge_len * 0.5 - 1.15)
            u_left = -edge_len * 0.5
            u_right = edge_len * 0.5
            s_l, s_r = slot_du - slot_w * 0.5, slot_du + slot_w * 0.5
            l_l, l_r = lat_du - gw * 0.5, lat_du + gw * 0.5
            # Sort the two cutouts left-to-right so solid wall spans work for BOTH outer_sign=+1 and outer_sign=-1!
            if (s_r < l_l - 0.25) or (l_r < s_l - 0.25):
                cuts = sorted(((s_l, s_r), (l_l, l_r)), key=lambda ab: ab[0])
                solid_spans = ((u_left, cuts[0][0]), (cuts[0][1], cuts[1][0]), (cuts[1][1], u_right))
            else:
                lat_du = 0.0
                l_l, l_r = -gw * 0.5, gw * 0.5
                solid_spans = ((u_left, l_l), (l_r, u_right))
                s_l = s_r = None

            for sp0, sp1 in solid_spans:
                sw_p = sp1 - sp0
                if sw_p > 0.12:
                    sc_u = 0.5 * (sp0 + sp1)
                    add_box(bm, mx + ux * sc_u - nx * 0.22, my + uy * sc_u - ny * 0.22, base_z + tower_h * 0.5, sw_p + 0.02, 0.44, tower_h, mat_idx=tower_mat, rot_z=ang)
            add_box(bm, mx + ux * lat_du - nx * 0.22, my + uy * lat_du - ny * 0.22, base_z + (open_z0 - base_z) * 0.5, gw + 0.10, 0.44, max(0.4, open_z0 - base_z), mat_idx=tower_mat, rot_z=ang)
            top_hdr_h = max(0.6, (base_z + tower_h) - open_z1)
            add_box(bm, mx + ux * lat_du - nx * 0.22, my + uy * lat_du - ny * 0.22, open_z1 + top_hdr_h * 0.5, gw + 0.10, 0.44, top_hdr_h, mat_idx=tower_mat, rot_z=ang)

            if s_l is not None:
                sx_c = mx + ux * slot_du
                sy_c = my + uy * slot_du
                slot_z0 = base_z + 0.95
                slot_z1 = base_z + tower_h - 0.65
                slot_h = max(2.0, slot_z1 - slot_z0)
                slot_zc = 0.5 * (slot_z0 + slot_z1)
                add_box(bm, sx_c - nx * 0.22, sy_c - ny * 0.22, base_z + 0.475, slot_w + 0.06, 0.44, 0.95, mat_idx=tower_mat, rot_z=ang)
                add_box(bm, sx_c - nx * 0.22, sy_c - ny * 0.22, slot_z1 + 0.325, slot_w + 0.06, 0.44, 0.65, mat_idx=tower_mat, rot_z=ang)
                add_box(bm, sx_c - nx * 0.36, sy_c - ny * 0.36, slot_zc, slot_w, 0.06, slot_h, mat_idx=6, rot_z=ang)
                add_box(bm, sx_c - nx * 0.26, sy_c - ny * 0.26, slot_zc, slot_w - 0.04, 0.04, slot_h, mat_idx=5, rot_z=ang)
                for sj in (-slot_w * 0.5, slot_w * 0.5):
                    add_box(bm, sx_c + ux * sj - nx * 0.18, sy_c + uy * sj - ny * 0.18, slot_zc, 0.06, 0.22, slot_h, mat_idx=3, rot_z=ang)

            if floors >= 2 and edge_len >= 8.5:
                _add_rain_downspout(bm, x1 + ux * 0.85 + nx * 0.125, y1 + uy * 0.85 + ny * 0.125, base_z, base_z + total_h, nx, ny, ang)
            if is_dorm_stair_end and edge_len >= 7.5:
                # 1:1 to step_57_shot_3.png (00:30) & step_27_shot_5.png (00:34):
                # Full-height transparent glass corner stairwell shaft strictly at the OUTER corner (+outer_sign),
                # tucked behind the front face edge so it NEVER collides with the front perforated masonry lattice!
                gl_z0 = base_z + total_h + 0.25
                gl_h = 2.45
                gl_w = min(2.35, edge_len * 0.24)
                c_off = outer_sign * (edge_len * 0.5 - gl_w * 0.5 - 0.06)
                gl_cx = mx + ux * c_off - nx * 1.95
                gl_cy = my + uy * c_off - ny * 1.95
                shaft_h = total_h + gl_h + 0.15
                add_box(bm, gl_cx, gl_cy, base_z + 0.30 + shaft_h * 0.5, gl_w, 3.15, shaft_h, mat_idx=5, rot_z=ang)
                add_box(bm, gl_cx, gl_cy, gl_z0 + gl_h + 0.08, gl_w + 0.24, 3.38, 0.16, mat_idx=3, rot_z=ang)
                for ox_g in (-gl_w * 0.5, 0.0, gl_w * 0.5):
                    for oy_g in (-1.56, 1.56):
                        add_box(bm, gl_cx + ux * ox_g - nx * oy_g, gl_cy + uy * ox_g - ny * oy_g, base_z + 0.30 + shaft_h * 0.5, 0.10, 0.10, shaft_h, mat_idx=3, rot_z=ang)
                for fl_s in range(1, floors + 1):
                    add_box(bm, gl_cx, gl_cy, base_z + fl_s * floor_h, gl_w + 0.08, 3.24, 0.12, mat_idx=3, rot_z=ang)

            lx_m = mx + ux * lat_du
            ly_m = my + uy * lat_du
            frm_t = 0.18
            add_box(bm, lx_m - nx * 0.18, ly_m - ny * 0.18, open_z0 + frm_t * 0.5, gw + frm_t * 2.0 + 0.04, 0.46, frm_t, mat_idx=tower_mat, rot_z=ang)
            add_box(bm, lx_m - nx * 0.18, ly_m - ny * 0.18, open_z1 - frm_t * 0.5, gw + frm_t * 2.0 + 0.04, 0.46, frm_t, mat_idx=tower_mat, rot_z=ang)
            for s_side in (-1.0, 1.0):
                jx = lx_m + ux * (s_side * (gw * 0.5 + frm_t * 0.5))
                jy = ly_m + uy * (s_side * (gw * 0.5 + frm_t * 0.5))
                add_box(bm, jx - nx * 0.18, jy - ny * 0.18, open_zc, frm_t, 0.46, open_h, mat_idx=tower_mat, rot_z=ang)
            add_box(bm, lx_m - nx * 0.38, ly_m - ny * 0.38, open_zc, gw, 0.06, open_h, mat_idx=6, rot_z=ang)
            add_box(bm, lx_m - nx * 0.29, ly_m - ny * 0.29, open_zc, gw, 0.04, open_h, mat_idx=5, rot_z=ang)
            for fl in range(1, floors):
                fz = base_z + fl * floor_h
                if open_z0 + 0.35 < fz < open_z1 - 0.35:
                    add_box(bm, lx_m - nx * 0.34, ly_m - ny * 0.34, fz, gw - 0.08, 0.10, 0.30, mat_idx=3, rot_z=ang)
            # Deep square masonry perforations (6 cols x crisp rows in cool-grey stone mat 9 for BOTH plaza & dorm towers!)
            lat_bar_mat = 9
            if plaza_wing or is_dorm_stair_end:
                pitch = gw / 6.0
                rows = max(12, round(open_h / pitch))
                row_h = open_h / rows
                hole = 0.46 * min(pitch, row_h)
                for k in range(rows + 1):
                    add_box(bm, lx_m - nx * 0.10, ly_m - ny * 0.10, open_z0 + k * row_h,
                            gw, 0.26, row_h - hole, mat_idx=lat_bar_mat, rot_z=ang)
                for k in range(7):
                    u = (k - 3) * pitch
                    add_box(bm, lx_m + ux * u - nx * 0.11, ly_m + uy * u - ny * 0.11,
                            open_zc, pitch - hole, 0.26, open_h, mat_idx=lat_bar_mat, rot_z=ang)
                continue
            n_bars = max(6, int(open_h / 0.78))
            for k in range(1, n_bars):
                gz = open_z0 + k * (open_h / n_bars)
                add_box(bm, lx_m - nx * 0.11, ly_m - ny * 0.11, gz, gw + 0.04, 0.22, 0.11, mat_idx=lat_bar_mat, rot_z=ang)
            for k in range(5):
                gx = lx_m + ux * ((k - 2) * (gw * 0.21))
                gy = ly_m + uy * ((k - 2) * (gw * 0.21))
                add_box(bm, gx - nx * 0.11, gy - ny * 0.11, open_zc, 0.11, 0.22, open_h - 0.04, mat_idx=lat_bar_mat, rot_z=ang)

        else:
            # Standard recessed bay-by-bay facade:
            # - Teaching outer street/plaza facades: continuous 1F cool silver-grey dry-hung granite podium (0..floor_h)
            #   + crisp upper cream stone with double-stepped windows & thin horizontal terracotta-red spandrel stripes!
            # - Dormitory long facades: crisp horizontal white balcony spandrels + open-bar railings on 2F..6F!
            for fl in range(floors):
                z_fl = base_z + fl * floor_h
                sp_h = 1.05 if fl > 0 else 0.75
                if fl > 0:
                    sp_mat = 15 if style == "campus_dorm" else 0
                    add_box(bm, mx - nx * 0.18, my - ny * 0.18, z_fl + sp_h * 0.45, edge_len + 0.05, 0.44, sp_h, mat_idx=sp_mat, rot_z=ang)
                    ledge_mat = 2 if style == "shuiyunshu" else (9 if is_teaching_ext else (15 if style == "campus_dorm" else 1))
                    add_box(bm, mx + nx * 0.04, my + ny * 0.04, z_fl + 0.08, edge_len + 0.12, 0.18, 0.14, mat_idx=ledge_mat, rot_z=ang)
                    # Signature thin horizontal terracotta-orange spandrel accent stripe beneath upper teaching windows (step_57_shot_4.png!)
                    if is_corridor_bldg and (edge_len >= 12.0 or (plaza_wing and i in plaza_wing[:2])):
                        add_box(bm, mx + nx * 0.03, my + ny * 0.03, z_fl + 0.84, edge_len + 0.06, 0.08, 0.22, mat_idx=2, rot_z=ang)

            # Continuous 1F cool silver-grey dry-hung granite podium belt cornice on teaching buildings (z = floor_h)
            if is_corridor_bldg:
                add_box(bm, mx - nx * 0.16, my - ny * 0.16, base_z + floor_h - 0.22, edge_len + 0.14, 0.54, 0.44, mat_idx=9, rot_z=ang)
                add_box(bm, mx + nx * 0.08, my + ny * 0.08, base_z + floor_h + 0.02, edge_len + 0.22, 0.24, 0.14, mat_idx=9, rot_z=ang)

            # Regular exterior aluminum rain downspouts (`落水管`) on BOTH teaching buildings AND dormitories (~18-22m pitch)!
            if (is_teaching_ext or style == "campus_dorm") and floors >= 2 and edge_len >= 4.5:
                n_ds = max(1, int(edge_len // 20.0) + 1)
                ds_z0 = (base_z + floor_h + 0.08) if is_corridor_bldg else base_z
                for dsi in range(n_ds):
                    ds_u = 1.18 if n_ds == 1 else (1.18 + (edge_len - 2.36) * dsi / (n_ds - 1))
                    dsx = x1 + ux * ds_u + nx * 0.125
                    dsy = y1 + uy * ds_u + ny * 0.125
                    if not _in_cutout(dsx, dsy, pad=0.85):
                        _add_rain_downspout(bm, dsx, dsy, ds_z0, base_z + total_h, nx, ny, ang)

            if edge_len >= 4.2:
                nbays = max(1, int((edge_len - 1.2) / bay_w))
                step = (edge_len - 1.2) / nbays
                for b in range(nbays):
                    dist_c = 0.6 + (b + 0.5) * step
                    bx, by = x1 + ux * dist_c, y1 + uy * dist_c
                    win_w = step - 0.58
                    bay_has_louver = is_teaching_ext and (b % 2 == 1 or nbays == 1) and (step >= 3.2)
                    if bay_has_louver:
                        win_w = max(1.1, win_w - 0.92)
                        win_du = -0.46
                        luv_du = win_w * 0.5 + 0.12
                    else:
                        win_du = 0.0
                        luv_du = 0.0
                    if b < nbays - 1:
                        px = x1 + ux * (0.6 + (b + 1) * step)
                        py = y1 + uy * (0.6 + (b + 1) * step)
                        if is_corridor_bldg:
                            # 1F silver-grey granite pier + 2F..4F cream stone pier!
                            add_box(bm, px - nx * 0.16, py - ny * 0.16, base_z + floor_h * 0.5, 0.62, 0.52, floor_h, mat_idx=9, rot_z=ang)
                            add_box(bm, px - nx * 0.18, py - ny * 0.18, base_z + floor_h + (total_h - floor_h) * 0.5, 0.56, 0.46, total_h - floor_h, mat_idx=0, rot_z=ang)
                        elif _in_cutout(px, py, pad=0.45) and floors >= 2:
                            add_box(bm, px - nx * 0.18, py - ny * 0.18, base_z + floor_h + (total_h - floor_h) * 0.5, 0.56, 0.46, total_h - floor_h, mat_idx=0, rot_z=ang)
                        else:
                            add_box(bm, px - nx * 0.18, py - ny * 0.18, base_z + total_h * 0.5, 0.56, 0.46, total_h, mat_idx=0, rot_z=ang)
                        if style == "shuiyunshu":
                            add_box(bm, px + nx * 0.08, py + ny * 0.08, base_z + plinth_h + (total_h - plinth_h) * 0.5, 0.14, 0.24, total_h - plinth_h, mat_idx=3, rot_z=ang)

                    for fl in range(floors):
                        if fl == 0 and _in_cutout(bx, by, pad=0.45):
                            continue
                        z0 = base_z + fl * floor_h + (1.02 if fl > 0 else max(plinth_h + 0.05, 0.95))
                        win_h = max(1.2, floor_h - 1.18)
                        if z0 + win_h > base_z + total_h - 0.25:
                            win_h = max(0.8, base_z + total_h - 0.25 - z0)
                        zc = z0 + win_h * 0.5
                        lit_p = 0.16 if style == "campus_teaching" else (0.10 if style == "campus_gym" else (0.28 if style == "shuiyunshu" else 0.18))
                        is_lit = (rng.random() < lit_p)
                        if is_corridor_bldg and fl == 0:
                            # 1F continuous cool silver-grey dry-hung granite podium with sleek vertical window slits (step_57_shot_4.png!)
                            slit_w = min(1.35, step * 0.36)
                            side_fill = max(0.15, (step - 0.56 - slit_w) * 0.5)
                            for s_s in (-1.0, 1.0):
                                fx_p = bx + ux * (s_s * (slit_w * 0.5 + side_fill * 0.5))
                                fy_p = by + uy * (s_s * (slit_w * 0.5 + side_fill * 0.5))
                                add_box(bm, fx_p - nx * 0.16, fy_p - ny * 0.16, base_z + floor_h * 0.5, side_fill + 0.04, 0.50, floor_h, mat_idx=9, rot_z=ang)
                            _add_stepped_ext_window(bm, bx, by, base_z + 0.95, floor_h - 1.38, slit_w, nx, ny, ux, uy, ang, is_lit=is_lit)
                        elif is_teaching_ext:
                            _add_stepped_ext_window(bm, bx + ux * win_du, by + uy * win_du, z0, win_h, win_w, nx, ny, ux, uy, ang, is_lit=is_lit)
                            # Preserve the room apertures while matching the opposite plaza wing across e07+e08 / e16+e15.
                            if plaza_wing and i in plaza_wing[:2] and fl > 0:
                                wx, wy = bx + ux * win_du, by + uy * win_du
                                for side in (-1, 1):
                                    u = side * (win_w/2 + 0.09)
                                    add_box(bm, wx+ux*u+nx*0.13, wy+uy*u+ny*0.13, zc,
                                            0.18, 0.38, win_h, mat_idx=2, rot_z=ang)
                                for dz in (0.18, 0.40, 0.62):
                                    add_box(bm, wx+nx*0.19, wy+ny*0.19, z0+dz,
                                            win_w+0.04, 0.045, 0.045, mat_idx=3, rot_z=ang)
                            if bay_has_louver:
                                lv_zc = z0 + win_h * 0.48
                                lv_lo, lv_hi = lv_zc - 0.575, lv_zc + 0.575
                                lx_s = bx + ux * luv_du
                                ly_s = by + uy * luv_du
                                add_box(bm, bx + ux * (luv_du - 0.46) - nx * 0.18, by + uy * (luv_du - 0.46) - ny * 0.18, zc, 0.24, 0.44, win_h + 0.04, mat_idx=0, rot_z=ang)
                                if lv_lo > z0 + 0.04:
                                    add_box(bm, lx_s - nx * 0.18, ly_s - ny * 0.18, 0.5 * (z0 + lv_lo), 0.72, 0.44, lv_lo - z0, mat_idx=0, rot_z=ang)
                                if z0 + win_h > lv_hi + 0.04:
                                    add_box(bm, lx_s - nx * 0.18, ly_s - ny * 0.18, 0.5 * (lv_hi + z0 + win_h), 0.72, 0.44, z0 + win_h - lv_hi, mat_idx=0, rot_z=ang)
                                _add_louver_ac_slot(bm, lx_s, ly_s, lv_zc, nx, ny, ux, uy, ang)
                        else:
                            # Dormitory / context recessed window with crisp side jambs, projecting stone drip sill & lintel drip flashing (`窗台滴水线`)!
                            add_box(bm, bx - nx * 0.26, by - ny * 0.26, zc, win_w, 0.04, win_h, mat_idx=5, rot_z=ang)
                            # Projecting stone drip sill + dark metal flashing lip + recessed under-sill shadow drip groove
                            add_box(bm, bx - nx * 0.10, by - ny * 0.10, z0 - 0.045, win_w + 0.16, 0.38, 0.09, mat_idx=9 if style == "campus_dorm" else 3, rot_z=ang)
                            add_box(bm, bx + nx * 0.06, by + ny * 0.06, z0 - 0.005, win_w + 0.18, 0.08, 0.022, mat_idx=3, rot_z=ang)
                            # Upper lintel drip head + recessed left/right jamb frames + center mullion + transom
                            add_box(bm, bx - nx * 0.16, by - ny * 0.16, z0 + win_h + 0.035, win_w + 0.12, 0.28, 0.075, mat_idx=3, rot_z=ang)
                            for mj_x in (-win_w * 0.5 + 0.035, 0.0, win_w * 0.5 - 0.035):
                                add_box(bm, bx + ux * mj_x - nx * 0.22, by + uy * mj_x - ny * 0.22, zc, 0.07, 0.11, win_h, mat_idx=3, rot_z=ang)
                            add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + win_h * 0.72, win_w, 0.08, 0.06, mat_idx=3, rot_z=ang)
                            if is_lit:
                                add_box(bm, bx - nx * 0.31, by - ny * 0.31, zc, win_w * 0.88, 0.04, win_h * 0.84, mat_idx=7, rot_z=ang)
                        if style == "campus_dorm" and fl >= 1:
                            # Fully anchored dormitory balcony parapet + dark steel safety rail with vertical balusters & wall anchor brackets (ZERO floating rails!)
                            rail_z = z0 + 0.38
                            par_top = z0 + 0.34
                            rw_span = win_w + 0.16
                            add_box(bm, bx + nx * 0.06, by + ny * 0.06, z0 + 0.10, win_w + 0.42, 0.18, 0.48, mat_idx=15, rot_z=ang)
                            add_box(bm, bx + nx * 0.08, by + ny * 0.08, par_top + 0.015, win_w + 0.44, 0.22, 0.035, mat_idx=9, rot_z=ang)
                            # Top & mid horizontal tubular steel rails anchored into flanking piers & vertical posts!
                            add_box(bm, bx + nx * 0.06, by + ny * 0.06, rail_z + 0.50, rw_span, 0.055, 0.048, mat_idx=3, rot_z=ang)
                            add_box(bm, bx + nx * 0.06, by + ny * 0.06, rail_z + 0.24, rw_span, 0.038, 0.032, mat_idx=3, rot_z=ang)
                            n_bal = max(4, int(round(rw_span / 0.45)))
                            for bi_d in range(n_bal + 1):
                                bu = -rw_span * 0.5 + rw_span * bi_d / n_bal
                                bw_p = 0.042 if bi_d in (0, n_bal) else 0.022
                                add_box(bm, bx + ux * bu + nx * 0.06, by + uy * bu + ny * 0.06, 0.5 * (par_top + rail_z + 0.50), bw_p, bw_p, (rail_z + 0.50) - par_top, mat_idx=3, rot_z=ang)
                            # Horizontal side wall-anchor returns bolting rail ends directly into the stone piers!
                            for s_end in (-1.0, 1.0):
                                eu = s_end * (rw_span * 0.5)
                                add_box(bm, bx + ux * eu - nx * 0.04, by + uy * eu - ny * 0.04, rail_z + 0.50, 0.04, 0.24, 0.04, mat_idx=3, rot_z=ang)
                                add_box(bm, bx + ux * eu - nx * 0.04, by + uy * eu - ny * 0.04, rail_z + 0.24, 0.035, 0.24, 0.035, mat_idx=3, rot_z=ang)
                        elif balcony and fl >= 1 and (b % 2 == 0 or style == "shuiyunshu"):
                            rail_z = z0 + 0.55
                            add_box(bm, bx + nx * 0.04, by + ny * 0.04, rail_z + 0.52, win_w + 0.1, 0.08, 0.06, mat_idx=3, rot_z=ang)
                            add_box(bm, bx + nx * 0.04, by + ny * 0.04, rail_z, win_w, 0.03, 0.96, mat_idx=5, rot_z=ang)
                        if add_ac and (not is_teaching_ext) and fl >= 1 and (b % 2 == 1) and rng.random() < 0.72:
                            if style == "campus_dorm":
                                # Mount cleanly on solid inter-bay stone pier below balcony rails (ZERO rail or signboard collision!)
                                if b < nbays - 1:
                                    ax = bx + ux * (step * 0.5) + nx * 0.18
                                    ay = by + uy * (step * 0.5) + ny * 0.18
                                    if not (fl == 1 and _in_cutout(ax, ay, pad=2.4)):
                                        _add_ac_unit_with_brackets(bm, ax, ay, z0 + 0.06, nx, ny, ux, uy, ang, wall_dir=-1.0)
                            else:
                                ax = bx + ux * (win_w * 0.34) + nx * 0.18
                                ay = by + uy * (win_w * 0.34) + ny * 0.18
                                _add_ac_unit_with_brackets(bm, ax, ay, z0 + 0.38, nx, ny, ux, uy, ang, wall_dir=-1.0)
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
            if tower_edge is not None:
                # The 00:18.9/20.9 skylight sits on the stair tower, not the longest wing.
                best_i = tower_edge
                best_len = math.dist(pts[best_i], pts[(best_i + 1) % n])
            ex1, ey1 = pts[best_i]
            ex2, ey2 = pts[(best_i + 1) % n]
            el_inv = 1.0 / max(1e-4, best_len)
            ux0, uy0 = (ex2 - ex1) * el_inv, (ey2 - ey1) * el_inv
            nx0, ny0 = (ey2 - ey1) * el_inv, -(ex2 - ex1) * el_inv
            ang_e = math.atan2(uy0, ux0)
            # Tuck cleanly near the wing corner (for plaza towers, align over the outer north half matching 00:20 & 00:23!)
            if tower_edge is not None:
                t_outer_hi = math.hypot(ex2 - cx, ey2 - cy) >= math.hypot(ex1 - cx, ey1 - cy)
                in_u = best_len * (0.64 if t_outer_hi else 0.36)
            else:
                in_u = min(3.8, best_len * 0.28)
            in_d = 3.5
            lx = ex1 + ux0 * in_u - nx0 * in_d
            ly = ey1 + uy0 * in_u - ny0 * in_d
            pw, pd, ph = 5.0, 4.4, 2.6
            rz = base_z + total_h + roof_z_off
            if tower_edge is not None:
                pw, pd, ph = max(4.8, best_len * 0.54), 3.8, 3.65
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
            if tower_edge is not None:
                for side in (-1, 1):
                    add_box(bm, lx-side*sa*pd/2, ly+side*ca*pd/2, rz+ph-0.95,
                            pw, 0.13, 0.075, mat_idx=3, rot_z=ang_e)
            # Small adjacent rooftop mechanical bulkhead (granite_grey)
            if best_len >= 13.5:
                mx_b = ex1 + ux0 * (in_u + 4.9) - nx0 * 3.3
                my_b = ey1 + uy0 * (in_u + 4.9) - ny0 * 3.3
                add_box(bm, mx_b, my_b, rz + 1.00, 3.2, 2.6, 2.0, mat_idx=9, rot_z=ang_e)
                add_box(bm, mx_b, my_b, rz + 2.08, 3.44, 2.84, 0.18, mat_idx=4, rot_z=ang_e)
                add_box(bm, mx_b + nx0 * 1.32, my_b + ny0 * 1.32, rz + 1.05, 1.4, 0.06, 0.9, mat_idx=3, rot_z=ang_e)
        elif style != "campus_dorm":
            # Only place a center penthouse if the centroid actually lies inside the roof polygon (never floating in a courtyard!)
            in_roof = False
            for pi in range(n):
                px1, py1 = pts[pi]
                px2, py2 = pts[(pi + 1) % n]
                if (py1 > cy) != (py2 > cy):
                    xi = px1 + (cy - py1) * (px2 - px1) / (py2 - py1 + 1e-12)
                    if cx < xi:
                        in_roof = not in_roof
            if in_roof:
                add_box(bm, cx, cy, base_z + total_h + 1.5, 6.8, 4.6, 3.0, mat_idx=0, rot_z=ang0)
                add_box(bm, cx, cy, base_z + total_h + 3.12, 7.2, 5.0, 0.24, mat_idx=4, rot_z=ang0)
                add_box(bm, cx + math.cos(ang0) * 5.2, cy + math.sin(ang0) * 5.2, base_z + total_h + 0.75, 2.2, 1.4, 1.5, mat_idx=8, rot_z=ang0)

    return finish_bmesh_object(bm, name, mat_list, col)
