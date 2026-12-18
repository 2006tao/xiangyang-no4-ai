"""Photorealistic Cycles PBR Material Library with world-space weathering, rain streaks,
plinth splash darkening, asphalt wear, and translucent botanical foliage (inspired by Shuimu-Tsinghua)."""
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
PBR_DIR = ROOT / "assets" / "pbr"
SIGNS_DIR = ROOT / "assets" / "signs"

_IMG_CACHE = {}


def load_image(path: Path, colorspace="sRGB"):
    key = (str(path), colorspace)
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    _IMG_CACHE[key] = img
    return img


def _new_mat(name):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (550, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def _add_world_box_tex(nt, pbr_stem, scale=0.35, colorspace="sRGB"):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    geo.location = (-950, 120)
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    mul.inputs["Scale"].default_value = scale
    mul.location = (-740, 120)
    nt.links.new(geo.outputs["Position"], mul.inputs[0])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(PBR_DIR / f"{pbr_stem}.jpg", colorspace=colorspace)
    tex.projection = "BOX"
    tex.projection_blend = 0.25
    tex.location = (-500, 160)
    nt.links.new(mul.outputs["Vector"], tex.inputs["Vector"])
    return geo, tex


def _mix_rgba(nt, blend="MIX", fac=0.5, clamp=True):
    """Blender 4.5 safe RGBA ShaderNodeMix accessor (inputs[0]=Fac, [6]=A, [7]=B, outputs[2]=Result)."""
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    m.clamp_result = clamp
    m.inputs[0].default_value = fac
    return m, m.inputs[0], m.inputs[6], m.inputs[7], m.outputs[2]


def _add_weathering(nt, geo, base_color_socket, base_rough=0.68, bump_strength=0.14,
                    rain_darken=0.92, base_darken=0.86, bump_scale=2.2):
    """Adds subtle Shuimu-Tsinghua style world-space rain variation, plinth darkening, and micro-relief."""
    v_mul = nt.nodes.new("ShaderNodeVectorMath")
    v_mul.operation = "MULTIPLY"
    v_mul.inputs[1].default_value = (1.4, 1.4, 0.25)
    nt.links.new(geo.outputs["Position"], v_mul.inputs[0])

    rain_n = nt.nodes.new("ShaderNodeTexNoise")
    rain_n.inputs["Scale"].default_value = 0.85
    rain_n.inputs["Detail"].default_value = 4.0
    rain_n.inputs["Roughness"].default_value = 0.58
    nt.links.new(v_mul.outputs["Vector"], rain_n.inputs["Vector"])

    rain_map = nt.nodes.new("ShaderNodeMapRange")
    rain_map.inputs["From Min"].default_value = 0.25
    rain_map.inputs["From Max"].default_value = 0.75
    rain_map.inputs["To Min"].default_value = rain_darken
    rain_map.inputs["To Max"].default_value = 1.03
    nt.links.new(rain_n.outputs["Fac"], rain_map.inputs["Value"])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
    z_map = nt.nodes.new("ShaderNodeMapRange")
    z_map.inputs["From Min"].default_value = 0.0
    z_map.inputs["From Max"].default_value = 1.5
    z_map.inputs["To Min"].default_value = base_darken
    z_map.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], z_map.inputs["Value"])

    comb_f = nt.nodes.new("ShaderNodeMath")
    comb_f.operation = "MULTIPLY"
    nt.links.new(rain_map.outputs["Result"], comb_f.inputs[0])
    nt.links.new(z_map.outputs["Result"], comb_f.inputs[1])

    comb_col = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(comb_f.outputs["Value"], comb_col.inputs["Red"])
    nt.links.new(comb_f.outputs["Value"], comb_col.inputs["Green"])
    nt.links.new(comb_f.outputs["Value"], comb_col.inputs["Blue"])

    _, _, a_in, b_in, col_out = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(base_color_socket, a_in)
    nt.links.new(comb_col.outputs["Color"], b_in)

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.25
    r_map.inputs["From Max"].default_value = 0.75
    r_map.inputs["To Min"].default_value = max(0.18, base_rough - 0.10)
    r_map.inputs["To Max"].default_value = min(0.98, base_rough + 0.10)
    nt.links.new(rain_n.outputs["Fac"], r_map.inputs["Value"])

    micro = nt.nodes.new("ShaderNodeTexNoise")
    micro.inputs["Scale"].default_value = bump_scale * 6.5
    micro.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], micro.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(micro.outputs["Fac"], bump.inputs["Height"])

    return col_out, r_map.outputs["Result"], bump.outputs["Normal"]


def _make_weathered_stone(name, pbr_stem, tint, scale=0.28, rough=0.72, bump=0.14, rain=0.92, base_dark=0.86, spec=0.28, tex_strength=0.45):
    m, nt, bsdf, _ = _new_mat(name)
    geo, tex = _add_world_box_tex(nt, pbr_stem, scale=scale)
    # Blend clean architectural tint with subtle PBR texture luminance variation (no muddy camo!)
    _, _, a_in, b_in, tint_out = _mix_rgba(nt, "MULTIPLY", tex_strength)
    a_in.default_value = (*tint, 1.0)
    nt.links.new(tex.outputs["Color"], b_in)

    col, rgh, nor = _add_weathering(nt, geo, tint_out, rough, bump, rain, base_dark)
    nt.links.new(col, bsdf.inputs["Base Color"])
    nt.links.new(rgh, bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = spec
    nt.links.new(nor, bsdf.inputs["Normal"])
    return m


def _make_metal(name, color, rough=0.34, metal=0.85, bump=0.05):
    m, nt, bsdf, _ = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 18.0
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["To Min"].default_value = max(0.08, rough - 0.1)
    rm.inputs["To Max"].default_value = min(0.85, rough + 0.1)
    nt.links.new(n.outputs["Fac"], rm.inputs["Value"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = bump
    b.inputs["Distance"].default_value = 0.002
    nt.links.new(n.outputs["Fac"], b.inputs["Height"])
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_foliage(name, col_a, col_b, translucent=0.32, rough=0.52):
    """Cycles backlit translucent botanical leaf shader (Shuimu-Tsinghua secret!)."""
    m, nt, bsdf, out = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.2
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMath")
    mix_f.operation = "MULTIPLY_ADD"
    mix_f.inputs[1].default_value = 0.55
    nt.links.new(oinfo.outputs["Random"], mix_f.inputs[0])
    nt.links.new(n.outputs["Fac"], mix_f.inputs[2])

    _, fac_in, a_in, b_in, col_out = _mix_rgba(nt, "MIX", 0.5)
    a_in.default_value = (*col_a, 1.0)
    b_in.default_value = (*col_b, 1.0)
    nt.links.new(mix_f.outputs["Value"], fac_in)

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.32

    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(col_out, tr.inputs["Color"])
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = translucent
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return m


def make_image_material(name, img_path: Path, roughness=0.45, emission=0.0, metallic=0.05):
    m, nt, bsdf, _ = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(img_path, "sRGB")
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission > 0.0:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    return m


def build_material_library():
    mats = {}

    # 1. Xiangyang No.4 High School Architectural Materials (bright modern sandstone & terracotta matched to real photos!)
    mats["granite_warm"] = _make_weathered_stone("granite_warm", "granite_tile_04_albedo", (0.78, 0.72, 0.62), scale=0.26, rough=0.68, bump=0.12, rain=0.93, base_dark=0.88, spec=0.26, tex_strength=0.38)
    mats["granite_grey"] = _make_weathered_stone("granite_grey", "concrete_wall_004_albedo", (0.56, 0.57, 0.58), scale=0.30, rough=0.72, bump=0.14, rain=0.92, base_dark=0.86, spec=0.24, tex_strength=0.40)
    mats["stucco_cream"] = _make_weathered_stone("stucco_cream", "white_rough_plaster_albedo", (0.88, 0.82, 0.71), scale=0.26, rough=0.78, bump=0.09, rain=0.94, base_dark=0.90, spec=0.22, tex_strength=0.28)
    mats["terracotta_red"] = _make_weathered_stone("terracotta_red", "dirty_concrete_albedo", (0.58, 0.17, 0.12), scale=0.35, rough=0.72, bump=0.16, rain=0.92, base_dark=0.88, spec=0.25, tex_strength=0.32)
    mats["white_marble"] = _make_weathered_stone("white_marble", "marble_rock_01_albedo", (0.93, 0.91, 0.88), scale=0.42, rough=0.42, bump=0.05, rain=0.96, base_dark=0.92, spec=0.38, tex_strength=0.16)
    mats["dark_roof"] = _make_weathered_stone("dark_roof", "rough_concrete_albedo", (0.18, 0.20, 0.23), scale=0.25, rough=0.82, bump=0.16, rain=0.90, base_dark=0.88, spec=0.20, tex_strength=0.40)

    # 2. Shuiyunshu Phase 3 Materials (clean champagne-khaki stone paint & warm brick piers!)
    mats["stucco_khaki"] = _make_weathered_stone("stucco_khaki", "white_rough_plaster_albedo", (0.78, 0.71, 0.59), scale=0.26, rough=0.76, bump=0.10, rain=0.94, base_dark=0.90, spec=0.22, tex_strength=0.28)
    mats["stone_base_tan"] = _make_weathered_stone("stone_base_tan", "granite_tile_04_albedo", (0.56, 0.48, 0.38), scale=0.28, rough=0.68, bump=0.14, rain=0.92, base_dark=0.88, spec=0.26, tex_strength=0.38)
    mats["red_brick"] = _make_weathered_stone("red_brick", "dirty_concrete_albedo", (0.52, 0.22, 0.14), scale=0.45, rough=0.78, bump=0.24, rain=0.90, base_dark=0.85, spec=0.22, tex_strength=0.42)

    # Clean interior classroom materials (zero outdoor weathering!)
    m_ip, _, bsdf, _ = _new_mat("interior_plaster_white")
    bsdf.inputs["Base Color"].default_value = (0.91, 0.90, 0.86, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.84
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    mats["interior_plaster_white"] = m_ip

    m_bb, _, bsdf, _ = _new_mat("classroom_blackboard")
    bsdf.inputs["Base Color"].default_value = (0.03, 0.11, 0.06, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    bsdf.inputs["Specular IOR Level"].default_value = 0.18
    mats["classroom_blackboard"] = m_bb

    mats["classroom_desk_wood"] = _make_weathered_stone("classroom_desk_wood", "wood_table_worn_albedo", (0.64, 0.45, 0.24), scale=1.2, rough=0.52, bump=0.06, rain=0.98, base_dark=0.98, spec=0.32, tex_strength=0.25)

    # 3. Metals & Trim
    mats["dark_metal"] = _make_metal("dark_metal", (0.14, 0.15, 0.17), rough=0.38, metal=0.82)
    mats["bronze_metal"] = _make_metal("bronze_metal", (0.26, 0.20, 0.15), rough=0.36, metal=0.80)
    mats["gold_metal"] = _make_metal("gold_metal", (0.88, 0.68, 0.24), rough=0.24, metal=0.95, bump=0.02)
    mats["steel_brushed"] = _make_metal("steel_brushed", (0.72, 0.75, 0.78), rough=0.30, metal=0.90)
    mats["ac_white"] = _make_metal("ac_white", (0.80, 0.81, 0.82), rough=0.48, metal=0.20)

    # 4. Physical Architectural Glass (sky-reflective outside + shadow-transparent so sunlight enters classrooms!)
    m_glass, nt, bsdf, out = _new_mat("arch_glass")
    bsdf.inputs["Base Color"].default_value = (0.12, 0.22, 0.30, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Coat Weight"].default_value = 0.85
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    tr_g = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_g.inputs["Color"].default_value = (0.76, 0.84, 0.90, 1.0)
    fres = nt.nodes.new("ShaderNodeFresnel")
    fres.inputs["IOR"].default_value = 1.48
    mix_g = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs["Fac"], mix_g.inputs["Fac"])
    nt.links.new(tr_g.outputs["BSDF"], mix_g.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_g.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr_sun = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_sun.inputs["Color"].default_value = (0.94, 0.96, 0.98, 1.0)
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_g.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(tr_sun.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    mats["arch_glass"] = m_glass

    m_int_dark, _, bsdf, _ = _new_mat("dark_interior")
    bsdf.inputs["Base Color"].default_value = (0.09, 0.10, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    mats["dark_interior"] = m_int_dark

    m_int_warm, nt, bsdf, _ = _new_mat("warm_interior_lit")
    bsdf.inputs["Base Color"].default_value = (0.98, 0.84, 0.56, 1.0)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.74, 0.36, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 3.8
    mats["warm_interior_lit"] = m_int_warm

    m_lamp, _, bsdf, _ = _new_mat("lamp_warm")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.94, 0.78, 1.0)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.84, 0.54, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 8.5
    mats["lamp_warm"] = m_lamp

    # 5. Ground: Matte Realistic Asphalt, Granite Plaza Pavers, Sidewalks, Rich Multi-Scale Organic Lawn!
    m_asp, nt, bsdf, _ = _new_mat("asphalt_worn")
    geo, tex = _add_world_box_tex(nt, "worn_asphalt_albedo", scale=0.22)
    n_wear = nt.nodes.new("ShaderNodeTexNoise")
    n_wear.inputs["Scale"].default_value = 0.16
    n_wear.inputs["Detail"].default_value = 5.0
    nt.links.new(geo.outputs["Position"], n_wear.inputs["Vector"])
    _, _, a_in, b_in, asp_col = _mix_rgba(nt, "MULTIPLY", 0.55)
    a_in.default_value = (0.14, 0.145, 0.155, 1.0)
    nt.links.new(tex.outputs["Color"], b_in)
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = 0.3
    rm.inputs["From Max"].default_value = 0.7
    rm.inputs["To Min"].default_value = 0.72
    rm.inputs["To Max"].default_value = 0.92
    nt.links.new(n_wear.outputs["Fac"], rm.inputs["Value"])
    b_asp = nt.nodes.new("ShaderNodeBump")
    b_asp.inputs["Strength"].default_value = 0.28
    b_asp.inputs["Distance"].default_value = 0.005
    nt.links.new(tex.outputs["Color"], b_asp.inputs["Height"])
    nt.links.new(asp_col, bsdf.inputs["Base Color"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(b_asp.outputs["Normal"], bsdf.inputs["Normal"])
    mats["asphalt_worn"] = m_asp

    mats["paver_plaza"] = _make_weathered_stone("paver_plaza", "granite_tile_04_albedo", (0.70, 0.68, 0.64), scale=0.58, rough=0.80, bump=0.22, rain=0.90, base_dark=0.96, spec=0.22, tex_strength=0.68)
    mats["paver_dark"] = _make_weathered_stone("paver_dark", "granite_tile_04_albedo", (0.28, 0.30, 0.32), scale=0.58, rough=0.76, bump=0.22, rain=0.90, base_dark=0.96, spec=0.24, tex_strength=0.68)
    mats["concrete_sidewalk"] = _make_weathered_stone("concrete_sidewalk", "concrete_floor_worn_02_albedo", (0.68, 0.66, 0.63), scale=0.45, rough=0.84, bump=0.20, rain=0.90, base_dark=0.96, spec=0.20, tex_strength=0.62)
    mats["tactile_yellow"] = _make_weathered_stone("tactile_yellow", "concrete_floor_worn_02_albedo", (0.82, 0.64, 0.14), scale=0.5, rough=0.78, bump=0.22, rain=0.94, base_dark=0.96, spec=0.22, tex_strength=0.30)

    # Rich multi-scale organic sunlit lawn grass (with Blender 4.5 safe RGBA sockets & high micro-bump!)
    m_lawn, nt, bsdf, _ = _new_mat("lawn_grass")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_big = nt.nodes.new("ShaderNodeTexNoise")
    n_big.inputs["Scale"].default_value = 0.06
    n_big.inputs["Detail"].default_value = 6.0
    n_big.inputs["Roughness"].default_value = 0.68
    nt.links.new(geo.outputs["Position"], n_big.inputs["Vector"])
    big_map = nt.nodes.new("ShaderNodeMapRange")
    big_map.inputs["From Min"].default_value = 0.34
    big_map.inputs["From Max"].default_value = 0.66
    nt.links.new(n_big.outputs["Fac"], big_map.inputs["Value"])

    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.inputs["Scale"].default_value = 1.4
    n_med.inputs["Detail"].default_value = 8.0
    n_med.inputs["Roughness"].default_value = 0.75
    nt.links.new(geo.outputs["Position"], n_med.inputs["Vector"])
    med_map = nt.nodes.new("ShaderNodeMapRange")
    med_map.inputs["From Min"].default_value = 0.32
    med_map.inputs["From Max"].default_value = 0.68
    nt.links.new(n_med.outputs["Fac"], med_map.inputs["Value"])

    n_blades = nt.nodes.new("ShaderNodeTexNoise")
    n_blades.inputs["Scale"].default_value = 28.0
    n_blades.inputs["Detail"].default_value = 10.0
    n_blades.inputs["Roughness"].default_value = 0.80
    nt.links.new(geo.outputs["Position"], n_blades.inputs["Vector"])

    _, f1, a1, b1, c1 = _mix_rgba(nt, "MIX", 0.5)
    a1.default_value = (0.065, 0.145, 0.032, 1.0)   # rich deep emerald grass
    b1.default_value = (0.165, 0.255, 0.052, 1.0)   # sunlit olive-green grass
    nt.links.new(big_map.outputs["Result"], f1)

    _, f2, a2, b2, c2 = _mix_rgba(nt, "MIX", 0.35)
    nt.links.new(c1, a2)
    b2.default_value = (0.11, 0.17, 0.04, 1.0)
    nt.links.new(med_map.outputs["Result"], f2)

    b_gr = nt.nodes.new("ShaderNodeBump")
    b_gr.inputs["Strength"].default_value = 0.55
    b_gr.inputs["Distance"].default_value = 0.035
    nt.links.new(n_blades.outputs["Fac"], b_gr.inputs["Height"])
    nt.links.new(c2, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.94
    bsdf.inputs["Specular IOR Level"].default_value = 0.14
    nt.links.new(b_gr.outputs["Normal"], bsdf.inputs["Normal"])
    mats["lawn_grass"] = m_lawn

    mats["track_red"] = _make_weathered_stone("track_red", "rough_concrete_albedo", (0.58, 0.16, 0.12), scale=0.45, rough=0.86, bump=0.16, rain=0.94, base_dark=0.96, spec=0.18, tex_strength=0.25)
    mats["soccer_turf"] = _make_weathered_stone("soccer_turf", "rough_concrete_albedo", (0.09, 0.26, 0.07), scale=0.5, rough=0.90, bump=0.22, rain=0.94, base_dark=0.96, spec=0.16, tex_strength=0.28)
    mats["court_blue"] = _make_weathered_stone("court_blue", "rough_concrete_albedo", (0.11, 0.27, 0.44), scale=0.45, rough=0.82, bump=0.12, rain=0.94, base_dark=0.96, spec=0.20, tex_strength=0.22)
    mats["road_white"] = _make_weathered_stone("road_white", "rough_concrete_albedo", (0.90, 0.90, 0.88), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)
    mats["road_yellow"] = _make_weathered_stone("road_yellow", "rough_concrete_albedo", (0.88, 0.64, 0.08), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)

    # 6. Physical Cycles Reflective Lake Water (with dual-scale wind ripples!)
    m_wat, nt, bsdf, _ = _new_mat("water_lake")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    w1 = nt.nodes.new("ShaderNodeTexNoise")
    w1.inputs["Scale"].default_value = 1.6
    w1.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], w1.inputs["Vector"])
    w2 = nt.nodes.new("ShaderNodeTexNoise")
    w2.inputs["Scale"].default_value = 6.5
    w2.inputs["Detail"].default_value = 3.0
    nt.links.new(geo.outputs["Position"], w2.inputs["Vector"])
    wsum = nt.nodes.new("ShaderNodeMath")
    wsum.operation = "MULTIPLY_ADD"
    wsum.inputs[1].default_value = 0.65
    nt.links.new(w1.outputs["Fac"], wsum.inputs[0])
    nt.links.new(w2.outputs["Fac"], wsum.inputs[2])
    wb = nt.nodes.new("ShaderNodeBump")
    wb.inputs["Strength"].default_value = 0.055
    wb.inputs["Distance"].default_value = 0.012
    nt.links.new(wsum.outputs["Value"], wb.inputs["Height"])
    bsdf.inputs["Base Color"].default_value = (0.025, 0.075, 0.085, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.035
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.75
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(wb.outputs["Normal"], bsdf.inputs["Normal"])
    mats["water_lake"] = m_wat

    # 7. Wood, Bark & Backlit Translucent Botanical Foliage
    mats["wood_slat"] = _make_weathered_stone("wood_slat", "wood_table_worn_albedo", (0.58, 0.34, 0.16), scale=0.6, rough=0.58, bump=0.15, rain=0.90, base_dark=0.92)
    mats["bark_dark"] = _make_weathered_stone("bark_dark", "rock_surface_albedo", (0.26, 0.20, 0.15), scale=1.2, rough=0.90, bump=0.35, rain=0.88, base_dark=0.82)
    mats["leaf_camphor"] = _make_foliage("leaf_camphor", (0.08, 0.21, 0.06), (0.19, 0.34, 0.10), translucent=0.32)
    mats["leaf_sakura"] = _make_foliage("leaf_sakura", (0.86, 0.56, 0.66), (0.98, 0.84, 0.89), translucent=0.45, rough=0.46)
    mats["leaf_ginkgo"] = _make_foliage("leaf_ginkgo", (0.72, 0.52, 0.06), (0.94, 0.76, 0.14), translucent=0.42, rough=0.48)
    mats["leaf_maple"] = _make_foliage("leaf_maple", (0.42, 0.06, 0.04), (0.72, 0.16, 0.07), translucent=0.38, rough=0.48)
    mats["leaf_pine"] = _make_foliage("leaf_pine", (0.05, 0.15, 0.07), (0.11, 0.24, 0.11), translucent=0.22, rough=0.58)
    mats["leaf_shrub"] = _make_foliage("leaf_shrub", (0.09, 0.22, 0.07), (0.17, 0.31, 0.10), translucent=0.26, rough=0.56)

    # 8. Pre-generated 2K Signage, Banners & Book Pages
    for png in sorted(SIGNS_DIR.glob("*.png")):
        stem = png.stem
        is_lit = stem.startswith("shop_") or stem in ("bus_stop", "shuiyunshu_gate_plaque")
        mats[f"sign_{stem}"] = make_image_material(
            f"sign_{stem}", png, roughness=0.42 if is_lit else 0.62,
            emission=1.4 if is_lit else 0.0, metallic=0.12 if "plaque" in stem else 0.02
        )

    return mats
