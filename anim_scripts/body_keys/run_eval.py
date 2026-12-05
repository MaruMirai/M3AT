"""Poses each body shape (bake_shape.py's copies) through clip frames on the real rig and counts the skin's faults
against the basic body: folded triangles (turned over against their main bone's turn) and squashed ones (under a fifth
of their rest area). python3 run_eval.py <in.blend> <work dir> <step> [key:mode ...]"""
import sys, os, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '../..'))
sys.path.insert(0, os.path.join(HERE, '../forearm_twist')); import pose_all
BL = pose_all.BL
src, work, step = sys.argv[1], sys.argv[2], int(sys.argv[3]); jobs = sys.argv[4:]
os.makedirs(work, exist_ok=True)
C = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R = C['R'][::step]; bones = list(C['bones'])
clip = C['clip'][::step]; frame = C['frame'][::step]; cn = [str(n) for n in C['names']]
def bake(key, mode):
    f = os.path.join(work, '%s_%s.blend' % (key, mode))
    if not os.path.exists(f):
        o = subprocess.run([BL, '-b', src, '--python', os.path.join(HERE, 'bake_shape.py'), '--', f, key, mode], capture_output=True, text=True); assert 'BAKED' in o.stdout, o.stdout[-2000:]
    d = os.path.join(work, '%s_%s_dump.npz' % (key, mode))
    if not os.path.exists(d):
        o = subprocess.run([BL, '-b', f, '--python', os.path.join(ROOT, 'anim_scripts/articulation/dump.py'), '--', d], capture_output=True, text=True); assert 'DUMPED' in o.stdout
    return f, np.load(d)
def faults(f, dm):
    out = os.path.join(work, os.path.basename(f)[:-6] + '_faults.npz')
    if os.path.exists(out): return np.load(out)
    X, K, names = pose_all.run(f, R, bones, jobs=8)
    V, T, W = dm['V'], dm['T'], dm['W']; assert list(dm['bones']) == list(names)
    dom = (W[T[:, 0]] + W[T[:, 1]] + W[T[:, 2]]).argmax(1)
    def nrm(P):
        n = np.cross(P[..., T[:, 1], :] - P[..., T[:, 0], :], P[..., T[:, 2], :] - P[..., T[:, 0], :]); return n
    n0 = nrm(V); a0 = np.linalg.norm(n0, axis=1)
    flips = np.zeros((len(X), len(T)), bool); squash = np.zeros_like(flips)
    for s in range(0, len(X), 500):
        P = X[s:s + 500].astype(float); n = nrm(P); rot = K[s:s + 500][:, dom, :3, :3].astype(float)
        ref = np.einsum('ptij,tj->pti', rot, n0)
        flips[s:s + 500] = np.einsum('pti,pti->pt', n, ref) < 0
        squash[s:s + 500] = np.linalg.norm(n, axis=2) < 0.2 * a0
    np.savez(out, flips=flips, squash=squash, dom=dom, names=np.array(names)); return np.load(out)
for j in jobs:
    key, mode = j.split(':'); f, dm = bake(key, mode); F = faults(f, dm)
    print('%-16s %-6s folded tri-poses %7d (poses with any %5d)  squashed %7d (poses %5d)' % (key, mode, F['flips'].sum(), F['flips'].any(1).sum(), F['squash'].sum(), F['squash'].any(1).sum()), flush=True)
