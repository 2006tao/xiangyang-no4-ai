"""Non-destructive normal season look development for the campus master."""
from math import radians, cos, sin, pi
import bpy
from mathutils import Vector
from production import ROOT


def daylight(scene):
    # CC0 Kloofendal, measured maximum u=.5994 v=.71045 (Blender conventions).
    # Limit the solar disk in the world sampler, replace its flux with one matched key.
    scene.world.use_fake_user = True
    w = scene.world = bpy.data.worlds.new('Photo | southeast 38 degrees')
    w.use_nodes = True
    nt = w.node_tree
    new, link = nt.nodes.new, nt.links.new
    az, el = radians(-34), radians(37.88)
    env = new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(str(ROOT/'assets/sky/kloofendal_38d_partly_cloudy_puresky.hdr'),check_existing=True)
    rot = new('ShaderNodeMapping')
    rot.inputs['Rotation'].default_value.z = radians(-35.77)-az
    tc = new('ShaderNodeTexCoord')
    link(tc.outputs['Generated'],rot.inputs[0])
    link(rot.outputs[0],env.inputs[0])
    limit = new('ShaderNodeVectorMath')
    limit.operation = 'MINIMUM'
    limit.inputs[1].default_value = (35,35,35)
    link(env.outputs[0],limit.inputs[0])
    link(limit.outputs[0],nt.nodes['Background'].inputs[0])
    nt.nodes["Background"].inputs["Strength"].default_value = 1.40
    for i,n in enumerate((limit,env,rot,tc)):
        n.location = (-530-i*265,300)
    sun = bpy.data.lights.new('Photo | sun','SUN')
    sun.energy, sun.angle, sun.color = 6.15, radians(.72), (1,.928,.822)
    obj = bpy.data.objects.new(sun.name,sun)
    scene.collection.objects.link(obj)
    obj.location.z = 80
    obj.rotation_euler = Vector((cos(az)*cos(el),sin(az)*cos(el),sin(el))).to_track_quat('Z','Y').to_euler()
    scene.objects['Weather_3D_Clouds'].hide_render = True
    # Physical LINEAR horizon haze masked strictly to geometry (Depth < 4500m) for authentic aerial perspective!
    scene.view_layers[0].use_pass_mist = True
    scene.view_layers[0].use_pass_z = True
    w.mist_settings.start = 135.0
    w.mist_settings.depth = 1480.0
    w.mist_settings.falloff = 'LINEAR'
    scene.render.use_compositing = True
    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()
    rl = cnt.nodes.new('CompositorNodeRLayers')
    is_geo = cnt.nodes.new('CompositorNodeMath')
    is_geo.operation = 'LESS_THAN'
    is_geo.inputs[1].default_value = 4500.0
    mask_m = cnt.nodes.new('CompositorNodeMath')
    mask_m.operation = 'MULTIPLY'
    mul = cnt.nodes.new('CompositorNodeMath')
    mul.operation = 'MULTIPLY'
    mul.inputs[1].default_value = 0.34
    mix = cnt.nodes.new('CompositorNodeMixRGB')
    mix.blend_type = 'MIX'
    mix.inputs[2].default_value = (0.74, 0.79, 0.85, 1.0)
    comp = cnt.nodes.new('CompositorNodeComposite')
    cnt.links.new(rl.outputs['Depth'], is_geo.inputs[0])
    cnt.links.new(rl.outputs['Mist'], mask_m.inputs[0])
    cnt.links.new(is_geo.outputs['Value'], mask_m.inputs[1])
    cnt.links.new(mask_m.outputs['Value'], mul.inputs[0])
    cnt.links.new(mul.outputs['Value'], mix.inputs['Fac'])
    cnt.links.new(rl.outputs['Image'], mix.inputs[1])
    cnt.links.new(mix.outputs['Image'], comp.inputs['Image'])
    scene.view_settings.exposure = -.18
    scene.cycles.max_bounces = 12
    scene.cycles.diffuse_bounces = 10
    scene.cycles.glossy_bounces = 6
    scene.cycles.sample_clamp_indirect = 10
    scene.cycles.transparent_max_bounces = 48


def nodes(mat, kind):
    return [n for n in mat.node_tree.nodes if n.type==kind]


def foliage():
    for m in bpy.data.materials:
        if not m.name.startswith('spray_'):
            continue
        species = 'ginkgo' if 'ginkgo' in m.name else 'willow' if 'willow' in m.name else 'broadleaf'
        tex = nodes(m,'TEX_IMAGE')[0]
        tex.image = bpy.data.images.load(str(ROOT/'viewer'/(species+'.webp')),check_existing=True)
        # The WebGL source stores independent RGB edge bleed and alpha.
        tex.image.alpha_mode = 'CHANNEL_PACKED'
        alpha = m.node_tree.nodes.new('ShaderNodeMath')
        alpha.operation = 'GREATER_THAN'
        alpha.inputs[1].default_value = .38
        alpha.location = (-50,-520)
        dest = tex.outputs['Alpha'].links[0].to_socket
        m.node_tree.links.new(tex.outputs['Alpha'],alpha.inputs[0])
        m.node_tree.links.new(alpha.outputs[0],dest)
        hue = nodes(m,'HUE_SAT')[0]
        hue.inputs['Saturation'].default_value = .88
        if species == 'ginkgo':
            for n in nodes(m,'MAP_RANGE'):
                if n.inputs['To Max'].default_value > .6:
                    n.inputs['To Min'].default_value = .76
                    n.inputs['To Max'].default_value = 1.12
            for n in nodes(m,'MIX'):
                if n.inputs[0].default_value < .5:
                    n.inputs[0].default_value = .05


def ripples():
    water = bpy.data.materials['water_lake']
    nt = water.node_tree
    ramp = nodes(water,'MAP_RANGE')[0]
    ramp.inputs['To Min'].default_value = .024
    ramp.inputs['To Max'].default_value = .074
    bump = nodes(water,'BUMP')[0]
    bump.inputs['Distance'].default_value = .044
    # Modulate ripple strength by broad wind-streak patches so glassy calm bands alternate with rippled water.
    geo = nodes(water, 'NEW_GEOMETRY')[0]
    vm = nt.nodes.new('ShaderNodeVectorMath'); vm.operation = 'MULTIPLY'
    vm.inputs[1].default_value = (0.045, 0.14, 1.0)
    nt.links.new(geo.outputs['Position'], vm.inputs[0])
    nw = nt.nodes.new('ShaderNodeTexNoise')
    nw.inputs['Scale'].default_value = 1.1; nw.inputs['Detail'].default_value = 3.0
    nt.links.new(vm.outputs['Vector'], nw.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = 0.28; mr.inputs['From Max'].default_value = 0.72
    mr.inputs['To Min'].default_value = 0.42; mr.inputs['To Max'].default_value = 0.94
    nt.links.new(nw.outputs['Fac'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], bump.inputs['Strength'])
    for n in nodes(water,'TEX_NOISE'):
        if n != nw and n.inputs['Scale'].default_value > 4:
            n.inputs['Scale'].default_value = 22.0
            n.inputs['Detail'].default_value = 3.5
    bs = nodes(water,'BSDF_PRINCIPLED')[0]
    # Luminous deep-emerald mirror pond balanced for BOTH steep aerials (`aerial_xuehai`) AND low closeups (`inside.png`)!
    bs.inputs['Base Color'].default_value = (.0065, .0162, .0124, 1)
    bs.inputs['IOR'].default_value = 1.345
    bs.inputs['Specular IOR Level'].default_value = 0.82
    _mul_ao(nt, bs, dist=0.80, dark=0.45)


def patina(mat, texture, repeat, amount, factor, depth):
    """Mix a box-projected measured surface into the material's existing metric courses."""
    nt = mat.node_tree
    new, link = nt.nodes.new, nt.links.new
    bs = nodes(mat,'BSDF_PRINCIPLED')[0]
    pos = new('ShaderNodeNewGeometry')
    scale = new('ShaderNodeVectorMath')
    scale.operation = 'SCALE'
    scale.inputs['Scale'].default_value = 1/repeat
    tex = new('ShaderNodeTexImage')
    tex.projection, tex.projection_blend = 'BOX',.25
    tex.image = bpy.data.images.load(str(texture),check_existing=True)
    link(pos.outputs['Position'],scale.inputs[0])
    link(scale.outputs[0],tex.inputs[0])
    value = new('ShaderNodeRGBToBW')
    link(tex.outputs[0],value.inputs[0])
    strength = new('ShaderNodeMapRange')
    strength.inputs['From Min'].default_value = .032
    strength.inputs['From Max'].default_value = .39
    strength.inputs['To Min'].default_value = factor-amount
    strength.inputs['To Max'].default_value = factor+amount
    link(value.outputs[0],strength.inputs[0])
    tint = new('ShaderNodeVectorMath')
    tint.operation = 'SCALE'
    color = bs.inputs['Base Color']
    if color.is_linked:
        link(color.links[0].from_socket,tint.inputs[0])
    else:
        tint.inputs[0].default_value = color.default_value[:3]
    link(strength.outputs[0],tint.inputs['Scale'])
    link(tint.outputs[0],color)
    bump = new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .42
    bump.inputs['Distance'].default_value = depth
    link(value.outputs[0],bump.inputs['Height'])
    if bs.inputs['Normal'].is_linked:
        link(bs.inputs['Normal'].links[0].from_socket,bump.inputs['Normal'])
    link(bump.outputs[0],bs.inputs['Normal'])
    for i,n in enumerate((pos,scale,tex,value,strength,tint,bump)):
        n.location = (-1410+260*i,990)
    bump.location.y -= 400


def finishes():
    from production import input_dir
    pbr = ROOT/'assets/pbr'
    mats = bpy.data.materials
    # Natural Hubei Zoysia lawn: leafy_grass patina + macro mowing/patchiness + Sheen fuzz + crisp blade bump + curb AO
    patina(mats['lawn_grass'],input_dir('pbr_hq')/'leafy_grass_diff.jpg',4.2,.28,.92,.045)
    bs_ln = nodes(mats['lawn_grass'], 'BSDF_PRINCIPLED')[0]
    nt_ln = mats['lawn_grass'].node_tree
    bs_ln.inputs['Roughness'].default_value = 0.88
    bs_ln.inputs['Specular IOR Level'].default_value = 0.20
    if 'Sheen Weight' in bs_ln.inputs:
        bs_ln.inputs['Sheen Weight'].default_value = 0.06
        bs_ln.inputs['Sheen Roughness'].default_value = 0.72
        bs_ln.inputs['Sheen Tint'].default_value = (0.24, 0.34, 0.16, 1.0)
    hs_ln = nt_ln.nodes.new('ShaderNodeHueSaturation')
    hs_ln.inputs['Saturation'].default_value = 0.86
    hs_ln.inputs['Value'].default_value = 0.90
    nt_ln.links.new(bs_ln.inputs['Base Color'].links[0].from_socket, hs_ln.inputs['Color'])
    geo_ln = nt_ln.nodes.new('ShaderNodeNewGeometry')
    # Macro lawn variation + subtle directional mowing bands (eliminates billiard-felt look in aerials dorms_overview / track_courts / lab_houde!)
    n_mac = nt_ln.nodes.new('ShaderNodeTexNoise'); n_mac.inputs['Scale'].default_value = 0.12; n_mac.inputs['Detail'].default_value = 6.0
    nt_ln.links.new(geo_ln.outputs['Position'], n_mac.inputs['Vector'])
    n_m2 = nt_ln.nodes.new('ShaderNodeTexNoise'); n_m2.inputs['Scale'].default_value = 0.95; n_m2.inputs['Detail'].default_value = 5.0
    nt_ln.links.new(geo_ln.outputs['Position'], n_m2.inputs['Vector'])
    w_mow = nt_ln.nodes.new('ShaderNodeTexWave'); w_mow.wave_type = 'BANDS'; w_mow.bands_direction = 'X'
    w_mow.inputs['Scale'].default_value = 0.11; w_mow.inputs['Distortion'].default_value = 0.35
    nt_ln.links.new(geo_ln.outputs['Position'], w_mow.inputs['Vector'])
    mix_m1 = nt_ln.nodes.new('ShaderNodeMath'); mix_m1.operation = 'MULTIPLY_ADD'; mix_m1.inputs[1].default_value = 0.55
    nt_ln.links.new(n_mac.outputs['Fac'], mix_m1.inputs[0])
    mul_m2 = nt_ln.nodes.new('ShaderNodeMath'); mul_m2.operation = 'MULTIPLY'; mul_m2.inputs[1].default_value = 0.30
    nt_ln.links.new(n_m2.outputs['Fac'], mul_m2.inputs[0])
    nt_ln.links.new(mul_m2.outputs['Value'], mix_m1.inputs[2])
    mix_m3 = nt_ln.nodes.new('ShaderNodeMath'); mix_m3.operation = 'MULTIPLY_ADD'; mix_m3.inputs[1].default_value = 0.15
    nt_ln.links.new(w_mow.outputs['Fac'], mix_m3.inputs[0])
    nt_ln.links.new(mix_m1.outputs['Value'], mix_m3.inputs[2])
    mr_mac = nt_ln.nodes.new('ShaderNodeMapRange')
    mr_mac.inputs['From Min'].default_value = 0.25; mr_mac.inputs['From Max'].default_value = 0.78
    mr_mac.inputs['To Min'].default_value = 0.76; mr_mac.inputs['To Max'].default_value = 1.18
    nt_ln.links.new(mix_m3.outputs['Value'], mr_mac.inputs['Value'])
    sc_mac = nt_ln.nodes.new('ShaderNodeVectorMath'); sc_mac.operation = 'SCALE'
    nt_ln.links.new(hs_ln.outputs['Color'], sc_mac.inputs[0])
    nt_ln.links.new(mr_mac.outputs['Result'], sc_mac.inputs['Scale'])
    nt_ln.links.new(sc_mac.outputs[0], bs_ln.inputs['Base Color'])
    n_bl = nt_ln.nodes.new('ShaderNodeTexNoise'); n_bl.inputs['Scale'].default_value = 95.0; n_bl.inputs['Detail'].default_value = 8.0
    nt_ln.links.new(geo_ln.outputs['Position'], n_bl.inputs['Vector'])
    bp_ln = nt_ln.nodes.new('ShaderNodeBump'); bp_ln.inputs['Strength'].default_value = 0.44; bp_ln.inputs['Distance'].default_value = 0.030
    nt_ln.links.new(n_bl.outputs['Fac'], bp_ln.inputs['Height'])
    if bs_ln.inputs['Normal'].is_linked:
        nt_ln.links.new(bs_ln.inputs['Normal'].links[0].from_socket, bp_ln.inputs['Normal'])
    nt_ln.links.new(bp_ln.outputs['Normal'], bs_ln.inputs['Normal'])
    _mul_ao(nt_ln, bs_ln, dist=0.55, dark=0.58)

    for key in ['granite_grey','granite_warm','stucco_cream','mingde_grey_pier','plaza_grey_inlay',
                'paver_plaza','paver_dark','paver_granite_grid','stone_light','stone_step','concrete_sidewalk','white_marble']:
        if key not in mats:
            continue
        mat = mats[key]
        ground = key in ('concrete_sidewalk','paver_plaza','paver_dark','paver_granite_grid','stone_step','plaza_grey_inlay')
        for brick in nodes(mat,'TEX_BRICK'):
            brick.inputs['Mortar Size'].default_value = .0072 if ground else .0048
        patina(mat,pbr/('concrete_floor_worn_02_albedo.jpg' if ground else 'concrete_wall_004_albedo.jpg'),
               5.88 if ground else 4.6,.38 if ground else .19,0.83 if key == 'stone_light' else 1.0,.007 if ground else .003)
        bs_m = nodes(mat, 'BSDF_PRINCIPLED')[0]
        if key in ('paver_dark', 'stone_light'):
            bs_m.inputs['Roughness'].default_value = 0.66 if key == 'paver_dark' else 0.60
            bs_m.inputs['Coat Weight'].default_value = 0.0
        _mul_ao(mat.node_tree, bs_m, dist=0.55 if not ground else 0.42, dark=0.70 if key == 'white_marble' else (0.66 if ground else 0.74))
        # Natural architectural weathering on vertical stone/stucco facades (P2 realism):
        # ground rain-splash grime (z < 0.95m) + vertical rainwater runoff streaks + per-ashlar-block tonal/roughness variation!
        if not ground and key in ('granite_grey', 'granite_warm', 'stucco_cream', 'mingde_grey_pier', 'stone_light', 'white_marble'):
            nt_w = mat.node_tree
            geo_w = nt_w.nodes.new('ShaderNodeNewGeometry')
            sep_w = nt_w.nodes.new('ShaderNodeSeparateXYZ')
            nt_w.links.new(geo_w.outputs['Position'], sep_w.inputs['Vector'])
            # Ground splash darkening near z = 0..0.95m
            spl_mr = nt_w.nodes.new('ShaderNodeMapRange')
            spl_mr.inputs['From Min'].default_value = 0.04; spl_mr.inputs['From Max'].default_value = 0.95
            spl_mr.inputs['To Min'].default_value = 0.78 if key != 'white_marble' else 0.88
            spl_mr.inputs['To Max'].default_value = 1.0
            nt_w.links.new(sep_w.outputs['Z'], spl_mr.inputs['Value'])
            # Vertically stretched rain-runoff streaks under sills & parapets
            str_v = nt_w.nodes.new('ShaderNodeVectorMath'); str_v.operation = 'MULTIPLY'
            str_v.inputs[1].default_value = (0.58, 0.58, 0.075)
            nt_w.links.new(geo_w.outputs['Position'], str_v.inputs[0])
            n_str = nt_w.nodes.new('ShaderNodeTexNoise'); n_str.inputs['Scale'].default_value = 1.1; n_str.inputs['Detail'].default_value = 5.0; n_str.inputs['Roughness'].default_value = 0.65
            nt_w.links.new(str_v.outputs[0], n_str.inputs['Vector'])
            str_mr = nt_w.nodes.new('ShaderNodeMapRange')
            str_mr.inputs['From Min'].default_value = 0.24; str_mr.inputs['From Max'].default_value = 0.76
            str_mr.inputs['To Min'].default_value = 0.86 if key != 'white_marble' else 0.93
            str_mr.inputs['To Max'].default_value = 1.05
            nt_w.links.new(n_str.outputs['Fac'], str_mr.inputs['Value'])
            # Per-panel dry-hung ashlar stone tonal variation (~1.2m x 0.8m blocks -> kills uniform ArchViz smoothness!)
            v_ash = nt_w.nodes.new('ShaderNodeTexVoronoi'); v_ash.inputs['Scale'].default_value = 0.82; v_ash.inputs['Randomness'].default_value = 0.08
            nt_w.links.new(geo_w.outputs['Position'], v_ash.inputs['Vector'])
            sep_a = nt_w.nodes.new('ShaderNodeSeparateColor'); nt_w.links.new(v_ash.outputs['Color'], sep_a.inputs['Color'])
            ash_mr = nt_w.nodes.new('ShaderNodeMapRange')
            ash_mr.inputs['From Min'].default_value = 0.0; ash_mr.inputs['From Max'].default_value = 1.0
            ash_mr.inputs['To Min'].default_value = 0.93 if key != 'white_marble' else 0.96
            ash_mr.inputs['To Max'].default_value = 1.05 if key != 'white_marble' else 1.03
            nt_w.links.new(sep_a.outputs['Red'], ash_mr.inputs['Value'])
            w_m1 = nt_w.nodes.new('ShaderNodeMath'); w_m1.operation = 'MULTIPLY'
            nt_w.links.new(spl_mr.outputs['Result'], w_m1.inputs[0])
            nt_w.links.new(str_mr.outputs['Result'], w_m1.inputs[1])
            w_mul = nt_w.nodes.new('ShaderNodeMath'); w_mul.operation = 'MULTIPLY'
            nt_w.links.new(w_m1.outputs['Value'], w_mul.inputs[0])
            nt_w.links.new(ash_mr.outputs['Result'], w_mul.inputs[1])
            if bs_m.inputs['Base Color'].is_linked:
                sc_w = nt_w.nodes.new('ShaderNodeVectorMath'); sc_w.operation = 'SCALE'
                nt_w.links.new(bs_m.inputs['Base Color'].links[0].from_socket, sc_w.inputs[0])
                nt_w.links.new(w_mul.outputs['Value'], sc_w.inputs['Scale'])
                nt_w.links.new(sc_w.outputs[0], bs_m.inputs['Base Color'])
            # Natural roughness variation across panels & rain streaks (never uniform plastic sheen)
            if not bs_m.inputs['Roughness'].is_linked:
                r_base = bs_m.inputs['Roughness'].default_value
                r_mr = nt_w.nodes.new('ShaderNodeMapRange')
                r_mr.inputs['From Min'].default_value = 0.24; r_mr.inputs['From Max'].default_value = 0.76
                r_mr.inputs['To Min'].default_value = max(0.18, r_base - 0.10)
                r_mr.inputs['To Max'].default_value = min(0.96, r_base + 0.12)
                nt_w.links.new(n_str.outputs['Fac'], r_mr.inputs['Value'])
                nt_w.links.new(r_mr.outputs['Result'], bs_m.inputs['Roughness'])

    # Flush-lift CampusPath_1124148405 (+0.023m) + EXACT raycast-aligned granite paver seam strip extending ALL the way past y=-6.6m (zero north green tail!)
    cp_path = bpy.data.objects.get('CampusPath_1124148405')
    if cp_path:
        cp_path.location.z += 0.023
    if 'paver_plaza' in mats:
        import bmesh as _bm_p
        from geom import add_box as _ab_p, finish_bmesh_object as _fbo_p
        bm_slit = _bm_p.new()
        # Passes dead-center through (-19.08,-73.21), (-20.79,-61.84), (-25.41,-30.90), (-29.50,-2.0) -> 100% sealed end-to-end (zero far-north notch!)
        _ab_p(bm_slit, -23.40, -44.0, 0.054, 0.72, 106.0, 0.066, mat_idx=0, rot_z=0.149)
        _fbo_p(bm_slit, 'Photo | Path Granite Seam Strip', [mats['paver_plaza']], bpy.context.scene.collection, bevel=0.004)

    # Carved Sesame-White (`芝麻白`) granite mineral speckle + dual-scale micro-crevice AO on white_marble!
    if 'white_marble' in mats:
        wm = mats['white_marble']
        nt_wm = wm.node_tree
        bs_wm = nodes(wm, 'BSDF_PRINCIPLED')[0]
        bs_wm.inputs['Roughness'].default_value = 0.46
        bs_wm.inputs['Specular IOR Level'].default_value = 0.34
        geo_wm = nt_wm.nodes.new('ShaderNodeNewGeometry')
        v_ses = nt_wm.nodes.new('ShaderNodeTexVoronoi'); v_ses.inputs['Scale'].default_value = 260.0
        nt_wm.links.new(geo_wm.outputs['Position'], v_ses.inputs['Vector'])
        sep_wm = nt_wm.nodes.new('ShaderNodeSeparateColor'); nt_wm.links.new(v_ses.outputs['Color'], sep_wm.inputs['Color'])
        mr_wm = nt_wm.nodes.new('ShaderNodeMapRange')
        mr_wm.inputs['From Min'].default_value = 0.0; mr_wm.inputs['From Max'].default_value = 1.0
        mr_wm.inputs['To Min'].default_value = 0.84; mr_wm.inputs['To Max'].default_value = 1.04
        nt_wm.links.new(sep_wm.outputs['Red'], mr_wm.inputs['Value'])
        sc_wm = nt_wm.nodes.new('ShaderNodeVectorMath'); sc_wm.operation = 'SCALE'
        nt_wm.links.new(bs_wm.inputs['Base Color'].links[0].from_socket, sc_wm.inputs[0])
        nt_wm.links.new(mr_wm.outputs['Result'], sc_wm.inputs['Scale'])
        nt_wm.links.new(sc_wm.outputs[0], bs_wm.inputs['Base Color'])
        _mul_ao(nt_wm, bs_wm, dist=0.08, dark=0.46)

    # Reassign exposed smooth vertical green curb on School_Crest_Island to granite_grey stone!
    sci = bpy.data.objects.get('School_Crest_Island')
    if sci and 'granite_grey' in mats:
        g_idx = next((i for i, m in enumerate(sci.data.materials) if m and m.name == 'granite_grey'), None)
        if g_idx is not None:
            for p in sci.data.polygons:
                pm = sci.data.materials[p.material_index]
                if pm and pm.name in ('lawn_grass', 'grass_campus', 'island_olive') and abs(p.normal.z) < 0.38:
                    p.material_index = g_idx

    # 1:1 to `douyin_collage.png` top-left & `step_65_shot_2.png`: pale warm-grey dry-hung honed granite 1F plinth (crisp sign legibility even in shade!)
    if 'mingde_silver_panel' in mats:
        msp = mats['mingde_silver_panel']
        patina(msp, pbr/'concrete_wall_004_albedo.jpg', 3.8, .10, 1.24, .0020)
        bs_al = nodes(msp, 'BSDF_PRINCIPLED')[0]
        bs_al.inputs['Metallic'].default_value = 0.03
        bs_al.inputs['Roughness'].default_value = 0.50
        _mul_ao(msp.node_tree, bs_al, dist=0.50, dark=0.74)

    # Desaturate roof waterproof membrane to realistic weathered slate-blue-grey (eliminates baby-blue roof corners in lake.png!)
    if 'roof_blue_waterproof' in mats:
        bs_rb = nodes(mats['roof_blue_waterproof'], 'BSDF_PRINCIPLED')[0]
        if not bs_rb.inputs['Base Color'].is_linked:
            bs_rb.inputs['Base Color'].default_value = (0.24, 0.31, 0.39, 1.0)
        bs_rb.inputs['Roughness'].default_value = 0.72
        bs_rb.inputs['Specular IOR Level'].default_value = 0.28

    # Matte architectural slate-navy corridor sun-louvers (never neon flat electric blue at oblique angles!)
    if 'corridor_louver_blue' in mats:
        bs_lb = nodes(mats['corridor_louver_blue'], 'BSDF_PRINCIPLED')[0]
        bs_lb.inputs['Base Color'].default_value = (0.052, 0.102, 0.170, 1.0)
        bs_lb.inputs['Roughness'].default_value = 0.66
        bs_lb.inputs['Metallic'].default_value = 0.18

    # Tactile powder-coated steel sheen on corridor lockers & polished mineral terrazzo for corridor_mingde_2f.png!
    for lk_m in ('locker_orange', 'sign_corridor_lockers_orange'):
        if lk_m in mats:
            bs_lk = nodes(mats[lk_m], 'BSDF_PRINCIPLED')[0]
            bs_lk.inputs['Metallic'].default_value = 0.22
            bs_lk.inputs['Roughness'].default_value = 0.38
            if 'Coat Weight' in bs_lk.inputs:
                bs_lk.inputs['Coat Weight'].default_value = 0.15
                bs_lk.inputs['Coat Roughness'].default_value = 0.28
    if 'corridor_terrazzo' in mats:
        bs_ct = nodes(mats['corridor_terrazzo'], 'BSDF_PRINCIPLED')[0]
        bs_ct.inputs['Roughness'].default_value = 0.26
        bs_ct.inputs['Specular IOR Level'].default_value = 0.42

    # Clean smooth brushed stainless steel for corridor guardrails & hardware (zero lumpy bump distortion!)
    if 'steel_brushed' in mats:
        mst = mats['steel_brushed']; nt_st = mst.node_tree; bs_st = nodes(mst, 'BSDF_PRINCIPLED')[0]
        for lk_s in list(bs_st.inputs['Normal'].links):
            nt_st.links.remove(lk_s)
        bs_st.inputs['Base Color'].default_value = (0.76, 0.78, 0.80, 1.0)
        bs_st.inputs['Metallic'].default_value = 0.92
        bs_st.inputs['Roughness'].default_value = 0.22

    # Soft wind-rippled hazy Han River water (breaks vertical barcode reflections across horizon!)
    if 'han_river_water' in mats:
        mhr = mats['han_river_water']; nt_hr = mhr.node_tree; bs_hr = nodes(mhr, 'BSDF_PRINCIPLED')[0]
        bs_hr.inputs['Base Color'].default_value = (0.14, 0.18, 0.21, 1.0)
        bs_hr.inputs['Roughness'].default_value = 0.28
        bs_hr.inputs['Metallic'].default_value = 0.04
        bs_hr.inputs['Specular IOR Level'].default_value = 0.32
        geo_hr = nt_hr.nodes.new('ShaderNodeNewGeometry')
        n_hr = nt_hr.nodes.new('ShaderNodeTexNoise'); n_hr.inputs['Scale'].default_value = 0.42; n_hr.inputs['Detail'].default_value = 6.0
        nt_hr.links.new(geo_hr.outputs['Position'], n_hr.inputs['Vector'])
        bp_hr = nt_hr.nodes.new('ShaderNodeBump'); bp_hr.inputs['Strength'].default_value = 0.14; bp_hr.inputs['Distance'].default_value = 0.08
        nt_hr.links.new(n_hr.outputs['Fac'], bp_hr.inputs['Height'])
        nt_hr.links.new(bp_hr.outputs['Normal'], bs_hr.inputs['Normal'])

    for bkey in ('red_brick', 'terracotta_red'):
        if bkey in mats:
            _mul_ao(mats[bkey].node_tree, nodes(mats[bkey], 'BSDF_PRINCIPLED')[0], dist=0.50, dark=0.66)

    # Clean noise-free Low-E architectural window glazing with smooth gentle wave (ZERO discontinuous Voronoi bump fireflies!)
    if 'arch_glass' in mats:
        mg = mats['arch_glass']
        nt_g = mg.node_tree
        nt_g.nodes.clear()
        out_g = nt_g.nodes.new('ShaderNodeOutputMaterial')
        tr_g = nt_g.nodes.new('ShaderNodeBsdfTransparent')
        tr_g.inputs['Color'].default_value = (0.76, 0.84, 0.83, 1.0)
        gl_g = nt_g.nodes.new('ShaderNodeBsdfGlossy')
        gl_g.inputs['Color'].default_value = (0.94, 0.98, 1.0, 1.0)
        gl_g.inputs['Roughness'].default_value = 0.028
        geo_g = nt_g.nodes.new('ShaderNodeNewGeometry')
        n_gl = nt_g.nodes.new('ShaderNodeTexNoise'); n_gl.inputs['Scale'].default_value = 0.18; n_gl.inputs['Detail'].default_value = 1.0
        nt_g.links.new(geo_g.outputs['Position'], n_gl.inputs['Vector'])
        bp_g = nt_g.nodes.new('ShaderNodeBump'); bp_g.inputs['Distance'].default_value = 0.0018; bp_g.inputs['Strength'].default_value = 0.06
        nt_g.links.new(n_gl.outputs['Fac'], bp_g.inputs['Height'])
        nt_g.links.new(bp_g.outputs['Normal'], gl_g.inputs['Normal'])
        lw_g = nt_g.nodes.new('ShaderNodeLayerWeight'); lw_g.inputs['Blend'].default_value = 0.34
        inv_bf_g = nt_g.nodes.new('ShaderNodeMath'); inv_bf_g.operation = 'SUBTRACT'; inv_bf_g.inputs[0].default_value = 1.0
        nt_g.links.new(geo_g.outputs['Backfacing'], inv_bf_g.inputs[1])
        fac_g = nt_g.nodes.new('ShaderNodeMath'); fac_g.operation = 'MULTIPLY_ADD'
        fac_g.inputs[1].default_value = 0.72; fac_g.inputs[2].default_value = 0.14
        nt_g.links.new(lw_g.outputs['Fresnel'], fac_g.inputs[0])
        fac_mg = nt_g.nodes.new('ShaderNodeMath'); fac_mg.operation = 'MULTIPLY'
        nt_g.links.new(inv_bf_g.outputs['Value'], fac_mg.inputs[0])
        nt_g.links.new(fac_g.outputs['Value'], fac_mg.inputs[1])
        mix_g = nt_g.nodes.new('ShaderNodeMixShader')
        nt_g.links.new(fac_mg.outputs['Value'], mix_g.inputs['Fac'])
        nt_g.links.new(tr_g.outputs['BSDF'], mix_g.inputs[1])
        nt_g.links.new(gl_g.outputs['BSDF'], mix_g.inputs[2])
        lp_g = nt_g.nodes.new('ShaderNodeLightPath')
        tr_sg = nt_g.nodes.new('ShaderNodeBsdfTransparent'); tr_sg.inputs['Color'].default_value = (0.86, 0.91, 0.90, 1.0)
        mix_sg = nt_g.nodes.new('ShaderNodeMixShader')
        nt_g.links.new(lp_g.outputs['Is Shadow Ray'], mix_sg.inputs['Fac'])
        nt_g.links.new(mix_g.outputs['Shader'], mix_sg.inputs[1])
        nt_g.links.new(tr_sg.outputs['BSDF'], mix_sg.inputs[2])
        nt_g.links.new(mix_sg.outputs['Shader'], out_g.inputs['Surface'])
    # Keep dark_interior deep matte charcoal (used on LED screens & shadow reveals), while giving
    # warm_interior_lit realistic room-grid depth & occasional half-drawn daytime blinds behind building glass!
    if 'dark_interior' in mats:
        mdi = mats['dark_interior']; nt_di = mdi.node_tree; bs_di = nodes(mdi, 'BSDF_PRINCIPLED')[0]
        for sock_n in ('Base Color', 'Emission Color', 'Emission Strength'):
            if sock_n in bs_di.inputs:
                for lk_d in list(bs_di.inputs[sock_n].links):
                    nt_di.links.remove(lk_d)
        bs_di.inputs['Base Color'].default_value = (0.024, 0.028, 0.034, 1.0)
        bs_di.inputs['Roughness'].default_value = 0.86
        if 'Emission Strength' in bs_di.inputs:
            bs_di.inputs['Emission Strength'].default_value = 0.0
    if 'warm_interior_lit' in mats:
        mwi = mats['warm_interior_lit']; nt_wi = mwi.node_tree; bs_wi = nodes(mwi, 'BSDF_PRINCIPLED')[0]
        for sock_n in ('Base Color', 'Emission Color', 'Emission Strength'):
            if sock_n in bs_wi.inputs:
                for lk_w in list(bs_wi.inputs[sock_n].links):
                    nt_wi.links.remove(lk_w)
        geo_wi = nt_wi.nodes.new('ShaderNodeNewGeometry')
        sc_cell = nt_wi.nodes.new('ShaderNodeVectorMath'); sc_cell.operation = 'MULTIPLY'
        sc_cell.inputs[1].default_value = (0.28, 0.28, 0.27)
        nt_wi.links.new(geo_wi.outputs['Position'], sc_cell.inputs[0])
        v_cell = nt_wi.nodes.new('ShaderNodeTexVoronoi'); v_cell.inputs['Scale'].default_value = 1.0; v_cell.inputs['Randomness'].default_value = 0.0
        nt_wi.links.new(sc_cell.outputs[0], v_cell.inputs['Vector'])
        sep_c = nt_wi.nodes.new('ShaderNodeSeparateColor'); nt_wi.links.new(v_cell.outputs['Color'], sep_c.inputs['Color'])
        sep_p = nt_wi.nodes.new('ShaderNodeSeparateXYZ'); nt_wi.links.new(geo_wi.outputs['Position'], sep_p.inputs['Vector'])
        z_mod = nt_wi.nodes.new('ShaderNodeMath'); z_mod.operation = 'MODULO'; z_mod.inputs[1].default_value = 3.80
        nt_wi.links.new(sep_p.outputs['Z'], z_mod.inputs[0])
        z_top = nt_wi.nodes.new('ShaderNodeMath'); z_top.operation = 'GREATER_THAN'; z_top.inputs[1].default_value = 2.15
        nt_wi.links.new(z_mod.outputs['Value'], z_top.inputs[0])
        has_bl = nt_wi.nodes.new('ShaderNodeMath'); has_bl.operation = 'GREATER_THAN'; has_bl.inputs[1].default_value = 0.62
        nt_wi.links.new(sep_c.outputs['Green'], has_bl.inputs[0])
        bl_mask = nt_wi.nodes.new('ShaderNodeMath'); bl_mask.operation = 'MULTIPLY'
        nt_wi.links.new(z_top.outputs['Value'], bl_mask.inputs[0]); nt_wi.links.new(has_bl.outputs['Value'], bl_mask.inputs[1])
        cr_room = nt_wi.nodes.new('ShaderNodeValToRGB')
        cr_room.color_ramp.elements[0].position = 0.0; cr_room.color_ramp.elements[0].color = (0.034, 0.040, 0.048, 1.0)
        e_mid = cr_room.color_ramp.elements.new(0.55); e_mid.color = (0.068, 0.075, 0.084, 1.0)
        cr_room.color_ramp.elements[2].position = 1.0; cr_room.color_ramp.elements[2].color = (0.125, 0.124, 0.118, 1.0)
        nt_wi.links.new(sep_c.outputs['Red'], cr_room.inputs['Fac'])
        mix_bl = nt_wi.nodes.new('ShaderNodeMix'); mix_bl.data_type = 'RGBA'
        mix_bl.inputs['B'].default_value = (0.32, 0.30, 0.27, 1.0)
        nt_wi.links.new(bl_mask.outputs['Value'], mix_bl.inputs['Factor'])
        nt_wi.links.new(cr_room.outputs['Color'], mix_bl.inputs['A'])
        nt_wi.links.new(mix_bl.outputs['Result'], bs_wi.inputs['Base Color'])
        bs_wi.inputs['Roughness'].default_value = 0.86
        if 'Emission Strength' in bs_wi.inputs:
            bs_wi.inputs['Emission Strength'].default_value = 0.0

    # Natural tonal & weathering variety across distant Xiangyang urban skyline towers (breaks up box repetition!)
    for sk_key in ('city_facade_beige', 'city_facade_grey', 'city_facade_bluegrey'):
        if sk_key in mats:
            msk = mats[sk_key]; nt_sk = msk.node_tree; bs_sk = nodes(msk, 'BSDF_PRINCIPLED')[0]
            geo_sk = nt_sk.nodes.new('ShaderNodeNewGeometry')
            sc_sk = nt_sk.nodes.new('ShaderNodeVectorMath'); sc_sk.operation = 'SCALE'; sc_sk.inputs['Scale'].default_value = 0.022
            nt_sk.links.new(geo_sk.outputs['Position'], sc_sk.inputs[0])
            v_sk = nt_sk.nodes.new('ShaderNodeTexVoronoi'); v_sk.inputs['Scale'].default_value = 1.0
            nt_sk.links.new(sc_sk.outputs[0], v_sk.inputs['Vector'])
            sep_sk = nt_sk.nodes.new('ShaderNodeSeparateColor'); nt_sk.links.new(v_sk.outputs['Color'], sep_sk.inputs['Color'])
            mr_sk = nt_sk.nodes.new('ShaderNodeMapRange')
            mr_sk.inputs['From Min'].default_value = 0.0; mr_sk.inputs['From Max'].default_value = 1.0
            mr_sk.inputs['To Min'].default_value = 0.78; mr_sk.inputs['To Max'].default_value = 1.18
            nt_sk.links.new(sep_sk.outputs['Red'], mr_sk.inputs['Value'])
            base_c = tuple(bs_sk.inputs['Base Color'].default_value[:3])
            c_node = nt_sk.nodes.new('ShaderNodeRGB'); c_node.outputs[0].default_value = (*base_c, 1.0)
            vm_sk = nt_sk.nodes.new('ShaderNodeVectorMath'); vm_sk.operation = 'SCALE'
            nt_sk.links.new(bs_sk.inputs['Base Color'].links[0].from_socket if bs_sk.inputs['Base Color'].is_linked else c_node.outputs[0], vm_sk.inputs[0])
            nt_sk.links.new(mr_sk.outputs['Result'], vm_sk.inputs['Scale'])
            nt_sk.links.new(vm_sk.outputs[0], bs_sk.inputs['Base Color'])

    # Subtle misty atmospheric shading on distant Xiangyang hills (NEVER brighter than horizon sky — zero chalk-white wall!)
    for hk in ('xiangyang_distant_hills', 'xiangyang_far_ridge'):
        if hk in mats:
            mhk = mats[hk]; nt_h = mhk.node_tree; bs_h = nodes(mhk, 'BSDF_PRINCIPLED')[0]
            geo_h = nt_h.nodes.new('ShaderNodeNewGeometry')
            nh = nt_h.nodes.new('ShaderNodeTexNoise'); nh.inputs['Scale'].default_value = 0.006; nh.inputs['Detail'].default_value = 5.0
            nt_h.links.new(geo_h.outputs['Position'], nh.inputs['Vector'])
            cr_h = nt_h.nodes.new('ShaderNodeValToRGB')
            cr_h.color_ramp.elements[0].color = (0.16, 0.21, 0.26, 1.0) if hk == 'xiangyang_distant_hills' else (0.21, 0.26, 0.32, 1.0)
            cr_h.color_ramp.elements[1].color = (0.23, 0.28, 0.33, 1.0) if hk == 'xiangyang_distant_hills' else (0.27, 0.32, 0.38, 1.0)
            nt_h.links.new(nh.outputs['Fac'], cr_h.inputs['Fac'])
            nt_h.links.new(cr_h.outputs['Color'], bs_h.inputs['Base Color'])
            bs_h.inputs['Roughness'].default_value = 0.99
            bs_h.inputs['Specular IOR Level'].default_value = 0.0
    # Terracotta tile-joint wear & roughness variation on Baiweixuan 3F open rooftop dining terrace
    if 'canteen_terrace_tile' in mats:
        patina(mats['canteen_terrace_tile'], pbr / 'concrete_floor_worn_02_albedo.jpg', 4.5, 0.26, 0.92, 0.005)
        _mul_ao(mats['canteen_terrace_tile'].node_tree, nodes(mats['canteen_terrace_tile'], 'BSDF_PRINCIPLED')[0], dist=0.50, dark=0.68)

    # Transparent 2D diamond chain-link wire-mesh shader for 4.0m outdoor basketball court fences (`court_fence_mesh`)!
    if 'court_fence_mesh' in mats:
        mf = mats['court_fence_mesh']
        nt_f = mf.node_tree
        nt_f.nodes.clear()
        out_f = nt_f.nodes.new('ShaderNodeOutputMaterial')
        bs_f = nt_f.nodes.new('ShaderNodeBsdfPrincipled')
        bs_f.inputs['Base Color'].default_value = (0.042, 0.20, 0.105, 1.0)
        bs_f.inputs['Metallic'].default_value = 0.35
        bs_f.inputs['Roughness'].default_value = 0.38
        tr_f = nt_f.nodes.new('ShaderNodeBsdfTransparent')
        geo_f = nt_f.nodes.new('ShaderNodeNewGeometry')
        # 45-degree diagonal crossed wave stripes on (X+Y, Z) world coordinates (~6cm diamond pitch!)
        sep_f = nt_f.nodes.new('ShaderNodeSeparateXYZ'); nt_f.links.new(geo_f.outputs['Position'], sep_f.inputs['Vector'])
        add_xy = nt_f.nodes.new('ShaderNodeMath'); add_xy.operation = 'ADD'
        nt_f.links.new(sep_f.outputs['X'], add_xy.inputs[0]); nt_f.links.new(sep_f.outputs['Y'], add_xy.inputs[1])
        diag1 = nt_f.nodes.new('ShaderNodeMath'); diag1.operation = 'ADD'
        nt_f.links.new(add_xy.outputs['Value'], diag1.inputs[0]); nt_f.links.new(sep_f.outputs['Z'], diag1.inputs[1])
        diag2 = nt_f.nodes.new('ShaderNodeMath'); diag2.operation = 'SUBTRACT'
        nt_f.links.new(add_xy.outputs['Value'], diag2.inputs[0]); nt_f.links.new(sep_f.outputs['Z'], diag2.inputs[1])
        def _wire_band(sock):
            m1 = nt_f.nodes.new('ShaderNodeMath'); m1.operation = 'MULTIPLY'; m1.inputs[1].default_value = 14.5
            nt_f.links.new(sock, m1.inputs[0])
            fr = nt_f.nodes.new('ShaderNodeMath'); fr.operation = 'FRACT'
            nt_f.links.new(m1.outputs['Value'], fr.inputs[0])
            gt = nt_f.nodes.new('ShaderNodeMath'); gt.operation = 'LESS_THAN'; gt.inputs[1].default_value = 0.12
            nt_f.links.new(fr.outputs['Value'], gt.inputs[0])
            return gt.outputs['Value']
        w1, w2 = _wire_band(diag1.outputs['Value']), _wire_band(diag2.outputs['Value'])
        wmax = nt_f.nodes.new('ShaderNodeMath'); wmax.operation = 'MAXIMUM'
        nt_f.links.new(w1, wmax.inputs[0]); nt_f.links.new(w2, wmax.inputs[1])
        mix_w = nt_f.nodes.new('ShaderNodeMixShader')
        nt_f.links.new(wmax.outputs['Value'], mix_w.inputs['Fac'])
        nt_f.links.new(tr_f.outputs['BSDF'], mix_w.inputs[1])
        nt_f.links.new(bs_f.outputs['BSDF'], mix_w.inputs[2])
        lp_f = nt_f.nodes.new('ShaderNodeLightPath')
        tr_sf = nt_f.nodes.new('ShaderNodeBsdfTransparent'); tr_sf.inputs['Color'].default_value = (0.92, 0.94, 0.92, 1.0)
        mix_sf = nt_f.nodes.new('ShaderNodeMixShader')
        nt_f.links.new(lp_f.outputs['Is Shadow Ray'], mix_sf.inputs['Fac'])
        nt_f.links.new(mix_w.outputs['Shader'], mix_sf.inputs[1])
        nt_f.links.new(tr_sf.outputs['BSDF'], mix_sf.inputs[2])
        nt_f.links.new(mix_sf.outputs['Shader'], out_f.inputs['Surface'])

    # Camera-ray-clamped + zero-glossy-bounce Library Atrium LED strips & desk lamp shades (100% firefly-free brass & marble!)
    for em_key, cam_val, diff_val in (('atrium_led_panel', 1.65, 0.25), ('atrium_lamp_shade', 1.85, 0.35)):
        if em_key in mats:
            mal = mats[em_key]; nt_al = mal.node_tree; bs_al = nodes(mal, 'BSDF_PRINCIPLED')[0]
            lp_al = nt_al.nodes.new('ShaderNodeLightPath')
            em_al = nt_al.nodes.new('ShaderNodeMath'); em_al.operation = 'MULTIPLY_ADD'
            em_al.inputs[1].default_value = cam_val; em_al.inputs[2].default_value = diff_val
            nt_al.links.new(lp_al.outputs['Is Camera Ray'], em_al.inputs[0])
            not_gl = nt_al.nodes.new('ShaderNodeMath'); not_gl.operation = 'SUBTRACT'; not_gl.inputs[0].default_value = 1.0
            nt_al.links.new(lp_al.outputs['Is Glossy Ray'], not_gl.inputs[1])
            em_fin = nt_al.nodes.new('ShaderNodeMath'); em_fin.operation = 'MULTIPLY'
            nt_al.links.new(em_al.outputs['Value'], em_fin.inputs[0])
            nt_al.links.new(not_gl.outputs['Value'], em_fin.inputs[1])
            nt_al.links.new(em_fin.outputs['Value'], bs_al.inputs['Emission Strength'])
    if 'atrium_marble_floor' in mats:
        _mul_ao(mats['atrium_marble_floor'].node_tree, nodes(mats['atrium_marble_floor'], 'BSDF_PRINCIPLED')[0], dist=0.55, dark=0.74)
    if 'atrium_stone_wall' in mats:
        msw = mats['atrium_stone_wall']; nt_sw_a = msw.node_tree; bs_sw_a = nodes(msw, 'BSDF_PRINCIPLED')[0]
        # Slightly lower rear white wall reflectance (0.76x) + fine plaster bump so 2F wall NEVER clips #FFFFFF!
        sc_sw = nt_sw_a.nodes.new('ShaderNodeVectorMath'); sc_sw.operation = 'SCALE'; sc_sw.inputs['Scale'].default_value = 0.76
        if bs_sw_a.inputs['Base Color'].is_linked:
            nt_sw_a.links.new(bs_sw_a.inputs['Base Color'].links[0].from_socket, sc_sw.inputs[0])
        else:
            sc_sw.inputs[0].default_value = bs_sw_a.inputs['Base Color'].default_value[:3]
        nt_sw_a.links.new(sc_sw.outputs[0], bs_sw_a.inputs['Base Color'])
        _mul_ao(nt_sw_a, bs_sw_a, dist=0.60, dark=0.70)
    if 'atrium_oak_warm' in mats:
        # Authentic honey-oak wood-grain patina, roughness breakup & 6mm bevel (eliminates flat plastic foreground tables/chairs!)
        moa = mats['atrium_oak_warm']
        patina(moa, pbr / 'wood_table_worn_albedo.jpg', 1.8, 0.34, 0.94, 0.0025)
        nt_oa = moa.node_tree; bs_oa = nodes(moa, 'BSDF_PRINCIPLED')[0]
        geo_oa = nt_oa.nodes.new('ShaderNodeNewGeometry')
        n_oa = nt_oa.nodes.new('ShaderNodeTexNoise'); n_oa.inputs['Scale'].default_value = 3.2; n_oa.inputs['Detail'].default_value = 5.0
        nt_oa.links.new(geo_oa.outputs['Position'], n_oa.inputs['Vector'])
        mr_oa = nt_oa.nodes.new('ShaderNodeMapRange')
        mr_oa.inputs['From Min'].default_value = 0.25; mr_oa.inputs['From Max'].default_value = 0.75
        mr_oa.inputs['To Min'].default_value = 0.34; mr_oa.inputs['To Max'].default_value = 0.48
        nt_oa.links.new(n_oa.outputs['Fac'], mr_oa.inputs['Value'])
        nt_oa.links.new(mr_oa.outputs['Result'], bs_oa.inputs['Roughness'])
        bev_oa = nt_oa.nodes.new('ShaderNodeBevel'); bev_oa.samples = 3; bev_oa.inputs['Radius'].default_value = 0.006
        if bs_oa.inputs['Normal'].is_linked and bs_oa.inputs['Normal'].links[0].from_node.type == 'BUMP':
            nt_oa.links.new(bev_oa.outputs['Normal'], bs_oa.inputs['Normal'].links[0].from_node.inputs['Normal'])
        else:
            nt_oa.links.new(bev_oa.outputs['Normal'], bs_oa.inputs['Normal'])
        _mul_ao(nt_oa, bs_oa, dist=0.35, dark=0.62)
    if 'atrium_brass' in mats:
        # Smooth satin brushed architectural brass (zero coarse sandy sparkle at 40spp!)
        mbr = mats['atrium_brass']; nt_br = mbr.node_tree; bs_br = nodes(mbr, 'BSDF_PRINCIPLED')[0]
        bs_br.inputs['Base Color'].default_value = (0.76, 0.56, 0.25, 1.0)
        bs_br.inputs['Metallic'].default_value = 0.88
        bs_br.inputs['Roughness'].default_value = 0.30
        if 'Anisotropic' in bs_br.inputs:
            bs_br.inputs['Anisotropic'].default_value = 0.45
    if 'atrium_seat_fabric' in mats:
        mfb = mats['atrium_seat_fabric']; nt_fb = mfb.node_tree; bs_fb = nodes(mfb, 'BSDF_PRINCIPLED')[0]
        bs_fb.inputs['Roughness'].default_value = 0.88
        geo_fb = nt_fb.nodes.new('ShaderNodeNewGeometry')
        n_fb = nt_fb.nodes.new('ShaderNodeTexNoise'); n_fb.inputs['Scale'].default_value = 120.0; n_fb.inputs['Detail'].default_value = 4.0
        nt_fb.links.new(geo_fb.outputs['Position'], n_fb.inputs['Vector'])
        bp_fb = nt_fb.nodes.new('ShaderNodeBump'); bp_fb.inputs['Strength'].default_value = 0.16; bp_fb.inputs['Distance'].default_value = 0.002
        nt_fb.links.new(n_fb.outputs['Fac'], bp_fb.inputs['Height'])
        nt_fb.links.new(bp_fb.outputs['Normal'], bs_fb.inputs['Normal'])
        _mul_ao(nt_fb, bs_fb, dist=0.25, dark=0.65)
    # Silence glossy reflections from interior convenience store & atrium AREA/POINT lights (eliminates grazing glass sparkles!)
    for obj_l in bpy.data.objects:
        if obj_l.type == 'LIGHT' and any(k in obj_l.name for k in ('Light_Campus_', 'Atrium_')):
            obj_l.visible_glossy = False

    # Matte rubber-granule texture + play-scuff wear variation for outdoor basketball/tennis courts & tartan running track!
    for cname in ('court_green', 'court_apron_red', 'court_blue', 'track_red'):
        if cname not in mats:
            continue
        mc = mats[cname]
        nt_c = mc.node_tree
        bs_c = nodes(mc, 'BSDF_PRINCIPLED')[0]
        geo_c = nt_c.nodes.new('ShaderNodeNewGeometry')
        n_sc = nt_c.nodes.new('ShaderNodeTexNoise'); n_sc.inputs['Scale'].default_value = 0.55; n_sc.inputs['Detail'].default_value = 6.0
        nt_c.links.new(geo_c.outputs['Position'], n_sc.inputs['Vector'])
        mr_c = nt_c.nodes.new('ShaderNodeMapRange')
        mr_c.inputs['From Min'].default_value = 0.25; mr_c.inputs['From Max'].default_value = 0.75
        mr_c.inputs['To Min'].default_value = 0.46; mr_c.inputs['To Max'].default_value = 0.68
        nt_c.links.new(n_sc.outputs['Fac'], mr_c.inputs['Value'])
        nt_c.links.new(mr_c.outputs['Result'], bs_c.inputs['Roughness'])
        mr_cv = nt_c.nodes.new('ShaderNodeMapRange')
        mr_cv.inputs['From Min'].default_value = 0.22; mr_cv.inputs['From Max'].default_value = 0.78
        mr_cv.inputs['To Min'].default_value = 0.90; mr_cv.inputs['To Max'].default_value = 1.07
        nt_c.links.new(n_sc.outputs['Fac'], mr_cv.inputs['Value'])
        sc_cv = nt_c.nodes.new('ShaderNodeVectorMath'); sc_cv.operation = 'SCALE'
        if bs_c.inputs['Base Color'].is_linked:
            nt_c.links.new(bs_c.inputs['Base Color'].links[0].from_socket, sc_cv.inputs[0])
        else:
            sc_cv.inputs[0].default_value = bs_c.inputs['Base Color'].default_value[:3]
        nt_c.links.new(mr_cv.outputs['Result'], sc_cv.inputs['Scale'])
        nt_c.links.new(sc_cv.outputs[0], bs_c.inputs['Base Color'])
        n_gr = nt_c.nodes.new('ShaderNodeTexNoise'); n_gr.inputs['Scale'].default_value = 155.0; n_gr.inputs['Detail'].default_value = 5.0
        nt_c.links.new(geo_c.outputs['Position'], n_gr.inputs['Vector'])
        bp_c = nt_c.nodes.new('ShaderNodeBump'); bp_c.inputs['Strength'].default_value = 0.14; bp_c.inputs['Distance'].default_value = 0.0025
        nt_c.links.new(n_gr.outputs['Fac'], bp_c.inputs['Height'])
        if bs_c.inputs['Normal'].is_linked:
            nt_c.links.new(bs_c.inputs['Normal'].links[0].from_socket, bp_c.inputs['Normal'])
        nt_c.links.new(bp_c.outputs['Normal'], bs_c.inputs['Normal'])
        _mul_ao(nt_c, bs_c, dist=0.35, dark=0.72)

    # Alternating mowed artificial-turf stripes (±5.5% brightness along pitch) on soccer_turf (track_courts.png!)
    if 'soccer_turf' in mats:
        msf = mats['soccer_turf']; nt_sf = msf.node_tree; bs_sf = nodes(msf, 'BSDF_PRINCIPLED')[0]
        geo_sf = nt_sf.nodes.new('ShaderNodeNewGeometry')
        mp_sf = nt_sf.nodes.new('ShaderNodeMapping'); mp_sf.inputs['Rotation'].default_value = (0.0, 0.0, -0.14)
        nt_sf.links.new(geo_sf.outputs['Position'], mp_sf.inputs['Vector'])
        wv_sf = nt_sf.nodes.new('ShaderNodeTexWave'); wv_sf.wave_type = 'BANDS'; wv_sf.bands_direction = 'Y'; wv_sf.wave_profile = 'SIN'
        wv_sf.inputs['Scale'].default_value = 0.095
        nt_sf.links.new(mp_sf.outputs['Vector'], wv_sf.inputs['Vector'])
        mr_sf = nt_sf.nodes.new('ShaderNodeMapRange')
        mr_sf.inputs['From Min'].default_value = 0.0; mr_sf.inputs['From Max'].default_value = 1.0
        mr_sf.inputs['To Min'].default_value = 0.89; mr_sf.inputs['To Max'].default_value = 1.11
        nt_sf.links.new(wv_sf.outputs['Fac'], mr_sf.inputs['Value'])
        sc_sf = nt_sf.nodes.new('ShaderNodeVectorMath'); sc_sf.operation = 'SCALE'
        if bs_sf.inputs['Base Color'].is_linked:
            nt_sf.links.new(bs_sf.inputs['Base Color'].links[0].from_socket, sc_sf.inputs[0])
        else:
            sc_sf.inputs[0].default_value = bs_sf.inputs['Base Color'].default_value[:3]
        nt_sf.links.new(mr_sf.outputs['Result'], sc_sf.inputs['Scale'])
        nt_sf.links.new(sc_sf.outputs[0], bs_sf.inputs['Base Color'])
        bs_sf.inputs['Roughness'].default_value = 0.88

    # Subtle weathered seam & rainwater grime variation on authentic cobalt-blue waterproof roofs (matching step_57_shot_2.png!)
    if 'roof_blue_waterproof' in mats:
        mrb = mats['roof_blue_waterproof']; nt_rb = mrb.node_tree; bs_rb = nodes(mrb, 'BSDF_PRINCIPLED')[0]
        patina(mrb, pbr / 'concrete_floor_worn_02_albedo.jpg', 4.8, 0.30, 0.86, 0.005)
        # Weathered architectural slate-cobalt waterproof membrane (kills toy baby-blue in aerials while staying rich cobalt-slate on grandstand wings!)
        hs_rb = nt_rb.nodes.new('ShaderNodeHueSaturation')
        hs_rb.inputs['Saturation'].default_value = 0.72; hs_rb.inputs['Value'].default_value = 0.64
        if bs_rb.inputs['Base Color'].is_linked:
            nt_rb.links.new(bs_rb.inputs['Base Color'].links[0].from_socket, hs_rb.inputs['Color'])
            nt_rb.links.new(hs_rb.outputs['Color'], bs_rb.inputs['Base Color'])
        bs_rb.inputs['Roughness'].default_value = 0.78
        _mul_ao(nt_rb, bs_rb, dist=0.55, dark=0.66)

    # Crystal-clear tempered glass for ALL indoor & outdoor basketball backboards (ZERO black TIR backfaces!)
    if 'basketball_backboard_glass' in mats:
        mb = mats['basketball_backboard_glass']
        nt_b = mb.node_tree
        nt_b.nodes.clear()
        out_b = nt_b.nodes.new('ShaderNodeOutputMaterial')
        tr_b = nt_b.nodes.new('ShaderNodeBsdfTransparent'); tr_b.inputs['Color'].default_value = (0.92, 0.96, 0.94, 1.0)
        gl_b = nt_b.nodes.new('ShaderNodeBsdfGlossy')
        gl_b.inputs['Color'].default_value = (0.96, 0.98, 1.0, 1.0); gl_b.inputs['Roughness'].default_value = 0.018
        lw_b = nt_b.nodes.new('ShaderNodeLayerWeight'); lw_b.inputs['Blend'].default_value = 0.25
        geo_b = nt_b.nodes.new('ShaderNodeNewGeometry')
        inv_bf = nt_b.nodes.new('ShaderNodeMath'); inv_bf.operation = 'SUBTRACT'; inv_bf.inputs[0].default_value = 1.0
        nt_b.links.new(geo_b.outputs['Backfacing'], inv_bf.inputs[1])
        fac_f = nt_b.nodes.new('ShaderNodeMath'); fac_f.operation = 'MULTIPLY_ADD'
        fac_f.inputs[1].default_value = 0.30; fac_f.inputs[2].default_value = 0.04
        nt_b.links.new(lw_b.outputs['Fresnel'], fac_f.inputs[0])
        fac_m = nt_b.nodes.new('ShaderNodeMath'); fac_m.operation = 'MULTIPLY'
        nt_b.links.new(inv_bf.outputs['Value'], fac_m.inputs[0])
        nt_b.links.new(fac_f.outputs['Value'], fac_m.inputs[1])
        mix_g = nt_b.nodes.new('ShaderNodeMixShader')
        nt_b.links.new(fac_m.outputs['Value'], mix_g.inputs['Fac'])
        nt_b.links.new(tr_b.outputs['BSDF'], mix_g.inputs[1])
        nt_b.links.new(gl_b.outputs['BSDF'], mix_g.inputs[2])
        lp_b = nt_b.nodes.new('ShaderNodeLightPath')
        tr_s = nt_b.nodes.new('ShaderNodeBsdfTransparent'); tr_s.inputs['Color'].default_value = (0.96, 0.98, 0.97, 1.0)
        mix_sh = nt_b.nodes.new('ShaderNodeMixShader')
        nt_b.links.new(lp_b.outputs['Is Shadow Ray'], mix_sh.inputs['Fac'])
        nt_b.links.new(mix_g.outputs['Shader'], mix_sh.inputs[1])
        nt_b.links.new(tr_s.outputs['BSDF'], mix_sh.inputs[2])
        nt_b.links.new(mix_sh.outputs['Shader'], out_b.inputs['Surface'])

    # Unified bark + brushed feathered limewash shader (Object Z + 3D brush noise + bark fissure bleed + damp base!)
    if 'bark_dark' in mats and 'Photo | bark with limewash' not in mats:
        lw = mats['bark_dark'].copy()
        lw.name = 'Photo | bark with limewash'
        nt_l = lw.node_tree
        bs_l = nodes(lw, 'BSDF_PRINCIPLED')[0]
        tc_l = nt_l.nodes.new('ShaderNodeTexCoord')
        sep_l = nt_l.nodes.new('ShaderNodeSeparateXYZ')
        nt_l.links.new(tc_l.outputs['Object'], sep_l.inputs['Vector'])
        oi_l = nt_l.nodes.new('ShaderNodeObjectInfo')
        # Organic wavy brush top edge: z_top = 1.14 + (Random - 0.5)*0.16 + Noise*0.09
        n_edge = nt_l.nodes.new('ShaderNodeTexNoise'); n_edge.inputs['Scale'].default_value = 5.5; n_edge.inputs['Detail'].default_value = 5.0
        nt_l.links.new(tc_l.outputs['Object'], n_edge.inputs['Vector'])
        r_jit = nt_l.nodes.new('ShaderNodeMath'); r_jit.operation = 'MULTIPLY_ADD'; r_jit.inputs[1].default_value = 0.16; r_jit.inputs[2].default_value = 1.06
        nt_l.links.new(oi_l.outputs['Random'], r_jit.inputs[0])
        n_jit = nt_l.nodes.new('ShaderNodeMath'); n_jit.operation = 'MULTIPLY_ADD'; n_jit.inputs[1].default_value = 0.12; n_jit.inputs[2].default_value = -0.06
        nt_l.links.new(n_edge.outputs['Fac'], n_jit.inputs[0])
        z_cut = nt_l.nodes.new('ShaderNodeMath'); z_cut.operation = 'ADD'
        nt_l.links.new(r_jit.outputs['Value'], z_cut.inputs[0]); nt_l.links.new(n_jit.outputs['Value'], z_cut.inputs[1])
        z_diff = nt_l.nodes.new('ShaderNodeMath'); z_diff.operation = 'SUBTRACT'
        nt_l.links.new(z_cut.outputs['Value'], z_diff.inputs[0]); nt_l.links.new(sep_l.outputs['Z'], z_diff.inputs[1])
        z_mask = nt_l.nodes.new('ShaderNodeMapRange'); z_mask.clamp = True
        z_mask.inputs['From Min'].default_value = 0.0; z_mask.inputs['From Max'].default_value = 0.075
        z_mask.inputs['To Min'].default_value = 0.0; z_mask.inputs['To Max'].default_value = 1.0
        nt_l.links.new(z_diff.outputs['Value'], z_mask.inputs['Value'])
        # Modulate chalk coverage by bark luminance so deep bark cracks stay dark brown!
        bark_sock = bs_l.inputs['Base Color'].links[0].from_socket
        bw_b = nt_l.nodes.new('ShaderNodeRGBToBW'); nt_l.links.new(bark_sock, bw_b.inputs['Color'])
        b_cov = nt_l.nodes.new('ShaderNodeMapRange'); b_cov.clamp = True
        b_cov.inputs['From Min'].default_value = 0.06; b_cov.inputs['From Max'].default_value = 0.34
        b_cov.inputs['To Min'].default_value = 0.22; b_cov.inputs['To Max'].default_value = 0.80
        nt_l.links.new(bw_b.outputs['Val'], b_cov.inputs['Value'])
        ch_fac = nt_l.nodes.new('ShaderNodeMath'); ch_fac.operation = 'MULTIPLY'
        nt_l.links.new(z_mask.outputs['Result'], ch_fac.inputs[0]); nt_l.links.new(b_cov.outputs['Result'], ch_fac.inputs[1])
        # Damp soil/rain splash darkening near root base (z < 0.26m)
        spl = nt_l.nodes.new('ShaderNodeMapRange'); spl.clamp = True
        spl.inputs['From Min'].default_value = 0.02; spl.inputs['From Max'].default_value = 0.28
        spl.inputs['To Min'].default_value = 0.65; spl.inputs['To Max'].default_value = 1.0
        nt_l.links.new(sep_l.outputs['Z'], spl.inputs['Value'])
        chalk_sc = nt_l.nodes.new('ShaderNodeVectorMath'); chalk_sc.operation = 'SCALE'
        chalk_sc.inputs[0].default_value = (0.58, 0.56, 0.52)
        nt_l.links.new(spl.outputs['Result'], chalk_sc.inputs['Scale'])
        mix_l = nt_l.nodes.new('ShaderNodeMix'); mix_l.data_type = 'RGBA'
        nt_l.links.new(ch_fac.outputs['Value'], mix_l.inputs[0])
        nt_l.links.new(bark_sock, mix_l.inputs[6])
        nt_l.links.new(chalk_sc.outputs[0], mix_l.inputs[7])
        nt_l.links.new(mix_l.outputs[2], bs_l.inputs['Base Color'])
        bs_l.inputs['Roughness'].default_value = 0.94
        _mul_ao(nt_l, bs_l, dist=0.42, dark=0.58)

    # Desaturate plastic sheen on hero hedges & opaque topiaries + add deep crevice AO
    for hkey in ('hedge_olive', 'hedge_purple', 'island_olive', 'island_burgundy', 'leaf_camphor'):
        if hkey in mats:
            bs_h = nodes(mats[hkey], 'BSDF_PRINCIPLED')[0]
            bs_h.inputs['Roughness'].default_value = 0.72 if hkey == 'leaf_camphor' else 0.74
            bs_h.inputs['Specular IOR Level'].default_value = 0.12 if hkey == 'leaf_camphor' else 0.10
            _mul_ao(mats[hkey].node_tree, bs_h, dist=0.30, dark=0.46)

    # Realistic weathered asphalt: macro repair patchiness, subtle tonal wear & roughness variation + fine tarmac gravel bump!
    if 'asphalt_worn' in mats:
        ma = mats['asphalt_worn']; nt_a = ma.node_tree; bs_a = nodes(ma, 'BSDF_PRINCIPLED')[0]
        geo_a = nt_a.nodes.new('ShaderNodeNewGeometry')
        n_pat = nt_a.nodes.new('ShaderNodeTexNoise'); n_pat.inputs['Scale'].default_value = 0.14; n_pat.inputs['Detail'].default_value = 5.0; n_pat.inputs['Roughness'].default_value = 0.60
        nt_a.links.new(geo_a.outputs['Position'], n_pat.inputs['Vector'])
        mr_ac = nt_a.nodes.new('ShaderNodeMapRange')
        mr_ac.inputs['From Min'].default_value = 0.25; mr_ac.inputs['From Max'].default_value = 0.78
        mr_ac.inputs['To Min'].default_value = 0.74; mr_ac.inputs['To Max'].default_value = 1.24
        nt_a.links.new(n_pat.outputs['Fac'], mr_ac.inputs['Value'])
        if bs_a.inputs['Base Color'].is_linked:
            sc_ac = nt_a.nodes.new('ShaderNodeVectorMath'); sc_ac.operation = 'SCALE'
            nt_a.links.new(bs_a.inputs['Base Color'].links[0].from_socket, sc_ac.inputs[0])
            nt_a.links.new(mr_ac.outputs['Result'], sc_ac.inputs['Scale'])
            nt_a.links.new(sc_ac.outputs[0], bs_a.inputs['Base Color'])
        mr_ar = nt_a.nodes.new('ShaderNodeMapRange')
        mr_ar.inputs['From Min'].default_value = 0.25; mr_ar.inputs['From Max'].default_value = 0.78
        mr_ar.inputs['To Min'].default_value = 0.50; mr_ar.inputs['To Max'].default_value = 0.86
        nt_a.links.new(n_pat.outputs['Fac'], mr_ar.inputs['Value'])
        nt_a.links.new(mr_ar.outputs['Result'], bs_a.inputs['Roughness'])
        n_gr = nt_a.nodes.new('ShaderNodeTexNoise'); n_gr.inputs['Scale'].default_value = 85.0; n_gr.inputs['Detail'].default_value = 8.0
        nt_a.links.new(geo_a.outputs['Position'], n_gr.inputs['Vector'])
        bp_a = nt_a.nodes.new('ShaderNodeBump'); bp_a.inputs['Strength'].default_value = 0.18; bp_a.inputs['Distance'].default_value = 0.003
        nt_a.links.new(n_gr.outputs['Fac'], bp_a.inputs['Height'])
        if bs_a.inputs['Normal'].is_linked:
            nt_a.links.new(bs_a.inputs['Normal'].links[0].from_socket, bp_a.inputs['Normal'])
        nt_a.links.new(bp_a.outputs['Normal'], bs_a.inputs['Normal'])
        _mul_ao(nt_a, bs_a, dist=0.50, dark=0.68)

    # The opaque spandrel represents a glazed shadow box, not a hole into the atrium.
    panel = mats['zhimei_spandrel']
    glass = nodes(panel,'BSDF_PRINCIPLED')[0]
    glass.inputs['Base Color'].default_value = (.077,.126,.144,1)
    glass.inputs['Metallic'].default_value = .55
    glass.inputs['Roughness'].default_value = .076
    glass.inputs['Coat Weight'].default_value = .85
    glass.inputs['Coat Roughness'].default_value = .058
    # A tiny differential tilt breaks unnaturally perfect planar reflections.
    nt = panel.node_tree
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = .48
    noise.inputs['Detail'].default_value = 1
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = .024
    nt.links.new(geo.outputs[0],noise.inputs[0])
    nt.links.new(noise.outputs[0],bump.inputs['Height'])
    nt.links.new(bump.outputs[0],glass.inputs['Normal'])
    for i,n in enumerate((bump,noise,geo)):
        n.location = (-240-240*i,-350)
    # Physical edge radii on hero architectural stone/concrete meshes (avoid global bevel kernel cost).
    for name in ('Campus_789741119_至美楼（A4）', 'Campus_Entrance_Colonnades',
                 'SouthGate_Main', 'School_Crest_Island', 'Zhishan_Culture_Pillars'):
        if name in bpy.data.objects:
            bevel = bpy.data.objects[name].modifiers.new('Stone arrises', 'BEVEL')
            bevel.width = .007
            bevel.segments = 2
            bevel.limit_method = 'ANGLE'
            bevel.harden_normals = True


def coping(group):
    """Jointed coping in the island's existing 48-sided footprint and a damp granite toe."""
    import bmesh
    from geom import add_box, finish_bmesh_object
    from math import tau
    mats = bpy.data.materials
    bm = bmesh.new()
    for i in range(48):
        mid = tau*(i+.5)/48
        for low,high,inner,outer,idx in ((.448,.531,4.697,5.25,0),(.11,.349,5.185,5.221,1)):
            ring = []
            for z in (low,high):
                for theta,r in [(mid-tau/96+.00082,inner),(mid-tau/96+.00082,outer),
                                (mid+tau/96-.00082,outer),(mid+tau/96-.00082,inner)]:
                    ring.append(bm.verts.new((35+r*cos(theta),62+r*sin(theta),z)))
            for ids in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
                bm.faces.new([ring[j] for j in ids]).material_index = idx
    # East shore follows the same datum as the shell in build_campus_arch.
    a = .154
    for i in range(38):
        y = 16.5+(i+.5)*1.2
        for x,z,w,h,idx in [(18.22,.18,.49,.35,1),(18.24,.38,.55,.083,0)]:
            add_box(bm,3.12+x*cos(a)-y*sin(a),15.72+x*sin(a)+y*cos(a),z,w,1.192,h,idx,a)
    # Dedicated damp glossy coping toe material (keeps campus-wide paver_dark dry matte granite!)
    damp_toe = mats['paver_dark'].copy()
    damp_toe.name = 'Photo | damp coping toe'
    bs_dt = nodes(damp_toe, 'BSDF_PRINCIPLED')[0]
    bs_dt.inputs['Roughness'].default_value = 0.18
    bs_dt.inputs['Coat Weight'].default_value = 0.55
    bs_dt.inputs['Coat Roughness'].default_value = 0.14
    finish_bmesh_object(bm,'Photo | Xuehai coping',[mats['granite_grey'], damp_toe],group,bevel=.006)


def _mul_ao(nt, bsdf, dist=0.45, dark=0.72):
    """Multiply world-scale contact ambient occlusion into Principled BSDF Base Color."""
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    ao.inputs['Distance'].default_value = dist
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = 0.0
    mr.inputs['From Max'].default_value = 1.0
    mr.inputs['To Min'].default_value = dark
    mr.inputs['To Max'].default_value = 1.0
    nt.links.new(ao.outputs['AO'], mr.inputs['Value'])
    sc = nt.nodes.new('ShaderNodeVectorMath')
    sc.operation = 'SCALE'
    col = bsdf.inputs['Base Color']
    if col.is_linked:
        nt.links.new(col.links[0].from_socket, sc.inputs[0])
    else:
        sc.inputs[0].default_value = col.default_value[:3]
    nt.links.new(mr.outputs['Result'], sc.inputs['Scale'])
    nt.links.new(sc.outputs[0], col)


def gym_finishes(scene, group):
    """Photorealistic Cycles look-dev for the hollowed-out 1F Piloti Table Tennis Hall,
    elevated 2F Basketball Arena, ACP gunmetal shell, and sky-light portals."""
    mats = bpy.data.materials
    pbr = ROOT / 'assets/pbr'

    # 1. Zero-energy Cycles Sky Light Portals on the 3 open 1F colonnade faces (facing strictly inward!)
    gx, gy, gang = -182.0, -16.0, 0.143
    ca, sa = cos(gang), sin(gang)
    for pname, lx, ly, sx, sy, aim_lx, aim_ly in (
        ('Photo | Gym Portal North', 14.8, 16.3, 38.5, 4.1, 14.8, 0.0),
        ('Photo | Gym Portal South', 14.8, -24.3, 38.5, 4.1, 14.8, 0.0),
        ('Photo | Gym Portal East', 37.8, -4.0, 32.5, 4.1, 14.8, -4.0),
    ):
        ld = bpy.data.lights.new(pname, 'AREA')
        ld.shape = 'RECTANGLE'
        ld.size, ld.size_y = sx, sy
        ld.cycles.is_portal = True
        lo = bpy.data.objects.new(pname, ld)
        p0 = Vector((gx + lx * ca - ly * sa, gy + lx * sa + ly * ca, 2.66))
        p1 = Vector((gx + aim_lx * ca - aim_ly * sa, gy + aim_lx * sa + aim_ly * ca, 2.66))
        lo.location = p0
        lo.rotation_euler = (p1 - p0).to_track_quat('-Z', 'Y').to_euler()
        group.objects.link(lo)

    # Soft non-glossy upward daylight sky-bounce planes inside piloti (simulates exterior plaza multi-bounce onto white waffle ceiling, zero specular artifacts!)
    for bname, blx, bly, bsx, bsy in (
        ('Photo | Piloti Bounce North', 15.0, 4.0, 26.0, 14.0),
        ('Photo | Piloti Bounce South', 15.0, -11.0, 26.0, 14.0),
    ):
        ld_b = bpy.data.lights.new(bname, 'AREA')
        ld_b.shape = 'RECTANGLE'
        ld_b.size, ld_b.size_y = bsx, bsy
        ld_b.energy = 240.0
        ld_b.color = (1.0, 0.96, 0.90)  # subtle ~5600K warm daylight plaza bounce matching real piloti photo
        ld_b.spread = 2.60
        lo_b = bpy.data.objects.new(bname, ld_b)
        lo_b.location = Vector((gx + blx * ca - bly * sa, gy + blx * sa + bly * ca, 1.05))
        lo_b.rotation_euler = (pi, 0.0, gang)  # aimed straight +Z upward into white waffle coffers
        lo_b.visible_camera = False
        lo_b.visible_glossy = False
        lo_b.visible_transmission = False
        group.objects.link(lo_b)

    # 2. High-Contrast Honed Satin Salt-and-Pepper Cast-in-Place Terrazzo Floor (`gym_terrazzo_floor` & `corridor_terrazzo`)
    for tz_name in ('gym_terrazzo_floor', 'corridor_terrazzo'):
      if tz_name in mats:
        m = mats[tz_name]
        is_corr = (tz_name == 'corridor_terrazzo')
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        # Coarse (8-12mm) + fine (3-5mm) marble/quartz/charcoal chips via uniform SeparateColor->Red!
        v1 = nt.nodes.new('ShaderNodeTexVoronoi'); v1.inputs['Scale'].default_value = 78.0 if is_corr else 72.0
        nt.links.new(geo.outputs['Position'], v1.inputs['Vector'])
        v2 = nt.nodes.new('ShaderNodeTexVoronoi'); v2.inputs['Scale'].default_value = 195.0 if is_corr else 185.0
        nt.links.new(geo.outputs['Position'], v2.inputs['Vector'])
        sep1 = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(v1.outputs['Color'], sep1.inputs['Color'])
        sep2 = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(v2.outputs['Color'], sep2.inputs['Color'])
        # Crisp warm-gray/cream/charcoal aggregate ramp across uniform [0,1] Red channel (matches real photo!)
        r1 = nt.nodes.new('ShaderNodeValToRGB'); r1.color_ramp.interpolation = 'CONSTANT'
        e0, e1 = r1.color_ramp.elements[0], r1.color_ramp.elements[1]
        e0.position, e0.color = 0.00, (0.048, 0.046, 0.044, 1.0)
        em1 = r1.color_ramp.elements.new(0.26); em1.color = (0.30, 0.29, 0.27, 1.0)
        em2 = r1.color_ramp.elements.new(0.52); em2.color = (0.74, 0.72, 0.68, 1.0) if is_corr else (0.70, 0.68, 0.63, 1.0)
        e1.position, e1.color = 0.78, (0.50, 0.44, 0.36, 1.0) if is_corr else (0.46, 0.36, 0.27, 1.0)
        nt.links.new(sep1.outputs['Red'], r1.inputs['Fac'])
        # Chip-vs-cement mask (Distance < 0.36 = crisp stone chip inside warm light-medium cement matrix)
        chip_m = nt.nodes.new('ShaderNodeMapRange'); chip_m.clamp = True
        chip_m.inputs['From Min'].default_value = 0.34; chip_m.inputs['From Max'].default_value = 0.42
        chip_m.inputs['To Min'].default_value = 0.88; chip_m.inputs['To Max'].default_value = 0.0
        nt.links.new(v1.outputs['Distance'], chip_m.inputs['Value'])
        mix_agg = nt.nodes.new('ShaderNodeMix'); mix_agg.data_type = 'RGBA'
        nt.links.new(chip_m.outputs['Result'], mix_agg.inputs[0])
        mix_agg.inputs[6].default_value = (0.56, 0.545, 0.515, 1.0) if is_corr else (0.48, 0.445, 0.395, 1.0)
        nt.links.new(r1.outputs['Color'], mix_agg.inputs[7])
        # Fine salt-and-pepper mineral flecks in cement gaps
        r2 = nt.nodes.new('ShaderNodeValToRGB'); r2.color_ramp.interpolation = 'CONSTANT'
        r2.color_ramp.elements[0].position, r2.color_ramp.elements[0].color = 0.0, (0.11, 0.105, 0.10, 1.0)
        r2.color_ramp.elements[1].position, r2.color_ramp.elements[1].color = 0.45, (0.70, 0.68, 0.64, 1.0)
        nt.links.new(sep2.outputs['Red'], r2.inputs['Fac'])
        mix_fine = nt.nodes.new('ShaderNodeMix'); mix_fine.data_type = 'RGBA'
        mix_fine.inputs[0].default_value = 0.28 if is_corr else 0.26
        nt.links.new(mix_agg.outputs[2], mix_fine.inputs[6])
        nt.links.new(r2.outputs['Color'], mix_fine.inputs[7])
        nt.links.new(mix_fine.outputs[2], bs.inputs['Base Color'])
        # Smooth honed satin terrazzo sheen [0.24..0.32 corridor, 0.30..0.38 gym] + gentle coat
        n_mop = nt.nodes.new('ShaderNodeTexNoise'); n_mop.inputs['Scale'].default_value = 0.35; n_mop.inputs['Detail'].default_value = 2.0
        nt.links.new(geo.outputs['Position'], n_mop.inputs['Vector'])
        mr_r = nt.nodes.new('ShaderNodeMapRange')
        mr_r.inputs['From Min'].default_value = 0.12; mr_r.inputs['From Max'].default_value = 0.88
        mr_r.inputs['To Min'].default_value = 0.24 if is_corr else 0.30
        mr_r.inputs['To Max'].default_value = 0.32 if is_corr else 0.38
        nt.links.new(n_mop.outputs['Fac'], mr_r.inputs['Value'])
        nt.links.new(mr_r.outputs['Result'], bs.inputs['Roughness'])
        mr_cr = nt.nodes.new('ShaderNodeMapRange')
        mr_cr.inputs['From Min'].default_value = 0.12; mr_cr.inputs['From Max'].default_value = 0.88
        mr_cr.inputs['To Min'].default_value = 0.22 if is_corr else 0.26
        mr_cr.inputs['To Max'].default_value = 0.30 if is_corr else 0.34
        nt.links.new(n_mop.outputs['Fac'], mr_cr.inputs['Value'])
        bs.inputs['Specular IOR Level'].default_value = 0.42 if is_corr else 0.38
        bs.inputs['Coat Weight'].default_value = 0.08
        nt.links.new(mr_cr.outputs['Result'], bs.inputs['Coat Roughness'])
        bp = nt.nodes.new('ShaderNodeBump')
        bp.inputs['Strength'].default_value = 0.045; bp.inputs['Distance'].default_value = 0.0010
        nt.links.new(sep2.outputs['Red'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])
        nt.links.new(bs.outputs['BSDF'], out.inputs['Surface'])
        _mul_ao(nt, bs, dist=0.42, dark=0.72)

    # 3. Airy Bright Architectural Matte-White Waffle Ceiling & Round Columns (`gym_piloti_plaster`)
    if 'gym_piloti_plaster' in mats:
        m = mats['gym_piloti_plaster']
        bs_p = nodes(m, 'BSDF_PRINCIPLED')[0]
        bs_p.inputs['Base Color'].default_value = (0.93, 0.925, 0.91, 1.0)
        patina(m, pbr / 'concrete_wall_004_albedo.jpg', 4.2, 0.022, 0.995, 0.0016)
        bs_p.inputs['Roughness'].default_value = 0.80
        bs_p.inputs['Specular IOR Level'].default_value = 0.22
        bev_p = m.node_tree.nodes.new('ShaderNodeBevel')
        bev_p.samples = 3
        bev_p.inputs['Radius'].default_value = 0.009
        if bs_p.inputs['Normal'].is_linked:
            old_bp = bs_p.inputs['Normal'].links[0].from_node
            if old_bp.type == 'BUMP':
                m.node_tree.links.new(bev_p.outputs['Normal'], old_bp.inputs['Normal'])
            else:
                m.node_tree.links.new(bev_p.outputs['Normal'], bs_p.inputs['Normal'])
        else:
            m.node_tree.links.new(bev_p.outputs['Normal'], bs_p.inputs['Normal'])
        _mul_ao(m.node_tree, bs_p, dist=0.55, dark=0.76)
    # Turn daytime piloti ceiling cans OFF (eliminates cloudy denoised ceiling smudges — matches real photo!)
    if 'gym_piloti_led' in mats:
        bs_pl = nodes(mats['gym_piloti_led'], 'BSDF_PRINCIPLED')[0]
        bs_pl.inputs['Base Color'].default_value = (0.90, 0.90, 0.88, 1.0)
        bs_pl.inputs['Roughness'].default_value = 0.45
        bs_pl.inputs['Emission Strength'].default_value = 0.0
    if 'gym_service_door_grey' in mats:
        md = mats['gym_service_door_grey']; bs_d = nodes(md, 'BSDF_PRINCIPLED')[0]
        bs_d.inputs['Base Color'].default_value = (0.58, 0.60, 0.63, 1.0)
        bs_d.inputs['Roughness'].default_value = 0.42; bs_d.inputs['Metallic'].default_value = 0.24
        _mul_ao(md.node_tree, bs_d, dist=0.35, dark=0.78)
    if 'gym_fire_pipe_red' in mats:
        mfp = mats['gym_fire_pipe_red']; bs_fp = nodes(mfp, 'BSDF_PRINCIPLED')[0]
        bs_fp.inputs['Base Color'].default_value = (0.64, 0.048, 0.040, 1.0)
        bs_fp.inputs['Roughness'].default_value = 0.24; bs_fp.inputs['Metallic'].default_value = 0.22
        bs_fp.inputs['Coat Weight'].default_value = 0.42; bs_fp.inputs['Coat Roughness'].default_value = 0.14
        _mul_ao(mfp.node_tree, bs_fp, dist=0.25, dark=0.68)
    if 'gym_brass_valve' in mats:
        mbv = mats['gym_brass_valve']; bs_bv = nodes(mbv, 'BSDF_PRINCIPLED')[0]
        bs_bv.inputs['Base Color'].default_value = (0.78, 0.58, 0.22, 1.0)
        bs_bv.inputs['Roughness'].default_value = 0.26; bs_bv.inputs['Metallic'].default_value = 0.92

    # Custom 2K Xiangyang No. 4 SMD LED 2F Scoreboard behind glossy anti-glare glass!
    if 'gym_scoreboard_led' in mats:
        ms = mats['gym_scoreboard_led']
        nt_s = ms.node_tree
        nt_s.nodes.clear()
        out_s = nt_s.nodes.new('ShaderNodeOutputMaterial')
        bs_s = nt_s.nodes.new('ShaderNodeBsdfPrincipled')
        bs_s.inputs['Roughness'].default_value = 0.12
        bs_s.inputs['Coat Weight'].default_value = 0.65
        bs_s.inputs['Coat Roughness'].default_value = 0.06
        sb_path = ROOT / 'assets/signs/gym_scoreboard.png'
        if sb_path.exists():
            tc_s = nt_s.nodes.new('ShaderNodeTexCoord')
            tx_s = nt_s.nodes.new('ShaderNodeTexImage')
            tx_s.image = bpy.data.images.load(str(sb_path), check_existing=True)
            tx_s.extension = 'CLIP'
            nt_s.links.new(tc_s.outputs['UV'], tx_s.inputs['Vector'])
            nt_s.links.new(tx_s.outputs['Color'], bs_s.inputs['Base Color'])
            nt_s.links.new(tx_s.outputs['Color'], bs_s.inputs['Emission Color'])
            bs_s.inputs['Emission Strength'].default_value = 1.85
        else:
            bs_s.inputs['Base Color'].default_value = (0.02, 0.025, 0.032, 1.0)
            bs_s.inputs['Emission Strength'].default_value = 0.0
        nt_s.links.new(bs_s.outputs['BSDF'], out_s.inputs['Surface'])
    if 'gym_stadium_led' in mats:
        mf = mats['gym_stadium_led']; nt_f = mf.node_tree; bs_f = nodes(mf, 'BSDF_PRINCIPLED')[0]
        lp_f = nt_f.nodes.new('ShaderNodeLightPath')
        em_m = nt_f.nodes.new('ShaderNodeMath'); em_m.operation = 'MULTIPLY_ADD'
        em_m.inputs[1].default_value = 8.8; em_m.inputs[2].default_value = 1.2
        nt_f.links.new(lp_f.outputs['Is Camera Ray'], em_m.inputs[0])
        nt_f.links.new(em_m.outputs['Value'], bs_f.inputs['Emission Strength'])
    if 'gym_gunmetal_dark' in mats:
        mgd = mats['gym_gunmetal_dark']; nt_gd = mgd.node_tree; bs_gd = nodes(mgd, 'BSDF_PRINCIPLED')[0]
        bs_gd.inputs['Base Color'].default_value = (0.20, 0.21, 0.23, 1.0)
        bs_gd.inputs['Roughness'].default_value = 0.62; bs_gd.inputs['Metallic'].default_value = 0.22
        geo_gd = nt_gd.nodes.new('ShaderNodeNewGeometry')
        mp_gd = nt_gd.nodes.new('ShaderNodeMapping'); mp_gd.inputs['Rotation'].default_value = (0.0, 0.0, -gang)
        nt_gd.links.new(geo_gd.outputs['Position'], mp_gd.inputs['Vector'])
        br_gd = nt_gd.nodes.new('ShaderNodeTexBrick'); br_gd.offset = 0.0
        br_gd.inputs['Brick Width'].default_value = 0.28; br_gd.inputs['Row Height'].default_value = 2.40; br_gd.inputs['Mortar Size'].default_value = 0.008
        nt_gd.links.new(mp_gd.outputs['Vector'], br_gd.inputs['Vector'])
        bp_gd = nt_gd.nodes.new('ShaderNodeBump'); bp_gd.invert = True; bp_gd.inputs['Strength'].default_value = 0.20; bp_gd.inputs['Distance'].default_value = 0.004
        nt_gd.links.new(br_gd.outputs['Fac'], bp_gd.inputs['Height'])
        nt_gd.links.new(bp_gd.outputs['Normal'], bs_gd.inputs['Normal'])
        _mul_ao(nt_gd, bs_gd, dist=0.80, dark=0.64)
    if 'gym_court_blue_border' in mats:
        mcb = mats['gym_court_blue_border']; nt_cb = mcb.node_tree; bs_cb = nodes(mcb, 'BSDF_PRINCIPLED')[0]
        geo_cb = nt_cb.nodes.new('ShaderNodeNewGeometry')
        n_cb = nt_cb.nodes.new('ShaderNodeTexNoise'); n_cb.inputs['Scale'].default_value = 0.7; n_cb.inputs['Detail'].default_value = 4.0
        nt_cb.links.new(geo_cb.outputs['Position'], n_cb.inputs['Vector'])
        mr_cb = nt_cb.nodes.new('ShaderNodeMapRange')
        mr_cb.inputs['From Min'].default_value = 0.25; mr_cb.inputs['From Max'].default_value = 0.75
        mr_cb.inputs['To Min'].default_value = 0.30; mr_cb.inputs['To Max'].default_value = 0.44
        nt_cb.links.new(n_cb.outputs['Fac'], mr_cb.inputs['Value'])
        nt_cb.links.new(mr_cb.outputs['Result'], bs_cb.inputs['Roughness'])
        bs_cb.inputs['Coat Weight'].default_value = 0.14; bs_cb.inputs['Coat Roughness'].default_value = 0.26
        _mul_ao(nt_cb, bs_cb, dist=0.50, dark=0.72)
    for bmk in ('gym_bleacher_red', 'gym_bleacher_blue'):
        if bmk in mats:
            mbk = mats[bmk]; bs_bk = nodes(mbk, 'BSDF_PRINCIPLED')[0]
            bs_bk.inputs['Roughness'].default_value = 0.34; bs_bk.inputs['Coat Weight'].default_value = 0.18; bs_bk.inputs['Coat Roughness'].default_value = 0.22
            bev_b = mbk.node_tree.nodes.new('ShaderNodeBevel'); bev_b.samples = 3; bev_b.inputs['Radius'].default_value = 0.012
            mbk.node_tree.links.new(bev_b.outputs['Normal'], bs_bk.inputs['Normal'])
            _mul_ao(mbk.node_tree, bs_bk, dist=0.25, dark=0.62)

    # 4. Galvanized Zinc-Spangle Overhead Conduits (`gym_conduit_galv`)
    if 'gym_conduit_galv' in mats:
        m = mats['gym_conduit_galv']
        nt = m.node_tree
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 95.0
        nt.links.new(geo.outputs['Position'], vor.inputs['Vector'])
        ns = nt.nodes.new('ShaderNodeTexNoise'); ns.inputs['Scale'].default_value = 12.0; ns.inputs['Detail'].default_value = 5.0
        nt.links.new(geo.outputs['Position'], ns.inputs['Vector'])
        mix_g = nt.nodes.new('ShaderNodeMath'); mix_g.operation = 'MULTIPLY_ADD'; mix_g.inputs[1].default_value = 0.55
        nt.links.new(ns.outputs['Fac'], mix_g.inputs[0])
        bw_v = nt.nodes.new('ShaderNodeRGBToBW'); nt.links.new(vor.outputs['Color'], bw_v.inputs['Color'])
        mul_v = nt.nodes.new('ShaderNodeMath'); mul_v.operation = 'MULTIPLY'; mul_v.inputs[1].default_value = 0.45
        nt.links.new(bw_v.outputs['Val'], mul_v.inputs[0])
        nt.links.new(mul_v.outputs['Value'], mix_g.inputs[2])
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['To Min'].default_value = 0.22; mr.inputs['To Max'].default_value = 0.40
        nt.links.new(mix_g.outputs['Value'], mr.inputs['Value'])
        nt.links.new(mr.outputs['Result'], bs.inputs['Roughness'])
        bs.inputs['Base Color'].default_value = (0.68, 0.70, 0.72, 1.0)
        bs.inputs['Metallic'].default_value = 0.90
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.08; bp.inputs['Distance'].default_value = 0.001
        nt.links.new(bw_v.outputs['Val'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])

    # 5. Ping-Pong Tables: Cobalt SMC Top, Vivid Dielectric Vermilion Legs & 2D-Aligned Perforated Metal Net!
    if 'pingpong_table_blue' in mats:
        m = mats['pingpong_table_blue']
        nt = m.node_tree
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        n_w = nt.nodes.new('ShaderNodeTexNoise'); n_w.inputs['Scale'].default_value = 2.6; n_w.inputs['Detail'].default_value = 4.0
        nt.links.new(geo.outputs['Position'], n_w.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['From Min'].default_value = 0.25; mr.inputs['From Max'].default_value = 0.75
        mr.inputs['To Min'].default_value = 0.28; mr.inputs['To Max'].default_value = 0.38
        nt.links.new(n_w.outputs['Fac'], mr.inputs['Value'])
        nt.links.new(mr.outputs['Result'], bs.inputs['Roughness'])
        bs.inputs['Base Color'].default_value = (0.028, 0.125, 0.44, 1.0)
        bs.inputs['Coat Weight'].default_value = 0.20
        bs.inputs['Coat Roughness'].default_value = 0.22
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.022; bp.inputs['Distance'].default_value = 0.0005
        nt.links.new(n_w.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])

    if 'pingpong_leg_orange' in mats:
        m = mats['pingpong_leg_orange']
        nt = m.node_tree
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        n_p = nt.nodes.new('ShaderNodeTexNoise'); n_p.inputs['Scale'].default_value = 180.0; n_p.inputs['Detail'].default_value = 2.0
        nt.links.new(geo.outputs['Position'], n_p.inputs['Vector'])
        bs.inputs['Base Color'].default_value = (0.72, 0.125, 0.024, 1.0)
        bs.inputs['Metallic'].default_value = 0.0
        bs.inputs['Specular IOR Level'].default_value = 0.48
        bs.inputs['Roughness'].default_value = 0.28
        bs.inputs['Coat Weight'].default_value = 0.22
        bs.inputs['Coat Roughness'].default_value = 0.20
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.012; bp.inputs['Distance'].default_value = 0.0004
        nt.links.new(n_p.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])

    if 'pingpong_net_mesh' in mats:
        m = mats['pingpong_net_mesh']
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
        bs.inputs['Base Color'].default_value = (0.032, 0.034, 0.040, 1.0)
        bs.inputs['Metallic'].default_value = 0.18
        bs.inputs['Roughness'].default_value = 0.45
        tr = nt.nodes.new('ShaderNodeBsdfTransparent')
        # 2D (local Y, Z) aligned perforation grid so front & back slab faces align cleanly (~62% open area!)
        tc = nt.nodes.new('ShaderNodeTexCoord')
        sep_n = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep_n.inputs['Vector'])
        comb_n = nt.nodes.new('ShaderNodeCombineXYZ')
        nt.links.new(sep_n.outputs['Y'], comb_n.inputs['X']); nt.links.new(sep_n.outputs['Z'], comb_n.inputs['Y'])
        vor = nt.nodes.new('ShaderNodeTexVoronoi')
        vor.voronoi_dimensions = '2D'
        vor.inputs['Scale'].default_value = 135.0
        vor.inputs['Randomness'].default_value = 0.0
        nt.links.new(comb_n.outputs['Vector'], vor.inputs['Vector'])
        hole = nt.nodes.new('ShaderNodeMath')
        hole.operation = 'GREATER_THAN'
        hole.inputs[1].default_value = 0.30
        nt.links.new(vor.outputs['Distance'], hole.inputs[0])
        mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(hole.outputs['Value'], mix.inputs['Fac'])
        nt.links.new(tr.outputs['BSDF'], mix.inputs[1])
        nt.links.new(bs.outputs['BSDF'], mix.inputs[2])
        lp_n = nt.nodes.new('ShaderNodeLightPath')
        tr_sh = nt.nodes.new('ShaderNodeBsdfTransparent'); tr_sh.inputs['Color'].default_value = (0.65, 0.65, 0.65, 1.0)
        mix_s = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp_n.outputs['Is Shadow Ray'], mix_s.inputs['Fac'])
        nt.links.new(mix.outputs['Shader'], mix_s.inputs[1])
        nt.links.new(tr_sh.outputs['BSDF'], mix_s.inputs[2])
        nt.links.new(mix_s.outputs['Shader'], out.inputs['Surface'])

    # 6. Exterior Gunmetal PVDF ACP Cladding (`gym_gunmetal_shell`): ONE exact Gym-local triplanar modular grid (ZERO double seams!)
    if 'gym_gunmetal_shell' in mats:
        m = mats['gym_gunmetal_shell']
        nt = m.node_tree
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        # Exact world -> Gym local transform: subtract (gx, gy, 0) FIRST, then rotate by -gang!
        sub_g = nt.nodes.new('ShaderNodeVectorMath'); sub_g.operation = 'SUBTRACT'
        sub_g.inputs[1].default_value = (gx, gy, 0.0)
        nt.links.new(geo.outputs['Position'], sub_g.inputs[0])
        mp_p = nt.nodes.new('ShaderNodeMapping'); mp_p.vector_type = 'POINT'
        mp_p.inputs['Rotation'].default_value = (0.0, 0.0, -gang)
        nt.links.new(sub_g.outputs[0], mp_p.inputs['Vector'])
        mp_n = nt.nodes.new('ShaderNodeMapping'); mp_n.inputs['Rotation'].default_value = (0.0, 0.0, -gang)
        nt.links.new(geo.outputs['Normal'], mp_n.inputs['Vector'])
        sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(mp_p.outputs['Vector'], sep.inputs['Vector'])
        sep_n = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(mp_n.outputs['Vector'], sep_n.inputs['Vector'])
        ax = nt.nodes.new('ShaderNodeMath'); ax.operation = 'ABSOLUTE'; nt.links.new(sep_n.outputs['X'], ax.inputs[0])
        ay = nt.nodes.new('ShaderNodeMath'); ay.operation = 'ABSOLUTE'; nt.links.new(sep_n.outputs['Y'], ay.inputs[0])
        is_ew = nt.nodes.new('ShaderNodeMath'); is_ew.operation = 'GREATER_THAN'
        nt.links.new(ax.outputs['Value'], is_ew.inputs[0]); nt.links.new(ay.outputs['Value'], is_ew.inputs[1])
        v_ns = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(sep.outputs['X'], v_ns.inputs['X']); nt.links.new(sep.outputs['Z'], v_ns.inputs['Y'])
        v_ew = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(sep.outputs['Y'], v_ew.inputs['X']); nt.links.new(sep.outputs['Z'], v_ew.inputs['Y'])
        vmix = nt.nodes.new('ShaderNodeMix'); vmix.data_type = 'VECTOR'
        nt.links.new(is_ew.outputs['Value'], vmix.inputs[0]); nt.links.new(v_ns.outputs['Vector'], vmix.inputs[4]); nt.links.new(v_ew.outputs['Vector'], vmix.inputs[5])
        br = nt.nodes.new('ShaderNodeTexBrick')
        br.offset = 0.0
        br.inputs['Scale'].default_value = 1.0
        br.inputs['Brick Width'].default_value = 2.4
        br.inputs['Row Height'].default_value = 1.5
        br.inputs['Mortar Size'].default_value = 0.006
        br.inputs['Color1'].default_value = (0.218, 0.230, 0.248, 1.0)
        br.inputs['Color2'].default_value = (0.258, 0.270, 0.290, 1.0)
        br.inputs['Mortar'].default_value = (0.042, 0.046, 0.052, 1.0)
        nt.links.new(vmix.outputs[1], br.inputs['Vector'])
        nt.links.new(br.outputs['Color'], bs.inputs['Base Color'])
        bw = nt.nodes.new('ShaderNodeRGBToBW'); nt.links.new(br.outputs['Color'], bw.inputs['Color'])
        mr_r = nt.nodes.new('ShaderNodeMapRange')
        mr_r.inputs['From Min'].default_value = 0.20; mr_r.inputs['From Max'].default_value = 0.30
        mr_r.inputs['To Min'].default_value = 0.25; mr_r.inputs['To Max'].default_value = 0.34
        nt.links.new(bw.outputs['Val'], mr_r.inputs['Value'])
        nt.links.new(mr_r.outputs['Result'], bs.inputs['Roughness'])
        bs.inputs['Metallic'].default_value = 0.68
        if 'Anisotropic' in bs.inputs:
            bs.inputs['Anisotropic'].default_value = 0.28
        bs.inputs['Coat Weight'].default_value = 0.20
        bs.inputs['Coat Roughness'].default_value = 0.18
        b_seam = nt.nodes.new('ShaderNodeBump'); b_seam.invert = True
        b_seam.inputs['Strength'].default_value = 0.42; b_seam.inputs['Distance'].default_value = 0.007
        nt.links.new(br.outputs['Fac'], b_seam.inputs['Height'])
        n_oc = nt.nodes.new('ShaderNodeTexNoise'); n_oc.inputs['Scale'].default_value = 0.28; n_oc.inputs['Detail'].default_value = 1.0
        nt.links.new(geo.outputs['Position'], n_oc.inputs['Vector'])
        b_oc = nt.nodes.new('ShaderNodeBump'); b_oc.inputs['Strength'].default_value = 0.14; b_oc.inputs['Distance'].default_value = 0.005
        nt.links.new(n_oc.outputs['Fac'], b_oc.inputs['Height'])
        nt.links.new(b_seam.outputs['Normal'], b_oc.inputs['Normal'])
        nt.links.new(b_oc.outputs['Normal'], bs.inputs['Normal'])
        patina(m, pbr / 'concrete_wall_004_albedo.jpg', 5.2, 0.09, 1.0, 0.0016)

    if 'gym_recess_red' in mats:
        m = mats['gym_recess_red']
        patina(m, pbr / 'concrete_wall_004_albedo.jpg', 3.8, 0.09, 0.98, 0.0022)
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        bs.inputs['Roughness'].default_value = 0.40
        bs.inputs['Coat Weight'].default_value = 0.22
        bs.inputs['Coat Roughness'].default_value = 0.20
        _mul_ao(m.node_tree, bs, dist=0.70, dark=0.65)

    if 'gym_ribbon' in mats:
        m = mats['gym_ribbon']
        nt = m.node_tree
        bs = nodes(m, 'BSDF_PRINCIPLED')[0]
        bs.inputs['Base Color'].default_value = (0.025, 0.048, 0.062, 1.0)
        bs.inputs['Metallic'].default_value = 0.42
        bs.inputs['Roughness'].default_value = 0.055
        bs.inputs['Coat Weight'].default_value = 0.90
        bs.inputs['Coat Roughness'].default_value = 0.04
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        n_gl = nt.nodes.new('ShaderNodeTexNoise'); n_gl.inputs['Scale'].default_value = 0.45; n_gl.inputs['Detail'].default_value = 1.0
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Distance'].default_value = 0.014; bp.inputs['Strength'].default_value = 0.35
        nt.links.new(geo.outputs['Position'], n_gl.inputs['Vector'])
        nt.links.new(n_gl.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])

    # 7. 2F Staggered Honey-Maple Hardwood Sports Floor (`gym_maple_court` — ZERO brown blotches!)
    if 'gym_maple_court' in mats:
        m = mats['gym_maple_court']
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        mp = nt.nodes.new('ShaderNodeMapping')
        mp.inputs['Rotation'].default_value = (0.0, 0.0, -gang)
        nt.links.new(geo.outputs['Position'], mp.inputs['Vector'])
        br = nt.nodes.new('ShaderNodeTexBrick')
        br.offset = 0.5
        br.inputs['Scale'].default_value = 1.0
        br.inputs['Brick Width'].default_value = 1.25
        br.inputs['Row Height'].default_value = 0.075
        br.inputs['Mortar Size'].default_value = 0.002
        br.inputs['Color1'].default_value = (0.52, 0.35, 0.16, 1.0)
        br.inputs['Color2'].default_value = (0.67, 0.47, 0.24, 1.0)
        br.inputs['Mortar'].default_value = (0.25, 0.16, 0.075, 1.0)
        nt.links.new(mp.outputs['Vector'], br.inputs['Vector'])
        vm = nt.nodes.new('ShaderNodeVectorMath'); vm.operation = 'MULTIPLY'
        vm.inputs[1].default_value = (0.65, 18.0, 1.0)
        nt.links.new(mp.outputs['Vector'], vm.inputs[0])
        ng = nt.nodes.new('ShaderNodeTexNoise'); ng.inputs['Scale'].default_value = 1.8; ng.inputs['Detail'].default_value = 5.0; ng.inputs['Distortion'].default_value = 0.35
        nt.links.new(vm.outputs['Vector'], ng.inputs['Vector'])
        mg = nt.nodes.new('ShaderNodeMapRange'); mg.inputs['To Min'].default_value = 0.88; mg.inputs['To Max'].default_value = 1.10
        nt.links.new(ng.outputs['Fac'], mg.inputs['Value'])
        sc = nt.nodes.new('ShaderNodeVectorMath'); sc.operation = 'SCALE'
        nt.links.new(br.outputs['Color'], sc.inputs[0]); nt.links.new(mg.outputs['Result'], sc.inputs['Scale'])
        nt.links.new(sc.outputs[0], bs.inputs['Base Color'])
        # Tight along-plank stretched sports urethane roughness [0.16..0.23] + satin Coat 0.12 (ZERO blotches!)
        vm_sc = nt.nodes.new('ShaderNodeVectorMath'); vm_sc.operation = 'MULTIPLY'
        vm_sc.inputs[1].default_value = (0.35, 2.2, 1.0)
        nt.links.new(mp.outputs['Vector'], vm_sc.inputs[0])
        n_sc = nt.nodes.new('ShaderNodeTexNoise'); n_sc.inputs['Scale'].default_value = 1.2; n_sc.inputs['Detail'].default_value = 4.0
        nt.links.new(vm_sc.outputs['Vector'], n_sc.inputs['Vector'])
        mr_r = nt.nodes.new('ShaderNodeMapRange'); mr_r.inputs['To Min'].default_value = 0.16; mr_r.inputs['To Max'].default_value = 0.23
        nt.links.new(n_sc.outputs['Fac'], mr_r.inputs['Value'])
        nt.links.new(mr_r.outputs['Result'], bs.inputs['Roughness'])
        bs.inputs['Coat Weight'].default_value = 0.45
        bs.inputs['Coat Roughness'].default_value = 0.12
        bp = nt.nodes.new('ShaderNodeBump'); bp.invert = True
        bp.inputs['Strength'].default_value = 0.10; bp.inputs['Distance'].default_value = 0.001
        nt.links.new(br.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])
        nt.links.new(bs.outputs['BSDF'], out.inputs['Surface'])


def north_campus_finishes(scene, group):
    """Documentary Cycles photorealism for North Campus Canteens (百味轩, 思味轩),
    Boys'/Girls' 1F Dorm Convenience Stores (抱玉楼 / 兰质楼 小卖部), and Small Pedestrian Bridges (小桥)."""
    mats = bpy.data.materials
    pbr = ROOT / 'assets/pbr'

    # 1. Crystal-clear pure dielectric canteen & store showcase glazing (ZERO transmission noise!)
    if 'canteen_clear_glass' in mats:
        mg = mats['canteen_clear_glass']
        nt = mg.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        tr = nt.nodes.new('ShaderNodeBsdfTransparent')
        tr.inputs['Color'].default_value = (0.84, 0.90, 0.90, 1.0)
        gl = nt.nodes.new('ShaderNodeBsdfGlossy')
        gl.inputs['Color'].default_value = (0.95, 0.98, 1.0, 1.0)
        gl.inputs['Roughness'].default_value = 0.018
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        n_b = nt.nodes.new('ShaderNodeTexNoise'); n_b.inputs['Scale'].default_value = 0.26; n_b.inputs['Detail'].default_value = 1.0
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Distance'].default_value = 0.002; bp.inputs['Strength'].default_value = 0.12
        nt.links.new(geo.outputs['Position'], n_b.inputs['Vector'])
        nt.links.new(n_b.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], gl.inputs['Normal'])
        lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.26
        inv_bf = nt.nodes.new('ShaderNodeMath'); inv_bf.operation = 'SUBTRACT'; inv_bf.inputs[0].default_value = 1.0
        nt.links.new(geo.outputs['Backfacing'], inv_bf.inputs[1])
        fac = nt.nodes.new('ShaderNodeMath'); fac.operation = 'MULTIPLY_ADD'
        fac.inputs[1].default_value = 0.62; fac.inputs[2].default_value = 0.06
        nt.links.new(lw.outputs['Fresnel'], fac.inputs[0])
        fac_m = nt.nodes.new('ShaderNodeMath'); fac_m.operation = 'MULTIPLY'
        nt.links.new(inv_bf.outputs['Value'], fac_m.inputs[0])
        nt.links.new(fac.outputs['Value'], fac_m.inputs[1])
        mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(fac_m.outputs['Value'], mix.inputs['Fac'])
        nt.links.new(tr.outputs['BSDF'], mix.inputs[1])
        nt.links.new(gl.outputs['BSDF'], mix.inputs[2])
        lp = nt.nodes.new('ShaderNodeLightPath')
        tr_s = nt.nodes.new('ShaderNodeBsdfTransparent'); tr_s.inputs['Color'].default_value = (0.92, 0.95, 0.95, 1.0)
        mix_s = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp.outputs['Is Shadow Ray'], mix_s.inputs['Fac'])
        nt.links.new(mix.outputs['Shader'], mix_s.inputs[1])
        nt.links.new(tr_s.outputs['BSDF'], mix_s.inputs[2])
        nt.links.new(mix_s.outputs['Shader'], out.inputs['Surface'])

    # 2. Weathered oiled timber bridge planks with real 15cm plank grooves (`wood_slat`) + anti-slip EPDM runner (`bridge_runner_red`)
    if 'wood_slat' in mats:
        mw = mats['wood_slat']; nt_w = mw.node_tree
        patina(mw, pbr / 'wood_table_worn_albedo.jpg', 2.2, 0.45, 0.96, 0.005)
        bs_w = nodes(mw, 'BSDF_PRINCIPLED')[0]
        bs_w.inputs['Roughness'].default_value = 0.56
        geo_w = nt_w.nodes.new('ShaderNodeNewGeometry')
        br_w = nt_w.nodes.new('ShaderNodeTexBrick'); br_w.offset = 0.0
        br_w.inputs['Brick Width'].default_value = 0.16; br_w.inputs['Row Height'].default_value = 2.4
        br_w.inputs['Mortar Size'].default_value = 0.006
        nt_w.links.new(geo_w.outputs['Position'], br_w.inputs['Vector'])
        bp_w = nt_w.nodes.new('ShaderNodeBump'); bp_w.invert = True; bp_w.inputs['Strength'].default_value = 0.36; bp_w.inputs['Distance'].default_value = 0.004
        nt_w.links.new(br_w.outputs['Fac'], bp_w.inputs['Height'])
        if bs_w.inputs['Normal'].is_linked:
            nt_w.links.new(bs_w.inputs['Normal'].links[0].from_socket, bp_w.inputs['Normal'])
        nt_w.links.new(bp_w.outputs['Normal'], bs_w.inputs['Normal'])
        _mul_ao(nt_w, bs_w, dist=0.35, dark=0.62)

    if 'bridge_runner_red' in mats:
        mr = mats['bridge_runner_red']; nt_r = mr.node_tree; bs_r = nodes(mr, 'BSDF_PRINCIPLED')[0]
        bs_r.inputs['Base Color'].default_value = (0.38, 0.115, 0.105, 1.0)  # weathered anti-slip brick-terracotta EPDM
        patina(mr, pbr / 'concrete_floor_worn_02_albedo.jpg', 3.0, 0.30, 0.92, 0.005)
        geo_r = nt_r.nodes.new('ShaderNodeNewGeometry')
        n_epdm = nt_r.nodes.new('ShaderNodeTexNoise'); n_epdm.inputs['Scale'].default_value = 140.0; n_epdm.inputs['Detail'].default_value = 5.0
        nt_r.links.new(geo_r.outputs['Position'], n_epdm.inputs['Vector'])
        bp_r = nt_r.nodes.new('ShaderNodeBump'); bp_r.inputs['Strength'].default_value = 0.16; bp_r.inputs['Distance'].default_value = 0.0025
        nt_r.links.new(n_epdm.outputs['Fac'], bp_r.inputs['Height'])
        if bs_r.inputs['Normal'].is_linked:
            nt_r.links.new(bs_r.inputs['Normal'].links[0].from_socket, bp_r.inputs['Normal'])
        nt_r.links.new(bp_r.outputs['Normal'], bs_r.inputs['Normal'])
        bs_r.inputs['Roughness'].default_value = 0.68
        _mul_ao(nt_r, bs_r, dist=0.35, dark=0.64)

    # 3. Genuine Multi-Tone Wet River-Cobble Bioswale Bed under BOTH small bridges (ZERO putty-grey mirror sheet!)
    if 'dorm_swale_bed' in mats:
        msw = mats['dorm_swale_bed']; nt_sw = msw.node_tree
        nt_sw.nodes.clear()
        out_sw = nt_sw.nodes.new('ShaderNodeOutputMaterial')
        bs_sw = nt_sw.nodes.new('ShaderNodeBsdfPrincipled')
        geo_sw = nt_sw.nodes.new('ShaderNodeNewGeometry')
        v_cob = nt_sw.nodes.new('ShaderNodeTexVoronoi'); v_cob.inputs['Scale'].default_value = 11.5
        nt_sw.links.new(geo_sw.outputs['Position'], v_cob.inputs['Vector'])
        v_peb = nt_sw.nodes.new('ShaderNodeTexVoronoi'); v_peb.inputs['Scale'].default_value = 34.0
        nt_sw.links.new(geo_sw.outputs['Position'], v_peb.inputs['Vector'])
        sep_c = nt_sw.nodes.new('ShaderNodeSeparateColor'); nt_sw.links.new(v_cob.outputs['Color'], sep_c.inputs['Color'])
        cr_c = nt_sw.nodes.new('ShaderNodeValToRGB'); cr_c.color_ramp.interpolation = 'CONSTANT'
        c0, c1 = cr_c.color_ramp.elements[0], cr_c.color_ramp.elements[1]
        c0.position, c0.color = 0.00, (0.045, 0.048, 0.044, 1.0)
        cm1 = cr_c.color_ramp.elements.new(0.28); cm1.color = (0.12, 0.125, 0.115, 1.0)
        cm2 = cr_c.color_ramp.elements.new(0.56); cm2.color = (0.21, 0.195, 0.17, 1.0)
        c1.position, c1.color = 0.80, (0.16, 0.125, 0.095, 1.0)
        nt_sw.links.new(sep_c.outputs['Red'], cr_c.inputs['Fac'])
        # Dark damp silt gaps between rounded river cobbles (Distance > 0.36 -> dark wet gravel!)
        gap_m = nt_sw.nodes.new('ShaderNodeMapRange'); gap_m.clamp = True
        gap_m.inputs['From Min'].default_value = 0.30; gap_m.inputs['From Max'].default_value = 0.44
        gap_m.inputs['To Min'].default_value = 0.0; gap_m.inputs['To Max'].default_value = 1.0
        nt_sw.links.new(v_cob.outputs['Distance'], gap_m.inputs['Value'])
        mix_sw = nt_sw.nodes.new('ShaderNodeMix'); mix_sw.data_type = 'RGBA'
        nt_sw.links.new(gap_m.outputs['Result'], mix_sw.inputs[0])
        nt_sw.links.new(cr_c.outputs['Color'], mix_sw.inputs[6])
        mix_sw.inputs[7].default_value = (0.025, 0.030, 0.024, 1.0)  # wet mossy silt crevices
        nt_sw.links.new(mix_sw.outputs[2], bs_sw.inputs['Base Color'])
        # Damp stone sheen on cobble crowns, matte in crevices (ZERO smooth mirror epoxy!)
        mr_rsw = nt_sw.nodes.new('ShaderNodeMapRange'); mr_rsw.clamp = True
        mr_rsw.inputs['From Min'].default_value = 0.0; mr_rsw.inputs['From Max'].default_value = 1.0
        mr_rsw.inputs['To Min'].default_value = 0.28; mr_rsw.inputs['To Max'].default_value = 0.62
        nt_sw.links.new(gap_m.outputs['Result'], mr_rsw.inputs['Value'])
        nt_sw.links.new(mr_rsw.outputs['Result'], bs_sw.inputs['Roughness'])
        bs_sw.inputs['Specular IOR Level'].default_value = 0.44
        bs_sw.inputs['Coat Weight'].default_value = 0.0
        # Strong 3D dome-shaped cobble normal relief + fine pebble gravel bump
        inv_d = nt_sw.nodes.new('ShaderNodeMath'); inv_d.operation = 'SUBTRACT'; inv_d.inputs[0].default_value = 1.0
        nt_sw.links.new(v_cob.outputs['Distance'], inv_d.inputs[1])
        bp_c1 = nt_sw.nodes.new('ShaderNodeBump'); bp_c1.inputs['Strength'].default_value = 0.85; bp_c1.inputs['Distance'].default_value = 0.042
        nt_sw.links.new(inv_d.outputs['Value'], bp_c1.inputs['Height'])
        bp_c2 = nt_sw.nodes.new('ShaderNodeBump'); bp_c2.inputs['Strength'].default_value = 0.35; bp_c2.inputs['Distance'].default_value = 0.012
        nt_sw.links.new(v_peb.outputs['Distance'], bp_c2.inputs['Height'])
        nt_sw.links.new(bp_c1.outputs['Normal'], bp_c2.inputs['Normal'])
        nt_sw.links.new(bp_c2.outputs['Normal'], bs_sw.inputs['Normal'])
        nt_sw.links.new(bs_sw.outputs['BSDF'], out_sw.inputs['Surface'])
        _mul_ao(nt_sw, bs_sw, dist=0.55, dark=0.50)

    # 4. Canteen tiled floor, oak tables, molded stools & calibrated daytime signage/LEDs!
    if 'canteen_floor_tile' in mats:
        mft = mats['canteen_floor_tile']; bs_ft = nodes(mft, 'BSDF_PRINCIPLED')[0]
        bs_ft.inputs['Roughness'].default_value = 0.28
        bs_ft.inputs['Coat Weight'].default_value = 0.22
        bs_ft.inputs['Coat Roughness'].default_value = 0.18
        _mul_ao(mft.node_tree, bs_ft, dist=0.45, dark=0.68)

    if 'canteen_table_oak' in mats:
        mto = mats['canteen_table_oak']
        patina(mto, pbr / 'wood_table_worn_albedo.jpg', 2.0, 0.30, 1.0, 0.002)
        bs_to = nodes(mto, 'BSDF_PRINCIPLED')[0]
        bs_to.inputs['Roughness'].default_value = 0.36
        _mul_ao(mto.node_tree, bs_to, dist=0.30, dark=0.70)

    for sk in ('canteen_stool_orange', 'canteen_stool_blue'):
        if sk in mats:
            ms_c = mats[sk]; bs_sc = nodes(ms_c, 'BSDF_PRINCIPLED')[0]
            bs_sc.inputs['Roughness'].default_value = 0.34
            bs_sc.inputs['Coat Weight'].default_value = 0.20
            bs_sc.inputs['Coat Roughness'].default_value = 0.22
            _mul_ao(ms_c.node_tree, bs_sc, dist=0.25, dark=0.68)

    # Daytime-calibrated natural acrylic signboard (obeys natural shade, zero artificial glow!) & clean indoor LEDs
    if 'campus_store_sign_lightbox' in mats:
        mss = mats['campus_store_sign_lightbox']; bs_ss = nodes(mss, 'BSDF_PRINCIPLED')[0]
        bs_ss.inputs['Roughness'].default_value = 0.28
        bs_ss.inputs['Coat Weight'].default_value = 0.28
        bs_ss.inputs['Coat Roughness'].default_value = 0.16
        bs_ss.inputs['Emission Strength'].default_value = 0.05

    if 'canteen_menu_lightbox' in mats:
        mml = mats['canteen_menu_lightbox']; bs_ml = nodes(mml, 'BSDF_PRINCIPLED')[0]
        bs_ml.inputs['Emission Strength'].default_value = 1.15

    if 'canteen_led_3500k' in mats:
        # Clamp camera brightness & ZERO glossy bounce on interior strip LEDs -> eliminates top-left glass firefly band in girls_store_bridge.png!
        mcl = mats['canteen_led_3500k']; nt_cl = mcl.node_tree; bs_cl = nodes(mcl, 'BSDF_PRINCIPLED')[0]
        lp_cl = nt_cl.nodes.new('ShaderNodeLightPath')
        em_cl = nt_cl.nodes.new('ShaderNodeMath'); em_cl.operation = 'MULTIPLY_ADD'
        em_cl.inputs[1].default_value = 3.0; em_cl.inputs[2].default_value = 0.65
        nt_cl.links.new(lp_cl.outputs['Is Camera Ray'], em_cl.inputs[0])
        ng_cl = nt_cl.nodes.new('ShaderNodeMath'); ng_cl.operation = 'SUBTRACT'; ng_cl.inputs[0].default_value = 1.0
        nt_cl.links.new(lp_cl.outputs['Is Glossy Ray'], ng_cl.inputs[1])
        ef_cl = nt_cl.nodes.new('ShaderNodeMath'); ef_cl.operation = 'MULTIPLY'
        nt_cl.links.new(em_cl.outputs['Value'], ef_cl.inputs[0])
        nt_cl.links.new(ng_cl.outputs['Value'], ef_cl.inputs[1])
        nt_cl.links.new(ef_cl.outputs['Value'], bs_cl.inputs['Emission Strength'])

    # Slightly darker honed granite vestibule floor inside Mingde entrance (eliminates chalk-white threshold blowout in angle.png!)
    ent_col = bpy.data.objects.get('Campus_Entrance_Colonnades')
    if ent_col and 'granite_grey' in mats:
        lob_m = mats['granite_grey'].copy()
        lob_m.name = 'Photo | Mingde vestibule stone'
        bs_lb = nodes(lob_m, 'BSDF_PRINCIPLED')[0]
        bs_lb.inputs['Roughness'].default_value = 0.42
        _mul_ao(lob_m.node_tree, bs_lb, dist=0.90, dark=0.52)
        sc_lb = lob_m.node_tree.nodes.new('ShaderNodeVectorMath'); sc_lb.operation = 'SCALE'
        sc_lb.inputs['Scale'].default_value = 0.68
        lob_m.node_tree.links.new(bs_lb.inputs['Base Color'].links[0].from_socket, sc_lb.inputs[0])
        lob_m.node_tree.links.new(sc_lb.outputs[0], bs_lb.inputs['Base Color'])
        for idx_m, mm in enumerate(ent_col.data.materials):
            if mm and mm.name == 'granite_grey':
                ent_col.data.materials[idx_m] = lob_m

    # Subtle bevel on dark_metal architectural mullions, bridge rails & canopies across the whole campus!
    if 'dark_metal' in mats:
        mdm = mats['dark_metal']; bs_dm = nodes(mdm, 'BSDF_PRINCIPLED')[0]
        if not bs_dm.inputs['Normal'].is_linked:
            bev_dm = mdm.node_tree.nodes.new('ShaderNodeBevel'); bev_dm.samples = 3; bev_dm.inputs['Radius'].default_value = 0.004
            mdm.node_tree.links.new(bev_dm.outputs['Normal'], bs_dm.inputs['Normal'])
        _mul_ao(mdm.node_tree, bs_dm, dist=0.35, dark=0.68)
