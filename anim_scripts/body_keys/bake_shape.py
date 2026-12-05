"""Blender: a copy of a v2 body .blend with one shape key baked in at 1 (the Body's rest is the key's shape, no keys
left) and the rig fitted to it, for posing a body shape through the new rig (crease bones, arm roll, shoulder rhythm).
  blender -b <in.blend> --python bake_shape.py -- <out.blend> <key or Basis> <stale|refit>
Both modes move the clip skeleton's joints (heads and tails) with the flesh round them, by export_frames.py's anchor
rule (16 nearest vertices, weights reproducing the point exactly), which is how the game moves joints for a body shape.
stale: every other bone (the helpers) is anchored the same way and the drivers keep the basic body's numbers: what the
  rig as it stands would give if exported and shaped like the old one.
refit: each helper is carried by the limb it belongs to (a turn and a scale taking that limb's rest segment to its shaped
  one), and the numbers the drivers hold are worked out again from the shaped body: the elbow's and knee's bend gauge
  (4 x forearm or shin length squared), the shoulder's (upper arm length, 2 x its square) and the crease pushes (scaled by
  the flesh's distance from the joint at the crease ring)."""
import bpy, sys, re, numpy as np
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index('--') + 1:]; out, key, mode = a[0], a[1], a[2]
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; me = body.data; arm = rig.data
assert (np.abs(np.array(rig.matrix_world) - np.eye(4)).max() < 1e-6), 'rig not at the origin'
bw = np.array(body.matrix_world)
B = np.array([v.co for v in me.vertices]); B = B @ bw[:3, :3].T + bw[:3, 3]
kb = me.shape_keys.key_blocks
D = np.zeros_like(B) if key == 'Basis' else (np.array([p.co for p in kb[key].data]) @ bw[:3, :3].T + bw[:3, 3]) - B
def anchored(p, near=16):
    d = np.linalg.norm(B - p, axis=1); i = np.argsort(d)[:near]; w0 = 1 / (d[i] ** 2 + 1e-6); w0 /= w0.sum()
    cs = np.concatenate([B[i], np.ones((len(i), 1))], 1); w = w0
    try:
        x = w0 + cs @ np.linalg.solve(cs.T @ cs, np.append(p, 1.0) - cs.T @ w0)
        if abs(x.sum() - 1) < 1e-6 and np.abs(x).max() < 3: w = x
    except np.linalg.LinAlgError: pass
    return np.asarray(p) + w @ D[i]
CLIP = set(str(n) for n in np.load('/home/t/Programs/rimworld/M3AT/Models/unused/shoulder_lift_data/clips.npz')['bones'])
def is_main(n):
    return n in CLIP or n.startswith('hand.') or n.startswith('thumb.') or n.startswith('toe') or n in ('root',)
names = [b.name for b in arm.bones]; main = [n for n in names if is_main(n)]
old = {n: (np.array(arm.bones[n].head_local), np.array(arm.bones[n].tail_local), arm.bones[n].matrix_local.copy()) for n in names}
new = {}
for n in main: new[n] = (anchored(old[n][0]), anchored(old[n][1]))
def seg_map(s):
    """The turn-and-scale taking main bone s's rest segment to its shaped one: (R 3x3 scaled, old head, new head)."""
    h0, t0 = old[s][0], old[s][1]; h1, t1 = new[s]; u0 = t0 - h0; u1 = t1 - h1
    sc = np.linalg.norm(u1) / np.linalg.norm(u0); q = Vector(u0).rotation_difference(Vector(u1)).to_matrix()
    return np.array(q) * sc, h0, h1, np.array(q)
OWNER = {'ref_down': 'upper_arm', 'ref_out': 'upper_arm', 'ref_fwd': 'upper_arm', 'blade_ref': 'upper_arm', 'arm_tip': 'upper_arm',
         'arm_ring_probe': 'upper_arm', 'elbow_ref': 'forearm', 'knee_ref': 'shin', 'arm_probe': 'forearm'}
def owner(n, p):
    base, _, side = n.rpartition('.')
    if base in OWNER and OWNER[base] + '.' + side in new: return OWNER[base] + '.' + side
    best = None
    for s in main:
        h, t = old[s][0], old[s][1]; u = t - h; x = np.clip((p - h) @ u / (u @ u), 0, 1); d = np.linalg.norm(h + x * u - p)
        if best is None or d < best[0] - 1e-9: best = (d, s)
    return best[1]
mirror_was = arm.use_mirror_x; arm.use_mirror_x = False   # else setting each .R bone rewrites its .L one
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT'); eb = arm.edit_bones
conn = {b.name: b.use_connect for b in eb}
for b in eb: b.use_connect = False
for n in names:
    e = eb[n]; h0, t0, M0 = old[n]
    if n in new: h1, t1 = new[n]
    elif mode == 'stale': h1, t1 = anchored(h0), anchored(t0)
    else:
        S, oh, nh, Q = seg_map(owner(n, h0)); h1 = nh + S @ (h0 - oh); t1 = nh + S @ (t0 - oh)
    roll_axis = np.array(M0.to_3x3())[:, 2]
    e.head = Vector(h1); e.tail = Vector(t1)
    if n not in new and mode == 'refit': e.align_roll(Vector(Q @ roll_axis))
    else: e.align_roll(Vector(roll_axis))
for b in eb: b.use_connect = conn[b.name] and (b.parent is not None and (Vector(b.parent.tail) - Vector(b.head)).length < 1e-5)
bpy.ops.object.mode_set(mode='OBJECT'); arm.use_mirror_x = mirror_was
# the body: its rest is the key's shape, keys gone
for k in reversed(list(kb)): body.shape_key_remove(k)
inv = np.linalg.inv(bw); X = (B + D) @ inv[:3, :3].T + inv[:3, 3]
for v, x in zip(me.vertices, X): v.co = x.tolist()
def L(a_, b_, which):
    A = new if which else {n: (old[n][0], old[n][1]) for n in names}
    return float(np.linalg.norm(A[a_][0] - A[b_][0]))
W = {}
gi = {g.index: g.name for g in body.vertex_groups}
for v in me.vertices:
    for g in v.groups: W.setdefault(gi[g.group], []).append((v.index, g.weight))
def crease_r(side, joint, child, which):
    vs = [i for i, w in W.get(('elbow_crease.' if joint == 'forearm' else 'knee_crease.') + side, []) if w > 0.05]
    P = (B + D)[vs] if which else B[vs]; A = new if which else {n: (old[n][0], old[n][1]) for n in names}
    h = A[joint + '.' + side][0]; u = A[child + '.' + side][0] - h; u = u / np.linalg.norm(u); q = P - h
    return float(np.linalg.norm(q - np.outer(q @ u, u), axis=1).mean())
if mode == 'refit':
    for fc in rig.animation_data.drivers:
        m = re.search(r'\["([a-z_]+)\.(L|R)"\]', fc.data_path)
        if not m: continue
        side = m.group(2); ex = fc.driver.expression
        fa0, fa1 = L('forearm.' + side, 'hand.' + side, 0), L('forearm.' + side, 'hand.' + side, 1)
        sh0, sh1 = L('shin.' + side, 'foot.' + side, 0), L('shin.' + side, 'foot.' + side, 1)
        ua0, ua1 = L('upper_arm.' + side, 'forearm.' + side, 0), L('upper_arm.' + side, 'forearm.' + side, 1)
        pairs = ((4 * fa0 ** 2, 4 * fa1 ** 2), (4 * sh0 ** 2, 4 * sh1 ** 2), (ua0, ua1), (2 * ua0 ** 2, 2 * ua1 ** 2))
        def swap(q):
            x = float(q.group(0))
            for c0, c1 in pairs:
                if x > 1 and abs(x - c0) < 5e-4 * c0: return '%.6f' % c1
            return q.group(0)
        ex = re.sub(r'(?<![\w.])\d+\.\d+', swap, ex)
        if m.group(1) == 'elbow_crease':
            r = crease_r(side, 'forearm', 'hand', 1) / crease_r(side, 'forearm', 'hand', 0); ex = re.sub(r'gain\*([\d.]+)', lambda q: 'gain*%.4f' % (float(q.group(1)) * r), ex)
        if m.group(1) == 'knee_crease':
            r = crease_r(side, 'shin', 'foot', 1) / crease_r(side, 'shin', 'foot', 0); ex = re.sub(r'gain\*([\d.]+)', lambda q: 'gain*%.4f' % (float(q.group(1)) * r), ex)
        if ex != fc.driver.expression:
            if side == 'L': print('DRIVER', fc.data_path, fc.array_index, ex[:110])
            fc.driver.expression = ex
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('BAKED', key, mode, out)
