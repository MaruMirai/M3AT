"""forward_fix.py's rig against blade.py: the driven turns over clip frames (the collar bone's own turn among them), each
setting.  python3 fwd_check.py [file.blend]"""
from blade import *
import subprocess, tempfile
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'; f = os.path.join(ROOT, sys.argv[1] if len(sys.argv) > 1 else 'Models/unused/v2body_shoulder_fwd.blend')
b = Body(os.path.join(RD, 'v2.npz')); R, ci, fi, names, bones = clips()
pick = [k for k, n in enumerate(names) if n in ('work_stir_crouch', 'work_crouch', 'work_tame_kneel', 'lovin_R~2', 'work_tend', 'aim_rifle', 'nock_bow', 'melee_jab_heavy', 'die~5', 'work_scythe~2', 'walk', 'melee_down_butt_heavy')]
idx = np.concatenate([np.where(ci == k)[0][::3] for k in pick]); Rk = R[idx].astype(float)
for label, props, q, own in (('sooner, own off', ['lift_own=0'], SOONER, False), ('sooner, own on', [], SOONER, True),
                             ('now, own on', ['lift_reach_gain=0', 'lift_blade_fwd_from=10', 'lift_blade_fwd_soft=40', 'lift_blade_fwd_most=90'], Q, True)):
    i, o = tempfile.mktemp(suffix='.npz'), tempfile.mktemp(suffix='.npz'); np.savez(i, R=Rk, bones=np.array(bones))
    r = subprocess.run([BL, '-b', f, '--python', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fwd_dump.py'), '--', i, o] + props, capture_output=True, text=True)
    assert 'DUMPED' in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
    if 'cycle' in r.stdout.lower(): print('  DEPENDENCY CYCLE')
    A = np.load(o)['A']; worst = []
    for si, s in enumerate('LR'):
        cu, cf, bu, bf, e = angles(b, Rk, bones, s, q, own)
        want = np.stack([cu, cf, cu + bu, cf + bf], 1); got = A[:, 6 * si:6 * si + 4]; err = np.abs(got - want).max(1); worst.append(err)
        if own: ou, of = collar_lift(b, Rk, bones, s); oe = np.abs(A[:, 6 * si + 4:6 * si + 6] - np.stack([ou, of], 1)).max()
        else: oe = 0
        print('%-16s %s: %d frames, worst turn off by %.3f degrees (%s), own measure off by %.3f' % (label, s, len(idx), err.max(), names[ci[idx[err.argmax()]]], oe))
