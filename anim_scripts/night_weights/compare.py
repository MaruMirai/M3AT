"""Before/after pictures of a region: Blender (Workbench) renders of two .blend files in the region's hardest game poses,
framed on the region (left side), several views, stitched into one picture with labels; and the lab's diagnostic renders
(buried faces red, faces turned over blue) of the same.
  python3 compare.py <region> <out.png> <before.blend> <after.blend> <after weights.npz> [pose indices] [shape key]"""
import numpy as np, sys, json, subprocess, os, tempfile
from PIL import Image, ImageDraw
from nw import *
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
HALF = {'shoulder': 3.4, 'hip': 4.2, 'spine': 5.0, 'neck': 2.6, 'breast': 3.4, 'wrist': 1.7, 'fingers': 1.8, 'ankle': 2.6,
        'elbow': 2.8, 'knee': 3.2}
DIRS = {'shoulder': [(0, 1, 0), (0, -1, 0), (-1, 0, 0)], 'hip': [(-1, 0, 0), (0, 1, 0), (0, -1, 0)],
        'spine': [(-1, 0, 0), (1, 0, 0), (0, -1, 0)], 'neck': [(-1, 0, 0), (0, 1, 0), (0, -1, 0)], 'breast': [(0, 1, 0), (-1, 0, 0)],
        'wrist': [(0, 1, 0), (0, 0, -1), (0, 0, 1)], 'fingers': [(0, 1, 0), (0, 0, -1), (0, 0, 1)],
        'ankle': [(-1, 0, 0), (1, 0, 0), (0, 1, 0)], 'elbow': [(0, 1, 0), (0, 0, -1)], 'knee': [(-1, 0, 0), (1, 0, 0)]}
def pick_poses(b, region, n=5):
    iso = [i for i, x in enumerate(b.names) if x.startswith('iso:%s:' % region)][:3]
    full = [i for i, x in enumerate(b.names) if x.startswith('%s:' % region)][:2]
    return iso + full
def main(region, out, before, after, wfile, poses=None, key='', labels=('BEFORE (v2body.blend)', 'AFTER (night weights)')):
    W = np.load(wfile)['W']; kind = 'half' if W.shape[1] == 45 else 'base'
    b = Body(S + '/%s.npz' % kind, S + '/K_%s.npz' % kind); z = zones(b)[region]
    preg = 'shoulder' if region == 'breast' else region
    poses = poses or pick_poses(b, preg)
    V0 = b.V + (b.keys[key] if key else 0)
    X = b.skin(W, poses=poses, V=V0); tmp = os.path.join(tempfile.gettempdir(), 'm3at_cmp_%d' % os.getpid()); os.makedirs(tmp, exist_ok=True)
    shots = {'before': [], 'after': []}
    for k, p in enumerate(poses):
        C = X[k][b.T].mean(1); zz = z & ((b.V[b.T].mean(1)[:, 0] > -0.3) | (region in ('spine', 'neck', 'breast')))
        c = C[zz].mean(0)
        for j, d in enumerate(DIRS[region]):
            for tag in shots:
                shots[tag].append({'pose': int(p), 'centre': c.tolist(), 'dir': list(d), 'scale': 2 * HALF[region],
                                   'out': os.path.join(tmp, '%s_%d_%d.png' % (tag, k, j))})
    for tag, f in (('before', before), ('after', after)):
        json.dump(shots[tag], open(os.path.join(tmp, tag + '.json'), 'w'))
        subprocess.run([BL, '-b', f, '--python', os.path.join(os.path.dirname(__file__) or '.', 'render_blend.py'), '--',
                        S + '/poses.npz', os.path.join(tmp, tag + '.json')] + ([key] if key else []), capture_output=True)
    nv = len(DIRS[region]); size = 300; pad = 6
    im = Image.new('RGB', (2 * nv * size + 3 * pad, 24 + len(poses) * (size + pad)), 'white'); d = ImageDraw.Draw(im)
    d.text((4, 6), labels[0], fill=(0, 0, 0)); d.text((nv * size + 2 * pad + 4, 6), labels[1], fill=(0, 0, 0))
    for k, p in enumerate(poses):
        y = 24 + k * (size + pad)
        for t, tag in enumerate(('before', 'after')):
            for j in range(nv):
                q = Image.open(os.path.join(tmp, '%s_%d_%d.png' % (tag, k, j))).resize((size, size))
                im.paste(q, (t * (nv * size + 2 * pad) + j * size, y))
        d.text((4, y + 4), b.names[p][:70] + ((' [%s]' % key) if key else ''), fill=(255, 255, 0))
    im.save(out); print('saved', out)
if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1], a[2], a[3], a[4], [int(x) for x in a[5].split(',')] if len(a) > 5 and a[5] else None, a[6] if len(a) > 6 else '',
         tuple(a[7].split('|')) if len(a) > 7 else ('BEFORE (v2body.blend)', 'AFTER (night weights)'))
