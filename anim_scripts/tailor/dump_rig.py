"""Writes what the tailor's painter needs from the rig, so it runs without Blender: each bone's rest line and frame, the
Body's rest mesh with its deform weights, and every loop of the loop library laid on the skin (both sides of a
mirrored one), all in Blender's world space (the rig's units, z up, the figure facing -y).

    blender -b Models/v2body.blend --python anim_scripts/tailor/dump_rig.py -- <out.npz>
"""
import bpy, sys, os, json
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'loop_garments'))
import common

out = sys.argv[sys.argv.index('--') + 1]
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)   # Models/unused is not in git, so a fresh clone has no folder
body = common.Body()
rig = body.rig
rig.data.pose_position = 'REST'
bpy.context.view_layer.update()
W = rig.matrix_world
names = [b.name for b in rig.data.bones]
heads = np.array([tuple(W @ b.head_local) for b in rig.data.bones])
tails = np.array([tuple(W @ b.tail_local) for b in rig.data.bones])
frames = np.array([np.array(W @ b.matrix_local) for b in rig.data.bones])
deform = np.array([b.use_deform for b in rig.data.bones])
co = np.array([tuple(c) for c in body.co])
tris = np.array(body.tris)
bi = {n: i for i, n in enumerate(names)}
wt = np.zeros((len(co), len(names)), np.float32)
for i in range(len(co)):
    for b, w in body.weights(i).items():
        wt[i, bi[b]] = w
loops = json.load(open(common.LOOPS_JSON))
laid = {}
for name, lp in loops.items():
    s, _ = common.lay_loop(body, lp)
    if lp.get('mirror'):
        laid[name + '.L'] = np.array([tuple(p) for p in s])
        s2, _ = common.lay_loop(body, lp, mirror=True)
        laid[name + '.R'] = np.array([tuple(p) for p in s2])
    else:
        laid[name] = np.array([tuple(p) for p in s])
np.savez_compressed(out, names=np.array(names), heads=heads, tails=tails, frames=frames, deform=deform, co=co,
                    tris=tris, weights=wt, cell=body.cell, loop_names=np.array(list(laid)),
                    **{'loop_' + k: v for k, v in laid.items()})
print('DUMPED %d bones, %d vertices, %d loops laid -> %s' % (len(names), len(co), len(laid), out))
