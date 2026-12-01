"""The flesh targets fits are made and tested on.
train: single joints turned at random within what the clips use (left side; the fits add each pose's mirror image), plus
the battery.   test: whole clip frames (task 1's named poses), never fitted to.
  python dataset.py train|collar|sit|test|final|final2"""
from flesh import *
def train_poses(b):
    n0, R0, base = battery(b); rng = np.random.default_rng(7); names, Rs = list(n0), list(R0)
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in base}
    def add(name, turns):
        R = {}
        for n in base: R[n] = (R[par[n]] if par[n] else np.eye(3)) @ turns.get(n, np.eye(3))
        names.append(name); Rs.append(np.array([R[n] for n in base]))
    X, Y, Z = np.eye(3); u = rng.uniform
    arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm); fore = b.head['hand.L'] - b.head['forearm.L']; fore /= np.linalg.norm(fore)
    th = b.head['shin.L'] - b.head['thigh.L']; th /= np.linalg.norm(th)
    for k in range(22):   # the arm anywhere in front of, beside and above the body, with a roll
        el, az = u(-80, 70), u(-110, 35); d = np.array([np.cos(np.radians(el)) * np.cos(np.radians(az)), np.cos(np.radians(el)) * np.sin(np.radians(az)), np.sin(np.radians(el))])
        c = np.cross(arm, d); S = axm(c, np.degrees(np.arctan2(np.linalg.norm(c), arm @ d)))
        t = {'upper_arm.L': S @ axm(arm, u(-60, 60))}
        if k % 3 == 0: t['shoulder.L'] = axm(Y, u(-20, 5)) @ axm(Z, u(-15, 15))
        add('arm r%d' % k, t)
    for k in range(18): add('hip r%d' % k, {'thigh.L': axm(Z, u(-15, 45)) @ axm(Y, u(-45, 10)) @ axm(X, u(-105, 30)) @ axm(th, u(-20, 20))})
    for k in range(5):
        a = u(-100, -30); add('both r%d' % k, {'thigh.L': axm(Y, u(-30, 0)) @ axm(X, a), 'thigh.R': axm(Y, u(0, 30)) @ axm(X, a + u(-20, 20))})
    sp = ['spine.001', 'spine.002', 'spine.003']
    for k in range(16): add('trunk r%d' % k, {n: axm(Z, u(-18, 18)) @ axm(Y, u(-14, 14)) @ axm(X, u(-15, 35)) for n in sp[(k % 3 == 0):]})
    for k in range(6): add('neck r%d' % k, {n: axm(Z, u(-25, 25)) @ axm(Y, u(-12, 12)) @ axm(X, u(-20, 25)) for n in ['spine.004', 'spine.005', 'spine.006']})
    for k in range(12): add('wrist r%d' % k, {'hand.L': axm(fore, u(-100, 100)) @ axm(rng.normal(size=3), u(0, 70))})
    for k in range(6): add('ankle r%d' % k, {'foot.L': axm(Z, u(-15, 15)) @ axm(X, u(-35, 60)), 'toe.L': axm(X, u(-40, 20))})
    return names, np.array(Rs), base
def collar_poses(b):
    """More of the shoulder: the collar bone turned as the clips turn it, under any arm, and the trunk bent with the arms."""
    _, _, base = battery(b); rng = np.random.default_rng(11); names, Rs = [], []; u = rng.uniform; X, Y, Z = np.eye(3)
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in base}
    arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm)
    for k in range(34):
        el, az = u(-85, 75), u(-115, 40); d = np.array([np.cos(np.radians(el)) * np.cos(np.radians(az)), np.cos(np.radians(el)) * np.sin(np.radians(az)), np.sin(np.radians(el))])
        c = np.cross(arm, d); S = axm(c, np.degrees(np.arctan2(np.linalg.norm(c), arm @ d))) @ axm(arm, u(-90, 90))
        C = axm(Y, u(-45, 25)) @ axm(Z, u(-35, 35)) @ axm(X, u(-20, 20)); t = {'shoulder.L': C, 'upper_arm.L': C.T @ S}
        if k % 4 == 0: t['spine.003'] = axm(Z, u(-20, 20)) @ axm(X, u(-10, 25)); t['upper_arm.L'] = C.T @ S
        R = {}
        for n in base: R[n] = (R[par[n]] if par[n] else np.eye(3)) @ t.get(n, np.eye(3))
        names.append('arm c%d' % k); Rs.append(np.array([R[n] for n in base]))
    return names, np.array(Rs), base
def sit_poses(b):
    """Hips as sat cross-legged, kneeling and curled up use them: bent far, out, and rolled up to 80 degrees, often both
    at once, with the waist bent too."""
    _, _, base = battery(b); rng = np.random.default_rng(23); names, Rs = [], []; u = rng.uniform; X, Y, Z = np.eye(3)
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in base}
    th = b.head['shin.L'] - b.head['thigh.L']; th /= np.linalg.norm(th); thR = th * [-1, 1, 1]
    for k in range(33):
        f, o, r = u(-120, -45), u(0, 60), u(-30, 80) * (1 if k % 4 else -1)
        t = {'thigh.L': axm(Z, o) @ axm(X, f) @ axm(th, r)}
        if k % 2: t['thigh.R'] = axm(Z, -o + u(-15, 15)) @ axm(X, f + u(-15, 15)) @ axm(thR, -r + u(-15, 15))
        if k % 3 == 0: t['spine.001'] = axm(X, u(0, 45)); t['spine.002'] = axm(X, u(-10, 25))
        R = {}
        for n in base: R[n] = (R[par[n]] if par[n] else np.eye(3)) @ t.get(n, np.eye(3))
        names.append(('both' if k % 2 else 'hip') + ' s%d' % k); Rs.append(np.array([R[n] for n in base]))
    return names, np.array(Rs), base
if __name__ == '__main__':
    b = Body(); fl = Flesh(b, 0.3); which = sys.argv[1]
    if which == 'train': names, R, rb = train_poses(b)
    elif which == 'collar': names, R, rb = collar_poses(b)
    elif which == 'sit': names, R, rb = sit_poses(b)
    elif which == 'final2':   # as final, other frames; scored once, after the cross-legged poses went in
        names, R, rb = clip_poses(); names, R = names[40:178:5], R[40:178:5]
    elif which == 'final':   # task 1's region frames, every fifth: other clips and frames than test's, scored once at the end
        names, R, rb = clip_poses(); names, R = names[38:178:5], R[38:178:5]
    else:
        names, R, rb = clip_poses(); names, R = names[:38], R[:38]
    t = time.time(); X = targets(b, fl, names, R, rb, 5)
    np.savez(os.path.join(DATA, 'flesh_%s.npz' % which), X=X, names=names, R=R, bones=rb); print('DONE', which, len(names), round(time.time() - t))
