"""blender -b --python anim_scripts/stylized/armour_fit_check.py -- <old chibi folder> <new chibi folder> garment ...

How hard garments with their own Humanoid keys (the 11 armours, the pauldrons) sit on the Humanoid body as the game
draws it at rest, on an old export's body against a new one (2026-12-15, after the Humanoid's shoulders were taken in
along the arm and the Female key's narrowed: those keys were fitted to the old shoulders). The garments are read from
each folder (old garments on the old body, new on the new: after carry_key_change.py they differ). Per body mix, as SkinnedFigure mixes: the
style's key whole, ShrinkHead at the style's shrink on the body; each body key with its Humanoid_<key> correction; the
garment its own keys of the same names (a garment's ShrinkHead kept whole: its parts off the head have no head weight,
and the collar is left out of the shoulder figures). Distances from each garment point to the body's skin, cells,
negative inside. Reports: points inside the skin (beyond SINK), and over the shoulders (garment points above the
armpit, beyond SHOULDER_X off the middle) the median and the least gap, old body / new body."""
import sys, os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index('--') + 1:]
OLD, NEW, names = argv[0], argv[1], argv[2:]

# worn_check.py's reader of an export's skin.txt / garment_*.txt (copied: importing it runs its check)
def read(path):
    v, f, w, keys, head, styles = [], [], [], {}, None, {}
    key = None
    for line in open(path):
        p = line.split()
        if not p:
            continue
        t = p[0]
        if t == 'v':
            v.append([float(x) for x in p[1:4]])
        elif t == 'f':
            f.append([int(x) for x in p[1:4]])
        elif t == 'w':
            w.append({int(p[k]): float(p[k + 1]) for k in range(1, len(p) - 1, 2)})
        elif t == 'key':
            key = p[1]
            keys[key] = {}
        elif t == 'd' and key is not None:
            keys[key][int(p[1])] = np.array([float(x) for x in p[2:5]])
        elif t in ('db', 'dc'):
            pass
        elif t == 'head':
            head = int(p[1])
        elif t == 'style':
            styles[p[1]] = float(p[3])
        elif t not in ('d',):
            key = None if t not in ('d', 'db', 'dc') else key
    return np.array(v), np.array(f), w, keys, head, styles



MIXES = [('base', {}), ('Male', {'Male': 1}), ('Female', {'Female': 1}), ('Hulk M', {'Hulk': 1, 'Male': 1}),
         ('Hulk F', {'Hulk': 1, 'Female': 1}), ('Thin F', {'Thin': 1, 'Female': 1})]
SINK = 0.002          # cells: inside by more than this counts
SHOULDER_X = 0.09     # cells off the middle
STYLE = 'Humanoid'


def shaped(v, keys, mix):
    out = v.copy()
    for k, a in mix.items():
        for i, d in keys.get(k, {}).items():
            out[i] += a * d
    return out


def body_mix(styles, mix):
    m = {STYLE: 1.0, 'ShrinkHead': styles.get(STYLE, 1.0)}
    for k, a in mix.items():
        m[k] = a
        m[STYLE + '_' + k] = a
    return m


def tree(v, f):
    return BVHTree.FromPolygons([Vector(p) for p in v], [tuple(t) for t in f])


def gaps(bt, pts):
    out = np.zeros(len(pts))
    for i, p in enumerate(pts):
        loc, nrm, _, dist = bt.find_nearest(Vector(p))
        if loc is None:
            out[i] = np.nan; continue
        out[i] = dist if (Vector(p) - loc).dot(nrm) >= 0 else -dist
    return out


bodies = {}
for tag, folder in (('old', OLD), ('new', NEW)):
    bodies[tag] = read(os.path.join(folder, 'skin.txt'))
armpit_y = None
print('%-24s %-7s %11s %19s %19s' % ('garment', 'mix', 'inside o/n', 'shoulder median o/n', 'shoulder least o/n'))
for name in names:
    garments = {tag: read(os.path.join(folder, 'garment_%s.txt' % name)) for tag, folder in (('old', OLD), ('new', NEW))}
    for label, mix in MIXES:
        row = []
        gs = {}
        for tag in ('old', 'new'):
            bv, bf, bw, bk, _, styles = bodies[tag]
            gv, gf, gw, gk, _, _ = garments[tag]
            m = body_mix(styles, mix)
            B = shaped(bv, bk, m)
            G = shaped(gv, gk, m)
            # the shoulder: the body's top beside the neck (|x| 0.09-0.13 cells, below the head) and from there out over
            # the arm's root, from 0.08 cells under that top up
            side = (np.abs(B[:, 0]) > 0.09) & (np.abs(B[:, 0]) < 0.13) & (B[:, 1] < np.percentile(B[:, 1], 88))
            top = B[side, 1].max()
            g = gaps(tree(B, bf), G)
            sh = (G[:, 1] > top - 0.08) & (G[:, 1] < top + 0.04) & (np.abs(G[:, 0]) > SHOULDER_X)
            ins = np.where(g < -SINK)[0]
            gs[tag] = g
            where = '' if not len(ins) else 'deepest %.3f at (%.2f, %.2f, %.2f)' % (g[ins].min(), *G[ins[np.argmin(g[ins])]])
            row.append((int((g < -SINK).sum()), np.nanmedian(g[sh]) if sh.any() else np.nan, np.nanmin(g[sh]) if sh.any() else np.nan, where, int(sh.sum())))
        (io, mo, lo, wo, no), (inn, mn, ln, wn, nn) = row
        fresh = (gs['new'] < -SINK) & ~(gs['old'] < -SINK)
        ax = np.abs(G[:, 0])
        parts = {'hand': ax > 0.33, 'arm': (ax > 0.15) & (ax <= 0.33), 'trunk/neck': ax <= 0.15}
        newly = ', '.join('%s %d' % (k, int((fresh & m).sum())) for k, m in parts.items() if (fresh & m).any())
        wn = ('newly inside: ' + newly + '; ' if newly else '') + wn
        print('%-24s %-7s %4d /%4d %8.4f /%8.4f %8.4f /%8.4f  [%d pts] new %s' % (name, label, io, inn, mo, mn, lo, ln, nn, wn))
