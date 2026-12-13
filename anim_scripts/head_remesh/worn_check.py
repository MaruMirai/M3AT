"""blender -b --python anim_scripts/head_remesh/worn_check.py -- <chibi folder> [--style Humanoid] [--shrink s] [--pull <out folder>] garment ...

How far the head comes through head wear as the game draws it, from an export's files (skin.txt and garment_*.txt, game
space, cells): the body's head and each garment each take their own key mix, as SkinnedFigure does: the style's key
whole (none for the chibi) and the Shrinkhead key at the style's own head size (skin.txt's style line; 0 for the chibi;
--shrink to try another), the garment's Shrinkhead key replaced by the head's even shrink by its weight on the head
bone (EvenShrink.cs). Head samples off the face need SKIN_CLEAR in front of them; on the face, CLEAR (the face layers'
lift). Reports per garment the worst shortfall and where, in rig units (as face_pull.py) and cells. Made 2026-12-13 for
the Blindfold's strap, sunk in the back of the Humanoid head though clear of the chibi's at rest.
--pull (with --style): pulls each garment out where it is short, as face_pull.py does (each shortfall pulls the points
near where it meets the garment out along the head's normal, a smooth falloff to RADIUS, rounds until clear), and writes
the garment file to <out folder> with the move added to its style key; style_keys_to_glb.py then puts that key into the
garment's .glb as its own, which the export takes over any it would fit. The chibi's shape is left as it is."""
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
folder = argv.pop(0)
style, shrink = None, None
if '--style' in argv:
    i = argv.index('--style'); style = argv[i + 1]; del argv[i:i + 2]
pull = None
if '--pull' in argv:
    i = argv.index('--pull'); pull = argv[i + 1]; del argv[i:i + 2]
if '--shrink' in argv:
    i = argv.index('--shrink'); shrink = float(argv[i + 1]); del argv[i:i + 2]
names = argv
UNIT = 0.0424          # cells a rig unit (the export's scale, about)
CLEAR = 0.09 * UNIT    # cells: the face layers' lift and a little (face_pull.py's CLEAR)
SKIN_CLEAR = 0.03 * UNIT
LOOK = 1.0 * UNIT
HEAD_ONLY = 0.99
RADIUS = 0.9 * UNIT    # cells: a pull fades to nothing this far from where it pulls (face_pull.py's, for the Blindfold)
ROUNDS = 20
EAR_X = 0.17           # cells off the middle on the chibi's head where the ears start; scaled with the head's shrink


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


def newkey(old, D):
    """A style key's d lines: its old moves plus D (cells), for every vertex either moves."""
    out = []
    for i in range(len(D)):
        m = old.get(i, np.zeros(3)) + D[i]
        if np.abs(m).max() > 1e-7:
            out.append('d %d %.5f %.5f %.5f\n' % (i, m[0], m[1], m[2]))
    return out


def moved(v, keys, mix):
    out = v.copy()
    for name, amount in mix:
        for i, d in keys.get(name, {}).items():
            out[i] += d * amount
    return out


bv, bf, bw, bkeys, head_bone, styles = read(folder + '/skin.txt')
s = shrink if shrink is not None else (styles.get(style, 0.0) if style else 0.0)
mix = ([(style, 1.0)] if style else []) + [('ShrinkHead', s)]
headv = np.array([i for i in range(len(bv)) if bw[i].get(head_bone, 0) >= HEAD_ONLY])
# the head's even shrink under the whole key (EvenShrink.HeadScaleOf)
sh = np.array([bkeys['ShrinkHead'].get(i, np.zeros(3)) for i in range(len(bv))])
R = bv[headv]; Mv = R + sh[headv]
rm, mm = R.mean(0), Mv.mean(0)
scale = ((R - rm) * (Mv - mm)).sum() / ((R - rm) ** 2).sum()
shift = mm - scale * rm
BV = moved(bv, bkeys, mix)
# the head's triangles (every corner the head's) as samples, with their normals
hs = set(headv.tolist())
T = np.array([t for t in bf if all(c in hs for c in t)])
bary = [(a / 6, b / 6, 1 - a / 6 - b / 6) for a in range(7) for b in range(7 - a)]
S, N = [], []
for t in T:
    A, B, C = BV[t]
    n = np.cross(B - A, C - A); n /= max(np.linalg.norm(n), 1e-12)
    for u, vv, ww in bary:
        S.append(u * A + vv * B + ww * C); N.append(n)
S, N = np.array(S), np.array(N)
# game space: +y up, the face toward +z (the loader mirrors z); the face where the face patch is, roughly
top, low = BV[headv][:, 1].max(), BV[headv][:, 1].min()
face = (S[:, 2] > 0.06) & (S[:, 1] > low + 0.02) & (S[:, 1] < low + 0.24)
ears = np.abs(S[:, 0]) > EAR_X * (1 + (scale - 1) * s)   # (thin: a look in passes through to the hat beyond)
want = np.where(face, CLEAR, SKIN_CLEAR)


def shortfalls(GV, gf):
    """(shortfall, head sample, sample index, where it meets the garment) for each head sample, ears left out."""
    bvh = BVHTree.FromPolygons([Vector(p) for p in GV], gf.tolist(), all_triangles=True)
    found = []
    for k, (p, n) in enumerate(zip(S, N)):
        if ears[k]:
            continue
        hin = bvh.ray_cast(Vector(p + n * 1e-5), Vector(-n), LOOK)
        if hin[0] is not None:
            found.append((hin[3] + want[k], p, k, np.array(hin[0]))); continue
        hout = bvh.ray_cast(Vector(p - n * 1e-5), Vector(n), want[k])
        if hout[0] is not None:
            found.append((want[k] - hout[3], p, k, np.array(hout[0])))
    return found


def smooth(t):
    t = np.clip(t, 0, 1)
    return 1 - (3 * t * t - 2 * t ** 3)


print('WORN %s at ShrinkHead %.2f (head even shrink %.3f): %d head samples' % (style or 'chibi', s, scale, len(S)))
for name in names:
    gv, gf, gw, gkeys, _, _ = read('%s/garment_%s.txt' % (folder, name))
    gkeys_raw = gkeys
    gsh = {}
    for i in range(len(gv)):
        share = min(1.0, gw[i].get(head_bone, 0.0)) if i < len(gw) else 0.0
        base = gkeys.get('ShrinkHead', {}).get(i, np.zeros(3))
        gsh[i] = base * (1 - share) + ((scale - 1) * gv[i] + shift) * share
    gkeys = dict(gkeys); gkeys['ShrinkHead'] = gsh
    GV = moved(gv, gkeys, mix)
    short = shortfalls(GV, gf)
    if not short:
        print('  %-22s clear' % name); continue
    d = np.array([x[0] for x in short]); P = np.array([x[1] for x in short])
    back = (P[:, 2] < -0.05).sum()
    worst = P[d.argmax()]
    print('  %-22s short %.3f units (%.4f cells) at %d samples (%d at the back); worst at height %.3f, %s'
          % (name, d.max() / UNIT, d.max(), len(d), back, worst[1] - low, 'back' if worst[2] < -0.05 else 'front' if worst[2] > 0.05 else 'side'))
    if pull is None or not style:
        continue
    P = GV.copy()
    for r in range(ROUNDS):
        found = shortfalls(P, gf)
        if not found or max(f[0] for f in found) < 1e-3 * UNIT:
            break
        best = np.zeros(len(P)); move = np.zeros_like(P)
        for sh_, p, k, at in found:
            f = smooth(np.linalg.norm(P - at, axis=1) / RADIUS) * sh_ * 1.05
            better = f > best
            best[better] = f[better]; move[better] = np.outer(f[better], N[k])
        P = P + move
    left = shortfalls(P, gf)
    D = P - GV
    moved_n = (np.linalg.norm(D, axis=1) > 1e-6).sum()
    print('    pulled: %d of %d points, most %.3f units; short after %.3f units'
          % (moved_n, len(P), np.linalg.norm(D, axis=1).max() / UNIT, max((f[0] for f in left), default=0.0) / UNIT))
    # the garment file again, its style key's moves with D added (every vertex that moves gets a d line)
    old = gkeys_raw[style] if style in gkeys_raw else {}
    lines, inkey, done = [], False, False
    for line in open('%s/garment_%s.txt' % (folder, name)):
        p_ = line.split()
        if p_ and p_[0] == 'key':
            if inkey and not done:
                lines += newkey(old, D); done = True
            inkey = p_[1] == style
            lines.append(line)
            continue
        if inkey and p_ and p_[0] == 'd':
            continue
        if inkey and p_ and p_[0] not in ('d', 'db', 'dc'):
            if not done:
                lines += newkey(old, D); done = True
            inkey = False
        lines.append(line)
    if inkey and not done:
        lines += newkey(old, D); done = True
    assert done, (name, 'has no %s key line' % style)
    open('%s/garment_%s.txt' % (pull, name), 'w').writelines(lines)
