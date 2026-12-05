"""The hand's weights for Maru's 15:59 rig (finger joints moved back, one thumb bone): the palm's distortion when the
fingers curl. Rings (left): palm 306-313, knuckle 314-321 (on hand.L.001's head), middle 322-329 (now past
hand.L.002's head), tip 330-337 and 338. Each ring's share can differ between its palm and back halves (by the side the
fingers curl to).   python3 fingers2.py score | sheet <variant ...> | write <variant> <out.blend>"""
import sys, os
os.environ.setdefault('THUMB_BLEND', '')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../forearm_twist'))
from common import *
if os.environ['THUMB_BLEND']: BLV = os.environ['THUMB_BLEND']
PALM, KN, MID, TIP = list(range(306, 314)), list(range(314, 322)), list(range(322, 330)), list(range(330, 339))
ALL = os.path.join(FD, 'all_thumb.npz')
def body(): return Body(os.path.join(FD, 'v2thumb.npz'))
def side(b, A):
    """+1 on the palm, -1 on the back, for each knuckle and middle ring vertex: the way the fingertip moves when curled."""
    K, kn = A['K'], list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; R = lambda n: K[:, ki[n], :, :3].astype(float)
    a = angle(matq(np.einsum('pji,pjk->pik', R('hand.L'), R('hand.L.001')))); ax = b.head['hand.L.001'] - b.head['hand.L']; ax /= np.linalg.norm(ax); D = []
    for i in np.where(a > 60)[0][::5]:
        Kh = np.r_[K[i, ki['hand.L']].astype(float), [[0, 0, 0, 1]]]; q = (np.linalg.inv(Kh) @ np.r_[K[i, ki['hand.L.002']].astype(float) @ np.append(b.V[338], 1), 1])[:3]; D.append(q - b.V[338])
    d = np.mean(D, 0); d -= (d @ ax) * ax; d /= np.linalg.norm(d); s = {}
    for ring in (KN, MID):
        c = b.V[ring].mean(0); x = (b.V[ring] - c) @ d; x /= np.abs(x).max()
        for v, t in zip(ring, x): s[v] = t
    return s, d
def make(b, s, kd=.5, kp=.5, md=.5, mp=.5, palm_fingers=0):
    """kd/kp: hand.L.001's share in the knuckle ring's back/palm (rest hand.L); md/mp: hand.L.002's share in the middle
    ring's back/palm (rest .001); blended across the ring by side; palm_fingers: .001's share in the palm ring."""
    W = np.nan_to_num(b.W).copy(); j = b.bi
    for v in KN:
        t = (s[v] + 1) / 2; k = kd + (kp - kd) * t; W[v] = 0; W[v, j['hand.L']] = 1 - k; W[v, j['hand.L.001']] = k
    for v in MID:
        t = (s[v] + 1) / 2; m = md + (mp - md) * t; W[v] = 0; W[v, j['hand.L.001']] = 1 - m; W[v, j['hand.L.002']] = m
    W[TIP] = 0; W[TIP, j['hand.L.002']] = 1
    return W
def variants(b, s):
    V = {'now': np.nan_to_num(b.W)}
    for kd, kp in ((.5, .5), (.5, .3), (.5, .2), (.6, .3), (.4, .3), (.7, .2)):
        for md, mp in ((.5, .5), (.8, .8), (1, 1), (.8, .6)):
            V['knuckle %.1f/%.1f mid %.1f/%.1f' % (kd, kp, md, mp)] = make(b, s, kd, kp, md, mp)
    return V
def extra(b, s):
    return {'chosen: knuckle 0.5/0.3 mid 0.6': make(b, s, .5, .3, .6, .6), 'knuckle 0.5/0.1 mid 1.0': make(b, s, .5, .1, 1, 1),'knuckle 0.6/0.1 mid 0.8/0.8': make(b, s, .6, .1, .8, .8), 'knuckle 0.5/0.0 mid 0.8/0.8': make(b, s, .5, 0, .8, .8),
            'knuckle 0.7/0.2 mid 0.8/0.8': make(b, s, .7, .2, .8, .8), 'knuckle 0.5/0.5 mid 0.8/0.8': make(b, s, .5, .5, .8, .8)}
def skin(b, W, K, kn):
    ki = [kn.index(n) for n in b.bones]
    return np.einsum('vb,pbij,vj->pvi', W, K[:, ki].astype(float), np.c_[b.V, np.ones(len(b.V))], optimize=True)
if __name__ == '__main__':
    b = body(); A = np.load(ALL); s, d = side(b, A); K, kn = A['K'], list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; R = lambda n: K[:, ki[n], :, :3].astype(float)
    print('palm side', {v: round(float(x), 2) for v, x in s.items()})
    a1 = angle(matq(np.einsum('pji,pjk->pik', R('hand.L'), R('hand.L.001')))); a2 = angle(matq(np.einsum('pji,pjk->pik', R('hand.L.001'), R('hand.L.002'))))
    if sys.argv[1] == 'score':
        from scan import measures
        on = set(PALM + KN + MID + TIP + [476, 477]); T = b.T[[set(t) <= on for t in b.T]]; used = np.unique(T); new = -np.ones(len(b.V), int); new[used] = np.arange(len(used))
        palmT = np.array([set(t) <= set(PALM + KN + [476, 477]) for t in T]); E = np.array(sorted({tuple(sorted((new[t[i]], new[t[i - 1]]))) for t in T for i in range(3)}))
        c = type('B', (), dict(V=b.V[used], T=new[T], E=E, head=b.head)); m = a1 > 45; print('frames', len(K), 'knuckles bent over 45:', int(m.sum()))
        # how far the palm's back and palm faces turn off the hand (in the hand's frame): a flat palm stays put
        Kh = K[:, ki['hand.L'], :, :3].astype(float)
        for lab, W in variants(b, s).items():
            X = skin(b, W, K, kn); (fold, L, sp, ar), E2, pairs = measures(c, X[:, used]); ep = np.array([p[0] in used and p[1] in used for p in E])
            pe = np.array([all(new_ in set(new[PALM + KN + [476, 477]]) for new_ in e) for e in E]); pt = palmT
            fp = np.array([palmT[a] or palmT[bb] for a, bb in pairs]); f = fold[:, fp].sum(1); ff = fold[:, ~fp].sum(1)
            print('%-34s palm: folds %.3f  stretch p1/p99 %.2f/%.2f  area min %.2f | fingers: folds %.3f  area min %.2f' % (lab, f[m].mean(), np.percentile(L[m][:, pe], 1), np.percentile(L[m][:, pe], 99), np.percentile(ar[m][:, pt].min(1), 5), ff[m].mean(), np.percentile(ar[m][:, ~pt].min(1), 5)))
    if sys.argv[1] == 'sheet':
        ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]
        want = os.environ.get('WANT', 'work_axe:25,roll:10,work_research:60,lovin_L:6,work_play:4').split(',')
        ids, names = [], []
        for w in want:
            c, f = w.split(':')
            if c not in cn: print('no', c); continue
            k = np.where(ci == cn.index(c))[0]; k = k[np.abs(fr[k] - int(f)).argmin()]; ids.append(k); names.append('%s:%d k%d m%d' % (c, fr[k], a1[k], a2[k]))
        V = variants(b, s); V.update(extra(b, s) if 'extra' in globals() else {}); labs = sys.argv[2:] or ['now']; Ks = K[ids]
        hand = b.V[:, 0] > 6.6; T = b.T[hand[b.T].all(1)]; X = {l: skin(b, V[l], Ks, kn) for l in labs}
        fw = b.head['hand.L.001'] - b.head['hand.L']; fw /= np.linalg.norm(fw); B0 = np.stack([fw, np.cross(d, fw), d], 1)
        ctr = np.einsum('pij,j->pi', Ks[:, ki['hand.L']].astype(float), np.append((b.head['hand.L.001'] * 2 + b.head['hand.L']) / 3, 1))
        shots(os.environ.get('OUTPNG', os.path.join(ROOT, 'previews/thumb/palm.png')), [(w, [(X[l][i], T, ctr[i], Ks[i, ki['hand.L'], :, :3].astype(float) @ B0) for l in labs]) for i, w in enumerate(names)],
              labs, [(0, 0, -1), (0, 0, 1), (0, 1, 0), (0, -1, 0)], float(os.environ.get('SCALE', 2.4)), 190)
    if sys.argv[1] == 'still':
        # the hand held at rest (every bone's turn taken relative to hand.L's), seen side on, from the palm and the back
        ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]
        want = os.environ.get('WANT', 'work_axe:25,roll:10,work_research:60,lovin_L:6,work_play:4').split(','); ids, names = [], []
        for w in want:
            c, f = w.split(':'); k = np.where(ci == cn.index(c))[0]; k = k[np.abs(fr[k] - int(f)).argmin()]; ids.append(k); names.append('%s k%d m%d' % (c, a1[k], a2[k]))
        Ks = K[ids].astype(float); H = np.zeros((len(ids), 4, 4)); H[:, :3] = Ks[:, ki['hand.L']]; H[:, 3, 3] = 1; Hi = np.linalg.inv(H)
        Ks = np.einsum('pij,pbjk->pbik', Hi[:, :3], np.concatenate([Ks, np.tile([0, 0, 0, 1.0], Ks.shape[:2] + (1, 1))], 2))
        V = variants(b, s); V.update(extra(b, s) if 'extra' in globals() else {}); labs = sys.argv[2:] or ['now']
        hand = (b.V[:, 0] > 7.3); T = b.T[hand[b.T].all(1)]; X = {l: skin(b, V[l], Ks, kn) for l in labs}
        ax = b.head['hand.L.001'] - b.head['hand.L']; ax /= np.linalg.norm(ax); hinge = np.cross(ax, d); c0 = (b.head['hand.L.001'] * 2 + b.head['hand.L']) / 3
        shots(os.environ.get('OUTPNG', os.path.join(ROOT, 'previews/thumb/palm_still.png')), [(w, [(X[l][i], T, c0, None) for l in labs]) for i, w in enumerate(names)],
              labs, [tuple(hinge), tuple(-d)] if os.environ.get('TWO') else [tuple(hinge), tuple(-d), tuple(d)], float(os.environ.get('SCALE', 2.0)), 240)
    if sys.argv[1] == 'poses':
        # each distinct finger pose once, the hand held still: palm flatness (palm-side knuckle and palm ring vertices
        # off the hand's own rigid place, in cells x100), folded edges (past 120, open at rest) and the smallest face
        ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; ids = []
        for w in 'work_axe:25,roll:10,work_research:60,lovin_L:6,work_play:4'.split(','):
            c, f = w.split(':'); k = np.where(ci == cn.index(c))[0]; ids.append(k[np.abs(fr[k] - int(f)).argmin()])
        Ks = K[ids].astype(float); H = np.zeros((len(ids), 4, 4)); H[:, :3] = Ks[:, ki['hand.L']]; H[:, 3, 3] = 1
        Ks = np.einsum('pij,pbjk->pbik', np.linalg.inv(H)[:, :3], np.concatenate([Ks, np.tile([0, 0, 0, 1.0], Ks.shape[:2] + (1, 1))], 2))
        from scan import measures
        on = set(PALM + KN + MID + TIP + [476, 477]); T = b.T[[set(t) <= on for t in b.T]]; used = np.unique(T); new = -np.ones(len(b.V), int); new[used] = np.arange(len(used))
        c = type('B', (), dict(V=b.V[used], T=new[T], E=np.array(sorted({tuple(sorted((new[t[i]], new[t[i - 1]]))) for t in T for i in range(3)})), head=b.head))
        pside = [v for v in KN if s[v] > 0.3]
        V = {}
        for kd in (.5, .6):
            for kp in (.1, .2, .3, .5):
                for m in (.6, .8, 1.0):
                    V['k %.1f/%.1f m %.1f' % (kd, kp, m)] = make(b, s, kd, kp, m, m)
        V['now'] = np.nan_to_num(b.W)
        rows = []
        for lab, W in V.items():
            X = skin(b, W, Ks, kn); (fold, L, sp, ar), E, pairs = measures(c, X[:, used])
            flat = np.linalg.norm(X[:, pside] - b.V[pside], axis=2).mean(1) * 100
            rows.append((lab, flat, fold.sum(1), ar.min(1)))
        print('%-18s %s' % ('', '   '.join('%-17s' % n for n in ('axe', 'roll', 'research', 'lovin', 'play'))) + '  (flat folds minarea)')
        for lab, f, fo, a in sorted(rows, key=lambda r: r[2][:3].sum() * 10 + r[1][:3].mean()):
            print('%-18s %s' % (lab, '   '.join('%4.0f %4.1f %5.2f ' % (f[i], fo[i], a[i]) for i in range(5))))
    if sys.argv[1] == 'write':
        W = extra(b, s)[sys.argv[2]]; out = os.path.abspath(sys.argv[3]); B = np.nan_to_num(b.W); ch = np.where(np.abs(W - B).max(1) > 1e-6)[0]; use = np.where(W[ch].max(0) > 1e-5)[0]
        np.savez(os.path.join(FD, 'hand_w.npz'), P=b.V[ch], W=W[ch][:, use], names=np.array(b.bones)[use]); print('changing', len(ch), 'left vertices', list(map(int, ch)))
        r = subprocess.run([BL_, '-b', BLV, '--python', os.path.join(HERE, 'set_fingers.py'), '--', out, os.path.join(FD, 'hand_w.npz')], capture_output=True, text=True); print([l for l in (r.stdout + r.stderr).splitlines() if 'FINGERS' in l or 'Error' in l])
        RC, cb, *_ = clips(); R = RC[::37]; X, K2, kn2 = pose_all.run(BLV, R, cb); Y, _, _ = pose_all.run(out, R, cb); Z = skin(b, W, K2, kn2); L = b.V[:, 0] > 0
        keep = np.ones(len(b.V), bool)
        for p in b.V[ch]:
            for q in (p, p * [-1, 1, 1]): keep &= np.linalg.norm(b.V - q, axis=1) > 1e-5
        o = dump(out, 'hand_out.npz'); mir = np.array([np.linalg.norm(o.V - p * [-1, 1, 1], axis=1).argmin() for p in o.V]); sw = [o.bi[n.replace('.L', '.#').replace('.R', '.L').replace('.#', '.R')] for n in o.bones]
        print('poses %d; left against numpy %.5f; %d others moved %.6f; hand weights mirror %.6f; most bones a vertex %d' % (len(R), np.abs(Y - Z)[:, L].max(), keep.sum(), np.abs(Y - X)[:, keep].max(), np.abs(o.W[mir][:, sw] - o.W)[PALM + KN + MID + TIP].max(), (o.W > 1e-4).sum(1).max()))
