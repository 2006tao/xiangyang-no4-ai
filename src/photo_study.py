"""Repeatable Cycles contact sheets from the complete normal-season master."""
import sys
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0, str(Path(__file__).resolve().parent))
from production import ROOT, job, render_png
from world import setup_cycles_optix
from scene_audit import inspect_scene

VIEWS = {
    "low": ((-16,-77,1.35),(-11,-66,1.52),30),
    "colonnade": ((46,85,2.54),(40,97,2.1),30),
    "lotus": ((39,89,1.14),(41,94,0.68),42),
    "reflection": ((50,83,2.15),(24,49,5.8),34),
    "traverse": ((54,80,4.9),(37,97,2.55),35),
    "cross": ((51,82,3.45),(37,97,2.35),38),
    "shade": ((47,68,1.58),(34,62,3.5),26),
    "angle": ((-26,-8,2.65),(-44,-20,4.7),32),
    "timber": ((49.5,84.5,1.72),(38.0,96.5,2.05),30),
    "above": ((13,70,25),(46,96,2),37),
    "inside": ((51,98,1.94),(36,97,2),23),
    "waterline": ((51,83,1.32),(37,97,2),38),
    "shoreline": ((36,87,1.51),(18,49,5.8),34),
    "pergola": ((36,81,1.48),(49,97,2.1),28),
    "isle": ((53,75,1.72),(26,56,5.32),32),
    "towards": ((-22,-30,1.8),(-12,-80,5),32),
    "pass": ((-17,-78,2.8),(-23,-19,6),40),
    "arch": ((-16,-31,3),(-44,-18,5),32),
    'grove': ((-20,-79,3.2),(-12,-46,5),31),
    'east': ((57,70,3.4),(21,53,6.5),34),
    'willow': ((48,56,1.55),(32,63,4.4),29),
    'path': ((-17,-83,2.4),(-20,-42,4.1),35),
    'garden': ((49,85,4.0),(28,53,5),32),
    'walk': ((-10,-87,1.7),(-14,-36,6),38),
    'shore': ((46,74,2.05),(26,54,3.3),37),
    'quad': ((-3,-48,7),(-41,-15,6),36),
    'rise': ((70,88,12),(15,51,7),39),
    'bank': ((39,83,2.5),(-2,53,6),28),
    'lake': ((53,62,2.2),(6,49,7),27),
    'hall': ((-23,-16,1.72),(-44,-19,5),28),
    'lane': ((-3,-89,2),(-10,-55,6),32),
    'air': ((90,65,33),(1,46,7),34),
    'gate': ((34,-213,4.7),(26.4,-156.73,5),28),
    'gym_piloti': ((-154.55,-20.12,2.02),(-177.20,-4.55,1.88),26),
    'gym_piloti_out': ((-175.27,-24.13,2.02),(-158.26,1.56,2.10),26),
    'gym_piloti_close': ((-162.52,-12.39,1.62),(-167.55,-9.68,1.25),35),
    'gym_ext_north': ((-169.5,31.5,2.60),(-170.5,-8.0,6.50),24),
    'gym_ext_south': ((-186.5,-66.5,4.20),(-166.5,-22.0,7.20),24),
    'gym_arena_2f': ((-187.5,-30.8,8.25),(-160.5,-11.5,7.30),24),
    'plaza_crest': ((26.0,-132.0,5.2),(17.0,-96.0,1.8),28),
    'canteen_south': ((26.0,176.0,4.2),(32.0,204.0,5.5),26),
    'canteen_baiweixuan': ((12.0,165.0,4.0),(23.0,206.0,5.6),25),
    'canteen_siweixuan': ((61.5,187.0,3.6),(73.5,216.0,5.6),25),
    'boys_store_bridge': ((-9.0,200.5,2.3),(-20.0,193.0,2.0),26),
    'girls_store_bridge': ((102.5,184.5,2.3),(113.5,196.5,2.2),28),
    'dorms_overview': ((108.0,104.0,29.0),(146.0,168.0,9.5),26),
    'track_courts': ((115.0,-94.0,30.0),(188.0,-32.0,4.0),24),
    'lab_houde': ((22.0,56.0,22.0),(86.0,92.0,8.0),26),
    'library_atrium': ((-3.2,17.2,2.85),(2.2,30.5,4.10),21),
    # 3 exact 1:1 drone reference audit views (matching step_27_shot_7, step_57_shot_4, step_16_shot_4/step_27_shot_4!)
    'aerial_front_axis': ((16.0,-228.0,56.0),(22.0,-68.0,8.0),26),
    'aerial_xuehai': ((34.0,34.0,25.0),(44.0,86.0,4.0),24),
    'aerial_canteens': ((52.0,148.0,32.0),(48.0,214.0,7.5),26),
    'corridor_mingde_2f': ((-51.1,-44.6,5.62),(-48.1,-64.0,5.32),24),
}

# Photographic DSLR metering per shaded interior/north camera (sunlit exteriors keep base -0.18 EV).
EXPOSURE_OVERRIDES = {
    'gym_piloti': 1.65,
    'gym_piloti_out': 1.50,
    'gym_piloti_close': 1.65,
    'gym_ext_north': 0.38,
    'gym_arena_2f': 0.32,
    'girls_store_bridge': 0.25,
    'library_atrium': 0.72,
    'corridor_mingde_2f': 0.56,
}


def cameras(scene):
    group = bpy.data.collections.new('Photo | viewpoints')
    scene.collection.children.link(group)
    for name, (loc, aim, lens) in VIEWS.items():
        camera = bpy.data.objects.new('Photo_'+name, bpy.data.cameras.new(name))
        group.objects.link(camera)
        camera.location = loc
        camera.rotation_euler = (Vector(aim)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
        camera.data.lens = lens
        camera.data.clip_end = 3600
        # Subtle physical full-frame architectural lens DoF focused on exact aim target.
        camera.data.dof.use_dof = True
        camera.data.dof.focus_distance = (Vector(aim) - Vector(loc)).length
        camera.data.dof.aperture_fstop = 5.6 if name in ('gym_piloti_close', 'lotus', 'inside') else 8.0


def build(scene):
    import photo_day as day
    import photo_botany as plants
    day.daylight(scene)
    day.foliage()
    day.ripples()
    group = bpy.data.collections.new('Photo | planting and shoreline')
    scene.collection.children.link(group)
    day.finishes()
    day.gym_finishes(scene, group)
    day.north_campus_finishes(scene, group)
    day.coping(group)
    plants.willow(group)
    plants.loosen()
    plants.planting(group)
    plants.avenue(group)
    import photo_pergola
    photo_pergola.build(group)
    plants.water_garden(group)
    plants.understory(group)
    plants.foreground_lawns(group)
    plants.tree_pits_and_fallen_leaves(group)


def main():
    import time
    from studio import open_blend
    from production import fingerprint
    args = sys.argv[sys.argv.index('--')+1:]
    stage, *views = args or ['preview']
    if stage not in ('baseline','preview','save','verify','motion','motion_piloti','motion_north') or set(views)-VIEWS.keys():
        raise ValueError('Choose baseline, preview, save, verify, motion, motion_piloti or motion_north and views from '+str(list(VIEWS)))
    archived = stage in ('verify','motion','motion_piloti','motion_north')
    master = ROOT/'xiangyang_no4_shuiyunshu.blend'
    edition = ROOT/'xiangyang_no4_photographic.blend'
    source = edition if archived else master
    with job('still', output_mib=420, label='photo-'+stage) as report:
        open_blend(source,report)
        scene = bpy.context.scene
        exposure, depth = scene.view_settings.exposure,scene.cycles.transparent_max_bounces
        width,samples = {'verify':(1536,40),'motion':(768,16),'motion_piloti':(768,20),'motion_north':(768,18)}.get(stage,(768,12))
        setup_cycles_optix(scene,samples=samples,width=width,height=width*9//16)
        scene.view_settings.exposure = exposure
        scene.cycles.transparent_max_bounces = depth
        paths = [source,Path(__file__),ROOT/'src/world.py']
        if not archived:
            cameras(scene)
            if stage!='baseline':
                build(scene)
                paths.append(ROOT/'data/osmData.json')
                paths += [ROOT/'src'/name for name in ('photo_day.py','photo_botany.py','photo_pergola.py','geom.py','build_foliage.py')]
                paths += [Path(bpy.path.abspath(i.filepath)) for i in bpy.data.images
                          if i.users and i.filepath and i.source=='FILE' and not i.packed_file]
        key = fingerprint(paths,(bpy.app.version_string,stage,width,samples))
        out = ROOT/'renders'/'photo'/stage/key
        report.update(directory=str(out),samples=samples,width=width,device=scene.cycles.device)
        print('OUTPUT',out,flush=True)
        if stage=='save':
            bpy.ops.file.pack_all()
        inspect_scene(report)
        if stage=='save' or archived:
            if report['external_files']:
                raise RuntimeError('Missing packed inputs: '+str(report['external_files']))
        if stage=='save':
            scene.camera = bpy.data.objects["Photo_garden"]
            scene.render.filepath = '//renders/photo/manual/'
            scene.render.resolution_x,scene.render.resolution_y = 1920,1080
            scene.cycles.samples = 64
            scene.cycles.adaptive_threshold = .015
            scene['photo_build'] = key
            if edition.exists():
                raise FileExistsError('Preserve the edited edition. Move it to a revision folder before rebuilding.')
            if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(edition),compress=True):
                raise RuntimeError('Save failed')
            report['saved'] = str(edition)
            scene.render.resolution_x, scene.render.resolution_y = width,width*9//16
            scene.cycles.samples = samples
        times = report['frames'] = {}
        def shot(name):
            start = time.perf_counter()
            if render_png(scene,out/(name+'.png')):
                times[name] = round(time.perf_counter()-start,3)
        if stage=='motion':
            # Dynamic 4.6m lateral Xuehai shoreline tracking glide framing BOTH full mirrored willow island & timber promenade (劝学长廊)!
            cam = scene.camera = bpy.data.objects['Photo_garden']
            base_exp = scene.view_settings.exposure
            scene.view_settings.exposure = -0.18
            p_start = Vector((52.5, 86.5, 2.35))
            p_end = Vector((49.2, 81.2, 2.25))
            a_start = Vector((35.5, 72.0, 3.20))
            a_end = Vector((32.0, 62.5, 3.00))
            cam.data.lens = 24.0
            for i in range(12):
                t = i / 11.0
                cam.location = p_start.lerp(p_end, t)
                cam.rotation_euler = (a_start.lerp(a_end, t) - cam.location).to_track_quat('-Z', 'Y').to_euler()
                cam.data.dof.focus_distance = (a_start.lerp(a_end, t) - cam.location).length
                shot('track-%02d'%i)
            scene.view_settings.exposure = base_exp
        elif stage=='motion_piloti':
            # Continuous 12-frame Steadicam glide through the hollowed-out 1F Table Tennis Piloti!
            cam = scene.camera = bpy.data.objects['Photo_gym_piloti']
            base_exp = scene.view_settings.exposure
            scene.view_settings.exposure = EXPOSURE_OVERRIDES['gym_piloti']
            p_start = Vector((-154.5, -21.5, 2.02))
            p_end = Vector((-165.0, -11.5, 2.02))
            a_start = Vector((-176.5, -5.0, 1.88))
            a_end = Vector((-174.5, 14.0, 2.05))
            for i in range(12):
                t = i / 11.0
                cam.location = p_start.lerp(p_end, t)
                cam.rotation_euler = (a_start.lerp(a_end, t) - cam.location).to_track_quat('-Z', 'Y').to_euler()
                cam.data.dof.focus_distance = (a_start.lerp(a_end, t) - cam.location).length
                shot('piloti-%02d'%i)
            scene.view_settings.exposure = base_exp
        elif stage=='motion_north':
            # Continuous 12-frame Steadicam glide past Boys' 1F Store & Small Bridge (unobstructed north-east sweep!)
            cam = scene.camera = bpy.data.objects['Photo_boys_store_bridge']
            base_exp = scene.view_settings.exposure
            scene.view_settings.exposure = -0.18
            p_start = Vector((-7.5, 203.0, 2.30))
            p_end = Vector((-10.5, 195.5, 2.15))
            a_start = Vector((-20.5, 193.5, 2.05))
            a_end = Vector((-20.0, 193.0, 2.00))
            for i in range(12):
                t = i / 11.0
                cam.location = p_start.lerp(p_end, t)
                cam.rotation_euler = (a_start.lerp(a_end, t) - cam.location).to_track_quat('-Z', 'Y').to_euler()
                cam.data.dof.focus_distance = (a_start.lerp(a_end, t) - cam.location).length
                shot('north-%02d'%i)
            scene.view_settings.exposure = base_exp
        else:
            base_exp = scene.view_settings.exposure
            base_spp = scene.cycles.samples
            high_spp_interiors = {'corridor_mingde_2f', 'library_atrium', 'gym_arena_2f', 'gym_piloti', 'gym_piloti_close'}
            for name in views or ['isle','path','hall']:
                scene.view_settings.exposure = EXPOSURE_OVERRIDES.get(name, base_exp)
                scene.cycles.samples = max(base_spp, 96) if (stage == 'verify' and name in high_spp_interiors) else base_spp
                scene.camera = bpy.data.objects['Photo_'+name]
                shot(name)
            scene.cycles.samples = base_spp
            scene.view_settings.exposure = base_exp
        if times:
            report['render_s'] = round(sum(times.values())/len(times),3)

if __name__=='__main__':
    main()
