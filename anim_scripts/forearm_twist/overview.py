"""The before and after picture for Maru: clip frames with the arm alone in view, the old body and the final one."""
from common import *
b0, b1 = Body(os.path.join(FD, 'v2.npz')), Body(os.path.join(FD, 'final.npz')); A, B = np.load(FD + '/all_v2.npz'), np.load(FD + '/all_final.npz'); cn = [str(x) for x in A['clips']]; kn = list(A['bones'])
rows = []
for f in ['aim_rifle:0:L', 'drafted_rifle:12:L', 'toss:13:R', 'eat_sit:13:R', 'carry_item:2:L', 'melee_jab_rifle:8:L', 'work_axe:0:L', 'work_pickaxe:0:R', 'spoon_little_L:25:L']:
    c, fr, s = f.split(':'); i = np.where((A['clip'] == cn.index(c)) & (A['frame'] == int(fr)))[0][0]; sg = 1 if s == 'L' else -1; K = A['K'][i].astype(float)
    ctr = K[kn.index('forearm.' + s)] @ np.append(.6 * b0.head['forearm.' + s] + .4 * b0.head['hand.' + s], 1); R = K[kn.index('spine.002'), :, :3] @ np.diag([sg, 1, 1.0]); cells = []
    for b, X in ((b0, A['X'][i]), (b1, B['X'][i])): cells.append((X, b.T[(sg * b.V[b.T][:, :, 0]).min(1) > 2.35], ctr, R))
    rows.append((f, cells))
shots('overview.png', rows, ['before (v2body.blend)', 'after (v2body_articulation.blend)'], [(-.25, 1, -.15), (-1, .1, -.1), (-.4, -1, -.2), (.1, .3, -1)], 6, 210)
