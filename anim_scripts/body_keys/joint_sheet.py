"""Pictures of each body shape's left elbow, knee and raised shoulder, the limb held clear of the body, bent by
set amounts: the basic body, then the shape with the rig's numbers as they are (stale) and refitted.
python3 joint_sheet.py <work dir> <key> [key ...]"""
import sys, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(HERE, '../forearm_twist')); from common import shots; import pose_all
work = sys.argv[1]; keys = sys.argv[2:]
C = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); bones = list(C['bones'])
def axm(ax, deg):
    ax = np.asarray(ax, float); ax = ax / np.linalg.norm(ax); t = np.radians(deg); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
d0 = np.load(os.path.join(work, 'Basis_refit_dump.npz')); bn = list(d0['bones']); par0 = d0['parent']; H = {n: d0['M'][i][:3, 3] for i, n in enumerate(bn)}
par = {}
for n in bones:
    if n not in bn: par[n] = None; continue
    p = par0[bn.index(n)]
    while p >= 0 and bn[p] not in bones: p = par0[p]
    par[n] = bn[p] if p >= 0 else None
for s in 'LR': par['upper_arm.' + s] = 'shoulder.' + s; par['forearm.' + s] = 'upper_arm.' + s; par['shoulder.' + s] = 'spine.003'
fore = H['hand.L'] - H['forearm.L']; fore /= np.linalg.norm(fore); hinge = -np.array([0.38, -0.21, 0.90]); hinge -= (hinge @ fore) * fore
P = [('elbow 60', {'forearm.L': axm(hinge, 60)}), ('elbow 100', {'forearm.L': axm(hinge, 100)}), ('elbow 140', {'forearm.L': axm(hinge, 140)}),
     ('knee 90', {'shin.L': axm([1, 0, 0], 90)}), ('knee 140', {'shin.L': axm([1, 0, 0], 140)}),
     ('kneel: thigh 90 knee 120', {'thigh.L': axm([1, 0, 0], -90), 'shin.L': axm([1, 0, 0], 120)}),
     ('arm raised 150', {'upper_arm.L': axm([0, -1, 0], 150)}), ('arm forward 90', {'upper_arm.L': axm([0, 0, -1], 60) @ axm([-1, 0, 0], 0)})]
Rs = []
for _, t in P:
    R = {}
    for n in bones: R[n] = (R[par[n]] if par[n] in R else np.eye(3)) @ t.get(n, np.eye(3))
    Rs.append([R[n] for n in bones])
Rs = np.array(Rs)
VIEW = {'elbow': ([(0, 0, -1), (0, 1, 0)], 'forearm.L'), 'knee': ([(-1, 0, 0), (0, 1, 0)], 'shin.L'), 'kneel': ([(-1, 0, 0), (0, 1, 0)], 'shin.L'), 'arm': ([(0, 1, 0), (0, -1, 0)], 'upper_arm.L')}
for key in keys:
    files = [('basic body', 'Basis_refit'), (key + ', numbers as now', key + '_stale'), (key + ', refitted', key + '_refit')]
    out = {}
    for lab, f in files:
        X, K, names = pose_all.run(os.path.join(work, f + '.blend'), Rs, bones, jobs=2); dm = np.load(os.path.join(work, f + '_dump.npz'))
        hd = {n: dm['M'][i][:3, 3] for i, n in enumerate(dm['bones'])}; out[lab] = (X, K, list(names), dm['T'], hd)
    for group in ('elbow', 'knee', 'arm'):
        rows = []
        for pi, (pn, _) in enumerate(P):
            if not pn.startswith(group) and not (group == 'knee' and pn.startswith('kneel')): continue
            views, jb = VIEW[pn.split()[0].rstrip(':')]
            cells = []
            for lab, _ in files:
                X, K, names, T, hd = out[lab]; k = K[pi, names.index(jb)]; ctr = k[:, :3] @ hd[jb] + k[:, 3]
                cells.append((X[pi], T, ctr, None))
            rows.append((pn, cells))
        shots(os.path.join(ROOT, 'previews/body_keys/%s_%s.png' % (key, group)), rows, [l for l, _ in files], views, 4.2 if group == 'elbow' else 6, 220)
