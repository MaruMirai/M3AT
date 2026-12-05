"""Pictures of the clip poses where a body shape folds the most skin beyond what the basic body folds there: the basic
body, the shape with the rig's numbers as they are (stale) and refitted, side by side, looking at the worst place.
python3 worst_sheet.py <work dir> <step> <key> [n] [region]"""
import sys, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(HERE, '../forearm_twist')); from common import shots; import pose_all
work, step, key = sys.argv[1], int(sys.argv[2]), sys.argv[3]; n = int(sys.argv[4]) if len(sys.argv) > 4 else 6
region = sys.argv[5] if len(sys.argv) > 5 else None; scale = float(sys.argv[6]) if len(sys.argv) > 6 else 9
C = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R = C['R'][::step]; bones = list(C['bones'])
clip = C['clip'][::step]; frame = C['frame'][::step]; cn = [str(x) for x in C['names']]
F = {m: np.load(os.path.join(work, '%s_%s_faults.npz' % (k, m))) for k, m in (('Basis', 'refit'), (key, 'stale'), (key, 'refit')) for m in [m]}
F = {'basis': np.load(os.path.join(work, 'Basis_refit_faults.npz')), 'stale': np.load(os.path.join(work, '%s_stale_faults.npz' % key)), 'refit': np.load(os.path.join(work, '%s_refit_faults.npz' % key))}
names = list(F['basis']['names']); dom = F['basis']['dom']
sel = np.ones(len(dom), bool) if region is None else np.array([region in names[d] for d in dom])
bad = lambda f: (f['flips'] | f['squash'])[:, sel]
extra = np.maximum(bad(F['stale']).sum(1), bad(F['refit']).sum(1)) - bad(F['basis']).sum(1)
pick = []
for i in np.argsort(-extra):
    if extra[i] <= 0 or len(pick) >= n: break
    if all(clip[i] != clip[j] for j in pick): pick.append(i)
files = {'basis': os.path.join(work, 'Basis_refit.blend'), 'stale': os.path.join(work, '%s_stale.blend' % key), 'refit': os.path.join(work, '%s_refit.blend' % key)}
dumps = {m: np.load(os.path.join(work, ('Basis_refit' if m == 'basis' else '%s_%s' % (key, m)) + '_dump.npz')) for m in files}
X = {m: pose_all.run(files[m], R[pick], bones, jobs=2)[0] for m in files}
rows = []
for r, i in enumerate(pick):
    b = bad(F['stale'])[i] | bad(F['refit'])[i]; tri = np.where(sel)[0][b]
    T = dumps['refit']['T']; ctr = X['refit'][r][T[tri].ravel()].mean(0) if len(tri) else X['refit'][r].mean(0)
    rows.append(('%s %d (+%d)' % (cn[clip[i]], frame[i], extra[i]), [(X[m][r], dumps[m]['T'], ctr, None) for m in ('basis', 'stale', 'refit')]))
out = os.path.join(ROOT, 'previews/body_keys/%s_worst%s.png' % (key, '_' + region if region else ''))
shots(out, rows, ['basic body', key + ', rig numbers as now', key + ', rig refitted'], [(0, 1, 0), (1, 0, 0), (0, -1, 0)], scale, 200)
