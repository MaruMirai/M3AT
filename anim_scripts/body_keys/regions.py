"""Fault counts by body region for each shape and mode against the basic body (run_eval.py's results).
python3 regions.py <work dir>"""
import sys, os, glob, numpy as np
work = sys.argv[1]; B = np.load(os.path.join(work, 'Basis_refit_faults.npz')); names = list(B['names']); dom = B['dom']
REG = [('elbow', ('elbow', 'forearm', 'arm_mid', 'fore_', 'arm_roll')), ('hand', ('hand', 'thumb', 'wrist')), ('shoulder', ('shoulder', 'upper_arm', 'arm_', 'blade', 'collar')),
       ('knee', ('knee', 'shin')), ('hip', ('thigh', 'hip')), ('foot', ('foot', 'toe', 'ankle')), ('trunk', ('spine', 'push', 'root', 'pelvis', 'breast', 'neck'))]
def region(n):
    for r, pre in REG:
        if any(p in n for p in pre): return r
    return 'other'
reg = np.array([region(names[d]) for d in dom]); rs = [r for r, _ in REG] + ['other']
def counts(F): b = F['flips'] | F['squash']; return [int(b[:, reg == r].sum()) for r in rs]
print('%-22s' % 'tri-poses folded/squashed' + ''.join('%9s' % r for r in rs))
print('%-22s' % 'Basis' + ''.join('%9d' % c for c in counts(B)))
for f in sorted(glob.glob(os.path.join(work, '*_faults.npz'))):
    k = os.path.basename(f)[:-11]
    if k == 'Basis_refit': continue
    c = counts(np.load(f)); print('%-22s' % k + ''.join('%9d' % x for x in c))
