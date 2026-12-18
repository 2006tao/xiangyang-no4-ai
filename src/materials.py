"""Photorealistic Cycles PBR Material Library v2 — Real 2K Poly Haven Diff+Rough+Normal Maps,
Dynamic Rain/Wet-Puddle Reflections, Alpha-Cutout Multi-Leaf Botanical Shaders, and
Corridor / Night Architectural Lighting Shaders."""
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
PBR_DIR = ROOT / "assets" / "pbr"
PBR_HQ = ROOT / "assets" / "pbr_hq"
SIGNS_DIR = ROOT / "assets" / "signs"
FOL_DIR = ROOT / "assets" / "foliage"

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
    out.location = (950, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def _mix_rgba(nt, blend="MIX", fac=0.5, clamp=True):
    """Blender 4.5 safe RGBA ShaderNodeMix accessor (inputs[0]=Fac, [6]=A, [7]=B, outputs[2]=Result)."""
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    m.clamp_result = clamp
    m.inputs[0].default_value = fac
    return m, m.inputs[0], m.inputs[6], m.inputs[7], m.outputs[2]


def _world_vec(nt, scale=0.35):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    mul.inputs["Scale"].default_value = scale
    nt.links.new(geo.outputs["Position"], mul.inputs[0])
    return geo, mul.outputs["Vector"]


def _box_tex(nt, vec_out, path: Path, colorspace="sRGB"):
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(path, colorspace=colorspace)
    tex.projection = "BOX"
    tex.projection_blend = 0.25
    nt.links.new(vec_out, tex.inputs["Vector"])
    return tex


def _make_hq_pbr(name, stem, tint=(1.0, 1.0, 1.0), tint_fac=0.35, scale=0.32,
                 rough_bias=0.0, nor_strength=0.85, spec=0.32, wet_capable=False):
    """Full 3-channel (Diffuse + Roughness + OpenGL Normal Map) CC0 2K Poly Haven material
    with optional procedural rain-puddle wetness controlled by Weather_Wetness node."""
    m, nt, bsdf, _ = _new_mat(name)
    geo, vec = _world_vec(nt, scale=scale)
    diff_p = PBR_HQ / f"{stem}_diff.jpg"
    rough_p = PBR_HQ / f"{stem}_rough.jpg"
    nor_p = PBR_HQ / f"{stem}_nor.jpg"

    tex_d = _box_tex(nt, vec, diff_p, "sRGB")
    if tint_fac > 0.0:
        _, _, a_in, b_in, col_out = _mix_rgba(nt, "MULTIPLY", tint_fac)
        nt.links.new(tex_d.outputs["Color"], a_in)
        b_in.default_value = (*tint, 1.0)
    else:
        col_out = tex_d.outputs["Color"]

    # Macro ground/surface variation so large areas never look repetitive!
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.055
    n_mac.inputs["Detail"].default_value = 5.0
    nt.links.new(geo.outputs["Position"], n_mac.inputs["Vector"])
    mac_r = nt.nodes.new("ShaderNodeMapRange")
    mac_r.inputs["From Min"].default_value = 0.30
    mac_r.inputs["From Max"].default_value = 0.70
    mac_r.inputs["To Min"].default_value = 0.82
    mac_r.inputs["To Max"].default_value = 1.12
    nt.links.new(n_mac.outputs["Fac"], mac_r.inputs["Value"])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.links.new(mac_r.outputs["Result"], comb.inputs[ch])
    _, _, a2, b2, final_col = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(col_out, a2)
    nt.links.new(comb.outputs["Color"], b2)

    # Roughness channel
    if rough_p.exists():
        tex_r = _box_tex(nt, vec, rough_p, "Non-Color")
        r_add = nt.nodes.new("ShaderNodeMath")
        r_add.operation = "ADD"
        r_add.use_clamp = True
        r_add.inputs[1].default_value = rough_bias
        nt.links.new(tex_r.outputs["Color"], r_add.inputs[0])
        r_out = r_add.outputs["Value"]
    else:
        r_val = nt.nodes.new("ShaderNodeValue")
        r_val.outputs[0].default_value = max(0.2, 0.75 + rough_bias)
        r_out = r_val.outputs[0]

    # Normal map channel
    nor_out = None
    if nor_p.exists():
        tex_n = _box_tex(nt, vec, nor_p, "Non-Color")
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nor_strength
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nor_out = nmap.outputs["Normal"]

    if wet_capable:
        # Procedural rain-puddle mask (organic pooled patches + darker wet albedo + mirror roughness!)
        wet_val = nt.nodes.new("ShaderNodeValue")
        wet_val.name = "Wetness_Amount"
        wet_val.outputs[0].default_value = 0.0

        n_pud = nt.nodes.new("ShaderNodeTexNoise")
        n_pud.inputs["Scale"].default_value = 0.14
        n_pud.inputs["Detail"].default_value = 5.0
        n_pud.inputs["Roughness"].default_value = 0.55
        nt.links.new(geo.outputs["Position"], n_pud.inputs["Vector"])

        pud_mask = nt.nodes.new("ShaderNodeMapRange")
        pud_mask.inputs["From Min"].default_value = 0.42
        pud_mask.inputs["From Max"].default_value = 0.62
        nt.links.new(n_pud.outputs["Fac"], pud_mask.inputs["Value"])

        eff_wet = nt.nodes.new("ShaderNodeMath")
        eff_wet.operation = "MULTIPLY"
        nt.links.new(wet_val.outputs[0], eff_wet.inputs[0])
        nt.links.new(pud_mask.outputs["Result"], eff_wet.inputs[1])

        # Wet darkening (wet stone/asphalt gets ~38% darker!)
        _, w_fac, wa, wb, wet_col = _mix_rgba(nt, "MULTIPLY", 0.0)
        nt.links.new(eff_wet.outputs["Value"], w_fac)
        nt.links.new(final_col, wa)
        wb.default_value = (0.58, 0.60, 0.63, 1.0)
        final_col = wet_col

        # Wet mirror roughness (puddles drop roughness to 0.04!)
        r_mix = nt.nodes.new("ShaderNodeMix")
        r_mix.data_type = "FLOAT"
        nt.links.new(eff_wet.outputs["Value"], r_mix.inputs[0])
        nt.links.new(r_out, r_mix.inputs[2])
        r_mix.inputs[3].default_value = 0.045
        r_out = r_mix.outputs[0]

    nt.links.new(final_col, bsdf.inputs["Base Color"])
    nt.links.new(r_out, bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if nor_out is not None:
        nt.links.new(nor_out, bsdf.inputs["Normal"])
    return m


def _make_weathered_stone(name, pbr_stem, tint, scale=0.28, rough=0.72, bump=0.14, rain=0.92, base_dark=0.86, spec=0.28, tex_strength=0.42):
    m, nt, bsdf, _ = _new_mat(name)
    geo, vec = _world_vec(nt, scale=scale)
    tex = _box_tex(nt, vec, PBR_DIR / f"{pbr_stem}.jpg", "sRGB")
    _, _, a_in, b_in, tint_out = _mix_rgba(nt, "MULTIPLY", tex_strength)
    a_in.default_value = (*tint, 1.0)
    nt.links.new(tex.outputs["Color"], b_in)

    # Subtle vertical rain + plinth splash variation
    v_mul = nt.nodes.new("ShaderNodeVectorMath")
    v_mul.operation = "MULTIPLY"
    v_mul.inputs[1].default_value = (1.4, 1.4, 0.25)
    nt.links.new(geo.outputs["Position"], v_mul.inputs[0])
    rain_n = nt.nodes.new("ShaderNodeTexNoise")
    rain_n.inputs["Scale"].default_value = 0.85
    rain_n.inputs["Detail"].default_value = 4.0
    nt.links.new(v_mul.outputs["Vector"], rain_n.inputs["Vector"])
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = 0.25
    rm.inputs["From Max"].default_value = 0.75
    rm.inputs["To Min"].default_value = rain
    rm.inputs["To Max"].default_value = 1.03
    nt.links.new(rain_n.outputs["Fac"], rm.inputs["Value"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
    zm = nt.nodes.new("ShaderNodeMapRange")
    zm.inputs["From Min"].default_value = 0.0
    zm.inputs["From Max"].default_value = 1.4
    zm.inputs["To Min"].default_value = base_dark
    zm.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], zm.inputs["Value"])
    cf = nt.nodes.new("ShaderNodeMath")
    cf.operation = "MULTIPLY"
    nt.links.new(rm.outputs["Result"], cf.inputs[0])
    nt.links.new(zm.outputs["Result"], cf.inputs[1])
    cc = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.links.new(cf.outputs["Value"], cc.inputs[ch])
    _, _, a2, b2, col_out = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(tint_out, a2)
    nt.links.new(cc.outputs["Color"], b2)

    micro = nt.nodes.new("ShaderNodeTexNoise")
    micro.inputs["Scale"].default_value = 14.0
    micro.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], micro.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    bp.inputs["Distance"].default_value = 0.008
    nt.links.new(micro.outputs["Fac"], bp.inputs["Height"])

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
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


def _make_foliage(name, col_a, col_b, translucent=0.32, rough=0.50):
    m, nt, bsdf, out = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.2
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
    mf = nt.nodes.new("ShaderNodeMath")
    mf.operation = "MULTIPLY_ADD"
    mf.inputs[1].default_value = 0.55
    nt.links.new(oinfo.outputs["Random"], mf.inputs[0])
    nt.links.new(n.outputs["Fac"], mf.inputs[2])
    _, fac_in, a_in, b_in, col_out = _mix_rgba(nt, "MIX", 0.5)
    a_in.default_value = (*col_a, 1.0)
    b_in.default_value = (*col_b, 1.0)
    nt.links.new(mf.outputs["Value"], fac_in)
    nt.links.new(col_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.28
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(col_out, tr.inputs["Color"])
    msh = nt.nodes.new("ShaderNodeMixShader")
    msh.inputs["Fac"].default_value = translucent
    nt.links.new(bsdf.outputs["BSDF"], msh.inputs[1])
    nt.links.new(tr.outputs["BSDF"], msh.inputs[2])
    nt.links.new(msh.outputs["Shader"], out.inputs["Surface"])
    return m


def _make_alpha_foliage(name, png_name, translucent=0.36, rough=0.46, tint_var=0.14):
    """Alpha-cutout multi-leaf botanical branch / grass tuft shader with backlit translucency!"""
    m, nt, bsdf, out = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(FOL_DIR / png_name, "sRGB")
    tex.extension = "CLIP"

    # Subtle per-tree/per-clump organic color richness variation
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    hue = nt.nodes.new("ShaderNodeHueSaturation")
    hue.inputs["Hue"].default_value = 0.5
    val_map = nt.nodes.new("ShaderNodeMapRange")
    val_map.inputs["To Min"].default_value = 1.0 - tint_var
    val_map.inputs["To Max"].default_value = 1.0 + tint_var
    nt.links.new(oinfo.outputs["Random"], val_map.inputs["Value"])
    nt.links.new(val_map.outputs["Result"], hue.inputs["Value"])
    nt.links.new(tex.outputs["Color"], hue.inputs["Color"])

    nt.links.new(hue.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.28

    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(hue.outputs["Color"], tr.inputs["Color"])
    leaf_sh = nt.nodes.new("ShaderNodeMixShader")
    leaf_sh.inputs["Fac"].default_value = translucent
    nt.links.new(bsdf.outputs["BSDF"], leaf_sh.inputs[1])
    nt.links.new(tr.outputs["BSDF"], leaf_sh.inputs[2])

    # Clean alpha cutout (ShaderNodeBsdfTransparent where alpha == 0)
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    cut = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Alpha"], cut.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], cut.inputs[1])
    nt.links.new(leaf_sh.outputs["Shader"], cut.inputs[2])
    nt.links.new(cut.outputs["Shader"], out.inputs["Surface"])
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

    # 1. Architectural Stone, Sandstone, Granite & Brick (upgraded with 2K Poly Haven Normal+Roughness maps!)
    mats["granite_warm"] = _make_hq_pbr("granite_warm", "stone_tiles_02", tint=(0.94, 0.88, 0.78), tint_fac=0.55, scale=0.35, rough_bias=0.10, nor_strength=0.65, spec=0.28)
    mats["granite_grey"] = _make_hq_pbr("granite_grey", "stone_tiles_02", tint=(0.78, 0.81, 0.84), tint_fac=0.65, scale=0.42, rough_bias=0.12, nor_strength=0.55, spec=0.26)
    mats["stucco_cream"] = _make_weathered_stone("stucco_cream", "white_rough_plaster_albedo", (0.89, 0.83, 0.72), scale=0.28, rough=0.78, bump=0.12, rain=0.94, base_dark=0.90, spec=0.22, tex_strength=0.32)
    mats["terracotta_red"] = _make_hq_pbr("terracotta_red", "red_brick_03", tint=(0.95, 0.62, 0.52), tint_fac=0.45, scale=0.55, rough_bias=0.08, nor_strength=0.85, spec=0.24)
    mats["white_marble"] = _make_weathered_stone("white_marble", "marble_rock_01_albedo", (0.93, 0.91, 0.88), scale=0.42, rough=0.42, bump=0.05, rain=0.96, base_dark=0.92, spec=0.38, tex_strength=0.16)
    mats["dark_roof"] = _make_weathered_stone("dark_roof", "rough_concrete_albedo", (0.18, 0.20, 0.23), scale=0.25, rough=0.82, bump=0.16, rain=0.90, base_dark=0.88, spec=0.20, tex_strength=0.40)

    # Shuiyunshu Phase 3 Materials
    mats["stucco_khaki"] = _make_weathered_stone("stucco_khaki", "white_rough_plaster_albedo", (0.79, 0.72, 0.60), scale=0.26, rough=0.76, bump=0.11, rain=0.94, base_dark=0.90, spec=0.22, tex_strength=0.30)
    mats["stone_base_tan"] = _make_hq_pbr("stone_base_tan", "stone_tiles_02", tint=(0.72, 0.63, 0.52), tint_fac=0.65, scale=0.34, rough_bias=0.08, nor_strength=0.75, spec=0.28)
    mats["red_brick"] = _make_hq_pbr("red_brick", "red_brick_03", tint=(0.92, 0.68, 0.56), tint_fac=0.35, scale=0.60, rough_bias=0.10, nor_strength=0.95, spec=0.22)

    # Interior classroom & corridor accents
    m_ip, _, bsdf, _ = _new_mat("interior_plaster_white")
    bsdf.inputs["Base Color"].default_value = (0.92, 0.91, 0.87, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82
    mats["interior_plaster_white"] = m_ip

    m_bb, _, bsdf, _ = _new_mat("classroom_blackboard")
    bsdf.inputs["Base Color"].default_value = (0.03, 0.11, 0.06, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    mats["classroom_blackboard"] = m_bb

    mats["classroom_desk_wood"] = _make_weathered_stone("classroom_desk_wood", "wood_table_worn_albedo", (0.64, 0.45, 0.24), scale=1.2, rough=0.52, bump=0.06, rain=0.98, base_dark=0.98, spec=0.32, tex_strength=0.25)

    m_lock, _, bsdf, _ = _new_mat("locker_orange")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.36, 0.14, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Metallic"].default_value = 0.25
    mats["locker_orange"] = m_lock

    # 3. Metals & Trim
    mats["dark_metal"] = _make_metal("dark_metal", (0.14, 0.15, 0.17), rough=0.36, metal=0.82)
    mats["bronze_metal"] = _make_metal("bronze_metal", (0.26, 0.20, 0.15), rough=0.34, metal=0.80)
    mats["gold_metal"] = _make_metal("gold_metal", (0.88, 0.68, 0.24), rough=0.24, metal=0.95, bump=0.02)
    mats["steel_brushed"] = _make_metal("steel_brushed", (0.74, 0.77, 0.80), rough=0.26, metal=0.92)
    mats["ac_white"] = _make_metal("ac_white", (0.80, 0.81, 0.82), rough=0.48, metal=0.20)
    mats["crimson_metal"] = _make_metal("crimson_metal", (0.62, 0.08, 0.08), rough=0.28, metal=0.55)

    # 4. Physical Glass & Dynamic Evening Lighting Shaders
    m_glass, nt, bsdf, out = _new_mat("arch_glass")
    bsdf.inputs["Base Color"].default_value = (0.12, 0.22, 0.30, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Coat Weight"].default_value = 0.90
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    tr_g = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_g.inputs["Color"].default_value = (0.78, 0.86, 0.92, 1.0)
    fres = nt.nodes.new("ShaderNodeFresnel")
    fres.inputs["IOR"].default_value = 1.48
    mix_g = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs["Fac"], mix_g.inputs["Fac"])
    nt.links.new(tr_g.outputs["BSDF"], mix_g.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_g.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr_sun = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_sun.inputs["Color"].default_value = (0.95, 0.97, 0.99, 1.0)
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

    for mname, col, em_col, em_str in (
        ("warm_interior_lit", (0.98, 0.84, 0.56), (1.0, 0.72, 0.34), 4.0),
        ("lamp_warm",         (1.0, 0.94, 0.78),  (1.0, 0.82, 0.50), 9.0),
        ("corridor_led_warm", (1.0, 0.93, 0.78),  (1.0, 0.80, 0.48), 6.5),
        ("lakeside_led_gold", (1.0, 0.82, 0.36),  (1.0, 0.74, 0.24), 0.0),
    ):
        mm, _, bsdf, _ = _new_mat(mname)
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Emission Color"].default_value = (*em_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_str
        mats[mname] = mm

    # 5. Ground Surfaces — Real 2K Poly Haven Diff+Rough+Normal + Wet Rain Puddles!
    mats["asphalt_worn"] = _make_hq_pbr("asphalt_worn", "asphalt_04", tint=(0.68, 0.70, 0.73), tint_fac=0.55, scale=0.28, rough_bias=0.14, nor_strength=0.90, spec=0.26, wet_capable=True)
    mats["paver_plaza"] = _make_hq_pbr("paver_plaza", "stone_tiles_02", tint=(0.88, 0.86, 0.82), tint_fac=0.45, scale=0.45, rough_bias=0.12, nor_strength=0.80, spec=0.28, wet_capable=True)
    mats["paver_dark"] = _make_hq_pbr("paver_dark", "stone_tiles_02", tint=(0.40, 0.42, 0.45), tint_fac=0.72, scale=0.48, rough_bias=0.10, nor_strength=0.80, spec=0.30, wet_capable=True)
    mats["concrete_sidewalk"] = _make_hq_pbr("concrete_sidewalk", "concrete_pavers_02", tint=(0.86, 0.85, 0.82), tint_fac=0.40, scale=0.40, rough_bias=0.14, nor_strength=0.78, spec=0.24, wet_capable=True)
    mats["tactile_yellow"] = _make_weathered_stone("tactile_yellow", "concrete_floor_worn_02_albedo", (0.82, 0.64, 0.14), scale=0.5, rough=0.78, bump=0.22, rain=0.94, base_dark=0.96, spec=0.22, tex_strength=0.30)

    # REAL 2K POLY HAVEN LEAFY GRASS LAWN shifted to lush emerald-green campus lawn (keeps 2K blade normals & roughness!)
    mats["lawn_grass"] = _make_hq_pbr("lawn_grass", "leafy_grass", tint=(0.24, 0.62, 0.14), tint_fac=0.82, scale=0.34, rough_bias=0.14, nor_strength=1.20, spec=0.14, wet_capable=False)

    mats["track_red"] = _make_weathered_stone("track_red", "rough_concrete_albedo", (0.58, 0.16, 0.12), scale=0.45, rough=0.86, bump=0.16, rain=0.94, base_dark=0.96, spec=0.18, tex_strength=0.25)
    mats["soccer_turf"] = _make_hq_pbr("soccer_turf", "leafy_grass", tint=(0.45, 0.88, 0.36), tint_fac=0.55, scale=0.45, rough_bias=0.15, nor_strength=0.85, spec=0.16)
    mats["court_blue"] = _make_weathered_stone("court_blue", "rough_concrete_albedo", (0.11, 0.27, 0.44), scale=0.45, rough=0.82, bump=0.12, rain=0.94, base_dark=0.96, spec=0.20, tex_strength=0.22)
    mats["road_white"] = _make_weathered_stone("road_white", "rough_concrete_albedo", (0.90, 0.90, 0.88), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)
    mats["road_yellow"] = _make_weathered_stone("road_yellow", "rough_concrete_albedo", (0.88, 0.64, 0.08), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)

    # 6. Physical Cycles Reflective Lake Water (rich emerald-teal pond like ai_xuehai_corridor_clouds_ref!)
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
    wb.inputs["Strength"].default_value = 0.048
    wb.inputs["Distance"].default_value = 0.012
    nt.links.new(wsum.outputs["Value"], wb.inputs["Height"])
    bsdf.inputs["Base Color"].default_value = (0.025, 0.070, 0.055, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.032
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.80
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(wb.outputs["Normal"], bsdf.inputs["Normal"])
    mats["water_lake"] = m_wat

    # 7. Wood, Real 2K Poly Haven Bark & Alpha-Cutout Multi-Leaf Botanical Foliage!
    mats["wood_slat"] = _make_weathered_stone("wood_slat", "wood_table_worn_albedo", (0.58, 0.34, 0.16), scale=0.6, rough=0.58, bump=0.15, rain=0.90, base_dark=0.92)
    mats["bark_dark"] = _make_hq_pbr("bark_dark", "bark_brown_02", tint=(0.76, 0.72, 0.66), tint_fac=0.35, scale=1.1, rough_bias=0.14, nor_strength=1.15, spec=0.18)
    mats["tree_bark"] = mats["bark_dark"]

    # Classic solid foliage fallback + NEW alpha-cutout multi-leaf botanical branch shaders!
    mats["leaf_camphor"] = _make_foliage("leaf_camphor", (0.06, 0.17, 0.04), (0.16, 0.29, 0.07), translucent=0.34)
    mats["leaf_sakura"] = _make_foliage("leaf_sakura", (0.86, 0.56, 0.66), (0.98, 0.84, 0.89), translucent=0.45, rough=0.46)
    mats["leaf_ginkgo"] = _make_foliage("leaf_ginkgo", (0.72, 0.52, 0.06), (0.94, 0.76, 0.14), translucent=0.42, rough=0.48)
    mats["leaf_magnolia"] = _make_foliage("leaf_magnolia", (0.14, 0.28, 0.08), (0.95, 0.92, 0.86), translucent=0.40, rough=0.46)
    mats["leaf_shrub"] = _make_foliage("leaf_shrub", (0.07, 0.18, 0.05), (0.14, 0.26, 0.08), translucent=0.28, rough=0.56)
    mats["tulip_red"] = _make_foliage("tulip_red", (0.74, 0.10, 0.10), (0.92, 0.24, 0.16), translucent=0.42, rough=0.42)
    mats["tulip_yellow"] = _make_foliage("tulip_yellow", (0.86, 0.68, 0.08), (0.98, 0.86, 0.22), translucent=0.42, rough=0.42)

    mats["spray_camphor"] = _make_alpha_foliage("spray_camphor", "leaf_spray_camphor.png", translucent=0.34, rough=0.48)
    mats["spray_ginkgo"] = _make_alpha_foliage("spray_ginkgo", "leaf_spray_ginkgo.png", translucent=0.44, rough=0.46)
    mats["spray_sakura"] = _make_alpha_foliage("spray_sakura", "leaf_spray_sakura.png", translucent=0.48, rough=0.44)
    mats["spray_magnolia"] = _make_alpha_foliage("spray_magnolia", "leaf_spray_magnolia.png", translucent=0.42, rough=0.46)
    mats["spray_willow"] = _make_alpha_foliage("spray_willow", "leaf_spray_willow.png", translucent=0.38, rough=0.48)
    mats["grass_tuft_alpha"] = _make_alpha_foliage("grass_tuft_alpha", "grass_tuft_alpha.png", translucent=0.36, rough=0.65, tint_var=0.18)

    # 8. All Pre-generated 2K Signage, Banners, Crimson Plaques & Corridor Honor Boards
    for png in sorted(SIGNS_DIR.glob("*.png")):
        stem = png.stem
        is_lit = stem.startswith("shop_") or stem in ("bus_stop", "shuiyunshu_gate_plaque")
        mats[f"sign_{stem}"] = make_image_material(
            f"sign_{stem}", png, roughness=0.42 if is_lit else 0.62,
            emission=1.6 if is_lit else 0.0, metallic=0.12 if "plaque" in stem else 0.02
        )

    return mats
