"""Photo-Exact Sculptural Gymnasium (`体育馆 T1`) & Stepped Natatorium (`游泳馆`)
for 湖北省襄阳市第四中学（环城南路新校区） — modeled directly from Bilibili
`BV17841137KZ` (`step_25_shot_2.png`, `step_12.png`) and real interior/courtyard
photographs of the hollowed-out 1F open-air Table Tennis Piloti (`一楼架空层乒乓球区`).

Architecture:
- 1F Open-Air Piloti (`z = 0.56m .. 4.76m`): full-footprint hollowed-out ground floor
  open along the North (facing the 3 outdoor basketball courts), South (facing 创举路),
  and East (facing east courts & teaching wings) colonnades, carried by slender round
  white interior columns (Ø0.60m), rectangular perimeter piers (0.58m), and a crisp
  white coffered waffle-slab ceiling (`密肋井字梁`, ~1.6m pitch) with exposed galvanized
  overhead conduits cleanly terminated into walls/soffit, floor-standing hydrant housings,
  polished speckled terrazzo floor with flush 6mm expansion joints, west enclosed service
  & walkable 1F->2F stairwell core, and 30 linked instances of welded arched-leg outdoor
  ping-pong tables (`Proto_PingPong_Table`).
- 2F Elevated Indoor Basketball Arena (`z = 5.25m .. 16.20m`): dramatically outward-
  flaring trapezoidal gunmetal-grey upper monolith with stepped clay-red & dark-glass
  reveals, daylight clerestory openings, recessed standing-seam blue roof deck, maple
  hardwood court with jump circle/3pt arcs, connected hoops with circular rims & nets,
  wall-anchored bleachers with stair aisles, wall-to-wall Warren trusses & scoreboard.
- Attached West Natatorium (`游泳馆`): stepped lower gunmetal/charcoal aquatic hall
  sealed cleanly against the main arena's leaning west wall (zero envelope gaps).
"""
import math
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

import geom


def _l2w(ox, oy, ang, lx, ly):
    ca, sa = math.cos(ang), math.sin(ang)
    return ox + lx * ca - ly * sa, oy + lx * sa + ly * ca


def _make_mat(name, col, rough=0.45, metal=0.0, coat=0.0, coat_rough=0.22,
              emit_col=None, emit_str=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emit_col and emit_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return m


def _quad_w(bm, ox, oy, ang, p0, p1, p2, p3, mi):
    vs = []
    for lx, ly, lz in (p0, p1, p2, p3):
        wx, wy = _l2w(ox, oy, ang, lx, ly)
        vs.append(bm.verts.new((wx, wy, lz)))
    try:
        f = bm.faces.new(vs)
        f.material_index = mi
        return f
    except ValueError:
        return None


def _lbox(bm, ox, oy, ang, lx, ly, cz, sx, sy, sz, mi, rz_off=0.0):
    wx, wy = _l2w(ox, oy, ang, lx, ly)
    geom.add_box(bm, wx, wy, cz, sx, sy, sz, mat_idx=mi, rot_z=ang + rz_off)


def _lcyl(bm, ox, oy, ang, p0, p1, radius, segs=16, mi=0, smooth=True):
    w0 = (*_l2w(ox, oy, ang, p0[0], p0[1]), p0[2])
    w1 = (*_l2w(ox, oy, ang, p1[0], p1[1]), p1[2])
    geom.add_cyl_along(bm, w0, w1, radius, segs=segs, mat_idx=mi, smooth=smooth)


def _add_smooth_tube(bm, pts, radius, segs=16, mat_idx=2):
    """Extrude one continuous smoothly-shaded welded curved steel tube along 3D polyline pts."""
    pts = [Vector(p) for p in pts]
    if len(pts) < 2:
        return
    rings = []
    prev_n = None
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = ((pts[i] - pts[i - 1]).normalized() + (pts[i + 1] - pts[i]).normalized()).normalized()
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            n = t.cross(ref).normalized()
        else:
            n = (prev_n - t * prev_n.dot(t))
            n = n.normalized() if n.length > 1e-5 else t.cross(Vector((0.0, 0.0, 1.0))).normalized()
        b = t.cross(n).normalized()
        prev_n = n
        ring = []
        for k in range(segs):
            a = k * math.tau / segs
            v = bm.verts.new(p + (n * math.cos(a) + b * math.sin(a)) * radius)
            ring.append(v)
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = mat_idx
            f.smooth = True
    for cap_ring, rev in ((rings[0], True), (rings[-1], False)):
        f = bm.faces.new(list(reversed(cap_ring)) if rev else cap_ring)
        f.material_index = mat_idx


def _build_pingpong_prototype(m_blue, m_edge, m_orange, m_white, m_net):
    """Build one shared, photo-faithful welded arched-leg outdoor ping-pong table mesh
    (origin at floor center, length 2.74m along X, width 1.525m along Y, top z=0.76m).
    Every tube joint shares exact parametric coordinates — zero floating stubs."""
    name = "Proto_PingPong_Table"
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]

    bm = bmesh.new()
    # Mat indices: 0=blue top, 1=dark navy edge/frame, 2=vermilion powder-coated steel, 3=white lines, 4=perforated metal net
    tz = 0.741  # top surface at z = 0.760m
    geom.add_box(bm, 0.0, 0.0, tz, 2.724, 1.508, 0.038, mat_idx=0)
    # Slim flush dark-navy protective edge trim (matches photo — no chunky coffin border)
    for sy in (-0.758, 0.758):
        geom.add_box(bm, 0.0, sy, tz - 0.004, 2.748, 0.016, 0.044, mat_idx=1)
    for sx in (-1.366, 1.366):
        geom.add_box(bm, sx, 0.0, tz - 0.004, 0.016, 1.532, 0.044, mat_idx=1)
    # Recessed dark steel under-frame rails directly beneath tabletop
    for sy in (-0.50, 0.50):
        geom.add_box(bm, 0.0, sy, 0.700, 2.12, 0.032, 0.034, mat_idx=1)
    for sx in (-0.84, 0.0, 0.84):
        geom.add_box(bm, sx, 0.0, 0.700, 0.032, 1.02, 0.034, mat_idx=1)

    # Flush crisp white regulation stripes (1.2mm thin)
    z_line = 0.7607
    for sy in (-0.740, 0.740):
        geom.add_box(bm, 0.0, sy, z_line, 2.716, 0.020, 0.0014, mat_idx=3)
    for sx in (-1.350, 1.350):
        geom.add_box(bm, sx, 0.0, z_line, 0.020, 1.500, 0.0014, mat_idx=3)
    geom.add_box(bm, 0.0, 0.0, z_line, 2.690, 0.013, 0.0014, mat_idx=3)

    # Exact welded rainbow-arch undercarriage (matches media_1798391084276_b86d4203.jpg!):
    # Continuous sweeping rainbow arch goes all the way from left floor footplate through
    # center under-apron to right floor footplate; upper diagonal leg struts branch cleanly
    # from exact weld nodes on the arch up to the outer tabletop rails; transverse cross-ties
    # weld directly between the +Y and -Y nodes!
    def _arch_pt(u, sy_sgn):
        # u in [-1, 1]; at u=0 -> (0, ±0.49, 0.692); at u=±1 -> (±1.00, ±0.56, 0.014)
        x = u * 1.00
        y = sy_sgn * (0.49 + 0.07 * (u * u))
        z = 0.692 - 0.678 * (u * u)
        return (x, y, z)

    u_join = 0.70
    for sy_sgn in (-1.0, 1.0):
        arch_pts = [_arch_pt(-1.0 + 2.0 * (i / 20.0), sy_sgn) for i in range(21)]
        _add_smooth_tube(bm, arch_pts, 0.024, segs=16, mat_idx=2)
        for sx_sgn in (-1.0, 1.0):
            # Bolted square steel footplate at exact arch foot (u = ±1.0)
            fx, fy, _ = _arch_pt(sx_sgn, sy_sgn)
            geom.add_box(bm, fx, fy, 0.007, 0.125, 0.125, 0.014, mat_idx=2)
            # Continuous smooth-bent outer leg strut welded from exact arch node P_join up to outer rail
            p_join = _arch_pt(sx_sgn * u_join, sy_sgn)
            p_mid = (sx_sgn * 0.85, sy_sgn * 0.51, 0.54)
            p_top = (sx_sgn * 0.90, sy_sgn * 0.495, 0.698)
            _add_smooth_tube(bm, (p_join, p_mid, p_top), 0.022, segs=16, mat_idx=2)

    # Transverse cross-tie bars welded directly between exact +Y and -Y arch nodes (zero gap!)
    for sx_sgn in (-1.0, 1.0):
        p_neg = _arch_pt(sx_sgn * u_join, -1.0)
        p_pos = _arch_pt(sx_sgn * u_join, 1.0)
        _add_smooth_tube(bm, (p_neg, p_pos), 0.019, segs=12, mat_idx=2)

    # Rigid black outdoor perforated steel mesh net (z = 0.76 .. 0.915m)
    for sy_sgn in (-1.0, 1.0):
        geom.add_box(bm, 0.0, sy_sgn * 0.772, 0.818, 0.036, 0.028, 0.190, mat_idx=1)
    geom.add_cyl_along(bm, (0.0, -0.780, 0.912), (0.0, 0.780, 0.912), 0.010, segs=10, mat_idx=1, smooth=True)
    geom.add_cyl_along(bm, (0.0, -0.780, 0.768), (0.0, 0.780, 0.768), 0.008, segs=10, mat_idx=1, smooth=True)
    # Thin net screen (upgraded with perforated steel alpha mesh in photo_day.py!)
    geom.add_box(bm, 0.0, 0.0, 0.840, 0.004, 1.536, 0.138, mat_idx=4)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for mat in (m_blue, m_edge, m_orange, m_white, m_net):
        mesh.materials.append(mat)
    mesh.update()
    return mesh


def build_gymnasium(mats, col, *, daytime=False):
    """Build photo-exact slanted trapezoidal Gymnasium + Natatorium +
    full hollowed-out 1F Piloti Table Tennis Hall + elevated 2F Indoor Basketball Arena."""
    gx, gy, gang = -182.0, -16.0, 0.143

    gmats = {
        "shell": _make_mat("gym_gunmetal_shell", (0.24, 0.25, 0.27), rough=0.46, metal=0.45),
        "shell_dark": _make_mat("gym_gunmetal_dark", (0.13, 0.14, 0.16), rough=0.48, metal=0.45),
        "terracotta": _make_mat("gym_terracotta_slot", (0.62, 0.23, 0.13), rough=0.58),
        "maple": _make_mat("gym_maple_court", (0.60, 0.41, 0.20), rough=0.26, coat=0.35, coat_rough=0.16),
        "court_border": _make_mat("gym_court_blue_border", (0.10, 0.28, 0.54), rough=0.36, coat=0.20, coat_rough=0.22),
        "bleacher_red": _make_mat("gym_bleacher_red", (0.56, 0.12, 0.11), rough=0.44),
        "bleacher_blue": _make_mat("gym_bleacher_blue", (0.12, 0.26, 0.52), rough=0.44),
        "led_flood": _make_mat("gym_stadium_led", (0.98, 0.99, 1.0), rough=0.18, emit_col=(1.0, 0.98, 0.94), emit_str=16.0),
        "scoreboard": _make_mat("gym_scoreboard_led", (0.018, 0.022, 0.028), rough=0.12, coat=0.65, coat_rough=0.06),
        "pool_water": _make_mat("gym_pool_water", (0.12, 0.52, 0.72), rough=0.08, coat=0.65, coat_rough=0.06),
        "backboard_glass": _make_mat("basketball_backboard_glass", (0.92, 0.96, 0.95), rough=0.03, coat=0.80, coat_rough=0.02),
    }
    # Bind custom 2K Xiangyang No. 4 SMD LED scoreboard texture cleanly for both Cycles & WebGL!
    sb_png = Path(__file__).resolve().parent.parent / "assets" / "signs" / "gym_scoreboard.png"
    if sb_png.exists():
        m_sb = gmats["scoreboard"]
        nt_sb = m_sb.node_tree
        bs_sb = nt_sb.nodes.get("Principled BSDF")
        tex_sb = nt_sb.nodes.new("ShaderNodeTexImage")
        tex_sb.image = bpy.data.images.load(str(sb_png), check_existing=True)
        tex_sb.extension = "CLIP"
        nt_sb.links.new(tex_sb.outputs["Color"], bs_sb.inputs["Base Color"])
        nt_sb.links.new(tex_sb.outputs["Color"], bs_sb.inputs["Emission Color"])
        bs_sb.inputs["Emission Strength"].default_value = 1.65

    # Mat indices:
    # 0=shell, 1=shell_dark, 2=terracotta, 3=roof_blue_waterproof, 4=arch_glass,
    # 5=granite_grey, 6=paver_plaza, 7=maple, 8=court_border, 9=road_white,
    # 10=bleacher_red, 11=bleacher_blue, 12=led_flood, 13=scoreboard, 14=steel_brushed,
    # 15=pool_water, 16=white_marble
    mat_list = [
        gmats["shell"],
        gmats["shell_dark"],
        gmats["terracotta"],
        mats.get("roof_blue_waterproof", mats["dark_roof"]),
        mats["arch_glass"],
        mats["granite_grey"],
        mats["paver_plaza"],
        gmats["maple"],
        gmats["court_border"],
        mats["road_white"],
        gmats["bleacher_red"],
        gmats["bleacher_blue"],
        gmats["led_flood"],
        gmats["scoreboard"],
        mats["steel_brushed"],
        gmats["pool_water"],
        mats["white_marble"],
    ]

    bm = bmesh.new()

    # =========================================================================
    # 1. MAIN SPORTS ARENA SHELL & 1F HOLLOWED-OUT PILOTI DATUMS
    # =========================================================================
    xb0, xb1, yb0, yb1 = -12.0, 38.0, -24.5, 16.5
    xt0, xt1, yt0, yt1 = -14.2, 43.2, -29.2, 18.2
    z_floor = 0.56
    z_soffit = 4.76
    z_arena = 5.25 if daytime else z_floor
    z_top = 16.20 if daytime else 15.80
    z_roof_deck = z_top - 1.15
    margin = 2.6

    if daytime:
        xt0 = -17.8
        margin = 2.08
        mat_list[2] = _make_mat("gym_recess_red", (0.38, 0.038, 0.038), rough=0.56)
        mat_list.append(_make_mat("gym_ribbon", (0.028, 0.055, 0.075), rough=0.14, metal=0.35, coat=0.85, coat_rough=0.05))  # 17
        mat_list[3] = _make_mat("gym_blue_deck", (0.074, 0.195, 0.34), rough=0.66)
        # Dedicated 1F Piloti architectural materials (upgraded further in photo_day.py!)
        mi_plaster = len(mat_list); mat_list.append(_make_mat("gym_piloti_plaster", (0.87, 0.865, 0.84), rough=0.82))
        mi_terrazzo = len(mat_list); mat_list.append(_make_mat("gym_terrazzo_floor", (0.46, 0.44, 0.40), rough=0.34, coat=0.16, coat_rough=0.25))
        mi_joint = len(mat_list); mat_list.append(_make_mat("gym_terrazzo_joint", (0.12, 0.115, 0.105), rough=0.50, metal=0.28))
        mi_conduit = len(mat_list); mat_list.append(_make_mat("gym_conduit_galv", (0.68, 0.70, 0.72), rough=0.30, metal=0.90))
        mi_door = len(mat_list); mat_list.append(_make_mat("gym_service_door_grey", (0.44, 0.47, 0.50), rough=0.44, metal=0.28))
        mi_hydrant = len(mat_list); mat_list.append(_make_mat("gym_hydrant_red", (0.64, 0.08, 0.07), rough=0.36, metal=0.12, coat=0.20, coat_rough=0.20))
        mi_pad_teal = len(mat_list); mat_list.append(_make_mat("gym_pad_teal", (0.36, 0.62, 0.68), rough=0.54))
        mi_piloti_led = len(mat_list); mat_list.append(_make_mat("gym_piloti_led", (0.86, 0.86, 0.84), rough=0.45))
        mi_bb_glass = len(mat_list); mat_list.append(gmats["backboard_glass"])
        mi_exit_green = len(mat_list); mat_list.append(_make_mat("gym_exit_green", (0.06, 0.68, 0.22), rough=0.25, emit_col=(0.08, 0.85, 0.28), emit_str=3.5))
        mi_fire_pipe = len(mat_list); mat_list.append(_make_mat("gym_fire_pipe_red", (0.66, 0.055, 0.048), rough=0.26, metal=0.22, coat=0.35, coat_rough=0.16))
        mi_brass = len(mat_list); mat_list.append(_make_mat("gym_brass_valve", (0.76, 0.56, 0.20), rough=0.28, metal=0.92))
    else:
        mi_bb_glass = 4

    if daytime:
        # Podium plinth matches exact 50.0 x 41.0 terrazzo footprint (never swallows exterior steps!)
        _lbox(bm, gx, gy, gang, 13.0, -4.0, 0.25, 50.0, 41.0, 0.50, 5)
        # Seamless polished terrazzo 1F floor slab across entire piloti footprint (z_top = 0.560m)
        _lbox(bm, gx, gy, gang, 13.0, -4.0, z_floor - 0.03, 50.0, 41.0, 0.06, mi_terrazzo)

        # Flush 6mm brass/ebonite terrazzo expansion joints (clipped outside west utility room & stair core!)
        for jx in (-4.4, -0.8, 2.8, 6.4, 10.0, 13.6, 17.2, 20.8, 24.4, 28.0, 31.6, 35.2):
            if jx < -1.15:
                # Split around protruding utility room (ly in [1.4..11.6])
                _lbox(bm, gx, gy, gang, jx, -11.4, z_floor + 0.0004, 0.006, 25.6, 0.0008, mi_joint)
                _lbox(bm, gx, gy, gang, jx, 14.0, z_floor + 0.0004, 0.006, 4.6, 0.0008, mi_joint)
            else:
                _lbox(bm, gx, gy, gang, jx, -4.0, z_floor + 0.0004, 0.006, 40.6, 0.0008, mi_joint)
        for jy in (-21.0, -17.4, -13.8, -10.2, -6.6, -3.0, 0.6, 4.2, 7.8, 11.4, 15.0):
            x_start = -1.15 if 1.4 <= jy <= 11.6 else -4.75
            x_end = 37.8
            _lbox(bm, gx, gy, gang, (x_start + x_end) * 0.5, jy, z_floor + 0.0004, x_end - x_start, 0.006, 0.0008, mi_joint)

        # Crisp 3-step granite approaches cleanly flush between flanking piers with squared granite cheek curbs (zero triangular step nub!)
        for st in range(3):
            z_step_top = 0.42 - st * 0.14
            z_step_cz = z_step_top * 0.5
            # South steps spanning cleanly from West-South pier (-4.80) to East-South pier (36.40) -> zero exposed gap!
            _lbox(bm, gx, gy, gang, 15.80, yb0 - 0.225 - st * 0.45, z_step_cz, 41.2, 0.45, z_step_top, 5)
            # North steps (ly = 16.5 .. 17.85 — 4.4m clear walkway before outdoor basketball hoops!)
            _lbox(bm, gx, gy, gang, 15.80, yb1 + 0.225 + st * 0.45, z_step_cz, 41.2, 0.45, z_step_top, 5)
            # East steps (lx = 38.0 .. 39.35)
            _lbox(bm, gx, gy, gang, xb1 + 0.225 + st * 0.45, -4.0, z_step_cz, 0.45, 33.0, z_step_top, 5)
        # Squared granite cheek curbs neatly capping step ends cleanly flush with flanking piers (zero protruding west nub!)
        for cx_ck in (-4.68, 36.52):
            _lbox(bm, gx, gy, gang, cx_ck, yb0 - 0.675, 0.23, 0.24, 1.38, 0.46, 5)
            _lbox(bm, gx, gy, gang, cx_ck, yb1 + 0.675, 0.23, 0.24, 1.38, 0.46, 5)
        for cy_ck in (-20.62, 12.62):
            _lbox(bm, gx, gy, gang, xb1 + 0.675, cy_ck, 0.23, 1.38, 0.24, 0.46, 5)
        # Flush paved threshold aprons (South extended west to seal corner lawn sliver flush with intersecting sidewalk!)
        _lbox(bm, gx, gy, gang, 13.5, yb0 - 4.35, 0.032, 51.0, 5.8, 0.072, 6)
        _lbox(bm, gx, gy, gang, 15.0, yb1 + 4.15, 0.052, 49.0, 5.6, 0.104, 6)
        _lbox(bm, gx, gy, gang, xb1 + 2.65, -4.0, 0.035, 2.6, 36.0, 0.076, 6)
    else:
        _lbox(bm, gx, gy, gang, 13.5, -4.0, 0.28, 54.0, 44.0, 0.56, 5)
        _lbox(bm, gx, gy, gang, 13.0, -28.0, 0.14, 42.0, 7.5, 0.28, 6)
        for st in range(3):
            _lbox(bm, gx, gy, gang, 13.0, -25.4 - st * 0.65, 0.44 - st * 0.13, 24.0 + st * 1.4, 0.70, 0.14, 5)

    if daytime:
        def frac(z):
            return (z - z_floor) / (z_top - z_floor)

        def x_west(z):
            return xb0 + (xt0 - xb0) * frac(z)

        def x_east(z):
            return xb1 + (xt1 - xb1) * frac(z)

        def y_south(z):
            return yb0 + (yt0 - yb0) * frac(z)

        def y_north(z):
            return yb1 + (yt1 - yb1) * frac(z)

        def south(x, z):
            return (x, y_south(z), z)

        def north(x, z):
            return (x, y_north(z), z)

        def east(y, z, offset=0.0):
            return (x_east(z) + offset, y, z)

        def span(z):
            return x_west(z), x_east(z)

        def panel(a, b, c, d, material=0):
            _quad_w(bm, gx, gy, gang, a, b, c, d, material)

        # ---------------------------------------------------------------------
        # 1A. UPPER OUTWARD-FLARING MONOLITH SHELL (z = z_soffit .. z_top) +
        #     GROUND-LEVEL CORNER SCULPTURAL SHEAR PIERS (open 1F on N/S/E!)
        # ---------------------------------------------------------------------
        base = z_soffit
        sill, step, head = 6.25, 8.15, 11.85
        xw_b, xe_b = span(base)
        ys_b, yn_b = y_south(base), y_north(base)

        # Inner 2F wall anchor planes — strictly INBOARD of exterior recesses so ZERO piercing!
        y_in_s_bot, y_in_s_top = yb0 + 1.55, yb0 + 0.75   # -22.95 .. -23.75 (always north of back=-24.35!)
        y_in_n_bot, y_in_n_top = yb1 - 1.65, yt1 - 2.35   # +14.85 .. +15.85 (always south of n_back=+16.05!)
        x_in_e_bot, x_in_e_top = xe_b - 1.35, xt1 - 1.85  # +38.05 .. +41.35

        def y_in_s(z):
            return y_in_s_bot + (y_in_s_top - y_in_s_bot) * ((z - z_arena) / (z_top - z_arena))

        def y_in_n(z):
            return y_in_n_bot + (y_in_n_top - y_in_n_bot) * ((z - z_arena) / (z_top - z_arena))

        def x_in_e(z):
            return x_in_e_bot + (x_in_e_top - x_in_e_bot) * ((z - z_arena) / (z_top - z_arena))

        # West upper wall above Natatorium (full height z_floor..z_top)
        panel((xb0, yb1, z_floor), (xb0, yb0, z_floor), (xt0, yt0, z_top), (xt0, yt1, z_top), 0)

        # East exterior upper flared monolith (z = base..z_top) — split cleanly around 2F glazed ribbon (z=9.25..11.60)!
        panel((xe_b, ys_b, base), (xe_b, yn_b, base), (x_east(9.25), y_north(9.25), 9.25), (x_east(9.25), y_south(9.25), 9.25), 0)
        panel((x_east(11.60), y_south(11.60), 11.60), (x_east(11.60), y_north(11.60), 11.60), (xt1, yt1, z_top), (xt1, yt0, z_top), 0)
        # Solid east end cheeks flanking the glass ribbon (ly in [y_south..-23.0] and [12.7..y_north])
        panel((x_east(9.25), y_south(9.25), 9.25), (x_east(9.25), -23.0, 9.25), (x_east(11.60), -23.0, 11.60), (x_east(11.60), y_south(11.60), 11.60), 0)
        panel((x_east(9.25), 12.7, 9.25), (x_east(9.25), y_north(9.25), 9.25), (x_east(11.60), y_north(11.60), 11.60), (x_east(11.60), 12.7, 11.60), 0)

        # Inner face of East 2F wall — ALSO split around the z=9.25..11.60 clerestory ribbon so real daylight enters 2F!
        panel((x_in_e(z_arena), y_in_n(z_arena), z_arena), (x_in_e(z_arena), y_in_s(z_arena), z_arena),
              (x_in_e(9.25), y_in_s(9.25), 9.25), (x_in_e(9.25), y_in_n(9.25), 9.25), 1)
        panel((x_in_e(11.60), y_in_n(11.60), 11.60), (x_in_e(11.60), y_in_s(11.60), 11.60),
              (x_in_e(z_top), y_in_s(z_top), z_top), (x_in_e(z_top), y_in_n(z_top), z_top), 1)
        # Clerestory sill & head jamb returns linking East exterior ribbon to East inner 2F wall
        panel((x_east(9.25), -23.0, 9.25), (x_east(9.25), 12.7, 9.25), (x_in_e(9.25), 12.7, 9.25), (x_in_e(9.25), -23.0, 9.25), 1)
        panel((x_in_e(11.60), -23.0, 11.60), (x_in_e(11.60), 12.7, 11.60), (x_east(11.60), 12.7, 11.60), (x_east(11.60), -23.0, 11.60), 1)

        # East-South & East-North corner shear piers: exterior keeps flared ACP shell, NE interior trimmed to slim vertical column at y=15.35 (eliminates slanted white fin inside NE piloti!)
        panel((xb1, yb0, z_floor), (xb1, -21.8, z_floor), (xe_b, -21.8, base), (xe_b, ys_b, base), 0)
        panel((xb1, 15.35, z_floor), (xb1, yb1, z_floor), (xe_b, yn_b, base), (xe_b, 15.35, base), 0)
        panel((37.05, -21.8, z_floor), (xb1, -21.8, z_floor), (xe_b, -21.8, base), (37.05, -21.8, base), mi_plaster)
        panel((37.05, -21.8, z_floor), (37.05, yb0, z_floor), (37.05, ys_b, base), (37.05, -21.8, base), mi_plaster)
        panel((xb1, 15.35, z_floor), (37.05, 15.35, z_floor), (37.05, 15.35, base), (xe_b, 15.35, base), mi_plaster)
        panel((37.05, yb1, z_floor), (37.05, 15.35, z_floor), (37.05, 15.35, base), (37.05, yb1, base), mi_plaster)

        # South facade: corner ground-to-base piers + wide-open piloti (-4.8..37.05)
        panel(south(xb0, z_floor), south(-4.8, z_floor), south(-4.8, base), south(xw_b, base), 0)
        panel(south(37.05, z_floor), south(xb1, z_floor), south(xe_b, base), south(37.05, base), 0)
        # Exterior-only dark jamb return at West-South cantilever (stops strictly at yb0, never overlaps white interior wall!)
        panel(south(-4.8, z_floor), (-4.8, yb0, z_floor), (-4.8, yb0, base), south(-4.8, base), 1)
        # Downward-facing (-Z normal!) cantilevered overhang soffit caps closing South, North & East eaves cleanly!
        panel(south(37.05, base), south(-4.8, base), (-4.8, yb0, base), (37.05, yb0, base), mi_plaster)
        panel(north(-4.8, base), north(37.05, base), (37.05, yb1, base), (-4.8, yb1, base), mi_plaster)
        panel((xe_b, 13.8, base), (xe_b, -21.8, base), (xb1, -21.8, base), (xb1, 13.8, base), mi_plaster)

        # Upper South facade (z = base..z_top) with TRUE 3D stepped dark-glass & recessed terracotta clay reveal (+ sloped aluminum divider frame!)
        panel(south(xw_b, base), south(xe_b, base), south(span(sill)[1], sill), south(span(sill)[0], sill), 0)
        panel(south(span(head)[0], head), south(span(head)[1], head), south(xt1, z_top), south(xt0, z_top), 0)
        back = yb0 + 0.15
        back_red = back + 0.22  # step terracotta 22cm deeper than dark glazing for genuine architectural recess shadow!
        for z0, z1, x0, x1, red0, red1 in ((sill, step, -12, -12, 7, 9.8),
                                           (step, head, 4, 5.9, 9.8, 15.5)):
            panel(south(span(z0)[0], z0), south(x0, z0), south(x1, z1), south(span(z1)[0], z1), 0)
            panel(south(32, z0), south(span(z0)[1], z0), south(span(z1)[1], z1), south(32, z1), 0)
            panel((x0, back, z0), (red0, back, z0), (red1, back, z1), (x1, back, z1), 17)
            panel((red0, back_red, z0), (32, back_red, z0), (32, back_red, z1), (red1, back_red, z1), 2)
            # True 3D recessed reveal return & proud diagonal aluminum mullion separating glass from recessed terracotta!
            panel((red0, back, z0), (red0, back_red, z0), (red1, back_red, z1), (red1, back, z1), 1)
            _lcyl(bm, gx, gy, gang, (red0, back - 0.05, z0), (red1, back - 0.05, z1), 0.085, segs=8, mi=1, smooth=False)
            panel(south(x0, z0), south(x1, z1), (x1, back, z1), (x0, back, z0), 1)
            panel(south(32, z0), south(32, z1), (32, back_red, z1), (32, back_red, z0), 1)
        for a, b, z, y_b in ((-12, 7, sill, back), (7, 32, sill, back_red), (-12, 4, step, back),
                             (5.9, 15.5, head, back), (15.5, 32, head, back_red)):
            panel(south(a, z), south(b, z), (b, y_b, z), (a, y_b, z), 1)
        # Clip vertical mullions cleanly to their own glass vs recessed terracotta planes (zero bars slicing across diagonal!)
        for x in range(-11, 15, 2):
            if 4 <= x <= 5:
                continue
            z_lo_g = sill if x <= 7 else (sill + (step - sill) * (x - 7.0) / 2.8 if x < 9.8 else step + (head - step) * (x - 9.8) / 5.7)
            z_hi_g = step if x < 6 else head
            if z_hi_g > z_lo_g + 0.35:
                _lbox(bm, gx, gy, gang, x, back - 0.04, (z_lo_g + z_hi_g) * 0.5, 0.08, 0.10, z_hi_g - z_lo_g, 1)
        for x in range(9, 32, 2):
            z_hi_r = head if x >= 15.5 else (step + (head - step) * (x - 9.8) / 5.7 if x >= 9.8 else sill + (step - sill) * (x - 7.0) / 2.8)
            if z_hi_r > sill + 0.35:
                _lbox(bm, gx, gy, gang, x, back_red - 0.04, (sill + z_hi_r) * 0.5, 0.055, 0.08, z_hi_r - sill, 1)
        # Inner south 2F arena wall — split cleanly around upper glazed clerestory band (z=9.25..11.60, lx=-10..12) for daylight coherence!
        panel((xw_b + 1.2, y_in_s(z_arena), z_arena), (x_in_e(z_arena), y_in_s(z_arena), z_arena),
              (x_in_e(9.25), y_in_s(9.25), 9.25), (xw_b + 1.2, y_in_s(9.25), 9.25), 1)
        panel((xw_b + 1.2, y_in_s(11.60), 11.60), (x_in_e(11.60), y_in_s(11.60), 11.60),
              (x_in_e(z_top), y_in_s(z_top), z_top), (xt0 + 1.4, y_in_s(z_top), z_top), 1)
        panel((14.0, y_in_s(9.25), 9.25), (x_in_e(9.25), y_in_s(9.25), 9.25),
              (x_in_e(11.60), y_in_s(11.60), 11.60), (14.0, y_in_s(11.60), 11.60), 1)
        panel((xw_b + 1.2, y_in_s(9.25), 9.25), (14.0, y_in_s(9.25), 9.25),
              (14.0, y_in_s(11.60), 11.60), (xw_b + 1.2, y_in_s(11.60), 11.60), 4)

        # North facade: corner ground-to-base piers + wide-open piloti (-4.8..37.05)
        panel(north(-4.8, z_floor), north(xb0, z_floor), north(xw_b, base), north(-4.8, base), 0)
        panel(north(xb1, z_floor), north(37.05, z_floor), north(37.05, base), north(xe_b, base), 0)
        # Exterior-only dark jamb return at West-North cantilever (stops strictly at yb1, zero overlap with white interior wall!)
        panel((-4.8, yb1, z_floor), north(-4.8, z_floor), north(-4.8, base), (-4.8, yb1, base), 1)

        # Inner 2F north wall: acoustic architectural panels behind solid west ACP shell (-16.8..5.9) & real glazed clerestory aligned with exterior window (5.9..32.0)!
        panel((xw_b + 1.2, y_in_n(z_arena), z_arena), (x_in_e(z_arena), y_in_n(z_arena), z_arena),
              (x_in_e(9.25), y_in_n(9.25), 9.25), (xw_b + 1.2, y_in_n(9.25), 9.25), 1)
        panel((xw_b + 1.2, y_in_n(11.60), 11.60), (x_in_e(11.60), y_in_n(11.60), 11.60),
              (x_in_e(z_top), y_in_n(z_top), z_top), (xt0 + 1.4, y_in_n(z_top), z_top), 1)
        panel((32.0, y_in_n(9.25), 9.25), (x_in_e(9.25), y_in_n(9.25), 9.25),
              (x_in_e(11.60), y_in_n(11.60), 11.60), (32.0, y_in_n(11.60), 11.60), 1)
        # Solid warm acoustic-slat backing on left side behind opaque ACP exterior (ZERO pitch-black dead cavity next to scoreboard!)
        panel((5.9, y_in_n(9.25), 9.25), (xw_b + 1.2, y_in_n(9.25), 9.25),
              (xw_b + 1.2, y_in_n(11.60), 11.60), (5.9, y_in_n(11.60), 11.60), 15)
        # Glazed clerestory ribbon where exterior north facade has its glazed trapezoid & terracotta recess (5.9..32.0)
        panel((32.0, y_in_n(9.25), 9.25), (5.9, y_in_n(9.25), 9.25),
              (5.9, y_in_n(11.60), 11.60), (32.0, y_in_n(11.60), 11.60), 4)
        for mx_cl in range(-10, 33, 2):
            _lbox(bm, gx, gy, gang, float(mx_cl), y_in_n(10.42) - 0.04, 10.425, 0.08, 0.14, 2.35, 1)
        _lbox(bm, gx, gy, gang, 11.0, y_in_n(10.42) - 0.04, 10.42, 43.0, 0.12, 0.08, 1)
        panel(north(xe_b, base), north(xw_b, base), north(span(sill)[0], sill), north(span(sill)[1], sill), 0)
        panel(north(span(head)[1], head), north(span(head)[0], head), north(xt0, z_top), north(xt1, z_top), 0)
        n_back = yb1 - 0.45
        n_back_red = n_back - 0.22
        for z0, z1, x0, x1, red0, red1 in ((sill, step, -12, -12, 7, 9.8),
                                           (step, head, 4, 5.9, 9.8, 15.5)):
            panel(north(x0, z0), north(span(z0)[0], z0), north(span(z1)[0], z1), north(x1, z1), 0)
            panel(north(span(z0)[1], z0), north(32, z0), north(32, z1), north(span(z1)[1], z1), 0)
            panel((red0, n_back, z0), (x0, n_back, z0), (x1, n_back, z1), (red1, n_back, z1), 17)
            panel((32, n_back_red, z0), (red0, n_back_red, z0), (red1, n_back_red, z1), (32, n_back_red, z1), 2)
            # True 3D recessed reveal & proud diagonal aluminum mullion separating North glass from recessed terracotta!
            panel((red0, n_back_red, z0), (red0, n_back, z0), (red1, n_back, z1), (red1, n_back_red, z1), 1)
            _lcyl(bm, gx, gy, gang, (red0, n_back + 0.05, z0), (red1, n_back + 0.05, z1), 0.085, segs=8, mi=1, smooth=False)
            panel((x0, n_back, z0), north(x0, z0), north(x1, z1), (x1, n_back, z1), 1)
            panel(north(32, z0), (32, n_back_red, z0), (32, n_back_red, z1), north(32, z1), 1)
        for a, b, z, y_nb, up in ((-12, 7, sill, n_back, True), (7, 32, sill, n_back_red, True),
                                  (-12, 4, step, n_back, True), (5.9, 15.5, head, n_back, False),
                                  (15.5, 32, head, n_back_red, False)):
            if up:
                panel((a, y_nb, z), (b, y_nb, z), north(b, z), north(a, z), 1)
            else:
                panel(north(a, z), north(b, z), (b, y_nb, z), (a, y_nb, z), 1)
        for x in range(-11, 15, 2):
            if 4 <= x <= 5:
                continue
            z_lo_g = sill if x <= 7 else (sill + (step - sill) * (x - 7.0) / 2.8 if x < 9.8 else step + (head - step) * (x - 9.8) / 5.7)
            z_hi_g = step if x < 6 else head
            if z_hi_g > z_lo_g + 0.35:
                _lbox(bm, gx, gy, gang, x, n_back + 0.045, (z_lo_g + z_hi_g) * 0.5, 0.06, 0.09, z_hi_g - z_lo_g, 1)
        for x in range(9, 32, 2):
            z_hi_r = head if x >= 15.5 else (step + (head - step) * (x - 9.8) / 5.7 if x >= 9.8 else sill + (step - sill) * (x - 7.0) / 2.8)
            if z_hi_r > sill + 0.35:
                _lbox(bm, gx, gy, gang, x, n_back_red + 0.045, (sill + z_hi_r) * 0.5, 0.055, 0.08, z_hi_r - sill, 1)

        # East upper glazed ribbon (transparent arch_glass letting real daylight into 2F!) & crimson 3D sign
        slope_e = (xt1 - xb1) / (z_top - z_floor)
        for k in range(17):
            y = -23.0 + k * 2.1
            panel(east(y, 9.25, 0.02), east(y + 0.08, 9.25, 0.02),
                  east(y + 0.08, 11.6, 0.02), east(y, 11.6, 0.02), 1)
            panel(east(y + 0.08, 9.31, 0.04), east(y + 2.08, 9.31, 0.04),
                  east(y + 2.08, 11.54, 0.04), east(y + 0.08, 11.54, 0.04), 4)
        sx, sy, sz = east(-5.2, 13.55, 0.09)
        tx, ty = _l2w(gx, gy, gang, sx, sy)
        title = geom.create_3d_text("Sign_Gymnasium_Main", "体  育  馆", tx, ty, sz, 2.8,
                                    gang + math.pi / 2, mats["crimson_metal"], col, extrude=0.045)
        title.rotation_euler.x += math.atan(slope_e)

        # ---------------------------------------------------------------------
        # 1B. FULL-FOOTPRINT HOLLOWED-OUT 1F PILOTI (`一楼架空层乒乓球区`)
        # ---------------------------------------------------------------------
        # Balanced 8.0m structural grid across -4.8..34.5 (zero 63cm cramped stub bay!)
        col_xs = (3.0, 11.0, 19.0, 27.0)
        col_ys = (-13.0, -3.5, 6.0)
        y_perim_s, y_perim_n, x_perim_e = -23.85, 15.85, 37.35

        # 12 Slender photo-accurate round interior concrete columns (r=0.30m -> Ø0.60m!) + floor plinth rings
        for cx in col_xs:
            for cy in col_ys:
                _lcyl(bm, gx, gy, gang, (cx, cy, z_floor), (cx, cy, base), 0.30, segs=24, mi=mi_plaster, smooth=True)
                _lcyl(bm, gx, gy, gang, (cx, cy, z_floor), (cx, cy, z_floor + 0.09), 0.32, segs=24, mi=5, smooth=True)

        # Slender rectangular white perimeter columns (0.58m x 0.58m) framing the open N/S/E colonnades
        for cx in col_xs:
            for py in (y_perim_s, y_perim_n):
                _lbox(bm, gx, gy, gang, cx, py, (z_floor + base) * 0.5, 0.58, 0.58, base - z_floor, mi_plaster)
                _lbox(bm, gx, gy, gang, cx, py, z_floor + 0.06, 0.64, 0.64, 0.12, 5)
        for cy in col_ys:
            _lbox(bm, gx, gy, gang, x_perim_e, cy, (z_floor + base) * 0.5, 0.58, 0.58, base - z_floor, mi_plaster)
            _lbox(bm, gx, gy, gang, x_perim_e, cy, z_floor + 0.06, 0.64, 0.64, 0.12, 5)

        # Recessed crimson fire-hydrant cabinets flush on west masonry core walls with visible hose reel + brass nozzle behind clear glass
        # PLUS floor-standing twin-cylinder fire extinguisher stations (`灭火器箱`)!
        for h_x, h_y in ((-4.78, -16.8), (-4.78, -0.5), (-1.18, 9.5)):
            _lbox(bm, gx, gy, gang, h_x, h_y, z_floor + 1.18, 0.14, 0.66, 0.86, mi_hydrant)
            _lbox(bm, gx, gy, gang, h_x + 0.045, h_y, z_floor + 1.26, 0.03, 0.50, 0.50, 1)            # recessed dark inner cavity
            # Visible coiled fire-hose reel + brass valve & spray nozzle inside cabinet!
            _lcyl(bm, gx, gy, gang, (h_x + 0.055, h_y - 0.10, z_floor + 1.32), (h_x + 0.088, h_y - 0.10, z_floor + 1.32), 0.14, segs=12, mi=mi_fire_pipe)
            _lcyl(bm, gx, gy, gang, (h_x + 0.065, h_y + 0.14, z_floor + 1.16), (h_x + 0.065, h_y + 0.14, z_floor + 1.44), 0.022, segs=8, mi=mi_brass)
            _lbox(bm, gx, gy, gang, h_x + 0.082, h_y, z_floor + 1.26, 0.008, 0.50, 0.50, mi_bb_glass)  # clear glass door
            _lbox(bm, gx, gy, gang, h_x + 0.075, h_y, z_floor + 0.90, 0.016, 0.50, 0.14, mi_plaster)   # lower white placard band
            _lbox(bm, gx, gy, gang, h_x + 0.085, h_y + 0.24, z_floor + 1.18, 0.025, 0.025, 0.12, 14)   # chrome latch handle
            # Floor-standing twin-cylinder fire extinguisher box (`灭火器箱`) seated cleanly below/beside hydrant
            _lbox(bm, gx, gy, gang, h_x + 0.14, h_y - 0.72, z_floor + 0.31, 0.24, 0.52, 0.62, mi_hydrant)
            _lbox(bm, gx, gy, gang, h_x + 0.25, h_y - 0.72, z_floor + 0.40, 0.02, 0.42, 0.34, 1)
            for ex_dy in (-0.11, 0.11):
                _lcyl(bm, gx, gy, gang, (h_x + 0.17, h_y - 0.72 + ex_dy, z_floor + 0.05), (h_x + 0.17, h_y - 0.72 + ex_dy, z_floor + 0.48), 0.068, segs=12, mi=mi_fire_pipe)
                _lcyl(bm, gx, gy, gang, (h_x + 0.17, h_y - 0.72 + ex_dy, z_floor + 0.48), (h_x + 0.17, h_y - 0.72 + ex_dy, z_floor + 0.56), 0.022, segs=8, mi=mi_brass)

        # Crisp White Coffered Waffle-Slab Ceiling (`密肋井字梁`, ~1.6m coffer pitch, shallower open daylight profile!)
        # Solid ceiling soffit plane (z = 4.76..4.80m, strictly below 2F slab bottom z=4.80m -> zero coplanarity!)
        _lbox(bm, gx, gy, gang, 16.5, -4.0, base + 0.02, 42.6, 40.4, 0.04, mi_plaster)
        x_girders = (-4.6, 3.0, 11.0, 19.0, 27.0, 34.5, x_perim_e)
        y_girders = (y_perim_s, -13.0, -3.5, 6.0, y_perim_n)
        # Primary girders (0.46m wide, 0.48m deep: z = 4.28..4.76)
        for yg in y_girders:
            _lbox(bm, gx, gy, gang, 16.4, yg, base - 0.24, 42.2, 0.46, 0.48, mi_plaster)
        for xg in x_girders:
            y_lo_g = -20.5 if xg > 35.0 else y_perim_s
            y_hi_g = 12.5 if xg > 35.0 else y_perim_n
            _lbox(bm, gx, gy, gang, xg, (y_lo_g + y_hi_g) * 0.5, base - 0.24, 0.46, y_hi_g - y_lo_g, 0.48, mi_plaster)
        # Secondary orthogonal waffle ribs (`井字梁`, 0.20m wide, 0.38m deep: z = 4.38..4.76 -> ~1.6m square coffers!)
        sec_xs = []
        for x0, x1 in zip(x_girders, x_girders[1:]):
            n_sub = max(2, round((x1 - x0) / 1.65))
            for k in range(1, n_sub):
                sec_xs.append(x0 + (x1 - x0) * k / n_sub)
        sec_ys = []
        for y0, y1 in zip(y_girders, y_girders[1:]):
            n_sub = max(2, round((y1 - y0) / 1.65))
            for k in range(1, n_sub):
                sec_ys.append(y0 + (y1 - y0) * k / n_sub)
        for rx in sec_xs:
            y_lo_r = -20.5 if rx > 34.5 else y_perim_s
            y_hi_r = 12.5 if rx > 34.5 else y_perim_n
            _lbox(bm, gx, gy, gang, rx, (y_lo_r + y_hi_r) * 0.5, base - 0.19, 0.20, y_hi_r - y_lo_r, 0.38, mi_plaster)
        for ry in sec_ys:
            _lbox(bm, gx, gy, gang, 16.4, ry, base - 0.19, 42.0, 0.20, 0.38, mi_plaster)

        # Recessed/surface white ceiling coffer downlight cans & crisp LED discs
        for y0, y1 in zip(y_girders, y_girders[1:]):
            for x0, x1 in zip(x_girders[:-2], x_girders[1:-1]):
                for fx in (0.32, 0.68):
                    for fy in (0.32, 0.68):
                        lx_d = x0 + (x1 - x0) * fx
                        ly_d = y0 + (y1 - y0) * fy
                        _lcyl(bm, gx, gy, gang, (lx_d, ly_d, base - 0.14), (lx_d, ly_d, base), 0.085, segs=12, mi=mi_plaster)
                        _lcyl(bm, gx, gy, gang, (lx_d, ly_d, base - 0.15), (lx_d, ly_d, base - 0.135), 0.068, segs=12, mi=mi_piloti_led)

        # Exposed Galvanized Overhead Conduits + Crimson Fire-Sprinkler Mains (`消防喷淋红管`), Bolted Flanges, Brass Sprinkler Heads & Gate Valves!
        z_pipe_ew = 4.00
        z_pipe_ns = 3.88
        for yp in (-12.35, -2.85, 6.65):
            # Stop cleanly at east face of utility room (x=-1.2) on yp=6.65 so pipe NEVER stabs utility room!
            x_start_p = -1.20 if yp > 1.0 else -4.80
            x_end_p = 33.8
            _lcyl(bm, gx, gy, gang, (x_start_p, yp, z_pipe_ew), (x_end_p, yp, z_pipe_ew), 0.052, segs=16, mi=mi_conduit)
            _lcyl(bm, gx, gy, gang, (x_start_p, yp + 0.20, z_pipe_ew + 0.04), (x_end_p, yp + 0.20, z_pipe_ew + 0.04), 0.025, segs=12, mi=mi_conduit)
            # Parallel crimson steel fire-sprinkler header pipe (`Ø60mm`) routed at yp+0.36 (+1.01m clear of round columns -> ZERO column piercing!)
            yp_fire = yp + 0.36
            _lcyl(bm, gx, gy, gang, (x_start_p, yp_fire, z_pipe_ew), (x_end_p, yp_fire, z_pipe_ew), 0.032, segs=12, mi=mi_fire_pipe)
            _lcyl(bm, gx, gy, gang, (x_start_p, yp_fire, z_pipe_ew), (x_start_p + 0.06, yp_fire, z_pipe_ew), 0.062, segs=12, mi=mi_fire_pipe)
            _lcyl(bm, gx, gy, gang, (x_end_p, yp_fire, z_pipe_ew), (x_end_p, yp_fire, base), 0.032, segs=12, mi=mi_fire_pipe)
            for xf in range(int(math.ceil(x_start_p + 2.0)), 34, 4):
                # Pipe coupling flange collar + brass pendent sprinkler drop
                _lcyl(bm, gx, gy, gang, (float(xf) - 0.03, yp_fire, z_pipe_ew), (float(xf) + 0.03, yp_fire, z_pipe_ew), 0.052, segs=10, mi=1)
                _lcyl(bm, gx, gy, gang, (float(xf), yp_fire, z_pipe_ew - 0.11), (float(xf), yp_fire, z_pipe_ew), 0.012, segs=8, mi=mi_brass)
                _lcyl(bm, gx, gy, gang, (float(xf), yp_fire, z_pipe_ew - 0.13), (float(xf), yp_fire, z_pipe_ew - 0.11), 0.028, segs=10, mi=mi_brass)
            # Wall flange at west entry + 90-deg upward turn into ceiling soffit at east end (zero open mid-air stub!)
            _lcyl(bm, gx, gy, gang, (x_start_p, yp, z_pipe_ew), (x_start_p + 0.05, yp, z_pipe_ew), 0.085, segs=14, mi=1)
            _lcyl(bm, gx, gy, gang, (x_end_p, yp, z_pipe_ew), (x_end_p, yp, base), 0.052, segs=16, mi=mi_conduit)
            _lcyl(bm, gx, gy, gang, (x_end_p, yp + 0.20, z_pipe_ew + 0.04), (x_end_p, yp + 0.20, base), 0.025, segs=12, mi=mi_conduit)
            # Threaded rod hangers, horizontal trapeze brackets & overhead electrical junction boxes
            for xh in range(int(math.ceil(x_start_p + 1.5)), 34, 4):
                _lcyl(bm, gx, gy, gang, (float(xh), yp - 0.08, z_pipe_ew - 0.02), (float(xh), yp - 0.08, base), 0.009, segs=8, mi=mi_conduit)
                _lcyl(bm, gx, gy, gang, (float(xh), yp_fire + 0.08, z_pipe_ew - 0.02), (float(xh), yp_fire + 0.08, base), 0.009, segs=8, mi=mi_conduit)
                _lbox(bm, gx, gy, gang, float(xh), yp + 0.18, z_pipe_ew - 0.054, 0.04, 0.62, 0.026, mi_conduit)
                if xh % 8 == 3:
                    _lbox(bm, gx, gy, gang, float(xh), yp + 0.20, z_pipe_ew + 0.04, 0.16, 0.12, 0.12, mi_conduit)
        for xp in (3.70, 19.70):
            _lcyl(bm, gx, gy, gang, (xp, -22.8, z_pipe_ns), (xp, 14.8, z_pipe_ns), 0.044, segs=16, mi=mi_conduit)
            # Turn both ends cleanly 90-deg upward into ceiling soffit
            _lcyl(bm, gx, gy, gang, (xp, -22.8, z_pipe_ns), (xp, -22.8, base), 0.044, segs=16, mi=mi_conduit)
            _lcyl(bm, gx, gy, gang, (xp, 14.8, z_pipe_ns), (xp, 14.8, base), 0.044, segs=16, mi=mi_conduit)
            for yh in (-20, -14, -8, -2, 4, 10, 14):
                _lcyl(bm, gx, gy, gang, (xp, float(yh), z_pipe_ns), (xp, float(yh), base), 0.009, segs=8, mi=mi_conduit)
        # Vertical galvanized downpipes & crimson fire-standpipe risers hugging round columns with wall brackets & red wheel gate valves!
        for d_idx, (dcx, dcy, y_pipe) in enumerate(((3.0, 6.0, 6.65), (11.0, -3.5, -2.85), (19.0, 6.0, 6.65), (27.0, -13.0, -12.35))):
            px_d, py_d = dcx, dcy + 0.38
            _lcyl(bm, gx, gy, gang, (px_d, py_d, z_floor), (px_d, py_d, z_pipe_ew), 0.052, segs=16, mi=mi_conduit)
            _lcyl(bm, gx, gy, gang, (px_d, py_d, z_pipe_ew), (px_d, y_pipe, z_pipe_ew), 0.052, segs=16, mi=mi_conduit)
            for z_cl in (1.4, 2.6, 3.6):
                _lcyl(bm, gx, gy, gang, (px_d, py_d, z_cl), (px_d, py_d, z_cl + 0.05), 0.066, segs=12, mi=1)
                _lbox(bm, gx, gy, gang, px_d, dcy + 0.33, z_cl + 0.025, 0.04, 0.14, 0.035, 1)
            # Paired crimson fire standpipe + brass valve body + red handwheel on columns (11,-3.5) and (27,-13)
            if d_idx in (1, 3):
                fx_r, fy_r = dcx + 0.14, dcy + 0.37
                _lcyl(bm, gx, gy, gang, (fx_r, fy_r, z_floor), (fx_r, fy_r, z_pipe_ew), 0.034, segs=12, mi=mi_fire_pipe)
                _lcyl(bm, gx, gy, gang, (fx_r, fy_r, z_pipe_ew), (fx_r, y_pipe + 0.36, z_pipe_ew), 0.034, segs=12, mi=mi_fire_pipe)
                # Brass gate valve body + red wheel + pressure gauge dial at z_floor + 1.38m
                _lcyl(bm, gx, gy, gang, (fx_r, fy_r, z_floor + 1.30), (fx_r, fy_r, z_floor + 1.46), 0.055, segs=10, mi=mi_brass)
                _lcyl(bm, gx, gy, gang, (fx_r, fy_r + 0.04, z_floor + 1.38), (fx_r, fy_r + 0.14, z_floor + 1.38), 0.012, segs=8, mi=mi_brass)
                _lcyl(bm, gx, gy, gang, (fx_r, fy_r + 0.13, z_floor + 1.38), (fx_r, fy_r + 0.16, z_floor + 1.38), 0.085, segs=14, mi=mi_fire_pipe)
                _lcyl(bm, gx, gy, gang, (fx_r + 0.06, fy_r + 0.05, z_floor + 1.56), (fx_r + 0.06, fy_r + 0.09, z_floor + 1.56), 0.038, segs=12, mi=mi_plaster)
        # Clean floor-to-1.9m light-teal protective pipe/column chase wrapping column (19.0, 6.0) downpipe neatly
        _lbox(bm, gx, gy, gang, 19.0, 6.38, z_floor + 0.94, 0.24, 0.24, 1.88, mi_pad_teal)

        # West Enclosed Service & Stair Core (`lx = -4.8`) + Protruding Utility Room (`lx = -4.8..-1.2, ly = 1.5..11.5`)
        _lbox(bm, gx, gy, gang, -4.95, -19.0, (z_floor + base) * 0.5, 0.30, 11.0, base - z_floor, mi_plaster)
        _lbox(bm, gx, gy, gang, -4.95, -11.5, (3.40 + base) * 0.5, 0.30, 4.0, base - 3.40, mi_plaster)
        # Crisp framed jambs + illuminated green exit sign above SW stairwell entry portal (no raw unframed dark hole!)
        for jy_p in (-13.45, -9.55):
            _lbox(bm, gx, gy, gang, -4.78, jy_p, (z_floor + 3.40) * 0.5, 0.14, 0.14, 3.40 - z_floor, 1)
        _lbox(bm, gx, gy, gang, -4.78, -11.5, 3.40, 0.14, 4.05, 0.14, 1)
        _lbox(bm, gx, gy, gang, -4.75, -11.5, 3.64, 0.06, 0.52, 0.22, mi_exit_green)
        _lbox(bm, gx, gy, gang, -4.95, 3.5, (z_floor + base) * 0.5, 0.30, 26.0, base - z_floor, mi_plaster)
        _lbox(bm, gx, gy, gang, -3.0, 6.5, (z_floor + base) * 0.5, 3.6, 10.0, base - z_floor, mi_plaster)
        # Recessed light-steel-grey double service doors inside crisp 3-bar U-frame (leaves proud of plaster wall, NEVER buried!)
        for sy_j in (5.16, 7.24):
            _lbox(bm, gx, gy, gang, -1.16, sy_j, z_floor + 1.22, 0.12, 0.08, 2.44, 1)    # left & right jambs
        _lbox(bm, gx, gy, gang, -1.16, 6.20, z_floor + 2.40, 0.12, 2.16, 0.08, 1)        # top lintel header
        _lbox(bm, gx, gy, gang, -1.17, 5.71, z_floor + 1.18, 0.07, 0.96, 2.34, mi_door)  # visible left leaf
        _lbox(bm, gx, gy, gang, -1.17, 6.69, z_floor + 1.18, 0.07, 0.96, 2.34, mi_door)  # visible right leaf
        _lbox(bm, gx, gy, gang, -1.132, 6.20, z_floor + 1.18, 0.012, 0.016, 2.34, 1)     # crisp center seam
        for sy_h in (6.08, 6.32):
            _lbox(bm, gx, gy, gang, -1.115, sy_h, z_floor + 1.05, 0.055, 0.030, 0.18, 14)  # stainless handles
        # Second recessed grey steel service door on west wall (`lx = -4.8, ly = -3.5`) with 3-bar U-frame
        for sy_j2 in (-4.08, -2.92):
            _lbox(bm, gx, gy, gang, -4.77, sy_j2, z_floor + 1.18, 0.10, 0.07, 2.36, 1)
        _lbox(bm, gx, gy, gang, -4.77, -3.50, z_floor + 2.33, 0.10, 1.22, 0.07, 1)
        _lbox(bm, gx, gy, gang, -4.78, -3.50, z_floor + 1.15, 0.07, 1.08, 2.28, mi_door)
        _lbox(bm, gx, gy, gang, -4.73, -3.14, z_floor + 1.04, 0.055, 0.030, 0.16, 14)
        # Upright white-framed campus notice/safety stand near rear wall
        _lbox(bm, gx, gy, gang, -4.25, -5.8, z_floor + 0.92, 0.12, 1.05, 1.84, mi_plaster)
        _lbox(bm, gx, gy, gang, -4.18, -5.8, z_floor + 1.56, 0.04, 0.92, 0.28, mi_hydrant)
        _lbox(bm, gx, gy, gang, -4.18, -5.8, z_floor + 0.88, 0.04, 0.88, 0.96, 9)

        # Walkable Enclosed 1F->2F Concrete Staircase in SW Core (exit 100% OPEN on 2F!)
        _lbox(bm, gx, gy, gang, -11.45, -15.25, (z_floor + z_arena) * 0.5, 0.30, 13.5, z_arena - z_floor, mi_plaster)
        _lbox(bm, gx, gy, gang, -8.10, -22.0, (z_floor + z_arena) * 0.5, 6.6, 0.30, z_arena - z_floor, mi_plaster)
        _lbox(bm, gx, gy, gang, -8.10, -8.5, (z_floor + z_arena) * 0.5, 6.6, 0.30, z_arena - z_floor, mi_plaster)
        for st_i in range(13):
            z_s = z_floor + (st_i + 1) * ((2.90 - z_floor) / 13.0)
            y_s = -13.65 - st_i * 0.30
            _lbox(bm, gx, gy, gang, -6.4, y_s, z_s - 0.12, 2.4, 0.34, 0.24, 5)
        _lbox(bm, gx, gy, gang, -8.1, -19.5, 2.78, 6.2, 4.2, 0.24, 5)
        for st_i in range(13):
            z_s = 2.90 + (st_i + 1) * ((z_arena - 2.90) / 13.0)
            y_s = -17.25 + st_i * 0.30
            _lbox(bm, gx, gy, gang, -9.6, y_s, z_s - 0.12, 2.4, 0.34, 0.24, 5)
        # Tubular handrails along both flights
        _lcyl(bm, gx, gy, gang, (-7.55, -13.5, z_floor + 0.95), (-7.55, -17.4, 2.90 + 0.95), 0.025, segs=8, mi=14)
        _lcyl(bm, gx, gy, gang, (-8.45, -17.4, 2.90 + 0.95), (-8.45, -13.5, z_arena + 0.95), 0.025, segs=8, mi=14)
        # 2F stairwell guardrails — leaving Flight 2 exit (x in [-11.2..-8.2] at y=-13.4) 100% OPEN!
        _lbox(bm, gx, gy, gang, -6.6, -13.4, z_arena + 0.55, 3.2, 0.08, 1.10, 1)
        _lbox(bm, gx, gy, gang, -5.0, -17.4, z_arena + 0.55, 0.08, 8.2, 1.10, 1)
        _lbox(bm, gx, gy, gang, -8.2, -15.4, z_arena + 0.55, 0.08, 4.0, 1.10, 1)

        # 2F Structural Concrete Slab (z = 4.80..5.25m, cleanly clear above 4.76m ceiling soffit!)
        z_slab_bot = base + 0.04
        _lbox(bm, gx, gy, gang, (-5.0 + xe_b) * 0.5, (ys_b + yn_b) * 0.5,
              (z_slab_bot + z_arena) * 0.5, xe_b + 5.0, yn_b - ys_b, z_arena - z_slab_bot, 5)
        _lbox(bm, gx, gy, gang, (xw_b - 5.0) * 0.5, (-13.4 + yn_b) * 0.5,
              (z_slab_bot + z_arena) * 0.5, -5.0 - xw_b, yn_b + 13.4, z_arena - z_slab_bot, 5)
        _lbox(bm, gx, gy, gang, (xw_b - 5.0) * 0.5, (ys_b - 21.8) * 0.5,
              (z_slab_bot + z_arena) * 0.5, -5.0 - xw_b, -21.8 - ys_b, z_arena - z_slab_bot, 5)

        # Spawn 30 Linked Instances of Photo-Exact Welded Arched-Leg Ping-Pong Tables (`Gym_PingPong_01..30`)
        m_pp_blue = _make_mat("pingpong_table_blue", (0.068, 0.220, 0.54), rough=0.34, coat=0.12, coat_rough=0.28)
        m_pp_edge = _make_mat("pingpong_edge_dark", (0.038, 0.075, 0.14), rough=0.42, metal=0.10)
        # True dielectric vermilion powder-coat (Metallic = 0.0 so shadow color stays vivid!)
        m_pp_orange = _make_mat("pingpong_leg_orange", (0.68, 0.135, 0.042), rough=0.30, metal=0.0, coat=0.22, coat_rough=0.20)
        m_pp_net = _make_mat("pingpong_net_mesh", (0.032, 0.035, 0.042), rough=0.48, metal=0.18)
        pp_mesh = _build_pingpong_prototype(m_pp_blue, m_pp_edge, m_pp_orange, mats["road_white"], m_pp_net)

        # 30 Linked Instances with generous >=2.0m clearance from all columns, service doors & exterior drip-lines
        tt_xs = (3.4, 9.6, 15.8, 22.0, 28.0)
        tt_ys = (-17.8, -9.8, -6.2, -0.6, 3.0, 10.2)
        idx_pp = 0
        for ty_l in tt_ys:
            for tx_l in tt_xs:
                idx_pp += 1
                wx_p, wy_p = _l2w(gx, gy, gang, tx_l, ty_l)
                pp_obj = bpy.data.objects.new(f"Gym_PingPong_{idx_pp:02d}", pp_mesh)
                pp_obj.location = Vector((wx_p, wy_p, z_floor))
                pp_obj.rotation_euler = (0.0, 0.0, gang)
                col.objects.link(pp_obj)
    else:
        # Legacy non-daytime (winter) shell preserved intact
        _quad_w(bm, gx, gy, gang, (xb1, yb0, z_floor), (xb1, yb1, z_floor), (xt1, yt1, z_top), (xt1, yt0, z_top), 0)
        _quad_w(bm, gx, gy, gang, (xb1 - 1.2, yb1, z_floor), (xb1 - 1.2, yb0, z_floor), (xt1 - 1.8, yt0, z_top), (xt1 - 1.8, yt1, z_top), 1)
        _quad_w(bm, gx, gy, gang, (xb1, yb1, z_floor), (xb0, yb1, z_floor), (xt0, yt1, z_top), (xt1, yt1, z_top), 0)
        _quad_w(bm, gx, gy, gang, (xb0, yb1 - 1.0, z_floor), (xb1, yb1 - 1.0, z_floor), (xt1, yt1 - 1.4, z_top), (xt0, yt1 - 1.4, z_top), 1)
        _quad_w(bm, gx, gy, gang, (xb0, yb1, z_floor), (xb0, yb0, z_floor), (xt0, yt0, z_top), (xt0, yt1, z_top), 0)
        z_slot_bot, z_slot_top = 4.40, 8.20
        _quad_w(bm, gx, gy, gang, (xb0, yb0, z_floor), (-1.5, yb0, z_floor), (-2.2, yt0, z_top), (xt0, yt0, z_top), 0)
        _quad_w(bm, gx, gy, gang, (28.0, yb0, z_floor), (xb1, yb0, z_floor), (xt1, yt0, z_top), (29.5, yt0, z_top), 0)
        y_slot_t = yb0 + (yt0 - yb0) * ((z_slot_top - z_floor) / (z_top - z_floor))
        _quad_w(bm, gx, gy, gang, (-2.0, y_slot_t, z_slot_top), (29.2, y_slot_t, z_slot_top), (29.8, yt0, z_top), (-2.4, yt0, z_top), 0)
        for zr in (9.8, 12.2, 14.5):
            fr = (zr - z_floor) / (z_top - z_floor)
            yr = yb0 + (yt0 - yb0) * fr - 0.08
            _lbox(bm, gx, gy, gang, 13.8, yr, zr, 54.0, 0.14, 0.16, 1)
        _lbox(bm, gx, gy, gang, 13.2, yb0 + 1.4, z_slot_top - 0.15, 31.8, 4.4, 0.30, 2)
        _lbox(bm, gx, gy, gang, 13.2, yb0 + 3.2, (z_slot_bot + z_slot_top) * 0.5, 31.4, 0.35, z_slot_top - z_slot_bot, 2)
        for fx in range(-1, 28, 2):
            _lbox(bm, gx, gy, gang, float(fx), yb0 + 2.8, (z_slot_bot + z_slot_top) * 0.5, 0.10, 0.42, z_slot_top - z_slot_bot - 0.2, 1)
        for side_x0, side_x1 in ((-1.5, 10.6), (15.4, 28.0)):
            sw = side_x1 - side_x0
            scx = (side_x0 + side_x1) * 0.5
            _lbox(bm, gx, gy, gang, scx, yb0 + 2.4, 2.48, sw, 0.08, 3.84, 4)
            for k in range(int(sw / 2.2) + 1):
                mx = side_x0 + k * (sw / max(1, int(sw / 2.2)))
                _lbox(bm, gx, gy, gang, mx, yb0 + 2.36, 2.48, 0.10, 0.18, 3.88, 1)
        _lbox(bm, gx, gy, gang, 13.0, yb0 + 2.36, 3.25, 4.9, 0.18, 0.12, 1)
        _lbox(bm, gx, gy, gang, 13.0, yb0 + 2.40, 3.82, 4.8, 0.08, 1.10, 4)
        z_sign = 11.6
        fr_sign = (z_sign - z_floor) / (z_top - z_floor)
        y_sign = yb0 + (yt0 - yb0) * fr_sign - 0.52
        tx_g, ty_g = _l2w(gx, gy, gang, 13.4, y_sign)
        t_gym = geom.create_3d_text("Sign_Gymnasium_Main", "体  育  馆", tx_g, ty_g, z_sign, 1.65, gang, mats["gold_metal"], col, extrude=0.06)
        t_gym.data.space_character = 1.25
        flare_angle = math.atan2(yb0 - yt0, z_top - z_floor)
        t_gym.rotation_euler = (math.pi * 0.5 + flare_angle, 0.0, gang)

    # Chamfered dark-grey roof parapet ring framing RECESSED SKY-BLUE ROOF DECK
    ri_x0, ri_x1, ri_y0, ri_y1 = xt0 + margin, xt1 - margin, yt0 + margin, yt1 - margin
    _quad_w(bm, gx, gy, gang, (xt0, yt0, z_top), (xt1, yt0, z_top), (ri_x1, ri_y0, z_top), (ri_x0, ri_y0, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt1, yt0, z_top), (xt1, yt1, z_top), (ri_x1, ri_y1, z_top), (ri_x1, ri_y0, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt1, yt1, z_top), (xt0, yt1, z_top), (ri_x0, ri_y1, z_top), (ri_x1, ri_y1, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt0, yt1, z_top), (xt0, yt0, z_top), (ri_x0, ri_y0, z_top), (ri_x0, ri_y1, z_top), 1)
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y0, z_top), (ri_x1, ri_y0, z_top), (ri_x1, ri_y0, z_roof_deck), (ri_x0, ri_y0, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x1, ri_y0, z_top), (ri_x1, ri_y1, z_top), (ri_x1, ri_y1, z_roof_deck), (ri_x1, ri_y0, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x1, ri_y1, z_top), (ri_x0, ri_y1, z_top), (ri_x0, ri_y1, z_roof_deck), (ri_x1, ri_y1, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y1, z_top), (ri_x0, ri_y0, z_top), (ri_x0, ri_y0, z_roof_deck), (ri_x0, ri_y1, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y0, z_roof_deck), (ri_x1, ri_y0, z_roof_deck), (ri_x1, ri_y1, z_roof_deck), (ri_x0, ri_y1, z_roof_deck), 3)
    z_ceil_in = z_roof_deck - 0.35
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y1, z_ceil_in), (ri_x1, ri_y1, z_ceil_in), (ri_x1, ri_y0, z_ceil_in), (ri_x0, ri_y0, z_ceil_in), 1)
    if daytime:
        for i in range(1, 9):
            x = ri_x0 + i * (ri_x1 - ri_x0) / 9
            _lbox(bm, gx, gy, gang, x, (ri_y0 + ri_y1) / 2, z_roof_deck + 0.03,
                  0.14, ri_y1 - ri_y0, 0.06, 16)
        _lbox(bm, gx, gy, gang, (ri_x0 + ri_x1) / 2, (ri_y0 + ri_y1) / 2,
              z_roof_deck + 0.05, ri_x1 - ri_x0, 0.32, 0.10, 16)
    else:
        for rx in range(int(ri_x0) + 4, int(ri_x1), 5):
            _lbox(bm, gx, gy, gang, float(rx), (ri_y0 + ri_y1) * 0.5, z_roof_deck + 0.14, 0.24, ri_y1 - ri_y0 - 0.2, 0.26, 1)

    # =========================================================================
    # 2. STEPPED LOWER WEST NATATORIUM (`游泳馆`: lx ∈ [-43.5, x_west(z)], ly ∈ [-24.5, +33.2])
    # =========================================================================
    if daytime:
        nx0, ny0, ny1 = -43.5, -24.5, 33.2
        nz_top = 15.80 * 0.52
        nz_deck = nz_top - 0.75
        nx1_t = x_west(nz_top)
        z_fascia = 6.35
        x_diag0, x_diag1 = -32.0, -24.5

        _lbox(bm, gx, gy, gang, (nx0 + xb0) * 0.5, (ny0 + ny1) * 0.5, 0.28,
              xb0 - nx0 + 0.8, ny1 - ny0 + 0.8, 0.56, 5)

        for y_face, sgn in ((ny0, -1.0), (ny1, 1.0)):
            y_in = y_face - sgn * 0.65

            def _fquad(a, b, c, d, mat=0):
                _quad_w(bm, gx, gy, gang, *((a, b, c, d) if sgn < 0 else (b, a, d, c)), mat)

            x_e_bot = x_west(z_fascia) if sgn < 0 else nx1_t
            x_e_b0 = x_west(z_floor) if sgn < 0 else nx1_t
            _fquad((nx0, y_face, z_fascia), (x_e_bot, y_face, z_fascia),
                   (nx1_t, y_face, nz_top), (nx0, y_face, nz_top), 0)
            _fquad((x_diag1, y_face, z_floor), (x_e_b0, y_face, z_floor),
                   (x_e_bot, y_face, z_fascia), (x_diag0, y_face, z_fascia), 0)
            for jx in range(-42, -14, 3):
                zlo_j = z_fascia if jx <= x_diag0 else (
                    z_floor if jx >= x_diag1 else z_fascia - (z_fascia - z_floor) * (jx - x_diag0) / (x_diag1 - x_diag0)
                )
                yf_j = y_face + sgn * 0.014
                _fquad((jx, yf_j, zlo_j), (jx + 0.025, yf_j, zlo_j),
                       (jx + 0.025, yf_j, nz_top), (jx, yf_j, nz_top), 1)
            if sgn < 0:
                _quad_w(bm, gx, gy, gang, (x_diag0, y_in, z_fascia), (x_diag1, y_in, z_floor),
                        (x_diag1, y_face, z_floor), (x_diag0, y_face, z_fascia), 1)
                _quad_w(bm, gx, gy, gang, (nx0, y_face, z_fascia), (nx0, y_in, z_fascia),
                        (x_diag0, y_in, z_fascia), (x_diag0, y_face, z_fascia), 1)
            else:
                _quad_w(bm, gx, gy, gang, (x_diag0, y_face, z_fascia), (x_diag1, y_face, z_floor),
                        (x_diag1, y_in, z_floor), (x_diag0, y_in, z_fascia), 1)
                _quad_w(bm, gx, gy, gang, (nx0, y_face, z_fascia), (x_diag0, y_face, z_fascia),
                        (x_diag0, y_in, z_fascia), (nx0, y_in, z_fascia), 1)
            _fquad((nx0 + 0.45, y_in, z_floor), (x_diag1, y_in, z_floor),
                   (x_diag0, y_in, z_fascia), (nx0 + 0.45, y_in, z_fascia), 17)
            _fquad((nx0 + 0.45, y_in + sgn * 0.05, z_floor), (-33.0, y_in + sgn * 0.05, z_floor),
                   (-38.5, y_in + sgn * 0.05, 2.85), (nx0 + 0.45, y_in + sgn * 0.05, 2.85), 2)
            for mx in range(-42, -24, 2):
                z_hi = z_fascia if mx <= x_diag0 else z_fascia - (z_fascia - z_floor) * (mx - x_diag0) / (x_diag1 - x_diag0)
                if z_hi > z_floor + 0.4:
                    _lbox(bm, gx, gy, gang, float(mx), y_in + sgn * 0.04, (z_floor + z_hi) * 0.5,
                          0.08, 0.14, z_hi - z_floor, 1)
            _lbox(bm, gx, gy, gang, (nx0 + 0.45 + x_diag0) * 0.5, y_in + sgn * 0.04, 4.45,
                  x_diag0 - (nx0 + 0.45), 0.12, 0.08, 1)

        _quad_w(bm, gx, gy, gang, (nx0, ny1, z_fascia), (nx0, ny0, z_fascia),
                (nx0, ny0, nz_top), (nx0, ny1, nz_top), 0)
        _quad_w(bm, gx, gy, gang, (nx0, ny0, z_fascia), (nx0, ny1, z_fascia),
                (nx0 + 0.55, ny1, z_fascia), (nx0 + 0.55, ny0, z_fascia), 1)
        _quad_w(bm, gx, gy, gang, (nx0 + 0.55, ny1, z_floor), (nx0 + 0.55, ny0, z_floor),
                (nx0 + 0.55, ny0, 2.55), (nx0 + 0.55, ny1, 2.55), 2)
        _quad_w(bm, gx, gy, gang, (nx0 + 0.55, ny1, 2.55), (nx0 + 0.55, ny0, 2.55),
                (nx0 + 0.55, ny0, z_fascia), (nx0 + 0.55, ny1, z_fascia), 17)
        for my in range(int(ny0) + 2, int(ny1), 3):
            _lbox(bm, gx, gy, gang, nx0 + 0.48, float(my), (z_floor + z_fascia) * 0.5,
                  0.14, 0.08, z_fascia - z_floor, 1)
        _lbox(bm, gx, gy, gang, nx0 + 0.48, (ny0 + ny1) * 0.5, 4.45, 0.12, ny1 - ny0 - 0.6, 0.08, 1)
        _quad_w(bm, gx, gy, gang, (nx1_t, yb1, z_floor), (nx1_t, ny1, z_floor),
                (nx1_t, ny1, nz_top), (nx1_t, yb1, nz_top), 0)
        # Close triangular NW Gym–Natatorium junction wedge at y=yb1 (eliminates 2.84m envelope hole!)
        _quad_w(bm, gx, gy, gang, (xb0, yb1, z_floor), (nx1_t, yb1, z_floor),
                (nx1_t, yb1, nz_top), (nx1_t, yb1, nz_top), 0)

        dx0, dx1, dy0, dy1 = nx0 + 1.45, nx1_t - 0.95, ny0 + 1.45, ny1 - 1.45
        for p0, p1, p2, p3 in (
            ((nx0, ny0, nz_top), (nx1_t, ny0, nz_top), (dx1, dy0, nz_top), (dx0, dy0, nz_top)),
            ((nx1_t, ny0, nz_top), (nx1_t, ny1, nz_top), (dx1, dy1, nz_top), (dx1, dy0, nz_top)),
            ((nx1_t, ny1, nz_top), (nx0, ny1, nz_top), (dx0, dy1, nz_top), (dx1, dy1, nz_top)),
            ((nx0, ny1, nz_top), (nx0, ny0, nz_top), (dx0, dy0, nz_top), (dx0, dy1, nz_top)),
        ):
            _quad_w(bm, gx, gy, gang, p0, p1, p2, p3, 0)
        for p0, p1 in (((dx0, dy0), (dx1, dy0)), ((dx1, dy0), (dx1, dy1)),
                       ((dx1, dy1), (dx0, dy1)), ((dx0, dy1), (dx0, dy0))):
            _quad_w(bm, gx, gy, gang, (*p0, nz_top), (*p1, nz_top), (*p1, nz_deck), (*p0, nz_deck), 1)
        _quad_w(bm, gx, gy, gang, (dx0, dy0, nz_deck), (dx1, dy0, nz_deck),
                (dx1, dy1, nz_deck), (dx0, dy1, nz_deck), 3)
        _lbox(bm, gx, gy, gang, (dx0 + dx1) * 0.5, (dy0 + dy1) * 0.5, nz_deck + 0.035,
              0.26, dy1 - dy0, 0.07, 1)
        for i in range(1, 6):
            rx = dx0 + i * (dx1 - dx0) / 6
            _lbox(bm, gx, gy, gang, rx, (dy0 + dy1) * 0.5, nz_deck + 0.025,
                  0.10, dy1 - dy0, 0.05, 16)
        _lbox(bm, gx, gy, gang, (nx0 + nx1_t) * 0.5, (ny0 + ny1) * 0.5, 0.65, 20.0, 38.0, 0.18, 15)
    else:
        nx0, nx1, ny0, ny1 = -43.5, -12.0, -23.5, 32.5
        nz_top = 10.60
        nz_deck = nz_top - 0.75
        _lbox(bm, gx, gy, gang, (nx0 + nx1) * 0.5, (ny0 + ny1) * 0.5, 0.28, nx1 - nx0 + 1.0, ny1 - ny0 + 1.0, 0.56, 5)
        for wx, wy, wl, wang, is_ns in (
            ((nx0 + nx1) * 0.5, ny0, nx1 - nx0, 0.0, True),
            ((nx0 + nx1) * 0.5, ny1, nx1 - nx0, 0.0, True),
            (nx0, (ny0 + ny1) * 0.5, ny1 - ny0, math.pi * 0.5, False),
        ):
            _lbox(bm, gx, gy, gang, wx, wy, 1.55, wl, 0.45, 2.00, 5, rz_off=wang)
            _lbox(bm, gx, gy, gang, wx, wy, 4.65, wl - 0.6, 0.14, 4.20, 4, rz_off=wang)
            bottom = 6.80
            _lbox(bm, gx, gy, gang, wx, wy, (nz_top + bottom) / 2, wl + 0.4, 0.55, nz_top - bottom, 0, rz_off=wang)
            nm = max(4, int(wl / 3.6))
            for k in range(nm + 1):
                off = -wl * 0.5 + k * (wl / nm)
                mx = wx + (off if is_ns else 0.0)
                my = wy + (0.0 if is_ns else off)
                _lbox(bm, gx, gy, gang, mx, my, 4.65, 0.14, 0.28, 4.30, 1, rz_off=wang)
        _lbox(bm, gx, gy, gang, (nx0 + nx1) * 0.5, (ny0 + ny1) * 0.5, nz_deck, nx1 - nx0 - 1.6, ny1 - ny0 - 1.6, 0.22, 3)
        _lbox(bm, gx, gy, gang, (nx0 + nx1) * 0.5, (ny0 + ny1) * 0.5, 0.65, 21.0, 38.0, 0.18, 15)

    # =========================================================================
    # 3. WALKABLE INDOOR BASKETBALL ARENA (Elevated 2F at z=5.25m in daytime!)
    # =========================================================================
    ccx, ccy = 13.5, -3.5
    # Flush non-overlapping sports floor stack (zero raised step shadow border!):
    # 2F concrete top=5.250 | blue apron=5.251..5.259 (8mm) | maple=5.260..5.266 (6mm) | lines=5.267..5.270
    _lbox(bm, gx, gy, gang, ccx, ccy, z_arena + 0.005, 36.0, 22.0, 0.008, 8)
    _lbox(bm, gx, gy, gang, ccx, ccy, z_arena + 0.013, 28.0, 15.0, 0.006, 7)
    z_ln = z_arena + 0.018
    _lbox(bm, gx, gy, gang, ccx, ccy - 7.45, z_ln, 28.0, 0.06, 0.004, 9)
    _lbox(bm, gx, gy, gang, ccx, ccy + 7.45, z_ln, 28.0, 0.06, 0.004, 9)
    _lbox(bm, gx, gy, gang, ccx - 13.95, ccy, z_ln, 0.06, 15.0, 0.004, 9)
    _lbox(bm, gx, gy, gang, ccx + 13.95, ccy, z_ln, 0.06, 15.0, 0.004, 9)
    _lbox(bm, gx, gy, gang, ccx, ccy, z_ln, 0.06, 15.0, 0.004, 9)
    # Center jump circle (r=1.80m, 24 segments)
    for ci in range(24):
        a0, a1 = ci * math.tau / 24, (ci + 1) * math.tau / 24
        p0 = (ccx + 1.80 * math.cos(a0), ccy + 1.80 * math.sin(a0))
        p1 = (ccx + 1.80 * math.cos(a1), ccy + 1.80 * math.sin(a1))
        _lbox(bm, gx, gy, gang, (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, z_ln,
              math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + 0.02, 0.055, 0.004, 9,
              rz_off=math.atan2(p1[1] - p0[1], p1[0] - p0[0]))

    for end_s in (-1.0, 1.0):
        kx = ccx + end_s * 11.1
        _lbox(bm, gx, gy, gang, kx, ccy - 2.45, z_ln, 5.8, 0.055, 0.004, 9)
        _lbox(bm, gx, gy, gang, kx, ccy + 2.45, z_ln, 5.8, 0.055, 0.004, 9)
        _lbox(bm, gx, gy, gang, ccx + end_s * 8.2, ccy, z_ln, 0.055, 4.9, 0.004, 9)
        # Free-throw semi-circle (r=1.80m centered at free-throw line ccx + end_s * 8.2)
        ft_x = ccx + end_s * 8.2
        for fi in range(12):
            a0 = math.radians(-90 + fi * 15)
            a1 = math.radians(-90 + (fi + 1) * 15)
            p0 = (ft_x - end_s * 1.80 * math.cos(a0), ccy + 1.80 * math.sin(a0))
            p1 = (ft_x - end_s * 1.80 * math.cos(a1), ccy + 1.80 * math.sin(a1))
            _lbox(bm, gx, gy, gang, (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, z_ln,
                  math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + 0.015, 0.05, 0.004, 9,
                  rz_off=math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
        # 3-point arc (r=6.75m centered at basket x = ccx + end_s * 12.42) + baseline corner-3 straight tie-ins + restricted arc (r=1.25m)
        bx_arc = ccx + end_s * 12.42
        for ai in range(18):
            th0 = math.radians(-78 + ai * (156 / 18))
            th1 = math.radians(-78 + (ai + 1) * (156 / 18))
            p0 = (bx_arc - end_s * 6.75 * math.cos(th0), ccy + 6.75 * math.sin(th0))
            p1 = (bx_arc - end_s * 6.75 * math.cos(th1), ccy + 6.75 * math.sin(th1))
            _lbox(bm, gx, gy, gang, (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, z_ln,
                  math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + 0.02, 0.055, 0.004, 9,
                  rz_off=math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
        for s_c3 in (-1.0, 1.0):
            y_c3 = ccy + s_c3 * 6.75 * math.sin(math.radians(78))
            x_c3_end = bx_arc - end_s * 6.75 * math.cos(math.radians(78))
            x_base = ccx + end_s * 13.95
            _lbox(bm, gx, gy, gang, 0.5 * (x_c3_end + x_base), y_c3, z_ln, abs(x_base - x_c3_end) + 0.04, 0.055, 0.004, 9)
        for ri_a in range(10):
            a0 = math.radians(-90 + ri_a * 18)
            a1 = math.radians(-90 + (ri_a + 1) * 18)
            p0 = (bx_arc - end_s * 1.25 * math.cos(a0), ccy + 1.25 * math.sin(a0))
            p1 = (bx_arc - end_s * 1.25 * math.cos(a1), ccy + 1.25 * math.sin(a1))
            _lbox(bm, gx, gy, gang, (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, z_ln,
                  math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + 0.015, 0.05, 0.004, 9,
                  rz_off=math.atan2(p1[1] - p0[1], p1[0] - p0[0]))

        # Fully connected Pro Basketball Hoop (dark steel base plinth + padded vinyl body + neck + boom + glass board + rim + net!)
        hx = ccx + end_s * 14.8
        _lbox(bm, gx, gy, gang, hx, ccy, z_arena + 0.06, 0.94, 0.94, 0.12, 1)                # steel wheel plinth
        _lbox(bm, gx, gy, gang, hx, ccy, z_arena + 1.02, 0.88, 0.88, 1.80, 11)               # padded vinyl body
        _lbox(bm, gx, gy, gang, hx, ccy, z_arena + 1.95, 0.80, 0.80, 0.08, 11)               # tapered top pad cap
        _lbox(bm, gx, gy, gang, hx, ccy, z_arena + 2.65, 0.24, 0.24, 1.45, 1)                # continuous neck up to z+3.37!
        _lbox(bm, gx, gy, gang, hx - end_s * 0.95, ccy, z_arena + 3.26, 2.05, 0.20, 0.20, 1) # boom arm
        _lcyl(bm, gx, gy, gang, (hx, ccy, z_arena + 2.15), (hx - end_s * 1.35, ccy, z_arena + 3.22), 0.045, segs=8, mi=1)  # gusset brace
        bb_x = hx - end_s * 1.95
        _lbox(bm, gx, gy, gang, bb_x, ccy, z_arena + 3.45, 0.04, 1.80, 1.05, mi_bb_glass)    # clear tempered glass backboard!
        # White perimeter frame & shooter's square on backboard
        for fz in (z_arena + 2.93, z_arena + 3.97):
            _lbox(bm, gx, gy, gang, bb_x - end_s * 0.03, ccy, fz, 0.025, 1.82, 0.04, 9)
        for fy in (ccy - 0.90, ccy + 0.90):
            _lbox(bm, gx, gy, gang, bb_x - end_s * 0.03, fy, z_arena + 3.45, 0.025, 0.04, 1.06, 9)
        for fz in (z_arena + 3.07, z_arena + 3.52):
            _lbox(bm, gx, gy, gang, bb_x - end_s * 0.03, ccy, fz, 0.02, 0.59, 0.035, 9)
        for fy in (ccy - 0.295, ccy + 0.295):
            _lbox(bm, gx, gy, gang, bb_x - end_s * 0.03, fy, z_arena + 3.295, 0.02, 0.035, 0.45, 9)
        # Real circular 16-segment orange rim (r=0.225m) + tapered white net cords
        rx_c = bb_x - end_s * 0.36
        rz_c = z_arena + 3.05
        _lbox(bm, gx, gy, gang, bb_x - end_s * 0.08, ccy, rz_c, 0.14, 0.14, 0.05, 2)
        for ri in range(16):
            a0, a1 = ri * math.tau / 16, (ri + 1) * math.tau / 16
            p0 = (rx_c + 0.225 * math.cos(a0), ccy + 0.225 * math.sin(a0), rz_c)
            p1 = (rx_c + 0.225 * math.cos(a1), ccy + 0.225 * math.sin(a1), rz_c)
            _lcyl(bm, gx, gy, gang, p0, p1, 0.012, segs=6, mi=2)
            if ri % 2 == 0:
                p_bot = (rx_c + 0.14 * math.cos(a0), ccy + 0.14 * math.sin(a0), rz_c - 0.42)
                _lcyl(bm, gx, gy, gang, p0, p_bot, 0.006, segs=5, mi=9)

    # Stepped Red-and-Blue Spectator Bleachers with INDIVIDUAL contoured stadium bucket seats + 3 stair aisles!
    y_bleach_back = (y_in_n(z_arena) - 0.15) if daytime else (ccy + 14.5)
    n_tiers = 6
    tier_d = 0.72
    y_bleach_front = y_bleach_back - n_tiers * tier_d
    aisle_xs = (3.5, 13.5, 23.5)
    sec_spans = ((-3.5, 2.8), (4.2, 12.8), (14.2, 22.8), (24.2, 30.5))
    for tier in range(n_tiers):
        by = y_bleach_front + (tier + 0.5) * tier_d
        bz = z_arena + (tier + 1) * 0.46
        b_mi = 10 if tier % 2 == 0 else 11
        for sx0, sx1 in sec_spans:
            # Stepped concrete riser deck + subtle front nosing strip
            _lbox(bm, gx, gy, gang, (sx0 + sx1) * 0.5, by, bz - 0.23, sx1 - sx0, tier_d, 0.46, 5)
            # Individual injection-molded bucket seats every 0.54m (visible seat gaps, steel bracket, pan & backrest!)
            n_seats = max(2, int((sx1 - sx0 - 0.24) / 0.54))
            pitch = (sx1 - sx0 - 0.24) / n_seats
            for si in range(n_seats):
                seat_x = sx0 + 0.12 + (si + 0.5) * pitch
                _lbox(bm, gx, gy, gang, seat_x, by - 0.02, bz + 0.045, 0.14, 0.20, 0.09, 1)         # steel riser mount
                _lbox(bm, gx, gy, gang, seat_x, by - 0.10, bz + 0.115, 0.43, 0.36, 0.055, b_mi)     # seat pan
                _lbox(bm, gx, gy, gang, seat_x, by + 0.08, bz + 0.275, 0.43, 0.055, 0.30, b_mi)     # molded backrest
        for ax in aisle_xs:
            # Split each riser into 2 walkable concrete steps in each aisle
            _lbox(bm, gx, gy, gang, ax, by - tier_d * 0.25, bz - 0.34, 1.4, tier_d * 0.5, 0.23, 5)
            _lbox(bm, gx, gy, gang, ax, by + tier_d * 0.25, bz - 0.23, 1.4, tier_d * 0.5, 0.46, 5)
    # Full-code anchored side, rear & stair-aisle stainless safety guardrails with vertical posts + mid-bars!
    z_top_b = z_arena + n_tiers * 0.46
    for end_bx in (-3.5, 30.5):
        for r_dz in (0.55, 1.05):
            _lcyl(bm, gx, gy, gang, (end_bx, y_bleach_front, z_arena + r_dz),
                  (end_bx, y_bleach_back, z_top_b + r_dz), 0.026, segs=8, mi=14)
        for t_p in range(n_tiers + 1):
            py_g = y_bleach_front + t_p * tier_d
            pz_g = z_arena + t_p * 0.46
            _lcyl(bm, gx, gy, gang, (end_bx, py_g, pz_g), (end_bx, py_g, pz_g + 1.08), 0.024, segs=8, mi=14)
    for r_dz in (0.55, 1.05):
        _lcyl(bm, gx, gy, gang, (-3.5, y_bleach_back - 0.10, z_top_b + r_dz),
              (30.5, y_bleach_back - 0.10, z_top_b + r_dz), 0.026, segs=8, mi=14)
    for rx_p in range(-3, 31, 3):
        _lcyl(bm, gx, gy, gang, (float(rx_p), y_bleach_back - 0.10, z_top_b),
              (float(rx_p), y_bleach_back - 0.10, z_top_b + 1.08), 0.022, segs=8, mi=14)
    # Center stair-aisle tubular handrails on all 3 bleacher stairways
    for ax in aisle_xs:
        _lcyl(bm, gx, gy, gang, (ax, y_bleach_front + 0.20, z_arena + 0.92),
              (ax, y_bleach_back - 0.15, z_top_b + 0.92), 0.024, segs=8, mi=14)
        for t_p in (0, 2, 4, 6):
            py_a = y_bleach_front + 0.20 + (t_p / 6.0) * (y_bleach_back - y_bleach_front - 0.35)
            pz_a = z_arena + (t_p / 6.0) * (z_top_b - z_arena)
            _lcyl(bm, gx, gy, gang, (ax, py_a, pz_a), (ax, py_a, pz_a + 0.92), 0.020, segs=8, mi=14)
    if daytime:
        # Recessed framed double egress doors + stainless panic bars + glowing green exit signs on 2F East & North concourse corners
        for sy_e in (-15.58, -13.42):
            _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.10, sy_e, z_arena + 1.25, 0.12, 0.08, 2.50, 1)
        _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.10, -14.5, z_arena + 2.46, 0.12, 2.24, 0.08, 1)
        _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.14, -14.5, z_arena + 1.22, 0.06, 2.04, 2.38, mi_door)
        _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.175, -14.5, z_arena + 1.22, 0.015, 0.02, 2.38, 1)
        _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.20, -14.5, z_arena + 1.02, 0.05, 1.60, 0.05, 14)
        _lbox(bm, gx, gy, gang, x_in_e(z_arena) - 0.16, -14.5, z_arena + 2.75, 0.06, 0.56, 0.22, mi_exit_green)
        for sx_n in (33.42, 35.58):
            _lbox(bm, gx, gy, gang, sx_n, y_in_n(z_arena) - 0.10, z_arena + 1.25, 0.08, 0.12, 2.50, 1)
        _lbox(bm, gx, gy, gang, 34.5, y_in_n(z_arena) - 0.10, z_arena + 2.46, 2.24, 0.12, 0.08, 1)
        _lbox(bm, gx, gy, gang, 34.5, y_in_n(z_arena) - 0.14, z_arena + 1.22, 2.04, 0.06, 2.38, mi_door)
        _lbox(bm, gx, gy, gang, 34.5, y_in_n(z_arena) - 0.175, z_arena + 1.22, 0.02, 0.015, 2.38, 1)
        _lbox(bm, gx, gy, gang, 34.5, y_in_n(z_arena) - 0.20, z_arena + 1.02, 1.60, 0.05, 0.05, 14)
        _lbox(bm, gx, gy, gang, 34.5, y_in_n(z_arena) - 0.16, z_arena + 2.75, 0.56, 0.06, 0.22, mi_exit_green)

    # Full-Span Wall-to-Wall Warren Roof Trusses flush with ceiling underside + LED Fixtures
    z_truss_top = z_ceil_in - 0.16
    z_truss_bot = z_truss_top - 1.25
    y_tr_s = y_in_s(z_truss_top) if daytime else (ccy - 18.0)
    y_tr_n = y_in_n(z_truss_top) if daytime else (ccy + 18.0)
    tr_len = y_tr_n - y_tr_s
    tr_cy = (y_tr_s + y_tr_n) * 0.5
    n_web = 10
    for trx in range(-6, 35, 6):
        _lbox(bm, gx, gy, gang, float(trx), tr_cy, z_truss_top, 0.28, tr_len, 0.32, 1)
        _lbox(bm, gx, gy, gang, float(trx), tr_cy, z_truss_bot, 0.24, tr_len, 0.26, 1)
        # Vertical structural steel wall pilasters & bearing corbels carrying EVERY roof truss down to 2F slab!
        if daytime:
            for y_w_tr, sgn_c in ((y_tr_s + 0.18, 1.0), (y_tr_n - 0.18, -1.0)):
                _lbox(bm, gx, gy, gang, float(trx), y_w_tr, 0.5 * (z_arena + z_truss_top), 0.36, 0.40, z_truss_top - z_arena, 1)
                _lbox(bm, gx, gy, gang, float(trx), y_w_tr + sgn_c * 0.32, z_truss_bot - 0.26, 0.32, 0.65, 0.56, 1)
        for wi in range(n_web + 1):
            yw = y_tr_s + wi * (tr_len / n_web)
            _lbox(bm, gx, gy, gang, float(trx), yw, (z_truss_top + z_truss_bot) * 0.5, 0.16, 0.16, 1.25, 1)
            if wi < n_web:
                yw_next = y_tr_s + (wi + 1) * (tr_len / n_web)
                p_a = (float(trx), yw, z_truss_bot if wi % 2 == 0 else z_truss_top)
                p_b = (float(trx), yw_next, z_truss_top if wi % 2 == 0 else z_truss_bot)
                _lcyl(bm, gx, gy, gang, p_a, p_b, 0.065, segs=6, mi=1, smooth=False)
        for try_p in (-12, -4, 4, 12):
            _lbox(bm, gx, gy, gang, float(trx), ccy + try_p, z_truss_bot - 0.18, 0.95, 0.48, 0.09, 12)

    # Wall-Anchored Digital LED Scoreboard flush against North inner wall with UV-mapped Xiangyang No. 4 display face!
    y_sb = (y_in_n(z_arena + 5.6) - 0.22) if daytime else (ccy + 16.5)
    _lbox(bm, gx, gy, gang, ccx, y_sb, z_arena + 5.6, 7.6, 0.32, 2.7, 1)
    uv_layer = bm.loops.layers.uv.verify()
    sb_pts = [
        (ccx - 3.55, y_sb - 0.175, z_arena + 4.48),
        (ccx + 3.55, y_sb - 0.175, z_arena + 4.48),
        (ccx + 3.55, y_sb - 0.175, z_arena + 6.72),
        (ccx - 3.55, y_sb - 0.175, z_arena + 6.72),
    ]
    sb_vs = [bm.verts.new((*_l2w(gx, gy, gang, px, py), pz)) for px, py, pz in sb_pts]
    f_sb = bm.faces.new(sb_vs)
    f_sb.material_index = 13
    for lp, uv in zip(f_sb.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_layer].uv = uv
    for brx in (ccx - 2.6, ccx + 2.6):
        _lbox(bm, gx, gy, gang, brx, y_sb + 0.18, z_arena + 5.6, 0.18, 0.30, 1.8, 1)

    obj = geom.finish_bmesh_object(bm, "Campus_Gym_T1", mat_list, col)

    # 2 x 4 array of directional luminaire-aligned Area Lights (crisp shadows + natural linear reflections on maple!)
    for alx in (0.0, 9.0, 18.0, 27.0):
        for aly in (ccy - 5.5, ccy + 5.5):
            wx, wy = _l2w(gx, gy, gang, alx, aly)
            ld = bpy.data.lights.new(f"Light_Gym_Arena_{alx:.0f}_{aly:.0f}", type="AREA")
            ld.shape = "RECTANGLE"
            ld.size = 2.0
            ld.size_y = 1.2
            ld.energy = 1150.0
            ld.spread = math.radians(102.0)
            ld.color = (1.0, 0.98, 0.95)
            lo = bpy.data.objects.new(ld.name, ld)
            lo.location = Vector((wx, wy, z_truss_bot - 0.28))
            lo.rotation_euler = (0.0, 0.0, gang)
            col.objects.link(lo)

    # Dedicated Exterior, 2F Arena & 1F Hollowed-Out Piloti Cameras
    cam_col = geom.get_collection("Cameras_Lighting")
    for cname, l_loc, l_tgt, lens in (
        ("Cam_20_GymExterior", (13.5, -45.0, 6.2), (10.5, -14.0, 7.6), 24.0),
        ("Cam_21_GymInterior", (-3.5, -15.5, z_arena + 2.6), (24.0, 2.5, z_arena + 2.9), 22.0),
        ("Cam_22_GymPilotiWide", (31.0, -7.5, z_floor + 1.58), (4.5, 6.5, z_floor + 1.45), 24.0),
        ("Cam_23_GymPilotiNorthExt", (16.5, 27.5, 1.85), (12.0, -2.0, 2.35), 26.0),
    ):
        wx0, wy0 = _l2w(gx, gy, gang, l_loc[0], l_loc[1])
        wx1, wy1 = _l2w(gx, gy, gang, l_tgt[0], l_tgt[1])
        cd = bpy.data.cameras.new(cname)
        cd.lens = lens
        cd.clip_start = 0.15
        cd.clip_end = 5000.0
        co = bpy.data.objects.new(cname, cd)
        co.location = Vector((wx0, wy0, l_loc[2]))
        co.rotation_euler = (Vector((wx1, wy1, l_tgt[2])) - Vector((wx0, wy0, l_loc[2]))).to_track_quat("-Z", "Y").to_euler()
        cam_col.objects.link(co)

    tp_x, tp_y = _l2w(gx, gy, gang, 13.5, -13.0)
    return {
        "gym_obj": obj.name,
        "teleport": {
            "name": "体育馆(室内篮球馆)",
            "pos": [round(tp_x, 2), round(tp_y, 2), round(z_arena + 1.70, 2)],
            "yaw": round(gang + math.pi * 0.5, 4),
        },
    }
