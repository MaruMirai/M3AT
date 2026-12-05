"""Each built .blend posed by Blender against blade.py in numpy, on demo_poses.npz, with the lift off and on.
  python3 check_blend.py <v2|ring70> <A|B>"""
from blade import *
import subprocess, tempfile
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'; m, v = sys.argv[1:]
b = Body(os.path.join(RD, m + '.npz')); D = np.load(os.path.join(SD, 'demo_poses.npz')); R, bones = D['R'], list(D['bones'])
for on in (0, 1):
    t = tempfile.mktemp(suffix='.npz')
    o = subprocess.run([BL, '-b', os.path.join(ROOT, 'Models/unused/v2body_shoulder_rhythm_%s_%s.blend' % (m, v)), '--python', os.path.join(HERE, '../shoulder_lift/blend_dump.py'), '--', t, str(on), 'twice'], capture_output=True, text=True)
    assert 'DUMPED' in o.stdout, o.stdout[-1500:] + o.stderr[-1500:]
    err = np.linalg.norm(np.load(t)['X'] - skin(b, pose(b, R, bones, v if on else 'plain', own=False)[0]), axis=2).max(1)
    print(m, v, 'lift', on, 'worst vertex: %.5f' % err.max(), [(str(n), round(float(e), 4)) for n, e in zip(D['names'], err) if e > 1e-3])
