"""How much of the hand's roll the upper arm takes (roll_up_straight / roll_up_bent), posed in Blender on the built
file: test poses and clip frames, the arm alone in view. python3 share_sheet.py <file.blend>"""
from common import *
f = sys.argv[1]; b0 = dump(BLV, 'v2.npz'); names, Rp, bones = poses(b0); b = dump(f, 'final.npz')
RC, cb, ci, fr, cn = clips(); want = ['drafted_rifle:12:L', 'carry_item:2:L', 'eat_sit:13:R', 'read_show_L:84:R']
ids = [np.where((ci == cn.index(w.split(':')[0])) & (fr == int(w.split(':')[1])))[0][0] for w in want]
tp = ['hand roll -135', 'forearm roll -70 hand roll -70', 'elbow 90 hand roll -90']
R = np.concatenate([Rp[[names.index(n) for n in tp]], RC[ids]]); labs = tp + want; sides = ['L'] * len(tp) + [w.split(':')[2] for w in want]
cols = [('all forearm (0)', 0, 0), ('as built (0.5 straight, 0.2 bent)', .5, .2), ('half (0.5)', .5, .5), ('0.75', .75, .75), ('all upper arm (1)', 1, 1)]
out = [(lab,) + pose_all.run(f, R, bones, roll_up_straight=s, roll_up_bent=t)[:2] for lab, s, t in cols]; kn = pose_all.run(f, R[:1], bones)[2]
rows = []
for i, (l, sd) in enumerate(zip(labs, sides)):
    sg = 1 if sd == 'L' else -1; K = out[0][2][i].astype(float); ctr = K[kn.index('upper_arm.' + sd)] @ np.append(b.head['forearm.' + sd], 1)
    fwd = K[kn.index('forearm.' + sd), :, :3] @ (b.head['hand.' + sd] - b.head['forearm.' + sd]); up = K[kn.index('upper_arm.' + sd), :, :3] @ (b.head['forearm.' + sd] - b.head['upper_arm.' + sd])
    x = fwd + up; x /= np.linalg.norm(x); y = np.cross(up, fwd); y = y / np.linalg.norm(y) if np.linalg.norm(y) > .1 else np.cross(x, [0, 0, 1.0]) / np.linalg.norm(np.cross(x, [0, 0, 1.0]))
    fm = np.stack([x, y, np.cross(x, y)], 1); T = b.T[(sg * b.V[b.T][:, :, 0]).min(1) > 2.35]
    rows.append((l, [(X[i], T, ctr, fm) for _, X, _ in out]))
# the roll (degrees) of each ring against the shoulder's, read off the skin: upper arm ring, elbow, forearm ring, wrist
L = {'L': [[454, 461], [295, 296], [446, 453], [301, 305]]}
for lab, X, K in out:
    print(lab)
    for i, (l, sd) in enumerate(zip(labs, sides)):
        Kf = K[i].astype(float); sg = 1 if sd == 'L' else -1; mir = lambda v: v if sd == 'L' else int(np.linalg.norm(b.V - b.V[v] * [-1, 1, 1], axis=1).argmin())
        def roll(pair, bone):   # the turn of a ring's chord about the bone's line, against rest carried by the bone
            p, q = (mir(v) for v in pair); R = Kf[kn.index(bone), :, :3]; ax = R @ (b.tail[bone] - b.head[bone]); ax /= np.linalg.norm(ax)
            c0 = R @ (b.V[q] - b.V[p]); c1 = X[i][q] - X[i][p]; c0 -= (c0 @ ax) * ax; c1 -= (c1 @ ax) * ax
            return sg * np.degrees(np.arctan2(np.cross(c0, c1) @ ax, c0 @ c1))
        r = [roll(L['L'][0], 'upper_arm.' + sd), roll(L['L'][1], 'upper_arm.' + sd), roll(L['L'][2], 'forearm.' + sd), roll(L['L'][3], 'forearm.' + sd)]
        print('   %-34s upper arm ring %5.0f, elbow %5.0f | forearm ring %5.0f, wrist %5.0f (forearm bone)' % (l, *r))
shots('roll_share.png', rows, [c[0] for c in cols], [(0, 1, 0), (0, -1, 0)], 5.2, 170)
