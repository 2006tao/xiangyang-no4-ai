"""1:1 Photorealistic Alpha-Cutout Botanical Foliage Builder for Xiangyang No.4 & Shuiyunshu.

Builds 5 reusable UV-mapped alpha-cutout multi-leaf tree prototypes (Camphor, Ginkgo, Sakura,
Magnolia, Willow), 2 leafy shrub prototypes (Boxwood, Ornamental Bush), plus 3D tufted grass
clumps, sculpted 3D tulip beds, lakeside reed clumps, and fallen autumn ginkgo/sakura leaves,
instanced cleanly via bpy.data.objects.new with strict 2D spatial exclusion filtering.
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix

from geom import poly_osm_to_bl, ensure_ccw, get_collection

_UV_QUAD = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


def _add_tapered_branch(bm, pts, radii, segs=6, mat_idx=0):
    rings = []
    for idx, (pt, r) in enumerate(zip(pts, radii)):
        p = Vector(pt)
        if idx == 0:
            tan = (Vector(pts[1]) - p).normalized()
        elif idx == len(pts) - 1:
            tan = (p - Vector(pts[-2])).normalized()
        else:
            tan = (Vector(pts[idx + 1]) - Vector(pts[idx - 1])).normalized()
        if tan.length < 1e-5:
            tan = Vector((0.0, 0.0, 1.0))
        rot = tan.to_track_quat("Z", "Y").to_matrix()
        ring = [bm.verts.new(p + rot @ Vector((math.cos(2.0 * math.pi * s / segs) * r,
                                               math.sin(2.0 * math.pi * s / segs) * r, 0.0)))
                for s in range(segs)]
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mat_idx
            except ValueError:
                pass
    try:
        bm.faces.new(rings[-1]).material_index = mat_idx
    except ValueError:
        pass


def _add_uv_spray_card(bm, uv_layer, center, rot_mat, sx, sy, mat_idx=1, crossed=True, cup=0.07):
    """Creates 1 or 2 crossed gently curved UV-mapped alpha-cutout branch/leaf quads (4 verts each)."""
    c = Vector(center)
    hx, hz = sx * 0.5, sy * 0.5
    camber = cup * sx
    local_pts = (
        Vector((-hx,  camber,       -hz)),
        Vector(( hx, -camber * 0.5, -hz)),
        Vector(( hx,  camber,        hz)),
        Vector((-hx, -camber * 0.5,  hz)),
    )
    angles = (0.0, math.pi * 0.5) if crossed else (0.0,)
    for yaw in angles:
        m = rot_mat @ Matrix.Rotation(yaw, 3, "Z")
        vs = [bm.verts.new(c + m @ p) for p in local_pts]
        try:
            f = bm.faces.new(vs)
            f.material_index = mat_idx
            for loop, uv in zip(f.loops, _UV_QUAD):
                loop[uv_layer].uv = uv
        except ValueError:
            pass


def _build_tree_mesh(name, species, bark_mat, spray_mat, seed):
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    cfg = {
        "camphor":  (8.6, 2.8, 0.28, 6, 3.3, 0.72, 180, (1.02, 1.45), (1.18, 1.62)),
        "ginkgo":   (9.2, 2.6, 0.24, 6, 2.2, 0.36, 165, (0.98, 1.38), (1.16, 1.58)),
        "sakura":   (6.3, 1.8, 0.21, 5, 3.1, 0.90, 175, (0.98, 1.40), (1.15, 1.55)),
        "magnolia": (7.3, 2.2, 0.20, 5, 2.4, 0.52, 150, (0.95, 1.32), (1.15, 1.50)),
        "willow":   (8.1, 2.6, 0.26, 6, 3.2, 0.78, 130, (0.95, 1.30), (1.15, 1.48)),
    }[species]
    h, trunk_h, r_base, n_limbs, spread, pitch0, n_cards, sx_rng, sy_rng = cfg

    lean_x, lean_y = rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22)
    t_pts = [
        (0.0, 0.0, -0.05),
        (lean_x * 0.15, lean_y * 0.15, trunk_h * 0.25),
        (lean_x * 0.55, lean_y * 0.55, trunk_h * 0.65),
        (lean_x, lean_y, trunk_h),
    ]
    _add_tapered_branch(bm, t_pts, [r_base * 1.45, r_base * 0.95, r_base * 0.78, r_base * 0.62], segs=6, mat_idx=0)

    tip_anchors = []
    for i in range(n_limbs):
        az = (2.0 * math.pi * i / n_limbs) + rng.uniform(-0.24, 0.24)
        pitch = pitch0 + rng.uniform(-0.14, 0.16)
        limb_len = (h - trunk_h) * rng.uniform(0.68, 0.92)
        dx, dy = math.cos(az), math.sin(az)
        p0 = Vector(t_pts[-1])
        p1 = p0 + Vector((dx * spread * 0.42, dy * spread * 0.42, limb_len * math.cos(pitch) * 0.52))
        p2 = p0 + Vector((dx * spread * rng.uniform(0.82, 1.08), dy * spread * rng.uniform(0.82, 1.08),
                           limb_len * math.cos(pitch * 0.85)))
        _add_tapered_branch(bm, [p0, p1, p2], [r_base * 0.45, r_base * 0.25, 0.055], segs=5, mat_idx=0)
        tip_anchors.append((p2, 1.35))

        for s_i in (-1, 1):
            az2 = az + s_i * rng.uniform(0.36, 0.68)
            t_start = p1.lerp(p2, rng.uniform(0.25, 0.65))
            t_end = t_start + Vector((
                math.cos(az2) * spread * rng.uniform(0.36, 0.56),
                math.sin(az2) * spread * rng.uniform(0.36, 0.56),
                limb_len * rng.uniform(0.22, 0.44),
            ))
            if species == "ginkgo":
                t_end.z += 0.90
            _add_tapered_branch(bm, [t_start, (t_start + t_end) * 0.5 + Vector((0, 0, 0.16)), t_end],
                                [0.085, 0.052, 0.026], segs=4, mat_idx=0)
            tip_anchors.append((t_end, 1.15))

    if species in ("camphor", "ginkgo"):
        crown_top = Vector((lean_x * 0.8, lean_y * 0.8, h * (0.94 if species == "ginkgo" else 0.88)))
        _add_tapered_branch(bm, [Vector(t_pts[-1]), crown_top], [r_base * 0.36, 0.04], segs=5, mat_idx=0)
        tip_anchors.append((crown_top, 1.45))

    z_mul = 0.62 if species == "sakura" else (1.15 if species == "ginkgo" else 0.80)
    for k in range(n_cards):
        anchor, rad = tip_anchors[k % len(tip_anchors)]
        u = rng.random() ** 0.55
        theta = rng.uniform(0.0, 2.0 * math.pi)
        phi = rng.uniform(-0.45, 0.95)
        pos = anchor + Vector((
            math.cos(theta) * math.cos(phi) * rad * u,
            math.sin(theta) * math.cos(phi) * rad * u,
            math.sin(phi) * rad * u * z_mul,
        ))
        pos.z = max(trunk_h * 0.88, min(h + 0.45, pos.z))
        # Orient spray outward/upward from crown center so stems point inward
        out_dir = Vector((pos.x - lean_x, pos.y - lean_y, max(0.35, pos.z - trunk_h * 0.85))).normalized()
        rot_m = (out_dir.to_track_quat("Z", "Y").to_matrix()
                 @ Matrix.Rotation(rng.uniform(-0.45, 0.45), 3, "X")
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Z"))
        _add_uv_spray_card(bm, uv_layer, pos, rot_m, rng.uniform(*sx_rng), rng.uniform(*sy_rng), mat_idx=1, crossed=True)

    if species == "willow":
        # 45 cascading vertical crossed UV-mapped spray_willow drapes hanging around the arching crown
        for k in range(45):
            anchor, rad = tip_anchors[k % len(tip_anchors)]
            ang = rng.uniform(0.0, 2.0 * math.pi)
            r_off = rng.uniform(0.35, rad * 1.15)
            sy = rng.uniform(1.6, 2.4)
            top = anchor + Vector((math.cos(ang) * r_off, math.sin(ang) * r_off, rng.uniform(-0.15, 0.35)))
            center = top - Vector((0.0, 0.0, sy * 0.48))
            center.z = max(1.0 + sy * 0.45, center.z)
            rot_m = (Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Z")
                     @ Matrix.Rotation(rng.uniform(-0.12, 0.12), 3, "X")
                     @ Matrix.Rotation(rng.uniform(-0.12, 0.12), 3, "Y"))
            _add_uv_spray_card(bm, uv_layer, center, rot_m, 0.75, sy, mat_idx=1, crossed=True, cup=0.05)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_mat)
    return me


def _build_shrub_mesh(name, bark_mat, spray_a, spray_b=None, w=0.65, h=0.80, n_cards=35, seed=99):
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for s in range(4):
        az = s * math.pi * 0.5 + rng.uniform(-0.3, 0.3)
        _add_tapered_branch(
            bm, [(0.0, 0.0, -0.02), (math.cos(az) * w * 0.32, math.sin(az) * w * 0.32, h * 0.52)],
            [0.032, 0.014], segs=4, mat_idx=0,
        )
    for k in range(n_cards):
        r = w * 0.75 * (rng.random() ** 0.55)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        z = rng.uniform(0.18, h * 0.90)
        pos = Vector((math.cos(ang) * r * (1.0 - 0.3 * z / h), math.sin(ang) * r * (1.0 - 0.3 * z / h), z))
        rot_m = (Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Z")
                 @ Matrix.Rotation(rng.uniform(-0.65, 0.65), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.45, 0.45), 3, "Y"))
        mi = 2 if (spray_b is not None and (z > h * 0.55 or k % 3 == 0)) else 1
        _add_uv_spray_card(bm, uv_layer, pos, rot_m, rng.uniform(0.50, 0.60), rng.uniform(0.55, 0.66), mat_idx=mi, crossed=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_a)
    if spray_b is not None:
        me.materials.append(spray_b)
    return me


def _build_grass_tuft_mesh(name, grass_mat, seed=108):
    """3 intersecting vertical-tilted UV-mapped quads (w=0.68m, h=0.34m) using grass_tuft_alpha."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    w, h = 0.68, 0.34
    for i in range(3):
        yaw = i * (math.pi / 3.0) + rng.uniform(-0.14, 0.14)
        tilt = rng.uniform(0.10, 0.24) * (1 if i % 2 == 0 else -1)
        rot_m = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(tilt, 3, "X")
        pos = Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), h * 0.46))
        _add_uv_spray_card(bm, uv_layer, pos, rot_m, w, h, mat_idx=0, crossed=False, cup=0.06)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(grass_mat)
    return me


def _build_tulip_patch_mesh(name, grass_mat, stem_mat, red_mat, yellow_mat, seed=208):
    """Lush green leafy base (grass_tuft_alpha UV quads) + 14 sculpted 3D cupped tulip flower heads."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 3 leafy base UV quads
    for i in range(3):
        rot_m = Matrix.Rotation(i * math.pi / 3.0 + rng.uniform(-0.15, 0.15), 3, "Z") @ Matrix.Rotation(rng.uniform(-0.18, 0.18), 3, "X")
        _add_uv_spray_card(bm, uv_layer, Vector((0.0, 0.0, 0.12)), rot_m, 0.56, 0.28, mat_idx=0, crossed=False, cup=0.05)

    # 14 sculpted 3D cupped tulip heads on slender green stems
    for k in range(14):
        ang = rng.uniform(0.0, 2.0 * math.pi)
        rad = rng.uniform(0.04, 0.26)
        bx, by = math.cos(ang) * rad, math.sin(ang) * rad
        th = rng.uniform(0.38, 0.52)
        tx, ty = bx + math.cos(ang) * rng.uniform(0.02, 0.06), by + math.sin(ang) * rng.uniform(0.02, 0.06)
        _add_tapered_branch(bm, [(bx, by, 0.0), (tx, ty, th - 0.06)], [0.007, 0.005], segs=4, mat_idx=1)

        fmat = 2 if (k % 2 == 0) else 3
        segs = 6
        rings = []
        for rz, rr in ((th - 0.062, 0.011), (th - 0.028, 0.036), (th, 0.029)):
            rings.append([bm.verts.new((tx + math.cos(2 * math.pi * s / segs) * rr,
                                        ty + math.sin(2 * math.pi * s / segs) * rr, rz))
                          for s in range(segs)])
        for r_i in range(2):
            for s in range(segs):
                sn = (s + 1) % segs
                try:
                    f = bm.faces.new((rings[r_i][s], rings[r_i][sn], rings[r_i + 1][sn], rings[r_i + 1][s]))
                    f.material_index = fmat
                except ValueError:
                    pass
        try:
            bm.faces.new(list(reversed(rings[0]))).material_index = fmat
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in (grass_mat, stem_mat, red_mat, yellow_mat):
        me.materials.append(m)
    return me


def _build_reed_clump_mesh(name, reed_mat, plume_mat, seed=308):
    """Tall slender arching 3D grass/reed blades (0.9..1.55m) + slender reed plumes."""
    rng = random.Random(seed)
    bm = bmesh.new()
    for k in range(18):
        ang = rng.uniform(0.0, 2.0 * math.pi)
        r0 = rng.uniform(0.02, 0.14)
        h = rng.uniform(0.90, 1.55)
        lean = rng.uniform(0.16, 0.42)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        w0 = rng.uniform(0.016, 0.026)
        rows = []
        for s_i, (zf, lf, wf) in enumerate(((0.0, 0.0, 1.0), (0.38, 0.22, 0.85), (0.74, 0.58, 0.55), (1.0, 1.0, 0.08))):
            cx = ux * (r0 + lean * lf)
            cy = uy * (r0 + lean * lf)
            cz = h * zf
            hw = w0 * wf
            rows.append((bm.verts.new((cx - nx * hw, cy - ny * hw, cz)),
                         bm.verts.new((cx + nx * hw, cy + ny * hw, cz))))
        for r_i in range(len(rows) - 1):
            try:
                f = bm.faces.new((rows[r_i][0], rows[r_i][1], rows[r_i + 1][1], rows[r_i + 1][0]))
                f.material_index = 0
            except ValueError:
                pass
        if k < 3:
            tip = Vector((ux * (r0 + lean * 0.88), uy * (r0 + lean * 0.88), h * 0.94))
            _add_tapered_branch(bm, [tip - Vector((0, 0, 0.14)), tip], [0.015, 0.004], segs=5, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(reed_mat)
    me.materials.append(plume_mat)
    return me


def _build_fallen_leaf_mesh(name, leaf_mat, seed=408):
    """Lightweight scattered patch of 16 fallen autumn ginkgo/sakura leaves on ground."""
    rng = random.Random(seed)
    bm = bmesh.new()
    for _ in range(16):
        ang = rng.uniform(0.0, 2.0 * math.pi)
        r = rng.uniform(0.05, 0.90)
        cx, cy, cz = math.cos(ang) * r, math.sin(ang) * r, rng.uniform(0.006, 0.022)
        rot = rng.uniform(0.0, 2.0 * math.pi)
        ca, sa = math.cos(rot), math.sin(rot)
        sz = rng.uniform(0.042, 0.072)
        pts = [(-sz * 0.5, -sz * 0.35, 0.0), (sz * 0.5, -sz * 0.35, 0.004),
               (sz * 0.4, sz * 0.45, 0.0), (-sz * 0.4, sz * 0.45, 0.005)]
        vs = [bm.verts.new((cx + px * ca - py * sa, cy + px * sa + py * ca, cz + pz)) for px, py, pz in pts]
        try:
            bm.faces.new(vs).material_index = 0
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(leaf_mat)
    return me


def _point_in_poly(x, y, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_seg_sq(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-8:
        return (x - x1) ** 2 + (y - y1) ** 2
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / l2))
    return (x - (x1 + t * dx)) ** 2 + (y - (y1 + t * dy)) ** 2


class _SpatialFilter:
    def __init__(self, osm_data):
        self.polys = []  # (minx, maxx, miny, maxy, pts, tree_m, shrub_m, ground_m)
        self.segs = []   # (minx, maxx, miny, maxy, x1, y1, x2, y2, tr2, sr2, gr2)
        self.zhishan_outers = []
        self.zhishan_inners = []

        def add_poly(raw_pts, tm, sm, gm):
            pts = poly_osm_to_bl(raw_pts)
            if len(pts) < 3:
                return
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.polys.append((min(xs), max(xs), min(ys), max(ys), pts, tm, sm, gm))

        for key in ("campusBuildings", "shuiyunshu3Buildings", "shuiyunshu3", "shuiyunshu3Retail",
                    "shuiyunshu2Buildings", "contextBuildings"):
            items = osm_data.get(key)
            if isinstance(items, list):
                for b in items:
                    if isinstance(b, dict) and "points" in b:
                        add_poly(b["points"], 2.3, 0.9, 0.45)
        for rel in osm_data.get("campusRelations", []):
            if rel.get("id") == 15034904:
                self.zhishan_outers = [poly_osm_to_bl(o) for o in rel.get("outers", []) if len(o) >= 3]
                self.zhishan_inners = [poly_osm_to_bl(i) for i in rel.get("inners", []) if len(i) >= 3]
            else:
                for outer in rel.get("outers", []):
                    add_poly(outer, 1.8, 0.8, 0.45)
        for p in osm_data.get("pitches", []):
            add_poly(p.get("points", []), 1.8, 0.8, 0.45)
        for w in osm_data.get("water", []):
            add_poly(w.get("points", []), 1.6, 0.9, 0.55)

        def add_polyline(pts, tr, sr, gr):
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                self.segs.append((min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2),
                                  x1, y1, x2, y2, tr * tr, sr * sr, gr * gr))

        for r in osm_data.get("campusRoads", []):
            nm = r.get("name", "")
            gr = 3.55 if any(k in nm for k in ("迎宾", "香樟", "玉兰", "银杏")) else (3.05 if "樱花" in nm else 2.45)
            add_polyline(poly_osm_to_bl(r.get("points", [])), 3.3, 2.3, gr)
        for r in osm_data.get("roads", []):
            add_polyline(poly_osm_to_bl(r.get("points", [])), 6.2, 4.6, 5.2)
        for path in (
            [(-328.0, -118.0), (-348.0, -120.0), (-372.0, -124.0), (-405.0, -126.0), (-436.0, -126.0), (-472.0, -118.0), (-485.8, -110.0)],
            [(-372.0, -124.0), (-405.0, -96.0), (-420.0, -76.0)],
            [(-436.0, -126.0), (-450.0, -100.0), (-488.0, -84.0)],
            [(-490.0, -106.0), (-535.0, -114.0), (-555.0, -98.0)],
            [(-436.0, -126.0), (-415.0, -155.0), (-402.0, -196.0)],
            [(-472.0, -118.0), (-468.0, -155.0), (-460.0, -208.0)],
            [(-486.0, -114.0), (-524.0, -148.0), (-518.0, -216.0)],
        ):
            add_polyline(path, 2.2, 1.5, 1.65)

    def blocked(self, x, y, is_shrub=False, mode=None):
        m_type = mode or ("shrub" if is_shrub else "tree")
        if m_type != "ground":
            if -15.0 <= x <= 75.0 and -205.0 <= y <= -140.0:
                return True
            if -15.0 <= x <= 55.0 and -120.0 <= y <= -45.0:
                return True
            if math.hypot(x + 446.5, y + 109.5) < 5.0:
                return True
        else:
            if 18.5 <= x <= 45.5 and -205.0 <= y <= -152.0:
                return True
            if math.hypot(x - 31.74, y + 179.70) < 7.8:
                return True
            # Keep ground tufts off Zhishan Plaza stone pavers (except inside inner flowerbeds)
            in_outer = any(_point_in_poly(x, y, p) for p in self.zhishan_outers)
            if in_outer and not any(_point_in_poly(x, y, p) for p in self.zhishan_inners):
                return True

        if -283.0 <= x <= -264.0 and -350.0 <= y <= 300.0:
            return True
        if -355.0 <= x <= -290.0 and -135.0 <= y <= -102.0:
            return True
        if -498.0 <= x <= -455.0 and -125.0 <= y <= -95.0 and m_type != "ground":
            return True
        if -483.0 <= x <= -461.0 and -117.5 <= y <= -106.5:
            return True
        if math.hypot(x + 227.4, y + 68.6) < 15.0:
            return True
        if math.hypot(x - 78.0, y + 108.5) < 12.5:
            return True
        if -298.0 <= x <= -284.0 and -255.0 <= y <= -132.0:
            return True

        idx_m = 6 if m_type == "shrub" else (7 if m_type == "ground" else 5)
        for item in self.polys:
            minx, maxx, miny, maxy, pts = item[:5]
            m = item[idx_m]
            if x < minx - m or x > maxx + m or y < miny - m or y > maxy + m:
                continue
            if _point_in_poly(x, y, pts):
                return True
            m2 = m * m
            n = len(pts)
            for i in range(n):
                if _dist_seg_sq(x, y, pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1]) < m2:
                    return True

        idx_r = 9 if m_type == "shrub" else (10 if m_type == "ground" else 8)
        r_pad = 2.5 if m_type == "shrub" else (5.4 if m_type == "ground" else 6.5)
        for seg in self.segs:
            minx, maxx, miny, maxy, x1, y1, x2, y2 = seg[:8]
            if x < minx - r_pad or x > maxx + r_pad or y < miny - r_pad or y > maxy + r_pad:
                continue
            if _dist_seg_sq(x, y, x1, y1, x2, y2) < seg[idx_r]:
                return True
        return False


def _resample(pts, step):
    if len(pts) < 2:
        return []
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]
    if total < 0.5:
        return []
    out, seg, d = [], 0, step * 0.4
    while d <= total - 0.5:
        while seg < len(pts) - 2 and cum[seg + 1] < d:
            seg += 1
        d0, d1 = cum[seg], cum[seg + 1]
        t = (d - d0) / max(1e-6, d1 - d0)
        x = pts[seg][0] + (pts[seg + 1][0] - pts[seg][0]) * t
        y = pts[seg][1] + (pts[seg + 1][1] - pts[seg][1]) * t
        dx, dy = pts[seg + 1][0] - pts[seg][0], pts[seg + 1][1] - pts[seg][1]
        l = math.hypot(dx, dy) or 1.0
        out.append((x, y, dx / l, dy / l))
        d += step
    return out


def build_foliage(osm_data, mats):
    """Creates 5 alpha-cutout trees, 2 shrubs, grass tufts, tulip beds, lakeside reeds & fallen leaves."""
    col = get_collection("Botanical_Foliage")
    bark_mat = mats.get("tree_bark") or mats["bark_dark"]
    rng = random.Random(2026)

    protos = {
        "Tree_Camphor":    _build_tree_mesh("Proto_Tree_Camphor", "camphor", bark_mat, mats["spray_camphor"], 11),
        "Tree_Ginkgo":     _build_tree_mesh("Proto_Tree_Ginkgo", "ginkgo", bark_mat, mats["spray_ginkgo"], 22),
        "Tree_Sakura":     _build_tree_mesh("Proto_Tree_Sakura", "sakura", bark_mat, mats["spray_sakura"], 33),
        "Tree_Magnolia":   _build_tree_mesh("Proto_Tree_Magnolia", "magnolia", bark_mat, mats["spray_magnolia"], 44),
        "Tree_Willow":     _build_tree_mesh("Proto_Tree_Willow", "willow", bark_mat, mats["spray_willow"], 55),
        "Shrub_Boxwood":   _build_shrub_mesh("Proto_Shrub_Boxwood", bark_mat, mats["spray_camphor"], None, 0.65, 0.80, 35, 66),
        "Ornamental_Bush": _build_shrub_mesh("Proto_Ornamental_Bush", bark_mat, mats["spray_camphor"], mats["spray_sakura"], 0.70, 0.90, 36, 77),
        "Grass_Tuft":      _build_grass_tuft_mesh("Proto_Grass_Tuft", mats["grass_tuft_alpha"], 108),
        "Tulip_Patch":     _build_tulip_patch_mesh("Proto_Tulip_Patch", mats["grass_tuft_alpha"], mats["leaf_camphor"], mats["tulip_red"], mats["tulip_yellow"], 208),
        "Lakeside_Reed":   _build_reed_clump_mesh("Proto_Lakeside_Reed", mats["leaf_camphor"], mats["leaf_ginkgo"], 308),
        "Fallen_Ginkgo":   _build_fallen_leaf_mesh("Proto_Fallen_Ginkgo", mats["leaf_ginkgo"], 408),
        "Fallen_Sakura":   _build_fallen_leaf_mesh("Proto_Fallen_Sakura", mats["leaf_sakura"], 508),
    }

    flt = _SpatialFilter(osm_data)
    placed = {"tree": [], "shrub": [], "grass": [], "tulip": [], "reed": [], "leaf": []}
    counts = {k: 0 for k in protos}

    def place(key, x, y, mode="tree", min_gap=4.4, z=0.0, s_rng=(0.85, 1.18), skip_filter=False):
        if not skip_filter and flt.blocked(x, y, mode=mode):
            return False
        bucket = ("shrub" if mode == "shrub" else
                  "grass" if key == "Grass_Tuft" else
                  "tulip" if key == "Tulip_Patch" else
                  "reed" if key == "Lakeside_Reed" else
                  "leaf" if key.startswith("Fallen_") else "tree")
        pts_list = placed[bucket]
        g2 = min_gap * min_gap
        for px, py in pts_list:
            if (x - px) ** 2 + (y - py) ** 2 < g2:
                return False
        counts[key] += 1
        obj = bpy.data.objects.new(f"{key}_{counts[key]:04d}", protos[key])
        s = rng.uniform(*s_rng)
        obj.location = (x, y, z)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        obj.scale = (s, s, s * rng.uniform(0.95, 1.06))
        col.objects.link(obj)
        pts_list.append((x, y))
        return True

    # 1. Campus roads & treeRows + fallen autumn ginkgo/sakura leaves
    for r in osm_data.get("campusRoads", []):
        nm = r.get("name", "")
        sp, step = next(((s, st) for k, s, st in (
            ("银杏", "Tree_Ginkgo", 13.5), ("樱花", "Tree_Sakura", 16.0),
            ("玉兰", "Tree_Magnolia", 24.0), ("香樟", "Tree_Camphor", 16.5), ("迎宾", "Tree_Camphor", 16.5)
        ) if k in nm), (None, 0.0))
        if not sp:
            continue
        for x, y, ux, uy in _resample(poly_osm_to_bl(r.get("points", [])), step):
            nx, ny = -uy, ux
            for sgn in (-4.8, 4.8):
                tx, ty = x + nx * sgn, y + ny * sgn
                if place(sp, tx, ty, min_gap=5.2) and sp in ("Tree_Ginkgo", "Tree_Sakura"):
                    lk = "Fallen_Ginkgo" if sp == "Tree_Ginkgo" else "Fallen_Sakura"
                    place(lk, tx + rng.uniform(-1.1, 1.1), ty + rng.uniform(-1.1, 1.1),
                          mode="ground", min_gap=1.8, z=0.03, s_rng=(0.85, 1.35))

    for tr in osm_data.get("treeRows", []):
        for x, y, _, _ in _resample(poly_osm_to_bl(tr.get("points", [])), 8.5):
            if place("Tree_Ginkgo", x, y, min_gap=4.2):
                place("Fallen_Ginkgo", x + rng.uniform(-0.8, 0.8), y + rng.uniform(-0.8, 0.8),
                      mode="ground", min_gap=1.8, z=0.03, s_rng=(0.85, 1.3))

    # 2. Lakeside Willows, Sakura, Shrubs & ~100 Lakeside Reed clumps
    for w in osm_data.get("water", []):
        wid = w.get("id")
        if wid not in (789820672, 1123911270, 1123911330):
            continue
        pts = ensure_ccw(poly_osm_to_bl(w.get("points", [])))
        for idx, (x, y, ux, uy) in enumerate(_resample(pts + [pts[0]], 8.5)):
            nx, ny = uy, -ux
            sp = "Tree_Sakura" if idx % 3 == 2 else "Tree_Willow"
            place(sp, x + nx * 2.5, y + ny * 2.5, min_gap=4.6)
            if idx % 2 == 0:
                place("Ornamental_Bush" if idx % 4 else "Shrub_Boxwood",
                      x + nx * 1.9 + ux * 3.0, y + ny * 1.9 + uy * 3.0, mode="shrub", min_gap=2.2)
            if sp == "Tree_Sakura":
                place("Fallen_Sakura", x + nx * 2.2, y + ny * 2.2, mode="ground", min_gap=2.0, z=0.03)
        if wid in (789820672, 1123911270):
            for x, y, ux, uy in _resample(pts + [pts[0]], 4.0):
                if len(placed["reed"]) >= 110:
                    break
                nx, ny = uy, -ux
                rx, ry = x - nx * rng.uniform(0.48, 0.92), y - ny * rng.uniform(0.48, 0.92)
                if _point_in_poly(rx, ry, pts) and not (5.0 <= rx <= 32.0 and 68.0 <= ry <= 94.0):
                    place("Lakeside_Reed", rx, ry, mode="ground", min_gap=2.4, z=0.16,
                          s_rng=(0.85, 1.25), skip_filter=True)

    # 3. Street trees: 鱼梁坪大道 & 环城南路
    for y in range(-246, 128, 16):
        if not (-142 <= y <= -98 or -85 <= y <= -52):
            for x in (-258.0, -288.0):
                place("Tree_Camphor", x, float(y), min_gap=5.5)
    for x in range(-226, 256, 16):
        if not (-16 <= x <= 76):
            for y in (-214.0, -188.0):
                place("Tree_Camphor", float(x), y, min_gap=5.5)

    # 4. Shuiyunshu Phase 3 courtyard grove & mirror pool shrubs
    sys_area = poly_osm_to_bl(osm_data.get("areas", {}).get("shuiyunshu3", {}).get("points", []))
    sys_sp = ["Tree_Magnolia", "Tree_Sakura", "Tree_Camphor", "Tree_Ginkgo"]
    for idx, (px, py) in enumerate((
        (-454, -103), (-464, -101), (-476, -101), (-488, -102),
        (-498, -112), (-492, -122), (-478, -125), (-462, -125), (-452, -120),
    )):
        place("Shrub_Boxwood" if idx % 2 == 0 else "Ornamental_Bush", px, py, mode="shrub", min_gap=2.0)

    if sys_area:
        xs, ys = [p[0] for p in sys_area], [p[1] for p in sys_area]
        gx, k = min(xs) + 10.0, 0
        while gx <= max(xs) - 10.0:
            gy = min(ys) + 10.0
            while gy <= max(ys) - 10.0:
                jx, jy = gx + rng.uniform(-3.2, 3.2), gy + rng.uniform(-3.2, 3.2)
                if _point_in_poly(jx, jy, sys_area):
                    if k % 2 == 0:
                        place(sys_sp[(k // 2) % 4], jx, jy, min_gap=7.5)
                    else:
                        place("Shrub_Boxwood" if k % 3 else "Ornamental_Bush", jx, jy, mode="shrub", min_gap=3.5)
                k += 1
                gy += 15.0
            gx += 15.0

    # 5. Campus parks, Zhishan flowerbeds & South Gate outer flanking trees
    park_sp = ["Tree_Camphor", "Tree_Ginkgo", "Tree_Magnolia", "Tree_Sakura"]
    for pk in ("tuozhanPark", "baiguoGarden", "southWestPark"):
        p_pts = poly_osm_to_bl(osm_data.get("areas", {}).get(pk, {}).get("points", []))
        if len(p_pts) < 3:
            continue
        xs, ys = [p[0] for p in p_pts], [p[1] for p in p_pts]
        gx, k = min(xs) + 5.0, 0
        while gx <= max(xs) - 5.0:
            gy = min(ys) + 5.0
            while gy <= max(ys) - 5.0:
                jx, jy = gx + rng.uniform(-3.5, 3.5), gy + rng.uniform(-3.5, 3.5)
                if _point_in_poly(jx, jy, p_pts):
                    place(park_sp[k % 4], jx, jy, min_gap=7.5)
                    if k % 2 == 0:
                        place("Shrub_Boxwood" if k % 4 else "Ornamental_Bush", jx + 2.2, jy - 1.8, mode="shrub", min_gap=3.0)
                k += 1
                gy += 15.0
            gx += 15.0

    for idx, inner in enumerate(flt.zhishan_inners):
        for s_i, (sx, sy, _, _) in enumerate(_resample(inner + [inner[0]], 6.8)):
            place("Ornamental_Bush" if (idx + s_i) % 2 == 0 else "Shrub_Boxwood", sx, sy, mode="shrub", min_gap=2.6, z=0.16)
    for fx in (-24.0, -34.0, 82.0, 92.0):
        for fy in (-182.0, -166.0, -150.0):
            place("Tree_Ginkgo" if fy > -168 else "Tree_Camphor", fx, fy, min_gap=5.5)

    # 6. ~140 Tulip_Patch instances along Zhishan flowerbeds, South Gate, Mingde/Lide porticos & Shuiyunshu
    for inner in flt.zhishan_inners:
        pts_ccw = ensure_ccw(inner)
        for x, y, ux, uy in _resample(pts_ccw + [pts_ccw[0]], 2.4):
            nx, ny = uy, -ux
            tx, ty = x - nx * rng.uniform(0.65, 1.25), y - ny * rng.uniform(0.65, 1.25)
            if _point_in_poly(tx, ty, pts_ccw):
                place("Tulip_Patch", tx, ty, mode="ground", min_gap=1.45, z=0.16, s_rng=(0.88, 1.18))
    for bx, by in (
        [(x, y) for x in (-10.0, -4.0, 2.0, 8.0, 14.5, 48.0, 54.0, 60.0, 66.0, 72.0) for y in (-188.0, -176.0, -164.0)]
        + [(-30.0, -56.0 + k * 4.0) for k in range(12)]
        + [(42.0, -44.0 + k * 4.0) for k in range(12)]
        + [(-452.0 - k * 2.8, -100.5) for k in range(17)]
        + [(-452.0 - k * 2.8, -124.5) for k in range(17)]
    ):
        place("Tulip_Patch", bx + rng.uniform(-0.5, 0.5), by + rng.uniform(-0.5, 0.5),
              mode="ground", min_gap=1.55, z=0.03, s_rng=(0.88, 1.20))

    # 7. ~1,100 Grass_Tuft instances concentrated along all foreground lawns & curb edges
    for inner in flt.zhishan_inners:
        xs, ys = [p[0] for p in inner], [p[1] for p in inner]
        for _ in range(45):
            gx, gy = rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys))
            if _point_in_poly(gx, gy, inner):
                place("Grass_Tuft", gx, gy, mode="ground", min_gap=1.25, z=0.16, s_rng=(0.75, 1.35))

    grass_zones = [
        ((-15.0, 75.0),   (-195.0, -140.0), 260, 1.35, 0.025),  # South Gate & Open Book lawns
        ((-45.0, 85.0),   (-125.0, -20.0),  200, 1.55, 0.025),  # Zhishan bordering lawns
        ((-248.0, -110.0), (-120.0, -40.0), 220, 1.65, 0.025),  # 银杏路 / 西门 roadside verges
        ((-530.0, -345.0), (-155.0, -70.0), 340, 1.55, 0.032),  # Shuiyunshu courtyard & mirror pool lawn
    ]
    for (x0, x1), (y0, y1), target_n, gap, gz in grass_zones:
        added, tries = 0, 0
        while added < target_n and tries < target_n * 5:
            tries += 1
            gx, gy = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if gz > 0.03 and sys_area and not _point_in_poly(gx, gy, sys_area):
                continue
            if place("Grass_Tuft", gx, gy, mode="ground", min_gap=gap, z=gz, s_rng=(0.75, 1.45)):
                added += 1

    # Lake bank grass tufts around 学海 & southwest lake
    for w in osm_data.get("water", []):
        if w.get("id") not in (789820672, 1123911270):
            continue
        pts = ensure_ccw(poly_osm_to_bl(w.get("points", [])))
        for x, y, ux, uy in _resample(pts + [pts[0]], 1.8):
            nx, ny = uy, -ux
            for d_out in (1.2, 2.2):
                place("Grass_Tuft", x + nx * d_out + rng.uniform(-0.3, 0.3),
                      y + ny * d_out + rng.uniform(-0.3, 0.3), mode="ground", min_gap=1.35, z=0.03, s_rng=(0.80, 1.45))

    total_trees = sum(counts[k] for k in ("Tree_Camphor", "Tree_Ginkgo", "Tree_Sakura", "Tree_Magnolia", "Tree_Willow"))
    total_shrubs = counts["Shrub_Boxwood"] + counts["Ornamental_Bush"]
    return {
        "collection": col.name,
        "trees": total_trees,
        "shrubs": total_shrubs,
        "grass_tufts": counts["Grass_Tuft"],
        "tulips": counts["Tulip_Patch"],
        "reeds": counts["Lakeside_Reed"],
        "fallen_leaves": counts["Fallen_Ginkgo"] + counts["Fallen_Sakura"],
        "counts": counts,
    }
