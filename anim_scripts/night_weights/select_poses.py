"""Picks test poses from anim.txt: named game poses (each clip's hardest frame, by the joints listed for it) and, per
joint, frames spread over how far the clips bend it (for fitting). Writes poses.npz: names, bones, R (Blender-space
world turns from rest per bone)."""
import numpy as np, sys
from animread import read
clips, bones, parents, rest = read()
bi = {b: i for i, b in enumerate(bones)}
JOINTS = {   # region: (parent, child) pairs whose bend picks its frames
    'shoulder': [('spine.003', 'upper_arm.L'), ('spine.003', 'upper_arm.R'), ('spine.003', 'shoulder.L'), ('spine.003', 'shoulder.R')],
    'hip': [('spine', 'thigh.L'), ('spine', 'thigh.R'), ('spine', 'pelvis.L')],
    'spine': [('spine', 'spine.001'), ('spine.001', 'spine.002'), ('spine.002', 'spine.003')],
    'neck': [('spine.003', 'spine.004'), ('spine.005', 'spine.006')],
    'wrist': [('forearm.L', 'hand.L'), ('forearm.R', 'hand.R')],
    'fingers': [('hand.L', 'hand.L.001'), ('hand.L.001', 'hand.L.002'), ('hand.L', 'thumb.L'), ('thumb.L', 'thumb.L.001'),
                ('hand.R', 'hand.R.001'), ('hand.R.001', 'hand.R.002'), ('hand.R', 'thumb.R'), ('thumb.R', 'thumb.R.001')],
    'ankle': [('shin.L', 'foot.L'), ('foot.L', 'toe.L'), ('shin.R', 'foot.R'), ('foot.R', 'toe.R')],
}
def angles(R, pairs):
    out = 0
    for a, b in pairs:
        L = np.einsum('fji,fjk->fik', R[:, bi[a]], R[:, bi[b]])
        out = out + np.degrees(np.arccos(np.clip((np.trace(L, axis1=1, axis2=2) - 1) / 2, -1, 1))) ** 2
    return np.sqrt(out)
SHOW = ['walk', 'run6', 'sit', 'work_chair', 'eat_sit', 'work_bench_sit', 'work_tame_kneel', 'work_crouch', 'lie', 'sleep',
        'downed', 'crawl', 'work_reach', 'work_pluck', 'work_axe', 'melee_down_butt_rifle', 'lovin_R', 'pool_climb',
        'tied_tree', 'carried_fireman', 'knockdown', 'melee_slash', 'draw_back_bow', 'dress_coat', 'melee_fist_L',
        'work_play', 'work_visit', 'work_research_floor', 'aim_Gun_Minigun', 'wave', 'cower', 'hunker', 'swim',
        'work_meditate', 'getup', 'dress_legs', 'work_dig', 'throw_R']
names, Rs = [], []
allp = sum(JOINTS.values(), [])
for c in SHOW:
    R, H = clips[c]
    f = int(np.argmax(angles(R, allp)))
    names.append('%s@%d' % (c, f)); Rs.append(R[f])
nshow = len(names)
# per region: frames spread over its bend: the top 12 frames of distinct clips, and 8 more at the 50-95th percentiles
rng = np.random.default_rng(3)
for reg, pairs in JOINTS.items():
    rows = []
    for c, (R, H) in clips.items():
        a = angles(R, pairs); f = int(np.argmax(a)); rows.append((a[f], c, f))
        g = rng.integers(len(a)); rows.append((a[g], c, int(g)))
    rows.sort(reverse=True)
    seen = set(); top = []
    for a, c, f in rows:
        k = c.split('~')[0].replace('_slab', '')
        if k in seen: continue
        seen.add(k); top.append((a, c, f))
        if len(top) == 12: break
    vals = np.array([r[0] for r in rows]); pick = []
    for q in np.linspace(50, 95, 8):
        t = np.percentile(vals, q); r = min(rows, key=lambda r: abs(r[0] - t)); pick.append(r)
    for a, c, f in top + pick:
        names.append('%s:%s@%d' % (reg, c, f)); Rs.append(clips[c][0][f])
ACTIVE = {'shoulder': ['shoulder', 'upper_arm'], 'hip': ['thigh', 'pelvis'], 'spine': ['spine.001', 'spine.002', 'spine.003'],
          'neck': ['spine.004', 'spine.005', 'spine.006'], 'wrist': ['hand'], 'fingers': ['hand.?.001', 'hand.?.002', 'thumb', 'thumb.?.001'],
          'ankle': ['foot', 'toe'], 'elbow': ['forearm'], 'knee': ['shin']}
def active(reg, b):
    for a in ACTIVE[reg]:
        for s in 'LR':
            n = a.replace('?', s) if '?' in a else (a if a.startswith('spine') else a + '.' + s)
            if b == n: return True
    return False
def isolate(R, reg):
    out = np.zeros_like(R)
    for i, b in enumerate(bones):
        p = parents[i]
        wp = out[p] if p >= 0 else np.eye(3)
        rel = (R[p].T @ R[i] if p >= 0 else R[i]) if active(reg, b) else np.eye(3)
        out[i] = wp @ rel
    return out
JOINTS['elbow'] = [('upper_arm.L', 'forearm.L'), ('upper_arm.R', 'forearm.R')]
JOINTS['knee'] = [('thigh.L', 'shin.L'), ('thigh.R', 'shin.R')]
for reg in ('elbow', 'knee'):
    rows = sorted(((angles(R, JOINTS[reg])[f], c, f) for c, (R, H) in clips.items() for f in [int(np.argmax(angles(R, JOINTS[reg])))]), reverse=True)[:12:2]
    for a, c, f in rows: names.append('%s:%s@%d' % (reg, c, f)); Rs.append(clips[c][0][f])
full = list(zip(names[nshow:], Rs[nshow:]))
for n, R in full:
    reg = n.split(':')[0]; names.append('iso:' + n); Rs.append(isolate(R, reg))
np.savez('/home/t/Programs/rimworld/M3AT/Models/unused/night_weights_data/poses.npz',
         names=np.array(names), bones=np.array(bones), R=np.array(Rs), nshow=nshow)
print(len(names), 'poses;', nshow, 'shown'); print([n for n in names if n.startswith('hip')])
