"""Open a protected audit copy in memory, or build an independent Cycles probe."""
import sys
import time
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from production import input_dir, check_textures, check_glb, ROOT, REPORTS, MIB, fingerprint, job, render_png
from scene_audit import inspect_scene
from world import setup_cycles_optix


def open_blend(path, report):
    start = time.perf_counter()
    if 'FINISHED' not in bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False):
        raise RuntimeError('Cannot load '+str(path))
    report.update(load_s=round(time.perf_counter()-start,3), blend_mib=round(path.stat().st_size/MIB,2))


def sample(report):
    key = fingerprint([__file__, ROOT/'src/world.py'], bpy.app.version_string)
    folder = REPORTS/'samples'/key
    folder.mkdir(exist_ok=True,parents=True)
    blend = folder/'arcade.blend'
    if not blend.exists():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        bpy.ops.mesh.primitive_cube_add(size=1)
        cube=bpy.context.object
        cube.data.materials.append(None)
        def block(name, color, size, positions):
            mat=bpy.data.materials.new(name)
            mat.diffuse_color=(*color,1)
            base=cube.copy()
            scene.collection.objects.link(base)
            base.name=name
            base.material_slots[0].link='OBJECT'
            base.material_slots[0].material=mat
            base.scale=size
            for i,xyz in enumerate(positions):
                obj=base if i==0 else base.copy()
                if i:
                    scene.collection.objects.link(obj)
                obj.location=xyz
        block('Sandstone',(.58,.48,.36),(8,3,.22),[(0,0,.11),(0,0,3.15)])
        block('Piers',(.75,.7,.57),(.25,.3,2.82),[(x,y,1.63) for x in range(-3,4,2) for y in (-1.23,1.23)])
        block('Timber',(.36,.13,.042),(.095,.15,2.82),[(x*.24,1.05,1.63) for x in range(-14,15)])
        block('Courtyard',(.23,.31,.21),(60,60,.1),[(0,0,-.05)])
        bpy.data.objects.remove(cube,do_unlink=True)
        scene.world=bpy.data.worlds.new('Sky')
        scene.world.color=(.52,.61,.8)
        bpy.ops.object.light_add(type='SUN',rotation=(.53,-.62,-.35))
        sun=bpy.context.object.data
        sun.energy=4
        sun.angle=.065
        sun.color=(1,.85,.68)
        bpy.ops.object.camera_add(location=(7.5,-11,5.2))
        scene.camera=bpy.context.object
        scene.camera.rotation_euler=(Vector((0,0,1.4))-scene.camera.location).to_track_quat('-Z','Y').to_euler()
        scene.camera.data.lens=43
        setup_cycles_optix(scene, samples=8,width=640,height=360)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
    open_blend(blend,report)
    scene=bpy.context.scene
    setup_cycles_optix(scene,samples=8,width=640,height=360)
    prefs=bpy.context.preferences.addons['cycles'].preferences
    report.update(device=scene.cycles.device,backend=prefs.compute_device_type,
                  enabled_devices=[d.name for d in prefs.devices if d.use])
    inspect_scene(report)
    png=blend.with_suffix('.png')
    start=time.perf_counter()
    rendered=render_png(scene,png)
    report.update(image=str(png),cache_hit=not rendered)
    if rendered:
        report['render_s']=round(time.perf_counter()-start,3)
    print('[probe]',report['backend'],report['enabled_devices'],png,flush=True)


if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    kind=args[0]
    label = 'audit-'+Path(args[1]).stem if kind=='audit' and len(args)>1 else kind
    with job(kind,label=label) as report:
        if kind=='sample':
            sample(report)
        elif kind=='audit':
            master=Path(args[1]).resolve() if len(args)>1 else ROOT/'xiangyang_no4_shuiyunshu.blend'
            open_blend(master,report)
            inspect_scene(report)
            if len(args)==1:
                glb=ROOT/'export/campus_normal.glb'
                report.update(check_glb(glb))
                baked=input_dir('pbr_baked')
                report['baked_input']=str(baked)
                report['export_inputs']=len(check_textures(baked))
                report['production_mib']=round((master.stat().st_size+glb.stat().st_size+
                    sum(p.stat().st_size for directory in ('assets','src','data','viewer')
                        for p in (ROOT/directory).rglob('*') if p.is_file() and
                        not {'node_modules','__pycache__','vendor'}.intersection(p.parts)))/MIB,2)
