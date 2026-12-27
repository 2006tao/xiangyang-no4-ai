"""Seeded, view-independent plant meshes. Distances in metres, Z up."""
from math import sin, cos, tau
from random import Random

import bpy
import bmesh
from mathutils import Vector
from build_foliage import _add_tapered_branch

Z = Vector((0,0,1))


def polar(angle):
    return Vector((cos(angle),sin(angle),0))


def pigment(name, rgb):
    mat = bpy.data.materials.new('Photo | '+name)
    mat.diffuse_color = (*rgb,1)
    mat.use_nodes = True
    nt = mat.node_tree
    base = nt.nodes['Principled BSDF']
    base.inputs['Base Color'].default_value = (*rgb,1)
    base.inputs['Roughness'].default_value = .55
    base.inputs['Specular IOR Level'].default_value = .19
    thin = nt.nodes.new('ShaderNodeBsdfTranslucent')
    thin.inputs[0].default_value = (*(v*1.28 for v in rgb),1)
    mixed = nt.nodes.new('ShaderNodeMixShader')
    mixed.inputs[0].default_value = .28
    thin.location = (80,-180)
    mixed.location = (350,240)
    nt.nodes['Material Output'].location = (570,240)
    link = nt.links.new
    link(base.outputs[0],mixed.inputs[1])
    link(thin.outputs[0],mixed.inputs[2])
    link(mixed.outputs[0],nt.nodes['Material Output'].inputs[0])
    return mat


class Leaves:
    def __init__(self):
        self.verts, self.faces, self.ids = [], [], []

    def blade(self, start, delta, wide, bend, mat):
        mid = start+delta*.42+bend
        i = len(self.verts)
        self.verts.extend((start,mid-wide,start+delta,mid+wide))
        self.faces.extend(((i,i+1,i+3),(i+1,i+2,i+3)))
        self.ids.extend((mat,mat))

    def mesh(self, name, mats):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts,[],self.faces)
        for mat in mats:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index', self.ids)
        mesh.update()
        return mesh


def willow(group):
    rng = Random(470)
    u = rng.uniform
    bm = bmesh.new()
    leaves = Leaves()
    root = Vector((0,0,-.04))
    crotch = Vector((.18,-.13,2.02))
    _add_tapered_branch(bm,[root,(.06,0,.4),(.06,-.1,1.21),crotch],[.43,.29,.245,.225],16)
    for j in range(8):
        d = polar(j*2.4)
        _add_tapered_branch(bm,[(.06,0,.55),d*.31+Z*.07,d*u(.6,1.02)-Z*.07],[.11,.12,.029],7)
    for j in range(9):
        a = j*2.4+u(-.26,.26)
        d = polar(a)
        width = u(1.4,2.49) if j < 7 else .59
        height = u(2.1,3.9) if j < 7 else u(4.15,4.8)
        base = crotch-Z*u(0,.51)
        mid = base+d*(.27*width)+Z*(height*.44)
        end = base+d*width+Z*height
        _add_tapered_branch(bm,[base,mid,mid.lerp(end,.57)+polar(a+1)*.24,end],
                            [.15,.12,.08,.04],9)
        for k in range(8):
            t = (k+1)/8
            anchor = mid.lerp(end,t)+polar(a+1)*(.24*min(t/.57,(1-t)/.43))
            b = a+(-1)**k*u(.24,1.46)
            reach = polar(b)*u(.81,1.65)
            fork = anchor+reach*.44+Z*u(.45,.74)
            tip = anchor+reach+Z*u(.45,1.22)
            _add_tapered_branch(bm,[anchor,fork,tip],[.052,.027,.009],6)
            for h in range(16):
                pos = fork.lerp(tip,u(0,1))
                away = polar(b+u(-1.7,1.7))
                arc = away*u(.35,1.02)
                length = min(pos.z-.8,u(1.28,3.84))
                breeze = Vector((u(.04,.33),u(-.17,.17),0))
                lift = u(.04,.44)
                def point(t):
                    return pos+arc*(1-(1-t)**6)+breeze*t+Z*(lift*sin(4*t)-length*t**1.55)
                _add_tapered_branch(bm,[point(i/8) for i in range(9)],
                                    [.009,.006,.004,.003,.002,.002,.0015,.001,.0006],3)
                shade = rng.choice([0,1,1,2])
                for l in range(66):
                    t = u(.035,1)
                    r = polar(l*2.4+b+u(-.36,.36))
                    leaves.blade(point(t), r*u(.045,.125)-Z*u(.063,.177),
                                 (Z.cross(r)+Z*u(-.68,.68))*u(.009,.018),
                                 Z*u(.008,.032),3 if t>.88 and rng.random()<.5 else shade)
    wood = bpy.data.meshes.new('Photo | Salix scaffold')
    bm.to_mesh(wood)
    bm.free()
    wood.materials.append(bpy.data.materials['bark_dark'])
    for p in wood.polygons:
        p.use_smooth = True
    mats = [pigment('Salix '+str(i),color) for i,color in enumerate(
        [(.091,.168,.034),(.127,.231,.048),(.183,.287,.062),(.26,.385,.077)])]
    crown = leaves.mesh('Photo | Salix pendulous shoots',mats)
    hero = next(o for o in bpy.context.scene.objects if o.name.startswith('Tree_Willow')
                and abs(o.location.x-35)<.01 and abs(o.location.y-62)<.01)
    for tree in list(bpy.context.scene.objects):
        if tree.name.startswith('Tree_Willow') and -260 < tree.location.x < 240 and -220 < tree.location.y < 300:
            tree.data = wood
            if tree == hero:
                tree.scale = (1,1,1)
            leaf_obj = bpy.data.objects.new(crown.name,crown)
            group.objects.link(leaf_obj)
            leaf_obj.parent = tree
    print('Salix',hero.name,len(leaves.faces)//2,'leaves')


def loosen():
    # Retain paired branch cards while giving each lateral shoot space for light.
    for me in bpy.data.meshes:
        if not me.name.startswith('Proto_Tree_') or 'Willow' in me.name:
            continue
        for p in me.polygons:
            if p.material_index != 1:
                continue
            center = p.center.copy()
            for idx in p.vertices:
                v = me.vertices[idx]
                v.co = center+(v.co-center)*.67
        me.normals_split_custom_set([(0,0,0)]*len(me.loops))
        me.update()


def avenue(group):
    """Multi-variant reusable 3D crowns with unified feathered limewash bark (zero clone look or razor ring!)."""
    green = [pigment('Canopy '+str(i),c) for i,c in enumerate(
        [(.050,.122,.024),(.092,.182,.038),(.128,.218,.040),(.168,.268,.054)])]
    gold = [pigment('Fan '+str(i),c) for i,c in enumerate(
        [(.24,.27,.045),(.36,.34,.045),(.48,.38,.042),(.56,.48,.095)])]
    bark_mat = bpy.data.materials.get('Photo | bark with limewash', bpy.data.materials['bark_dark'])

    def build(species, variant=0):
        fan = species=='Ginkgo'
        rng = Random(f'{species}_{variant}')
        u = rng.uniform
        h, radius = {'Camphor':(9.4,3.55),'Ginkgo':(10.2,2.8),'Magnolia':(7.8,3.05)}[species]
        h *= u(.93, 1.07)
        radius *= u(.92, 1.08)
        leaves = Leaves()
        bm = bmesh.new()
        lean = polar(u(0,tau))*.34
        leader = [Z*z+lean*(z/h)**1.4 for z in (-0.0,.28,1.16,2.45,h*.54,h*.76,h*.94)]
        leader[0].z = -.05
        _add_tapered_branch(bm,leader,[.32,.26,.22,.198,.138,.068,.019],12)
        for k in range(17):
            t = k/17
            start = leader[3].lerp(leader[4],t*2) if t<.5 else leader[4].lerp(leader[5],2*t-1)
            a = k*2.399+u(-.35,.35)
            d = polar(a)
            reach = radius*u(.68,1.06)*(1-.54*t if fan else (1-.59*t*t))
            lift = (h-start.z)*u(.33,.78)
            end = start+d*reach+Z*lift
            mid = start.lerp(end,.48)+polar(a+1.15)*u(-.44,.39)+Z*u(-.25,.29)
            _add_tapered_branch(bm,[start,mid,end],[.110-.054*t,.052,.014],7)
            for j in range(10):
                b = a+(-1)**j*u(.39,1.63)
                anchor = mid.lerp(end,j/9)
                branch = anchor+polar(b)*u(.48,1.22)+Z*u(.18,1.13)
                _add_tapered_branch(bm,[anchor,anchor.lerp(branch,.5)+Z*.12,branch],[.027,.014,.005],4)
                for i in range(10):
                    base = anchor.lerp(branch,u(.42,1))
                    angle = b+u(-2,2)
                    edge = base+polar(angle)*u(.38,.82)+Z*u(-.45,.73)
                    _add_tapered_branch(bm,[base,edge],[.008,.002],3)
                    shade = rng.choice([0,1,1,2,3])
                    for l in range(22):
                        pt = base.lerp(edge,(l+1)/22)
                        r = polar(l*2.4+angle+u(-.38,.38))
                        delta = r*u(.116,.236)+Z*u(-.11,.14)
                        wide = (Z.cross(r)+Z*u(-.82,.82))*u(.037,.077)
                        if fan:
                            off = len(leaves.verts)
                            leaves.verts.append(pt)
                            for x in range(7):
                                phi = (x-3)*.27
                                leaves.verts.append(pt+delta*cos(phi)+wide*2.35*sin(phi))
                                if x:
                                    leaves.faces.append((off,off+x,off+x+1))
                                    leaves.ids.append(shade)
                        else:
                            leaves.blade(pt,delta,wide,Z*u(.012,.055),shade)
        wood = bpy.data.meshes.new(f'Photo | {species} limbs v{variant}')
        bm.to_mesh(wood)
        bm.free()
        wood.materials.append(bark_mat)
        for p in wood.polygons:
            p.use_smooth = True
        return wood, leaves.mesh(f'Photo | {species} foliage v{variant}',gold if fan else green)

    protos = {}
    rng_inst = Random(8412)
    for o in list(bpy.context.scene.objects):
        x,y,z = o.location
        # Upgrade ALL campus trees via 3-variant linked mesh instancing (breaks clone repetition!)
        if not (o.name.startswith(('Tree_Camphor','Tree_Ginkgo','Tree_Magnolia','Tree_Sakura')) and
                (-260 < x < 240 and -230 < y < 300 and z > -0.2)):
            continue
        species = o.name.split('_')[1]
        if species=='Sakura':  # summer crown, shared broadleaf habit
            species = 'Magnolia'
        variant = rng_inst.randrange(3)
        if (species, variant) not in protos:
            protos[(species, variant)] = build(species, variant)
        o.data, foliage = protos[(species, variant)]
        o.rotation_euler.z = rng_inst.uniform(0, tau)
        s_j = rng_inst.uniform(0.92, 1.09)
        o.scale = (o.scale.x * s_j, o.scale.y * s_j, o.scale.z * rng_inst.uniform(0.94, 1.07))
        crown = bpy.data.objects.new('Photo | '+o.name,foliage)
        group.objects.link(crown)
        crown.parent = o


def planting(group):
    """Trimmed island turf and small outer leaves around the five existing hedges."""
    rng = Random(3861)
    u = rng.uniform
    grass = Leaves()
    for _ in range(10400):
        p = polar(u(0,tau))*u(.38**2,4.68**2)**.5+Z*.456
        for _ in range(6):
            d = polar(u(0,tau))
            grass.blade(p,d*u(.011,.059)+Z*u(.034,.102),Z.cross(d)*u(.003,.009),
                        Z*.017,rng.randrange(3))
    mats = [pigment('Grass '+str(i),c) for i,c in enumerate(
        [(.077,.127,.018),(.146,.229,.04),(.207,.278,.061)])]
    meadow = bpy.data.objects.new('Photo | lawn',grass.mesh('Photo | tuft meadow',mats))
    group.objects.link(meadow)
    meadow.location = (35,62,0)
    # Read the actual hedge boxes in the master so the crowns follow future changes.
    boxes = bpy.data.objects['Xuehai_Waterfront_Terraces']
    hedge = Leaves()
    for face in boxes.data.polygons:
        mi = face.material_index
        if mi not in (3,4) or face.normal.z < -.5:
            continue
        a,b,c,d = [boxes.matrix_world@boxes.data.vertices[j].co for j in face.vertices]
        for _ in range(int(face.area*290)):
            p = a+(b-a)*rng.random()+(d-a)*rng.random()
            for _ in range(3):
                r = polar(u(0,tau))
                hedge.blade(p,r*u(.037,.088)+Z*u(.029,.104)+face.normal*.04,
                            Z.cross(r)*u(.018,.04),Z*.024,(mi-3)*2+rng.randrange(2))
    mats = [pigment('Hedge '+str(i),c) for i,c in enumerate(
        [(.085,.164,.023),(.18,.267,.047),(.156,.026,.023),(.267,.053,.041)])]
    group.objects.link(bpy.data.objects.new('Photo | clippings',hedge.mesh('Photo | hedge tips',mats)))


def water_garden(group):
    """Fit reeds and lotus to the actual walkways. Check footprint, not just root height."""
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    structures = [scene.objects[n] for n in (
        'Xuehai_Waterfront_Terraces','Xuehai_Tree_Island','Xuehai_North_Viewing_Platforms',
        'Quanxue_Corridor_Deck','Photo | Quanxue slats and terraces','Photo | Xuehai coping',
        'Lakes_Embankment_Curbs')]
    lake = scene.objects['Lake_789820672_Surface']
    def clear(v,r):
        for j in range(9):
            xyz = Vector((v.x,v.y,7))
            if j:
                xyz += polar((j-1)*tau/8)*r
            if not lake.ray_cast(xyz,-Z)[0] or any(obj.ray_cast(xyz,-Z)[0] for obj in structures):
                return False
        return True
    def fit(v,r):
        if clear(v,r):
            return v
        for step in range(1,28):
            for j in range(16):
                dest = v+polar(j*tau/16).xy*(step*.36)
                if clear(dest,r):
                    return dest
        raise RuntimeError('No open water at '+str(v))
    rng = Random(9540)
    # Build lush multi-height emergent shoreline reed/iris clump (40 arching blades + dried tan outer tips)
    reed_mats = [pigment('Reed '+str(i), c) for i, c in enumerate(
        [(.072,.148,.032), (.115,.192,.044), (.32,.26,.11)])]
    reed_b = Leaves()
    for bi in range(42):
        ang_r = bi * 2.39996 + rng.uniform(-0.3, 0.3)
        rad_r = rng.uniform(0.02, 0.28)
        base_r = polar(ang_r) * rad_r
        h_r = rng.uniform(0.68, 1.38)
        lean_r = polar(ang_r + rng.uniform(-0.4, 0.4)) * rng.uniform(0.14, 0.48)
        mi_r = 2 if bi % 6 == 0 else (bi % 2)
        reed_b.blade(base_r, lean_r + Z * h_r, Z.cross(polar(ang_r)) * rng.uniform(0.012, 0.022),
                     lean_r * 0.28 + Z * 0.12, mi_r)
    reed_mesh = reed_b.mesh('Photo | lakeside reed clump', reed_mats)
    count = 0
    for obj in scene.objects:
        if not obj.name.startswith('Lakeside_Reed'):
            continue
        p = obj.location.xy
        if not (-1<p.x<64 and 42<p.y<112):
            continue
        obj.location.xy = fit(p,.48)
        obj.location.z = 0.14
        obj.data = reed_mesh
        s_r = rng.uniform(0.75, 1.18)
        obj.scale = (s_r, s_r, rng.uniform(0.82, 1.15))
        obj.rotation_euler.z = rng.uniform(0, tau)
        count += 1
    # Replace the coarse, floating flower polyhedra on the lake by shallow notched pads
    # with rolled rims, radial ripples, stamens and three rings of overlapping petals.
    lotus = scene.objects['Lakes_Lotus_Clusters']
    bm = bmesh.new()
    bm.from_mesh(lotus.data)
    islands = []
    for v in bm.verts:
        if v.tag:
            continue
        component = {v}
        stack = [v]
        while stack:
            a = stack.pop()
            a.tag = True
            for edge in a.link_edges:
                b = edge.other_vert(a)
                if b not in component:
                    component.add(b)
                    stack.append(b)
        mid = sum((p.co.xy for p in component),Vector((0,0)))/len(component)
        if -1<mid.x<64 and 42<mid.y<112:
            islands.append((mid,component))
    flowers = [v for v,part in islands if len(part)==12]
    lilies = [(v,part) for v,part in islands if len(part)==24]
    if not lilies:
        raise RuntimeError('Expected the 12-sided lily prototype')
    bmesh.ops.delete(bm,geom=[v for _,part in islands for v in part],context='VERTS')
    bm.to_mesh(lotus.data)
    bm.free()
    leaf = Leaves()
    # Natural overlapping lotus drifts (add quiet foreground cluster near garden & timber edges!)
    extra_pads = [(Vector((44.5 + rng.uniform(-2.6, 2.6), 77.5 + rng.uniform(-2.2, 2.2))), None) for _ in range(14)]
    extra_pads += [(Vector((41.0 + rng.uniform(-2.4, 2.4), 90.0 + rng.uniform(-2.0, 2.0))), None) for _ in range(12)]
    for v,part in lilies + extra_pads:
        p = fit(v,.34)
        root = Vector((*p,.224))
        a = rng.uniform(0,tau)
        size = rng.uniform(.13,.27)
        idx = len(leaf.verts)
        leaf.verts.append(root)
        shade = rng.randrange(2)
        for j in range(33):
            theta = a+6.09*j/32
            leaf.verts.append(root+polar(theta)*size*(1+.034*sin(theta*7))+Z*(.016+.01*sin(theta*5)))
            if j:
                leaf.faces.append((idx,idx+j,idx+j+1))
                leaf.ids.append(shade)
        if any((v-b).length < .15 for b in flowers):
            for layer in range(3):
                for j in range(11):
                    ray = polar(j*tau/11+layer*2.4)
                    leaf.blade(root,ray*(.091-.024*layer)+Z*(.059+.019*layer),
                               Z.cross(ray)*.026,-Z*.008,2+layer%2)
            for j in range(14):
                ray = polar(j*tau/14)
                leaf.blade(root,ray*.018+Z*.108,Z.cross(ray)*.005,Z*.006,4)
    mats = [pigment('Lily '+str(i),c) for i,c in enumerate(
        [(.057,.125,.024),(.117,.208,.052),(.82,.41,.43),(.86,.71,.61),(.87,.43,.032)])]
    group.objects.link(bpy.data.objects.new('Photo | water lilies',leaf.mesh('Photo | floating leaves',mats)))
    print('Water check: %d reed groups, %d lily pads, %d buds'%(count,len(lilies)+len(extra_pads),len(flowers)),flush=True)
    # Naturally waterworn river-granite boulders: smooth normals + 1-level subsurf + subtle organic rock displacement!
    rocks = scene.objects['Lakes_Granite_Boulders']
    rocks.data.polygons.foreach_set('use_smooth', [True] * len(rocks.data.polygons))
    sub = rocks.modifiers.new('RockSmooth', 'SUBSURF')
    sub.subdivision_type = 'SIMPLE'
    sub.levels = sub.render_levels = 2
    tex_d = bpy.data.textures.new('Photo | rock grain', 'CLOUDS')
    tex_d.noise_scale = 0.34; tex_d.noise_depth = 4
    disp = rocks.modifiers.new('RockDisplace', 'DISPLACE')
    disp.texture = tex_d; disp.texture_coords = 'GLOBAL'; disp.strength = 0.095
    stone = bpy.data.materials['granite_grey'].copy()
    stone.name = 'Photo | waterworn stone'
    from photo_day import patina
    from production import ROOT
    patina(stone,ROOT/'assets/pbr/rock_surface_albedo.jpg',1.15,.52,.58,.038)
    rocks.data.materials[0] = stone


def understory(group):
    """Finely clipped 3D boxwood & Loropetalum leaf tips (real 2.5-5cm scale, zero kale spikes!),
    clean flat-lawn tulip removal, and natural trees framing Gymnasium North courts."""
    rng = Random(207)
    u = rng.uniform
    types = {}
    for o in list(bpy.context.scene.objects):
        if not o.name.startswith(('Purple_Shrub','Hedge_Tuft_Green','Hedge_Tuft_Purple','Topiary_Sphere')):
            continue
        x,y,z = o.location
        if not (-210 < x < 205 and -205 < y < 255 and z > 0.05):
            continue
        kind = 'round' if o.name.startswith(('Purple_Shrub','Topiary_Sphere')) else 'tuft'
        offset = 2 if 'Purple' in o.name else 0
        if (kind,offset) not in types:
            sprigs = Leaves()
            tall = kind=='round'
            for k in range(560 if tall else 360):
                a = k*2.39996
                s = u(-.55 if tall else 0,1)
                norm = polar(a)*(1-s*s)**.5+Z*s
                p = norm*u(.54,.68) + Z*.45 if tall else polar(a)*(.60*(1-s*s)**.5)+Z*(s*.37+.035)
                for _ in range(7):
                    r = polar(u(0,tau))
                    # Fine 2.5-5.5cm manicured boxwood / Loropetalum leaves (55% smaller than before!)
                    sprigs.blade(p-norm*.016,r*u(.018,.048)+norm*.032+Z*.022,
                                Z.cross(r)*u(.010,.021),Z*.009,rng.randrange(2))
            types[kind,offset] = sprigs.mesh('Photo | shrub '+kind+str(offset),
                [bpy.data.materials['Photo | Hedge '+str(i+offset)] for i in range(2)])
        layer = bpy.data.objects.new('Photo | leaf tips '+o.name,types[kind,offset])
        group.objects.link(layer)
        layer.parent = o

    # Hide isolated cartoon Tulip_Patch discs & sparse legacy Grass_Tuft cards on open lawns
    for o in list(bpy.context.scene.objects):
        if o.name.startswith(('Tulip_Patch', 'Grass_Tuft_')):
            o.hide_render = True
            o.hide_viewport = True

    # Mature 3D evergreen camphor trees framing the West sports courts cleanly OFF the hoop sightlines!
    camphor_wood = bpy.data.meshes.get('Photo | Camphor limbs v0')
    camphor_leaf = bpy.data.meshes.get('Photo | Camphor foliage v0')
    if camphor_wood and camphor_leaf:
        gx, gy, gang = -182.0, -16.0, 0.143
        ca, sa = cos(gang), sin(gang)
        for ti, (lx_t, ly_t, sc_t, yaw_t) in enumerate((
            (-12.5, 24.0, 0.94, 0.5),
            (-12.5, 40.0, 1.06, 2.1),
            (42.5, 24.0, 0.98, 1.3),
            (42.5, 40.0, 1.08, 3.7),
            (7.2, 56.5, 1.12, 0.9),
            (23.5, 56.5, 1.04, 2.8),
        )):
            wx = gx + lx_t * ca - ly_t * sa
            wy = gy + lx_t * sa + ly_t * ca
            tr = bpy.data.objects.new(f'Photo | Gym North Camphor {ti+1}', camphor_wood)
            tr.location = (wx, wy, 0.08)
            tr.rotation_euler = (0.0, 0.0, yaw_t)
            tr.scale = (sc_t, sc_t, sc_t)
            group.objects.link(tr)
            lf = bpy.data.objects.new(f'Photo | Gym North Camphor Foliage {ti+1}', camphor_leaf)
            group.objects.link(lf)
            lf.parent = tr


def foreground_lawns(group):
    """Curb-to-curb carpet-dense 3D Hubei Zoysia tufted grass across ALL hero foreground lawns (matching
    the garden.png willow island density — zero bald 40cm borders, zero mid-lawn cutoffs, zero curb clipping!),
    plus naturally clustered emergent shoreline reeds around both North Campus small-bridge abutments."""
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    grass_mats = [bpy.data.materials.get('Photo | Grass ' + str(i)) or pigment('LawnGrass ' + str(i), c)
                  for i, c in enumerate(((.070, .122, .018), (.132, .212, .036), (.195, .265, .056)))]

    # Build 3 dense overlapping 0.80m × 0.80m mini-tiles (~960 fine curved blades each -> ~1500 blades/m² carpet!)
    tiles = []
    for vi in range(3):
        rng_t = Random(5100 + vi * 97)
        u_t = rng_t.uniform
        turf = Leaves()
        for _ in range(240):
            bx, by = u_t(-0.38, 0.38), u_t(-0.38, 0.38)
            p = Vector((bx, by, -0.006))
            for _ in range(4):
                d = polar(u_t(0, tau))
                turf.blade(p, d * u_t(0.011, 0.048) + Z * u_t(0.024, 0.068),
                           Z.cross(d) * u_t(0.0035, 0.0085), Z * 0.013, rng_t.randrange(3))
        tiles.append(turf.mesh(f'Photo | Foreground Turf Tile {vi}', grass_mats))

    mat_cache = {}
    def hit_lawn_z(x, y):
        hit, loc, nrm, idx, obj, _ = scene.ray_cast(deps, Vector((x, y, 4.0)), -Z)
        if not hit or nrm.z < 0.72 or loc.z > 1.25 or loc.z < -0.05:
            return None
        key = obj.name
        if key not in mat_cache:
            me = obj.data
            mat_cache[key] = ([m.name if m else '' for m in me.materials], me)
        mnames, me = mat_cache[key]
        if not mnames or idx >= len(me.polygons):
            return None
        mi = me.polygons[idx].material_index
        if mi >= len(mnames) or mnames[mi] not in ('lawn_grass', 'grass_campus', 'island_olive'):
            return None
        return loc.z

    # Full curb-to-curb hero foreground zones (includes garden left bank, gate Open Book mound & extended path lawn!)
    zones = (
        (-33.0, -7.0, -86.0, -18.0, 0.64),     # path.png (left lawn all the way north + right promenade beds)
        (-198.0, -142.0, -68.0, -34.0, 0.68),  # gym_ext_south.png foreground south lawn
        (16.0, 50.0, 26.0, 74.0, 0.66),        # garden.png ENTIRE left bank lawn matching willow island!
        (22.0, 35.0, -186.0, -173.0, 0.54),    # gate.png Open Book green mound (z~0.75m!)
        (-38.0, -16.0, -22.0, 6.0, 0.70),      # angle.png side lawn
        (-10.0, 44.0, -134.0, -88.0, 0.76),    # plaza_crest.png side lawns
        (-36.0, 134.0, 168.0, 214.0, 0.72),    # North Campus: canteens & dorm bridges lawns
    )
    rng = Random(8421)
    placed = 0
    seen_cells = set()
    for x0, x1, y0, y1, step in zones:
        nx = int((x1 - x0) / step)
        ny = int((y1 - y0) / step)
        for ix in range(nx):
            for iy in range(ny):
                cx = x0 + (ix + 0.5) * step + rng.uniform(-0.10, 0.10)
                cy = y0 + (iy + 0.5) * step + rng.uniform(-0.10, 0.10)
                ck = (round(cx * 1.8), round(cy * 1.8))
                if ck in seen_cells:
                    continue
                zc = hit_lawn_z(cx, cy)
                if zc is None:
                    continue
                # Tight 0.22m edge inset -> lush curb-to-curb coverage with ZERO bald picture-frame borders or path bleed!
                ok = True
                for ox, oy in ((-0.22, -0.22), (0.22, -0.22), (0.22, 0.22), (-0.22, 0.22)):
                    zk = hit_lawn_z(cx + ox, cy + oy)
                    if zk is None or abs(zk - zc) > 0.16:
                        ok = False
                        break
                if not ok:
                    continue
                seen_cells.add(ck)
                to = bpy.data.objects.new(f'Photo | Turf_{placed:04d}', tiles[placed % 3])
                to.location = (cx, cy, zc)
                to.rotation_euler = (0.0, 0.0, rng.uniform(0.0, tau))
                sxy = rng.uniform(0.92, 1.12)
                to.scale = (sxy, sxy, rng.uniform(0.80, 1.18))
                group.objects.link(to)
                placed += 1

    # Naturally clustered multi-height emergent shoreline reeds huddled beside bridge abutments & curbs (never uniform pegs!)
    reed_mesh = bpy.data.meshes.get('Photo | lakeside reed clump')
    if reed_mesh:
        for b_idx, (bx_c, by_c, b_ang, s_off) in enumerate((
            (-37.55, 191.10, 0.1566, 21.85),   # Boys' small bridge swale
            (128.65, 196.49, 0.1550, -21.70),  # Girls' small bridge swale
        )):
            ca_b, sa_b = cos(b_ang), sin(b_ang)
            # Tight organic clusters hugging the curbs & bridge footings
            clusters = (
                (-1.25, -4.4), (-0.85, -4.0), (-1.15, -3.5), (1.10, -3.9), (0.85, -3.3),
                (-1.20,  2.4), (-0.90,  2.8), (-1.15,  3.4), (1.05,  2.5), (0.80,  3.1), (1.15,  4.6),
            )
            for ri, (dx_r, ly_r) in enumerate(clusters):
                lx_r = s_off + dx_r + rng.uniform(-0.18, 0.18)
                wx = bx_c + lx_r * ca_b - ly_r * sa_b
                wy = by_c + lx_r * sa_b + ly_r * ca_b
                ro = bpy.data.objects.new(f'Photo | BridgeSwaleReed_{b_idx}_{ri}', reed_mesh)
                ro.location = (wx, wy, 0.035)
                ro.rotation_euler = (0.0, 0.0, rng.uniform(0.0, tau))
                sr = rng.uniform(0.50, 0.85)
                ro.scale = (sr, sr, rng.uniform(0.45, 0.82))
                group.objects.link(ro)
    print(f'Foreground 3D lawns placed: {placed} instanced turf tiles', flush=True)
