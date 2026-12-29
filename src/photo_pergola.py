"""Xuehai. Flat timber screens and stone water steps after BV17841137KZ at 00:35
and the local BV1Ga411x7DX step_21_shot_6. Bay sizes are visual estimates.
"""
import json
from math import atan2, ceil
import bpy
import bmesh
from mathutils import Vector
from geom import add_box, finish_bmesh_object, poly_osm_to_bl
from production import ROOT
from photo_day import patina, nodes


def build(group):
    roads = json.loads((ROOT/'data/osmData.json').read_text())['campusRoads']
    pts = list(map(Vector,poly_osm_to_bl(next(r['points'] for r in roads if r['id']==823115618))))
    old = bpy.data.objects['Quanxue_Corridor_Structure']
    timber = bpy.data.materials['wood_slat'].copy()
    timber.name = 'Photo | oiled timber'
    patina(timber,ROOT/'assets/pbr/wood_table_worn_albedo.jpg',2.4,.69,1.23,.004)
    # Fine directional grain on the slats. Use actual position, independent of the camera.
    nt = timber.node_tree
    pos = nt.nodes.new('ShaderNodeNewGeometry')
    vec = nt.nodes.new('ShaderNodeVectorMath')
    vec.operation = 'MULTIPLY'
    vec.inputs[1].default_value = (56,6,1.48)
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1
    noise.inputs['Detail'].default_value = 3
    noise.inputs['Distortion'].default_value = .2
    grain = nt.nodes.new('ShaderNodeMapRange')
    grain.inputs['From Min'].default_value = .23
    grain.inputs['From Max'].default_value = .76
    grain.inputs['To Min'].default_value = .49
    grain.inputs['To Max'].default_value = 1.42
    multiply = nt.nodes.new('ShaderNodeVectorMath')
    multiply.operation = 'SCALE'
    color = nodes(timber,'BSDF_PRINCIPLED')[0].inputs['Base Color']
    link = nt.links.new
    link(pos.outputs['Position'],vec.inputs[0])
    link(vec.outputs[0],noise.inputs[0])
    link(noise.outputs[0],grain.inputs[0])
    link(grain.outputs[0],multiply.inputs['Scale'])
    link(color.links[0].from_socket,multiply.inputs[0])
    link(multiply.outputs[0],color)
    for i,n in enumerate((pos,vec,noise,grain,multiply)):
        n.location = (-850+250*i,1650)
    steel = bpy.data.materials['dark_metal'].copy()
    steel.name = 'Photo | powder coated frame'
    bs = nodes(steel,'BSDF_PRINCIPLED')[0]
    bs.inputs['Base Color'].default_value = (.115,.132,.148,1)
    bs.inputs['Metallic'].default_value = .28
    bs.inputs['Roughness'].default_value = .36
    if 'Coat Weight' in bs.inputs:
        bs.inputs['Coat Weight'].default_value = .28
        bs.inputs['Coat Roughness'].default_value = .20
    bev_s = steel.node_tree.nodes.new('ShaderNodeBevel'); bev_s.samples = 3; bev_s.inputs['Radius'].default_value = 0.005
    steel.node_tree.links.new(bev_s.outputs['Normal'], bs.inputs['Normal'])
    from photo_day import _mul_ao
    _mul_ao(steel.node_tree, bs, dist=0.38, dark=0.66)
    bs_t = nodes(timber, 'BSDF_PRINCIPLED')[0]
    bs_t.inputs['Roughness'].default_value = .56
    _mul_ao(timber.node_tree, bs_t, dist=0.35, dark=0.60)
    mats = [steel,timber,bpy.data.materials['granite_grey'],bpy.data.materials['paver_dark'],
            bpy.data.materials['corridor_led_warm'],bpy.data.materials['lakeside_led_gold']]
    # Keep the original school inscription on the inside face of selected uprights.
    mats.append(bpy.data.materials['sign_pergola_wood_inscribed'])
    # Retain the deck and both benches.
    bm = bmesh.new()
    bm.from_mesh(old.data)
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if v.co.z>1 or v.co.z<.32],context='VERTS')
    # Keep only the low bench assemblies. Remove isolated stubs of old posts.
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if len(v.link_faces)<3],context='VERTS')
    bm.to_mesh(old.data)
    bm.free()
    old.data.materials[1] = timber
    bm = bmesh.new()
    from geom import add_cyl_along
    uv = bm.loops.layers.uv.new("UVMap")
    dirs = [(b-a).normalized() for a,b in zip(pts,pts[1:])]
    left = [Vector((-d.y,d.x)) for d in dirs]
    offsets = [left[0]]
    for a,b in zip(left,left[1:]):
        offsets.append((a+b)/(1+a.dot(b)))
    offsets.append(left[-1])
    def beam(a,b,z,w,h,mi):
        v = b-a
        p = (a+b)*.5
        add_box(bm,*p,z,v.length+.01,w,h,mi,atan2(v.y,v.x))

    # The frame bends at the plan vertices. Stone and roof members follow the same joints.
    # 1:1 to BV1Ga411x7DX step_21_shot_6 & BV17841137KZ step_57_shot_4:
    # - Sculptural mono-pitched (~8°) canted cedar/teak timber-slat roof bays alternating with open steel-rib bays
    # - Chunky vertical slatted timber benches tucked between columns + 3-tier zig-zag cantilevered granite water steps!
    spans = 0
    for k,(a,b) in enumerate(zip(pts,pts[1:])):
        n = ceil((b-a).length/3.25)
        def xy(t,side):
            return a.lerp(b,t)+offsets[k].lerp(offsets[k+1],t)*side
        # Mono-pitched longitudinal steel eaves: higher on landward side (-2.14 -> 4.02m), lower on waterside (+2.14 -> 3.48m)
        beam(xy(0,-2.14),xy(1,-2.14),4.02,.13,.18,0)
        beam(xy(0,0),xy(1,0),3.75,.13,.18,0)
        beam(xy(0,2.14),xy(1,2.14),3.48,.13,.18,0)
        beam(xy(0,0),xy(1,0),3.645,.074,.026,4)
        beam(xy(0,2.73),xy(1,2.73),.292,.037,.022,5)
        def canted_beam(p0,z0,p1,z1,w,h,mi):
            dxy = p1 - p0
            plen = (dxy.length**2 + (z1 - z0)**2)**0.5
            mid = (p0 + p1) * 0.5
            zm = 0.5 * (z0 + z1)
            yaw = atan2(dxy.y, dxy.x)
            pitch = -atan2(z1 - z0, dxy.length)
            from mathutils import Matrix
            m = Matrix.Translation((*mid, zm)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'Y')
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m @ Matrix.Diagonal((plen + 0.02, w, h, 1.0)))
            vs = set(ret['verts'])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = mi
        for i in range(n+int(k==len(dirs)-1)):
            t = i/n
            for side, col_h in ((-2.14, 3.68), (2.14, 3.14)):
                p = xy(t,side)
                add_box(bm,*p,0.35 + col_h*0.5,.154,.154,col_h,0,atan2(dirs[k].y,dirs[k].x))
                add_box(bm,*p,.409,.23,.23,.12,0)
            canted_beam(xy(t,-2.28),4.03,xy(t,2.28),3.46,.145,.191,0)
            if i==n:
                break
            # Alternate sculptural canted wood-covered bays and open exposed steel-portal bays (`step_21_shot_6.png`!)
            if spans%2==0:
                for j in range(8):
                    s = (i+(j+.5)/8)/n
                    w = (b-a).length/n/8*.68
                    # Sloped mono-pitched timber roof slat extending cleanly past both outer timber walls!
                    canted_beam(xy(s,-2.36),4.22,xy(s,2.36),3.62,w,.16,1)
                    for side, slat_top in ((-2.24, 4.18), (2.24, 3.58)):
                        p = xy(s,side)
                        normal = xy(s,1)-xy(s,0)
                        angle = atan2(-normal.x,normal.y)
                        slat_h = slat_top - 0.36
                        add_box(bm,*p,0.36 + slat_h*0.5,w,.132,slat_h,1,angle)
                        for z in (.53, slat_top - 0.16):
                            normal.normalize()
                            head = p+normal*(.067 if side>0 else -.067)
                            end = head+normal*(.006 if side>0 else -.006)
                            add_cyl_along(bm,(*head,z),(*end,z),.016,segs=8,mat_idx=0)
                        if side < 0 and j==3:
                            # Interior face, viewed from the centre of the gallery.
                            axis = Vector((normal.y,-normal.x)).normalized()
                            q = p+normal.normalized()*.067
                            panel = [bm.verts.new((*(q+axis*w*dx),z))
                                     for dx,z in ((.49,.49),(-.49,.49),(-.49,3.62),(.49,3.62))]
                            face = bm.faces.new(panel)
                            face.material_index = 6
                            for loop,st in zip(face.loops,[(0,0),(1,0),(1,1),(0,1)]):
                                loop[uv].uv = st
            else:
                # Open steel-rib bays: warm slatted timber bench boxes tucked neatly along BOTH sides (1:1 to `step_21_shot_6.png` — symmetric, NO single-sided steel rail!)
                s0_r, s1_r = i / n, (i + 1) / n
                for sb_side in (-1.78, 1.78):
                    beam(xy(s0_r + 0.08/n, sb_side), xy(s1_r - 0.08/n, sb_side), 0.54, 0.56, 0.38, 1)
            spans += 1
        # Sculptural 3-tier zig-zag cantilevered dark-grey granite waterfront steps grounded solid to z=-0.45m (`step_21_shot_6.png`!)
        count = max(2,round((b-a).length/.95))
        for j in range(count):
            # Alternating cantilevered step projections mimicking real staggered stone blocks jutting over the lake!
            jig1 = 0.24 * (1 if j % 3 == 0 else (0 if j % 3 == 1 else -0.4))
            jig2 = 0.42 * (1 if (j + 1) % 3 == 0 else (0.2 if j % 3 == 0 else -0.2))
            for start,end,height,mi in [
                (2.21, 2.76, .352, 2),
                (2.76, 3.24 + jig1, .286, 3),
                (3.24 + jig1, 3.68 + jig2, .238, 3),
            ]:
                vertices = []
                for z in (-0.45,height):
                    for t,side in ((j/count+.0008,start),((j+1)/count-.0008,start),
                                   ((j+1)/count-.0008,end),(j/count+.0008,end)):
                        vertices.append(bm.verts.new((*xy(t,side),z)))
                for loop in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
                    bm.faces.new([vertices[j] for j in loop]).material_index=mi
    finish_bmesh_object(bm,'Photo | Quanxue slats and terraces',mats,group,bevel=.005)
    # Existing reed roots were in the deck, visible through paving. Relocate, never delete.
    from random import Random
    rnd = Random(972)
    for obj in bpy.context.scene.objects:
        if not obj.name.startswith('Lakeside_Reed'):
            continue
        v = obj.location.xy
        for k,d in enumerate(dirs):
            length = (pts[k+1]-pts[k]).length
            dist = d.dot(v-pts[k])
            if -.15<=dist<=length+.15 and abs(left[k].dot(v-pts[k])) < 3.73:
                # Leave the middle of the stone landing clear, cluster at the ends.
                foot = pts[k]+dist*d
                if foot.x>39:
                    foot = pts[0]+dirs[0]*rnd.uniform(1,4)
                    k = 0
                else:
                    foot = pts[-1]-dirs[-1]*rnd.uniform(.4,3.7)
                    k = len(dirs)-1
                obj.location.xy = foot+left[k]*rnd.uniform(4.15,5.16)
                obj.scale *= rnd.uniform(.37,.7)
                break


