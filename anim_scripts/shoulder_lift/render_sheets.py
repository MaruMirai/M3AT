"""Comparison sheets: the plain body, task 2's collar bone version (rhythm.py: 0.3 of the arm's rise, the wrist kept,
so the elbow bends) and this shoulder lift, on the basic body, Hulk, Fat and Female, for the test raises and the clip
frames of demo_poses.npz. Two views a pose: from the front and from the figure's left.  python3 render_sheets.py [shape ...]"""
from lift import *
import sheet as S, rhythm
b0 = body(); Hd = np.load(os.path.join(SD, 'head.npz')); D = np.load(os.path.join(SD, 'demo_poses.npz'))
R, names, bones, ntest = D['R'], list(D['names']), list(D['bones']), int(D['ntest'])
S.VIEW['arm1'] = ('upper_arm.L', 21.0, [(0, 1, -0.05), (-1, 0.15, -0.05)])
S.VIEW['arms'] = ('spine.003', 21.0, [(0, 1, -0.05), (-0.75, 0.65, -0.05)])
HEAD = '--head' in sys.argv; sys.argv = [x for x in sys.argv if x != '--head']   # the big head hides a raised arm, so it is left out unless asked
def posed(b, RR):
    dn = [x for x, d in zip(b.bones, b.deform) if d]; p = Pose(b, RR, bones)
    q, t = p.arrays(dn); W = b.W[:, [b.bi[x] for x in dn]]; Wh = Hd['W'][:, [list(Hd['bones']).index(x) for x in dn]]
    Wh = Wh / Wh.sum(1, keepdims=True)
    if not HEAD: return lbs(b.V, W, q, t), p
    return np.concatenate([lbs(b.V, W, q, t), lbs(Hd['V'] + getattr(b, 'head_move', 0), Wh, q, t)], 1), p
T = np.concatenate([b0.T, Hd['T'] + len(b0.V)]) if HEAD else b0.T
for shape in (sys.argv[1:] or ['basic', 'Hulk', 'Fat', 'Female']):
    b = b0 if shape == 'basic' else shaped(b0, shape)
    if shape != 'basic':   # the head rides its bone: moved as the neck's joint moves in the shape
        b.head_move = b.head['spine.006'] - b0.head['spine.006']
    X0, p0 = posed(b, R)
    R2, i2 = rhythm.lift(b, R, bones); X2, _ = posed(b, R2)
    R3, i3 = lift(b, R, bones); X3, _ = posed(b, R3)
    def note(k, i):
        if k == 0: return 'arm L %.0f / R %.0f degrees up' % (i3['L']['e'][i], i3['R']['e'][i])
        if k == 1: return 'collar +%.0f; elbow moved %.2f' % (max(i2['L']['lift'][i], i2['R']['lift'][i]), max(i2['L']['elbow'][i], i2['R']['elbow'][i]))
        ii = i3
        s = 'L' if np.linalg.norm(i3['L']['drift'][i]) >= np.linalg.norm(i3['R']['drift'][i]) else 'R'
        return 'up %.0f fwd %+.0f; hand moved %.2f' % (ii[s]['up'][i], ii[s]['fwd'][i], np.linalg.norm(ii[s]['drift'][i]))
    V = [('plain (the clip as it is)', X0, T), ("task 2: collar 0.3, wrist kept", X2, T), ('shoulder lift (arm keeps its aim)', X3, T)]
    tests = [(n, 'arms' if n.startswith('both') else 'arm1', i) for i, n in enumerate(names[:ntest]) if n != 'rest']
    clipr = [(n, 'arms', i) for i, n in enumerate(names) if i >= ntest]
    S.sheet(os.path.join(PREV, 'tests_%s%s.png' % (shape, '_head' if HEAD else '')), tests, V, S.centre_of(p0), note, 230)
    S.sheet(os.path.join(PREV, 'clips_%s%s.png' % (shape, '_head' if HEAD else '')), clipr, V, S.centre_of(p0), note, 230)
