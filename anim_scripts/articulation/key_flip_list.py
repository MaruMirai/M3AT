"""Which vertices' key moves are turned round, smaller ones too (any ring vertex nearer the old file's with its x turned):
Models/unused/articulation_data/key_flips.npz, one list a key, for fix_keys.py."""
from key_ref import *
b, o = Body('v2.npz'), Body('v2old.npz'); out = {}
ring = sorted(set(int(i) for k in np.load(DATA + '/key_flips.npz').files for i in np.load(DATA + '/key_flips.npz')[k]))
for k, D in b.keys.items():
    ref, _ = on_surface(o.V, o.T, o.keys[k], b.V[ring]); e = np.linalg.norm(D[ring] - ref, axis=1); ef = np.linalg.norm(D[ring] * [-1, 1, 1] - ref, axis=1)
    out[k] = np.array([i for i, x, y in zip(ring, e, ef) if y < x - 1e-3 and abs(D[i, 0]) > 2e-3], int); print(k, len(out[k]), 'of', len(ring))
mi = mirror_map(b.V)
for k, v in out.items(): assert set(mi[v]) == set(v), k
np.savez(DATA + '/key_flips.npz', **out)
