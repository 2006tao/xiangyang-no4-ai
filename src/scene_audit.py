"""Read-only Blender checks. Count base topology once per datablock and per placement."""
from array import array
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path
import bpy

from production import MIB


def topology(mesh, errors):
    h = hashlib.blake2b(digest_size=16)
    for data, prop, count, kind in [(mesh.vertices,'co',3,'f'), (mesh.loops,'vertex_index',1,'i'),
                                    (mesh.polygons,'loop_total',1,'i')]:
        buf = array(kind, [0])*(len(data)*count)
        data.foreach_get(prop, buf)
        if kind == 'f' and not all(map(math.isfinite, buf)):
            errors.append('Non-finite vertex: '+mesh.name)
        h.update(buf)
    return h.digest()


def dependencies():
    for items in (bpy.data.images, bpy.data.libraries, bpy.data.fonts, bpy.data.movieclips, bpy.data.sounds):
        for item in items:
            if not item.users or getattr(item,'packed_file',None) or not item.filepath:
                continue
            if item.filepath == '<builtin>' or getattr(item,'source','FILE') in {'GENERATED','VIEWER'}:
                continue
            yield Path(bpy.path.abspath(item.filepath, library=item.library))


def inspect_scene(report):
    scene = bpy.context.scene
    errors, warnings = report['errors'], report['warnings']
    users = Counter(o.data for o in scene.objects if o.type=='MESH')
    groups = defaultdict(list)
    polys = tris = unique_tris = 0
    for m,n in users.items():
        count = len(m.loops)-2*len(m.polygons)
        polys += n*len(m.polygons)
        tris += n*count
        unique_tris += count
        if not len(m.vertices):
            warnings.append('Empty source mesh: '+m.name)
        else:
            groups[topology(m,errors)].append(m.name)
    dup = [v for v in groups.values() if len(v)>1]
    mods, uncached = Counter(), []
    particles = 0
    for o in scene.objects:
        for mod in o.modifiers:
            if not mod.show_render:
                continue
            if mod.type in {'BOOLEAN','REMESH','NODES','MULTIRES','SUBSURF','ARRAY','FLUID','CLOTH','SOFT_BODY'}:
                mods[mod.type]+=1
            if mod.type in {'SUBSURF','MULTIRES'} and mod.render_levels>2:
                warnings.append(f'{o.name}: render subdivision {mod.render_levels}')
            if mod.type in {'CLOTH','SOFT_BODY'} and not getattr(getattr(mod,'point_cache',None),'is_baked',False):
                uncached.append(o.name+': '+mod.type)
            if mod.type=='FLUID' and mod.domain_settings and not mod.domain_settings.has_cache_baked_data:
                uncached.append(o.name+': fluid')
            if mod.type=='NODES' and mod.node_group and any(n.type=='SIMULATION_OUTPUT' for n in mod.node_group.nodes):
                warnings.append(o.name+': verify simulation zone bake')
        for ps in o.particle_systems:
            particles+=ps.settings.count
            if ps.settings.count>1000 and ps.settings.physics_type!='NO' and not ps.point_cache.is_baked:
                uncached.append(o.name+': particles')
    if scene.rigidbody_world and not scene.rigidbody_world.point_cache.is_baked:
        uncached.append('Rigid body world')
    textures = {}
    for im in bpy.data.images:
        if not im.users or im.source=='VIEWER':
            continue
        w,h=im.size
        textures[im.name]=[w,h,im.channels,4 if im.is_float else 1]
        if max(w,h)>4096:
            warnings.append('Review texture '+im.name)
        if not w*h and im.source=='FILE':
            errors.append('Unreadable image '+im.name)
    deps=sorted(set(dependencies()))
    for p in deps:
        if '<UDIM>' in str(p) or '#' in str(p):
            warnings.append('Verify tiled/sequence asset '+str(p))
        elif not p.is_file() or not p.stat().st_size:
            errors.append('Missing resource '+str(p))
    if not users or not tris:
        errors.append('Scene contains no polygon meshes')
    if not scene.camera:
        warnings.append('No active camera')
    if uncached:
        warnings.append(f'Unbaked simulations: {len(uncached)}')
    if mods:
        warnings.append('Review modifier cost: '+str(dict(mods)))
    if dup:
        warnings.append('Identical position/topology candidates, check UVs and materials before sharing')
    report.update(blender=bpy.app.version_string, objects=len(scene.objects), meshes=len(users),
                  mesh_objects=sum(users.values()), materials=len(bpy.data.materials),
                  linked_copies=sum(users.values())-len(users),
                  collection_instances=sum(o.instance_type=='COLLECTION' for o in scene.objects),
                  polygons=polys, triangles=tris, unique_triangles=unique_tris,
                  duplicates=sum(len(v)-1 for v in dup), duplicate_examples=dup[:10],
                  modifiers=dict(mods), particles=particles, uncached=uncached, textures=textures,
                  texture_mib=round(sum(w*h*c*b for w,h,c,b in textures.values())/MIB,2),
                  external_files=list(map(str,deps)),
                  orphan_meshes=sum(not m.users for m in bpy.data.meshes))
    if errors:
        raise RuntimeError(str(errors[:4]))


def render_key(settings):
    from production import fingerprint
    if not bpy.data.filepath:
        raise RuntimeError('Open a saved .blend before rendering')
    files = [Path(bpy.data.filepath), Path(__file__).with_name('weather.py'), Path(__file__).with_name('world.py')]
    files.extend(p for p in dependencies() if p.is_file())
    return fingerprint(files,(bpy.app.version_string, settings))
