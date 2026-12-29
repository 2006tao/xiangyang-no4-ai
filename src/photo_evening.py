"""Blue hour lighting study, based on the packed daylight campus. Units in metres."""
import json
from math import ceil, cos, sin, tau, radians
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geom import poly_osm_to_bl
from production import ROOT, job, render_png, fingerprint
from scene_audit import inspect_scene
from studio import open_blend
from world import setup_cycles_optix

PLAN = ROOT/'data/osmData.json'
AMBER = (1, .48, .18)
WARM = (1, .66, .36)


def twilight(scene):
    scene.objects['Photo | sun'].hide_render = True
    for lamp in scene.objects:
        if lamp.name.startswith('Photo | Piloti Bounce'):
            lamp.hide_render = True
    world = scene.world
    world.name = 'Evening | twilight'
    nt = world.node_tree
    add, link = nt.nodes.new, nt.links.new
    bg = nt.nodes['Background']
    cloud = bg.inputs[0].links[0].from_socket
    z = add('ShaderNodeSeparateXYZ')
    z.location = -810, -110
    link(next(n for n in nt.nodes if n.type=='TEX_COORD').outputs['Generated'], z.inputs[0])
    sky = add('ShaderNodeValToRGB')
    sky.location = -530, -110
    ramp = sky.color_ramp
    ramp.elements[0].color = (.28, .29, .38, 1)
    ramp.elements.new(.17).color = (.088, .148, .282, 1)
    ramp.elements[2].position = .62
    ramp.elements[2].color = (.021, .046, .108, 1)
    link(z.outputs['Z'], sky.inputs[0])
    veil = add('ShaderNodeMixRGB')
    veil.location = -290, 340
    veil.blend_type = 'MULTIPLY'
    veil.inputs[0].default_value = .27
    veil.use_clamp = True
    link(sky.outputs[0], veil.inputs[1])
    link(cloud, veil.inputs[2])
    link(veil.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = .78
    mist = next(n for n in scene.node_tree.nodes if n.type=='MIX_RGB')
    mist.inputs[2].default_value = (.085,.135,.23,1)
    scene.view_settings.exposure = 1.04
    scene.cycles.sample_clamp_indirect = 4.0


def emission(name, rgb, strength):
    mat = bpy.data.materials[name]
    bs = next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    bs.inputs['Emission Color'].default_value = (*rgb, 1)
    bs.inputs['Emission Strength'].default_value = strength
    return mat


def east_bays(group):
    """Give the lake-facing spandrels a shallow physical cavity for parallax.
    Only selected sealed exterior panels in the stepped shell, never the atrium.
    """
    import bmesh
    from geom import add_box, finish_bmesh_object
    shell = bpy.data.objects['Campus_789741119_至美楼（A4）'].data
    pane = bpy.data.materials['zhimei_spandrel']
    glass = pane.copy()
    glass.name = 'Evening | reflective panes'
    tree = glass.node_tree
    bs = next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
    bs.inputs['Roughness'].default_value = .095
    clear = tree.nodes.new('ShaderNodeBsdfTransparent')
    clear.inputs[0].default_value = (.93,.975,.99,1)
    mix = tree.nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = .8
    tree.links.new(bs.outputs[0],mix.inputs[1])
    tree.links.new(clear.outputs[0],mix.inputs[2])
    out = next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL')
    tree.links.new(mix.outputs[0],out.inputs[0])
    clear.location = bs.location.x, bs.location.y+210
    mix.location = bs.location.x+300, bs.location.y
    out.location = mix.location.x+230, mix.location.y
    shell.materials.append(glass)
    # The existing shell uses local coordinates on Edge 7 rotated by 0.154 radians.
    u = Vector((cos(.154),sin(.154),0))
    v = Vector((-u.y,u.x,0))
    origin = Vector((3.12,15.72,0))
    bm = bmesh.new()
    def box(x,y,z,w,d,h,i):
        add_box(bm,*(origin+u*x+v*y).xy,z,w,d,h,i,.154)
    shade = bpy.data.materials.new('Evening | linen shade')
    shade.use_nodes = True
    mats = [bpy.data.materials['stucco_cream'], emission(shade.name, WARM, .12)]
    for name, color in [('ivory',(1,.8,.58)),('neutral',(.88,.955,1))]:
        m = bpy.data.materials.new('Evening | '+name)
        m.use_nodes = True
        mats.append(emission(m.name,color,8.5))

    # Identify whole rectangular window solids, including the back faces.
    expected = {
        (16.25,.48,62.1,3.92,6.95),
        (15.85,16.5,33,7.45,11.35), (15.22,33,39,7.45,11.35),
        (15.85,39,62.1,7.45,11.35), (15.22,33.15,38.85,12.25,13.95),
        (17.52,41.6,43.1,12.48,18.1), (17.52,45.2,46.7,12.48,18.1),
        (17.52,49,59.8,12.48,18.1),
    }
    front = set()
    for f in shell.polygons:
        if shell.materials[f.material_index] != pane:
            continue
        c = f.center-origin
        x,y,z = c.dot(u),c.dot(v),c.z
        if round(x,2) not in (16.25,15.85,15.22,17.52) or y<16 or z<4:
            continue
        if f.normal.dot(u)<.99:
            continue
        verts = [shell.vertices[i].co-origin for i in f.vertices]
        a,b = min(p.dot(v) for p in verts),max(p.dot(v) for p in verts)
        lo,hi = min(p.z for p in verts),max(p.z for p in verts)
        expected.remove(tuple(round(n,2) for n in (x,a,b,lo,hi)))
        front.update(f.vertices)
        # Place light wells in the thickness of the facade, x >= 13.9m.
        depth = min(2.6,x-13.96)
        floors = [(lo,15.32),(15.34,hi)] if hi-lo>5 else [(lo,hi)]
        for low,high in floors:
            floor = int(low/3.8+.1)
            count = max(1, round((b-a)/6))
            length = (b-a)/count
            mid = (low+high)*.5
            for boundary in range(count+1):
                box(x-depth*.5-.21,a+boundary*length,mid,depth-.42,.045,high-low,0)
            for j in range(count):
                yc = a+length*(j+.5)
                box(x-depth,yc,mid,.05,length,high-low,0)
                for zp in (low,high):
                    box(x-depth*.5-.21,yc,zp,depth-.42,length,.035,0)
                bay = round(yc/5.8)+floor*3
                if bay%7 in (0,2,5):
                    continue
                for k in (-1,1) if length>3 else (0,):
                    box(x-depth*.62,yc+length*.24*k,high-.155,.36,min(1.36,length*.64),.055,2+int(bay%3!=0))
                # Half-drawn roller shades behind occasional large panes.
                if length>4 and bay%3==1:
                    box(x-.52,yc+length*.32,high-.64,.035,length*.32,1.28,1)
    if expected or len(front) != 32:
        raise ValueError('Recheck the current Zhimei shell')
    # add_box makes disjoint prisms. Side faces connect front to back.
    vertices = set(front)
    for f in shell.polygons:
        if front.intersection(f.vertices):
            vertices.update(f.vertices)
    if len(vertices)!=64:
        raise ValueError('Pane geometry no longer consists of eight independent prisms')
    for f in shell.polygons:
        if vertices.issuperset(f.vertices):
            f.material_index = len(shell.materials)-1
    finish_bmesh_object(bm,'Evening | Zhimei east reveals',mats,group)


def install(group):
    def light(name, xyz, power, size, color=WARM, target=None, angle=80):
        lamp = bpy.data.lights.new(name, 'SPOT' if target else 'AREA')
        lamp.energy, lamp.color = power, color
        obj = bpy.data.objects.new(name, lamp)
        group.objects.link(obj)
        obj.location = xyz
        if target:
            obj.rotation_euler = (Vector(target)-Vector(xyz)).to_track_quat('-Z','Y').to_euler()
            lamp.spot_size, lamp.spot_blend = radians(angle), .78
            lamp.shadow_soft_size = size
        else:
            lamp.size = size
        return obj

    emission('lamp_warm', WARM, 4.5)
    # Stage 8.1 Full-Campus Evening Window Life (fixes flat pure-white sticker windows & harsh Tetris skyline!):
    # - Vertical ceiling-to-floor interior room gradient (1.0 at ceiling -> 0.30 at floor) + upper blind shadow band
    # - Rich 3000K golden dorm amber (Y > 135) vs varied 3600K-4600K classroom study lighting (Y <= 135)
    # - Non-clipping AgX emission strength [0.48..1.28] preserving real room warmth and depth!
    if 'warm_interior_lit' in bpy.data.materials:
        mw = bpy.data.materials['warm_interior_lit']; ntw = mw.node_tree
        bsw = next(n for n in ntw.nodes if n.type == 'BSDF_PRINCIPLED')
        for s_n in ('Emission Color', 'Emission Strength'):
            for lk in list(bsw.inputs[s_n].links):
                ntw.links.remove(lk)
        gw = ntw.nodes.new('ShaderNodeNewGeometry')
        scw = ntw.nodes.new('ShaderNodeVectorMath'); scw.operation = 'MULTIPLY'
        scw.inputs[1].default_value = (0.24, 0.24, 0.27)
        ntw.links.new(gw.outputs['Position'], scw.inputs[0])
        vw = ntw.nodes.new('ShaderNodeTexVoronoi'); vw.inputs['Scale'].default_value = 1.0; vw.inputs['Randomness'].default_value = 0.0
        ntw.links.new(scw.outputs[0], vw.inputs['Vector'])
        scol = ntw.nodes.new('ShaderNodeSeparateColor'); ntw.links.new(vw.outputs['Color'], scol.inputs['Color'])
        # Occupancy mask: ~52% lit rooms at evening study time, 48% dark
        lit_gt = ntw.nodes.new('ShaderNodeMath'); lit_gt.operation = 'GREATER_THAN'; lit_gt.inputs[1].default_value = 0.48
        ntw.links.new(scol.outputs['Red'], lit_gt.inputs[0])
        # Vertical ceiling-to-floor interior luminance gradient (brighter ceiling tube -> softer warm lower wall!)
        spw = ntw.nodes.new('ShaderNodeSeparateXYZ'); ntw.links.new(gw.outputs['Position'], spw.inputs['Vector'])
        zmw = ntw.nodes.new('ShaderNodeMath'); zmw.operation = 'MODULO'; zmw.inputs[1].default_value = 3.60
        ntw.links.new(spw.outputs['Z'], zmw.inputs[0])
        vgrad = ntw.nodes.new('ShaderNodeMapRange')
        vgrad.inputs['From Min'].default_value = 0.20; vgrad.inputs['From Max'].default_value = 3.10
        vgrad.inputs['To Min'].default_value = 0.30; vgrad.inputs['To Max'].default_value = 1.00
        ntw.links.new(zmw.outputs['Value'], vgrad.inputs['Value'])
        # Upper half-drawn roller blind shadow band in ~35% of lit windows
        is_sh = ntw.nodes.new('ShaderNodeMath'); is_sh.operation = 'GREATER_THAN'; is_sh.inputs[1].default_value = 2.05
        ntw.links.new(zmw.outputs['Value'], is_sh.inputs[0])
        has_sh = ntw.nodes.new('ShaderNodeMath'); has_sh.operation = 'GREATER_THAN'; has_sh.inputs[1].default_value = 0.62
        ntw.links.new(scol.outputs['Blue'], has_sh.inputs[0])
        sh_m = ntw.nodes.new('ShaderNodeMath'); sh_m.operation = 'MULTIPLY'
        ntw.links.new(is_sh.outputs['Value'], sh_m.inputs[0]); ntw.links.new(has_sh.outputs['Value'], sh_m.inputs[1])
        sh_att = ntw.nodes.new('ShaderNodeMapRange'); sh_att.inputs['To Min'].default_value = 1.0; sh_att.inputs['To Max'].default_value = 0.24
        ntw.links.new(sh_m.outputs['Value'], sh_att.inputs['Value'])
        # Dorm zone (Y > 135) biases strongly warm 3000K golden amber; teaching zone (Y <= 135) mixes warm & neutral study white!
        is_dorm = ntw.nodes.new('ShaderNodeMath'); is_dorm.operation = 'GREATER_THAN'; is_dorm.inputs[1].default_value = 135.0
        ntw.links.new(spw.outputs['Y'], is_dorm.inputs[0])
        em_teach = ntw.nodes.new('ShaderNodeValToRGB')
        em_teach.color_ramp.elements[0].position = 0.0; em_teach.color_ramp.elements[0].color = (1.0, 0.68, 0.36, 1.0)
        em_teach.color_ramp.elements[1].position = 0.65; em_teach.color_ramp.elements[1].color = (0.94, 0.96, 1.0, 1.0)
        ntw.links.new(scol.outputs['Green'], em_teach.inputs['Fac'])
        em_dorm = ntw.nodes.new('ShaderNodeValToRGB')
        em_dorm.color_ramp.elements[0].position = 0.0; em_dorm.color_ramp.elements[0].color = (1.0, 0.56, 0.22, 1.0)
        em_dorm.color_ramp.elements[1].position = 0.85; em_dorm.color_ramp.elements[1].color = (1.0, 0.78, 0.46, 1.0)
        ntw.links.new(scol.outputs['Green'], em_dorm.inputs['Fac'])
        mix_c = ntw.nodes.new('ShaderNodeMix'); mix_c.data_type = 'RGBA'
        ntw.links.new(is_dorm.outputs['Value'], mix_c.inputs['Factor'])
        ntw.links.new(em_teach.outputs['Color'], mix_c.inputs['A'])
        ntw.links.new(em_dorm.outputs['Color'], mix_c.inputs['B'])
        ntw.links.new(mix_c.outputs['Result'], bsw.inputs['Emission Color'])
        # Per-room intensity variation [0.55..1.30] * vertical gradient * blind attenuation * occupancy
        ivar = ntw.nodes.new('ShaderNodeMapRange'); ivar.inputs['To Min'].default_value = 0.55; ivar.inputs['To Max'].default_value = 1.28
        ntw.links.new(scol.outputs['Blue'], ivar.inputs['Value'])
        em_s1 = ntw.nodes.new('ShaderNodeMath'); em_s1.operation = 'MULTIPLY'
        ntw.links.new(lit_gt.outputs['Value'], em_s1.inputs[0]); ntw.links.new(vgrad.outputs['Result'], em_s1.inputs[1])
        em_s2 = ntw.nodes.new('ShaderNodeMath'); em_s2.operation = 'MULTIPLY'
        ntw.links.new(em_s1.outputs['Value'], em_s2.inputs[0]); ntw.links.new(sh_att.outputs['Result'], em_s2.inputs[1])
        em_s3 = ntw.nodes.new('ShaderNodeMath'); em_s3.operation = 'MULTIPLY'
        ntw.links.new(em_s2.outputs['Value'], em_s3.inputs[0]); ntw.links.new(ivar.outputs['Result'], em_s3.inputs[1])
        ntw.links.new(em_s3.outputs['Value'], bsw.inputs['Emission Strength'])
    # Multi-temperature distant Xiangyang apartment window twinkle (finer grid, warm amber/cream/soft-cool, non-clipping!)
    if 'city_win_ribbon_dark' in bpy.data.materials:
        mcw = bpy.data.materials['city_win_ribbon_dark']; ntc = mcw.node_tree
        bsc = next(n for n in ntc.nodes if n.type == 'BSDF_PRINCIPLED')
        gc = ntc.nodes.new('ShaderNodeNewGeometry')
        scc = ntc.nodes.new('ShaderNodeVectorMath'); scc.operation = 'MULTIPLY'; scc.inputs[1].default_value = (0.38, 0.38, 0.36)
        ntc.links.new(gc.outputs['Position'], scc.inputs[0])
        vc = ntc.nodes.new('ShaderNodeTexVoronoi'); vc.inputs['Scale'].default_value = 1.0; vc.inputs['Randomness'].default_value = 0.0
        ntc.links.new(scc.outputs[0], vc.inputs['Vector'])
        sc_c = ntc.nodes.new('ShaderNodeSeparateColor'); ntc.links.new(vc.outputs['Color'], sc_c.inputs['Color'])
        c_gt = ntc.nodes.new('ShaderNodeMath'); c_gt.operation = 'GREATER_THAN'; c_gt.inputs[1].default_value = 0.86
        ntc.links.new(sc_c.outputs['Red'], c_gt.inputs[0])
        c_ramp = ntc.nodes.new('ShaderNodeValToRGB')
        c_ramp.color_ramp.elements[0].position = 0.0; c_ramp.color_ramp.elements[0].color = (1.0, 0.62, 0.28, 1.0)
        cm1 = c_ramp.color_ramp.elements.new(0.55); cm1.color = (1.0, 0.84, 0.56, 1.0)
        c_ramp.color_ramp.elements[2].position = 1.0; c_ramp.color_ramp.elements[2].color = (0.82, 0.90, 1.0, 1.0)
        ntc.links.new(sc_c.outputs['Green'], c_ramp.inputs['Fac'])
        ntc.links.new(c_ramp.outputs['Color'], bsc.inputs['Emission Color'])
        c_iv = ntc.nodes.new('ShaderNodeMapRange'); c_iv.inputs['To Min'].default_value = 0.24; c_iv.inputs['To Max'].default_value = 0.58
        ntc.links.new(sc_c.outputs['Blue'], c_iv.inputs['Value'])
        c_mul = ntc.nodes.new('ShaderNodeMath'); c_mul.operation = 'MULTIPLY'
        ntc.links.new(c_gt.outputs['Value'], c_mul.inputs[0]); ntc.links.new(c_iv.outputs['Result'], c_mul.inputs[1])
        ntc.links.new(c_mul.outputs['Value'], bsc.inputs['Emission Strength'])
    # Deep cool twilight indigo on distant Xiangyang hills so they fade seamlessly into evening mist!
    for hk in ('xiangyang_distant_hills', 'xiangyang_far_ridge'):
        if hk in bpy.data.materials:
            mhk = bpy.data.materials[hk]; ntc_h = mhk.node_tree
            bsh = next(n for n in ntc_h.nodes if n.type == 'BSDF_PRINCIPLED')
            for lk in list(bsh.inputs['Base Color'].links):
                ntc_h.links.remove(lk)
            bsh.inputs['Base Color'].default_value = (0.024, 0.038, 0.068, 1.0) if hk == 'xiangyang_distant_hills' else (0.032, 0.048, 0.082, 1.0)
            bsh.inputs['Specular IOR Level'].default_value = 0.0
    emission('corridor_led_warm', WARM, 2.2)
    emission('campus_store_sign_lightbox', WARM, .75)
    emission('gym_piloti_led', (1,.88,.72), 3.5)
    if 'canteen_led_3500k' in bpy.data.materials:
        emission('canteen_led_3500k', (1.0, 0.86, 0.64), 2.3)
    # Warm & tame 1F canteen + Houde vestibule daytime AREA lights so dusk floors NEVER blow out stark white!
    for obj_l in bpy.data.objects:
        if obj_l.type == 'LIGHT':
            if obj_l.name.startswith('Light_Canteen_'):
                obj_l.data.energy = 1100.0
                obj_l.data.color = (1.0, 0.85, 0.62)
            elif obj_l.name == 'Light_Campus_HoudeVestibule':
                obj_l.data.energy = 140.0
                obj_l.data.color = (1.0, 0.86, 0.64)
    strip = emission('lakeside_led_gold', AMBER, 1.25)
    # Reuse the actual underside discs in the open-air hall. Share one light datablock.
    gym = bpy.data.objects['Campus_Gym_T1']
    cans = [gym.matrix_world @ f.center for f in gym.data.polygons
            if gym.data.materials[f.material_index].name=='gym_piloti_led'
            and abs(f.center.z-4.61)<.001 and f.normal.z<-.99]
    if len(cans)!=80:
        raise ValueError(f'Expected 80 piloti LED discs, got {len(cans)}')
    led = bpy.data.lights.new('Gym | recessed downlight','AREA')
    led.energy,led.color,led.shape,led.size = 13,(1,.87,.7),'DISK',.28
    led.spread = radians(136)
    led.specular_factor = .26
    for p in cans:
        fixture = bpy.data.objects.new(led.name,led)
        fixture.location = (*p.xy,p.z-.01)
        group.objects.link(fixture)
    # Soft upward terrazzo floor bounce into the Gym 1F waffle-slab coffers (including far-left bay!)
    piloti_up = bpy.data.lights.new('Gym | piloti coffer bounce', 'AREA')
    piloti_up.energy, piloti_up.color, piloti_up.size = 78.0, (1.0, 0.89, 0.76), 7.5
    piloti_up.spread = radians(158)
    for px_u, py_u in ((-156.0, -14.0), (-162.0, -10.0), (-174.0, -12.0), (-165.0, 2.0), (-176.0, 0.0)):
        fu = bpy.data.objects.new(piloti_up.name, piloti_up)
        fu.location = (px_u, py_u, 0.95)
        fu.rotation_euler = (radians(180.0), 0.0, 0.0)
        fu.visible_glossy = False
        group.objects.link(fu)
    # Exact-aimed evening dining & sign lighting on Baiweixuan & Siweixuan (NO off-target orange canopy splashes!)
    ca_c, sa_c = cos(0.149), sin(0.149)
    def _c2w(cx_c, cy_c, lx_c, ly_c, z_c):
        return (cx_c + lx_c * ca_c - ly_c * sa_c, cy_c + lx_c * sa_c + ly_c * ca_c, z_c)
    # Warm 2F interior dining hall glow shining softly through upper curtain walls & curved rotunda!
    for cname_l, cx_c, cy_c, spots_2f in (
        ('Bai2F', 26.0, 213.0, [(-24.0, -13.0, 7.2, 850), (-8.0, -12.0, 7.2, 1100), (2.0, -12.0, 7.2, 900)]),
        ('Si2F',  68.0, 224.0, [(-5.0, -11.0, 7.2, 950), (4.0, -11.0, 7.2, 950), (0.0, -11.0, 11.2, 650)]),
    ):
        for idx_2, (lx_2, ly_2, lz_2, en_2) in enumerate(spots_2f):
            light(f'{cname_l}_{idx_2}', _c2w(cx_c, cy_c, lx_2, ly_2, lz_2), en_2, 3.8, (1.0, 0.84, 0.58))
    # Soft downward terrace cafe glow on Baiweixuan 3F outdoor tables (aimed DOWN, zero orange splash on empty parapet!)
    for tx_3 in (-8.0, 2.0):
        light(f'Bai3F_Terrace_{tx_3:.0f}', _c2w(26.0, 213.0, tx_3, -15.0, 10.6), 95, 2.2, (1.0, 0.78, 0.48))
    # Precision-aimed sign graze lights hitting directly onto enlarged `百味轩` & `思味轩` calligraphy from slightly above!
    light('Baiweixuan | sign', _c2w(26.0, 213.0, 10.0, -25.2, 9.2), 260, 0.65, (1.0, 0.86, 0.68), _c2w(26.0, 213.0, 10.0, -20.0, 6.45), 52)
    light('Siweixuan | sign',  _c2w(68.0, 224.0, 15.9, -22.5, 12.6), 310, 0.70, (1.0, 0.86, 0.68), _c2w(68.0, 224.0, 15.9, -17.1, 9.65), 54)
    # Warm footpath streetlamp pools along dorm courtyard walkways (lifts crushed pitch-black lawn in dorms_overview Evening!)
    for idx_dc, (dx_l, dy_l) in enumerate(((124.0, 134.0), (138.0, 138.0), (154.0, 144.0), (132.0, 158.0), (152.0, 162.0), (170.0, 152.0))):
        light(f'Dorm | path_{idx_dc}', (dx_l, dy_l, 4.6), 145, 0.60, WARM)
    # Only the downward faces of the 5.22m high lantern heads, once per fixture.
    props = bpy.data.objects['Campus_Grounds_Props']
    for face in props.data.polygons:
        if face.material_index == 4 and face.normal.z < -.99 and abs(face.center.z-5.18)<.005:
            loc = props.matrix_world @ face.center
            light('Campus | path', (*loc.xy, loc.z-.04), 115, .48)

    # A low shielded fitting, instanced on the planted side of the stone edging.
    import bmesh
    from geom import add_box, finish_bmesh_object
    bm = bmesh.new()
    add_box(bm,0,0,.42,.135,.135,.78)
    add_box(bm,0,0,.845,.135,.135,.07,1)
    add_box(bm,0,0,.907,.161,.161,.054)
    post = finish_bmesh_object(bm,'Evening | path lantern',
        [bpy.data.materials['dark_metal'], bpy.data.materials['lamp_warm']],group,bevel=.004)
    for i, (ly_b, d_b) in enumerate(((33.5, -5.5), (33.5, 5.5), (52.5, -4.8), (52.5, 4.8), (82.0, -5.2), (82.0, 5.2))):
        # Two posts per updated curbed bed, leaving the cross-axis entrance plaza clear.
        ly = ly_b + d_b
        x = 20.83-31.97*cos(.142)-ly*sin(.142)
        y = -106.08-31.97*sin(.142)+ly*cos(.142)
        obj = post if not i else bpy.data.objects.new(post.name,post.data)
        if i:
            group.objects.link(obj)
        obj.location = x,y,0
        obj.rotation_euler.z = .142
        light('Walk | shielded', (x-.11,y,.84), 17,.075,WARM,(x-2,y-.3,.08),120)
    for side in (-1,1):
        light('Plaza | relief', (22+side*4.85,-114,3.55), 364,.48,WARM,(21+side*1.8,-107,2.7),62)

    # An undercut following the 48-sided island coping. The water sees the same source.
    curve = bpy.data.curves.new('Xuehai | recessed strip', 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth, curve.bevel_resolution = .015, 1
    curve.materials.append(strip)
    ring = curve.splines.new('POLY')
    ring.points.add(47)
    ring.use_cyclic_u = True
    for i,p in enumerate(ring.points):
        a = tau*i/48
        p.co = 35+5.22*cos(a), 62+5.22*sin(a), .417, 1
    group.objects.link(bpy.data.objects.new(curve.name,curve))
    for i in range(4):
        a = tau*(i+.28)/4
        x,y = cos(a), sin(a)
        w_l = light('Xuehai | willow', (35+4.4*x,62+4.4*y,.78), 330,.52,(1,.65,.36),
                    (35+2.15*x,62+2.15*y,6.4), 78)
        w_l.visible_glossy = False  # kills bright-yellow leaf fireflies on lower willow fringe!

    # Shallow grazing light at the trunk, and small pools along the planted paths.
    light('Xuehai | trunk', (36.42,63.22,.69), 38,.23,WARM,(35,62,2.1),93)
    for tree in list(bpy.context.scene.objects):
        if not tree.name.startswith(('Tree_Ginkgo','Tree_Camphor','Tree_Magnolia')):
            continue
        x,y,z = tree.location
        if (-23<x<55 and -128<y<30 or 16<x<65 and 30<y<105) and z>-.1:
            if -23<x<-5 and -93<y<-18 or int(abs(x+y)*10)%3==0:
                light('Campus | tree', (x-.99,y+.48,z+.81), 109,.22,WARM,(x,y,z+4.1),84)

    # Warm light below the eight gilded pier heads on the main axis (aligned to updated Stage 9 pillar positions!)
    for side in (-1,1):
        for ly in (26.5, 52.5, 79.0, 98.5):
            x = 20.83+side*21.2*cos(.142)-ly*sin(.142)
            y = -106.08+side*21.2*sin(.142)+ly*cos(.142)
            light('Plaza | grazers', (x+side*1.38,y+.15*side,.32), 185,.20,WARM,
                  (x+side*.45,y+.06*side,6.2),52)
    # Subtle warm grazing accent on the national flag at twilight (eliminates dark fold band on lower flag in plaza_crest Eve!)
    light('Flag | evening graze', (4.38, -2.5, 11.2), 260, 0.85, (1.0, 0.90, 0.78), (5.5, 4.5, 15.8), 55)
    roads = json.loads(PLAN.read_text())['campusRoads']
    pts = list(map(Vector,poly_osm_to_bl(next(r['points'] for r in roads if r['id']==823115618))))
    # The original 2.73 m inset strip is buried in the 2.76 m stone step.
    # Re-seat the emitter just outside the riser, following its mitred corners.
    mesh = bpy.data.objects['Photo | Quanxue slats and terraces'].data
    faces = [p for p in mesh.polygons if mesh.materials[p.material_index]==strip]
    normals = [Vector((a.y-b.y,b.x-a.x)).normalized() for a,b in zip(pts,pts[1:])]
    offsets = [normals[0]] + [(a+b)/(1+a.dot(b)) for a,b in zip(normals,normals[1:])] + [normals[-1]]
    for index in {i for p in faces for i in p.vertices}:
        vert = mesh.vertices[index]
        k = min(range(len(pts)),key=lambda i:(vert.co.xy-pts[i]-offsets[i]*2.73).length)
        vert.co.xy += offsets[k]*.036
        vert.co.z += .015
    mesh.update()
    for a,b in zip(pts,pts[1:]):
        count = ceil((a-b).length/4)
        for i in range(count):
            light('Quanxue | soffit', (*a.lerp(b,(i+.5)/count),3.54), 40, 1.6, AMBER)

    def gate(x,y,z):
        return (26.4+x*cos(.1348)-y*sin(.1348),-156.73+x*sin(.1348)+y*cos(.1348),z)
    for x, pwr in ((-21.7, 210), (-11.3, 380), (11.3, 380), (21.7, 210)):
        # Positioned strictly outside the full-depth 9.24m piers (y=-5.35) so ALL 4 piers & outer side portals glow warmly!
        light('Gate | pier', gate(x, -5.35, .28), pwr, .42, WARM, gate(x, -4.5, 6.2), 54)
    for x in (-7,0,7):
        light('Gate | frieze',gate(x,-7,.4), 1950,.60,WARM,gate(x,-4.9,9.9),58)
    for x in (-16.5,-6,6,16.5):
        light('Gate | soffit',gate(x,0,7.65), 185,2.4)
    for side in (-1,1):
        light('Gate | carved book', gate(side*3.45,-29.8,2.7), 345,.52,WARM,gate(side*1.5,-23.28,1.7),46)
    # Aim evening letter grazers directly onto the true relocated Mingde & Lide main entrance signs!
    light('Mingde | letters', (-33.5, -48.4, 1.35), 420, .52, (1,.86,.68), (-37.0, -49.0, 4.10), 72)
    light('Houde | letters', (60.5,77.6,2.1), 115,.46,(1,.86,.68),(65.5,78.4,4.38),58)
    light('Lide | letters', (50.8, -33.1, 1.35), 320, .48, WARM, (55.4, -32.4, 4.10), 68)
    for x in (-6,-2,2,6):
        light('Mingde | entrance',(-44.4-x*sin(.155)+2.4*cos(.155),
                                   -18.5+x*cos(.155)+2.4*sin(.155),3.48),45,1.65)


def glide(scene, group):
    """Match the 12 daylight test poses. Keep the original still camera untouched."""
    camera = bpy.data.objects['Photo_garden'].copy()
    camera.data = camera.data.copy()
    camera.name = 'Evening | shoreline'
    group.objects.link(camera)
    camera.data.lens = 24
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 12, 12
    for frame in range(1,13):
        t = (frame-1)/11
        camera.location = Vector((52.5,86.5,2.35)).lerp(Vector((49.2,81.2,2.25)),t)
        direction = Vector((35.5,72,3.2)).lerp(Vector((32,62.5,3)),t) - camera.location
        camera.rotation_euler = direction.to_track_quat('-Z','Y').to_euler()
        camera.data.dof.focus_distance = direction.length
        camera.keyframe_insert(data_path='location',frame=frame)
        camera.keyframe_insert(data_path='rotation_euler',frame=frame)
        camera.data.keyframe_insert(data_path='dof.focus_distance',frame=frame)
    # Advection in metres, upstream of the existing anisotropic ripple scales.
    tree = bpy.data.materials['water_lake'].node_tree
    for noise in list(tree.nodes):
        if noise.type!='TEX_NOISE' or noise.inputs['Scale'].default_value<1.4:
            continue
        stretch = noise.inputs[0].links[0].from_node
        offset = tree.nodes.new('ShaderNodeVectorMath')
        offset.operation = 'ADD'
        offset.label = 'Evening | wind drift'
        offset.location = stretch.location.x-205,stretch.location.y
        tree.links.new(stretch.inputs[0].links[0].from_socket,offset.inputs[0])
        tree.links.new(offset.outputs[0],stretch.inputs[0])
        speed = .058 if noise.inputs['Scale'].default_value>4 else .115
        for frame in (1,12):
            travel = speed*(frame-1)/scene.render.fps
            offset.inputs[1].default_value = (.31*travel,-travel,0)
            offset.inputs[1].keyframe_insert(data_path='default_value',frame=frame)
    for fc in tree.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'
    scene.frame_set(1)


def main(args):
    stage, *views = args or ['preview']
    edition = ROOT/'xiangyang_no4_evening.blend'
    building = stage in ('preview','save')
    source = ROOT/'xiangyang_no4_photographic.blend' if building else edition
    width,samples = dict(preview=(768,12), save=(768,16), verify=(1536,40),motion=(768,24))[stage]
    with job('still', output_mib=460, label='photo-evening-'+stage) as report:
        open_blend(source,report)
        scene = bpy.context.scene
        exposure, depth = scene.view_settings.exposure, scene.cycles.transparent_max_bounces
        setup_cycles_optix(scene,samples=samples,width=width,height=width*9//16)
        scene.view_settings.exposure = exposure
        scene.cycles.transparent_max_bounces = depth
        if building:
            twilight(scene)
            group = bpy.data.collections.new('Evening | exterior lighting')
            scene.collection.children.link(group)
            install(group)
            east_bays(group)
            glide(scene,group)
            print('INSTALLED',len(group.objects),flush=True)
        key = fingerprint([source,Path(__file__),ROOT/'src/world.py',PLAN],
                          (bpy.app.version_string,stage,width,samples))
        out = ROOT/'renders/photo/stage7'/stage/key
        print('OUTPUT',out,flush=True)
        report.update(directory=str(out),samples=samples,width=width,device=scene.cycles.device)
        if stage=='save':
            bpy.ops.file.pack_all()
        if stage in ('verify','save'):
            scene.cycles.denoiser = 'OPENIMAGEDENOISE'
        inspect_scene(report)
        if report['external_files']:
            raise RuntimeError('External files: '+str(report['external_files']))
        if stage=='save':
            if edition.exists():
                raise FileExistsError(edition)
            scene.camera = bpy.data.objects['Photo_garden']
            scene.render.filepath = '//renders/photo/evening/'
            scene['evening_build'] = key
            scene.render.resolution_x,scene.render.resolution_y = 1920,1080
            scene.cycles.samples,scene.cycles.adaptive_threshold = 64,.015
            if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(edition),compress=True):
                raise RuntimeError('Save failed')
            report['saved'] = str(edition)
            scene.render.resolution_x,scene.render.resolution_y = width,width*9//16
            scene.cycles.samples = samples
        times = report['frames'] = {}
        motion = stage=='motion'
        names = ['shore-%02d'%i for i in range(12)] if motion else views or ['garden','timber','gate']
        for i,name in enumerate(names):
            if motion:
                scene.frame_set(i+1)
                scene.camera = bpy.data.objects['Evening | shoreline']
            else:
                scene.camera = bpy.data.objects['Photo_'+name]
            start = time.perf_counter()
            if render_png(scene,out/(name+'.png')):
                times[name] = round(time.perf_counter()-start,3)
        if times:
            report['render_s'] = round(sum(times.values())/len(times),3)


if __name__=='__main__':
    main(sys.argv[sys.argv.index('--')+1:])
