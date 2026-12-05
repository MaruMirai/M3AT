"""The merged file against its source over the lab's battery (hips, waist, trunk, wrists, ...): the taken vertices must
move as in the source, the rest as in the target. Blender poses all three.  python3 check_merge.py <target> <source> <merged> <taken.json>"""
import sys, os, json, subprocess, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../shoulder_rhythm'))
a = sys.argv[1:]; sys.argv = sys.argv[:1]
from blade import *
from width import run
tgt, src, mrg, tk = a; tk = {int(k): v for k, v in json.load(open(tk)).items()}
b = body(); names, R, base = battery(b)
Xt, Xs, Xm = (run(os.path.abspath(f), R, base, on=0) for f in (tgt, src, mrg))
i = np.array(sorted(tk)); j = np.array([tk[k] for k in i]); rest = np.setdiff1d(np.arange(Xm.shape[1]), i)
e1 = np.linalg.norm(Xm[:, i] - Xs[:, j], axis=2); e2 = np.linalg.norm(Xm[:, rest] - Xt[:, rest], axis=2)
print('taken vertices against the source: worst %.5f; the rest against the target: worst %.5f' % (e1.max(), e2.max()))
for n, x, y in zip(names, e1.max(1), e2.max(1)):
    if x > 1e-3 or y > 1e-3: print('  %-24s taken %.3f  rest %.3f' % (n, x, y))
np.savez(os.path.join(tempfile.gettempdir(), 'merge_check.npz'), Xt=Xt, Xs=Xs, Xm=Xm, names=names)
