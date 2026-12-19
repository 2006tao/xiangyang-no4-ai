"""Physical Weather, Sun Disk, 3D Volumetric Cloud Canopy & Time-of-Day Engine
for Blender 4.5 Cycles NVIDIA OptiX.

Presets:
  - sunset_glow   : Fiery Xiangyang golden sunset (low physical Nishita sun disk, golden-pink
                    volumetric 3D clouds, rain-dampened reflective granite plaza, warm corridor lights)
  - golden_clouds : Crisp vivid blue Nishita sky + towering sunlit white 3D cumulus cloud deck
  - dusk_bluehour : Deep twilight blue hour, glowing horizon band, warm lakeside LED strips,
                    lit corridors, and cozy apartment windows across Shuiyunshu Phase 3
  - after_rain    : Dramatic post-rain silver-gold storm clouds breaking to sunlight + wet puddles
                    reflecting buildings, trees, and warm lights across roads & plazas
  - winter_snow   : Crisp low-angle winter afternoon Nishita sky, pale silver-gold sun casting
                    vivid cool-blue shadows on fresh snow, broken winter clouds & warm campus glow
"""
import math
import bmesh
import bpy
from mathutils import Matrix


def _ensure_cloud_layer(scene):
    """Creates (or retrieves) a physical 3D volumetric cloud slab spanning the sky dome."""
    obj = bpy.data.objects.get("Weather_3D_Clouds")
    if obj is None:
        bm = bmesh.new()
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((-120.0, 220.0, 380.0)) @ Matrix.Diagonal((3600.0, 3600.0, 190.0, 1.0)),
        )
        me = bpy.data.meshes.new("Weather_3D_Clouds_Mesh")
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new("Weather_3D_Clouds", me)
        scene.collection.objects.link(obj)
        # Keep clouds non-interfering with camera clipping & fast to evaluate
        obj.visible_shadow = True
        obj.visible_diffuse = True
        obj.visible_glossy = True

    mat = bpy.data.materials.get("Weather_Volumetric_Clouds_Mat")
    if mat is None:
        mat = bpy.data.materials.new("Weather_Volumetric_Clouds_Mat")
        mat.use_nodes = True
    if not obj.data.materials:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat
    return obj, mat


def _configure_cloud_shader(mat, *, density=0.055, coverage=0.40,
                            top_col=(0.98, 0.97, 0.95), base_col=None,
                            anisotropy=0.66,
                            emission_base=(1.0, 0.52, 0.24), emission_top=None,
                            emission_str=0.0, warp_strength=0.15):
    nt = mat.node_tree
    nt.nodes.clear()
    if base_col is None:
        base_col = tuple(c * 0.82 for c in top_col)
    if emission_top is None:
        emission_top = top_col

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Anisotropy"].default_value = anisotropy
    vol.inputs["Emission Strength"].default_value = emission_str

    tc = nt.nodes.new("ShaderNodeTexCoord")
    # Horizontal drift stretch + gentle domain warp so cumulus breaks into organic wispy clusters
    mul_xy = nt.nodes.new("ShaderNodeVectorMath")
    mul_xy.operation = "MULTIPLY"
    mul_xy.inputs[1].default_value = (1.15, 0.88, 0.30)
    nt.links.new(tc.outputs["Generated"], mul_xy.inputs[0])

    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 3.4
    n_warp.inputs["Detail"].default_value = 4.0
    n_warp.inputs["Roughness"].default_value = 0.55
    nt.links.new(mul_xy.outputs["Vector"], n_warp.inputs["Vector"])

    warp_shift = nt.nodes.new("ShaderNodeVectorMath")
    warp_shift.operation = "ADD"
    warp_shift.inputs[1].default_value = (-0.5, -0.5, -0.5)
    nt.links.new(n_warp.outputs["Color"], warp_shift.inputs[0])

    warp_scale = nt.nodes.new("ShaderNodeVectorMath")
    warp_scale.operation = "SCALE"
    warp_scale.inputs["Scale"].default_value = warp_strength
    nt.links.new(warp_shift.outputs["Vector"], warp_scale.inputs[0])

    warped_vec = nt.nodes.new("ShaderNodeVectorMath")
    warped_vec.operation = "ADD"
    nt.links.new(mul_xy.outputs["Vector"], warped_vec.inputs[0])
    nt.links.new(warp_scale.outputs["Vector"], warped_vec.inputs[1])

    # 3-scale layered cumulus: macro banks + billowing lobes + wispy feathered fringes
    n_big = nt.nodes.new("ShaderNodeTexNoise")
    n_big.inputs["Scale"].default_value = 4.8
    n_big.inputs["Detail"].default_value = 6.0
    n_big.inputs["Roughness"].default_value = 0.58
    nt.links.new(warped_vec.outputs["Vector"], n_big.inputs["Vector"])

    n_mid = nt.nodes.new("ShaderNodeTexNoise")
    n_mid.inputs["Scale"].default_value = 11.5
    n_mid.inputs["Detail"].default_value = 8.0
    n_mid.inputs["Roughness"].default_value = 0.64
    nt.links.new(warped_vec.outputs["Vector"], n_mid.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 26.0
    n_fine.inputs["Detail"].default_value = 7.0
    n_fine.inputs["Roughness"].default_value = 0.68
    nt.links.new(warped_vec.outputs["Vector"], n_fine.inputs["Vector"])

    # Combine macro (0.58) + mid billowing (0.28) + wispy fringe (0.14)
    c_mid = nt.nodes.new("ShaderNodeMath")
    c_mid.operation = "MULTIPLY_ADD"
    c_mid.inputs[1].default_value = 0.28
    nt.links.new(n_mid.outputs["Fac"], c_mid.inputs[0])

    c_fine = nt.nodes.new("ShaderNodeMath")
    c_fine.operation = "MULTIPLY"
    c_fine.inputs[1].default_value = 0.14
    nt.links.new(n_fine.outputs["Fac"], c_fine.inputs[0])
    nt.links.new(c_fine.outputs["Value"], c_mid.inputs[2])

    c_tot = nt.nodes.new("ShaderNodeMath")
    c_tot.operation = "MULTIPLY_ADD"
    c_tot.inputs[1].default_value = 0.58
    nt.links.new(n_big.outputs["Fac"], c_tot.inputs[0])
    nt.links.new(c_mid.outputs["Value"], c_tot.inputs[2])

    # Vertical envelope (soft flat cloud bottom, puffy layered top) + Z height color gradient
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    z_bot = nt.nodes.new("ShaderNodeMapRange")
    z_bot.interpolation_type = "SMOOTHSTEP"
    z_bot.inputs["From Min"].default_value = 0.12
    z_bot.inputs["From Max"].default_value = 0.34
    z_bot.inputs["To Min"].default_value = 0.0
    z_bot.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], z_bot.inputs["Value"])

    z_top = nt.nodes.new("ShaderNodeMapRange")
    z_top.interpolation_type = "SMOOTHSTEP"
    z_top.inputs["From Min"].default_value = 0.44
    z_top.inputs["From Max"].default_value = 0.88
    z_top.inputs["To Min"].default_value = 1.0
    z_top.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], z_top.inputs["Value"])

    z_env = nt.nodes.new("ShaderNodeMath")
    z_env.operation = "MULTIPLY"
    nt.links.new(z_bot.outputs["Result"], z_env.inputs[0])
    nt.links.new(z_top.outputs["Result"], z_env.inputs[1])

    # Soft radial XY edge fade so slab boundary is never visible at horizon
    dx = nt.nodes.new("ShaderNodeMath")
    dx.operation = "SUBTRACT"
    dx.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["X"], dx.inputs[0])
    dy = nt.nodes.new("ShaderNodeMath")
    dy.operation = "SUBTRACT"
    dy.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["Y"], dy.inputs[0])
    dx2 = nt.nodes.new("ShaderNodeMath")
    dx2.operation = "MULTIPLY"
    nt.links.new(dx.outputs["Value"], dx2.inputs[0])
    nt.links.new(dx.outputs["Value"], dx2.inputs[1])
    dy2 = nt.nodes.new("ShaderNodeMath")
    dy2.operation = "MULTIPLY"
    nt.links.new(dy.outputs["Value"], dy2.inputs[0])
    nt.links.new(dy.outputs["Value"], dy2.inputs[1])
    r2 = nt.nodes.new("ShaderNodeMath")
    r2.operation = "ADD"
    nt.links.new(dx2.outputs["Value"], r2.inputs[0])
    nt.links.new(dy2.outputs["Value"], r2.inputs[1])
    edge_fade = nt.nodes.new("ShaderNodeMapRange")
    edge_fade.interpolation_type = "SMOOTHSTEP"
    edge_fade.inputs["From Min"].default_value = 0.14
    edge_fade.inputs["From Max"].default_value = 0.24
    edge_fade.inputs["To Min"].default_value = 1.0
    edge_fade.inputs["To Max"].default_value = 0.0
    nt.links.new(r2.outputs["Value"], edge_fade.inputs["Value"])

    # High-contrast smoothstep cumulus boundaries with crisp open sky gaps & wispy feathered rims
    cov_lo = max(0.36, 0.72 - coverage * 0.48)
    cov_hi = min(0.84, cov_lo + 0.18)
    cov_map = nt.nodes.new("ShaderNodeMapRange")
    cov_map.interpolation_type = "SMOOTHSTEP"
    cov_map.inputs["From Min"].default_value = cov_lo
    cov_map.inputs["From Max"].default_value = cov_hi
    cov_map.inputs["To Min"].default_value = 0.0
    cov_map.inputs["To Max"].default_value = density
    nt.links.new(c_tot.outputs["Value"], cov_map.inputs["Value"])

    d1 = nt.nodes.new("ShaderNodeMath")
    d1.operation = "MULTIPLY"
    nt.links.new(cov_map.outputs["Result"], d1.inputs[0])
    nt.links.new(z_env.outputs["Value"], d1.inputs[1])
    dens_mul = nt.nodes.new("ShaderNodeMath")
    dens_mul.operation = "MULTIPLY"
    nt.links.new(d1.outputs["Value"], dens_mul.inputs[0])
    nt.links.new(edge_fade.outputs["Result"], dens_mul.inputs[1])

    # Vertical cloud color & emission gradient (warm lit undersides -> cool/bright upper flanks!)
    z_grad = nt.nodes.new("ShaderNodeMapRange")
    z_grad.interpolation_type = "SMOOTHSTEP"
    z_grad.inputs["From Min"].default_value = 0.22
    z_grad.inputs["From Max"].default_value = 0.68
    nt.links.new(sep.outputs["Z"], z_grad.inputs["Value"])

    col_mix = nt.nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    nt.links.new(z_grad.outputs["Result"], col_mix.inputs[0])
    col_mix.inputs[6].default_value = (*base_col, 1.0)
    col_mix.inputs[7].default_value = (*top_col, 1.0)

    em_mix = nt.nodes.new("ShaderNodeMix")
    em_mix.data_type = "RGBA"
    nt.links.new(z_grad.outputs["Result"], em_mix.inputs[0])
    em_mix.inputs[6].default_value = (*emission_base, 1.0)
    em_mix.inputs[7].default_value = (*emission_top, 1.0)

    nt.links.new(col_mix.outputs[2], vol.inputs["Color"])
    nt.links.new(em_mix.outputs[2], vol.inputs["Emission Color"])
    nt.links.new(dens_mul.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])


def set_ground_wetness(wetness=0.0):
    """Modulates realistic subtle damp puddles & soft sheen on asphalt/stone (never a flooded mirror lake!)."""
    wetness = max(0.0, min(1.0, float(wetness)))
    targets = ("asphalt_worn", "paver_plaza", "paver_dark", "concrete_sidewalk")
    for mname in targets:
        mat = bpy.data.materials.get(mname)
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        for nd in nt.nodes:
            if nd.name == "Wetness_Amount":
                nd.outputs[0].default_value = wetness * 0.65
            elif nd.type == "BSDF_PRINCIPLED":
                # Subtle natural damp sheen (never uniform mirror glass across dry stone!)
                nd.inputs["Coat Weight"].default_value = 0.28 * wetness
                nd.inputs["Coat Roughness"].default_value = 0.14 + 0.12 * (1.0 - wetness)


def set_night_lights(strength_mult=1.0, is_evening=False):
    """Scales interior room glow, corridor ceiling lights, streetlamps & lakeside LED strips by weather/time."""
    cfg = {
        "warm_interior_lit": (0.18, 0.52),
        "glass_shuiyunshu_warm": (0.15, 0.45),
        "lamp_warm": (3.0, 12.0),
        "corridor_led_warm": (1.6, 8.0),
        "lakeside_led_gold": (0.0, 9.5),
    }
    for mname, (day_e, eve_e) in cfg.items():
        mat = bpy.data.materials.get(mname)
        if not mat or not mat.use_nodes:
            continue
        for nd in mat.node_tree.nodes:
            if nd.type == "BSDF_PRINCIPLED":
                val = (eve_e if is_evening else day_e) * strength_mult
                if mname == "warm_interior_lit":
                    val = min(0.65, val)
                elif mname == "glass_shuiyunshu_warm":
                    val = min(0.55, val)
                nd.inputs["Emission Strength"].default_value = val


def setup_weather(scene, preset="sunset_glow"):
    """Configures physical Nishita sky (with real sun disk!), 3D volumetric clouds,
    atmospheric mist, wet ground reflections, evening lights, and AgX filmic color."""
    world = scene.world or bpy.data.worlds.new("XiangyangWeatherWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True

    # Remove any legacy manual Sun lights (Nishita physical sun disk handles both sky & crisp direct sun!)
    for obj in list(scene.objects):
        if obj.type == "LIGHT" and obj.name.startswith("Sun_"):
            bpy.data.objects.remove(obj, do_unlink=True)

    # Enable volumetric bounces for luminous golden-rimmed clouds!
    scene.cycles.volume_bounces = 2
    scene.cycles.volume_step_rate = 2.5
    scene.cycles.volume_max_steps = 96

    cloud_obj, cloud_mat = _ensure_cloud_layer(scene)
    cloud_obj.hide_render = False

    if preset == "sunset_glow":
        # Layered Xiangyang golden sunset (~8.5° raking shadows, steel-blue zenith, coral-apricot cloud undersides)
        sky.sun_size = math.radians(2.2)
        sky.sun_intensity = 1.45
        sky.sun_elevation = math.radians(8.5)
        sky.sun_rotation = math.radians(82.0)
        sky.air_density = 1.35
        sky.dust_density = 1.75
        sky.ozone_density = 5.20
        bg.inputs["Strength"].default_value = 0.86
        _configure_cloud_shader(
            cloud_mat, density=0.056, coverage=0.40,
            top_col=(0.82, 0.84, 0.92), base_col=(0.98, 0.60, 0.42),
            anisotropy=0.76,
            emission_base=(1.0, 0.44, 0.20), emission_top=(0.56, 0.42, 0.58),
            emission_str=0.0046, warp_strength=0.18,
        )
        scene.view_settings.exposure = -2.35
        mist_col = (0.76, 0.56, 0.48, 1.0)
        mist_fac = 0.16
        set_ground_wetness(0.16)
        set_night_lights(0.95, is_evening=True)

    elif preset == "dusk_bluehour":
        # Rich cobalt-violet twilight blue hour with glowing pink-amber western clouds & campus night glow!
        sky.sun_size = math.radians(1.8)
        sky.sun_intensity = 0.50
        sky.sun_elevation = math.radians(0.8)
        sky.sun_rotation = math.radians(96.0)
        sky.air_density = 1.75
        sky.dust_density = 2.00
        sky.ozone_density = 4.90
        bg.inputs["Strength"].default_value = 0.42
        _configure_cloud_shader(
            cloud_mat, density=0.038, coverage=0.40,
            top_col=(0.58, 0.56, 0.78), base_col=(0.86, 0.62, 0.74),
            anisotropy=0.70,
            emission_base=(0.98, 0.36, 0.42), emission_top=(0.30, 0.30, 0.54),
            emission_str=0.0020, warp_strength=0.16,
        )
        scene.view_settings.exposure = -0.35
        mist_col = (0.16, 0.19, 0.34, 1.0)
        mist_fac = 0.26
        set_ground_wetness(0.42)
        set_night_lights(1.25, is_evening=True)

    elif preset == "after_rain":
        # Dramatic post-rain broken storm clouds + sunlit blue patches + mirror-like wet puddles (step_37.png)!
        sky.sun_size = math.radians(3.0)
        sky.sun_intensity = 1.05
        sky.sun_elevation = math.radians(24.0)
        sky.sun_rotation = math.radians(135.0)
        sky.air_density = 1.30
        sky.dust_density = 1.25
        sky.ozone_density = 2.60
        bg.inputs["Strength"].default_value = 0.76
        _configure_cloud_shader(
            cloud_mat, density=0.058, coverage=0.56,
            top_col=(0.92, 0.94, 0.97), base_col=(0.64, 0.69, 0.78),
            anisotropy=0.62,
            emission_base=(0.68, 0.76, 0.86), emission_top=(0.92, 0.95, 0.98),
            emission_str=0.0008, warp_strength=0.16,
        )
        scene.view_settings.exposure = -2.15
        mist_col = (0.58, 0.66, 0.78, 1.0)
        mist_fac = 0.20
        set_ground_wetness(0.88)
        set_night_lights(0.45, is_evening=False)

    elif preset == "winter_snow":
        # Crisp low-angle winter afternoon: pale silver-gold sun + rich cool-blue snow shadows (zero clipped white!)
        sky.sun_size = math.radians(1.3)
        sky.sun_intensity = 1.02
        sky.sun_elevation = math.radians(14.8)
        sky.sun_rotation = math.radians(136.0)
        sky.air_density = 1.05
        sky.dust_density = 0.35
        sky.ozone_density = 5.40
        bg.inputs["Strength"].default_value = 0.72
        _configure_cloud_shader(
            cloud_mat, density=0.068, coverage=0.42,
            top_col=(0.90, 0.93, 0.98), base_col=(0.52, 0.62, 0.76),
            anisotropy=0.66,
            emission_base=(0.58, 0.68, 0.84), emission_top=(0.88, 0.92, 0.98),
            emission_str=0.0010, warp_strength=0.16,
        )
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass
        scene.view_settings.exposure = -3.82
        mist_col = (0.52, 0.66, 0.84, 1.0)
        mist_fac = 0.10
        set_ground_wetness(0.32)
        set_night_lights(0.48, is_evening=True)

    else:  # golden_clouds — clean deep sapphire-cerulean zenith + crisp soft wispy afternoon cumulus
        sky.sun_size = math.radians(1.2)
        sky.sun_intensity = 1.18
        sky.sun_elevation = math.radians(22.0)
        sky.sun_rotation = math.radians(134.0)
        sky.air_density = 0.95
        sky.dust_density = 0.28
        sky.ozone_density = 5.40
        bg.inputs["Strength"].default_value = 0.80
        _configure_cloud_shader(
            cloud_mat, density=0.072, coverage=0.33,
            top_col=(1.0, 0.995, 0.985), base_col=(0.74, 0.81, 0.92),
            anisotropy=0.68,
            emission_base=(0.90, 0.93, 0.98), emission_top=(1.0, 0.99, 0.96),
            emission_str=0.0022, warp_strength=0.14,
        )
        scene.view_settings.exposure = -3.15
        mist_col = (0.48, 0.68, 0.90, 1.0)
        mist_fac = 0.11
        set_ground_wetness(0.0)
        set_night_lights(0.25, is_evening=False)

    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Compositor atmospheric haze + physical cinema bloom/glare (for sun disk & warm lights!)
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.start = 90.0
    world.mist_settings.depth = 1100.0
    world.mist_settings.falloff = "QUADRATIC"

    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()
    rl = cnt.nodes.new("CompositorNodeRLayers")
    mist_mul = cnt.nodes.new("CompositorNodeMath")
    mist_mul.operation = "MULTIPLY"
    mist_mul.inputs[1].default_value = mist_fac
    cnt.links.new(rl.outputs["Mist"], mist_mul.inputs[0])

    mist_mix = cnt.nodes.new("CompositorNodeMixRGB")
    mist_mix.blend_type = "MIX"
    mist_mix.inputs[2].default_value = mist_col
    cnt.links.new(mist_mul.outputs["Value"], mist_mix.inputs["Fac"])
    cnt.links.new(rl.outputs["Image"], mist_mix.inputs[1])

    glare = cnt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    thresh = 1.45 if preset in ("sunset_glow", "dusk_bluehour") else (3.4 if preset == "winter_snow" else 1.9)
    glare_str = 0.06 if preset == "winter_snow" else 0.22
    if "Threshold" in glare.inputs:
        glare.inputs["Threshold"].default_value = thresh
        glare.inputs["Strength"].default_value = glare_str
        glare.inputs["Size"].default_value = 0.78
    else:
        glare.threshold = thresh
        glare.mix = -0.76
        glare.size = 8
    cnt.links.new(mist_mix.outputs["Image"], glare.inputs["Image"])

    comp = cnt.nodes.new("CompositorNodeComposite")
    cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])
