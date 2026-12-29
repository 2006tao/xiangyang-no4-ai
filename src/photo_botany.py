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


def pigment(name, rgb, waxy=False):
    mat = bpy.data.materials.new('Photo | '+name)
    mat.diffuse_color = (*rgb,1)
    mat.use_nodes = True
    nt = mat.node_tree
    base = nt.nodes['Principled BSDF']
    base.inputs['Base Color'].default_value = (*rgb,1)
    base.inputs['Roughness'].default_value = .52 if waxy else .58
    base.inputs['Specular IOR Level'].default_value = .14 if waxy else .11
    if waxy and 'Coat Weight' in base.inputs:
        base.inputs['Coat Weight'].default_value = .02
        base.inputs['Coat Roughness'].default_value = .50
    thin = nt.nodes.new('ShaderNodeBsdfTranslucent')
    thin.inputs[0].default_value = (*(v*1.46 for v in rgb),1)
    mixed = nt.nodes.new('ShaderNodeMixShader')
    mixed.inputs[0].default_value = .33 if waxy else .30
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

    def ovate(self, start, delta, wide, camber, mat):
        """6-vertex organically curved ovate/lanceolate broadleaf with midrib V-fold & drooping acuminate tip
        (eliminates flat diamond/origami triangles even in extreme 1m close-ups!)."""
        p0 = start
        p1 = start + delta * 0.28 + camber * 0.65 - wide * 0.82
        p2 = start + delta * 0.28 + camber * 0.65 + wide * 0.82
        p3 = start + delta * 0.66 + camber * 1.05 - wide * 0.68
        p4 = start + delta * 0.66 + camber * 1.05 + wide * 0.68
        p5 = start + delta - camber * 0.22
        i = len(self.verts)
        self.verts.extend((p0, p1, p2, p3, p4, p5))
        self.faces.extend(((i, i+1, i+2), (i+1, i+3, i+4, i+2), (i+3, i+5, i+4)))
        self.ids.extend((mat, mat, mat))

    def mesh(self, name, mats):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts,[],self.faces)
        for mat in mats:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index', self.ids)
        for poly in mesh.polygons:
            poly.use_smooth = True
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
    """True 4-order organic 3D branching trees with flared buttress root collars, realistic gnarled boughs,
    and curved 6-vertex ovate broadleaves / notched ginkgo fans (ZERO origami triangles in close-ups!)."""
    green = [pigment('Canopy '+str(i), c, waxy=True) for i, c in enumerate(
        [(.042,.114,.022), (.078,.168,.034), (.118,.212,.038), (.162,.265,.052), (.215,.308,.062)])]
    gold = [pigment('Fan '+str(i), c, waxy=False) for i, c in enumerate(
        [(.22,.26,.042), (.35,.33,.044), (.48,.38,.040), (.58,.49,.090)])]
    bark_mat = bpy.data.materials.get('Photo | bark with limewash', bpy.data.materials['bark_dark'])

    # Hero close-up camera anchors (trees within 48m get ultra-detailed 4-order hero branching & buttress roots!)
    hero_anchors = (
        (-17, -83), (-26, -8), (49, 85), (49.5, 84.5), (34, -213), (26, -132),
        (-169.5, 31.5), (-186.5, -66.5), (12, 165), (61.5, 187), (-9, 200.5), (102.5, 184.5),
        (52, 62), (22, 56), (145, -20),
    )

    def build(species, variant=0, hero=False):
        fan = species == 'Ginkgo'
        rng = Random(f'{species}_{variant}_{int(hero)}')
        u = rng.uniform
        # 6 genuinely distinct growth-habit archetypes per species (breaks cloned silhouettes in trees.png & island.png!)
        # (h_mul, r_mul, fork_z_frac, spread_bias, lean_amp, bough_lift)
        archetypes = (
            (1.12, 0.92, 0.34, 0.88, 0.28, 0.68),  # 0: tall upright avenue canopy
            (0.94, 1.24, 0.28, 1.18, 0.42, 0.44),  # 1: broad spreading umbrella crown
            (1.04, 1.08, 0.31, 1.05, 0.62, 0.56),  # 2: naturally leaning asymmetric crown
            (0.86, 1.02, 0.24, 1.08, 0.34, 0.52),  # 3: lush low-forking younger tree
            (1.16, 1.14, 0.36, 1.02, 0.38, 0.62),  # 4: grand mature campus shade tree
            (0.98, 0.96, 0.29, 0.94, 0.50, 0.72),  # 5: airy irregular multi-tier crown
        )
        hm, rm, fz, sb, la, bl = archetypes[variant % len(archetypes)]
        h, radius = {'Camphor': (9.8, 3.95), 'Ginkgo': (10.4, 2.95), 'Magnolia': (8.2, 3.30)}[species]
        h *= hm * u(.94, 1.06)
        radius *= rm * u(.93, 1.07)
        leaves = Leaves()
        bm = bmesh.new()
        lean = polar(u(0, tau)) * la
        crook = polar(u(0, tau)) * (la * 0.52)
        crotch_z = h * fz
        leader = [
            Vector((0, 0, -.06)),
            Vector((0, 0, .28)) + lean * .03,
            Vector((0, 0, crotch_z * 0.48)) + lean * .12 + crook * .38,
            Vector((0, 0, crotch_z)) + lean * .26 + crook * .80,
            Vector((0, 0, h * .54)) + lean * .56 + crook * .36,
            Vector((0, 0, h * .77)) + lean * .84 - crook * .28,
            Vector((0, 0, h * .94)) + lean * 1.0,
        ]
        _add_tapered_branch(bm, leader, [.34, .27, .225, .195, .132, .062, .016], 14 if hero else 10)
        # Organic flared buttress roots gripping the soil/mulch bed naturally (hero trees!)
        if hero:
            n_roots = 5
            for r_i in range(n_roots):
                ra = r_i * (tau / n_roots) + u(-0.35, 0.35)
                rd = polar(ra)
                _add_tapered_branch(
                    bm,
                    [Vector((0, 0, 0.42)) + rd * 0.14, rd * 0.34 + Z * 0.14, rd * u(0.56, 0.78) - Z * 0.05],
                    [0.105, 0.072, 0.022], 6,
                )

        # Balanced lush summer foliage density & GPU VRAM sweet spot (<3.8 GB -> fast 12-15s/frame renders!)
        n_boughs = 16 if hero else 13
        n_sec = 9 if hero else 7
        n_twigs = 9 if hero else 7
        n_lvs = 16 if hero else 12

        for k in range(n_boughs):
            t = k / n_boughs
            start = leader[3].lerp(leader[4], t * 2) if t < .5 else leader[4].lerp(leader[5], 2 * t - 1)
            a = k * 2.39996 + u(-.42, .42)
            d = polar(a)
            reach = radius * sb * u(.68, 1.12) * (1 - .50 * t if fan else (1 - .52 * t * t))
            lift = (h - start.z) * u(bl * 0.55, min(0.92, bl * 1.28))
            end = start + d * reach + Z * lift
            mid1 = start.lerp(end, .36) + polar(a + 1.1) * u(-.42, .42) + Z * u(-.18, .26)
            mid2 = start.lerp(end, .72) + polar(a - 0.9) * u(-.32, .32) + Z * u(-.12, .30)
            _add_tapered_branch(bm, [start, mid1, mid2, end], [.108 - .052 * t, .068, .036, .012], 8 if hero else 6)
            for j in range(n_sec):
                b = a + (-1) ** j * u(.36, 1.62)
                jt = j / max(1, n_sec - 1)
                anchor = mid1.lerp(mid2, jt * 2) if jt < 0.5 else mid2.lerp(end, 2 * jt - 1)
                branch = anchor + polar(b) * u(.48, 1.32) + Z * u(.14, 1.12)
                bmid = anchor.lerp(branch, .52) + polar(b + 1.2) * u(-.20, .20) + Z * u(.08, .24)
                _add_tapered_branch(bm, [anchor, bmid, branch], [.026, .014, .0045], 5 if hero else 4)
                for i in range(n_twigs):
                    base = anchor.lerp(branch, u(.34, 1.0))
                    angle = b + u(-1.95, 1.95)
                    # Phototropic upward-curving leafy shoot tips!
                    edge = base + polar(angle) * u(.34, .82) + Z * u(-.30, .68)
                    _add_tapered_branch(bm, [base, edge], [.0075, .002], 3)
                    shade_base = rng.choice([0, 1, 1, 2, 3, 4] if not fan else [0, 1, 1, 2, 3])
                    for l in range(n_lvs):
                        lt = (l + 1) / n_lvs
                        pt = base.lerp(edge, lt)
                        r = polar(l * 2.39996 + angle + u(-.35, .35))
                        if fan:
                            # Realistic notched Ginkgo biloba fan leaf (6.6-10.2cm lush summer crown!)
                            delta = r * u(.066, .102) + Z * u(-.042, .052)
                            wide = (Z.cross(r) + Z * u(-.65, .65)) * u(.024, .042)
                            off = len(leaves.verts)
                            leaves.verts.append(pt)
                            sh = 3 if lt > 0.85 and rng.random() < 0.45 else shade_base
                            for x in range(7):
                                phi = (x - 3) * .28
                                notch = 0.84 if x == 3 else 1.0
                                leaves.verts.append(pt + (delta * cos(phi) + wide * 2.1 * sin(phi)) * notch)
                                if x:
                                    leaves.faces.append((off, off + x, off + x + 1))
                                    leaves.ids.append(sh)
                        else:
                            # Lush summer 7.8-12.2cm curved 6-vertex ovate Camphor/Magnolia broadleaf (full shading canopy!)
                            l_len = u(.078, .122) if species == 'Camphor' else u(.088, .136)
                            delta = r * l_len + Z * u(-.042, .048)
                            wide = (Z.cross(r) + Z * u(-.55, .55)) * (l_len * u(.34, .44))
                            camber = Z * (l_len * u(.14, .26))
                            sh = 4 if (lt > 0.82 and rng.random() < 0.35) else shade_base
                            leaves.ovate(pt, delta, wide, camber, sh)
        tag = 'Hero' if hero else 'Mid'
        wood = bpy.data.meshes.new(f'Photo | {species} {tag} limbs v{variant}')
        bm.to_mesh(wood)
        bm.free()
        wood.materials.append(bark_mat)
        for p in wood.polygons:
            p.use_smooth = True
        return wood, leaves.mesh(f'Photo | {species} {tag} foliage v{variant}', gold if fan else green)

    protos = {}
    rng_inst = Random(8412)
    hero_cnt, mid_cnt = 0, 0
    for o in list(bpy.context.scene.objects):
        x, y, z = o.location
        if not (o.name.startswith(('Tree_Camphor', 'Tree_Ginkgo', 'Tree_Magnolia', 'Tree_Sakura')) and
                (-260 < x < 245 and -230 < y < 300 and z > -0.2)):
            continue
        species = o.name.split('_')[1]
        if species == 'Sakura':
            species = 'Magnolia'
        is_hero = any((x - hx) ** 2 + (y - hy) ** 2 < 54.0 ** 2 for hx, hy in hero_anchors)
        variant = rng_inst.randrange(6)
        key = (species, variant, is_hero)
        if key not in protos:
            protos[key] = build(species, variant, hero=is_hero)
        o.data, foliage = protos[key]
        o.rotation_euler.z = rng_inst.uniform(0, tau)
        s_j = rng_inst.uniform(0.92, 1.09)
        o.scale = (o.scale.x * s_j, o.scale.y * s_j, o.scale.z * rng_inst.uniform(0.94, 1.07))
        crown = bpy.data.objects.new('Photo | ' + o.name, foliage)
        group.objects.link(crown)
        crown.parent = o
        if is_hero:
            hero_cnt += 1
        else:
            mid_cnt += 1
    print(f'3D Branching Trees upgraded: {hero_cnt} Hero close-up + {mid_cnt} Mid campus trees', flush=True)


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
        'Lakes_Embankment_Curbs','Xuehai_Waterfront_Terraces','Campus_789741119_至美楼（A4）')]
    lake = scene.objects['Lake_789820672_Surface']
    reeds_all = [o for o in scene.objects if o.name.startswith('Lakeside_Reed')]
    for o in reeds_all:
        o.hide_viewport = True
    bpy.context.view_layer.update()
    deps_w = bpy.context.evaluated_depsgraph_get()
    def clear(v,r):
        # Full-scene downward raycast: EVERY sample in rings 0.5r & r MUST hit open Lake_789820672_Surface first (ZERO reeds on/behind concrete piers or narrow moats!)
        pts = [Vector((v.x,v.y,7))]
        for rad in (r*0.5, r):
            for j in range(8):
                pts.append(Vector((v.x,v.y,7)) + polar(j*tau/8)*rad)
        for xyz in pts:
            hit_w, _loc, _nrm, _idx, obj_w, _ = scene.ray_cast(deps_w, xyz, -Z)
            if not hit_w or obj_w != lake:
                return False
        return True
    def fit(v,r):
        if clear(v,r):
            return v
        for step in range(1,64):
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
    for obj in reeds_all:
        obj.hide_viewport = False
        p = obj.location.xy
        if not (-1<p.x<64 and 42<p.y<112):
            continue
        obj.location.xy = fit(p,1.35)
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
        root = Vector((*p,.219))
        a = rng.uniform(0,tau)
        size = rng.uniform(.11,.23)
        idx = len(leaf.verts)
        leaf.verts.append(root)
        shade = rng.randrange(2)
        for j in range(33):
            theta = a+6.09*j/32
            leaf.verts.append(root+polar(theta)*size*(1+.034*sin(theta*7))+Z*(.004+.003*sin(theta*5)))
            if j:
                leaf.faces.append((idx,idx+j,idx+j+1))
                leaf.ids.append(shade)
        if any((v-b).length < .15 for b in flowers):
            for layer in range(3):
                for j in range(11):
                    ray = polar(j*tau/11+layer*2.4)
                    leaf.blade(root,ray*(.078-.020*layer)+Z*(.048+.015*layer),
                               Z.cross(ray)*.022,-Z*.006,2+layer%2)
            for j in range(14):
                ray = polar(j*tau/14)
                leaf.blade(root,ray*.015+Z*.090,Z.cross(ray)*.004,Z*.005,4)
    mats = [pigment('Lily '+str(i),c) for i,c in enumerate(
        [(.042,.088,.020),(.072,.128,.032),(.72,.44,.46),(.82,.72,.66),(.82,.46,.06)])]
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
    camphor_wood = bpy.data.meshes.get('Photo | Camphor Hero limbs v0') or bpy.data.meshes.get('Photo | Camphor Mid limbs v0')
    camphor_leaf = bpy.data.meshes.get('Photo | Camphor Hero foliage v0') or bpy.data.meshes.get('Photo | Camphor Mid foliage v0')
    if camphor_wood and camphor_leaf:
        gx, gy, gang = -182.0, -16.0, 0.143
        ca, sa = cos(gang), sin(gang)
        for ti, (lx_t, ly_t, sc_t, yaw_t) in enumerate((
            (-16.8, 30.5, 0.94, 0.5),
            (-16.5, 42.5, 1.06, 2.1),
            (45.8, 24.0, 0.98, 1.3),
            (45.8, 41.0, 1.08, 3.7),
            (7.2, 58.8, 1.12, 0.9),
            (23.5, 58.8, 1.04, 2.8),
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

    # Full curb-to-curb hero foreground zones (includes left avenue lawns in trees.png & flanking lawns in island.png!)
    zones = (
        (-48.0, -7.0, -96.0, -16.0, 0.64),     # path.png & trees.png (both left building lawn + right promenade beds!)
        (-198.0, -142.0, -68.0, -34.0, 0.68),  # gym_ext_south.png foreground south lawn
        (16.0, 50.0, 26.0, 74.0, 0.66),        # garden.png ENTIRE left bank lawn matching willow island!
        (20.0, 35.0, -186.0, -173.0, 0.54),    # gate.png Open Book green mound (centered on exact gate axis x=29.52!)
        (-38.0, -16.0, -22.0, 6.0, 0.70),      # angle.png side lawn
        (-26.0, 66.0, -138.0, -82.0, 0.72),    # plaza_crest.png & island.png flanking triangular lawns!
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
                # Tight 0.14m edge inset -> lush curb-to-curb coverage with ZERO bald picture-frame borders!
                ok = True
                for ox, oy in ((-0.14, -0.14), (0.14, -0.14), (0.14, 0.14), (-0.14, 0.14)):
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


def tree_pits_and_fallen_leaves(group):
    """Authentic Chinese campus granite-curbed square tree pits (`树穴` with recessed dark bark mulch &
    occasional cedar tree-support tripods matching step_27_shot_6.png / step_16_shot_4.png!), organic
    lawn mulch collars around grass-rooted trunks, plus wind-drifted fallen curb leaves (`路缘落叶`)."""
    from geom import add_box, add_cyl_along, finish_bmesh_object
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mats = bpy.data.materials

    # Rich damp organic bark-chip & dark soil tree-pit mulch shader
    soil_mat = mats.get('Photo | Tree Pit Mulch')
    if soil_mat is None:
        soil_mat = bpy.data.materials.new('Photo | Tree Pit Mulch')
        soil_mat.use_nodes = True
        nt = soil_mat.node_tree
        bs = nt.nodes['Principled BSDF']
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        v1 = nt.nodes.new('ShaderNodeTexVoronoi'); v1.inputs['Scale'].default_value = 36.0
        nt.links.new(geo.outputs['Position'], v1.inputs['Vector'])
        ns = nt.nodes.new('ShaderNodeTexNoise'); ns.inputs['Scale'].default_value = 18.0; ns.inputs['Detail'].default_value = 7.0
        nt.links.new(geo.outputs['Position'], ns.inputs['Vector'])
        cr = nt.nodes.new('ShaderNodeValToRGB')
        cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = 0.18, (0.045, 0.032, 0.020, 1.0)
        e_mid = cr.color_ramp.elements.new(0.55); e_mid.color = (0.095, 0.068, 0.042, 1.0)
        cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = 0.86, (0.145, 0.108, 0.068, 1.0)
        nt.links.new(ns.outputs['Fac'], cr.inputs['Fac'])
        nt.links.new(cr.outputs['Color'], bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value = 0.90
        bs.inputs['Specular IOR Level'].default_value = 0.18
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.65; bp.inputs['Distance'].default_value = 0.022
        nt.links.new(v1.outputs['Distance'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], bs.inputs['Normal'])

    stake_mat = mats.get('Photo | Tree Stake Cedar')
    if stake_mat is None:
        stake_mat = bpy.data.materials.new('Photo | Tree Stake Cedar')
        stake_mat.use_nodes = True
        bs_st = stake_mat.node_tree.nodes['Principled BSDF']
        bs_st.inputs['Base Color'].default_value = (0.36, 0.25, 0.14, 1.0)
        bs_st.inputs['Roughness'].default_value = 0.78

    granite_mat = mats.get('granite_grey') or mats.get('paver_plaza')
    mat_cache = {}

    def probe_ground(x, y):
        # Raycast from z=0.82 (strictly below all tree boughs/canopies, above all curbs/berms!) so trunks never block ground hits
        hit, loc, nrm, idx, obj, _ = scene.ray_cast(deps, Vector((x, y, 0.82)), -Z)
        if not hit or nrm.z < 0.82 or loc.z > 0.78 or loc.z < -0.05:
            return None, None
        key = obj.name
        if key not in mat_cache:
            me = obj.data
            mat_cache[key] = ([m.name if m else '' for m in me.materials], me)
        mnames, me = mat_cache[key]
        if not mnames or idx >= len(me.polygons):
            return None, None
        mi = me.polygons[idx].material_index
        mname = mnames[mi] if mi < len(mnames) else ''
        return loc.z, mname

    paved_mats = {'paver_plaza', 'paver_dark', 'concrete_sidewalk', 'granite_grey', 'granite_warm', 'stone_light', 'plaza_grey_inlay'}
    lawn_mats = {'lawn_grass', 'grass_campus', 'island_olive'}
    campus_ang = 0.149

    bm_pits = bmesh.new()   # 0=granite_grey, 1=soil_mat, 2=stake_mat
    rng = Random(9182)
    pit_centers = []
    n_stone_pits, n_mulch_rings = 0, 0

    for o in list(scene.objects):
        if not (o.name.startswith(('Tree_Camphor', 'Tree_Ginkgo', 'Tree_Magnolia', 'Tree_Sakura', 'Photo | Gym North Camphor'))):
            continue
        tx, ty, tz = o.location
        if not (-225 < tx < 210 and -215 < ty < 255 and -0.1 < tz < 0.9):
            continue
        # Sample 4 points outside flared root collar (0.58m) so both plaza AND narrow sidewalk trees (e.g. gym_ext_south) get crisp tree pits!
        samples = [probe_ground(tx + ox, ty + oy) for ox, oy in ((0.58, 0.0), (-0.58, 0.0), (0.0, 0.58), (0.0, -0.58))]
        if any(z_s is None or m_s in ('water_lake', 'dorm_swale_bed') for z_s, m_s in samples):
            continue
        n_asphalt = sum(1 for _, m_s in samples if m_s == 'asphalt_worn')
        if n_asphalt >= 2:
            continue
        zs = [z_s for z_s, m_s in samples if m_s != 'asphalt_worn']
        if not zs or max(zs) - min(zs) > 0.14:
            continue
        z_g = sum(zs) / len(zs)
        n_paved = sum(1 for _, m_s in samples if m_s in paved_mats)
        n_lawn = sum(1 for _, m_s in samples if m_s in lawn_mats)

        if n_paved >= 2:
            # Square beveled granite-curbed tree pit (`1.24m` on tight sidewalks / `1.56m` on wide plazas + recessed damp bark mulch bed!)
            pw = 1.24 if n_asphalt == 1 else 1.56
            cw, ch = 0.14, 0.088
            half_c = pw * 0.5 - cw * 0.5
            ca, sa = cos(campus_ang), sin(campus_ang)
            for sgn in (-1.0, 1.0):
                # North/South curb blocks (full width)
                add_box(bm_pits, tx - sa * (sgn * half_c), ty + ca * (sgn * half_c), z_g + ch * 0.5, pw, cw, ch, mat_idx=0, rot_z=campus_ang)
                # East/West curb blocks (inset cleanly between N/S blocks)
                add_box(bm_pits, tx + ca * (sgn * half_c), ty + sa * (sgn * half_c), z_g + ch * 0.5, cw, pw - 2 * cw - 0.008, ch, mat_idx=0, rot_z=campus_ang)
            # Recessed organic bark-chip mulch soil bed inside curb
            add_box(bm_pits, tx, ty, z_g + 0.022, pw - 2 * cw + 0.02, pw - 2 * cw + 0.02, 0.044, mat_idx=1, rot_z=campus_ang)
            # Authentic 4-pole cedar tree-support tripod stakes on ~28% of avenue pit trees (matches step_27_shot_6.png!)
            if rng.random() < 0.28:
                z_col = z_g + 1.38
                for si_k in range(4):
                    sa_k = campus_ang + (si_k + 0.5) * (tau * 0.25)
                    p_bot = (tx + cos(sa_k) * 0.54, ty + sin(sa_k) * 0.54, z_g + 0.02)
                    p_top = (tx + cos(sa_k) * 0.20, ty + sin(sa_k) * 0.20, z_col)
                    add_cyl_along(bm_pits, p_bot, p_top, 0.028, segs=6, mat_idx=2, smooth=True)
                # Horizontal timber collar frame clamping the 4 poles around trunk at z=1.32m
                for si_k in range(4):
                    a0 = campus_ang + (si_k + 0.5) * (tau * 0.25)
                    a1 = campus_ang + (si_k + 1.5) * (tau * 0.25)
                    add_cyl_along(bm_pits, (tx + cos(a0) * 0.24, ty + sin(a0) * 0.24, z_col - 0.06),
                                  (tx + cos(a1) * 0.24, ty + sin(a1) * 0.24, z_col - 0.06), 0.022, segs=6, mat_idx=2, smooth=True)
            pit_centers.append((tx, ty, z_g, True))
            n_stone_pits += 1
        elif n_lawn >= 3:
            # Organic circular dark mulch tree-collar ring around lawn-rooted trunks (eliminates raw trunk-in-green-felt!)
            r_m = rng.uniform(0.62, 0.78)
            segs_m = 14
            ring_v = []
            vc = bm_pits.verts.new((tx, ty, z_g + 0.032))
            for k in range(segs_m):
                a_m = k * tau / segs_m
                rr = r_m * rng.uniform(0.90, 1.10)
                ring_v.append(bm_pits.verts.new((tx + cos(a_m) * rr, ty + sin(a_m) * rr, z_g + 0.004)))
            for k in range(segs_m):
                f = bm_pits.faces.new((vc, ring_v[k], ring_v[(k + 1) % segs_m]))
                f.material_index = 1
                f.smooth = True
            pit_centers.append((tx, ty, z_g, False))
            n_mulch_rings += 1

    if len(bm_pits.verts) > 0:
        finish_bmesh_object(bm_pits, 'Photo | Tree Pits and Mulch Collars', [granite_mat, soil_mat, stake_mat], group, bevel=0.004)
    else:
        bm_pits.free()

    # Wind-drifted curled 3D fallen leaves (`路缘落叶`) hugging curbs, tree pits & stone walkway edges!
    fallen_mats = [pigment('FallenLeaf ' + str(i), c, waxy=False) for i, c in enumerate((
        (0.46, 0.34, 0.055),  # warm golden ginkgo
        (0.36, 0.19, 0.052),  # dried cinnamon ochre
        (0.24, 0.17, 0.058),  # weathered chestnut brown
        (0.22, 0.24, 0.068),  # faded autumn olive-tan
    ))]
    drift_meshes = []
    for vi in range(3):
        rng_l = Random(7200 + vi * 53)
        u_l = rng_l.uniform
        dr = Leaves()
        for _ in range(24):
            rad_l = u_l(0.0, 0.68) ** 0.75 * 0.68
            ang_l = u_l(0.0, tau)
            base_p = Vector((cos(ang_l) * rad_l, sin(ang_l) * rad_l, u_l(0.003, 0.012)))
            dir_l = polar(u_l(0.0, tau))
            l_sz = u_l(0.045, 0.088)
            delta_l = dir_l * l_sz + Z * u_l(-0.004, 0.014)
            wide_l = Z.cross(dir_l) * (l_sz * u_l(0.30, 0.44))
            dr.ovate(base_p, delta_l, wide_l, Z * u_l(0.008, 0.020), rng_l.randrange(4))
        drift_meshes.append(dr.mesh(f'Photo | Fallen Leaf Drift {vi}', fallen_mats))

    placed_drifts = 0

    def place_drift(wx, wy, scale_mul=1.0):
        nonlocal placed_drifts
        zg, mg = probe_ground(wx, wy)
        if zg is None or mg not in (paved_mats | lawn_mats):
            return
        do = bpy.data.objects.new(f'Photo | FallenDrift_{placed_drifts:04d}', drift_meshes[placed_drifts % 3])
        do.location = (wx, wy, zg + 0.003)
        do.rotation_euler = (0.0, 0.0, rng.uniform(0.0, tau))
        sc = rng.uniform(0.78, 1.24) * scale_mul
        do.scale = (sc, sc, rng.uniform(0.85, 1.20))
        group.objects.link(do)
        placed_drifts += 1

    # 1. Scatter subtle fallen leaf drifts around hero tree pits & mulch collars
    for tx, ty, _zg, is_pit in pit_centers:
        if -195 < tx < 145 and -205 < ty < 225:
            for _ in range(2 if is_pit else 1):
                a_d = rng.uniform(0.0, tau)
                r_d = rng.uniform(0.55, 1.35)
                place_drift(tx + cos(a_d) * r_d, ty + sin(a_d) * r_d, scale_mul=0.92)

    # 2. Natural wind-swept curb-gutter fallen leaves along key hero walkways & curbs (`path`, `angle`, `garden`, `gate`, `gym_ext_south`, North Campus!)
    curb_lines = (
        # path.png left & right avenue curbs
        ((-20.4, -84.0), (-26.8, -42.0), 22),
        ((-13.2, -84.0), (-19.6, -42.0), 18),
        # angle.png Mingde courtyard curb & entry apron
        ((-36.5, -24.0), (-33.0, -4.0), 12),
        # garden.png Xuehai lakeside walkways
        ((20.0, 48.0), (45.0, 56.0), 14),
        # gate.png Open Book outer curb & forecourt flanks
        ((24.0, -187.0), (39.5, -184.8), 12),
        ((24.0, -172.0), (39.5, -170.0), 10),
        # plaza_crest.png outer granite step toe
        ((10.0, -118.0), (31.0, -116.0), 10),
        # gym_ext_south.png walkway curbs
        ((-188.0, -42.0), (-148.0, -36.5), 16),
        # North Campus: Baiweixuan, Siweixuan promenades & Boys'/Girls' small-bridge landings
        ((15.0, 174.0), (36.0, 191.0), 14),
        ((64.0, 184.0), (80.0, 206.0), 14),
        ((-16.0, 189.0), (-12.0, 201.0), 10),
        ((102.0, 187.0), (108.0, 198.0), 10),
    )
    for (x0, y0), (x1, y1), count_c in curb_lines:
        for k in range(count_c):
            t = (k + rng.uniform(0.15, 0.85)) / count_c
            wx = x0 + (x1 - x0) * t + rng.uniform(-0.45, 0.45)
            wy = y0 + (y1 - y0) * t + rng.uniform(-0.45, 0.45)
            place_drift(wx, wy, scale_mul=rng.uniform(0.75, 1.15))

    print(f'Tree pits & fallen curb leaves: {n_stone_pits} granite tree pits, {n_mulch_rings} mulch collars, {placed_drifts} fallen-leaf drifts', flush=True)
