"""Photo-Exact Sculptural Gymnasium (`体育馆 T1`) & Stepped Natatorium (`游泳馆`)
for 湖北省襄阳市第四中学（环城南路新校区） — modeled directly from Bilibili
`BV17841137KZ` (`step_25_shot_2.png` & `step_12.png`).

Architecture:
- Main Sports Arena (East): dramatically outward-leaning trapezoidal gunmetal-grey
  monolith (~17° flared east/south/west walls), bold horizontal recessed terracotta-red
  entrance undercut gallery across the south face, recessed dark-mullioned glazed lobby
  with open walk-in double doors & broad granite steps facing 创举路/West Gate, and
  chamfered dark-grey parapet framing a recessed sky-blue roof deck with steel ribs.
- Attached Natatorium (West): stepped lower modern gunmetal/grey aquatic hall with
  tall horizontal ribbon glazing and recessed sky-blue waterproof roof.
- Walkable Indoor Basketball Arena: polished maple hardwood court with white lines,
  2 glass-backboard basketball hoops, stepped red/blue spectator bleachers, wide-span
  exposed dark-steel roof trusses, overhead stadium floodlights & digital scoreboard.
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

import geom


def _l2w(ox, oy, ang, lx, ly):
    ca, sa = math.cos(ang), math.sin(ang)
    return ox + lx * ca - ly * sa, oy + lx * sa + ly * ca


def _make_mat(name, col, rough=0.45, metal=0.0, coat=0.0, emit_col=None, emit_str=0.0):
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


def build_gymnasium(mats, col, *, daytime=False):
    """Build photo-exact slanted trapezoidal Gymnasium + Natatorium + Walkable Basketball Arena."""
    gx, gy, gang = -182.0, -16.0, 0.143

    gmats = {
        "shell": _make_mat("gym_gunmetal_shell", (0.24, 0.25, 0.27), rough=0.52, metal=0.35),
        "shell_dark": _make_mat("gym_gunmetal_dark", (0.13, 0.14, 0.16), rough=0.48, metal=0.45),
        "terracotta": _make_mat("gym_terracotta_slot", (0.62, 0.23, 0.13), rough=0.58),
        "maple": _make_mat("gym_maple_court", (0.64, 0.45, 0.23), rough=0.22, coat=0.45),
        "court_border": _make_mat("gym_court_blue_border", (0.10, 0.28, 0.54), rough=0.34, coat=0.25),
        "bleacher_red": _make_mat("gym_bleacher_red", (0.56, 0.12, 0.11), rough=0.42),
        "bleacher_blue": _make_mat("gym_bleacher_blue", (0.12, 0.26, 0.52), rough=0.42),
        "led_flood": _make_mat("gym_stadium_led", (0.98, 0.99, 1.0), rough=0.15, emit_col=(1.0, 0.98, 0.94), emit_str=22.0),
        "scoreboard": _make_mat("gym_scoreboard_led", (0.06, 0.08, 0.10), rough=0.2, emit_col=(0.95, 0.42, 0.12), emit_str=3.2),
        "pool_water": _make_mat("gym_pool_water", (0.12, 0.52, 0.72), rough=0.08, coat=0.7),
    }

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
    # 1. MAIN SPORTS ARENA (East volume: sculptural outward-flaring trapezoid!)
    # =========================================================================
    # Bottom footprint (z=0.55) vs flared top rim (z=15.80) — matches step_25_shot_2.png!
    xb0, xb1, yb0, yb1 = -12.0, 38.0, -24.5, 16.5
    xt0, xt1, yt0, yt1 = -14.2, 43.2, -29.2, 18.2
    z_floor = 0.56
    z_top = 15.80
    z_roof_deck = 14.65
    margin = 2.6
    if daytime:
        # BV17841137KZ 00:07 / 00:17 / 00:40. Retain the court and podium datum.
        xt0 = -17.8
        margin = 2.08
        mat_list[2] = _make_mat("gym_recess_red", (.38, .038, .038), rough=.59)
        mat_list.append(_make_mat("gym_ribbon", (.028, .055, .075), rough=.2, metal=.32))
        mat_list[3] = _make_mat("gym_blue_deck", (0.074, 0.195, 0.34), rough=0.66)

    # Broad stepped granite podium base + ceremonial south entrance plaza stairs facing 创举路
    _lbox(bm, gx, gy, gang, 13.5, -4.0, 0.28, 54.0, 44.0, 0.56, 5)
    _lbox(bm, gx, gy, gang, 13.0, -28.0, 0.14, 42.0, 7.5, 0.28, 6)
    for st in range(3):
        _lbox(bm, gx, gy, gang, 13.0, -25.4 - st * 0.65, 0.44 - st * 0.13, 24.0 + st * 1.4, 0.70, 0.14, 5)

    # Slanted outward-flaring exterior sculptural walls (East, North, West upper, South upper fascia!)
    # East slanted trapezoid wall (+X)
    _quad_w(bm, gx, gy, gang, (xb1, yb0, z_floor), (xb1, yb1, z_floor), (xt1, yt1, z_top), (xt1, yt0, z_top), 0)
    # Inner face of East wall (thick shell)
    _quad_w(bm, gx, gy, gang, (xb1 - 1.2, yb1, z_floor), (xb1 - 1.2, yb0, z_floor), (xt1 - 1.8, yt0, z_top), (xt1 - 1.8, yt1, z_top), 1)
    # North slanted wall (+Y) — daytime builds the sculpted mirrored reveal below.
    if not daytime:
        _quad_w(bm, gx, gy, gang, (xb1, yb1, z_floor), (xb0, yb1, z_floor), (xt0, yt1, z_top), (xt1, yt1, z_top), 0)
        _quad_w(bm, gx, gy, gang, (xb0, yb1 - 1.0, z_floor), (xb1, yb1 - 1.0, z_floor), (xt1, yt1 - 1.4, z_top), (xt0, yt1 - 1.4, z_top), 1)
    # West upper wall above Natatorium (-X)
    _quad_w(bm, gx, gy, gang, (xb0, yb1, z_floor), (xb0, yb0, z_floor), (xt0, yt0, z_top), (xt0, yt1, z_top), 0)

    if daytime:
        # Stepped reveal on the south face. Sample the same flared plane at each
        # break so the piers, lintel and jamb returns meet without overlaps.
        def south(x, z):
            return (x, yb0 + (yt0 - yb0) * (z - z_floor) / (z_top - z_floor), z)

        def panel(a, b, c, d, material=0):
            _quad_w(bm, gx, gy, gang, a, b, c, d, material)

        def span(z):
            t = (z - z_floor) / (z_top - z_floor)
            return xb0 + (xt0 - xb0) * t, xb1 + (xt1 - xb1) * t

        # The recessed glazing below remains open from x=10.6 to 15.4.
        base, sill, step, head = 4.40, 5.96, 7.75, 11.42
        left, right = span(base)
        panel(south(xb0, z_floor), south(-1.5, z_floor), south(-1.5, base), south(left, base))
        panel(south(28, z_floor), south(xb1, z_floor), south(right, base), south(28, base))
        for x in (-1.5, 28):
            panel(south(x, z_floor), south(x, base), (x, yb0+2.4, base), (x, yb0+2.4, z_floor), 1)
        panel(south(-1.5, base), south(28, base), (28, yb0+2.4, base), (-1.5, yb0+2.4, base), 1)
        panel(south(left, base), south(right, base), south(span(sill)[1], sill), south(span(sill)[0], sill))
        panel(south(span(head)[0], head), south(span(head)[1], head), south(xt1, z_top), south(xt0, z_top))

        # A low west slit steps up along a diagonal into the clay-red east recess.
        # 7154387259112934686 00:19 and 7535431630330006793 00:22.
        # The red infill cuts diagonally across the dark ribbon behind the reveal.
        back = yb0 + .15
        for z0, z1, x0, x1, red0, red1 in ((sill, step, -12, -12, 7, 9.8),
                                            (step, head, 4, 5.9, 9.8, 15.5)):
            panel(south(span(z0)[0], z0), south(x0, z0), south(x1, z1), south(span(z1)[0], z1))
            panel(south(32, z0), south(span(z0)[1], z0), south(span(z1)[1], z1), south(32, z1))
            panel((x0, back, z0), (red0, back, z0), (red1, back, z1), (x1, back, z1), 17)
            panel((red0, back, z0), (32, back, z0), (32, back, z1), (red1, back, z1), 2)
            for a, b in ((x0, x1), (32, 32)):
                panel(south(a, z0), south(b, z1), (b, back, z1), (a, back, z0), 1)
        for a, b, z in ((-12, 32, sill), (-12, 4, step), (5.9, 32, head)):
            panel(south(a, z), south(b, z), (b, back, z), (a, back, z), 1)
        for x in range(-11, 8, 2):
            high = head if x >= 6 else step
            _lbox(bm, gx, gy, gang, x, back-.05, (sill+high)/2, .09, .12, high-sill, 1)
        for x in range(9, 32, 2):
            _lbox(bm, gx, gy, gang, x, back-.04, (sill+head)/2, .055, .08, head-sill, 1)
        # Narrow cladding joints follow the sloping face, stopping at the recess.
        def joint(x0, x1, z0, z1):
            def point(x, z):
                return (x, south(x, z)[1]-.014, z)
            panel(point(x0, z0), point(x1, z0), point(x1, z1), point(x0, z1), 1)
        for x in range(-13, 41, 3):
            joint(x, x+.025, head if x < 32 and x > -12 else sill, z_top)
        for z in (12.8, 14.3):
            joint(*span(z), z, z+.026)

        # Mirrored sculpted north facade (7114457821168536845 00:13 & 7535431630330006793 00:24).
        # Inner shell sits at ly=14.85 (0.85m north of trusses, 1.92m north of bleachers — court untouched).
        def north(x, z):
            return (x, yb1 + (yt1 - yb1) * (z - z_floor) / (z_top - z_floor), z)

        _quad_w(bm, gx, gy, gang, (xb0, yb1 - 1.65, z_floor), (xb1, yb1 - 1.65, z_floor),
                (xt1, yt1 - 2.35, z_top), (xt0, yt1 - 2.35, z_top), 1)
        panel(north(-1.5, z_floor), north(xb0, z_floor), north(left, base), north(-1.5, base))
        panel(north(xb1, z_floor), north(28, z_floor), north(28, base), north(right, base))
        n_gal = yb1 - 1.50
        panel((28, n_gal, z_floor), (-1.5, n_gal, z_floor), (-1.5, n_gal, base), (28, n_gal, base), 1)
        panel((-1.5, n_gal, z_floor), north(-1.5, z_floor), north(-1.5, base), (-1.5, n_gal, base), 1)
        panel(north(28, z_floor), (28, n_gal, z_floor), (28, n_gal, base), north(28, base), 1)
        panel(north(-1.5, base), north(28, base), (28, n_gal, base), (-1.5, n_gal, base), 1)
        for cx_n in (6.0, 13.5, 21.0):
            _lbox(bm, gx, gy, gang, cx_n, yb1 - 0.35, (z_floor + base) / 2, 0.72, 0.72, base - z_floor, 0)
        panel(north(right, base), north(left, base), north(span(sill)[0], sill), north(span(sill)[1], sill))
        panel(north(span(head)[1], head), north(span(head)[0], head), north(xt0, z_top), north(xt1, z_top))
        n_back = yb1 - 0.45
        for z0, z1, x0, x1, red0, red1 in ((sill, step, -12, -12, 7, 9.8),
                                           (step, head, 4, 5.9, 9.8, 15.5)):
            panel(north(x0, z0), north(span(z0)[0], z0), north(span(z1)[0], z1), north(x1, z1))
            panel(north(span(z0)[1], z0), north(32, z0), north(32, z1), north(span(z1)[1], z1))
            panel((red0, n_back, z0), (x0, n_back, z0), (x1, n_back, z1), (red1, n_back, z1), 17)
            panel((32, n_back, z0), (red0, n_back, z0), (red1, n_back, z1), (32, n_back, z1), 2)
            panel((x0, n_back, z0), north(x0, z0), north(x1, z1), (x1, n_back, z1), 1)
            panel(north(32, z0), (32, n_back, z0), (32, n_back, z1), north(32, z1), 1)
        for a, b, z, up in ((-12, 32, sill, True), (-12, 4, step, True), (5.9, 32, head, False)):
            if up:
                panel((a, n_back, z), (b, n_back, z), north(b, z), north(a, z), 1)
            else:
                panel(north(a, z), north(b, z), (b, n_back, z), (a, n_back, z), 1)
        for x in range(-11, 32, 2):
            high = head if x >= 6 else step
            _lbox(bm, gx, gy, gang, x, n_back + .045, (sill + high) / 2, .06, .09, high - sill, 1)
        for x in range(-13, 41, 3):
            z_lo = head if -12 < x < 32 else sill
            panel((x + .025, north(x, z_lo)[1] + .014, z_lo), (x, north(x, z_lo)[1] + .014, z_lo),
                  (x, north(x, z_top)[1] + .014, z_top), (x + .025, north(x, z_top)[1] + .014, z_top), 1)
        for z in (12.8, 14.3):
            x0j, x1j = span(z)
            yn = north(0, z)[1] + .014
            panel((x1j, yn, z), (x0j, yn, z), (x0j, yn, z + .026), (x1j, yn, z + .026), 1)
    else:
        # ICONIC SOUTH FACADE (facing 创举路 / West Gate — exact match to step_25_shot_2.png!):
        # Left & Right bold slanted triangular gunmetal-grey wing piers framing the horizontal terracotta undercut!
        z_slot_bot = 4.40
        z_slot_top = 8.20
        # Left south slanted pier (lx in [-12..0] bottom -> [-14.2..-1.5] top)
        _quad_w(bm, gx, gy, gang, (xb0, yb0, z_floor), (-1.5, yb0, z_floor), (-2.2, yt0, z_top), (xt0, yt0, z_top), 0)
        # Right south slanted pier (lx in [28..38] bottom -> [29.5..43.2] top)
        _quad_w(bm, gx, gy, gang, (28.0, yb0, z_floor), (xb1, yb0, z_floor), (xt1, yt0, z_top), (29.5, yt0, z_top), 0)
        # Upper overhanging slanted gunmetal beam above the terracotta slot (z = 8.20..15.80)
        y_slot_t = yb0 + (yt0 - yb0) * ((z_slot_top - z_floor) / (z_top - z_floor))
        _quad_w(bm, gx, gy, gang, (-2.0, y_slot_t, z_slot_top), (29.2, y_slot_t, z_slot_top), (29.8, yt0, z_top), (-2.4, yt0, z_top), 0)
        # Horizontal architectural seam ribs on slanted gunmetal shell
        for zr in (9.8, 12.2, 14.5):
            fr = (zr - z_floor) / (z_top - z_floor)
            yr = yb0 + (yt0 - yb0) * fr - 0.08
            _lbox(bm, gx, gy, gang, 13.8, yr, zr, 54.0, 0.14, 0.16, 1)

        # BOLD HORIZONTAL RECESSED TERRACOTTA-RED ENTRANCE UNDERCUT GALLERY (z=4.4..8.2m, recessed inward!)
        _lbox(bm, gx, gy, gang, 13.2, yb0 + 1.4, z_slot_top - 0.15, 31.8, 4.4, 0.30, 2)  # terracotta soffit ceiling
        _lbox(bm, gx, gy, gang, 13.2, yb0 + 3.2, (z_slot_bot + z_slot_top) * 0.5, 31.4, 0.35, z_slot_top - z_slot_bot, 2)  # terracotta back fascia!
        # Vertical dark-metal louver fins across upper terracotta gallery
        for fx in range(-1, 28, 2):
            _lbox(bm, gx, gy, gang, float(fx), yb0 + 2.8, (z_slot_bot + z_slot_top) * 0.5, 0.10, 0.42, z_slot_top - z_slot_bot - 0.2, 1)

    # Ground-floor recessed dark-mullioned glazed entrance lobby (leaving central 4.8m walk-in portal OPEN!)
    for side_x0, side_x1 in ((-1.5, 10.6), (15.4, 28.0)):
        sw = side_x1 - side_x0
        scx = (side_x0 + side_x1) * 0.5
        _lbox(bm, gx, gy, gang, scx, yb0 + 2.4, 2.48, sw, 0.08, 3.84, 4)
        for k in range(int(sw / 2.2) + 1):
            mx = side_x0 + k * (sw / max(1, int(sw / 2.2)))
            _lbox(bm, gx, gy, gang, mx, yb0 + 2.36, 2.48, 0.10, 0.18, 3.88, 1)
    # Transom above central walk-in entrance portal (lx in [10.6, 15.4], open height z=0.56..3.2m!)
    _lbox(bm, gx, gy, gang, 13.0, yb0 + 2.36, 3.25, 4.9, 0.18, 0.12, 1)
    _lbox(bm, gx, gy, gang, 13.0, yb0 + 2.40, 3.82, 4.8, 0.08, 1.10, 4)
    if daytime:
        # Court-facing ribbon and red lettering on the east wall (00:17).
        slope = (xt1 - xb1) / (z_top - z_floor)
        def east(y, z, offset=0.035):
            return (xb1 + slope * (z - z_floor) + offset, y, z)
        for k in range(17):
            y = -23.0 + k * 2.1
            panel(east(y, 8.85), east(y+2.1, 8.85), east(y+2.1, 11.2), east(y, 11.2), 1)
            panel(east(y, 8.91, 0.06), east(y+2.02, 8.91, 0.06),
                  east(y+2.02, 11.14, 0.06), east(y, 11.14, 0.06), 4)
        sx, sy, sz = east(-5.2, 13.2, 0.09)
        tx, ty = _l2w(gx, gy, gang, sx, sy)
        title = geom.create_3d_text("Sign_Gymnasium_Main", "体  育  馆", tx, ty, sz, 2.8,
                                    gang + math.pi/2, mats["crimson_metal"], col, extrude=0.045)
        title.rotation_euler.x += math.atan(slope)
    else:
        # Bold gold 3D Gym Title mounted cleanly & flush in front of the outward-flaring slanted south fascia!
        z_sign = 11.6
        fr_sign = (z_sign - z_floor) / (z_top - z_floor)
        y_sign = yb0 + (yt0 - yb0) * fr_sign - 0.52
        tx_g, ty_g = _l2w(gx, gy, gang, 13.4, y_sign)
        t_gym = geom.create_3d_text("Sign_Gymnasium_Main", "体  育  馆", tx_g, ty_g, z_sign, 1.65, gang, mats["gold_metal"], col, extrude=0.06)
        t_gym.data.space_character = 1.25
        # Top flares toward -Y, so positive flare_angle pitches text top outward toward -Y (matching wall slope!)
        flare_angle = math.atan2(yb0 - yt0, z_top - z_floor)
        t_gym.rotation_euler = (math.pi * 0.5 + flare_angle, 0.0, gang)

    # Chamfered dark-grey roof parapet ring framing RECESSED BRIGHT SKY-BLUE ROOF BAY!
    ri_x0, ri_x1, ri_y0, ri_y1 = xt0 + margin, xt1 - margin, yt0 + margin, yt1 - margin
    # 4 flat roof coping rim bands around the recessed blue roof deck
    _quad_w(bm, gx, gy, gang, (xt0, yt0, z_top), (xt1, yt0, z_top), (ri_x1, ri_y0, z_top), (ri_x0, ri_y0, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt1, yt0, z_top), (xt1, yt1, z_top), (ri_x1, ri_y1, z_top), (ri_x1, ri_y0, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt1, yt1, z_top), (xt0, yt1, z_top), (ri_x0, ri_y1, z_top), (ri_x1, ri_y1, z_top), 1)
    _quad_w(bm, gx, gy, gang, (xt0, yt1, z_top), (xt0, yt0, z_top), (ri_x0, ri_y0, z_top), (ri_x0, ri_y1, z_top), 1)
    # Recessed inner parapet walls dropping to z_roof_deck
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y0, z_top), (ri_x1, ri_y0, z_top), (ri_x1, ri_y0, z_roof_deck), (ri_x0, ri_y0, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x1, ri_y0, z_top), (ri_x1, ri_y1, z_top), (ri_x1, ri_y1, z_roof_deck), (ri_x1, ri_y0, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x1, ri_y1, z_top), (ri_x0, ri_y1, z_top), (ri_x0, ri_y1, z_roof_deck), (ri_x1, ri_y1, z_roof_deck), 1)
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y1, z_top), (ri_x0, ri_y0, z_top), (ri_x0, ri_y0, z_roof_deck), (ri_x0, ri_y1, z_roof_deck), 1)
    # Sky-blue standing-seam roof deck + longitudinal roof ribs
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y0, z_roof_deck), (ri_x1, ri_y0, z_roof_deck), (ri_x1, ri_y1, z_roof_deck), (ri_x0, ri_y1, z_roof_deck), 3)
    # Underside dark acoustic ceiling cap
    _quad_w(bm, gx, gy, gang, (ri_x0, ri_y1, z_roof_deck - 0.35), (ri_x1, ri_y1, z_roof_deck - 0.35), (ri_x1, ri_y0, z_roof_deck - 0.35), (ri_x0, ri_y0, z_roof_deck - 0.35), 1)
    if daytime:
        for i in range(1, 116):
            x = ri_x0 + i*(ri_x1-ri_x0)/116
            _lbox(bm, gx, gy, gang, x, (ri_y0+ri_y1)/2, z_roof_deck+.024,
                  .04, ri_y1-ri_y0, .048, 1)
        _lbox(bm, gx, gy, gang, (ri_x0+ri_x1)/2, (ri_y0+ri_y1)/2,
              z_roof_deck+0.04, ri_x1-ri_x0, 0.28, 0.08, 16)
    else:
        for rx in range(int(ri_x0) + 4, int(ri_x1), 5):
            _lbox(bm, gx, gy, gang, float(rx), (ri_y0 + ri_y1) * 0.5, z_roof_deck + 0.14, 0.24, ri_y1 - ri_y0 - 0.2, 0.26, 1)

    # =========================================================================
    # 2. STEPPED LOWER WEST NATATORIUM (`游泳馆`: lx ∈ [-43.5, x_west(z)], ly ∈ [-24.5, +33.2])
    # =========================================================================
    if daytime:
        # 7154387259112934686 00:27 & 7114457821168536845 00:13:
        # Clipped cleanly to the main gym's leaning west wall x_west(z) — zero stabbing.
        def x_west(z):
            return xb0 + (xt0 - xb0) * (z - z_floor) / (z_top - z_floor)

        nx0, ny0, ny1 = -43.5, -24.5, 33.2
        nz_top = z_top * 0.52       # ~8.22m relative silhouette estimate
        nz_deck = nz_top - 0.75     # 7.47m recessed ribbed blue roof deck
        nx1_t = x_west(nz_top)      # -14.914m flush against main gym leaning west wall
        z_fascia = 6.35
        x_diag0, x_diag1 = -32.0, -24.5

        # Stepped podium base (stops at xb0=-12.0, clear of indoor arena)
        _lbox(bm, gx, gy, gang, (nx0 + xb0) * 0.5, (ny0 + ny1) * 0.5, 0.28,
              xb0 - nx0 + 0.8, ny1 - ny0 + 0.8, 0.56, 5)

        # Sculpted charcoal-grey south (-Y) & north (+Y) wings with diagonal cutout & recessed glazing
        for y_face, sgn in ((ny0, -1.0), (ny1, 1.0)):
            y_in = y_face - sgn * 0.65

            def _fquad(a, b, c, d, mat=0):
                _quad_w(bm, gx, gy, gang, *((a, b, c, d) if sgn < 0 else (b, a, d, c)), mat)

            # Upper charcoal-grey fascia band (lx: nx0 -> x_west(z) on south, nx1_t on north)
            x_e_bot = x_west(z_fascia) if sgn < 0 else nx1_t
            x_e_b0 = x_west(z_floor) if sgn < 0 else nx1_t
            _fquad((nx0, y_face, z_fascia), (x_e_bot, y_face, z_fascia),
                   (nx1_t, y_face, nz_top), (nx0, y_face, nz_top), 0)
            # Solid east charcoal cheek with diagonal bevel into recessed west glazing
            _fquad((x_diag1, y_face, z_floor), (x_e_b0, y_face, z_floor),
                   (x_e_bot, y_face, z_fascia), (x_diag0, y_face, z_fascia), 0)
            # Subtle vertical cladding panel joints on the charcoal fascia & cheek
            for jx in range(-42, -14, 3):
                zlo_j = z_fascia if jx <= x_diag0 else (
                    z_floor if jx >= x_diag1 else z_fascia - (z_fascia - z_floor) * (jx - x_diag0) / (x_diag1 - x_diag0)
                )
                yf_j = y_face + sgn * 0.014
                _fquad((jx, yf_j, zlo_j), (jx + 0.025, yf_j, zlo_j),
                       (jx + 0.025, yf_j, nz_top), (jx, yf_j, nz_top), 1)
            # Outward-facing diagonal bevel jamb (-X, -Z) & horizontal upper soffit (-Z)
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
            # Recessed dark glazed curtain wall behind diagonal cutout
            _fquad((nx0 + 0.45, y_in, z_floor), (x_diag1, y_in, z_floor),
                   (x_diag0, y_in, z_fascia), (nx0 + 0.45, y_in, z_fascia), 17)
            # Diagonal clay-red lower accent wedge at west corner (matches p3_gym_sw_v3 & p3_gym_nw_v2)
            _fquad((nx0 + 0.45, y_in + sgn * 0.05, z_floor), (-33.0, y_in + sgn * 0.05, z_floor),
                   (-38.5, y_in + sgn * 0.05, 2.85), (nx0 + 0.45, y_in + sgn * 0.05, 2.85), 2)
            # Dark curtain mullions + horizontal mid transom across recessed glazing
            for mx in range(-42, -24, 2):
                z_hi = z_fascia if mx <= x_diag0 else z_fascia - (z_fascia - z_floor) * (mx - x_diag0) / (x_diag1 - x_diag0)
                if z_hi > z_floor + 0.4:
                    _lbox(bm, gx, gy, gang, float(mx), y_in + sgn * 0.04, (z_floor + z_hi) * 0.5,
                          0.08, 0.14, z_hi - z_floor, 1)
            _lbox(bm, gx, gy, gang, (nx0 + 0.45 + x_diag0) * 0.5, y_in + sgn * 0.04, 4.45,
                  x_diag0 - (nx0 + 0.45), 0.12, 0.08, 1)

        # West wall (lx = nx0 = -43.5): upper charcoal fascia + recessed dark ribbon + clay-red lower band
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

        # East return wall north of main gym (lx = nx1_t, ly = yb1..ny1)
        _quad_w(bm, gx, gy, gang, (nx1_t, yb1, z_floor), (nx1_t, ny1, z_floor),
                (nx1_t, ny1, nz_top), (nx1_t, yb1, nz_top), 0)

        # Crisp grey roof parapet coping ring + recessed ribbed blue deck + dark N-S central gutter seam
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
        # Bold dark N-S central roof gutter seam + standing-seam ribs (7114457821168536845 00:13)
        _lbox(bm, gx, gy, gang, (dx0 + dx1) * 0.5, (dy0 + dy1) * 0.5, nz_deck + 0.035,
              0.26, dy1 - dy0, 0.07, 1)
        for i in range(1, 44):
            rx = dx0 + i * (dx1 - dx0) / 44
            _lbox(bm, gx, gy, gang, rx, (dy0 + dy1) * 0.5, nz_deck + 0.018,
                  0.035, dy1 - dy0, 0.036, 1)
        # Indoor heated swimming pool water cleanly inside Natatorium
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
            _lbox(bm, gx, gy, gang, wx, wy, (nz_top + bottom)/2, wl + 0.4, 0.55, nz_top-bottom, 0, rz_off=wang)
            nm = max(4, int(wl / 3.6))
            for k in range(nm + 1):
                off = -wl * 0.5 + k * (wl / nm)
                mx = wx + (off if is_ns else 0.0)
                my = wy + (0.0 if is_ns else off)
                _lbox(bm, gx, gy, gang, mx, my, 4.65, 0.14, 0.28, 4.30, 1, rz_off=wang)
        _lbox(bm, gx, gy, gang, (nx0 + nx1) * 0.5, (ny0 + ny1) * 0.5, nz_deck, nx1 - nx0 - 1.6, ny1 - ny0 - 1.6, 0.22, 3)
        _lbox(bm, gx, gy, gang, (nx0 + nx1) * 0.5, (ny0 + ny1) * 0.5, 0.65, 21.0, 38.0, 0.18, 15)

    # =========================================================================
    # 3. WALKABLE INDOOR BASKETBALL ARENA (Inside Main Sports Arena!)
    # =========================================================================
    ccx, ccy = 13.0, -4.0
    # Blue court surround + polished maple hardwood basketball floor (28m x 15m)
    _lbox(bm, gx, gy, gang, ccx, ccy, z_floor + 0.02, 36.0, 22.0, 0.04, 8)
    _lbox(bm, gx, gy, gang, ccx, ccy, z_floor + 0.05, 28.0, 15.0, 0.03, 7)
    # Crisp white basketball court lines (perimeter, center line, center circle, key boxes)
    z_ln = z_floor + 0.072
    _lbox(bm, gx, gy, gang, ccx, ccy - 7.45, z_ln, 28.0, 0.08, 0.012, 9)
    _lbox(bm, gx, gy, gang, ccx, ccy + 7.45, z_ln, 28.0, 0.08, 0.012, 9)
    _lbox(bm, gx, gy, gang, ccx - 13.95, ccy, z_ln, 0.08, 15.0, 0.012, 9)
    _lbox(bm, gx, gy, gang, ccx + 13.95, ccy, z_ln, 0.08, 15.0, 0.012, 9)
    _lbox(bm, gx, gy, gang, ccx, ccy, z_ln, 0.08, 15.0, 0.012, 9)
    for end_s in (-1.0, 1.0):
        kx = ccx + end_s * 11.1
        _lbox(bm, gx, gy, gang, kx, ccy - 2.45, z_ln, 5.8, 0.07, 0.012, 9)
        _lbox(bm, gx, gy, gang, kx, ccy + 2.45, z_ln, 5.8, 0.07, 0.012, 9)
        _lbox(bm, gx, gy, gang, ccx + end_s * 8.2, ccy, z_ln, 0.07, 4.9, 0.012, 9)
        # Pro Basketball Hoop (padded stanchion + arm + clear glass backboard + orange rim)
        hx = ccx + end_s * 14.8
        _lbox(bm, gx, gy, gang, hx, ccy, z_floor + 1.25, 0.85, 0.85, 2.50, 11)
        _lbox(bm, gx, gy, gang, hx - end_s * 0.95, ccy, z_floor + 3.20, 2.0, 0.22, 0.22, 1)
        _lbox(bm, gx, gy, gang, hx - end_s * 1.95, ccy, z_floor + 3.45, 0.06, 1.85, 1.10, 4)
        _lbox(bm, gx, gy, gang, hx - end_s * 2.22, ccy, z_floor + 3.05, 0.45, 0.45, 0.05, 2)

    # Stepped Red-and-Blue Spectator Bleachers along North side (+Y) & East/West ends!
    for tier in range(7):
        by = ccy + 11.6 + tier * 0.82
        bz = z_floor + 0.45 + tier * 0.56
        _lbox(bm, gx, gy, gang, ccx, by, bz - 0.22, 34.0, 0.82, 0.44, 5)
        b_mi = 10 if tier % 2 == 0 else 11
        _lbox(bm, gx, gy, gang, ccx, by - 0.10, bz + 0.14, 33.4, 0.42, 0.32, b_mi)

    # Wide-Span Exposed Dark-Steel Roof Trusses + Stadium Overhead LED Floodlights + Digital Scoreboard!
    for trx in range(-6, 35, 6):
        _lbox(bm, gx, gy, gang, float(trx), ccy, 13.40, 0.28, 36.0, 0.34, 1)
        _lbox(bm, gx, gy, gang, float(trx), ccy, 12.10, 0.24, 35.0, 0.26, 1)
        for try_p in (-12, -4, 4, 12):
            _lbox(bm, gx, gy, gang, float(trx), ccy + try_p, 12.75, 0.18, 0.18, 1.30, 1)
            _lbox(bm, gx, gy, gang, float(trx), ccy + try_p, 11.88, 0.95, 0.48, 0.10, 12)

    # Hanging Digital LED Scoreboard on North Wall
    _lbox(bm, gx, gy, gang, ccx, ccy + 16.5, 9.2, 7.6, 0.35, 2.8, 1)
    _lbox(bm, gx, gy, gang, ccx, ccy + 16.28, 9.2, 7.1, 0.08, 2.3, 13)

    obj = geom.finish_bmesh_object(bm, "Campus_Gym_T1", mat_list, col)

    # Bright interior stadium AREA lights
    for alx in (4.0, 22.0):
        wx, wy = _l2w(gx, gy, gang, alx, ccy)
        ld = bpy.data.lights.new(f"Light_Gym_Arena_{alx:.0f}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = 14.0
        ld.size_y = 14.0
        ld.energy = 6500.0
        ld.color = (1.0, 0.97, 0.92)
        lo = bpy.data.objects.new(ld.name, ld)
        lo.location = Vector((wx, wy, 11.4))
        col.objects.link(lo)

    # Add dedicated Exterior & Interior Gymnasium Cameras!
    cam_col = geom.get_collection("Cameras_Lighting")
    for cname, l_loc, l_tgt, lens in (
        ("Cam_20_GymExterior", (13.5, -45.0, 6.2), (10.5, -14.0, 7.6), 24.0),
        ("Cam_21_GymInterior", (-4.5, -16.5, 3.2), (24.0, 2.5, 3.6), 22.0),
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

    tp_x, tp_y = _l2w(gx, gy, gang, 13.0, -18.5)
    return {
        "gym_obj": obj.name,
        "teleport": {"name": "体育馆(室内篮球馆)", "pos": [round(tp_x, 2), round(tp_y, 2), 2.25], "yaw": round(gang + math.pi * 0.5, 4)},
    }
