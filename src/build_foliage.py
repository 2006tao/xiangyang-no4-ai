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
    """Build a twist-free tapered branch tube using a Parallel Transport (Bishop) frame."""
    rings = []
    vec_pts = [Vector(pt) for pt in pts]
    prev_tan = None
    side = None
    up = None
    for idx, (p, r) in enumerate(zip(vec_pts, radii)):
        if idx == 0:
            tan = (vec_pts[1] - p)
        elif idx == len(vec_pts) - 1:
            tan = (p - vec_pts[-2])
        else:
            tan = (vec_pts[idx + 1] - vec_pts[idx - 1])
        tan = tan.normalized() if tan.length > 1e-5 else Vector((0.0, 0.0, 1.0))

        if prev_tan is None:
            ref = Vector((1.0, 0.0, 0.0)) if abs(tan.x) < 0.85 else Vector((0.0, 1.0, 0.0))
            side = (ref - tan * ref.dot(tan)).normalized()
            up = tan.cross(side).normalized()
        else:
            q = prev_tan.rotation_difference(tan)
            side = (q @ side)
            side = (side - tan * side.dot(tan)).normalized()
            up = tan.cross(side).normalized()
        prev_tan = tan

        ring = [
            bm.verts.new(p + side * (math.cos(math.tau * s / segs) * r) + up * (math.sin(math.tau * s / segs) * r))
            for s in range(segs)
        ]
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mat_idx
                f.smooth = True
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


def _add_cupped_foliage_sprig(bm, uv_layer, col_layer, center, rot_mat, sx, sy, mat_idx=1, cup=0.14, vcol=(1.0, 1.0, 1.0, 1.0)):
    """Softly V-cupped & gently arched 6-vert (2-quad) botanical foliage sprig — zero flat cardboard edge!"""
    c = Vector(center)
    hx, hz = sx * 0.5, sy * 0.5
    # Slight V-cup across width + subtle forward droop at tip so grazing views still have rich 3D volume
    arch = cup * sx
    droop = cup * sy * 0.35
    pts = (
        Vector((-hx,  arch,  -hz)),          # 0 bottom-left
        Vector((0.0, -arch * 0.45, -hz)),    # 1 bottom-mid
        Vector(( hx,  arch,  -hz)),          # 2 bottom-right
        Vector((-hx,  arch + droop, hz)),    # 3 top-left
        Vector((0.0, -arch * 0.45 + droop * 0.6, hz)),  # 4 top-mid
        Vector(( hx,  arch + droop, hz)),    # 5 top-right
    )
    vs = [bm.verts.new(c + rot_mat @ p) for p in pts]
    quads = (
        ((vs[0], vs[1], vs[4], vs[3]), ((0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0))),
        ((vs[1], vs[2], vs[5], vs[4]), ((0.5, 0.0), (1.0, 0.0), (1.0, 1.0), (0.5, 1.0))),
    )
    for fverts, uvs in quads:
        try:
            f = bm.faces.new(fverts)
            f.material_index = mat_idx
            f.smooth = True
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv
                lp[col_layer] = vcol
        except ValueError:
            pass


def _add_3d_foliage_rosette(bm, uv_layer, col_layer, center, rot_mat, sx, sy, mat_idx=1, cup=0.18, vcol=(1.0, 1.0, 1.0, 1.0), axes=3):
    """True 3-axis 3D cupped botanical rosette (2 or 3 intersecting high-res curved sprigs at orthogonal angles).
    Gives crisp high-res petal/leaf detail AND full 3D sculptural volume from EVERY 360-deg angle (zero flat sheets, zero blurry balls!)."""
    _add_cupped_foliage_sprig(bm, uv_layer, col_layer, center, rot_mat, sx, sy, mat_idx=mat_idx, cup=cup, vcol=vcol)
    if axes >= 2:
        rot2 = rot_mat @ Matrix.Rotation(1.08, 3, "Z") @ Matrix.Rotation(0.46, 3, "X")
        vcol2 = (vcol[0] * 0.94, vcol[1] * 0.95, vcol[2] * 0.96, 1.0)
        _add_cupped_foliage_sprig(bm, uv_layer, col_layer, center, rot2, sx * 0.90, sy * 0.90, mat_idx=mat_idx, cup=cup, vcol=vcol2)
    if axes >= 3:
        rot3 = rot_mat @ Matrix.Rotation(2.14, 3, "Z") @ Matrix.Rotation(-0.48, 3, "Y")
        vcol3 = (vcol[0] * 0.89, vcol[1] * 0.91, vcol[2] * 0.93, 1.0)
        _add_cupped_foliage_sprig(bm, uv_layer, col_layer, center, rot3, sx * 0.84, sy * 0.84, mat_idx=mat_idx, cup=cup, vcol=vcol3)


def _add_3d_willow_frond(bm, uv_layer, col_layer, origin, out_dir, arch_out, drape_len, width, mat_idx=1, vcol=(0.82, 0.88, 0.78, 1.0)):
    """True 3D 3-segment arched V-folded weeping willow frond curving smoothly from crown and cascading down (ZERO flat poster curtains!)."""
    o = Vector(origin)
    rad_dir = Vector((out_dir.x, out_dir.y, 0.0))
    rad_dir = rad_dir.normalized() if rad_dir.length > 1e-4 else Vector((1.0, 0.0, 0.0))
    tang = Vector((-rad_dir.y, rad_dir.x, 0.0))
    n_seg = 3
    rows = []
    for i in range(n_seg + 1):
        t = i / n_seg
        # Graceful outward parabolic arch tapering into vertical cascading drape
        r_d = arch_out * (1.0 - (1.0 - t) * (1.0 - t) * 0.80)
        z_d = -drape_len * (t ** 1.38) + arch_out * 0.20 * math.sin(t * math.pi)
        w_t = width * (0.50 + 0.50 * math.sin(t * math.pi * 0.85)) * (1.0 - 0.35 * t)
        depth_v = w_t * 0.42
        spine = o + rad_dir * r_d + Vector((0.0, 0.0, z_d))
        vl = bm.verts.new(spine - tang * (w_t * 0.5) - rad_dir * (depth_v * 0.45))
        vm = bm.verts.new(spine + rad_dir * (depth_v * 0.55))
        vr = bm.verts.new(spine + tang * (w_t * 0.5) - rad_dir * (depth_v * 0.45))
        rows.append((vl, vm, vr, 1.0 - t))
    faces_added = 0
    for i in range(n_seg):
        l0, m0, r0, v0 = rows[i]
        l1, m1, r1, v1 = rows[i + 1]
        # Slightly brighter sunlit upper arch, rich shaded drooping tips
        tip_ao = 0.84 + 0.20 * (1.0 - i / n_seg)
        vc_seg = (vcol[0] * tip_ao, vcol[1] * tip_ao, vcol[2] * tip_ao, 1.0)
        for fverts, uvs in (
            ((l0, m0, m1, l1), ((0.08, v0), (0.50, v0), (0.50, v1), (0.08, v1))),
            ((m0, r0, r1, m1), ((0.50, v0), (0.92, v0), (0.92, v1), (0.50, v1))),
        ):
            try:
                f = bm.faces.new(fverts)
                f.material_index = mat_idx
                f.smooth = True
                faces_added += 1
                for lp, uv in zip(f.loops, uvs):
                    lp[uv_layer].uv = uv
                    lp[col_layer] = vc_seg
            except ValueError:
                pass
    return faces_added


def _bezier3(p0, p1, p2, t):
    u = 1.0 - t
    return p0 * (u * u) + p1 * (2.0 * u * t) + p2 * (t * t)


def _build_tree_mesh(name, species, bark_mat, spray_mat, seed, whitewash_mat=None):
    """Hybrid Volumetric 3D Tree Architecture (beauty-first + iGPU-friendly):
    - Graceful curved trunk with root flare + staggered asymmetrical organic boughs (twist-free Parallel Transport)
    - Organic bumpy 3D inner volumetric foliage cores inside every lobe (eliminates flat hollow card feel up close!)
    - 3D crossed cupped botanical rosettes wrapping every lobe (visible volumetric mass from ALL 360 deg angles!)
    - True 3D 4-segment arched V-folded cascading weeping willow fronds (replaces flat vertical curtains!)
    - Per-vertex baked Canopy AO (Col -> glTF COLOR_0) + per-lobe blended spherical normals!
    """
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    col_layer = bm.loops.layers.color.new("Col")

    # (height, trunk_h, r_base, n_limbs, spread, pitch0, sprig_sz_x, sprig_sz_y, lobe_sprigs, crown_style)
    cfg = {
        "camphor":  (9.5,  2.35, 0.30, 5, 4.15, 0.72, (1.12, 1.42), (1.16, 1.48), 5, "dome"),
        "ginkgo":   (10.4, 2.50, 0.27, 6, 3.30, 0.48, (1.06, 1.36), (1.10, 1.42), 4, "spire"),
        "sakura":   (7.6,  2.10, 0.24, 5, 4.35, 0.86, (1.12, 1.44), (1.12, 1.44), 5, "umbrella"),
        "magnolia": (8.0,  2.15, 0.23, 5, 3.10, 0.58, (1.06, 1.36), (1.10, 1.40), 4, "vase"),
        "willow":   (8.3,  2.35, 0.27, 5, 3.30, 0.76, (1.02, 1.30), (1.08, 1.36), 4, "weeping"),
    }[species]
    h, trunk_h, r_base, n_limbs, spread, pitch0, sx_rng, sy_rng, lobe_sprigs, crown_style = cfg

    # 1. Organic curving trunk tapering smoothly into central leader (ZERO flat sawed-off stump cap!)
    lean_x, lean_y = rng.uniform(-0.28, 0.28), rng.uniform(-0.28, 0.28)
    bend_x, bend_y = rng.uniform(-0.14, 0.14), rng.uniform(-0.14, 0.14)
    t_pts = [
        Vector((0.0, 0.0, -0.08)),
        Vector((bend_x * 0.30, bend_y * 0.30, trunk_h * 0.22)),
        Vector((bend_x * 0.75 + lean_x * 0.25, bend_y * 0.75 + lean_y * 0.25, trunk_h * 0.56)),
        Vector((lean_x * 0.85 + bend_x * 0.30, lean_y * 0.85 + bend_y * 0.30, trunk_h * 0.84)),
        Vector((lean_x, lean_y, trunk_h)),
    ]
    t_rads = [r_base * 1.54, r_base * 1.00, r_base * 0.82, r_base * 0.64, r_base * 0.36]
    _add_tapered_branch(bm, t_pts, t_rads, segs=8, mat_idx=0, cap_end=False)

    # 2. Staggered organic primary & secondary curving boughs tucked neatly inside billowing 3D foliage clouds!
    lobes = []
    az_offset = rng.uniform(0.0, math.tau)
    for i in range(n_limbs):
        az = az_offset + (math.tau * i / n_limbs) + rng.uniform(-0.22, 0.22)
        dx, dy = math.cos(az), math.sin(az)
        attach_t = rng.uniform(0.76, 1.00)
        p0 = t_pts[3].lerp(t_pts[4], max(0.0, (attach_t - 0.76) / 0.24))
        limb_h = (h - trunk_h) * rng.uniform(0.46, 0.66)
        limb_r = spread * rng.uniform(0.56, 0.76)

        ctrl = p0 + Vector((dx * limb_r * 0.44, dy * limb_r * 0.44, limb_h * 0.64))
        p_end = p0 + Vector((dx * limb_r, dy * limb_r, limb_h * (0.64 if crown_style == "umbrella" else 0.80)))
        b_pts = [_bezier3(p0, ctrl, p_end, s / 3.0) for s in range(4)]
        _add_tapered_branch(bm, b_pts, [r_base * 0.36, r_base * 0.21, r_base * 0.10, 0.015], segs=5, mat_idx=0)

        lobe_rx = (1.76 if crown_style == "umbrella" else 1.62) * rng.uniform(0.92, 1.10)
        lobe_rz = (1.22 if crown_style == "umbrella" else 1.38) * rng.uniform(0.92, 1.08)
        lobes.append((p_end + Vector((dx * 0.22, dy * 0.22, 0.16)), lobe_rx, lobe_rz, lobe_sprigs))
        lobes.append((b_pts[2] + Vector((0.0, 0.0, 0.20)), lobe_rx * 0.80, lobe_rz * 0.78, max(3, lobe_sprigs - 1)))

        for s_i in (-1, 1):
            az2 = az + s_i * rng.uniform(0.40, 0.72)
            s_start = b_pts[1].lerp(b_pts[2], rng.uniform(0.22, 0.70))
            sub_r = spread * rng.uniform(0.22, 0.35)
            sub_h = limb_h * rng.uniform(0.20, 0.40)
            if species == "ginkgo":
                sub_h += 0.56
            elif species == "sakura":
                sub_r *= 1.02
                sub_h *= 0.70
            s_end = s_start + Vector((math.cos(az2) * sub_r, math.sin(az2) * sub_r, sub_h))
            s_mid = s_start.lerp(s_end, 0.5) + Vector((0.0, 0.0, 0.14))
            _add_tapered_branch(bm, [s_start, s_mid, s_end], [0.068, 0.032, 0.012], segs=4, mat_idx=0)
            lobes.append((s_end + Vector((math.cos(az2) * 0.15, math.sin(az2) * 0.15, 0.14)), lobe_rx * 0.82, lobe_rz * 0.82, max(3, lobe_sprigs - 1)))

    # 3. Seamless ascending central leader + 3 lush UPPER CROWN DOME LOBES
    c_mid = Vector((lean_x * 0.85, lean_y * 0.85, trunk_h + (h - trunk_h) * 0.42))
    top_h_frac = 0.74 if species == "willow" else 0.80
    c_top = Vector((lean_x * 0.70 + rng.uniform(-0.20, 0.20), lean_y * 0.70 + rng.uniform(-0.20, 0.20), h * top_h_frac))
    _add_tapered_branch(bm, [t_pts[-1], c_mid, c_top], [r_base * 0.36, r_base * 0.17, 0.018], segs=5, mat_idx=0)

    top_rx = spread * (0.58 if crown_style == "umbrella" else (0.46 if crown_style == "spire" else (0.54 if species == "willow" else 0.54)))
    top_rz = (h - trunk_h) * (0.22 if crown_style in ("umbrella", "weeping") else 0.28)
    lobes.append((c_top + Vector((0.0, 0.0, 0.06 if species == "willow" else 0.16)), top_rx, top_rz, lobe_sprigs + 1))
    for k_sh in range(2):
        sh_a = az_offset + k_sh * math.pi + rng.uniform(-0.48, 0.48)
        sh_pos = c_mid.lerp(c_top, rng.uniform(0.42, 0.70)) + Vector((math.cos(sh_a) * spread * 0.30, math.sin(sh_a) * spread * 0.30, rng.uniform(-0.10, 0.18)))
        lobes.append((sh_pos, top_rx * 0.88, top_rz * 0.85, lobe_sprigs))

    # Paint clean bark vertex AO
    for f in bm.faces:
        f.smooth = True
        for lp in f.loops:
            z = lp.vert.co.z
            b_ao = 0.84 - 0.24 * max(0.0, min(1.0, (z - trunk_h * 0.6) / max(1.0, h - trunk_h)))
            lp[col_layer] = (b_ao, b_ao, b_ao, 1.0)

    crown_c = Vector((lean_x * 0.7, lean_y * 0.7, trunk_h + (h - trunk_h) * 0.44))
    crown_r_xy = max(2.2, spread * 1.05)
    crown_r_z = max(1.8, (h - trunk_h) * 0.56)
    z_floor = trunk_h * (0.78 if species == "camphor" else (0.90 if species == "sakura" else 0.84))

    face_lobe_map = []
    golden = math.pi * (3.0 - math.sqrt(5.0))

    # 4. True 3D Multi-Axis Volumetric Rosette Canopy: inner dense 3-axis 3D blossom/leaf cluster + outer 2-axis 3D rosettes!
    for l_idx, (l_center, l_rx, l_rz, n_sp) in enumerate(lobes):
        lobe_warm = rng.uniform(-0.04, 0.05)
        # 4a. Central shaded 3-axis 3D botanical heart rosette (creates lush deep inner volume with razor-sharp high-res petals/leaves!)
        h_core = max(0.0, min(1.0, (l_center.z - z_floor) / max(1.0, h - z_floor)))
        core_ao = max(0.48, min(0.84, 0.50 + 0.28 * h_core))
        core_vcol = (core_ao * (0.96 + 0.05 * h_core + lobe_warm),
                     core_ao * (0.98 + 0.02 * h_core),
                     core_ao * (1.02 - 0.04 * h_core), 1.0)
        core_rot = Matrix.Rotation(rng.uniform(0.0, math.tau), 3, "Z") @ Matrix.Rotation(rng.uniform(-0.35, 0.35), 3, "X")
        f_before_c = len(bm.faces)
        _add_3d_foliage_rosette(bm, uv_layer, col_layer, l_center, core_rot, l_rx * 0.92, l_rz * 0.92, mat_idx=1, cup=0.20, vcol=core_vcol, axes=3)
        for _ in range(len(bm.faces) - f_before_c):
            face_lobe_map.append(l_center)

        # 4b. Tightly anchored 3D crossed cupped foliage rosettes (clamped strictly inside 0.68r -> ZERO floating sky puffs!)
        for k in range(n_sp):
            t_fib = (k + 0.5) / n_sp
            zu = -0.50 + 1.32 * t_fib + rng.uniform(-0.06, 0.06)
            zu = max(-0.58, min(0.84, zu))
            ang = k * golden + l_idx * 1.13 + rng.uniform(-0.18, 0.18)
            xy_r = math.sqrt(max(0.02, 1.0 - zu * zu))
            shell = rng.uniform(0.24, 0.58) if (k % 2 == 0) else rng.uniform(0.42, 0.68)
            pos = l_center + Vector((
                math.cos(ang) * xy_r * l_rx * shell,
                math.sin(ang) * xy_r * l_rx * shell,
                zu * l_rz * shell,
            ))
            pos.z = max(z_floor, min(h + 0.25, pos.z))

            out_lobe = (pos - l_center)
            if out_lobe.length < 0.05:
                out_lobe = Vector((math.cos(ang), math.sin(ang), 0.6))
            out_lobe.normalize()

            if zu > 0.32 or (k % 3 == 0):
                tilt_from_horiz = rng.uniform(0.32, 0.84)
                yaw_r = rng.uniform(0.0, math.tau)
                rot_m = (Matrix.Rotation(yaw_r, 3, "Z")
                         @ Matrix.Rotation(math.pi * 0.5 - tilt_from_horiz, 3, "X")
                         @ Matrix.Rotation(rng.uniform(-0.35, 0.35), 3, "Y"))
            else:
                stem_dir = Vector((out_lobe.x, out_lobe.y, max(0.18, out_lobe.z + 0.35))).normalized()
                rot_m = (stem_dir.to_track_quat("Z", "Y").to_matrix()
                         @ Matrix.Rotation(rng.uniform(-0.52, 0.52), 3, "X")
                         @ Matrix.Rotation(rng.uniform(0.0, math.tau), 3, "Z"))

            d_crown = min(1.0, math.hypot((pos.x - crown_c.x) / crown_r_xy, (pos.y - crown_c.y) / crown_r_xy) * 0.72
                          + abs(pos.z - crown_c.z) / crown_r_z * 0.28)
            d_lobe = min(1.0, (pos - l_center).length / max(0.4, l_rx))
            h_norm = max(0.0, min(1.0, (pos.z - z_floor) / max(1.0, h - z_floor)))
            ao = max(0.46, min(1.12, 0.48 + 0.28 * d_crown + 0.14 * d_lobe + 0.24 * h_norm))
            cr = max(0.36, min(1.16, ao * (0.95 + 0.08 * h_norm + lobe_warm)))
            cg = max(0.36, min(1.16, ao * (0.98 + 0.03 * h_norm + lobe_warm * 0.4)))
            cb = max(0.36, min(1.16, ao * (1.03 - 0.06 * h_norm - lobe_warm * 0.5)))

            sx = rng.uniform(*sx_rng) * (0.96 + 0.12 * shell)
            sy = rng.uniform(*sy_rng) * (0.96 + 0.12 * shell)
            f_before = len(bm.faces)
            # Lean 2-axis 3D rosettes on outer shell + 3-axis heart -> 50% fewer tris, 100% 3D volume, ZERO floating puffs!
            _add_3d_foliage_rosette(bm, uv_layer, col_layer, pos, rot_m, sx, sy, mat_idx=1, cup=0.18,
                                    vcol=(cr, cg, cb, 1.0), axes=2)
            for _ in range(len(bm.faces) - f_before):
                face_lobe_map.append(l_center)

    # 5. Weeping Willow: 64 true 3D arched V-folded cascading fronds anchored TIGHTLY inside outer crown (ZERO detached floating drapes!)
    if species == "willow":
        for k in range(64):
            l_center, l_rx, l_rz, _ = lobes[k % len(lobes)]
            ang = k * golden + rng.uniform(-0.16, 0.16)
            r_off = rng.uniform(0.16, l_rx * 0.52)
            out_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
            origin = l_center + Vector((out_dir.x * r_off, out_dir.y * r_off, rng.uniform(-0.12, 0.22)))
            origin.z = min(h * 0.84, max(trunk_h + 1.35, origin.z))
            drape_len = min(origin.z - 0.90, rng.uniform(2.05, 3.10))
            arch_out = rng.uniform(0.24, 0.52)
            frond_w = rng.uniform(0.50, 0.72)
            d_c = min(1.0, math.hypot(origin.x - crown_c.x, origin.y - crown_c.y) / max(1.8, spread))
            h_n = max(0.0, min(1.0, (origin.z - 1.5) / max(1.0, h - 1.5)))
            ao = max(0.54, min(1.08, 0.56 + 0.28 * d_c + 0.22 * h_n))
            nf_w = _add_3d_willow_frond(
                bm, uv_layer, col_layer, origin, out_dir, arch_out, drape_len, frond_w,
                mat_idx=1, vcol=(ao * 0.98, ao * 1.03, ao * 0.94, 1.0),
            )
            for _ in range(nf_w):
                face_lobe_map.append(l_center)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_mat)

    # Apply blended PER-LOBE (62%) + GLOBAL CROWN (38%) spherical outward custom vertex normals on leaf sprigs!
    # Gives EVERY individual billowing foliage cloud rich 3D sunlight wrap & shaded underside depth!
    loop_normals = []
    verts = me.vertices
    leaf_f_i = 0
    for poly in me.polygons:
        is_leaf = (poly.material_index == 1)
        l_ctr = face_lobe_map[leaf_f_i] if (is_leaf and leaf_f_i < len(face_lobe_map)) else crown_c
        if is_leaf:
            leaf_f_i += 1
        for li in poly.loop_indices:
            v = verts[me.loops[li].vertex_index]
            if is_leaf:
                d_l = (v.co - l_ctr)
                d_l = d_l.normalized() if d_l.length > 1e-4 else Vector((0.0, 0.0, 1.0))
                d_g = (v.co - crown_c)
                d_g = d_g.normalized() if d_g.length > 1e-4 else Vector((0.0, 0.0, 1.0))
                n_blend = d_l * 0.62 + d_g * 0.38 + Vector((0.0, 0.0, 0.46))
                loop_normals.append(n_blend.normalized() if n_blend.length > 1e-4 else Vector((0.0, 0.0, 1.0)))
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
    """Realistic stemmed globular ornamental evergreen tree (桂花/球形灌木树, matching step_12_shot_4.png!):
    Clean woody trunk stem + dense 340 shingled small rounded-oval evergreen leaves over a compact interior core
    (eliminates spiky radial fern/agave rosette look!)."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    stem_h = radius * 0.42
    cz = stem_h + radius * 0.72
    center = Vector((0.0, 0.0, cz))

    # Visible woody trunk stem + short forked crown scaffold branches
    _add_tapered_branch(bm, [(0.0, 0.0, -0.04), (0.0, 0.0, stem_h), (0.0, 0.0, cz * 0.88)], [0.085, 0.068, 0.036], segs=7, mat_idx=0)
    for s in range(4):
        az = s * (math.pi * 0.5) + rng.uniform(-0.28, 0.28)
        _add_tapered_branch(
            bm,
            [(0.0, 0.0, stem_h + radius * 0.20), (math.cos(az) * radius * 0.42, math.sin(az) * radius * 0.42, cz + radius * 0.26)],
            [0.036, 0.016], segs=5, mat_idx=0,
        )

    # Snug evergreen interior core (0.78r) flush with dense shingled outer leaves (ZERO floating confetti halo!)
    ret = bmesh.ops.create_icosphere(
        bm, subdivisions=2, radius=radius * 0.78,
        matrix=Matrix.Translation(center) @ Matrix.Diagonal((1.0, 1.0, 0.90, 1.0)),
    )
    vs_core = set(ret["verts"])
    for f in bm.faces:
        if all(v in vs_core for v in f.verts):
            f.material_index = 1
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # 96 fuller tangent-shingled opaque evergreen ovate leaves seated snugly on core surface (cuts 60% tris, zero confetti halo!)
    n_leaves = 96
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for k in range(n_leaves):
        t = (k + 0.5) / n_leaves
        zu = -0.82 + 1.80 * t
        ang = k * golden + rng.uniform(-0.16, 0.16)
        lobe = 1.0 + 0.08 * math.sin(3.0 * ang + 0.6) + 0.05 * math.cos(5.0 * ang)
        shell = (0.78 if (k % 5 == 0) else (0.82 if (k % 2 == 0) else 0.85)) * lobe
        rad = radius * shell * rng.uniform(0.96, 1.03)
        zu_c = max(-0.90, min(0.99, zu + rng.uniform(-0.05, 0.05)))
        xy_r = math.sqrt(max(0.02, 1.0 - zu_c * zu_c))
        normal = Vector((math.cos(ang) * xy_r, math.sin(ang) * xy_r, zu_c * 0.92)).normalized()
        pos = center + Vector((normal.x * rad, normal.y * rad, normal.z * rad * 0.90))
        pos.z = max(stem_h * 0.85, pos.z)
        rot_m = (normal.to_track_quat("Y", "Z").to_matrix()
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Y")
                 @ Matrix.Rotation(rng.uniform(-0.46, 0.46), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.30, 0.30), 3, "Z"))
        sx = rng.uniform(0.118, 0.172)
        sy = rng.uniform(0.148, 0.215)
        _add_rounded_leaf(bm, uv_layer, pos, rot_m, sx, sy, mat_idx=1, cup=0.018)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(spray_mat)
    return me


def _build_purple_shrub_mesh(name, bark_mat, purple_mat, radius=0.72, n_leaves=270, seed=91):
    """Lush rounded Photinia (红叶石楠) shrub: dense fine 7-11cm rounded-oval burgundy leaves with organic irregularity."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    cz = radius * 0.56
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
        bm, subdivisions=2, radius=radius * 0.52,
        matrix=Matrix.Translation(center) @ Matrix.Diagonal((1.0, 1.0, 0.74, 1.0)),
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
        lobe = 1.0 + 0.14 * math.sin(3.0 * ang + 0.5) + 0.07 * math.cos(5.0 * ang)
        shell = (0.56 if (k % 5 == 0) else (0.64 if (k % 2 == 0) else 0.72)) * lobe
        rad = radius * shell * rng.uniform(0.94, 1.02)
        zu_c = max(-0.88, min(0.99, zu + rng.uniform(-0.05, 0.05)))
        xy_r = math.sqrt(max(0.02, 1.0 - zu_c * zu_c))
        normal = Vector((math.cos(ang) * xy_r, math.sin(ang) * xy_r, zu_c * 0.86)).normalized()
        pos = center + Vector((normal.x * rad, normal.y * rad, normal.z * rad * 0.74))
        pos.z = max(0.05, pos.z)
        rot_m = (normal.to_track_quat("Y", "Z").to_matrix()
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Y")
                 @ Matrix.Rotation(rng.uniform(-0.46, 0.46), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.30, 0.30), 3, "Z"))
        sx = rng.uniform(0.092, 0.138)
        sy = rng.uniform(0.118, 0.172)
        _add_rounded_leaf(bm, uv_layer, pos, rot_m, sx, sy, mat_idx=1, cup=0.016)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bark_mat)
    me.materials.append(purple_mat)
    return me


def _build_hedge_pillow_mesh(name, mat, w=1.18, h=0.38, n_leaves=310, seed=112):
    """Velvety Chinese campus trimmed hedge mound: 310 fine rounded-oval leaves over an irregular soft dome core."""
    rng = random.Random(seed)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    rx_max, ry_max = w * 0.50, w * 0.50

    core_rx = rx_max * 0.82
    core_rz = h * 0.74
    ret = bmesh.ops.create_uvsphere(
        bm, u_segments=14, v_segments=7, radius=1.0,
        matrix=Matrix.Translation((0.0, 0.0, h * 0.12)) @ Matrix.Diagonal((core_rx, core_rx, core_rz, 1.0)),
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
        zu = -0.10 + 1.09 * (t ** 0.88)
        zu = max(-0.12, min(0.995, zu + rng.uniform(-0.04, 0.04)))
        ang = k * golden + rng.uniform(-0.20, 0.20)
        xy_r = math.sqrt(max(0.01, 1.0 - zu * zu))
        lobe = 1.0 + 0.10 * math.sin(3.0 * ang) + 0.05 * math.cos(5.0 * ang)
        shell = (0.88 if (k % 4 == 0) else (0.96 if (k % 2 == 0) else 1.04)) * lobe
        px = math.cos(ang) * xy_r * rx_max * shell * rng.uniform(0.94, 1.04)
        py = math.sin(ang) * xy_r * ry_max * shell * rng.uniform(0.94, 1.04)
        pz = h * (0.12 + 0.86 * max(0.0, zu)) * rng.uniform(0.93, 1.05) + rng.uniform(-0.015, 0.022)
        if zu < 0.05:
            pz = max(-0.04, pz - 0.05)
        out_dir = Vector((px / max(0.05, rx_max), py / max(0.05, ry_max), max(0.18, zu * 1.15))).normalized()
        rot_m = (out_dir.to_track_quat("Y", "Z").to_matrix()
                 @ Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi), 3, "Y")
                 @ Matrix.Rotation(rng.uniform(-0.42, 0.42), 3, "X")
                 @ Matrix.Rotation(rng.uniform(-0.30, 0.30), 3, "Z"))
        sx = rng.uniform(0.062, 0.096)
        sy = rng.uniform(0.082, 0.122)
        _add_rounded_leaf(bm, uv_layer, (px, py, pz), rot_m, sx, sy, mat_idx=0, cup=0.013)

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
    if -22.2 <= lx <= 22.2 and 92.0 <= ly <= 124.5:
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
            add_poly(p.get("points", []), 3.8, 1.8, 0.85)
        # Keep the 3 north-of-gym basketball courts + 4.0m fences & East Track-side 4 fenced basketball courts 100% free of trees/shrubs/grass!
        gx_f, gy_f, gang_f = -182.0, -16.0, 0.143
        ca_f, sa_f = math.cos(gang_f), math.sin(gang_f)
        gym_court_rect = []
        for lx_f, ly_f in ((-14.5, 16.0), (44.0, 16.0), (44.0, 55.5), (-14.5, 55.5)):
            wx = gx_f + lx_f * ca_f - ly_f * sa_f
            wy = gy_f + lx_f * sa_f + ly_f * ca_f
            gym_court_rect.append([wx, -wy])
        add_poly(gym_court_rect, 3.6, 1.8, 0.8)
        # Exact East Track-side basketball court fenced clusters (18.8m x 60.4m each + 4.2m tree clearance -> ZERO trees inside or clipping court fences!)
        ca_e, sa_e = math.cos(0.14), math.sin(0.14)
        for ecx_f, ecy_f, ef_w, ef_l in ((145.6, -15.1, 19.6, 61.6), (155.6, -87.9, 19.6, 61.6)):
            ec_rect = []
            for dx_e, dy_e in ((-ef_w * 0.5, -ef_l * 0.5), (ef_w * 0.5, -ef_l * 0.5), (ef_w * 0.5, ef_l * 0.5), (-ef_w * 0.5, ef_l * 0.5)):
                wx_e = ecx_f + dx_e * ca_e - dy_e * sa_e
                wy_e = ecy_f + dx_e * sa_e + dy_e * ca_e
                ec_rect.append([wx_e, -wy_e])
            add_poly(ec_rect, 4.2, 2.2, 1.0)
        # Keep 百味轩 & 思味轩 south entrance plazas clear of shrubs
        for ecx, ecy, hw, hd in ((28.0, 189.2, 14.5, 4.5), (77.2, 204.2, 11.5, 4.5)):
            add_poly([[ecx - hw, -(ecy - hd)], [ecx + hw, -(ecy - hd)], [ecx + hw, -(ecy + hd)], [ecx - hw, -(ecy + hd)]], 1.6, 1.0, 0.6)
        # Keep 明德楼 & 立德楼 inner hardscape blue-bordered activity courtyards 100% clear of stray grass/shrubs!
        for icx, icy, iang, ihw, ihd in (
            (-67.88, -18.83, 0.155, 13.0, 11.0),
            ( 75.77,   5.46, 0.153, 13.0, 11.0),
            ( 88.70, -29.10, 0.153, 16.0, 10.8),
            (-69.60, -55.70, 0.155, 16.0, 10.8),
        ):
            ca_i, sa_i = math.cos(iang), math.sin(iang)
            ic_rect = []
            for dx_i, dy_i in ((-ihw, -ihd), (ihw, -ihd), (ihw, ihd), (-ihw, ihd)):
                wx_i = icx + dx_i * ca_i - dy_i * sa_i
                wy_i = icy + dx_i * sa_i + dy_i * ca_i
                ic_rect.append([wx_i, -wy_i])
            add_poly(ic_rect, 1.0, 0.6, 0.4)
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
        # Keep small bridges, store back walkways, canteen back doors & NEW NW 学海 -> 樱花路 curving stone avenue 100% clear!
        for entry_walk in (
            [(-20.0, 193.9), (-11.5, 195.2)],   # Boys' store front bridge
            [(-47.7, 194.4), (-49.3, 206.0)],   # Boys' store north back walkway
            [(-11.0, 206.8), ( -6.2, 207.6)],   # 百味轩 west back door walkway
            [(102.5, 192.4), (111.1, 193.7)],   # Girls' store front bridge
            [(137.3, 202.8), (135.4, 215.8)],   # Girls' store north back walkway
            [( 90.6, 221.8), ( 98.2, 222.9)],   # 思味轩 east dorm-side door walkway
            [(23.9, 102.0), (20.8, 104.2), (17.2, 108.6), (14.2, 117.5), (10.8, 128.5), (6.8, 139.8), (2.4, 148.0)],  # NW 学海 causeway -> 樱花路 avenue!
            [(17.2, 108.6), (11.5, 111.8), (4.5, 106.5), (-3.5, 95.0), (-12.0, 82.0)],  # NW 学海 -> 至美楼 rear plaza (cleanly north of pond tip)!
            [(55.8, 98.2), (62.8, 96.4), (71.5, 95.8), (81.5, 96.8)],  # 劝学长廊 east exit -> 厚德楼!
        ):
            add_polyline(entry_walk, 4.5, 3.8, 3.6)
        # Keep 劝学长廊 causeway landing & corridor footprint completely clear of trees/shrubs!
        add_poly([[24.8, -104.2], [17.0, -110.8], [13.5, -108.0], [21.5, -100.5]], 3.6, 2.4, 1.6)
        for r_q in osm_data.get("campusRoads", []):
            if r_q.get("id") == 823115618:
                add_polyline(poly_osm_to_bl(r_q.get("points", [])), 6.2, 5.4, 5.2)
                break

    def blocked(self, x, y, is_shrub=False, mode=None):
        m_type = mode or ("shrub" if is_shrub else "tree")
        if _in_phase1_plaza_exclusion(x, y):
            return True
        # Keep Baiweixuan east exterior staircase apron & Siweixuan south plaza/canopy piers 100% clear of shrubs/trees!
        if 40.0 <= x <= 94.0 and 188.0 <= y <= 212.0:
            return True
        if m_type != "ground":
            if -15.0 <= x <= 75.0 and -205.0 <= y <= -140.0:
                return True
            if math.hypot(x + 446.5, y + 109.5) < 5.0:
                return True
        else:
            if math.hypot(x - 29.52, y + 179.70) < 7.8:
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
    if "tree_limewash" not in bpy.data.materials:
        m_ww = bpy.data.materials.new("tree_limewash")
        m_ww.use_nodes = True
        bs = m_ww.node_tree.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.76, 0.74, 0.70, 1.0)
            bs.inputs["Roughness"].default_value = 0.94
        mats["tree_limewash"] = m_ww
    ww_mat = mats.get("tree_limewash") or bpy.data.materials.get("tree_limewash") or mats.get("white_marble")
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
        "Tree_Camphor":      _build_tree_mesh("Proto_Tree_Camphor", "camphor", bark_mat, mats["spray_camphor"], 11),
        "Tree_Camphor_v1":   _build_tree_mesh("Proto_Tree_Camphor_v1", "camphor", bark_mat, mats["spray_camphor"], 111),
        "Tree_Ginkgo":       _build_tree_mesh("Proto_Tree_Ginkgo", "ginkgo", bark_mat, mats["spray_ginkgo"], 22),
        "Tree_Ginkgo_v1":    _build_tree_mesh("Proto_Tree_Ginkgo_v1", "ginkgo", bark_mat, mats["spray_ginkgo"], 122),
        "Tree_Sakura":       _build_tree_mesh("Proto_Tree_Sakura", "sakura", bark_mat, mats["spray_sakura"], 33),
        "Tree_Sakura_v1":    _build_tree_mesh("Proto_Tree_Sakura_v1", "sakura", bark_mat, mats["spray_sakura"], 133),
        "Tree_Magnolia":     _build_tree_mesh("Proto_Tree_Magnolia", "magnolia", bark_mat, mats["spray_magnolia"], 44),
        "Tree_Magnolia_v1":  _build_tree_mesh("Proto_Tree_Magnolia_v1", "magnolia", bark_mat, mats["spray_magnolia"], 144),
        "Tree_Willow":       _build_tree_mesh("Proto_Tree_Willow", "willow", bark_mat, mats["spray_willow"], 55),
        "Shrub_Boxwood":     _build_shrub_mesh("Proto_Shrub_Boxwood", bark_mat, mats["spray_camphor"], None, 0.65, 0.80, 35, 66),
        "Ornamental_Bush":   _build_shrub_mesh("Proto_Ornamental_Bush", bark_mat, mats["spray_camphor"], mats["spray_sakura"], 0.70, 0.90, 36, 77),
        "Topiary_Sphere":    _build_topiary_sphere_mesh("Proto_Topiary_Sphere", bark_mat, mats["leaf_camphor"], 0.95, 96, 88),
        "Purple_Shrub":      _build_purple_shrub_mesh("Proto_Purple_Shrub", bark_mat, mats["hedge_purple"], 0.72, 86, 91),
        "Hedge_Tuft_Green":  _build_hedge_tuft_green_mesh("Proto_Hedge_Tuft_Green", olive_mat, 1.24, 0.40, 96, 112),
        "Hedge_Tuft_Purple": _build_hedge_tuft_purple_mesh("Proto_Hedge_Tuft_Purple", mats["hedge_purple"], 1.20, 0.40, 96, 118),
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
        # Keep curved 2-story A1 Rotunda glass drum sightline cleanly framed (`step_25_shot_5.png`!)
        if key.startswith("Tree_") and (72.0 <= x <= 94.0 and -140.0 <= y <= -114.0):
            return False
        # Alternate organically between v0 and v1 sculptural tree variants so no two neighbors clone each other!
        if f"{key}_v1" in protos and rng.random() < 0.50:
            key = f"{key}_v1"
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
        sz = s * rng.uniform(*(z_scale_rng or (0.94, 1.07)))
        obj.location = (x, y, z)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        obj.scale = (s, s, sz)
        col.objects.link(obj)
        pts_list.append((x, y))
        return True

    # 1. Campus roads & treeRows + lush romantic Sakura Boulevards (迎宾路 & 樱花路!) + fallen petals
    for r in osm_data.get("campusRoads", []):
        nm = r.get("name", "")
        sp, step = next(((s, st) for k, s, st in (
            ("银杏", "Tree_Ginkgo", 10.5),
            ("樱花", "Tree_Sakura", 8.8),
            ("迎宾", "Tree_Sakura", 8.6),
            ("玉兰", "Tree_Magnolia", 13.0),
            ("香樟", "Tree_Camphor", 11.5),
        ) if k in nm), (None, 0.0))
        if not sp:
            continue
        road_s_rng = (1.04, 1.28) if sp == "Tree_Sakura" else (0.92, 1.18)
        for x, y, ux, uy in _resample(poly_osm_to_bl(r.get("points", [])), step):
            nx, ny = -uy, ux
            for sgn in (-4.8, 4.8):
                tx, ty = x + nx * sgn, y + ny * sgn
                if place(sp, tx, ty, min_gap=4.6, s_rng=road_s_rng) and sp in ("Tree_Ginkgo", "Tree_Sakura"):
                    lk = "Fallen_Ginkgo" if sp == "Tree_Ginkgo" else "Fallen_Sakura"
                    place(lk, tx + rng.uniform(-1.1, 1.1), ty + rng.uniform(-1.1, 1.1),
                          mode="ground", min_gap=1.8, z=0.03, s_rng=(0.85, 1.35))

    for tr in osm_data.get("treeRows", []):
        for x, y, _, _ in _resample(poly_osm_to_bl(tr.get("points", [])), 8.5):
            if place("Tree_Ginkgo", x, y, min_gap=4.2):
                place("Fallen_Ginkgo", x + rng.uniform(-0.8, 0.8), y + rng.uniform(-0.8, 0.8),
                      mode="ground", min_gap=1.8, z=0.03, s_rng=(0.85, 1.3))

    # 2. Lakeside Willows, Sakura, Shrubs & ~100 Lakeside Reed clumps (strictly excluded from 劝学长廊 & NW plaza!)
    quanxue_pts = []
    for r_q in osm_data.get("campusRoads", []):
        if r_q.get("id") == 823115618:
            quanxue_pts = poly_osm_to_bl(r_q.get("points", []))
            break

    def _near_quanxue_corridor(px, py, radius=5.6):
        r2 = radius * radius
        for i_q in range(len(quanxue_pts) - 1):
            if _dist_seg_sq(px, py, quanxue_pts[i_q][0], quanxue_pts[i_q][1], quanxue_pts[i_q + 1][0], quanxue_pts[i_q + 1][1]) < r2:
                return True
        return False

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
                # Exclude Xuehai_Waterfront_Terraces, NW corner plaza, AND 劝学长廊 deck/steps so ZERO reeds ever poke through stone!
                in_terrace = (13.5 <= rx <= 35.5 and 44.5 <= ry <= 65.5)
                in_nw_plaza = (8.0 <= rx <= 26.5 and 92.0 <= ry <= 108.5)
                if (_point_in_poly(rx, ry, pts)
                        and not (5.0 <= rx <= 32.0 and 68.0 <= ry <= 94.0)
                        and not in_terrace and not in_nw_plaza
                        and not _near_quanxue_corridor(rx, ry, 5.6)):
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

    # Inside & outer East campus perimeter belt (east of 东足球场/dorms -> crisp real multi-leaf instanced trees, zero cartoon blobs!)
    for idx, y in enumerate(range(-185, 295, 13)):
        for x in (256.0, 274.0, 294.0, 314.0):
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

    # 4. Shuiyunshu Phase 3 courtyard grove (omitted in daytime Xiangyang No.4 campus-only edition!)
    if not daytime:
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

    def _place_circle_tuft_ring(radius, count, key, z_base, north_rise, s_rng, z_scale_rng, r_jitter=0.06, z_jitter=0.06, open_front=False, arc_gap_deg=48.0):
        arc_gap = math.radians(arc_gap_deg)
        for k in range(count):
            jitter = rng.uniform(-.012, .012)
            a = ((_PLAZA_ANG - math.pi * 0.5 + arc_gap) + (math.tau - 2.0 * arc_gap) * (k + 0.5) / count + jitter) if open_front else (math.tau * k / count + jitter)
            rr = radius + rng.uniform(-r_jitter, r_jitter)
            tx = _PLAZA_OX + math.cos(a) * rr
            ty = _PLAZA_OY + math.sin(a) * rr
            tz = z_base + north_rise * _north_fac(a) + rng.uniform(-z_jitter, z_jitter)
            if daytime:
                tz += .18 if radius < 9.4 else .16
            place(key+"_Island" if daytime else key, tx, ty, mode="ground", min_gap=.32, z=tz,
                  s_rng=s_rng, skip_filter=True, z_scale_rng=(.50, .68) if daytime else z_scale_rng)

    # Circular 校徽岛 (20.83, -106.08): outer green & burgundy bands open cleanly on south front arc to reveal 3 curved granite steps (`step_12_shot_4.png` 02:34!)
    _place_circle_tuft_ring(11.32, 104 if daytime else 136, "Hedge_Tuft_Green",  0.50 if daytime else 0.35, 0.06, (0.78, 0.98), (0.86, 1.06), r_jitter=0.04, z_jitter=0.04, open_front=daytime, arc_gap_deg=49.0)
    _place_circle_tuft_ring(10.02, 94 if daytime else 124,  "Hedge_Tuft_Purple", 0.66 if daytime else 0.50, 0.10, (0.78, 0.98), (0.88, 1.08), r_jitter=0.04, z_jitter=0.04, open_front=daytime, arc_gap_deg=49.0)
    _place_circle_tuft_ring(8.46,  108, "Hedge_Tuft_Green",  0.86 if daytime else 0.66, 0.24, (0.80, 1.02), (0.90, 1.10), r_jitter=0.06, z_jitter=0.04)
    # Wide lush inner green hedge mound tightly embracing the tilted white marble crest rim (clear below lower carved text!)
    _place_circle_tuft_ring(6.85,  88,  "Hedge_Tuft_Green",  1.12 if daytime else 0.78, 0.66 if daytime else 0.52, (0.82, 1.02), (0.88, 1.06), r_jitter=0.06, z_jitter=0.04)
    _place_circle_tuft_ring(5.60,  76,  "Hedge_Tuft_Green",  1.10 if daytime else 0.78, 0.68 if daytime else 0.52, (0.80, 0.98), (0.84, 1.02), r_jitter=0.08, z_jitter=0.04)
    _place_circle_tuft_ring(4.52,  68,  "Hedge_Tuft_Green",  1.08 if daytime else 0.78, 0.70 if daytime else 0.52, (0.76, 0.94), (0.80, 0.98), r_jitter=0.05, z_jitter=0.04)

    # 6 prominent lush sculpted globular ornamental trees (~2.2-2.5m crowns) along REAR (north) semicircle per `step_12_shot_4.png`!
    topiary_specs = (
        (22.0,  (1.44, 1.58)),
        (54.0,  (1.66, 1.82)),
        (86.0,  (1.78, 1.94)),
        (118.0, (1.74, 1.90)),
        (150.0, (1.62, 1.78)),
        (178.0, (1.40, 1.54)),
    )
    for deg, sr_t in topiary_specs:
        a = math.radians(deg)
        rad_t = 7.45 if daytime else 8.2
        sx = _PLAZA_OX + math.cos(a) * rad_t
        sy = _PLAZA_OY + math.sin(a) * rad_t
        tz = (0.94 if daytime else 0.76) + (0.28 if daytime else 0.18) * _north_fac(a)
        place("Topiary_Sphere", sx, sy, mode="shrub", min_gap=1.2, z=tz, s_rng=sr_t,
              skip_filter=True, z_scale_rng=(0.94, 1.14))

    # Open Stone Book centered on exact South Gate axis (29.52, -179.70, rot 0.1348): closed 4-sided fuzzy hedge rings!
    _BOOK_OX, _BOOK_OY, _BOOK_ANG = 29.52, -179.70, 0.1348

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

    # Open Stone Book centered on exact South Gate axis (29.52, -179.70, rot 0.1348): organic double-staggered leafy shrubs!
    _place_square_tuft_ring(5.06, "Hedge_Tuft_Purple", 0.24, 0.56, 1.88, (0.76, 0.98), (0.92, 1.24))
    _place_square_tuft_ring(5.48, "Hedge_Tuft_Purple", 0.22, 0.58, 1.88, (0.74, 0.96), (0.88, 1.18))
    _place_square_tuft_ring(6.32, "Hedge_Tuft_Green",  0.20, 0.58, 1.88, (0.78, 1.00), (0.86, 1.16))
    _place_square_tuft_ring(6.72, "Hedge_Tuft_Green",  0.18, 0.60, 1.88, (0.74, 0.96), (0.82, 1.10))

    # 4 slender ornamental whitewashed trees planted directly inside the 4 cantilevered Xuehai lakeside stone planters (strictly clear of `劝学长廊`!)
    _hd_x, _hd_y, _hd_r = 70.02, 79.02, -math.pi * 0.5 + 0.140
    for idx_hp, pl_u in enumerate((-11.6, -5.4, 7.6, 13.6)):
        hx_p, hy_p = _l2w(_hd_x, _hd_y, _hd_r, pl_u, -14.2)
        place("Tree_Magnolia" if idx_hp % 2 == 0 else "Tree_Ginkgo", hx_p, hy_p, mode="tree",
              min_gap=1.2, z=0.48, s_rng=(0.64, 0.76), skip_filter=True)
        place("Shrub_Boxwood", hx_p + 0.35, hy_p + 0.35, mode="shrub", min_gap=0.4, z=0.48, s_rng=(0.52, 0.64), skip_filter=True)

    # Real instanced multi-leaf trees along north canteen background park belt (y~365..405) replacing deleted city-road sphere blobs!
    for idx_nt, nx_t in enumerate(range(-180, 270, 18)):
        tx_n = float(nx_t) + rng.uniform(-3.0, 3.0)
        ty_n = 392.0 + rng.uniform(-14.0, 14.0)
        tkey_n = "Tree_Ginkgo" if idx_nt % 3 == 0 else ("Tree_Camphor" if idx_nt % 2 == 0 else "Tree_Magnolia")
        place(tkey_n, tx_n, ty_n, mode="tree", min_gap=7.5, z=0.05, s_rng=(1.05, 1.38), skip_filter=True)

    # 1 signature weeping willow right on the 学海 Circular Tree Island (exempt from water polygon)
    place("Tree_Willow", 35.0, 62.0, mode="tree", min_gap=1.0, z=0.45, s_rng=(1.08, 1.15), skip_filter=True)

    # Organic leafy Hedge_Tuft cushions filling all 5 Xuehai_Waterfront_Terraces granite-curbed planter beds (ZERO Lego boxes!)
    if daytime:
        ang_xt = 0.14
        ca_x, sa_x = math.cos(ang_xt), math.sin(ang_xt)
        xt_islands = (
            (20.6, 53.5, 5.2, 3.2, 0.38, "Hedge_Tuft_Green"),
            (26.2, 54.3, 5.6, 3.6, 0.36, "Hedge_Tuft_Purple"),
            (31.4, 52.1, 4.8, 3.4, 0.34, "Hedge_Tuft_Green"),
            (24.0, 57.5, 4.4, 2.6, 0.30, "Hedge_Tuft_Green"),
            (29.8, 56.7, 4.2, 2.6, 0.28, "Hedge_Tuft_Purple"),
        )
        for ix, iy, iw, idp, iz, hkey in xt_islands:
            bw_i, bd_i = iw - 1.15, idp - 1.00
            nx_i = max(2, int(round(bw_i / 0.82)))
            ny_i = max(2, int(round(bd_i / 0.82)))
            for gx_i in range(nx_i):
                for gy_i in range(ny_i):
                    lx_i = -bw_i * 0.5 + (bw_i * (gx_i + 0.5) / nx_i) + rng.uniform(-0.10, 0.10)
                    ly_i = -bd_i * 0.5 + (bd_i * (gy_i + 0.5) / ny_i) + rng.uniform(-0.10, 0.10)
                    wx_i = ix + lx_i * ca_x - ly_i * sa_x
                    wy_i = iy + lx_i * sa_x + ly_i * ca_x
                    place(hkey, wx_i, wy_i, mode="ground", min_gap=0.35, z=iz + 0.14 + rng.uniform(-0.02, 0.04),
                          s_rng=(0.82, 1.06), skip_filter=True, z_scale_rng=(0.90, 1.24))

    # Lush E/W 至善广场 promenade lawn beds + double-sided shaded campus avenues (`step_12_shot_1.png` & `step_12_shot_4.png`!)
    # Updated beds in build_campus_arch.py: lx=±28.0, (ly, blen) in ((33.5, 16.5), (52.5, 14.5), (82.0, 15.5)), z=0.17
    if daytime:
        from materials import _make_alpha_foliage
        sample = protos["Tree_Ginkgo"].copy()
        sample.materials[1] = _make_alpha_foliage("spray_ginkgo_walk", "leaf_spray_ginkgo.png",
                                                  translucent=0.34, rough=0.62, tint_var=0.06)
        protos["Tree_Ginkgo_Walk"] = sample
        counts["Tree_Ginkgo_Walk"] = 0
    prom_trees = ("Tree_Camphor", "Tree_Camphor", "Tree_Magnolia", "Tree_Ginkgo")
    bed_specs = ((33.5, 16.5), (52.5, 14.5), (82.0, 15.5))
    for side in (-1.0, 1.0):
        # 2 naturally asymmetric specimen trees flanking circular roundabout's north transition (`step_12_shot_4.png`!)
        if daytime:
            ax_s, ay_s = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 23.8, 19.6 + (1.4 if side > 0 else -0.8))
            sp_flank = "Tree_Camphor" if side < 0 else "Tree_Magnolia"
            sr_flank = (1.18, 1.28) if side < 0 else (1.32, 1.44)
            if place(sp_flank, ax_s, ay_s, mode="tree", min_gap=3.2, z=0.04, s_rng=sr_flank, skip_filter=True):
                _add_mulch_mound(ax_s, ay_s, 1.65, 1.65, z_base=0.025, height=0.042, rot_z=_PLAZA_ANG, segs=12, check_flt=False)

        for b_idx, (bed_cy, blen) in enumerate(bed_specs):
            half_b = blen * 0.5 - 1.3
            # Continuous layered shrub/hedge softening along both inner & outer bed margins (inset neatly off stone curbs!)
            n_sh = max(4, int(round(blen / 2.2)))
            for j in range(n_sh):
                dy = -half_b + (2.0 * half_b) * (j / max(1, n_sh - 1))
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * (25.2 + rng.uniform(-0.35, 0.35)), bed_cy + dy)
                kind = "Topiary_Sphere" if (b_idx + j) % 3 == 0 else ("Purple_Shrub" if (b_idx + j) % 3 == 1 else "Shrub_Boxwood")
                sr = (0.76, 0.96) if kind != "Shrub_Boxwood" else (0.86, 1.06)
                place(kind, tx, ty, mode="shrub", min_gap=1.25, z=0.17, s_rng=sr, skip_filter=True)
                # Outer walkway-side lush shrub transition (strictly inside curbed bed margin!)
                ox_s, oy_s = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * (30.8 + rng.uniform(-0.30, 0.30)), bed_cy + dy)
                place("Hedge_Tuft_Green" if j % 2 == 0 else "Hedge_Tuft_Purple", ox_s, oy_s,
                      mode="ground", min_gap=0.85, z=0.16, s_rng=(0.74, 0.96), skip_filter=True, z_scale_rng=(0.78, 1.02))
            # 3 staggered lush mature shade trees per bed (keep Zone C axial entrance & trees.png sightline cleanly framed!)
            if b_idx == 0:
                tree_dys = (-half_b + 3.4, 1.8, half_b - 0.5)
            elif b_idx == 2:
                tree_dys = (-half_b + 2.4, 1.2, half_b - 0.4)
            else:
                tree_dys = (-half_b + 0.8, 0.2, half_b - 0.8)
            for j, dy in enumerate(tree_dys):
                lx_t = side * (27.4 + (0.60 if j == 1 else -0.55))
                tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, lx_t, bed_cy + dy)
                tree = prom_trees[(b_idx * 3 + j) % len(prom_trees)]
                if daytime and side < 0 and tree == "Tree_Ginkgo":
                    tree = "Tree_Ginkgo_Walk"
                if place(tree, tx, ty, mode="tree", min_gap=3.6, z=0.17,
                         s_rng=(1.02, 1.24), skip_filter=True):
                    _add_mulch_mound(tx, ty, 1.38, 1.38, z_base=0.173, height=0.040, rot_z=_PLAZA_ANG, segs=12, check_flt=False)
                    for k_sk in range(5):
                        ang_sk = k_sk * (math.tau / 5.0) + rng.uniform(-0.30, 0.30)
                        r_sk = rng.uniform(0.76, 1.08)
                        skx, sky = tx + math.cos(ang_sk) * r_sk, ty + math.sin(ang_sk) * r_sk
                        sk_key = "Hedge_Tuft_Green" if (k_sk + j) % 2 == 0 else "Hedge_Tuft_Purple"
                        place(sk_key, skx, sky, mode="ground", min_gap=0.45, z=0.16,
                              s_rng=(0.68, 0.88), skip_filter=True, z_scale_rng=(0.74, 0.96))

        # Building-side lush tree row + understory hedge belt hugging Mingde (west) & Lide (east) plinths (`step_12_shot_1.png`!)
        if daytime:
            av_lys = (21.5, 34.5, 41.8, 49.0, 56.0, 78.5, 86.0, 108.5)
            for av_i, av_ly in enumerate(av_lys):
                lx_av = side * (42.8 + rng.uniform(-0.4, 0.5))
                tx_a, ty_a = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, lx_av, av_ly + rng.uniform(-0.5, 0.5))
                sp_a = "Tree_Camphor" if av_i % 3 != 2 else "Tree_Magnolia"
                if place(sp_a, tx_a, ty_a, mode="tree", min_gap=4.2, z=0.03, s_rng=(0.86, 1.10), skip_filter=True):
                    _add_mulch_mound(tx_a, ty_a, 1.12, 1.12, z_base=0.022, height=0.036, rot_z=_PLAZA_ANG, segs=12, check_flt=True)
                    for k_u in (-1.6, 0.0, 1.6):
                        sh_x, sh_y = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * (42.4 + rng.uniform(-0.3, 0.4)), av_ly + k_u)
                        if any(math.hypot(sh_x - px, sh_y - py) < 11.2 for px, py in (
                            (-44.4, -18.5), (-39.9, -49.4), (52.8, 2.5), (58.6, -32.1)
                        )):
                            continue
                        place("Shrub_Boxwood" if (av_i + int(k_u)) % 2 == 0 else "Hedge_Tuft_Green",
                              sh_x, sh_y, mode="shrub", min_gap=0.95, z=0.03, s_rng=(0.70, 0.90), skip_filter=False)

        # Manicured shrubs tucked cleanly INSIDE the 2 squared granite stair-cheek planter boxes (lx=±11.4, ly=105.6, z=1.08m — 1:1 to real photo!)
        cx_f, cy_f = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 11.4, 105.6)
        place("Hedge_Tuft_Green", cx_f, cy_f, mode="ground", min_gap=0.5, z=1.08, s_rng=(1.05, 1.20), skip_filter=True, z_scale_rng=(0.95, 1.15))
        # Graceful slender ornamental trees framing the 1F undercroft flanks beside the grand library staircase (1:1 to real side photo!)
        tx_z, ty_z = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side * 21.8, 114.8)
        place("Tree_Camphor" if side > 0 else "Tree_Magnolia", tx_z, ty_z, mode="tree", min_gap=3.0, z=0.05, s_rng=(0.64, 0.74), skip_filter=True)

        # South Gate flanking curbed beds (gx=±44.0, gy∈[-11.7..3.7], z=0.17)
        for j, gy_off in enumerate((-10.2, -7.2, -4.0, -0.8, 2.2)):
            sx_g, sy_g = _l2w(_GATE_OX, _GATE_OY, _GATE_ANG, side * 44.0, gy_off)
            kind = "Topiary_Sphere" if j % 2 == 1 else "Purple_Shrub"
            sr = (0.82, 0.92) if kind == "Topiary_Sphere" else (0.86, 1.00)
            place(kind, sx_g, sy_g, mode="shrub", min_gap=1.4, z=0.17, s_rng=sr, skip_filter=True)

    # 5b. South Gate SE & SW lush lawns: camphor/ginkgo/sakura groves with grounded mulch collars & tight shrub skirts
    lawn_trees = ("Tree_Camphor", "Tree_Sakura", "Tree_Ginkgo", "Tree_Magnolia")
    for (lx0, lx1), (ly0, ly1), step_x, step_y in (
        ((-214.0, -58.0), (-206.0, -142.0), 13.0, 12.5),  # SW lawn (parking lot & forecourt excluded)
        ((80.0,   258.0), (-184.0, -124.0), 13.0, 12.5),  # SE lawn (forecourt excluded)
    ):
        gx, k = lx0, 0
        while gx <= lx1:
            gy = ly0
            while gy <= ly1:
                jx, jy = gx + rng.uniform(-2.6, 2.6), gy + rng.uniform(-2.6, 2.6)
                if place(lawn_trees[k % 4], jx, jy, min_gap=6.2, s_rng=(0.94, 1.22)):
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
        (-44.4, -18.5),   # 明德楼 North Courtyard portal
        (-39.9, -49.4),   # 明德楼 TRUE South-Center main entrance
        ( 52.8,   2.5),   # 立德楼 North Courtyard portal
        ( 58.6, -32.1),   # 立德楼 TRUE South-Center main entrance
        ( 70.0,  79.0),   # 厚德楼 portico
        (100.5, -114.0),  # 至善楼 recessed 1F south entrance
        (-22.5, -119.3),  # 至真楼 SE 1F entrance center
        (-19.5, -112.0),  # 至真楼 SE 1F entrance north forecourt
        (-18.0, -125.5),  # 至真楼 SE 1F entrance south forecourt
        (  3.12,  15.72), # 至美楼 entrance stairs
        ( 28.0,  189.2),  # 百味轩 portico
        ( 77.2,  204.2),  # 思味轩 portico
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

    # 6. Tulip_Patch instances along Mingde/Lide porticos (Shuiyunshu omitted in daytime campus-only edition!)
    tulip_pts = [(-30.0, -56.0 + k * 4.0) for k in range(12)] + [(42.0, -44.0 + k * 4.0) for k in range(12)]
    if not daytime:
        tulip_pts += [(-452.0 - k * 2.8, -100.5) for k in range(17)] + [(-452.0 - k * 2.8, -124.5) for k in range(17)]
    for bx, by in tulip_pts:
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
        # BV1Ga411x7DX 00:11 and 02:34. Stay strictly INSIDE the 3 updated curbed beds so the paved cross-axis
        # entrance gap (ly in [60.5..74.0]) stays 100% open & clean (`step_65_shot_2.png`!)
        for side in (-1, 1):
            for centre, deltas in ((33.5, (-2.6, 1.8, 5.8)), (52.5, (-4.8, 4.8)), (82.0, (-3.0, 1.4, 5.4))):
                for delta in deltas:
                    tx, ty = _l2w(_PLAZA_OX, _PLAZA_OY, _PLAZA_ANG, side*26.2, centre+delta)
                    if place("Tree_Camphor", tx, ty, min_gap=3.35, z=.17, s_rng=(.88, 1.06), skip_filter=True):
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
