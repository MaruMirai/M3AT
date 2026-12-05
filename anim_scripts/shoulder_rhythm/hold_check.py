"""The holding bones under the lift: (1) with the lift off, through arm_aim, against their own file posed directly (do
they still read the arm's swing and roll?); (2) clip frames in order, for jumps of the shoulder's skin the plain hold file doesn't have."""
from blade import *
import subprocess, tempfile
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'; U = os.path.join(ROOT, 'Models/unused/')
def run(f, R, bones, on, *props):
    i, o = tempfile.mktemp(suffix='.npz'), tempfile.mktemp(suffix='.npz'); np.savez(i, R=R, bones=np.array(bones))
    r = subprocess.run([BL, '-b', U + f, '--python', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pose_frames.py'), '--', i, o, str(on), *props], capture_output=True, text=True)
    assert 'DUMPED' in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]; return np.load(o)['X']
W = (sys.argv[1:] or ['hold4'])[0]; SAME = W not in ('hold3', 'hold4'); H, FA, FB = 'v2body_shoulderring_%s.blend' % (W if SAME else 'hold2'), 'v2body_shoulder_rhythm_%s_A.blend' % W, 'v2body_shoulder_rhythm_%s_B.blend' % W
if W == 'hold4': FA = FB   # B only from here on (A can't keep the limit without a shrug)
D = np.load(os.path.join(SD, 'demo_poses.npz')); R, bones, names = D['R'], list(D['bones']), list(D['names']); X0 = run(H, R, bones, 0)
if not SAME:   # hold3's ring is set differently from the hold file's, so its own with the lift off stands for it
    H = FB; X0 = run(H, R, bones, 0)
for f in (FA, FB):
    e = np.linalg.norm(run(f, R, bones, 0) - X0, axis=2).max(1); print(f, 'lift off against the hold file: worst %.5f' % e.max(), [(str(n), round(float(x), 3)) for n, x in zip(names, e) if x > 1e-3])
b = Body(os.path.join(RD, 'ring70.npz')); near = np.linalg.norm(b.V - b.head['upper_arm.L'], axis=1) < 2.2; near |= np.linalg.norm(b.V - b.head['upper_arm.R'], axis=1) < 2.2
RC, ci, fi, cn, cb = clips()
pick = ['work_axe', 'melee_down_butt_heavy', 'melee_fist_R', 'melee_jab_heavy', 'aim_rifle', 'dress_over', 'duck_L', 'throw_R', 'work_drum', 'jump~3']
idx = np.concatenate([np.where(ci == cn.index(n))[0] for n in pick if n in cn]); Rk = RC[idx].astype(float); c = ci[idx]
Y = {'hold': run(H, Rk, cb, 0), 'A': run(FA, Rk, cb, 1), 'B': run(FB, Rk, cb, 1)}; same = c[1:] == c[:-1]
st = {k: np.linalg.norm(np.diff(v[:, near], axis=0), axis=2).max(1) * same for k, v in Y.items()}
print('clip frames', len(idx))
for n in pick:
    if n not in cn: continue
    m = np.append(c[1:] == cn.index(n), False)[:len(same)] & same
    if m.any(): print('%-24s biggest step of the skin near the shoulder: hold %.2f, A %.2f, B %.2f; most a step grows over hold: A %+.2f, B %+.2f' % (n, *(st[k][m].max() for k in st), (st['A'] - st['hold'])[m].max(), (st['B'] - st['hold'])[m].max()))

# (3) the cap (the skin over the joint: within 1.3 units of it and above it) in the test poses, where the chest doesn't
# turn: how far it moves from rest, and how much of that is the blade's forward turn (lift_blade_fwd 0 against 0.5)
J = b.head['upper_arm.L']; cap = (np.linalg.norm(b.V - J, axis=1) < 1.3) & (b.V[:, 2] > J[2] + 0.1); print('cap vertices', int(cap.sum()))
k = [names.index(n) for n in ('forward 90', 'forward 120', 'across 90 (60 past forward)')]; mv = lambda X: np.linalg.norm(X[:, cap] - b.V[cap], axis=2).max(1)
Z = {'ring alone': X0[k]}
for v, f in (('A', FA), ('B', FB)):
    for g in ('0', '0.5'): Z[v + ' fwd ' + g] = run(f, R[k], bones, 1, 'lift_blade_fwd=' + g)
# the most any vertex moves can be one of the ring's, which A's blade doesn't carry, so: the forward turn's own effect, vertex by vertex
bl = split(b)[1][:, -2] > 0.05; ringv = np.zeros(len(b.V), bool); ringv[np.load(os.path.join(RD, 'ring_verts.npy'))] = True
for v in 'AB':
    e = np.linalg.norm(Z[v + ' fwd 0.5'] - Z[v + ' fwd 0'], axis=2)
    for lab, m in (('cap, ring', cap & ringv), ('cap, the rest', cap & ~ringv), ('all the blade\'s skin off the ring', bl & ~ringv)):
        if m.any(): print('%s: the forward turn moves %-33s (%2d vertices) by at most: forward 90 %.2f, forward 120 %.2f, across %.2f' % ((v, lab, m.sum()) + tuple(e[:, m].max(1))))
for n, X in Z.items(): print('%-12s most the cap moves: forward 90 %.2f, forward 120 %.2f, across %.2f' % ((n,) + tuple(mv(X))))
