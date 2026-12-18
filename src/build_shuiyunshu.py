"""1:1 Metric Builder for 冠通·水云墅三期（桃李湾）, Main East Gate, West-Gate 陪读商业街,
and Central New-Chinese Courtyard Garden & Walk-In 桃李亭 in Blender 4.5 + Cycles."""
import math
import random
import bmesh
from mathutils import Vector, Matrix
import bpy
import geom

TOWER_FLOORS = [14, 15, 16, 12, 13, 15, 16, 14, 11, 12, 13]
RETAIL_SIGNS = [
    "sign_shop_beef_noodle",
    "sign_shop_stationery",
    "sign_shop_bakery",
    "sign_shop_mart",
]


def _xf(ox, oy, rot_z, lx, ly):
    c, s = math.cos(rot_z), math.sin(rot_z)
    return (ox + lx * c - ly * s, oy + lx * s + ly * c)


def _get_or_make_mat(mats, name, color, rough=0.5, metal=0.0, coat=0.0, emit_col=None, emit_str=0.0):
    if mats and name in mats:
        return mats[name]
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if coat > 0.0 and "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
            bsdf.inputs["Coat Roughness"].default_value = max(0.02, rough * 0.5)
        if emit_str > 0.0 and emit_col is not None:
            bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit_str
    return m


def _get_shuiyunshu_glass(mats):
    g_dark = mats.get("glass_shuiyunshu_dark") or _get_or_make_mat(
        None, "glass_shuiyunshu_dark", (0.04, 0.07, 0.10), rough=0.05, metal=0.36, coat=0.92
    )
    g_warm = mats.get("glass_shuiyunshu_warm") or _get_or_make_mat(
        None, "glass_shuiyunshu_warm", (0.36, 0.28, 0.19), rough=0.12, metal=0.18,
        coat=0.75, emit_col=(0.96, 0.75, 0.44), emit_str=0.55,
    )
    return g_dark, g_warm


def _add_disk_z(bm, cx, cy, cz, radius, mat_idx, segs=16, flip=False):
    vs = [
        bm.verts.new((cx + radius * math.cos(2 * math.pi * i / segs),
                      cy + radius * math.sin(2 * math.pi * i / segs), cz))
        for i in range(segs)
    ]
    if flip:
        vs.reverse()
    f = bm.faces.new(vs)
    f.material_index = mat_idx


def _add_cyl_z(bm, cx, cy, z0, z1, r, mat_idx, segs=14, smooth=True):
    mid = (cx, cy, (z0 + z1) * 0.5)
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r, radius2=r, depth=(z1 - z0), matrix=Matrix.Translation(mid),
    )
    visited = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            if f not in visited:
                visited.add(f)
                f.material_index = mat_idx
                if smooth:
                    f.smooth = True


def _add_ring_z(bm, cx, cy, z0, z1, r_in, r_out, mat_idx, segs=16):
    """Hollow recessed downlight trim bezel collar."""
    vb_i, vb_o, vt_i, vt_o = [], [], [], []
    for i in range(segs):
        a = math.tau * i / segs
        ca, sa = math.cos(a), math.sin(a)
        vb_i.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)))
        vb_o.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)))
        vt_i.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)))
        vt_o.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        for verts in (
            (vb_o[i], vb_o[j], vt_o[j], vt_o[i]),  # outer wall
            (vb_i[j], vb_i[i], vt_i[i], vt_i[j]),  # inner wall
            (vb_i[i], vb_i[j], vb_o[j], vb_o[i]),  # bottom rim
            (vt_o[i], vt_o[j], vt_i[j], vt_i[i]),  # top rim
        ):
            f = bm.faces.new(verts)
            f.material_index = mat_idx
            f.smooth = True


def _add_shrub_cluster(bm, cx, cy, z_base, sx, sy, seed, leaf_mi_a, leaf_mi_b, stem_mi):
    """Fill a planter trough with dense layered organic 3D leafy green shrub clusters & twigs (zero smooth egg blobs!)."""
    rng = random.Random(seed)
    area = sx * sy
    # Woody branching stems rising from dark mulch bed
    n_stems = max(10, min(28, int(area * 6.5)))
    for _ in range(n_stems):
        px = cx + rng.uniform(-sx * 0.42, sx * 0.42)
        py = cy + rng.uniform(-sy * 0.42, sy * 0.42)
        sh = rng.uniform(0.24, 0.46)
        _add_cyl_z(bm, px, py, z_base - 0.04, z_base + sh, 0.014, stem_mi, segs=5, smooth=False)

    # Dense overlapping 3D rounded-leaf sprig clusters arranged into organic mounded bushes
    n_bushes = max(7, min(18, int(area * 4.5)))
    for b_i in range(n_bushes):
        ux = rng.uniform(-0.42, 0.42)
        uy = rng.uniform(-0.42, 0.42)
        bx = cx + ux * sx
        by = cy + uy * sy
        edge_fade = 1.0 - 0.35 * max(abs(ux), abs(uy)) * 2.0
        b_rad = rng.uniform(0.22, 0.34) * (0.85 + 0.25 * max(0.0, edge_fade))
        b_h = rng.uniform(0.32, 0.56) * (0.82 + 0.35 * max(0.0, edge_fade))
        if b_i % 4 == 0:
            b_h += rng.uniform(0.10, 0.18)
        n_leaves = 46
        for _ in range(n_leaves):
            # Sample points biased near outer leafy crown shell of each bush mound
            theta = rng.uniform(0.0, math.tau)
            phi = rng.uniform(0.08, math.pi * 0.56)
            rr = rng.uniform(0.45, 1.05)
            lx = bx + math.cos(theta) * math.sin(phi) * b_rad * rr
            ly = by + math.sin(theta) * math.sin(phi) * b_rad * rr
            lz = z_base + 0.04 + math.cos(phi) * b_h * rr
            lw = rng.uniform(0.055, 0.095)
            ll = rng.uniform(0.085, 0.145)
            # Outward-leaning cupped rounded-oval leaf (6 verts, 2 quads)
            yaw = theta + rng.uniform(-0.65, 0.65)
            pitch = rng.uniform(0.22, 0.92)
            roll = rng.uniform(-0.45, 0.45)
            m = (
                Matrix.Translation((lx, ly, lz))
                @ Matrix.Rotation(yaw, 4, "Z")
                @ Matrix.Rotation(pitch, 4, "X")
                @ Matrix.Rotation(roll, 4, "Y")
            )
            p0 = m @ Vector((0.0, 0.0, 0.0))
            p1 = m @ Vector((-lw * 0.52, ll * 0.38, 0.012))
            p2 = m @ Vector((-lw * 0.34, ll * 0.82, 0.004))
            p3 = m @ Vector((0.0, ll, -0.010))
            p4 = m @ Vector((lw * 0.34, ll * 0.82, 0.004))
            p5 = m @ Vector((lw * 0.52, ll * 0.38, 0.012))
            v0, v1, v2, v3, v4, v5 = (bm.verts.new(p) for p in (p0, p1, p2, p3, p4, p5))
            mi = leaf_mi_a if rng.random() < 0.58 else leaf_mi_b
            for verts in ((v0, v1, v2, v5), (v5, v2, v3, v4)):
                try:
                    f = bm.faces.new(verts)
                    f.material_index = mi
                    f.smooth = True
                except ValueError:
                    pass


def _build_ground_and_fence(osm_data, mats, col):
    area_pts = geom.poly_osm_to_bl(osm_data["areas"]["shuiyunshu3"]["points"])
    geom.create_ground_polygon("Shuiyunshu3_Lawn", area_pts, 0.03, mats["lawn_grass"], col)

    # Wide granite-paved entrance forecourt apron bridging Yuliangping Ave west sidewalk all the way into courtyard
    forecourt_pts = [(-344.0, -135.5), (-280.5, -131.5), (-282.5, -101.0), (-346.0, -103.5)]
    geom.create_ground_polygon("Shuiyunshu3_Forecourt", forecourt_pts, 0.074, mats["paver_plaza"], col)

    # Perimeter stone-base + bronze iron picket fence along South, West, and North edges
    bm = bmesh.new()
    fence_chain = [area_pts[11]] + area_pts[0:7]
    for k in range(len(fence_chain) - 1):
        x1, y1 = fence_chain[k]
        x2, y2 = fence_chain[k + 1]
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len < 1.0:
            continue
        ang = math.atan2(dy, dx)
        ux, uy = dx / seg_len, dy / seg_len
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        geom.add_box(bm, mx, my, 0.28, seg_len, 0.34, 0.56, mat_idx=0, rot_z=ang)
        geom.add_box(bm, mx, my, 0.72, seg_len, 0.06, 0.06, mat_idx=1, rot_z=ang)
        geom.add_box(bm, mx, my, 1.92, seg_len, 0.06, 0.06, mat_idx=1, rot_z=ang)

        n_spans = max(1, int(seg_len / 5.8))
        span = seg_len / n_spans
        for s_i in range(n_spans + 1):
            px, py = x1 + ux * (s_i * span), y1 + uy * (s_i * span)
            geom.add_box(bm, px, py, 1.08, 0.46, 0.46, 2.16, mat_idx=0, rot_z=ang)
            geom.add_box(bm, px, py, 2.20, 0.54, 0.54, 0.09, mat_idx=1, rot_z=ang)
            if s_i < n_spans:
                n_pick = max(2, int((span - 0.5) / 0.32))
                for p_i in range(1, n_pick):
                    d = s_i * span + 0.25 + p_i * ((span - 0.5) / n_pick)
                    geom.add_box(bm, x1 + ux * d, y1 + uy * d, 1.32, 0.035, 0.035, 1.28, mat_idx=1, rot_z=ang)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_PerimeterFence", [mats["granite_warm"], mats["bronze_metal"]], col)


def _build_main_east_gate(mats, col):
    """Photo-exact 冠通·水云墅三期（桃李湾）东主大门 + full forecourt driveway, bollards, barriers & signage."""
    gx, gy, grot = -328.0, -118.0, -0.16
    bm = bmesh.new()

    g_dark, g_warm = _get_shuiyunshu_glass(mats)
    mat_champagne = _get_or_make_mat(None, "champagne_gold_sign", (0.85, 0.73, 0.49), rough=0.22, metal=0.94)
    mat_downlight = _get_or_make_mat(
        None, "downlight_3000k_core", (1.0, 0.84, 0.58), rough=0.18,
        emit_col=(1.0, 0.78, 0.50), emit_str=6.5,
    )
    mat_mulch = mats.get("garden_mulch") or _get_or_make_mat(None, "garden_mulch_fb", (0.09, 0.06, 0.04), rough=0.95)
    mat_ic_led = _get_or_make_mat(None, "intercom_led_cyan", (0.28, 0.58, 0.85), rough=0.20, emit_col=(0.30, 0.65, 0.95), emit_str=1.6)
    mat_lpr_led = _get_or_make_mat(None, "lpr_led_amber", (0.85, 0.58, 0.18), rough=0.25, emit_col=(0.95, 0.66, 0.22), emit_str=1.4)

    # 0=bronze, 1=granite_warm, 2=stone_tan, 3=red_brick, 4=champagne_gold,
    # 5=glass_dark, 6=dark_int, 7=downlight_3000k, 8=garden_mulch, 9=paver_dark,
    # 10=glass_warm, 11=asphalt_worn, 12=road_white, 13=steel_brushed,
    # 14=dark_metal, 15=crimson_metal, 16=leaf_shrub, 17=leaf_camphor,
    # 18=bark_dark, 19=granite_grey, 20=intercom_led, 21=lpr_led
    gate_mats = [
        mats["bronze_metal"], mats["granite_warm"], mats["stone_base_tan"],
        mats["red_brick"], mat_champagne, g_dark,
        mats["dark_interior"], mat_downlight, mat_mulch, mats["paver_dark"],
        g_warm, mats["asphalt_worn"], mats["road_white"], mats["steel_brushed"],
        mats["dark_metal"], mats["crimson_metal"], mats["leaf_shrub"], mats["leaf_camphor"],
        mats["bark_dark"], mats["granite_grey"], mat_ic_led, mat_lpr_led,
    ]

    def box(lx, ly, cz, sx, sy, sz, mi, rz_off=0.0):
        wx, wy = _xf(gx, gy, grot, lx, ly)
        geom.add_box(bm, wx, wy, cz, sx, sy, sz, mat_idx=mi, rot_z=grot + rz_off)

    def tilted_box(lx, ly, cz, sx, sy, sz, mi, rx_off=0.0):
        wx, wy = _xf(gx, gy, grot, lx, ly)
        xf = (
            Matrix.Translation((wx, wy, cz))
            @ Matrix.Rotation(grot, 4, "Z")
            @ Matrix.Rotation(rx_off, 4, "X")
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
        visited = set()
        for v in ret["verts"]:
            for f in v.link_faces:
                if f not in visited:
                    visited.add(f)
                    f.material_index = mi

    # === 1. Forecourt Charcoal Asphalt Driveway, Raised Granite Curbs, Crosswalk, Drain Grate & Traffic Islands ===
    # Asphalt vehicle driveway cleanly spanning gate opening & approaching Yuliangping Ave (z_top=0.098)
    box(17.5, 0.0, 0.068, 59.0, 14.4, 0.06, 11)
    # Raised light-granite pedestrian sidewalks framing driveway (z_top=0.22 -> 0.122m crisp curb reveal)
    box(0.4, -8.9, 0.14, 20.8, 3.4, 0.16, 1)    # south sidewalk beside gate wing
    box(28.0, -7.95, 0.14, 34.4, 1.5, 0.16, 1)  # south sidewalk skirting Retail 2 north wall (ly=-8.8)
    box(17.5, 9.7, 0.14, 55.0, 5.0, 0.16, 1)    # north sidewalk framing driveway
    # Crisp granite curb stones along both driveway edges
    box(17.5, -7.22, 0.155, 55.0, 0.24, 0.19, 19)
    box(17.5, 7.22, 0.155, 55.0, 0.24, 0.19, 19)
    # Crisp white lane edge lines, center lane guides, zebra crosswalk & stop bars (z=0.105)
    for ly_edge in (-6.72, -2.26, 2.26, 6.72):
        box(24.5, ly_edge, 0.104, 38.0, 0.14, 0.014, 12)
    for lx_d in range(11, 44, 5):
        if 12.8 <= lx_d <= 18.2:
            continue
        for ly_c in (-4.48, 4.48):
            box(float(lx_d), ly_c, 0.104, 2.4, 0.12, 0.014, 12)
    # Zebra crosswalk across driveway foreground (lx=13.8..17.2)
    for k in range(-6, 7):
        box(15.5, k * 1.02, 0.106, 3.4, 0.46, 0.016, 12)
    # Crisp white stop bars before boom barrier & crosswalk
    box(9.6, -4.48, 0.106, 0.42, 4.15, 0.016, 12)
    box(18.3, 4.48, 0.106, 0.42, 4.15, 0.016, 12)
    box(18.3, -4.48, 0.106, 0.42, 4.15, 0.016, 12)

    # Stainless linear trench drain grate across gate threshold (lx=3.35)
    box(3.35, 0.0, 0.096, 0.40, 14.0, 0.018, 14)
    for sy_r in (-0.18, 0.18):
        box(3.35 + sy_r, 0.0, 0.106, 0.04, 14.0, 0.014, 13)
    n_slots = 78
    for si in range(n_slots):
        ly_s = -6.88 + si * (13.76 / (n_slots - 1))
        box(3.35, ly_s, 0.107, 0.34, 0.06, 0.014, 13)

    # Raised central concrete/granite traffic island extending east from guardhouse (rounded nose at lx=8.4)
    box(4.85, 0.0, 0.16, 7.1, 3.84, 0.16, 19)
    nx_w, ny_w = _xf(gx, gy, grot, 8.40, 0.0)
    _add_cyl_z(bm, nx_w, ny_w, 0.08, 0.24, 1.92, 19, segs=20, smooth=True)
    # Small side catch islands anchoring barrier stops / pedestals
    for sgn in (-1.0, 1.0):
        box(6.2, sgn * 6.72, 0.16, 2.5, 0.72, 0.16, 19)

    # Pairs of dark-bronze cylindrical bollards (metal_dark, h=0.85m, dia=0.16m -> r=0.08m)
    bollard_pts = [(lx, ly) for lx in (5.0, 9.2, 12.6, 18.4, 22.0, 25.6) for ly in (-7.58, 7.58)]
    bollard_pts += [(9.65, -0.95), (9.65, 0.95)]
    for blx, bly in bollard_pts:
        z0 = 0.22 if abs(bly) > 5.0 else 0.24
        wx, wy = _xf(gx, gy, grot, blx, bly)
        _add_cyl_z(bm, wx, wy, z0, z0 + 0.82, 0.08, 14, segs=14, smooth=True)
        _add_cyl_z(bm, wx, wy, z0 + 0.71, z0 + 0.76, 0.083, 13, segs=14, smooth=True)  # reflective collar
        _add_cyl_z(bm, wx, wy, z0 + 0.82, z0 + 0.85, 0.072, 14, segs=14, smooth=True)  # beveled top cap

    # Realistic striped boom barrier arms + housings + LPR camera pedestals
    for sgn in (-1.0, 1.0):
        # Barrier cabinet anchored cleanly on central island edge
        box(5.6, sgn * 1.62, 0.74, 0.36, 0.34, 1.00, 14)
        box(5.6, sgn * 1.62, 1.25, 0.40, 0.38, 0.06, 15)  # crimson accent header cap
        box(5.79, sgn * 1.62, 0.96, 0.03, 0.22, 0.16, 21) # status strip facing East
        # 10-segment red/white alternating boom arm (south closed 0 deg, north raised 30 deg!)
        pivot_z = 0.98
        lift = 0.0 if sgn < 0 else math.radians(30.0)
        arm_len = 4.10
        n_seg = 10
        seg_l = arm_len / n_seg
        for bi in range(n_seg):
            d_along = 0.22 + (bi + 0.5) * seg_l
            ly_b = sgn * (1.62 + d_along * math.cos(lift))
            lz_b = pivot_z + d_along * math.sin(lift)
            tilted_box(5.6, ly_b, lz_b, 0.055, seg_l - 0.005, 0.095, 15 if bi % 2 == 0 else 12, rx_off=sgn * lift)
        # Support cradle on side island for closed lane
        box(5.6, sgn * 6.55, 0.58, 0.12, 0.14, 0.68, 14)
        box(5.6, sgn * 6.55, 0.93, 0.16, 0.18, 0.06, 15)

        # LPR camera & display pedestal near island nose facing incoming vehicles
        box(7.85, sgn * 1.18, 0.94, 0.16, 0.18, 1.40, 14)
        box(7.85, sgn * 1.18, 1.68, 0.26, 0.28, 0.28, 14)
        box(7.99, sgn * 1.18, 1.70, 0.03, 0.20, 0.16, 21) # subtle amber LED readout
        # Angled camera lens hood above display
        box(7.85, sgn * 1.18, 1.92, 0.34, 0.16, 0.14, 14, rz_off=-0.10 * sgn)
        box(8.02, sgn * 1.18, 1.92, 0.05, 0.10, 0.09, 13, rz_off=-0.10 * sgn)

    # === 2. Wide Cantilevered Dark-Bronze Canopy + Recessed Downlights ===
    box(0.0, 0.0, 5.88, 6.4, 18.5, 0.94, 0)
    box(0.0, 0.0, 6.38, 6.65, 18.75, 0.10, 0)
    # Crisp slim champagne-gold accent fillets along top & bottom of fascia beam
    box(3.22, 0.0, 6.31, 0.06, 18.56, 0.05, 4)
    box(0.0, 0.0, 5.46, 6.50, 18.60, 0.06, 4)

    # 8 recessed dark-trim circular downlight bezels + warm 3000K emissive cores
    dl_coords = []
    for lx in (-1.45, 1.45):
        for ly in (-6.2, -2.1, 2.1, 6.2):
            wx, wy = _xf(gx, gy, grot, lx, ly)
            dl_coords.append((wx, wy))
            _add_ring_z(bm, wx, wy, 5.365, 5.415, 0.16, 0.27, 14, segs=18)
            _add_disk_z(bm, wx, wy, 5.398, 0.155, 7, segs=18, flip=True)

    # === 3. Central Stone Guardhouse with Real Recessed Glazed Security Window & Service Door ===
    box(-0.4, 0.0, 0.30, 3.35, 3.95, 0.60, 2)
    box(-0.4, 0.0, 3.00, 3.20, 3.80, 4.80, 1)

    # East face (lx=+1.20) — zero blocking slab! Service door (south) + security window (north) + intercom
    # --- Service door (ly=-0.72, w=1.08, z=0.24..2.52) ---
    box(1.22, -0.72, 1.38, 0.03, 0.96, 2.16, 10)   # dim warm interior backing card
    box(1.26, -0.72, 1.56, 0.03, 0.92, 1.66, 5)    # dark tinted reflective glass
    box(1.28, -0.72, 0.48, 0.06, 0.96, 0.48, 14)   # lower solid kickplate panel
    box(1.31, -0.72, 1.38, 0.08, 0.96, 0.06, 14)   # mid push bar rail
    for s_ly in (-1.26, -0.18):
        box(1.31, s_ly, 1.38, 0.22, 0.11, 2.28, 14)  # deep bronze door jambs
    box(1.31, -0.72, 2.52, 0.24, 1.19, 0.10, 14)     # door lintel head
    box(1.31, -0.72, 0.22, 0.26, 1.24, 0.08, 19)     # granite threshold sill
    # Vertical stainless steel tubular pull handle
    hx_w, hy_w = _xf(gx, gy, grot, 1.365, -0.34)
    _add_cyl_z(bm, hx_w, hy_w, 0.94, 1.48, 0.020, 13, segs=10, smooth=True)
    for hz in (1.02, 1.40):
        box(1.32, -0.34, hz, 0.09, 0.03, 0.03, 13)

    # --- Security reception window (ly=+0.72, w=1.34, z=1.08..2.52) ---
    box(1.22, 0.72, 1.80, 0.03, 1.24, 1.36, 10)    # dim warm interior backing card
    box(1.23, 0.72, 1.18, 0.04, 1.22, 0.22, 6)     # dark interior desk silhouette
    box(1.26, 0.72, 1.80, 0.03, 1.24, 1.36, 5)     # dark reflective tinted glass
    box(1.30, 0.72, 1.80, 0.09, 0.07, 1.38, 14)    # center vertical mullion
    box(1.30, 0.72, 1.46, 0.09, 1.26, 0.06, 14)    # sliding teller transom bar
    for s_ly in (0.05, 1.39):
        box(1.31, s_ly, 1.80, 0.22, 0.10, 1.50, 14)  # deep jambs
    box(1.31, 0.72, 2.52, 0.24, 1.44, 0.10, 14)      # head frame
    box(1.32, 0.72, 1.03, 0.30, 1.52, 0.09, 19)      # overhanging granite sill ledge

    # Wall-mounted intercom / facial-access keypad beside door
    box(1.245, -1.52, 1.34, 0.07, 0.16, 0.34, 14)
    box(1.285, -1.52, 1.34, 0.02, 0.13, 0.30, 13)
    box(1.298, -1.52, 1.42, 0.015, 0.09, 0.09, 20)   # subtle cool access indicator

    # West face (lx=-2.00) — matching proud-framed glazing looking onto welcome pool
    box(-2.02, 0.0, 1.55, 0.03, 1.72, 2.02, 10)
    box(-2.06, 0.0, 1.55, 0.03, 1.72, 2.02, 5)
    box(-2.09, 0.0, 1.55, 0.10, 0.07, 2.12, 14)
    box(-2.09, 0.0, 1.85, 0.10, 1.84, 0.06, 14)
    for s_ly in (-0.92, 0.92):
        box(-2.09, s_ly, 1.55, 0.18, 0.10, 2.22, 14)
    box(-2.09, 0.0, 2.62, 0.20, 1.94, 0.10, 14)
    box(-2.09, 0.0, 0.48, 0.22, 1.98, 0.09, 19)

    # Guardhouse North & South side windows (unblocked proud bronze frames)
    for sgn in (-1.0, 1.0):
        box(-0.35, sgn * 1.92, 2.05, 1.66, 0.03, 1.46, 10)
        box(-0.35, sgn * 1.95, 2.05, 1.66, 0.03, 1.46, 5)
        box(-0.35, sgn * 1.98, 2.05, 0.06, 0.09, 1.52, 14)
        for s_lx in (-1.22, 0.52):
            box(s_lx, sgn * 1.98, 2.05, 0.09, 0.18, 1.60, 14)
        box(-0.35, sgn * 1.98, 2.82, 1.84, 0.20, 0.09, 14)
        box(-0.35, sgn * 2.00, 1.28, 1.90, 0.24, 0.09, 19)

    # 3D stepped bronze & champagne-gold perimeter picture frame for "水云墅" plaque (z=3.85m)
    box(1.24, 0.0, 3.85, 0.09, 3.16, 0.76, 14)
    for sgn_z in (-0.39, 0.39):
        box(1.295, 0.0, 3.85 + sgn_z, 0.08, 3.28, 0.065, 4)
    for sgn_y in (-1.61, 1.61):
        box(1.295, sgn_y, 3.85, 0.08, 0.065, 0.84, 4)
    # Slim bronze linear wash light bar above plaque
    box(1.37, 0.0, 4.35, 0.06, 2.40, 0.05, 14)
    box(1.37, 0.0, 4.32, 0.04, 2.24, 0.02, 7)

    # Guardhouse front granite planter trough with dark mulch & dense leafy 3D green shrubs
    box(1.76, 0.0, 0.18, 0.78, 2.68, 0.36, 2)
    for sgn_y in (-1.28, 1.28):
        box(1.76, sgn_y, 0.44, 0.78, 0.12, 0.18, 19)
    for sgn_x in (-0.33, 0.33):
        box(1.76 + sgn_x, 0.0, 0.44, 0.12, 2.44, 0.18, 19)
    box(1.76, 0.0, 0.40, 0.54, 2.44, 0.12, 8)  # dark garden_mulch bed
    gx_p, gy_p = _xf(gx, gy, grot, 1.76, 0.0)
    _add_shrub_cluster(bm, gx_p, gy_p, 0.45, 0.50, 2.25, 301, 16, 17, 18)

    # === 4. Flanking Red-Brick Side Piers (chamfered corners), Stub Walls (overhanging coping) & Filled Planters ===
    for s_idx, sgn in enumerate((-1.0, 1.0)):
        # Pier plinth + red-brick body + top collar + chamfered granite corner quoins
        box(0.0, sgn * 8.2, 0.32, 2.82, 2.02, 0.64, 2)
        box(0.0, sgn * 8.2, 0.66, 2.88, 2.08, 0.07, 19)  # bevel plinth drip cap
        box(0.0, sgn * 8.2, 3.00, 2.60, 1.80, 4.72, 3)
        for cx_c in (-1.26, 1.26):
            for cy_c in (-0.86, 0.86):
                box(cx_c, sgn * 8.2 + cy_c, 3.00, 0.16, 0.16, 4.70, 19, rz_off=math.pi * 0.25)
        box(0.0, sgn * 8.2, 5.32, 2.74, 1.94, 0.18, 0)

        # Red-brick stub wing wall capped with overhanging granite coping slab (0.06m overhang all around)
        box(0.0, sgn * 10.6, 1.35, 0.65, 3.40, 2.70, 3)
        box(0.0, sgn * 10.6, 2.78, 0.77, 3.52, 0.16, 19)  # +0.06m overhang coping slab
        box(0.0, sgn * 10.6, 2.885, 0.69, 3.44, 0.05, 19) # subtle chamfered top step

        # Hollow flanking granite planter trough filled with dark mulch + dense leafy 3D shrub cluster!
        box(2.35, sgn * 9.8, 0.26, 1.42, 2.94, 0.52, 1)
        for sgn_x in (-0.64, 0.64):
            box(2.35 + sgn_x, sgn * 9.8, 0.59, 0.14, 2.94, 0.16, 19)
        for sgn_y in (-1.40, 1.40):
            box(2.35, sgn * 9.8 + sgn_y, 0.59, 1.14, 0.14, 0.16, 19)
        box(2.35, sgn * 9.8, 0.53, 1.14, 2.66, 0.12, 8)   # dark garden_mulch bed
        px_p, py_p = _xf(gx, gy, grot, 2.35, sgn * 9.8)
        _add_shrub_cluster(bm, px_p, py_p, 0.58, 1.05, 2.50, 410 + s_idx * 17, 16, 17, 18)

        # Open dark-iron pedestrian swing gates (swung inward into courtyard)
        hinge_y = sgn * 7.15
        swing_ang = -sgn * 1.15
        gate_w = 2.6
        gc_lx = -math.sin(abs(swing_ang)) * (gate_w * 0.5)
        gc_ly = hinge_y - sgn * math.cos(swing_ang) * (gate_w * 0.5)
        box(gc_lx, gc_ly, 1.15, 0.06, gate_w, 0.06, 0, rz_off=swing_ang)
        box(gc_lx, gc_ly, 2.05, 0.06, gate_w, 0.06, 0, rz_off=swing_ang)
        for p_i in range(9):
            t = (p_i / 8.0 - 0.5) * (gate_w - 0.18)
            px_l = gc_lx - math.sin(swing_ang) * t
            py_l = gc_ly + math.cos(swing_ang) * t
            box(px_l, py_l, 1.15, 0.035, 0.035, 1.88, 0, rz_off=swing_ang)

    # Granite welcome mirror water basin just inside the gate at (-346, -120)
    wx, wy = -346.0, -120.0
    geom.add_box(bm, wx, wy, 0.16, 9.0, 4.6, 0.16, mat_idx=9, rot_z=grot)
    for dy_w in (-2.1, 2.1):
        cx, cy = _xf(wx, wy, grot, 0.0, dy_w)
        geom.add_box(bm, cx, cy, 0.28, 9.0, 0.42, 0.36, mat_idx=9, rot_z=grot)
    for dx_w in (-4.3, 4.3):
        cx, cy = _xf(wx, wy, grot, dx_w, 0.0)
        geom.add_box(bm, cx, cy, 0.28, 0.42, 4.6, 0.36, mat_idx=9, rot_z=grot)
    geom.add_box(bm, wx, wy, 0.38, 1.4, 1.4, 0.48, mat_idx=0, rot_z=grot)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_MainGate", gate_mats, col, recalc_normals=False)
    geom.create_ground_polygon(
        "Shuiyunshu3_WelcomePoolWater",
        [_xf(wx, wy, grot, -4.05, -1.85), _xf(wx, wy, grot, 4.05, -1.85),
         _xf(wx, wy, grot, 4.05, 1.85), _xf(wx, wy, grot, -4.05, 1.85)],
        0.34, mats["water_lake"], col,
    )

    # Gate plaque ("水云墅") nested cleanly inside deep 3D champagne-gold frame
    px, py = _xf(gx, gy, grot, 1.295, 0.0)
    geom.create_image_quad(
        "Shuiyunshu3_GatePlaque", px, py, 3.85, 2.94, 0.62,
        grot + math.pi * 0.5, mats["sign_shuiyunshu_gate_plaque"], col,
    )
    # Larger crisp 3D extruded champagne-gold beveled "冠通·水云墅" centered cleanly on canopy fascia
    tx, ty = _xf(gx, gy, grot, 3.26, 0.0)
    txt_obj = geom.create_3d_text(
        "Shuiyunshu3_GateFasciaText", "冠通·水云墅",
        tx, ty, 5.90, 0.80, grot + math.pi * 0.5, mat_champagne, col, extrude=0.09,
    )
    txt_obj.data.bevel_depth = 0.014
    txt_obj.data.bevel_resolution = 3

    # 8 downward Blender SPOT lights directly under recessed downlight bezels casting warm 3000K pools
    for idx, (sx, sy) in enumerate(dl_coords):
        ldata = bpy.data.lights.new(f"Shuiyunshu3_GateSpot_{idx+1}", type="SPOT")
        ldata.energy = 180.0
        ldata.color = (1.0, 0.78, 0.52)
        ldata.spot_size = math.radians(96.0)
        ldata.spot_blend = 0.68
        ldata.shadow_soft_size = 0.22
        lobj = bpy.data.objects.new(ldata.name, ldata)
        lobj.location = (sx, sy, 5.31)
        lobj.rotation_euler = (0.0, 0.0, grot)  # Blender default SPOT shines straight down (-Z)!
        col.objects.link(lobj)


def _find_edge_by_normal(pts_ccw, target_nx, target_ny, min_len=6.0):
    best = None
    best_score = -1e9
    n = len(pts_ccw)
    for i in range(n):
        x1, y1 = pts_ccw[i]
        x2, y2 = pts_ccw[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        elen = math.hypot(dx, dy)
        if elen < min_len:
            continue
        nx, ny = dy / elen, -dx / elen
        dot = nx * target_nx + ny * target_ny
        if dot > 0.35 and (dot * 20.0 + elen) > best_score:
            best_score = dot * 20.0 + elen
            best = (x1, y1, x2, y2, elen, math.atan2(dy, dx), nx, ny)
    return best


def _build_shuiyunshu_tower(name, pts_bl, floors, floor_h, mats, col, seed=10):
    """Dedicated high-realism Shuiyunshu Phase-3 residential tower builder:
    - ZERO bright mustard-yellow horizontal stripes & ZERO blown-out solid white glowing boxes
    - ~72% dark reflective low-E glass / ~28% subtle dim warm-curtain glass in per-apartment clusters
    - Deep 0.68m recessed balconies with dark-metal handrails & tinted glass balustrades
    - Randomized AC louver occupancy (never stamped identically)
    - Overhanging rooftop parapet coping cornice + multi-part penthouse bulkhead
    """
    pts = geom.ensure_ccw(pts_bl)
    if len(pts) < 3:
        return None
    rng = random.Random(seed)
    total_h = floors * floor_h
    plinth_h = min(6.2, floor_h * 2.0)

    g_dark, g_warm = _get_shuiyunshu_glass(mats)
    # 0=granite_warm (muted warm stone wall, zero mustard cast!), 1=stone_base_tan (2F podium),
    # 2=dark_metal (slim drip ledges, mullions, balcony rails, louvers), 3=glass_dark (72%),
    # 4=glass_warm (28%), 5=dark_interior, 6=dark_roof, 7=granite_grey (parapet cornice & penthouse),
    # 8=ac_white, 9=steel_brushed
    t_mats = [
        mats["granite_warm"], mats["stone_base_tan"], mats["dark_metal"],
        g_dark, g_warm, mats["dark_interior"], mats["dark_roof"],
        mats["granite_grey"], mats["ac_white"], mats["steel_brushed"],
    ]
    bm = bmesh.new()
    n = len(pts)
    cx, cy = geom.poly_center(pts)

    # Bottom & dark membrane roof slab
    bot_vs = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    top_vs = [bm.verts.new((x, y, total_h)) for x, y in pts]
    try:
        bm.faces.new(list(reversed(bot_vs))).material_index = 6
        bm.faces.new(top_vs).material_index = 6
    except ValueError:
        pass

    # Inset dark interior core (-0.75m deep behind facade & balconies so zero light bleeds through)
    core_pts = []
    for i in range(n):
        p_prev, p_curr, p_next = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        e1 = Vector((p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])).normalized()
        e2 = Vector((p_next[0] - p_curr[0], p_next[1] - p_curr[1])).normalized()
        bis = Vector((e1.y, -e1.x)) + Vector((e2.y, -e2.x))
        bis = Vector((e1.y, -e1.x)) if bis.length < 1e-4 else bis.normalized()
        core_pts.append((p_curr[0] - bis.x * 0.78, p_curr[1] - bis.y * 0.78))
    c_bot = [bm.verts.new((x, y, 0.1)) for x, y in core_pts]
    c_top = [bm.verts.new((x, y, total_h - 0.05)) for x, y in core_pts]
    for i in range(n):
        j = (i + 1) % n
        try:
            bm.faces.new((c_bot[i], c_bot[j], c_top[j], c_top[i])).material_index = 5
        except ValueError:
            pass

    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        edge_len = math.hypot(dx, dy)
        if edge_len < 1.2:
            continue
        ang = math.atan2(dy, dx)
        ux, uy = dx / edge_len, dy / edge_len
        nx, ny = dy / edge_len, -dx / edge_len
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5

        # 2-floor tan stone podium base plinth
        geom.add_box(bm, mx - nx * 0.18, my - ny * 0.18, 0.55, edge_len + 0.06, 0.48, 1.10, mat_idx=1, rot_z=ang)
        # Crown parapet wall + overhanging dark-metal & granite_grey cornice
        par_h = 1.45
        geom.add_box(bm, mx - nx * 0.20, my - ny * 0.20, total_h + par_h * 0.5, edge_len + 0.12, 0.52, par_h, mat_idx=0, rot_z=ang)
        geom.add_box(bm, mx + nx * 0.06, my + ny * 0.06, total_h + par_h + 0.13, edge_len + 0.46, 0.88, 0.26, mat_idx=7, rot_z=ang)
        geom.add_box(bm, mx + nx * 0.28, my + ny * 0.28, total_h + par_h + 0.02, edge_len + 0.52, 0.12, 0.14, mat_idx=2, rot_z=ang)

        # Solid masonry corner piers framing the facade edges
        geom.add_box(bm, x1 - nx * 0.36 + ux * 0.55, y1 - ny * 0.36 + uy * 0.55, total_h * 0.5, 1.15, 0.88, total_h, mat_idx=0, rot_z=ang)
        geom.add_box(bm, x2 - nx * 0.36 - ux * 0.55, y2 - ny * 0.36 - uy * 0.55, total_h * 0.5, 1.15, 0.88, total_h, mat_idx=0, rot_z=ang)

        # Subtle slim dark_metal floor drip ledges (NO bright mustard/gold horizontal stripes!)
        for fl in range(1, floors):
            z_fl = fl * floor_h
            geom.add_box(bm, mx - nx * 0.16, my - ny * 0.16, z_fl + 0.16, edge_len + 0.04, 0.44, 0.36, mat_idx=0 if fl >= 2 else 1, rot_z=ang)
            geom.add_box(bm, mx + nx * 0.06, my + ny * 0.06, z_fl + 0.03, edge_len + 0.16, 0.14, 0.09, mat_idx=2, rot_z=ang)

        if edge_len < 4.2:
            geom.add_box(bm, mx - nx * 0.20, my - ny * 0.20, total_h * 0.5, edge_len, 0.46, total_h, mat_idx=0, rot_z=ang)
            continue

        bay_w = 4.2
        nbays = max(1, int((edge_len - 1.2) / bay_w))
        step = (edge_len - 1.2) / nbays
        is_wide = edge_len >= 18.0

        # Pre-compute randomized per-apartment glass state (~72% dark low-E / ~28% subtle dim warm curtain)
        apt_warm = {}
        for fl in range(floors):
            for b in range(nbays):
                key = (fl, b // 2)
                if key not in apt_warm:
                    apt_warm[key] = (rng.random() < 0.28)

        for b in range(nbays):
            dist_c = 0.6 + (b + 0.5) * step
            bx, by = x1 + ux * dist_c, y1 + uy * dist_c
            win_w = step - 0.62

            # Vertical stone pilaster between bays + slender dark metal reveal fin
            if b < nbays - 1:
                px = x1 + ux * (0.6 + (b + 1) * step)
                py = y1 + uy * (0.6 + (b + 1) * step)
                geom.add_box(bm, px - nx * 0.24, py - ny * 0.24, total_h * 0.5, 0.62, 0.62, total_h, mat_idx=0, rot_z=ang)
                geom.add_box(bm, px + nx * 0.08, py + ny * 0.08, plinth_h + (total_h - plinth_h) * 0.5, 0.10, 0.22, total_h - plinth_h, mat_idx=2, rot_z=ang)

            is_balc_bay = is_wide and (b % 2 == 0)
            is_ac_bay = (b % 3 == 2) or ((not is_wide) and b == nbays - 1)

            for fl in range(floors):
                z_fl = fl * floor_h
                sp_mat = 1 if fl < 2 else 0
                is_warm = apt_warm[(fl, b // 2)]
                g_mat = 4 if is_warm else 3

                if is_balc_bay and fl >= 2:
                    # Deep 0.68m recessed balcony alcove with floor slab, dark-metal handrail & tinted glass balustrade
                    geom.add_box(bm, bx - nx * 0.36, by - ny * 0.36, z_fl + 0.10, step, 0.78, 0.20, mat_idx=sp_mat, rot_z=ang)
                    # Side recess privacy partition fins
                    for sgn_b in (-0.5, 0.5):
                        fx = bx + ux * (sgn_b * (step - 0.22)) - nx * 0.34
                        fy = by + uy * (sgn_b * (step - 0.22)) - ny * 0.34
                        geom.add_box(bm, fx, fy, z_fl + floor_h * 0.5, 0.18, 0.72, floor_h - 0.18, mat_idx=sp_mat, rot_z=ang)
                    # Deeply inset sliding glass door at -0.66m (zero glow blow-out!)
                    door_h = floor_h - 0.42
                    door_zc = z_fl + 0.20 + door_h * 0.5
                    geom.add_box(bm, bx - nx * 0.68, by - ny * 0.68, door_zc, win_w, 0.05, door_h, mat_idx=g_mat, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.64, by - ny * 0.64, door_zc, 0.07, 0.09, door_h, mat_idx=2, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.64, by - ny * 0.64, z_fl + floor_h - 0.24, win_w, 0.09, 0.07, mat_idx=2, rot_z=ang)
                    # Front glass balustrade + crisp thin dark-metal handrail & end posts
                    geom.add_box(bm, bx + nx * 0.01, by + ny * 0.01, z_fl + 0.70, win_w + 0.04, 0.035, 0.96, mat_idx=3, rot_z=ang)
                    geom.add_box(bm, bx + nx * 0.01, by + ny * 0.01, z_fl + 1.20, win_w + 0.12, 0.075, 0.055, mat_idx=2, rot_z=ang)
                    for sgn_r in (-0.48, 0.0, 0.48):
                        geom.add_box(bm, bx + ux * (sgn_r * win_w) + nx * 0.01, by + uy * (sgn_r * win_w) + ny * 0.01,
                                     z_fl + 0.70, 0.045, 0.06, 1.00, mat_idx=2, rot_z=ang)
                else:
                    # Recessed apartment window alcove + stone spandrel apron
                    sill_h = 0.98 if fl > 0 else 0.92
                    win_h = max(1.15, floor_h - sill_h - 0.26)
                    z0 = z_fl + sill_h
                    zc = z0 + win_h * 0.5
                    geom.add_box(bm, bx - nx * 0.22, by - ny * 0.22, z_fl + sill_h * 0.5, win_w + 0.06, 0.48, sill_h, mat_idx=sp_mat, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.36, by - ny * 0.36, zc, win_w, 0.05, win_h, mat_idx=g_mat, rot_z=ang)
                    # Dark-metal perimeter window frame, sill drip & mullion cross
                    geom.add_box(bm, bx - nx * 0.18, by - ny * 0.18, z0 - 0.03, win_w + 0.10, 0.34, 0.07, mat_idx=2, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.22, by - ny * 0.22, z0 + win_h + 0.03, win_w + 0.10, 0.26, 0.07, mat_idx=2, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.30, by - ny * 0.30, zc, 0.065, 0.09, win_h, mat_idx=2, rot_z=ang)
                    geom.add_box(bm, bx - nx * 0.30, by - ny * 0.30, z0 + win_h * 0.72, win_w, 0.08, 0.055, mat_idx=2, rot_z=ang)

                # Randomized AC louver niche occupancy (prevents stamped repetitive grid, esp. on right wing!)
                if is_ac_bay and fl >= 2 and rng.random() < 0.62:
                    slot_side = 0.36 if rng.random() < 0.80 else -0.36
                    ax = bx + ux * (win_w * slot_side) - nx * 0.05
                    ay = by + uy * (win_w * slot_side) - ny * 0.05
                    # Small louvered bay surround
                    geom.add_box(bm, ax, ay, z_fl + 0.56, 0.96, 0.38, 0.82, mat_idx=5, rot_z=ang)
                    if rng.random() < 0.70:
                        geom.add_box(bm, ax + nx * 0.04, ay + ny * 0.04, z_fl + 0.52, 0.78, 0.30, 0.56, mat_idx=8, rot_z=ang)
                    n_slats = 4 if rng.random() < 0.55 else 5
                    for sl_i in range(n_slats):
                        sz = z_fl + 0.28 + sl_i * (0.58 / max(1, n_slats - 1))
                        geom.add_box(bm, ax + nx * 0.19, ay + ny * 0.19, sz, 0.92, 0.04, 0.04, mat_idx=2, rot_z=ang)

    # Rooftop elevator/HVAC penthouse bulkhead + secondary cooling units
    ang0 = geom.poly_longest_angle(pts)
    ca, sa = math.cos(ang0), math.sin(ang0)
    geom.add_box(bm, cx, cy, total_h + 1.85, 8.2, 5.2, 3.7, mat_idx=7, rot_z=ang0)
    geom.add_box(bm, cx, cy, total_h + 3.84, 8.7, 5.7, 0.28, mat_idx=6, rot_z=ang0)
    geom.add_box(bm, cx + ca * 4.15, cy + sa * 4.15, total_h + 1.9, 0.08, 2.4, 1.4, mat_idx=2, rot_z=ang0)
    for ox_u, oy_u, sw_u, sd_u, sh_u in ((6.2, 0.4, 2.4, 1.6, 1.6), (-5.8, -0.8, 3.4, 2.8, 2.2)):
        geom.add_box(bm, cx + ox_u * ca - oy_u * sa, cy + ox_u * sa + oy_u * ca, total_h + sh_u * 0.5, sw_u, sd_u, sh_u, mat_idx=8 if sh_u < 2.0 else 7, rot_z=ang0)
    geom.add_box(bm, cx - 5.8 * ca + 0.8 * sa, cy - 5.8 * sa - 0.8 * ca, total_h + 2.32, 3.7, 3.1, 0.22, mat_idx=6, rot_z=ang0)

    return geom.finish_bmesh_object(bm, name, t_mats, col, recalc_normals=False)


def _build_residential_towers(osm_data, mats, col):
    g_dark, g_warm = _get_shuiyunshu_glass(mats)
    mat_champagne = _get_or_make_mat(None, "champagne_gold_sign", (0.85, 0.73, 0.49), rough=0.22, metal=0.94)
    bm_port = bmesh.new()
    port_mats = [mats["granite_warm"], mats["bronze_metal"], g_dark, g_warm]
    buildings = osm_data["shuiyunshu3Buildings"]

    for idx, b in enumerate(buildings):
        bno = b.get("buildingNo", f"{idx+1}#")
        pts_bl = geom.ensure_ccw(geom.poly_osm_to_bl(b["points"]))
        floors = TOWER_FLOORS[idx % len(TOWER_FLOORS)]
        floor_h = 3.15
        total_h = floors * floor_h

        _build_shuiyunshu_tower(f"Shuiyunshu3_{bno}", pts_bl, floors, floor_h, mats, col, seed=idx + 10)

        # Courtyard-facing entrance lobby portico & glass rain canopy (south facade for rows 1-8, north for 9-11)
        cy = sum(p[1] for p in pts_bl) / len(pts_bl)
        ty_dir = 0.98 if cy < -195.0 else -0.98
        lobby_edge = _find_edge_by_normal(pts_bl, 0.0, ty_dir, min_len=15.0)
        if lobby_edge:
            x1, y1, x2, y2, _, ang, nx, ny = lobby_edge
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            ux, uy = math.cos(ang), math.sin(ang)
            geom.add_box(bm_port, mx + nx * 1.15, my + ny * 1.15, 0.12, 6.8, 2.5, 0.24, mat_idx=0, rot_z=ang)
            for sgn in (-2.9, 2.9):
                geom.add_box(bm_port, mx + ux * sgn + nx * 2.1, my + uy * sgn + ny * 2.1, 2.0, 0.55, 0.55, 3.8, mat_idx=0, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 1.25, my + ny * 1.25, 3.95, 6.8, 2.6, 0.18, mat_idx=1, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 1.45, my + ny * 1.45, 4.06, 6.5, 2.2, 0.05, mat_idx=2, rot_z=ang)
            geom.add_box(bm_port, mx + nx * 0.05, my + ny * 0.05, 1.85, 3.2, 0.12, 3.3, mat_idx=3, rot_z=ang)

        # Crisp 3D champagne-gold building numbers (1#-11#) mounted flush & upright near top of south & east facades
        south_e = _find_edge_by_normal(pts_bl, 0.15, -0.98, min_len=15.0)
        if south_e:
            x1, y1, x2, y2, _, ang, nx, ny = south_e
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            geom.create_3d_text(
                f"Shuiyunshu3_NumS_{bno}", bno,
                mx + nx * 0.28, my + ny * 0.28, total_h - 3.6, 1.9, ang, mat_champagne, col, extrude=0.12,
            )
        east_e = _find_edge_by_normal(pts_bl, 0.96, 0.20, min_len=6.0)
        if east_e:
            x1, y1, x2, y2, _, ang, nx, ny = east_e
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            geom.create_3d_text(
                f"Shuiyunshu3_NumE_{bno}", bno,
                mx + nx * 0.28, my + ny * 0.28, total_h - 3.6, 1.8, ang, mat_champagne, col, extrude=0.12,
            )

    geom.finish_bmesh_object(bm_port, "Shuiyunshu3_LobbyPorticos", port_mats, col)


def _add_scooter(bm, wx, wy, ang, body_mi, metal_mi):
    c, s = math.cos(ang), math.sin(ang)
    for lx in (-0.48, 0.48):
        geom.add_box(bm, wx + lx * c, wy + lx * s, 0.28, 0.42, 0.12, 0.42, mat_idx=metal_mi, rot_z=ang)
    geom.add_box(bm, wx, wy, 0.55, 1.32, 0.40, 0.36, mat_idx=body_mi, rot_z=ang)
    geom.add_box(bm, wx - 0.18 * c, wy - 0.18 * s, 0.78, 0.62, 0.32, 0.12, mat_idx=metal_mi, rot_z=ang)
    geom.add_box(bm, wx + 0.44 * c, wy + 0.44 * s, 0.95, 0.12, 0.58, 0.48, mat_idx=body_mi, rot_z=ang)


def _add_flanking_storefront_edge(bm, edge, skip_near_xy=None):
    """Add crisp dark-bronze mullion storefront frames, double glass doors with stainless pull handles,
    and subtle dim warm interior backing cards along gate-facing ground-floor retail walls."""
    x1, y1, x2, y2, elen, ang, nx, ny = edge
    ux, uy = math.cos(ang), math.sin(ang)
    nbays = max(2, int((elen - 1.6) / 6.2))
    bay_w = (elen - 1.2) / nbays
    for b_i in range(nbays):
        dc = 0.6 + (b_i + 0.5) * bay_w
        bx, by = x1 + ux * dc, y1 + uy * dc
        # Keep clear of Shuiyunshu main gate stub wing walls if right adjacent
        if skip_near_xy and any(math.hypot(bx - sx, by - sy) < 3.0 for sx, sy in skip_near_xy):
            continue
        inner_w = bay_w - 0.55
        # Subtle dim warm interior backing card (mat 4=g_warm, zero blown-out white!)
        geom.add_box(bm, bx + nx * 0.06, by + ny * 0.06, 1.78, inner_w, 0.03, 3.22, mat_idx=4, rot_z=ang)
        # Outer dark-bronze storefront frame jambs + head transom + bulkhead sill (mat 2=bronze)
        for sgn in (-0.5, 0.5):
            px = bx + ux * (sgn * (inner_w + 0.14)) + nx * 0.18
            py = by + uy * (sgn * (inner_w + 0.14)) + ny * 0.18
            geom.add_box(bm, px, py, 1.82, 0.16, 0.30, 3.42, mat_idx=2, rot_z=ang)
        geom.add_box(bm, bx + nx * 0.18, by + ny * 0.18, 3.48, inner_w + 0.30, 0.32, 0.18, mat_idx=2, rot_z=ang)
        geom.add_box(bm, bx + nx * 0.18, by + ny * 0.18, 2.48, inner_w + 0.10, 0.20, 0.08, mat_idx=2, rot_z=ang)
        # Dark reflective low-E glass across full bay (mat 3=g_dark)
        geom.add_box(bm, bx + nx * 0.13, by + ny * 0.13, 1.78, inner_w, 0.04, 3.22, mat_idx=3, rot_z=ang)
        # Center double glass entry doors (1.80m wide) + vertical stainless steel pull handles (mat 9=steel_brushed)
        door_w = min(1.86, inner_w * 0.42)
        for d_off in (-door_w * 0.5, 0.0, door_w * 0.5):
            geom.add_box(bm, bx + ux * d_off + nx * 0.19, by + uy * d_off + ny * 0.19, 1.24, 0.065, 0.10, 2.40, mat_idx=2, rot_z=ang)
        for h_off in (-0.11, 0.11):
            geom.add_box(bm, bx + ux * h_off + nx * 0.28, by + uy * h_off + ny * 0.28, 1.18, 0.032, 0.06, 0.62, mat_idx=9, rot_z=ang)
        # Granite stall riser bulkhead flanking doors
        wing_w = max(0.3, (inner_w - door_w) * 0.5)
        for sgn in (-1.0, 1.0):
            wx = bx + ux * (sgn * (door_w * 0.5 + wing_w * 0.5)) + nx * 0.18
            wy = by + uy * (sgn * (door_w * 0.5 + wing_w * 0.5)) + ny * 0.18
            geom.add_box(bm, wx, wy, 0.34, wing_w, 0.22, 0.68, mat_idx=1, rot_z=ang)


def _build_retail_street(osm_data, mats, col):
    """Builds 4 West-Gate street-level 陪读商业底商 with crisp dark-bronze mullions, double glass doors
    with stainless handles, and subtle dim warm interiors on BOTH avenue and gate-facing flanking edges."""
    g_dark, g_warm = _get_shuiyunshu_glass(mats)
    mat_ret_warm = _get_or_make_mat(
        None, "retail_warm_backing", (0.84, 0.66, 0.40), rough=0.68,
        emit_col=(0.95, 0.72, 0.42), emit_str=1.15,
    )
    # Use muted low-E glass & subtle warm backing inside build_detailed_building so zero dead olive panes appear
    mats_ret = dict(mats)
    mats_ret["arch_glass"] = g_dark
    mats_ret["warm_interior_lit"] = g_warm

    bm = bmesh.new()
    # 0=concrete_sidewalk, 1=granite_warm, 2=bronze, 3=arch_glass (sees dim warm interior!),
    # 4=ret_warm_back, 5=lamp_warm, 6=wood, 7=terracotta, 8=dark_metal, 9=steel_brushed
    ret_mats = [
        mats["concrete_sidewalk"], mats["granite_warm"], mats["bronze_metal"],
        mats["arch_glass"], mat_ret_warm, mats["lamp_warm"],
        mats["wood_slat"], mats["terracotta_red"], mats["dark_metal"], mats["steel_brushed"],
    ]

    gx, gy, grot = -328.0, -118.0, -0.16
    wing_ends = [_xf(gx, gy, grot, 0.0, -10.6), _xf(gx, gy, grot, 0.0, 10.6)]

    for idx, r in enumerate(osm_data["shuiyunshu3Retail"]):
        pts_bl = geom.ensure_ccw(geom.poly_osm_to_bl(r["points"]))
        geom.build_detailed_building(
            f"Shuiyunshu3_Retail_{idx+1}", pts_bl, 2, 4.1, mats_ret, col,
            style="retail", seed=50 + idx, add_ac=False, add_penthouse=False,
        )

        # Upgrade gate-facing flanking edges directly visible beside Shuiyunshu Main Gate!
        if idx == 1:
            gate_face_e = _find_edge_by_normal(pts_bl, 0.17, -0.98, min_len=20.0)
            if gate_face_e:
                _add_flanking_storefront_edge(bm, gate_face_e, skip_near_xy=wing_ends)
        elif idx == 2:
            gate_face_e = _find_edge_by_normal(pts_bl, -0.18, 0.98, min_len=20.0)
            if gate_face_e:
                _add_flanking_storefront_edge(bm, gate_face_e, skip_near_xy=wing_ends)

        east_e = _find_edge_by_normal(pts_bl, 0.92, 0.0, min_len=14.0)
        if not east_e:
            continue
        x1, y1, x2, y2, elen, ang, nx, ny = east_e
        ux, uy = math.cos(ang), math.sin(ang)
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5

        # Concrete sidewalk apron along east storefront
        geom.add_box(bm, mx + nx * 3.1, my + ny * 3.1, 0.04, elen + 1.5, 4.8, 0.08, mat_idx=0, rot_z=ang)

        # True 3D glazed storefront gallery (1.45m deep room with crisp bronze mullions & double glass doors!)
        nbays = 3 if elen >= 28.0 else 2
        bay_w = (elen - 1.2) / nbays
        for b_i in range(nbays):
            dc = 0.6 + (b_i + 0.5) * bay_w
            bx, by = x1 + ux * dc, y1 + uy * dc
            inner_w = bay_w - 0.55

            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 0.08, bay_w, 1.55, 0.16, mat_idx=1, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 3.40, bay_w, 1.55, 0.16, mat_idx=2, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.08, by + ny * 0.08, 1.74, inner_w, 0.06, 3.16, mat_idx=4, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.72, by + ny * 0.72, 3.28, inner_w * 0.85, 0.22, 0.06, mat_idx=5, rot_z=ang)
            for sgn in (-0.5, 0.5):
                px = bx + ux * (sgn * bay_w) + nx * 0.72
                py = by + uy * (sgn * bay_w) + ny * 0.72
                geom.add_box(bm, px, py, 1.74, 0.45, 1.55, 3.36, mat_idx=1, rot_z=ang)

            geom.add_box(bm, bx + nx * 0.45, by + ny * 0.45, 0.55, inner_w * 0.48, 0.52, 0.92, mat_idx=6, rot_z=ang)
            geom.add_box(bm, bx + nx * 0.45, by + ny * 0.45, 1.03, inner_w * 0.50, 0.58, 0.06, mat_idx=1, rot_z=ang)
            for t_off in (-inner_w * 0.32, inner_w * 0.32):
                tx, ty = bx + ux * t_off + nx * 0.95, by + uy * t_off + ny * 0.95
                if idx == 1:
                    geom.add_box(bm, tx, ty, 1.25, 1.4, 0.36, 2.1, mat_idx=6, rot_z=ang)
                else:
                    geom.add_box(bm, tx, ty, 0.74, 0.95, 0.65, 0.06, mat_idx=6, rot_z=ang)
                    geom.add_box(bm, tx, ty, 0.40, 0.12, 0.12, 0.68, mat_idx=8, rot_z=ang)

            # Front storefront glass, dark bronze mullions & stainless double-door pull handles
            geom.add_box(bm, bx + nx * 1.46, by + ny * 1.46, 1.74, inner_w, 0.04, 3.16, mat_idx=3, rot_z=ang)
            geom.add_box(bm, bx + nx * 1.48, by + ny * 1.48, 1.74, 0.07, 0.09, 3.16, mat_idx=2, rot_z=ang)
            geom.add_box(bm, bx + nx * 1.48, by + ny * 1.48, 2.48, inner_w, 0.09, 0.07, mat_idx=2, rot_z=ang)
            for d_off in (-0.90, 0.90):
                geom.add_box(bm, bx + ux * d_off + nx * 1.49, by + uy * d_off + ny * 1.49, 1.24, 0.065, 0.09, 2.38, mat_idx=2, rot_z=ang)
            for h_off in (-0.11, 0.11):
                geom.add_box(bm, bx + ux * h_off + nx * 1.56, by + uy * h_off + ny * 1.56, 1.16, 0.032, 0.055, 0.62, mat_idx=9, rot_z=ang)

            for s_i in range(5):
                aw_d = 1.64 + s_i * 0.34
                aw_z = 3.48 - s_i * 0.10
                geom.add_box(bm, bx + nx * aw_d, by + ny * aw_d, aw_z, bay_w - 0.15, 0.34, 0.06,
                             mat_idx=(7 if s_i % 2 == 0 else 2), rot_z=ang)

            if b_i % 2 == 0:
                ox, oy = bx + nx * 3.15, by + uy * 0.4 + ny * 3.15
                geom.add_box(bm, ox, oy, 0.76, 0.90, 0.90, 0.06, mat_idx=6, rot_z=ang)
                geom.add_box(bm, ox, oy, 0.41, 0.10, 0.10, 0.70, mat_idx=8, rot_z=ang)
                for cs in (-0.65, 0.65):
                    geom.add_box(bm, ox + ux * cs, oy + uy * cs, 0.46, 0.38, 0.38, 0.06, mat_idx=6, rot_z=ang)
            else:
                _add_scooter(bm, bx + nx * 3.9, by + ny * 3.9, ang + 0.35, 7 if idx % 2 == 0 else 2, 8)

        sign_w = min(11.2, elen * 0.72)
        geom.add_box(bm, mx + nx * 0.30, my + ny * 0.30, 4.35, sign_w + 0.28, 0.24, 1.82, mat_idx=2, rot_z=ang)
        geom.create_image_quad(
            f"Shuiyunshu3_ShopSign_{idx+1}",
            mx + nx * 0.44, my + ny * 0.44, 4.35, sign_w, 1.68, ang,
            mats[RETAIL_SIGNS[idx % len(RETAIL_SIGNS)]], col,
        )

    geom.finish_bmesh_object(bm, "Shuiyunshu3_RetailStorefronts", ret_mats, col)


def _build_courtyard_garden_and_pavilion(mats, col):
    """Builds winding courtyard paths, bronze pergola corridor, mirror pool, and 1:1 walk-in 桃李亭."""
    # Main winding courtyard path from east gate into central garden + branches to lobbies
    main_path = [
        (-328.0, -118.0), (-348.0, -120.0), (-372.0, -124.0),
        (-405.0, -126.0), (-436.0, -126.0), (-472.0, -118.0), (-485.8, -110.0),
    ]
    geom.create_road_ribbon("Shuiyunshu3_PathMain", main_path, 3.6, 0.08, mats["paver_plaza"], col, thickness=0.02)
    geom.create_road_ribbon("Shuiyunshu3_PathMainCurb", main_path, 4.0, 0.06, mats["paver_dark"], col, thickness=0.02)

    branch_paths = [
        [(-372.0, -124.0), (-405.0, -96.0), (-420.0, -76.0)],
        [(-436.0, -126.0), (-450.0, -100.0), (-488.0, -84.0)],
        [(-490.0, -106.0), (-535.0, -114.0), (-555.0, -98.0)],
        [(-436.0, -126.0), (-415.0, -155.0), (-402.0, -196.0)],
        [(-472.0, -118.0), (-468.0, -155.0), (-460.0, -208.0)],
        [(-486.0, -114.0), (-524.0, -148.0), (-518.0, -216.0)],
    ]
    for i, bp in enumerate(branch_paths):
        geom.create_road_ribbon(f"Shuiyunshu3_PathBranch_{i+1}", bp, 2.6, 0.08, mats["paver_plaza"], col, thickness=0.02)

    bm = bmesh.new()
    # 0=paver_dark, 1=paver_plaza, 2=bronze, 3=wood, 4=dark_roof, 5=gold, 6=lamp_warm, 7=granite_warm, 8=dark_metal
    g_mats = [
        mats["paver_dark"], mats["paver_plaza"], mats["bronze_metal"],
        mats["wood_slat"], mats["dark_roof"], mats["gold_metal"],
        mats["lamp_warm"], mats["granite_warm"], mats["dark_metal"],
    ]

    # Dark-bronze courtyard pergola corridor along north side of central lawn (-425,-96) -> (-458,-100)
    px1, py1, px2, py2 = -425.0, -96.0, -458.0, -100.0
    p_len = math.hypot(px2 - px1, py2 - py1)
    p_ang = math.atan2(py2 - py1, px2 - px1)
    p_ux, p_uy = (px2 - px1) / p_len, (py2 - py1) / p_len
    p_nx, p_ny = -p_uy, p_ux
    pmx, pmy = (px1 + px2) * 0.5, (py1 + py2) * 0.5
    geom.add_box(bm, pmx, pmy, 0.08, p_len + 1.0, 3.6, 0.08, mat_idx=0, rot_z=p_ang)
    for k in range(7):
        d = k * (p_len / 6.0)
        for sgn in (-1.55, 1.55):
            cx, cy = px1 + p_ux * d + p_nx * sgn, py1 + p_uy * d + p_ny * sgn
            geom.add_box(bm, cx, cy, 1.65, 0.22, 0.22, 3.10, mat_idx=2, rot_z=p_ang)
    for sgn in (-1.55, 1.55):
        geom.add_box(bm, pmx + p_nx * sgn, pmy + p_ny * sgn, 3.22, p_len + 0.8, 0.24, 0.22, mat_idx=2, rot_z=p_ang)
    for r_i in range(28):
        d = -0.3 + r_i * ((p_len + 0.6) / 27.0)
        geom.add_box(bm, px1 + p_ux * d, py1 + p_uy * d, 3.36, 0.10, 3.85, 0.14, mat_idx=3 if r_i % 2 else 2, rot_z=p_ang)

    # Central Mirror Reflection Pool at (-472, -112), 20m x 9.5m
    pool_x, pool_y, pw, pd = -472.0, -112.0, 20.0, 9.5
    geom.add_box(bm, pool_x, pool_y, -0.35, pw - 0.8, pd - 0.8, 0.12, mat_idx=0)
    for dy_c in (-pd * 0.5 + 0.28, pd * 0.5 - 0.28):
        geom.add_box(bm, pool_x, pool_y + dy_c, 0.19, pw, 0.56, 0.38, mat_idx=0)
    for dx_c in (-pw * 0.5 + 0.28, pw * 0.5 - 0.28):
        geom.add_box(bm, pool_x + dx_c, pool_y, 0.19, 0.56, pd - 1.12, 0.38, mat_idx=0)
    for s_i in range(7):
        sx = pool_x - 3.6 + s_i * 1.2
        sy = pool_y - 4.0 + s_i * 1.32
        geom.add_box(bm, sx, sy, 0.21, 0.92, 1.22, 0.14, mat_idx=1, rot_z=0.12)

    # 1:1 Walk-In 桃李亭 at (-490, -110): open on East & North sides, benches on West & South
    tx, ty = -490.0, -110.0
    geom.add_box(bm, tx, ty, 0.14, 5.2, 5.2, 0.28, mat_idx=0)
    # East & North granite steps
    for st in range(3):
        geom.add_box(bm, tx + 2.75 + st * 0.35, ty, 0.22 - st * 0.06, 0.36, 2.4, 0.12, mat_idx=1)
        geom.add_box(bm, tx, ty + 2.75 + st * 0.35, 0.22 - st * 0.06, 2.4, 0.36, 0.12, mat_idx=1)
    # 4 corner columns + granite plinths
    for cx_o in (-2.05, 2.05):
        for cy_o in (-2.05, 2.05):
            geom.add_box(bm, tx + cx_o, ty + cy_o, 0.36, 0.38, 0.38, 0.16, mat_idx=7)
            geom.add_box(bm, tx + cx_o, ty + cy_o, 1.78, 0.24, 0.24, 2.76, mat_idx=2)
    # Carved wooden benches & backrests on West (-X) and South (-Y) only!
    geom.add_box(bm, tx - 1.72, ty, 0.62, 0.56, 3.85, 0.10, mat_idx=3)
    geom.add_box(bm, tx - 1.98, ty, 1.05, 0.12, 3.85, 0.55, mat_idx=3)
    geom.add_box(bm, tx, ty - 1.72, 0.62, 3.85, 0.56, 0.10, mat_idx=3)
    geom.add_box(bm, tx, ty - 1.98, 1.05, 3.85, 0.12, 0.55, mat_idx=3)
    # Top frieze beams + double-tier upturned Chinese dark-tile roof + hanging lantern
    for sgn in (-2.05, 2.05):
        geom.add_box(bm, tx + sgn, ty, 3.16, 0.22, 4.35, 0.26, mat_idx=2)
        geom.add_box(bm, tx, ty + sgn, 3.16, 4.35, 0.22, 0.26, mat_idx=2)
    for tier, (zw, span, h_step) in enumerate(((3.35, 6.2, 0.16), (3.58, 5.1, 0.22), (3.85, 3.9, 0.26), (4.15, 2.6, 0.28), (4.48, 1.4, 0.30))):
        geom.add_box(bm, tx, ty, zw, span, span, h_step, mat_idx=4)
        if tier in (0, 2):
            for c_ang in (0.785, 2.356, 3.927, 5.498):
                ex = tx + math.cos(c_ang) * (span * 0.68)
                ey = ty + math.sin(c_ang) * (span * 0.68)
                geom.add_box(bm, ex, ey, zw + 0.18, 0.72, 0.18, 0.18, mat_idx=2, rot_z=c_ang)
    geom.add_box(bm, tx, ty, 4.88, 0.26, 0.26, 0.56, mat_idx=5)
    # Hanging warm lantern inside pavilion
    geom.add_box(bm, tx, ty, 3.05, 0.04, 0.04, 0.45, mat_idx=2)
    geom.add_box(bm, tx, ty, 2.74, 0.38, 0.38, 0.42, mat_idx=6)
    geom.add_box(bm, tx, ty, 2.96, 0.44, 0.44, 0.06, mat_idx=2)
    geom.add_box(bm, tx, ty, 2.52, 0.44, 0.44, 0.06, mat_idx=2)

    # Courtyard benches & 0.88m bronze bollard pathway lights
    for bx, by, bang in [(-365, -120.5, 0.1), (-420, -122.5, -0.1), (-455, -121.0, 0.2), (-472, -104.5, 0.0)]:
        geom.add_box(bm, bx, by, 0.46, 1.8, 0.52, 0.08, mat_idx=3, rot_z=bang)
        geom.add_box(bm, bx, by, 0.24, 1.6, 0.44, 0.38, mat_idx=8, rot_z=bang)
    for lx, ly in [
        (-342, -122), (-362, -125), (-388, -127), (-418, -128), (-448, -125),
        (-462, -118), (-483, -115), (-485, -105), (-460, -105), (-430, -99),
    ]:
        geom.add_box(bm, lx, ly, 0.40, 0.14, 0.14, 0.72, mat_idx=2)
        geom.add_box(bm, lx, ly, 0.80, 0.13, 0.13, 0.12, mat_idx=6)
        geom.add_box(bm, lx, ly, 0.87, 0.16, 0.16, 0.04, mat_idx=2)

    geom.finish_bmesh_object(bm, "Shuiyunshu3_CourtyardGarden", g_mats, col)
    geom.create_ground_polygon(
        "Shuiyunshu3_PoolWater",
        [(pool_x - 9.44, pool_y - 4.19), (pool_x + 9.44, pool_y - 4.19),
         (pool_x + 9.44, pool_y + 4.19), (pool_x - 9.44, pool_y + 4.19)],
        0.24, mats["water_lake"], col,
    )


def build_shuiyunshu(osm_data, mats):
    """Builds 冠通·水云墅三期（桃李湾）compound, main gate, 11 towers, 4 retail storefronts & garden."""
    col = geom.get_collection("Shuiyunshu3")
    _build_ground_and_fence(osm_data, mats, col)
    _build_main_east_gate(mats, col)
    _build_residential_towers(osm_data, mats, col)
    _build_retail_street(osm_data, mats, col)
    _build_courtyard_garden_and_pavilion(mats, col)
    return {
        "collection": col.name,
        "towers": len(osm_data["shuiyunshu3Buildings"]),
        "retail_blocks": len(osm_data["shuiyunshu3Retail"]),
        "objects": len(col.objects),
    }
