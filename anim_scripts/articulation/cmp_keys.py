"""The key fault: v2body.blend | v2body_night_keyfix.blend | the older file, each key at 1, at rest (front view, and from the side)."""
from sheet import *
VIEW['body'] = ('spine.001', 27.0, [(0, 1, 0), (-1, 0.4, -0.1)]); VIEW['el'] = ('forearm.L', 8.0, [(0, 1, 0), (0, 0.2, -1)])
bs = [Body('v2.npz'), Body('v2fix.npz'), Body('v2old.npz')]; lab = ['v2body.blend', 'v2body_night_keyfix.blend', 'the older file (Models/unused/v2body.blend)']
K = ['Hulk', 'Babylimbs', 'Fat', 'Male', 'Thin']; V = [(l, np.array([x.V + x.keys[k] for k in K]), x.T) for l, x in zip(lab, bs)]
rows = [(k + ' at rest', 'body', i) for i, k in enumerate(K)] + [('Hulk, the left elbow', 'el', 0)]
sheet('0_key_fault.png', rows, V, lambda kind, i: bs[0].head[VIEW[kind][0]] + (0 if kind != 'el' else 0), None, 240)
