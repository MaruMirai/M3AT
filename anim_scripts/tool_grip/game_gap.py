# The same gaps on an export's anim.txt posed by pose_all.py: python3 anim_scripts/devlog/cache_anim.py <anim.txt> /tmp/tool_grip/clips.npz; python3 anim_scripts/tool_grip/game_gap.py (needs gap.py's held.json)
import sys, json, numpy as np
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/forearm_twist')
import pose_all
S = '/tmp/tool_grip'
blend = sys.argv[1] if len(sys.argv) > 1 else '/home/t/Programs/rimworld/M3AT/Models/v2body.blend'
npz = sys.argv[2] if len(sys.argv) > 2 else S + '/clips.npz'
D = np.load(npz); hj = json.load(open(S + '/held.json')); LEG = hj['LEG']
names = list(D['names'])
for clip, kind in (('work_pickaxe', 'pickaxe'), ('work_axe', 'axe')):
    sel = np.where(D['clip'] == names.index(clip))[0]
    X, K, bn = pose_all.run(blend, D['R'][sel], list(D['bones']))
    t = hj[kind]; held = np.array(t['held']); hi = bn.index('hand.R')
    out = []
    for f in range(len(sel)):
        Kh = np.vstack([K[f, hi], [0, 0, 0, 1]]); M = Kh @ held; Mi = np.linalg.inv(M); sc = np.linalg.norm(M[:3, 0])
        row = [f]
        for s in 'LR':
            Q = X[f][hj['H'][s]] @ Mi[:3, :3].T + Mi[:3, 3]
            zc = np.clip(Q[:, 2], t['z0'], t['z1'])
            d = (np.sqrt(Q[:, 0]**2 + Q[:, 1]**2 + (Q[:, 2]-zc)**2) - t['r']) * sc / LEG
            row += [d.min()]
        out.append(row)
    o = np.array(out)
    print(clip, 'frames', len(o), 'L gap min/median/max %.3f %.3f %.3f' % (o[:,1].min(), np.median(o[:,1]), o[:,1].max()),
          '| R gap %.3f %.3f %.3f' % (o[:,2].min(), np.median(o[:,2]), o[:,2].max()))
    print('  L by frame:', ' '.join('%.2f' % v for v in o[:, 1]))
    print('  R by frame:', ' '.join('%.2f' % v for v in o[:, 2]))
