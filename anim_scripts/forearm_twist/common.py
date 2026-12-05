"""Shared by the forearm work: the test poses (the left arm's wrist and forearm, one or two joints at a time), a picture
sheet, and reading a file's dump. Blender's world space and units; Data: Models/unused/forearm_twist_data/."""
import numpy as np, os, sys, json, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, '../articulation'), os.path.join(HERE, '../night_weights'), HERE]
from lab import *
import pose_all
FD = os.path.join(ROOT, 'Models/unused/forearm_twist_data'); OUT = os.path.join(ROOT, 'previews/forearm_twist'); U = os.path.join(ROOT, 'Models/unused/')
BLV = os.path.join(ROOT, 'Models/v2body.blend')
def dump(file, name):
    p = os.path.join(FD, name)
    if not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(file):
        o = subprocess.run([BL_, '-b', file, '--python', os.path.join(HERE, '../articulation/dump.py'), '--', p], capture_output=True, text=True); assert 'DUMPED' in o.stdout, o.stdout[-1500:]
    return Body(p)
BL_ = pose_all.BL
def clips():
    D = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); return D['R'], list(D['bones']), D['clip'], D['frame'], [str(n) for n in D['names']]
def poses(b):
    """{name: turns} as world turns R [P, bones, 3, 3] on the clips' bones. Roll is about the forearm's line (+ as a right
    hand screw towards the hand), bend about level axes across it."""
    _, bones, *_ = clips(); par = {}
    for n in bones:
        p = b.parent[b.bi[n]] if n in b.bi else -1
        while p >= 0 and b.bones[p] not in bones and not (b.bones[p].startswith('arm_aim')): p = b.parent[p]
        par[n] = b.bones[p] if p >= 0 and b.bones[p] in bones else None
    for s in 'LR':
        par['upper_arm.' + s] = 'shoulder.' + s; par['forearm.' + s] = 'upper_arm.' + s; par['shoulder.' + s] = 'spine.003'
    order = list(bones); fore = b.head['hand.L'] - b.head['forearm.L']; fore /= np.linalg.norm(fore); arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm)
    hinge = -np.array([0.38, -0.21, 0.90]); hinge -= (hinge @ fore) * fore; hinge /= np.linalg.norm(hinge)
    up = np.array([0, 0, 1.0]); flex = np.cross(fore, up); flex /= np.linalg.norm(flex); dev = np.cross(flex, fore)
    P = []
    def add(n, **t): P.append((n, {k.replace('_', '.', 0): v for k, v in t.items()}))
    def H(m): return {'hand.L': m}
    P.append(('rest', {}))
    for d in (45, 90, -45, -90, -135): P.append(('hand roll %d' % d, H(axm(fore, d))))
    for d in (70, -70): P.append(('wrist flex %d' % d, H(axm(flex, d))))
    for d in (45, -45): P.append(('wrist side %d' % d, H(axm(dev, d))))
    P.append(('wrist roll -90 flex 60', H(axm(flex, 60) @ axm(fore, -90))))
    P.append(('elbow 90', {'forearm.L': axm(hinge, 90)}))
    P.append(('elbow 90 hand roll -90', {'forearm.L': axm(hinge, 90), 'hand.L': axm(fore, -90)}))
    for d in (-60, -90): P.append(('forearm roll %d' % d, {'forearm.L': axm(fore, d)}))
    P.append(('forearm roll -70 elbow 90', {'forearm.L': axm(hinge, 90) @ axm(fore, -70)}))
    P.append(('forearm roll -70 hand roll -70', {'forearm.L': axm(fore, -70), 'hand.L': axm(fore, -70)}))
    Rs = []
    for _, t in P:
        R = {}
        for n in order: R[n] = (R[par[n]] if par[n] in R else np.eye(3)) @ t.get(n, np.eye(3))
        Rs.append([R[n] for n in order])
    return [n for n, _ in P], np.array(Rs), order
def shots(file, rows, cols, views, scale, size=230, label=None):
    """rows: [(label, [per column (X [V, 3], T, centre, frame 3x3 or None)])]; cols: names; views: directions looked along,
    in the frame's axes (None: the world's)."""
    from PIL import Image, ImageDraw, ImageFont
    tmp = tempfile.mkdtemp(); J, S = {}, []
    for r, (lab, cells) in enumerate(rows):
        for c, (X, T, ctr, fr) in enumerate(cells):
            J['m%d_%d' % (r, c)] = X; J['T%d_%d' % (r, c)] = T
            for j, d in enumerate(views):
                d = np.array(d, float) if fr is None else fr @ np.array(d, float)
                S.append(dict(mesh='m%d_%d' % (r, c), T='T%d_%d' % (r, c), centre=[float(v) for v in ctr], dir=[float(v) for v in d], scale=scale, out=os.path.join(tmp, '%d_%d_%d.png' % (r, c, j))))
    np.savez(os.path.join(tmp, 'j.npz'), **J); json.dump(S, open(os.path.join(tmp, 's.json'), 'w'))
    o = subprocess.run([BL_, '-b', '--factory-startup', '--python', os.path.join(HERE, '../articulation/render_posed.py'), '--', os.path.join(tmp, 'j.npz'), os.path.join(tmp, 's.json')], capture_output=True, text=True)
    assert 'RENDERED' in o.stdout, o.stdout[-2000:] + o.stderr[-2000:]
    f = ImageFont.load_default(13); w = len(views) * size + 6; n = len(cols); im = Image.new('RGB', (w * n, 20 + size * len(rows)), 'white'); d = ImageDraw.Draw(im)
    for c in range(n):
        d.text((c * w + 4, 3), cols[c], fill=(0, 0, 0), font=f)
        for r, (lab, _) in enumerate(rows):
            for j in range(len(views)): im.paste(Image.open(os.path.join(tmp, '%d_%d_%d.png' % (r, c, j))).convert('RGB').resize((size, size)), (c * w + j * size, 20 + r * size))
            d.text((c * w + 5, 23 + r * size), lab if c == 0 else '', fill=(255, 235, 90), font=f)
    p = file if os.path.isabs(file) else os.path.join(OUT, file); im.save(p); print('saved', p, im.size)
