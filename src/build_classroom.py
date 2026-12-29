"""Modular Enterable Campus Interiors for 湖北省襄阳市第四中学（环城南路新校区）.

Builds 3 high-detail shared prototype interior archetypes grounded in real Bilibili
`BV1Ga411x7DX` classroom footage and 4K AI-enhanced interior blueprints:
  1. Authentic Xiangyang No. 4 Gaokao Classroom (terrazzo floor, 1.25m grey dado,
     48 blue-trimmed student desks & chairs with textbook stacks/water bottles,
     front podium + multimedia lectern + green sliding chalkboard + Seewo screen,
     rear blackboard art + class rules posters + Gaokao banners + floor-standing AC,
     6 white 3-blade ceiling fans + 8 twin-tube LED strips + tied-back beige curtains,
     2 open walk-in corridor doorways + shadow-transparent sunlit windows).
  2. Teachers' Office (`教师办公室`: 6 facing oak/grey desks with monitors & exam stacks,
     mesh office chairs, metal filing cabinets, oak bookcase + pothos, water cooler, split AC).
  3. Physics & Chemistry Science Lab (`理化实验室`: 6 matte black epoxy lab benches with
     sinks/gooseneck faucets/reagent shelves/beakers, 24 lab stools, front demo bench,
     glass equipment cabinets, corner fume hood).

Instantiates linked enterable rooms across ALL 5 teaching buildings
(`明德楼`, `立德楼`, `厚德楼`, `至善楼`, `至真楼`) on 1F–3F and carves clean walk-in
corridor doorways & sunlit window portals through parent building shells via
Sutherland-Hodgman local-AABB face clipping.
"""
import math
import random
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix

import geom

ROOT = Path(__file__).resolve().parent.parent
SIGNS_DIR = ROOT / "assets" / "signs"

# Room inner dimensions (local space: X = room length front(+X)/rear(-X),
# Y = room depth corridor(-Y)/exterior(+Y), Z = floor(0) to ceiling(3.42))
ROOM_L = 9.40
ROOM_W = 7.20
ROOM_H = 3.42
HALF_L = ROOM_L * 0.5
HALF_W = ROOM_W * 0.5


# ---------------------------------------------------------------------------
# Classroom / Interior Specific PBR Materials
# ---------------------------------------------------------------------------
def _make_simple_pbr(name, color, rough=0.5, metal=0.0, coat=0.0, emit_col=None, emit_str=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
    if emit_col and emit_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return m


def _make_terrazzo_mat():
    name = "classroom_terrazzo"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 46.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 8.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.25
    cr.color_ramp.elements[0].color = (0.32, 0.33, 0.34, 1.0)
    e_mid = cr.color_ramp.elements.new(0.55)
    e_mid.color = (0.58, 0.59, 0.58, 1.0)
    cr.color_ramp.elements[1].position = 0.85
    cr.color_ramp.elements[1].color = (0.74, 0.74, 0.72, 1.0)
    nt.links.new(vor.outputs["Color"], cr.inputs["Fac"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = 0.28
    nt.links.new(cr.outputs["Color"], mix.inputs["A"])
    nt.links.new(noise.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.30
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.22
        bsdf.inputs["Coat Roughness"].default_value = 0.18
    return m


def _make_shadow_transparent_glass():
    """Clear window glazing that reflects interior/sky yet passes 100% direct Cycles sunlight."""
    name = "classroom_clear_glass"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    gloss = nt.nodes.new("ShaderNodeBsdfPrincipled")
    gloss.inputs["Base Color"].default_value = (0.85, 0.92, 0.96, 1.0)
    gloss.inputs["Roughness"].default_value = 0.04
    gloss.inputs["IOR"].default_value = 1.52
    gloss.inputs["Transmission Weight"].default_value = 0.92
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs["Fac"])
    nt.links.new(gloss.outputs["BSDF"], mix.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return m


def _make_image_mat(name, img_path, rough=0.55, emit_str=0.0, repeat=False, metal=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    if metal > 0.0:
        bsdf.inputs["Metallic"].default_value = metal
    if img_path.exists():
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(img_path), check_existing=True)
        tex.extension = "REPEAT" if repeat else "CLIP"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if emit_str > 0.0:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emit_str
    else:
        bsdf.inputs["Base Color"].default_value = (0.14, 0.28, 0.20, 1.0)
    return m


def _build_interior_mats(mats):
    return {
        "terrazzo": _make_terrazzo_mat(),
        "lab_tile": _make_simple_pbr("lab_floor_tile", (0.48, 0.50, 0.51), rough=0.38, coat=0.15),
        "dado_grey": _make_simple_pbr("classroom_dado_grey", (0.64, 0.65, 0.64), rough=0.44),
        "wall_white": _make_simple_pbr("classroom_wall_white", (0.86, 0.85, 0.82), rough=0.78),
        "desk_top": _make_simple_pbr("desk_top_light", (0.78, 0.77, 0.74), rough=0.36),
        "desk_blue": _make_simple_pbr("desk_trim_blue", (0.04, 0.22, 0.68), rough=0.34, coat=0.20),
        "steel_grey": _make_simple_pbr("desk_steel_grey", (0.34, 0.36, 0.38), rough=0.40, metal=0.65),
        "wood_lectern": _make_simple_pbr("wood_lectern_oak", (0.58, 0.38, 0.19), rough=0.38),
        "wood_dark": _make_simple_pbr("wood_stool_dark", (0.20, 0.12, 0.07), rough=0.42),
        "chalkboard": _make_simple_pbr("chalkboard_green", (0.04, 0.15, 0.09), rough=0.72),
        "curtain": _make_simple_pbr("curtain_beige", (0.64, 0.56, 0.44), rough=0.88),
        "ac_white": _make_simple_pbr("classroom_ac_white", (0.86, 0.87, 0.88), rough=0.30, coat=0.25),
        "fan_white": _make_simple_pbr("ceiling_fan_white", (0.85, 0.86, 0.88), rough=0.35),
        "led_panel": _make_simple_pbr("classroom_led_4200k", (0.98, 0.96, 0.92), rough=0.20,
                                      emit_col=(1.0, 0.96, 0.88), emit_str=18.0),
        "mullion": mats.get("dark_metal") or _make_simple_pbr("cls_mullion", (0.12, 0.13, 0.14), rough=0.35, metal=0.7),
        "chrome": mats.get("steel_brushed") or _make_simple_pbr("cls_chrome", (0.78, 0.80, 0.82), rough=0.22, metal=0.92),
        "glass": _make_shadow_transparent_glass(),
        "epoxy_black": _make_simple_pbr("lab_epoxy_black", (0.04, 0.045, 0.05), rough=0.24, coat=0.35),
        "ceramic_white": _make_simple_pbr("lab_sink_ceramic", (0.88, 0.89, 0.90), rough=0.14, coat=0.55),
        "pothos_green": _make_simple_pbr("office_pothos_green", (0.09, 0.30, 0.07), rough=0.48),
        "jug_blue": _make_simple_pbr("water_jug_blue", (0.28, 0.62, 0.86), rough=0.12, coat=0.6),
        "cork": _make_simple_pbr("office_cork_board", (0.50, 0.35, 0.20), rough=0.86),
        "book_red": _make_simple_pbr("cls_book_red", (0.58, 0.10, 0.10), rough=0.65),
        "book_blue": _make_simple_pbr("cls_book_blue", (0.10, 0.25, 0.56), rough=0.65),
        "book_yellow": _make_simple_pbr("cls_book_yellow", (0.72, 0.54, 0.14), rough=0.65),
        "book_green": _make_simple_pbr("cls_book_green", (0.12, 0.42, 0.22), rough=0.65),
        "book_white": _make_simple_pbr("cls_book_white", (0.84, 0.83, 0.80), rough=0.70),
        "screen_dark": _make_simple_pbr("monitor_screen_dark", (0.05, 0.08, 0.14), rough=0.14,
                                        emit_col=(0.24, 0.42, 0.68), emit_str=0.45),
        "seewo_img": _make_image_mat("cls_seewo_tex", SIGNS_DIR / "classroom_seewo_screen.png", rough=0.25, emit_str=0.65),
        "rear_bb_img": _make_image_mat("cls_rear_bb_tex", SIGNS_DIR / "classroom_blackboard_rear.png", rough=0.72),
        "banner_img": _make_image_mat("cls_banner_tex", SIGNS_DIR / "classroom_banner_gaokao.png", rough=0.78),
        "rules_img": _make_image_mat("cls_rules_tex", SIGNS_DIR / "classroom_rules_poster.png", rough=0.55),
        "lockers_img": _make_image_mat("cls_corridor_lockers", SIGNS_DIR / "corridor_lockers_orange.png", rough=0.34, repeat=True, metal=0.14),
        "locker_orange": mats.get("locker_orange") or _make_simple_pbr("cls_locker_orange", (0.74, 0.24, 0.022), rough=0.34, metal=0.14),
        "crimson": mats.get("crimson_metal") or _make_simple_pbr("cls_crimson", (0.55, 0.07, 0.07), rough=0.45),
    }


# ---------------------------------------------------------------------------
# Fast BMesh Primitives (Local Room Coordinates)
# ---------------------------------------------------------------------------
def _box(bm, cx, cy, cz, sx, sy, sz, mi, rot_z=0.0):
    geom.add_box(bm, cx, cy, cz, sx, sy, sz, mat_idx=mi, rot_z=rot_z)


def _cyl_z(bm, cx, cy, z0, z1, r, mi, segs=10):
    h = z1 - z0
    if h <= 1e-4:
        return
    m = Matrix.Translation((cx, cy, (z0 + z1) * 0.5))
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=h, matrix=m)
    seen = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mi
                f.smooth = True


def _uv_quad(bm, uv_layer, p0, p1, p2, p3, mi, u_repeat=1.0):
    vs = [bm.verts.new(p) for p in (p0, p1, p2, p3)]
    try:
        f = bm.faces.new(vs)
        f.material_index = mi
        for lp, uv in zip(f.loops, [(0.0, 0.0), (u_repeat, 0.0), (u_repeat, 1.0), (0.0, 1.0)]):
            lp[uv_layer].uv = uv
    except ValueError:
        pass


def _add_curtain_drape(bm, cx, cy, z_bot, z_top, width, inward_sign, mi):
    """Sculpted vertical sinusoidal pleated curtain gathered gently at mid-height."""
    nx_seg = 10
    nz_seg = 6
    grid = []
    for iz in range(nz_seg + 1):
        fz = iz / nz_seg
        z = z_bot + (z_top - z_bot) * fz
        # Tie-back cinch around fz=0.38
        cinch = 1.0 - 0.36 * math.exp(-((fz - 0.38) / 0.18) ** 2)
        row = []
        for ix in range(nx_seg + 1):
            fx = (ix / nx_seg) - 0.5
            x = cx + fx * width * cinch
            pleat = 0.042 * math.sin(ix * 1.85) * (0.7 + 0.3 * cinch)
            y = cy + inward_sign * (0.07 + pleat)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for iz in range(nz_seg):
        for ix in range(nx_seg):
            try:
                f = bm.faces.new((grid[iz][ix], grid[iz][ix + 1], grid[iz + 1][ix + 1], grid[iz + 1][ix]))
                f.material_index = mi
                f.smooth = True
            except ValueError:
                pass


def _build_room_shell(bm, floor_mi, dado_mi, wall_mi, mullion_mi, glass_mi, curtain_mi, wood_mi, chrome_mi,
                      uv_layer=None, lockers_mi=None, locker_body_mi=None, crimson_mi=None):
    """Build classroom/office/lab shell with open walk-in -Y corridor doors & sunlit +Y windows."""
    # Floor & ceiling slabs
    _box(bm, 0.0, 0.0, 0.02, ROOM_L, ROOM_W, 0.04, floor_mi)
    _box(bm, 0.0, 0.0, ROOM_H - 0.03, ROOM_L, ROOM_W, 0.06, wall_mi)
    # 3 structural ceiling cross-beams
    for bx in (-2.4, 0.0, 2.4):
        _box(bm, bx, 0.0, ROOM_H - 0.16, 0.24, ROOM_W - 0.12, 0.22, wall_mi)

    # Front (+X) & Rear (-X) solid walls with 1.25m grey wainscot dado
    for sx in (-HALF_L + 0.06, HALF_L - 0.06):
        _box(bm, sx, 0.0, 0.625, 0.12, ROOM_W, 1.25, dado_mi)
        _box(bm, sx, 0.0, 2.33, 0.12, ROOM_W, ROOM_H - 1.25, wall_mi)
        # Thin dado cap trim
        inward = 0.07 if sx < 0 else -0.07
        _box(bm, sx + inward, 0.0, 1.26, 0.025, ROOM_W - 0.12, 0.035, mullion_mi)

    # Exterior sunlit wall (+Y): low knee wall (0..1.00m), header (3.15..3.42m), corner piers, 4 tall window bays
    wy = HALF_W - 0.08
    _box(bm, 0.0, wy, 0.50, ROOM_L, 0.16, 1.00, dado_mi)
    _box(bm, 0.0, wy, 3.285, ROOM_L, 0.16, 0.27, wall_mi)
    # Granite interior windowsill
    _box(bm, 0.0, wy - 0.04, 1.02, ROOM_L - 0.24, 0.24, 0.04, dado_mi)
    # End piers & intermediate wall piers
    for px, pw in ((-4.35, 0.70), (-1.50, 0.36), (1.50, 0.36), (4.35, 0.70)):
        _box(bm, px, wy, 2.08, pw, 0.16, 2.16, wall_mi)
    # 3 wide sunlit multi-pane aluminum window assemblies
    for wx0, wx1 in ((-4.00, -1.68), (-1.32, 1.32), (1.68, 4.00)):
        wcx = (wx0 + wx1) * 0.5
        ww = wx1 - wx0
        _box(bm, wcx, wy, 1.05, ww, 0.09, 0.05, mullion_mi)
        _box(bm, wcx, wy, 3.12, ww, 0.09, 0.05, mullion_mi)
        _box(bm, wcx, wy, 2.48, ww, 0.08, 0.045, mullion_mi)  # upper transom bar
        for k in range(4):
            mx = wx0 + k * (ww / 3.0)
            _box(bm, mx, wy, 2.08, 0.05, 0.09, 2.10, mullion_mi)
        _box(bm, wcx, wy, 2.08, ww - 0.06, 0.014, 2.04, glass_mi)

    # Curtain rod + 4 tied-back pleated beige curtains along +Y sunlit wall
    _box(bm, 0.0, wy - 0.14, 3.20, ROOM_L - 0.40, 0.025, 0.025, mullion_mi)
    for cx in (-4.05, -1.50, 1.50, 4.05):
        _add_curtain_drape(bm, cx, wy - 0.08, 1.06, 3.18, 0.46, -1.0, curtain_mi)

    # Corridor wall (-Y): 2 OPEN WALK-IN DOORWAYS (front x=3.80, rear x=-3.80, w=1.06m, h=2.24m)
    # + wide multi-pane corridor windows in middle (x in [-3.10, +3.10], z in [1.05, 3.05])
    cy_w = -HALF_W + 0.08
    # Top lintel above doors & windows
    _box(bm, 0.0, cy_w, 3.26, ROOM_L, 0.16, 0.32, wall_mi)
    # Center knee wall beneath corridor windows (strictly between doors!)
    _box(bm, 0.0, cy_w, 0.525, 6.46, 0.16, 1.05, dado_mi)
    _box(bm, 0.0, cy_w + 0.04, 1.06, 6.40, 0.22, 0.04, dado_mi)
    # Corridor-facing 2-tier orange student book-locker bank recessed under polished grey stone window counter (-Y side!)
    # Strictly between open doorways (x in [-3.04, +3.04], y in [-HALF_W-0.28, -HALF_W]), ZERO doorway obstruction!
    if uv_layer is not None and lockers_mi is not None and locker_body_mi is not None:
        ly_front = -HALF_W - 0.28
        _box(bm, 0.0, -HALF_W - 0.135, 0.025, 6.08, 0.27, 0.05, mullion_mi)
        _box(bm, 0.0, -HALF_W - 0.14, 0.515, 6.08, 0.28, 0.93, locker_body_mi)
        _box(bm, 0.0, -HALF_W - 0.15, 1.02, 6.26, 0.34, 0.08, dado_mi)
        for sx_ck in (-3.08, 3.08):
            _box(bm, sx_ck, -HALF_W - 0.145, 0.51, 0.08, 0.30, 1.02, dado_mi)
        _uv_quad(
            bm, uv_layer,
            (-3.04, ly_front - 0.004, 0.05),
            ( 3.04, ly_front - 0.004, 0.05),
            ( 3.04, ly_front - 0.004, 0.98),
            (-3.04, ly_front - 0.004, 0.98),
            lockers_mi, u_repeat=8.0,
        )
        if crimson_mi is not None:
            for px_pl in (-3.21, 3.21):
                _box(bm, px_pl, -HALF_W - 0.02, 1.82, 0.12, 0.02, 0.28, mullion_mi)
                _box(bm, px_pl, -HALF_W - 0.025, 1.91, 0.12, 0.022, 0.09, crimson_mi)
    # End jamb piers flanking the 2 open doorways
    for px, pw in ((-4.52, 0.36), (-3.15, 0.24), (0.0, 0.32), (3.15, 0.24), (4.52, 0.36)):
        _box(bm, px, cy_w, 1.65, pw, 0.16, 3.22, wall_mi)
    # Glazed transom above each open doorway (z=2.26..3.10) + open wooden door leaf swung 78° inward!
    for dx, swing in ((-3.80, 1.0), (3.80, -1.0)):
        _box(bm, dx, cy_w, 2.26, 1.08, 0.12, 0.05, mullion_mi)
        _box(bm, dx, cy_w, 3.08, 1.08, 0.12, 0.05, mullion_mi)
        _box(bm, dx, cy_w, 2.67, 1.02, 0.014, 0.78, glass_mi)
        # Door frame jambs
        _box(bm, dx - 0.52, cy_w, 1.13, 0.05, 0.14, 2.24, mullion_mi)
        _box(bm, dx + 0.52, cy_w, 1.13, 0.05, 0.14, 2.24, mullion_mi)
        # Propped-open wooden door leaf swung inward into room (leaves 0.96m walk-through clear!)
        hinge_x = dx - 0.50 * swing
        ang = 1.32 * swing  # swung open ~76° into room
        leaf_cx = hinge_x + math.cos(ang) * 0.48 * swing
        leaf_cy = cy_w + 0.06 + abs(math.sin(ang)) * 0.48
        _box(bm, leaf_cx, leaf_cy, 1.12, 0.96, 0.045, 2.20, wood_mi, rot_z=ang)
        # Brushed handle near tip
        hx = hinge_x + math.cos(ang) * 0.84 * swing
        hy = cy_w + 0.06 + abs(math.sin(ang)) * 0.84
        _box(bm, hx, hy, 1.04, 0.12, 0.09, 0.025, chrome_mi, rot_z=ang)

    # Corridor multi-pane windows (two wide bays)
    for wx0, wx1 in ((-3.02, -0.16), (0.16, 3.02)):
        wcx = (wx0 + wx1) * 0.5
        ww = wx1 - wx0
        _box(bm, wcx, cy_w, 1.09, ww, 0.09, 0.05, mullion_mi)
        _box(bm, wcx, cy_w, 3.08, ww, 0.09, 0.05, mullion_mi)
        _box(bm, wcx, cy_w, 2.45, ww, 0.08, 0.04, mullion_mi)
        for k in range(4):
            mx = wx0 + k * (ww / 3.0)
            _box(bm, mx, cy_w, 2.08, 0.045, 0.09, 2.00, mullion_mi)
        _box(bm, wcx, cy_w, 2.08, ww - 0.06, 0.014, 1.94, glass_mi)

    # Corridor side tied-back beige curtains
    _box(bm, 0.0, cy_w + 0.14, 3.16, 6.40, 0.024, 0.024, mullion_mi)
    for cx in (-3.00, 0.0, 3.00):
        _add_curtain_drape(bm, cx, cy_w + 0.08, 1.10, 3.14, 0.40, 1.0, curtain_mi)


def _add_ceiling_fan(bm, cx, cy, z_ceil, mi_fan, mi_metal, phase=0.0):
    _cyl_z(bm, cx, cy, z_ceil - 0.42, z_ceil - 0.02, 0.014, mi_metal, segs=6)
    _cyl_z(bm, cx, cy, z_ceil - 0.07, z_ceil - 0.01, 0.075, mi_fan, segs=10)
    _cyl_z(bm, cx, cy, z_ceil - 0.48, z_ceil - 0.39, 0.11, mi_fan, segs=12)
    for k in range(3):
        ang = phase + k * (math.tau / 3.0)
        bx = cx + math.cos(ang) * 0.34
        by = cy + math.sin(ang) * 0.34
        _box(bm, bx, by, z_ceil - 0.44, 0.56, 0.11, 0.012, mi_fan, rot_z=ang)


def _add_led_fixture(bm, cx, cy, z_ceil, mi_metal, mi_led, suspended=True):
    if suspended:
        z_bar = z_ceil - 0.54
        for dx in (-0.42, 0.42):
            _cyl_z(bm, cx + dx, cy, z_bar + 0.03, z_ceil - 0.02, 0.008, mi_metal, segs=5)
        _box(bm, cx, cy, z_bar + 0.025, 1.22, 0.14, 0.035, mi_metal)
        _box(bm, cx, cy, z_bar, 1.18, 0.11, 0.022, mi_led)
    else:
        _box(bm, cx, cy, z_ceil - 0.055, 1.20, 0.26, 0.03, mi_metal)
        _box(bm, cx, cy, z_ceil - 0.072, 1.14, 0.22, 0.015, mi_led)


# ---------------------------------------------------------------------------
# Prototype 1: Authentic Xiangyang No. 4 Gaokao Classroom
# ---------------------------------------------------------------------------
def _build_proto_classroom(imats):
    mat_keys = [
        "terrazzo", "dado_grey", "wall_white", "mullion", "glass", "curtain",
        "wood_lectern", "chrome", "desk_top", "desk_blue", "steel_grey",
        "chalkboard", "ac_white", "fan_white", "led_panel", "seewo_img",
        "rear_bb_img", "banner_img", "rules_img", "crimson", "screen_dark",
        "book_red", "book_blue", "book_yellow", "book_green", "book_white",
        "jug_blue", "lockers_img", "locker_orange",
    ]
    idx = {k: i for i, k in enumerate(mat_keys)}
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    _build_room_shell(
        bm, idx["terrazzo"], idx["dado_grey"], idx["wall_white"],
        idx["mullion"], idx["glass"], idx["curtain"], idx["wood_lectern"], idx["chrome"],
        uv_layer=uv_layer, lockers_mi=idx["lockers_img"], locker_body_mi=idx["locker_orange"], crimson_mi=idx["crimson"],
    )

    # 6 white 3-blade ceiling fans (2 rows x 3 cols) + 8 suspended twin-tube LED strips
    rng = random.Random(2901)
    for fy in (-1.65, 1.65):
        for fx in (-2.75, 0.0, 2.75):
            _add_ceiling_fan(bm, fx, fy, ROOM_H - 0.06, idx["fan_white"], idx["steel_grey"], phase=rng.uniform(0, 2.1))
    for ly in (-1.65, 1.65):
        for lx in (-3.55, -1.25, 1.25, 3.55):
            _add_led_fixture(bm, lx, ly, ROOM_H - 0.06, idx["fan_white"], idx["led_panel"], suspended=True)

    # Front Teaching Wall (+X): raised 0.16m podium step + green sliding chalkboard + Seewo smart screen
    _box(bm, HALF_L - 0.88, 0.0, 0.10, 1.56, ROOM_W - 0.36, 0.16, idx["terrazzo"])
    _box(bm, HALF_L - 1.66, 0.0, 0.10, 0.04, ROOM_W - 0.36, 0.16, idx["mullion"])

    # Sliding green chalkboard frame (4.4m wide x 1.32m tall)
    fx_wall = HALF_L - 0.14
    _box(bm, fx_wall, 0.0, 1.82, 0.07, 4.46, 1.36, idx["mullion"])
    _box(bm, fx_wall - 0.025, 0.0, 1.82, 0.03, 4.34, 1.24, idx["chalkboard"])
    # Aluminum chalk tray
    _box(bm, fx_wall - 0.07, 0.0, 1.15, 0.10, 4.46, 0.035, idx["chrome"])
    # Central recessed Seewo interactive smart screen (1.92m x 1.08m — U runs left-to-right facing -X!)
    _box(bm, fx_wall - 0.042, 0.0, 1.82, 0.03, 1.98, 1.12, idx["mullion"])
    _uv_quad(
        bm, uv_layer,
        (fx_wall - 0.062,  0.95, 1.29),
        (fx_wall - 0.062, -0.95, 1.29),
        (fx_wall - 0.062, -0.95, 2.35),
        (fx_wall - 0.062,  0.95, 2.35),
        idx["seewo_img"],
    )
    # Wall clock & black PA speaker above front blackboard
    _cyl_z(bm, fx_wall - 0.04, 0.0, 2.66, 3.00, 0.02, idx["mullion"], segs=8)
    _box(bm, fx_wall - 0.04, 0.0, 2.86, 0.06, 0.34, 0.34, idx["ac_white"])
    _box(bm, fx_wall - 0.06, 2.05, 2.68, 0.16, 0.24, 0.34, idx["mullion"])
    # Small red motto plaque above front board
    _box(bm, fx_wall - 0.03, 0.0, 2.60, 0.03, 1.60, 0.20, idx["crimson"])

    # Multimedia Teacher Lectern (讲台) right of center on podium
    lx_p, ly_p, lz_p = HALF_L - 1.12, 0.85, 0.18
    _box(bm, lx_p, ly_p, lz_p + 0.50, 0.72, 1.18, 1.00, idx["dado_grey"])
    _box(bm, lx_p, ly_p, lz_p + 1.02, 0.78, 1.24, 0.045, idx["wood_lectern"])
    _box(bm, lx_p + 0.12, ly_p - 0.20, lz_p + 1.18, 0.04, 0.42, 0.26, idx["mullion"])
    _box(bm, lx_p + 0.09, ly_p - 0.20, lz_p + 1.18, 0.02, 0.38, 0.22, idx["screen_dark"])
    _box(bm, lx_p - 0.10, ly_p + 0.30, lz_p + 1.07, 0.26, 0.32, 0.06, idx["book_white"])
    # Teacher chair behind lectern
    _box(bm, lx_p + 0.52, ly_p, lz_p + 0.44, 0.42, 0.42, 0.05, idx["steel_grey"])
    _box(bm, lx_p + 0.70, ly_p, lz_p + 0.72, 0.05, 0.40, 0.48, idx["steel_grey"])
    _cyl_z(bm, lx_p + 0.52, ly_p, lz_p, lz_p + 0.44, 0.035, idx["mullion"], segs=8)

    # 4 Double-Desk Columns x 6 Rows = 48 Authentic Xiangyang No. 4 Blue-Trimmed Student Desks & Chairs!
    col_ys = [(-2.65, -2.01), (-1.08, -0.44), (0.44, 1.08), (2.01, 2.65)]
    row_xs = [2.15, 1.10, 0.05, -1.00, -2.05, -3.10]
    book_mis = [idx["book_red"], idx["book_blue"], idx["book_yellow"], idx["book_green"], idx["book_white"]]

    for r_i, rx in enumerate(row_xs):
        for pair in col_ys:
            for dy in pair:
                j_x = rng.uniform(-0.02, 0.02)
                j_y = rng.uniform(-0.015, 0.015)
                dx = rx + j_x
                cy = dy + j_y
                # Steel tubular legs & foot gliders
                for sy in (-0.27, 0.27):
                    _box(bm, dx, cy + sy, 0.055, 0.42, 0.035, 0.035, idx["steel_grey"])
                    _box(bm, dx + 0.04, cy + sy, 0.38, 0.035, 0.035, 0.68, idx["steel_grey"])
                # Under-desk sheet metal cubby box
                _box(bm, dx, cy, 0.61, 0.40, 0.56, 0.16, idx["steel_grey"])
                # Off-white desktop wrapped in signature royal-blue plastic edging!
                _box(bm, dx, cy, 0.735, 0.44, 0.62, 0.028, idx["desk_blue"])
                _box(bm, dx, cy, 0.742, 0.40, 0.58, 0.022, idx["desk_top"])

                # Student chair behind desk (-X)
                cx_ch = dx - 0.36 + rng.uniform(-0.04, 0.03)
                _box(bm, cx_ch, cy, 0.44, 0.34, 0.38, 0.026, idx["desk_blue"])
                _box(bm, cx_ch, cy, 0.446, 0.30, 0.34, 0.020, idx["desk_top"])
                _box(bm, cx_ch - 0.17, cy, 0.66, 0.026, 0.36, 0.24, idx["desk_blue"])
                _box(bm, cx_ch - 0.164, cy, 0.66, 0.020, 0.32, 0.20, idx["desk_top"])
                for sy in (-0.16, 0.16):
                    _box(bm, cx_ch, cy + sy, 0.22, 0.025, 0.025, 0.42, idx["steel_grey"])
                    _box(bm, cx_ch - 0.16, cy + sy, 0.54, 0.022, 0.022, 0.28, idx["steel_grey"])

                # Varied lived-in textbook stacks, pencil cases & water bottles
                n_books = rng.randint(2, 6)
                stack_y = cy + rng.choice((-0.15, 0.14))
                bz = 0.755
                for _ in range(n_books):
                    bh = rng.uniform(0.016, 0.028)
                    _box(bm, dx + rng.uniform(-0.02, 0.02), stack_y + rng.uniform(-0.015, 0.015),
                         bz + bh * 0.5, rng.uniform(0.20, 0.26), rng.uniform(0.16, 0.21), bh,
                         rng.choice(book_mis), rot_z=rng.uniform(-0.14, 0.14))
                    bz += bh
                if rng.random() < 0.55:
                    _box(bm, dx - 0.08, cy - (stack_y - cy) * 0.7, 0.77, 0.07, 0.18, 0.04,
                         idx["mullion"] if rng.random() < 0.5 else idx["book_blue"], rot_z=rng.uniform(-0.2, 0.2))
                if rng.random() < 0.45:
                    _cyl_z(bm, dx + 0.12, cy - (stack_y - cy) * 0.8, 0.752, 0.94, 0.032, idx["jug_blue"], segs=8)

    # Rear Wall (-X): Painted Rear Blackboard (黑板报), 2 Rules Posters, Gaokao Banners & Standing AC
    # Facing +X into room: left side is -Y, right side is +Y -> U=0 at -Y, U=1 at +Y!
    rx_wall = -HALF_L + 0.14
    _box(bm, rx_wall, 0.0, 1.72, 0.05, 3.66, 1.28, idx["wood_lectern"])
    _uv_quad(
        bm, uv_layer,
        (rx_wall + 0.032, -1.78, 1.12),
        (rx_wall + 0.032,  1.78, 1.12),
        (rx_wall + 0.032,  1.78, 2.32),
        (rx_wall + 0.032, -1.78, 2.32),
        idx["rear_bb_img"],
    )
    # 2 Red-framed Class Rules / Timetable posters flanking rear blackboard
    for py in (-2.38, 2.38):
        _box(bm, rx_wall, py, 1.74, 0.03, 0.72, 0.96, idx["crimson"])
        _uv_quad(
            bm, uv_layer,
            (rx_wall + 0.022, py - 0.33, 1.29),
            (rx_wall + 0.022, py + 0.33, 1.29),
            (rx_wall + 0.022, py + 0.33, 2.19),
            (rx_wall + 0.022, py - 0.33, 2.19),
            idx["rules_img"],
        )
    # Upper Gaokao Motivational Banner across rear wall
    _uv_quad(
        bm, uv_layer,
        (rx_wall + 0.022, -2.85, 2.48),
        (rx_wall + 0.022,  2.85, 2.48),
        (rx_wall + 0.022,  2.85, 3.12),
        (rx_wall + 0.022, -2.85, 3.12),
        idx["banner_img"],
    )
    # Tall White Floor-Standing Cabinet AC Unit (立式柜机空调) in back-exterior corner
    _box(bm, rx_wall + 0.24, HALF_W - 0.52, 0.94, 0.36, 0.54, 1.84, idx["ac_white"])
    _box(bm, rx_wall + 0.43, HALF_W - 0.52, 1.54, 0.02, 0.42, 0.38, idx["mullion"])
    _box(bm, rx_wall + 0.43, HALF_W - 0.52, 1.22, 0.02, 0.20, 0.07, idx["screen_dark"])

    me = bpy.data.meshes.new("Proto_Classroom_Mesh")
    bm.to_mesh(me)
    bm.free()
    for k in mat_keys:
        me.materials.append(imats[k])
    return me


# ---------------------------------------------------------------------------
# Prototype 2: Teachers' Office (`教师办公室`)
# ---------------------------------------------------------------------------
def _build_proto_office(imats):
    mat_keys = [
        "terrazzo", "dado_grey", "wall_white", "mullion", "glass", "curtain",
        "wood_lectern", "chrome", "steel_grey", "ac_white", "led_panel",
        "screen_dark", "cork", "pothos_green", "jug_blue",
        "book_red", "book_blue", "book_yellow", "book_green", "book_white",
        "lockers_img", "locker_orange", "crimson",
    ]
    idx = {k: i for i, k in enumerate(mat_keys)}
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    _build_room_shell(
        bm, idx["terrazzo"], idx["dado_grey"], idx["wall_white"],
        idx["mullion"], idx["glass"], idx["curtain"], idx["wood_lectern"], idx["chrome"],
        uv_layer=uv_layer, lockers_mi=idx["lockers_img"], locker_body_mi=idx["locker_orange"], crimson_mi=idx["crimson"],
    )
    for ly in (-1.55, 1.55):
        for lx in (-2.8, 0.0, 2.8):
            _add_led_fixture(bm, lx, ly, ROOM_H - 0.06, idx["ac_white"], idx["led_panel"], suspended=False)

    rng = random.Random(4202)
    book_mis = [idx["book_red"], idx["book_blue"], idx["book_yellow"], idx["book_green"], idx["book_white"]]
    # 6 facing oak/grey office desks in two 3-desk clusters with divider screens, monitors & exam stacks
    for cy_cluster in (-1.35, 1.45):
        _box(bm, 0.20, cy_cluster, 0.62, 4.30, 0.05, 1.15, idx["dado_grey"])  # central partition
        for dx in (-1.30, 0.20, 1.70):
            for side in (-1.0, 1.0):
                dy = cy_cluster + side * 0.44
                _box(bm, dx, dy, 0.74, 1.32, 0.74, 0.04, idx["wood_lectern"])
                _box(bm, dx + 0.42, dy, 0.37, 0.44, 0.64, 0.70, idx["steel_grey"])
                _box(bm, dx - 0.58, dy, 0.37, 0.06, 0.68, 0.70, idx["steel_grey"])
                # Monitor + stand
                _box(bm, dx - 0.05, cy_cluster + side * 0.22, 0.96, 0.52, 0.04, 0.32, idx["mullion"])
                _box(bm, dx - 0.05, cy_cluster + side * 0.245, 0.96, 0.48, 0.02, 0.28, idx["screen_dark"])
                _box(bm, dx - 0.05, cy_cluster + side * 0.22, 0.78, 0.14, 0.14, 0.04, idx["mullion"])
                # Tall stacks of graded exam papers
                for sx_off in (-0.42, 0.38):
                    _box(bm, dx + sx_off, dy, 0.84, 0.24, 0.30, rng.uniform(0.10, 0.20), idx["book_white"], rot_z=rng.uniform(-0.1, 0.1))
                # Mesh office chair
                cy_ch = cy_cluster + side * 1.02
                _box(bm, dx, cy_ch, 0.45, 0.46, 0.46, 0.06, idx["mullion"])
                _box(bm, dx, cy_ch + side * 0.21, 0.76, 0.44, 0.05, 0.52, idx["mullion"])
                _cyl_z(bm, dx, cy_ch, 0.08, 0.44, 0.03, idx["chrome"], segs=8)
                _cyl_z(bm, dx, cy_ch, 0.04, 0.08, 0.26, idx["mullion"], segs=6)

    # Open-front Oak bookcase along +X wall + colorful books on recessed shelves + potted pothos + water cooler
    fx = HALF_L - 0.34
    _box(bm, fx + 0.18, -0.60, 1.05, 0.04, 2.40, 2.02, idx["wood_lectern"])  # back panel
    _box(bm, fx, -0.60, 0.44, 0.40, 2.36, 0.80, idx["wood_lectern"])         # lower closed cabinet
    for sy_side in (-1.78, -0.60, 0.58):
        _box(bm, fx, sy_side, 1.05, 0.40, 0.04, 2.02, idx["wood_lectern"])   # side & center dividers
    for sz in (0.86, 1.26, 1.66, 2.04):
        _box(bm, fx, -0.60, sz, 0.40, 2.40, 0.035, idx["wood_lectern"])      # horizontal shelves
    for sz in (0.88, 1.28, 1.68):
        for by_i in range(18):
            by = -1.66 + by_i * 0.118
            if abs(by - (-0.60)) < 0.06:
                continue
            _box(bm, fx - 0.02, by, sz + 0.14, 0.24, 0.055, rng.uniform(0.22, 0.30), rng.choice(book_mis))
    # Potted pothos on top of bookcase
    _cyl_z(bm, fx, -1.30, 2.06, 2.26, 0.13, idx["ac_white"], segs=10)
    for k in range(12):
        a = k * 0.52
        _box(bm, fx + math.cos(a) * 0.16, -1.30 + math.sin(a) * 0.16, 2.34 + (k % 3) * 0.05, 0.16, 0.12, 0.04, idx["pothos_green"], rot_z=a)
    # White metal filing cabinets + bottled water cooler
    _box(bm, fx, 1.40, 0.94, 0.46, 0.90, 1.84, idx["ac_white"])
    _box(bm, fx, -2.35, 0.52, 0.38, 0.38, 0.98, idx["ac_white"])
    _cyl_z(bm, fx, -2.35, 1.01, 1.44, 0.14, idx["jug_blue"], segs=12)

    # Rear wall (-X): Cork noticeboard + split wall-mounted AC unit + metal cabinet
    rx = -HALF_L + 0.18
    _box(bm, rx, 0.0, 1.75, 0.05, 1.65, 1.05, idx["wood_lectern"])
    _box(bm, rx + 0.025, 0.0, 1.75, 0.03, 1.55, 0.95, idx["cork"])
    _box(bm, rx + 0.12, 1.85, 2.75, 0.24, 1.08, 0.32, idx["ac_white"])
    _box(bm, rx + 0.20, -2.10, 0.92, 0.44, 0.90, 1.80, idx["ac_white"])

    me = bpy.data.meshes.new("Proto_TeachersOffice_Mesh")
    bm.to_mesh(me)
    bm.free()
    for k in mat_keys:
        me.materials.append(imats[k])
    return me


# ---------------------------------------------------------------------------
# Prototype 3: Physics & Chemistry Science Lab (`理化实验室`)
# ---------------------------------------------------------------------------
def _build_proto_lab(imats):
    mat_keys = [
        "lab_tile", "dado_grey", "wall_white", "mullion", "glass", "curtain",
        "wood_lectern", "chrome", "epoxy_black", "ceramic_white", "ac_white",
        "led_panel", "wood_dark", "chalkboard", "seewo_img", "rules_img",
        "crimson", "jug_blue", "lockers_img", "locker_orange",
    ]
    idx = {k: i for i, k in enumerate(mat_keys)}
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    _build_room_shell(
        bm, idx["lab_tile"], idx["dado_grey"], idx["wall_white"],
        idx["mullion"], idx["glass"], idx["curtain"], idx["wood_lectern"], idx["chrome"],
        uv_layer=uv_layer, lockers_mi=idx["lockers_img"], locker_body_mi=idx["locker_orange"], crimson_mi=idx["crimson"],
    )
    for ly in (-1.65, 1.65):
        for lx in (-2.8, 0.0, 2.8):
            _add_led_fixture(bm, lx, ly, ROOM_H - 0.06, idx["ac_white"], idx["led_panel"], suspended=False)

    # Front wall (+X): Demo bench + sliding green chalkboard + Seewo screen
    fx_wall = HALF_L - 0.14
    _box(bm, fx_wall, 0.0, 1.82, 0.07, 4.30, 1.32, idx["mullion"])
    _box(bm, fx_wall - 0.025, 0.0, 1.82, 0.03, 4.18, 1.20, idx["chalkboard"])
    _uv_quad(
        bm, uv_layer,
        (fx_wall - 0.055,  0.92, 1.30),
        (fx_wall - 0.055, -0.92, 1.30),
        (fx_wall - 0.055, -0.92, 2.34),
        (fx_wall - 0.055,  0.92, 2.34),
        idx["seewo_img"],
    )
    _box(bm, fx_wall - 0.03, 0.0, 2.66, 0.02, 0.42, 0.28, idx["crimson"])
    # Front demonstration lab bench
    _box(bm, HALF_L - 1.15, 0.0, 0.44, 0.78, 2.40, 0.84, idx["ac_white"])
    _box(bm, HALF_L - 1.15, 0.0, 0.88, 0.84, 2.48, 0.045, idx["epoxy_black"])
    _cyl_z(bm, HALF_L - 1.15, 0.85, 0.90, 1.24, 0.018, idx["chrome"], segs=8)

    # 6 Matte Black Epoxy Student Lab Benches (2 cols x 3 rows) with sinks, faucets, reagent racks & 24 stools!
    for lx in (1.75, -0.25, -2.25):
        for ly in (-1.58, 1.58):
            _box(bm, lx, ly, 0.42, 0.92, 2.35, 0.80, idx["ac_white"])
            _box(bm, lx, ly, 0.84, 0.98, 2.42, 0.045, idx["epoxy_black"])
            # Recessed white ceramic sink + stainless gooseneck faucet
            _box(bm, lx, ly, 0.855, 0.42, 0.52, 0.03, idx["ceramic_white"])
            _cyl_z(bm, lx + 0.22, ly, 0.86, 1.22, 0.018, idx["chrome"], segs=8)
            _box(bm, lx + 0.12, ly, 1.22, 0.22, 0.032, 0.032, idx["chrome"])
            # Overhead glass reagent shelf + glass beakers/flasks
            for sy in (-0.98, 0.98):
                _box(bm, lx, ly + sy, 1.14, 0.04, 0.04, 0.56, idx["ac_white"])
            _box(bm, lx, ly, 1.26, 0.24, 1.98, 0.025, idx["glass"])
            for bk in (-0.75, -0.45, 0.45, 0.72):
                _cyl_z(bm, lx, ly + bk, 1.28, 1.44, 0.042, idx["glass"], segs=8)
            # 4 round dark wooden lab stools tucked underneath
            for sy in (-0.82, -0.28, 0.28, 0.82):
                sx_st = lx - 0.66
                _cyl_z(bm, sx_st, ly + sy, 0.48, 0.52, 0.16, idx["wood_dark"], segs=10)
                _cyl_z(bm, sx_st, ly + sy, 0.04, 0.48, 0.022, idx["mullion"], segs=6)
                _cyl_z(bm, sx_st, ly + sy, 0.04, 0.07, 0.18, idx["mullion"], segs=6)

    # Rear wall (-X): Tall glass-door equipment cabinets + Corner Fume Hood (通风橱) + Periodic Table poster
    rx = -HALF_L + 0.36
    for cy_cab in (-1.95, -0.90, 0.15):
        _box(bm, rx, cy_cab, 1.05, 0.48, 0.96, 2.02, idx["ac_white"])
        _box(bm, rx + 0.25, cy_cab, 1.42, 0.02, 0.84, 1.16, idx["glass"])
    # Corner Fume Hood at back +Y corner
    _box(bm, rx + 0.14, 2.15, 0.44, 0.76, 1.36, 0.84, idx["ac_white"])
    _box(bm, rx + 0.14, 2.15, 1.56, 0.76, 1.36, 1.42, idx["dado_grey"])
    _box(bm, rx + 0.53, 2.15, 1.46, 0.02, 1.16, 0.92, idx["glass"])
    _cyl_z(bm, rx + 0.14, 2.15, 2.27, ROOM_H - 0.06, 0.13, idx["mullion"], segs=10)
    # Periodic table poster
    _box(bm, -HALF_L + 0.15, 0.95, 1.85, 0.03, 1.10, 0.78, idx["wood_dark"])
    _uv_quad(
        bm, uv_layer,
        (-HALF_L + 0.172, 0.44, 1.49),
        (-HALF_L + 0.172, 1.46, 1.49),
        (-HALF_L + 0.172, 1.46, 2.21),
        (-HALF_L + 0.172, 0.44, 2.21),
        idx["rules_img"],
    )

    me = bpy.data.meshes.new("Proto_ScienceLab_Mesh")
    bm.to_mesh(me)
    bm.free()
    for k in mat_keys:
        me.materials.append(imats[k])
    return me


# ---------------------------------------------------------------------------
# Sutherland-Hodgman Local-AABB Portal & Volume Carving on Parent Building
# ---------------------------------------------------------------------------
def _carve_boxes_from_object(obj, boxes_world):
    """Remove faces/fragments of `obj` strictly inside any local-space AABB in `boxes_world`.
    Each item in `boxes_world` is (inv_mat_4x4, xmin, xmax, ymin, ymax, zmin, zmax, mat_filter_or_None).
    """
    if not obj or obj.type != "MESH" or not obj.data or not boxes_world:
        return 0
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    mw = obj.matrix_world
    mat_names = [m.name if m else "" for m in me.materials]

    to_delete = []
    for f in bm.faces:
        c_world = mw @ f.calc_center_median()
        f_mname = mat_names[f.material_index] if f.material_index < len(mat_names) else ""
        # Check vertex extremes too for wide spanning walls (like core_pts single quads!)
        verts_w = [mw @ v.co for v in f.verts]
        for inv_m, x0, x1, y0, y1, z0, z1, m_filter in boxes_world:
            if m_filter is not None and f_mname not in m_filter:
                continue
            cl = inv_m @ c_world
            if x0 <= cl.x <= x1 and y0 <= cl.y <= y1 and z0 <= cl.z <= z1:
                to_delete.append(f)
                break
            # Also catch tall spanning corridor backing quads passing directly through a portal plane
            if f_mname in ("interior_plaster_white", "stucco_cream", "dark_interior", "arch_glass"):
                vls = [inv_m @ vw for vw in verts_w]
                xs = [p.x for p in vls]
                ys = [p.y for p in vls]
                zs = [p.z for p in vls]
                # If the face is an interior wall plane lying inside our Y-band and overlapping X & Z
                if (max(ys) >= y0 and min(ys) <= y1 and max(ys) - min(ys) < 0.35 and
                        max(xs) > x0 + 0.5 and min(xs) < x1 - 0.5 and
                        max(zs) > z0 + 0.5 and min(zs) < z1 - 0.5):
                    to_delete.append(f)
                    break

    if to_delete:
        bmesh.ops.delete(bm, geom=list(set(to_delete)), context="FACES")
        bm.to_mesh(me)
        me.update()
    bm.free()
    return len(to_delete)


def _pt_in_poly_2d(px, py, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
    return inside


def _min_dist_to_edges(px, py, poly):
    best = 1e9
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy + 1e-12
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        d = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
        if d < best:
            best = d
    return best


def _plan_rooms_for_building(bldg_data, floors_to_fill=(0, 1, 2, 3)):
    """Find valid non-overlapping 9.4m x 7.2m rooms along true single-loaded open-corridor wings."""
    pts = geom.ensure_ccw(geom.poly_osm_to_bl(bldg_data["points"]))
    n = len(pts)
    cx_b, cy_b = geom.poly_center(pts)
    candidates = []
    placed_xy = []  # (cx, cy) per floor 0 footprint check

    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 18.0:
            continue
        ux, uy = dx / L, dy / L
        # Outward normal for CCW polygon is (uy, -ux); inward normal is (-uy, ux)
        nx, ny = uy, -ux
        inx, iny = -uy, ux
        mx_e, my_e = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        toward_c = (cx_b - mx_e) * nx + (cy_b - my_e) * ny
        # Match geom.py single-loaded corridor rule: ONLY courtyard-facing corridor edges!
        if toward_c <= 1.0:
            continue
        ang = math.atan2(uy, ux)

        # Sample room centers along wing edge leaving 5.4m margin from corners (reserves corner stairwells!)
        s = 6.2
        while s <= L - 6.2:
            # Corridor sits at inward 0..1.92m; room center sits at inward 1.92 + 3.60 = 5.52m
            cx = x1 + ux * s + inx * 5.52
            cy = y1 + uy * s + iny * 5.52

            # Verify all 4 corners of the 9.2m x 7.2m room (+ exterior window wall clearance) lie cleanly inside the wing!
            # Prevents narrow 8.9m wings (e.g. 至善楼 e11) from poking white room boxes through the exterior stone facade.
            ok = True
            for lx in (-4.55, 4.55):
                for ly in (-3.55, 3.95):
                    wx = cx + ux * lx + inx * ly
                    wy = cy + uy * lx + iny * ly
                    if not _pt_in_poly_2d(wx, wy, pts):
                        ok = False
                        break
                if not ok:
                    break

            # Ensure no overlap with already placed rooms on the same wing/opposing wing
            if ok:
                for ox, oy in placed_xy:
                    if math.hypot(cx - ox, cy - oy) < 8.6:
                        ok = False
                        break

            if ok:
                # Measure wing depth so we know if exterior +Y window hits outside air cleanly
                ext_test_x = cx + inx * 6.8
                ext_test_y = cy + iny * 6.8
                has_ext_air = not _pt_in_poly_2d(ext_test_x, ext_test_y, pts)
                placed_xy.append((cx, cy))
                for fl in floors_to_fill:
                    candidates.append({
                        "cx": cx,
                        "cy": cy,
                        "z": fl * 3.8 + 0.36,
                        "fl": fl,
                        "ang": ang,
                        "ux": ux,
                        "uy": uy,
                        "inx": inx,
                        "iny": iny,
                        "has_ext_air": has_ext_air,
                    })
            s += 10.2
    return candidates


def _open_mingde_passage(parent_obj, frame):
    """Trim just the crossing faces, preserving the rest of each long wall."""
    bm = bmesh.new()
    bm.from_mesh(parent_obj.data)
    bm.transform(frame.inverted() @ parent_obj.matrix_world)
    # South return of entrance court, then the landing / classroom wing joint.
    openings = [((-7.4, -10, 0.30), (-4.8, -8, 3.25))]
    for fl in range(4):
        z = 0.36 + fl * 3.8
        openings.append(((-11.72, -21.62, z + 0.01), (-9.76, -19.50, z + 3.02)))
    for lo, hi in openings:
        faces = list(bm.faces)
        for k in range(3):
            faces = [f for f in faces if max(v.co[k] for v in f.verts) >= lo[k]
                     and min(v.co[k] for v in f.verts) <= hi[k]]
        for k in range(3):
            for limit in (lo[k], hi[k]):
                axis = Vector((0, 0, 0))
                axis[k] = 1
                edges = {e for f in faces for e in f.edges}
                cut = bmesh.ops.bisect_plane(bm, geom=faces + list(edges), dist=0.0001,
                                             plane_co=axis * limit, plane_no=axis)
                faces = [f for f in cut["geom"] if isinstance(f, bmesh.types.BMFace)]
        inside = [f for f in faces if all(lo[k] < v < hi[k] for k, v in enumerate(f.calc_center_median()))]
        bmesh.ops.delete(bm, geom=inside, context="FACES")
    bm.transform(parent_obj.matrix_world.inverted() @ frame)
    bm.to_mesh(parent_obj.data)
    bm.free()


def _build_mingde_staircases(imats, col, parent_obj, daytime):
    """Build 2 real walkable concrete-and-steel switchback staircases inside 明德楼 connecting 1F->2F->3F->4F!"""
    bm = bmesh.new()
    # 0=terrazzo (steps/landings), 1=dado_grey (wall/balustrade), 2=mullion (steel handrail), 3=wall_white (soffit)
    mat_list = [imats["terrazzo"], imats["dado_grey"], imats["mullion"], imats["wall_white"]]
    if daytime:
        mat_list.append(imats["led_panel"])

    # Two corner stairwells inside 明德楼 (aligned to building angle ~0.155 rad), connecting open courtyard corridors:
    # (cx, cy, rot_z) — SE stairwell & NE stairwell
    stair_specs = [
        (-45.8, -71.8, 0.155),
        (-53.2,  -1.8, 0.155),
    ]
    if daytime:
        # Use the unoccupied bay between the two courtyards. Local +X points to the plaza.
        frame = Matrix.Translation((-44.4, -18.5, 0)) @ Matrix.Rotation(0.155, 4, "Z")
        _open_mingde_passage(parent_obj, frame)
        anchor = frame @ Vector((-8.88, -18.75, 0))
        stair_specs[0] = (anchor.x, anchor.y, 0.155)
    carve_boxes = []
    floor_h = 3.80
    n_steps = 10  # 10 risers per half-flight (0.19m rise, 0.28m tread)
    rise = (floor_h * 0.5) / n_steps
    tread = 0.28
    flight_w = 1.45

    for stair_idx, (sx, sy, sang) in enumerate(stair_specs):
        xf = Matrix.Translation((sx, sy, 0.36)) @ Matrix.Rotation(sang, 4, "Z")

        def _sbox(lx, ly, lz, dx, dy, dz, mi):
            p = xf @ Vector((lx, ly, lz))
            geom.add_box(bm, p.x, p.y, p.z, dx, dy, dz, mat_idx=mi, rot_z=sang)

        if daytime and stair_idx == 0:
            # From the entrance court, turn west into the lower flight.
            _sbox(2.78, 6.37, -0.18, 2.60, 7.16, 0.36, 0)
            _sbox(0.64, 2.20, -0.18, 6.88, 1.20, 0.36, 0)
            _sbox(2.78, 6.37, 3.12, 2.60, 7.16, 0.18, 3)
            _sbox(0.64, 2.20, 3.12, 6.88, 1.20, 0.18, 3)
            for edge in (1.42, 4.14):
                _sbox(edge, 6.37, 1.52, 0.12, 7.16, 3.04, 3)
            _sbox(4.14, 2.20, 1.52, 0.12, 1.2, 3.04, 3)
            _sbox(-0.72, 2.86, 1.52, 4.28, 0.12, 3.04, 3)
            _sbox(-2.86, 0.60, 9.26, 0.12, 4.4, 18.52, 3)
            _sbox(0.70, 1.66, 9.26, 4.2, 0.12, 18.52, 3)
            _sbox(3.44, 1.66, 1.52, 1.28, 0.12, 3.04, 3)
            # Turn marker facing the entrance. The stair is to the right when facing south.
            _sbox(2.78, 1.74, 1.58, 1.58, 0.04, 0.40, 2)
            sign = xf @ Vector((2.78, 1.77, 1.58))
            geom.create_3d_text("Mingde_Stairs_Direction", "楼梯  →", *sign, 0.38,
                                sang + math.pi, imats["wall_white"], col, extrude=0.005)
            _sbox(2.86, 0, 9.26, 0.12, 3.2, 18.52, 3)
            _sbox(0.70, -1.66, 9.26, 4.2, 0.12, 18.52, 3)
            for dx in (-5.2, 0, 5.2):
                _add_interior_bounce_light("Mingde_Lobby_Light", frame @ Vector((-4.6, dx, 3.48)),
                                           2.4, 0.32, 460, (1, 0.96, 0.91), col)
            for lx, ly, lz in ((2.78, 6.3, 2.98), (-1.6, 2.2, 2.98),
                               (-2.1, 0, 3.52), (2, 0, 5.42)):
                _sbox(lx, ly, lz, 0.86, 0.28, 0.04, 4)
                _add_interior_bounce_light("Mingde_Stair_Light", xf @ Vector((lx, ly, lz-0.04)),
                                           1.0, 0.42, 420, (1, 0.96, 0.91), col)
            for level in range(5):
                _sbox(-2.10, -1.72, level * floor_h - 0.07, 1.40, 0.24, 0.14, 0)
        for fl in range(4):  # Connects 1F->2F, 2F->3F, 3F->4F, 4F->5F!
            z0 = fl * floor_h
            z_mid = z0 + floor_h * 0.5
            # Floor landing slab (west side x in [-2.8..-1.4]) & mid-floor switchback landing (east side x in [+1.4..+2.8])
            _sbox(-2.10, 0.0, z0 - 0.06, 1.40, 3.20, 0.14, 0)
            _sbox( 2.10, 0.0, z_mid - 0.06, 1.40, 3.20, 0.14, 0)
            # Lower half-flight: runs -X -> +X along south half (ly = -0.82)
            for st in range(n_steps):
                lx_s = -1.40 + (st + 0.5) * tread
                lz_s = z0 + (st + 0.5) * rise
                _sbox(lx_s, -0.82, lz_s, tread + 0.02, flight_w, rise + 0.14, 0)
            # Upper half-flight: returns +X -> -X along north half (ly = +0.82)
            for st in range(n_steps):
                lx_s = 1.40 - (st + 0.5) * tread
                lz_s = z_mid + (st + 0.5) * rise
                _sbox(lx_s, 0.82, lz_s, tread + 0.02, flight_w, rise + 0.14, 0)
            if daytime and stair_idx == 0:
                # Tie the two rails to the treads; contrast strips keep step edges legible in WebGL.
                for st in range(n_steps):
                    u = -1.40 + (st + 0.5) * tread
                    for direction, start in ((1, z0), (-1, z_mid)):
                        h = start + (st + 0.5) * rise
                        _sbox(direction * u, -direction * 0.06, h + 0.60, 0.03, 0.09, 0.91, 2)
                        _sbox(direction * (u - 0.095), -direction * 0.82, h + 0.168, 0.035, 1.40, 0.008, 2)
            # Central stairwell steel guardrails & handrails
            for ly_r in (-0.06, 0.06):
                p_lo = xf @ Vector((-1.40, ly_r, z0 + 1.05))
                p_md = xf @ Vector(( 1.40, ly_r, z_mid + 1.05))
                p_hi = xf @ Vector((-1.40, ly_r, z0 + floor_h + 1.05))
                if ly_r < 0:
                    geom.add_cyl_along(bm, p_lo, p_md, 0.024, segs=8, mat_idx=2, smooth=True)
                else:
                    geom.add_cyl_along(bm, p_md, p_hi, 0.024, segs=8, mat_idx=2, smooth=True)
            # End guardrail on mid-landing
            geom.add_cyl_along(bm, xf @ Vector((2.72, -1.52, z_mid + 1.02)), xf @ Vector((2.72, 1.52, z_mid + 1.02)), 0.024, segs=8, mat_idx=2, smooth=True)
        # Top 5F arrival landing
        _sbox(-2.10, 0.0, 4.0 * floor_h - 0.06, 1.40, 3.20, 0.14, 0)
        # Carve stairwell interior void cleanly inside 明德楼 so player can walk straight up!
        if daytime and stair_idx == 0:
            continue
        carve_boxes.append((xf.inverted(), -2.85, 2.85, -1.65, 1.65, 0.05, 4.0 * floor_h + 3.2, None))

    geom.finish_bmesh_object(bm, "Mingde_Walkable_Staircases", mat_list, col)
    if parent_obj and carve_boxes:
        _carve_boxes_from_object(parent_obj, carve_boxes)
    return len(stair_specs)


def _add_interior_bounce_light(name, loc, size_x, size_y, energy, color, col):
    ld = bpy.data.lights.new(name=name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    obj = bpy.data.objects.new(name, ld)
    obj.location = Vector(loc)
    col.objects.link(obj)
    return obj


def _create_interior_camera(name, loc, target, lens_mm, col):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens_mm
    cd.clip_start = 0.08
    cd.clip_end = 4000.0
    cd.dof.use_dof = True
    cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
    cd.dof.aperture_fstop = 5.6
    obj = bpy.data.objects.new(name, cd)
    obj.location = Vector(loc)
    obj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------
def build_classroom(osm_data, mats, *, daytime):
    """Build all enterable classrooms, teachers' offices & science labs across all 5 teaching buildings."""
    col = geom.get_collection("Campus_Interiors")
    imats = _build_interior_mats(mats)

    proto_cls = _build_proto_classroom(imats)
    proto_off = _build_proto_office(imats)
    proto_lab = _build_proto_lab(imats)

    target_buildings = {
        1124148387: ("明德楼", "classroom"),
        1124148384: ("立德楼", "classroom"),
        1123911308: ("厚德楼", "lab_mix"),
        1124148390: ("至真楼", "lab_mix"),
        1124148392: ("至善楼", "classroom"),
    }

    bldg_map = {b["id"]: b for b in osm_data.get("campusBuildings", []) if b["id"] in target_buildings}

    placed_rooms = []
    hero_cls = None
    hero_off = None
    hero_lab = None
    carved_total = 0

    for bid, (short_name, mode) in target_buildings.items():
        bdata = bldg_map.get(bid)
        if not bdata:
            continue
        # Find corresponding built mesh object in Blender scene
        parent_obj = None
        prefix = f"Campus_{bid}_"
        for o in bpy.data.objects:
            if o.type == "MESH" and o.name.startswith(prefix):
                parent_obj = o
                break

        slots = _plan_rooms_for_building(bdata, floors_to_fill=(0, 1, 2, 3, 4))
        carve_boxes = []
        if bid == 1124148387 and parent_obj:
            _build_mingde_staircases(imats, col, parent_obj, daytime)

        for idx_s, sl in enumerate(slots):
            # Assign archetype
            if short_name == "明德楼" and sl["fl"] == 1 and hero_cls is None and sl["has_ext_air"]:
                rtype = "classroom"
                rlabel = "明德楼2F·高三(29)班教室"
            elif short_name == "明德楼" and sl["fl"] == 1 and hero_off is None and hero_cls is not None:
                rtype = "office"
                rlabel = "明德楼2F·高三教师办公室"
            elif mode == "lab_mix" and sl["fl"] == 1 and hero_lab is None and sl["has_ext_air"]:
                rtype = "lab"
                rlabel = f"{short_name}2F·物理化学实验室"
            elif mode == "lab_mix" and idx_s % 3 == 0:
                rtype = "lab"
                rlabel = f"{short_name}{sl['fl']+1}F·理化实验室{idx_s+1}"
            elif idx_s % 5 == 2:
                rtype = "office"
                rlabel = f"{short_name}{sl['fl']+1}F·教师办公室{idx_s+1}"
            else:
                rtype = "classroom"
                rlabel = f"{short_name}{sl['fl']+1}F·教室{idx_s+1}"

            mesh = proto_cls if rtype == "classroom" else (proto_off if rtype == "office" else proto_lab)
            obj_name = f"Interior_{short_name}_{sl['fl']+1}F_{idx_s:02d}_{rtype}"
            obj = bpy.data.objects.new(obj_name, mesh)
            obj.location = Vector((sl["cx"], sl["cy"], sl["z"]))
            obj.rotation_euler = (0.0, 0.0, sl["ang"])
            col.objects.link(obj)

            # Build exact world-to-room inverse transform for carving parent shell
            mat_w = Matrix.Translation((sl["cx"], sl["cy"], sl["z"])) @ Matrix.Rotation(sl["ang"], 4, "Z")
            inv_m = mat_w.inverted()
            # Carve: (a) interior room box + corridor inner backing wall (-Y) + exterior window backing (+Y)
            carve_boxes.append((inv_m, -HALF_L + 0.05, HALF_L - 0.05, -HALF_W - 0.35, HALF_W + 0.95, 0.03, ROOM_H - 0.04, None))
            # Also clear dark_interior backing behind exterior facade windows up to 3.0m deeper so daylight pours in!
            carve_boxes.append((inv_m, -HALF_L + 0.05, HALF_L - 0.05, HALF_W + 0.50, HALF_W + 3.10, 0.85, ROOM_H - 0.15, {"dark_interior", "warm_interior_lit"}))

            info = {
                "name": rlabel,
                "building": short_name,
                "type": rtype,
                "floor": sl["fl"] + 1,
                "pos": [round(sl["cx"], 3), round(sl["cy"], 3), round(sl["z"] + 1.65, 3)],
                "yaw": round(sl["ang"], 4),
                "mat_w": mat_w,
            }
            placed_rooms.append(info)

            if rlabel == "明德楼2F·高三(29)班教室":
                hero_cls = info
            elif rlabel == "明德楼2F·高三教师办公室":
                hero_off = info
            elif rtype == "lab" and hero_lab is None:
                hero_lab = info

        if parent_obj and carve_boxes:
            carved_total += _carve_boxes_from_object(parent_obj, carve_boxes)

    # Fallback hero picks if any wasn't matched with ext_air
    if hero_cls is None:
        hero_cls = next((r for r in placed_rooms if r["type"] == "classroom"), None)
    if hero_off is None:
        hero_off = next((r for r in placed_rooms if r["type"] == "office"), None)
    if hero_lab is None:
        hero_lab = next((r for r in placed_rooms if r["type"] == "lab"), None)

    # Add crisp warm-neutral interior bounce lights + dedicated interior cameras inside the 3 Hero rooms!
    cam_col = geom.get_collection("Cameras_Lighting")
    teleports = {}

    if hero_cls:
        mw = hero_cls["mat_w"]
        _add_interior_bounce_light("Light_HeroCls_A", mw @ Vector((-1.8, 0.0, 2.95)), 3.6, 2.8, 1850.0, (1.0, 0.96, 0.90), col)
        _add_interior_bounce_light("Light_HeroCls_B", mw @ Vector((2.0, 0.0, 2.95)), 3.6, 2.8, 1850.0, (1.0, 0.96, 0.90), col)
        # Cam_13: front-right corner near podium looking diagonally across 48 blue-trimmed desks, windows, fans & rear blackboard!
        _create_interior_camera(
            "Cam_13_ClassroomInterior",
            mw @ Vector((3.85, -2.55, 1.85)),
            mw @ Vector((-3.20, 0.65, 1.35)),
            20.0, cam_col,
        )
        # Cam_14: rear-left aisle looking forward at desks, multimedia lectern & Seewo smart board!
        _create_interior_camera(
            "Cam_14_ClassroomFront",
            mw @ Vector((-3.70, 2.20, 1.65)),
            mw @ Vector((3.90, -0.15, 1.55)),
            22.0, cam_col,
        )
        teleports["classroom"] = {"name": hero_cls["name"], "pos": hero_cls["pos"], "yaw": hero_cls["yaw"]}

    if hero_off:
        mw = hero_off["mat_w"]
        _add_interior_bounce_light("Light_HeroOff_A", mw @ Vector((-1.5, 0.0, 2.95)), 4.2, 2.8, 1750.0, (1.0, 0.95, 0.89), col)
        _add_interior_bounce_light("Light_HeroOff_B", mw @ Vector((1.8, 0.0, 2.95)), 4.2, 2.8, 1750.0, (1.0, 0.95, 0.89), col)
        _create_interior_camera(
            "Cam_15_TeachersOffice",
            mw @ Vector((-3.75, -1.85, 1.68)),
            mw @ Vector((2.80, 0.45, 1.15)),
            21.0, cam_col,
        )
        teleports["office"] = {"name": hero_off["name"], "pos": hero_off["pos"], "yaw": hero_off["yaw"]}

    if hero_lab:
        mw = hero_lab["mat_w"]
        _add_interior_bounce_light("Light_HeroLab_A", mw @ Vector((-1.5, 0.0, 2.95)), 4.2, 2.8, 1950.0, (0.98, 0.97, 0.96), col)
        _add_interior_bounce_light("Light_HeroLab_B", mw @ Vector((1.8, 0.0, 2.95)), 4.2, 2.8, 1950.0, (0.98, 0.97, 0.96), col)
        _create_interior_camera(
            "Cam_16_ScienceLab",
            mw @ Vector((-3.55, -2.15, 1.78)),
            mw @ Vector((3.40, 0.40, 1.25)),
            21.0, cam_col,
        )
        teleports["lab"] = {"name": hero_lab["name"], "pos": hero_lab["pos"], "yaw": hero_lab["yaw"]}

    counts = {
        "classroom": sum(1 for r in placed_rooms if r["type"] == "classroom"),
        "office": sum(1 for r in placed_rooms if r["type"] == "office"),
        "lab": sum(1 for r in placed_rooms if r["type"] == "lab"),
    }
    return {
        "total_rooms": len(placed_rooms),
        "counts": counts,
        "carved_faces": carved_total,
        "teleports": teleports,
        "all_rooms": [{"name": r["name"], "type": r["type"], "pos": r["pos"], "yaw": r["yaw"]} for r in placed_rooms],
    }
