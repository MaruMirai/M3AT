"""Close-ups of a region in poses, for several weightings side by side: buried faces red, faces turned over blue.
  python3 render.py <out.png> <region> <pose-name-prefix or comma list of indices> <label=weights.npz|base> ..."""
import numpy as np, sys
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image, ImageDraw
from nw import *
HALF = {'shoulder': 3.2, 'hip': 4.0, 'spine': 4.5, 'neck': 2.4, 'breast': 3.2, 'wrist': 1.6, 'fingers': 1.6, 'ankle': 2.6,
        'elbow': 2.8, 'knee': 3.2, 'body': 12.0}
VIEWS = {'shoulder': [('front', 0, 0), ('side', 0, 0), ('back', 0, 0)], 'hip': [('front', 0, 0), ('side', 0, 0), ('back', 0, 0)],
         'spine': [('side', 0, 0), ('front', 0, 0)], 'neck': [('side', 0, 0), ('front', 0, 0)], 'breast': [('front', 0, 0), ('side', 0, 0)],
         'wrist': [('front', 0, 0), ('top', 0, 0), ('under', 0, 0)], 'fingers': [('front', 0, 0), ('top', 0, 0), ('under', 0, 0)],
         'ankle': [('side', 0, 0), ('left', 0, 0)], 'elbow': [('front', 0, 0), ('top', 0, 0)], 'knee': [('side', 0, 0), ('left', 0, 0)],
         'body': [('front', 0, 0), ('side', 0, 0)]}
def colours(b, meter, W, P, pose, V0=None):
    T = b.T; N = normals(P, T); V0 = b.V if V0 is None else V0
    C = P[T].mean(1)
    w = winding(P, T, C + 0.01 * N)
    Wf = b.norm(W)[T].mean(1); n0 = normals(V0, T)
    ex = np.einsum('fb,bij,fj->fi', Wf, b.K[pose, :, :3, :3], n0) + (1 - Wf.sum(1))[:, None] * n0
    col = np.tile([225, 190, 165], (len(T), 1))
    col[w > 0.75] = [220, 60, 50]; col[(ex * N).sum(1) < 0] = [60, 90, 230]
    return col
def panel(b, meter, W, pose, region, view, side=1, V0=None, width=260):
    P = b.skin(W, poses=[pose], V=V0)[0]
    z = meter.z[region] if region != 'body' else np.ones(len(b.T), bool)
    C = P[b.T].mean(1); zz = z & (C[:, 0] * side > -0.3) if region not in ('spine', 'neck', 'breast', 'body') else z
    ctr = C[zz].mean(0) if zz.any() else C.mean(0)
    R = zr.rot(view[0], view[1], view[2])
    if side < 0: R = R @ np.diag([-1, 1, 1])   # look at the right side as the left is looked at
    c = R @ ctr; h = HALF[region]
    T = b.T
    if region not in ('body', 'spine', 'breast', 'neck', 'hip'):  # just the faces near the region, so the rest doesn't hide it
        T = b.T[np.linalg.norm(C - ctr, axis=1) < h * 1.6]
        col = colours(b, meter, W, P, pose, V0)[np.linalg.norm(C - ctr, axis=1) < h * 1.6]
    else:
        col = colours(b, meter, W, P, pose, V0)
    return zr.render(P @ R.T, T, np.eye(3), box=(c[0] - h, c[0] + h, c[1] - h, c[1] + h), width=width, colors=col, cull=True)
def grid(b, meter, sets, poses, region, out, side=1, V0=None):
    rows = []
    for p in poses:
        ims = []
        for label, W in sets:
            for v in VIEWS[region]:
                ims.append(panel(b, meter, W, p, region, v, side, V0))
            ims.append(Image.new('RGB', (8, ims[-1].height), 'white'))
        r = zr.row(ims[:-1]); d = ImageDraw.Draw(r); d.text((4, 4), b.names[p][:60], fill=(255, 255, 255)); rows.append(r)
    head = Image.new('RGB', (rows[0].width, 22), 'white'); d = ImageDraw.Draw(head); x = 4
    pw = (rows[0].width + 8) // len(sets)
    for k, (label, W) in enumerate(sets): d.text((k * pw + 4, 4), label, fill=(0, 0, 0))
    im = Image.new('RGB', (rows[0].width, 22 + sum(r.height + 4 for r in rows)), 'white'); im.paste(head, (0, 0)); y = 22
    for r in rows: im.paste(r, (0, y)); y += r.height + 4
    im.save(out)
if __name__ == '__main__':
    b = Body(S + '/base.npz', S + '/K_base.npz'); m = Meter(b, 5)
    out, region, sel = sys.argv[1:4]
    poses = [int(x) for x in sel.split(',')] if sel[0].isdigit() else [i for i, n in enumerate(b.names) if n.startswith(sel)][:6]
    sets = []
    for a in sys.argv[4:]:
        label, f = a.split('=')
        sets.append((label, b.W0 if f == 'base' else np.load(f)['W']))
    grid(b, m, sets, poses, region, out)
