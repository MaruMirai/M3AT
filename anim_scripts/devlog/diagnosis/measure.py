import sys, json, numpy as np
sys.path.insert(0, 'anim_scripts/forearm_twist'); import pose_all
S = sys.argv[1]; rest = json.load(open(S + '/v2rest.json'))
D = np.load('Models/unused/chibi_v2/clips_v2.npz'); cn = [str(n) for n in D['names']]; gb = [str(b) for b in D['bones']]
W = [('read', 75), ('eat_sit', 15), ('work_crouch', 26), ('work_research_floor', 44), ('idle', 0)]
idx = [int(np.where((D['clip'] == cn.index(c)) & (D['frame'] == f))[0][0]) for c, f in W]
R = D['R'][idx]
def run(**props):
    X, K, kn = pose_all.run(S + '/v2obj.blend', R, gb, **props); return X, K, {n: i for i, n in enumerate(kn)}
def twist(M, a):   # the turn of M about unit axis a, degrees (swing-twist)
    w = np.sqrt(max(0, 1 + np.trace(M))) / 2; v = np.array([M[2, 1] - M[1, 2], M[0, 2] - M[2, 0], M[1, 0] - M[0, 1]]) / (4 * w) if w > 1e-6 else np.zeros(3)
    if w <= 1e-6:   # a half turn: axis from the matrix
        e, V = np.linalg.eigh((M + M.T) / 2); v = V[:, -1]
    p = (v @ a)
    return np.degrees(2 * np.arctan2(p, w)) if abs(p) > 1e-9 or w else 0.0
def wrap(x): return (x + 180) % 360 - 180
def ang(M): return np.degrees(np.arccos(np.clip((np.trace(M) - 1) / 2, -1, 1)))
X, K, ki = run()
for p, (c, f) in enumerate(W):
    print('==', c, f)
    for s in 'LR':
        sg = 1 if s == 'L' else -1
        fa = np.subtract(rest['hand.' + s]['head'], rest['forearm.' + s]['head']); fa /= np.linalg.norm(fa)
        Kf = K[p, ki['forearm.' + s], :, :3]; Ku = K[p, ki['upper_arm.' + s], :, :3]
        bend = ang(Ku.T @ Kf)
        Kl = K[p, ki['fore_line.' + s], :, :3]; tw = {b: sg * wrap(twist(Kl.T @ K[p, ki[b + '.' + s], :, :3], fa)) for b in ('arm_roll', 'elbow_half', 'arm_mid', 'forearm', 'fore_roll', 'wrist_half', 'hand')}
        Kh = K[p, ki['hand.' + s], :, :3]; wb = ang(Kf.T @ Kh)
        print('  %s arm: elbow bend %4.0f  hand off forearm %4.0f |' % (s, bend, wb), '  '.join('%s %+.0f' % kv for kv in tw.items()))
    # shoulders: the clip's collar against the chest, and what the rig adds
    C = K[p, ki['spine.003'], :, :3]
    for s in 'LR':
        clip_sh = R[p, gb.index('spine.003')].T @ R[p, gb.index('shoulder.' + s)]
        rig_sh = C.T @ K[p, ki['shoulder.' + s], :, :3]
        sa = np.subtract(rest['shoulder.' + s]['tail'], rest['shoulder.' + s]['head']); sa /= np.linalg.norm(sa)
        lift = lambda M: np.degrees(np.arcsin(np.clip((M @ sa)[2] - 0, -1, 1))) - np.degrees(np.arcsin(sa[2]))   # rise of the collar line in the chest frame (approx: chest's z)
        ua = np.subtract(rest['upper_arm.' + s]['tail'], rest['upper_arm.' + s]['head']); ua /= np.linalg.norm(ua)
        arm = C.T @ K[p, ki['upper_arm.' + s], :, :3] @ ua   # arm direction in the chest's rest frame
        Cr = np.array(rest['spine.003']['mat'])[:3, :3]
        print('  %s collar: clip turn %4.0f (rise %+4.0f) | rig turn %4.0f (rise %+4.0f), blade %4.0f | arm dir in chest frame (x side, y back, z up) %s' % (
            s, ang(clip_sh), lift(clip_sh), ang(rig_sh), lift(rig_sh), ang(K[p, ki['shoulder.' + s], :, :3].T @ K[p, ki['blade.' + s], :, :3]), np.round(arm, 2)))
