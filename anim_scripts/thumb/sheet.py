import sys, numpy as np; sys.path.insert(0, '.')
from common import shots
S = sys.argv[1]; names = sys.argv[3:]; cells = []
for n in names:
    d = np.load(f'{S}/{n}.npz'); V, T = d['V'], d['T']; hand = V[:, 0] > 6.9; TT = T[hand[T].all(1)]
    cells.append((V, TT, np.array([8.4, 0.9, 15.7]), None))
shots(sys.argv[2], [(n, [c]) for n, c in zip(names, cells)], ["front | back | top | bottom | tip-on"], [(0, 1, 0), (0, -1, 0), (0, 0, -1), (0, 0, 1), (-1, 0, 0)], 2.6, 260)
