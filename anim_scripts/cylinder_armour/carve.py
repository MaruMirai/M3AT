"""Carves plates clear of where the arms and head go in the clips, and optionally puts the pauldrons on a half-turn bone.
blender -b <armour.blend> --python carve.py -- <out.blend> <opts json>
opts: plates [ids] to carve; sources ['arm', 'head']; step (frame step); pct (percentile of a vertex's pushes over the
frames, so a few extreme frames don't set the shape); margin (rig units); fall (spread per ring); passes;
pauldron_half (influence, 0 = leave); pauldron_ids [8, 14]; skip (clip name parts left out)."""
import bpy, bmesh, sys, json, re, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/night_weights')
from animread import read

a = sys.argv[sys.argv.index('--') + 1:]
OUT = a[0]; O = json.loads(a[1]) if len(a) > 1 else {}
CARVE = O.get('plates', [4, 5]); SOURCES = O.get('sources', ['arm']); STEP = O.get('step', 12)
PCT = O.get('pct', 90); MARGIN = O.get('margin', 0.15); FALL = O.get('fall', 0.7); PASSES = O.get('passes', 3)
SKIP = O.get('skip', ['_slab', '_Gun_', '_MeleeWeapon_', '_CE_', '_Weapon_', '_shield_', 'ragdoll', 'knockdown', 'downed',
                      'lovin', 'sleep', 'swim', 'crawl', 'lay', 'carried', 'spoon', 'fling', 'dead', 'fall'])
rig = bpy.data.objects['metarig']
if rig.animation_data: rig.animation_data.action = None
plates = bpy.data.objects['Plates']; under = bpy.data.objects['Undersuit']; head = bpy.data.objects['Head']
for o in (under, head, bpy.data.objects['Body']):
    if o.data.shape_keys:
        for kb in o.data.shape_keys.key_blocks[1:]: kb.value = 0


def object_mode():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')


# ---------------------------------------------------------------- pauldrons on a half-turn bone
PH = O.get('pauldron_half', 0)
pm = plates.data
pa = pm.attributes['plate']
pverts = {}
for p in pm.polygons: pverts.setdefault(pa.data[p.index].value, set()).update(p.vertices)
if PH:
    object_mode()
    bpy.context.view_layer.objects.active = rig; rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for s in 'LR':
        ua = eb['upper_arm.' + s]
        nb = eb.new('pauldron.' + s); nb.head = ua.head.copy(); nb.tail = ua.head + (ua.tail - ua.head).normalized() * 1.0
        nb.roll = ua.roll; nb.parent = ua.parent; nb.use_deform = True
    bpy.ops.object.mode_set(mode='OBJECT')
    for s in 'LR':
        c = rig.pose.bones['pauldron.' + s].constraints.new('COPY_ROTATION')
        c.target = rig; c.subtarget = 'upper_arm.' + s; c.influence = PH
        c.target_space = 'WORLD'; c.owner_space = 'POSE'; c.mix_mode = 'REPLACE'
    for k in O.get('pauldron_ids', [8, 14]):
        vs = sorted(pverts[k])
        side = 'L' if pm.vertices[vs[0]].co.x > 0 else 'R'
        g = plates.vertex_groups.get('pauldron.' + side) or plates.vertex_groups.new(name='pauldron.' + side)
        for vg in list(plates.vertex_groups):
            if vg.name != g.name: vg.remove(vs)
        g.add(vs, 1.0, 'REPLACE')
    print('PAULDRONS on half bones, influence', PH)

# ---------------------------------------------------------------- the clips
clips, gb, _, _ = read()
arm = rig.data
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
live = 'arm_aim.L' in arm.bones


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


def deform(n):
    return rig.matrix_world @ rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()


frames = []
for c, (R, H) in clips.items():
    if any(x in c for x in SKIP): continue
    for f in range(0, len(R), STEP): frames.append((c, f, R[f]))
print('FRAMES', len(frames))

# ---------------------------------------------------------------- the sources, at rest, in their own bone's frame
ugn = {g.index: g.name for g in under.vertex_groups}


def part_bvh(o, test):
    b = bmesh.new(); b.from_mesh(o.data); b.faces.ensure_lookup_table()
    keep = [f for f in b.faces if all(test(v.index) for v in f.verts)]
    ks = set(keep); bmesh.ops.delete(b, geom=[f for f in b.faces if f not in ks], context="FACES")
    return BVHTree.FromBMesh(b), b


def lead(o, i, names, side=''):
    s = 0.0; t = 0.0
    for g in o.data.vertices[i].groups:
        n = o.vertex_groups[g.group].name
        if n.startswith('-'): continue
        t += g.weight
        if n.startswith(names) and n.endswith(side): s += g.weight
    return t > 0 and s / t >= 0.5


srcs = []
if 'arm' in SOURCES:
    for s in 'LR':
        bv, _ = part_bvh(under, lambda i, s=s: lead(under, i, ('upper_arm.', 'arm_', 'elbow_', 'forearm.', 'fore_'), s))
        srcs.append(('arm' + s, 'upper_arm.' + s, bv)); print('SRC arm', s, len(_.faces))
if 'head' in SOURCES:
    bv, _ = part_bvh(head, lambda i: True)
    srcs.append(('head', 'spine.006', bv))

# the plates' rest vertices and their bone (each carved plate is whole on one bone)
pg = {g.index: g.name for g in plates.vertex_groups}
targets = {}
for k in CARVE:
    vs = sorted(i for i in pverts[k] if pm.vertices[i].co.z >= O.get('z_min', -1e9))
    s = {}
    for i in vs:
        for g in pm.vertices[i].groups: s[pg[g.group]] = s.get(pg[g.group], 0) + g.weight
    targets[k] = (vs, max(s, key=s.get))
print('CARVE', {k: (len(v[0]), v[1]) for k, v in targets.items()})


def shortfall(p, bvh):
    """How far p is short of MARGIN outside the part, and the way out (the part's surface normal), in its frame."""
    loc, nrm, fi, dist = bvh.find_nearest(p, 3.0)
    if loc is None: return 0.0, None
    sd = dist if (p - loc).dot(nrm) > 0 else -dist
    if sd >= MARGIN: return 0.0, None
    return MARGIN - sd, nrm


MAXMOVE = O.get('maxmove', 2.5); STEPLEN = 0.1
HC = np.array([v.co for v in head.data.vertices]); HEAD_CENTRE = Vector(((HC.min(0) + HC.max(0)) / 2).tolist())


def way_of(name, co):
    if name.startswith('arm'):
        return Vector((-1.0 if co.x > 0 else 1.0, 0.0, 0.0))   # in toward the middle
    return (co - HEAD_CENTRE).normalized()                   # the head: away from its middle (it is near a ball)


nf = len(frames)
need = {(k, name): [[] for _ in targets[k][0]] for k in targets for name, _, _ in srcs}
for c, f, r in frames:
    pose(r)
    D = {n: deform(n) for n in set(t[1] for t in targets.values()) | set(s[1] for s in srcs)}
    for k, (vs, bn) in targets.items():
        Mp = D[bn]
        for name, sb, bvh in srcs:
            T = D[sb].inverted() @ Mp
            for j, i in enumerate(vs):
                v = pm.vertices[i].co
                if shortfall(T @ v, bvh)[0] <= 0: continue
                w = way_of(name, v); t = STEPLEN
                while t <= MAXMOVE and shortfall(T @ (v + w * t), bvh)[0] > 0: t += STEPLEN
                need[(k, name)][j].append(min(t, MAXMOVE + STEPLEN))
total = {}
for (k, name), lists in need.items():
    vs = targets[k][0]
    amt = {}
    for j, i in enumerate(vs):
        L = lists[j]
        if len(L) < nf * (100 - PCT) / 100.0: continue
        cut = float(np.percentile(np.concatenate([np.array(L), np.zeros(nf - len(L))]), PCT))
        if cut > MAXMOVE: cut = MAXMOVE   # (past this the clip is let be)
        if cut > 0: amt[i] = cut
    full = {i: amt.get(i, 0.0) for i in vs}
    for _ in range(8):
        nxt = dict(full)
        for e in pm.edges:
            x, y = e.vertices
            if x in full and y in full:
                nxt[x] = max(nxt[x], full[y] * FALL); nxt[y] = max(nxt[y], full[x] * FALL)
        full = nxt
    for i in vs:
        if full[i] > 1e-4:
            total[i] = total.get(i, Vector()) + way_of(name, pm.vertices[i].co) * full[i]
    print('CARVED plate', k, 'for', name, 'vertices', len(amt), 'most', round(max(amt.values() or [0]), 2))
for i, d in total.items():
    pm.vertices[i].co = pm.vertices[i].co + d
pm.update()
for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
object_mode()
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('SAVED', OUT)
