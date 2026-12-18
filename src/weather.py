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
            matrix=Matrix.Translation((-120.0, 220.0, 345.0)) @ Matrix.Diagonal((2600.0, 2600.0, 155.0, 1.0)),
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


def _configure_cloud_shader(mat, *, density=0.022, coverage=0.48, color=(0.98, 0.96, 0.94),
                            anisotropy=0.62, emission_col=(1.0, 0.52, 0.24), emission_str=0.0):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*color, 1.0)
    vol.inputs["Anisotropy"].default_value = anisotropy
    vol.inputs["Emission Color"].default_value = (*emission_col, 1.0)
    vol.inputs["Emission Strength"].default_value = emission_str

    tc = nt.nodes.new("ShaderNodeTexCoord")
    # Use Generated [0..1] across the 2600m cloud box so Scale=5.5 gives true 450m billowing cumulus clouds!
    mul_xy = nt.nodes.new("ShaderNodeVectorMath")
    mul_xy.operation = "MULTIPLY"
    mul_xy.inputs[1].default_value = (1.0, 1.0, 0.35)
    nt.links.new(tc.outputs["Generated"], mul_xy.inputs[0])

    n_big = nt.nodes.new("ShaderNodeTexNoise")
    n_big.inputs["Scale"].default_value = 6.2
    n_big.inputs["Detail"].default_value = 8.0
    n_big.inputs["Roughness"].default_value = 0.60
    nt.links.new(mul_xy.outputs["Vector"], n_big.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 18.0
    n_fine.inputs["Detail"].default_value = 7.0
    n_fine.inputs["Roughness"].default_value = 0.65
    nt.links.new(mul_xy.outputs["Vector"], n_fine.inputs["Vector"])

    # Combine billowing cumulus lobes + wispy ragged edges
    c_add = nt.nodes.new("ShaderNodeMath")
    c_add.operation = "MULTIPLY_ADD"
    c_add.inputs[1].default_value = 0.25
    nt.links.new(n_fine.outputs["Fac"], c_add.inputs[0])
    nt.links.new(n_big.outputs["Fac"], c_add.inputs[2])

    # Vertical dome envelope (soft flat cloud bottom, puffy towering top, fade cleanly at top/bottom Z)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    z_sub = nt.nodes.new("ShaderNodeMath")
    z_sub.operation = "SUBTRACT"
    z_sub.inputs[1].default_value = 0.40
    nt.links.new(sep.outputs["Z"], z_sub.inputs[0])

    z_abs = nt.nodes.new("ShaderNodeMath")
    z_abs.operation = "ABSOLUTE"
    nt.links.new(z_sub.outputs["Value"], z_abs.inputs[0])

    z_env = nt.nodes.new("ShaderNodeMapRange")
    z_env.inputs["From Min"].default_value = 0.0
    z_env.inputs["From Max"].default_value = 0.42
    z_env.inputs["To Min"].default_value = 1.0
    z_env.inputs["To Max"].default_value = 0.0
    nt.links.new(z_abs.outputs["Value"], z_env.inputs["Value"])

    # Sharp sculpted cumulus cloud boundaries with clean open blue sky gaps between clouds!
    cov_map = nt.nodes.new("ShaderNodeMapRange")
    cov_map.inputs["From Min"].default_value = max(0.46, 0.96 - coverage * 0.72)
    cov_map.inputs["From Max"].default_value = min(0.88, 1.08 - coverage * 0.56)
    cov_map.inputs["To Min"].default_value = 0.0
    cov_map.inputs["To Max"].default_value = density
    nt.links.new(c_add.outputs["Value"], cov_map.inputs["Value"])

    dens_mul = nt.nodes.new("ShaderNodeMath")
    dens_mul.operation = "MULTIPLY"
    nt.links.new(cov_map.outputs["Result"], dens_mul.inputs[0])
    nt.links.new(z_env.outputs["Result"], dens_mul.inputs[1])

    nt.links.new(dens_mul.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])


def set_ground_wetness(wetness=0.0):
    """Modulates puddles & specular gloss on asphalt, plaza pavers, and sidewalks for post-rain / sunset reflections."""
    wetness = max(0.0, min(1.0, float(wetness)))
    targets = ("asphalt_worn", "paver_plaza", "paver_dark", "concrete_sidewalk")
    for mname in targets:
        mat = bpy.data.materials.get(mname)
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        for nd in nt.nodes:
            if nd.name == "Wetness_Amount":
                nd.outputs[0].default_value = wetness
            elif nd.type == "BSDF_PRINCIPLED":
                # Subtle clearcoat water film when wet
                nd.inputs["Coat Weight"].default_value = 0.85 * wetness
                nd.inputs["Coat Roughness"].default_value = 0.03 + 0.05 * (1.0 - wetness)


def set_night_lights(strength_mult=1.0, is_evening=False):
    """Scales interior room glow, corridor ceiling lights, streetlamps & lakeside LED strips by weather/time."""
    cfg = {
        "warm_interior_lit": (2.2, 11.5),
        "lamp_warm": (5.0, 18.0),
        "corridor_led_warm": (3.0, 14.0),
        "lakeside_led_gold": (0.0, 16.0),
    }
    for mname, (day_e, eve_e) in cfg.items():
        mat = bpy.data.materials.get(mname)
        if not mat or not mat.use_nodes:
            continue
        for nd in mat.node_tree.nodes:
            if nd.type == "BSDF_PRINCIPLED":
                val = (eve_e if is_evening else day_e) * strength_mult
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
        # Dramatic golden-orange Xiangyang sunset with fiery coral-gold 3D clouds & glowing sun disk!
        sky.sun_size = math.radians(3.2)
        sky.sun_intensity = 1.65
        sky.sun_elevation = math.radians(4.5)
        sky.sun_rotation = math.radians(82.0)
        sky.air_density = 1.65
        sky.dust_density = 2.80
        sky.ozone_density = 3.40
        bg.inputs["Strength"].default_value = 0.96
        _configure_cloud_shader(
            cloud_mat, density=0.048, coverage=0.42,
            color=(1.0, 0.74, 0.56), anisotropy=0.78,
            emission_col=(1.0, 0.36, 0.12), emission_str=0.0058,
        )
        scene.view_settings.exposure = -1.60
        mist_col = (0.94, 0.52, 0.28, 1.0)
        mist_fac = 0.24
        set_ground_wetness(0.52)
        set_night_lights(0.95, is_evening=True)

    elif preset == "dusk_bluehour":
        # Rich cobalt-violet twilight blue hour with glowing pink-amber western clouds & campus night glow!
        sky.sun_size = math.radians(1.8)
        sky.sun_intensity = 0.50
        sky.sun_elevation = math.radians(0.8)
        sky.sun_rotation = math.radians(96.0)
        sky.air_density = 1.75
        sky.dust_density = 2.10
        sky.ozone_density = 4.60
        bg.inputs["Strength"].default_value = 0.42
        _configure_cloud_shader(
            cloud_mat, density=0.036, coverage=0.40,
            color=(0.76, 0.64, 0.82), anisotropy=0.70,
            emission_col=(0.98, 0.36, 0.42), emission_str=0.0020,
        )
        scene.view_settings.exposure = -0.35
        mist_col = (0.16, 0.19, 0.34, 1.0)
        mist_fac = 0.28
        set_ground_wetness(0.42)
        set_night_lights(1.25, is_evening=True)

    elif preset == "after_rain":
        # Dramatic post-rain broken storm clouds + sunlit blue patches + mirror-like wet puddles (step_37.png)!
        sky.sun_size = math.radians(3.2)
        sky.sun_intensity = 1.05
        sky.sun_elevation = math.radians(24.0)
        sky.sun_rotation = math.radians(135.0)
        sky.air_density = 1.35
        sky.dust_density = 1.40
        sky.ozone_density = 2.00
        bg.inputs["Strength"].default_value = 0.76
        _configure_cloud_shader(
            cloud_mat, density=0.055, coverage=0.58,
            color=(0.86, 0.89, 0.94), anisotropy=0.62,
            emission_col=(0.70, 0.78, 0.88), emission_str=0.0008,
        )
        scene.view_settings.exposure = -2.15
        mist_col = (0.58, 0.66, 0.78, 1.0)
        mist_fac = 0.22
        set_ground_wetness(0.88)
        set_night_lights(0.45, is_evening=False)

    else:  # golden_clouds — vivid deep-blue Nishita sky + towering sunlit white cumulus clouds (step_50.png)!
        sky.sun_size = math.radians(1.4)
        sky.sun_intensity = 1.25
        sky.sun_elevation = math.radians(28.0)
        sky.sun_rotation = math.radians(130.0)
        sky.air_density = 1.05
        sky.dust_density = 0.75
        sky.ozone_density = 3.20   # Richer vivid sapphire blue sky!
        bg.inputs["Strength"].default_value = 0.82
        _configure_cloud_shader(
            cloud_mat, density=0.058, coverage=0.36,
            color=(1.0, 0.99, 0.97), anisotropy=0.64,
            emission_col=(1.0, 0.99, 0.96), emission_str=0.0018,
        )
        scene.view_settings.exposure = -2.45
        mist_col = (0.62, 0.76, 0.92, 1.0)
        mist_fac = 0.14
        set_ground_wetness(0.10)
        set_night_lights(0.35, is_evening=False)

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
    glare.threshold = 1.35 if preset in ("sunset_glow", "dusk_bluehour") else 1.8
    glare.mix = -0.76
    glare.size = 8
    cnt.links.new(mist_mix.outputs["Image"], glare.inputs["Image"])

    comp = cnt.nodes.new("CompositorNodeComposite")
    cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])
