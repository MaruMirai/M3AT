"""Blender: puts back every body shape key's moves on the +x half (the figure's left) as the mirror image of the -x half's,
with x turned round. Maru's hand-rebuilt thumb (2026-12-02) went through a Symmetrize that copied each key's moves across
without turning their x, so on the left Fat, Hulk, Babylimbs and the rest pushed sideways the wrong way (up to 3.6 cells).
Centre vertices (|x| < 1e-5) keep their y and z moves and get no x move. Mesh, weights, bones and the -x half untouched.
    blender -b <in.blend> --python mirror_keys_fix.py -- <out.blend>"""
import bpy, sys, numpy as np
out = sys.argv[sys.argv.index('--') + 1]
body = bpy.data.objects['Body']; me = body.data; kb = me.shape_keys.key_blocks
B = np.array([v.co for v in me.vertices])
M = np.linalg.norm((B * [-1, 1, 1])[:, None] - B[None], axis=2); mir = M.argmin(1)
assert M.min(1).max() < 1e-4, 'the basis is not symmetric'
P = np.where(B[:, 0] > 1e-5)[0]; C = np.where(np.abs(B[:, 0]) <= 1e-5)[0]
for k in kb[1:]:
    K = np.array([p.co for p in k.data]); D = K - B; before = np.linalg.norm(D[P] - D[mir[P]] * [-1, 1, 1], axis=1).max()
    D[P] = D[mir[P]] * [-1, 1, 1]; D[C, 0] = 0
    for i in np.concatenate([P, C]): k.data[int(i)].co = (B[i] + D[i]).tolist()
    print('%-16s left side was off by up to %.3f' % (k.name, before))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
