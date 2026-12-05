"""Pictures for the forward fix: the rig as it was (the posed collar bone's turn added on top: stacking), the fix with
today's forward turn, and the fix with the forward turn starting sooner (blade.SOONER), posed by Blender
(forward_fix.py's file). Both arms posed alike for the reaches, so the chest stays put; then clip frames.
  python3 fwd_sheet.py   ->  previews/shoulder_rhythm/forward_{reach,clips}.png"""
from blade import *
from width import run
import sheet as S
F_ = 'v2body_shoulder_fwd.blend'; b = Body(os.path.join(RD, 'v2.npz')); bt = Body(os.path.join(RD, 'fwd.npz')); bones = clips()[4]
NOWP = ['lift_reach_gain=0', 'lift_blade_fwd_from=10', 'lift_blade_fwd_soft=40', 'lift_blade_fwd_most=90']
VARS = (('before: added on top, today\'s forward', ['lift_own=0'] + NOWP, Q), ('fix: own turn taken off, today\'s forward', NOWP, Q),
        ('fix, forward sooner', [], SOONER), ('lift off', [], None))
S.VIEW['top'] = ('shoulder.L', 9.0, [(-0.55, 0.1, -1), (-1, 0.35, -0.15)])
def go(name, N, R, centre):
    V = []; info = []
    for lab, props, q in VARS:
        X = run(F_, R, bones, *props, on=0 if q is None else 1); V.append((lab, X, bt.T))
        info.append(None if q is None else (pose(b, R, bones, 'B', q=q, own='lift_own=0' not in props)[1]))
    def note(k, i):
        if info[k] is None: return ''
        I = info[k]; return 'fwd: collar %.0f + blade %.0f   up %.0f' % (np.mean([I[s]['cf'][i] for s in 'LR']) if name == 'reach' else I['L']['cf'][i], np.mean([I[s]['bf'][i] for s in 'LR']) if name == 'reach' else I['L']['bf'][i], I['L']['cu'][i] + I['L']['bu'][i])
    S.sheet(os.path.join(OUTP, 'forward_%s.png' % name), [(N[i], 'top', i) for i in range(len(N))], V, centre, note, 230)
# reaches, both arms alike
a = unit(b.head['forearm.L'] - b.head['upper_arm.L']); M = np.diag([-1.0, 1, 1])
kids = {s: [i for i, n in enumerate(bones) if n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb') and n.split('.')[1] == s] for s in 'LR'}
N, R = [], []; r_ = np.radians
def add(n, d):
    d = unit(np.array(d, float)); c = np.cross(a, d); T = rot(c[None], np.array([np.degrees(np.arctan2(np.linalg.norm(c), a @ d))]))[0]
    Rp = np.repeat(np.eye(3)[None], len(bones), 0)
    for i in kids['L']: Rp[i] = T
    for i in kids['R']: Rp[i] = M @ T @ M
    N.append(n); R.append(Rp)
for e in (45, 60, 90, 120): add('forward %d' % e, [0.03, -np.sin(r_(e)), -np.cos(r_(e))])
for e in (60, 90): add('forward-across %d' % e, [-0.5 * np.sin(r_(e)), -0.866 * np.sin(r_(e)), -np.cos(r_(e))])
go('reach', N, np.array(R), lambda k, i: b.head['upper_arm.L'] + [-1.2, 0, 0])
# clip frames: where the stacking was worst, and where sooner adds most
Rc, ci, fi, names, _ = clips(); want = ['work_stir_crouch', 'work_crouch', 'work_tame_kneel', 'aim_rifle', 'nock_bow', 'eat_sit', 'work_scythe~2', 'walk']
idx = []
for n in want:
    m = np.where(ci == names.index(n))[0]; Rm = Rc[m].astype(float); _, of = collar_lift(b, Rm, bones, 'L')
    s0 = pose(b, Rm, bones, 'B', q=Q, own=False)[1]['L']; s1 = pose(b, Rm, bones, 'B', q=SOONER)[1]['L']
    score = (np.maximum(of, 0) + s0['cf'] + s0['bf']) if n.startswith('work_') and n != 'work_scythe~2' else (s1['cf'] + s1['bf'])
    idx.append(m[score.argmax()])
Rk = Rc[idx].astype(float); p0 = Pose(b, Rk, bones)
go('clips', ['%s @%d' % (names[ci[k]], fi[k]) for k in idx], Rk, lambda k, i: p0.x['upper_arm.L'][i])
