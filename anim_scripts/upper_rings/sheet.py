"""Renders the left shoulder of each posed variant side by side: the bend's profile (looking across the plane the arm
swung in, so the cap and the crease are the outline) and a view from outside and above.
  python3 sheet.py <out.png> <name> ... [-- <pose name> ...]   (pose names from pose_variants.py; '@' clip frames too)"""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, '../forearm_twist')]
from common import shots
ROOT = os.path.abspath(os.path.join(HERE, '../..')); D = os.path.join(ROOT, 'Models/unused/upper_rings_data')
a = sys.argv[1:]; out = a[0]; names = a[1:a.index('--')] if '--' in a else a[1:]
want = a[a.index('--') + 1:] if '--' in a else ['side 120', 'forward 90', 'forward 120', 'across 90 (60 past forward)', 'back 60', 'forward 150, least roll', 'work_drum@12', 'aim_Gun_SmokeLauncher@4']
P = {n: np.load(os.path.join(D, 'posed_%s.npz' % n)) for n in names}; B = {n: np.load(os.path.join(D, n + '.npz')) for n in names}
pn = list(P[names[0]]['names']); kn = list(P[names[0]]['bones']); b0 = B[names[0]]; bi = {n: i for i, n in enumerate(b0['bones'])}
h, e = b0['M'][bi['upper_arm.L']][:3, 3], b0['M'][bi['forearm.L']][:3, 3]; ax0 = (e - h) / np.linalg.norm(e - h)
rows = []
for w in want:
    i = pn.index(w); K = P[names[0]]['K'][i].astype(float); Ku = K[kn.index('upper_arm.L')]
    p0 = Ku @ np.append(h, 1); ax = Ku[:, :3] @ ax0; n = np.cross(ax0, ax)
    n = n / np.linalg.norm(n) if np.linalg.norm(n) > 0.05 else np.array([0, 1.0, 0])
    if n[1] < 0: n = -n   # look from the front half where it can
    out_dir = ax0 - ax; out_dir = out_dir / np.linalg.norm(out_dir) if np.linalg.norm(out_dir) > 0.05 else np.array([0, 0, 1.0])
    v2 = -(out_dir + 0.6 * n); v2 /= np.linalg.norm(v2)   # looking in from outside the bend, a little to the front
    ctr = p0 + 0.25 * ax
    VW = [n, v2] if os.environ.get('BENDVIEW') else [np.array([0, 1.0, -0.15]), np.array([-1.0, 0.1, -0.15]), np.array([0, -1.0, -0.15])]
    rows.append((w, [(P[m]['X'][i].astype(float), B[m]['T'], ctr, None) for m in names], VW))
# shots() takes one set of views for all rows; render each row on its own and stack them
from PIL import Image
parts = []
for k, (w, cells, views) in enumerate(rows):
    f = os.path.join(D, '_row%d.png' % k); shots(f, [(w, cells)], names, [tuple(v) for v in views], float(os.environ.get('SCALE', 6.0)), 250); parts.append(Image.open(f))
W = max(p.size[0] for p in parts); im = Image.new('RGB', (W, sum(p.size[1] - (20 if j else 0) for j, p in enumerate(parts))), 'white'); y = 0
for j, p in enumerate(parts):
    c = p if j == 0 else p.crop((0, 20, p.size[0], p.size[1])); im.paste(c, (0, y)); y += c.size[1]; os.remove(os.path.join(D, '_row%d.png' % j))
im.save(out); print('saved', out, im.size)
