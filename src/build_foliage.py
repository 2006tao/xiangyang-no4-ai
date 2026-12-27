"""1:1 Photorealistic Alpha-Cutout Botanical Foliage Builder for Xiangyang No.4 & Shuiyunshu.

Builds 5 reusable UV-mapped alpha-cutout multi-leaf tree prototypes (Camphor, Ginkgo, Sakura,
Magnolia, Willow), 4 leafy shrub/topiary prototypes (Boxwood, Ornamental Bush, Topiary Sphere,
Purple Photinia Shrub), plus 3D tufted grass clumps, sculpted 3D tulip beds, lakeside reed clumps,
and fallen autumn ginkgo/sakura leaves, instanced cleanly via bpy.data.objects.new with strict
2D spatial exclusion filtering.
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix

from geom import poly_osm_to_bl, ensure_ccw, get_collection, finish_bmesh_object

_UV_QUAD = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


def _add_tapered_branch(bm, pts, radii, segs=6, mat_idx=0, cap_end=True):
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
    if cap_end:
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


def _build_tree_mesh(name, species, bark_mat, spray_mat, seed, whitewash_mat=None):
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    cfg = {
        "camphor":  (9.4, 2.65, 0.30, 8, 4.10, 0.80, 260, (1.18, 1.62), (1.28, 1.72)),
        "ginkgo":   (10.2, 2.55, 0.27, 8, 2.95, 0.48, 245, (1.12, 1.52), (1.24, 1.66)),
        "sakura":   (6.5, 1.85, 0.22, 6, 3.25, 0.88, 200, (1.02, 1.44), (1.18, 1.58)),
        "magnolia": (7.6, 2.20, 0.22, 6, 2.65, 0.56, 190, (1.00, 1.38), (1.18, 1.54)),
        "willow":   (8.1, 2.60, 0.26, 6, 3.20, 0.78, 130, (0.95, 1.30), (1.15, 1.48)),
    }[species]
    h, trunk_h, r_base, n_limbs, spread, pitch0, n_cards, sx_rng, sy_rng = cfg

    lean_x, lean_y = rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22)
    if whitewash_mat is not None and trunk_h > 1.35:
        ww_h = 1.20
        u_mid = 0.55 / trunk_h
        u_ww = ww_h / trunk_h
        def _lean_xy(u):
            return (lean_x * (u ** 1.35), lean_y * (u ** 1.35))
        p_ww = (*_lean_xy(u_ww), ww_h)
        t_low = [
            (0.0, 0.0, -0.05),
            (*_lean_xy(u_mid), 0.55),
            p_ww,
        ]
        r_ww = r_base * 0.84
        _add_tapered_branch(bm, t_low, [r_base * 1.52, r_base * 0.96, r_ww], segs=8, mat_idx=2, cap_end=False)
        t_hi = [
            p_ww,
            (*_lean_xy(0.72), trunk_h * 0.72),
            (lean_x, lean_y, trunk_h),
        ]
        _add_tapered_branch(bm, t_hi, [r_ww, r_base * 0.74, r_base * 0.64], segs=8, mat_idx=0, cap_end=True)
        t_pts = t_low + t_hi[1:]
    else:
        t_pts = [
            (0.0, 0.0, -0.05),
            (lean_x * 0.15, lean_y * 0.15, trunk_h * 0.25),
            (lean_x * 0.55, lean_y * 0.55, trunk_h * 0.65),
            (lean_x, lean_y, trunk_h),
        ]
        _add_tapered_branch(bm, t_pts, [r_base * 1.48, r_base * 0.96, r_base * 0.78, r_base * 0.63], segs=7, mat_idx=0)

    tip_anchors = []
    for i in range(n_limbs):
        az = (2.0 * math.pi * i / n_limbs) + rng.uniform(-0.22, 0.22)
        pitch = pitch0 + rng.uniform(-0.14, 0.16)
        limb_len = (h - trunk_h) * rng.uniform(0.68, 0.94)
        dx, dy = math.cos(az), math.sin(az)
        p0 = Vector(t_pts[-1])
        p1 = p0 + Vector((dx * spread * 0.46, dy * spread * 0.46, limb_len * math.cos(pitch) * 0.50))
        p2 = p0 + Vector((dx * spread * rng.uniform(0.84, 1.12), dy * spread * rng.uniform(0.84, 1.12),
                           limb_len * math.cos(pitch * 0.84)))
        _add_tapered_branch(bm, [p0, p1, p2], [r_base * 0.48, r_base * 0.27, 0.06], segs=5, mat_idx=0)
        if species in ("camphor", "ginkgo"):
            tip_anchors.append((p1, 1.35))
        tip_anchors.append((p2, 1.50 if species in ("camphor", "ginkgo") else 1.35))

        for s_i in (-1, 1):
            az2 = az + s_i * rng.uniform(0.38, 0.72)
            t_start = p1.lerp(p2, rng.uniform(0.22, 0.62))
            t_end = t_start + Vector((
                math.cos(az2) * spread * rng.uniform(0.38, 0.60),
                math.sin(az2) * spread * rng.uniform(0.38, 0.60),
                limb_len * rng.uniform(0.20, 0.44),
            ))
            if species == "ginkgo":
                t_end.z += 0.95
            _add_tapered_branch(bm, [t_start, (t_start + t_end) * 0.5 + Vector((0, 0, 0.16)), t_end],
                                [0.095, 0.056, 0.028], segs=4, mat_idx=0)
            tip_anchors.append((t_end, 1.25 if species in ("camphor", "ginkgo") else 1.15))

    if species in ("camphor", "ginkgo"):
        crown_mid = Vector((lean_x * 0.9, lean_y * 0.9, trunk_h + (h - trunk_h) * 0.45))
        crown_top = Vector((lean_x * 0.8, lean_y * 0.8, h * (0.94 if species == "ginkgo" else 0.89)))
        _add_tapered_branch(bm, [Vector(t_pts[-1]), crown_mid, crown_top], [r_base * 0.40, r_base * 0.22, 0.045], segs=5, mat_idx=0)
        tip_anchors.append((crown_mid, 1.55))
        tip_anchors.append((crown_top, 1.60))

    z_mul = 0.62 if species == "sakura" else (1.12 if species == "ginkgo" else 0.82)
    n_cards_full = int(n_cards * 1.35)
    for k in range(n_cards_full):
        anchor, rad = tip_anchors[k % len(tip_anchors)]
        u = rng.random() ** 0.55
        theta = rng.uniform(0.0, 2.0 * math.pi)
        phi = rng.uniform(-0.48, 0.95)
        pos = anchor + Vector((
            math.cos(theta) * math.cos(phi) * rad * u,
            math.sin(theta) * math.cos(phi) * rad * u,
            math.sin(phi) * rad * u * z_mul,
        ))
        pos.z = max(trunk_h * 0.86, min(h + 0.55, pos.z))
        # Orient spray outward/upward from crown center so stems point inward
        out_dir = Vector((pos.x - lean_x, pos.y - lean_y, max(0.35, pos.z - trunk_h * 0.85))).normalized()
        rot_m = (out_dir.to_track_quat("Z", "Y").to_matrix()
                 @ Matrix.Rotation(rng.uniform(-0.45, 0.45), 3, "X")
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Z"))
        _add_uv_spray_card(bm, uv_layer, pos, rot_m, rng.uniform(*sx_rng), rng.uniform(*sy_rng), mat_idx=1, crossed=True)

    if species == "willow":
        # 52 cascading vertical crossed UV-mapped spray_willow drapes hanging around the arching crown
        for k in range(52):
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
            _add_uv_spray_card(bm, uv_layer, center, rot_m, 0.78, sy, mat_idx=1, crossed=True, cup=0.05)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_mat)
    if whitewash_mat is not None:
        me.materials.append(whitewash_mat)

    # Apply spherical-outward custom vertex normals on leaf cards (mat_idx == 1) so sunlight wraps
    # naturally across the entire crown in BOTH Cycles & WebGL (Tsinghua tree quality — zero black cards!)
    crown_c = Vector((lean_x * 0.6, lean_y * 0.6, trunk_h + (h - trunk_h) * 0.38))
    loop_normals = []
    verts = me.vertices
    for poly in me.polygons:
        is_leaf = (poly.material_index == 1)
        for li in poly.loop_indices:
            v = verts[me.loops[li].vertex_index]
            if is_leaf:
                d = v.co - crown_c
                d.z += 0.65  # slight upward sky bias for luminous sunlit foliage
                if d.length > 1e-4:
                    loop_normals.append(d.normalized())
                else:
                    loop_normals.append(Vector((0.0, 0.0, 1.0)))
            else:
                loop_normals.append(v.normal)
    try:
        me.normals_split_custom_set(loop_normals)
    except Exception:
        pass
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


def _add_rounded_leaf(bm, uv_layer, center, rot_mat, sx, sy, mat_idx=0, cup=0.018):
    """Single soft rounded-oval 8-vert (3-quad) cupped botanical leaf — zero sharp spikes."""
    c = Vector(center)
    hw, hl = sx * 0.5, sy * 0.5
    # 4 rows from rounded base -> lower belly -> upper belly -> rounded tip (3 smooth convex quads)
    profile = (
        (-0.46, -hl * 0.94, -cup * 0.35),
        (-0.96, -hl * 0.30,  cup * 0.55),
        (-0.92,  hl * 0.32,  cup * 0.65),
        (-0.42,  hl * 0.94, -cup * 0.25),
    )
    rows = []
    for wf, ly, cz in profile:
        xl = hw * wf
        xr = -xl
        v_l = bm.verts.new(c + rot_mat @ Vector((xl, cz, ly)))
        v_r = bm.verts.new(c + rot_mat @ Vector((xr, cz, ly)))
        rows.append((v_l, v_r))
    for i in range(3):
        l0, r0 = rows[i]
        l1, r1 = rows[i + 1]
        v0, v1 = i / 3.0, (i + 1) / 3.0
        try:
            f = bm.faces.new((l0, l1, r1, r0))
            f.material_index = mat_idx
            f.smooth = True
            for loop, uv in zip(f.loops, ((0.0, v0), (0.0, v1), (1.0, v1), (1.0, v0))):
                loop[uv_layer].uv = uv
        except ValueError:
            pass


def _add_uv_leaf_card(bm, uv_layer, center, rot_mat, sx, sy, mat_idx=1, crossed=True, cup=0.09):
    """Rounded cupped botanical leaf sprig (1 or 2 gently tilted leaves, replacing sharp diamonds)."""
    angles = (0.0, math.pi * 0.48) if crossed else (0.0,)
    cup_m = cup * sx * 0.22
    for yaw in angles:
        m = rot_mat @ Matrix.Rotation(yaw, 3, "Z")
        _add_rounded_leaf(bm, uv_layer, center, m, sx * 0.85, sy * 0.85, mat_idx=mat_idx, cup=cup_m)


def _build_topiary_sphere_mesh(name, bark_mat, spray_mat, radius=0.95, n_cards=85, seed=88):
    """Sculpted leafy evergreen topiary sphere: 85 outward-facing UV spray_camphor cards over bark stem."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    cz = radius * 0.80
    center = Vector((0.0, 0.0, cz))

    # Central woody stem + 3 short interior scaffold twigs
    _add_tapered_branch(bm, [(0.0, 0.0, -0.04), (0.0, 0.0, cz * 0.82)], [0.075, 0.036], segs=6, mat_idx=0)
    for s in range(3):
        az = s * (2.0 * math.pi / 3.0) + rng.uniform(-0.25, 0.25)
        _add_tapered_branch(
            bm,
            [(0.0, 0.0, cz * 0.42), (math.cos(az) * radius * 0.34, math.sin(az) * radius * 0.34, cz * 0.92)],
            [0.032, 0.015], segs=4, mat_idx=0,
        )

    golden = math.pi * (3.0 - math.sqrt(5.0))
    n_inner = 19
    n_outer = n_cards - n_inner
    for k in range(n_cards):
        if k < n_inner:
            t = (k + 0.5) / n_inner
            zu = -0.65 + 1.55 * t
            ang = k * golden * 1.7 + rng.uniform(-0.3, 0.3)
            rad = radius * rng.uniform(0.24, 0.44)
            sx, sy = rng.uniform(0.46, 0.56), rng.uniform(0.48, 0.58)
        else:
            j = k - n_inner
            t = (j + 0.5) / n_outer
            zu = -0.80 + 1.78 * t
            ang = j * golden + rng.uniform(-0.16, 0.16)
            rad = radius * rng.uniform(0.50, 0.71)
            sx, sy = rng.uniform(0.48, 0.60), rng.uniform(0.50, 0.64)
        zu = max(-0.92, min(0.99, zu + rng.uniform(-0.06, 0.06)))
        xy_r = math.sqrt(max(0.02, 1.0 - zu * zu))
        normal = Vector((math.cos(ang) * xy_r, math.sin(ang) * xy_r, zu * 0.92)).normalized()
        pos = center + Vector((normal.x * rad, normal.y * rad, normal.z * rad * 0.90))
        pos.z = max(0.20, pos.z)
        rot_m = (normal.to_track_quat("Z", "Y").to_matrix()
                 @ Matrix.Rotation(rng.uniform(-0.38, 0.38), 3, "X")
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Z"))
        _add_uv_spray_card(bm, uv_layer, pos, rot_m, sx, sy, mat_idx=1, crossed=True, cup=0.08)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_mat)
    return me


def _build_purple_shrub_mesh(name, bark_mat, purple_mat, radius=0.72, n_leaves=190, seed=91):
    """Lush rounded Photinia (红叶石楠) shrub: dense overlapping small rounded-oval burgundy leaves."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    cz = radius * 0.62
    center = Vector((0.0, 0.0, cz))

    _add_tapered_branch(bm, [(0.0, 0.0, -0.03), (0.0, 0.0, cz * 0.70)], [0.052, 0.024], segs=5, mat_idx=0)
    for s in range(4):
        az = s * math.pi * 0.5 + rng.uniform(-0.28, 0.28)
        _add_tapered_branch(
            bm,
            [(0.0, 0.0, cz * 0.28), (math.cos(az) * radius * 0.34, math.sin(az) * radius * 0.34, cz * 0.80)],
            [0.026, 0.012], segs=4, mat_idx=0,
        )

    # Compact dark interior core sphere tucked deep inside leaves so no hollow sky pokes through
    ret = bmesh.ops.create_icosphere(
        bm, subdivisions=2, radius=radius * 0.54,
        matrix=Matrix.Translation(center) @ Matrix.Diagonal((1.0, 1.0, 0.82, 1.0)),
    )
    vs_core = set(ret["verts"])
    for f in bm.faces:
        if all(v in vs_core for v in f.verts):
            f.material_index = 1
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    golden = math.pi * (3.0 - math.sqrt(5.0))
    for k in range(n_leaves):
        t = (k + 0.5) / n_leaves
        zu = -0.78 + 1.77 * t
        ang = k * golden + rng.uniform(-0.18, 0.18)
        shell = 0.62 if (k % 5 == 0) else (0.72 if (k % 2 == 0) else 0.82)
        rad = radius * shell * rng.uniform(0.92, 1.06)
        zu_c = max(-0.88, min(0.99, zu + rng.uniform(-0.05, 0.05)))
        xy_r = math.sqrt(max(0.02, 1.0 - zu_c * zu_c))
        normal = Vector((math.cos(ang) * xy_r, math.sin(ang) * xy_r, zu_c * 0.90)).normalized()
        pos = center + Vector((normal.x * rad, normal.y * rad, normal.z * rad * 0.82))
        pos.z = max(0.06, pos.z)
        # Shingle leaves gently tangent to the shrub dome (no wild vertical origami spikes!)
        rot_m = (normal.to_track_quat("Y", "Z").to_matrix()
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Y")
                 @ Matrix.Rotation(rng.uniform(-0.42, 0.42), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.28, 0.28), 3, "Z"))
        sx = rng.uniform(0.11, 0.16)
        sy = rng.uniform(0.14, 0.21)
        _add_rounded_leaf(bm, uv_layer, pos, rot_m, sx, sy, mat_idx=1, cup=0.018)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(purple_mat)
    return me


def _build_hedge_pillow_mesh(name, mat, w=1.18, h=0.40, n_leaves=230, seed=112):
    """Velvety Chinese campus trimmed hedge mound: 230 tiny rounded-oval overlapping leaves over a soft dome core."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    rx_max, ry_max = w * 0.50, w * 0.50

    # Soft flattened hemisphere core tucked ~0.04m beneath leaves so zero hollow gaps show in bright sun
    core_rx = rx_max * 0.84
    core_rz = h * 0.78
    ret = bmesh.ops.create_uvsphere(
        bm, u_segments=14, v_segments=7, radius=1.0,
        matrix=Matrix.Translation((0.0, 0.0, h * 0.14)) @ Matrix.Diagonal((core_rx, core_rx, core_rz, 1.0)),
    )
    vs_core = set(ret["verts"])
    del_vs = [v for v in vs_core if v.co.z < -0.06]
    if del_vs:
        bmesh.ops.delete(bm, geom=del_vs, context="VERTS")
    for f in bm.faces:
        f.material_index = 0
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    golden = math.pi * (3.0 - math.sqrt(5.0))
    for k in range(n_leaves):
        t = (k + 0.5) / n_leaves
        # Distribute densely across upper dome & draped outer shoulders (cos-weighted hemisphere)
        zu = -0.10 + 1.09 * (t ** 0.88)
        zu = max(-0.12, min(0.995, zu + rng.uniform(-0.04, 0.04)))
        ang = k * golden + rng.uniform(-0.20, 0.20)
        xy_r = math.sqrt(max(0.01, 1.0 - zu * zu))
        shell = 0.90 if (k % 4 == 0) else (0.98 if (k % 2 == 0) else 1.06)
        px = math.cos(ang) * xy_r * rx_max * shell * rng.uniform(0.94, 1.04)
        py = math.sin(ang) * xy_r * ry_max * shell * rng.uniform(0.94, 1.04)
        pz = h * (0.14 + 0.88 * max(0.0, zu)) * rng.uniform(0.93, 1.05) + rng.uniform(-0.015, 0.025)
        if zu < 0.05:
            pz = max(-0.04, pz - 0.05)
        out_dir = Vector((px / max(0.05, rx_max), py / max(0.05, ry_max), max(0.18, zu * 1.15))).normalized()
        # Orient rounded leaf face mostly along dome normal (gentle organic ruffle, NOT vertical blades!)
        rot_m = (out_dir.to_track_quat("Y", "Z").to_matrix()
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Y")
                 @ Matrix.Rotation(rng.uniform(-0.38, 0.38), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.28, 0.28), 3, "Z"))
        sx = rng.uniform(0.095, 0.145)
        sy = rng.uniform(0.125, 0.185)
        _add_rounded_leaf(bm, uv_layer, (px, py, pz), rot_m, sx, sy, mat_idx=0, cup=0.016)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return me


def _build_hedge_tuft_green_mesh(name, olive_mat, w=1.22, h=0.40, n_leaves=230, seed=112):
    """Soft dense rounded-leaf olive boxwood (冬青) hedge pillow."""
    return _build_hedge_pillow_mesh(name, olive_mat, w=w, h=h, n_leaves=n_leaves, seed=seed)


def _build_hedge_tuft_purple_mesh(name, purple_mat, w=1.18, h=0.40, n_leaves=230, seed=118):
    """Soft dense rounded-leaf burgundy Photinia (红叶石楠) hedge pillow."""
    return _build_hedge_pillow_mesh(name, purple_mat, w=w, h=h, n_leaves=n_leaves, seed=seed)


def _build_grass_tuft_mesh(name, grass_mat, seed=108):
    """3 intersecting vertical-tilted UV-mapped quads (h=0.20..0.26m) blending seamlessly into lawn."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for i in range(3):
        w = rng.uniform(0.56, 0.64)
        h = rng.uniform(0.20, 0.26)
        yaw = i * (math.pi / 3.0) + rng.uniform(-0.14, 0.14)
        tilt = rng.uniform(0.10, 0.22) * (1 if i % 2 == 0 else -1)
        rot_m = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(tilt, 3, "X")
        pos = Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), h * 0.44))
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


_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG = 20.83, -106.08, 0.142
_GATE_OX, _GATE_OY, _GATE_ANG = 31.0, -176.0, 0.1348


def _l2w(cx, cy, rot_z, lx, ly):
    c, s = math.cos(rot_z), math.sin(rot_z)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _w2l(cx, cy, rot_z, wx, wy):
    dx, dy = wx - cx, wy - cy
    c, s = math.cos(rot_z), math.sin(rot_z)
    return (dx * c + dy * s, -dx * s + dy * c)


def _in_phase1_plaza_exclusion(x, y):
    """Exact Phase-1 exclusions for Circular 校徽 Ring Plaza, 至善广场, South Gate forecourt & parking."""
    # Circular 校徽 Ring Plaza & central island (curated Ring 3 topiaries use skip_filter=True)
    if math.hypot(x - _PLAZA_OX, y - _PLAZA_OY) <= 26.8:
        return True
    # Central 至善广场 stone rectangle (+ south throat, north landing apron, and E/W paved promenades)
    lx, ly = _w2l(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, x, y)
    if -20.5 <= lx <= 20.5 and 14.0 <= ly <= 114.0:
        return True
    if -22.2 <= lx <= 22.2 and 92.0 <= ly <= 117.5:
        return True
    if -21.5 <= lx <= 21.5 and -49.5 <= ly <= -18.0:
        return True
    if 20.0 <= abs(lx) <= 35.2 and 20.5 <= ly <= 116.5:
        return True
    # South Gate stone forecourt (aligned to gate angle; also covers Open Book footprint)
    gx, gy = _w2l(_GATE_OX, _GATE_OY, _GATE_ANG, x, y)
    if -54.0 <= gx <= 54.0 and -20.0 <= gy <= 20.0:
        return True
    # West-side paved visitor parking lot
    if -54.0 <= x <= -17.0 and -194.0 <= y <= -162.0:
        return True
    return False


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
        # Keep the 3 north-of-gym basketball courts & table-tennis zone apron 100% free of trees/shrubs/grass!
        gx_f, gy_f, gang_f = -182.0, -16.0, 0.143
        ca_f, sa_f = math.cos(gang_f), math.sin(gang_f)
        gym_court_rect = []
        for lx_f, ly_f in ((-11.5, 16.5), (41.0, 16.5), (41.0, 52.5), (-11.5, 52.5)):
            wx = gx_f + lx_f * ca_f - ly_f * sa_f
            wy = gy_f + lx_f * sa_f + ly_f * ca_f
            gym_court_rect.append([wx, -wy])
        add_poly(gym_court_rect, 2.0, 1.0, 0.6)
        # Keep 百味轩 & 思味轩 south entrance plazas clear of shrubs
        for ecx, ecy, hw, hd in ((28.0, 189.2, 14.5, 4.5), (77.2, 204.2, 11.5, 4.5)):
            add_poly([[ecx - hw, -(ecy - hd)], [ecx + hw, -(ecy - hd)], [ecx + hw, -(ecy + hd)], [ecx - hw, -(ecy + hd)]], 1.6, 1.0, 0.6)
        for trk in osm_data.get("tracks", []):
            if len(trk.get("points", [])) >= 6:
                add_poly(trk.get("points", []), 2.2, 1.0, 0.5)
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
            hw = r.get("highway", "")
            if hw == "trunk":
                tr, sr, gr = 11.0, 9.5, 9.5
            elif hw in ("secondary", "secondary_link"):
                tr, sr, gr = 7.0, 6.0, 6.2
            else:
                tr, sr, gr = 6.2, 4.6, 5.2
            add_polyline(poly_osm_to_bl(r.get("points", [])), tr, sr, gr)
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
        # Stage-2 & Official-Map continuous campus roads (East Rotunda, West Parking, 聚智路北段, 沐阳路, 拓末路, 食堂前大道)
        for loop_path in (
            [(79.5, -156.0), (88.0, -152.0), (95.5, -145.0), (100.5, -136.5), (107.0, -130.5), (116.5, -127.6), (126.47, -126.21)],
            [(81.5, -169.0), (96.0, -171.2), (114.02, -173.98)],
            [(-64.42, -196.60), (-56.0, -195.8), (-44.0, -195.7), (-31.0, -195.6), (-17.8, -195.4)],
            [(-64.42, -196.60), (-59.5, -192.5), (-56.6, -186.0), (-56.4, -176.0), (-56.4, -166.0), (-56.2, -158.0), (-55.5, -152.1)],
            [(-125.4, 58.9), (-132.0, 92.0), (-138.8, 134.0), (-145.8, 180.0), (-151.5, 222.0), (-153.5, 236.0)],
            [(-153.5, 236.0), (-110.0, 242.5), (-48.0, 251.5), (18.0, 261.2), (76.0, 269.6), (145.0, 279.6), (205.0, 288.0), (246.0, 293.0)],
            [(166.9, 70.4), (208.0, 76.5), (252.0, 84.0), (260.0, 102.0), (255.0, 165.0), (250.0, 235.0), (246.0, 293.0)],
            [(-12.0, 168.0), (22.0, 173.5), (62.0, 180.0), (104.0, 187.5)],
        ):
            add_polyline(loop_path, 5.2, 4.4, 4.6)
        # Keep small bridges, store back walkways & canteen back doors 100% clear of trees/shrubs/tufts
        for entry_walk in (
            [(-20.0, 193.9), (-11.5, 195.2)],   # Boys' store front bridge
            [(-47.7, 194.4), (-49.3, 206.0)],   # Boys' store north back walkway
            [(-11.0, 206.8), ( -6.2, 207.6)],   # 百味轩 west back door walkway
            [(102.5, 192.4), (111.1, 193.7)],   # Girls' store front bridge
            [(137.3, 202.8), (135.4, 215.8)],   # Girls' store north back walkway
            [( 90.6, 221.8), ( 98.2, 222.9)],   # 思味轩 east dorm-side door walkway
        ):
            add_polyline(entry_walk, 4.5, 3.8, 3.6)

    def blocked(self, x, y, is_shrub=False, mode=None):
        m_type = mode or ("shrub" if is_shrub else "tree")
        if _in_phase1_plaza_exclusion(x, y):
            return True
        if m_type != "ground":
            if -15.0 <= x <= 75.0 and -205.0 <= y <= -140.0:
                return True
            if math.hypot(x + 446.5, y + 109.5) < 5.0:
                return True
        else:
            if math.hypot(x - 31.74, y + 179.70) < 7.8:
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
        r_pad = 10.0 if m_type in ("shrub", "ground") else 11.5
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


def build_foliage(osm_data, mats, *, daytime):
    """Creates 5 alpha-cutout trees, 4 shrubs/topiaries, 2 leafy hedge tufts, grass tufts, tulip beds, reeds & fallen leaves."""
    col = get_collection("Botanical_Foliage")
    bark_mat = mats.get("tree_bark") or mats["bark_dark"]
    ww_mat = mats.get("white_marble")
    rng = random.Random(2026)

    mulch_mat = mats.get("garden_mulch", mats.get("soil_dark", mats["asphalt_worn"]))
    olive_mat = mats.get("hedge_olive", mats["leaf_shrub"])
    bm_mulch = bmesh.new()

    def _add_mulch_mound(cx, cy, rx, ry, z_base=0.022, height=0.044, rot_z=0.0, segs=12, check_flt=True):
        """Adds a low softly domed organic dark soil/mulch bed, skipped if any rim point is blocked."""
        ca, sa = math.cos(rot_z), math.sin(rot_z)
        if check_flt:
            for k in range(8):
                a = (2.0 * math.pi * k) / 8.0
                lx, ly = math.cos(a) * rx, math.sin(a) * ry
                wx, wy = cx + lx * ca - ly * sa, cy + lx * sa + ly * ca
                if flt.blocked(wx, wy, mode="ground"):
                    return False
        rim = []
        inner = []
        for k in range(segs):
            a = (2.0 * math.pi * k) / segs
            for arr, sc, zz in ((rim, 1.0, z_base), (inner, 0.62, z_base + height * 0.72)):
                lx, ly = math.cos(a) * rx * sc, math.sin(a) * ry * sc
                arr.append(bm_mulch.verts.new((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, zz)))
        vc = bm_mulch.verts.new((cx, cy, z_base + height))
        for k in range(segs):
            kn = (k + 1) % segs
            for fv in ((rim[k], rim[kn], inner[kn], inner[k]), (inner[k], inner[kn], vc)):
                try:
                    f = bm_mulch.faces.new(fv)
                    f.material_index = 0
                    f.smooth = True
                except ValueError:
                    pass
        return True

    protos = {
        "Tree_Camphor":      _build_tree_mesh("Proto_Tree_Camphor", "camphor", bark_mat, mats["spray_camphor"], 11, whitewash_mat=ww_mat),
        "Tree_Ginkgo":       _build_tree_mesh("Proto_Tree_Ginkgo", "ginkgo", bark_mat, mats["spray_ginkgo"], 22, whitewash_mat=ww_mat),
        "Tree_Sakura":       _build_tree_mesh("Proto_Tree_Sakura", "sakura", bark_mat, mats["spray_sakura"], 33),
        "Tree_Magnolia":     _build_tree_mesh("Proto_Tree_Magnolia", "magnolia", bark_mat, mats["spray_magnolia"], 44),
        "Tree_Willow":       _build_tree_mesh("Proto_Tree_Willow", "willow", bark_mat, mats["spray_willow"], 55),
        "Shrub_Boxwood":     _build_shrub_mesh("Proto_Shrub_Boxwood", bark_mat, mats["spray_camphor"], None, 0.65, 0.80, 35, 66),
        "Ornamental_Bush":   _build_shrub_mesh("Proto_Ornamental_Bush", bark_mat, mats["spray_camphor"], mats["spray_sakura"], 0.70, 0.90, 36, 77),
        "Topiary_Sphere":    _build_topiary_sphere_mesh("Proto_Topiary_Sphere", bark_mat, mats["spray_camphor"], 0.95, 85, 88),
        "Purple_Shrub":      _build_purple_shrub_mesh("Proto_Purple_Shrub", bark_mat, mats["hedge_purple"], 0.72, 190, 91),
        "Hedge_Tuft_Green":  _build_hedge_tuft_green_mesh("Proto_Hedge_Tuft_Green", olive_mat, 1.24, 0.40, 230, 112),
        "Hedge_Tuft_Purple": _build_hedge_tuft_purple_mesh("Proto_Hedge_Tuft_Purple", mats["hedge_purple"], 1.20, 0.40, 230, 118),
        "Grass_Tuft":        _build_grass_tuft_mesh("Proto_Grass_Tuft", mats["grass_tuft_alpha"], 108),
        "Tulip_Patch":       _build_tulip_patch_mesh("Proto_Tulip_Patch", mats["grass_tuft_alpha"], mats["leaf_camphor"], mats["tulip_red"], mats["tulip_yellow"], 208),
        "Lakeside_Reed":     _build_reed_clump_mesh("Proto_Lakeside_Reed", mats["leaf_camphor"], mats["leaf_ginkgo"], 308),
        "Fallen_Ginkgo":     _build_fallen_leaf_mesh("Proto_Fallen_Ginkgo", mats["leaf_ginkgo"], 408),
        "Fallen_Sakura":     _build_fallen_leaf_mesh("Proto_Fallen_Sakura", mats["leaf_sakura"], 508),
    }

    flt = _SpatialFilter(osm_data)
    placed = {"tree": [], "shrub": [], "hedge": [], "grass": [], "tulip": [], "reed": [], "leaf": []}
    counts = {k: 0 for k in protos}

    def place(key, x, y, mode="tree", min_gap=4.4, z=0.0, s_rng=(0.85, 1.18), skip_filter=False, z_scale_rng=None):
        if not skip_filter and flt.blocked(x, y, mode=mode):
            return False
        bucket = ("hedge" if key.startswith("Hedge_Tuft_") else
                  "shrub" if mode == "shrub" or key in ("Topiary_Sphere", "Purple_Shrub") else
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
        sz = s * rng.uniform(*(z_scale_rng or (0.95, 1.06)))
        obj.location = (x, y, z)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        obj.scale = (s, s, sz)
        col.objects.link(obj)
        pts_list.append((x, y))
        return True

    # 1. Campus roads & treeRows + fallen autumn ginkgo/sakura leaves
    for r in osm_data.get("campusRoads", []):
        nm = r.get("name", "")
        sp, step = next(((s, st) for k, s, st in (
            ("银杏", "Tree_Ginkgo", 11.0), ("樱花", "Tree_Sakura", 12.5),
            ("玉兰", "Tree_Magnolia", 15.0), ("香樟", "Tree_Camphor", 12.5), ("迎宾", "Tree_Camphor", 12.5)
        ) if k in nm), (None, 0.0))
        if not sp:
            continue
        for x, y, ux, uy in _resample(poly_osm_to_bl(r.get("points", [])), step):
            nx, ny = -uy, ux
            for sgn in (-4.8, 4.8):
                tx, ty = x + nx * sgn, y + ny * sgn
                if place(sp, tx, ty, min_gap=5.0) and sp in ("Tree_Ginkgo", "Tree_Sakura"):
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

    # 3. Perimeter street trees & lush understory: 鱼梁坪大道 (west), 文冠路 (east), 环城南路 (south), 横一路 (north)
    perim_sp = ("Tree_Camphor", "Tree_Ginkgo", "Tree_Magnolia")
    for idx, y in enumerate(range(-248, 224, 11)):
        if not (-142 <= y <= -98 or -85 <= y <= -52):
            for s_i, x in enumerate((-256.0, -289.0)):
                sp = perim_sp[(idx + s_i) % 3]
                if place(sp, x, float(y), min_gap=5.2, s_rng=(0.92, 1.18)):
                    if idx % 2 == 0:
                        place("Shrub_Boxwood" if (idx + s_i) % 3 else "Purple_Shrub",
                              x + (2.4 if s_i == 0 else -2.4), float(y) + rng.uniform(-1.5, 1.5),
                              mode="shrub", min_gap=2.4, s_rng=(0.86, 1.08))
    for idx, x in enumerate(range(-232, 286, 11)):
        if not (-16 <= x <= 76):
            for s_i, y in enumerate((-214.0, -188.0)):
                sp = perim_sp[(idx + s_i) % 3]
                if place(sp, float(x), y, min_gap=5.2, s_rng=(0.92, 1.18)):
                    if idx % 2 == 0:
                        place("Topiary_Sphere" if (idx + s_i) % 3 == 0 else "Purple_Shrub",
                              float(x) + rng.uniform(-1.5, 1.5), y + (2.3 if s_i == 1 else -2.3),
                              mode="shrub", min_gap=2.4, s_rng=(0.84, 1.06))

    # Resample actual OSM 文冠路 (East perimeter) & 横一路 (North perimeter) double-row treelines
    for r in osm_data.get("roads", []):
        rnm = r.get("name", "")
        if not any(k in rnm for k in ("文冠路", "横一路")):
            continue
        rpts = poly_osm_to_bl(r.get("points", []))
        if len(rpts) < 2:
            continue
        for idx, (rx, ry, ux, uy) in enumerate(_resample(rpts, 10.5)):
            if not (-340.0 <= rx <= 420.0 and -190.0 <= ry <= 395.0):
                continue
            nx, ny = -uy, ux
            for sgn in (-1.0, 1.0):
                off = rng.uniform(7.2, 10.2)
                tx, ty = rx + nx * sgn * off, ry + ny * sgn * off
                sp = perim_sp[(idx + (0 if sgn < 0 else 1)) % 3]
                if place(sp, tx, ty, min_gap=5.6, s_rng=(0.94, 1.22)):
                    if idx % 2 == 0:
                        sh_off = off - rng.uniform(1.8, 2.5)
                        place("Shrub_Boxwood" if idx % 4 else "Topiary_Sphere",
                              rx + nx * sgn * sh_off, ry + ny * sgn * sh_off,
                              mode="shrub", min_gap=2.6, s_rng=(0.82, 1.08))

    # Inside East campus perimeter belt (east of 东足球场/dorms) & North athletic/dorm backdrop treeline (y ≈ 360..405)
    for idx, y in enumerate(range(-165, 285, 13)):
        for x in (256.0, 274.0, 288.0):
            if place(perim_sp[(idx + int(x)) % 3], x + rng.uniform(-2.0, 2.0), float(y) + rng.uniform(-2.5, 2.5),
                     min_gap=6.2, s_rng=(0.94, 1.22)):
                if idx % 3 == 0:
                    place("Shrub_Boxwood" if idx % 2 == 0 else "Purple_Shrub",
                          x + rng.uniform(-2.2, 2.2), float(y) + rng.uniform(-2.2, 2.2),
                          mode="shrub", min_gap=2.6, s_rng=(0.86, 1.12))
    for row_i, ny_base in enumerate((364.0, 382.0, 400.0)):
        for idx, nx_x in enumerate(range(-280, 332, 12)):
            jx = float(nx_x) + (6.0 if row_i % 2 else 0.0) + rng.uniform(-2.4, 2.4)
            jy = ny_base + rng.uniform(-3.0, 3.0)
            place(perim_sp[(idx + row_i) % 3], jx, jy, min_gap=6.5, s_rng=(0.98, 1.30))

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

    # 5a. Signature curated Phase-1 masterplan placements (fuzzy 3D hedge tufts + topiaries!)
    def _north_fac(ang_rad):
        return max(0.0, math.sin(ang_rad - _PLAZA_ANG)) ** 1.35

    # Only the central island is closely clipped. Keep all other planting on
    # its existing instanced meshes and random stream.
    if daytime:
        for key, mat in (("Hedge_Tuft_Green", "island_olive"), ("Hedge_Tuft_Purple", "island_burgundy")):
            island = key+"_Island"
            protos[island] = protos[key].copy()
            protos[island].materials[0] = mats[mat]
            counts[island] = 0

    def _place_circle_tuft_ring(radius, count, key, z_base, north_rise, s_rng, z_scale_rng, r_jitter=0.06, z_jitter=0.06):
        for k in range(count):
            jitter = rng.uniform(-.012, .012)
            a = math.tau*k/count + jitter
            if daytime and radius > 9.4:
                # Match the 120-degree opening at the front of the stonework.
                a = _PLAZA_ANG - math.pi/6 + (k+.5)*math.tau*2/(3*count) + jitter*.25
            rr = radius + rng.uniform(-r_jitter, r_jitter)
            tx = _PLAZA_OX + math.cos(a) * rr
            ty = _PLAZA_OY + math.sin(a) * rr
            tz = z_base + north_rise * _north_fac(a) + rng.uniform(-z_jitter, z_jitter)
            if daytime:
                tz += .16 if radius < 9.4 else .14
            place(key+"_Island" if daytime else key, tx, ty, mode="ground", min_gap=.32, z=tz,
                  s_rng=s_rng, skip_filter=True, z_scale_rng=(.48, .66) if daytime else z_scale_rng)

    # Circular 校徽岛 (20.83, -106.08): 1.7x denser velvety overlapping rounded-leaf hedge carpets
    _place_circle_tuft_ring(11.30, 105, "Hedge_Tuft_Green",  0.37, 0.04, (0.85, 1.18), (0.90, 1.12), r_jitter=0.05, z_jitter=0.06)
    _place_circle_tuft_ring(10.00, 95,  "Hedge_Tuft_Purple", 0.52, 0.08, (0.85, 1.18), (0.90, 1.14), r_jitter=0.06, z_jitter=0.06)
    _place_circle_tuft_ring(8.45,  82,  "Hedge_Tuft_Green",  0.68, 0.18, (0.88, 1.18), (0.92, 1.14), r_jitter=0.10, z_jitter=0.06)
    # Wide inner green mound (r=3.74..7.46m): 1.7x density across inner/mid/outer shoulder bands
    _place_circle_tuft_ring(5.60,  54,  "Hedge_Tuft_Green",  0.79, 0.52, (0.92, 1.18), (0.92, 1.14), r_jitter=0.12, z_jitter=0.06)
    _place_circle_tuft_ring(4.60,  48,  "Hedge_Tuft_Green",  0.79, 0.52, (0.85, 1.14), (0.90, 1.12), r_jitter=0.06, z_jitter=0.06)
    _place_circle_tuft_ring(6.65,  68,  "Hedge_Tuft_Green",  0.79, 0.52, (0.88, 1.18), (0.92, 1.12), r_jitter=0.09, z_jitter=0.06)

    # 6 sculpted evergreen Topiary_Sphere bushes on Ring 3 (varied heights/scales 0.85..1.35, south front open)
    topiary_specs = (
        (25.0,  (0.90, 0.96)),
        (65.0,  (1.16, 1.24)),
        (115.0, (1.26, 1.35)),
        (155.0, (1.02, 1.10)),
        (200.0, (0.85, 0.92)),
        (340.0, (1.18, 1.28)),
    )
    for deg, sr_t in topiary_specs:
        a = math.radians(deg)
        sx = _PLAZA_OX + math.cos(a) * 8.2
        sy = _PLAZA_OY + math.sin(a) * 8.2
        tz = 0.76 + 0.18 * _north_fac(a)
        place("Topiary_Sphere", sx, sy, mode="shrub", min_gap=1.2, z=tz, s_rng=sr_t,
              skip_filter=True, z_scale_rng=(0.90, 1.08))

    # Open Stone Book (31.74, -179.70, rot 0.1348): continuous fuzzy purple inner & green outer square hedge rings
    _BOOK_OX, _BOOK_OY, _BOOK_ANG = 31.74, -179.70, 0.1348

    def _place_square_tuft_ring(half, key, z_base, step, gap_half_x, s_rng, z_scale_rng):
        # North edge
        n_side = max(2, int(round((2.0 * half) / step)))
        for i in range(n_side + 1):
            lx = -half + (2.0 * half) * (i / n_side)
            wx, wy = _l2w(_BOOK_OX, _BOOK_OY, _BOOK_ANG, lx, half + rng.uniform(-0.04, 0.04))
            place(key, wx, wy, mode="ground", min_gap=0.30, z=z_base + rng.uniform(-0.04, 0.04),
                  s_rng=s_rng, skip_filter=True, z_scale_rng=z_scale_rng)
        # South edge split cleanly around the 3.6m south entrance gap
        for sgn in (-1.0, 1.0):
            arm_len = half - gap_half_x
            n_arm = max(2, int(round(arm_len / step)))
            for i in range(n_arm + 1):
                lx = sgn * (gap_half_x + arm_len * (i / n_arm))
                wx, wy = _l2w(_BOOK_OX, _BOOK_OY, _BOOK_ANG, lx, -half + rng.uniform(-0.04, 0.04))
                place(key, wx, wy, mode="ground", min_gap=0.30, z=z_base + rng.uniform(-0.04, 0.04),
                      s_rng=s_rng, skip_filter=True, z_scale_rng=z_scale_rng)
        # West & East edges (interior points skipping corners)
        for sgn in (-1.0, 1.0):
            for i in range(1, n_side):
                ly = -half + (2.0 * half) * (i / n_side)
                wx, wy = _l2w(_BOOK_OX, _BOOK_OY, _BOOK_ANG, sgn * half + rng.uniform(-0.04, 0.04), ly)
                place(key, wx, wy, mode="ground", min_gap=0.30, z=z_base + rng.uniform(-0.04, 0.04),
                      s_rng=s_rng, skip_filter=True, z_scale_rng=z_scale_rng)

    _place_square_tuft_ring(5.28, "Hedge_Tuft_Purple", 0.37, 0.50, 2.34, (0.85, 1.16), (0.88, 1.10))
    _place_square_tuft_ring(6.51, "Hedge_Tuft_Green",  0.31, 0.52, 2.34, (0.85, 1.16), (0.88, 1.10))

    # 1 signature weeping willow right on the 学海 Circular Tree Island (exempt from water polygon)
    place("Tree_Willow", 35.0, 62.0, mode="tree", min_gap=1.0, z=0.45, s_rng=(1.08, 1.15), skip_filter=True)

    # Rhythmic Topiary_Sphere + Purple_Shrub + shade trees inside the 6 E/W 至善广场 promenade lawn beds
    # Actual beds in build_campus_arch.py: lx=±28.0 (inner turf ±[23.8..32.2]), ly∈(34.5, 57.5, 80.5)±9.0, z=0.17
    if daytime:
        # A two-tree sample on the west promenade; keep the original geometry and RNG sequence.
        from materials import _make_alpha_foliage
        sample = protos["Tree_Ginkgo"].copy()
        sample.materials[1] = _make_alpha_foliage("spray_ginkgo_walk", "leaf_spray_ginkgo.png",
                                                  translucent=0.34, rough=0.62, tint_var=0.06)
        protos["Tree_Ginkgo_Walk"] = sample
        counts["Tree_Ginkgo_Walk"] = 0
    prom_trees = ("Tree_Camphor", "Tree_Ginkgo", "Tree_Magnolia")
    for side in (-1.0, 1.0):
        for b_idx, bed_cy in enumerate((34.5, 57.5, 80.5)):
            for j, dy in enumerate((-7.0, -2.3, 2.3, 7.0)):
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 24.8, bed_cy + dy)
                kind = "Topiary_Sphere" if (b_idx + j) % 2 == 0 else "Purple_Shrub"
                sr = (0.82, 0.96) if kind == "Topiary_Sphere" else (0.86, 1.02)
                place(kind, tx, ty, mode="shrub", min_gap=1.5, z=0.17, s_rng=sr, skip_filter=True)
            for j, dy in enumerate((-4.8, 4.8)):
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 28.5, bed_cy + dy)
                tree = prom_trees[(b_idx + j) % len(prom_trees)]
                if daytime and side < 0 and tree == "Tree_Ginkgo":
                    tree = "Tree_Ginkgo_Walk"
                if place(tree, tx, ty, mode="tree", min_gap=4.0, z=0.17,
                         s_rng=(0.94, 1.12), skip_filter=True):
                    # Low dark mulch collar & rounded shrub/hedge skirt hugging whitewashed camphor trunk inside bed curb
                    _add_mulch_mound(tx, ty, 1.38, 1.38, z_base=0.173, height=0.040, rot_z=_PLAZA_ANG, segs=12, check_flt=False)
                    for k_sk in range(4):
                        ang_sk = k_sk * (math.pi * 0.5) + rng.uniform(-0.32, 0.32)
                        r_sk = rng.uniform(0.76, 1.04)
                        skx, sky = tx + math.cos(ang_sk) * r_sk, ty + math.sin(ang_sk) * r_sk
                        sk_key = "Hedge_Tuft_Green" if (k_sk + j) % 2 == 0 else "Hedge_Tuft_Purple"
                        place(sk_key, skx, sky, mode="ground", min_gap=0.45, z=0.16,
                              s_rng=(0.66, 0.84), skip_filter=True, z_scale_rng=(0.76, 0.94))
            for dy in (-8.0, -4.0, 0.0, 4.0, 8.0):
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 26.8, bed_cy + dy)
                place("Tulip_Patch", tx, ty, mode="ground", min_gap=1.4, z=0.17, s_rng=(0.86, 1.08), skip_filter=True)
                gx, gy = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 30.6, bed_cy + dy * 0.9)
                place("Grass_Tuft", gx, gy, mode="ground", min_gap=1.2, z=0.17, s_rng=(0.76, 1.05), skip_filter=True)

        # Compact flanking planter beds east & west of 升旗台 (lx=±15.2, ly=112.5, z=0.19)
        cx_f, cy_f = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 15.2, 112.5)
        place("Topiary_Sphere", cx_f, cy_f, mode="shrub", min_gap=1.0, z=0.19, s_rng=(0.80, 0.88), skip_filter=True)
        for dx_f in (-2.0, 2.0):
            px_f, py_f = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 15.2 + dx_f, 112.5)
            place("Purple_Shrub", px_f, py_f, mode="shrub", min_gap=1.0, z=0.19, s_rng=(0.82, 0.92), skip_filter=True)

        # South Gate flanking curbed beds (gx=±44.0, gy∈[-11.7..3.7], z=0.17)
        for j, gy_off in enumerate((-10.2, -7.2, -4.0, -0.8, 2.2)):
            sx_g, sy_g = _l2w(_GATE_OX, _GATE_OY, _GATE_ANG, side * 44.0, gy_off)
            kind = "Topiary_Sphere" if j % 2 == 1 else "Purple_Shrub"
            sr = (0.82, 0.92) if kind == "Topiary_Sphere" else (0.86, 1.00)
            place(kind, sx_g, sy_g, mode="shrub", min_gap=1.4, z=0.17, s_rng=sr, skip_filter=True)

    # 5b. South Gate SE & SW lush lawns: camphor/ginkgo groves with grounded mulch collars & tight shrub skirts
    for (lx0, lx1), (ly0, ly1), step_x, step_y in (
        ((-214.0, -58.0), (-206.0, -142.0), 13.0, 12.5),  # SW lawn (parking lot & forecourt excluded)
        ((80.0,   258.0), (-184.0, -124.0), 13.0, 12.5),  # SE lawn (forecourt excluded)
    ):
        gx, k = lx0, 0
        while gx <= lx1:
            gy = ly0
            while gy <= ly1:
                jx, jy = gx + rng.uniform(-2.6, 2.6), gy + rng.uniform(-2.6, 2.6)
                if place(prom_trees[k % 3], jx, jy, min_gap=6.2, s_rng=(0.94, 1.20)):
                    _add_mulch_mound(jx, jy, 1.85, 1.85, z_base=0.022, height=0.044, segs=12, check_flt=True)
                    base_a = rng.uniform(0.0, 2.0 * math.pi)
                    for m_i in range(4):
                        off_a = base_a + m_i * (math.pi * 0.5) + rng.uniform(-0.28, 0.28)
                        rad_s = rng.uniform(0.95, 1.48)
                        sh_k = "Hedge_Tuft_Green" if (m_i % 2 == 0) else ("Purple_Shrub" if (k + m_i) % 3 else "Shrub_Boxwood")
                        place(sh_k, jx + math.cos(off_a) * rad_s, jy + math.sin(off_a) * rad_s,
                              mode="shrub", min_gap=0.72, s_rng=(0.76, 1.00), z_scale_rng=(0.72, 0.94))
                k += 1
                gy += step_y
            gx += step_x

    # Outer South Gate immediate flanking trees with tight groundcover skirts (clear of forecourt & loops)
    for fx in (-68.0, -80.0, -92.0, 88.0, 100.0, 112.0):
        for fy in (-184.0, -168.0, -152.0):
            if place("Tree_Ginkgo" if fy > -168 else "Tree_Camphor", fx, fy, min_gap=5.2, s_rng=(0.95, 1.18)):
                _add_mulch_mound(fx, fy, 1.75, 1.75, z_base=0.022, height=0.044, segs=12, check_flt=True)
                for m_i in range(3):
                    off_a = m_i * (2.0 * math.pi / 3.0) + rng.uniform(-0.30, 0.30)
                    place("Hedge_Tuft_Green" if m_i % 2 == 0 else "Hedge_Tuft_Purple",
                          fx + math.cos(off_a) * 1.12, fy + math.sin(off_a) * 1.12,
                          mode="ground", min_gap=0.58, z=0.02, s_rng=(0.72, 0.92), z_scale_rng=(0.78, 0.98))

    # 5c. Between teaching wings courtyard shade trees + north behind-dorm lawns (clean lawn — NO lone dot shrubs!)
    wing_zones = (
        ((60.0, 126.0),  (-80.0, -58.0),  10.0),  # Between 至善楼 (A1) & 立德楼 (A2)
        ((44.0, 126.0),  (33.0,   54.0),  10.0),  # Between 立德楼 (A2) & 厚德楼 (A3)
        ((-98.0, -30.0), (-102.0, -83.0), 10.0),  # Between 至真楼 (A6) & 明德楼 (A5)
        ((-96.0, -26.0), (8.0,    32.0),  10.0),  # Between 明德楼 (A5) & 至美楼/报告厅
        ((-155.0, 230.0), (236.0, 286.0), 12.5),  # North campus behind-dorm greenbelt
    )
    wk = 0
    for (wx0, wx1), (wy0, wy1), wstep in wing_zones:
        gx = wx0
        while gx <= wx1:
            gy = wy0
            while gy <= wy1:
                jx, jy = gx + rng.uniform(-2.0, 2.0), gy + rng.uniform(-2.0, 2.0)
                if place(prom_trees[wk % 3], jx, jy, min_gap=5.6, s_rng=(0.92, 1.16)):
                    # Groundcamphor/ginkgo trunks on subtle dark mulch ring + paired low groundcover skirt
                    _add_mulch_mound(jx, jy, 1.60, 1.60, z_base=0.022, height=0.040, segs=10, check_flt=True)
                    if -110.0 <= jx <= 130.0 and -110.0 <= jy <= 60.0:
                        ba = rng.uniform(0.0, 2.0 * math.pi)
                        for m_i in range(3):
                            oa = ba + m_i * (2.0 * math.pi / 3.0) + rng.uniform(-0.25, 0.25)
                            place("Hedge_Tuft_Green" if m_i != 1 else "Hedge_Tuft_Purple",
                                  jx + math.cos(oa) * 0.98, jy + math.sin(oa) * 0.98,
                                  mode="ground", min_gap=0.52, z=0.02, s_rng=(0.68, 0.88), z_scale_rng=(0.76, 0.94))
                wk += 1
                gy += wstep
            gx += wstep

    # Multi-shrub foundation clusters + dark mulch beds hugging building plinths (portico stairs kept wide open!)
    portico_exclusions = (
        (-44.4, -18.5),   # 明德楼 portico
        (52.8,   2.5),    # 立德楼 portico
        (78.0,   74.0),   # 厚德楼 portico
        (103.5, -104.8),  # 至善楼 portico
        (-52.0, -105.5),  # 至真楼 portico
        (3.12,   15.72),  # 至美楼 entrance stairs
        (4.0,    183.5),  # 百味轩 portico
        (76.0,   207.5),  # 思味轩 portico
    )
    foundation_keys = ("至善", "立德", "厚德", "至美", "明德", "至真", "报告厅", "百味轩", "思味轩", "楚玉", "抱玉", "荆玉", "兰质", "兰蕙", "兰心", "宿舍")
    for b_idx, b in enumerate(osm_data.get("campusBuildings", [])):
        bnm = b.get("name", "")
        if not any(k in bnm for k in foundation_keys):
            continue
        bpts = ensure_ccw(poly_osm_to_bl(b.get("points", [])))
        if len(bpts) < 3:
            continue
        for s_idx, (bx, by, ux, uy) in enumerate(_resample(bpts + [bpts[0]], 6.4)):
            nx, ny = uy, -ux  # outward normal of CCW polygon
            dist = rng.uniform(1.16, 1.48)
            cx_f, cy_f = bx + nx * dist, by + ny * dist
            if any(math.hypot(cx_f - px, cy_f - py) < 11.2 for px, py in portico_exclusions):
                continue
            if flt.blocked(cx_f, cy_f, mode="shrub"):
                continue
            wall_ang = math.atan2(uy, ux)
            _add_mulch_mound(cx_f, cy_f, 1.85, 0.72, z_base=0.022, height=0.042, rot_z=wall_ang, segs=12, check_flt=True)
            cluster_order = (
                ("Shrub_Boxwood", "Purple_Shrub", "Shrub_Boxwood")
                if (b_idx + s_idx) % 2 == 0 else
                ("Purple_Shrub", "Topiary_Sphere", "Purple_Shrub")
            )
            for c_i, t_off in enumerate((-0.92, 0.0, 0.92)):
                sx_c = cx_f + ux * t_off + nx * (0.14 if c_i == 1 else -0.06)
                sy_c = cy_f + uy * t_off + ny * (0.14 if c_i == 1 else -0.06)
                place(cluster_order[c_i], sx_c, sy_c, mode="shrub", min_gap=0.68,
                      s_rng=(0.76, 0.98) if c_i != 1 else (0.86, 1.06), z_scale_rng=(0.82, 1.04))

    # Curved northern dormitory lawn islands with tight grounded trunk skirts & mulch collars
    dorm_arcs = (
        ((-108.0, 138.0), (-82.0, 142.0), (-56.0, 147.0), (-30.0, 147.0), (-6.0, 145.0)),   # Male dorms south courtyard
        ((24.0, 162.0), (50.0, 168.0), (76.0, 173.0), (98.0, 180.0)),                       # Central canteen lawn curve
        ((122.0, 140.0), (144.0, 145.0), (166.0, 149.0), (176.0, 162.0)),                   # Female dorms inner curve
        ((148.0, 214.0), (172.0, 221.0), (198.0, 224.0), (222.0, 221.0)),                   # North-east dorm lawn arc
    )
    dorm_sp = ("Tree_Camphor", "Tree_Ginkgo", "Tree_Sakura", "Tree_Magnolia")
    for a_idx, arc in enumerate(dorm_arcs):
        for p_idx, (dx, dy) in enumerate(arc):
            if place(dorm_sp[(a_idx + p_idx) % 4], dx, dy, mode="tree", min_gap=6.0, s_rng=(0.90, 1.14)):
                _add_mulch_mound(dx, dy, 1.75, 1.75, z_base=0.022, height=0.044, segs=12, check_flt=True)
                for k, ang_off in enumerate((0.4, 2.5, 4.6)):
                    shx, shy = dx + math.cos(ang_off) * 1.28, dy + math.sin(ang_off) * 1.28
                    place("Hedge_Tuft_Green" if (p_idx + k) % 2 == 0 else "Purple_Shrub",
                          shx, shy, mode="shrub", min_gap=0.72, s_rng=(0.74, 0.94), z_scale_rng=(0.78, 0.96))

    # 6. Tulip_Patch instances along Mingde/Lide porticos & Shuiyunshu (South Gate stone forecourt clear)
    for bx, by in (
        [(-30.0, -56.0 + k * 4.0) for k in range(12)]
        + [(42.0, -44.0 + k * 4.0) for k in range(12)]
        + [(-452.0 - k * 2.8, -100.5) for k in range(17)]
        + [(-452.0 - k * 2.8, -124.5) for k in range(17)]
    ):
        place("Tulip_Patch", bx + rng.uniform(-0.5, 0.5), by + rng.uniform(-0.5, 0.5),
              mode="ground", min_gap=1.55, z=0.03, s_rng=(0.88, 1.20))

    # 7. Neat edge-hugging Grass_Tuft clusters (zero confetti specks on bare open lawns!)
    # 7a. Tree trunk base collars (2-3 low tufts snugly hugging ~1/3 of placed trees)
    for t_idx, (tx, ty) in enumerate(list(placed["tree"])):
        if t_idx % 3 != 0:
            continue
        n_cl = 2 if (t_idx % 6) else 3
        for c_i in range(n_cl):
            ang = c_i * (2.0 * math.pi / n_cl) + rng.uniform(-0.45, 0.45)
            rad = rng.uniform(0.45, 0.90)
            place("Grass_Tuft", tx + math.cos(ang) * rad, ty + math.sin(ang) * rad,
                  mode="ground", min_gap=0.58, z=0.025, s_rng=(0.72, 1.02))

    # 7b. Granite curb edges along primary named campus avenues
    for r in osm_data.get("campusRoads", []):
        nm = r.get("name", "")
        if not any(k in nm for k in ("迎宾", "香樟", "玉兰", "银杏", "樱花")):
            continue
        gr = 3.55 if any(k in nm for k in ("迎宾", "香樟", "玉兰", "银杏")) else 3.05
        for rx, ry, ux, uy in _resample(poly_osm_to_bl(r.get("points", [])), 4.6):
            nx, ny = -uy, ux
            for sgn in (-1.0, 1.0):
                off = gr + rng.uniform(0.28, 0.56)
                place("Grass_Tuft", rx + nx * sgn * off, ry + ny * sgn * off,
                      mode="ground", min_gap=1.25, z=0.025, s_rng=(0.74, 1.06))

    # 7c. Lakeside bank edges around 学海, southwest lake & Shuiyunshu mirror pool
    for w in osm_data.get("water", []):
        if w.get("id") not in (789820672, 1123911270):
            continue
        pts = ensure_ccw(poly_osm_to_bl(w.get("points", [])))
        for x, y, ux, uy in _resample(pts + [pts[0]], 1.7):
            nx, ny = uy, -ux
            for d_out in (0.95, 1.65):
                place("Grass_Tuft", x + nx * d_out + rng.uniform(-0.22, 0.22),
                      y + ny * d_out + rng.uniform(-0.22, 0.22),
                      mode="ground", min_gap=1.05, z=0.03, s_rng=(0.76, 1.12))
    for mp_x in range(-494, -450, 3):
        for mp_y in (-101.5, -123.8):
            place("Grass_Tuft", float(mp_x) + rng.uniform(-0.4, 0.4), mp_y + rng.uniform(-0.3, 0.3),
                  mode="ground", min_gap=1.10, z=0.03, s_rng=(0.72, 1.04))

    if daytime:
        # BV1Ga411x7DX 00:11 and 02:34. Offset the evergreen row relative to
        # the existing trees and keep gaps at the transverse paths.
        for side in (-1, 1):
            for centre in (34.5, 57.5, 80.5):
                for delta in (-7.6, 0, 7.6):
                    tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side*26.2, centre+delta)
                    if place("Tree_Camphor", tx, ty, min_gap=3.35, z=.17, s_rng=(.91, 1.09), skip_filter=True):
                        _add_mulch_mound(tx, ty, 1.2, 1.2, z_base=.173, check_flt=False)
            for x, y in ((19, 21), (23.5, 15.7), (27.5, 9), (26, -9)):
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side*x, y)
                place("Tree_Camphor", tx, ty, min_gap=4.5, z=.02, s_rng=(.69, .84))

    mulch_faces = len(bm_mulch.faces)
    if mulch_faces > 0:
        bmesh.ops.recalc_face_normals(bm_mulch, faces=bm_mulch.faces)
        finish_bmesh_object(bm_mulch, "Garden_Mulch_Beds", [mulch_mat], col)
    else:
        bm_mulch.free()

    total_trees = sum(count for key, count in counts.items() if key.startswith("Tree_"))
    total_shrubs = sum(counts[k] for k in ("Shrub_Boxwood", "Ornamental_Bush", "Topiary_Sphere", "Purple_Shrub"))
    total_hedge_tufts = sum(n for key, n in counts.items() if key.startswith("Hedge_Tuft_"))
    return {
        "collection": col.name,
        "trees": total_trees,
        "shrubs": total_shrubs,
        "hedge_tufts": total_hedge_tufts,
        "grass_tufts": counts["Grass_Tuft"],
        "tulips": counts["Tulip_Patch"],
        "reeds": counts["Lakeside_Reed"],
        "fallen_leaves": counts["Fallen_Ginkgo"] + counts["Fallen_Sakura"],
        "mulch_faces": mulch_faces,
        "counts": counts,
    }
