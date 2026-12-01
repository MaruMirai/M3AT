"""Finds shape key moves whose x looks flipped: at each vertex, whether turning x round would bring its move nearer its
neighbours' (those not themselves suspected), and by how much. Also each key's mirror error. (The v2 body's elbow rings.)
  python key_signs.py [dump.npz]"""
import sys
from fit import *
def suspects(b, D, nb, rounds=6, least=0.15):
    bad = np.zeros(len(D), bool)
    for _ in range(rounds):
        Dx = np.where(bad, -D[:, 0], D[:, 0]); new = bad.copy()
        for i in range(len(D)):
            if abs(b.V[i, 0]) < 0.05: continue   # the middle line has no side
            m = np.mean([Dx[j] for j in nb[i]])
            here = abs(D[i, 0] - m); turned = abs(-D[i, 0] - m); new[i] = here - turned > least
        if (new == bad).all(): break
        bad = new
    return bad
def edges_of(b):
    nb = [[] for _ in b.V]
    for i, j in b.E: nb[i].append(j); nb[j].append(i)
    return nb
if __name__ == '__main__':
    b = Body(sys.argv[1] if len(sys.argv) > 1 else 'v2.npz'); mi = mirror_map(b.V); nb = edges_of(b)
    for k, D in b.keys.items():
        bad = np.where(suspects(b, D, nb))[0]; me = np.abs(D[mi] * [-1, 1, 1] - D).max()
        print('%-12s mirror error %.3f, suspected %3d: in the locked rings %d; left %s' % (k, me, len(bad), sum(i in KEEP for i in bad), [int(i) for i in bad if b.V[i, 0] > 0][:30]))
