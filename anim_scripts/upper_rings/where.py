"""Prints where each upper arm ring sits along the upper arm bone (left), mean and range, for dumps given."""
import numpy as np, sys
for f in sys.argv[1:]:
    d = np.load(f); V = d['V']; bn = list(d['bones']); M = d['M']; bi = {n: i for i, n in enumerate(bn)}
    h = M[bi['upper_arm.L']][:3, 3]; t = M[bi['forearm.L']][:3, 3]; ax = (t - h) / np.linalg.norm(t - h)
    R = {'hole': range(220, 228), 'shoulder': range(417, 425), 'mid': range(465, 473), 'A': range(288, 296)}
    out = []
    for k, r in R.items():
        s = (V[list(r)] - h) @ ax; c = V[list(r)].mean(0); q = V[list(r)] - c; rad = np.linalg.norm(q - np.outer(q @ ax, ax), axis=1).mean()
        out.append('%s %.2f (%.2f-%.2f) r %.2f' % (k, s.mean(), s.min(), s.max(), rad))
    print(f.split('/')[-1], ' | '.join(out))
