"""Blender 4.5 Cycles NVIDIA OptiX GPU Setup, 4K Poly Haven HDRI World,
Low-Angle Golden Afternoon Sun & AgX Cinema Color Grading."""
import math
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
SKY_DIR = ROOT / "assets" / "sky"


def setup_cycles_optix(scene, samples=64, width=1920, height=1080):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    configured = False
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.refresh_devices()
            gpus = [d for d in prefs.devices if d.type == dev_type]
            if gpus:
                for d in prefs.devices:
                    d.use = (d.type == dev_type)
                scene.cycles.device = "GPU"
                print(f"[Cycles] Enabled {dev_type}: {[d.name for d in gpus]}", flush=True)
                configured = True
                break
        except Exception as exc:
            print(f"[Cycles] {dev_type} unavailable: {exc}", flush=True)
    if not configured:
        scene.cycles.device = "CPU"

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015 if samples >= 64 else 0.03
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPTIX" if configured else "OPENIMAGEDENOISE"
    except Exception:
        pass

    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"

    # AgX Cinema Filmic Color Management (just like Shuimu-Tsinghua!)
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.35


def setup_world_lighting(scene, preset="afternoon_gold"):
    """Configures 4K Poly Haven HDRI + physical low-angle directional sun + subtle atmospheric mist."""
    world = scene.world or bpy.data.worlds.new("XiangyangWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (300, 0)
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.location = (-100, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-360, 0)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-580, 0)

    if preset == "dusk_bluehour":
        hdr = SKY_DIR / "kloofendal_38d_partly_cloudy_puresky.hdr"
        bg_strength = 0.28
        sun_elev, sun_azim = 3.5, 248.0
        sun_energy = 1.6
        sun_color = (1.0, 0.56, 0.28)
        rot_z = math.radians(155.0)
        scene.view_settings.exposure = -0.1
    elif preset == "morning_clear":
        hdr = SKY_DIR / "kloofendal_38d_partly_cloudy_puresky.hdr"
        bg_strength = 1.05
        sun_elev, sun_azim = 30.0, 128.0
        sun_energy = 3.8
        sun_color = (1.0, 0.94, 0.86)
        rot_z = math.radians(40.0)
        scene.view_settings.exposure = -0.55
    else:  # afternoon_gold (signature Shuimu-Tsinghua 15:45 warm side-raking architectural light!)
        hdr = SKY_DIR / "rustig_koppie_puresky.hdr"
        bg_strength = 0.92
        sun_elev, sun_azim = 18.5, 226.0
        sun_energy = 4.4
        sun_color = (1.0, 0.84, 0.64)
        rot_z = math.radians(118.0)
        scene.view_settings.exposure = -0.45

    env.image = bpy.data.images.load(str(hdr), check_existing=True)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, rot_z)
    bg.inputs["Strength"].default_value = bg_strength

    nt.links.new(tc.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Dedicated crisp directional sun matching low-angle golden light
    for obj in list(scene.objects):
        if obj.type == "LIGHT" and obj.name.startswith("Sun_"):
            bpy.data.objects.remove(obj, do_unlink=True)
    sun_data = bpy.data.lights.new("Sun_Xiangyang", type="SUN")
    sun_data.energy = sun_energy
    sun_data.color = sun_color
    sun_data.angle = math.radians(1.15)
    sun_obj = bpy.data.objects.new("Sun_Xiangyang", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(90.0 - sun_elev), 0.0, math.radians(sun_azim))

    # Subtle compositor atmospheric mist + gentle filmic glare
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.start = 85.0
    world.mist_settings.depth = 950.0
    world.mist_settings.falloff = "QUADRATIC"

    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()
    rl = cnt.nodes.new("CompositorNodeRLayers")
    rl.location = (-400, 0)
    mist_mul = cnt.nodes.new("CompositorNodeMath")
    mist_mul.operation = "MULTIPLY"
    mist_mul.inputs[1].default_value = 0.24 if preset != "dusk_bluehour" else 0.34
    cnt.links.new(rl.outputs["Mist"], mist_mul.inputs[0])

    mist_mix = cnt.nodes.new("CompositorNodeMixRGB")
    mist_mix.blend_type = "MIX"
    mist_mix.inputs[2].default_value = (0.68, 0.76, 0.85, 1.0) if preset != "dusk_bluehour" else (0.16, 0.20, 0.30, 1.0)
    cnt.links.new(mist_mul.outputs["Value"], mist_mix.inputs["Fac"])
    cnt.links.new(rl.outputs["Image"], mist_mix.inputs[1])

    glare = cnt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    glare.threshold = 1.6
    glare.mix = -0.82
    glare.size = 7
    cnt.links.new(mist_mix.outputs["Image"], glare.inputs["Image"])

    comp = cnt.nodes.new("CompositorNodeComposite")
    comp.location = (550, 0)
    cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])
