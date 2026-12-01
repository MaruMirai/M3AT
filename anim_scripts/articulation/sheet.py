"""Pictures of variants side by side: rows poses, columns variants, two views each, with what each measures."""
import numpy as np, os, json, subprocess, tempfile, sys
from PIL import Image, ImageDraw, ImageFont
from lab import *
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/night_weights'))
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
OUT = os.path.join(ROOT, 'previews/night_2026-12-01/articulation')
F, S_, B_ = (0, 1, 0), (-1, 0, 0), (0, -1, 0)   # looking from the front, the left side, the back
VIEW = {'arm': ('upper_arm.L', 7.0, [(-0.2, 1, -0.25), (-0.3, -1, -0.3)]), 'hip': ('thigh.L', 8.5, [(-1, 0.25, -0.1), (-0.5, -1, 0.1)]),
        'both': ('spine', 9.5, [(-1, 0.25, -0.1), (0, 1, -0.2)]), 'wrist': ('hand.L', 4.5, [(0, 1, -0.2), (0, -0.4, -1)]),
        'trunk': ('spine.002', 11.0, [(-1, 0.1, 0), (0.1, 1, 0)]), 'waist': ('spine.001', 10.0, [(-1, 0.1, 0), (0.1, 1, 0)]),
        'neck': ('spine.004', 4.5, [(-1, 0.3, 0), (0.1, 1, 0)]), 'ankle': ('foot.L', 5.0, [(-1, 0.2, -0.1), (0.4, 1, -0.2)]),
        'knee': ('shin.L', 7.5, [(-1, 0.2, 0), (-0.4, -1, 0)])}
def sheet(file, rows, variants, centre, note=None, size=250):
    """rows: [(label, kind, pose index)]; variants: [(label, X [poses, V, 3], T)]; centre(kind, i): the framed point.
    note(variant k, pose i): a line of text under the variant's pictures."""
    tmp = tempfile.mkdtemp(); J = {}; shots = []
    for k, (lab, X, T) in enumerate(variants):
        J['T%d' % k] = T
        for r, (_, kind, i) in enumerate(rows):
            J['m%d_%d' % (k, i)] = X[i]; _, scale, dirs = VIEW[kind]
            for j, d in enumerate(dirs):
                shots.append(dict(mesh='m%d_%d' % (k, i), T='T%d' % k, centre=list(map(float, centre(kind, i))), dir=d, scale=scale, out=os.path.join(tmp, '%d_%d_%d.png' % (k, r, j))))
    np.savez(os.path.join(tmp, 'j.npz'), **J); json.dump(shots, open(os.path.join(tmp, 's.json'), 'w'))
    o = subprocess.run([BL, '-b', '--factory-startup', '--python', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'render_posed.py'), '--',
                        os.path.join(tmp, 'j.npz'), os.path.join(tmp, 's.json')], capture_output=True, text=True)
    assert 'RENDERED' in o.stdout, o.stdout[-2000:] + o.stderr[-2000:]
    f = ImageFont.load_default(13); w = 2 * size + 6; h = size + (18 if note else 2)
    im = Image.new('RGB', (w * len(variants), 22 + h * len(rows)), 'white'); d = ImageDraw.Draw(im)
    for k, v in enumerate(variants):
        d.text((k * w + 4, 4), v[0], fill=(0, 0, 0), font=f)
        for r, (lab, kind, i) in enumerate(rows):
            for j in range(2):
                im.paste(Image.open(os.path.join(tmp, '%d_%d_%d.png' % (k, r, j))).convert('RGB').resize((size, size)), (k * w + j * size, 22 + r * h))
            if k == 0: d.text((6, 26 + r * h), lab, fill=(255, 235, 90), font=f)
            if note: d.text((k * w + 4, 22 + r * h + size + 1), note(k, i), fill=(40, 40, 40), font=f)
    p = file if os.path.isabs(file) else os.path.join(OUT, file); im.save(p); print('saved', p, im.size)
def centre_of(p):
    return lambda kind, i: p.x[VIEW[kind][0]][i]
def kind_of(name): return name.split()[0] if name.split()[0] in VIEW else 'arm'

class Meter:
    """Body volume against rest and the share of the surface near a joint buried in the posed body (not the rest pose's)."""
    def __init__(self, V, T, per_area=8.0):
        from nw import winding32, tri_samples
        self.w, self.T, self.V = winding32, T, V; self.ti, self.ba = tri_samples(V, T, per_area); self.v0 = volume(V, T)
        self.rest = np.einsum('ij,ijk->ik', self.ba, V[T[self.ti]])
    def vol(self, P): return 100 * (volume(P, self.T) / self.v0 - 1)
    def buried(self, P, at, r=3.0):
        m = np.linalg.norm(self.rest - at, axis=1) < r; N = tri_normals(P, self.T); N = N / (np.linalg.norm(N, axis=1)[:, None] + 1e-12)
        S = np.einsum('ij,ijk->ik', self.ba[m], P[self.T[self.ti[m]]])
        return 100 * (self.w(P, self.T, S + 0.01 * N[self.ti[m]]) > 0.75).mean()
