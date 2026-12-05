"""How far skin and suit go into the plates over many clip frames.
blender -b <armour.blend> --python clipcheck.py -- <out.json> [step] [clips prefix,...]
For every sampled frame: the Undersuit and Head vertices (and the Body's arm vertices) inside a plate (ray parity,
two ways), by plate and by the vertex's bone family; depth = distance to the plate's surface."""
import bpy, bmesh, sys, json, re
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/night_weights')
from animread import read

a = sys.argv[sys.argv.index('--') + 1:]
out = a[0]; step = int(a[1]) if len(a) > 1 else 8
want = a[2].split(',') if len(a) > 2 else None
rig = bpy.data.objects['metarig']
if rig.animation_data: rig.animation_data.action = None
clips, gb, _, _ = read()
arm = rig.data
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
live = 'arm_aim.L' in arm.bones
for o in bpy.data.objects:
    if o.type == 'MESH' and o.data.shape_keys:
        for kb in o.data.shape_keys.key_blocks[1:]: kb.value = 0
plates = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(('Plates', 'Pauldron')) and not o.hide_render]
probes = [bpy.data.objects[n] for n in ('Undersuit', 'Head') if n in bpy.data.objects]


def fam(o):
    if o.name == 'Head': return ['head'] * len(o.data.vertices)
    gn = {g.index: g.name for g in o.vertex_groups}
    res = []
    for v in o.data.vertices:
        s = {}
        for g in v.groups:
            n = gn[g.group]
            if n.startswith('-'): continue
            f = 'head' if n.startswith(('spine.005', 'spine.006')) else 'neck' if n.startswith('spine.004') else \
                'shoulder' if n.startswith(('shoulder', 'blade', 'collar')) else 'upper_arm' if n.startswith(('upper_arm', 'arm_')) else 'forearm' if n.startswith(('forearm', 'fore_', 'elbow')) else \
                'hand' if n.startswith(('hand', 'thumb', 'wrist')) else 'thigh' if n.startswith(('thigh', 'hip_', 'pelvis')) else \
                'shin' if n.startswith(('shin', 'knee')) else 'foot' if n.startswith(('foot', 'toe')) else 'torso'
            s[f] = s.get(f, 0) + g.weight
        f = max(s, key=s.get) if s else 'torso'
        if f == 'upper_arm':
            side = 'L' if v.co.x > 0 else 'R'
            b = rig.data.bones['upper_arm.' + side]
            h, t = b.head_local, b.tail_local
            share = (v.co - h).dot(t - h) / (t - h).length_squared
            if share > 0.35: f = 'arm_low'
        res.append(f)
    return res


fams = {o.name: fam(o) for o in probes}


def pose(r):
    for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local
            K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if live and b.name.startswith('upper_arm.'): continue
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else:
            K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()


def evaluated(o):
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg)
    b = bmesh.new(); b.from_mesh(ev.to_mesh()); b.transform(o.matrix_world); ev.to_mesh_clear()
    return b


def islands(b):
    b.faces.ensure_lookup_table()
    lab = [-1] * len(b.faces); k = 0
    pa = b.faces.layers.int.get('plate')
    for f in b.faces:
        if lab[f.index] >= 0: continue
        st = [f]; lab[f.index] = k
        while st:
            g = st.pop()
            for e in g.edges:
                for h in e.link_faces:
                    if lab[h.index] < 0: lab[h.index] = k; st.append(h)
        k += 1
    names = {}
    for f in b.faces:
        names[lab[f.index]] = f[pa] if pa is not None else lab[f.index]
    return lab, names


WAYS = [Vector((0.31, 0.17, 0.93)).normalized(), Vector((-0.6, 0.71, -0.36)).normalized()]


def inside(bvh, p):
    for w in WAYS:
        n = 0; q = p
        while True:
            hit = bvh.ray_cast(q, w, 100)
            if hit[0] is None: break
            n += 1; q = hit[0] + w * 1e-4
            if n > 20: break
        if n % 2 == 0: return False
    return True


frames = []
for c, (R, H) in clips.items():
    if '_slab' in c or re.search(r'_Gun_|_MeleeWeapon_|_CE_|_Weapon_|_shield_', c): continue
    if want and not any(c.startswith(x) for x in want): continue
    for f in range(0, len(R), step):
        frames.append((c, f, R[f]))
frames.insert(0, ('rest', 0, np.tile(np.eye(3), (len(gb), 1, 1))))
print('FRAMES', len(frames))
stats = {}
at_rest = set()
import os
REL = os.environ.get('REL', '1') == '1'
worst = {}
for c, f, r in frames:
    pose(r)
    pbs = []
    for po in plates:
        b = evaluated(po); lab, names = islands(b)
        # one BVH per island so parity is per plate
        for k in set(lab):
            sub = bmesh.new()
            vm = {}
            for fc in b.faces:
                if lab[fc.index] != k: continue
                vs = []
                for v in fc.verts:
                    if v.index not in vm: vm[v.index] = sub.verts.new(v.co)
                    vs.append(vm[v.index])
                sub.faces.new(vs)
            pbs.append(('%s:%s' % (po.name, names[k]), BVHTree.FromBMesh(sub)))
    for o in probes:
        b = evaluated(o)
        F = fams[o.name]
        for v in b.verts:
            for pn, bvh in pbs:
                if REL and (o.name, v.index, pn) in at_rest: continue
                if inside(bvh, v.co):
                    if c == 'rest': at_rest.add((o.name, v.index, pn)); continue
                    d = bvh.find_nearest(v.co)[3]
                    key = '%s|%s|%s' % (o.name, F[v.index], pn)
                    s = stats.setdefault(key, [0, 0.0, set()])
                    s[0] += 1; s[1] = max(s[1], d)
                    if d > 0.3: s[2].add((c, f))
                    worst[key] = max(worst.get(key, (0, None)), (d, '%s@%d' % (c, f)))
res = {k: {'verts': v[0], 'deepest': round(v[1], 3), 'frames>0.3': len(v[2]), 'worst': worst[k][1]} for k, v in stats.items()}
json.dump(res, open(out, 'w'), indent=1)
for k, v in sorted(res.items(), key=lambda x: -x[1]['deepest']):
    print('CLIP', k, v)
