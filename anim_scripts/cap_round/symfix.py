"""Blender: makes the Body mirror exact again. The -x half (the figure's right) takes the +x half's places and Hulk moves
(the 2026-12-02 19:05 hand restore brought back stray right-side places at the front of the shoulder, the upper arm and
the elbow; the left still matches Maru's 19:04 file, which was exact). Every other key's moves, and every vertex weight, are
made the mean of the two sides (Pregnant was 0.013 off, one shin weight 0.012). Vertices pair by mirrored place (checked
one-to-one and with matching neighbours).
    blender -b <in.blend> --python symfix.py -- <out.blend>"""
import bpy, sys, re, numpy as np
out = sys.argv[sys.argv.index('--') + 1]
for o in bpy.data.objects:
    if o.mode != 'OBJECT': bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
body = bpy.data.objects['Body']; me = body.data; kb = me.shape_keys.key_blocks
B = np.array([v.co[:] for v in me.vertices]); N = len(B)
mir = np.linalg.norm((B * [-1, 1, 1])[:, None] - B[None], axis=2).argmin(1)
adj = [set() for _ in range(N)]
for e in me.edges: a, b = e.vertices; adj[a].add(b); adj[b].add(a)
assert all(mir[mir] == np.arange(N)) and all({mir[j] for j in adj[i]} == adj[mir[i]] for i in range(N)), 'no clean pairing'
L = np.where(B[:, 0] > 1e-5)[0]; C = np.where(np.abs(B[:, 0]) <= 1e-5)[0]; R = mir[L]
F = [-1, 1, 1]
K = {k.name: np.array([p.co[:] for p in k.data]) - B for k in kb[1:]}
B2 = B.copy(); B2[R] = B[L] * F; B2[C, 0] = 0
print('basis moved', len(np.where(np.linalg.norm(B2 - B, axis=1) > 1e-5)[0]), 'max %.4f' % np.linalg.norm(B2 - B, axis=1).max())
for k in kb:
    if k.name == kb[0].name: D = None
    else:
        D = K[k.name].copy()
        if k.name == 'Hulk': D[R] = D[L] * F
        else: m = (D[L] + D[R] * F) / 2; D[L] = m; D[R] = m * F
        D[C, 0] = 0
        print(k.name, 'changed max %.4f' % np.linalg.norm(D - K[k.name], axis=1).max())
    P = B2 if D is None else B2 + D
    k.data.foreach_set('co', P.ravel().astype(np.float32))
me.vertices.foreach_set('co', B2.ravel().astype(np.float32))
SIDE = re.compile(r'(?<=[._])([LR])(?=$|[._])'); flip = lambda n: SIDE.sub(lambda m: {'L': 'R', 'R': 'L'}[m.group(1)], n)
gn = [g.name for g in body.vertex_groups]; W = np.zeros((N, len(gn)))
for v in me.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
perm = [gn.index(flip(n)) for n in gn]
W2 = (W + W[mir][:, perm]) / 2; ch = np.where(np.abs(W2 - W).max(1) > 1e-6)[0]; print('weights changed on', list(ch))
for i in ch:
    for k, g in enumerate(body.vertex_groups):
        if W2[i, k] > 0: g.add([int(i)], float(W2[i, k]), 'REPLACE')
        elif W[i, k] > 0: g.remove([int(i)])
me.update()
B3 = np.array([v.co[:] for v in me.vertices]); print('basis asym now %.6f' % np.linalg.norm(B3 - B3[mir] * F, axis=1).max())
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
