"""The lift with shoulder_ring's holding bones (v2body_shoulderring_hold.blend), as Blender poses them (the lab doesn't
know those bones): the hold file alone, then with versions A and B. Basic body.  python3 hold_sheet.py [hold|hold2]"""
from blade import *
import sheet as S, subprocess, tempfile
W = (sys.argv[1:] or ['hold2'])[0]; D = np.load(os.path.join(SD, 'demo_poses.npz')); R, names, bones, nt = D['R'], list(D['names']), list(D['bones']), int(D['ntest'])
def dump(v, on):
    t = tempfile.mktemp(suffix='.npz')
    o = subprocess.run([S.BL, '-b', os.path.join(ROOT, 'Models/unused/v2body_shoulder_rhythm_%s_%s.blend' % (W, v)), '--python', os.path.join(HERE, '../shoulder_lift/blend_dump.py'), '--', t, str(on), 'twice'], capture_output=True, text=True)
    assert 'DUMPED' in o.stdout, o.stdout[-1500:] + o.stderr[-1500:]
    print(v, on, 'cycle warnings:', (o.stdout + o.stderr).lower().count('cycle detected')); return np.load(t)['X']
b = Body(os.path.join(RD, 'ring70.npz')); P = pose(b, R, bones, 'plain')[0]
off, A, B = dump('A', 0), dump('A', 1), dump('B', 1)
print('lift off, A and B files apart by %.5f; rest moved: A %.5f B %.5f' % (np.abs(off - dump('B', 0)).max(), np.abs(A[0] - off[0]).max(), np.abs(B[0] - off[0]).max()))
for k, i in (('A', A), ('B', B)): print(k, 'volume off rest, %, per pose:', {str(names[j]): round(100 * float(volume(i[j], b.T) / volume(b.V, b.T) - 1), 2) for j in (4, 5, 8, 13)}) if 'volume' in globals() else None
S.VIEW['arm1'] = ('shoulder.L', 12.0, [(0, 1, -0.05), (-1, 0.15, -0.05)])
rows = [(names[i], 'arm1', i) for i in (1, 4, 5, 6, 7, 8, 12, 13, 14, 15)]
S.sheet(os.path.join(OUTP, W + '.png'), rows, [('hold bones, no lift', off, b.T), ('hold + A', A, b.T), ('hold + B', B, b.T)], S.centre_of(P), None, 300)
