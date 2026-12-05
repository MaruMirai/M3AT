"""The v2 body's thumb weights, after Maru rebuilt the thumb by hand (2026-12-02: the palm hole round its base 7 round,
one ring of 6 past the thumb's middle joint, a capped tip of 3) and its weights came out as a leftover mix (one ring
partly thumb.L, partly thumb.L.001). Here each ring gets one even mix, as the fingers got in fingers.py, and the mixes
are scored over the clips. Left side numbers; the right is mirrored by place.
  python3 thumb_weights.py prep            dump Models/v2body.blend and pose every third clip frame (the bones only)
  python3 thumb_weights.py score           the variants' folds, stretch and thumb thickness over those frames
  python3 thumb_weights.py sheet [name..]  pictures of the thumb in chosen frames, now against the variants
  python3 thumb_weights.py write <name> <out.blend>   that variant into a copy of v2body.blend, checked"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../forearm_twist'))
from common import *
HOLE = [306, 477, 476, 313, 427, 426, 425]       # the palm's loop round the thumb's base (476, 477 the web)
WEB = [476, 477]                                  # hole corners joined to the index finger's knuckle ring
RING = [339, 343, 344, 347, 473, 474]             # past thumb.L.001's head
TIP = [345, 346, 475]
THUMB = HOLE + RING + TIP
BLV = os.environ.get('THUMB_BLEND', BLV)        # an Object Mode copy when Maru's file was saved in Edit Mode
DUMP, ALL = os.path.join(FD, 'v2thumb.npz'), os.path.join(FD, 'all_thumb.npz')

def body(): return dump(BLV, 'v2thumb.npz')

def variant(b, hole, ring, web_idx=0.25, tip=1.0):
    """hole: thumb.L's share in the hole (the rest hand.L; web corners keep web_idx of hand.L.001 and take half the
    hole's thumb share); ring: thumb.L's share in the ring (the rest .001); tip: .001's share at the tip."""
    W = b.W.copy(); j = b.bi
    def put(vs, **w):
        W[vs] = 0
        for n, x in w.items(): W[np.ix_(vs, [j[n.replace('_', '.').replace('.L', '.L')]])] = x
    hl = [v for v in HOLE if v not in WEB]
    W[hl] = 0; W[hl, j['hand.L']] = 1 - hole; W[hl, j['thumb.L']] = hole
    W[WEB] = 0; W[WEB, j['hand.L.001']] = web_idx; W[WEB, j['thumb.L']] = hole / 2; W[WEB, j['hand.L']] = 1 - web_idx - hole / 2
    if 'thumb.L.001' not in j: ring, tip = 1, 0      # Maru's one-bone thumb (2026-12-02, 15:39): all past the base on thumb.L
    W[RING] = 0; W[RING, j['thumb.L']] = ring
    W[TIP] = 0; W[TIP, j['thumb.L']] = 1 - tip
    if 'thumb.L.001' in j: W[RING, j['thumb.L.001']] = 1 - ring; W[TIP, j['thumb.L.001']] = tip
    return W

def variants(b):
    out = {'now': b.W}
    if 'thumb.L.001' not in b.bi:
        for h in (0.3, 0.5, 0.7):
            out['one bone, hole %.1f' % h] = variant(b, h, 1)
        out['one bone, hole 0.5 web 0'] = variant(b, .5, 1, web_idx=0)
        return out
    for h in (0.3, 0.5):
        for r in (0.0, 0.3, 0.5):
            out['hole %.1f ring %.1f' % (h, r)] = variant(b, h, r)
    out['hole 0.5 ring 0.5 web 0'] = variant(b, .5, .5, web_idx=0)
    return out

def skin(b, W, K, kn):
    ki = [kn.index(n) for n in b.bones]
    return np.einsum('vb,pbij,vj->pvi', W, K[:, ki].astype(float), np.c_[b.V, np.ones(len(b.V))], optimize=True)

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        b = body(); RC, cb, ci, fr, cn = clips(); ids = np.arange(0, len(RC), 3)
        X, K, kn = pose_all.run(BLV, RC[ids], cb); np.savez(ALL, K=K, bones=np.array(kn), clip=ci[ids], frame=fr[ids], clips=np.array(cn), X=X[:, b.V[:, 0] > 6.5])
        print('posed', len(ids), 'thumb bones in clips:', [n for n in cb if 'thumb' in n])
        ki = {n: i for i, n in enumerate(kn)}; R = lambda n: K[:, ki[n], :, :3].astype(float)
        if 'thumb.L.001' not in ki: print('thumb.L on hand percentiles 50/90/99/max', np.percentile(angle(matq(np.einsum('pji,pjk->pik', R('hand.L'), R('thumb.L')))), [50, 90, 99, 100]).round(1)); sys.exit()
        a1 = angle(matq(np.einsum('pji,pjk->pik', R('hand.L'), R('thumb.L')))); a2 = angle(matq(np.einsum('pji,pjk->pik', R('thumb.L'), R('thumb.L.001'))))
        for n, a in (('thumb.L on hand', a1), ('thumb.L.001 on thumb.L', a2)): print(n, 'percentiles 50/90/99/max', np.percentile(a, [50, 90, 99, 100]).round(1))

def region(b):
    """Triangles of the thumb and the palm round it (every triangle touching the thumb's vertices), and the thumb's
    closed shell: its own triangles plus a fan over the hole from the hole's middle, for a volume."""
    S = set(THUMB); T = b.T[[bool(set(t) & S) for t in b.T]]
    inner = set(RING + TIP); shell = b.T[[set(t) <= set(THUMB) and bool(set(t) & inner) for t in b.T]]
    return T, shell
def volume(X, shell, hole):
    c = X[:, hole].mean(1, keepdims=True)
    a, bb, cc = X[:, shell[:, 0]] - c, X[:, shell[:, 1]] - c, X[:, shell[:, 2]] - c
    return np.abs(np.einsum('pti,pti->pt', a, np.cross(bb, cc)).sum(1)) / 6
def score(b, A):
    K, kn = A['K'], list(A['bones']); T, shell = region(b); used = np.unique(T); new = -np.ones(len(b.V), int); new[used] = np.arange(len(used))
    from scan import measures
    c = type('B', (), dict(V=b.V[used], T=new[T], E=np.array(sorted({tuple(sorted((new[t[i]], new[t[i - 1]]))) for t in T for i in range(3)})), head=b.head))
    ki = {n: i for i, n in enumerate(kn)}; R = lambda n: K[:, ki[n], :, :3].astype(float)
    bend = angle(matq(np.einsum('pji,pjk->pik', R('hand.L'), R('thumb.L'))))
    if 'thumb.L.001' in ki: bend = np.maximum(bend, angle(matq(np.einsum('pji,pjk->pik', R('thumb.L'), R('thumb.L.001')))))
    m = bend > 40; v0 = volume(b.V[None], shell, HOLE)[0]; res = {}
    print('frames', len(K), 'thumb bent over 40:', int(m.sum()))
    for lab, W in variants(b).items():
        X = skin(b, W, K, kn); (fold, L, sp, ar), E, pairs = measures(c, X[:, used]); f = fold.sum(1); s = np.sort(L, 1); v = volume(X, shell, HOLE) / v0
        res[lab] = X
        print('%-26s folds all %.3f bent %.3f | stretch top3 bent %.2f | shortest edges bent %.2f | spikes p99 %.2f | volume bent mean %.2f worst 1%% %.2f max %.2f' % (
            lab, f.mean(), f[m].mean(), s[m][:, -3:].mean(), s[m][:, :3].mean(), np.percentile(np.sort(sp, 1)[:, -3:].mean(1), 99), v[m].mean(), np.percentile(v[m], 1), v.max()))
    return res, bend
if __name__ == '__main__' and sys.argv[1] == 'score':
    score(body(), np.load(ALL))
WANT = ['drafted_rifle:12', 'aim_pistol:3', 'work_axe:20', 'melee_slash_1h:5', 'eat_stand:10', 'walk:3', 'rub:23', 'die:25', 'sleep~3:51', 'work_play:52']
def sheet(b, labs, want=WANT, out=None):
    A = np.load(ALL); K, kn = A['K'], list(A['bones']); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; ki = {n: i for i, n in enumerate(kn)}
    ids, names = [], []
    for w in want:
        c, f = w.split(':'); f = int(f)
        if c not in cn: continue
        k = np.where(ci == cn.index(c))[0]; k = k[np.abs(fr[k] - f).argmin()]; ids.append(k); names.append('%s:%d' % (c, fr[k]))
    K = K[ids]; V = variants(b); hand = b.V[:, 0] > 6.6; T = b.T[hand[b.T].all(1)]
    ctr = np.einsum('pij,j->pi', K[:, ki['hand.L']].astype(float), np.append((b.head['thumb.L'] + b.head['hand.L.001']) / 2, 1))
    fw = b.head['hand.L.001'] - b.head['hand.L']; fw /= np.linalg.norm(fw); z = np.array([0, 0, 1.0]); z -= (z @ fw) * fw; z /= np.linalg.norm(z); B0 = np.stack([fw, np.cross(z, fw), z], 1)
    X = {l: skin(b, V[l], K, kn) for l in labs}
    shots(out or os.path.join(ROOT, 'previews/thumb/weights.png'), [(w, [(X[l][i], T, ctr[i], K[i, ki['hand.L'], :, :3].astype(float) @ B0) for l in labs]) for i, w in enumerate(names)],
          labs, [(0, 0, -1), (0, 0, 1), (0, 1, 0)], 2.2, 170)
if __name__ == '__main__' and sys.argv[1] == 'sheet':
    sheet(body(), sys.argv[2:] or ['now', 'hole 0.3 ring 0.5', 'hole 0.5 ring 0.5', 'hole 0.5 ring 0.5 web 0'])
if __name__ == '__main__' and sys.argv[1] == 'write':
    lab, out = sys.argv[2], os.path.abspath(sys.argv[3]); b = body(); W = variants(b)[lab]; ch = np.where(np.abs(W - np.nan_to_num(b.W)).max(1) > 1e-6)[0]; use = np.where(W[ch].max(0) > 1e-5)[0]
    np.savez(os.path.join(FD, 'thumb_w.npz'), P=b.V[ch], W=W[ch][:, use], names=np.array(b.bones)[use]); print('changing', len(ch), 'left vertices:', list(ch))
    r = subprocess.run([BL_, '-b', BLV, '--python', os.path.join(HERE, 'set_fingers.py'), '--', out, os.path.join(FD, 'thumb_w.npz')], capture_output=True, text=True); print([l for l in (r.stdout + r.stderr).splitlines() if 'FINGERS' in l or 'Error' in l])
    RC, cb, *_ = clips(); R = RC[::37]; X, K, kn = pose_all.run(BLV, R, cb); Y, K2, _ = pose_all.run(out, R, cb)
    Z = skin(b, W, K, kn); left = b.V[:, 0] > 0; keep = np.ones(len(b.V), bool)
    for p in b.V[ch]:
        for q in (p, p * [-1, 1, 1]): keep &= np.linalg.norm(b.V - q, axis=1) > 1e-5
    b3 = Body(os.path.join(FD, 'v2thumb_out.npz')) if subprocess.run([BL_, '-b', out, '--python', os.path.join(HERE, '../articulation/dump.py'), '--', os.path.join(FD, 'v2thumb_out.npz')], capture_output=True).returncode == 0 else None
    mir = np.array([np.linalg.norm(b3.V - p * [-1, 1, 1], axis=1).argmin() for p in b3.V]); sw = [b3.bi[n.replace('.L', '.#').replace('.R', '.L').replace('.#', '.R')] for n in b3.bones]
    print('poses', len(R), '; left against numpy %.5f; the %d others moved %.6f; weights mirror %.6f; most bones a vertex %d' % (np.linalg.norm((Y - Z)[:, left], axis=2).max(), keep.sum(), np.nan_to_num(np.abs((Y - X)[:, keep])).max(), np.abs(b3.W[mir][:, sw] - b3.W).max(), (b3.W > 1e-4).sum(1).max()))
