"""The worst clip frames of a region (scan.py's score), one a clip family, for one or more posed bodies: python3 region_sheet.py <region> <joint bone> <scale> <dump,all[,label]>..."""
from scan import *
reg_, bone, scale = sys.argv[1:4]; fs = [a.split(',') for a in sys.argv[4:]]
b = Body(os.path.join(FD, fs[-1][0])); A = np.load(os.path.join(FD, fs[-1][1])); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; kn = list(A['bones']); reg = regions(b); ids = np.arange(0, len(ci), 2)
(fold, L, sp, ar), E, pairs = measures(b, A['X'][ids]); rows = []; seen = set()
side = np.where(b.V[:, 0] > 0, 'L', 'R'); best = []
for sd in 'LR':
    fe = (reg[b.T[pairs[:, 0], 0]] == reg_) & (side[b.T[pairs[:, 0], 0]] == sd); v = (reg == reg_) & (side == sd); e = (reg[E[:, 0]] == reg_) & (side[E[:, 0]] == sd)
    if bone + '.L' not in kn and sd == 'R': break
    if bone + '.L' not in kn: fe, v, e = reg[b.T[pairs[:, 0], 0]] == reg_, reg == reg_, reg[E[:, 0]] == reg_
    sc = fold[:, fe].sum(1) + 2 * np.clip(np.sort(sp[:, v], 1)[:, -3:].mean(1) - .5, 0, 9) + np.clip(np.sort(L[:, e], 1)[:, -3:].mean(1) - 1.8, 0, 9); best += [(sc[k], k, sd) for k in np.argsort(-sc)[:1500]]
for sc, k, sd in sorted(best, reverse=True):
    n = cn[ci[ids[k]]]; fam = '_'.join(n.replace('~', '_').split('_')[:2])
    if fam in seen: continue
    seen.add(fam); rows.append('%s:%d:%s' % (n, fr[ids[k]], sd)); print(round(float(sc), 1), rows[-1])
    if len(rows) == 9: break
subprocess.run([sys.executable, os.path.join(HERE, 'joint_sheet.py'), 'region_%s.png' % reg_, bone, scale] + [','.join(f) for f in fs] + ['--'] + rows)
