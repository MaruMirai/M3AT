# The face's layout in build_head.py's domain (degrees from straight ahead; u to the figure's left, v up): the right
# half's triangles, the drawn line the edge keeps near (red) and the edge's smoothed loop (green).
#   python3 anim_scripts/head_remesh/plot_layout.py <layout.npz from build_head.py plot=...> <out.png>
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

d = np.load(sys.argv[1])
V, T = d['verts'], d['tris']
fig, a = plt.subplots(figsize=(8, 10))
a.triplot(V[:, 0], V[:, 1], T, lw=0.7)
a.plot(d['G'][:, 0], d['G'][:, 1], 'r-', lw=0.5)
a.plot(d['Gh'][:, 0], d['Gh'][:, 1], 'g-', lw=0.8)
a.plot(*d['O'], 'ko')
a.set_aspect('equal')
a.set_xlabel('u (degrees toward the figure\'s left)')
a.set_ylabel('v (degrees up)')
plt.savefig(sys.argv[2], dpi=70)
