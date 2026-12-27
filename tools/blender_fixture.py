from pathlib import Path
import bpy,sys
sys.path.insert(0,str(Path.cwd()/'src'))
from scene_audit import inspect_scene
cube=bpy.data.objects['Cube']
cube.modifiers.new('expensive','SUBSURF').render_levels=4
cube.modifiers.new('uncached','CLOTH')
mat=bpy.data.materials.new('broken')
mat.use_nodes=True
cube.data.materials.append(mat)
im=mat.node_tree.nodes.new('ShaderNodeTexImage')
im.image=bpy.data.images.load(str(Path.cwd()/'assets/foliage/leaf_spray_camphor.png'))
im.image.filepath='//never-existed.png'
r=dict(errors=[],warnings=[])
try:
 inspect_scene(r)
except RuntimeError:
 assert r['errors'] and r['uncached'] and r['modifiers']['SUBSURF']==1, r
 print('PASS',r['errors'],r['warnings'],r['uncached'])
else:
 raise AssertionError('Expected missing image to stop rendering')
