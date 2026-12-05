"""Blender: keeps a shape key from drawing the thumb out into a spike. For each key named, the thumb's moves keep their
part across the thumb's line (its swelling) but take their part along it from how the key moves the palm round the
thumb's root (a fitted affine map), so the thumb grows as the hand does. Ring vertices shared with the hand get it by their
thumb weight. Done on the -x side and mirrored with x turned round (mirror_keys_fix.py's rule).
Fat drew the thumb to 2.0 times its length against the palm's 1.44; Hands_Pig 1.43 against 1.06.
    blender -b <in.blend> --python thumb_keys_fix.py -- <out.blend> <key> [key ...]"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; out, keys = a[0], a[1:]
body = bpy.data.objects['Body']; me = body.data; kb = me.shape_keys.key_blocks
B = np.array([v.co for v in me.vertices]); gi = {g.name: g.index for g in body.vertex_groups}
def wt(name):
    w = np.zeros(len(B))
    for v in me.vertices:
        for g in v.groups:
            if g.group == gi[name]: w[v.index] = g.weight
    return w
th, hd = wt('thumb.R'), wt('hand.R')
tv = np.where(th > 0.01)[0]; full = np.where(th > 0.9)[0]; ring = np.where((th > 0.2) & (th < 0.9))[0]
r0 = B[ring].mean(0); tip = full[np.argmax(np.linalg.norm(B[full] - r0, axis=1))]; u = B[tip] - r0; u /= np.linalg.norm(u)
palm = np.where((hd > 0.6) & (th < 0.01) & (np.linalg.norm(B - r0, axis=1) < 1.2))[0]
print('thumb', len(tv), 'palm', len(palm))
M = np.linalg.norm((B * [-1, 1, 1])[:, None] - B[None], axis=2); mir = M.argmin(1)
for k in keys:
    K = np.array([p.co for p in kb[k].data]); D = K - B
    A, *_ = np.linalg.lstsq(np.c_[B[palm], np.ones(len(palm))], D[palm], rcond=None)
    Daff = np.c_[B[tv], np.ones(len(tv))] @ A
    along = ((D[tv] - Daff) @ u)[:, None] * u
    D[tv] = D[tv] - th[tv][:, None] * along
    D[mir[tv]] = D[tv] * [-1, 1, 1]
    for i in np.concatenate([tv, mir[tv]]): kb[k].data[int(i)].co = (B[i] + D[i]).tolist()
    L0 = np.linalg.norm(B[tip] - r0); L1 = np.linalg.norm(B[tip] + D[tip] - (B[ring] + D[ring]).mean(0))
    print('%-12s thumb now %.2f times its length' % (k, L1 / L0))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
