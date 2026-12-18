"""1:1 Photorealistic Campus Grounds Builder for Xiangyang No.4 High School:
- 学海 & Southwest Reflective Lakes (stepped wet/dry granite embankment, boulders, cupped lotus leaves & blossoms)
- Photo-Exact 劝学长廊 (curved dark-charcoal steel C-ribs, inscribed vertical timber planks casting diagonal shadows)
- 彩虹桥 arched footbridge & 梦想乐章 pergola
- 东西 400m Standard Stadiums (8-lane track markings, soccer pitch lines, 3D goals, 18m floodlight towers) & 31 sports courts
- Campus internal roads, granite curbs, blue-white street signs, noticeboards, benches+bins, bicycle sheds & 60 streetlamps.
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
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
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
    """Offsets a CCW 2D closed polygon outward by `dist` meters."""
    n = len(pts)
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


def _build_lakes(osm_data, mats, col):
    """Builds 学海 & southwest ponds with riverbed, stepped wet/dry shoreline curb, water, rocks & lotus."""
    rng = random.Random(42)
    bm_curb = bmesh.new()
    bm_rock = bmesh.new()
    bm_lotus = bmesh.new()
    lake_count = 0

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
            # Lower wet dark granite band z=0.0..0.24 (mat 0 = paver_dark)
            add_box(bm_curb, mx + nx * 0.12, my + ny * 0.12, 0.12, elen + 0.22, 0.55, 0.24, mat_idx=0, rot_z=ang)
            # Upper dry warm stone coping z=0.24..0.42 (mat 1 = granite_warm)
            add_box(bm_curb, mx + nx * 0.34, my + ny * 0.34, 0.33, elen + 0.28, 0.44, 0.18, mat_idx=1, rot_z=ang)

            # Lakeside boulders & cupped lotus clusters along shore
            if elen > 2.5 and rng.random() < 0.65:
                t = rng.uniform(0.2, 0.8)
                bx = x1 + dx * t - nx * rng.uniform(0.25, 0.75)
                by = y1 + dy * t - ny * rng.uniform(0.25, 0.75)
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
    return lake_count


def _build_pergolas_and_bridges(osm_data, mats, col):
    """Builds photo-exact 劝学长廊, 彩虹桥 arched footbridge & 梦想乐章 pergola."""
    roads = {r["id"]: r for r in osm_data.get("campusRoads", [])}

    # 1. PHOTO-EXACT 劝学长廊 (id=823115618): dark steel C-ribs + dense vertical & roof timber planks
    if 823115618 in roads:
        pts = poly_osm_to_bl(roads[823115618]["points"])
        create_road_ribbon("Quanxue_Corridor_Deck", pts, 4.6, 0.0, mats["paver_dark"], col, thickness=0.35)
        # Terraced granite water steps along the lakeside (left = South) edge
        left_pts1 = [(x + (-uy) * 2.55, y + ux * 2.55) for x, y, ux, uy in _resample_polyline(pts, 2.0)]
        left_pts2 = [(x + (-uy) * 3.15, y + ux * 3.15) for x, y, ux, uy in _resample_polyline(pts, 2.0)]
        create_road_ribbon("Quanxue_Water_Step1", left_pts1, 0.65, 0.0, mats["paver_dark"], col, thickness=0.25)
        create_road_ribbon("Quanxue_Water_Step2", left_pts2, 0.65, 0.0, mats["granite_warm"], col, thickness=0.14)

        bm_q = bmesh.new()
        uv_q = bm_q.loops.layers.uv.new("UVMap")
        # Mats: 0=dark_metal, 1=wood_slat, 2=sign_pergola_wood_inscribed, 3=arch_glass, 4=corridor_led_warm, 5=lakeside_led_gold, 6=granite_grey, 7=paver_dark

        for x, y, ux, uy in _resample_polyline(pts, 2.4):
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux  # left = South (lakeside), right = North (outer wall)
            # Steel portal frame posts rising to z=3.85m
            add_box(bm_q, x - nx * 2.15, y - ny * 2.15, 2.10, 0.22, 0.18, 3.50, mat_idx=0, rot_z=ang)
            add_box(bm_q, x + nx * 2.15, y + ny * 2.15, 2.10, 0.22, 0.18, 3.50, mat_idx=0, rot_z=ang)
            add_box(bm_q, x, y, 3.82, 0.20, 4.72, 0.18, mat_idx=0, rot_z=ang)
            # Pitched dark-steel gable rafters rising to ridge z=5.05m (matching step_39_shot_1 & ai_xuehai_ref!)
            _add_cyl(bm_q, (x + nx * 2.45, y + ny * 2.45, 3.78), (x, y, 5.05), 0.08, segs=6, mat_idx=0)
            _add_cyl(bm_q, (x - nx * 2.45, y - ny * 2.45, 3.78), (x, y, 5.05), 0.08, segs=6, mat_idx=0)
            _add_cyl(bm_q, (x + nx * 2.12, y + ny * 2.12, 3.15), (x + nx * 1.45, y + ny * 1.45, 3.78), 0.065, segs=6, mat_idx=0)
            _add_cyl(bm_q, (x - nx * 2.12, y - ny * 2.12, 3.25), (x - nx * 1.45, y - ny * 1.45, 3.78), 0.065, segs=6, mat_idx=0)

        # Continuous pitched glass skylight roof + steel ridge beam + warm interior lantern LED strip!
        q_samps = _resample_polyline(pts, 1.8)
        for k in range(len(q_samps) - 1):
            x1, y1, u1x, u1y = q_samps[k]
            x2, y2, u2x, u2y = q_samps[k + 1]
            n1x, n1y = -u1y, u1x
            n2x, n2y = -u2y, u2x
            xm, ym = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            seg_l = math.hypot(x2 - x1, y2 - y1)
            ang = math.atan2(y2 - y1, x2 - x1)
            # Ridge beam & warm glowing ceiling LED strip
            add_box(bm_q, xm, ym, 5.06, seg_l + 0.08, 0.16, 0.16, mat_idx=0, rot_z=ang)
            add_box(bm_q, xm, ym, 3.72, seg_l + 0.04, 0.18, 0.05, mat_idx=4, rot_z=ang)
            # Dusk lakeside golden contour LED light along outer step edge (step_81_shot_1!)
            add_box(bm_q, xm + n1x * 2.90, ym + n1y * 2.90, 0.28, seg_l + 0.06, 0.08, 0.06, mat_idx=5, rot_z=ang)
            # Left & right sloped glass canopy panes
            for sgn in (-1.0, 1.0):
                p1 = (x1 + n1x * 2.48 * sgn, y1 + n1y * 2.48 * sgn, 3.80)
                p2 = (x2 + n2x * 2.48 * sgn, y2 + n2y * 2.48 * sgn, 3.80)
                p3 = (x2, y2, 5.08)
                p4 = (x1, y1, 5.08)
                vs = [bm_q.verts.new(p) for p in (p1, p2, p3, p4)]
                try:
                    bm_q.faces.new(vs if sgn > 0 else list(reversed(vs))).material_index = 3
                except ValueError:
                    pass

        for idx, (x, y, ux, uy) in enumerate(_resample_polyline(pts, 0.42)):
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux
            # North wall rhythmic vertical timber planks + lakeside decorative timber screen piers
            mat_i = 2 if (idx % 4 == 2) else 1
            _add_uv_box(bm_q, uv_q, x - nx * 2.04, y - ny * 2.04, 2.15, 0.28, 0.07, 3.35, mat_idx=mat_i, rot_z=ang)
            if (idx % 9) < 3:
                _add_uv_box(bm_q, uv_q, x + nx * 2.04, y + ny * 2.04, 2.15, 0.26, 0.07, 3.35, mat_idx=1, rot_z=ang)

        # Continuous warm slatted wooden benches lining both edges (0.46m seat height)
        for seg_x, seg_y, ux, uy in _resample_polyline(pts, 1.8):
            ang = math.atan2(uy, ux)
            nx, ny = -uy, ux
            for side in (-1.75, 1.75):
                bx, by = seg_x + nx * side, seg_y + ny * side
                add_box(bm_q, bx, by, 0.78, 1.76, 0.48, 0.06, mat_idx=1, rot_z=ang)
                add_box(bm_q, bx, by, 0.56, 0.12, 0.40, 0.40, mat_idx=0, rot_z=ang)

        # Foreground 学海 South Lakeside Granite Viewing Terrace & Low Cantilevered Stone Bench Railing (step_39_shot_1!)
        add_box(bm_q, 23.0, 52.0, 0.24, 15.0, 7.0, 0.36, mat_idx=6, rot_z=0.14)
        # Low dark-grey granite bench railing along north & east edges overlooking 学海 water
        add_box(bm_q, 22.5, 55.3, 0.72, 14.8, 0.46, 0.14, mat_idx=7, rot_z=0.14)
        add_box(bm_q, 30.2, 52.8, 0.72, 0.46, 6.8, 0.14, mat_idx=7, rot_z=0.14)
        for px in (-6.0, -2.0, 2.0, 6.0):
            add_box(bm_q, 22.5 + px, 55.3 + px * 0.14, 0.48, 0.26, 0.34, 0.42, mat_idx=7, rot_z=0.14)
        # Dusk warm golden edge strip beneath viewing terrace overhang (step_81_shot_1!)
        add_box(bm_q, 22.5, 55.55, 0.34, 14.6, 0.07, 0.06, mat_idx=5, rot_z=0.14)

        finish_bmesh_object(bm_q, "Quanxue_Corridor_Structure", [
            mats["dark_metal"], mats["wood_slat"], mats["sign_pergola_wood_inscribed"],
            mats["arch_glass"], mats["corridor_led_warm"], mats["lakeside_led_gold"],
            mats["granite_grey"], mats["paver_dark"],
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
            prev_pts = cur
        finish_bmesh_object(bm_b, "Rainbow_Bridge_823115614", [mats["wood_slat"], mats["dark_metal"]], col)

    # 3. 梦想乐章 (id=823115619): modern timber-and-steel pergola walkway
    if 823115619 in roads:
        pts = poly_osm_to_bl(roads[823115619]["points"])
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


def _build_sports(osm_data, mats, col):
    """Builds 东西 400m stadiums (tracks, lane lines, soccer fields, 3D goals, 18m towers) & 31 courts."""
    bm_lines = bmesh.new()
    bm_goals = bmesh.new()
    bm_towers = bmesh.new()
    # tower mats: 0=dark_metal, 1=lamp_warm
    # goal/stanchion mats: 0=steel_brushed, 1=dark_metal, 2=arch_glass, 3=terracotta_red

    # 1. Track multipolygons (15030685 West, 15034905 East)
    for rel in osm_data.get("campusRelations", []):
        if rel.get("id") in (15030685, 15034905):
            outers = rel.get("outers", [])
            if outers:
                pts = poly_osm_to_bl(outers[0])
                create_ground_polygon(f"Stadium_Track_{rel['id']}", pts, 0.09, mats["track_red"], col)

    # 2. 8-lane white running track lines around closed oval tracks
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
                        add_box(bm_lines, (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.105, elen + 0.04, 0.06, 0.015, mat_idx=0, rot_z=math.atan2(dy, dx))
        elif len(pts) == 2:
            p1, p2 = pts[0], pts[1]
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            elen = math.hypot(dx, dy)
            if elen > 1.0:
                ang = math.atan2(dy, dx)
                nx, ny = -dy / elen, dx / elen
                for lane in range(7):
                    ox, oy = nx * lane * 1.22, ny * lane * 1.22
                    add_box(bm_lines, (p1[0] + p2[0]) * 0.5 + ox, (p1[1] + p2[1]) * 0.5 + oy, 0.105, elen, 0.06, 0.015, mat_idx=0, rot_z=ang)

    # 3. Pitches: 2 soccer fields + 31 courts
    pitch_count = 0
    for p in osm_data.get("pitches", []):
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
            # Standard pitch markings & 3D goals aligned to longest axis
            half_l, half_w = 50.0, 32.0
            for sx in (-half_l, half_l):
                add_box(bm_lines, cx + ux * sx, cy + uy * sx, 0.135, 0.14, half_w * 2.0, 0.018, mat_idx=0, rot_z=ang)
                # Penalty box (16.5m x 40.32m) & goal box (5.5m x 18.32m)
                sgn = -1.0 if sx > 0 else 1.0
                add_box(bm_lines, cx + ux * (sx + sgn * 16.5), cy + uy * (sx + sgn * 16.5), 0.135, 0.14, 40.32, 0.018, mat_idx=0, rot_z=ang)
                add_box(bm_lines, cx + ux * (sx + sgn * 5.5), cy + uy * (sx + sgn * 5.5), 0.135, 0.14, 18.32, 0.018, mat_idx=0, rot_z=ang)
                for py in (-20.16, 20.16):
                    add_box(bm_lines, cx + ux * (sx + sgn * 8.25) + vx * py, cy + uy * (sx + sgn * 8.25) + vy * py, 0.135, 16.5, 0.14, 0.018, mat_idx=0, rot_z=ang)
                for py in (-9.16, 9.16):
                    add_box(bm_lines, cx + ux * (sx + sgn * 2.75) + vx * py, cy + uy * (sx + sgn * 2.75) + vy * py, 0.135, 5.5, 0.14, 0.018, mat_idx=0, rot_z=ang)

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
                add_box(bm_lines, cx + vx * sy, cy + vy * sy, 0.135, half_l * 2.0, 0.14, 0.018, mat_idx=0, rot_z=ang)
            add_box(bm_lines, cx, cy, 0.135, 0.14, half_w * 2.0, 0.018, mat_idx=0, rot_z=ang)
            for k in range(24):
                a1, a2 = k * math.pi / 12.0, (k + 1) * math.pi / 12.0
                p1 = (cx + 9.15 * math.cos(a1), cy + 9.15 * math.sin(a1))
                p2 = (cx + 9.15 * math.cos(a2), cy + 9.15 * math.sin(a2))
                add_box(bm_lines, (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.135, 2.45, 0.12, 0.018, mat_idx=0, rot_z=(a1 + a2) * 0.5 + math.pi * 0.5)

            # 4 tall 18m stadium floodlight towers around each stadium
            for sx in (-64.0, 64.0):
                for sy in (-46.0, 46.0):
                    tx, ty = cx + ux * sx + vx * sy, cy + uy * sx + vy * sy
                    _add_cyl(bm_towers, (tx, ty, 0.0), (tx, ty, 18.0), 0.24, segs=10, mat_idx=0)
                    add_box(bm_towers, tx, ty, 18.1, 0.45, 3.6, 0.25, mat_idx=0, rot_z=ang)
                    for pod in (-1.2, 0.0, 1.2):
                        add_box(bm_towers, tx + vx * pod, ty + vy * pod, 18.35, 0.38, 0.52, 0.32, mat_idx=1, rot_z=ang)
        else:
            court_mat = mats["track_red"] if sport in ("badminton", "beachvolleyball") else mats["court_blue"]
            create_ground_polygon(f"Court_{p['id']}", pts, 0.10, court_mat, col)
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

    finish_bmesh_object(bm_lines, "Sports_Court_Markings", [mats["road_white"]], col)
    finish_bmesh_object(bm_goals, "Sports_Goals_Stanchions", [mats["steel_brushed"], mats["dark_metal"], mats["arch_glass"], mats["terracotta_red"]], col)
    finish_bmesh_object(bm_towers, "Stadium_Floodlight_Towers", [mats["dark_metal"], mats["lamp_warm"]], col)
    return pitch_count


def _build_roads_and_props(osm_data, mats, col):
    """Builds campus roads, granite curbs, street signs, noticeboards, benches, bike sheds & 60 lamps."""
    bm_curbs = bmesh.new()
    bm_props = bmesh.new()  # 0=dark_metal, 1=steel_brushed, 2=wood_slat, 3=arch_glass, 4=lamp_warm
    lamp_pts = []
    road_count = 0

    for r in osm_data.get("campusRoads", []):
        rid = r.get("id")
        if rid in (823115614, 823115618, 823115619):
            continue
        pts = poly_osm_to_bl(r.get("points", []))
        if len(pts) < 2:
            continue
        road_count += 1
        name, hw = r.get("name", ""), r.get("highway", "")
        is_major = any(k in name for k in ("迎宾路", "香樟路", "玉兰路", "银杏路"))
        if is_major:
            create_road_ribbon(f"CampusRoad_{rid}", pts, 6.2, 0.08, mats["asphalt_worn"], col)
            curb_hw = 3.22
        elif "樱花路" in name:
            create_road_ribbon(f"CampusRoad_{rid}", pts, 5.4, 0.08, mats["paver_plaza"], col)
            curb_hw = 2.82
        elif hw == "service":
            create_road_ribbon(f"CampusRoad_{rid}", pts, 4.6, 0.075, mats["asphalt_worn"], col)
            curb_hw = 0.0
        else:
            create_road_ribbon(f"CampusPath_{rid}", pts, 3.2, 0.07, mats["concrete_sidewalk"], col)
            curb_hw = 0.0

        if curb_hw > 0.0:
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
                add_box(bm_curbs, mx + nx * curb_hw, my + ny * curb_hw, 0.13, elen + 0.1, 0.24, 0.10, mat_idx=0, rot_z=ang)
                add_box(bm_curbs, mx - nx * curb_hw, my - ny * curb_hw, 0.13, elen + 0.1, 0.24, 0.10, mat_idx=0, rot_z=ang)
            for sx, sy, ux, uy in _resample_polyline(pts, 22.0):
                lamp_pts.append((sx - uy * (curb_hw + 0.45), sy + ux * (curb_hw + 0.45), math.atan2(uy, ux)))

    finish_bmesh_object(bm_curbs, "Campus_Road_Curbs", [mats["granite_grey"]], col)

    # Street Signposts (sign_yinxing & sign_yinghua)
    for idx, (sx, sy, ang, mkey) in enumerate([
        (-107.0, -49.0, 0.15, "sign_sign_yinxing"),
        (-59.0, 77.0, -0.18, "sign_sign_yinghua"),
        (163.0, 68.0, 0.65, "sign_sign_yinghua"),
    ]):
        _add_cyl(bm_props, (sx, sy, 0.0), (sx, sy, 2.85), 0.045, segs=8, mat_idx=1)
        if mkey in mats:
            create_image_quad(f"Campus_StreetSign_{idx}", sx, sy, 2.55, 1.35, 0.45, ang, mats[mkey], col, double_sided=True)

    # 2 Covered Glass-Framed Campus Noticeboards (至善广场 & 明德楼)
    for idx, (nx, ny, ang) in enumerate([(5.0, -78.0, 0.0), (-26.0, -56.0, math.pi * 0.5)]):
        ux, uy = math.cos(ang), math.sin(ang)
        for s in (-1.45, 1.45):
            _add_cyl(bm_props, (nx + ux * s, ny + uy * s, 0.0), (nx + ux * s, ny + uy * s, 2.35), 0.06, segs=8, mat_idx=0)
        add_box(bm_props, nx, ny, 2.42, 3.30, 0.65, 0.14, mat_idx=0, rot_z=ang)
        add_box(bm_props, nx, ny, 1.45, 2.85, 0.10, 1.38, mat_idx=0, rot_z=ang)
        add_box(bm_props, nx, ny, 1.45, 2.74, 0.18, 1.28, mat_idx=3, rot_z=ang)
        if "sign_notice_honor" in mats:
            create_image_quad(f"Campus_Noticeboard_{idx}", nx, ny, 1.45, 2.68, 1.22, ang, mats["sign_notice_honor"], col, double_sided=True)

    # 12 Slatted Wooden Park Benches + Stainless Bins (至善广场 & 学海)
    bench_coords = [
        (-4.0, -68.0, 0.0), (14.0, -68.0, 0.0), (-4.0, -104.0, math.pi), (14.0, -104.0, math.pi),
        (32.0, -72.0, -math.pi * 0.5), (32.0, -96.0, -math.pi * 0.5),
        (8.0, 52.0, 0.2), (24.0, 48.0, 0.1), (42.0, 50.0, -0.15),
        (2.0, 82.0, -1.4), (56.0, 74.0, 1.5), (16.0, 108.0, math.pi),
    ]
    for bx, by, ang in bench_coords:
        ux, uy = math.cos(ang), math.sin(ang)
        add_box(bm_props, bx, by, 0.44, 1.75, 0.48, 0.06, mat_idx=2, rot_z=ang)
        add_box(bm_props, bx - uy * 0.22, by + ux * 0.22, 0.72, 1.75, 0.05, 0.36, mat_idx=2, rot_z=ang)
        for s in (-0.72, 0.72):
            add_box(bm_props, bx + ux * s, by + uy * s, 0.22, 0.06, 0.44, 0.44, mat_idx=0, rot_z=ang)
        _add_cyl(bm_props, (bx + ux * 1.25, by + uy * 1.25, 0.0), (bx + ux * 1.25, by + uy * 1.25, 0.82), 0.18, segs=10, mat_idx=1)

    # 3 Covered Bicycle Parking Sheds with 3D multi-tube bicycles
    for cx, cy, ang in [(-66.0, 128.0, 0.15), (122.0, 152.0, -0.15), (-130.0, 22.0, 1.45)]:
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
        [mats["dark_metal"], mats["steel_brushed"], mats["wood_slat"], mats["arch_glass"], mats["lamp_warm"]], col
    )
    return {"roads": road_count, "streetlamps": len(lamp_pts)}


def build_campus_grounds(osm_data, mats):
    """Builds 学海 lake, 劝学长廊, 彩虹桥, 梦想乐章, 400m stadiums, 31 courts, roads & campus props."""
    col = get_collection("Campus_Grounds")
    lakes = _build_lakes(osm_data, mats, col)
    _build_pergolas_and_bridges(osm_data, mats, col)
    pitches = _build_sports(osm_data, mats, col)
    road_stats = _build_roads_and_props(osm_data, mats, col)
    return {"lakes": lakes, "pitches": pitches, **road_stats}
