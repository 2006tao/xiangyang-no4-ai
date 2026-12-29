"""1:1 Architectural Builder for Xiangyang No.4 High School (Huancheng South Rd Campus).
Builds campus grounds, photo-exact Zhishan Plaza, circular 1954 School Crest Island,
South Gate forecourt & visitor parking, perimeter fence, photo-exact South Gate,
Open Marble Book, Flagpole Podium, West Gate, all 46 buildings + 5 relations,
Zhishan Rotunda, entrance colonnades, 3D gold plaques, and banners.
"""
import math
import random
from pathlib import Path
import bmesh
import bpy
from mathutils import Matrix, Vector

from geom import (
    FONT_SERIF,
    add_box,
    add_cyl_along,
    build_detailed_building,
    create_3d_text,
    create_calligraphy_curve,
    create_ground_polygon,
    create_image_quad,
    ensure_ccw,
    finish_bmesh_object,
    get_collection,
    poly_center,
    poly_longest_angle,
    poly_osm_to_bl,
)
from build_gym import build_gymnasium

CALLIGRAPHY_JSON = Path(__file__).resolve().parents[1] / "assets" / "signs" / "south_gate_calligraphy.json"

# Master campus central spine (aligned from 校徽石 Island to 升旗台) & South Gate forecourt frame
PLAZA_OX, PLAZA_OY, PLAZA_ANG = 20.83, -106.08, 0.142
GATE_OX, GATE_OY, GATE_ANG = 29.01, -176.0, 0.1348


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


def _zbox(bm, cx, cy, rot_z, lx, ly, z_bot, z_top, sx, sy, mat_idx=0):
    _lbox(bm, cx, cy, rot_z, lx, ly, (z_bot + z_top) * 0.5, sx, sy, z_top - z_bot, mat_idx)


def _add_flat_ring(bm, cx, cy, r_in, r_out, z_bot, z_top, segs=72, mat_idx=0, open_front=False, rot_z=0.0, arc_gap_deg=48.0):
    """Builds a hollow concentric flat stone ring (or open-front curved arc when open_front=True)."""
    bot_i, bot_o, top_i, top_o = [], [], [], []
    arc_gap = math.radians(arc_gap_deg)
    for k in range(segs + int(open_front)):
        a = (rot_z - math.pi * 0.5 + arc_gap) + (math.tau - 2.0 * arc_gap) * k / segs if open_front else 2.0 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        bot_i.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z_bot)))
        bot_o.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z_bot)))
        top_i.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z_top)))
        top_o.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z_top)))
    if open_front:
        for i in (0, -1):
            bm.faces.new((bot_i[i], top_i[i], top_o[i], bot_o[i])).material_index = mat_idx
    for k in range(segs):
        kn = (k + 1) % len(top_i)
        for vs in (
            (top_i[k], top_o[k], top_o[kn], top_i[kn]),
            (bot_o[k], bot_i[k], bot_i[kn], bot_o[kn]),
            (bot_o[k], bot_o[kn], top_o[kn], top_o[k]),
            (bot_i[kn], bot_i[k], top_i[k], top_i[kn]),
        ):
            bm.faces.new(vs).material_index = mat_idx


def _add_hedge_ring(bm, cx, cy, r_in, r_out, z_bot, h_base, segs=72, mat_idx=0, north_rise=0.0, rot_z=0.0, seed=0, open_front=False, arc_gap_deg=48.0):
    """Builds a manicured concentric trimmed hedge ring with tapered crown and subtle organic variation."""
    rng = random.Random(seed)
    taper = min(0.11, (r_out - r_in) * 0.14)
    bot_i, bot_o, top_i, top_o = [], [], [], []
    arc_gap = math.radians(arc_gap_deg)
    for k in range(segs+int(open_front)):
        a = (rot_z - math.pi*0.5 + arc_gap) + (math.tau - 2.0*arc_gap)*k/segs if open_front else math.tau*k/segs
        ca, sa = math.cos(a), math.sin(a)
        north_fac = max(0.0, math.sin(a - rot_z))
        h = h_base + north_rise * (north_fac ** 1.35)
        wob_z = rng.uniform(-0.014, 0.018)
        wob_r = rng.uniform(-0.02, 0.02)
        bot_i.append(bm.verts.new((cx + ca * r_in, cy + sa * r_in, z_bot)))
        bot_o.append(bm.verts.new((cx + ca * r_out, cy + sa * r_out, z_bot)))
        top_i.append(bm.verts.new((cx + ca * (r_in + taper + wob_r), cy + sa * (r_in + taper + wob_r), z_bot + h + wob_z)))
        top_o.append(bm.verts.new((cx + ca * (r_out - taper - wob_r), cy + sa * (r_out - taper - wob_r), z_bot + h + wob_z)))
    if open_front:
        for i in (0, -1):
            bm.faces.new((bot_i[i], top_i[i], top_o[i], bot_o[i])).material_index = mat_idx
    for k in range(segs):
        kn = (k + 1) % len(top_i)
        for vs in (
            (top_i[k], top_o[k], top_o[kn], top_i[kn]),
            (bot_o[k], bot_o[kn], top_o[kn], top_o[k]),
            (bot_i[kn], bot_i[k], top_i[k], top_i[kn]),
            (bot_o[k], bot_i[k], bot_i[kn], bot_o[kn]),
        ):
            f = bm.faces.new(vs)
            f.material_index = mat_idx
            f.smooth = True


def _add_rect_hedge(bm, cx, cy, rot_z, lx, ly, sx, sy, z_bot, height, mat_idx=0, seed=0):
    """Builds a subdivided manicured rectangular hedge bar with tapered top and gentle natural irregularity."""
    rng = random.Random(seed)
    taper_x = min(0.08, sx * 0.14) if sy > sx else 0.02
    taper_y = min(0.08, sy * 0.14) if sx >= sy else 0.02
    nx = max(2, int(round(sx / 0.85)))
    ny = max(2, int(round(sy / 0.85)))
    def _pt(u, v, z, shx=0.0, shy=0.0):
        px = lx + (u - 0.5) * max(0.05, sx - 2.0 * shx)
        py = ly + (v - 0.5) * max(0.05, sy - 2.0 * shy)
        wx, wy = _l2w(cx, cy, rot_z, px, py)
        return (wx, wy, z)

    top_g = []
    for j in range(ny + 1):
        v = j / ny
        row = []
        for i in range(nx + 1):
            u = i / nx
            dz = rng.uniform(-0.012, 0.016)
            crown = 0.022 * (1.0 - abs(2.0 * u - 1.0)) * (1.0 - abs(2.0 * v - 1.0))
            row.append(bm.verts.new(_pt(u, v, z_bot + height + dz + crown, taper_x, taper_y)))
        top_g.append(row)
    bot_g = [[None] * (nx + 1) for _ in range(ny + 1)]
    for j in range(ny + 1):
        for i in range(nx + 1):
            if i in (0, nx) or j in (0, ny):
                bot_g[j][i] = bm.verts.new(_pt(i / nx, j / ny, z_bot, 0.0, 0.0))
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((top_g[j][i], top_g[j][i + 1], top_g[j + 1][i + 1], top_g[j + 1][i]))
            f.material_index = mat_idx
            f.smooth = True
    for i in range(nx):
        for vs in (
            (bot_g[0][i], bot_g[0][i + 1], top_g[0][i + 1], top_g[0][i]),
            (bot_g[ny][i + 1], bot_g[ny][i], top_g[ny][i], top_g[ny][i + 1]),
        ):
            f = bm.faces.new(vs)
            f.material_index = mat_idx
            f.smooth = True
    for j in range(ny):
        for vs in (
            (bot_g[j + 1][0], bot_g[j][0], top_g[j][0], top_g[j + 1][0]),
            (bot_g[j][nx], bot_g[j + 1][nx], top_g[j + 1][nx], top_g[j][nx]),
        ):
            f = bm.faces.new(vs)
            f.material_index = mat_idx
            f.smooth = True


def _add_curbed_rect_bed(bm_curb, bm_lawn, cx, cy, rot_z, lx, ly, sx, sy, z_base=0.08, curb_w=0.34, curb_h=0.16, lawn_z=0.165):
    """Builds a hollow low granite-curbed rectangular lawn bed with recessed lush grass turf."""
    hw, hd = sx * 0.5, sy * 0.5
    z_top = z_base + curb_h
    # North & South curbs (full width)
    for sy_s in (-hd + curb_w * 0.5, hd - curb_w * 0.5):
        _zbox(bm_curb, cx, cy, rot_z, lx, ly + sy_s, z_base, z_top, sx, curb_w, 0)
        _zbox(bm_curb, cx, cy, rot_z, lx, ly + sy_s, z_top, z_top + 0.045, sx + 0.04, curb_w + 0.04, 1)
    # West & East curbs (between north & south curbs)
    inner_len = max(0.2, sy - 2.0 * curb_w)
    for sx_s in (-hw + curb_w * 0.5, hw - curb_w * 0.5):
        _zbox(bm_curb, cx, cy, rot_z, lx + sx_s, ly, z_base, z_top, curb_w, inner_len, 0)
        _zbox(bm_curb, cx, cy, rot_z, lx + sx_s, ly, z_top, z_top + 0.045, curb_w + 0.04, inner_len, 1)
    # Recessed lush turf inside curb
    _zbox(bm_lawn, cx, cy, rot_z, lx, ly, z_base, lawn_z, max(0.2, sx - 2.0 * curb_w), max(0.2, inner_len), 0)


def _build_grounds_and_fence(osm_data, mats, col, *, daytime):
    areas = osm_data.get("areas", {})
    campus_pts = poly_osm_to_bl(areas["campus"]["points"])
    create_ground_polygon("Campus_Lawn", campus_pts, 0.02, mats["lawn_grass"], col)
    for pk in ("tuozhanPark", "baiguoGarden", "southWestPark"):
        if pk in areas:
            create_ground_polygon(f"Campus_{pk}", poly_osm_to_bl(areas[pk]["points"]), 0.04, mats["lawn_grass"], col)

    # ── 1. Unified Clean Light-Grey Gridded Stone Plaza (至善广场 + South Gate Forecourt, micro-staggered z to prevent Cycles z-fighting!) ──
    bm_plaza = bmesh.new()
    # Circular Ring Plaza (r = 25.5m centered behind South Gate at 校徽石 island, top z=0.0865)
    _cyl(bm_plaza, PLAZA_OX, PLAZA_OY, 0.06325, 25.5, 25.5, 0.0465, 72, 0)
    # Entrance throat connecting South Gate north exit smoothly into Circular Ring Plaza (top z=0.0845)
    _zbox(bm_plaza, PLAZA_OX, PLAZA_OY, PLAZA_ANG, 0.0, -35.25, 0.04, 0.0845, 42.0, 28.5, 0)
    # Grand Central Rectangular Plaza (40m wide x 76m long, top z=0.0850, clean under ring top 0.0865!)
    _zbox(bm_plaza, PLAZA_OX, PLAZA_OY, PLAZA_ANG, 0.0, 54.0, 0.04, 0.0850, 40.0, 76.0, 0)
    # North landing apron linking rectangular plaza flush to 升旗台 & 至美楼 steps (top z=0.0840)
    _zbox(bm_plaza, PLAZA_OX, PLAZA_OY, PLAZA_ANG, 0.0, 104.75, 0.04, 0.0840, 44.0, 25.5, 0)
    # Symmetrical East & West tree-promenade stone strips (top z=0.0835)
    for side in (-1.0, 1.0):
        _zbox(bm_plaza, PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 27.4, 68.5, 0.04, 0.0835, 14.8, 95.0, 0)
    # South Gate Forecourt Plaza (105m x 38m centered at (31.0, -176.0), top z=0.0830)
    _zbox(bm_plaza, GATE_OX, GATE_OY, GATE_ANG, 0.0, 0.0, 0.04, 0.0830, 105.0, 38.0, 0)
    finish_bmesh_object(bm_plaza, "Zhishan_Plaza_Stone", [mats["paver_plaza"]], col, recalc_normals=False)

    # ── 2. Crisp Inlaid Darker-Grey Stone Rings & Rectangular Grid Strips (micro-staggered z to prevent Cycles coplanar blackout!) ──
    bm_inlay = bmesh.new()
    for r_in, r_out in ((16.00, 16.55), (19.60, 20.20), (24.40, 25.45)):
        _add_flat_ring(bm_inlay, PLAZA_OX, PLAZA_OY, r_in, r_out, 0.084, 0.0910, 96, 0)
    for k in range(0 if daytime else 8):
        a = PLAZA_ANG + k * math.pi * 0.25
        rm = (12.88 + 24.40) * 0.5
        add_box(bm_inlay, PLAZA_OX + math.cos(a) * rm, PLAZA_OY + math.sin(a) * rm, 0.0879, 11.52, 0.36, 0.0074, 0, a)

    # Rectangular central plaza longitudinal bands (clipped razor-flush to circular outer ring r=25.45)
    bands = ((-19.6, 0.68), (-13.0, 0.42), (-6.5, 0.42), (0.0, 0.50), (6.5, 0.42), (13.0, 0.42), (19.6, 0.68))
    if daytime:
        # BV1Ga411x7DX 02:34: clear centre framed by paired side strips.
        bands = [(side*x, width) for side in (-1, 1) for x, width in ((14.1, .25), (16, 1.1), (19.6, .55))]
    for lx, bw in bands:
        y0 = math.sqrt(max(0.0, 25.45 * 25.45 - lx * lx))
        y1 = 116.5
        _zbox(bm_inlay, PLAZA_OX, PLAZA_OY, PLAZA_ANG, lx, (y0 + y1) * 0.5, 0.0845, 0.0922, bw, y1 - y0, 0)
    # Rectangular central plaza transverse bands (staggered +1.2mm over longitudinal bands to prevent coplanar intersection blackout)
    cross_bands = ((27.0, 0.46), (38.5, 0.42), (50.0, 0.42), (61.5, 0.42), (73.0, 0.42), (84.5, 0.42), (92.0, 0.68), (103.5, 0.42), (116.0, 0.68))
    if daytime:
        cross_bands = ((27, .42), (29, 1), (48, .2), (70, .2), (90, 1), (92, .42), (116, .48))
    for ly, bw in cross_bands:
        _zbox(bm_inlay, PLAZA_OX, PLAZA_OY, PLAZA_ANG, 0.0, ly, 0.0850, 0.0934, 39.88, bw, 0)
    # South throat stone guide lines (between South Gate north exit and circular plaza)
    for lx, bw in ((-20.4, 0.64), (-11.2, 0.42), (0.0, 0.46), (11.2, 0.42), (20.4, 0.64)):
        y_top = -math.sqrt(max(0.0, 25.45 * 25.45 - lx * lx))
        y_bot = -48.2
        if y_top > y_bot + 0.5:
            _zbox(bm_inlay, PLAZA_OX, PLAZA_OY, PLAZA_ANG, lx, (y_top + y_bot) * 0.5, 0.0845, 0.0922, bw, y_top - y_bot, 0)
    for ly in (-39.5, -31.0):
        _zbox(bm_inlay, PLAZA_OX, PLAZA_OY, PLAZA_ANG, 0.0, ly, 0.0850, 0.0934, 41.2, 0.42, 0)

    # South Gate Forecourt linear paving bands — 100% mirror-symmetric around Gate centerline gx=0!
    for gx, bw in ((-51.8, 0.72), (-26.0, 0.42), (-21.8, 0.42), (-11.5, 0.44), (11.5, 0.44), (21.8, 0.42), (26.0, 0.42), (51.8, 0.72)):
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, gx, -2.2, 0.0845, 0.0922, bw, 33.2, 0)
    # Center bands symmetrically framing the closed 4-sided Open Book square island
    for gx in (-6.7, 0.0, 6.7):
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, gx, 8.85, 0.0845, 0.0922, 0.38, 10.6, 0)
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, gx, -14.8, 0.0845, 0.0922, 0.38, 7.6, 0)
    # Forecourt transverse bands (matching step_16_shot_1.png & step_16_shot_2.png, +1.2mm proud of longitudinal bands)
    for gy, bw in ((-18.65, 0.68), (-12.5, 0.40), (11.2, 0.40)):
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, 0.0, gy, 0.0850, 0.0934, 104.2, bw, 0)
    for gy in (-4.0, 5.2):
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, -29.6, gy, 0.0850, 0.0934, 44.0, 0.40, 0)
        _zbox(bm_inlay, GATE_OX, GATE_OY, GATE_ANG, 29.8, gy, 0.0850, 0.0934, 44.0, 0.40, 0)
    inlay = (_get_or_make_simple_mat("plaza_grey_inlay", (.365, .358, .342), rough=.82)
             if daytime else mats["paver_dark"])
    finish_bmesh_object(bm_inlay, "Zhishan_Plaza_Inlays", [inlay], col, recalc_normals=False)

    # ── 3. Symmetrical Curbed Lawn Beds (East/West Promenade, Flagpole Flanks, Forecourt Flanks) ──
    bm_curb, bm_bed_lawn = bmesh.new(), bmesh.new()
    for side in (-1.0, 1.0):
        # Leave a clear cross-axis plaza entrance gap at ly in [60.5..74.0] aligning with 明德楼 & 立德楼 main entrances (step_25.png!)
        for ly, blen in ((33.5, 16.5), (52.5, 14.5), (82.0, 15.5)):
            _add_curbed_rect_bed(bm_curb, bm_bed_lawn, PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 28.0, ly, 9.2, blen, 0.08, 0.34, 0.16, 0.17)
        # Flush rectangular turf lawn beds flanking the north zebra crosswalk IN FRONT OF the elevated LED screens (1:1 to real side/front photos!)
        _add_curbed_rect_bed(bm_curb, bm_bed_lawn, PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 17.4, 101.2, 8.4, 4.8, 0.08, 0.24, 0.14, 0.15)
        # Narrow symmetrical flanking beds on South Gate forecourt (matching step_25_shot_2.png)
        _add_curbed_rect_bed(bm_curb, bm_bed_lawn, GATE_OX, GATE_OY, GATE_ANG, side * 44.0, -4.0, 4.8, 16.0, 0.08, 0.30, 0.16, 0.17)
    finish_bmesh_object(bm_curb, "Zhishan_Promenade_Curbs", [mats["granite_grey"], mats["granite_warm"]], col)
    finish_bmesh_object(bm_bed_lawn, "Zhishan_Promenade_Lawns", [mats["lawn_grass"]], col)

    # ── 4. 4 Pairs (8 Total) Tall Square White Stone Culture / Light Pillars (至善广场文化灯柱) ──
    bm_pil = bmesh.new()
    # Mats: 0=white_marble, 1=granite_grey, 2=paver_dark, 3=dark_metal, 4=lamp_warm, 5=bronze_metal, 6=gold_metal
    for side in (-1.0, 1.0):
        px = side * 21.2
        # Flank the paved cross-axis entrance plaza (ly in [60.5..74.0]) cleanly on left & right (`step_65_shot_2.png`!)
        for ly in (26.5, 52.5, 79.0, 98.5):
            if daytime:
                # Pale square stone piers with a narrow gilded head panel.
                def pier(z0, z1, width, mat):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, z0, z1, width, width, mat)
                pier(.084, .26, 1.32, 1)
                pier(.26, 7.16, 1.07, 0)
                for k in range(1, 10):
                    pier(.26 + k*.69, .274 + k*.69, 1.077, 1)
                for dx, dy in ((0, 1), (0, -1), (-1, 0), (1, 0)):
                    for off, w, mat in ((.55, .73, 5), (.58, .62, 6)):
                        _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px+dx*off, ly+dy*off,
                              5.42, 6.88, w if dy else .035, w if dx else .035, mat)
                pier(7.16, 7.23, 1.11, 1)
                continue
            # Stepped 3-tier granite plinth base (flush landing pad + wide lower step + chamfered plinth + dark reveal collar)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.085, 0.115, 1.96, 1.96, 2)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.115, 0.305, 1.44, 1.44, 1)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.305, 0.615, 1.24, 1.24, 1)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.615, 0.705, 1.12, 1.12, 1)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.705, 0.765, 1.04, 1.04, 2)
            # Tall square white marble shaft (0.95m x 0.95m) + crisp vertical corner flutes
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 0.765, 6.465, 0.95, 0.95, 0)
            for flute_off in (-0.34, 0.34):
                for fx_o, fy_o, sx_t, sy_t in (
                    (flute_off, -0.476, 0.075, 0.024), (flute_off, 0.476, 0.075, 0.024),
                    (-0.476, flute_off, 0.024, 0.075), (0.476, flute_off, 0.024, 0.075),
                ):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + fx_o, ly + fy_o, 1.10, 4.78, sx_t, sy_t, 2)
            # Lower recessed bronze/dark relief plaque frames on all 4 shaft faces (z=1.55..4.52m, clear below top gold emblem!)
            for f_nx, f_ny, horiz in ((0.0, -1.0, True), (0.0, 1.0, True), (-1.0, 0.0, False), (1.0, 0.0, False)):
                ox_p = f_nx * 0.486
                oy_p = f_ny * 0.486
                bx_s, by_s = (0.50, 0.026) if horiz else (0.026, 0.50)
                _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_p, ly + oy_p, 1.55, 4.52, bx_s, by_s, 2)
                # Proud perimeter bronze molding frame (top, bottom, left, right rails)
                ox_f, oy_f = f_nx * 0.496, f_ny * 0.496
                for pz_r in (1.53, 4.54):
                    rx_s, ry_s = (0.58, 0.044) if horiz else (0.044, 0.58)
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_f, ly + oy_f, pz_r - 0.035, pz_r + 0.035, rx_s, ry_s, 5)
                for s_r in (-0.26, 0.26):
                    ox_s = ox_f + (s_r if horiz else 0.0)
                    oy_s = oy_f + (0.0 if horiz else s_r)
                    vx_s, vy_s = (0.055, 0.044) if horiz else (0.044, 0.055)
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_s, ly + oy_s, 1.50, 4.57, vx_s, vy_s, 5)

                # BOLD Beveled Gold Embossed Top Emblem Plates (0.72m wide x 1.35m tall, z=4.92..6.27m) on ALL 4 faces!
                gz0, gz1 = 4.92, 6.27
                gz_mid = 0.5 * (gz0 + gz1)
                # Dark bronze outer backing bezel wrapping tightly around upper shaft
                ox_bk, oy_bk = f_nx * 0.492, f_ny * 0.492
                _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_bk, ly + oy_bk, gz0 - 0.055, gz1 + 0.055, 0.84 if horiz else 0.038, 0.038 if horiz else 0.84, 5)
                # Main gold_metal embossed plate (0.72m x 1.35m)
                ox_g, oy_g = f_nx * 0.506, f_ny * 0.506
                _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_g, ly + oy_g, gz0, gz1, 0.72 if horiz else 0.030, 0.030 if horiz else 0.72, 6)
                # Proud dark-bronze perimeter molding rails framing the gold emblem plate
                ox_m, oy_m = f_nx * 0.522, f_ny * 0.522
                for rz_m in (gz0 - 0.025, gz1 + 0.025):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_m, ly + oy_m, rz_m - 0.028, rz_m + 0.028, 0.82 if horiz else 0.042, 0.042 if horiz else 0.82, 5)
                for sr_m in (-0.382, 0.382):
                    mx_s = ox_m + (sr_m if horiz else 0.0)
                    my_s = oy_m + (0.0 if horiz else sr_m)
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + mx_s, ly + my_s, gz0 - 0.04, gz1 + 0.04, 0.056 if horiz else 0.042, 0.042 if horiz else 0.056, 5)
                # Recessed bronze decorative divider bands + proud gold embossed relief bars & central medallion!
                ox_r, oy_r = f_nx * 0.522, f_ny * 0.522
                for rz_b in (gz0 + 0.14, gz0 + 0.24, gz1 - 0.24, gz1 - 0.14):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_r, ly + oy_r, rz_b - 0.018, rz_b + 0.018, 0.62 if horiz else 0.018, 0.018 if horiz else 0.62, 5)
                # Central embossed gold relief frame + vertical crest bar + corner bosses
                for rz_c in (gz_mid - 0.26, gz_mid + 0.26):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_r, ly + oy_r, rz_c - 0.022, rz_c + 0.022, 0.46 if horiz else 0.024, 0.024 if horiz else 0.46, 5)
                for sr_c in (-0.21, 0.21):
                    cx_c = ox_r + (sr_c if horiz else 0.0)
                    cy_c = oy_r + (0.0 if horiz else sr_c)
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + cx_c, ly + cy_c, gz_mid - 0.28, gz_mid + 0.28, 0.042 if horiz else 0.024, 0.024 if horiz else 0.042, 5)
                ox_e, oy_e = f_nx * 0.528, f_ny * 0.528
                _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + ox_e, ly + oy_e, gz_mid - 0.16, gz_mid + 0.16, 0.28 if horiz else 0.022, 0.022 if horiz else 0.28, 6)
                for bz_b in (gz0 + 0.075, gz1 - 0.075):
                    for bs_b in (-0.27, 0.0, 0.27):
                        bx_b = ox_e + (bs_b if horiz else 0.0)
                        by_b = oy_e + (0.0 if horiz else bs_b)
                        _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + bx_b, ly + by_b, bz_b - 0.022, bz_b + 0.022, 0.044 if horiz else 0.018, 0.018 if horiz else 0.044, 6)
            # Lantern box cap + overhanging multi-tier cornice crown
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 6.465, 6.555, 1.12, 1.12, 1)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 6.555, 6.655, 1.24, 1.24, 3)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 6.655, 7.255, 0.84, 0.84, 4)
            for cx_o in (-0.43, 0.43):
                for cy_o in (-0.43, 0.43):
                    _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px + cx_o, ly + cy_o, 6.655, 7.255, 0.08, 0.08, 3)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 6.935, 6.985, 0.92, 0.92, 3)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 7.255, 7.365, 1.22, 1.22, 3)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 7.365, 7.475, 1.38, 1.38, 1)
            _zbox(bm_pil, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px, ly, 7.475, 7.565, 0.96, 0.96, 3)
    finish_bmesh_object(
        bm_pil, "Zhishan_Culture_Pillars",
        [mats["white_marble"], mats["granite_grey"], mats["paver_dark"], mats["dark_metal"], mats["lamp_warm"], mats["bronze_metal"], mats["gold_metal"]], col
    )

    # ── 5. 2 Symmetrical Elevated Twin-Column Stone-Clad LED Display Screens + Stair-Cheek Planters (1:1 to real side & front photos!) ──
    bm_led = bmesh.new()
    # Mats: 0=granite_grey, 1=stucco_cream(warm beige dry-hung stone cabinet), 2=dark_interior(LED matrix & side louver vent), 3=steel_brushed, 4=paver_dark
    for side in (-1.0, 1.0):
        sx_l = side * 16.8
        sy_l = 105.8
        # Low flush granite curb plinth (z=0.085..0.28m)
        _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l, sy_l, 0.085, 0.28, 6.20, 1.15, 0)
        # Twin sturdy square stone-clad support columns raising cabinet cleanly to z=2.35m (open daylight underneath!)
        for col_off in (-1.75, 1.75):
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l + col_off, sy_l, 0.28, 2.35, 0.50, 0.50, 0)
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l + col_off, sy_l, 0.28, 0.42, 0.62, 0.62, 4)
        # Thick warm-beige stone-clad LED cabinet (6.40m wide x 3.55m tall x 0.78m thick, z=2.35..5.90m!)
        _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l, sy_l, 2.35, 5.90, 6.40, 0.78, 1)
        # Subtle dry-hung horizontal panel joint grooves around cabinet sides/back + recessed dark top ventilation louver on BOTH side cheeks!
        for jz_l in (3.24, 4.12, 5.01):
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l, sy_l, jz_l - 0.014, jz_l + 0.014, 6.42, 0.80, 4)
        for end_s in (-1.0, 1.0):
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l + end_s * 3.205, sy_l, 5.18, 5.66, 0.04, 0.46, 2)
        # Recessed matte-black LED screen faces (crisp 0.36m stone border around all 4 sides)
        for fy_s in (-0.395, 0.395):
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l, sy_l + fy_s, 2.70, 5.55, 5.66, 0.04, 2)
            _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, sx_l, sy_l + fy_s * 0.96, 2.66, 5.59, 5.74, 0.05, 4)
        # Squared granite cheek planter box immediately beside the lower 6 steps (1:1 to user front/side photos!)
        px_b, py_b = side * 11.4, 105.6
        _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px_b, py_b, 0.085, 1.02, 2.20, 2.50, 0)
        _zbox(bm_led, PLAZA_OX, PLAZA_OY, PLAZA_ANG, px_b, py_b, 1.02, 1.08, 2.30, 2.60, 1)
    finish_bmesh_object(bm_led, "Zhishan_LED_Screens", [mats["granite_grey"], mats["stucco_cream"], mats["dark_interior"], mats["steel_brushed"], mats["paver_dark"]], col)

    # ── 6. 24 White Spherical Stone Bollards (挡车球, r=0.28m) along South Forecourt Edge ──
    bm_bol = bmesh.new()
    for i in range(24):
        gx = (-11.5 + i) * 3.2
        wx, wy = _l2w(GATE_OX, GATE_OY, GATE_ANG, gx, -17.6)
        _cyl(bm_bol, wx, wy, 0.115, 0.19, 0.18, 0.06, 16, 1)
        ret = bmesh.ops.create_uvsphere(bm_bol, u_segments=16, v_segments=10, radius=0.28, matrix=Matrix.Translation((wx, wy, 0.335)))
        vs = set(ret["verts"])
        seen = set()
        for v in vs:
            for f in v.link_faces:
                if f not in seen:
                    seen.add(f)
                    if all(fv in vs for fv in f.verts):
                        f.material_index = 0
                        f.smooth = True
    finish_bmesh_object(bm_bol, "SouthGate_Bollards", [mats["white_marble"], mats["granite_grey"]], col)

    # ── 7. West-Side Paved Visitor Parking Lot (x ∈ [-52..-18], y ∈ [-192..-164]) ──
    bm_pk = bmesh.new()
    # Mats: 0=asphalt_worn, 1=road_white, 2=granite_grey
    add_box(bm_pk, -35.0, -178.0, 0.055, 34.0, 28.0, 0.05, 0, 0.0)
    # Perimeter curbs on West, North, South edges (East joins forecourt cleanly)
    add_box(bm_pk, -52.12, -178.0, 0.125, 0.28, 28.28, 0.14, 2, 0.0)
    add_box(bm_pk, -38.0, -163.88, 0.125, 28.5, 0.28, 0.14, 2, 0.0)
    add_box(bm_pk, -36.1, -192.12, 0.125, 32.2, 0.28, 0.14, 2, 0.0)
    # Two rows of 10 crisp perpendicular parking stalls (x in [-50.5..-24.5], clear of forecourt!)
    for y_back, y_front, y_stop in ((-165.8, -171.2, -166.9), (-190.2, -184.8, -189.1)):
        yc = (y_back + y_front) * 0.5
        slen = abs(y_front - y_back)
        add_box(bm_pk, -37.5, y_back, 0.084, 26.0, 0.14, 0.008, 1, 0.0)
        for s_i in range(11):
            sx_l = -50.5 + s_i * 2.6
            add_box(bm_pk, sx_l, yc, 0.084, 0.12, slen, 0.008, 1, 0.0)
            if s_i < 10:
                add_box(bm_pk, sx_l + 1.3, y_stop, 0.12, 1.65, 0.16, 0.08, 2, 0.0)
    # Dashed central aisle divider
    for dx_i in range(5):
        add_box(bm_pk, -48.0 + dx_i * 5.2, -178.0, 0.084, 2.6, 0.12, 0.008, 1, 0.0)
    finish_bmesh_object(bm_pk, "SouthGate_Visitor_Parking", [mats["asphalt_worn"], mats["road_white"], mats["granite_grey"]], col)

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


def _add_local_prism_y(bm, cx, cy, rot_z, pts_xz, y0, y1, mat_idx):
    """Builds a watertight extruded prism in local (lx, ly, z) frame spanning [y0, y1]."""
    vs0 = [bm.verts.new((*_l2w(cx, cy, rot_z, lx, y0), z)) for lx, z in pts_xz]
    vs1 = [bm.verts.new((*_l2w(cx, cy, rot_z, lx, y1), z)) for lx, z in pts_xz]
    n = len(pts_xz)
    bm.faces.new(vs0).material_index = mat_idx
    bm.faces.new(list(reversed(vs1))).material_index = mat_idx
    for k in range(n):
        kn = (k + 1) % n
        bm.faces.new((vs0[k], vs1[k], vs1[kn], vs0[kn])).material_index = mat_idx


def _add_local_beam(bm, cx, cy, rot_z, lx0, z0, lx1, z1, ly, thick_y, thick_h, mat_idx):
    """Builds a sloped rectangular bar connecting (lx0, z0) -> (lx1, z1) at local offset ly."""
    dx, dz = lx1 - lx0, z1 - z0
    ln = math.hypot(dx, dz)
    if ln < 1e-4:
        return
    pitch = -math.atan2(dz, dx)
    wx, wy = _l2w(cx, cy, rot_z, (lx0 + lx1) * 0.5, ly)
    m = Matrix.Translation((wx, wy, (z0 + z1) * 0.5)) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y") @ Matrix.Diagonal((ln, thick_y, thick_h, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(ret["verts"])
    seen = set()
    for v in vs:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                if all(fv in vs for fv in f.verts):
                    f.material_index = mat_idx


def _build_south_gate(gate_b, mats, col, *, daytime):
    cx, cy = 26.4, -156.73
    ang = _norm_ang(poly_longest_angle(poly_osm_to_bl(gate_b["points"])))
    bm = bmesh.new()
    # 0=granite_grey (cool dry-hung ashlar stone!), 1=terracotta_red, 2=dark_roof,
    # 3=dark_metal, 4=arch_glass, 5=wood_slat, 6=dark_interior, 7=steel_brushed, 8=paver_dark, 9=white_marble
    mat_list = [mats["granite_grey"], mats["terracotta_red"], mats["dark_roof"], mats["dark_metal"],
                mats["arch_glass"], mats["wood_slat"], mats["dark_interior"], mats["steel_brushed"],
                mats["paver_dark"], mats["white_marble"]]
    if daytime:
        # BV17841137KZ, step_16_shot_1: pale reveals, red screen outside the opening.
        mat_list[0] = mat_list[1] = mats["stucco_cream"]
        mat_list.append(_get_or_make_simple_mat("gate_fired_clay", (0.34, 0.069, 0.040), rough=0.77))
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.08, 60.4, 11.2, 0.16, 8)
    courses = () if daytime else (1.1, 2.2, 3.3, 4.4, 5.5, 6.6, 7.7)
    pier_d = 9.24 if daytime else 3.2
    # 4 monumental dry-hung ashlar stone columns (full 9.24m depth in daytime per step_16_shot_1.png — zero hollow 3m gap!)
    for col_x in (-21.7, -11.3, 11.3, 21.7):
        _lbox(bm, cx, cy, ang, col_x, 0.0, 4.10, 2.6, pier_d, 8.20, 0)
        _zbox(bm, cx, cy, ang, col_x, 0.0, 0.16, 0.50, 2.86, pier_d + 0.24, 9)
        # Stepped inner pilaster ribs inside the main vehicle span (step_16_shot_1.png!)
        if daytime and abs(col_x) < 15.0:
            in_s = -1.0 if col_x > 0 else 1.0
            for rib_y in (-3.25, 0.0, 3.25):
                _zbox(bm, cx, cy, ang, col_x + in_s * 1.44, rib_y, 0.16, 8.18, 0.30, 0.85, 0)
        for rz in courses:
            _lbox(bm, cx, cy, ang, col_x, 0.0, rz, 2.66, 3.26, 0.05, 2)
    for side in (-1, 1):
        wx_c, bx = side * 26.2, side * 16.5
        # Outer solid wing walls (full 9.24m monumental depth in daytime with 3 crisp exterior vertical shadow flutes!)
        _lbox(bm, cx, cy, ang, wx_c, 0.0, 4.10, 6.4, pier_d, 8.20, 0)
        for rz in courses:
            _lbox(bm, cx, cy, ang, wx_c, 0.0, rz, 6.44, 3.26, 0.05, 2)
        if daytime:
            for face in (-1, 1):
                for dx in (-0.95, 0, 0.95):
                    _zbox(bm, cx, cy, ang, wx_c + side*0.75 + dx, face*(pier_d * 0.5 + 0.02), 0.16, 8.2, 0.26, 0.08, 6)
            # Recessed dark-framed guard-room windows & entry door PROUD on inner visible side-portal jamb faces (`step_16_shot_1.png`!)
            gw_x = side * 19.90
            for wy_g in (-2.55, 0.0, 2.55):
                _zbox(bm, cx, cy, ang, gw_x, wy_g, 0.95, 3.45, 0.14, 1.55, 6)
                _zbox(bm, cx, cy, ang, gw_x - side * 0.05, wy_g, 0.95, 3.45, 0.05, 1.48, 4)
                _zbox(bm, cx, cy, ang, gw_x - side * 0.08, wy_g, 2.75, 2.83, 0.08, 1.52, 3)
                for dy_m in (-0.75, 0.0, 0.75):
                    _zbox(bm, cx, cy, ang, gw_x - side * 0.08, wy_g + dy_m, 0.95, 3.45, 0.08, 0.07, 3)
            # Inner guard-room doorway on central pier side wall (visible inside side pedestrian arch!)
            gd_x = side * 13.10
            _zbox(bm, cx, cy, ang, gd_x, 0.0, 0.16, 2.45, 0.14, 1.18, 6)
            _zbox(bm, cx, cy, ang, gd_x + side * 0.06, 0.0, 0.16, 2.45, 0.06, 1.12, 3)
        else:
            for sx in (-1.75, 0.0, 1.75):
                for fy in (-1.61, 1.61):
                    _lbox(bm, cx, cy, ang, wx_c + sx, fy, 4.30, 0.68, 0.16, 6.25, 6)
                    _lbox(bm, cx, cy, ang, wx_c + sx, fy * 1.03, 4.30, 0.56, 0.06, 6.06, 4)
                    for sfx in (-0.34, 0.34):
                        _lbox(bm, cx, cy, ang, wx_c + sx + sfx, fy * 1.03, 4.30, 0.06, 0.10, 6.25, 3)
        # Twin stepped vertical fin end towers on outer wing corners (side * 29.5..31.4, matching step_25_shot_2.png!)
        fin_y = 3.85 if daytime else 1.22
        for fy in (-fin_y, fin_y):
            _lbox(bm, cx, cy, ang, side * 29.90, fy, 4.10, 1.05, 1.20 if daytime else 0.78, 8.20, 0)
            _lbox(bm, cx, cy, ang, side * 30.65, fy * 0.96, 5.95, 0.72, 1.56, 11.90, 0)
            _lbox(bm, cx, cy, ang, side * 30.65, fy * 0.96, 11.98, 0.84, 1.68, 0.16, 3)
        _lbox(bm, cx, cy, ang, side * 29.48, 0.0, 4.10, 0.24, (pier_d - 1.2) if daytime else 1.68, 8.10, 6)
        _lbox(bm, cx, cy, ang, side * 30.55, 0.0, 5.80, 0.28, (pier_d - 2.0) if daytime else 0.72, 11.40, 6)
        _lbox(bm, cx, cy, ang, side * 29.68, 0.0, 4.10, 0.10, 0.14, 8.10, 3)

        # Keep the clear width of both side openings.
        in_x, out_x = side * 12.60, side * 20.40
        jamb_in = in_x + side * 0.22
        jamb_out = out_x - side * 0.22
        # Full-depth vertical jamb linings and soffit
        _lbox(bm, cx, cy, ang, jamb_in, 0.0, 4.10, 0.44, pier_d + 0.10, 8.20, 1)
        _lbox(bm, cx, cy, ang, jamb_out, 0.0, 4.10, 0.44, pier_d + 0.10, 8.20, 1)
        _lbox(bm, cx, cy, ang, bx, 0.0, 7.98, 7.80, pier_d + 0.10, 0.44, 1)
        # Proud front & rear perimeter molding frames
        for fy in (-1.66, 1.66):
            _lbox(bm, cx, cy, ang, jamb_in, fy, 4.10, 0.56, 0.14, 8.20, 1)
            _lbox(bm, cx, cy, ang, jamb_out, fy, 4.10, 0.56, 0.14, 8.20, 1)
            _lbox(bm, cx, cy, ang, bx, fy, 7.96, 8.20, 0.14, 0.52, 1)
        if daytime:
            # 1:1 to `step_16_shot_1.png` & `step_25_shot_4.png`: flush terracotta-red perforated outer inverted-U frame
            # wrapping cleanly around a crisp pale-white stepped inner stone frame + full-depth 1.65m perforated terracotta spandrel!
            for face in (-1, 1):
                # Outer terracotta inverted-U surround framing the stepped white inner stone frame (flush against 9.24m piers!)
                for rx_p in (side * 21.22, side * 11.98):
                    _zbox(bm, cx, cy, ang, rx_p, face * 4.78, 0.16, 8.48, 0.68, 0.34, 10)
                _zbox(bm, cx, cy, ang, side * 16.60, face * 4.78, 8.10, 8.78, 9.92, 0.34, 10)
                # Crisp pale-white stepped inner architrave frame seated inside the terracotta U-frame
                for wx_p in (side * 20.66, side * 12.54):
                    _zbox(bm, cx, cy, ang, wx_p, face * 4.82, 0.16, 8.10, 0.44, 0.30, 9)
                _zbox(bm, cx, cy, ang, side * 16.60, face * 4.82, 7.72, 8.12, 8.56, 0.30, 9)
                # Advance the outer stone wing fascia cleanly above z=8.78 leaving central tablet recessed
                _lbox(bm, cx, cy, ang, side * 20.45, face * 4.92, 9.75, 18.90, 0.42, 2.00, 0)
            # Authentic 1.65m-tall full-depth perforated terracotta-brick spandrel header flush behind white inner frame (`step_16_shot_1.png`!)
            _zbox(bm, cx, cy, ang, bx, 0.0, 6.12, 7.76, 6.96, 8.95, 10)
            for row in range(4):
                for k in range(18):
                    lx = bx + (k - 8.75 + 0.5 * (row % 2)) * 0.38
                    _lbox(bm, cx, cy, ang, lx, 0.0, 6.32 + row * 0.36, 0.10, 9.02, 0.10, 6)
        else:
            # 45° chamfered upper corner gussets on both left and right sides of each flanking portal!
            xl_p, xr_p = min(jamb_in, jamb_out) + 0.20, max(jamb_in, jamb_out) - 0.20
            _add_local_prism_y(bm, cx, cy, ang, [(xl_p, 7.78), (xl_p + 1.05, 7.78), (xl_p, 6.73)], -1.72, 1.72, 1)
            _add_local_prism_y(bm, cx, cy, ang, [(xr_p, 7.78), (xr_p, 6.73), (xr_p - 1.05, 7.78)], -1.72, 1.72, 1)

            # Terracotta perforated lattice transom panels (z=5.4..7.8m) inside chamfered portal
            _lbox(bm, cx, cy, ang, bx, 0.0, 6.62, 7.20, 0.12, 2.38, 6)
            _lbox(bm, cx, cy, ang, bx, 0.0, 5.38, 7.28, 0.34, 0.22, 1)
            for gz in (5.92, 6.46, 7.00, 7.50):
                for fy in (-0.14, 0.14):
                    _lbox(bm, cx, cy, ang, bx, fy, gz, 7.12, 0.10, 0.10, 1)
            for k in range(10):
                for fy in (-0.14, 0.14):
                    _lbox(bm, cx, cy, ang, bx - 3.24 + k * 0.72, fy, 6.62, 0.10, 0.10, 2.38, 1)
        for tx in (-1.8, 0.0, 1.8):
            _lbox(bm, cx, cy, ang, bx + tx, 0.0, 0.62, 0.22, 1.15, 0.96, 7)

    # Cool dry-hung granite horizontal lintel + raised parapet framing recessed weathered roof deck
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 9.45, 59.8, 9.50, 2.50, 0)
    if daytime:
        # Keep the coping clear of both inscriptions (clean flat waterproof roof deck, zero sawtooth wedges per step_57_shot_5.png!)
        _lbox(bm, cx, cy, ang, 0, 0, 10.84, 22, 9.50, 0.28, 0)
        for side in (-1, 1):
            _lbox(bm, cx, cy, ang, side * 20.6, 0, 10.84, 19.2, 10.54, 0.28, 9)
    else:
        _lbox(bm, cx, cy, ang, 0.0, 0.0, 10.84, 60.4, 10.10, 0.28, 2)
    # Recessed weathered waterproof roof deck (z=10.98..11.08) + subtle rooftop access/vent curbs
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 11.03, 58.6, 8.30, 0.10, 0 if daytime else 2)
    for vx_r in (() if daytime else (-21.0, 21.0)):
        _lbox(bm, cx, cy, ang, vx_r, 0.0, 11.28, 2.4, 1.6, 0.40, 0)
        _lbox(bm, cx, cy, ang, vx_r, 0.0, 11.51, 2.56, 1.76, 0.08, 3)
    # Raised concrete perimeter parapet wall + taller stepped-up rear parapet wall (`step_16_shot_1.png`!)
    for fy_p in (-4.42, 4.42):
        p_top = 12.56 if (daytime and fy_p > 0) else 11.82
        _zbox(bm, cx, cy, ang, 0.0, fy_p, 10.98, p_top, 59.8, 0.62, 0)
        _zbox(bm, cx, cy, ang, 0.0, fy_p, p_top, p_top + 0.12, 60.12, 0.78, 3)
    for fx_p in (-29.59, 29.59):
        _lbox(bm, cx, cy, ang, fx_p, 0.0, 11.40, 0.62, 8.22, 0.84, 0)
        _lbox(bm, cx, cy, ang, fx_p, 0.0, 11.88, 0.78, 8.40, 0.12, 3)
    # Flanking white perimeter fence columns & dark-metal picket fence extending east & west (±30.2 .. ±48.2m)
    for side in (-1, 1):
        for b_i in range(6):
            p_in = side * (30.2 + b_i * 3.0)
            p_mid = side * (30.2 + (b_i + 0.5) * 3.0)
            p_out = side * (30.2 + (b_i + 1) * 3.0)
            # Low continuous masonry dwarf wall + granite cap
            _lbox(bm, cx, cy, ang, p_mid, 0.0, 0.34, 2.96, 0.42, 0.68, 9)
            _lbox(bm, cx, cy, ang, p_mid, 0.0, 0.71, 3.00, 0.50, 0.08, 0)
            # Dark-metal horizontal fence rails + vertical pickets
            for rz_f in (0.90, 2.18):
                _lbox(bm, cx, cy, ang, p_mid, 0.0, rz_f, 2.46, 0.06, 0.06, 3)
            for pk_i in range(9):
                lx_pk = p_mid - 1.04 + pk_i * 0.26
                _lbox(bm, cx, cy, ang, lx_pk, 0.0, 1.54, 0.036, 0.036, 1.32, 3)
            # Tall white perimeter fence column with stepped granite base & overhanging dark-metal cap
            _lbox(bm, cx, cy, ang, p_out, 0.0, 0.18, 0.78, 0.78, 0.36, 0)
            _lbox(bm, cx, cy, ang, p_out, 0.0, 1.44, 0.60, 0.60, 2.20, 9)
            _lbox(bm, cx, cy, ang, p_out, 0.0, 2.60, 0.74, 0.74, 0.12, 0)
            _lbox(bm, cx, cy, ang, p_out, 0.0, 2.70, 0.80, 0.80, 0.08, 3)
    # Subtle recessed granite stone fascia framing SouthGate_Plaque_S/N (14.2m x 2.1m aperture, NO bright billboard box!)
    for fy_s in (-1.0, 1.0):
        if daytime:
            # Lower cornice and raised stone surround on the street side.
            _lbox(bm, cx, cy, ang, 0, fy_s*4.78, 9.92, 22.0, 0.16, 3.44, 0)
            _lbox(bm, cx, cy, ang, 0, fy_s*4.85, 11.74, 22.38, 0.84, 0.20, 9)
            _lbox(bm, cx, cy, ang, 0, fy_s*4.85, 8.27, 22.20, 0.72, 0.14, 9)
            if fy_s < 0:
                for z in (8.79, 11.08):
                    _lbox(bm, cx, cy, ang, 0, -4.92, z, 14.60, 0.22, 0.18, 0)
                for x in (-7.20, 7.20):
                    _lbox(bm, cx, cy, ang, x, -4.92, 9.93, 0.20, 0.22, 2.12, 0)
            continue
        fy_b = fy_s * 4.74
        _lbox(bm, cx, cy, ang, 0.0, fy_b, 9.50, 14.32, 0.08, 2.18, 2)
        for fz_t in (8.36, 10.64):
            _lbox(bm, cx, cy, ang, 0.0, fy_b + fy_s * 0.05, fz_t, 14.84, 0.16, 0.18, 0)
        for fx_t in (-7.26, 7.26):
            _lbox(bm, cx, cy, ang, fx_t, fy_b + fy_s * 0.05, 9.50, 0.32, 0.16, 2.46, 0)
    for k in range(25):
        _lbox(bm, cx, cy, ang, 0.0, -4.2 + k * 0.35, 8.15, 20.0, 0.18, 0.08, 5)

    # Ground track & dark-metal retractable sliding electric gate (scissor rails across central bay!)
    _lbox(bm, cx, cy, ang, 0.0, 0.0, 0.18, 20.0, 0.14, 0.04, 3)
    # Park the retractable sections against the jambs on a regular school day.
    for sx in (-8.9, 8.9):
        _lbox(bm, cx, cy, ang, sx, 0.0, 0.94, 1.4, 0.42, 1.52, 3)
        _lbox(bm, cx, cy, ang, sx, -0.22, 1.38, 0.92, 0.04, 0.24, 6)
    # Symmetrically parked retractable sliding gates against BOTH jambs (keeps 10.8m central passage 100% open & walkable!)
    gate_wings = ((-8.2, -5.0), (5.0, 8.2)) if daytime else ((-8.2, 8.2),)
    for g_x0, g_x1 in gate_wings:
        span_w = g_x1 - g_x0
        mid = 0.5 * (g_x0 + g_x1)
        for gz in (0.28, 1.48):
            _lbox(bm, cx, cy, ang, mid, 0.0, gz, span_w + 0.16, 0.16, 0.07, 3)
        n_seg = 10 if daytime else 16
        seg_w = span_w / n_seg
        for k in range(n_seg + 1):
            lx_p = g_x0 + k * seg_w
            _lbox(bm, cx, cy, ang, lx_p, 0.0, 0.88, 0.06, 0.14, 1.24, 3)
            if k < n_seg:
                nx_p = lx_p + seg_w
                _add_local_beam(bm, cx, cy, ang, lx_p, 0.32, nx_p, 1.44, 0.0, 0.05, 0.045, 3)
                _add_local_beam(bm, cx, cy, ang, lx_p, 1.44, nx_p, 0.32, 0.0, 0.05, 0.045, 3)
    if daytime:
        # Warm terracotta-crimson stone tablet matching real South Gate (FUJIFILM GFX50R ref)
        mat_list.append(_get_or_make_simple_mat("gate_tablet", (0.235, 0.048, 0.030), rough=0.66))
        _lbox(bm, cx, cy, ang, 0, -4.89, 9.93, 14.22, .06, 2.12, len(mat_list)-1)
    finish_bmesh_object(bm, "SouthGate_Main", mat_list, col)

    if daytime:
        # Authentic Xiangyang No.4 Mi Fu running-script calligraphy ("湖北襄陽四中") in raised 3D champagne gold.
        px, py = _l2w(cx, cy, ang, 0, -4.957)
        gilt = _get_or_make_simple_mat("gate_gilt", (.91, .69, .29), rough=.29, metal=.54)
        if CALLIGRAPHY_JSON.is_file():
            create_calligraphy_curve("SouthGate_Plaque_S", CALLIGRAPHY_JSON, px, py, 9.93, ang, gilt, col,
                                     extrude=.048, bevel=.007)
        else:
            kai = Path("/usr/share/fonts/truetype/arphic/ukai.ttc")
            title = create_3d_text("SouthGate_Plaque_S", "湖北襄阳四中", px, py, 9.93, 2.6, ang, gilt, col,
                                   extrude=.048, font_path=str(kai) if kai.is_file() else FONT_SERIF)
            title.data.space_character = 1.22
            bpy.context.view_layer.update()
            title.scale.x = 11.42 / title.dimensions.x
            title.scale.y = 1.53 / title.dimensions.y
        # Campus-facing inscription, step_25_shot_4.
        px, py = _l2w(cx, cy, ang, 0, 4.90)
        motto = create_3d_text("SouthGate_Motto_N", "成就最好的自己　　服务祖国和人民",
                               px, py, 9.92, 2.86, ang + math.pi, mats["crimson_metal"], col, extrude=0.04)
        motto.data.space_character = 1.16
        return
    for sign_y, r_off, suf in ((-4.80, 0.0, "S"), (4.80, math.pi, "N")):
        px, py = _l2w(cx, cy, ang, 0.0, sign_y)
        create_image_quad(f"SouthGate_Plaque_{suf}", px, py, 9.50, 14.20, 2.10, ang + r_off, mats["sign_south_gate_plaque"], col)
    bx, by = _l2w(cx, cy, ang, 0.0, -1.85)
    create_image_quad("SouthGate_Banner_Welcome", bx, by, 6.20, 18.6, 1.95, ang, mats["sign_banner_welcome"], col, double_sided=True)


def _build_open_book(ang, mats, col):
    """Photo-exact 翻开校训石书 (step_16_shot_2.png): square white marble curb (9.4m x 9.4m, 0.38m high),
    gentle sloped turf berm, sculpted curved open marble book (tilted 18° south), and TWO LOW concentric
    trimmed square hedge rings (inner purple 红叶石楠 0.48m, outer olive 冬青 0.42m) with 3.6m south gap."""
    cx, cy = 29.52, -179.70
    bm = bmesh.new()
    # Mats: 0=white_marble, 1=granite_grey, 2=hedge_purple, 3=hedge_olive, 4=paver_plaza, 5=dark_metal, 6=lamp_warm

    # 1:1 to `step_16_shot_2.png`: 3.2m-wide central south entrance granite landing & step notch cutting cleanly through
    # BOTH outer olive hedge and middle purple photinia hedge to frame the carved open stone book!
    _zbox(bm, cx, cy, ang, 0.0, 7.12, 0.085, 0.26, 14.44, 0.24, 1)
    for sgn_s in (-1.0, 1.0):
        _zbox(bm, cx, cy, ang, sgn_s * 4.44, -7.12, 0.085, 0.26, 5.56, 0.24, 1)
        _zbox(bm, cx, cy, ang, sgn_s * 1.66, -5.88, 0.085, 0.30, 0.20, 2.52, 1)  # crisp flanking notch curbs
    _zbox(bm, cx, cy, ang, 0.0, -5.86, 0.085, 0.21, 3.12, 2.56, 4)  # south entrance stone step landing
    for sx_o in (-7.12, 7.12):
        _zbox(bm, cx, cy, ang, sx_o, 0.0, 0.085, 0.26, 0.24, 14.00, 1)

    # Continuous square white marble inner curb (9.4m x 9.4m outer, 0.38m high: z=0.085..0.465, wall=0.36m)
    cw, ch_t = 0.36, 0.465
    for sy_s in (-4.52, 4.52):
        _zbox(bm, cx, cy, ang, 0.0, sy_s, 0.085, ch_t, 9.40, cw, 0)
        _zbox(bm, cx, cy, ang, 0.0, sy_s, ch_t, ch_t + 0.035, 9.48, cw + 0.04, 0)
    for sx_s in (-4.52, 4.52):
        _zbox(bm, cx, cy, ang, sx_s, 0.0, 0.085, ch_t, cw, 8.68, 0)
        _zbox(bm, cx, cy, ang, sx_s, 0.0, ch_t, ch_t + 0.035, cw + 0.04, 8.68, 0)

    # Low tucked inner soil/foliage cushion cores strictly INSIDE granite curbs so lush organic Hedge_Tuft_* shrubs dominate (ZERO boxy hedges!)
    _add_rect_hedge(bm, cx, cy, ang, 0.0, 5.275, 11.45, 0.92, 0.085, 0.28, 2, seed=11)
    for sgn_s in (-1.0, 1.0):
        _add_rect_hedge(bm, cx, cy, ang, sgn_s * 3.82, -5.275, 3.85, 0.92, 0.085, 0.28, 2, seed=14 if sgn_s < 0 else 15)
    _add_rect_hedge(bm, cx, cy, ang, -5.275, 0.0, 0.92, 9.85, 0.085, 0.28, 2, seed=12)
    _add_rect_hedge(bm, cx, cy, ang, 5.275, 0.0, 0.92, 9.85, 0.085, 0.28, 2, seed=13)

    # Granite divider curb between purple & olive hedge rings (split cleanly at south entrance notch)
    _zbox(bm, cx, cy, ang, 0.0, 5.92, 0.085, 0.34, 11.98, 0.14, 1)
    for sgn_s in (-1.0, 1.0):
        _zbox(bm, cx, cy, ang, sgn_s * 3.84, -5.92, 0.085, 0.34, 4.30, 0.14, 1)
    for side in (-1.0, 1.0):
        _zbox(bm, cx, cy, ang, side * 5.92, 0.0, 0.085, 0.34, 0.14, 11.70, 1)

    # Low tucked outer olive-green cushion core (organic Hedge_Tuft_Green mounds create rich natural silhouette!)
    _add_rect_hedge(bm, cx, cy, ang, 0.0, 6.515, 13.82, 0.86, 0.085, 0.24, 3, seed=21)
    for sgn_s in (-1.0, 1.0):
        _add_rect_hedge(bm, cx, cy, ang, sgn_s * 4.41, -6.515, 5.05, 0.86, 0.085, 0.24, 3, seed=24 if sgn_s < 0 else 25)
    _add_rect_hedge(bm, cx, cy, ang, -6.515, 0.0, 0.86, 12.35, 0.085, 0.24, 3, seed=22)
    _add_rect_hedge(bm, cx, cy, ang, 6.515, 0.0, 0.86, 12.35, 0.085, 0.24, 3, seed=23)

    # 8 subtle low dark-metal garden bollard spot lamps around outer hedge perimeter (step_16_shot_2.png)
    for lx_p, ly_p in ((-7.14, -3.4), (-7.14, 3.4), (7.14, -3.4), (7.14, 3.4), (-3.6, 7.14), (3.6, 7.14), (-3.6, -7.14), (3.6, -7.14)):
        _zbox(bm, cx, cy, ang, lx_p, ly_p, 0.085, 0.24, 0.14, 0.14, 5)
        _zbox(bm, cx, cy, ang, lx_p, ly_p, 0.24, 0.27, 0.10, 0.10, 6)

    finish_bmesh_object(
        bm, "SouthGate_OpenBook_Base",
        [mats["white_marble"], mats["granite_grey"], mats["hedge_purple"], mats["hedge_olive"],
         mats["paver_plaza"], mats["dark_metal"], mats["lamp_warm"]], col
    )

    # Gently sloped lawn/turf berm tucked cleanly inside the 9.4m x 9.4m white marble curb & beneath book
    bm_turf = bmesh.new()
    gx_n, gy_n = 16, 16
    t_half = 4.35
    turf_g = []
    for j in range(gy_n + 1):
        vy = (j / gy_n) * 2.0 - 1.0  # -1 south .. +1 north
        ly = vy * t_half
        row = []
        for i in range(gx_n + 1):
            vx = (i / gx_n) * 2.0 - 1.0
            lx = vx * t_half
            ex = max(0.0, 1.0 - max(0.0, (abs(vx) - 0.68) / 0.32) ** 2)
            ey_s = max(0.0, min(1.0, (vy + 1.0) / 0.30))
            ey_n = max(0.0, min(1.0, (1.0 - vy) / 0.38))
            # Gentle slope rising smoothly from south (0.35m) to ~1.06m under north edge of book (never pokes through pages!)
            ramp = 0.04 + 0.72 * max(0.0, min(1.0, (ly + 3.4) / 5.8))
            tz = 0.35 + ramp * ex * ey_s * ey_n
            wx, wy = _l2w(cx, cy, ang, lx, ly)
            row.append(bm_turf.verts.new((wx, wy, tz)))
        turf_g.append(row)
    for j in range(gy_n):
        for i in range(gx_n):
            f = bm_turf.faces.new((turf_g[j][i], turf_g[j][i + 1], turf_g[j + 1][i + 1], turf_g[j + 1][i]))
            f.material_index = 0
            f.smooth = True
    finish_bmesh_object(bm_turf, "SouthGate_OpenBook_Turf", [mats["lawn_grass"]], col)

    # Sculpted curved white marble open book (5.8m x 4.0m, tilted 18° south) + solid marble cradle plinth
    bm_bk = bmesh.new()
    uv_layer = bm_bk.loops.layers.uv.new("UVMap")
    nx, ny = 28, 12
    tilt = Matrix.Translation((cx, cy, 1.32)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(18.0), 4, "X")
    top_g, bot_g, skirt_g = [], [], []
    for j in range(ny + 1):
        ly = (j / ny - 0.5) * 4.0
        row_t, row_b, row_s = [], [], []
        for i in range(nx + 1):
            u = i / nx
            s = abs(u - 0.5) * 2.0
            cz = -0.10 + 0.36 * math.sin(s * math.pi * 0.78) + 0.06 * s
            pt_t = tilt @ Vector(((u - 0.5) * 5.8, ly, cz))
            pt_b = tilt @ Vector(((u - 0.5) * 5.8, ly, cz - 0.34 * (0.72 + 0.28 * (1.0 - s))))
            row_t.append(bm_bk.verts.new(pt_t))
            row_b.append(bm_bk.verts.new(pt_b))
            # Vertical pedestal skirt tucked deep into the sloped turf berm (zero air gap from any angle!)
            row_s.append(bm_bk.verts.new(Vector((pt_b.x * 0.996 + cx * 0.004, pt_b.y * 0.996 + cy * 0.004, 0.22))))
        top_g.append(row_t)
        bot_g.append(row_b)
        skirt_g.append(row_s)
    for j in range(ny):
        for i in range(nx):
            f_t = bm_bk.faces.new((top_g[j][i], top_g[j][i + 1], top_g[j + 1][i + 1], top_g[j + 1][i]))
            f_t.material_index = 1
            f_t.smooth = True
            for loop, uv in zip(f_t.loops, [(i / nx, j / ny), ((i + 1) / nx, j / ny), ((i + 1) / nx, (j + 1) / ny), (i / nx, (j + 1) / ny)]):
                loop[uv_layer].uv = uv
            bm_bk.faces.new((bot_g[j][i], bot_g[j + 1][i], bot_g[j + 1][i + 1], bot_g[j][i + 1])).material_index = 0
    for i in range(nx):
        for j, rev in ((0, False), (ny, True)):
            vs = (bot_g[j][i], bot_g[j][i + 1], top_g[j][i + 1], top_g[j][i])
            bm_bk.faces.new(list(reversed(vs)) if rev else vs).material_index = 0
            vs_s = (skirt_g[j][i], skirt_g[j][i + 1], bot_g[j][i + 1], bot_g[j][i])
            bm_bk.faces.new(list(reversed(vs_s)) if rev else vs_s).material_index = 0
    for j in range(ny):
        for i, rev in ((0, True), (nx, False)):
            vs = (bot_g[j][i], bot_g[j + 1][i], top_g[j + 1][i], top_g[j][i])
            bm_bk.faces.new(list(reversed(vs)) if rev else vs).material_index = 0
            vs_s = (skirt_g[j][i], skirt_g[j + 1][i], bot_g[j + 1][i], bot_g[j][i])
            bm_bk.faces.new(list(reversed(vs_s)) if rev else vs_s).material_index = 0
    finish_bmesh_object(bm_bk, "SouthGate_OpenBook_Sculpture", [mats["white_marble"], mats["sign_open_book_pages"]], col)


def _build_flat_crest(cx, cy, ang, mats, col):
    # Huge Circular White Marble Carved Emblem Disc (r=3.8m, 0.38m thick, tilted 14° south, UV 0..1)
    bm_d = bmesh.new()
    uv_layer = bm_d.loops.layers.uv.new("UVMap")
    segs = 64
    R_disc, R_inner, half_t = 3.80, 3.70, 0.19
    uv_rad = R_inner / 0.965
    tilt = Matrix.Translation((cx, cy, 1.72)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(14.0), 4, "X")

    bot_r, top_r, lip_r, skirt_r = [], [], [], []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        pt_b = tilt @ Vector((ca * R_disc, sa * R_disc, -half_t))
        pt_t = tilt @ Vector((ca * R_disc, sa * R_disc, half_t - 0.04))
        pt_l = tilt @ Vector((ca * R_inner, sa * R_inner, half_t))
        bot_r.append(bm_d.verts.new(pt_b))
        top_r.append(bm_d.verts.new(pt_t))
        lip_r.append(bm_d.verts.new(pt_l))
        # White marble cylindrical drum plinth descending cleanly to ground z=0.08
        skirt_r.append(bm_d.verts.new(Vector((pt_b.x * 0.985 + cx * 0.015, pt_b.y * 0.985 + cy * 0.015, 0.08))))

    vc_top = bm_d.verts.new(tilt @ Vector((0.0, 0.0, half_t)))
    vc_bot = bm_d.verts.new(tilt @ Vector((0.0, 0.0, -half_t)))
    for k in range(segs):
        kn = (k + 1) % segs
        a1, a2 = 2.0 * math.pi * k / segs, 2.0 * math.pi * kn / segs
        # Side drum, disc rim & subtle 45° beveled white marble collar
        bm_d.faces.new((skirt_r[k], skirt_r[kn], bot_r[kn], bot_r[k])).material_index = 0
        bm_d.faces.new((bot_r[k], bot_r[kn], top_r[kn], top_r[k])).material_index = 0
        bm_d.faces.new((top_r[k], top_r[kn], lip_r[kn], lip_r[k])).material_index = 0
        bm_d.faces.new((vc_bot, bot_r[kn], bot_r[k])).material_index = 0
        # Top circular emblem face UV-mapped 0..1 with sign_crest_disc_1954
        f_top = bm_d.faces.new((vc_top, lip_r[k], lip_r[kn]))
        f_top.material_index = 1
        uvs = [
            (0.5, 0.5),
            (0.5 + math.cos(a1) * R_inner / (2.0 * uv_rad), 0.5 + math.sin(a1) * R_inner / (2.0 * uv_rad)),
            (0.5 + math.cos(a2) * R_inner / (2.0 * uv_rad), 0.5 + math.sin(a2) * R_inner / (2.0 * uv_rad)),
        ]
        for loop, uv in zip(f_top.loops, uvs):
            loop[uv_layer].uv = uv
    finish_bmesh_object(bm_d, "School_Crest_Disc", [mats["white_marble"], mats["sign_crest_disc_1954"]], col, recalc_normals=False)


def _build_carved_crest(cx, cy, ang, mats, col):
    """Stone relief tilted towards the south gate. BV17841137KZ, 00:27–28."""
    bm = bmesh.new()
    radius = 4.96
    origin = _l2w(cx, cy, ang, 0, -1.16)
    tilt = Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(17), 4, "X")
    _cyl(bm, 0, 0, -.24, radius, radius-.06, .36, 128)
    _add_flat_ring(bm, 0, 0, 3.58, radius-.06, -.06, 0, 128, 0)
    _add_flat_ring(bm, 0, 0, 3.53, 3.58, -.06, -.005, 128, 1)
    # A curved stone base down to the planting bed, with no exposed underside.
    for v in bm.verts:
        if v.co.z < -.4:
            v.co.z = (-2.45 - tilt[2][1]*v.co.y)/tilt[2][2]

    # Bend the complete inscription, keeping each font's native kerning.
    def inscription(text, font, y, height, angle=None):
        curve = bpy.data.curves.new("Crest_Lettering", "FONT")
        curve.body = text
        curve.font = bpy.data.fonts.load(font, check_existing=True)
        curve.align_x = curve.align_y = 'CENTER'
        curve.resolution_u = 4
        curve.extrude = .045
        obj = bpy.data.objects.new(curve.name, curve)
        col.objects.link(obj)
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        part = mesh.to_mesh()
        xs = [v.co.x for v in part.vertices]
        ys = [v.co.y for v in part.vertices]
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        sx = height/(max_y-min_y)
        verts = []
        for vert in part.vertices:
            x, dy, z = vert.co
            x -= (min_x+max_x)/2
            dy = (dy-(min_y+max_y)/2)*sx
            if angle:
                a = math.radians(angle)*x/(max_x-min_x)
                pt = ((abs(y)+math.copysign(1, y)*dy)*math.sin(a), (y+dy)*math.cos(a), z+.04)
            else:
                pt = (x*sx, y+dy, z-.02)
            assert math.hypot(*pt[:2]) < radius-.09
            verts.append(bm.verts.new(pt))
        for poly in part.polygons:
            face = bm.faces.new([verts[j] for j in poly.vertices])
            face.material_index = 2 if poly.normal.z > .5 else 1
        mesh.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)

    kai = Path("/usr/share/fonts/truetype/arphic/ukai.ttc")
    inscription("湖 北 襄 阳 四 中", str(kai) if kai.exists() else FONT_SERIF, 4.22, .76, 81)
    inscription("NO.4 High School of XiangYang", FONT_SERIF, -4.18, .56, 155)
    inscription("1954", FONT_SERIF, -3.03, .43)

    # The left fan and right sweep are continuous bands, tapered at the tips.
    from mathutils.geometry import interpolate_bezier
    for offset in (-.33, 0, .33):
        for sign in (-1, 1):
            _lbox(bm, 0, 0, -.52, offset, sign*1.79, -.012, .16, 2.46, .107, 2)

    def band(start, handle1, handle2, end, w0, w1):
        path = interpolate_bezier(*(Vector(pt) for pt in (start, handle1, handle2, end)), 49)
        for i, pt in enumerate(path):
            tangent = path[min(i+1, 48)] - path[max(0, i-1)]
            half = Vector((-tangent.y, tangent.x)).normalized() * ((w0 + (w1-w0)*i/48)/2)
            row = [bm.verts.new((*xy, z)) for xy, z in (
                (pt-half, -.065), (pt-half, .055), (pt+half, .055), (pt+half, -.065))]
            if i == 0:
                bm.faces.new(row).material_index = 1
            else:
                for k in range(3):
                    bm.faces.new((prev[k], row[k], row[k+1], prev[k+1])).material_index = 2 if k == 1 else 1
            prev = row
        bm.faces.new(row[::-1]).material_index = 1

    band((-2.36, .10), (-1.5, .77), (-.56, 1.10), (.16, 1.20), .04, .19)
    band((-2.94, -.48), (-2, .30), (-1.04, .68), (-.09, .84), .04, .19)
    band((-3.19, -1.11), (-2.34, -.29), (-1.19, .26), (-.36, .43), .045, .19)
    band((1.19, 1.46), (4.67, 1.34), (2.99, -.62), (.44, -1.45), .13, .055)

    # Nest carved marble emblem cleanly in trimmed hedges while keeping lower rim lettering (`NO.4 High School... 1954`) 100% legible!
    bmesh.ops.transform(bm, matrix=Matrix.Translation((*origin, 2.48)) @ tilt @ Matrix.Scale(0.88, 4), verts=list(bm.verts))
    shadow = _get_or_make_simple_mat("crest_reveal", (.29, .275, .255), rough=.78)
    relief = _get_or_make_simple_mat("crest_relief", (.57, .54, .49), rough=.65)
    finish_bmesh_object(bm, "School_Crest_Disc", [mats["white_marble"], shadow, relief], col,
                         recalc_normals=False)


def _build_crest_flag_westgate(mats, col, *, daytime):
    # ── Photo-Exact Circular Horizontal 校徽石 Island at (20.83, -106.08) (step_27_shot_2.png & step_12_shot_4.png) ──
    cx, cy, ang = PLAZA_OX, PLAZA_OY, PLAZA_ANG
    bm_isl = bmesh.new()
    # Mats: 0=granite_grey, 1=lawn_grass, 2=hedge_olive, 3=hedge_purple, 4=leaf_camphor
    # Base lawn/soil bed inside 3-tier granite plinth (96 segments, super smooth!)
    _cyl(bm_isl, cx, cy, 0.16, 12.0, 12.0, 0.16, 96, 1)
    # Smooth 3-tier concentric stepped pale light-grey granite plinth rings cleanly containing outer hedges (`step_12_shot_4.png`!)
    _add_flat_ring(bm_isl, cx, cy, 12.48, 12.88, 0.08, 0.18, 96, 0)
    _add_flat_ring(bm_isl, cx, cy, 12.16, 12.50, 0.08, 0.28, 96, 0)
    _add_flat_ring(bm_isl, cx, cy, 11.78, 12.18, 0.08, 0.40, 96, 0)
    # Crisp thin pale-granite retaining wall rims separating concentric green & burgundy hedge tiers (`step_12_shot_4.png`!)
    # Open the south front arc (~96 deg) on outer green & burgundy tiers so the 3 curved granite steps lead cleanly up toward the crest!
    _add_flat_ring(bm_isl, cx, cy, 10.58, 10.72, 0.08, 0.62 if daytime else 0.54, 96, 0, open_front=daytime, rot_z=ang, arc_gap_deg=48.0)
    _add_flat_ring(bm_isl, cx, cy, 9.28, 9.42, 0.08, 0.76 if daytime else 0.66, 96, 0, open_front=daytime, rot_z=ang, arc_gap_deg=48.0)
    _add_flat_ring(bm_isl, cx, cy, 7.52, 7.66, 0.08, 0.94 if daytime else 0.80, 96, 0)

    if daytime:
        # Clean curved stone terrace landing treads stepping up inside the south front hedge opening (`step_12_shot_4.png` 02:34!)
        _add_flat_ring(bm_isl, cx, cy, 10.60, 11.88, .22, .48, 96, 0)
        _add_flat_ring(bm_isl, cx, cy, 9.30, 10.62, .22, .56, 96, 0)
    # Outer two hedge rings open cleanly on the south front arc; inner two rings cradle the tilted marble crest disc (`step_12_shot_4.png`!)
    _add_hedge_ring(bm_isl, cx, cy, 10.72, 11.96, 0.08, 0.60 if daytime else 0.45, 96, 2, north_rise=0.06, rot_z=ang, seed=31, open_front=daytime, arc_gap_deg=48.0)
    _add_hedge_ring(bm_isl, cx, cy, 9.42, 10.58, 0.08, 0.76 if daytime else 0.60, 96, 3, north_rise=0.10, rot_z=ang, seed=32, open_front=daytime, arc_gap_deg=48.0)
    _add_hedge_ring(bm_isl, cx, cy, 7.66, 9.28, 0.08, 0.96 if daytime else 0.77, 96, 2, north_rise=0.24, rot_z=ang, seed=33)
    _add_hedge_ring(bm_isl, cx, cy, 3.62, 7.52, 0.08, 1.22 if daytime else 0.87, 96, 2, north_rise=0.68 if daytime else 0.52, rot_z=ang, seed=34)

    if daytime:
        # Two low, clipped planting bands. The matching instanced leaf clusters
        # share these materials only within the island.
        green = mats["island_olive"] = _get_or_make_simple_mat("island_olive", (.064, .115, .025), rough=.86)
        purple = mats["island_burgundy"] = _get_or_make_simple_mat("island_burgundy", (.064, .016, .027), rough=.88)
    else:
        green, purple = mats["hedge_olive"], mats["hedge_purple"]
    # (Real leafy 3D Topiary_Sphere bushes on Ring 3 are instanced by build_foliage.py!)
    finish_bmesh_object(
        bm_isl, "School_Crest_Island",
        [mats["paver_plaza"], mats["lawn_grass"], green, purple, mats["leaf_camphor"]], col
    )

    if daytime:
        _build_carved_crest(cx, cy, ang, mats, col)
    else:
        _build_flat_crest(cx, cy, ang, mats, col)

    # 升旗台 (1:1 to real side & front photos: open raised Flagpole Terrace at z=0.98m + iconic 8-globe bouquet plaza lamp posts, NO fort box!)
    fx, fy, fang = 4.38, 4.50, 0.145
    bm_fl = bmesh.new()
    # Low sleek chamfered granite flagpole base collar sitting cleanly on the z=0.98m Flagpole Terrace
    _lbox(bm_fl, fx, fy, fang, 0.0, 0.0, 1.05, 1.75, 1.75, 0.14, 0)
    _lbox(bm_fl, fx, fy, fang, 0.0, 0.0, 1.18, 1.15, 1.15, 0.12, 1)
    # Tall slender brushed-steel flagpole rising cleanly high above 至美楼 16.25m ribbed cornice (top z=19.4m!)
    _cyl(bm_fl, fx, fy, 10.28, 0.105, 0.048, 18.1, 18, 2)
    bmesh.ops.create_icosphere(bm_fl, subdivisions=2, radius=0.14, matrix=Matrix.Translation((fx, fy, 19.42)))
    for f in bm_fl.faces:
        if f.calc_center_median().z > 19.24:
            f.material_index = 3
    # Twin iconic 8-globe bouquet ceremonial lamp posts tucked cleanly beside LED screen & stair-cheek planter, 100% clear of east/west steps!
    for side in (-1.0, 1.0):
        lx_lp, ly_lp = _l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, side * 14.2, 104.5)
        _lbox(bm_fl, lx_lp, ly_lp, PLAZA_ANG, 0.0, 0.0, 0.30, 0.72, 0.72, 0.44, 1)
        _cyl(bm_fl, lx_lp, ly_lp, 3.85, 0.115, 0.068, 6.70, 12, 2)
        _cyl(bm_fl, lx_lp, ly_lp, 6.45, 0.16, 0.12, 0.24, 12, 2)
        # Central taller top frosted globe + 7 radial frosted globes on gracefully arched arms (subdivisions=2 for smooth close-up spheres!)
        ret_top = bmesh.ops.create_icosphere(bm_fl, subdivisions=2, radius=0.23, matrix=Matrix.Translation((lx_lp, ly_lp, 7.62)))
        vs_top = set(ret_top["verts"])
        for fg in bm_fl.faces:
            if all(v in vs_top for v in fg.verts):
                fg.material_index = 0
                fg.smooth = True
        for k_arm in range(7):
            arm_a = PLAZA_ANG + (math.tau * k_arm / 7.0)
            gx_l = lx_lp + math.cos(arm_a) * 0.68
            gy_l = ly_lp + math.sin(arm_a) * 0.68
            add_cyl_along(bm_fl, (lx_lp, ly_lp, 6.52), (gx_l, gy_l, 7.12), 0.028, segs=6, mat_idx=2)
            ret_g = bmesh.ops.create_icosphere(bm_fl, subdivisions=2, radius=0.20, matrix=Matrix.Translation((gx_l, gy_l, 7.28)))
            vs_g = set(ret_g["verts"])
            for fg in bm_fl.faces:
                if all(v in vs_g for v in fg.verts):
                    fg.material_index = 0
                    fg.smooth = True
    def cloth(u, v, offset=0):
        wave_y = .36*math.sin(u*2.25*math.pi-v*.45)*(.18+.82*u) + .14*u*u*math.sin(v*math.pi)
        droop_z = -.16*(u**1.7) + .04*math.sin(u*2.25*math.pi)*u
        return bm_fl.verts.new((*_l2w(fx, fy, fang, .06+u*3.60, wave_y+offset), 16.65+v*2.40+droop_z))

    nx, ny = (48, 24) if daytime else (24, 12)
    grid = [[cloth(i/nx, j/ny) for i in range(nx+1)] for j in range(ny+1)]
    for j in range(ny):
        for i in range(nx):
            f_fl = bm_fl.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f_fl.material_index = 3 if not daytime and (i < 6 and j >= 7) else 4
            f_fl.smooth = True
    if daytime:
        # Stars in the flag's 30 x 20 construction grid. Subdivide the large
        # star along the cloth so the wave cannot cut through its tips.
        for x, y in ((5, 15), (10, 18), (12, 16), (12, 13), (10, 11)):
            radius = 3 if x == 5 else 1
            angle = math.pi/2 if x == 5 else math.atan2(15-y, 5-x)
            for side in (-1, 1):
                center = cloth(x/30, y/20, side*.009)
                last = None
                for k in range(11):
                    a = angle+side*k*math.pi/5
                    r = radius*(.382 if k%2 else 1)
                    points = [cloth((x+r*t*math.cos(a))/30, (y+r*t*math.sin(a))/20, side*.009)
                              for t in (.333, .667, 1)]
                    if last:
                        for face in ((center, last[0], points[0]),
                                     (last[0], last[1], points[1], points[0]),
                                     (last[1], last[2], points[2], points[1])):
                            bm_fl.faces.new(face).material_index = 5
                    last = points
    flag_red_m = _get_or_make_simple_mat("flag_red_fabric", (0.76, 0.055, 0.045), rough=0.76, metal=0.0, spec=0.18)
    flag_mats = [mats["white_marble"], mats["granite_warm"], mats["steel_brushed"], mats["gold_metal"], flag_red_m]
    if daytime:
        flag_mats.append(_get_or_make_simple_mat("flag_yellow_fabric", (1., .73, .014), rough=.85))
    finish_bmesh_object(bm_fl, "Flagpole_Podium", flag_mats, col)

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
    if not daytime:
        # sign_west_gate_plaque already contains crisp baked gold '湖北襄阳四中' calligraphy; avoid doubled overlap in daytime!
        tx, ty = _l2w(mx, my, mang, 0.0, -0.68)
        if CALLIGRAPHY_JSON.is_file():
            create_calligraphy_curve("WestGate_GoldText", CALLIGRAPHY_JSON, tx, ty, 2.34, mang, mats["gold_metal"], col,
                                     extrude=0.048, bevel=0.006, scale=(0.64, 0.64))
        else:
            create_3d_text("WestGate_GoldText", "湖北襄阳四中", tx, ty, 2.28, 1.18, mang, mats["gold_metal"], col, extrude=0.06)


def _get_or_make_simple_mat(name, color, rough=0.5, metal=0.0, coat=0.0, coat_rough=0.1, spec=0.35):
    """Creates or reuses a simple Cycles Principled BSDF material without modifying materials.py."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        bsdf.inputs["Specular IOR Level"].default_value = spec
        if coat > 0.0 and "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
            bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return m


def _add_dorm_solar_panels(bm, pts, top_z, ang):
    """Photo-faithful continuous rows of tilted dark solar collector arrays + insulated horizontal hot-water tanks
    strictly INSIDE actual U-wing dorm roof polygons (step_27_shot_5.png — zero tiny pawn cylinders!)."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    tz = top_z + 0.08
    ca, sa = math.cos(ang), math.sin(ang)
    placed = 0
    wx = min(xs) + 4.0
    while wx <= max(xs) - 4.0 and placed < 22:
        wy = min(ys) + 4.0
        while wy <= max(ys) - 4.0 and placed < 22:
            if all(_pt_in_poly_margin(wx + ox, wy + oy, pts, 2.0) for ox, oy in ((-1.8, -0.9), (1.8, -0.9), (1.8, 0.9), (-1.8, 0.9))):
                # Support frame legs + horizontal insulated stainless hot-water tank (mat 0) + tilted collector rack (mat 1)
                for sx_l in (-1.4, 0.0, 1.4):
                    px_f = wx + sx_l * ca
                    py_f = wy + sx_l * sa
                    add_box(bm, px_f - sa * 0.55, py_f + ca * 0.55, tz + 0.56, 0.07, 0.07, 1.12, mat_idx=2, rot_z=ang)
                    add_box(bm, px_f + sa * 0.55, py_f - ca * 0.55, tz + 0.24, 0.07, 0.07, 0.48, mat_idx=2, rot_z=ang)
                # Horizontal insulated header tank along north high edge (oriented along ang!)
                t_c0 = (wx - 1.55 * ca - sa * 0.58, wy - 1.55 * sa + ca * 0.58, tz + 1.24)
                t_c1 = (wx + 1.55 * ca - sa * 0.58, wy + 1.55 * sa + ca * 0.58, tz + 1.24)
                add_cyl_along(bm, t_c0, t_c1, 0.22, segs=12, mat_idx=0, smooth=True)
                # Twin dark-blue glass vacuum-tube solar collector banks tilted 30° south
                m = Matrix.Translation((wx, wy, tz + 0.72)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(30.0), 4, "X") @ Matrix.Diagonal((3.2, 1.45, 0.06, 1.0))
                ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
                vs = set(ret["verts"])
                for f in bm.faces:
                    if all(v in vs for v in f.verts):
                        f.material_index = 1
                placed += 1
            wy += 4.6
        wx += 5.2


def _add_faceted_roof_frame(bm, ox, oy, ang, x0, x1, y0, y1, margin, ov, z_eave, z_rim, z_deck,
                            mat_shell, mat_fascia, mat_deck, mat_rib, mat_glass, add_clerestory=False):
    """Builds a watertight sloped dark-grey faceted metal overhang shell framing a recessed sky-blue roof bay."""
    ov_x0, ov_x1, ov_y0, ov_y1 = ov
    crown_w = 1.25
    # Four nested rectangles in local (lx, ly)
    def _rect(ax0, ax1, ay0, ay1, z):
        return [
            bm.verts.new((*_l2w(ox, oy, ang, ax0, ay0), z)),
            bm.verts.new((*_l2w(ox, oy, ang, ax1, ay0), z)),
            bm.verts.new((*_l2w(ox, oy, ang, ax1, ay1), z)),
            bm.verts.new((*_l2w(ox, oy, ang, ax0, ay1), z)),
        ]
    v_sof = _rect(x0, x1, y0, y1, z_eave - 0.85)
    v_out = _rect(x0 - ov_x0, x1 + ov_x1, y0 - ov_y0, y1 + ov_y1, z_eave)
    v_fac = _rect(x0 - ov_x0, x1 + ov_x1, y0 - ov_y0, y1 + ov_y1, z_eave + 0.42)
    v_top_o = _rect(x0 + margin, x1 - margin, y0 + margin, y1 - margin, z_rim)
    v_top_i = _rect(x0 + margin + crown_w, x1 - margin - crown_w, y0 + margin + crown_w, y1 - margin - crown_w, z_rim)
    v_dek = _rect(x0 + margin + crown_w + 0.35, x1 - margin - crown_w - 0.35, y0 + margin + crown_w + 0.35, y1 - margin - crown_w - 0.35, z_deck)
    for k in range(4):
        kn = (k + 1) % 4
        bm.faces.new((v_sof[kn], v_sof[k], v_out[k], v_out[kn])).material_index = mat_fascia
        bm.faces.new((v_out[k], v_out[kn], v_fac[kn], v_fac[k])).material_index = mat_fascia
        bm.faces.new((v_fac[k], v_fac[kn], v_top_o[kn], v_top_o[k])).material_index = mat_shell
        bm.faces.new((v_top_o[k], v_top_o[kn], v_top_i[kn], v_top_i[k])).material_index = mat_fascia
        bm.faces.new((v_top_i[k], v_top_i[kn], v_dek[kn], v_dek[k])).material_index = mat_fascia
    bm.faces.new(v_dek).material_index = mat_deck
    # Standing-seam dark metal ribs across the recessed sky-blue waterproof deck
    ix0, ix1 = x0 + margin + crown_w + 0.35, x1 - margin - crown_w - 0.35
    iy0, iy1 = y0 + margin + crown_w + 0.35, y1 - margin - crown_w - 0.35
    iw, idp = ix1 - ix0, iy1 - iy0
    icx, icy = (ix0 + ix1) * 0.5, (iy0 + iy1) * 0.5
    if iw >= idp:
        n_ribs = max(4, int(iw / 6.0))
        for r in range(1, n_ribs):
            rx = ix0 + r * (iw / n_ribs)
            _lbox(bm, ox, oy, ang, rx, icy, z_deck + 0.08, 0.16, idp - 0.2, 0.16, mat_rib)
        if add_clerestory:
            _lbox(bm, ox, oy, ang, icx, icy, z_deck + 0.26, iw * 0.72, 4.2, 0.42, mat_glass)
            _lbox(bm, ox, oy, ang, icx, icy, z_deck + 0.50, iw * 0.74, 4.5, 0.10, mat_rib)
    else:
        n_ribs = max(4, int(idp / 6.0))
        for r in range(1, n_ribs):
            ry = iy0 + r * (idp / n_ribs)
            _lbox(bm, ox, oy, ang, icx, ry, z_deck + 0.08, iw - 0.2, 0.16, 0.16, mat_rib)


def _build_zhishan_rotunda_and_gym_vault(r_gym, mats, col, *, daytime):
    # 至善楼 Circular Lecture Hall (OSM 1124148393: cx=78.6, cy=-109.2, 2-storey height ~8.35m per step_25_shot_5 & step_57_shot_1!)
    # Includes BOTH real 1F connector necks linking the drum seamlessly to 至善楼's east wing & north-west wing!
    cx, cy, rot_a = (78.6, -109.2, 0.147) if daytime else (78.0, -108.5, 0.147)
    r_gl = 10.35 if daytime else 10.56
    z_gl_top = 7.20 if daytime else 8.95
    z_par_top = 8.28 if daytime else 9.95
    z_deck = 7.46 if daytime else 9.12
    bm = bmesh.new()
    # Mats: 0=granite_grey, 1=arch_glass, 2=dark_metal, 3=roof_blue_waterproof, 4=dark_interior, 5=steel_brushed
    # Base plinth + ground & second-floor interior slabs + dark interior core for realistic glass depth
    _cyl(bm, cx, cy, 0.42 if daytime else 0.55, r_gl + 0.70, r_gl + 0.70, 0.84 if daytime else 1.10, 64, 0)
    _cyl(bm, cx, cy, 3.95 if daytime else 4.95, r_gl - 0.18, r_gl - 0.18, 0.34, 64, 0)
    _cyl(bm, cx, cy, 3.95 if daytime else 5.10, 2.85, 2.85, 6.40 if daytime else 7.90, 32, 4)
    # Clean hollow curved glass curtain wall
    _add_flat_ring(bm, cx, cy, r_gl - 0.04, r_gl + 0.04, 0.84 if daytime else 1.10, z_gl_top, 64, 1)
    # Mid-level transom rings (sleek 2-tier glass rhythm matching step_57_shot_1.png!)
    if not daytime:
        _add_flat_ring(bm, cx, cy, 10.45, 11.15, 4.65, 5.25, 64, 0)
        _add_flat_ring(bm, cx, cy, 10.55, 10.84, 3.05, 3.16, 64, 2)
        _add_flat_ring(bm, cx, cy, 10.55, 10.84, 7.10, 7.21, 64, 2)
    else:
        _add_flat_ring(bm, cx, cy, r_gl - 0.02, r_gl + 0.30, 3.84, 4.18, 64, 0)
        _add_flat_ring(bm, cx, cy, r_gl, r_gl + 0.22, 2.38, 2.48, 64, 2)
        _add_flat_ring(bm, cx, cy, r_gl, r_gl + 0.22, 5.65, 5.75, 64, 2)
    # Crisp vertical dark_metal curtain-wall mullions
    for i in range(36):
        a = 2.0 * math.pi * i / 36.0
        add_box(bm, cx + math.cos(a) * (r_gl + 0.10), cy + math.sin(a) * (r_gl + 0.10),
                0.5 * ((0.84 if daytime else 1.10) + z_gl_top), 0.20, 0.14, z_gl_top - (0.84 if daytime else 1.10), 2, a)
    # Sleek circular cream-stone drum parapet fascia
    _add_flat_ring(bm, cx, cy, r_gl - 0.18, r_gl + 0.62, z_gl_top - 0.06, z_par_top, 64, 6 if daytime else 0)
    _add_flat_ring(bm, cx, cy, r_gl - 0.22, r_gl + 0.70, z_par_top, z_par_top + 0.12, 64, 7 if daytime else 2)
    # Flat recessed waterproof roof deck + slender orthogonal skylight ribs
    _cyl(bm, cx, cy, z_deck, r_gl - 0.16, r_gl - 0.16, 0.18, 64, 3)
    if not daytime:
        _cyl(bm, cx, cy, 9.25, 10.36, 10.36, 0.04, 64, 1)
    r_clip = r_gl - 0.20
    grid_mat = 7 if daytime else 5
    for ly in (-6.6, -3.3, 0.0, 3.3, 6.6):
        chord = 2.0 * math.sqrt(max(0.0, r_clip * r_clip - ly * ly)) - 0.06
        if chord > 0.4:
            _lbox(bm, cx, cy, rot_a, 0.0, ly, z_deck + 0.14, chord, 0.18, 0.12, grid_mat)
    for lx in (-7.2, -4.3, -1.4, 1.4, 4.3, 7.2):
        chord = 2.0 * math.sqrt(max(0.0, r_clip * r_clip - lx * lx)) - 0.06
        if chord > 0.4:
            _lbox(bm, cx, cy, rot_a, lx, 0.0, z_deck + 0.14, 0.18, chord, 0.12, grid_mat)
    if daytime:
        # Real OSM 1124148393 connector bridges physically joining the Rotunda to 至善楼 (step_25_shot_5 & step_57_shot_1!):
        # 1. East 1F stone-and-glass lobby neck (e07..e09: (90.0,-108.0) -> (94.6,-107.6))
        _zbox(bm, 92.2, -107.8, rot_a, 0.0, 0.0, 0.0, 0.36, 6.8, 4.6, 0)
        _zbox(bm, 92.2, -107.8, rot_a, 0.0, 0.0, 3.62, 4.58, 6.8, 4.8, 0)
        _zbox(bm, 92.2, -107.8, rot_a, 0.0, 0.0, 4.58, 4.68, 6.9, 4.9, 2)
        _zbox(bm, 92.2, -107.8, rot_a, 0.0, -2.20, 0.36, 3.62, 6.2, 0.12, 1)
        _zbox(bm, 92.2, -107.8, rot_a, 0.0,  2.20, 0.36, 3.62, 6.2, 0.12, 1)
        _zbox(bm, 92.2, -107.8, rot_a, 0.0,  0.0,  0.36, 3.62, 5.8, 3.8, 4)
        for mx_e in (-2.2, 0.0, 2.2):
            _zbox(bm, 92.2, -107.8, rot_a, mx_e, -2.26, 0.36, 3.62, 0.10, 0.14, 2)
        # 2. North 1F glazed foyer neck (e14..e16: (75.0,-101.6) -> (74.9,-98.8))
        _zbox(bm, 75.0, -99.8, rot_a, 0.0, 0.0, 0.0, 0.36, 6.2, 5.4, 0)
        _zbox(bm, 75.0, -99.8, rot_a, 0.0, 0.0, 3.62, 4.58, 6.2, 5.6, 0)
        _zbox(bm, 75.0, -99.8, rot_a, 0.0, 0.0, 4.58, 4.68, 6.3, 5.7, 2)
        _zbox(bm, 75.0, -99.8, rot_a, -2.95, 0.0, 0.36, 3.62, 0.12, 4.8, 1)
        _zbox(bm, 75.0, -99.8, rot_a,  2.95, 0.0, 0.36, 3.62, 0.12, 4.8, 1)
        _zbox(bm, 75.0, -99.8, rot_a,  0.0,  0.0, 0.36, 3.62, 5.4, 4.4, 4)
    rot_mats = [mats["granite_grey"], mats["arch_glass"], mats["dark_metal"],
                mats["roof_blue_waterproof"], mats["dark_interior"], mats["steel_brushed"]]
    if daytime:
        rot_mats.extend([mats["stucco_cream"], mats["white_marble"]])
    finish_bmesh_object(bm, "Zhishan_Circular_Rotunda", rot_mats, col)

    # Photo-exact sculptural outward-leaning trapezoidal Gymnasium (`体育馆 T1`) + Natatorium (`游泳馆`) + Walkable Basketball Arena!
    gym_info = None
    if r_gym:
        gym_info = build_gymnasium(mats, col, daytime=daytime)
    return gym_info


# Edge 7 is also the atrium's datum. Dimensions below are rounded from the
# footprint in that frame. Douyin 7102683617737887013 00:19/00:26-00:29,
# 7154387259112934686 00:05/00:08, BV17841137KZ 00:35.
def _build_zhimei_shell(mats, col, cx, cy, ang):
    bm = bmesh.new()
    stone, base, pane, frame, deck, cap, blue_sp, steel = range(8)
    palette = [
        mats["stucco_cream"], mats["granite_grey"],
        _get_or_make_simple_mat("zhimei_spandrel", (0.038, 0.085, 0.114), rough=0.19, metal=0.36),
        mats["dark_metal"], mats["roof_blue_waterproof"], mats["white_marble"],
        _get_or_make_simple_mat("zhimei_north_blue", (0.14, 0.29, 0.44), rough=0.42, metal=0.18),
        mats["steel_brushed"],
    ]

    def box(x0, x1, y0, y1, z0, z1, mat):
        assert x1 > x0 and y1 > y0 and z1 > z0
        # Keep every exterior component outside the full double-height reading room.
        assert x1 <= -13.9 or x0 >= 13.9 or y1 <= .5 or y0 >= 21.8 or z1 <= 1.15 or z0 >= 8.55
        _zbox(bm, cx, cy, ang, (x0+x1)/2, (y0+y1)/2, z0, z1, x1-x0, y1-y0, mat)

    # The front reading hall sits one module below the five-storey north bar.
    # Keep the original double-height hall clear below its ceiling plenum.
    for x0, x1, y0, y1, top in ((-18, 18, 0, 33, 15.2), (-47.6, 18, 39, 62.1, 19.0),
                                (-2.47, 15.52, 33, 39, 14.2)):
        front = y0 == 0
        link = y0 == 33
        par_h = 0.72 if link else 0.92
        box(x0, x1, y0, y1, top-.34, top-.06, stone)
        if link:
            # East half of the recessed link is a light terrace deck; west half keeps waterproof membrane.
            box(x0+.25, 6.0, y0+.25, y1-.25, top-.06, top, deck)
            box(6.0, x1-.25, y0+.25, y1-.25, top-.06, top+.02, stone)
        else:
            box(x0+.25, x1-.25, y0+.25, y1-.25, top-.06, top, deck)
        for x in (x0, x1-.32):
            box(x, x+.32, y0, y1, top-.06, top+par_h-.12, stone)
        for y in (y0, y1-.32):
            box(x0+.32, x1-.32, y, y+.32, top-.06, top+par_h-.12, stone)
        # Projecting crisp parapet coping / cornice trim (flush at front plaza y=0).
        ov = 0.06 if link else 0.09
        cz0, cz1 = top + par_h - 0.12, top + par_h + (0.0 if front else 0.04)
        y_south = y0 if front else y0 - ov
        box(x0-ov, x0+.36, y_south, y1+ov, cz0, cz1, cap)
        box(x1-.36, x1+ov, y_south, y1+ov, cz0, cz1, cap)
        if not front:
            box(x0+.36, x1-.36, y0-ov, y0+.36, cz0, cz1, cap)
        box(x0+.36, x1-.36, y1-.36, y1+ov, cz0, cz1, cap)
        if not link:
            # Subtle shadow drip line under the cornice on the lakeside/north/south edges.
            box(x1-.02, x1+.05, y_south, y1+ov, cz0-.05, cz0, frame)
            box(x0-ov, x1+ov, y1-.02, y1+.05, cz0-.05, cz0, frame)
            if not front:
                box(x0-ov, x1+ov, y0-.05, y0+.02, cz0-.05, cz0, frame)
        if not link:
            for i in range(1, math.ceil((x1-x0)/5)):
                x = x0+5*i
                box(x, x+.08, y0+.32, y1-.32, top, top+.04, cap)
            for y in range(y0+5, int(y1), 5):
                box(x0+.32, x1-.32, y, y+.08, top, top+.035, cap)
        # Continuous recessed ribbon under the projecting upper volumes.
        box(x0, x1, y0, y1, 0, .19, base)
        if not link:
            for y in (y0, y1-.5):
                box(x0-.02, x0+.52, y-.01, y+.51, .19, top-.34, stone)
            for z in (3.8, 7.6):
                box(x0-.24, x0+1.1, y0, y1, z-.16, z+.34, stone)
        for y, sign in (() if link else ((y0, 1), (y1, -1))):
            if front and y == y0:
                # Ground-level 1F granite plinth flanking the monumental library staircase (z=0.19..3.20m) with recessed vertical slit windows (step_25_shot_6!)
                for side_f in (-1.0, 1.0):
                    x_in, x_out = (10.55, 18.0) if side_f > 0 else (-18.0, -10.55)
                    box(x_in, x_out, -0.74, 0.48, 0.19, 3.20, base)
                    # Dark recessed shadow undercut & slim piers under the cantilevered ribbed Π-portal (z=3.20..4.55m)
                    box(x_in, x_out, -0.42, 0.48, 3.20, 4.55, pane)
                    for px_u in (11.1, 14.2, 17.5):
                        px_s = side_f * px_u
                        box(px_s - 0.28, px_s + 0.28, -1.65, -0.35, 3.20, 4.58, base)
                continue
            wall = y + sign*.45
            if not front and y == y0:
                # North wing south plaza-facing facade (focal backdrop of path.png!): crisp recessed framed multi-pane windows, mullions, transoms & stone drip sills!
                box(x0+.2, -2.47, wall-.26, wall+.24, .19, top, pane)
                for z_i in range(round(top/3.8)):
                    low = z_i*3.8
                    sp_h = 1.02 if z_i < 2 else 1.18
                    box(x0+.2, -2.47, wall-.46, wall+.46, low-.05, low+sp_h, base if not z_i else stone)
                    # Projecting stone sill & dark metal drip flashing under every window band
                    box(x0+.2, -2.47, wall-.52, wall+.46, low+sp_h-.06, low+sp_h+.02, cap if z_i >= 1 else base)
                    box(x0+.2, -2.47, wall-.50, wall-.44, low+sp_h-.08, low+sp_h-.04, frame)
                    if z_i >= 1:
                        box(x0+.2, -2.47, wall-.46, wall+.46, low+3.46, low+3.84, stone)
                        # Dark aluminum upper transom & perimeter head/sill window frame bars
                        box(x0+.2, -2.47, wall-.34, wall-.20, low+sp_h, low+sp_h+.07, frame)
                        box(x0+.2, -2.47, wall-.34, wall-.20, low+3.39, low+3.47, frame)
                        box(x0+.2, -2.47, wall-.34, wall-.20, low+2.76, low+2.83, frame)
                    n_b = round((-2.47 - x0)/2.7)
                    for k in range(1, n_b):
                        xb = x0 + k*(-2.47 - x0)/n_b
                        w = .38 if z_i >= 2 else (.26 if k % 2 == 0 else .06)
                        box(xb-w, xb+w, wall-.44, wall+.44, low+sp_h, low+3.8, stone if w>.1 else frame)
                        # Intermediate vertical mullion inside each wide glazed bay
                        if k < n_b - 1:
                            xm_b = xb + 0.5 * ((-2.47 - x0) / n_b)
                            box(xm_b-.035, xm_b+.035, wall-.33, wall-.21, low+sp_h, low+3.46, frame)
                continue
            if not front and y == y1:
                # 1:1 Photo-verified 至美楼 (A4) NORTH FACADE (step_27_shot_1.png 00:24 right side!):
                # - East cantilevered stone box x=[+2.2..+18.0] (4F-5F): twin tall narrow vertical slits + large 2x2 glass window!
                # - Center span x=[-37.0..+2.2]: 4F & 5F crisp horizontal classroom bands with rhythmic slate-blue vertical accent panels!
                # - 2F-3F: continuous deeply recessed horizontal dark gallery wrapping straight from Xuehai Lake!
                # - 1F: pale-grey granite plinth with narrow vertical slits + central recessed north lobby & dark rain canopy!
                # - Far West x=[-47.6..-37.0]: monumental 2-storey open cantilevered underpass (架空通廊) on slender structural piers!
                y_out = y1  # 62.10
                # 1. East cantilevered 4F-5F white stone box x=[+2.2..+18.0], z=[11.15..19.80]
                def _row_n(xa, xb, zb, zt, openings, mat_w=stone, rec=0.46, wall_y=y_out, back_y=y_out-0.82):
                    cur = xa
                    for oa, ob in openings:
                        if cur < oa:
                            box(cur, oa, back_y, wall_y, zb, zt, mat_w)
                        gy = wall_y - rec
                        box(oa, ob, back_y - 0.06, gy, zb, zt, pane)
                        box(oa, ob, gy, gy + 0.10, zb, min(zt, zb + 0.07), frame)
                        box(oa, ob, gy, gy + 0.10, max(zb, zt - 0.07), zt, frame)
                        box(oa, min(ob, oa + 0.065), gy, gy + 0.10, zb, zt, frame)
                        box(max(oa, ob - 0.065), ob, gy, gy + 0.10, zb, zt, frame)
                        box(oa, ob, gy, wall_y + 0.02, zb - 0.03, zb + 0.025, frame)
                        cur = ob
                    if cur < xb:
                        box(cur, xb, back_y, wall_y, zb, zt, mat_w)

                # East 4F-5F stone box: large 2x2 curtain window [4.0..8.6] + twin tall narrow slits [10.0..11.05] & [12.35..13.40] (00:24!)
                east_ops = [(4.0, 8.6), (10.0, 11.05), (12.35, 13.40)]
                _row_n(2.2, 18.0, 11.15, 12.48, [], stone)
                _row_n(2.2, 18.0, 12.48, 18.10, east_ops, stone, rec=0.48)
                _row_n(2.2, 18.0, 18.10, 19.80, [], stone)
                for oa, ob in east_ops:
                    box(oa, ob, y_out - 0.62, y_out - 0.28, 15.18, 15.52, cap)
                    box(oa, ob, y_out - 0.64, y_out - 0.26, 15.13, 15.19, frame)
                    box(oa, ob, y_out - 0.64, y_out - 0.26, 15.51, 15.57, frame)
                    for tz in (14.32, 17.18):
                        box(oa, ob, y_out - 0.56, y_out - 0.44, tz - 0.035, tz + 0.035, frame)
                for xm_e in (5.15, 6.30, 7.45):
                    box(xm_e - 0.04, xm_e + 0.04, y_out - 0.56, y_out - 0.42, 12.48, 18.10, frame)

                # 2. Center & West 4F-5F recessed horizontal ribbon bands with alternating slate-blue accent panels (x=[-47.6..+2.2])!
                box(-47.6, 2.2, y_out - 0.85, y_out, 11.15, 12.38, stone)   # 4F bottom fascia spandrel
                box(-47.6, 2.2, y_out - 0.85, y_out, 14.72, 16.12, stone)   # 4F/5F mid spandrel band
                box(-47.6, 2.2, y_out - 0.85, y_out, 18.42, 19.80, stone)   # 5F top parapet fascia
                box(-47.6, 2.2, y_out - 0.90, y_out + 0.04, 12.34, 12.42, frame)
                box(-47.6, 2.2, y_out - 0.90, y_out + 0.04, 16.08, 16.16, frame)
                # Recessed continuous glazing & structural piers + rhythmic slate-blue vertical accent panels (00:24!)
                n_nb = 18
                x_na, x_nb = -47.2, 2.2
                nb_w = (x_nb - x_na) / n_nb
                for zb_r, zt_r, r_idx in ((12.38, 14.72, 0), (16.12, 18.42, 1)):
                    box(x_na, x_nb, y_out - 0.72, y_out - 0.48, zb_r, zt_r, pane)
                    for bi in range(n_nb):
                        bx0 = x_na + bi * nb_w
                        bx1 = bx0 + nb_w
                        # Alternating stone pier (every 2 bays) vs crisp slate-blue vertical architectural accent panel (00:24!)
                        if bi % 2 == 0:
                            box(bx0 - 0.24, bx0 + 0.24, y_out - 0.82, y_out - 0.06, zb_r, zt_r, stone)
                        else:
                            # Signature slate-blue panel + slim mullion rhythm matching 00:24
                            if (bi + r_idx) % 4 == 1:
                                box(bx0 + 0.12, bx0 + 0.88, y_out - 0.56, y_out - 0.34, zb_r + 0.04, zt_r - 0.04, blue_sp)
                            box(bx0 - 0.045, bx0 + 0.045, y_out - 0.54, y_out - 0.36, zb_r, zt_r, frame)
                        # Intermediate vertical mullion & upper transom
                        xm_c = 0.5 * (bx0 + bx1)
                        box(xm_c - 0.035, xm_c + 0.035, y_out - 0.54, y_out - 0.38, zb_r, zt_r, frame)
                    box(x_na, x_nb, y_out - 0.54, y_out - 0.38, zt_r - 0.58, zt_r - 0.52, frame)
                box(-47.6, -47.0, y_out - 0.85, y_out, 11.15, 19.80, stone)  # West corner pier

                # 3. 2F-3F Continuous Deeply Recessed Horizontal Gallery (x=[-37.4..+18.0], z=[3.92..11.15])
                # Underside soffit closing cantilevered 4F-5F mass across the ENTIRE 65.6m north span (including west underpass!)
                box(-47.6, 18.0, y_out - 2.40, y_out, 11.00, 11.24, stone)
                # Horizontal cantilevered 2F/3F white spandrel/balcony band (x=[-37.4..+18.0], wrapping straight from east face!)
                box(-37.4, 18.0, y_out - 2.20, y_out, 6.95, 8.50, stone)
                box(-37.4, 18.0, y_out - 0.16, y_out + 0.04, 8.44, 8.56, cap)
                box(-37.4, 18.0, y_out - 2.30, y_out - 1.98, 3.92, 6.95, pane)
                box(-37.4, 18.0, y_out - 2.30, y_out - 1.98, 8.50, 11.04, pane)
                for xm_g in range(-36, 18, 2):
                    box(xm_g - 0.04, xm_g + 0.04, y_out - 2.02, y_out - 1.90, 3.92, 6.95, frame)
                    box(xm_g - 0.04, xm_g + 0.04, y_out - 2.02, y_out - 1.90, 8.50, 11.04, frame)
                for xp_g in (-37.0, -29.0, -21.0, -13.0, -5.0, 2.4, 10.2, 17.5):
                    box(xp_g - 0.34, xp_g + 0.34, y_out - 1.90, y_out - 1.25, 3.92, 11.04, stone)

                # 4. 1F Continuous Pale-Grey Granite Plinth (x=[-37.4..+18.0], z=[0.19..3.92]) + Recessed North Entrance Lobby & Canopy!
                box(-37.4, 18.0, y_out - 2.15, y_out + 0.04, 3.60, 3.94, base)
                # East plinth wing x=[-8.5..+18.0]: dense narrow vertical slit windows matching 00:24!
                n_sl_e = [(-6.2 + i * 2.55, -5.42 + i * 2.55) for i in range(9)]
                _row_n(-8.5, 18.0, 0.19, 0.90, [], base, back_y=y_out-1.8)
                _row_n(-8.5, 18.0, 0.90, 3.16, n_sl_e, base, rec=0.44, back_y=y_out-1.8)
                _row_n(-8.5, 18.0, 3.16, 3.62, [], base, back_y=y_out-1.8)
                # West plinth wing x=[-37.4..-25.0]: dense narrow vertical slit windows
                n_sl_w = [(-35.6 + i * 2.45, -34.82 + i * 2.45) for i in range(4)]
                _row_n(-37.4, -25.0, 0.19, 0.90, [], base, back_y=y_out-1.8)
                _row_n(-37.4, -25.0, 0.90, 3.16, n_sl_w, base, rec=0.44, back_y=y_out-1.8)
                _row_n(-37.4, -25.0, 3.16, 3.62, [], base, back_y=y_out-1.8)
                # Central recessed north glazed entrance lobby x=[-25.0..-8.5] + sleek dark cantilevered rain canopy!
                box(-25.0, -8.5, y_out - 2.15, y_out - 1.85, 0.19, 3.62, pane)
                for xm_l in (-24.8 + k * 2.04 for k in range(9)):
                    box(xm_l - 0.045, xm_l + 0.045, y_out - 1.90, y_out - 1.76, 0.19, 3.62, frame)
                box(-25.0, -8.5, y_out - 1.90, y_out - 1.76, 2.56, 2.64, frame)
                for hx_n in (-17.1, -16.4, -14.2, -13.5):
                    box(hx_n - 0.02, hx_n + 0.02, y_out - 1.72, y_out - 1.66, 1.04, 1.68, steel)
                # Sleek dark cantilevered north entrance canopy projecting 2.1m north + walkable granite entrance landing
                box(-25.4, -8.1, y_out - 1.90, y_out + 2.15, 3.66, 3.86, frame)
                box(-25.1, -8.4, y_out - 0.10, y_out + 1.95, 3.86, 3.92, pane)
                box(-25.6, -7.9, y_out - 1.85, y_out + 2.40, 0.02, 0.18, base)
                box(-26.4, -7.1, y_out + 2.40, y_out + 4.80, 0.02, 0.08, base)

                # 5. Far-West Monumental 2-Storey Open Cantilevered Underpass (x=[-47.6..-37.4], z=[0.19..11.04], 00:24 far right!)
                # Tall slender stone piers supporting overhanging 4F-5F wing + recessed dark inner wall at y=y_out-4.6!
                for x_col_u in (-47.0, -42.4, -37.5):
                    box(x_col_u - 0.42, x_col_u + 0.42, y_out - 0.90, y_out - 0.06, 0.19, 11.04, stone)
                box(-47.4, -37.4, y_out - 5.20, y_out - 4.70, 0.19, 11.04, pane)
                for xm_u in (-46.0, -44.0, -42.0, -40.0, -38.4):
                    box(xm_u - 0.05, xm_u + 0.05, y_out - 4.74, y_out - 4.62, 0.19, 11.04, frame)
                box(-47.6, -37.2, y_out - 4.80, y_out + 0.80, 0.02, 0.14, base)
                continue
            bays = round((x1-x0)/2)
            for z in range(round(top/3.8)):
                low = z*3.8
                box(x0+2.0, x1-2.5, wall-.24, wall+.24, low+.19, low+3.8, pane)
                box(x0+2.0, x1-2.5, wall-.44, wall+.44, low-.05, low+1.02, base if not z else stone)
                for k in range(1, bays):
                    x = x0 + k*(x1-x0)/bays
                    if x <= x0 + 2.0 or x >= x1 - 2.5:
                        continue
                    w = .21 if k % 4 == 0 else .045
                    box(x-w, x+w, wall-.35, wall+.35, low+1.02, low+3.8, stone if w>.1 else frame)
        # Recessed west wall of link only (front & north west facades are sculpted below per 7154387259112934686 00:08).
        if link:
            x = x0 + .36
            box(x-.15, x+.15, y0, y1, .19, top, pane)
            for k in range(int(top // 3.8)):
                box(x-.32, x+.32, y0, y1, k*3.8, k*3.8+1.0, stone)
            for y in range(y0+2, int(y1), 2):
                box(x-.27, x+.27, y, y+.13, .2, top, frame)

    # Lakeside elevation helper: fills intervals BETWEEN openings with crisp reveals,
    # recessed dark perimeter frames, bottom sill flashing, and vertical mullions.
    def row(start, end, bottom, top, openings, material=stone, recess=.42,
            framed=True, mullions=True, wall_x=18.0, back_x=17.18):
        cursor = start
        for a, b in openings:
            assert cursor <= a < b <= end
            if cursor < a:
                box(back_x, wall_x, cursor, a, bottom, top, material)
            gx = wall_x - recess
            box(back_x - .06, gx, a, b, bottom, top, pane)
            if framed:
                # Perimeter dark-metal frame + crisp projecting window sill flashing.
                box(gx, gx+.10, a, b, bottom, min(top, bottom+.07), frame)
                box(gx, gx+.10, a, b, max(bottom, top-.07), top, frame)
                box(gx, gx+.10, a, min(b, a+.065), bottom, top, frame)
                box(gx, gx+.10, max(a, b-.065), b, bottom, top, frame)
                box(gx, wall_x+.02, a, b, bottom-.03, bottom+.025, frame)
            if mullions:
                count = max(1, round((b-a)/1.8))
                for i in range(1, count):
                    y = a+(b-a)*i/count
                    box(gx, gx+.08, y-.04, y+.04, bottom, top, frame)
            cursor = b
        if cursor < end:
            box(back_x, wall_x, cursor, end, bottom, top, material)

    # 1. Continuous 1F grey granite plinth across Front Wing, Link, and North Wing (y=0..62.1).
    slots_1f = [(5.3, 6.2), (10.0, 25.5)] + [(27.8+i*2.45, 28.58+i*2.45) for i in range(12)]
    box(15.52, 17.20, 33.0, 39.0, 0.0, 3.92, base)  # Solid backing under link so no void opens.
    row(0, 62.1, .19, .94, [], base, framed=False, mullions=False)
    row(0, 62.1, .94, 3.12, slots_1f, base, recess=.44, framed=True, mullions=True)
    row(0, 62.1, 3.12, 3.64, [], base, framed=False, mullions=False)
    # 1F plinth cap / 2F recessed gallery deck & low edge coping.
    box(16.05, 18.06, 0, 62.1, 3.64, 3.92, base)
    box(17.82, 18.06, 0.48, 62.1, 3.92, 4.16, base)

    # 2. Continuous deeply recessed 2F lakeside glazed ribbon (y=0.48..62.1, z=3.92..6.95).
    box(15.95, 16.25, 0.48, 62.1, 3.92, 6.95, pane)
    box(16.22, 16.34, 0.48, 62.1, 5.42, 5.50, frame)  # 2F mid transom.
    for y_m in range(2, 62, 2):
        box(16.22, 16.32, y_m-.04, y_m+.04, 3.92, 6.95, frame)
    for y_c in (6.5, 13.0, 19.5, 26.0, 33.0, 39.0, 46.5, 54.0, 60.8):
        box(16.50, 17.10, y_c-.28, y_c+.28, 3.92, 6.85, stone)
    # Underside soffit + continuous projecting 2F/3F cream-stone horizontal balcony/fascia band.
    box(15.52, 18.0, 0.48, 62.1, 6.75, 6.98, stone)
    box(17.55, 18.0, 0, 62.1, 6.95, 8.55, stone)
    box(17.52, 18.05, 16.5, 62.1, 8.48, 8.60, cap)  # Crisp balcony parapet cap along 3F terrace.
    box(15.52, 17.60, 16.5, 62.1, 6.95, 7.45, stone)  # Solid 3F balcony deck behind parapet.
    box(15.85, 18.0, 61.55, 62.1, 6.95, 8.55, stone)  # North-east corner balcony parapet return.

    # 3. 3F Lakeside Zone (z=8.55..11.35): flush south half (y=0..16.5), deep recess northwards (y=16.5..62.1).
    slots_4f = [(6.5+i*1.9, 7.28+i*1.9) for i in range(13)]
    row(0, 16.5, 8.55, 8.85, [], stone, framed=False, mullions=False)
    row(0, 16.5, 8.85, 11.08, [(2.2, 4.1)] + slots_4f[:5], stone, recess=.42, framed=True, mullions=False)
    box(15.85, 18.0, 16.18, 16.55, 8.55, 11.35, stone)  # Clean vertical step-back cheek at y=16.5.
    # Deeply recessed continuous 3F ribbon across Front-North (16.5..33), Link (33..39), and North (39..62.1).
    for ya, yb, gx in ((16.5, 33.0, 15.85), (33.0, 39.0, 15.22), (39.0, 62.1, 15.85)):
        box(gx-.30, gx, ya, yb, 7.45, 11.35, pane)
        box(gx, gx+.09, ya, yb, 10.28, 10.36, frame)
        y_step = ya + 1.8
        while y_step < yb - 0.5:
            box(gx, gx+.09, y_step-.04, y_step+.04, 7.45, 11.35, frame)
            y_step += 1.8
    for y_p, px0, px1 in ((22.6, 15.85, 16.35), (29.2, 15.85, 16.35),
                          (35.8, 15.18, 15.60), (39.5, 15.85, 16.45), (52.8, 15.85, 16.45)):
        box(px0, px1, y_p-.30, y_p+.30, 7.45, 11.35, stone)
    # Underside soffits closing the cantilevered 4F front-north & 4F-5F north volumes.
    box(15.85, 18.0, 16.5, 33.0, 11.08, 11.40, stone)
    box(15.85, 18.0, 39.0, 62.1, 11.15, 11.45, stone)
    # Clean cheek return walls closing the link pocket & north-east corner (no raw open edges).
    box(15.52, 18.0, 32.55, 33.0, 11.08, 16.00, stone)
    box(15.52, 18.0, 39.0, 39.45, 11.15, 19.80, stone)
    box(15.52, 18.0, 61.55, 62.1, 11.15, 19.80, stone)
    box(15.52, 18.0, 32.55, 33.0, 0.19, 3.64, base)
    box(15.52, 18.0, 39.0, 39.45, 0.19, 3.64, base)

    # 4. Recessed Link 4F East Facade (y=33..39, wall_x=15.52, ~2.48m recess behind wings).
    box(15.05, 15.52, 33.0, 39.0, 11.15, 12.25, stone)  # Solid 3F/4F cream spandrel band.
    row(33.0, 39.0, 12.25, 13.95, [(33.15, 38.85)], stone, recess=.30,
        framed=True, mullions=True, wall_x=15.52, back_x=14.95)
    box(15.22, 15.32, 33.15, 38.85, 13.40, 13.47, frame)  # Link 4F upper transom.
    box(15.05, 15.52, 33.0, 39.0, 13.95, 14.80, stone)  # Link 4F parapet fascia.

    # 5. Front Wing 4F Lakeside Box (y=0..33, z=11.08..16.00, flush at x=18.0).
    row(0, 33.0, 11.08, 12.48, [(2.2, 4.1)], stone, recess=.42, framed=False, mullions=False)
    row(0, 33.0, 12.48, 14.78, [(2.2, 4.1)] + slots_4f, stone, recess=.42, framed=True, mullions=False)
    row(0, 33.0, 14.78, 16.00, [], stone, framed=False, mullions=False)
    # Tall corner window 3F/4F horizontal light spandrel divider & upper transoms.
    box(17.56, 17.84, 2.2, 4.1, 11.42, 11.72, cap)
    box(17.56, 17.86, 2.2, 4.1, 11.37, 11.43, frame)
    box(17.56, 17.86, 2.2, 4.1, 11.71, 11.77, frame)
    box(17.58, 17.66, 2.2, 4.1, 14.08, 14.15, frame)

    # 6. North Wing Cantilevered 4F-5F Box (y=39..62.1, z=11.15..19.80, flush at x=18.0).
    # Window sill aligned at z=12.48 with front wing 4F; 4F/5F light floor-slab divider at z=15.18..15.52.
    row(39.0, 62.1, 11.15, 12.48, [], stone, framed=False, mullions=False)
    north_openings = [(41.6, 43.1), (45.2, 46.7), (49.0, 59.8)]
    row(39.0, 62.1, 12.48, 18.10, north_openings, stone, recess=.48, framed=True, mullions=False)
    row(39.0, 62.1, 18.10, 19.80, [], stone, framed=False, mullions=False)
    # Detailed frames, floor-slab spandrel, and transoms on twin tall windows + big 2-storey window.
    for a, b in north_openings:
        box(17.48, 17.78, a, b, 15.18, 15.52, cap)  # Light 4F/5F floor slab spandrel.
        box(17.48, 17.80, a, b, 15.13, 15.19, frame)
        box(17.48, 17.80, a, b, 15.51, 15.57, frame)
        for tz in (14.32, 17.18):
            box(17.52, 17.62, a, b, tz-.035, tz+.035, frame)
    # Big 2-storey north window (49.0..59.8): 4 primary bays (3 major mullions + 4 slim center bars).
    for i in range(1, 8):
        y_m = 49.0 + (59.8 - 49.0) * i / 8.0
        hw = 0.055 if i % 2 == 0 else 0.025
        dx = 0.14 if i % 2 == 0 else 0.08
        box(17.52, 17.52 + dx, y_m - hw, y_m + hw, 12.48, 18.10, frame)

    # 7. West Elevation (Douyin 7154387259112934686 00:08 — front wing mirrors lakeside, north wing has 3 tall slits).
    def row_w(start, end, bottom, top, openings, material=stone, recess=.42,
              framed=True, wall_x=-18.0, back_x=-17.18):
        cursor = start
        for a, b in openings:
            assert cursor <= a < b <= end
            if cursor < a:
                box(wall_x, back_x, cursor, a, bottom, top, material)
            gx = wall_x + recess
            box(gx, back_x + .06, a, b, bottom, top, pane)
            if framed:
                box(gx-.10, gx, a, b, bottom, min(top, bottom+.07), frame)
                box(gx-.10, gx, a, b, max(bottom, top-.07), top, frame)
                box(gx-.10, gx, a, min(b, a+.065), bottom, top, frame)
                box(gx-.10, gx, max(a, b-.065), b, bottom, top, frame)
                box(wall_x-.02, gx, a, b, bottom-.03, bottom+.025, frame)
            cursor = b
        if cursor < end:
            box(wall_x, back_x, cursor, end, bottom, top, material)

    # Front wing west (x=-18, y=0..33): strictly x1 <= -15.5 <= -13.9 (clear of atrium).
    row_w(0, 33.0, .19, 3.64, [(10.0, 26.0)], base, recess=.44, framed=True)
    box(-18.06, -16.05, 0, 33.0, 3.64, 3.92, base)
    box(-16.25, -15.95, 0.48, 33.0, 3.92, 6.95, pane)
    for y_m in range(2, 33, 2):
        box(-16.32, -16.22, y_m-.04, y_m+.04, 3.92, 6.95, frame)
    for y_c in (6.5, 13.0, 19.5, 26.0, 32.4):
        box(-17.10, -16.50, y_c-.28, y_c+.28, 3.92, 6.85, stone)
    box(-18.0, -15.85, 0.48, 33.0, 6.75, 6.98, stone)
    box(-18.0, -17.55, 0, 33.0, 6.95, 8.55, stone)
    box(-18.05, -17.52, 16.5, 33.0, 8.48, 8.60, cap)
    box(-17.60, -15.85, 16.5, 33.0, 6.95, 7.45, stone)
    row_w(0, 16.5, 8.55, 8.85, [], stone, framed=False)
    row_w(0, 16.5, 8.85, 11.08, [(2.2, 4.1)] + slots_4f[:5], stone, recess=.42, framed=True)
    box(-18.0, -15.85, 16.18, 16.55, 8.55, 11.35, stone)
    box(-16.15, -15.85, 16.5, 33.0, 7.45, 11.35, pane)
    for y_m in range(18, 33, 2):
        box(-16.24, -16.14, y_m-.04, y_m+.04, 7.45, 11.35, frame)
    box(-18.0, -15.85, 16.5, 33.0, 11.08, 11.40, stone)
    box(-18.0, -15.85, 32.55, 33.0, 11.08, 16.00, stone)
    row_w(0, 33.0, 11.08, 12.48, [(2.2, 4.1)], stone, recess=.42, framed=False)
    row_w(0, 33.0, 12.48, 14.78, [(2.2, 4.1)] + slots_4f, stone, recess=.42, framed=True)
    row_w(0, 33.0, 14.78, 16.00, [], stone, framed=False)
    box(-17.84, -17.56, 2.2, 4.1, 11.42, 11.72, cap)
    # North wing west (x=-47.6, y=39..62.1): recessed dark lower terrace + cantilevered 4F-5F cream box with 3 tall slits.
    box(-46.30, -45.95, 39.0, 62.1, 0.19, 11.15, pane)
    for y_m in range(41, 62, 2):
        box(-46.40, -46.28, y_m-.04, y_m+.04, 0.19, 11.15, frame)
    for z_b in (3.8, 7.6):
        box(-47.60, -45.95, 39.0, 62.1, z_b-.25, z_b+.35, stone)
    box(-47.60, -45.95, 39.0, 62.1, 11.15, 11.45, stone)
    box(-47.60, -45.95, 39.0, 39.45, 11.15, 19.80, stone)
    box(-47.60, -45.95, 61.55, 62.1, 11.15, 19.80, stone)
    nw_slits = [(44.2, 45.5), (47.0, 48.3), (49.8, 51.1)]
    row_w(39.0, 62.1, 11.15, 12.48, [], stone, framed=False, wall_x=-47.6, back_x=-46.7)
    row_w(39.0, 62.1, 12.48, 18.10, nw_slits, stone, recess=.48, framed=True, wall_x=-47.6, back_x=-46.7)
    row_w(39.0, 62.1, 18.10, 19.80, [], stone, framed=False, wall_x=-47.6, back_x=-46.7)
    for a, b in nw_slits:
        box(-47.38, -47.08, a, b, 15.18, 15.52, cap)
        for tz in (14.32, 17.18):
            box(-47.22, -47.12, a, b, tz-.035, tz+.035, frame)

    # Skylight and rear rooftop service volumes, clear of both parapets.
    for x, y, z, w, d in ((0, 15, 15.2, 15, 12), (-15, 50, 19, 20, 8)):
        box(x-w/2-.25, x+w/2+.25, y-d/2-.25, y+d/2+.25, z, z+.46, frame)
        for i in range(10):
            u = x-w/2+i*w/10
            for j in range(4):
                v = y-d/2+j*d/4
                box(u, u+w/10-.09, v, v+d/4-.09, z+.46, z+.52, pane)
    for x in (-37, 6):
        box(x-4, x+4, 44, 49, 19, 21.2, stone)
        box(x-4.1, x+4.1, 43.9, 49.1, 21.2, 21.34, frame)

    # Iconic Monumental Inverted-U (Π) Cantilevered Warm-Beige Ribbed Stone Library Portal (1:1 to real side photo!)
    # Projects ~3.6m forward over the 2F entrance terrace with crisp vertical dark joint flutes!
    box(-18.0, 18.0, -3.55, 0.0, 12.80, 16.30, stone)
    box(-18.0, 18.0, -3.55, -0.45, 12.60, 12.84, stone)
    for i in range(62):
        rx_top = -17.70 + i * 0.58
        box(rx_top - 0.035, rx_top + 0.035, -3.60, -3.53, 12.82, 16.28, frame)
    for side in (-1, 1):
        # Solid cantilevered vertical-ribbed side piers framing the recessed central glass atrium (|x|=10.45..18.0, z=4.75..12.84m)
        x_in, x_out = (10.45, 18.0) if side > 0 else (-18.0, -10.45)
        box(x_in, x_out, -3.55, 0.0, 4.75, 12.84, stone)
        # Side cheek return grooves visible in side photo!
        for gy_s in (-3.0, -2.2, -1.4, -0.6):
            xs_c = side * 18.02
            box(xs_c - 0.03, xs_c + 0.03, gy_s - 0.025, gy_s + 0.025, 4.75, 16.28, frame)
        for i in range(13):
            rx_s = side * (10.65 + i * 0.58)
            box(rx_s - 0.035, rx_s + 0.035, -3.60, -3.53, 4.78, 12.82, frame)
        # Clean top cornice & soffit return bevel
        xc_e = side * 17.86
        box(xc_e - 0.14, xc_e + 0.14, -3.58, 0.0, 4.75, 16.30, stone)
    # Recessed upper-atrium curtain glass & dense vertical dark steel fins inside the deep Π portal (z=10.5..12.80m)
    box(-10.5, 10.5, -0.52, 0.0, 10.45, 12.84, pane)
    for x in range(-10, 11):
        box(x - 0.045, x + 0.045, -0.68, -0.48, 10.45, 12.84, frame)
    finish_bmesh_object(bm, "Campus_789741119_至美楼（A4）", palette, col)


def _build_zhimei_facade(mats, col, *, daytime):
    """Hero Central Library Hall (至美楼 789741119) South Facade on Edge 7 midpoint (3.12, 15.72, 0.154):
    1:1 to user side & front photos:
    - Broad ceremonial Flagpole Landing Terrace (z=0.98m) with 6 granite steps on South, East & West sides!
    - Monumental 16-step Grand Granite Staircase (z=0.98 -> 3.48m) with sleek stainless-steel baluster handrails!
    - Shadowed 1F recessed undercroft + full-width 2F Library Entrance Terrace (z=3.48m) with continuous railing!
    - Cantilevered translucent glass & dark-steel grid canopy projecting 3.4m forward over the 2F entrance!"""
    cx, cy, ang = 3.12, 15.72, 0.154
    bm = bmesh.new()
    # Mats: 0=white_marble, 1=granite_grey, 2=paver_dark, 3=dark_metal, 4=arch_glass, 5=dark_interior, 6=corridor_led_warm, 7=steel_brushed
    from geom import add_cyl_along

    # 1. Lower Ceremonial Flagpole Landing Terrace (ly=-9.85..-16.55, z=0.98m) + 6 crisp granite steps on South, East & West!
    _zbox(bm, cx, cy, ang, 0.0, -13.20, 0.08, 0.98, 19.6, 6.70, 1)
    n_lo = 6
    lo_rise = (0.98 - 0.08) / n_lo
    lo_tread = 0.42
    for st_lo in range(n_lo):
        sz_lo = 0.98 - (st_lo + 1) * lo_rise + lo_rise
        sy_lo = -16.55 - st_lo * lo_tread - lo_tread * 0.5
        _zbox(bm, cx, cy, ang, 0.0, sy_lo, 0.08, sz_lo, 19.6, lo_tread + 0.04, 1 if st_lo % 2 == 0 else 2)
        # East & West side return steps matching user side photo (media_1798523177958_dc0b2b3e.jpg)!
        for side in (-1.0, 1.0):
            sx_lo = side * (9.80 + st_lo * lo_tread + lo_tread * 0.5)
            _zbox(bm, cx, cy, ang, sx_lo, -13.20, 0.08, sz_lo, lo_tread + 0.04, 6.70, 1 if st_lo % 2 == 0 else 2)

    # 2. Monumental 16-Step Grand Library Staircase (17.6m wide, sweeping z=0.98m -> 3.48m across ly=-9.85..-2.85!)
    n_steps = 16
    tread_d = 7.00 / n_steps
    rise = (3.48 - 0.98) / n_steps
    for st in range(n_steps):
        sz_top = 3.48 - st * rise
        sy_c = -2.85 - st * tread_d - tread_d * 0.5
        _zbox(bm, cx, cy, ang, 0.0, sy_c, 0.08, sz_top, 17.6, tread_d + 0.04, 1 if st % 2 == 0 else 2)
    # Upper Monumental 2F Library Entrance Terrace (z=3.48m, full 35.8m building width, cantilevered over shadowed 1F undercroft!)
    _zbox(bm, cx, cy, ang, 0.0, -1.42, 3.05, 3.48, 35.8, 2.95, 1)
    # Solid stair core & shadowed recessed 1F undercroft plinth beneath flanking 2F terrace wings (1:1 to side photo!)
    _zbox(bm, cx, cy, ang, 0.0, -1.42, 0.08, 3.12, 18.8, 2.85, 1)
    for side in (-1.0, 1.0):
        # Tapered cheek walls framing the 16-step grand stairs
        _zbox(bm, cx, cy, ang, side * 9.05, -6.35, 0.08, 3.52, 0.50, 7.05, 1)
        # Shadowed recessed 1F ground-floor plinth wall with recessed dark-framed lobby glazing + structural piers (1:1 to side photo!)
        _zbox(bm, cx, cy, ang, side * 13.6, -0.60, 0.08, 3.10, 8.60, 1.25, 5)
        for wx_u in (11.2, 14.8):
            _zbox(bm, cx, cy, ang, side * wx_u, -1.24, 0.24, 2.75, 2.20, 0.08, 4)
            _zbox(bm, cx, cy, ang, side * wx_u, -1.28, 0.24, 2.75, 0.09, 0.14, 3)
        for px_u in (12.8, 17.2):
            _zbox(bm, cx, cy, ang, side * px_u, -2.55, 0.08, 3.08, 0.52, 0.52, 1)
        # Sleek stainless-steel sloped baluster handrails up BOTH flanks of the grand staircase!
        p_bot = (*_l2w(cx, cy, ang, side * 8.95, -9.80), 0.98 + 1.04)
        p_top = (*_l2w(cx, cy, ang, side * 8.95, -2.85), 3.48 + 1.04)
        add_cyl_along(bm, p_bot, p_top, 0.032, segs=8, mat_idx=7)
        for k_b in range(11):
            t_b = k_b / 10.0
            ly_b = -9.80 + t_b * 6.95
            zb_base = 0.98 + t_b * 2.50
            bx_w, by_w = _l2w(cx, cy, ang, side * 8.95, ly_b)
            add_cyl_along(bm, (bx_w, by_w, zb_base), (bx_w, by_w, zb_base + 1.04), 0.018, segs=6, mat_idx=7)
        # Continuous stainless-steel baluster railing along flanking 2F terrace outer edges (|lx|=8.95..17.85, ly=-2.80!)
        r_in = (*_l2w(cx, cy, ang, side * 8.95, -2.80), 3.48 + 1.04)
        r_out = (*_l2w(cx, cy, ang, side * 17.80, -2.80), 3.48 + 1.04)
        add_cyl_along(bm, r_in, r_out, 0.032, segs=8, mat_idx=7)
        for k_r in range(10):
            lx_r = side * (8.95 + k_r * (8.85 / 9.0))
            rx_w, ry_w = _l2w(cx, cy, ang, lx_r, -2.80)
            add_cyl_along(bm, (rx_w, ry_w, 3.48), (rx_w, ry_w, 3.48 + 1.04), 0.018, segs=6, mat_idx=7)
        # Slim modern dark-metal courtyard bollard lamp posts tucked cleanly on the lawn flank beside stair cheek wall (clear of side steps!)
        for ly_cl in (-8.8, -4.6):
            cx_l, cy_l = _l2w(cx, cy, ang, side * 13.6, ly_cl)
            add_cyl_along(bm, (cx_l, cy_l, 0.08), (cx_l, cy_l, 3.05), 0.045, segs=8, mat_idx=3)
            _zbox(bm, cx, cy, ang, side * 13.6, ly_cl, 2.98, 3.16, 0.28, 0.28, 3)

    # 3. Deeply recessed Grand Atrium Curtain Wall (21.2m wide, z=3.48..12.80m) with dense vertical fins & diagonal steel bracing!
    _zbox(bm, cx, cy, ang, 0.0, -0.35, 3.48, 12.80, 21.6, 0.18, 5)  # Solid backing carved cleanly by build_atrium.py
    _zbox(bm, cx, cy, ang, 0.0, -0.82, 3.48, 12.75, 21.2, 0.08, 4)  # Reflective curtain glazing
    for side in (-1.0, 1.0):
        _zbox(bm, cx, cy, ang, side * 10.85, -0.75, 3.48, 12.80, 0.75, 2.80, 1)
    for mx_a in (-10.4 + k * 1.04 for k in range(21)):
        is_maj = (abs(round(mx_a / 2.08) * 2.08 - mx_a) < 0.1)
        _zbox(bm, cx, cy, ang, mx_a, -0.86, 3.48, 12.75, 0.13 if is_maj else 0.06, 0.24 if is_maj else 0.14, 3)
    for mz_a in (3.54, 5.95, 6.95, 9.85, 12.68):
        _zbox(bm, cx, cy, ang, 0.0, -0.86, mz_a - 0.08, mz_a + 0.08, 21.4, 0.24, 3)

    # 4. Iconic Cantilevered Glass-and-Steel Grid Entrance Canopy projecting 3.4m forward (z=6.72..6.96m, ly=-0.85..-4.25m, 1:1 to side photo!)
    _zbox(bm, cx, cy, ang, 0.0, -2.55, 6.84, 6.92, 20.6, 3.40, 4)  # Translucent sky-tinted laminated canopy glass
    # Dark-steel perimeter fascia + crisp rectangular grid beams visible from below!
    _zbox(bm, cx, cy, ang, 0.0, -4.24, 6.72, 6.96, 20.8, 0.14, 3)
    for y_g in (-1.40, -2.10, -2.80, -3.50):
        _zbox(bm, cx, cy, ang, 0.0, y_g, 6.74, 6.86, 20.7, 0.08, 3)
    for x_g in (-10.3 + k * 1.47 for k in range(15)):
        _zbox(bm, cx, cy, ang, x_g, -2.55, 6.72, 6.90, 0.09, 3.42, 3)
    for lx_s in (-7.2, -2.4, 2.4, 7.2):
        _zbox(bm, cx, cy, ang, lx_s, -2.20, 6.68, 6.73, 0.72, 0.28, 6)

    facade_mats = [mats[k] for k in ("white_marble", "granite_grey", "paver_dark", "dark_metal",
                                     "arch_glass", "dark_interior", "corridor_led_warm", "steel_brushed")]
    if daytime:
        finish_bmesh_object(bm, "Zhimei_Louvered_Facade", facade_mats, col)
        _build_zhimei_shell(mats, col, cx, cy, ang)
        return

    # 3. Signature 32m wide white vertical-louvered cantilevered screen facade (z=8.60..19.55m)
    # Dark shadow backing + recessed ribbon glass behind fins
    _zbox(bm, cx, cy, ang, 0.0, -0.65, 9.05, 18.95, 31.2, 0.22, 5)
    _zbox(bm, cx, cy, ang, 0.0, -1.05, 9.10, 18.90, 31.0, 0.08, 4)
    # White marble cantilevered perimeter frame (top brow, bottom soffit, side cheek wings)
    _zbox(bm, cx, cy, ang, 0.0, -1.55, 18.88, 19.55, 32.2, 3.10, 0)
    _zbox(bm, cx, cy, ang, 0.0, -1.55, 8.58, 9.18, 32.2, 3.10, 0)
    for side in (-1.0, 1.0):
        _zbox(bm, cx, cy, ang, side * 15.80, -1.55, 8.58, 19.55, 0.62, 3.10, 0)
    # Crisp horizontal dark_metal tie-bars tucked behind the louver fins
    for tz in (12.40, 15.70):
        _zbox(bm, cx, cy, ang, 0.0, -1.65, tz - 0.08, tz + 0.08, 31.2, 0.20, 3)
    # White marble vertical louver fins every 0.90m across the 32m span!
    fin_x = -15.3
    while fin_x <= 15.301:
        _zbox(bm, cx, cy, ang, fin_x, -2.25, 9.14, 18.90, 0.14, 0.96, 0)
        fin_x += 0.90
    # Sleek protruding lower white fascia nameplate band for crisp 3D "至美楼" lettering
    _zbox(bm, cx, cy, ang, 0.0, -3.14, 8.62, 10.22, 10.6, 0.26, 0)
    finish_bmesh_object(bm, "Zhimei_Louvered_Facade", facade_mats, col)
    tx, ty = _l2w(cx, cy, ang, 0.0, -3.32)
    create_3d_text("Plaque_Zhimei", "至美楼", tx, ty, 9.42, 1.18, ang, mats["crimson_metal"], col, extrude=0.06)


def _pt_dist_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-8:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _pt_in_poly_margin(px, py, pts, margin=3.0):
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            xi = x1 + (py - y1) * (x2 - x1) / (y2 - y1 + 1e-12)
            if px < xi:
                inside = not inside
        if _pt_dist_seg(px, py, x1, y1, x2, y2) < margin:
            return False
    return inside


def _create_wavy_banner_quad(name, cx, cy, cz, width, height, rot_z, banner_mat, trim_mat, col, folds=3.5, amp=0.045, double_sided=True):
    """Creates a subdivided UV-mapped cloth banner facing local -Y with vertical sinusoidal folds & thin gold border trim."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    nx, ny = 28, 4
    hw, hh = width * 0.5, height * 0.5
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(rot_z, 4, "Z")

    def _wave_y(u, v):
        return amp * math.sin(u * folds * 2.0 * math.pi) * (0.35 + 0.65 * (1.0 - v))

    def _add_cloth_side(sign_y):
        grid = []
        for j in range(ny + 1):
            v = j / ny
            lz = -hh + v * height
            row = []
            for i in range(nx + 1):
                u = i / nx
                lx = -hw + u * width
                ly = sign_y * 0.012 + _wave_y(u, v)
                row.append(bm.verts.new(m @ Vector((lx, ly, lz))))
            grid.append(row)
        for j in range(ny):
            for i in range(nx):
                u0, u1 = i / nx, (i + 1) / nx
                v0, v1 = j / ny, (j + 1) / ny
                if sign_y < 0:
                    vs = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
                    uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                else:
                    vs = (grid[j][i + 1], grid[j][i], grid[j + 1][i], grid[j + 1][i + 1])
                    uvs = [(u1, v0), (u0, v0), (u0, v1), (u1, v1)]
                f = bm.faces.new(vs)
                f.material_index = 0
                f.smooth = True
                for loop, uv in zip(f.loops, uvs):
                    loop[uv_layer].uv = uv

    _add_cloth_side(-1.0)
    if double_sided:
        _add_cloth_side(1.0)

    # Thin gold border trim rails tracking the cloth wave along top/bottom + vertical end hems
    tb = 0.026
    td = 0.036
    for v_edge, z_off in ((0.0, -hh), (1.0, hh)):
        for i in range(nx):
            u0, u1 = i / nx, (i + 1) / nx
            um = 0.5 * (u0 + u1)
            lx = -hw + um * width
            ly = _wave_y(um, v_edge)
            seg_w = width / nx + 0.008
            wx, wy = _l2w(cx, cy, rot_z, lx, ly)
            add_box(bm, wx, wy, cz + z_off, seg_w, td, tb, mat_idx=1, rot_z=rot_z)
    for u_edge, lx in ((0.0, -hw), (1.0, hw)):
        for j in range(ny):
            v0, v1 = j / ny, (j + 1) / ny
            vm = 0.5 * (v0 + v1)
            ly = _wave_y(u_edge, vm)
            lz = -hh + vm * height
            seg_h = height / ny + 0.008
            wx, wy = _l2w(cx, cy, rot_z, lx, ly)
            add_box(bm, wx, wy, cz + lz, tb, td, seg_h, mat_idx=1, rot_z=rot_z)

    return finish_bmesh_object(bm, name, [banner_mat, trim_mat], col, recalc_normals=False)


def _build_teaching_rooftop_equipment(osm_data, mats, col, *, daytime):
    """Adds compact stairwell bulkheads, exhaust vents, HVAC condensers, and south-tilted
    solar PV panel arrays strictly INSIDE 至美楼 (789741119) and main teaching building roofs."""
    pv_mat = _get_or_make_simple_mat("solar_pv_panel", (0.022, 0.042, 0.095), rough=0.14, metal=0.32, coat=0.88, coat_rough=0.05, spec=0.65)
    # Mats: 0=granite_grey, 1=dark_metal, 2=dark_roof, 3=steel_brushed, 4=ac_white, 5=solar_pv_panel
    bm = bmesh.new()
    target_ids = {789741119, 1123911308, 1124148384, 1124148387, 1124148390, 1124148392}
    if daytime:
        target_ids.remove(789741119)  # Roof details are local to the stepped wings.
    tilt_rad = math.radians(26.0)
    ang = 0.153
    placed_pv = 0

    for b in osm_data.get("campusBuildings", []):
        bid = b["id"]
        if bid not in target_ids:
            continue
        # Low, uninterrupted decks on the two plaza wings (verified across all 4 Douyin aerials).
        if daytime and bid in PLAZA_WINGS:
            continue
        pts = poly_osm_to_bl(b["points"])
        if len(pts) < 3:
            continue
        floors = 5
        rz = floors * 3.8 + 0.08
        is_zhimei = (bid == 789741119)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        cx_b, cy_b = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))

        # Avoid corner where geom.py places its default corner skylight lantern (longest edge start)
        best_i, best_len = 0, 0.0
        n_p = len(pts)
        for ei in range(n_p):
            el = math.hypot(pts[(ei + 1) % n_p][0] - pts[ei][0], pts[(ei + 1) % n_p][1] - pts[ei][1])
            if el > best_len:
                best_len, best_i = el, ei
        sk_x, sk_y = pts[best_i]

        occupied = []

        def _spot_clear(wx, wy, rad_margin=3.0, self_r=3.2):
            if math.hypot(wx - sk_x, wy - sk_y) < 11.5:
                return False
            if not _pt_in_poly_margin(wx, wy, pts, rad_margin):
                return False
            for ox, oy, orad in occupied:
                if math.hypot(wx - ox, wy - oy) < (orad + self_r):
                    return False
            return True

        # 1. Compact stairwell bulkheads + exhaust vent clusters (2 on 至美楼, 1 on other main wings)
        want_bh = 2 if is_zhimei else 1
        got_bh = 0
        dx_span = max(xs) - min(xs)
        dy_span = max(ys) - min(ys)
        for fy_f in (-0.32, 0.28, -0.04, 0.08):
            for fx_f in (-0.30, 0.26, -0.05, 0.34, -0.34):
                if got_bh >= want_bh:
                    break
                wx = cx_b + fx_f * dx_span
                wy = cy_b + fy_f * dy_span
                corners_ok = all(_pt_in_poly_margin(*_l2w(wx, wy, ang, ox, oy), pts, 2.2) for ox, oy in ((-2.4, -2.0), (2.4, -2.0), (2.4, 2.0), (-2.4, 2.0)))
                if corners_ok and _spot_clear(wx, wy, 3.0, 5.2):
                    occupied.append((wx, wy, 5.2))
                    got_bh += 1
                    # Stairwell bulkhead core + overhanging dark_roof cap + louver door
                    _lbox(bm, wx, wy, ang, 0.0, 0.0, rz + 1.35, 4.2, 3.4, 2.70, 0)
                    _lbox(bm, wx, wy, ang, 0.0, 0.0, rz + 2.80, 4.56, 3.76, 0.20, 2)
                    _lbox(bm, wx, wy, ang, 0.0, -1.73, rz + 1.05, 1.05, 0.08, 2.05, 1)
                    _lbox(bm, wx, wy, ang, 1.45, -1.73, rz + 1.65, 0.90, 0.08, 0.72, 1)
                    # Adjacent rooftop exhaust vents & compact HVAC condenser
                    _lbox(bm, wx, wy, ang, -3.1, 0.4, rz + 0.52, 1.45, 0.95, 1.04, 4)
                    for vx_o in (-2.9, -3.8):
                        vx_w, vy_w = _l2w(wx, wy, ang, vx_o, -0.85)
                        _cyl(bm, vx_w, vy_w, rz + 0.55, 0.22, 0.22, 1.10, 10, 3)
                        _cyl(bm, vx_w, vy_w, rz + 1.16, 0.36, 0.14, 0.18, 10, 1)

        # 2. South-facing angled solar PV panel arrays (neat 3-module rows, 26° tilt facing South!)
        max_rows = 8 if is_zhimei else 5
        rows_placed = 0
        gx_step, gy_step = 7.6, 5.4
        wx_scan = min(xs) + 5.0
        while wx_scan <= max(xs) - 5.0 and rows_placed < max_rows:
            wy_scan = min(ys) + 4.5
            while wy_scan <= max(ys) - 4.5 and rows_placed < max_rows:
                # Verify all corners of the 5.8m x 1.6m PV row lie safely inside the roof polygon!
                ok_row = _spot_clear(wx_scan, wy_scan, 2.8, 3.2) and all(
                    _pt_in_poly_margin(*_l2w(wx_scan, wy_scan, ang, ox, oy), pts, 2.4)
                    for ox, oy in ((-3.0, -1.0), (3.0, -1.0), (3.0, 1.0), (-3.0, 1.0))
                )
                if ok_row:
                    occupied.append((wx_scan, wy_scan, 3.1))
                    rows_placed += 1
                    placed_pv += 1
                    # Rear & front galvanized steel A-frame legs + cross purlin rails
                    for lx_s in (-2.2, 0.0, 2.2):
                        _lbox(bm, wx_scan, wy_scan, ang, lx_s, 0.45, rz + 0.48, 0.07, 0.07, 0.96, 1)
                        _lbox(bm, wx_scan, wy_scan, ang, lx_s, -0.45, rz + 0.24, 0.07, 0.07, 0.48, 1)
                    _lbox(bm, wx_scan, wy_scan, ang, 0.0, 0.45, rz + 0.94, 5.6, 0.06, 0.06, 1)
                    _lbox(bm, wx_scan, wy_scan, ang, 0.0, -0.45, rz + 0.46, 5.6, 0.06, 0.06, 1)
                    # 3 tilted solar PV modules per row (dark_metal frame + glossy blue-black silicon panel!)
                    for m_i in (-1, 0, 1):
                        mx_l = m_i * 1.94
                        px_w, py_w = _l2w(wx_scan, wy_scan, ang, mx_l, 0.0)
                        base_m = Matrix.Translation((px_w, py_w, rz + 0.72)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(tilt_rad, 4, "X")
                        for mat_idx_p, dims in ((1, (1.84, 1.32, 0.055)), (5, (1.74, 1.22, 0.065))):
                            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=base_m @ Matrix.Diagonal((*dims, 1.0)))
                            vs = set(ret["verts"])
                            seen = set()
                            for v in vs:
                                for f in v.link_faces:
                                    if f not in seen:
                                        seen.add(f)
                                        if all(fv in vs for fv in f.verts):
                                            f.material_index = mat_idx_p
                wy_scan += gy_step
            wx_scan += gx_step

    if placed_pv > 0 or len(bm.verts) > 0:
        finish_bmesh_object(
            bm, "Teaching_Rooftop_Equipment",
            [mats["granite_grey"], mats["dark_metal"], mats["dark_roof"],
             mats["steel_brushed"], mats["ac_white"], pv_mat], col
        )
    else:
        bm.free()


def _build_colonnades_plaques_banners(osm_data, mats, col, *, daytime):
    bm_col = bmesh.new()
    # 0=granite_grey, 1=white_marble(columns), 2=paver_dark(plinths), 3=arch_glass, 4=dark_interior(NO white glow!),
    # 5=dark_metal, 6=corridor_led_warm, 7=granite_warm, 8=steel_brushed, 9=bronze_metal
    col_mats = [
        mats["granite_grey"], mats["white_marble"], mats["paver_dark"],
        mats["arch_glass"], mats["dark_interior"], mats["dark_metal"],
        mats["corridor_led_warm"], mats["granite_warm"], mats["steel_brushed"],
        mats["bronze_metal"],
    ]
    if daytime:
        col_mats.extend([
            _get_or_make_simple_mat("mingde_silver_panel", (0.37, 0.40, 0.43), rough=0.64),
            _get_or_make_simple_mat("mingde_grey_pier", (0.21, 0.23, 0.25), rough=0.66),
        ])
    landmarks = [
        ("Mingde", -44.4, -18.5, math.pi * 0.5 + 0.155, "明  德  楼", True, 4.38, 1.05),
        ("Lide", 52.8, 2.5, -math.pi * 0.5 + 0.153, "立  德  楼", True, 4.38, 1.05),
    ]
    if not daytime:
        landmarks.extend([
            ("Houde", 70.02, 79.02, -math.pi * 0.5 + 0.140, "厚  德  楼", True, 4.38, 1.05),
            ("Zhishan", 109.38, -112.59, 0.146, "至  善  楼", True, 4.38, 1.05),
            ("Zhizhen", -22.49, -119.34, math.pi * 0.5 + 0.152, "至  真  楼", True, 4.38, 1.05),
        ])
    else:
        # Flush 1F signage on 至善楼 centered cleanly on solid 1F stone lintel directly above the center doorway (u=13.8m on e11, ref_zhishan_0015/0039)!
        zs_tx, zs_ty = _l2w(95.10, -114.69, 0.146, 13.80, -0.10)
        zs_obj = create_3d_text("Plaque_Zhishan", "至  善  楼", zs_tx, zs_ty, 3.44, 0.68, 0.146, mats["crimson_metal"], col, extrude=0.032)
        zs_obj.data.space_character = 1.38

    for lname, x, y, r_z, txt, has_c, pz, tsz in landmarks:
        walk_in = daytime and lname == "Mingde"
        plaza_entry = daytime and lname in ("Mingde", "Lide")
        if has_c:
            # Photo-exact sleek flat cantilevered silver-grey dry-hung granite entrance portal (step_57_shot_4.png!)
            ws = 0.84 if lname == "Zhizhen" else 1.0
            if plaza_entry:
                # 1:1 to `step_16_shot_3.png`, `step_25.png`, `step_65_shot_2.png` & `douyin_collage.png`:
                # Continuous UNBROKEN flush 1F grey stone plinth (ly=-2.65) running across BOTH the wide open
                # North Courtyard portal (lx≈0, NO red sign!) AND the TRUE main entrance directly beneath Zone C's
                # 4-column x 3-row classroom windows (Mingde lx=-31.20, Lide lx=+35.11, WITH red calligraphy!).
                left, right = (-56.8, 15.4) if walk_in else (-11.55, 60.7)
                main_lx = -31.20 if walk_in else 35.11
                court_lo, court_hi = -6.4, 6.4
                main_lo, main_hi = main_lx - 8.2, main_lx + 8.2
                # Continuous 1F upper stone fascia lintel & coping running uninterrupted from North Tower to South Corner!
                tot_mid, tot_span = 0.5 * (left + right), right - left
                _zbox(bm_col, x, y, r_z, tot_mid, -1.25, 0.0, 0.36, tot_span, 3.05, 0)
                _zbox(bm_col, x, y, r_z, tot_mid, -1.32, 3.62, 4.58, tot_span, 2.72, 10)
                _zbox(bm_col, x, y, r_z, tot_mid, -1.32, 4.58, 4.66, tot_span + 0.08, 2.86, 11)
                # Crisp dry-hung stone ashlar joints along entire 72m 1F grey plinth fascia (step_16_shot_3.png!)
                n_joints = max(1, round(tot_span / 1.2))
                for j in range(1, n_joints):
                    _zbox(bm_col, x, y, r_z, left + j * tot_span / n_joints, -2.685, 3.64, 4.57, 0.012, 0.014, 11)
                for h_j in (3.94, 4.26):
                    _zbox(bm_col, x, y, r_z, tot_mid, -2.686, h_j - 0.006, h_j + 0.006, tot_span, 0.012, 11)
                # Solid flanking 1F grey stone piers outside the two wide portal openings (North Courtyard + Main Lobby)
                solid_spans = sorted([(left, min(court_lo, main_lo)), (min(court_hi, main_hi), max(court_lo, main_lo)), (max(court_hi, main_hi), right)])
                for sa, sb in solid_spans:
                    if sb - sa < 0.8:
                        continue
                    sm, sw = 0.5 * (sa + sb), sb - sa
                    # Recessed dark-aluminum-framed reflective glass windows along 1F stone plinth (strictly proud of stone face!)
                    _zbox(bm_col, x, y, r_z, sm, -2.52, 0.36, 3.62, sw, 0.20, 10)
                    n_win = max(1, int((sw - 1.2) / 3.4))
                    for kw in range(n_win):
                        wx_b = sa + 0.6 + (kw + 0.5) * ((sw - 1.2) / n_win)
                        _zbox(bm_col, x, y, r_z, wx_b, -2.635, 0.85, 3.15, 1.32, 0.04, 4)
                        _zbox(bm_col, x, y, r_z, wx_b, -2.670, 0.85, 3.15, 1.30, 0.025, 3)
                        for fx_w in (-0.64, 0.0, 0.64):
                            _zbox(bm_col, x, y, r_z, wx_b + fx_w, -2.688, 0.85, 3.15, 0.055, 0.055, 5)
                        for fz_w in (0.875, 2.38, 3.125):
                            _zbox(bm_col, x, y, r_z, wx_b, -2.688, fz_w - 0.03, fz_w + 0.03, 1.34, 0.055, 5)
                # 1. NORTH COURTYARD OPEN GATEWAY (lx in [-6.4..+6.4], NO red sign — preserves walk.js 100%!)
                for px_c in (-6.1, 6.1):
                    _zbox(bm_col, x, y, r_z, px_c, -2.42, 0.36, 3.62, 0.72, 0.72, 11)
                _zbox(bm_col, x, y, r_z, 0.0, -3.25, 0.0, 0.18, 13.6, 1.4, 0)
                for lx_dl in (-3.6, 0.0, 3.6):
                    _lbox(bm_col, x, y, r_z, lx_dl, -1.45, 3.60, 0.60, 0.32, 0.05, 6)
                # 2. TRUE MAIN ENTRANCE LOBBY directly under 4x3 Zone C windows (Mingde lx=-31.20, Lide lx=+35.11!)
                _zbox(bm_col, x, y, r_z, main_lx, -3.20, 0.0, 0.18, 17.6, 1.4, 0)
                _zbox(bm_col, x, y, r_z, main_lx, -1.65, 0.0, 0.36, 17.6, 3.6, 0)
                for px_m in (main_lx - 7.8, main_lx - 3.9, main_lx + 3.9, main_lx + 7.8):
                    _zbox(bm_col, x, y, r_z, px_m, -2.35, 0.36, 3.62, 0.68, 0.68, 11)
                # Recessed 4-bay dark-framed glazed entrance doors (matching douyin_collage.png & step_65_shot_2.png!)
                _zbox(bm_col, x, y, r_z, main_lx, -0.45, 0.36, 3.62, 15.2, 0.14, 4)
                _zbox(bm_col, x, y, r_z, main_lx, -0.68, 0.36, 3.62, 15.2, 0.08, 3)
                for mi_m in range(9):
                    mx_m = main_lx - 7.6 + mi_m * (15.2 / 8.0)
                    _zbox(bm_col, x, y, r_z, mx_m, -0.72, 0.36, 3.62, 0.085, 0.18, 5)
                for mz_m in (0.42, 2.52, 3.56):
                    _zbox(bm_col, x, y, r_z, main_lx, -0.72, mz_m - 0.045, mz_m + 0.045, 15.3, 0.18, 5)
                for hx_m in (-1.95, -1.65, -0.18, 0.18, 1.65, 1.95):
                    _zbox(bm_col, x, y, r_z, main_lx + hx_m, -0.82, 1.06, 1.68, 0.032, 0.032, 8)
                # True 1:12 smooth monolithic 1.28m-wide sloped concrete accessibility ramp (clear outside ly=-2.62 wall face -> ly=-3.90!)
                ramp_s = 1.0 if walk_in else -1.0
                r_hi = main_lx + ramp_s * 8.75   # meets top landing at z=0.36m
                r_lo = main_lx + ramp_s * 12.65  # meets ground entry apron at z=0.06m
                ly_in, ly_out = -2.62, -3.90
                # Top turning landing linking ramp top (ly=-2.62..-3.90, z=0.36) seamlessly into the z=0.36 main terrace!
                _zbox(bm_col, x, y, r_z, main_lx + ramp_s * 8.10, -3.26, 0.0, 0.36, 1.38, 1.30, 0)
                w_pts = [
                    (*_l2w(x, y, r_z, r_hi, ly_in),  0.00), (*_l2w(x, y, r_z, r_hi, ly_out), 0.00),
                    (*_l2w(x, y, r_z, r_lo, ly_out), 0.00), (*_l2w(x, y, r_z, r_lo, ly_in),  0.00),
                    (*_l2w(x, y, r_z, r_hi, ly_in),  0.36), (*_l2w(x, y, r_z, r_hi, ly_out), 0.36),
                    (*_l2w(x, y, r_z, r_lo, ly_out), 0.06), (*_l2w(x, y, r_z, r_lo, ly_in),  0.06),
                ]
                wv = [bm_col.verts.new(pt) for pt in w_pts]
                for face_idx in ((4, 5, 6, 7), (3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                    f_w = bm_col.faces.new([wv[fi] for fi in face_idx])
                    f_w.material_index = 0
                bmesh.ops.recalc_face_normals(bm_col, faces=list(bm_col.faces)[-6:])
                # Flush granite approach pad at ramp foot (clear of wall & open to plaza)
                _zbox(bm_col, x, y, r_z, r_lo + ramp_s * 0.90, -3.26, 0.0, 0.065, 1.85, 1.48, 0)
                # Sloped twin brushed-steel handrails on outer ramp edge (ly=-3.86) following exact ramp incline!
                p_hi_rail = (*_l2w(x, y, r_z, r_hi, -3.86), 0.36)
                p_lo_rail = (*_l2w(x, y, r_z, r_lo, -3.86), 0.06)
                for dz_hr, rad_hr in ((0.88, 0.024), (0.50, 0.016)):
                    add_cyl_along(bm_col, (p_hi_rail[0], p_hi_rail[1], p_hi_rail[2] + dz_hr),
                                  (p_lo_rail[0], p_lo_rail[1], p_lo_rail[2] + dz_hr), rad_hr, segs=10, mat_idx=8, smooth=True)
                for tf_p in (0.04, 0.50, 0.96):
                    px_r = r_hi + (r_lo - r_hi) * tf_p
                    zb_r = 0.36 - 0.30 * tf_p
                    _zbox(bm_col, x, y, r_z, px_r, -3.86, zb_r - 0.02, zb_r + 0.90, 0.042, 0.042, 8)
                for lx_dl in (-5.0, -1.6, 1.6, 5.0):
                    _lbox(bm_col, x, y, r_z, main_lx + lx_dl, -1.55, 3.60, 0.60, 0.32, 0.05, 6)
                # Flat light-grey courtyard bridge terrace deck + flush parapet (z=4.02..4.66m over 1124148388 / 1124148385)
                l_x0, l_x1 = (-8.8, 15.4) if walk_in else (-11.55, 12.71)
                l_mid, l_w = 0.5 * (l_x0 + l_x1), l_x1 - l_x0
                _zbox(bm_col, x, y, r_z, l_mid, 4.65, 3.86, 4.02, l_w, 9.10, 10)
                _zbox(bm_col, x, y, r_z, l_mid, 9.08, 4.02, 4.58, l_w, 0.24, 10)
                _zbox(bm_col, x, y, r_z, l_mid, 9.08, 4.58, 4.66, l_w + 0.04, 0.30, 11)
                for sx_p in (l_x0 + 0.12, l_x1 - 0.12):
                    _zbox(bm_col, x, y, r_z, sx_p, 4.65, 4.02, 4.58, 0.24, 9.10, 10)
                    _zbox(bm_col, x, y, r_z, sx_p, 4.65, 4.58, 4.66, 0.30, 9.14, 11)
                for j in range(1, 6):
                    _zbox(bm_col, x, y, r_z, l_x0 + j * l_w / 6.0, 4.65, 4.02, 4.04, 0.04, 8.70, 11)
                for ly_j in (2.4, 4.65, 6.9):
                    _zbox(bm_col, x, y, r_z, l_mid, ly_j, 4.02, 4.04, l_w - 0.4, 0.04, 11)
                if not walk_in:
                    # Lide 1F courtyard bridge (open pass-through portal at center, matching step_25.png!)
                    _zbox(bm_col, x, y, r_z, l_mid, 4.65, 0.0, 0.36, l_w, 9.10, 0)
                    _zbox(bm_col, x, y, r_z, l_mid, 4.65, 3.58, 3.86, l_w, 9.10, 10)
                    for x0_b, x1_b in ((l_x0, -6.0), (6.0, l_x1)):
                        _zbox(bm_col, x, y, r_z, 0.5 * (x0_b + x1_b), 9.05, 0.36, 3.58, x1_b - x0_b, 0.16, 0)
                    for sx_w in (l_x0 + 0.12, l_x1 - 0.12):
                        _zbox(bm_col, x, y, r_z, sx_w, 4.65, 0.36, 3.58, 0.24, 9.0, 0)
            else:
                _lbox(bm_col, x, y, r_z, 0.0, -2.0, 0.18, 17.8 * ws, 5.2, 0.36, 0)
                _lbox(bm_col, x, y, r_z, 0.0, -4.8, 0.09, 15.6 * ws, 1.1, 0.18, 0)
                piers = tuple(p * ws for p in (-7.6, -5.6, 5.6, 7.6))
                for px in piers:
                    _zbox(bm_col, x, y, r_z, px, -3.55, 0.36, 0.54, 1.08, 1.08, 2)
                    _zbox(bm_col, x, y, r_z, px, -3.55, 0.54, 3.62, 0.96, 0.96, 0)
                port_mat = 1 if (daytime and lname == "Houde") else 0
                _lbox(bm_col, x, y, r_z, 0.0, -2.15, 4.39, 18.4 * ws, 4.5, 1.54, port_mat)
                if daytime and lname == "Houde":
                    _lbox(bm_col, x, y, r_z, 0.0, -2.15, 5.20, 18.5 * ws, 4.6, 0.08, 1)
                    for fy_c in (-4.42, 0.10):
                        _lbox(bm_col, x, y, r_z, 0.0, fy_c, 5.28, 18.6 * ws, 0.14, 0.12, 0)
                    for fx_c in (-9.22 * ws, 9.22 * ws):
                        _lbox(bm_col, x, y, r_z, fx_c, -2.15, 5.28, 0.14, 4.6, 0.12, 0)
                    for jx_h in (-6.0, -2.0, 2.0, 6.0):
                        _lbox(bm_col, x, y, r_z, jx_h, -2.15, 5.25, 0.05, 4.3, 0.02, 0)
                else:
                    _lbox(bm_col, x, y, r_z, 0.0, -2.15, 5.22, 18.6 * ws, 4.7, 0.12, 5)
                for lx in (-4.2 * ws, 0.0, 4.2 * ws):
                    _lbox(bm_col, x, y, r_z, lx, -2.25, 3.60, 0.60, 0.32, 0.05, 6)
            # Crisp recessed dark-mullioned glazed lobby entrance wall behind the square piers
            lobby_w = 13.8 * ws
            if walk_in:
                # Preserves exact walk.js pass-through opening (lx=0, ly=-10..+9.1) & closes 32cm floor seam cleanly!
                _zbox(bm_col, x, y, r_z, 3.3, 4.65, 0, 0.36, 24.2, 9.1, 0)
                _zbox(bm_col, x, y, r_z, 3.3, 4.65, 3.58, 3.86, 24.2, 9.1, 1)
                for x0, x1 in ((-8.8, -4.2), (4.2, 15.4)):
                    for edge in (x0, x1):
                        _zbox(bm_col, x, y, r_z, edge, 9.05, 0.36, 3.58, 0.18, 0.3, 0)
                    _zbox(bm_col, x, y, r_z, (x0+x1)/2, 9.05, 0.36, 3.58, x1-x0, 0.08, 3)
                    for j in range(1, round((x1-x0)/1.7)):
                        _zbox(bm_col, x, y, r_z, x0+j*1.7, 9.05, 0.36, 3.58, 0.06, 0.14, 5)
                for x0, x1 in ((-8.8, -6.5), (6.5, 15.4)):
                    _zbox(bm_col, x, y, r_z, (x0+x1)/2, 0.38, 0.36, 3.58, x1-x0, 0.2, 0)
                for lx in (-5.2, 0, 5.2, 10.4):
                    _lbox(bm_col, x, y, r_z, lx, 4.6, 3.55, 0.28, 2.4, 0.05, 6)
                tsz, txt = 1.24, "明   德   楼"
            elif plaza_entry:
                # Lide: open courtyard portal above; true main entrance already built at lx=+35.11!
                tsz, txt = 1.24, "立   德   楼"
            elif daytime and lname == "Houde":
                # Open light-filled recessed cream-stone entrance vestibule behind Houde's portico glass
                _lbox(bm_col, x, y, r_z, 0.0, 3.20, 2.00, lobby_w, 0.18, 3.30, 1)
                _lbox(bm_col, x, y, r_z, 0.0, 1.50, 0.38, lobby_w, 3.40, 0.08, 0)
                _lbox(bm_col, x, y, r_z, 0.0, 1.50, 3.52, lobby_w, 3.40, 0.10, 1)
                for s_hv in (-1.0, 1.0):
                    _lbox(bm_col, x, y, r_z, s_hv * (lobby_w * 0.5), 1.50, 2.00, 0.18, 3.40, 3.30, 1)
                _lbox(bm_col, x, y, r_z, 0.0, -0.35, 2.00, lobby_w, 0.06, 3.30, 3)
                hd_lx, hd_ly = _l2w(x, y, r_z, 0.0, 1.35)
                ld_h = bpy.data.lights.new("Light_Campus_HoudeVestibule", type="AREA")
                ld_h.shape = "RECTANGLE"; ld_h.size = 10.5; ld_h.size_y = 2.6; ld_h.energy = 680.0; ld_h.color = (1.0, 0.95, 0.88)
                lo_h = bpy.data.objects.new("Light_Campus_HoudeVestibule", ld_h)
                lo_h.location = Vector((hd_lx, hd_ly, 3.38)); lo_h.visible_glossy = False
                col.objects.link(lo_h)
            else:
                _lbox(bm_col, x, y, r_z, 0.0, -0.06, 2.00, lobby_w, 0.14, 3.30, 4)
                _lbox(bm_col, x, y, r_z, 0.0, -0.35, 2.00, lobby_w, 0.08, 3.30, 3)
            if not plaza_entry:
                for m_i in range(9):
                    mx_d = -lobby_w * 0.5 + m_i * (lobby_w / 8.0)
                    _lbox(bm_col, x, y, r_z, mx_d, -0.39, 2.00, 0.085, 0.18, 3.32, 5)
                for mz_d in (0.40, 2.55, 3.56):
                    _lbox(bm_col, x, y, r_z, 0.0, -0.39, mz_d, lobby_w + 0.08, 0.18, 0.10, 5)
                for hx_d in (-0.28, 0.28):
                    _lbox(bm_col, x, y, r_z, hx_d, -0.50, 1.38, 0.032, 0.032, 0.62, 8)
                    for hz_s in (1.14, 1.62):
                        _lbox(bm_col, x, y, r_z, hx_d, -0.44, hz_s, 0.024, 0.11, 0.024, 8)
            # Real 3D beveled crimson calligraphy:
            # For 明德楼 & 立德楼 in daytime, mount DIRECTLY under the 4-column x 3-row Zone C facade (NOT the empty courtyard)!
            sign_lx = (-31.20 if walk_in else 35.11) if plaza_entry else 0.0
            sign_ly = -2.74 if plaza_entry else -4.44
            tx, ty = _l2w(x, y, r_z, sign_lx, sign_ly)
            is_houde = daytime and lname == "Houde"
            lettering = (_get_or_make_simple_mat("mingde_enamel", (0.48, 0.022, 0.032), rough=0.32, metal=0.25)
                         if plaza_entry else mats["crimson_metal"])
            t_obj = create_3d_text(f"Plaque_{lname}", txt, tx, ty, 4.12 if plaza_entry else (4.42 if is_houde else pz),
                                   1.62 if plaza_entry else (1.72 if is_houde else tsz), r_z, lettering, col,
                                   extrude=0.052 if (is_houde or plaza_entry) else 0.040)
            t_obj.data.space_character = 1.56 if plaza_entry else (1.38 if is_houde else 1.20)
            t_obj.data.bevel_depth = 0.012 if (is_houde or plaza_entry) else 0.008

    # Paved granite entrance aprons connecting 明德楼 (both courtyard & real main lobby), 立德楼 (both), & 厚德楼 straight to plaza walkways!
    md_x, md_y, md_r = -44.4, -18.5, math.pi * 0.5 + 0.155
    ld_x, ld_y, ld_r = 52.8, 2.5, -math.pi * 0.5 + 0.153
    bm_ap = bmesh.new()
    # Mats: 0=paver_plaza, 1=granite_grey
    # Mingde North Courtyard portal apron (preserves walk.js!) + TRUE South-Center main entrance plaza apron (lx=-31.20)
    for ap_lx, ap_w in ((0.0, 14.4), (-31.20, 17.2)):
        _zbox(bm_ap, md_x, md_y, md_r, ap_lx, -9.2, 0.015, 0.062, ap_w, 12.6, 0)
        for side_x in (-ap_w * 0.5 - 0.14, ap_w * 0.5 + 0.14):
            _zbox(bm_ap, md_x, md_y, md_r, ap_lx + side_x, -9.2, 0.015, 0.115, 0.28, 12.4, 1)
    if daytime:
        # Lide North Courtyard portal apron (lx=0) + TRUE South-Center main entrance plaza apron (lx=+35.11, matching step_25.png!)
        for ap_lx, ap_w in ((0.0, 14.4), (35.11, 17.6)):
            _zbox(bm_ap, ld_x, ld_y, ld_r, ap_lx, -9.2, 0.015, 0.062, ap_w, 12.6, 0)
            for side_x in (-ap_w * 0.5 - 0.14, ap_w * 0.5 + 0.14):
                _zbox(bm_ap, ld_x, ld_y, ld_r, ap_lx + side_x, -9.2, 0.015, 0.115, 0.28, 12.4, 1)
        # Wide paved cross-axis plazas bridging E/W promenade gap (ly=67.2) cleanly into Mingde & Lide main entrances!
        for side_p in (-1.0, 1.0):
            _zbox(bm_ap, PLAZA_OX, PLAZA_OY, PLAZA_ANG, side_p * 33.0, 67.2, 0.015, 0.068, 20.0, 13.4, 0)
    # 厚德楼（A3）west portico promenade + 4 cantilevered square pale-stone lakeside tree planters strictly in open Xuehai water (`step_57_shot_4.png`!)
    hd_x, hd_y, hd_r = 70.02, 79.02, -math.pi * 0.5 + 0.140
    _zbox(bm_ap, hd_x, hd_y, hd_r, 0.0, -9.8, 0.015, 0.062, 15.4, 9.6, 0)
    for side_x in (-7.84, 7.84):
        _zbox(bm_ap, hd_x, hd_y, hd_r, side_x, -9.8, 0.015, 0.115, 0.28, 9.6, 1)
    for pl_u in (-11.6, -5.4, 7.6, 13.6):
        _zbox(bm_ap, hd_x, hd_y, hd_r, pl_u, -14.2, -0.35, 0.46, 2.35, 2.35, 1)
        _zbox(bm_ap, hd_x, hd_y, hd_r, pl_u, -14.2, 0.46, 0.53, 2.50, 2.50, 0)
        _zbox(bm_ap, hd_x, hd_y, hd_r, pl_u, -14.2, 0.42, 0.535, 1.72, 1.72, 1)
    finish_bmesh_object(bm_ap, "Mingde_Entrance_Apron", [mats["paver_plaza"], mats["granite_grey"]], col)

    # Real aerials (BV17841137KZ step_12 / step_25_shot_6 / step_57_shot_5) confirm there are NO elevated
    # skybridges between 明德楼↔至真楼 or 立德楼↔至善楼 — removing phantom spans that ended in midair.
    finish_bmesh_object(bm_col, "Campus_Entrance_Colonnades", col_mats, col)

    # Photo-exact blue-bordered hardscape inner activity courtyards inside 明德楼 & 立德楼 (step_16_shot_3.png & step_25.png!)
    if daytime:
        bm_ct = bmesh.new()
        m_ochre = _get_or_make_simple_mat("court_inner_ochre", (0.44, 0.30, 0.17), rough=0.84)
        m_blue_b = _get_or_make_simple_mat("court_inner_blue", (0.11, 0.34, 0.62), rough=0.68)
        m_white_l = _get_or_make_simple_mat("court_inner_line", (0.86, 0.86, 0.84), rough=0.72)
        m_yel_l = _get_or_make_simple_mat("court_inner_yellow", (0.78, 0.62, 0.16), rough=0.72)
        # Mats: 0=paver_plaza(walkway apron), 1=court_inner_blue(perimeter track), 2=court_inner_ochre(inner court),
        #       3=court_inner_line, 4=granite_grey(stage), 5=court_inner_yellow(outer track trim per 00:20!)
        # South courtyard bounds strictly clear of SE/SW 1F annexes 1124148386 (x>=90.46) & 1124148389 (x<=-71.46)!
        inner_courts = (
            (-67.88, -18.83, 0.155, 25.0, 21.0,  1.0),  # 明德楼 North U-court (step_57_shot_1.png 00:20)
            ( 75.77,   5.46, 0.153, 25.0, 21.0, -1.0),  # 立德楼 North U-court (mirror twin)
            ( 81.20, -30.30, 0.153, 20.0, 21.0, -1.0),  # 立德楼 South U-court (clear of 1124148386!)
            (-62.10, -54.50, 0.155, 20.0, 21.0,  1.0),  # 明德楼 South U-court (clear of 1124148389!)
        )
        for icx, icy, iang, cw, cd, stage_side in inner_courts:
            # Z-steps >= 20mm so 14-bit Draco quantization (~9mm) NEVER collapses ochre court onto blue perimeter lane!
            _zbox(bm_ct, icx, icy, iang, 0.0, 0.0, 0.02, 0.056, cw, cd, 0)
            bw, bd = cw - 3.0, cd - 3.0
            _zbox(bm_ct, icx, icy, iang, 0.0, 0.0, 0.04, 0.072, bw, bd, 1)
            for sy_y in (-bd * 0.5, bd * 0.5):
                _zbox(bm_ct, icx, icy, iang, 0.0, sy_y, 0.074, 0.086, bw + 0.16, 0.16, 5)
            for sx_y in (-bw * 0.5, bw * 0.5):
                _zbox(bm_ct, icx, icy, iang, sx_y, 0.0, 0.074, 0.086, 0.16, bd + 0.16, 5)
            iw, idp = bw - 2.6, bd - 2.6
            _zbox(bm_ct, icx, icy, iang, 0.0, 0.0, 0.06, 0.096, iw, idp, 2)
            for sy_l in (-idp * 0.5, idp * 0.5):
                _zbox(bm_ct, icx, icy, iang, 0.0, sy_l, 0.096, 0.108, iw + 0.12, 0.13, 3)
            for sx_l in (-iw * 0.5, iw * 0.5):
                _zbox(bm_ct, icx, icy, iang, sx_l, 0.0, 0.096, 0.108, 0.13, idp + 0.12, 3)
            st_x = stage_side * (iw * 0.5 - 1.30)
            _zbox(bm_ct, icx, icy, iang, st_x, 0.0, 0.06, 0.36, 2.40, 6.40, 4)
            _zbox(bm_ct, icx, icy, iang, st_x - stage_side * 1.40, 0.0, 0.06, 0.22, 0.45, 3.40, 0)
        # 厚德楼 A3 inner U-courtyard hardscape stone deck (behind 1123911309, matching step_57_shot_4.png 00:35!)
        _zbox(bm_ct, 95.8, 82.4, 0.132, 0.0, 0.0, 0.02, 0.060, 23.0, 21.8, 0)
        _zbox(bm_ct, 95.8, 82.4, 0.132, 0.0, 0.0, 0.055, 0.072, 16.4, 15.2, 4)
        finish_bmesh_object(bm_ct, "Teaching_Inner_Hardscape_Courts",
                            [mats["paver_plaza"], m_blue_b, m_ochre, m_white_l, mats["granite_grey"], m_yel_l], col)

    # Banner_Mingde / Banner_Lide: real daytime references (step_16_shot_3, step_25, step_65_shot_2, douyin_collage)
    # have NO horizontal banners over the 1F stone plinth — emit only in non-daytime legacy mode!
    def _bay_mount(bid, edge_idx, bay_idx, norm_out=0.18):
        for b in osm_data.get("campusBuildings", []):
            if b["id"] == bid:
                pts = poly_osm_to_bl(b["points"])
                area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
                if area2 < 0:
                    pts = list(reversed(pts))
                x1, y1 = pts[edge_idx]
                x2, y2 = pts[(edge_idx + 1) % len(pts)]
                el = math.hypot(x2 - x1, y2 - y1)
                ux, uy = (x2 - x1) / el, (y2 - y1) / el
                nx, ny = (y2 - y1) / el, -(x2 - x1) / el
                nb = max(2, int((el - 2.4) / 4.2))
                st = (el - 2.4) / nb
                dc = 1.2 + (bay_idx + 0.5) * st
                return (x1 + ux * dc + nx * norm_out, y1 + uy * dc + ny * norm_out, math.atan2(uy, ux), st - 0.56)
        return None

    if not daytime:
        m_info = _bay_mount(1124148387, 16, 2, norm_out=0.18)
        if m_info:
            bx_m, by_m, rot_m, clear_w = m_info
            bw_m = min(4.18, max(3.2, clear_w - 0.16))
            _create_wavy_banner_quad("Banner_Mingde", bx_m, by_m, 4.72, bw_m, 0.78, rot_m, mats["sign_banner_mingde"], mats["gold_metal"], col, folds=3.5, amp=0.045, double_sided=True)
        else:
            _create_wavy_banner_quad("Banner_Mingde", -41.91, -35.70, 4.72, 4.18, 0.78, math.pi * 0.5 + 0.155, mats["sign_banner_mingde"], mats["gold_metal"], col, folds=3.5, amp=0.045, double_sided=True)
        l_info = _bay_mount(1124148384, 7, 2, norm_out=0.18)
        if l_info:
            bx_l, by_l, rot_l, _ = l_info
            _create_wavy_banner_quad("Banner_Lide", bx_l, by_l, 4.65, 16.0, 1.45, rot_l, mats["sign_banner_lide"], mats["gold_metal"], col, folds=4.0, amp=0.055, double_sided=True)
        else:
            create_image_quad("Banner_Lide", 55.6, -24.0, 4.6, 16.0, 1.65, -math.pi * 0.5 + 0.153, mats["sign_banner_lide"], col, double_sided=True)
    # Real aerial `step_57_shot_2.png` confirms East Grandstand's rear wall facing basketball courts is clean white stucco with windows (NO red banner on back)!
    # Mount Banner_Sports cleanly facing the running track along the front concourse parapet (u=25.25, +X)!
    sp_bx, sp_by = _l2w(155.0, -52.0, 0.14, 25.26, 0.0)
    create_image_quad("Banner_Sports", sp_bx, sp_by, 1.05, 16.0, 1.15, math.pi * 0.5 + 0.140, mats["sign_banner_sports"], col, double_sided=True)


def _build_corner_stair_crest_plaques(osm_data, mats, col, *, daytime):
    """Mounts crisp 1.5m x 1.5m square crimson-bordered white-marble school-crest emblem plaques
    high near the top of flanking corner stair tower gables on 明德楼, 立德楼, 厚德楼, 至善楼, and 至真楼."""
    bm = bmesh.new()
    # Mats: 0=crimson_metal, 1=white_marble, 2=gold_metal
    target_ids = {1124148387, 1124148384, 1123911308, 1124148392, 1124148390}

    def _emit_crest_plaque(px, py, pz, ang, nx, ny, ux, uy, proud_base=0.055):
        # Solid crimson backing plate sealing flush to wall/parapet/cornice
        add_box(bm, px + nx * (proud_base - 0.015), py + ny * (proud_base - 0.015), pz, 1.50, 0.11, 1.50, mat_idx=0, rot_z=ang)
        # Recessed white_marble emblem face (1.28m x 1.28m)
        add_box(bm, px + nx * (proud_base + 0.042), py + ny * (proud_base + 0.042), pz, 1.28, 0.028, 1.28, mat_idx=1, rot_z=ang)
        # Proud crimson_metal outer border frame rails (1.50m x 1.50m)
        bt = 0.11
        for dz in (-0.75 + bt * 0.5, 0.75 - bt * 0.5):
            add_box(bm, px + nx * (proud_base + 0.068), py + ny * (proud_base + 0.068), pz + dz, 1.52, 0.055, bt, mat_idx=0, rot_z=ang)
        for du in (-0.75 + bt * 0.5, 0.75 - bt * 0.5):
            add_box(bm, px + ux * du + nx * (proud_base + 0.068), py + uy * du + ny * (proud_base + 0.068), pz, bt, 0.055, 1.52, mat_idx=0, rot_z=ang)
        # Thin gold_metal inner trim pinstripe around marble emblem panel
        for dz in (-0.61, 0.61):
            add_box(bm, px + nx * (proud_base + 0.060), py + ny * (proud_base + 0.060), pz + dz, 1.25, 0.022, 0.032, mat_idx=2, rot_z=ang)
        for du in (-0.61, 0.61):
            add_box(bm, px + ux * du + nx * (proud_base + 0.060), py + uy * du + ny * (proud_base + 0.060), pz, 0.032, 0.022, 1.25, mat_idx=2, rot_z=ang)
        # Raised stylized crimson school-crest emblem (outer octagon/circle ring + inner book/flame vertical bars + gold center boss)
        em_n = proud_base + 0.062
        segs = 16
        r_ring = 0.44
        for k in range(segs):
            a0 = 2.0 * math.pi * k / segs
            a1 = 2.0 * math.pi * (k + 1) / segs
            p0 = (px + ux * (math.cos(a0) * r_ring) + nx * em_n, py + uy * (math.cos(a0) * r_ring) + ny * em_n, pz + math.sin(a0) * r_ring)
            p1 = (px + ux * (math.cos(a1) * r_ring) + nx * em_n, py + uy * (math.cos(a1) * r_ring) + ny * em_n, pz + math.sin(a1) * r_ring)
            add_cyl_along(bm, p0, p1, 0.032, segs=6, mat_idx=0, smooth=True)
        # Crisp open-book / crest bar motif inside ring
        add_box(bm, px + nx * em_n, py + ny * em_n, pz - 0.11, 0.46, 0.032, 0.12, mat_idx=0, rot_z=ang)
        add_box(bm, px + nx * em_n, py + ny * em_n, pz + 0.10, 0.11, 0.032, 0.34, mat_idx=0, rot_z=ang)
        for du_w in (-0.17, 0.17):
            add_box(bm, px + ux * du_w + nx * em_n, py + uy * du_w + ny * em_n, pz + 0.05, 0.14, 0.028, 0.20, mat_idx=0, rot_z=ang)
        add_box(bm, px + nx * (em_n + 0.015), py + ny * (em_n + 0.015), pz + 0.24, 0.11, 0.028, 0.11, mat_idx=2, rot_z=ang)

    count = 0
    for b in osm_data.get("campusBuildings", []):
        bid = b["id"]
        if bid not in target_ids:
            continue
        pts = poly_osm_to_bl(b["points"])
        area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        if area2 < 0:
            pts = list(reversed(pts))
        floors = 5
        total_h = floors * 3.8
        cx_b, cy_b = poly_center(pts)
        n = len(pts)

        if bid == 1124148392:
            # 至善楼: ONLY single authentic red school crest on NW stair-tower face e1 (verified in step_57_shot_1 & step_65_shot_1!)
            zh_mounts = [(1, 0.5, 0.36, 0.08)] if daytime else [(1, 0.5, 0.36, 0.08), (11, 0.12, 0.50, 0.15), (11, 0.88, 0.50, 0.15), (12, 0.14, 0.50, 0.15), (13, 0.09, 0.50, 0.15)]
            for ei, frac, dz, pbase in zh_mounts:
                if ei >= n:
                    continue
                x1, y1 = pts[ei]
                x2, y2 = pts[(ei + 1) % n]
                el = math.hypot(x2 - x1, y2 - y1)
                ux, uy = (x2 - x1) / el, (y2 - y1) / el
                nx, ny = (y2 - y1) / el, -(x2 - x1) / el
                ang = math.atan2(uy, ux)
                dc = frac * el
                _emit_crest_plaque(x1 + ux * dc, y1 + uy * dc, total_h + dz, ang, nx, ny, ux, uy, proud_base=pbase)
                count += 1
        elif bid == 1124148390:
            # 至真楼: mount high on NE stair-tower south return face e10 upper parapet band (ref_zhizhen_0015 / 0017 / 0039)
            for ei, frac, dz, pbase in ((10, 0.80, 1.45, 0.10),):
                if ei >= n:
                    continue
                x1, y1 = pts[ei]
                x2, y2 = pts[(ei + 1) % n]
                el = math.hypot(x2 - x1, y2 - y1)
                ux, uy = (x2 - x1) / el, (y2 - y1) / el
                nx, ny = (y2 - y1) / el, -(x2 - x1) / el
                ang = math.atan2(uy, ux)
                dc = frac * el
                _emit_crest_plaque(x1 + ux * dc, y1 + uy * dc, total_h + dz, ang, nx, ny, ux, uy, proud_base=pbase)
                count += 1
        elif daytime and bid in (1124148384, 1124148387):
            # Photo-verified (step_57_shot_1.png 00:20 & step_25.png 00:23): red school crest sits high on the
            # INNER COURTYARD RETURN wall of the NE/NW stair tower (NOT the front plaza face or rear SE/SW faces!).
            mounts = ((2, 0.22, 0.55, 0.10),) if bid == 1124148384 else ((21, 0.78, 0.55, 0.10),)
            for ei, frac, dz, pbase in mounts:
                if ei >= n:
                    continue
                x1, y1 = pts[ei]
                x2, y2 = pts[(ei + 1) % n]
                el = math.hypot(x2 - x1, y2 - y1)
                ux, uy = (x2 - x1) / el, (y2 - y1) / el
                nx, ny = (y2 - y1) / el, -(x2 - x1) / el
                ang = math.atan2(uy, ux)
                dc = frac * el
                _emit_crest_plaque(x1 + ux * dc, y1 + uy * dc, total_h + dz, ang, nx, ny, ux, uy, proud_base=pbase)
                count += 1
        elif daytime and bid == 1123911308:
            # Verified in step_57_shot_4.png (00:35 / 00:37): Houde SW tower west face has NO red crest plaque.
            continue
        else:
            for ei in range(n):
                x1, y1 = pts[ei]
                x2, y2 = pts[(ei + 1) % n]
                el = math.hypot(x2 - x1, y2 - y1)
                if daytime and bid in PLAZA_WINGS and ei in PLAZA_WINGS[bid]:
                    continue
                if not (10.5 <= el < 18.0):
                    continue
                ux, uy = (x2 - x1) / el, (y2 - y1) / el
                nx, ny = (y2 - y1) / el, -(x2 - x1) / el
                mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
                if (mx - cx_b) * nx + (my - cy_b) * ny < 22.0:
                    continue
                ang = math.atan2(uy, ux)
                _emit_crest_plaque(mx, my, total_h + 0.36, ang, nx, ny, ux, uy, proud_base=0.06)
                count += 1

    finish_bmesh_object(bm, "Campus_StairTower_Crest_Plaques", [mats["crimson_metal"], mats["white_marble"], mats["gold_metal"]], col)
    return count


def _add_detailed_bicycle(bm, cx, cy, z_ground, yaw, frame_mat_idx):
    """Low-poly shared campus bicycle (hollow spoked-rim wheels, diamond frame, handlebars, basket, saddle, rear rack).
    Mat indices: 0=steel_brushed, 1=tire_rubber, 2=saddle_dark, 3=blue, 4=yellow, 5=silver."""
    xf = Matrix.Translation((cx, cy, z_ground)) @ Matrix.Rotation(yaw, 4, "Z")

    def _p(lx, ly, lz):
        return xf @ Vector((lx, ly, lz))

    r_w = 0.32
    x_r, x_f = -0.52, 0.52
    # Hollow 12-segment spoked-rim wheels (rubber tire ring + 6 crossed radial brushed-steel spokes + hub axle)
    segs = 12
    for xw in (x_r, x_f):
        for k in range(segs):
            a0 = 2.0 * math.pi * k / segs
            a1 = 2.0 * math.pi * (k + 1) / segs
            p0 = _p(xw + math.cos(a0) * r_w, 0.0, r_w + math.sin(a0) * r_w)
            p1 = _p(xw + math.cos(a1) * r_w, 0.0, r_w + math.sin(a1) * r_w)
            add_cyl_along(bm, p0, p1, 0.022, segs=6, mat_idx=1, smooth=True)
            if k % 2 == 0:
                sp_end = _p(xw + math.cos(a0) * (r_w - 0.022), 0.0, r_w + math.sin(a0) * (r_w - 0.022))
                add_cyl_along(bm, _p(xw, 0.0, r_w), sp_end, 0.005, segs=4, mat_idx=0, smooth=False)
        add_cyl_along(bm, _p(xw, -0.055, r_w), _p(xw, 0.055, r_w), 0.018, segs=6, mat_idx=0, smooth=True)

    # Diamond tubular frame (rear stays, seat tube, down tube, top tube, head tube, front fork legs)
    bb = _p(-0.10, 0.0, 0.28)
    seat_top = _p(-0.24, 0.0, 0.72)
    head_bot = _p(0.36, 0.0, 0.63)
    head_top = _p(0.31, 0.0, 0.78)
    stem_top = _p(0.28, 0.0, 0.96)
    for a, b, rad in (
        (bb, seat_top, 0.017), (bb, head_bot, 0.019), (seat_top, head_top, 0.016),
        (head_bot, head_top, 0.020), (head_top, stem_top, 0.014),
    ):
        add_cyl_along(bm, a, b, rad, segs=6, mat_idx=frame_mat_idx, smooth=True)
    for sy in (-0.048, 0.048):
        add_cyl_along(bm, bb, _p(x_r, sy, r_w), 0.011, segs=5, mat_idx=frame_mat_idx, smooth=True)
        add_cyl_along(bm, seat_top, _p(x_r, sy, r_w), 0.010, segs=5, mat_idx=frame_mat_idx, smooth=True)
        add_cyl_along(bm, head_bot, _p(x_f, sy, r_w), 0.012, segs=5, mat_idx=frame_mat_idx, smooth=True)

    # Seatpost + dark saddle
    add_cyl_along(bm, seat_top, _p(-0.28, 0.0, 0.87), 0.012, segs=6, mat_idx=0, smooth=True)
    ret_s = bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((-0.30, 0.0, 0.89)) @ Matrix.Diagonal((0.24, 0.14, 0.05, 1.0)))
    svs = set(ret_s["verts"])
    for f in bm.faces:
        if all(v in svs for v in f.verts):
            f.material_index = 2

    # Swept handlebars + dark rubber grips
    add_cyl_along(bm, _p(0.28, -0.26, 0.96), _p(0.28, 0.26, 0.96), 0.012, segs=6, mat_idx=0, smooth=True)
    for sgn in (-1.0, 1.0):
        add_cyl_along(bm, _p(0.28, sgn * 0.26, 0.96), _p(0.22, sgn * 0.30, 0.95), 0.016, segs=6, mat_idx=2, smooth=True)

    # Front shared-bike basket frame (wireframe rim + bottom tray)
    b_c = (0.45, 0.0, 0.82)
    b_bot = (0.45, 0.0, 0.68)
    for dx_b, dy_b in ((-0.11, -0.14), (0.11, -0.14), (0.11, 0.14), (-0.11, 0.14)):
        add_cyl_along(bm, _p(b_bot[0] + dx_b * 0.85, b_bot[1] + dy_b * 0.85, b_bot[2]),
                      _p(b_c[0] + dx_b, b_c[1] + dy_b, b_c[2]), 0.006, segs=4, mat_idx=0, smooth=False)
    for (x0, y0), (x1, y1) in (((-0.11, -0.14), (0.11, -0.14)), ((0.11, -0.14), (0.11, 0.14)), ((0.11, 0.14), (-0.11, 0.14)), ((-0.11, 0.14), (-0.11, -0.14))):
        add_cyl_along(bm, _p(b_c[0] + x0, b_c[1] + y0, b_c[2]), _p(b_c[0] + x1, b_c[1] + y1, b_c[2]), 0.008, segs=4, mat_idx=0, smooth=False)
    ret_b = bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation(b_bot) @ Matrix.Diagonal((0.19, 0.24, 0.018, 1.0)))
    bvs = set(ret_b["verts"])
    for f in bm.faces:
        if all(v in bvs for v in f.verts):
            f.material_index = 2

    # Rear luggage rack
    for sy in (-0.065, 0.065):
        add_cyl_along(bm, _p(-0.62, sy, 0.68), _p(-0.30, sy, 0.68), 0.008, segs=4, mat_idx=0, smooth=False)
        add_cyl_along(bm, _p(-0.56, sy, 0.68), _p(x_r, sy, r_w), 0.007, segs=4, mat_idx=0, smooth=False)
    add_cyl_along(bm, _p(-0.62, -0.065, 0.68), _p(-0.62, 0.065, 0.68), 0.008, segs=4, mat_idx=0, smooth=False)


def _build_campus_bike_racks(mats, col):
    """Builds 5 hardscape bicycle rack aprons with galvanized steel wheel-slot racks & 28 realistic campus bicycles."""
    bm_pad = bmesh.new()   # 0=paver_dark, 1=granite_grey
    bm_bk = bmesh.new()    # 0=steel_brushed, 1=tire_rubber, 2=saddle_dark, 3=blue, 4=yellow, 5=silver
    m_tire = _get_or_make_simple_mat("bike_tire_rubber", (0.04, 0.04, 0.045), rough=0.88, metal=0.02, spec=0.18)
    m_sad = _get_or_make_simple_mat("bike_saddle_dark", (0.07, 0.06, 0.06), rough=0.72, metal=0.05, spec=0.22)
    m_blue = _get_or_make_simple_mat("bike_blue_shared", (0.14, 0.40, 0.72), rough=0.26, metal=0.38, coat=0.65, coat_rough=0.12)
    m_yel = _get_or_make_simple_mat("bike_yellow_shared", (0.80, 0.58, 0.14), rough=0.28, metal=0.28, coat=0.58, coat_rough=0.14)
    m_sil = _get_or_make_simple_mat("bike_silver_frame", (0.64, 0.67, 0.71), rough=0.24, metal=0.78, coat=0.45, coat_rough=0.12)

    rng = random.Random(2026)
    # (cx, cy, ang, n_bikes) -> 7 + 7 + 6 + 4 + 4 = 28 exact campus bicycles!
    rows = (
        (-32.2, -64.5, math.pi * 0.5 + 0.155, 7),   # 明德楼 south wing edge (clear of relocated main entrance!)
        ( 50.2, -16.5, math.pi * 0.5 + 0.153, 7),   # 立德楼 west side walkway
        ( 26.5,  22.0, math.pi * 0.5 + 0.154, 6),   # 至美楼 east side court
        (-96.0,  84.5, 0.145,                 4),   # 荆玉楼 boys dorm entry court
        (142.0, 162.8, 0.145,                 4),   # 兰质楼 girls dorm entry court (tucked flush beside perimeter path!)
    )
    pitch = 0.96
    pad_z = 0.082
    total_bikes = 0

    for r_idx, (cx, cy, ang, nb) in enumerate(rows):
        row_len = nb * pitch + 0.85
        # Flush dark granite hardscape apron + subtle border curb along back and sides
        _zbox(bm_pad, cx, cy, ang, 0.0, 0.0, 0.0, pad_z, row_len, 2.50, 0)
        _zbox(bm_pad, cx, cy, ang, 0.0, -1.28, 0.0, pad_z + 0.045, row_len + 0.24, 0.16, 1)
        for sx in (-row_len * 0.5 - 0.06, row_len * 0.5 + 0.06):
            _zbox(bm_pad, cx, cy, ang, sx, -0.02, 0.0, pad_z + 0.035, 0.14, 2.56, 1)
        # Flush granite connector walkways joining EVERY bike rack pad cleanly to adjacent campus avenue/sidewalk (zero marooned pads!)
        conn_specs = {
            0: (0.0, -5.6, 3.2, 10.6), # 明德楼 pad -> east (-Y in local frame!) straight into path.png main avenue!
            1: (0.0,  4.4, 3.2,  6.8), # 立德楼 pad -> west (+Y) into east plaza promenade
            2: (0.0,  4.2, 3.0,  6.8), # 至美楼 pad -> west (+Y) into lakeside stone walkway
            3: (0.0,  3.8, 3.0,  5.6), # 荆玉楼 pad -> north (+Y) into boys dorm entry court
            4: (-12.5,  0.0, 22.0,  2.5), # 兰质楼 pad -> sleek west perimeter path hugging dorm plinth to west road & bike shed (zero lawn tree collision!)
        }
        if r_idx in conn_specs:
            clx, cly, cw_p, cl_p = conn_specs[r_idx]
            _zbox(bm_pad, cx, cy, ang, clx, cly, 0.0, pad_z - 0.004, cw_p, cl_p, 0)
            for sc_x in (-cw_p * 0.5 - 0.08, cw_p * 0.5 + 0.08):
                _zbox(bm_pad, cx, cy, ang, clx + sc_x, cly, 0.0, pad_z + 0.03, 0.16, cl_p, 1)
        if r_idx == 0:
            # Also tie Mingde bike rack pad west (+Y) straight into Mingde's 1F arcade colonnade!
            _zbox(bm_pad, cx, cy, ang, 0.0, 3.2, 0.0, pad_z - 0.004, 3.2, 4.6, 0)

        # Galvanized steel wheel-slot rack (twin horizontal base rails + upright wheel-slot loops)
        r_ly = -0.62
        for dy_r in (-0.18, 0.18):
            p0 = (*_l2w(cx, cy, ang, -row_len * 0.5 + 0.25, r_ly + dy_r), pad_z + 0.045)
            p1 = (*_l2w(cx, cy, ang,  row_len * 0.5 - 0.25, r_ly + dy_r), pad_z + 0.045)
            add_cyl_along(bm_bk, p0, p1, 0.020, segs=6, mat_idx=0, smooth=True)
        for i in range(nb):
            lx_i = (i - (nb - 1) * 0.5) * pitch
            for dx_s in (-0.055, 0.055):
                b0 = (*_l2w(cx, cy, ang, lx_i + dx_s, r_ly - 0.18), pad_z + 0.04)
                t0 = (*_l2w(cx, cy, ang, lx_i + dx_s, r_ly - 0.14), pad_z + 0.42)
                t1 = (*_l2w(cx, cy, ang, lx_i + dx_s, r_ly + 0.14), pad_z + 0.42)
                b1 = (*_l2w(cx, cy, ang, lx_i + dx_s, r_ly + 0.18), pad_z + 0.04)
                add_cyl_along(bm_bk, b0, t0, 0.013, segs=5, mat_idx=0, smooth=True)
                add_cyl_along(bm_bk, t0, t1, 0.013, segs=5, mat_idx=0, smooth=True)
                add_cyl_along(bm_bk, t1, b1, 0.013, segs=5, mat_idx=0, smooth=True)

            # Bike parked perpendicular to rack rail, slight natural yaw jitter & varied shared color
            bx, by = _l2w(cx, cy, ang, lx_i, -0.04 + rng.uniform(-0.08, 0.08))
            b_yaw = ang + math.pi * 0.5 + rng.uniform(-0.065, 0.065)
            c_idx = (3, 3, 4, 5, 3, 4, 5)[(total_bikes + i) % 7]
            _add_detailed_bicycle(bm_bk, bx, by, pad_z, b_yaw, c_idx)
            total_bikes += 1

    finish_bmesh_object(bm_pad, "Campus_Bike_Rack_Pads", [mats["paver_dark"], mats["granite_grey"]], col)
    finish_bmesh_object(bm_bk, "Campus_Bicycles_And_Racks", [mats["steel_brushed"], m_tire, m_sad, m_blue, m_yel, m_sil], col)
    return total_bikes


def _build_campus_wayfinding_kiosks(mats, col, daytime):
    """Real 至善广场 has ZERO black monolith wayfinding kiosks (verified in step_25_shot_6 & step_21_shot_1)."""
    if daytime:
        return 0
    bm = bmesh.new()
    # Mats: 0=dark_metal, 1=granite_grey, 2=paver_dark, 3=arch_glass, 4=corridor_led_warm,
    #       5=white_marble(map plate), 6=lawn_grass, 7=court_blue(lake), 8=terracotta_red(buildings), 9=crimson_metal(pin)
    kiosks = (
        (*_l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG, -15.5, 23.0), PLAZA_ANG, 0.085, False),
        (*_l2w(PLAZA_OX, PLAZA_OY, PLAZA_ANG,  17.5, 96.5), PLAZA_ANG, 0.085, False),
        (-34.4, -8.1, -math.pi * 0.5 + 0.155, 0.082, True) if daytime else (-33.5, -13.5, -math.pi * 0.5 + 0.155, 0.082, True),
        ( 46.5,  22.0,  math.pi * 0.5 + 0.153, 0.082, True),
    )
    for kx, ky, ang, zg, add_pad in kiosks:
        if add_pad:
            _zbox(bm, kx, ky, ang, 0.0, 0.0, 0.0, zg, 1.85, 1.35, 2)
            # Short flush granite connector strip tying lawn-side wayfinding kiosks directly to nearest walkway (zero stranded islands!)
            _zbox(bm, kx, ky, ang, 0.0, -3.4, 0.0, zg - 0.004, 1.65, 6.0, 2)
        # Stepped granite plinth base + dark reveal collar
        _zbox(bm, kx, ky, ang, 0.0, 0.0, zg, zg + 0.14, 1.08, 0.34, 1)
        _zbox(bm, kx, ky, ang, 0.0, 0.0, zg + 0.14, zg + 0.20, 0.98, 0.26, 2)
        # Main vertical monolith housing (0.96m wide x 0.22m deep x 2.18m tall) + overhanging cap brow
        _zbox(bm, kx, ky, ang, 0.0, 0.0, zg + 0.20, zg + 2.38, 0.96, 0.22, 0)
        _zbox(bm, kx, ky, ang, 0.0, 0.0, zg + 2.38, zg + 2.46, 1.04, 0.30, 0)
        # Recessed double-sided campus map graphic + subtle warm-lit header bar + reflective arch_glass cover
        for sy_s in (-1.0, 1.0):
            # Warm header light bar
            _zbox(bm, kx, ky, ang, 0.0, sy_s * 0.114, zg + 2.04, zg + 2.24, 0.80, 0.016, 4)
            # Cream map backing plate (0.80m x 1.24m)
            _zbox(bm, kx, ky, ang, 0.0, sy_s * 0.112, zg + 0.72, zg + 1.96, 0.80, 0.014, 5)
            # Stylized campus map blocks (muted lawn border, central plaza strip, lake blue pond, teaching blocks, red pin!)
            my_d = sy_s * 0.121
            _zbox(bm, kx, ky, ang, 0.0, my_d, zg + 0.80, zg + 1.88, 0.70, 0.008, 6)
            _zbox(bm, kx, ky, ang, 0.0, my_d + sy_s * 0.004, zg + 0.82, zg + 1.56, 0.14, 0.006, 1)
            _zbox(bm, kx, ky, ang, -0.02, my_d + sy_s * 0.005, zg + 1.48, zg + 1.70, 0.18, 0.006, 7)
            for bx_m, bz_m, bw_m, bh_m in (
                (-0.20, 1.12, 0.16, 0.24), (0.20, 1.12, 0.16, 0.24),
                (-0.20, 1.56, 0.20, 0.14), (0.22, 1.62, 0.16, 0.20),
                (0.0, 0.94, 0.12, 0.10),
            ):
                _zbox(bm, kx, ky, ang, bx_m * (-sy_s), my_d + sy_s * 0.006, zg + bz_m, zg + bz_m + bh_m, bw_m, 0.007, 8)
            _zbox(bm, kx, ky, ang, 0.0, my_d + sy_s * 0.009, zg + 1.18, zg + 1.24, 0.06, 0.008, 9)
            # Lower legend strip
            _zbox(bm, kx, ky, ang, 0.0, sy_s * 0.114, zg + 0.42, zg + 0.64, 0.80, 0.012, 1)
            # Crisp reflective glass protective front panel (cleanly proud of map relief layers!)
            _zbox(bm, kx, ky, ang, 0.0, sy_s * 0.142, zg + 0.70, zg + 2.26, 0.84, 0.010, 3)

    finish_bmesh_object(
        bm, "Campus_Wayfinding_Kiosks",
        [mats["dark_metal"], mats["granite_grey"], mats["paver_dark"], mats["arch_glass"],
         mats["corridor_led_warm"], mats["white_marble"], mats["lawn_grass"],
         mats["court_blue"], mats["terracotta_red"], mats["crimson_metal"]], col
    )
    return len(kiosks)


def _build_campus_trash_stations(mats, col):
    """Places 3 discreet dark-grey 2-bin sorting stations along outer side paths (至善广场 kept 100% clean & open per real aerials!)."""
    bm = bmesh.new()
    m_blue = _get_or_make_simple_mat("bin_lid_blue", (0.14, 0.34, 0.56), rough=0.42, metal=0.22)
    m_green = _get_or_make_simple_mat("bin_lid_green", (0.16, 0.42, 0.24), rough=0.44, metal=0.18)
    m_red = _get_or_make_simple_mat("bin_lid_red", (0.56, 0.18, 0.16), rough=0.42, metal=0.22)
    m_grey = _get_or_make_simple_mat("bin_lid_grey", (0.28, 0.31, 0.34), rough=0.46, metal=0.28)
    # Mats: 0=dark_metal, 1=steel_brushed, 2=granite_grey, 3=paver_dark, 4=dark_interior, 5=blue, 6=green, 7=red, 8=grey
    stations = (
        (-34.8, -28.0, math.pi * 0.5 + 0.155, 0.082, 2, True),
        ( 51.2, -23.0, -math.pi * 0.5 + 0.153, 0.082, 2, True),
        ( 21.4,  47.6, 0.14 + math.pi,         0.420, 2, False),
    )
    for sx, sy, ang, zg, n_bins, add_pad in stations:
        tot_w = 0.90 if n_bins == 2 else 1.56
        if add_pad:
            _zbox(bm, sx, sy, ang, 0.0, 0.0, 0.0, zg, tot_w + 0.45, 0.85, 3)
        # Stepped dark granite plinth skirt + brushed-steel body cabinet
        _zbox(bm, sx, sy, ang, 0.0, 0.0, zg, zg + 0.09, tot_w + 0.04, 0.46, 2)
        _zbox(bm, sx, sy, ang, 0.0, 0.0, zg + 0.09, zg + 0.78, tot_w, 0.42, 0)
        _zbox(bm, sx, sy, ang, 0.0, 0.0, zg + 0.78, zg + 0.96, tot_w + 0.06, 0.48, 1)
        # Individual color-coded sorting compartments, throw-in slots, and vertical divider ribs
        lid_mats = (5, 8) if n_bins == 2 else (5, 6, 7, 8)
        bw = (tot_w - 0.08) / n_bins
        for bi in range(n_bins):
            bx_l = -tot_w * 0.5 + 0.04 + (bi + 0.5) * bw
            lmat = lid_mats[bi]
            # Colored front badge plate & angled lid cap
            _zbox(bm, sx, sy, ang, bx_l, -0.214, zg + 0.50, zg + 0.72, bw - 0.05, 0.018, lmat)
            _zbox(bm, sx, sy, ang, bx_l, 0.0, zg + 0.96, zg + 1.01, bw - 0.03, 0.45, lmat)
            # Dark recessed throw-in slot opening on front top fascia
            _zbox(bm, sx, sy, ang, bx_l, -0.218, zg + 0.81, zg + 0.91, bw - 0.09, 0.024, 4)

    finish_bmesh_object(
        bm, "Campus_Trash_Sorting_Stations",
        [mats["dark_metal"], mats["steel_brushed"], mats["granite_grey"], mats["paver_dark"],
         mats["dark_interior"], m_blue, m_green, m_red, m_grey], col
    )
    return len(stations)


# CCW edges: plaza window bays, intermediate return, solid southern end.
PLAZA_WINGS = {1124148384: (7, 8, 9), 1124148387: (16, 15, 14)}
# North stair-tower end faces in the same CCW footprint order (match BV17841137KZ step_12/25/57).
PLAZA_TOWERS = {1124148384: 0, 1124148387: 23, 1124148392: 1, 1124148390: 12}


def _build_east_grandstand(mats, col):
    """Photo-faithful open-air 5-section colored tiered stadium grandstand (step_57_shot_2.png & 7154387259112934686 00:18):
    - Central canopy-backed spectator block (v in [-33..+33]) with architectural doorways, windows & exposed Y-column backdrop
    - Stepped lower white-stucco flanking athletic service pavilions (v in [-58..-33] & [+33..+52]) with recessed blue roofs & windows!"""
    cx, cy, ang = 155.0, -52.0, 0.14
    bm = bmesh.new()
    # 0=granite_grey, 1=stucco_cream, 2=dark_metal, 3=seat_blue, 4=seat_yellow, 5=seat_crimson, 6=roof_blue_waterproof, 7=arch_glass, 8=dark_interior
    m_blue = _get_or_make_simple_mat("grandstand_blue", (0.14, 0.36, 0.56), rough=0.68)
    m_yel = _get_or_make_simple_mat("grandstand_yellow", (0.76, 0.52, 0.14), rough=0.68)
    m_red = _get_or_make_simple_mat("grandstand_crimson", (0.50, 0.11, 0.13), rough=0.68)
    v0, v1 = -58.0, 52.0
    v_mid, v_len = 0.5 * (v0 + v1), v1 - v0
    # Concrete base plinth + central canopy-span rear wall (ONLY v in [-34..+34], 4.6m lower stucco with recessed service bays so white Y-columns stand proud & architectural!)
    _zbox(bm, cx, cy, ang, 18.3, v_mid, 0.0, 1.15, 13.8, v_len, 0)
    _zbox(bm, cx, cy, ang, 12.1, 0.0, 1.15, 6.40, 0.85, 68.0, 1)
    _zbox(bm, cx, cy, ang, 12.1, 0.0, 6.40, 6.56, 1.05, 68.2, 2)
    # Recessed architectural doorway portals & mullioned clerestory ribbon windows along the rear grandstand wall!
    for vr_w in (-26.0, -18.0, -10.0, -2.0, 6.0, 14.0, 22.0, 29.0):
        _zbox(bm, cx, cy, ang, 11.66, vr_w, 1.25, 3.55, 0.14, 2.8, 8)
        _zbox(bm, cx, cy, ang, 11.61, vr_w, 1.25, 3.55, 0.04, 2.6, 7)
        for dv_m in (-1.34, 0.0, 1.34):
            _zbox(bm, cx, cy, ang, 11.58, vr_w + dv_m, 1.25, 3.55, 0.08, 0.09, 0)
        _zbox(bm, cx, cy, ang, 11.58, vr_w, 2.90, 2.98, 0.08, 2.72, 0)
        _zbox(bm, cx, cy, ang, 11.58, vr_w, 3.55, 3.68, 0.22, 2.96, 0)
        _zbox(bm, cx, cy, ang, 11.66, vr_w, 4.40, 5.65, 0.14, 4.4, 8)
        _zbox(bm, cx, cy, ang, 11.61, vr_w, 4.40, 5.65, 0.04, 4.2, 7)
        for dv_c in (-2.12, -0.72, 0.72, 2.12):
            _zbox(bm, cx, cy, ang, 11.58, vr_w + dv_c, 4.40, 5.65, 0.08, 0.08, 0)
        _zbox(bm, cx, cy, ang, 11.58, vr_w, 4.34, 4.43, 0.20, 4.5, 0)
        _zbox(bm, cx, cy, ang, 11.58, vr_w, 5.62, 5.70, 0.16, 4.45, 0)
    # Stepped lower flanking athletic service pavilions on North & South ends — HOLLOW parapet framing EXPOSED cobalt-blue waterproof roof (step_57_shot_2.png!)
    for pw_a, pw_b in ((-58.0, -34.0), (34.0, 52.0)):
        pw_c, pw_l = 0.5 * (pw_a + pw_b), pw_b - pw_a
        _zbox(bm, cx, cy, ang, 14.6, pw_c, 1.15, 4.45, 5.8, pw_l, 1)
        # Exposed bright cobalt-blue waterproof membrane roof deck (z=4.45..4.62) inside 4 hollow perimeter parapet walls!
        _zbox(bm, cx, cy, ang, 14.6, pw_c, 4.45, 4.62, 5.1, pw_l - 0.72, 6)
        for pu_w in (11.86, 17.34):
            _zbox(bm, cx, cy, ang, pu_w, pw_c, 4.45, 4.86, 0.36, pw_l + 0.06, 1)
            _zbox(bm, cx, cy, ang, pu_w, pw_c, 4.86, 4.96, 0.44, pw_l + 0.14, 2)
        for pv_w in (pw_a + 0.18, pw_b - 0.18):
            _zbox(bm, cx, cy, ang, 14.6, pv_w, 4.45, 4.86, 5.8, 0.36, 1)
            _zbox(bm, cx, cy, ang, 14.6, pv_w, 4.86, 4.96, 5.9, 0.44, 2)
        # Crisp mullioned exterior windows & projecting granite sills facing basketball courts
        n_pw = max(3, int(pw_l / 4.8))
        for k_w in range(n_pw):
            vw = pw_a + (k_w + 0.5) * (pw_l / n_pw)
            _zbox(bm, cx, cy, ang, 11.68, vw, 1.85, 3.45, 0.14, 2.4, 8)
            _zbox(bm, cx, cy, ang, 11.63, vw, 1.85, 3.45, 0.04, 2.2, 7)
            for dv_p in (-1.14, 0.0, 1.14):
                _zbox(bm, cx, cy, ang, 11.60, vw + dv_p, 1.85, 3.45, 0.08, 0.08, 0)
            _zbox(bm, cx, cy, ang, 11.60, vw, 2.95, 3.03, 0.08, 2.34, 0)
            _zbox(bm, cx, cy, ang, 11.60, vw, 1.78, 1.87, 0.22, 2.56, 0)
            _zbox(bm, cx, cy, ang, 11.60, vw, 3.44, 3.52, 0.16, 2.46, 0)
    # Top concourse deck along central rear wall + low front boundary wall facing the running track
    _zbox(bm, cx, cy, ang, 13.05, 0.0, 5.65, 6.15, 1.45, 68.0, 0)
    _zbox(bm, cx, cy, ang, 25.05, v_mid, 0.0, 1.45, 0.35, v_len, 1)
    _zbox(bm, cx, cy, ang, 25.05, v_mid, 1.45, 1.85, 0.08, v_len, 2)
    # Stepped concrete side cheek walls enclosing both north & south ends of the bleachers
    for v_end in (v0 + 0.25, v1 - 0.25):
        for k in range(10):
            uk = 24.4 - k * 1.16
            zk = 1.15 + (k + 1) * 0.56
            _zbox(bm, cx, cy, ang, uk, v_end, 1.15, zk + 0.45, 1.24, 0.50, 1)
    # 5 iconic color-coded seating sections (Blue | Yellow | Crimson Red | Yellow | Blue) across 10 rising tiers
    sections = [
        (-57.2, -36.0, 3),
        (-34.8, -13.0, 4),
        (-11.8, 11.8, 5),
        (13.0, 34.8, 4),
        (36.0, 51.2, 3),
    ]
    for k in range(10):
        uk = 24.4 - k * 1.16
        z_bot = 1.15 + k * 0.56
        z_top = z_bot + 0.56
        _zbox(bm, cx, cy, ang, uk, v_mid, 1.15, z_top, 1.18, v_len - 1.0, 0)
        for sa, sb, smat in sections:
            if uk < 17.5 and (sb <= -34.0 or sa >= 34.0):
                continue
            _zbox(bm, cx, cy, ang, uk + 0.06, 0.5 * (sa + sb), z_top, z_top + 0.12, 0.92, sb - sa, smat)
            _zbox(bm, cx, cy, ang, uk - 0.34, 0.5 * (sa + sb), z_top + 0.12, z_top + 0.38, 0.10, sb - sa, smat)
    # Concrete aisle dividers separating the 5 seating blocks
    for v_aisle in (-35.4, -12.4, 12.4, 35.4):
        for k in range(10):
            uk = 24.4 - k * 1.16
            z_top = 1.15 + (k + 1) * 0.56
            _zbox(bm, cx, cy, ang, uk, v_aisle, 1.15, z_top + 0.08, 1.18, 1.10, 1)
    finish_bmesh_object(bm, "Campus_1124148442_EastGrandstand",
                        [mats["granite_grey"], mats["stucco_cream"], mats["dark_metal"], m_blue, m_yel, m_red,
                         mats.get("roof_blue_waterproof", mats["dark_roof"]), mats["arch_glass"], mats["dark_interior"]], col)


def _build_zhizhen_se_podium(pts, mats, col):
    """Photo-faithful 1F SE entrance podium for 至真楼 (OSM 1124148391).
    Grounded in BV17841137KZ step_25_shot_5 (00:15), step_25_shot_6 (00:17), step_57_shot_5 (00:39):
      - Flat recessed light-grey roof with continuous overhanging light-stone fascia/parapet beam (z=3.55..5.05m)
      - '至 真 楼' 3D crimson lettering anchored in exact fascia-local coords toward the tall-tower (north) end
      - Deep 3D recessed dark fine-mullion glazing wrapping continuously around East front & SE corner onto South edge
      - Structural NE corner pier, colonnade columns, inset dark SE corner post, soffit downlights & walkable paved approach.
    """
    # Exact OSM footprint vertices in Blender Z-up: v3=NW(tower), v4=NE, v8=SE, v9=SW(south wing)
    p_nw = pts[3]
    p_ne = pts[4]
    p_se = pts[8]
    p_sw = pts[9]
    dx_e, dy_e = p_ne[0] - p_se[0], p_ne[1] - p_se[1]
    L_e = math.hypot(dx_e, dy_e)
    ux, uy = dx_e / L_e, dy_e / L_e          # +s: South -> North along East fascia
    nx, ny = uy, -ux                         # outward East normal (toward School Crest Island)
    ang_e = math.atan2(uy, ux)
    L_s = math.hypot(p_sw[0] - p_se[0], p_sw[1] - p_se[1])
    L_n = math.hypot(p_nw[0] - p_ne[0], p_nw[1] - p_ne[1])

    # Reuse existing campus architectural materials so viewer/surfaces.js stone grain, glazing & contact AO apply natively!
    # Mats: 0=stucco_cream, 1=granite_grey, 2=paver_plaza, 3=dark_metal, 4=arch_glass, 5=dark_interior,
    #       6=corridor_led_warm, 7=steel_brushed, 8=interior_plaster_white, 9=mingde_grey_pier
    m_joint = _get_or_make_simple_mat("mingde_grey_pier", (0.21, 0.23, 0.25), rough=0.66)
    bm = bmesh.new()

    def _pbox(s0, s1, d0, d1, z0, z1, mi):
        """Box in podium-local coords: s in [0..L_e] (SE->NE), d>=0 inward West from outer East fascia, z up."""
        sw, dw, zh = s1 - s0, d1 - d0, z1 - z0
        if sw <= 0.005 or dw <= 0.005 or zh <= 0.005:
            return
        sm, dm, zm = 0.5 * (s0 + s1), 0.5 * (d0 + d1), 0.5 * (z0 + z1)
        wx = p_se[0] + ux * sm - nx * dm
        wy = p_se[1] + uy * sm - ny * dm
        add_box(bm, wx, wy, zm, sw, dw, zh, mat_idx=mi, rot_z=ang_e)

    # ── 1. Continuous Overhanging Upper Light-Stone Fascia / Parapet Beam (z=3.55..5.05m) & Coping ──
    z_sof, z_top, z_cop = 3.55, 5.05, 5.14
    fascia_t = 0.42
    # East exposed fascia (0..L_e), South exposed fascia (wrapping SE corner 0..L_s), North exposed fascia (0..L_n)
    _pbox(0.0, L_e, 0.0, fascia_t, z_sof, z_top, 0)
    _pbox(0.0, fascia_t, fascia_t, L_s + 0.15, z_sof, z_top, 0)
    _pbox(L_e - fascia_t, L_e, fascia_t, L_n + 0.25, z_sof, z_top, 0)
    # Inner roof parapet closures along West & North-Wing seams
    _pbox(0.0, 14.25, L_s - 0.30, L_s + 0.15, 4.34, z_top, 0)
    _pbox(13.95, 14.35, L_n - 0.15, L_s + 0.15, 4.34, z_top, 0)
    # Crisp dark-metal parapet coping flashing + recessed shadow drip line on all exposed edges
    _pbox(-0.04, L_e + 0.04, -0.04, fascia_t + 0.06, z_top, z_cop, 3)
    _pbox(-0.04, fascia_t + 0.06, fascia_t + 0.06, L_s + 0.18, z_top, z_cop, 3)
    _pbox(L_e - fascia_t - 0.06, L_e + 0.04, fascia_t + 0.06, L_n + 0.28, z_top, z_cop, 3)
    _pbox(-0.02, L_e + 0.02, -0.02, 0.02, z_top - 0.035, z_top, 5)
    _pbox(-0.02, 0.02, 0.02, L_s + 0.12, z_top - 0.035, z_top, 5)
    _pbox(L_e - 0.02, L_e + 0.02, 0.02, L_n + 0.22, z_top - 0.035, z_top, 5)
    # Subtle hairline dry-hung stone ashlar panel joints across East, South, and North fascia bands (granite_grey, crisp close-up!)
    for k_j in range(1, int(round(L_e / 1.35))):
        sj = k_j * (L_e / round(L_e / 1.35))
        _pbox(sj - 0.004, sj + 0.004, -0.002, 0.008, z_sof + 0.03, z_top - 0.04, 1)
    for zj in (4.05, 4.55):
        _pbox(0.02, L_e - 0.02, -0.002, 0.008, zj - 0.004, zj + 0.004, 1)
        _pbox(-0.002, 0.008, 0.02, L_s, zj - 0.004, zj + 0.004, 1)
    for k_js in range(1, int(round(L_s / 1.35))):
        dj = k_js * (L_s / round(L_s / 1.35))
        _pbox(-0.002, 0.008, dj - 0.004, dj + 0.004, z_sof + 0.03, z_top - 0.04, 1)

    # Recessed flat waterproof concrete roof deck inside parapet walls + crisp panel grid (ref_zhizhen_0017)
    _pbox(fascia_t, L_e - fascia_t, fascia_t, L_n + 0.15, 4.30, 4.44, 1)
    _pbox(fascia_t, 14.05, L_n + 0.10, L_s - 0.25, 4.30, 4.44, 1)
    for rs in (4.8, 9.4, 13.8):
        _pbox(rs - 0.025, rs + 0.025, fascia_t + 0.2, L_s - 0.4 if rs < 13.5 else L_n, 4.44, 4.46, 9)
    for rd in (4.8, 9.6, 14.2):
        _pbox(fascia_t + 0.2, (L_e - fascia_t - 0.2) if rd < L_n else 13.85, rd - 0.025, rd + 0.025, 4.44, 4.46, 9)

    # ── 2. Under-Eave Ceiling Soffit & Recessed Architectural Downlights (true 3D overhang!) ──
    e_recess = 1.68
    s_recess = 1.18
    n_recess = 0.95
    _pbox(0.02, L_e - 0.02, 0.02, e_recess + 0.15, 3.47, z_sof + 0.02, 0)
    _pbox(0.02, s_recess + 0.15, e_recess + 0.10, L_s + 0.10, 3.47, z_sof + 0.02, 0)
    _pbox(L_e - n_recess - 0.15, L_e - 0.02, e_recess + 0.10, L_n + 0.20, 3.47, z_sof + 0.02, 0)
    # Recessed warm-white ceiling downlights under East overhang
    for s_dl in (3.8, 8.6, 12.8, 15.6):
        _pbox(s_dl - 0.24, s_dl + 0.24, 0.72, 1.02, 3.445, 3.475, 6)

    # ── 3. Structural Framing Piers & Colonnade Posts (z=0.18..3.55m) ──
    # NE corner solid light-stone pier anchoring fascia right beside the tall tower (ref_zhizhen_0015 / 0017)
    _pbox(L_e - 1.24, L_e, 0.0, e_recess + 0.12, 0.18, z_sof, 0)
    # Two slender structural columns under East overhang (inset 0.26m so continuous fascia overhangs cleanly)
    for col_s in (6.15, 11.45):
        _pbox(col_s - 0.24, col_s + 0.24, 0.26, 0.74, 0.18, z_sof, 1)
    # Inset dark structural corner post at SE corner so recessed glazing wraps continuously under cantilevered fascia!
    _pbox(0.88, 1.22, 0.96, 1.30, 0.18, z_sof, 3)
    # SW stone end pier abutting main building south-wing gable
    _pbox(0.0, s_recess + 0.12, L_s - 1.02, L_s + 0.15, 0.18, z_sof, 0)
    # NW stone return pier sealing North recessed edge against NE tall tower
    _pbox(L_e - n_recess - 0.12, L_e, L_n - 0.75, L_n + 0.25, 0.18, z_sof, 0)

    # ── 4. Deep Recessed Dark Fine-Mullion Curtain Wall & Entrance Storefront (East + SE Corner + South + North) ──
    # East recessed glazing & foyer entrance (s in [1.18..L_e-1.24], d=1.68m!)
    s_gl0, s_gl1 = 1.18, L_e - 1.24
    _pbox(s_gl0, s_gl1, e_recess + 0.28, e_recess + 0.48, 0.18, 3.50, 5)       # dark interior backing
    _pbox(s_gl0 + 0.3, s_gl1 - 0.3, e_recess + 0.24, e_recess + 0.29, 3.16, 3.44, 8)  # subtle ceiling bounce hint
    _pbox(s_gl0, s_gl1, e_recess, e_recess + 0.05, 0.22, 3.48, 4)              # reflective low-E glass
    for zm_e in (0.21, 2.52, 3.46):
        _pbox(s_gl0 - 0.02, s_gl1 + 0.02, e_recess - 0.08, e_recess + 0.08, zm_e - 0.04, zm_e + 0.04, 3)
    n_ebays = 11
    for ki in range(n_ebays + 1):
        sm = s_gl0 + ki * ((s_gl1 - s_gl0) / n_ebays)
        _pbox(sm - 0.036, sm + 0.036, e_recess - 0.09, e_recess + 0.08, 0.18, 3.50, 3)
    # Brushed-steel double entrance door pull handles under the '至 真 楼' tower-side bay (s ~ 13.0..15.6)
    for hs in (13.32, 13.56, 14.80, 15.04):
        _pbox(hs - 0.016, hs + 0.016, e_recess - 0.16, e_recess - 0.12, 1.02, 1.68, 7)

    # South continuous recessed dark fine-mullion curtain wall wrapping seamlessly around SE corner (d in [e_recess..L_s-1.02])
    d_gl0, d_gl1 = e_recess, L_s - 1.02
    _pbox(s_recess - 0.06, s_recess + 0.14, d_gl0, d_gl1, 0.0, 0.24, 3)        # dark granite/metal kickplate
    _pbox(s_recess + 0.28, s_recess + 0.48, d_gl0, d_gl1, 0.22, 3.50, 5)       # dark interior backing
    _pbox(s_recess, s_recess + 0.05, d_gl0, d_gl1, 0.24, 3.48, 4)              # reflective low-E glass
    for zm_s in (0.24, 2.52, 3.46):
        _pbox(s_recess - 0.08, s_recess + 0.08, d_gl0 - 0.02, d_gl1 + 0.02, zm_s - 0.04, zm_s + 0.04, 3)
    n_sbays = 10
    for ki in range(n_sbays + 1):
        dm = d_gl0 + ki * ((d_gl1 - d_gl0) / n_sbays)
        _pbox(s_recess - 0.09, s_recess + 0.08, dm - 0.036, dm + 0.036, 0.22, 3.50, 3)

    # North recessed dark-mullion glazing bay (between NE pier & tall tower!)
    nd0, nd1 = e_recess + 0.08, L_n - 0.75
    _pbox(L_e - n_recess - 0.42, L_e - n_recess - 0.24, nd0, nd1, 0.18, 3.50, 5)
    _pbox(L_e - n_recess - 0.05, L_e - n_recess, nd0, nd1, 0.22, 3.48, 4)
    for zm_n in (0.22, 2.52, 3.46):
        _pbox(L_e - n_recess - 0.08, L_e - n_recess + 0.08, nd0, nd1, zm_n - 0.04, zm_n + 0.04, 3)
    for ki in range(4):
        dm = nd0 + ki * ((nd1 - nd0) / 3.0)
        _pbox(L_e - n_recess - 0.08, L_e - n_recess + 0.08, dm - 0.036, dm + 0.036, 0.18, 3.50, 3)

    # Solid interior closure core sealing podium seamlessly against main building 1124148390 (zero hollow leaks!)
    _pbox(s_recess + 0.44, 14.18, e_recess + 0.44, L_s + 0.12, 0.0, 4.32, 5)
    _pbox(14.10, L_e - n_recess - 0.38, e_recess + 0.44, L_n + 0.22, 0.0, 4.32, 5)

    # ── 5. Walkable Under-Eave Granite Landing Terrace & Paved Entry Forecourt Connecting to Existing Footpath ──
    _pbox(-0.45, L_e + 0.40, -0.42, e_recess + 0.22, 0.0, 0.18, 1)
    _pbox(-0.90, s_recess + 0.18, -0.42, L_s + 0.15, 0.0, 0.12, 2)
    # North perimeter paved strip extending under north overhang to tall tower base (no trapped grass patch!)
    _pbox(L_e - n_recess - 0.15, L_e + 1.35, -0.42, L_n + 0.25, 0.0, 0.12, 2)
    _pbox(-0.85, L_e + 1.25, -8.20, -0.42, 0.02, 0.088, 2)
    _pbox(-1.08, -0.84, -8.20, -0.42, 0.02, 0.135, 1)
    _pbox(L_e + 1.24, L_e + 1.48, -8.20, -0.42, 0.02, 0.135, 1)

    finish_bmesh_object(
        bm, "Campus_1124148391_Zhizhen_SE_Podium",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], mats["corridor_led_warm"],
         mats["steel_brushed"], mats["interior_plaster_white"], m_joint],
        col,
    )

    # ── 6. Fascia-Local '至 真 楼' 3D Signage (strictly inside solid East fascia [3.55..5.05m], tower-aligned!) ──
    sign_s = 14.35
    sign_z = 4.30
    sign_wx = p_se[0] + ux * sign_s + nx * 0.026
    sign_wy = p_se[1] + uy * sign_s + ny * 0.026
    enamel = _get_or_make_simple_mat("mingde_enamel", (0.48, 0.022, 0.032), rough=0.32, metal=0.25)
    zz_obj = create_3d_text("Plaque_Zhizhen", "至  真  楼", sign_wx, sign_wy, sign_z, 0.78, ang_e, enamel, col, extrude=0.036)
    zz_obj.data.space_character = 1.48
    zz_obj.data.bevel_depth = 0.008


def _build_houde_west_podium(pts, mats, col):
    """Photo-exact 1F West courtyard entrance podium for 厚德楼 A3 (OSM 1123911309).
    Grounded in BV17841137KZ step_57_shot_4.png (00:35) & step_27_shot_6.png (00:37):
      - Continuous unbroken flush pale-grey dry-hung stone 1F fascia (z=3.62..4.95m) matching north wing plinth height
      - Recessed flat light-grey concrete roof deck with expansion joint grid lines & dark-metal coping
      - Wide recessed central entrance portal (13.4m wide) directly beneath fascia-local 3D crimson '厚 德 楼'
      - Secondary recessed south side vestibule next to SW stair tower + wide walkable granite lakeside steps!
    """
    pts_ccw = ensure_ccw(pts)
    n = len(pts_ccw)
    # Find the WEST-facing edge onto 学海湖 (outward normal nx < -0.8, L=23.26m) robustly regardless of vertex rotation!
    best_w = None
    for i in range(n):
        pa, pb = pts_ccw[i], pts_ccw[(i + 1) % n]
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        L = math.hypot(dx, dy)
        if L > 10.0:
            nx_i = dy / L
            if best_w is None or nx_i < best_w[0]:
                best_w = (nx_i, pa, pb, L, dx / L, dy / L, nx_i, -dx / L)
    _, p_nw, p_sw, L_w, ux, uy, nx, ny = best_w
    ang_w = math.atan2(uy, ux)
    D_e = max(-((p[0] - p_nw[0]) * nx + (p[1] - p_nw[1]) * ny) for p in pts_ccw)

    m_panel = _get_or_make_simple_mat("mingde_silver_panel", (0.37, 0.40, 0.43), rough=0.64)
    m_joint = _get_or_make_simple_mat("mingde_grey_pier", (0.21, 0.23, 0.25), rough=0.66)
    bm = bmesh.new()

    def _hbox(s0, s1, d0, d1, z0, z1, mi):
        sw, dw, zh = s1 - s0, d1 - d0, z1 - z0
        if sw <= 0.005 or dw <= 0.005 or zh <= 0.005:
            return
        sm, dm, zm = 0.5 * (s0 + s1), 0.5 * (d0 + d1), 0.5 * (z0 + z1)
        wx = p_nw[0] + ux * sm - nx * dm
        wy = p_nw[1] + uy * sm - ny * dm
        add_box(bm, wx, wy, zm, sw, dw, zh, mat_idx=mi, rot_z=ang_w)

    # 1. Continuous flush 1F pale-grey dry-hung stone upper fascia (z=3.62..4.95m) & perimeter parapet
    z_sof, z_top, z_cop = 3.62, 4.95, 5.04
    _hbox(-0.06, L_w + 0.06, 0.0, 0.50, z_sof, z_top, 1)
    _hbox(-0.06, L_w + 0.06, D_e - 0.36, D_e, 4.24, z_top, 1)
    for sb0, sb1 in ((0.0, 0.34), (L_w - 0.34, L_w)):
        _hbox(sb0, sb1, 0.46, D_e - 0.32, 4.24, z_top, 1)
    _hbox(-0.08, L_w + 0.08, -0.04, 0.56, z_top, z_cop, 3)
    _hbox(-0.08, L_w + 0.08, D_e - 0.40, D_e + 0.04, z_top, z_cop, 3)
    _hbox(-0.04, L_w + 0.04, -0.02, 0.02, z_top - 0.03, z_top, 5)
    for kj in range(1, int(round(L_w / 1.25))):
        sj = kj * (L_w / round(L_w / 1.25))
        _hbox(sj - 0.005, sj + 0.005, -0.003, 0.008, z_sof + 0.03, z_top - 0.04, 9)
    for zj in (4.06, 4.50):
        _hbox(0.02, L_w - 0.02, -0.003, 0.008, zj - 0.005, zj + 0.005, 9)

    # 2. Recessed flat light-grey waterproof concrete roof deck with expansion joint grid lines (00:35 / 00:37!)
    _hbox(0.32, L_w - 0.32, 0.46, D_e - 0.34, 4.10, 4.26, 8)
    for rs in (4.4, 8.8, 13.2, 17.6):
        _hbox(rs - 0.03, rs + 0.03, 0.65, D_e - 0.55, 4.26, 4.285, 9)
    for rd in (4.2, 8.4, 11.8):
        _hbox(0.55, L_w - 0.55, rd - 0.03, rd + 0.03, 4.26, 4.285, 9)

    # 3. Wide recessed central entrance portal (s in [4.2..17.6m]) + secondary south side vestibule (s in [19.0..22.35m])
    ent_a, ent_b = 4.20, 17.60
    side_a, side_b = 19.00, 22.35
    rec_d = 2.15
    _hbox(ent_a - 0.10, ent_b + 0.10, 0.02, rec_d + 0.15, 3.54, z_sof + 0.04, 1)
    _hbox(side_a - 0.10, side_b + 0.10, 0.02, 1.55, 3.54, z_sof + 0.04, 1)
    for s_dl in (6.4, 9.3, 12.5, 15.4):
        _hbox(s_dl - 0.28, s_dl + 0.28, 0.78, 1.12, 3.515, 3.545, 6)
    _hbox(0.0, ent_a, 0.0, 0.60, 0.0, z_sof, 1)
    for s_sl in (1.25, 3.05):
        _hbox(s_sl - 0.30, s_sl + 0.30, -0.02, 0.14, 0.68, 3.20, 5)
        _hbox(s_sl - 0.28, s_sl + 0.28, -0.03, 0.05, 0.68, 3.20, 4)
        _hbox(s_sl - 0.32, s_sl + 0.32, -0.04, 0.08, 2.38, 2.44, 3)
    _hbox(ent_b, side_a, 0.0, rec_d + 0.20, 0.0, z_sof, 1)
    _hbox(side_b, L_w + 0.04, 0.0, 1.65, 0.0, z_sof, 1)
    _hbox(ent_a - 0.32, ent_a, 0.56, rec_d + 0.20, 0.0, z_sof, 1)

    _hbox(ent_a, ent_b, rec_d + 0.26, rec_d + 0.46, 0.36, 3.56, 5)
    _hbox(ent_a, ent_b, rec_d, rec_d + 0.05, 0.36, 3.54, 4)
    for zm in (0.39, 2.54, 3.52):
        _hbox(ent_a, ent_b, rec_d - 0.07, rec_d + 0.07, zm - 0.04, zm + 0.04, 3)
    for ki in range(9):
        sm = ent_a + ki * ((ent_b - ent_a) / 8.0)
        _hbox(sm - 0.042, sm + 0.042, rec_d - 0.08, rec_d + 0.07, 0.36, 3.56, 3)
    ent_mid = 0.5 * (ent_a + ent_b)
    for hs in (-1.82, -1.54, -0.18, 0.18, 1.54, 1.82):
        _hbox(ent_mid + hs - 0.016, ent_mid + hs + 0.016, rec_d - 0.15, rec_d - 0.11, 1.04, 1.68, 7)
    _hbox(side_a, side_b, 1.50, 1.72, 0.18, 3.56, 5)
    _hbox(side_a, side_b, 1.38, 1.43, 0.18, 3.54, 4)
    for ki in range(4):
        sm = side_a + ki * ((side_b - side_a) / 3.0)
        _hbox(sm - 0.036, sm + 0.036, 1.32, 1.44, 0.18, 3.56, 3)

    # 4. Solid sealed interior podium volume + clean courtyard-facing east lobby wall (e02)
    _hbox(0.28, L_w - 0.28, rec_d + 0.44, D_e - 0.48, 0.0, 4.12, 5)
    _hbox(0.0, L_w, D_e - 0.48, D_e, 0.0, 4.24, 1)
    _hbox(4.2, 17.6, D_e - 0.10, D_e + 0.04, 0.22, 3.48, 4)
    for ki in range(9):
        sm = 4.2 + ki * ((17.6 - 4.2) / 8.0)
        _hbox(sm - 0.04, sm + 0.04, D_e - 0.08, D_e + 0.06, 0.22, 3.50, 3)
    for zm in (0.24, 2.50, 3.48):
        _hbox(4.2, 17.6, D_e - 0.08, D_e + 0.06, zm - 0.04, zm + 0.04, 3)

    # 5. Wide walkable light-grey granite entrance steps & lakeside landing joining Mingde_Entrance_Apron at d=-5.0m!
    _hbox(ent_a - 0.60, ent_b + 0.60, -0.35, rec_d + 0.22, 0.0, 0.36, 1)
    _hbox(ent_a - 0.40, ent_b + 0.40, -1.30, -0.35, 0.0, 0.20, 1)
    _hbox(ent_a - 0.20, ent_b + 0.20, -2.25, -1.30, 0.0, 0.08, 2)
    _hbox(side_a - 0.20, side_b + 0.20, -0.50, 1.55, 0.0, 0.18, 1)
    _hbox(-0.40, L_w + 0.40, -5.05, -0.35, 0.015, 0.064, 2)

    finish_bmesh_object(
        bm, "Campus_1123911309_Houde_West_Podium",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], mats["corridor_led_warm"],
         mats["steel_brushed"], m_panel, m_joint],
        col,
    )

    # 6. Fascia-local 3D beveled crimson '厚 德 楼' lettering (strictly inside west fascia [3.62..4.95m], centered over portal!)
    sign_s = 0.5 * (ent_a + ent_b)
    sign_z = 4.28
    sign_wx = p_nw[0] + ux * sign_s + nx * 0.028
    sign_wy = p_nw[1] + uy * sign_s + ny * 0.028
    enamel = _get_or_make_simple_mat("mingde_enamel", (0.48, 0.022, 0.032), rough=0.32, metal=0.25)
    hd_obj = create_3d_text("Plaque_Houde", "厚  德  楼", sign_wx, sign_wy, sign_z, 1.04, ang_w, enamel, col, extrude=0.044)
    hd_obj.data.space_character = 1.56
    hd_obj.data.bevel_depth = 0.011


def _build_courtyard_1f_annex(bid, pts, mats, col, label):
    """Photo-faithful low flat-roofed 1F stone courtyard service annex for 明德楼 SW (1124148389) & 立德楼 SE (1124148386).
    Grounded in BV17841137KZ step_25.png (00:23 upper-right): clean flat-roofed pale-stone 1F pavilion with dark metal
    coping, recessed light-grey concrete roof deck, subtle recessed doorways/slit bays (NO generic yellow windows/AC!)."""
    pts_ccw = ensure_ccw(pts)
    n = len(pts_ccw)
    edges = []
    for i in range(n):
        p1, p2 = pts_ccw[i], pts_ccw[(i + 1) % n]
        edges.append((math.hypot(p2[0] - p1[0], p2[1] - p1[1]), i, p1, p2))
    L_long, _, p_a, p_b = max(edges, key=lambda t: t[0])
    dx, dy = p_b[0] - p_a[0], p_b[1] - p_a[1]
    ux, uy = dx / L_long, dy / L_long
    nx, ny = dy / L_long, -dx / L_long
    ang = math.atan2(uy, ux)
    D_in = max(-((p[0] - p_a[0]) * nx + (p[1] - p_a[1]) * ny) for p in pts_ccw)

    m_panel = _get_or_make_simple_mat("mingde_silver_panel", (0.37, 0.40, 0.43), rough=0.64)
    m_joint = _get_or_make_simple_mat("mingde_grey_pier", (0.21, 0.23, 0.25), rough=0.66)
    bm = bmesh.new()

    def _abox(s0, s1, d0, d1, z0, z1, mi):
        sw, dw, zh = s1 - s0, d1 - d0, z1 - z0
        if sw <= 0.005 or dw <= 0.005 or zh <= 0.005:
            return
        sm, dm, zm = 0.5 * (s0 + s1), 0.5 * (d0 + d1), 0.5 * (z0 + z1)
        add_box(bm, p_a[0] + ux * sm - nx * dm, p_a[1] + uy * sm - ny * dm, zm, sw, dw, zh, mat_idx=mi, rot_z=ang)

    z_top, z_cop = 4.55, 4.64
    _abox(0.0, L_long, 0.0, D_in, 0.0, 0.85, 1)
    _abox(0.0, L_long, 0.0, D_in, 0.85, 3.96, 0)
    _abox(0.0, L_long, 0.0, 0.36, 3.96, z_top, 0)
    _abox(0.0, L_long, D_in - 0.36, D_in, 3.96, z_top, 0)
    _abox(0.0, 0.36, 0.36, D_in - 0.36, 3.96, z_top, 0)
    _abox(L_long - 0.36, L_long, 0.36, D_in - 0.36, 3.96, z_top, 0)
    _abox(-0.05, L_long + 0.05, -0.05, 0.42, z_top, z_cop, 3)
    _abox(-0.05, L_long + 0.05, D_in - 0.42, D_in + 0.05, z_top, z_cop, 3)
    _abox(-0.05, 0.42, 0.42, D_in - 0.42, z_top, z_cop, 3)
    _abox(L_long - 0.42, L_long + 0.05, 0.42, D_in - 0.42, z_top, z_cop, 3)
    _abox(0.36, L_long - 0.36, 0.36, D_in - 0.36, 3.96, 4.10, 6)
    for rs in (5.0, 10.0, 15.0, 20.0):
        if rs < L_long - 1.0:
            _abox(rs - 0.03, rs + 0.03, 0.55, D_in - 0.55, 4.10, 4.125, 7)
    for rd in (4.8, 9.6):
        if rd < D_in - 1.0:
            _abox(0.55, L_long - 0.55, rd - 0.03, rd + 0.03, 4.10, 4.125, 7)

    for face_d, out_dir in ((0.0, -1.0), (D_in, 1.0)):
        for s_op in (4.8, 12.4, 20.0):
            ow = 2.60 if abs(s_op - 12.4) < 1.0 else 1.65
            d_glass = face_d + out_dir * 0.015
            d_back = face_d - out_dir * 0.08
            _abox(s_op - ow * 0.5, s_op + ow * 0.5, min(d_back, d_glass) - 0.02, max(d_back, d_glass) + 0.02, 0.20, 3.25, 5)
            _abox(s_op - ow * 0.5 + 0.06, s_op + ow * 0.5 - 0.06, d_glass - 0.02, d_glass + 0.02, 0.24, 3.20, 4)
            for fm in (-ow * 0.5, 0.0, ow * 0.5):
                _abox(s_op + fm - 0.04, s_op + fm + 0.04, d_glass - 0.05, d_glass + 0.05, 0.20, 3.25, 3)
            for zm in (0.24, 2.45, 3.22):
                _abox(s_op - ow * 0.5, s_op + ow * 0.5, d_glass - 0.05, d_glass + 0.05, zm - 0.04, zm + 0.04, 3)
    _abox(-0.30, L_long + 0.30, D_in, D_in + 2.20, 0.015, 0.065, 2)
    _abox(-0.30, L_long + 0.30, -1.60, 0.0, 0.015, 0.065, 2)

    finish_bmesh_object(
        bm, f"Campus_{bid}_{label}",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], m_panel, m_joint],
        col,
    )


def _build_dorm_courtyard_podium(bid, pts, parent_center, mats, col, apron_reach=3.6):
    """Photo-exact 1F courtyard entrance lobby podium bridging the U-opening of every dormitory
    (OSM 1123911284/286/289, 1123911311/313/315/317/319 — grounded in step_57_shot_3.png 00:30 bottom-left!).
      - Flat-roofed pale-grey 1F entrance volume with crisp parapet coping & concrete roof panel seams
      - Cantilevered rectangular pale-grey stone entry canopy over recessed dark-mullion glazed entrance lobby
      - Clean flanking dark-framed duty-room windows (NO yellow classroom windows / AC slots!)
      - Walkable light-grey concrete entry forecourt apron meeting the exact roadside curb flush (zero road overlap!)."""
    pts_ccw = ensure_ccw(pts)
    n = len(pts_ccw)
    best_e = None
    for i in range(n):
        p1, p2 = pts_ccw[i], pts_ccw[(i + 1) % n]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        nx, ny = dy / L, -dx / L
        mx, my = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
        away_score = (mx - parent_center[0]) * nx + (my - parent_center[1]) * ny
        score = away_score + L * 0.25
        if best_e is None or score > best_e[0]:
            best_e = (score, i, p1, p2, L, dx / L, dy / L, nx, ny)
    _, _, p1, p2, L_f, ux, uy, nx, ny = best_e
    ang = math.atan2(uy, ux)
    D_in = max(4.0, max(-((p[0] - p1[0]) * nx + (p[1] - p1[1]) * ny) for p in pts_ccw))

    m_panel = _get_or_make_simple_mat("mingde_silver_panel", (0.37, 0.40, 0.43), rough=0.64)
    m_joint = _get_or_make_simple_mat("mingde_grey_pier", (0.21, 0.23, 0.25), rough=0.66)
    bm = bmesh.new()

    def _dbox(s0, s1, d0, d1, z0, z1, mi):
        sw, dw, zh = s1 - s0, d1 - d0, z1 - z0
        if sw <= 0.005 or dw <= 0.005 or zh <= 0.005:
            return
        sm, dm, zm = 0.5 * (s0 + s1), 0.5 * (d0 + d1), 0.5 * (z0 + z1)
        add_box(bm, p1[0] + ux * sm - nx * dm, p1[1] + uy * sm - ny * dm, zm, sw, dw, zh, mat_idx=mi, rot_z=ang)

    z_sof, z_top, z_cop = 3.46, 4.56, 4.65
    ent_w = min(8.2, L_f * 0.48)
    ent_a = 0.5 * (L_f - ent_w)
    ent_b = 0.5 * (L_f + ent_w)
    rec_d = 1.05

    _dbox(-0.04, L_f + 0.04, 0.0, 0.44, z_sof, z_top, 1)
    _dbox(-0.04, L_f + 0.04, D_in - 0.36, D_in, 4.04, z_top, 1)
    _dbox(0.0, 0.36, 0.40, D_in - 0.32, 4.04, z_top, 1)
    _dbox(L_f - 0.36, L_f, 0.40, D_in - 0.32, 4.04, z_top, 1)
    _dbox(-0.06, L_f + 0.06, -0.05, 0.50, z_top, z_cop, 3)
    _dbox(-0.06, L_f + 0.06, D_in - 0.42, D_in + 0.05, z_top, z_cop, 3)
    _dbox(-0.04, L_f + 0.04, -0.02, 0.02, z_top - 0.03, z_top, 5)
    _dbox(0.34, L_f - 0.34, 0.42, D_in - 0.34, 3.94, 4.08, 8)
    for ks in range(1, 4):
        rs = ks * (L_f / 4.0)
        _dbox(rs - 0.025, rs + 0.025, 0.60, D_in - 0.55, 4.08, 4.105, 9)
    _dbox(0.55, L_f - 0.55, D_in * 0.5 - 0.025, D_in * 0.5 + 0.025, 4.08, 4.105, 9)

    can_a, can_b = ent_a - 0.55, ent_b + 0.55
    _dbox(can_a, can_b, -1.25, 0.12, 3.18, 3.62, 1)
    _dbox(can_a - 0.04, can_b + 0.04, -1.29, 0.12, 3.62, 3.68, 3)
    _dbox(can_a + 0.06, can_b - 0.06, -1.20, rec_d + 0.10, 3.14, 3.20, 0)
    for s_dl in (ent_a + ent_w * 0.25, ent_a + ent_w * 0.50, ent_a + ent_w * 0.75):
        _dbox(s_dl - 0.22, s_dl + 0.22, -0.70, -0.44, 3.115, 3.145, 6)

    for fa, fb in ((0.0, ent_a), (ent_b, L_f)):
        fw = fb - fa
        _dbox(fa, fb, 0.0, 0.50, 0.0, z_sof, 1)
        if fw >= 2.2:
            wc = 0.5 * (fa + fb)
            ww = min(2.15, fw - 0.90)
            _dbox(wc - ww * 0.5, wc + ww * 0.5, -0.02, 0.12, 0.92, 2.76, 5)
            _dbox(wc - ww * 0.5 + 0.05, wc + ww * 0.5 - 0.05, -0.03, 0.04, 0.96, 2.72, 4)
            for mf in (-ww * 0.5, 0.0, ww * 0.5):
                _dbox(wc + mf - 0.036, wc + mf + 0.036, -0.05, 0.06, 0.92, 2.76, 3)
            for zm in (0.94, 2.18, 2.74):
                _dbox(wc - ww * 0.5, wc + ww * 0.5, -0.05, 0.06, zm - 0.035, zm + 0.035, 3)
            _dbox(wc - ww * 0.5 - 0.06, wc + ww * 0.5 + 0.06, -0.09, 0.06, 0.85, 0.92, 1)
    _dbox(ent_a - 0.24, ent_a, 0.45, rec_d + 0.16, 0.0, z_sof, 1)
    _dbox(ent_b, ent_b + 0.24, 0.45, rec_d + 0.16, 0.0, z_sof, 1)
    _dbox(ent_a, ent_b, rec_d + 0.22, rec_d + 0.42, 0.18, 3.22, 5)
    _dbox(ent_a, ent_b, rec_d, rec_d + 0.05, 0.18, 3.20, 4)
    n_eb = max(4, int(round(ent_w / 1.45)))
    for ki in range(n_eb + 1):
        sm = ent_a + ki * (ent_w / n_eb)
        _dbox(sm - 0.038, sm + 0.038, rec_d - 0.07, rec_d + 0.06, 0.18, 3.22, 3)
    for zm in (0.21, 2.38, 3.18):
        _dbox(ent_a, ent_b, rec_d - 0.07, rec_d + 0.06, zm - 0.038, zm + 0.038, 3)
    emid = 0.5 * (ent_a + ent_b)
    for hs in (-0.22, 0.22):
        _dbox(emid + hs - 0.015, emid + hs + 0.015, rec_d - 0.14, rec_d - 0.10, 0.98, 1.58, 7)

    _dbox(0.24, L_f - 0.24, rec_d + 0.40, D_in - 0.42, 0.0, 3.96, 5)
    _dbox(0.0, L_f, D_in - 0.42, D_in, 0.0, 4.04, 1)
    _dbox(ent_a, ent_b, D_in - 0.04, D_in + 0.04, 0.18, 3.10, 4)
    for ki in range(5):
        sm = ent_a + ki * (ent_w / 4.0)
        _dbox(sm - 0.036, sm + 0.036, D_in - 0.05, D_in + 0.06, 0.18, 3.12, 3)
    for zm in (0.21, 2.35, 3.10):
        _dbox(ent_a, ent_b, D_in - 0.05, D_in + 0.06, zm - 0.035, zm + 0.035, 3)

    _dbox(ent_a - 0.40, ent_b + 0.40, -1.15, rec_d + 0.18, 0.0, 0.18, 1)
    _dbox(ent_a - 0.85, ent_b + 0.85, -apron_reach, -1.15, 0.015, 0.068, 2)
    _dbox(0.0, L_f, -1.15, 0.02, 0.015, 0.068, 2)

    finish_bmesh_object(
        bm, f"Campus_{bid}_Dorm_Podium",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], mats["corridor_led_warm"],
         mats["steel_brushed"], m_panel, m_joint],
        col,
    )


def _build_campus_auditorium(pts, mats, col):
    """Photo-aligned modern campus Auditorium (报告厅, OSM 789741118, abutting 至美楼 west wing).
    Replaces the generic 3F classroom-corridor + orange-locker box with a cohesive Xiangyang No.4
    civic auditorium: continuous 1F pale-grey granite foyer plinth, cantilevered dark rain canopy on SW
    approach, tall vertical acoustic stone fins & narrow foyer glass slits, and recessed sky-blue roof deck."""
    pts_ccw = ensure_ccw(pts)
    n = len(pts_ccw)
    h_base, h_tot, h_par = 4.20, 13.20, 14.35
    bm = bmesh.new()
    # Mats: 0=stucco_cream, 1=granite_grey, 2=paver_plaza, 3=dark_metal, 4=arch_glass,
    #       5=dark_interior, 6=roof_blue_waterproof, 7=white_marble, 8=steel_brushed

    # Watertight base, top concrete deck, and inset sky-blue waterproof roof membrane with panel grid
    bot_vs = [bm.verts.new((x, y, 0.0)) for x, y in pts_ccw]
    top_vs = [bm.verts.new((x, y, h_tot)) for x, y in pts_ccw]
    try:
        bm.faces.new(list(reversed(bot_vs))).material_index = 1
        bm.faces.new(top_vs).material_index = 0
    except ValueError:
        pass
    from geom import _inset_poly_miter, _roof_panel_seams
    roof_in = _inset_poly_miter(pts_ccw, 0.72, max_miter_ratio=1.5)
    r_bot = [bm.verts.new((x, y, h_tot + 0.02)) for x, y in roof_in]
    r_top = [bm.verts.new((x, y, h_tot + 0.10)) for x, y in roof_in]
    try:
        bm.faces.new(r_top).material_index = 6
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((r_bot[i], r_bot[j], r_top[j], r_top[i])).material_index = 0
        _roof_panel_seams(bm, roof_in, h_tot + 0.10, poly_longest_angle(pts_ccw))
    except ValueError:
        pass

    for i in range(n):
        x1, y1 = pts_ccw[i]
        x2, y2 = pts_ccw[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 0.8:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = dy / L, -dx / L
        ang = math.atan2(uy, ux)
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)

        def _ebox(u0, u1, n_off, dep, z0, z1, mi):
            w, h = u1 - u0, z1 - z0
            if w <= 0.008 or h <= 0.008:
                return
            um = 0.5 * (u0 + u1)
            add_box(bm, x1 + ux * um + nx * n_off, y1 + uy * um + ny * n_off,
                    0.5 * (z0 + z1), w, dep, h, mat_idx=mi, rot_z=ang)

        # Roof parapet + crisp dark-metal coping + under-coping drip line
        _ebox(-0.04, L + 0.04, -0.22, 0.50, h_tot, h_par, 0)
        _ebox(-0.08, L + 0.08, -0.22, 0.64, h_par, h_par + 0.12, 3)
        _ebox(-0.04, L + 0.04, 0.04, 0.06, h_par - 0.035, h_par, 5)
        # Continuous 1F pale-grey dry-hung granite foyer plinth (z=0..h_base)
        is_south_foyer = (ny < -0.8 and L > 14.0)
        is_west_front = (nx < -0.8 and L > 20.0)
        if is_south_foyer:
            # Wide recessed glazed auditorium foyer entrance + cantilevered dark steel & glass rain canopy + walkable apron!
            _ebox(0.0, L, -0.22, 0.52, 3.55, h_base, 1)
            _ebox(0.0, 2.4, -0.22, 0.52, 0.0, 3.55, 1)
            _ebox(L - 2.4, L, -0.22, 0.52, 0.0, 3.55, 1)
            _ebox(2.4, L - 2.4, -0.85, 0.14, 0.18, 3.56, 5)
            _ebox(2.4, L - 2.4, -0.62, 0.05, 0.18, 3.54, 4)
            nb_f = max(4, int(round((L - 4.8) / 2.0)))
            for kf in range(nb_f + 1):
                uf = 2.4 + kf * ((L - 4.8) / nb_f)
                _ebox(uf - 0.045, uf + 0.045, -0.58, 0.14, 0.18, 3.56, 3)
            _ebox(2.4, L - 2.4, -0.58, 0.14, 2.52, 2.60, 3)
            # Sleek cantilevered dark-metal rain canopy & granite approach steps/apron
            _ebox(1.8, L - 1.8, 0.72, 2.35, 3.60, 3.82, 3)
            _ebox(2.1, L - 2.1, 0.80, 2.05, 3.82, 3.87, 4)
            _ebox(0.8, L - 0.8, 0.65, 2.40, 0.0, 0.18, 1)
            _ebox(0.2, L - 0.2, 2.55, 4.20, 0.015, 0.068, 2)
        else:
            _ebox(0.0, L, -0.22, 0.52, 0.0, h_base, 1)
            if L >= 8.0 and not (nx > 0.8 and L > 18.0):  # skip internal junction edge abutting 至美楼
                n_sl = max(2, int(round((L - 2.0) / 3.4)))
                st = (L - 2.0) / n_sl
                for ks in range(n_sl):
                    uc = 1.0 + (ks + 0.5) * st
                    _ebox(uc - 0.34, uc + 0.34, -0.02, 0.14, 0.75, 3.25, 5)
                    _ebox(uc - 0.30, uc + 0.30, 0.02, 0.05, 0.78, 3.22, 4)
                    _ebox(uc - 0.34, uc + 0.34, 0.03, 0.08, 2.45, 2.51, 3)
        # Upper acoustic auditorium wall (z=h_base..h_tot): solid dry-hung cream stone + tall vertical architectural fins & rhythmic vertical glass slits!
        _ebox(0.0, L, -0.22, 0.52, h_base, h_tot, 0)
        _ebox(0.0, L, 0.05, 0.14, h_base - 0.06, h_base + 0.06, 1)
        if L >= 10.0 and not (nx > 0.8 and L > 18.0):
            # Tall architectural vertical acoustic stone ribs / narrow vertical slit glazing (ZERO classroom windows!)
            n_fin = max(4, int(round((L - 2.4) / 2.2)))
            st_f = (L - 2.4) / n_fin
            for kf in range(n_fin):
                uf = 1.2 + (kf + 0.5) * st_f
                if (is_west_front or is_south_foyer) and kf % 3 == 1:
                    # Tall recessed dark vertical foyer light slot
                    _ebox(uf - 0.36, uf + 0.36, -0.02, 0.14, h_base + 1.15, h_tot - 1.20, 5)
                    _ebox(uf - 0.32, uf + 0.32, 0.02, 0.05, h_base + 1.18, h_tot - 1.23, 4)
                    for zt_s in (h_base + 3.4, h_base + 6.0):
                        _ebox(uf - 0.34, uf + 0.34, 0.04, 0.08, zt_s - 0.03, zt_s + 0.03, 3)
                else:
                    # Subtle proud vertical stone pilaster fin giving monumental auditorium rhythm
                    _ebox(uf - 0.14, uf + 0.14, 0.12, 0.24, h_base + 0.30, h_tot - 0.30, 0)

    finish_bmesh_object(
        bm, "Campus_789741118_Auditorium",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], mats.get("roof_blue_waterproof", mats["dark_roof"]),
         mats["white_marble"], mats["steel_brushed"]],
        col,
    )


def _build_west_gatehouse(mats, col):
    """Compact modern pale-stone West Gate security guardhouse (OSM 1123911266), tucked cleanly
    north-east of the West Gate north pier (100% clear of the asphalt roadway, gate pier, and red banner!)."""
    gx, gy, gang = -221.4, -58.8, -math.pi * 0.5 + 0.155
    bm = bmesh.new()
    # Mats: 0=stucco_cream, 1=granite_grey, 2=paver_plaza, 3=dark_metal, 4=arch_glass, 5=dark_interior
    W, D, H = 5.2, 6.8, 3.65
    _zbox(bm, gx, gy, gang, 0.0, 0.0, 0.0, 0.72, W, D, 1)
    _zbox(bm, gx, gy, gang, 0.0, 0.0, 0.72, H, W, D, 0)
    # Sleek cantilevered overhanging dark-metal fascia roof eaves + coping
    _zbox(bm, gx, gy, gang, 0.0, 0.0, H, H + 0.36, W + 0.90, D + 0.90, 3)
    _zbox(bm, gx, gy, gang, 0.0, 0.0, H + 0.36, H + 0.44, W + 0.30, D + 0.30, 1)
    # Clean dark-aluminum security observation windows on road-facing (+X = South) & gate-facing (-Y = West) sides!
    _zbox(bm, gx, gy, gang,  W * 0.5 + 0.02, 0.0, 1.05, 2.75, 0.10, 4.20, 5)
    _zbox(bm, gx, gy, gang,  W * 0.5 + 0.04, 0.0, 1.08, 2.72, 0.04, 4.10, 4)
    for my_w in (-2.05, -0.70, 0.70, 2.05):
        _zbox(bm, gx, gy, gang,  W * 0.5 + 0.06, my_w, 1.05, 2.75, 0.10, 0.08, 3)
    _zbox(bm, gx, gy, gang,  W * 0.5 + 0.06, 0.0, 2.72, 2.80, 0.10, 4.24, 3)
    _zbox(bm, gx, gy, gang,  W * 0.5 + 0.06, 0.0, 1.02, 1.10, 0.14, 4.28, 3)
    _zbox(bm, gx, gy, gang, 0.0, -D * 0.5 - 0.02, 1.05, 2.75, 2.80, 0.10, 5)
    _zbox(bm, gx, gy, gang, 0.0, -D * 0.5 - 0.04, 1.08, 2.72, 2.70, 0.04, 4)
    for mx_w in (-1.35, 0.0, 1.35):
        _zbox(bm, gx, gy, gang, mx_w, -D * 0.5 - 0.06, 1.05, 2.75, 0.08, 0.10, 3)
    _zbox(bm, gx, gy, gang, 0.0, -D * 0.5 - 0.06, 2.72, 2.80, 2.84, 0.10, 3)
    _zbox(bm, gx, gy, gang, 0.0, -D * 0.5 - 0.06, 1.02, 1.10, 2.88, 0.14, 3)
    # Clean perimeter granite apron (clear of road!)
    _zbox(bm, gx, gy, gang, 0.0, 0.0, 0.015, 0.065, W + 1.4, D + 1.4, 2)
    finish_bmesh_object(
        bm, "Campus_1123911266_WestGatehouse",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"]],
        col,
    )


def _build_west_field_stand(pts, mats, col):
    """Open-air tiered announcer's & spectator stand beside the West Sports Field (OSM 1123911258).
    Replaces the generic 2F yellow-windowed classroom box with a track-facing concrete bleacher stand,
    rear announcer cabin with observation glazing, and a sleek cantilevered shade roof canopy."""
    pts_ccw = ensure_ccw(pts)
    # e00 faces WEST onto the running track & soccer pitch (nx < -0.8, L=11.9m, depth ~6.2m)
    best_w = None
    n = len(pts_ccw)
    for i in range(n):
        pa, pb = pts_ccw[i], pts_ccw[(i + 1) % n]
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        L = math.hypot(dx, dy)
        if L > 8.0 and (dy / L) < -0.8:
            best_w = (pa, pb, L, dx / L, dy / L, dy / L, -dx / L)
            break
    pa, pb, L_f, ux, uy, nx, ny = best_w
    ang = math.atan2(uy, ux)
    D_in = max(-((p[0] - pa[0]) * nx + (p[1] - pa[1]) * ny) for p in pts_ccw)
    m_blue = _get_or_make_simple_mat("grandstand_blue", (0.14, 0.36, 0.56), rough=0.68)
    bm = bmesh.new()

    def _sbox(s0, s1, d0, d1, z0, z1, mi):
        sw, dw, zh = s1 - s0, d1 - d0, z1 - z0
        if sw <= 0.005 or dw <= 0.005 or zh <= 0.005:
            return
        sm, dm, zm = 0.5 * (s0 + s1), 0.5 * (d0 + d1), 0.5 * (z0 + z1)
        add_box(bm, pa[0] + ux * sm - nx * dm, pa[1] + uy * sm - ny * dm, zm, sw, dw, zh, mat_idx=mi, rot_z=ang)

    # Concrete plinth + 5 tiered spectator seating steps facing west onto the track
    _sbox(0.0, L_f, 0.0, D_in, 0.0, 0.65, 1)
    for k in range(5):
        dk0, dk1 = 0.35 + k * 0.72, 0.35 + (k + 1) * 0.72
        zk = 0.65 + (k + 1) * 0.42
        _sbox(0.45, L_f - 0.45, dk0, dk1, 0.65, zk, 1)
        _sbox(0.55, L_f - 0.55, dk0 + 0.08, dk1 - 0.08, zk, zk + 0.09, 6)
    # Stepped side cheek walls + brushed-steel trackfront safety rail
    for sa, sb in ((0.0, 0.45), (L_f - 0.45, L_f)):
        _sbox(sa, sb, 0.0, D_in, 0.65, 3.25, 0)
    _sbox(0.45, L_f - 0.45, 0.12, 0.22, 1.55, 1.62, 5)
    for ks in range(6):
        su = 0.55 + ks * ((L_f - 1.10) / 5.0)
        _sbox(su - 0.03, su + 0.03, 0.12, 0.22, 0.65, 1.62, 5)
    # Rear elevated announcer cabin (d in [3.95..D_in], z=0.65..5.65m) with wide dark-framed track observation window!
    _sbox(0.0, L_f, 3.95, D_in, 0.65, 5.65, 0)
    _sbox(1.4, L_f - 1.4, 3.88, 4.02, 3.35, 4.95, 4)
    _sbox(1.4, L_f - 1.4, 3.84, 3.96, 3.35, 4.95, 3)
    for km in range(5):
        um = 1.4 + km * ((L_f - 2.8) / 4.0)
        _sbox(um - 0.04, um + 0.04, 3.82, 3.96, 3.35, 4.95, 2)
    # Sleek cantilevered white-and-dark-steel roof shade canopy projecting forward over the tiered seating!
    _sbox(-0.35, L_f + 0.35, -0.65, D_in + 0.35, 5.65, 5.95, 0)
    _sbox(-0.42, L_f + 0.42, -0.72, D_in + 0.42, 5.95, 6.08, 2)
    for sc in (0.35, L_f - 0.35):
        _sbox(sc - 0.14, sc + 0.14, 0.30, 0.58, 0.65, 5.65, 2)

    finish_bmesh_object(
        bm, "Campus_1123911258_WestField_Stand",
        [mats["stucco_cream"], mats["granite_grey"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], mats["steel_brushed"], m_blue],
        col,
    )


def _build_campus_utility_pavilion(bid, pts, mats, col, label):
    """Clean modern flat-roofed 1F campus utility/service pavilion replacing generic yellow-windowed
    classroom boxes (OSM 1123911336, 789741120 配电房, 789741124, 1123911259, 1123911260, 1123911261)."""
    pts_ccw = ensure_ccw(pts)
    n = len(pts_ccw)
    h_body, h_par = 3.85, 4.42
    m_panel = _get_or_make_simple_mat("mingde_silver_panel", (0.37, 0.40, 0.43), rough=0.64)
    bm = bmesh.new()
    # Mats: 0=stucco_cream, 1=granite_grey, 2=paver_plaza, 3=dark_metal, 4=arch_glass, 5=dark_interior, 6=mingde_silver_panel
    bot_vs = [bm.verts.new((x, y, 0.0)) for x, y in pts_ccw]
    top_vs = [bm.verts.new((x, y, h_body)) for x, y in pts_ccw]
    try:
        bm.faces.new(list(reversed(bot_vs))).material_index = 1
        bm.faces.new(top_vs).material_index = 6
    except ValueError:
        pass

    for i in range(n):
        x1, y1 = pts_ccw[i]
        x2, y2 = pts_ccw[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 0.6:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = dy / L, -dx / L
        ang = math.atan2(uy, ux)
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        # Base granite plinth + clean cream stone wall + hollow roof parapet & dark-metal coping
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, 0.42, L + 0.06, 0.40, 0.84, mat_idx=1, rot_z=ang)
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, 0.84 + (h_body - 0.84) * 0.5, L + 0.06, 0.40, h_body - 0.84, mat_idx=0, rot_z=ang)
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, h_body + (h_par - h_body) * 0.5, L + 0.06, 0.36, h_par - h_body, mat_idx=0, rot_z=ang)
        add_box(bm, mx - nx * 0.18, my - ny * 0.18, h_par + 0.045, L + 0.14, 0.46, 0.09, mat_idx=3, rot_z=ang)
        # Compact perimeter stone drip apron
        add_box(bm, mx + nx * 0.55, my + ny * 0.55, 0.04, L + 0.90, 1.15, 0.05, mat_idx=2, rot_z=ang)
        # Clean dark-metal architectural ventilation louvers & recessed steel utility door on long faces
        if L >= 6.5:
            n_op = max(1, int((L - 2.0) / 5.5))
            st = (L - 2.0) / n_op
            for ko in range(n_op):
                uo = 1.0 + (ko + 0.5) * st
                ox, oy = x1 + ux * uo, y1 + uy * uo
                if i == 0 and ko == 0:
                    # Recessed dark steel double utility door
                    add_box(bm, ox + nx * 0.02, oy + ny * 0.02, 1.25, 1.75, 0.08, 2.30, mat_idx=3, rot_z=ang)
                    add_box(bm, ox + nx * 0.06, oy + ny * 0.06, 1.25, 1.56, 0.04, 2.18, mat_idx=5, rot_z=ang)
                else:
                    # High horizontal architectural louver grille (NO yellow classroom windows!)
                    add_box(bm, ox + nx * 0.03, oy + ny * 0.03, 2.45, 2.10, 0.08, 0.88, mat_idx=5, rot_z=ang)
                    for kl in range(5):
                        zl = 2.08 + kl * 0.18
                        add_box(bm, ox + nx * 0.07, oy + ny * 0.07, zl, 2.04, 0.06, 0.05, mat_idx=3, rot_z=ang)

    finish_bmesh_object(
        bm, f"Campus_{bid}_{label}",
        [mats["stucco_cream"], mats["granite_grey"], mats["paver_plaza"], mats["dark_metal"],
         mats["arch_glass"], mats["dark_interior"], m_panel],
        col,
    )


def build_campus_arch(osm_data, mats, *, daytime):
    col = get_collection("Campus_Arch")
    _build_grounds_and_fence(osm_data, mats, col, daytime=daytime)
    _build_crest_flag_westgate(mats, col, daytime=daytime)

    hero_ids = {789820714, 789820715, 789820655, 1123911267, 1124148393, 823115634, 823115635, 1123911287}
    # 1F convenience store cutouts inside 抱玉楼 (boys' north wing, OSM 1123911287) & 兰质楼 (girls' mirror north wing)
    dorm_store_cutouts = {
        1123911285: (-37.55, 191.10, 0.1566, 17.85, 4.95),
        1123911314: (128.65, 196.49, 0.1550, 17.85, 4.95),
    }
    dorm_kw = ("玉楼", "兰", "宿舍")
    teach_kw = ("明德楼", "立德楼", "厚德楼", "至善楼", "至真楼", "至美楼", "报告厅", "百味轩", "思味轩")
    dorm_podium_parent = {
        1123911284: (1123911283, 5.55),  # 楚玉楼 1F 门厅 (road curb ~6.29m)
        1123911286: (1123911285, 5.25),  # 抱玉楼 1F 门厅 (road curb ~5.97m)
        1123911289: (1123911288, 3.85),  # 荆玉楼 1F 门厅 (road curb ~4.62m)
        1123911311: (1123911310, 3.15),  # 女生创新宿舍 1F 门厅 (road curb ~3.85m)
        1123911313: (1123911312, 3.40),  # 教职工宿舍 1F 门厅 (road curb ~4.12m)
        1123911315: (1123911314, 3.35),  # 兰质楼 1F 门厅 (road curb ~4.10m)
        1123911317: (1123911316, 2.75),  # 兰蕙楼 1F 门厅 (road curb ~3.43m)
        1123911319: (1123911318, 4.60),  # 兰心楼 1F 门厅 (road curb ~5.34m)
    }
    bldg_centers = {
        b["id"]: poly_center(poly_osm_to_bl(b["points"]))
        for b in osm_data.get("campusBuildings", [])
    }

    bm_solar, bldg_count = bmesh.new(), 0
    for idx, b in enumerate(osm_data.get("campusBuildings", [])):
        bid, name, pts = b["id"], b.get("name") or f"Campus_Bldg_{b['id']}", poly_osm_to_bl(b["points"])
        if bid == 789820714:
            _build_south_gate(b, mats, col, daytime=daytime)
            _build_open_book(_norm_ang(poly_longest_angle(pts)), mats, col)
            continue
        if daytime and bid in (1124148388, 1124148385, 789741119):
            # Mingde/Lide lobbies and the stepped Zhimei envelope are assembled separately.
            bldg_count += 1
            continue
        if daytime and bid == 1124148442:
            _build_east_grandstand(mats, col)
            bldg_count += 1
            continue
        if daytime and bid == 1124148391:
            _build_zhizhen_se_podium(pts, mats, col)
            bldg_count += 1
            continue
        if daytime and bid == 1123911309:
            _build_houde_west_podium(pts, mats, col)
            bldg_count += 1
            continue
        if daytime and bid in (1124148386, 1124148389):
            _build_courtyard_1f_annex(bid, pts, mats, col, "Lide_SE_Annex" if bid == 1124148386 else "Mingde_SW_Annex")
            bldg_count += 1
            continue
        if daytime and bid in dorm_podium_parent:
            par_id, ap_reach = dorm_podium_parent[bid]
            _build_dorm_courtyard_podium(bid, pts, bldg_centers[par_id], mats, col, apron_reach=ap_reach)
            bldg_count += 1
            continue
        if daytime and bid == 789741118:
            _build_campus_auditorium(pts, mats, col)
            bldg_count += 1
            continue
        if daytime and bid == 1123911266:
            _build_west_gatehouse(mats, col)
            bldg_count += 1
            continue
        if daytime and bid == 1123911258:
            _build_west_field_stand(pts, mats, col)
            bldg_count += 1
            continue
        utility_labels = {
            1123911336: "Xuehai_South_Pavilion",
            789741120:  "Substation_789741120",
            789741124:  "North_Service_Pavilion",
            1123911259: "WestField_Service_N",
            1123911260: "WestField_Service_NW",
            1123911261: "WestField_Service_S",
        }
        if daytime and bid in utility_labels:
            _build_campus_utility_pavilion(bid, pts, mats, col, utility_labels[bid])
            bldg_count += 1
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
            # Photo-exact 6-floor U-shaped dormitories (step_57_shot_3.png: 6 x 3.2m = 19.2m)
            floors, fh, st = 6, 3.2, "campus_dorm"
        elif b.get("building") == "grandstand":
            floors, fh, st = 2, 3.6, "campus_teaching"
        elif bid == 789741119:
            # 至美楼 keeps 5F (19.0m) matching Zhimei_Louvered_Facade & Grand Atrium!
            floors, fh, st = 5, 3.8, "campus_teaching"
        elif is_teach:
            # Verified 1:1 5-story teaching buildings across all 5 main teaching blocks (1F grey plinth + recessed 2F + 3F-5F cantilevered cream mass = 19.0m)!
            floors, fh, st = 5, 3.8, "campus_teaching"
        else:
            floors, fh, st = int(b.get("levels") or 1), 3.6, "campus_teaching"

        front_south = {1124148390: (4, "zhizhen_south"), 1124148392: (11, "zhishan_south")}
        solid_map = {1124148390: (5,)}
        gable_notch_map = {1124148390: (6, 2.95)}
        stair_pair_map = {1124148390: (11, 12)}
        corridor_edge_map = {
            1123911308: (8,),        # 厚德楼 north courtyard wall facing south (step_57_shot_4.png 00:35)
            1124148384: (5, 15),     # 立德楼 north & south courtyard inner walls (step_25.png 00:23)
            1124148387: (8, 18),     # 明德楼 north & south courtyard inner walls (step_57_shot_1.png 00:20)
        }
        custom_edge_map = {
            1123911308: {
                0:  "houde_nw_tower_west",
                5:  "houde_nw_bays",
                6:  "houde_nw_block",
                12: "houde_sw_west",
                13: "houde_sw_south",
                23: "houde_north_main",
                24: "houde_north_portal",
            },
        }
        obj = build_detailed_building(
            f"Campus_{bid}_{name}", pts, floors, fh, mats, col, style=st,
            walkable_court=daytime and bid == 1124148387,
            plaza_wing=PLAZA_WINGS.get(bid) if daytime else None,
            tower_edge=PLAZA_TOWERS.get(bid) if daytime else None,
            store_cutout=dorm_store_cutouts.get(bid),
            south_facade=front_south.get(bid) if daytime else None,
            solid_edges=solid_map.get(bid) if daytime else None,
            gable_notch=gable_notch_map.get(bid) if daytime else None,
            stair_tower_pair=stair_pair_map.get(bid) if daytime else None,
            corridor_edges=corridor_edge_map.get(bid) if daytime else None,
            custom_edges=custom_edge_map.get(bid) if daytime else None,
            seed=100 + idx, add_ac=is_dorm or is_teach,
            add_penthouse=(floors >= 4) and not (daytime and bid == 1123911308),
        )
        if obj:
            bldg_count += 1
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
                build_detailed_building(f"Campus_BoysAdvDorm_{j}", o_pts, 6, 3.2, mats, col, style="campus_dorm", seed=88 + j)
                _add_dorm_solar_panels(bm_solar, o_pts, 6 * 3.2, _norm_ang(poly_longest_angle(o_pts)))
                bldg_count += 1
        elif rid in (15030685, 15034905):
            create_ground_polygon(f"Campus_Track_{rid}", poly_osm_to_bl(r["outers"][0]), 0.035, mats["track_red"], col)

    solar_pv_dorm = _get_or_make_simple_mat("dorm_solar_collector", (0.028, 0.055, 0.125), rough=0.16, metal=0.35, coat=0.78, coat_rough=0.06)
    finish_bmesh_object(bm_solar, "Dorm_Rooftop_Solar_Heaters", [mats["steel_brushed"], solar_pv_dorm, mats["dark_metal"]], col)
    gym_info = _build_zhishan_rotunda_and_gym_vault(r_gym, mats, col, daytime=daytime)
    _build_zhimei_facade(mats, col, daytime=daytime)
    _build_teaching_rooftop_equipment(osm_data, mats, col, daytime=daytime)
    _build_colonnades_plaques_banners(osm_data, mats, col, daytime=daytime)
    crest_plaques = _build_corner_stair_crest_plaques(osm_data, mats, col, daytime=daytime)
    if daytime:
        # Keep the pedestrian links to the two noticeboards and the dorm sidewalk.
        paths = bmesh.new()
        for x, y, ang, offset, length in (
            (-32.2, -64.5, math.pi * 0.5 + 0.155, -2.7, 16.4),
            (50.2, -16.5, math.pi * 0.5 + 0.153, 3.3, 9.0),
        ):
            _zbox(paths, x, y, ang, 0, offset, 0, 0.078, 3.2, length, 0)
        _zbox(paths, 142.0, 162.8, 0.145, -12.5, 0, 0, 0.078, 22, 2.5, 0)
        finish_bmesh_object(paths, "Campus_Pedestrian_Links", [mats["paver_dark"]], col)
        campus_bikes = 0
    else:
        campus_bikes = _build_campus_bike_racks(mats, col)
    kiosks = _build_campus_wayfinding_kiosks(mats, col, daytime)
    trash_stations = _build_campus_trash_stations(mats, col)

    return {
        "campus_buildings": bldg_count,
        "hero_landmarks": 6,
        "culture_pillars": 8,
        "led_screens": 2,
        "bollards": 24,
        "crest_plaques": crest_plaques,
        "campus_bicycles": campus_bikes,
        "wayfinding_kiosks": kiosks,
        "trash_stations": trash_stations,
        "gym_teleport": gym_info["teleport"] if gym_info else None,
    }
