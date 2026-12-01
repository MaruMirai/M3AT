"""Compares the .blend's live lift (blend_dump.py) with lift.py's in numpy, posed by the lab, on demo_poses.npz."""
from lift import *
import subprocess, tempfile
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'; f = os.path.join(ROOT, 'Models/unused/v2body_shoulder_lift.blend')
b = body(); D = np.load(os.path.join(SD, 'demo_poses.npz')); R = D['R']; bones = list(D['bones'])
dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]
for on in (0, 1):
    for twice in ((), ('twice',)) if on else ((),):
        t = tempfile.mktemp(suffix='.npz')
        o = subprocess.run([BL, '-b', f, '--python', os.path.join(HERE, 'blend_dump.py'), '--', t, str(on)] + list(twice), capture_output=True, text=True); assert 'DUMPED' in o.stdout, o.stdout[-1500:] + o.stderr[-1500:]
        Xb = np.load(t)['X']
        Rl = lift(b, R, bones, own=False)[0] if on else R   # as the .blend: on top of the clip's own
        Xn = lbs(b.V, W, *Pose(b, Rl, bones).arrays(dn))
        err = np.linalg.norm(Xb - Xn, axis=2).max(1)
        print('lift %d%s: the .blend against numpy, worst vertex per pose: max %.5f, mean %.5f' % (on, ' (evaluated twice)' if twice else '', err.max(), err.mean()))
        if err.max() > 1e-3: print('   ', [(n, round(float(e), 4)) for n, e in zip(D['names'], err)])
