"""1:1 Botanical 3D Foliage Builder for Xiangyang No.4 High School & Shuiyunshu Phase 3.

Builds 5 reusable 3D botanical tree mesh prototypes (Camphor, Ginkgo, Sakura, Magnolia, Willow)
plus 2 low 3D shrub prototypes (Boxwood, Ornamental Bush) with curved tapered trunks/limbs
and 180-230 angled 3D crossed-diamond leaf frond clusters (zero spheres/cones/lollipops),
then instances them via bpy.data.objects.new with strict 2D spatial exclusion filtering.
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix

from geom import poly_osm_to_bl, ensure_ccw, get_collection


def _ensure_leaf_magnolia(mats):
    if "leaf_magnolia" in mats:
        return mats["leaf_magnolia"]
    m = bpy.data.materials.new("leaf_magnolia")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.4
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    mix_f = nt.nodes.new("ShaderNodeMath")
    mix_f.operation = "MULTIPLY_ADD"
    mix_f.inputs[1].default_value = 0.55
    nt.links.new(oinfo.outputs["Random"], mix_f.inputs[0])
    nt.links.new(noise.outputs["Fac"], mix_f.inputs[2])
    cm = nt.nodes.new("ShaderNodeMix")
    cm.data_type = "RGBA"
    cm.inputs["A"].default_value = (0.22, 0.38, 0.12, 1.0)
    cm.inputs["B"].default_value = (0.95, 0.92, 0.86, 1.0)
    nt.links.new(mix_f.outputs["Value"], cm.inputs["Factor"])
    nt.links.new(cm.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.46
    bsdf.inputs["Specular IOR Level"].default_value = 0.42
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(cm.outputs["Result"], tr.inputs["Color"])
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = 0.42
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    mats["leaf_magnolia"] = m
    return m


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
            tan = Vector((0, 0, 1))
        rot = tan.to_track_quat("Z", "Y").to_matrix()
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            v_loc = Vector((math.cos(a) * r, math.sin(a) * r, 0.0))
            ring.append(bm.verts.new(p + rot @ v_loc))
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


def _add_leaf_frond(bm, center, rot_mat, sx, sy, fold=0.14, mat_idx=1, crossed=True):
    """Adds a 3D folded diamond leaf frond (optionally crossed with a perpendicular frond)."""
    c = Vector(center)
    angles = (0.0, math.pi * 0.5) if crossed else (0.0,)
    for roll in angles:
        m = rot_mat @ Matrix.Rotation(roll, 3, "X")
        local_pts = [
            Vector((0.0, -sy * 0.5, 0.0)),
            Vector((sx * 0.5, 0.0, fold * sy)),
            Vector((0.0, sy * 0.5, 0.02 * sy)),
            Vector((-sx * 0.5, 0.0, fold * sy)),
        ]
        vs = [bm.verts.new(c + m @ p) for p in local_pts]
        try:
            f = bm.faces.new(vs)
            f.material_index = mat_idx
        except ValueError:
            pass


def _build_tree_mesh(name, species, bark_mat, leaf_mat, seed):
    rng = random.Random(seed)
    bm = bmesh.new()

    if species == "camphor":
        h, trunk_h, r_base, n_limbs, spread, pitch0, n_fronds = 8.5, 2.9, 0.28, 5, 3.3, 0.72, 220
    elif species == "ginkgo":
        h, trunk_h, r_base, n_limbs, spread, pitch0, n_fronds = 9.0, 2.7, 0.24, 6, 2.1, 0.36, 200
    elif species == "sakura":
        h, trunk_h, r_base, n_limbs, spread, pitch0, n_fronds = 6.2, 1.8, 0.21, 5, 3.1, 0.92, 215
    elif species == "magnolia":
        h, trunk_h, r_base, n_limbs, spread, pitch0, n_fronds = 7.2, 2.3, 0.20, 5, 2.4, 0.52, 190
    else:  # willow
        h, trunk_h, r_base, n_limbs, spread, pitch0, n_fronds = 8.0, 2.7, 0.26, 5, 3.2, 0.78, 210

    # Tapered curving trunk with flared root collar
    lean_x, lean_y = rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22)
    t_pts = [
        (0.0, 0.0, -0.05),
        (lean_x * 0.15, lean_y * 0.15, trunk_h * 0.25),
        (lean_x * 0.55, lean_y * 0.55, trunk_h * 0.65),
        (lean_x, lean_y, trunk_h),
    ]
    t_rads = [r_base * 1.45, r_base * 0.95, r_base * 0.78, r_base * 0.62]
    _add_tapered_branch(bm, t_pts, t_rads, segs=6, mat_idx=0)

    tip_anchors = []
    for i in range(n_limbs):
        az = (2.0 * math.pi * i / n_limbs) + rng.uniform(-0.25, 0.25)
        pitch = pitch0 + rng.uniform(-0.14, 0.16)
        limb_len = (h - trunk_h) * rng.uniform(0.68, 0.92)
        dx, dy = math.cos(az), math.sin(az)
        p0 = Vector(t_pts[-1])
        p1 = p0 + Vector((dx * spread * 0.42, dy * spread * 0.42, limb_len * math.cos(pitch) * 0.52))
        p2 = p0 + Vector((dx * spread * rng.uniform(0.82, 1.08), dy * spread * rng.uniform(0.82, 1.08),
                           limb_len * math.cos(pitch * 0.85)))
        _add_tapered_branch(bm, [p0, p1, p2], [r_base * 0.45, r_base * 0.25, 0.055], segs=5, mat_idx=0)
        tip_anchors.append((p2, 1.25))

        # Secondary twigs per limb
        for s_i in (-1, 1):
            az2 = az + s_i * rng.uniform(0.38, 0.68)
            t_start = p1.lerp(p2, rng.uniform(0.25, 0.65))
            t_end = t_start + Vector((
                math.cos(az2) * spread * rng.uniform(0.36, 0.56),
                math.sin(az2) * spread * rng.uniform(0.36, 0.56),
                limb_len * rng.uniform(0.22, 0.44),
            ))
            if species == "ginkgo":
                t_end.z += 0.95
            _add_tapered_branch(bm, [t_start, (t_start + t_end) * 0.5 + Vector((0, 0, 0.18)), t_end],
                                [0.09, 0.055, 0.028], segs=4, mat_idx=0)
            tip_anchors.append((t_end, 1.05))

    if species in ("camphor", "ginkgo"):
        crown_top = Vector((lean_x * 0.8, lean_y * 0.8, h * (0.94 if species == "ginkgo" else 0.88)))
        _add_tapered_branch(bm, [Vector(t_pts[-1]), crown_top], [r_base * 0.36, 0.04], segs=5, mat_idx=0)
        tip_anchors.append((crown_top, 1.35))

    if species == "willow":
        # Cascading weeping frond chains hanging down around outer arching crown
        n_strands = 42
        for k in range(n_strands):
            anchor, rad = tip_anchors[k % len(tip_anchors)]
            ang = rng.uniform(0, 2.0 * math.pi)
            r_off = rng.uniform(0.25, rad * 1.15)
            top = anchor + Vector((math.cos(ang) * r_off, math.sin(ang) * r_off, rng.uniform(-0.15, 0.45)))
            drop = rng.uniform(2.2, max(2.4, top.z - 1.35))
            n_seg = 5
            for seg in range(n_seg):
                pos = top + Vector((math.cos(ang) * 0.06 * seg, math.sin(ang) * 0.06 * seg, -(seg + 0.5) * (drop / n_seg)))
                rot_m = (Matrix.Rotation(ang, 3, "Z")
                         @ Matrix.Rotation(math.pi * 0.46 + rng.uniform(-0.12, 0.12), 3, "X")
                         @ Matrix.Rotation(rng.uniform(-0.3, 0.3), 3, "Y"))
                _add_leaf_frond(bm, pos, rot_m, sx=0.34, sy=drop / n_seg * 1.25, fold=0.06, mat_idx=1, crossed=True)
    else:
        for k in range(n_fronds):
            anchor, rad = tip_anchors[k % len(tip_anchors)]
            u = rng.random() ** 0.55
            theta = rng.uniform(0, 2.0 * math.pi)
            phi = rng.uniform(-0.55, 0.95)
            z_mul = 0.58 if species == "sakura" else (1.15 if species == "ginkgo" else 0.78)
            pos = anchor + Vector((
                math.cos(theta) * math.cos(phi) * rad * u,
                math.sin(theta) * math.cos(phi) * rad * u,
                math.sin(phi) * rad * u * z_mul,
            ))
            pos.z = max(trunk_h * 0.85, min(h + 0.35, pos.z))
            rot_m = (Matrix.Rotation(rng.uniform(0, 2.0 * math.pi), 3, "Z")
                     @ Matrix.Rotation(rng.uniform(-0.68, 0.68), 3, "X")
                     @ Matrix.Rotation(rng.uniform(-0.55, 0.55), 3, "Y"))
            fscale = rng.uniform(0.62, 0.98) * (0.85 if species == "magnolia" else 1.0)
            _add_leaf_frond(bm, pos, rot_m, sx=0.68 * fscale, sy=0.88 * fscale, fold=0.14, mat_idx=1, crossed=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(leaf_mat)
    return me


def _build_shrub_mesh(name, bark_mat, leaf_a, leaf_b=None, w=0.62, h=0.82, n_fronds=46, seed=99):
    rng = random.Random(seed)
    bm = bmesh.new()
    for s in range(4):
        az = s * math.pi * 0.5 + rng.uniform(-0.3, 0.3)
        _add_tapered_branch(
            bm, [(0, 0, -0.02), (math.cos(az) * w * 0.35, math.sin(az) * w * 0.35, h * 0.55)],
            [0.035, 0.015], segs=4, mat_idx=0,
        )
    for k in range(n_fronds):
        r = w * (rng.random() ** 0.5)
        ang = rng.uniform(0, 2.0 * math.pi)
        z = rng.uniform(0.14, h)
        pos = Vector((math.cos(ang) * r * (1.0 - 0.35 * (z / h)), math.sin(ang) * r * (1.0 - 0.35 * (z / h)), z))
        rot_m = (Matrix.Rotation(rng.uniform(0, 2.0 * math.pi), 3, "Z")
                 @ Matrix.Rotation(rng.uniform(-0.75, 0.75), 3, "X"))
        mi = 2 if (leaf_b is not None and (z > h * 0.58 or k % 3 == 0)) else 1
        _add_leaf_frond(bm, pos, rot_m, sx=rng.uniform(0.28, 0.42), sy=rng.uniform(0.36, 0.52), fold=0.14, mat_idx=mi, crossed=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(leaf_a)
    if leaf_b is not None:
        me.materials.append(leaf_b)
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
    px, py = x1 + t * dx, y1 + t * dy
    return (x - px) ** 2 + (y - py) ** 2


class _SpatialFilter:
    def __init__(self, osm_data):
        self.polys = []  # (minx, maxx, miny, maxy, pts, tree_margin, shrub_margin)
        self.segs = []   # (minx, maxx, miny, maxy, x1, y1, x2, y2, tree_r2, shrub_r2)

        def add_poly(raw_pts, tm, sm):
            pts = poly_osm_to_bl(raw_pts)
            if len(pts) < 3:
                return
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.polys.append((min(xs), max(xs), min(ys), max(ys), pts, tm, sm))

        for key in ("campusBuildings", "shuiyunshu3Buildings", "shuiyunshu3", "shuiyunshu3Retail",
                    "shuiyunshu2Buildings", "contextBuildings"):
            items = osm_data.get(key)
            if isinstance(items, list):
                for b in items:
                    if isinstance(b, dict) and "points" in b:
                        add_poly(b["points"], 2.3, 0.9)
        for rel in osm_data.get("campusRelations", []):
            if rel.get("id") != 15034904:
                for outer in rel.get("outers", []):
                    add_poly(outer, 1.8, 0.8)
        for p in osm_data.get("pitches", []):
            add_poly(p.get("points", []), 1.8, 0.8)
        for w in osm_data.get("water", []):
            add_poly(w.get("points", []), 1.6, 0.9)

        def add_polyline(pts, tr, sr):
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                self.segs.append((min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2), x1, y1, x2, y2, tr * tr, sr * sr))

        for r in osm_data.get("campusRoads", []):
            add_polyline(poly_osm_to_bl(r.get("points", [])), 3.3, 2.3)
        for r in osm_data.get("roads", []):
            add_polyline(poly_osm_to_bl(r.get("points", [])), 6.2, 4.6)
        for path in [
            [(-328.0, -118.0), (-348.0, -120.0), (-372.0, -124.0), (-405.0, -126.0), (-436.0, -126.0), (-472.0, -118.0), (-485.8, -110.0)],
            [(-372.0, -124.0), (-405.0, -96.0), (-420.0, -76.0)],
            [(-436.0, -126.0), (-450.0, -100.0), (-488.0, -84.0)],
            [(-490.0, -106.0), (-535.0, -114.0), (-555.0, -98.0)],
            [(-436.0, -126.0), (-415.0, -155.0), (-402.0, -196.0)],
            [(-472.0, -118.0), (-468.0, -155.0), (-460.0, -208.0)],
            [(-486.0, -114.0), (-524.0, -148.0), (-518.0, -216.0)],
        ]:
            add_polyline(path, 2.2, 1.5)

    def blocked(self, x, y, is_shrub=False):
        if -15.0 <= x <= 75.0 and -205.0 <= y <= -140.0:
            return True
        if -15.0 <= x <= 55.0 and -120.0 <= y <= -45.0:
            return True
        if -283.0 <= x <= -264.0 and -350.0 <= y <= 300.0:
            return True
        if -355.0 <= x <= -290.0 and -135.0 <= y <= -102.0:
            return True
        if -498.0 <= x <= -455.0 and -125.0 <= y <= -95.0:
            return True
        if math.hypot(x + 227.4, y + 68.6) < 15.0:
            return True
        if -298.0 <= x <= -284.0 and -255.0 <= y <= -132.0:
            return True

        for minx, maxx, miny, maxy, pts, tm, sm in self.polys:
            m = sm if is_shrub else tm
            if x < minx - m or x > maxx + m or y < miny - m or y > maxy + m:
                continue
            if _point_in_poly(x, y, pts):
                return True
            m2 = m * m
            n = len(pts)
            for i in range(n):
                if _dist_seg_sq(x, y, pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1]) < m2:
                    return True

        for minx, maxx, miny, maxy, x1, y1, x2, y2, tr2, sr2 in self.segs:
            r_pad = 2.5 if is_shrub else 6.5
            if x < minx - r_pad or x > maxx + r_pad or y < miny - r_pad or y > maxy + r_pad:
                continue
            if _dist_seg_sq(x, y, x1, y1, x2, y2) < (sr2 if is_shrub else tr2):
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
    """Creates 5 botanical 3D tree + 2 shrub prototypes and instances them cleanly into Botanical_Foliage."""
    col = get_collection("Botanical_Foliage")
    bark_mat = mats.get("tree_bark") or mats["bark_dark"]
    mag_mat = _ensure_leaf_magnolia(mats)
    rng = random.Random(2026)

    protos = {
        "Tree_Camphor": _build_tree_mesh("Proto_Tree_Camphor", "camphor", bark_mat, mats["leaf_camphor"], 11),
        "Tree_Ginkgo": _build_tree_mesh("Proto_Tree_Ginkgo", "ginkgo", bark_mat, mats["leaf_ginkgo"], 22),
        "Tree_Sakura": _build_tree_mesh("Proto_Tree_Sakura", "sakura", bark_mat, mats["leaf_sakura"], 33),
        "Tree_Magnolia": _build_tree_mesh("Proto_Tree_Magnolia", "magnolia", bark_mat, mag_mat, 44),
        "Tree_Willow": _build_tree_mesh("Proto_Tree_Willow", "willow", bark_mat, mats["leaf_camphor"], 55),
        "Shrub_Boxwood": _build_shrub_mesh("Proto_Shrub_Boxwood", bark_mat, mats["leaf_camphor"], None, 0.62, 0.80, 44, 66),
        "Ornamental_Bush": _build_shrub_mesh("Proto_Ornamental_Bush", bark_mat, mats["leaf_camphor"], mats["leaf_sakura"], 0.68, 0.92, 48, 77),
    }

    flt = _SpatialFilter(osm_data)
    placed_trees, placed_shrubs = [], []
    counts = {k: 0 for k in protos}

    def place(key, x, y, is_shrub=False, min_gap=4.4):
        if flt.blocked(x, y, is_shrub=is_shrub):
            return False
        pts_list = placed_shrubs if is_shrub else placed_trees
        g2 = min_gap * min_gap
        for px, py in pts_list:
            if (x - px) ** 2 + (y - py) ** 2 < g2:
                return False
        counts[key] += 1
        obj = bpy.data.objects.new(f"{key}_{counts[key]:03d}", protos[key])
        s = rng.uniform(0.85, 1.18) if not is_shrub else rng.uniform(0.82, 1.22)
        obj.location = (x, y, 0.0)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        obj.scale = (s, s, s * rng.uniform(0.95, 1.06))
        col.objects.link(obj)
        pts_list.append((x, y))
        return True

    # 1. Campus roads (±4.8m offset, species matched to road name)
    for r in osm_data.get("campusRoads", []):
        nm = r.get("name", "")
        if "银杏" in nm:
            sp, step = "Tree_Ginkgo", 13.5
        elif "樱花" in nm:
            sp, step = "Tree_Sakura", 16.0
        elif "玉兰" in nm:
            sp, step = "Tree_Magnolia", 24.0
        elif "香樟" in nm or "迎宾" in nm:
            sp, step = "Tree_Camphor", 16.5
        else:
            continue
        for x, y, ux, uy in _resample(poly_osm_to_bl(r.get("points", [])), step):
            nx, ny = -uy, ux
            for sgn in (-4.8, 4.8):
                place(sp, x + nx * sgn, y + ny * sgn, min_gap=5.2)

    for tr in osm_data.get("treeRows", []):
        for x, y, _, _ in _resample(poly_osm_to_bl(tr.get("points", [])), 8.5):
            place("Tree_Ginkgo", x, y, min_gap=4.2)

    # 2. Lakeside Willows & Sakura around 学海 (789820672), 1123911330, and southwest lake (1123911270)
    for w in osm_data.get("water", []):
        if w.get("id") not in (789820672, 1123911270, 1123911330):
            continue
        pts = ensure_ccw(poly_osm_to_bl(w.get("points", [])))
        for idx, (x, y, ux, uy) in enumerate(_resample(pts + [pts[0]], 8.5)):
            nx, ny = uy, -ux  # Outward normal for CCW polygon
            sp = "Tree_Sakura" if idx % 3 == 2 else "Tree_Willow"
            place(sp, x + nx * 2.5, y + ny * 2.5, min_gap=4.6)
            if idx % 2 == 0:
                place("Ornamental_Bush" if idx % 4 else "Shrub_Boxwood", x + nx * 1.9 + ux * 3.0, y + ny * 1.9 + uy * 3.0, is_shrub=True, min_gap=2.2)

    # 3. Street trees: 鱼梁坪大道 (x=-258, -288) & 环城南路 (y=-214, -188)
    for y in range(-246, 128, 16):
        if -142 <= y <= -98 or -85 <= y <= -52:
            continue
        for x in (-258.0, -288.0):
            place("Tree_Camphor", x, float(y), min_gap=5.5)
    for x in range(-226, 256, 16):
        if -16 <= x <= 76:
            continue
        for y in (-214.0, -188.0):
            place("Tree_Camphor", float(x), y, min_gap=5.5)

    # 4. Shuiyunshu Phase 3 courtyard grove, mirror pool perimeter & 桃李亭
    sys_area = poly_osm_to_bl(osm_data.get("areas", {}).get("shuiyunshu3", {}).get("points", []))
    sys_species = ["Tree_Magnolia", "Tree_Sakura", "Tree_Camphor", "Tree_Ginkgo"]
    for idx, (px, py) in enumerate([
        (-448, -110), (-454, -103), (-464, -101), (-476, -101), (-488, -102),
        (-498, -112), (-492, -122), (-478, -125), (-462, -125), (-452, -120),
    ]):
        place("Shrub_Boxwood" if idx % 2 == 0 else "Ornamental_Bush", px, py, is_shrub=True, min_gap=2.0)

    if sys_area:
        xs = [p[0] for p in sys_area]
        ys = [p[1] for p in sys_area]
        gx, k = min(xs) + 10.0, 0
        while gx <= max(xs) - 10.0:
            gy = min(ys) + 10.0
            while gy <= max(ys) - 10.0:
                jx, jy = gx + rng.uniform(-3.2, 3.2), gy + rng.uniform(-3.2, 3.2)
                if _point_in_poly(jx, jy, sys_area):
                    if k % 2 == 0:
                        place(sys_species[(k // 2) % 4], jx, jy, min_gap=7.5)
                    else:
                        place("Shrub_Boxwood" if k % 3 else "Ornamental_Bush", jx, jy, is_shrub=True, min_gap=3.5)
                k += 1
                gy += 15.0
            gx += 15.0

    # 5. Campus parks (tuozhanPark, baiguoGarden, southWestPark) & Zhishan flowerbeds
    park_species = ["Tree_Camphor", "Tree_Ginkgo", "Tree_Magnolia", "Tree_Sakura"]
    for pk in ("tuozhanPark", "baiguoGarden", "southWestPark"):
        p_pts = poly_osm_to_bl(osm_data.get("areas", {}).get(pk, {}).get("points", []))
        if len(p_pts) < 3:
            continue
        xs = [p[0] for p in p_pts]
        ys = [p[1] for p in p_pts]
        gx, k = min(xs) + 5.0, 0
        while gx <= max(xs) - 5.0:
            gy = min(ys) + 5.0
            while gy <= max(ys) - 5.0:
                jx, jy = gx + rng.uniform(-3.5, 3.5), gy + rng.uniform(-3.5, 3.5)
                if _point_in_poly(jx, jy, p_pts):
                    place(park_species[k % 4], jx, jy, min_gap=7.5)
                    if k % 2 == 0:
                        place("Shrub_Boxwood" if k % 4 else "Ornamental_Bush", jx + 2.2, jy - 1.8, is_shrub=True, min_gap=3.0)
                k += 1
                gy += 15.0
            gx += 15.0

    # Zhishan Plaza flowerbed shrubs & South Gate outer flanking trees
    zhishan = next((r for r in osm_data.get("campusRelations", []) if r.get("id") == 15034904), None)
    if zhishan:
        for idx, inner in enumerate(zhishan.get("inners", [])):
            ipts = poly_osm_to_bl(inner)
            for s_i, (sx, sy, _, _) in enumerate(_resample(ipts + [ipts[0]], 6.8)):
                place("Ornamental_Bush" if (idx + s_i) % 2 == 0 else "Shrub_Boxwood", sx, sy, is_shrub=True, min_gap=2.6)
    for fx in (-24.0, -34.0, 82.0, 92.0):
        for fy in (-182.0, -166.0, -150.0):
            place("Tree_Ginkgo" if fy > -168 else "Tree_Camphor", fx, fy, min_gap=5.5)

    total_trees = sum(counts[k] for k in ("Tree_Camphor", "Tree_Ginkgo", "Tree_Sakura", "Tree_Magnolia", "Tree_Willow"))
    total_shrubs = counts["Shrub_Boxwood"] + counts["Ornamental_Bush"]
    return {"collection": col.name, "trees": total_trees, "shrubs": total_shrubs, "counts": counts}
