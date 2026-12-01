"""Sheets on either mesh: the plain body, the current lift (lift.py), and the new one, versions A and B.
  python3 sheets.py <v2|ring70> [shape ...]"""
from blade import *
import sheet as S
S.VIEW['arm1'] = ('shoulder.L', 15.0, [(0, 1, -0.05), (-1, 0.15, -0.05)]); S.VIEW['back1'] = ('shoulder.L', 15.0, [(0.3, -1, -0.1), (-0.7, 0.7, -0.1)])
mesh = sys.argv[1]; D = np.load(os.path.join(SD, 'demo_poses.npz')); R, names, bones, nt = D['R'], list(D['names']), list(D['bones']), int(D['ntest'])
b0 = Body(os.path.join(RD, mesh + '.npz'))
for shape in sys.argv[2:] or ['basic']:
    b = b0 if shape == 'basic' else in_shape(b0, shape); Rl, li = lift(b, R, bones)
    P0, i0 = pose(b, R, bones, 'plain'); Pl, _ = pose(b, Rl, bones, 'plain'); PA, iA = pose(b, R, bones, 'A'); PB, iB = pose(b, R, bones, 'B')
    V = [(n, skin(b, p), b.T) for n, p in (('plain', P0), ('current lift (excess past 120)', Pl), ('A: blade turns skin only', PA), ('B: the arm rides the blade', PB))]
    J = {0: P0.x['upper_arm.L'], 1: Pl.x['upper_arm.L'], 2: iA['L']['joint'], 3: iB['L']['joint']}
    def note(k, i):
        rise = (J[k][i] - J[0][i])[2]
        if k == 0: return 'raise %.0f' % i0['L']['e'][i]
        if k == 1: return 'collar %.0f, joint %.0f, rises %.2f' % (li['L']['up'][i], li['L']['e'][i] - li['L']['up'][i], rise)
        I = (iA, iB)[k - 2]['L']; return 'collar %.0f + blade %.0f (fwd %.0f), joint %.0f, rises %.2f' % (I['cu'][i], I['bu'][i], I['bf'][i], I['gh'][i], rise)
    S.sheet(os.path.join(OUTP, 'tests_%s_%s.png' % (mesh, shape)), [(names[i], 'arm1', i) for i in range(1, nt)], V, S.centre_of(P0), note, 220)
