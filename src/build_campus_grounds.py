"""1:1 Photorealistic Campus Grounds Builder for Xiangyang No.4 High School:
- 学海 & Southwest Reflective Lakes (stepped wet/dry granite embankment, boulders, cupped lotus leaves & blossoms)
- Photo-Exact 劝学长廊 (curved dark-charcoal steel C-ribs, inscribed vertical timber planks casting diagonal shadows)
- 彩虹桥 arched footbridge & 梦想乐章 pergola
- 东西 400m Standard Stadiums (8-lane track markings, soccer pitch lines, 3D goals, 18m floodlight towers) & 31 sports courts
- Campus internal roads, granite curbs, blue-white street signs, noticeboards, benches+bins, winter-only bicycle sheds & 60 streetlamps.
"""
import math
import random
import bmesh
import bpy
from mathutils import Vector, Matrix

from geom import (
    osm_to_bl,
    poly_osm_to_bl,
    ensure_ccw,
    poly_center,
    poly_longest_angle,
    get_collection,
    add_box,
    finish_bmesh_object,
    create_ground_polygon,
    create_road_ribbon,
    create_image_quad,
)


def _resample_polyline(pts, step):
    """Resamples a 2D polyline at uniform `step` spacing, returning [(x, y, ux, uy)]."""
    if len(pts) < 2:
        return []
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]
    if total < 0.1:
        return []
    out, seg, d = [], 0, 0.0
    while d <= total + 1e-4:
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


def _add_cyl(bm, p1, p2, radius, segs=8, mat_idx=0):
    """Adds a 3D cylindrical segment between two 3D points."""
    v1, v2 = Vector(p1), Vector(p2)
    vec = v2 - v1
    length = vec.length
    if length < 1e-4:
        return
    rot = vec.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    mat = Matrix.Translation((v1 + v2) * 0.5) @ rot
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=length, matrix=mat
    )
    linked = set()
    for v in ret["verts"]:
        linked.update(v.link_faces)
    for f in linked:
        f.material_index = mat_idx


def _add_uv_box(bm, uv_layer, cx, cy, cz, sx, sy, sz, mat_idx=0, rot_z=0.0):
    """Adds a box with clean [0,1] planar UVs on its vertical faces for inscribed timber planks."""
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv


def _offset_closed_poly(pts, dist):
    """Offsets a CCW 2D closed polygon outward by `dist` meters (deduplicating closing verts)."""
    clean = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-3:
            clean.append(p)
    if len(clean) >= 2 and math.hypot(clean[-1][0] - clean[0][0], clean[-1][1] - clean[0][1]) <= 1e-3:
        clean.pop()
    pts = clean
    n = len(pts)
    if n < 3:
        return pts
    out = []
    for i in range(n):
        p0, p1, p2 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        e1 = Vector((p1[0] - p0[0], p1[1] - p0[1]))
        e2 = Vector((p2[0] - p1[0], p2[1] - p1[1]))
        if e1.length < 1e-4 or e2.length < 1e-4:
            out.append(p1)
            continue
        e1.normalize(); e2.normalize()
        n1, n2 = Vector((e1.y, -e1.x)), Vector((e2.y, -e2.x))
        bis = n1 + n2
        if bis.length < 1e-4:
            bis = n1
        else:
            bis.normalize()
            denom = max(0.35, bis.dot(n1))
            bis *= 1.0 / denom
        out.append((p1[0] + bis.x * dist, p1[1] + bis.y * dist))
    return out


_PLAZA_CX, _PLAZA_CY, _PLAZA_ROT = 20.83, -106.08, 0.142
_PLAZA_RING_R = 25.4
_GATE_CX, _GATE_CY, _GATE_ROT = 31.0, -176.0, 0.1348


def _smooth_polyline(pts, iters=2):
    """Chaikin corner-smoothing preserving exact start and end anchor points."""
    cur = list(pts)
    for _ in range(iters):
        if len(cur) < 3:
            break
        nxt = [cur[0]]
        for i in range(len(cur) - 1):
            x0, y0 = cur[i]
            x1, y1 = cur[i + 1]
            nxt.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            nxt.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        nxt.append(cur[-1])
        cur = nxt
    return cur


def _add_flat_annulus(bm, cx, cy, r_in, r_out, z_bot, z_top, segs=96, mat_idx=0):
    """Builds a closed hollow concentric flat ring annulus with zero z-fighting."""
    bi, bo, ti, to = [], [], [], []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        bi.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z_bot)))
        bo.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z_bot)))
        ti.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z_top)))
        to.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z_top)))
    for k in range(segs):
        kn = (k + 1) % segs
        for fv in (
            (ti[k], to[k], to[kn], ti[kn]),
            (bo[k], bi[k], bi[kn], bo[kn]),
            (bo[k], bo[kn], to[kn], to[k]),
            (bi[kn], bi[k], ti[k], ti[kn]),
        ):
            try:
                bm.faces.new(fv).material_index = mat_idx
            except ValueError:
                pass


def _world_to_frame(x, y, ox, oy, ang):
    """Transforms world (x, y) into local coordinates of a frame at (ox, oy) rotated by ang."""
    c, s = math.cos(-ang), math.sin(-ang)
    dx, dy = x - ox, y - oy
    return (dx * c - dy * s, dx * s + dy * c)


def _in_plaza_clearance(x, y, margin=0.0):
    """True inside the Circular 校徽 Ring Plaza (r=25.4m) or central 至善广场 rectangle (rotated frame)."""
    if math.hypot(x - _PLAZA_CX, y - _PLAZA_CY) < (_PLAZA_RING_R + margin):
        return True
    lx, ly = _world_to_frame(x, y, _PLAZA_CX, _PLAZA_CY, _PLAZA_ROT)
    return abs(lx) <= (20.0 + margin) and (16.0 - margin) <= ly <= (92.0 + margin)


def _in_plaza_stone_foot(x, y, margin=0.0):
    """True inside any stone slab of Zhishan_Plaza_Stone (used to keep raised curbs/lamps off plaza stone)."""
    lx, ly = _world_to_frame(x, y, _PLAZA_CX, _PLAZA_CY, _PLAZA_ROT)
    if math.hypot(lx, ly) <= (25.5 + margin):
        return True
    if abs(lx) <= (21.0 + margin) and (-49.5 - margin) <= ly <= (-21.0 + margin):
        return True
    if abs(lx) <= (20.0 + margin) and (16.0 - margin) <= ly <= (92.0 + margin):
        return True
    if abs(lx) <= (22.0 + margin) and (92.0 - margin) <= ly <= (117.5 + margin):
        return True
    if (20.0 - margin) <= abs(lx) <= (34.8 + margin) and (21.0 - margin) <= ly <= (116.0 + margin):
        return True
    gx, gy = _world_to_frame(x, y, _GATE_CX, _GATE_CY, _GATE_ROT)
    return abs(gx) <= (52.5 + margin) and abs(gy) <= (19.0 + margin)


def _bisect_plaza_edge(p_out, p_in, margin=0.0):
    """Finds boundary point just outside the plaza clearance zone along p_out -> p_in."""
    lo, hi = 0.0, 1.0
    for _ in range(12):
        mid = 0.5 * (lo + hi)
        mx = p_out[0] + (p_in[0] - p_out[0]) * mid
        my = p_out[1] + (p_in[1] - p_out[1]) * mid
        if _in_plaza_clearance(mx, my, margin):
            hi = mid
        else:
            lo = mid
    return (p_out[0] + (p_in[0] - p_out[0]) * lo, p_out[1] + (p_in[1] - p_out[1]) * lo)


def _clip_polyline_outside_plaza(pts, step=0.8, margin=0.0):
    """Splits a 2D polyline outside plaza clearance, preserving original corners for clean low-poly ribbons."""
    runs, cur = [], []
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        elen = math.hypot(x2 - x1, y2 - y1)
        if elen < 1e-4:
            continue
        n = max(1, int(math.ceil(elen / step)))
        prev_p = (x1, y1)
        prev_in = _in_plaza_clearance(x1, y1, margin)
        if not prev_in and not cur:
            cur.append(prev_p)
        for k in range(1, n + 1):
            t = k / n
            p = (x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            p_in = _in_plaza_clearance(p[0], p[1], margin)
            if not prev_in and p_in:
                cur.append(_bisect_plaza_edge(prev_p, p, margin))
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
            elif prev_in and not p_in:
                edge = _bisect_plaza_edge(p, prev_p, margin)
                cur = [edge]
            prev_p, prev_in = p, p_in
        if not prev_in:
            if not cur:
                cur.append(prev_p)
            elif math.hypot(prev_p[0] - cur[-1][0], prev_p[1] - cur[-1][1]) > 1e-4:
                cur.append(prev_p)
    if len(cur) >= 2:
        runs.append(cur)
    return [r for r in runs if sum(math.hypot(r[j + 1][0] - r[j][0], r[j + 1][1] - r[j][1]) for j in range(len(r) - 1)) > 0.6]


def _nearest_on_polylines(x, y, polylines):
    """Returns (dist, px, py, ux, uy) for closest point to (x, y) across polylines."""
    best = (1e9, x, y, 1.0, 0.0)
    for pts in polylines:
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            if l2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
            px, py = ax + dx * t, ay + dy * t
            d = math.hypot(x - px, y - py)
            if d < best[0]:
                l = math.sqrt(l2)
                best = (d, px, py, dx / l, dy / l)
    return best


def _add_oriented_beam(bm, p1, p2, width, height, mat_idx=0):
    """Adds a 3D rectangular bar spanning p1 -> p2 with horizontal width and vertical-up height."""
    v1, v2 = Vector(p1), Vector(p2)
    vec = v2 - v1
    length = vec.length
    if length < 1e-4:
        return
    fwd = vec / length
    up = Vector((0.0, 0.0, 1.0))
    side = fwd.cross(up)
    if side.length < 1e-4:
        side = Vector((1.0, 0.0, 0.0))
    else:
        side.normalize()
    ortho_up = side.cross(fwd).normalized()
    rot = Matrix((
        (fwd.x, side.x, ortho_up.x, 0.0),
        (fwd.y, side.y, ortho_up.y, 0.0),
        (fwd.z, side.z, ortho_up.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat = Matrix.Translation((v1 + v2) * 0.5) @ rot @ Matrix.Diagonal((length, width, height, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    linked = set()
    for v in ret["verts"]:
        linked.update(v.link_faces)
    for f in linked:
        f.material_index = mat_idx


def _add_thick_quad(bm, p00, p10, p11, p01, thickness, mat_idx=0):
    """Adds a double-sided solidified quad panel centered on p00..p11->p01."""
    v00, v10, v11, v01 = Vector(p00), Vector(p10), Vector(p11), Vector(p01)
    n = (v10 - v00).cross(v01 - v00)
    if n.length < 1e-6:
        return
    off = n.normalized() * (thickness * 0.5)
    top = [bm.verts.new(p + off) for p in (v00, v10, v11, v01)]
    bot = [bm.verts.new(p - off) for p in (v00, v10, v11, v01)]
    faces_defs = [
        top, list(reversed(bot)),
        (top[0], bot[0], bot[1], top[1]),
        (top[1], bot[1], bot[2], top[2]),
        (top[2], bot[2], bot[3], top[3]),
        (top[3], bot[3], bot[0], top[0]),
    ]
    for fv in faces_defs:
        try:
            bm.faces.new(fv).material_index = mat_idx
        except ValueError:
            pass


def _build_lakes(osm_data, mats, col):
    """Builds 学海 & southwest ponds with riverbed, stepped wet/dry shoreline curb, water, rocks & lotus."""
    rng = random.Random(42)
    bm_curb = bmesh.new()
    bm_rock = bmesh.new()
    bm_lotus = bmesh.new()
    lake_count = 0

    # Pre-fetch 劝学长廊 (823115618) centerline so lake curbs & shoreline boulders NEVER poke up through the pergola walkway (`inside.png`)!
    qx_pts = next((poly_osm_to_bl(r["points"]) for r in osm_data.get("campusRoads", []) if r.get("id") == 823115618), [])
    def _near_quanxue(px_q, py_q, margin=3.4):
        if len(qx_pts) < 2:
            return False
        return _nearest_on_polylines(px_q, py_q, [qx_pts])[0] < margin

    for w in osm_data.get("water", []):
        if w.get("id") == 958992294:
            continue
        c = w.get("center", [0, 0])
        if not (c[0] > -260 and c[1] < 200):
            continue
        pts = ensure_ccw(poly_osm_to_bl(w.get("points", [])))
        if len(pts) < 3:
            continue
        lake_count += 1
        wid = w["id"]

        create_ground_polygon(f"Lake_{wid}_Riverbed", pts, -0.45, mats["paver_dark"], col)
        create_ground_polygon(f"Lake_{wid}_Surface", pts, 0.22, mats["water_lake"], col)

        # Stepped granite embankment curb ONLY along outer perimeter (hollow center!)
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            elen = math.hypot(dx, dy)
            if elen < 0.2:
                continue
            ang = math.atan2(dy, dx)
            nx, ny = dy / elen, -dx / elen  # outward normal for CCW polygon
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            if not _near_quanxue(mx, my, margin=3.5) and math.hypot(mx - 20.6, my - 104.2) > 4.2:
                # Lower wet dark granite band z=0.0..0.24 (mat 0 = paver_dark)
                add_box(bm_curb, mx + nx * 0.12, my + ny * 0.12, 0.12, elen + 0.22, 0.55, 0.24, mat_idx=0, rot_z=ang)
                # Upper dry warm stone coping z=0.24..0.42 (mat 1 = granite_warm)
                add_box(bm_curb, mx + nx * 0.34, my + ny * 0.34, 0.33, elen + 0.28, 0.44, 0.18, mat_idx=1, rot_z=ang)

            # Lakeside boulders & cupped lotus clusters along shore (strictly clear of 劝学长廊 walkway!)
            if elen > 2.5 and rng.random() < 0.65:
                t = rng.uniform(0.2, 0.8)
                bx = x1 + dx * t - nx * rng.uniform(0.25, 0.75)
                by = y1 + dy * t - ny * rng.uniform(0.25, 0.75)
                if _near_quanxue(bx, by, margin=3.8) or math.hypot(bx - 20.6, by - 104.2) < 5.8:
                    continue
                rad = rng.uniform(0.32, 0.68)
                m = Matrix.Translation((bx, by, 0.16)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Diagonal((1.2, 0.9, 0.65, 1.0))
                ret = bmesh.ops.create_icosphere(bm_rock, subdivisions=2, radius=rad, matrix=m)
                for v in ret["verts"]:
                    v.co.x += rng.uniform(-0.05, 0.05)
                    v.co.y += rng.uniform(-0.05, 0.05)
                    v.co.z += rng.uniform(-0.03, 0.04)

            if elen > 3.0 and rng.random() < 0.55:
                for _ in range(rng.randint(2, 4)):
                    t = rng.uniform(0.15, 0.85)
                    lx = x1 + dx * t - nx * rng.uniform(1.1, 2.8)
                    ly = y1 + dy * t - ny * rng.uniform(1.1, 2.8)
                    lrad = rng.uniform(0.20, 0.34)
                    lm = Matrix.Translation((lx, ly, 0.26))
                    lret = bmesh.ops.create_cone(
                        bm_lotus, cap_ends=False, cap_tris=False, segments=12,
                        radius1=0.015, radius2=lrad, depth=0.065, matrix=lm
                    )
                    lverts = set(lret["verts"])
                    for f in bm_lotus.faces:
                        if all(v in lverts for v in f.verts):
                            f.material_index = 0
                    if rng.random() < 0.38:
                        bm_mat = Matrix.Translation((lx + rng.uniform(-0.08, 0.08), ly + rng.uniform(-0.08, 0.08), 0.31))
                        bret = bmesh.ops.create_icosphere(bm_lotus, subdivisions=1, radius=0.075, matrix=bm_mat)
                        bverts = set(bret["verts"])
                        for f in bm_lotus.faces:
                            if all(v in bverts for v in f.verts):
                                f.material_index = 1

    finish_bmesh_object(bm_curb, "Lakes_Embankment_Curbs", [mats["paver_dark"], mats["granite_warm"]], col)
    finish_bmesh_object(bm_rock, "Lakes_Granite_Boulders", [mats["granite_grey"]], col)
    finish_bmesh_object(bm_lotus, "Lakes_Lotus_Clusters", [mats["leaf_camphor"], mats["leaf_sakura"]], col)

    # Iconic 学海 (789820672) circular planted tree island centered at (35.0, 62.0)
    if any(w.get("id") == 789820672 for w in osm_data.get("water", [])):
        ix, iy, r_out, r_in, segs = 35.0, 62.0, 5.20, 4.72, 48
        bm_isl = bmesh.new()  # 0=granite_grey, 1=lawn_grass
        outer_bot, outer_top, inner_bot, inner_top = [], [], [], []
        lawn_ring = []
        for s in range(segs):
            th = (2.0 * math.pi * s) / segs
            ca, sa = math.cos(th), math.sin(th)
            outer_bot.append(bm_isl.verts.new((ix + r_out * ca, iy + r_out * sa, 0.0)))
            outer_top.append(bm_isl.verts.new((ix + r_out * ca, iy + r_out * sa, 0.48)))
            inner_bot.append(bm_isl.verts.new((ix + r_in * ca, iy + r_in * sa, 0.0)))
            inner_top.append(bm_isl.verts.new((ix + r_in * ca, iy + r_in * sa, 0.48)))
            lawn_ring.append(bm_isl.verts.new((ix + (r_in + 0.04) * ca, iy + (r_in + 0.04) * sa, 0.46)))
        for s in range(segs):
            ns = (s + 1) % segs
            for fv in (
                (outer_bot[s], outer_bot[ns], outer_top[ns], outer_top[s]),
                (outer_top[s], outer_top[ns], inner_top[ns], inner_top[s]),
                (inner_top[s], inner_top[ns], inner_bot[ns], inner_bot[s]),
            ):
                bm_isl.faces.new(fv).material_index = 0
        bm_isl.faces.new(lawn_ring).material_index = 1
        finish_bmesh_object(bm_isl, "Xuehai_Tree_Island", [mats["granite_grey"], mats["lawn_grass"]], col)
        # (Removed legacy floating square pads at py=107.5; replaced by curved 3-tier landward granite amphitheater
        #  terrace along 劝学长廊 and the real NW 学海 corner plaza + curving stone avenue to 樱花路!)

    return lake_count


def _build_pergolas_and_bridges(osm_data, mats, col, *, daytime=False):
    """Builds photo-exact 劝学长廊, 彩虹桥 arched footbridge & 梦想乐章 pergola."""
    roads = {r["id"]: r for r in osm_data.get("campusRoads", [])}

    # 1. PHOTO-EXACT 劝学长廊 (id=823115618, 1:1 to step_21_shot_6 & quanxue_top_s27_6):
    # Mono-pitched dark-steel portal frames + alternating pure wooden open-slat louvered roof/wall bays
    # and completely open sky bays (ZERO glass roof!) + 3-tier zig-zag water steps + 3-tier curved landward amphitheater steps
    # + smooth 3-step exit transitions & NW 学海 granite corner plaza connecting directly to 樱花路!
    if 823115618 in roads:
        pts = poly_osm_to_bl(roads[823115618]["points"])
        create_road_ribbon("Quanxue_Corridor_Deck", pts, 4.6, 0.0, mats["paver_dark"], col, thickness=0.35)

        bm_q = bmesh.new()
        uv_q = bm_q.loops.layers.uv.new("UVMap")
        # Mats: 0=dark_metal, 1=wood_slat, 2=sign_pergola_wood_inscribed, 3=granite_grey, 4=corridor_led_warm, 5=lakeside_led_gold, 6=paver_dark, 7=paver_plaza
        vpts = [Vector(p) for p in pts]
        dirs = [(b - a).normalized() for a, b in zip(vpts, vpts[1:])]
        left = [Vector((-d.y, d.x)) for d in dirs]  # +left = South (lakeside), -left = North (landward)
        offsets = [left[0]]
        for a_l, b_l in zip(left, left[1:]):
            offsets.append((a_l + b_l) / max(0.25, 1.0 + a_l.dot(b_l)))
        offsets.append(left[-1])

        def _q_beam(p0, p1, z, w, h, mi):
            v = p1 - p0
            p = (p0 + p1) * 0.5
            add_box(bm_q, p.x, p.y, z, v.length + 0.02, w, h, mat_idx=mi, rot_z=math.atan2(v.y, v.x))

        def _q_canted(p0, z0, p1, z1, w, h, mi):
            dxy = p1 - p0
            plen = math.hypot(dxy.length, z1 - z0)
            mid = (p0 + p1) * 0.5
            zm = 0.5 * (z0 + z1)
            yaw = math.atan2(dxy.y, dxy.x)
            pitch = -math.atan2(z1 - z0, max(1e-5, dxy.length))
            m = Matrix.Translation((mid.x, mid.y, zm)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
            ret = bmesh.ops.create_cube(bm_q, size=1.0, matrix=m @ Matrix.Diagonal((plen + 0.02, w, h, 1.0)))
            vs = set(ret["verts"])
            for f in bm_q.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = mi

        spans = 0
        for k, (a, b) in enumerate(zip(vpts, vpts[1:])):
            seg_len = (b - a).length
            n_bays = max(1, math.ceil(seg_len / 3.25))

            def _xy(t, side, _a=a, _b=b, _o0=offsets[k], _o1=offsets[k + 1]):
                return _a.lerp(_b, t) + _o0.lerp(_o1, t) * side

            # Mono-pitched longitudinal steel purlins (higher landward z=4.02m, lower waterside z=3.48m)
            _q_beam(_xy(0.0, -2.14), _xy(1.0, -2.14), 4.02, 0.14, 0.18, 0)
            _q_beam(_xy(0.0,  0.00), _xy(1.0,  0.00), 3.75, 0.14, 0.18, 0)
            _q_beam(_xy(0.0,  2.14), _xy(1.0,  2.14), 3.48, 0.14, 0.18, 0)
            _q_beam(_xy(0.0,  0.00), _xy(1.0,  0.00), 3.645, 0.075, 0.028, 4)
            _q_beam(_xy(0.0,  2.73), _xy(1.0,  2.73), 0.292, 0.04, 0.024, 5)

            ang_k = math.atan2(dirs[k].y, dirs[k].x)
            for i in range(n_bays + int(k == len(dirs) - 1)):
                t = i / n_bays
                for side, col_h in ((-2.14, 3.68), (2.14, 3.14)):
                    p = _xy(t, side)
                    add_box(bm_q, p.x, p.y, 0.35 + col_h * 0.5, 0.16, 0.16, col_h, mat_idx=0, rot_z=ang_k)
                    add_box(bm_q, p.x, p.y, 0.41, 0.24, 0.24, 0.12, mat_idx=0, rot_z=ang_k)
                _q_canted(_xy(t, -2.28), 4.03, _xy(t, 2.28), 3.46, 0.15, 0.19, 0)
                if i == n_bays:
                    break

                # Alternate sculptural open-slat wooden louvered bays & completely open exposed-steel bays (ZERO glass roof!)
                if spans % 2 == 0:
                    for j in range(8):
                        s = (i + (j + 0.5) / 8.0) / n_bays
                        slat_w = (seg_len / n_bays / 8.0) * 0.56
                        # Spaced wooden louvered roof slats — open daylight gaps between every slat!
                        _q_canted(_xy(s, -2.38), 4.22, _xy(s, 2.38), 3.62, slat_w, 0.15, 1)
                        for side, slat_top in ((-2.24, 4.18), (2.24, 3.58)):
                            p = _xy(s, side)
                            normal = _xy(s, 1.0) - _xy(s, 0.0)
                            angle = math.atan2(-normal.x, normal.y)
                            slat_h = slat_top - 0.36
                            add_box(bm_q, p.x, p.y, 0.36 + slat_h * 0.5, slat_w, 0.12, slat_h, mat_idx=1, rot_z=angle)
                            if side < 0 and j == 3:
                                axis = Vector((normal.y, -normal.x)).normalized()
                                q = p + normal.normalized() * 0.068
                                panel = [bm_q.verts.new((q.x + axis.x * slat_w * dx, q.y + axis.y * slat_w * dx, z))
                                         for dx, z in ((0.49, 0.50), (-0.49, 0.50), (-0.49, 3.60), (0.49, 3.60))]
                                try:
                                    f_in = bm_q.faces.new(panel)
                                    f_in.material_index = 2
                                    for loop, st in zip(f_in.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                                        loop[uv_q].uv = st
                                except ValueError:
                                    pass
                else:
                    # Open steel-rib bays: chunky symmetric slatted timber bench boxes along BOTH edges!
                    s0_r, s1_r = (i + 0.08) / n_bays, (i + 0.92) / n_bays
                    for sb_side in (-1.78, 1.78):
                        _q_beam(_xy(s0_r, sb_side), _xy(s1_r, sb_side), 0.56, 0.56, 0.42, 1)
                spans += 1

            # Sculptural 3-tier zig-zag cantilevered dark-grey granite waterfront steps (+left = lakeside, grounded to -0.45m!)
            n_st = max(2, round(seg_len / 1.05))
            for j in range(n_st):
                jig1 = 0.24 * (1 if j % 3 == 0 else (0 if j % 3 == 1 else -0.35))
                jig2 = 0.40 * (1 if (j + 1) % 3 == 0 else (0.18 if j % 3 == 0 else -0.18))
                for start, end, height, mi in (
                    (2.21, 2.76, 0.352, 3),
                    (2.76, 3.24 + jig1, 0.282, 6),
                    (3.24 + jig1, 3.68 + jig2, 0.232, 6),
                ):
                    verts_s = []
                    for z in (-0.45, height):
                        for t_s, side_s in ((j / n_st + 0.001, start), ((j + 1) / n_st - 0.001, start),
                                            ((j + 1) / n_st - 0.001, end), (j / n_st + 0.001, end)):
                            p_s = _xy(t_s, side_s)
                            verts_s.append(bm_q.verts.new((p_s.x, p_s.y, z)))
                    for lp in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                        try:
                            bm_q.faces.new([verts_s[idx_v] for idx_v in lp]).material_index = mi
                        except ValueError:
                            pass

            # Clean grounded waterside coping edge along north reflecting pool (WATER 1123911330, z=-0.45..0.35m, ZERO submerged steps!)
            verts_l = []
            for z in (-0.45, 0.352):
                for t_l, side_l in ((0.0, -2.86), (1.0, -2.86), (1.0, -2.21), (0.0, -2.21)):
                    p_l = _xy(t_l, side_l)
                    verts_l.append(bm_q.verts.new((p_l.x, p_l.y, z)))
            for lp in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                try:
                    bm_q.faces.new([verts_l[idx_v] for idx_v in lp]).material_index = 3
                except ValueError:
                    pass

        # Smooth 3-step granite exit transition at EAST end (pts[0]) of 劝学长廊!
        e_ang_east = math.atan2(-dirs[0].y, -dirs[0].x)
        for st_e, (dist_e, h_e) in enumerate(((0.32, 0.27), (0.94, 0.19), (1.56, 0.11))):
            ep = vpts[0] - dirs[0] * dist_e
            add_box(bm_q, ep.x, ep.y, h_e * 0.5, 0.66, 4.75, h_e, mat_idx=7 if st_e % 2 == 0 else 3, rot_z=e_ang_east)

        # Elevated Pale-Granite Stone Causeway (z=0.35m flush with Quanxue deck!) threading cleanly through the natural
        # 7.2m dry corridor between main 学海 (789820672) and rear reflecting pool (1123911330) — ZERO water/curb clashes!
        causeway_pts = [(23.91, 102.04), (20.80, 104.25), (17.20, 108.60)]
        for ci in range(len(causeway_pts) - 1):
            c0, c1 = Vector(causeway_pts[ci]), Vector(causeway_pts[ci + 1])
            cv = c1 - c0
            clen = cv.length
            cm = (c0 + c1) * 0.5
            cang = math.atan2(cv.y, cv.x)
            cn = Vector((-cv.y / clen, cv.x / clen))
            # Solid grounded stone deck (z=-0.20..0.35m, 4.2m wide) + crisp coping curbs along both water rims!
            add_box(bm_q, cm.x, cm.y, 0.075, clen + 0.55, 4.20, 0.55, mat_idx=7, rot_z=cang)
            for sc in (-2.16, 2.16):
                add_box(bm_q, cm.x + cn.x * sc, cm.y + cn.y * sc, 0.115, clen + 0.55, 0.24, 0.63, mat_idx=3, rot_z=cang)
        # Smooth 3-step descent at north end of causeway (17.20, 108.60) down from z=0.35m -> z=0.068m!
        cw_out = (Vector((14.20, 117.50)) - Vector((17.20, 108.60))).normalized()
        cw_ang = math.atan2(cw_out.y, cw_out.x)
        for st_w, (dw, hw) in enumerate(((0.34, 0.27), (0.98, 0.19), (1.62, 0.11))):
            wp = Vector((17.20, 108.60)) + cw_out * dw
            add_box(bm_q, wp.x, wp.y, hw * 0.5, 0.68, 4.70, hw, mat_idx=7 if st_w % 2 == 0 else 3, rot_z=cw_ang)

        finish_bmesh_object(bm_q, "Quanxue_Corridor_Structure", [
            mats["dark_metal"], mats["wood_slat"], mats["sign_pergola_wood_inscribed"],
            mats["granite_grey"], mats["corridor_led_warm"], mats["lakeside_led_gold"],
            mats["paver_dark"], mats["paver_plaza"],
        ], col)

        # Broad Curving Pale-Granite Stone Avenue from causeway landing -> 樱花路 & 至美楼 rear terrace (100% connected, ZERO dead-ends!)
        quanxue_to_sakura = _smooth_polyline([
            (17.2, 108.6), (14.2, 117.5), (10.8, 128.5), (6.8, 139.8), (2.4, 148.0),
        ], iters=2)
        create_road_ribbon("CampusPath_QuanxueToSakura", quanxue_to_sakura, 4.6, 0.066, mats["paver_plaza"], col)
        quanxue_to_zhimei = _smooth_polyline([
            (16.6, 110.2), (11.5, 112.0), (4.5, 106.5), (-3.5, 95.0), (-11.0, 82.0), (-14.5, 75.5),
        ], iters=2)
        create_road_ribbon("CampusPath_QuanxueToZhimei", quanxue_to_zhimei, 3.6, 0.064, mats["paver_plaza"], col)
        # Flush stone rear entry landing connecting CampusPath_QuanxueToZhimei seamlessly into 至美楼 north plinth!
        create_ground_polygon("Zhimei_North_Path_Landing", [(-18.5, 78.5), (-9.5, 79.5), (-8.5, 72.0), (-18.0, 71.0)], 0.066, mats["paver_plaza"], col)
        quanxue_east_link = _smooth_polyline([
            (55.8, 98.2), (62.8, 96.4), (71.5, 95.8), (81.5, 96.8),
        ], iters=1)
        create_road_ribbon("CampusPath_QuanxueEastLink", quanxue_east_link, 3.8, 0.065, mats["paver_plaza"], col)
        # Crisp pale granite edge curbs framing the broad NW 学海 -> 樱花路 curving stone avenue (100% open at junction mouth!)
        bm_qcurb = bmesh.new()
        q_runs_all = ((quanxue_to_sakura, 4.6), (quanxue_to_zhimei, 3.6), (quanxue_east_link, 3.8))
        for q_idx, (q_run, q_w) in enumerate(q_runs_all):
            other_runs = [r_o for idx_o, (r_o, _) in enumerate(q_runs_all) if idx_o != q_idx]
            for i_c in range(len(q_run) - 1):
                x1, y1 = q_run[i_c]
                x2, y2 = q_run[i_c + 1]
                elen = math.hypot(x2 - x1, y2 - y1)
                if elen < 0.2:
                    continue
                ang_c = math.atan2(y2 - y1, x2 - x1)
                nx_c, ny_c = -(y2 - y1) / elen, (x2 - x1) / elen
                mx_c, my_c = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
                for sgn_c in (-1.0, 1.0):
                    cx_q = mx_c + nx_c * (q_w * 0.5 + 0.10) * sgn_c
                    cy_q = my_c + ny_c * (q_w * 0.5 + 0.10) * sgn_c
                    if math.hypot(cx_q - 16.8, cy_q - 110.2) < 4.8:
                        continue  # wide open junction mouth between causeway, Sakura avenue & Zhimei spur!
                    if other_runs and _nearest_on_polylines(cx_q, cy_q, other_runs)[0] < 2.65:
                        continue  # never drop a stray curb bar across an intersecting stone path!
                    add_box(bm_qcurb, cx_q, cy_q, 0.085, elen + 0.12, 0.20, 0.08, mat_idx=0, rot_z=ang_c)
        finish_bmesh_object(bm_qcurb, "Xuehai_NW_Walkway_Curbs", [mats["granite_grey"]], col)

        if daytime:
            # Douyin 7102683617737887013 00:28 & 7535431630330006793 00:17:
            # Stepped light-grey waterfront plaza & cascading floating white-coped stone planter islands in 学海.
            bm_t = bmesh.new()
            # 0=paver_plaza, 1=white_marble, 2=granite_grey, 3=hedge_olive, 4=hedge_purple
            ang_t = 0.14
            # Main light-grey waterfront plaza deck extruded solid down to z=-0.60m below waterline (ZERO floating overhang in garden.png!)
            add_box(bm_t, 22.0, 49.5, -0.09, 14.6, 5.6, 1.02, mat_idx=0, rot_z=ang_t)
            add_box(bm_t, 22.0, 49.5, 0.435, 14.9, 5.9, 0.04, mat_idx=1, rot_z=ang_t)
            # Stepped waterside stone promenade along Zhimei east shore grounded solid down to z=-0.60m!
            add_box(bm_t, 19.6, 59.5, -0.11, 3.4, 11.2, 0.98, mat_idx=0, rot_z=ang_t)
            add_box(bm_t, 19.6, 59.5, 0.395, 3.6, 11.4, 0.04, mat_idx=1, rot_z=ang_t)
            # Five interlocking stepped geometric stone planter islands grounded down below waterline
            islands = [
                (20.6, 53.5, 5.2, 3.2, 0.38, 3),
                (26.2, 54.3, 5.6, 3.6, 0.36, 4),
                (31.4, 52.1, 4.8, 3.4, 0.34, 3),
                (24.0, 57.5, 4.4, 2.6, 0.30, 3),
                (29.8, 56.7, 4.2, 2.6, 0.28, 4),
            ]
            for ix, iy, iw, idp, iz, hmat in islands:
                add_box(bm_t, ix, iy, (iz - 0.55) * 0.5, iw, idp, iz + 0.55, mat_idx=2, rot_z=ang_t)
                add_box(bm_t, ix, iy, iz + 0.025, iw + 0.24, idp + 0.24, 0.05, mat_idx=1, rot_z=ang_t)
                # Crisp pale-granite planter curb frame (0.16m high) surrounding organic leafy hedge tufts (ZERO razor-sharp 90° Lego bricks!)
                bw_i, bd_i = iw - 0.85, idp - 0.72
                c_ca, c_sa = math.cos(ang_t), math.sin(ang_t)
                for sy_c in (-bd_i * 0.5, bd_i * 0.5):
                    add_box(bm_t, ix - c_sa * sy_c, iy + c_ca * sy_c, iz + 0.13, bw_i + 0.14, 0.14, 0.18, mat_idx=2, rot_z=ang_t)
                for sx_c in (-bw_i * 0.5, bw_i * 0.5):
                    add_box(bm_t, ix + c_ca * sx_c, iy + c_sa * sx_c, iz + 0.13, 0.14, bd_i, 0.18, mat_idx=2, rot_z=ang_t)
                # Low subtly crowned inner foliage cushion base tucked cleanly inside instanced Hedge_Tuft_* mounds (populated by build_foliage.py)
                add_box(bm_t, ix, iy, iz + 0.16, bw_i - 0.16, bd_i - 0.16, 0.18, mat_idx=hmat, rot_z=ang_t)
            finish_bmesh_object(bm_t, "Xuehai_Waterfront_Terraces", [
                mats["paver_plaza"], mats["white_marble"], mats["granite_grey"],
                mats["hedge_olive"], mats["hedge_purple"],
            ], col)

    # 2. 彩虹桥 (id=823115614): arched timber-and-steel footbridge rising to z=1.65m
    if 823115614 in roads:
        pts = poly_osm_to_bl(roads[823115614]["points"])
        samples = _resample_polyline(pts, 1.1)
        bm_b = bmesh.new()
        n_s = len(samples)
        prev_pts = None
        for i, (x, y, ux, uy) in enumerate(samples):
            t = i / max(1, n_s - 1)
            z = 0.35 + 1.30 * (4.0 * t * (1.0 - t))
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux
            add_box(bm_b, x, y, z, 1.12, 3.4, 0.12, mat_idx=0, rot_z=ang)
            add_box(bm_b, x + nx * 1.66, y + ny * 1.66, z - 0.06, 1.14, 0.14, 0.28, mat_idx=1, rot_z=ang)
            add_box(bm_b, x - nx * 1.66, y - ny * 1.66, z - 0.06, 1.14, 0.14, 0.28, mat_idx=1, rot_z=ang)
            for s in (-1.62, 1.62):
                _add_cyl(bm_b, (x + nx * s, y + ny * s, z), (x + nx * s, y + ny * s, z + 1.02), 0.028, segs=6, mat_idx=1)
            cur = (x, y, nx, ny, z)
            if prev_pts is not None:
                px, py, pnx, pny, pz = prev_pts
                for s in (-1.62, 1.62):
                    _add_cyl(bm_b, (px + pnx * s, py + pny * s, pz + 1.02), (x + nx * s, y + ny * s, z + 1.02), 0.036, segs=6, mat_idx=1)
                    # Recessed 4-color rainbow rail trim bands between steel posts along bridge arch
                    for dz, m_idx in ((0.20, 2), (0.34, 3), (0.48, 5), (0.62, 4)):
                        _add_oriented_beam(
                            bm_b,
                            (px + pnx * s, py + pny * s, pz + dz),
                            (x + nx * s, y + ny * s, z + dz),
                            0.045, 0.095, mat_idx=m_idx,
                        )
                # Subtle outer recessed rainbow fascia accent segment along deck sides (aerial readability)
                fascia_mat = 2 + (i % 4)
                for s_f in (-1.735, 1.735):
                    _add_oriented_beam(
                        bm_b,
                        (px + pnx * s_f, py + pny * s_f, pz - 0.06),
                        (x + nx * s_f, y + ny * s_f, z - 0.06),
                        0.024, 0.14, mat_idx=fascia_mat,
                    )
            prev_pts = cur
        finish_bmesh_object(bm_b, "Rainbow_Bridge_823115614", [
            mats["wood_slat"], mats["dark_metal"],
            mats["terracotta_red"], mats["road_yellow"], mats["court_blue"], mats["soccer_turf"],
        ], col)

    # 3. 梦想乐章 (id=823115619): modern timber-and-steel pergola walkway clipped cleanly to the lawn arc between CanteenFrontAve & Road 1123911303!
    if 823115619 in roads:
        pts = [(82.2, 176.2), (84.7, 175.0), (97.6, 165.9), (101.6, 159.4)]
        create_road_ribbon("Mengxiang_Walkway", pts, 4.2, 0.0, mats["paver_plaza"], col, thickness=0.14)
        bm_m = bmesh.new()
        for x, y, ux, uy in _resample_polyline(pts, 3.2):
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux
            add_box(bm_m, x - nx * 1.95, y - ny * 1.95, 1.85, 0.18, 0.18, 3.40, mat_idx=0, rot_z=ang)
            add_box(bm_m, x + nx * 1.95, y + ny * 1.95, 1.85, 0.18, 0.18, 3.40, mat_idx=0, rot_z=ang)
            add_box(bm_m, x, y, 3.55, 0.18, 4.30, 0.18, mat_idx=0, rot_z=ang)
        for x, y, ux, uy in _resample_polyline(pts, 0.55):
            add_box(bm_m, x, y, 3.66, 0.16, 4.20, 0.07, mat_idx=1, rot_z=math.atan2(uy, ux))
        finish_bmesh_object(bm_m, "Mengxiang_Pergola_823115619", [mats["dark_metal"], mats["wood_slat"]], col)


def _build_sports(osm_data, mats, col, *, daytime=False):
    """Builds 东西 400m stadiums (tracks, lane lines, soccer fields, 3D goals, 18m towers) & 31 courts."""
    bm_lines = bmesh.new()
    bm_goals = bmesh.new()
    bm_towers = bmesh.new()
    bm_courts = bmesh.new()
    bm_fence = bmesh.new()  # 0=court_fence_post, 1=court_fence_mesh, 2=granite_grey, 3=dark_metal, 4=lamp_warm
    if daytime:
        # Four Douyin aerials confirm terracotta-red court aprons + forest-green play areas + teal hoops.
        m_apron_red = _car_simple_mat("court_apron_red", (0.52, 0.13, 0.11), rough=0.82)
        m_play_grn = _car_simple_mat("court_play_green", (0.12, 0.34, 0.19), rough=0.80)
        m_hoop_teal = _car_simple_mat("hoop_stanchion_teal", (0.07, 0.44, 0.36), rough=0.40, metal=0.25)
        m_fence_post = _car_simple_mat("court_fence_post", (0.048, 0.21, 0.11), rough=0.38, metal=0.42)
        m_fence_mesh = _car_simple_mat("court_fence_mesh", (0.052, 0.22, 0.12), rough=0.42, metal=0.32)

    def _add_court_fence_rect(fcx, fcy, fang, fx_len, fy_len, gates_local=(), poles_local=(), f_h=4.0, z0=0.095):
        """Build 4.0m dark-green steel chain-link sports perimeter fence (leaving wide open walkable gates!)
        plus 8.5m twin-head outdoor sports floodlight poles on concrete pedestals."""
        ca_f, sa_f = math.cos(fang), math.sin(fang)
        def _fw(lx, ly):
            return (fcx + lx * ca_f - ly * sa_f, fcy + lx * sa_f + ly * ca_f)
        hx, hy = fx_len * 0.5, fy_len * 0.5
        # 4 perimeter sides: (p0, p1, side_key)
        sides = (
            ((-hx, -hy), ( hx, -hy), "S"),
            (( hx, -hy), ( hx,  hy), "E"),
            (( hx,  hy), (-hx,  hy), "N"),
            ((-hx,  hy), (-hx, -hy), "W"),
        )
        for (ax, ay), (bx, by), skey in sides:
            slen = math.hypot(bx - ax, by - ay)
            ux_s, uy_s = (bx - ax) / slen, (by - ay) / slen
            # Split edge around any open gates on this side: gates_local = [(side_key, center_u, half_w)]
            cuts = sorted((cu - hw, cu + hw) for gs, cu, hw in gates_local if gs == skey)
            spans = []
            cur = 0.0
            for c0, c1 in cuts:
                c0, c1 = max(0.0, c0), min(slen, c1)
                if c0 > cur + 0.4:
                    spans.append((cur, c0))
                cur = max(cur, c1)
            if slen > cur + 0.4:
                spans.append((cur, slen))
            for s0, s1 in spans:
                seg_l = s1 - s0
                nb = max(1, int(round(seg_l / 3.2)))
                st = seg_l / nb
                for bi in range(nb + 1):
                    d_p = s0 + bi * st
                    px_f, py_f = _fw(ax + ux_s * d_p, ay + uy_s * d_p)
                    r_p = 0.044 if bi in (0, nb) else 0.034
                    _add_cyl(bm_fence, (px_f, py_f, z0), (px_f, py_f, z0 + f_h), r_p, segs=8, mat_idx=0)
                    if bi < nb:
                        d_m = s0 + (bi + 0.5) * st
                        mx_f, my_f = _fw(ax + ux_s * d_m, ay + uy_s * d_m)
                        eang_f = fang + math.atan2(uy_s, ux_s)
                        # Top, mid, bottom horizontal dark-green tubular rails
                        for rz_f in (0.14, f_h * 0.5, f_h - 0.06):
                            add_box(bm_fence, mx_f, my_f, z0 + rz_f, st, 0.046, 0.046, mat_idx=0, rot_z=eang_f)
                        # Fine chain-link wire mesh panel (upgraded to perforated diamond wire alpha shader in photo_day.py!)
                        add_box(bm_fence, mx_f, my_f, z0 + f_h * 0.5, st - 0.04, 0.012, f_h - 0.24, mat_idx=1, rot_z=eang_f)
        # 8.5m outdoor court floodlight poles with concrete pedestal & twin angled LED flood heads
        for plx, ply, aim_lx, aim_ly in poles_local:
            px_l, py_l = _fw(plx, ply)
            ax_l, ay_l = _fw(aim_lx, aim_ly)
            pang = math.atan2(ay_l - py_l, ax_l - px_l)
            ux_l, uy_l = math.cos(pang), math.sin(pang)
            vx_l, vy_l = -uy_l, ux_l
            add_box(bm_fence, px_l, py_l, z0 + 0.22, 0.46, 0.46, 0.44, mat_idx=2, rot_z=pang)
            _add_cyl(bm_fence, (px_l, py_l, z0 + 0.42), (px_l, py_l, z0 + 8.50), 0.095, segs=10, mat_idx=0)
            # Crossbar arm + twin downward-angled LED stadium fixtures
            add_box(bm_fence, px_l + ux_l * 0.28, py_l + uy_l * 0.28, z0 + 8.42, 0.56, 0.10, 0.08, mat_idx=3, rot_z=pang)
            add_box(bm_fence, px_l + ux_l * 0.52, py_l + uy_l * 0.52, z0 + 8.42, 0.12, 1.38, 0.09, mat_idx=3, rot_z=pang)
            for pod_v in (-0.42, 0.42):
                fx_p = px_l + ux_l * 0.58 + vx_l * pod_v
                fy_p = py_l + uy_l * 0.58 + vy_l * pod_v
                add_box(bm_fence, fx_p, fy_p, z0 + 8.36, 0.34, 0.46, 0.16, mat_idx=3, rot_z=pang)
                add_box(bm_fence, fx_p + ux_l * 0.08, fy_p + uy_l * 0.08, z0 + 8.27, 0.28, 0.40, 0.03, mat_idx=4, rot_z=pang)
    # tower mats: 0=dark_metal, 1=lamp_warm
    # goal/stanchion mats: 0=steel_brushed, 1=dark_metal, 2=arch_glass, 3=terracotta_red[, 4=hoop_stanchion_teal]

    # 1. Track multipolygons (15030685 West, 15034905 East)
    for rel in osm_data.get("campusRelations", []):
        if rel.get("id") in (15030685, 15034905):
            outers = rel.get("outers", [])
            if outers:
                pts = poly_osm_to_bl(outers[0])
                create_ground_polygon(f"Stadium_Track_{rel['id']}", pts, 0.09, mats["track_red"], col)
        if rel.get("id") == 15034905:
            # Iconic white ribbed curved-membrane grandstand canopy (step_57_shot_2.png):
            # Columns anchored flush behind grandstand rear wall (u=11.15, 100% clear of basketball courts!)
            # and arched membrane cantilevering cleanly over the bleachers (u=10.2..26.2).
            bm_can = bmesh.new()  # 0=membrane_white, 1=white_marble
            cx_c, cy_c, ang_c = 155.0, -52.0, 0.14
            ux_c, uy_c = math.cos(ang_c), math.sin(ang_c)   # East (across grandstand toward track)
            vx_c, vy_c = -uy_c, ux_c                        # North (along grandstand length)
            u_col = 11.15
            n_ribs, rib_sp = 9, 7.6
            n_u, n_v_sub = 16, 4

            def _rib_pt(v_off, t):
                u = 10.2 + 16.0 * t
                z = 8.4 + 2.4 * t + 2.4 * math.sin(math.pi * t)
                return (cx_c + ux_c * u + vx_c * v_off, cy_c + uy_c * u + vy_c * v_off, z)

            rib_offsets = [(i - (n_ribs - 1) * 0.5) * rib_sp for i in range(n_ribs)]
            for idx_rib, v_off in enumerate(rib_offsets):
                px = cx_c + ux_c * u_col + vx_c * v_off
                py = cy_c + uy_c * u_col + vy_c * v_off
                # Y-braced white_marble steel column standing cleanly against grandstand rear wall
                add_box(bm_can, px, py, 0.225, 0.92, 0.92, 0.45, mat_idx=1, rot_z=ang_c)
                _add_cyl(bm_can, (px, py, 0.0), (px, py, 5.8), 0.28, segs=10, mat_idx=1)
                for sgn in (-1.0, 1.0):
                    # Only emit Y-arms strictly INSIDE the canopy bay span (eliminates stray protruding rod at both ends!)
                    if (sgn < 0 and idx_rib == 0) or (sgn > 0 and idx_rib == n_ribs - 1):
                        continue
                    arm_top = (px + ux_c * 0.8 + vx_c * sgn * 2.35, py + uy_c * 0.8 + vy_c * sgn * 2.35, 9.25)
                    _add_cyl(bm_can, (px, py, 5.6), arm_top, 0.15, segs=8, mat_idx=1)
                # Forward cantilever strut & rear tension anchor
                _add_cyl(bm_can, (px, py, 5.7), (px + ux_c * 5.6, py + uy_c * 5.6, 11.25), 0.14, segs=8, mat_idx=1)
                _add_cyl(bm_can, (px - ux_c * 1.1, py - uy_c * 1.1, 0.0), (px - ux_c * 0.85, py - uy_c * 0.85, 8.45), 0.10, segs=8, mat_idx=1)
                # Arched curved rib beam (white_marble structure below membrane_white top ridge)
                prev_r = None
                for k in range(n_u + 1):
                    t = k / n_u
                    rp = _rib_pt(v_off, t)
                    if prev_r is not None:
                        _add_cyl(bm_can, (prev_r[0], prev_r[1], prev_r[2] - 0.16), (rp[0], rp[1], rp[2] - 0.16), 0.18, segs=8, mat_idx=1)
                        _add_cyl(bm_can, (prev_r[0], prev_r[1], prev_r[2] + 0.08), (rp[0], rp[1], rp[2] + 0.08), 0.12, segs=6, mat_idx=0)
                    prev_r = rp

            # Scalloped double-sided tensile membrane canopy bays + front/rear edge cables
            for i in range(n_ribs - 1):
                v0, v1 = rib_offsets[i], rib_offsets[i + 1]
                for t_end in (0.0, 1.0):
                    _add_cyl(bm_can, _rib_pt(v0, t_end), _rib_pt(v1, t_end), 0.12, segs=8, mat_idx=1)
                for ku in range(n_u):
                    t0, t1 = ku / n_u, (ku + 1) / n_u
                    for kv in range(n_v_sub):
                        sv0, sv1 = kv / n_v_sub, (kv + 1) / n_v_sub

                        def _surf_pt(t, sv):
                            p = _rib_pt(v0 + (v1 - v0) * sv, t)
                            sag = 0.65 * math.sin(math.pi * sv) * (0.35 + 0.65 * math.sin(math.pi * t))
                            return (p[0], p[1], p[2] - sag)

                        _add_thick_quad(
                            bm_can,
                            _surf_pt(t0, sv0), _surf_pt(t1, sv0),
                            _surf_pt(t1, sv1), _surf_pt(t0, sv1),
                            0.14, mat_idx=0,
                        )
            finish_bmesh_object(bm_can, "East_Track_Grandstand_Canopy", [mats["membrane_white"], mats["white_marble"]], col)

    # 2. 8-lane white running track lines around closed oval tracks (z=0.124..0.140, cleanly above z=0.12 turf/track)
    for tr in osm_data.get("tracks", []):
        pts = poly_osm_to_bl(tr.get("points", []))
        if len(pts) >= 10:
            loop = ensure_ccw(pts)
            for lane in range(9):
                off_pts = _offset_closed_poly(loop, lane * 1.22)
                off_pts.append(off_pts[0])
                for i in range(len(off_pts) - 1):
                    p1, p2 = off_pts[i], off_pts[i + 1]
                    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
                    elen = math.hypot(dx, dy)
                    if elen > 0.1:
                        add_box(bm_lines, (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.132, elen + 0.05, 0.08, 0.016, mat_idx=0, rot_z=math.atan2(dy, dx))
        elif len(pts) == 2:
            p1, p2 = pts[0], pts[1]
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            elen = math.hypot(dx, dy)
            if elen > 1.0:
                ang = math.atan2(dy, dx)
                nx, ny = -dy / elen, dx / elen
                for lane in range(7):
                    ox, oy = nx * lane * 1.22, ny * lane * 1.22
                    add_box(bm_lines, (p1[0] + p2[0]) * 0.5 + ox, (p1[1] + p2[1]) * 0.5 + oy, 0.132, elen, 0.08, 0.016, mat_idx=0, rot_z=ang)

    # 3. Pitches: 2 soccer fields + 31 OSM courts + 3 missing Basketball Courts directly north of 体育馆 (official map!)
    gx_b, gy_b, gang_b = -182.0, -16.0, 0.143
    ca_b, sa_b = math.cos(gang_b), math.sin(gang_b)
    extra_gym_courts = []
    # Flush light-grey concrete sports apron + crisp perimeter drainage curbs framing all 3 Gym North basketball courts!
    if daytime:
        bm_gcurb = bmesh.new()  # 0=concrete_sidewalk, 1=granite_grey
        pad_corners = []
        for lx_p, ly_p in ((-10.2, 22.0), (40.2, 22.0), (40.2, 52.2), (-10.2, 52.2)):
            pad_corners.append((gx_b + lx_p * ca_b - ly_p * sa_b, gy_b + lx_p * sa_b + ly_p * ca_b))
        create_ground_polygon("GymNorth_Courts_ConcretePad", pad_corners, -0.020, mats["concrete_sidewalk"], col, thickness=0.112)
        for lx_c in (-1.5, 15.0, 31.5):
            ly_c, cw, cl = 37.2, 15.6, 28.0
            for dx_cb in (-cw * 0.5 - 0.10, cw * 0.5 + 0.10):
                wx = gx_b + (lx_c + dx_cb) * ca_b - ly_c * sa_b
                wy = gy_b + (lx_c + dx_cb) * sa_b + ly_c * ca_b
                add_box(bm_gcurb, wx, wy, 0.056, 0.20, cl + 0.40, 0.112, mat_idx=1, rot_z=gang_b)
            for dy_cb in (-cl * 0.5 - 0.10, cl * 0.5 + 0.10):
                wx = gx_b + lx_c * ca_b - (ly_c + dy_cb) * sa_b
                wy = gy_b + lx_c * sa_b + (ly_c + dy_cb) * ca_b
                add_box(bm_gcurb, wx, wy, 0.056, cw + 0.40, 0.20, 0.112, mat_idx=1, rot_z=gang_b)
        finish_bmesh_object(bm_gcurb, "GymNorth_Courts_DrainCurbs", [mats["concrete_sidewalk"], mats["granite_grey"]], col)
        # 4.0m green perimeter chain-link fence framing West, North & East outer edges of the 3 Gym North basketball courts
        # (keeping the South edge open straight toward the Gym 1F piloti colonnade for unobstructed student flow & sightlines!) + 6 x 8.5m twin-LED floodlight poles!
        pad_cx = gx_b + 15.0 * ca_b - 37.1 * sa_b
        pad_cy = gy_b + 15.0 * sa_b + 37.1 * ca_b
        _add_court_fence_rect(
            pad_cx, pad_cy, gang_b, 50.2, 30.0,
            gates_local=(("S", 25.1, 25.5), ("E", 15.0, 1.8), ("W", 15.0, 1.8)),
            poles_local=(
                (-24.8, -14.2, 0.0, 0.0), (24.8, -14.2, 0.0, 0.0),
                (-24.8,   0.0, 0.0, 0.0), (24.8,   0.0, 0.0, 0.0),
                (-24.8,  14.8, 0.0, 0.0), (24.8,  14.8, 0.0, 0.0),
            ),
            f_h=4.0, z0=0.092,
        )
        # 1:1 to `step_57_shot_2.png`: East Track-side Basketball Courts keep the grandstand walkway (East edge) OPEN & airy
        # with neat outer street-side/end chain-link perimeter fences (3.4m) & 8.5m twin-LED floodlight poles!
        for ecx_f, ecy_f, ef_w, ef_l in ((145.6, -15.1, 18.8, 60.4), (155.6, -87.9, 18.8, 60.4)):
            _add_court_fence_rect(
                ecx_f, ecy_f, 0.14, ef_w, ef_l,
                gates_local=(("E", 30.2, 30.5), ("W", 15.0, 2.2), ("W", 45.0, 2.2), ("S", 9.4, 2.2)),
                poles_local=(
                    (-9.1, -28.0, 0.0, -15.0), (-9.1, 0.0, 0.0, 0.0), (-9.1, 28.0, 0.0, 15.0),
                    ( 9.1, -28.0, 0.0, -15.0), ( 9.1, 0.0, 0.0, 0.0), ( 9.1, 28.0, 0.0, 15.0),
                ),
                f_h=3.4, z0=0.10,
            )
        # Vivid royal-blue 3D high-jump landing mat on East Track south D-zone (`step_57_shot_2.png` bottom-right!)
        hj_x, hj_y = 225.7 + math.cos(0.14) * 58.0, -35.7 + math.sin(0.14) * 58.0
        add_box(bm_goals, hj_x, hj_y, 0.56, 4.4, 6.2, 0.92, mat_idx=4, rot_z=0.14)
    for ci, lx_c in enumerate((-1.5, 15.0, 31.5)):
        ly_c, cw, cl = 37.2, 15.6, 28.0
        # 4 corners in OSM coords (y_osm = -y_bl) so poly_osm_to_bl restores exact Blender coords
        corners = []
        for dx_c, dy_c in ((-cw * 0.5, -cl * 0.5), (cw * 0.5, -cl * 0.5), (cw * 0.5, cl * 0.5), (-cw * 0.5, cl * 0.5)):
            wx = gx_b + (lx_c + dx_c) * ca_b - (ly_c + dy_c) * sa_b
            wy = gy_b + (lx_c + dx_c) * sa_b + (ly_c + dy_c) * ca_b
            corners.append([wx, -wy])
        extra_gym_courts.append({"id": f"GymNorth_BB_{ci + 1}", "sport": "basketball", "points": corners})

    pitch_count = 0
    for p in list(osm_data.get("pitches", [])) + extra_gym_courts:
        pts = poly_osm_to_bl(p.get("points", []))
        if len(pts) < 3:
            continue
        pitch_count += 1
        sport = p.get("sport", "")
        cx, cy = poly_center(pts)
        ang = poly_longest_angle(pts)
        ux, uy = math.cos(ang), math.sin(ang)
        vx, vy = -uy, ux

        if sport == "soccer":
            create_ground_polygon(f"Soccer_Turf_{p['id']}", pts, 0.12, mats["soccer_turf"], col)
            # Standard pitch markings & 3D goals aligned to longest axis (z=0.127..0.145, zero z-fighting)
            half_l, half_w = 50.0, 32.0
            for sx in (-half_l, half_l):
                add_box(bm_lines, cx + ux * sx, cy + uy * sx, 0.136, 0.16, half_w * 2.0, 0.018, mat_idx=0, rot_z=ang)
                # Penalty box (16.5m x 40.32m) & goal box (5.5m x 18.32m)
                sgn = -1.0 if sx > 0 else 1.0
                add_box(bm_lines, cx + ux * (sx + sgn * 16.5), cy + uy * (sx + sgn * 16.5), 0.136, 0.16, 40.32, 0.018, mat_idx=0, rot_z=ang)
                add_box(bm_lines, cx + ux * (sx + sgn * 5.5), cy + uy * (sx + sgn * 5.5), 0.136, 0.16, 18.32, 0.018, mat_idx=0, rot_z=ang)
                for py in (-20.16, 20.16):
                    add_box(bm_lines, cx + ux * (sx + sgn * 8.25) + vx * py, cy + uy * (sx + sgn * 8.25) + vy * py, 0.136, 16.5, 0.16, 0.018, mat_idx=0, rot_z=ang)
                for py in (-9.16, 9.16):
                    add_box(bm_lines, cx + ux * (sx + sgn * 2.75) + vx * py, cy + uy * (sx + sgn * 2.75) + vy * py, 0.136, 5.5, 0.16, 0.018, mat_idx=0, rot_z=ang)

                # 3D white tubular soccer goal (7.32m x 2.44m x 1.8m)
                gx, gy = cx + ux * sx, cy + uy * sx
                out_x, out_y = -sgn * ux * 1.8, -sgn * uy * 1.8
                p_l = (gx - vx * 3.66, gy - vy * 3.66, 0.13)
                p_r = (gx + vx * 3.66, gy + vy * 3.66, 0.13)
                t_l = (p_l[0], p_l[1], 2.57)
                t_r = (p_r[0], p_r[1], 2.57)
                b_l = (p_l[0] + out_x, p_l[1] + out_y, 0.13)
                b_r = (p_r[0] + out_x, p_r[1] + out_y, 0.13)
                for a, b in ((p_l, t_l), (p_r, t_r), (t_l, t_r), (p_l, b_l), (p_r, b_r), (b_l, b_r), (t_l, b_l), (t_r, b_r)):
                    _add_cyl(bm_goals, a, b, 0.06, segs=8, mat_idx=0)

            for sy in (-half_w, half_w):
                add_box(bm_lines, cx + vx * sy, cy + vy * sy, 0.136, half_l * 2.0, 0.16, 0.018, mat_idx=0, rot_z=ang)
            add_box(bm_lines, cx, cy, 0.136, 0.16, half_w * 2.0, 0.018, mat_idx=0, rot_z=ang)
            for k in range(24):
                a1, a2 = k * math.pi / 12.0, (k + 1) * math.pi / 12.0
                p1 = (cx + 9.15 * math.cos(a1), cy + 9.15 * math.sin(a1))
                p2 = (cx + 9.15 * math.cos(a2), cy + 9.15 * math.sin(a2))
                add_box(bm_lines, (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.136, 2.45, 0.15, 0.018, mat_idx=0, rot_z=(a1 + a2) * 0.5 + math.pi * 0.5)

            # 4 tall 18m stadium floodlight towers around each stadium
            for sx in (-64.0, 64.0):
                for sy in (-46.0, 46.0):
                    tx, ty = cx + ux * sx + vx * sy, cy + uy * sx + vy * sy
                    _add_cyl(bm_towers, (tx, ty, 0.0), (tx, ty, 18.0), 0.24, segs=10, mat_idx=0)
                    add_box(bm_towers, tx, ty, 18.1, 0.45, 3.6, 0.25, mat_idx=0, rot_z=ang)
                    for pod in (-1.2, 0.0, 1.2):
                        add_box(bm_towers, tx + vx * pod, ty + vy * pod, 18.35, 0.38, 0.52, 0.32, mat_idx=1, rot_z=ang)
        else:
            if daytime and sport in ("basketball", "tennis", "volleyball"):
                create_ground_polygon(f"Court_{p['id']}", pts, -0.020, m_apron_red, col, thickness=0.120)
                us = [(pt[0] - cx) * ux + (pt[1] - cy) * uy for pt in pts]
                vs = [(pt[0] - cx) * vx + (pt[1] - cy) * vy for pt in pts]
                cu, cv = 0.5 * (min(us) + max(us)), 0.5 * (min(vs) + max(vs))
                rcx, rcy = cx + ux * cu + vx * cv, cy + uy * cu + vy * cv
                span_l, span_w = max(us) - min(us), max(vs) - min(vs)
                c_ux, c_uy, c_vx, c_vy, c_ang = ux, uy, vx, vy, ang
                if span_w > span_l:
                    span_l, span_w = span_w, span_l
                    c_ux, c_uy, c_vx, c_vy, c_ang = vx, vy, -ux, -uy, ang + math.pi * 0.5
                if sport == "basketball":
                    in_l = min(span_l - 2.4, 24.4) if span_l >= 22.0 else max(0.0, span_l - 2.0)
                    in_w = min(span_w - 2.0, 13.0) if span_w >= 11.0 else max(0.0, span_w - 1.6)
                elif sport == "tennis":
                    in_l = min(span_l - 5.2, 23.8)
                    in_w = min(span_w - 4.0, 11.0)
                else:
                    in_l = min(span_l - 2.8, 18.0)
                    in_w = min(span_w - 2.2, 9.0)
                if in_l > 5.0 and in_w > 3.5:
                    add_box(bm_courts, rcx, rcy, 0.105, in_l, in_w, 0.008, mat_idx=0, rot_z=c_ang)
                    for sx in (-in_l * 0.5, 0.0, in_l * 0.5):
                        add_box(bm_lines, rcx + c_ux * sx, rcy + c_uy * sx, 0.116, 0.07, in_w, 0.010, mat_idx=0, rot_z=c_ang)
                    for sy in (-in_w * 0.5, in_w * 0.5):
                        add_box(bm_lines, rcx + c_vx * sy, rcy + c_vy * sy, 0.116, in_l, 0.07, 0.010, mat_idx=0, rot_z=c_ang)
                    if sport == "basketball" and in_l >= 13.5 and in_w >= 8.0:
                        _add_cyl(bm_courts, (rcx, rcy, 0.105), (rcx, rcy, 0.111), min(1.65, in_w * 0.14), segs=16, mat_idx=1)
                        key_l, key_w = min(4.8, in_l * 0.21), min(4.4, in_w * 0.34)
                        for sgn in (-1.0, 1.0):
                            kx = rcx + c_ux * sgn * (in_l * 0.5 - key_l * 0.5)
                            ky = rcy + c_uy * sgn * (in_l * 0.5 - key_l * 0.5)
                            add_box(bm_courts, kx, ky, 0.109, key_l, key_w, 0.006, mat_idx=1, rot_z=c_ang)
                            add_box(bm_lines, rcx + c_ux * sgn * (in_l * 0.5 - key_l),
                                    rcy + c_uy * sgn * (in_l * 0.5 - key_l), 0.116, 0.06, key_w, 0.010, mat_idx=0, rot_z=c_ang)
                            for sy in (-key_w * 0.5, key_w * 0.5):
                                add_box(bm_lines, kx + c_vx * sy, ky + c_vy * sy, 0.116, key_l, 0.06, 0.010, mat_idx=0, rot_z=c_ang)
                            # Free-throw semi-circle (r=1.60m) & 3-point arc (r=5.85m) for regulation outdoor basketball court lines!
                            ft_x = rcx + c_ux * sgn * (in_l * 0.5 - key_l)
                            ft_y = rcy + c_uy * sgn * (in_l * 0.5 - key_l)
                            for fi_o in range(10):
                                a0_o = math.radians(-90 + fi_o * 18)
                                a1_o = math.radians(-90 + (fi_o + 1) * 18)
                                du0, dv0 = -sgn * 1.60 * math.cos(a0_o), 1.60 * math.sin(a0_o)
                                du1, dv1 = -sgn * 1.60 * math.cos(a1_o), 1.60 * math.sin(a1_o)
                                p0x, p0y = ft_x + c_ux * du0 + c_vx * dv0, ft_y + c_uy * du0 + c_vy * dv0
                                p1x, p1y = ft_x + c_ux * du1 + c_vx * dv1, ft_y + c_uy * du1 + c_vy * dv1
                                add_box(bm_lines, 0.5 * (p0x + p1x), 0.5 * (p0y + p1y), 0.116,
                                        math.hypot(p1x - p0x, p1y - p0y) + 0.015, 0.055, 0.010, mat_idx=0, rot_z=math.atan2(p1y - p0y, p1x - p0x))
                            r3_o = min(5.85, in_w * 0.45)
                            b3x = rcx + c_ux * sgn * (in_l * 0.5 - 1.25)
                            b3y = rcy + c_uy * sgn * (in_l * 0.5 - 1.25)
                            for ai_o in range(14):
                                a0_o = math.radians(-78 + ai_o * (156 / 14))
                                a1_o = math.radians(-78 + (ai_o + 1) * (156 / 14))
                                du0, dv0 = -sgn * r3_o * math.cos(a0_o), r3_o * math.sin(a0_o)
                                du1, dv1 = -sgn * r3_o * math.cos(a1_o), r3_o * math.sin(a1_o)
                                p0x, p0y = b3x + c_ux * du0 + c_vx * dv0, b3y + c_uy * du0 + c_vy * dv0
                                p1x, p1y = b3x + c_ux * du1 + c_vx * dv1, b3y + c_uy * du1 + c_vy * dv1
                                add_box(bm_lines, 0.5 * (p0x + p1x), 0.5 * (p0y + p1y), 0.116,
                                        math.hypot(p1x - p0x, p1y - p0y) + 0.018, 0.055, 0.010, mat_idx=0, rot_z=math.atan2(p1y - p0y, p1x - p0x))
                            px, py = rcx + c_ux * sgn * (in_l * 0.5 + 1.45), rcy + c_uy * sgn * (in_l * 0.5 + 1.45)
                            bx, by = rcx + c_ux * sgn * (in_l * 0.5 - 0.55), rcy + c_uy * sgn * (in_l * 0.5 - 0.55)
                            add_box(bm_goals, px, py, 0.42, 0.80, 0.60, 0.64, mat_idx=4, rot_z=c_ang)
                            _add_cyl(bm_goals, (px, py, 0.72), (px, py, 3.45), 0.085, segs=8, mat_idx=4)
                            _add_cyl(bm_goals, (px, py, 3.42), (bx, by, 3.42), 0.075, segs=8, mat_idx=4)
                            add_box(bm_goals, bx, by, 3.42, 0.04, 1.80, 1.05, mat_idx=5, rot_z=c_ang)
                            # Crisp white backboard border & shooter's square + circular orange rim + white net cords
                            for fz_h in (2.91, 3.93):
                                add_box(bm_lines, bx - c_ux * sgn * 0.03, by - c_uy * sgn * 0.03, fz_h, 0.02, 1.82, 0.04, mat_idx=0, rot_z=c_ang)
                            for fy_h in (-0.90, 0.90):
                                add_box(bm_lines, bx - c_ux * sgn * 0.03 + c_vx * fy_h, by - c_uy * sgn * 0.03 + c_vy * fy_h, 3.42, 0.02, 0.04, 1.06, mat_idx=0, rot_z=c_ang)
                            for fz_h in (3.08, 3.52):
                                add_box(bm_lines, bx - c_ux * sgn * 0.03, by - c_uy * sgn * 0.03, fz_h, 0.02, 0.58, 0.035, mat_idx=0, rot_z=c_ang)
                            for fy_h in (-0.29, 0.29):
                                add_box(bm_lines, bx - c_ux * sgn * 0.03 + c_vx * fy_h, by - c_uy * sgn * 0.03 + c_vy * fy_h, 3.30, 0.02, 0.035, 0.44, mat_idx=0, rot_z=c_ang)
                            rx_h, ry_h = bx - c_ux * sgn * 0.35, by - c_uy * sgn * 0.35
                            for ri_h in range(12):
                                a0_h, a1_h = ri_h * math.tau / 12, (ri_h + 1) * math.tau / 12
                                p0_r = (rx_h + 0.22 * math.cos(a0_h), ry_h + 0.22 * math.sin(a0_h), 3.05)
                                p1_r = (rx_h + 0.22 * math.cos(a1_h), ry_h + 0.22 * math.sin(a1_h), 3.05)
                                _add_cyl(bm_goals, p0_r, p1_r, 0.013, segs=5, mat_idx=3)
                                if ri_h % 2 == 0:
                                    _add_cyl(bm_lines, p0_r, (rx_h + 0.13 * math.cos(a0_h), ry_h + 0.13 * math.sin(a0_h), 2.63), 0.006, segs=4, mat_idx=0)
                    elif sport == "tennis" and in_w >= 7.5:
                        for sy in (-in_w * 0.38, in_w * 0.38):
                            add_box(bm_lines, rcx + c_vx * sy, rcy + c_vy * sy, 0.116, in_l, 0.06, 0.010, mat_idx=0, rot_z=c_ang)
                        for sx in (-in_l * 0.27, in_l * 0.27):
                            add_box(bm_lines, rcx + c_ux * sx, rcy + c_uy * sx, 0.116, 0.06, in_w * 0.76, 0.010, mat_idx=0, rot_z=c_ang)
                        add_box(bm_lines, rcx, rcy, 0.116, in_l * 0.54, 0.06, 0.010, mat_idx=0, rot_z=c_ang)
                        for sy in (-in_w * 0.54, in_w * 0.54):
                            _add_cyl(bm_goals, (rcx + c_vx * sy, rcy + c_vy * sy, 0.10),
                                     (rcx + c_vx * sy, rcy + c_vy * sy, 1.07), 0.045, segs=6, mat_idx=1)
                        add_box(bm_goals, rcx, rcy, 0.62, 0.04, in_w * 1.08, 0.88, mat_idx=1, rot_z=c_ang)
                        add_box(bm_lines, rcx, rcy, 1.04, 0.05, in_w * 1.08, 0.06, mat_idx=0, rot_z=c_ang)
                    elif sport == "volleyball" and in_l >= 12.0:
                        for sx in (-in_l * 0.17, in_l * 0.17):
                            add_box(bm_lines, rcx + c_ux * sx, rcy + c_uy * sx, 0.116, 0.06, in_w, 0.010, mat_idx=0, rot_z=c_ang)
            else:
                # Unlabeled stadium infield D-zone polygons match real red EPDM track surface (eliminates bright-blue triangle glitch!)
                court_mat = mats["track_red"] if (sport in ("badminton", "beachvolleyball", "") or not sport) else mats["court_blue"]
                create_ground_polygon(f"Court_{p['id']}", pts, 0.095 if not sport else 0.10, court_mat, col)
                for i in range(len(pts)):
                    p1, p2 = pts[i], pts[(i + 1) % len(pts)]
                    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
                    elen = math.hypot(dx, dy)
                    if elen > 0.2:
                        add_box(bm_lines, (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.112, elen, 0.06, 0.014, mat_idx=0, rot_z=math.atan2(dy, dx))
                if sport == "basketball":
                    # 1:1 3D basketball stanchions at both ends (3.05m rim, clear arch_glass backboard)
                    ext = max(abs((pt[0] - cx) * ux + (pt[1] - cy) * uy) for pt in pts)
                    for sgn in (-1.0, 1.0):
                        px, py = cx + ux * sgn * (ext + 0.6), cy + uy * sgn * (ext + 0.6)
                        bx, by = cx + ux * sgn * (ext - 1.1), cy + uy * sgn * (ext - 1.1)
                        _add_cyl(bm_goals, (px, py, 0.10), (px, py, 3.45), 0.085, segs=8, mat_idx=1)
                        _add_cyl(bm_goals, (px, py, 3.42), (bx, by, 3.42), 0.075, segs=8, mat_idx=1)
                        add_box(bm_goals, bx, by, 3.42, 0.05, 1.80, 1.05, mat_idx=2, rot_z=ang)
                        rx, ry = bx - ux * sgn * 0.35, by - uy * sgn * 0.35
                        add_box(bm_goals, rx, ry, 3.05, 0.45, 0.45, 0.04, mat_idx=3, rot_z=ang)

    if daytime and len(bm_courts.verts) > 0:
        finish_bmesh_object(bm_courts, "Sports_Court_Surfaces", [m_play_grn, m_apron_red], col)
    else:
        bm_courts.free()
    if daytime and len(bm_fence.verts) > 0:
        finish_bmesh_object(bm_fence, "Sports_Court_Fences_And_Lights", [m_fence_post, m_fence_mesh, mats["granite_grey"], mats["dark_metal"], mats["lamp_warm"]], col)
    else:
        bm_fence.free()
    finish_bmesh_object(bm_lines, "Sports_Court_Markings", [mats["road_white"]], col)
    goal_mats = [mats["steel_brushed"], mats["dark_metal"], mats["arch_glass"], mats["terracotta_red"]]
    if daytime:
        bb_glass = bpy.data.materials.get("basketball_backboard_glass")
        if bb_glass is None:
            bb_glass = bpy.data.materials.new("basketball_backboard_glass")
            bb_glass.use_nodes = True
            bs_bb = bb_glass.node_tree.nodes.get("Principled BSDF")
            bs_bb.inputs["Base Color"].default_value = (0.92, 0.96, 0.95, 1.0)
            bs_bb.inputs["Roughness"].default_value = 0.03
        goal_mats.extend([m_hoop_teal, bb_glass])
    finish_bmesh_object(bm_goals, "Sports_Goals_Stanchions", goal_mats, col)
    finish_bmesh_object(bm_towers, "Stadium_Floodlight_Towers", [mats["dark_metal"], mats["lamp_warm"]], col)
    return pitch_count


def _build_crest_island_details(mats, col):
    """Adds rich dark garden_mulch soil base under 校徽岛 hedges and crisp dark shadow risers/joints on the 3 circular steps."""
    cx, cy = _PLAZA_CX, _PLAZA_CY
    mulch_mat = mats.get("garden_mulch", mats.get("soil_dark", mats["asphalt_worn"]))
    bm_soil = bmesh.new()
    # Cover bright lawn_grass cylinder (r=12.0, z=0.08..0.24) underneath all 4 concentric hedge rings
    _add_flat_annulus(bm_soil, cx, cy, 3.70, 11.84, 0.244, 0.278, segs=96, mat_idx=0)
    # Deeper dark mulch bed tucked strictly inside Step 3 (r=11.84..12.18, z=0.41) under Ring 1 leaves
    _add_flat_annulus(bm_soil, cx, cy, 10.76, 11.82, 0.244, 0.388, segs=96, mat_idx=0)
    finish_bmesh_object(bm_soil, "School_Crest_Island_MulchBase", [mulch_mat], col, recalc_normals=False)

    bm_steps = bmesh.new()
    # Recessed dark shadow riser bands + subtle dark tread nosing reveals on all 3 granite plinth steps
    step_specs = (
        (12.88, 0.088, 0.190, 12.525, 12.852),  # Step 1 (outer)
        (12.50, 0.192, 0.300, 12.205, 12.472),  # Step 2 (middle)
        (12.18, 0.302, 0.410, 11.860, 12.152),  # Step 3 (inner)
    )
    for r_riser, z_lo, z_hi, r_t0, r_t1 in step_specs:
        # Dark recessed shadow riser band (stops 2.2cm below nosing edge for crisp undercut shadow!)
        _add_flat_annulus(bm_steps, cx, cy, r_riser + 0.004, r_riser + 0.024, z_lo, z_hi - 0.022, segs=96, mat_idx=0)
        # Subtle crisp dark nosing groove lip marking each step perimeter from aerial & eye level
        _add_flat_annulus(bm_steps, cx, cy, r_riser - 0.028, r_riser + 0.008, z_hi + 0.001, z_hi + 0.007, segs=96, mat_idx=0)
        # 36 radial granite block joint lines across each step tread
        rm = 0.5 * (r_t0 + r_t1)
        rlen = max(0.05, r_t1 - r_t0)
        for k in range(36):
            a = 2.0 * math.pi * k / 36.0
            add_box(bm_steps, cx + math.cos(a) * rm, cy + math.sin(a) * rm, z_hi + 0.004, rlen, 0.026, 0.006, mat_idx=0, rot_z=a)
    finish_bmesh_object(bm_steps, "School_Crest_Island_StepDetails", [mats["paver_dark"]], col, recalc_normals=False)


def _car_paint_mat(name, base_col):
    """Realistic clearcoated metallic automotive paint material (reused cleanly if existing)."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.58
        bsdf.inputs["Roughness"].default_value = 0.22
        bsdf.inputs["Specular IOR Level"].default_value = 0.55
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.90
            bsdf.inputs["Coat Roughness"].default_value = 0.04
    return m


def _car_simple_mat(name, base_col, rough=0.5, metal=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
    return m


def _add_parked_car(bm, cx, cy, z_ground, yaw, body_mat_idx, is_suv=False):
    """Adds a clean contoured low-poly passenger car (body, cabin glass, roof, mirrors, lights, 4 wheels)."""
    # Local frame: +X = front, +Y = left, +Z = up; mat indices: body_mat_idx, glass=6, tire=7, alloy=8, head=9, tail=10
    if is_suv:
        half_l, half_w, r_wh = 2.30, 0.93, 0.36
        z_bot, z_belt, z_roof = 0.24, 0.98, 1.66
        profile = [
            (-2.22, 0.28), (-2.30, 0.62), (-2.18, 0.98), (-1.94, 1.56),
            (-1.72, 1.66), (0.28, 1.66), (1.02, 1.02), (2.06, 0.92),
            (2.26, 0.72), (2.30, 0.38), (2.16, 0.24), (-2.08, 0.24),
        ]
        cab_x0, cab_x1, cab_z0, cab_z1 = -1.86, 0.92, 0.98, 1.58
    else:
        half_l, half_w, r_wh = 2.26, 0.90, 0.32
        z_bot, z_belt, z_roof = 0.20, 0.86, 1.44
        profile = [
            (-2.22, 0.26), (-2.26, 0.58), (-2.10, 0.86), (-1.62, 0.90),
            (-1.05, 1.40), (-0.72, 1.44), (0.28, 1.44), (0.98, 0.89),
            (1.98, 0.80), (2.22, 0.62), (2.26, 0.34), (2.12, 0.20), (-2.06, 0.20),
        ]
        cab_x0, cab_x1, cab_z0, cab_z1 = -1.48, 0.88, 0.86, 1.38

    xf = Matrix.Translation((cx, cy, z_ground)) @ Matrix.Rotation(yaw, 4, "Z")

    def _xf_pt(lx, ly, lz):
        return xf @ Vector((lx, ly, lz))

    # Lower contoured chassis/body shell (full width to beltline, slight tumblehome above beltline)
    def _w_at_z(lz):
        if lz <= z_belt:
            return half_w
        t = min(1.0, (lz - z_belt) / max(0.05, z_roof - z_belt))
        return half_w * (1.0 - 0.17 * t)

    vl = [bm.verts.new(_xf_pt(lx,  _w_at_z(lz), lz)) for lx, lz in profile]
    vr = [bm.verts.new(_xf_pt(lx, -_w_at_z(lz), lz)) for lx, lz in profile]
    n_p = len(profile)
    for k in range(n_p):
        kn = (k + 1) % n_p
        try:
            f_top = bm.faces.new((vl[k], vr[k], vr[kn], vl[kn]))
            f_top.material_index = body_mat_idx
            f_top.smooth = True
        except ValueError:
            pass
    for side_vs, rev in ((vl, False), (vr, True)):
        try:
            f_s = bm.faces.new(list(reversed(side_vs)) if rev else side_vs)
            f_s.material_index = body_mat_idx
        except ValueError:
            pass

    # Recessed dark tinted wraparound greenhouse glass slightly proud of sloped upper sides/windshields
    for sgn in (-1.0, 1.0):
        gw0 = _w_at_z(cab_z0 + 0.04) + 0.012
        gw1 = _w_at_z(cab_z1 - 0.04) + 0.012
        x_f0, x_f1 = cab_x1 - 0.06, cab_x1 - (0.58 if not is_suv else 0.56)
        x_r0, x_r1 = cab_x0 + 0.08, cab_x0 + (0.48 if not is_suv else 0.24)
        vs_g = [
            bm.verts.new(_xf_pt(x_r0, sgn * gw0, cab_z0 + 0.04)),
            bm.verts.new(_xf_pt(x_f0, sgn * gw0, cab_z0 + 0.04)),
            bm.verts.new(_xf_pt(x_f1, sgn * gw1, cab_z1 - 0.04)),
            bm.verts.new(_xf_pt(x_r1, sgn * gw1, cab_z1 - 0.04)),
        ]
        try:
            fg = bm.faces.new(vs_g if sgn < 0 else list(reversed(vs_g)))
            fg.material_index = 6
        except ValueError:
            pass
        # Side mirrors
        mx, my, mz = 0.72, sgn * (half_w + 0.09), cab_z0 + 0.08
        m_mir = xf @ Matrix.Translation((mx, my, mz)) @ Matrix.Diagonal((0.18, 0.16, 0.10, 1.0))
        ret_m = bmesh.ops.create_cube(bm, size=1.0, matrix=m_mir)
        mverts = set(ret_m["verts"])
        for f in bm.faces:
            if all(v in mverts for v in f.verts):
                f.material_index = body_mat_idx

    # Front windshield & rear backlight dark tinted glass quads
    wf_bot = half_w * 0.88
    wf_top = _w_at_z(cab_z1 - 0.04) * 0.90
    wx_b = cab_x1 + 0.08
    wx_t = cab_x1 - (0.60 if not is_suv else 0.58)
    for x0_q, x1_q, is_front in ((wx_b, wx_t, True), (cab_x0 - 0.02, cab_x0 + (0.48 if not is_suv else 0.24), False)):
        vs_w = [
            bm.verts.new(_xf_pt(x0_q, -wf_bot, cab_z0 + 0.05)),
            bm.verts.new(_xf_pt(x0_q,  wf_bot, cab_z0 + 0.05)),
            bm.verts.new(_xf_pt(x1_q,  wf_top, cab_z1 - 0.04)),
            bm.verts.new(_xf_pt(x1_q, -wf_top, cab_z1 - 0.04)),
        ]
        try:
            fw = bm.faces.new(vs_w if is_front else list(reversed(vs_w)))
            fw.material_index = 6
        except ValueError:
            pass

    # Subtle dark grille, front headlights & rear taillights
    for lx_l, sy_l, sz_l, y_offs, m_idx in (
        (half_l + 0.006, 0.86, 0.18, (0.0,), 7),
        (half_l - 0.02,  0.34, 0.11, (-0.60, 0.60), 9),
        (-half_l + 0.01, 0.38, 0.10, (-0.58, 0.58), 10),
    ):
        for yo in y_offs:
            ml = xf @ Matrix.Translation((lx_l, yo, z_belt - 0.26)) @ Matrix.Diagonal((0.06, sy_l, sz_l, 1.0))
            rl = bmesh.ops.create_cube(bm, size=1.0, matrix=ml)
            lvs = set(rl["verts"])
            for f in bm.faces:
                if all(v in lvs for v in f.verts):
                    f.material_index = m_idx

    # 4 black rubber tires + brushed silver alloy wheel hubs seated flush on z_ground
    axles = (-1.34, 1.38) if is_suv else (-1.32, 1.36)
    for ax in axles:
        for sgn in (-1.0, 1.0):
            wy = sgn * (half_w - 0.09)
            mw = xf @ Matrix.Translation((ax, wy, r_wh)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
            rt = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=14,
                radius1=r_wh, radius2=r_wh, depth=0.22, matrix=mw,
            )
            tvs = set(rt["verts"])
            for f in bm.faces:
                if all(v in tvs for v in f.verts):
                    f.material_index = 7
            mh = xf @ Matrix.Translation((ax, wy + sgn * 0.02, r_wh)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
            rh = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=12,
                radius1=r_wh * 0.60, radius2=r_wh * 0.60, depth=0.20, matrix=mh,
            )
            hvs = set(rh["verts"])
            for f in bm.faces:
                if all(v in hvs for v in f.verts):
                    f.material_index = 8


def _build_parked_cars(mats, col):
    """Places 11 realistic muted low-poly parked passenger cars in South Gate visitor stalls & Rotunda lane."""
    car_mats = [
        _car_paint_mat("car_pearl_white",  (0.80, 0.80, 0.78)),   # 0
        _car_paint_mat("car_silver",       (0.58, 0.60, 0.63)),   # 1
        _car_paint_mat("car_charcoal",     (0.14, 0.15, 0.17)),   # 2
        _car_paint_mat("car_navy",         (0.07, 0.10, 0.17)),   # 3
        _car_paint_mat("car_pewter",       (0.38, 0.37, 0.35)),   # 4
        _car_paint_mat("car_obsidian",     (0.05, 0.05, 0.06)),   # 5
        _car_simple_mat("car_tint_glass",  (0.03, 0.04, 0.06), rough=0.04, metal=0.18),  # 6
        _car_simple_mat("car_tire_rubber", (0.04, 0.04, 0.045), rough=0.88, metal=0.02), # 7
        mats["steel_brushed"],                                                             # 8
        _car_simple_mat("car_headlight",   (0.86, 0.87, 0.84), rough=0.12, metal=0.10),  # 9
        _car_simple_mat("car_taillight",   (0.36, 0.04, 0.04), rough=0.18, metal=0.08),  # 10
    ]
    bm = bmesh.new()
    # 9 cars neatly occupying SouthGate_Visitor_Parking perpendicular stalls (asphalt top z=0.080)
    specs = [
        # North row (y=-169.35, clear of wheel stops at y=-166.9)
        (-49.2, -169.35, 0.080,  math.pi * 0.5, 0, False),
        (-46.6, -169.35, 0.080,  math.pi * 0.5, 2, True),
        (-41.4, -169.35, 0.080, -math.pi * 0.5, 1, False),
        (-36.2, -169.35, 0.080,  math.pi * 0.5, 3, False),
        (-31.0, -169.35, 0.080,  math.pi * 0.5, 4, True),
        # South row (y=-186.65, clear of wheel stops at y=-189.1)
        (-49.2, -186.65, 0.080, -math.pi * 0.5, 1, False),
        (-44.0, -186.65, 0.080, -math.pi * 0.5, 5, False),
        (-38.8, -186.65, 0.080,  math.pi * 0.5, 0, True),
        (-33.6, -186.65, 0.080, -math.pi * 0.5, 2, False),
        # 2 cars neatly curb-parked along north shoulder of 迎宾路 south of Circular Rotunda (road top z=0.060)
        (72.84, -128.94, 0.060, -0.145,         3, False),
        (82.09, -129.68, 0.060, -0.015,         1, True),
    ]
    for cx, cy, zg, yaw, bmat, is_suv in specs:
        _add_parked_car(bm, cx, cy, zg, yaw, bmat, is_suv=is_suv)
    finish_bmesh_object(bm, "Campus_Parked_Cars", car_mats, col, recalc_normals=False)
    return len(specs)


def _build_roads_and_props(osm_data, mats, col, *, daytime):
    """Builds campus roads (plaza-clipped), markings, crosswalks, signs, 6 noticeboards, 12 benches, sheds & 60 lamps."""
    bm_curbs = bmesh.new()
    bm_marks = bmesh.new()  # 0=road_white
    bm_grates = bmesh.new() # 0=dark_metal, 1=dark_interior
    bm_props = bmesh.new()  # 0=dark_metal, 1=steel_brushed, 2=wood_slat, 3=arch_glass, 4=lamp_warm, 5=granite_grey, 6=terracotta_red, 7=paver_dark, 8=corridor_led_warm, 9=crimson_metal
    lamp_pts = []
    major_runs = []
    yinxing_runs = []
    road_specs = []  # (pts, road_w, curb_hw, curb_z, is_major, has_dash, has_edge, add_lamps)
    road_count = 0

    for r in osm_data.get("campusRoads", []):
        rid = r.get("id")
        if rid in (823115614, 823115618, 823115619):
            continue
        raw_pts = poly_osm_to_bl(r.get("points", []))
        if len(raw_pts) < 2:
            continue
        name, hw = r.get("name", ""), r.get("highway", "")
        is_major = any(k in name for k in ("迎宾路", "香樟路", "玉兰路", "银杏路"))
        has_dash = is_major
        has_edge = is_major
        add_lamps = is_major or ("樱花路" in name)
        if rid == 1124148475:
            # Smoothly extend the stray west-side wedge east along south edge of visitor parking into forecourt SW edge
            raw_pts = raw_pts + [(-56.0, -195.8), (-44.0, -195.7), (-31.0, -195.6), (-17.8, -195.4)]
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 5.4, 0.0585, mats["asphalt_worn"], 2.84, 0.115, "CampusRoad"
            clear_margin, has_dash, has_edge, add_lamps = 0.0, True, False, True
        elif rid in (1124148476, 1124148486):
            road_w = 5.2 if rid == 1124148476 else 5.6
            road_z, road_mat, curb_hw, curb_z, prefix = 0.0585, mats["asphalt_worn"], road_w * 0.5 + 0.14, 0.115, "CampusRoad"
            clear_margin, has_dash, has_edge, add_lamps = 0.0, True, False, False
        elif is_major:
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 6.8, 0.06, mats["asphalt_worn"], 3.52, 0.12, "CampusRoad"
            clear_margin = 0.0  # tuck asphalt (z=0.06) cleanly flush to r=25.4m under z=0.085 plaza stone
        elif "樱花路" in name:
            # Official campus map 培英路 (S-curve avenue behind 学海 & 厚德楼): full curbed dark asphalt + lane markings!
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 6.6, 0.060, mats["asphalt_worn"], 3.42, 0.12, "CampusRoad"
            clear_margin, is_major, has_dash, has_edge, add_lamps = curb_hw + 0.20, True, True, True, True
        elif rid in (1123911290, 1123911291, 1123911292, 1123911293, 1123911303, 1123911320, 1123911322):
            # Dorm-canteen avenues (verified in step_27_shot_5 & step_16_shot_4: crisp curbs, white edges & streetlamps)
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 4.8, 0.0585, mats["asphalt_worn"], 2.52, 0.115, "CampusRoad"
            clear_margin, has_dash, has_edge, add_lamps = 0.0, False, True, True
        elif hw == "service":
            if rid == 1123911299:
                continue  # skip dead-end uncurbed asphalt stub jutting into Baiweixuan front lawn!
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 4.6, 0.058, mats["asphalt_worn"], 0.0, 0.0, "CampusRoad"
            clear_margin = 0.0
        elif hw == "pedestrian":
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 3.2, 0.056, mats["paver_dark"], 0.0, 0.0, "CampusPath"
            clear_margin = 0.0
        else:
            road_w, road_z, road_mat, curb_hw, curb_z, prefix = 3.2, 0.056, mats["concrete_sidewalk"], 0.0, 0.0, "CampusPath"
            clear_margin = 0.0

        # Clip ALL campus roads & paths strictly outside Circular 校徽 Ring Plaza (r=25.4m) and rotated 至善广场
        sub_runs = _clip_polyline_outside_plaza(raw_pts, step=0.8, margin=clear_margin)
        if not sub_runs:
            continue
        road_count += 1

        for s_idx, pts in enumerate(sub_runs):
            if rid == 823115609 and len(pts) >= 4:
                pts = _smooth_polyline(pts, iters=1)
            r_name = f"{prefix}_{rid}" if len(sub_runs) == 1 else f"{prefix}_{rid}_{s_idx}"
            # 0.18mm micro-stagger eliminates coplanar Cycles z-fighting at 90° path/road intersections!
            z_stagger = road_z + ((road_count * 3 + s_idx) % 23) * 0.00018
            create_road_ribbon(r_name, pts, road_w, z_stagger, road_mat, col)
            if has_dash or is_major or curb_hw > 0.0:
                road_specs.append((pts, road_w, curb_hw, curb_z, is_major, has_dash, has_edge, add_lamps))
            if is_major and road_w >= 5.5:
                major_runs.append(pts)
                if "银杏路" in name:
                    yinxing_runs.append(pts)

    # Official 《襄阳四中校园平面图》 complete continuous campus road ring:
    # 迎宾路 loops + 聚智路北段 + 沐阳路(北环直通百味轩/思味轩) + 拓末路/东环北段 + 食堂前大道!
    extra_loops = (
        (
            "CampusRoad_EastRotundaLoop",
            _smooth_polyline([
                (79.5, -156.0), (88.0, -152.0), (95.5, -145.0),
                (100.5, -136.5), (107.0, -130.5), (116.5, -127.6), (126.47, -126.21),
            ], iters=2),
            6.8, 0.0595, 3.52, 0.12, True, True, True,
        ),
        (
            "CampusRoad_EastGateLink",
            [(81.5, -169.0), (96.0, -171.2), (114.02, -173.98)],
            5.6, 0.0590, 2.94, 0.115, True, False, False,
        ),
        (
            "CampusRoad_WestParkingLoop",
            _smooth_polyline([
                (-64.42, -196.60), (-59.5, -192.5), (-56.6, -186.0),
                (-56.4, -176.0), (-56.4, -166.0), (-56.2, -158.0), (-55.5, -152.1),
            ], iters=2),
            5.0, 0.0590, 2.64, 0.115, True, False, True,
        ),
        # 聚智路北段 (continuous west ring road past 荆玉楼, 楚玉楼, 悟道楼 up to 沐阳路!)
        (
            "CampusRoad_JuzhiNorth",
            _smooth_polyline([
                (-125.4, 58.9), (-132.0, 92.0), (-138.8, 134.0),
                (-145.8, 180.0), (-151.5, 222.0), (-153.5, 236.0),
            ], iters=1),
            6.8, 0.060, 3.52, 0.12, True, True, True,
        ),
        # 沐阳路 (complete north perimeter avenue past 悟道楼, 百味轩一食堂, 思味轩二食堂, 传道楼, 问道楼!)
        (
            "CampusRoad_MuyangNorth",
            _smooth_polyline([
                (-153.5, 236.0), (-110.0, 242.5), (-48.0, 251.5),
                (18.0, 261.2), (76.0, 269.6), (145.0, 279.6),
                (205.0, 288.0), (246.0, 293.0),
            ], iters=1),
            7.2, 0.060, 3.72, 0.12, True, True, True,
        ),
        # 拓末路 + 东北环路 (east loop past 兰心楼 / 兰蕙楼 / 排球场 connecting 畅新路 -> 沐阳路!)
        (
            "CampusRoad_TuomoEastNorth",
            _smooth_polyline([
                (166.9, 70.4), (208.0, 76.5), (252.0, 84.0),
                (260.0, 102.0), (255.0, 165.0), (250.0, 235.0), (246.0, 293.0),
            ], iters=2),
            6.6, 0.060, 3.42, 0.12, True, True, True,
        ),
        # 食堂南侧迎宾大道 (connecting 培英路/梦想大道 directly across the front plazas of 百味轩 & 思味轩!)
        (
            "CampusRoad_CanteenFrontAve",
            _smooth_polyline([
                (-12.0, 168.0), (22.0, 173.5), (62.0, 180.0), (104.0, 187.5),
            ], iters=1),
            6.2, 0.0595, 3.22, 0.12, True, True, True,
        ),
    )
    for l_name, l_pts, l_w, l_z, l_chw, l_cz, l_dash, l_edge, l_lamp in extra_loops:
        create_road_ribbon(l_name, l_pts, l_w, l_z, mats["asphalt_worn"], col)
        road_specs.append((l_pts, l_w, l_chw, l_cz, l_edge, l_dash, l_edge, l_lamp))
        if l_w >= 5.5:
            major_runs.append(l_pts)
        road_count += 1

    # Add crisp 2.2m flanking granite sidewalks along all major curbed campus roads!
    bm_sw = bmesh.new()
    for r_idx, (pts, road_w, curb_hw, curb_z, is_major, _, _, _) in enumerate(road_specs):
        if not is_major or curb_hw <= 0.0:
            continue
        sw_off = curb_hw + 1.15
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            elen = math.hypot(dx, dy)
            if elen < 0.4:
                continue
            ang = math.atan2(dy, dx)
            nx, ny = -dy / elen, dx / elen
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            for sgn in (-1.0, 1.0):
                sx_p, sy_p = mx + nx * sw_off * sgn, my + ny * sw_off * sgn
                if not _in_plaza_stone_foot(sx_p, sy_p, margin=0.8):
                    add_box(bm_sw, sx_p, sy_p, 0.068, elen + 0.15, 2.05, 0.056, mat_idx=0, rot_z=ang)
    finish_bmesh_object(bm_sw, "Campus_Road_Sidewalks", [mats["concrete_sidewalk"]], col)

    # Extra official-map intersection zebra crosswalks (西门创举路, 培英路, 食堂前, 沐阳路)
    for cw_x, cw_y, cw_ang, cw_w in (
        (-112.0, -52.8, 0.15, 6.4),   # 创举路 × 聚智路
        (-124.5,  58.5, 0.15, 6.4),   # 培英路 × 聚智路
        (165.0,   68.5, 1.72, 6.4),   # 畅新路 × 拓末路
        (25.0,   174.0, 0.16, 6.0),   # 百味轩（一食堂）正门前
        (64.5,   180.5, 0.16, 6.0),   # 思味轩（二食堂）正门前
        (42.0,   264.8, 0.15, 6.8),   # 沐阳路食堂北门
    ):
        for s_k in range(-4, 5):
            off_s = s_k * 0.65
            sx = cw_x - math.sin(cw_ang) * off_s
            sy = cw_y + math.cos(cw_ang) * off_s
            add_box(bm_marks, sx, sy, 0.076, 2.8, 0.34, 0.016, mat_idx=0, rot_z=cw_ang)

    # Emit crisp dashed white centerlines, edge lines & junction-aware raised granite curbs across all roads
    all_curb_blockers = [(idx, pts, rw * 0.5 - 0.10) for idx, (pts, rw, chw, _, _, _, _, _) in enumerate(road_specs) if chw > 0.0]

    def _in_other_road(my_idx, px, py):
        for o_idx, o_pts, o_hw in all_curb_blockers:
            if o_idx == my_idx:
                continue
            d_o = _nearest_on_polylines(px, py, [o_pts])[0]
            if d_o < o_hw:
                return True
        return False

    # Keep road curbs cleanly open where the two small bridges, store back walkways & canteen back doors meet the street
    dorm_entry_gaps = (
        (-13.1, 195.0, 2.8),   # Boys' small bridge road landing
        (-49.2, 204.2, 2.8),   # Boys' store north back walkway
        (-10.3, 207.0, 4.4),   # 百味轩 west back door walkway
        (104.6, 192.7, 2.8),   # Girls' small bridge road landing
        (135.5, 214.1, 2.8),   # Girls' store north back walkway
        ( 96.1, 222.5, 3.0),   # 思味轩 east dorm-side door walkway
    )

    def _in_dorm_entry_gap(px, py):
        return any(math.hypot(px - gx, py - gy) < gr for gx, gy, gr in dorm_entry_gaps)

    for r_idx, (pts, road_w, curb_hw, curb_z, is_major, has_dash, has_edge, add_lamps) in enumerate(road_specs):
        if has_dash and road_w >= 4.8:
            # Crisp white dashed centerlines (exact 2.2m dash / 2.4m gap = 4.6m pitch at z=0.075)
            cycle_pos = 0.0
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                dx, dy = x2 - x1, y2 - y1
                elen = math.hypot(dx, dy)
                if elen < 0.05:
                    continue
                ux, uy = dx / elen, dy / elen
                ang = math.atan2(uy, ux)
                pos = 0.0
                while pos < elen - 1e-5:
                    in_dash = cycle_pos < 2.2 - 1e-5
                    step_len = min(elen - pos, (2.2 if in_dash else 4.6) - cycle_pos)
                    if in_dash and step_len > 0.20:
                        dm = pos + 0.5 * step_len
                        mx_d, my_d = x1 + ux * dm, y1 + uy * dm
                        if not _in_plaza_stone_foot(mx_d, my_d, margin=0.15):
                            add_box(bm_marks, mx_d, my_d, 0.075, step_len, 0.14, 0.016, mat_idx=0, rot_z=ang)
                    pos += step_len
                    cycle_pos = (cycle_pos + step_len) % 4.6

        if curb_hw > 0.0:
            edge_off = min(3.0, road_w * 0.5 - 0.36)
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                dx, dy = x2 - x1, y2 - y1
                elen = math.hypot(dx, dy)
                if elen < 0.2:
                    continue
                ang = math.atan2(dy, dx)
                nx, ny = -dy / elen, dx / elen
                mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
                # Subdivide near plaza stone, south junctions & dorm bridge/door crossings so curbs open cleanly!
                near_hub = (
                    (math.hypot(mx - _PLAZA_CX, my - _PLAZA_CY) < 65.0)
                    or (my < -118.0 and -72.0 <= mx <= 136.0)
                    or (175.0 <= my <= 235.0 and -65.0 <= mx <= 155.0)
                )
                n_sub = max(1, int(math.ceil(elen / 1.2))) if near_hub else max(1, int(math.ceil(elen / 6.0)))
                sub_len = elen / n_sub
                for k in range(n_sub):
                    t_mid = (k + 0.5) / n_sub
                    smx, smy = x1 + dx * t_mid, y1 + dy * t_mid
                    for sgn in (1.0, -1.0):
                        cx_k, cy_k = smx + nx * curb_hw * sgn, smy + ny * curb_hw * sgn
                        if (
                            not _in_plaza_stone_foot(cx_k, cy_k, margin=0.14)
                            and not _in_other_road(r_idx, cx_k, cy_k)
                            and not _in_dorm_entry_gap(cx_k, cy_k)
                        ):
                            add_box(bm_curbs, cx_k, cy_k, curb_z, sub_len + 0.08, 0.24, 0.10, mat_idx=0, rot_z=ang)
                        if has_edge and road_w >= 4.5:
                            ex_k, ey_k = smx + nx * edge_off * sgn, smy + ny * edge_off * sgn
                            if not _in_plaza_stone_foot(ex_k, ey_k, margin=0.10) and not _in_other_road(r_idx, ex_k, ey_k):
                                add_box(bm_marks, ex_k, ey_k, 0.075, sub_len + 0.05, 0.12, 0.016, mat_idx=0, rot_z=ang)
            if add_lamps:
                for sx, sy, ux, uy in _resample_polyline(pts, 22.0):
                    lx_p, ly_p = sx - uy * (curb_hw + 0.45), sy + ux * (curb_hw + 0.45)
                    if (
                        not _in_plaza_stone_foot(lx_p, ly_p, margin=0.6)
                        and not _in_other_road(r_idx, lx_p, ly_p)
                        and not _in_dorm_entry_gap(lx_p, ly_p)
                    ):
                        lamp_pts.append((lx_p, ly_p, math.atan2(uy, ux)))
            # Cast-iron rectangular storm-drain catch-basin grates (雨水篦子: 0.45m x 0.75m) flush at asphalt road gutters every ~28m!
            if is_major or curb_z == 0.115:
                grate_off = max(0.5, road_w * 0.5 - 0.28)
                for g_i, (sx, sy, ux, uy) in enumerate(_resample_polyline(pts, 28.0)):
                    if g_i == 0:
                        continue
                    g_ang = math.atan2(uy, ux)
                    gnx, gny = -uy, ux
                    for sgn in (1.0, -1.0):
                        gx_d, gy_d = sx + gnx * grate_off * sgn, sy + gny * grate_off * sgn
                        if _in_plaza_stone_foot(gx_d, gy_d, margin=0.25) or _in_other_road(r_idx, gx_d, gy_d):
                            continue
                        # Recessed dark sump pit + cast-iron outer frame (0.75m along road x 0.45m wide)
                        add_box(bm_grates, gx_d, gy_d, 0.063, 0.71, 0.41, 0.008, mat_idx=1, rot_z=g_ang)
                        for dy_f in (-0.205, 0.205):
                            add_box(bm_grates, gx_d + gnx * dy_f, gy_d + gny * dy_f, 0.068, 0.75, 0.04, 0.016, mat_idx=0, rot_z=g_ang)
                        for dx_f in (-0.355, 0.355):
                            add_box(bm_grates, gx_d + ux * dx_f, gy_d + uy * dx_f, 0.068, 0.04, 0.45, 0.016, mat_idx=0, rot_z=g_ang)
                        # 7 crisp parallel transverse cast-iron drainage slats
                        for sl_i in range(-3, 4):
                            off_s = sl_i * 0.092
                            add_box(bm_grates, gx_d + ux * off_s, gy_d + uy * off_s, 0.070, 0.036, 0.38, 0.014, mat_idx=0, rot_z=g_ang)

    # Crisp white zebra crosswalks at 4 key junctions, snapped cleanly onto asphalt carriageways
    # PLUS flush granite curb-ramp transition slabs & flanking stone bollard blocks!
    for jx, jy in (
        (56.0, -128.0),    # SE circular pavilion bend
        (-98.0, -112.0),   # SW rainbow-bridge corner
        (142.0, -55.0),    # East Track crossing
        (-208.0, -68.0),   # West Gate approach
    ):
        dist, px, py, ux, uy = _nearest_on_polylines(jx, jy, major_runs)
        if dist < 18.0 and not _in_plaza_stone_foot(px, py):
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux
            for off in (-2.55, -1.70, -0.85, 0.0, 0.85, 1.70, 2.55):
                add_box(bm_marks, px + nx * off, py + ny * off, 0.075, 3.40, 0.42, 0.016, mat_idx=0, rot_z=ang)
            for sgn in (-1.0, 1.0):
                # Subtle granite curb-ramp apron slab bridging gutter to sidewalk curb
                rx_a, ry_a = px + nx * (sgn * 3.72), py + ny * (sgn * 3.72)
                add_box(bm_curbs, rx_a, ry_a, 0.082, 3.60, 0.88, 0.056, mat_idx=0, rot_z=ang)
                # Flanking chamfered stone bollard transition blocks (0.22m x 0.22m x 0.62m)
                for du_b in (-2.15, 2.15):
                    bx_c = px + ux * du_b + nx * (sgn * 3.92)
                    by_c = py + uy * du_b + ny * (sgn * 3.92)
                    if not _in_plaza_stone_foot(bx_c, by_c, margin=0.25):
                        add_box(bm_props, bx_c, by_c, 0.28, 0.22, 0.22, 0.56, mat_idx=5, rot_z=ang)
                        add_box(bm_props, bx_c, by_c, 0.53, 0.235, 0.235, 0.045, mat_idx=7, rot_z=ang)
                        add_box(bm_props, bx_c, by_c, 0.59, 0.19, 0.19, 0.075, mat_idx=5, rot_z=ang)

    finish_bmesh_object(bm_curbs, "Campus_Road_Curbs", [mats["granite_grey"]], col)
    finish_bmesh_object(bm_marks, "Campus_Road_Markings", [mats["road_white"]], col)
    finish_bmesh_object(bm_grates, "Campus_Storm_Drain_Grates", [mats["dark_metal"], mats["dark_interior"]], col)

    # Street Signposts (sign_yinxing & sign_yinghua)
    for idx, (sx, sy, ang, mkey) in enumerate([
        (-107.0, -49.0, 0.15, "sign_sign_yinxing"),
        (-59.0, 77.0, -0.18, "sign_sign_yinghua"),
        (163.0, 68.0, 0.65, "sign_sign_yinghua"),
    ]):
        _add_cyl(bm_props, (sx, sy, 0.0), (sx, sy, 2.85), 0.045, segs=8, mat_idx=1)
        if mkey in mats:
            create_image_quad(f"Campus_StreetSign_{idx}", sx, sy, 2.55, 1.35, 0.45, ang, mats[mkey], col, double_sided=True)

    # 4 Upgraded Glass-Fronted Campus Bulletin Boards flanking 明德楼/立德楼 main entrances (removed 2 non-existent red boards beside 至美楼 stairs!)
    noticeboards = [
        (-37.8, -33.2, math.pi * 0.5 + _PLAZA_ROT),  # Mingde north flank of main entrance
        (-32.8, -64.2, math.pi * 0.5 + _PLAZA_ROT),  # Mingde south flank of main entrance
        ( 48.2, -12.0, math.pi * 0.5 + _PLAZA_ROT),  # Lide north flank (clear of relocated main entrance & courtyard portal)
        ( 55.2, -49.8, math.pi * 0.5 + _PLAZA_ROT),  # Lide south flank of main entrance
    ]
    # Flush curbed granite walkway pads tying all lawn-side noticeboards cleanly into adjacent campus avenues (zero marooned props!)
    for nbx, nby, nbang in noticeboards:
        add_box(bm_props, nbx, nby, 0.042, 4.10, 2.20, 0.084, mat_idx=7, rot_z=nbang)
        if nbx < -30.0:  # connect Mingde west-lawn noticeboards (path.png) straight east to the avenue & west to Mingde arcade!
            add_box(bm_props, nbx + 5.8, nby - 0.85, 0.040, 2.10, 12.5, 0.080, mat_idx=7, rot_z=nbang)
    for idx, (nx, ny, ang) in enumerate(noticeboards):
        ux, uy = math.cos(ang), math.sin(ang)
        pnx, pny = -uy, ux
        # Stepped granite pedestal shoes + sturdy dark-steel square posts with base flange collars
        for s in (-1.52, 1.52):
            px_p, py_p = nx + ux * s, ny + uy * s
            add_box(bm_props, px_p, py_p, 0.11, 0.28, 0.28, 0.22, mat_idx=5, rot_z=ang)
            add_box(bm_props, px_p, py_p, 0.235, 0.18, 0.18, 0.03, mat_idx=0, rot_z=ang)
            add_box(bm_props, px_p, py_p, 1.35, 0.11, 0.11, 2.24, mat_idx=0, rot_z=ang)
        # Pitched dark-metal canopy hood (angled front & back rain eaves + ridge cap + crimson fascia trim + warm under-LED)
        for sgn_r in (-1.0, 1.0):
            p0 = (nx + pnx * (sgn_r * 0.52), ny + pny * (sgn_r * 0.52), 2.38)
            p1 = (nx + pnx * (sgn_r * 0.02), ny + pny * (sgn_r * 0.02), 2.66)
            _add_thick_quad(
                bm_props,
                (p0[0] - ux * 1.82, p0[1] - uy * 1.82, p0[2]),
                (p0[0] + ux * 1.82, p0[1] + uy * 1.82, p0[2]),
                (p1[0] + ux * 1.82, p1[1] + uy * 1.82, p1[2]),
                (p1[0] - ux * 1.82, p1[1] - uy * 1.82, p1[2]),
                0.055, mat_idx=0,
            )
            add_box(bm_props, nx + pnx * (sgn_r * 0.52), ny + pny * (sgn_r * 0.52), 2.34, 3.68, 0.06, 0.09, mat_idx=9, rot_z=ang)
            # Subtle recessed under-hood warm LED strip illuminating poster glass
            add_box(bm_props, nx + pnx * (sgn_r * 0.18), ny + pny * (sgn_r * 0.18), 2.34, 2.92, 0.045, 0.028, mat_idx=8, rot_z=ang)
        add_box(bm_props, nx, ny, 2.68, 3.68, 0.12, 0.06, mat_idx=0, rot_z=ang)
        # Multi-panel cabinet frame (3.12m x 0.16m x 1.44m) + crimson inner trim + 2 vertical mullion dividers
        add_box(bm_props, nx, ny, 1.48, 3.12, 0.15, 1.44, mat_idx=0, rot_z=ang)
        add_box(bm_props, nx, ny, 1.48, 3.00, 0.17, 1.32, mat_idx=9, rot_z=ang)
        for dv_x in (-0.52, 0.52):
            add_box(bm_props, nx + ux * dv_x, ny + uy * dv_x, 1.48, 0.055, 0.215, 1.34, mat_idx=0, rot_z=ang)
        # Front & rear reflective arch_glass protective glazing panels (strictly proud of poster quads!)
        for sgn_g in (-1.0, 1.0):
            add_box(bm_props, nx + pnx * (sgn_g * 0.105), ny + pny * (sgn_g * 0.105), 1.48, 2.94, 0.012, 1.26, mat_idx=3, rot_z=ang)
        # Crisp 3-panel UV-mapped poster grid tucked cleanly behind glass
        for sgn_q, r_off in ((-1.0, 0.0), (1.0, math.pi)):
            for p_du, p_w, mkey in (
                (-1.02, 0.88, "sign_corridor_honor_board"),
                ( 0.00, 0.96, "sign_notice_honor"),
                ( 1.02, 0.88, "sign_corridor_honor_board"),
            ):
                m_use = mats.get(mkey, mats.get("sign_notice_honor"))
                if m_use is not None:
                    qx = nx + ux * p_du + pnx * (sgn_q * 0.072)
                    qy = ny + uy * p_du + pny * (sgn_q * 0.072)
                    create_image_quad(f"Campus_Noticeboard_{idx}_{'S' if sgn_q < 0 else 'N'}_{int(round(p_du))}", qx, qy, 1.48, p_w, 1.20, ang + r_off, m_use, col, double_sided=False)

    # 4 Sleek Modern Stone-and-Timber Benches along 学海 terrace & 银杏路 outer curb (至善广场 kept clean & uncluttered per real photos!)
    bench_coords = []
    # South lakeside terrace of 学海 (already on elevated z=0.42 granite terrace, facing North across water)
    bench_coords.extend([(18.0, 50.0, 0.14 + math.pi, False), (27.0, 51.0, 0.14 + math.pi, False)])
    # 银杏路 north sidewalk curb edges (snapped cleanly outside road curb, parallel to road, with paved pad)
    for bx_t, by_t in ((-145.0, -55.0), (-178.0, -60.0)):
        dist, px, py, ux, uy = _nearest_on_polylines(bx_t, by_t, yinxing_runs or major_runs)
        if dist < 12.0:
            # Ensure normal points North (+Y) onto sidewalk curb edge
            nx_r, ny_r = -uy, ux
            if ny_r < 0.0:
                nx_r, ny_r = -nx_r, -ny_r
                ux, uy = -ux, -uy
            bench_coords.append((px + nx_r * 4.24, py + ny_r * 4.24, math.atan2(uy, ux), True))
        else:
            bench_coords.append((bx_t, by_t, 0.14, True))

    for bx, by, ang, add_pad in bench_coords:
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        # Flush paver_dark hardscape pad (2.6m x 1.1m, top z=0.098) framing bench & bin, tied to curb
        if add_pad:
            add_box(bm_props, bx + ux * 0.26, by + uy * 0.26, 0.049, 2.60, 1.10, 0.098, mat_idx=7, rot_z=ang)
        # Granite plinth supports (mat 5)
        for s in (-0.70, 0.70):
            add_box(bm_props, bx + ux * s, by + uy * s, 0.20, 0.20, 0.50, 0.40, mat_idx=5, rot_z=ang)
        # 4 sleek parallel wood_slat seat slats (mat 2)
        for slat in (-0.18, -0.06, 0.06, 0.18):
            add_box(bm_props, bx + nx * slat, by + ny * slat, 0.43, 1.85, 0.095, 0.055, mat_idx=2, rot_z=ang)
        # Backrest dark_metal brackets + 2 timber backrest slats
        for s in (-0.70, 0.70):
            add_box(bm_props, bx + ux * s + nx * 0.22, by + uy * s + ny * 0.22, 0.62, 0.045, 0.045, 0.40, mat_idx=0, rot_z=ang)
        for bz in (0.64, 0.79):
            add_box(bm_props, bx + nx * 0.21, by + ny * 0.21, bz, 1.85, 0.045, 0.11, mat_idx=2, rot_z=ang)
        # Brushed steel bin neatly beside bench end
        _add_cyl(bm_props, (bx + ux * 1.28, by + uy * 1.28, 0.0), (bx + ux * 1.28, by + uy * 1.28, 0.80), 0.17, segs=10, mat_idx=1)

    # Preserve the existing winter layout only.
    sheds = () if daytime else ((-55.5, 129.5, 0.15), (120.5, 159.5, 0.145), (-130.0, 22.0, 1.45))
    for cx, cy, ang in sheds:
        add_box(bm_props, cx, cy, 0.042, 8.8, 3.3, 0.084, mat_idx=7, rot_z=ang)
        if cx > 100.0:
            # Tie girls' dorm bicycle shed cleanly north into the adjacent girls' dorm perimeter apron!
            add_box(bm_props, cx - 0.5, cy + 4.8, 0.040, 3.2, 7.2, 0.080, mat_idx=7, rot_z=ang)
        ux, uy = math.cos(ang), math.sin(ang)
        for sx in (-3.6, 0.0, 3.6):
            _add_cyl(bm_props, (cx + ux * sx + uy * 1.1, cy + uy * sx - ux * 1.1, 0.0), (cx + ux * sx + uy * 1.1, cy + uy * sx - ux * 1.1, 2.25), 0.065, segs=8, mat_idx=0)
        add_box(bm_props, cx, cy, 2.34, 8.2, 2.6, 0.05, mat_idx=3, rot_z=ang)
        for dy_f in (-1.30, 1.30):
            add_box(bm_props, cx - uy * dy_f, cy + ux * dy_f, 2.32, 8.28, 0.08, 0.09, mat_idx=0, rot_z=ang)
        for dx_f in (-4.10, 0.0, 4.10):
            add_box(bm_props, cx + ux * dx_f, cy + uy * dx_f, 2.30, 0.08, 2.64, 0.08, mat_idx=0, rot_z=ang)
        for k in range(6):
            ox = cx + ux * (-3.0 + k * 1.2)
            oy = cy + uy * (-3.0 + k * 1.2)
            w1 = (ox - uy * 0.52, oy + ux * 0.52, 0.34)
            w2 = (ox + uy * 0.52, oy - ux * 0.52, 0.34)
            top_s = (ox - uy * 0.18, oy + ux * 0.18, 0.82)
            top_h = (ox + uy * 0.38, oy - ux * 0.38, 0.92)
            for wx, wy, wz in (w1, w2):
                m_w = Matrix.Translation((wx, wy, wz)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
                ret = bmesh.ops.create_cone(bm_props, cap_ends=True, cap_tris=False, segments=12, radius1=0.33, radius2=0.33, depth=0.05, matrix=m_w)
                wverts = set(ret["verts"])
                for f in bm_props.faces:
                    if all(v in wverts for v in f.verts):
                        f.material_index = 0
            for a, b in ((w1, top_s), (top_s, top_h), (top_h, w2), (w1, (ox, oy, 0.34)), ((ox, oy, 0.34), top_h)):
                _add_cyl(bm_props, a, b, 0.018, segs=6, mat_idx=1)
            _add_cyl(bm_props, (top_h[0] - ux * 0.22, top_h[1] - uy * 0.22, 0.96), (top_h[0] + ux * 0.22, top_h[1] + uy * 0.22, 0.96), 0.016, segs=6, mat_idx=1)

    # 60 Sleek Dark-Metal Campus Pathway Streetlamps (5.2m tall)
    if len(lamp_pts) > 60:
        step = len(lamp_pts) / 60.0
        lamp_pts = [lamp_pts[int(i * step)] for i in range(60)]
    for lx, ly, ang in lamp_pts:
        nx, ny = -math.sin(ang), math.cos(ang)
        _add_cyl(bm_props, (lx, ly, 0.0), (lx, ly, 5.15), 0.07, segs=8, mat_idx=0)
        _add_cyl(bm_props, (lx, ly, 5.10), (lx + nx * 0.85, ly + ny * 0.85, 5.25), 0.045, segs=6, mat_idx=0)
        add_box(bm_props, lx + nx * 0.95, ly + ny * 0.95, 5.22, 0.28, 0.52, 0.08, mat_idx=4, rot_z=ang)

    finish_bmesh_object(
        bm_props, "Campus_Grounds_Props",
        [
            mats["dark_metal"], mats["steel_brushed"], mats["wood_slat"],
            mats["arch_glass"], mats["lamp_warm"], mats["granite_grey"],
            mats["terracotta_red"], mats["paver_dark"],
            mats["corridor_led_warm"], mats["crimson_metal"],
        ], col
    )
    return {"roads": road_count, "streetlamps": len(lamp_pts)}


def build_campus_grounds(osm_data, mats, *, daytime=False):
    """Builds 学海 lake, 劝学长廊, 彩虹桥, 梦想乐章, 400m stadiums, 31 courts, crest island details, roads, cars & props."""
    col = get_collection("Campus_Grounds")
    lakes = _build_lakes(osm_data, mats, col)
    _build_pergolas_and_bridges(osm_data, mats, col, daytime=daytime)
    pitches = _build_sports(osm_data, mats, col, daytime=daytime)
    _build_crest_island_details(mats, col)
    road_stats = _build_roads_and_props(osm_data, mats, col, daytime=daytime)
    parked_cars = _build_parked_cars(mats, col)
    return {"lakes": lakes, "pitches": pitches, "parked_cars": parked_cars, **road_stats}
