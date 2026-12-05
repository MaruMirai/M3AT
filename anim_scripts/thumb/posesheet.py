import sys, numpy as np; sys.path.insert(0, '.')
from common import shots, clips
import pose_all
out = sys.argv[1]; files = sys.argv[2:]
R, bones, ci, fr, cn = clips()
want = ['drafted_rifle:12', 'aim_pistol:3', 'work_hammer:5', 'work_axe:20', 'work_play:44', 'walk:3', 'eat_stand:10', 'drafted_MeleeWeapon_LongSword:10', 'sleep~3:95', 'work_pickaxe:0']
want = [w for w in want if w.split(':')[0] in cn]
ids = [int(np.where((ci == cn.index(w.split(':')[0])) & (fr == int(w.split(':')[1])))[0][0]) for w in want]
rows = {w: [] for w in want}; cols = []
for f in files:
    lab, path = f.split('=')
    X, K, names = pose_all.run(path, R[ids], bones, jobs=4); kn = list(names); cols.append(lab)
    import subprocess
    rest = np.load(path.replace('.blend', '') + '_rest.npz') if False else None
    Xr = X[0]
    # hand vertices: weighted on the left hand chain, found by rest place from the dump next to the sheet
    d = np.load(sys.argv[0].replace('posesheet.py', lab + '.npz')); hand = d['V'][:, 0] > 6.9; T = d['T'][hand[d['T']].all(1)]
    for w, i in zip(want, range(len(ids))):
        k = K[i, kn.index('hand.L')].astype(float); ctr = k @ np.append([8.4, 0.9, 15.7], 1)
        rows[w].append((X[i], T, ctr, k[:, :3]))
shots(out, [(w, rows[w]) for w in want], cols, [(0, 1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0)], 2.4, 220)
