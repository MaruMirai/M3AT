"""python3 run_fingers.py <in.blend> <out.blend>: saves the clean finger weights, writes them in and checks the result."""
from fingers import *
i, o = sys.argv[1:3]; b = Body(os.path.join(FD, 'built.npz')); names, V = variants(b); W = V['clean, half and half']; W = W[:, :len(b.bones)]; ch = np.where(np.abs(W - b.W).max(1) > 1e-6)[0]; use = np.where(W[ch].max(0) > 1e-5)[0]
np.savez(os.path.join(FD, 'fingers.npz'), P=b.V[ch], W=W[ch][:, use], names=np.array(b.bones)[use])
r = subprocess.run([BL_, '-b', i, '--python', os.path.join(HERE, 'set_fingers.py'), '--', o, os.path.join(FD, 'fingers.npz')], capture_output=True, text=True); print([l for l in (r.stdout + r.stderr).splitlines() if 'FINGERS' in l or 'Error' in l])
RC, cb, ci, fr, cn = clips(); R = RC[::41]; X, K, kn = pose_all.run(i, R, cb); Y, K2, _ = pose_all.run(o, R, cb); ki = {n: q for q, n in enumerate(kn)}
Z = np.einsum('vb,pbij,vj->pvi', W, K[:, [ki[n] for n in b.bones]].astype(float), np.c_[b.V, np.ones(len(b.V))], optimize=True); left = b.V[:, 0] > 0; keep = np.ones(len(b.V), bool)
for p in b.V[ch]:
    for q in (p, p * [-1, 1, 1]): keep &= np.linalg.norm(b.V - q, axis=1) > 1e-5
b3 = dump(o, 'final.npz'); mir = np.array([np.linalg.norm(b3.V - p * [-1, 1, 1], axis=1).argmin() for p in b3.V]); sw = [b3.bi[n.replace('.L', '.#').replace('.R', '.L').replace('.#', '.R')] for n in b3.bones]
print('poses', len(R), '; left against numpy %.5f; the %d others moved %.6f; bones the same %.6f; weights mirror %.6f; most bones a vertex %d' % (np.linalg.norm((Y - Z)[:, left], axis=2).max(), keep.sum(), np.abs((Y - X)[:, keep]).max(), np.abs(K - K2).max(), np.abs(b3.W[mir][:, sw] - b3.W).max(), (b3.W > 1e-4).sum(1).max()))
