"""Compares pose_check.py's random hand-made poses with lift.py."""
from lift import *
import subprocess, tempfile
t = tempfile.mktemp(suffix='.npz'); f = os.path.join(ROOT, 'Models/unused/v2body_shoulder_lift.blend')
o = subprocess.run(['/home/t/Programs/blender-5.2.3-linux-x64/blender', '-b', f, '--python', os.path.join(HERE, 'pose_check.py'), '--', t], capture_output=True, text=True); assert 'POSED' in o.stdout, o.stdout[-1500:] + o.stderr[-1500:]
d = np.load(t); R, bones = d['R'], list(d['names']); b = body(); ix = {n: k for k, n in enumerate(bones)}
plain = R.copy()
for s in 'LR': plain[:, ix['shoulder.' + s]] = R[:, ix['spine.003']]   # the collar bone as posed by hand: unturned on the chest
for label, k, p in (('default settings', slice(0, 40), P), ('five settings changed', slice(40, 60), dict(P, UP_GAIN=0.6, UP_FROM=80.0, UP_MOST=50.0, FWD_GAIN=0.5, BACK_FROM=10.0))):
    L, i = lift(b, plain[k], bones, p); e = [np.degrees(np.linalg.norm(L[:, ix['shoulder.' + s]] - R[k][:, ix['shoulder.' + s]], axis=(1, 2)) / np.sqrt(2)) for s in 'LR']
    print('%s: %d poses a side, collar up to %.1f degrees up, %.1f..%.1f forward; the .blend off by at most %.4f degrees' % (label, len(L), max(i[s]['up'].max() for s in 'LR'), min(i[s]['fwd'].min() for s in 'LR'), max(i[s]['fwd'].max() for s in 'LR'), max(x.max() for x in e)))
