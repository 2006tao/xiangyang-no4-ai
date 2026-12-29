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


def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex(code: str):
    """Converts sRGB '#RRGGBB' hex color into linear Blender RGB 3-tuple."""
    h = code.lstrip("#")
    return tuple(_srgb_to_lin(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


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


def _make_autumn_foliage(name, col_olive=_hex("#6e6f30"), col_gold=_hex("#9b7a35"),
                         col_russet=_hex("#8a6530"), translucent=0.28, rough=0.54):
    """Muted autumn foliage blending olive-gold, ochre, and russet-amber with shaded underside depth."""
    m, nt, bsdf, out = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 0.85
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
    mf = nt.nodes.new("ShaderNodeMath")
    mf.operation = "MULTIPLY_ADD"
    mf.use_clamp = True
    mf.inputs[1].default_value = 0.50
    nt.links.new(oinfo.outputs["Random"], mf.inputs[0])
    nt.links.new(n.outputs["Fac"], mf.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = (*col_olive, 1.0)
    mid = ramp.color_ramp.elements.new(0.56)
    mid.color = (*col_russet, 1.0)
    ramp.color_ramp.elements[-1].position = 0.86
    ramp.color_ramp.elements[-1].color = (*col_gold, 1.0)
    nt.links.new(mf.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    # Slightly darkened translucent underside so autumn canopies ground naturally beside camphors
    _, _, tr_a, tr_b, tr_col = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(ramp.outputs["Color"], tr_a)
    tr_b.default_value = (0.72, 0.68, 0.60, 1.0)
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(tr_col, tr.inputs["Color"])
    msh = nt.nodes.new("ShaderNodeMixShader")
    msh.inputs["Fac"].default_value = translucent
    nt.links.new(bsdf.outputs["BSDF"], msh.inputs[1])
    nt.links.new(tr.outputs["BSDF"], msh.inputs[2])
    nt.links.new(msh.outputs["Shader"], out.inputs["Surface"])
    return m


def _make_alpha_foliage(name, png_name, translucent=0.36, rough=0.46, tint_var=0.14,
                        hue_shift=0.5, hue_var=0.0, sat_mult=1.0, val_mult=1.0,
                        translucent_darken=1.0, tint_col=None, tint_fac=0.0):
    """Alpha-cutout multi-leaf botanical branch / grass tuft shader with backlit translucency!"""
    m, nt, bsdf, out = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(FOL_DIR / png_name, "sRGB")
    tex.extension = "CLIP"

    # Subtle per-tree/per-clump organic color richness variation
    oinfo = nt.nodes.new("ShaderNodeObjectInfo")
    hue = nt.nodes.new("ShaderNodeHueSaturation")
    if hue_var > 0.0:
        hue_map = nt.nodes.new("ShaderNodeMapRange")
        hue_map.inputs["To Min"].default_value = hue_shift - hue_var
        hue_map.inputs["To Max"].default_value = hue_shift + hue_var
        nt.links.new(oinfo.outputs["Random"], hue_map.inputs["Value"])
        nt.links.new(hue_map.outputs["Result"], hue.inputs["Hue"])
    else:
        hue.inputs["Hue"].default_value = hue_shift
    hue.inputs["Saturation"].default_value = sat_mult
    val_map = nt.nodes.new("ShaderNodeMapRange")
    val_map.inputs["To Min"].default_value = (1.0 - tint_var) * val_mult
    val_map.inputs["To Max"].default_value = (1.0 + tint_var) * val_mult
    nt.links.new(oinfo.outputs["Random"], val_map.inputs["Value"])
    nt.links.new(val_map.outputs["Result"], hue.inputs["Value"])
    nt.links.new(tex.outputs["Color"], hue.inputs["Color"])

    col_out = hue.outputs["Color"]
    if tint_col is not None and tint_fac > 0.0:
        _, _, ta, tb, col_out = _mix_rgba(nt, "MIX", tint_fac)
        nt.links.new(hue.outputs["Color"], ta)
        tb.default_value = (*tint_col, 1.0)

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.24

    if translucent_darken < 0.999:
        _, _, da, db, tr_col = _mix_rgba(nt, "MULTIPLY", 1.0)
        nt.links.new(col_out, da)
        db.default_value = (translucent_darken, translucent_darken * 0.96, translucent_darken * 0.90, 1.0)
    else:
        tr_col = col_out

    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(tr_col, tr.inputs["Color"])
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


def make_image_material(name, img_path: Path, roughness=0.45, emission=0.0, metallic=0.05,
                        specular=0.25, sheen=0.0, sheen_rough=0.65, repeat=False):
    m, nt, bsdf, _ = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image(img_path, "sRGB")
    tex.extension = "REPEAT" if repeat else "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = specular
    if sheen > 0.0 and "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = sheen_rough
    if emission > 0.0:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    return m


def _triplanar_2d_vec(nt, geo):
    """World-space orthogonal 2D coordinate selector: XY on slabs, (Y,Z) on E/W walls, (X,Z) on N/S walls."""
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep_n.inputs["Vector"])

    abs_nx = nt.nodes.new("ShaderNodeMath")
    abs_nx.operation = "ABSOLUTE"
    nt.links.new(sep_n.outputs["X"], abs_nx.inputs[0])
    abs_ny = nt.nodes.new("ShaderNodeMath")
    abs_ny.operation = "ABSOLUTE"
    nt.links.new(sep_n.outputs["Y"], abs_ny.inputs[0])
    abs_nz = nt.nodes.new("ShaderNodeMath")
    abs_nz.operation = "ABSOLUTE"
    nt.links.new(sep_n.outputs["Z"], abs_nz.inputs[0])

    is_ew = nt.nodes.new("ShaderNodeMath")
    is_ew.operation = "GREATER_THAN"
    nt.links.new(abs_nx.outputs["Value"], is_ew.inputs[0])
    nt.links.new(abs_ny.outputs["Value"], is_ew.inputs[1])

    is_horiz = nt.nodes.new("ShaderNodeMapRange")
    is_horiz.inputs["From Min"].default_value = 0.45
    is_horiz.inputs["From Max"].default_value = 0.55
    nt.links.new(abs_nz.outputs["Value"], is_horiz.inputs["Value"])

    vec_ns = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], vec_ns.inputs["X"])
    nt.links.new(sep.outputs["Z"], vec_ns.inputs["Y"])

    vec_ew = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["Y"], vec_ew.inputs["X"])
    nt.links.new(sep.outputs["Z"], vec_ew.inputs["Y"])

    vmix_v = nt.nodes.new("ShaderNodeMix")
    vmix_v.data_type = "VECTOR"
    nt.links.new(is_ew.outputs["Value"], vmix_v.inputs[0])
    nt.links.new(vec_ns.outputs["Vector"], vmix_v.inputs[4])
    nt.links.new(vec_ew.outputs["Vector"], vmix_v.inputs[5])

    vec_h = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], vec_h.inputs["X"])
    nt.links.new(sep.outputs["Y"], vec_h.inputs["Y"])

    vmix = nt.nodes.new("ShaderNodeMix")
    vmix.data_type = "VECTOR"
    nt.links.new(is_horiz.outputs["Result"], vmix.inputs[0])
    nt.links.new(vmix_v.outputs[1], vmix.inputs[4])
    nt.links.new(vec_h.outputs["Vector"], vmix.inputs[5])
    return vmix.outputs[1]


def _make_ashlar_granite(name, col_a, col_b, mortar_col, tile_w=0.60, tile_h=0.30,
                         rough=0.68, rough_var=0.06, bump=0.08, mortar_size=0.008,
                         mortar_smooth=0.20, mortar_rough=0.88, grain_bump_scale=0.45,
                         macro_var=0.06, spec=0.26, wet_capable=False, offset=0.5):
    """Crisp orthogonal dry-cut modular granite / dry-hung ashlar stone panel shader (ZERO Voronoi cracks!).
    Uses triplanar world-space ShaderNodeTexBrick on XY (ground), XZ (N/S walls), and YZ (E/W walls)."""
    m, nt, bsdf, _ = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    vec_2d = _triplanar_2d_vec(nt, geo)

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = offset
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = mortar_size
    brick.inputs["Mortar Smooth"].default_value = mortar_smooth
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = tile_w
    brick.inputs["Row Height"].default_value = tile_h
    brick.inputs["Color1"].default_value = (*col_a, 1.0)
    brick.inputs["Color2"].default_value = (*col_b, 1.0)
    brick.inputs["Mortar"].default_value = (*mortar_col, 1.0)
    nt.links.new(vec_2d, brick.inputs["Vector"])

    # Per-panel value & roughness jitter driven directly by Brick Color variation
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(brick.outputs["Color"], bw.inputs["Color"])
    lum_a = 0.2126 * col_a[0] + 0.7152 * col_a[1] + 0.0722 * col_a[2]
    lum_b = 0.2126 * col_b[0] + 0.7152 * col_b[1] + 0.0722 * col_b[2]
    l_lo, l_hi = min(lum_a, lum_b) - 0.005, max(lum_a, lum_b) + 0.005

    # Fine speckled granite micro-grain + subtle large-scale weathering
    n_grain = nt.nodes.new("ShaderNodeTexNoise")
    n_grain.inputs["Scale"].default_value = 28.0
    n_grain.inputs["Detail"].default_value = 7.0
    n_grain.inputs["Roughness"].default_value = 0.66
    nt.links.new(geo.outputs["Position"], n_grain.inputs["Vector"])

    g_rng = nt.nodes.new("ShaderNodeMapRange")
    g_rng.inputs["From Min"].default_value = 0.25
    g_rng.inputs["From Max"].default_value = 0.75
    g_rng.inputs["To Min"].default_value = 0.93
    g_rng.inputs["To Max"].default_value = 1.05
    nt.links.new(n_grain.outputs["Fac"], g_rng.inputs["Value"])

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.08
    n_mac.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], n_mac.inputs["Vector"])
    m_rng = nt.nodes.new("ShaderNodeMapRange")
    m_rng.inputs["From Min"].default_value = 0.28
    m_rng.inputs["From Max"].default_value = 0.72
    m_rng.inputs["To Min"].default_value = 1.0 - macro_var
    m_rng.inputs["To Max"].default_value = 1.0 + macro_var
    nt.links.new(n_mac.outputs["Fac"], m_rng.inputs["Value"])

    val_mul = nt.nodes.new("ShaderNodeMath")
    val_mul.operation = "MULTIPLY"
    nt.links.new(g_rng.outputs["Result"], val_mul.inputs[0])
    nt.links.new(m_rng.outputs["Result"], val_mul.inputs[1])

    g_col = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.links.new(val_mul.outputs["Value"], g_col.inputs[ch])

    _, _, a1, b1, final_col = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(brick.outputs["Color"], a1)
    nt.links.new(g_col.outputs["Color"], b1)

    # Recessed chamfered mortar seam groove (invert=True so Fac=1 mortar cuts INWARD!) + subtle grain bump
    b_seam = nt.nodes.new("ShaderNodeBump")
    b_seam.invert = True
    b_seam.inputs["Strength"].default_value = bump
    b_seam.inputs["Distance"].default_value = 0.008
    nt.links.new(brick.outputs["Fac"], b_seam.inputs["Height"])

    b_grain = nt.nodes.new("ShaderNodeBump")
    b_grain.inputs["Strength"].default_value = bump * grain_bump_scale
    b_grain.inputs["Distance"].default_value = 0.002
    nt.links.new(n_grain.outputs["Fac"], b_grain.inputs["Height"])
    nt.links.new(b_seam.outputs["Normal"], b_grain.inputs["Normal"])

    # Per-panel roughness jitter (0.52..0.78 style range) + matte mortar joints
    r_panel = nt.nodes.new("ShaderNodeMapRange")
    r_panel.inputs["From Min"].default_value = l_lo
    r_panel.inputs["From Max"].default_value = l_hi
    r_panel.inputs["To Min"].default_value = max(0.25, rough - rough_var)
    r_panel.inputs["To Max"].default_value = min(0.95, rough + rough_var)
    nt.links.new(bw.outputs["Val"], r_panel.inputs["Value"])

    r_mortar = nt.nodes.new("ShaderNodeMix")
    r_mortar.data_type = "FLOAT"
    nt.links.new(brick.outputs["Fac"], r_mortar.inputs[0])
    nt.links.new(r_panel.outputs["Result"], r_mortar.inputs[2])
    r_mortar.inputs[3].default_value = mortar_rough
    r_sock = r_mortar.outputs[0]

    if wet_capable:
        wet_val = nt.nodes.new("ShaderNodeValue")
        wet_val.name = "Wetness_Amount"
        wet_val.outputs[0].default_value = 0.0

        n_pud = nt.nodes.new("ShaderNodeTexNoise")
        n_pud.inputs["Scale"].default_value = 0.12
        n_pud.inputs["Detail"].default_value = 5.0
        nt.links.new(geo.outputs["Position"], n_pud.inputs["Vector"])
        pud_mask = nt.nodes.new("ShaderNodeMapRange")
        pud_mask.inputs["From Min"].default_value = 0.48
        pud_mask.inputs["From Max"].default_value = 0.66
        nt.links.new(n_pud.outputs["Fac"], pud_mask.inputs["Value"])
        eff_wet = nt.nodes.new("ShaderNodeMath")
        eff_wet.operation = "MULTIPLY"
        nt.links.new(wet_val.outputs[0], eff_wet.inputs[0])
        nt.links.new(pud_mask.outputs["Result"], eff_wet.inputs[1])

        _, wf, wa, wb, wet_col = _mix_rgba(nt, "MULTIPLY", 0.0)
        nt.links.new(eff_wet.outputs["Value"], wf)
        nt.links.new(final_col, wa)
        wb.default_value = (0.66, 0.68, 0.70, 1.0)
        final_col = wet_col

        rmix = nt.nodes.new("ShaderNodeMix")
        rmix.data_type = "FLOAT"
        nt.links.new(eff_wet.outputs["Value"], rmix.inputs[0])
        nt.links.new(r_sock, rmix.inputs[2])
        rmix.inputs[3].default_value = 0.12
        r_sock = rmix.outputs[0]

    nt.links.new(final_col, bsdf.inputs["Base Color"])
    nt.links.new(r_sock, bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = spec
    nt.links.new(b_grain.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_campus_lawn(name):
    """Natural dual-scale procedural campus lawn: macro mowed/shaded/sunlit variation + micro-blade speckle."""
    m, nt, bsdf, _ = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    # Macro tone variation (cool shaded emerald <-> natural campus green <-> warm olive-tan)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.08
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.58
    nt.links.new(geo.outputs["Position"], n_mac.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (*_hex("#2d4d26"), 1.0)
    mid = ramp.color_ramp.elements.new(0.52)
    mid.color = (*_hex("#476933"), 1.0)
    ramp.color_ramp.elements[-1].position = 0.76
    ramp.color_ramp.elements[-1].color = (*_hex("#6b733e"), 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp.inputs["Fac"])

    # Micro blade speckle driving subtle color modulation + crisp grass bump
    n_mic = nt.nodes.new("ShaderNodeTexNoise")
    n_mic.inputs["Scale"].default_value = 1.8
    n_mic.inputs["Detail"].default_value = 8.0
    n_mic.inputs["Roughness"].default_value = 0.72
    nt.links.new(geo.outputs["Position"], n_mic.inputs["Vector"])

    mic_rng = nt.nodes.new("ShaderNodeMapRange")
    mic_rng.inputs["From Min"].default_value = 0.26
    mic_rng.inputs["From Max"].default_value = 0.74
    mic_rng.inputs["To Min"].default_value = 0.80
    mic_rng.inputs["To Max"].default_value = 1.16
    nt.links.new(n_mic.outputs["Fac"], mic_rng.inputs["Value"])
    mic_col = nt.nodes.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        nt.links.new(mic_rng.outputs["Result"], mic_col.inputs[ch])

    _, _, a1, b1, col_out = _mix_rgba(nt, "MULTIPLY", 1.0)
    nt.links.new(ramp.outputs["Color"], a1)
    nt.links.new(mic_col.outputs["Color"], b1)

    # Roughness 0.85..0.94
    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.25
    r_map.inputs["From Max"].default_value = 0.75
    r_map.inputs["To Min"].default_value = 0.85
    r_map.inputs["To Max"].default_value = 0.94
    nt.links.new(n_mic.outputs["Fac"], r_map.inputs["Value"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.12
    bp.inputs["Distance"].default_value = 0.035
    nt.links.new(n_mic.outputs["Fac"], bp.inputs["Height"])

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.14
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_water_shader(name, deep_col, rough_min=0.10, rough_max=0.16, bump_strength=0.12,
                       stretch_macro=(0.045, 0.17, 1.0)):
    """Physically rippled Han River / pond water (NO flat unbumped mirror clearcoat!).
    Combines macro X-elongated swells (survive 500m-1km aerial views), mid chops & fine wind ripples."""
    m, nt, bsdf, _ = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    def _stretched_noise(scale_vec, noise_scale, detail, rough):
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "MULTIPLY"
        vm.inputs[1].default_value = scale_vec
        nt.links.new(geo.outputs["Position"], vm.inputs[0])
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = noise_scale
        ns.inputs["Detail"].default_value = detail
        ns.inputs["Roughness"].default_value = rough
        nt.links.new(vm.outputs["Vector"], ns.inputs["Vector"])
        return ns.outputs["Fac"]

    w_macro = _stretched_noise(stretch_macro, 0.75, 4.0, 0.55)
    w_mid = _stretched_noise((0.28, 0.72, 1.0), 1.45, 5.0, 0.60)
    w_fine = _stretched_noise((0.85, 1.15, 1.0), 4.20, 3.0, 0.55)

    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY_ADD"
    m1.inputs[1].default_value = 0.50
    nt.links.new(w_macro, m1.inputs[0])

    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY_ADD"
    m2.inputs[1].default_value = 0.34
    nt.links.new(w_mid, m2.inputs[0])

    m3 = nt.nodes.new("ShaderNodeMath")
    m3.operation = "MULTIPLY"
    m3.inputs[1].default_value = 0.16
    nt.links.new(w_fine, m3.inputs[0])

    nt.links.new(m3.outputs["Value"], m2.inputs[2])
    nt.links.new(m2.outputs["Value"], m1.inputs[2])

    wb = nt.nodes.new("ShaderNodeBump")
    wb.inputs["Strength"].default_value = bump_strength
    wb.inputs["Distance"].default_value = 0.025
    nt.links.new(m1.outputs["Value"], wb.inputs["Height"])

    # Soft wind-streak roughness variation so reflections organically break across river width
    w_patch = _stretched_noise((0.018, 0.06, 1.0), 1.0, 3.0, 0.52)
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = 0.32
    rm.inputs["From Max"].default_value = 0.68
    rm.inputs["To Min"].default_value = rough_min
    rm.inputs["To Max"].default_value = rough_max
    nt.links.new(w_patch, rm.inputs["Value"])

    bsdf.inputs["Base Color"].default_value = (*deep_col, 1.0)
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    bsdf.inputs["Coat Weight"].default_value = 0.0
    nt.links.new(wb.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_city_facade(name, col_a, col_b, win_col, floor_h=3.2, bay_w=3.6, rough=0.76):
    """Muted distant urban skyline facade with recessed dark horizontal window bands (never pure white)."""
    m, nt, bsdf, _ = _new_mat(name)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    vec_2d = _triplanar_2d_vec(nt, geo)

    # Dark horizontal window band grid across vertical tower faces
    win = nt.nodes.new("ShaderNodeTexBrick")
    win.offset = 0.0
    win.inputs["Scale"].default_value = 1.0
    win.inputs["Mortar Size"].default_value = 0.52
    win.inputs["Mortar Smooth"].default_value = 0.05
    win.inputs["Brick Width"].default_value = bay_w
    win.inputs["Row Height"].default_value = floor_h
    win.inputs["Color1"].default_value = (*win_col, 1.0)
    win.inputs["Color2"].default_value = (win_col[0] * 1.18, win_col[1] * 1.18, win_col[2] * 1.22, 1.0)
    win.inputs["Mortar"].default_value = (*col_a, 1.0)
    nt.links.new(vec_2d, win.inputs["Vector"])

    # Slight macro concrete variation on spandrels
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.05
    n_mac.inputs["Detail"].default_value = 4.0
    nt.links.new(geo.outputs["Position"], n_mac.inputs["Vector"])
    _, wf, wa, wb, spandrel = _mix_rgba(nt, "MIX", 0.5)
    nt.links.new(n_mac.outputs["Fac"], wf)
    wa.default_value = (*col_a, 1.0)
    wb.default_value = (*col_b, 1.0)

    # Fac=1 on mortar (spandrels/mullions), Fac=0 on window glass panes
    _, bf, ba, bb, final_col = _mix_rgba(nt, "MIX", 0.0)
    nt.links.new(win.outputs["Fac"], bf)
    nt.links.new(win.outputs["Color"], ba)
    nt.links.new(spandrel, bb)

    r_mix = nt.nodes.new("ShaderNodeMix")
    r_mix.data_type = "FLOAT"
    nt.links.new(win.outputs["Fac"], r_mix.inputs[0])
    r_mix.inputs[2].default_value = 0.14   # glass pane
    r_mix.inputs[3].default_value = rough  # masonry spandrel

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.08
    bp.inputs["Distance"].default_value = 0.05
    nt.links.new(win.outputs["Fac"], bp.inputs["Height"])

    nt.links.new(final_col, bsdf.inputs["Base Color"])
    nt.links.new(r_mix.outputs[0], bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.42
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_winter_snow_materials(mats):
    """Adds physically-based winter snow, slush, frosted shoreline ice, warm 3000K classroom
    glow, and snowflake materials without altering any existing normal material."""
    # 1. Sparkling fresh snow: cool-blue SSS, dual-scale drift roughness & Voronoi crystal glints
    m_sf, nt, bsdf, _ = _new_mat("snow_fresh")
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 0.42
    n_macro.inputs["Detail"].default_value = 5.0
    n_macro.inputs["Roughness"].default_value = 0.56
    nt.links.new(geo.outputs["Position"], n_macro.inputs["Vector"])

    n_drift = nt.nodes.new("ShaderNodeTexNoise")
    n_drift.inputs["Scale"].default_value = 3.8
    n_drift.inputs["Detail"].default_value = 7.0
    n_drift.inputs["Roughness"].default_value = 0.62
    nt.links.new(geo.outputs["Position"], n_drift.inputs["Vector"])

    # Subtle cool-white albedo breakup so sunlit snow never reads as flat chalky white
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.elements[0].position = 0.25
    col_ramp.color_ramp.elements[0].color = (*_hex("#dce6f4"), 1.0)
    col_ramp.color_ramp.elements[1].position = 0.78
    col_ramp.color_ramp.elements[1].color = (*_hex("#eef3fa"), 1.0)
    nt.links.new(n_macro.outputs["Fac"], col_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], bsdf.inputs["Base Color"])

    # Dual-scale roughness (0.44..0.68 centered near 0.56)
    r_blend = nt.nodes.new("ShaderNodeMath")
    r_blend.operation = "MULTIPLY_ADD"
    r_blend.inputs[1].default_value = 0.55
    nt.links.new(n_macro.outputs["Fac"], r_blend.inputs[0])
    r_d = nt.nodes.new("ShaderNodeMath")
    r_d.operation = "MULTIPLY"
    r_d.inputs[1].default_value = 0.45
    nt.links.new(n_drift.outputs["Fac"], r_d.inputs[0])
    nt.links.new(r_d.outputs["Value"], r_blend.inputs[2])

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.26
    r_map.inputs["From Max"].default_value = 0.74
    r_map.inputs["To Min"].default_value = 0.44
    r_map.inputs["To Max"].default_value = 0.68
    nt.links.new(r_blend.outputs["Value"], r_map.inputs["Value"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

    # Fine crystal micro-sparkle Voronoi glints driving Coat Weight & Specular IOR Level
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 185.0
    nt.links.new(geo.outputs["Position"], vor.inputs["Vector"])

    sparkle = nt.nodes.new("ShaderNodeMapRange")
    sparkle.clamp = True
    sparkle.inputs["From Min"].default_value = 0.0
    sparkle.inputs["From Max"].default_value = 0.11
    sparkle.inputs["To Min"].default_value = 0.85
    sparkle.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], sparkle.inputs["Value"])

    sp_spec = nt.nodes.new("ShaderNodeMapRange")
    sp_spec.clamp = True
    sp_spec.inputs["From Min"].default_value = 0.0
    sp_spec.inputs["From Max"].default_value = 0.11
    sp_spec.inputs["To Min"].default_value = 0.85
    sp_spec.inputs["To Max"].default_value = 0.42
    nt.links.new(vor.outputs["Distance"], sp_spec.inputs["Value"])

    nt.links.new(sp_spec.outputs["Result"], bsdf.inputs["Specular IOR Level"])
    if "Coat Weight" in bsdf.inputs:
        nt.links.new(sparkle.outputs["Result"], bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.48
        bsdf.inputs["Subsurface Scale"].default_value = 0.08
        bsdf.inputs["Subsurface Radius"].default_value = (0.45, 0.72, 1.0)

    # Organic undulating bump (macro drift + micro crystal grain)
    bp_macro = nt.nodes.new("ShaderNodeBump")
    bp_macro.inputs["Strength"].default_value = 0.14
    bp_macro.inputs["Distance"].default_value = 0.06
    nt.links.new(r_blend.outputs["Value"], bp_macro.inputs["Height"])

    bp_grain = nt.nodes.new("ShaderNodeBump")
    bp_grain.inputs["Strength"].default_value = 0.08
    bp_grain.inputs["Distance"].default_value = 0.008
    nt.links.new(vor.outputs["Distance"], bp_grain.inputs["Height"])
    nt.links.new(bp_macro.outputs["Normal"], bp_grain.inputs["Normal"])
    nt.links.new(bp_grain.outputs["Normal"], bsdf.inputs["Normal"])
    mats["snow_fresh"] = m_sf

    # 2. Damp shoveled snowbank / slushy border snow
    m_sl, nt, bsdf, _ = _new_mat("snow_packed_slush")
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    n_sl1 = nt.nodes.new("ShaderNodeTexNoise")
    n_sl1.inputs["Scale"].default_value = 1.6
    n_sl1.inputs["Detail"].default_value = 7.0
    n_sl1.inputs["Roughness"].default_value = 0.68
    nt.links.new(geo.outputs["Position"], n_sl1.inputs["Vector"])

    n_sl2 = nt.nodes.new("ShaderNodeTexNoise")
    n_sl2.inputs["Scale"].default_value = 11.0
    n_sl2.inputs["Detail"].default_value = 8.0
    n_sl2.inputs["Roughness"].default_value = 0.72
    nt.links.new(geo.outputs["Position"], n_sl2.inputs["Vector"])

    _, f_sl, a_sl, b_sl, c_sl = _mix_rgba(nt, "MIX", 0.5)
    a_sl.default_value = (*_hex("#b2bfcf"), 1.0)
    b_sl.default_value = (*_hex("#cad4e0"), 1.0)
    nt.links.new(n_sl1.outputs["Fac"], f_sl)
    nt.links.new(c_sl, bsdf.inputs["Base Color"])

    r_sl = nt.nodes.new("ShaderNodeMapRange")
    r_sl.inputs["From Min"].default_value = 0.25
    r_sl.inputs["From Max"].default_value = 0.75
    r_sl.inputs["To Min"].default_value = 0.34
    r_sl.inputs["To Max"].default_value = 0.65
    nt.links.new(n_sl1.outputs["Fac"], r_sl.inputs["Value"])
    nt.links.new(r_sl.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Specular IOR Level"].default_value = 0.48
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.22
        bsdf.inputs["Coat Roughness"].default_value = 0.20
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.25
        bsdf.inputs["Subsurface Scale"].default_value = 0.06
        bsdf.inputs["Subsurface Radius"].default_value = (0.42, 0.65, 0.94)

    bp_sl = nt.nodes.new("ShaderNodeBump")
    bp_sl.inputs["Strength"].default_value = 0.18
    bp_sl.inputs["Distance"].default_value = 0.04
    nt.links.new(n_sl2.outputs["Fac"], bp_sl.inputs["Height"])
    nt.links.new(bp_sl.outputs["Normal"], bsdf.inputs["Normal"])
    mats["snow_packed_slush"] = m_sl

    # 3. Translucent frosted shoreline ice shelf
    m_ice, nt, bsdf, _ = _new_mat("ice_lake_rim")
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    n_frost = nt.nodes.new("ShaderNodeTexNoise")
    n_frost.inputs["Scale"].default_value = 3.2
    n_frost.inputs["Detail"].default_value = 7.0
    n_frost.inputs["Roughness"].default_value = 0.62
    nt.links.new(geo.outputs["Position"], n_frost.inputs["Vector"])

    vor_ice = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_ice.feature = "F1"
    vor_ice.inputs["Scale"].default_value = 16.0
    nt.links.new(geo.outputs["Position"], vor_ice.inputs["Vector"])

    _, f_ic, a_ic, b_ic, c_ic = _mix_rgba(nt, "MIX", 0.5)
    a_ic.default_value = (*_hex("#c2d9ea"), 1.0)
    b_ic.default_value = (*_hex("#d5e5f2"), 1.0)
    nt.links.new(n_frost.outputs["Fac"], f_ic)
    nt.links.new(c_ic, bsdf.inputs["Base Color"])

    r_ice = nt.nodes.new("ShaderNodeMapRange")
    r_ice.inputs["From Min"].default_value = 0.25
    r_ice.inputs["From Max"].default_value = 0.78
    r_ice.inputs["To Min"].default_value = 0.14
    r_ice.inputs["To Max"].default_value = 0.28
    nt.links.new(n_frost.outputs["Fac"], r_ice.inputs["Value"])
    nt.links.new(r_ice.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["IOR"].default_value = 1.31
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.55
    bsdf.inputs["Specular IOR Level"].default_value = 0.58
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.62
        bsdf.inputs["Coat Roughness"].default_value = 0.08
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.14
        bsdf.inputs["Subsurface Scale"].default_value = 0.05
        bsdf.inputs["Subsurface Radius"].default_value = (0.48, 0.76, 1.0)

    bp_i1 = nt.nodes.new("ShaderNodeBump")
    bp_i1.inputs["Strength"].default_value = 0.10
    bp_i1.inputs["Distance"].default_value = 0.015
    nt.links.new(n_frost.outputs["Fac"], bp_i1.inputs["Height"])

    bp_i2 = nt.nodes.new("ShaderNodeBump")
    bp_i2.inputs["Strength"].default_value = 0.08
    bp_i2.inputs["Distance"].default_value = 0.01
    nt.links.new(vor_ice.outputs["Distance"], bp_i2.inputs["Height"])
    nt.links.new(bp_i1.outputs["Normal"], bp_i2.inputs["Normal"])
    nt.links.new(bp_i2.outputs["Normal"], bsdf.inputs["Normal"])
    mats["ice_lake_rim"] = m_ice

    # 4. Cozy 3000K amber classroom window glow (sky-reflecting clearcoat over warm glow)
    m_wg, _, bsdf, _ = _new_mat("winter_warm_classroom_glow")
    bsdf.inputs["Base Color"].default_value = (*_hex("#ffb968"), 1.0)
    bsdf.inputs["Emission Color"].default_value = (*_hex("#ffaa4c"), 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.1
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.85
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    mats["winter_warm_classroom_glow"] = m_wg

    # 5. Soft luminous drifting snowflake crystal
    m_flk, _, bsdf, _ = _new_mat("snowflake_mat")
    bsdf.inputs["Base Color"].default_value = (*_hex("#f4f8ff"), 1.0)
    bsdf.inputs["Emission Color"].default_value = (*_hex("#f4f8ff"), 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.35
    bsdf.inputs["Roughness"].default_value = 0.4
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.35
        bsdf.inputs["Subsurface Scale"].default_value = 0.02
    mats["snowflake_mat"] = m_flk


def build_material_library():
    mats = {}

    # 1. Architectural Ashlar Stone, Dry-Hung Granite Panels & Aged Russet Brick (ZERO Voronoi crackle!)
    mats["granite_warm"] = _make_ashlar_granite(
        "granite_warm", (0.56, 0.52, 0.46), (0.49, 0.45, 0.40), (0.26, 0.24, 0.21),
        tile_w=1.20, tile_h=0.60, rough=0.65, rough_var=0.11, bump=0.08, mortar_size=0.008, spec=0.26, offset=0.0,
    )
    mats["granite_grey"] = _make_ashlar_granite(
        "granite_grey", (0.48, 0.50, 0.52), (0.42, 0.44, 0.46), (0.23, 0.24, 0.26),
        tile_w=1.20, tile_h=0.60, rough=0.64, rough_var=0.12, bump=0.08, mortar_size=0.008, spec=0.26, offset=0.0,
    )
    # Dry-hung beige ashlar stone facade panels (1.2m × 0.6m, 8mm warm-grey mortar, ±4% value jitter)
    mats["stucco_cream"] = _make_ashlar_granite(
        "stucco_cream", _hex("#d2c6b0"), _hex("#c4b8a2"), _hex("#8a8378"),
        tile_w=1.20, tile_h=0.60, rough=0.68, rough_var=0.06, bump=0.07,
        mortar_size=0.008, mortar_smooth=0.18, grain_bump_scale=0.38, spec=0.28, offset=0.0,
    )
    mats["wall_cream"] = mats["stucco_cream"]
    mats["terracotta_red"] = _make_hq_pbr("terracotta_red", "red_brick_03", tint=(0.68, 0.36, 0.28), tint_fac=0.60, scale=0.55, rough_bias=0.14, nor_strength=1.10, spec=0.20)
    mats["white_marble"] = _make_weathered_stone("white_marble", "marble_rock_01_albedo", (0.62, 0.60, 0.57), scale=0.42, rough=0.54, bump=0.06, rain=0.95, base_dark=0.90, spec=0.30, tex_strength=0.20)
    mats["dark_roof"] = _make_weathered_stone("dark_roof", "rough_concrete_albedo", (0.20, 0.22, 0.25), scale=0.25, rough=0.82, bump=0.16, rain=0.90, base_dark=0.88, spec=0.20, tex_strength=0.40)
    # Signature Xiangyang No.4 segmented sky/slate-blue waterproof roof membrane (`step_12.png`!)
    mats["roof_blue_waterproof"] = _make_ashlar_granite("roof_blue_waterproof", (0.24, 0.44, 0.62), (0.20, 0.39, 0.56), (0.58, 0.62, 0.66), tile_w=4.50, tile_h=4.50, rough=0.66, bump=0.10, spec=0.26, offset=0.0)
    # Muted deep burgundy-plum Photinia hedge (`红叶石楠`) & olive-green Privet hedge (`冬青`) — zero plastic specular!
    for hname, ca, cb, sss_w, hrough in (
        ("hedge_purple", _hex("#4e181e"), _hex("#622228"), 0.16, 0.54),
        ("hedge_olive",  (0.052, 0.115, 0.026), (0.108, 0.185, 0.042), 0.12, 0.58),
    ):
        mh, nt_h, bsdf_h, _ = _new_mat(hname)
        geo_h = nt_h.nodes.new("ShaderNodeNewGeometry")
        nh_big = nt_h.nodes.new("ShaderNodeTexNoise")
        nh_big.inputs["Scale"].default_value = 4.8
        nh_big.inputs["Detail"].default_value = 8.0
        nt_h.links.new(geo_h.outputs["Position"], nh_big.inputs["Vector"])
        nh_leaf = nt_h.nodes.new("ShaderNodeTexNoise")
        nh_leaf.inputs["Scale"].default_value = 28.0
        nh_leaf.inputs["Detail"].default_value = 10.0
        nh_leaf.inputs["Roughness"].default_value = 0.78
        nt_h.links.new(geo_h.outputs["Position"], nh_leaf.inputs["Vector"])
        _, fh, ah, bh, ch_out = _mix_rgba(nt_h, "MIX", 0.5)
        ah.default_value = (*ca, 1.0)
        bh.default_value = (*cb, 1.0)
        nt_h.links.new(nh_big.outputs["Fac"], fh)
        nt_h.links.new(ch_out, bsdf_h.inputs["Base Color"])
        bsdf_h.inputs["Roughness"].default_value = hrough
        bsdf_h.inputs["Specular IOR Level"].default_value = 0.16
        if "Subsurface Weight" in bsdf_h.inputs:
            bsdf_h.inputs["Subsurface Weight"].default_value = sss_w
            bsdf_h.inputs["Subsurface Scale"].default_value = 0.03
        bh_n = nt_h.nodes.new("ShaderNodeBump")
        bh_n.inputs["Strength"].default_value = 0.45
        bh_n.inputs["Distance"].default_value = 0.03
        nt_h.links.new(nh_leaf.outputs["Fac"], bh_n.inputs["Height"])
        nt_h.links.new(bh_n.outputs["Normal"], bsdf_h.inputs["Normal"])
        mats[hname] = mh

    # Dark organic garden soil / mulch substrate under planting beds & Shuiyunshu planters
    m_mulch, nt_mu, bsdf_mu, _ = _new_mat("garden_mulch")
    geo_mu = nt_mu.nodes.new("ShaderNodeNewGeometry")
    n_mu_c = nt_mu.nodes.new("ShaderNodeTexNoise")
    n_mu_c.inputs["Scale"].default_value = 12.0
    n_mu_c.inputs["Detail"].default_value = 8.0
    n_mu_c.inputs["Roughness"].default_value = 0.80
    nt_mu.links.new(geo_mu.outputs["Position"], n_mu_c.inputs["Vector"])
    _, fmu, amu, bmu, cmu_out = _mix_rgba(nt_mu, "MIX", 0.5)
    amu.default_value = (*_hex("#221a12"), 1.0)
    bmu.default_value = (*_hex("#35291e"), 1.0)
    nt_mu.links.new(n_mu_c.outputs["Fac"], fmu)
    nt_mu.links.new(cmu_out, bsdf_mu.inputs["Base Color"])
    bsdf_mu.inputs["Roughness"].default_value = 0.92
    bsdf_mu.inputs["Specular IOR Level"].default_value = 0.12
    bp_mu = nt_mu.nodes.new("ShaderNodeBump")
    bp_mu.inputs["Strength"].default_value = 0.25
    bp_mu.inputs["Distance"].default_value = 0.04
    nt_mu.links.new(n_mu_c.outputs["Fac"], bp_mu.inputs["Height"])
    nt_mu.links.new(bp_mu.outputs["Normal"], bsdf_mu.inputs["Normal"])
    mats["garden_mulch"] = m_mulch

    # Matte red campus banner fabric (zero plastic highlight)
    m_br, nt_br, bsdf_br, _ = _new_mat("banner_red")
    geo_br = nt_br.nodes.new("ShaderNodeNewGeometry")
    n_wv = nt_br.nodes.new("ShaderNodeTexNoise")
    n_wv.inputs["Scale"].default_value = 65.0
    n_wv.inputs["Detail"].default_value = 4.0
    nt_br.links.new(geo_br.outputs["Position"], n_wv.inputs["Vector"])
    bp_br = nt_br.nodes.new("ShaderNodeBump")
    bp_br.inputs["Strength"].default_value = 0.05
    bp_br.inputs["Distance"].default_value = 0.002
    nt_br.links.new(n_wv.outputs["Fac"], bp_br.inputs["Height"])
    bsdf_br.inputs["Base Color"].default_value = (*_hex("#962324"), 1.0)
    bsdf_br.inputs["Roughness"].default_value = 0.88
    bsdf_br.inputs["Specular IOR Level"].default_value = 0.08
    if "Sheen Weight" in bsdf_br.inputs:
        bsdf_br.inputs["Sheen Weight"].default_value = 0.35
        bsdf_br.inputs["Sheen Roughness"].default_value = 0.72
    nt_br.links.new(bp_br.outputs["Normal"], bsdf_br.inputs["Normal"])
    mats["banner_red"] = m_br

    # Grandstand white PTFE tension membrane roof (`step_57_shot_2.png`)
    m_mem, _, bsdf, _ = _new_mat("membrane_white")
    bsdf.inputs["Base Color"].default_value = (0.76, 0.77, 0.78, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.46
    bsdf.inputs["Specular IOR Level"].default_value = 0.34
    mats["membrane_white"] = m_mem

    # Shuiyunshu Phase 3 Materials (warm aged stone & russet brick)
    mats["stucco_khaki"] = _make_weathered_stone("stucco_khaki", "white_rough_plaster_albedo", (0.57, 0.50, 0.40), scale=0.26, rough=0.76, bump=0.11, rain=0.94, base_dark=0.90, spec=0.22, tex_strength=0.30)
    mats["stone_base_tan"] = _make_hq_pbr("stone_base_tan", "stone_tiles_02", tint=(0.62, 0.54, 0.44), tint_fac=0.68, scale=0.34, rough_bias=0.08, nor_strength=0.80, spec=0.26)
    mats["red_brick"] = _make_hq_pbr("red_brick", "red_brick_03", tint=(0.68, 0.42, 0.32), tint_fac=0.58, scale=0.60, rough_bias=0.14, nor_strength=1.25, spec=0.20)
    mats["brick_red"] = mats["red_brick"]

    # Muted distant urban skyline facades (window-banded, never pure white)
    mats["city_facade_beige"] = _make_city_facade("city_facade_beige", _hex("#9e9484"), _hex("#8c8273"), _hex("#1c242d"))
    mats["city_facade_grey"] = _make_city_facade("city_facade_grey", _hex("#7c8187"), _hex("#6c7178"), _hex("#1b222a"))
    mats["city_facade_bluegrey"] = _make_city_facade("city_facade_bluegrey", _hex("#6d7b88"), _hex("#5e6b78"), _hex("#16202a"))

    # Interior classroom & corridor accents
    m_ip, _, bsdf, _ = _new_mat("interior_plaster_white")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.77, 0.73, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82
    mats["interior_plaster_white"] = m_ip

    m_bb, _, bsdf, _ = _new_mat("classroom_blackboard")
    bsdf.inputs["Base Color"].default_value = (0.03, 0.11, 0.06, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    mats["classroom_blackboard"] = m_bb

    mats["classroom_desk_wood"] = _make_weathered_stone("classroom_desk_wood", "wood_table_worn_albedo", (0.64, 0.45, 0.24), scale=1.2, rough=0.52, bump=0.06, rain=0.98, base_dark=0.98, spec=0.32, tex_strength=0.25)

    m_lock, _, bsdf, _ = _new_mat("locker_orange")
    bsdf.inputs["Base Color"].default_value = (0.74, 0.24, 0.022, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.34
    bsdf.inputs["Metallic"].default_value = 0.14
    mats["locker_orange"] = m_lock

    m_lv, _, bsdf, _ = _new_mat("corridor_louver_blue")
    bsdf.inputs["Base Color"].default_value = (0.028, 0.062, 0.115, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Metallic"].default_value = 0.26
    mats["corridor_louver_blue"] = m_lv

    m_ct, _, bsdf, _ = _new_mat("corridor_terrazzo")
    bsdf.inputs["Base Color"].default_value = (0.58, 0.57, 0.54, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    mats["corridor_terrazzo"] = m_ct

    # 3. Metals & Trim
    mats["dark_metal"] = _make_metal("dark_metal", (0.14, 0.15, 0.17), rough=0.36, metal=0.82)
    mats["bronze_metal"] = _make_metal("bronze_metal", (0.26, 0.20, 0.15), rough=0.34, metal=0.80)
    mats["gold_metal"] = _make_metal("gold_metal", (0.88, 0.68, 0.24), rough=0.24, metal=0.95, bump=0.02)
    mats["steel_brushed"] = _make_metal("steel_brushed", (0.74, 0.77, 0.80), rough=0.26, metal=0.92)
    mats["ac_white"] = _make_metal("ac_white", (0.68, 0.69, 0.70), rough=0.48, metal=0.20)
    mats["crimson_metal"] = _make_metal("crimson_metal", (0.62, 0.08, 0.08), rough=0.28, metal=0.55)

    # 4. Physical Glass, Shuiyunshu Low-E Residential Glazing & Balanced Evening Lighting Shaders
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

    # Shuiyunshu crisp dark reflective low-E glass & subtle warm amber curtain glass
    m_sh_dark, _, bsdf, _ = _new_mat("glass_shuiyunshu_dark")
    bsdf.inputs["Base Color"].default_value = (*_hex("#121820"), 1.0)
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["Metallic"].default_value = 0.15
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Specular IOR Level"].default_value = 0.72
    bsdf.inputs["Coat Weight"].default_value = 0.85
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    mats["glass_shuiyunshu_dark"] = m_sh_dark

    m_sh_warm, _, bsdf, _ = _new_mat("glass_shuiyunshu_warm")
    bsdf.inputs["Base Color"].default_value = (*_hex("#7a5832"), 1.0)
    bsdf.inputs["Emission Color"].default_value = (*_hex("#b88952"), 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Coat Weight"].default_value = 0.80
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    mats["glass_shuiyunshu_warm"] = m_sh_warm

    m_int_dark, _, bsdf, _ = _new_mat("dark_interior")
    bsdf.inputs["Base Color"].default_value = (0.09, 0.10, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    mats["dark_interior"] = m_int_dark

    for mname, col, em_col, em_str, rgh, coat in (
        ("warm_interior_lit", _hex("#8c683d"), _hex("#b88952"), 0.55, 0.20, 0.65),
        ("lamp_warm",         (1.0, 0.94, 0.78), (1.0, 0.82, 0.50), 6.0, 0.35, 0.0),
        ("corridor_led_warm", (1.0, 0.93, 0.78), (1.0, 0.80, 0.48), 4.2, 0.35, 0.0),
        ("lakeside_led_gold", (1.0, 0.82, 0.36), (1.0, 0.74, 0.24), 0.0, 0.35, 0.0),
    ):
        mm, _, bsdf, _ = _new_mat(mname)
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        bsdf.inputs["Emission Color"].default_value = (*em_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_str
        bsdf.inputs["Roughness"].default_value = rgh
        if coat > 0.0:
            bsdf.inputs["Coat Weight"].default_value = coat
            bsdf.inputs["Coat Roughness"].default_value = 0.08
        mats[mname] = mm

    # 5. Ground Surfaces — Charcoal Asphalt + Balanced Non-Blowout Modular Granite Plaza Tiles
    mats["asphalt_worn"] = _make_hq_pbr("asphalt_worn", "asphalt_04", tint=(0.30, 0.32, 0.35), tint_fac=0.82, scale=0.30, rough_bias=0.18, nor_strength=0.90, spec=0.22, wet_capable=True)
    mats["paver_plaza"] = _make_ashlar_granite(
        "paver_plaza", (0.51, 0.51, 0.50), (0.44, 0.44, 0.43), (0.24, 0.24, 0.23),
        tile_w=0.60, tile_h=0.30, rough=0.65, rough_var=0.13, bump=0.08, mortar_size=0.008,
        mortar_smooth=0.22, spec=0.26, wet_capable=True, offset=0.5,
    )
    mats["paver_light"] = mats["paver_plaza"]
    mats["paver_granite_grid"] = _make_ashlar_granite(
        "paver_granite_grid", (0.50, 0.50, 0.49), (0.43, 0.43, 0.42), (0.23, 0.23, 0.22),
        tile_w=0.60, tile_h=0.60, rough=0.65, rough_var=0.13, bump=0.08, mortar_size=0.008,
        mortar_smooth=0.22, spec=0.26, wet_capable=True, offset=0.0,
    )
    mats["stone_light"] = _make_ashlar_granite(
        "stone_light", (0.57, 0.54, 0.49), (0.50, 0.47, 0.43), (0.27, 0.25, 0.23),
        tile_w=1.00, tile_h=0.50, rough=0.63, rough_var=0.11, bump=0.08, mortar_size=0.007,
        mortar_smooth=0.20, spec=0.26, wet_capable=False, offset=0.0,
    )
    mats["stone_step"] = _make_ashlar_granite(
        "stone_step", (0.54, 0.52, 0.48), (0.47, 0.45, 0.42), (0.25, 0.24, 0.22),
        tile_w=1.20, tile_h=0.45, rough=0.66, rough_var=0.10, bump=0.08, mortar_size=0.007,
        mortar_smooth=0.20, spec=0.25, wet_capable=True, offset=0.0,
    )
    mats["paver_dark"] = _make_ashlar_granite(
        "paver_dark", (0.31, 0.33, 0.36), (0.25, 0.27, 0.30), (0.16, 0.17, 0.19),
        tile_w=0.60, tile_h=0.30, rough=0.68, rough_var=0.10, bump=0.08, mortar_size=0.008,
        spec=0.26, wet_capable=True, offset=0.5,
    )
    mats["concrete_sidewalk"] = _make_ashlar_granite(
        "concrete_sidewalk", (0.47, 0.48, 0.49), (0.41, 0.42, 0.43), (0.24, 0.25, 0.26),
        tile_w=0.50, tile_h=0.50, rough=0.72, rough_var=0.10, bump=0.08, mortar_size=0.008,
        spec=0.22, wet_capable=True, offset=0.0,
    )
    mats["tactile_yellow"] = _make_weathered_stone("tactile_yellow", "concrete_floor_worn_02_albedo", (0.72, 0.55, 0.13), scale=0.5, rough=0.78, bump=0.22, rain=0.94, base_dark=0.96, spec=0.22, tex_strength=0.30)

    # Multi-tone natural procedural campus lawn (macro mowed/shaded/sunlit variation + micro-blade bump)
    mats["lawn_grass"] = _make_campus_lawn("lawn_grass")
    mats["grass_campus"] = mats["lawn_grass"]
    mats["grass_park"] = mats["lawn_grass"]
    mats["lawn_green"] = mats["lawn_grass"]

    mats["track_red"] = _make_weathered_stone("track_red", "rough_concrete_albedo", (0.50, 0.14, 0.11), scale=0.45, rough=0.86, bump=0.16, rain=0.94, base_dark=0.96, spec=0.16, tex_strength=0.25)
    mats["soccer_turf"] = _make_hq_pbr("soccer_turf", "leafy_grass", tint=(0.16, 0.42, 0.12), tint_fac=0.74, scale=0.45, rough_bias=0.18, nor_strength=0.85, spec=0.14)
    mats["court_blue"] = _make_weathered_stone("court_blue", "rough_concrete_albedo", (0.11, 0.27, 0.44), scale=0.45, rough=0.82, bump=0.12, rain=0.94, base_dark=0.96, spec=0.20, tex_strength=0.22)
    mats["road_white"] = _make_weathered_stone("road_white", "rough_concrete_albedo", (0.78, 0.78, 0.76), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)
    mats["road_yellow"] = _make_weathered_stone("road_yellow", "rough_concrete_albedo", (0.80, 0.58, 0.08), scale=0.6, rough=0.78, bump=0.08, rain=0.95, base_dark=0.97, spec=0.20, tex_strength=0.15)

    # 6. Rippled Han River & Campus Pond Water (zero flat mirror clearcoat!)
    mats["water_lake"] = _make_water_shader("water_lake", _hex("#223e42"), rough_min=0.09, rough_max=0.14, bump_strength=0.11)
    mats["water_river"] = _make_water_shader("water_river", _hex("#2c4852"), rough_min=0.10, rough_max=0.16, bump_strength=0.13)
    mats["water_han"] = mats["water_river"]

    # 7. Wood, Real 2K Poly Haven Bark & Alpha-Cutout Multi-Leaf Botanical Foliage!
    mats["wood_slat"] = _make_weathered_stone("wood_slat", "wood_table_worn_albedo", (0.58, 0.34, 0.16), scale=0.6, rough=0.58, bump=0.15, rain=0.90, base_dark=0.92)
    mats["bark_dark"] = _make_hq_pbr("bark_dark", "bark_brown_02", tint=(0.76, 0.72, 0.66), tint_fac=0.35, scale=1.1, rough_bias=0.14, nor_strength=1.15, spec=0.18)
    mats["tree_bark"] = mats["bark_dark"]

    # Classic solid foliage fallback + muted natural autumn ginkgo/ochre shaders
    mats["leaf_camphor"] = _make_foliage("leaf_camphor", (0.06, 0.17, 0.04), (0.16, 0.29, 0.07), translucent=0.34)
    mats["leaf_sakura"] = _make_foliage("leaf_sakura", (0.82, 0.54, 0.63), (0.94, 0.80, 0.85), translucent=0.42, rough=0.48)
    mats["leaf_ginkgo"] = _make_autumn_foliage("leaf_ginkgo", _hex("#6e6f30"), _hex("#9b7a35"), _hex("#8a6530"), translucent=0.28, rough=0.54)
    mats["leaf_autumn"] = _make_autumn_foliage("leaf_autumn", _hex("#6e6f30"), _hex("#9b7a35"), _hex("#8a6530"), translucent=0.26, rough=0.56)
    mats["foliage_gold"] = mats["leaf_ginkgo"]
    mats["leaf_magnolia"] = _make_foliage("leaf_magnolia", (0.14, 0.28, 0.08), (0.86, 0.83, 0.77), translucent=0.38, rough=0.48)
    mats["leaf_shrub"] = _make_foliage("leaf_shrub", (0.07, 0.18, 0.05), (0.14, 0.26, 0.08), translucent=0.28, rough=0.56)
    mats["tulip_red"] = _make_foliage("tulip_red", (0.68, 0.10, 0.10), (0.84, 0.22, 0.15), translucent=0.40, rough=0.44)
    mats["tulip_yellow"] = _make_foliage("tulip_yellow", _hex("#8f6f2c"), _hex("#b8953a"), translucent=0.36, rough=0.46)

    mats["spray_camphor"] = _make_alpha_foliage("spray_camphor", "leaf_spray_camphor.png", translucent=0.34, rough=0.48)
    mats["spray_ginkgo"] = _make_alpha_foliage(
        "spray_ginkgo", "leaf_spray_ginkgo.png", translucent=0.30, rough=0.52,
        tint_var=0.14, hue_shift=0.486, hue_var=0.018, sat_mult=0.56, val_mult=0.74,
        translucent_darken=0.70, tint_col=_hex("#8a6530"), tint_fac=0.24,
    )
    mats["spray_sakura"] = _make_alpha_foliage("spray_sakura", "leaf_spray_sakura.png", translucent=0.44, rough=0.46)
    mats["spray_magnolia"] = _make_alpha_foliage("spray_magnolia", "leaf_spray_magnolia.png", translucent=0.40, rough=0.48)
    mats["spray_willow"] = _make_alpha_foliage("spray_willow", "leaf_spray_willow.png", translucent=0.38, rough=0.48)
    mats["grass_tuft_alpha"] = _make_alpha_foliage("grass_tuft_alpha", "grass_tuft_alpha.png", translucent=0.36, rough=0.65, tint_var=0.18)

    # 8. All Pre-generated 2K Signage, Matte Fabric Banners, Crimson Plaques & Corridor Honor Boards
    for png in sorted(SIGNS_DIR.glob("*.png")):
        stem = png.stem
        is_lit = stem.startswith("shop_") or stem in ("bus_stop", "shuiyunshu_gate_plaque")
        is_banner = "banner" in stem
        is_locker = stem == "corridor_lockers_orange"
        mats[f"sign_{stem}"] = make_image_material(
            f"sign_{stem}", png,
            roughness=0.88 if is_banner else (0.34 if is_locker else (0.42 if is_lit else 0.62)),
            emission=1.6 if is_lit else 0.0,
            metallic=0.0 if is_banner else (0.14 if is_locker else (0.12 if "plaque" in stem else 0.02)),
            specular=0.08 if is_banner else (0.38 if is_locker else 0.25),
            sheen=0.35 if is_banner else 0.0,
            sheen_rough=0.72,
            repeat=is_locker,
        )

    # 9. Winter Snow, Slush, Frosted Ice & Warm Classroom Glow PBR Materials
    _make_winter_snow_materials(mats)

    return mats
