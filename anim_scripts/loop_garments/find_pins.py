"""Finds which body edge each hem point of an exported garment is on, for pinned hems (Source/PinnedHems.cs), from the
exported files alone, so it works on any garment cut from the body's faces, whoever made it.

  python3 find_pins.py <chibi folder> <out folder> [garment ...]      (the game's files: cells, the game's axes)

A vertex is on an edge if it is where the edge's two ends, both pushed out along the body's normals by one gap, would put
it: the share along the edge and the gap (0 to MOST_GAP) that come nearest, within NEAR, and nearer than any other
edge's. Not one at an end (under END_CELLS from it: the body vertex's own, posed as the body is), nor one whose weights
aren't about the ends' blended (a garment with weights of its own), nor one of a garment that isn't cut from the body (under FACED of its places are body vertices
pushed out by one gap: a mask's or a helmet's edge lies over some edge of the head by chance), nor one inside the garment (not on its rim: a whole
face's corner can stand over an edge by chance). Writes <garment>.pins for each garment with any, and prints the hem
points found, how many of the rim's points off the body's vertices were left, and the most any found point's slip
(loop_cut.py's: how far blended weights let it leave the edge as a joint bends about 60 degrees), cells."""
import os, sys
import numpy as np

NEAR = 0.0012       # cells
MOST_GAP = 0.025    # cells
END_CELLS = 0.003
FACED = 0.25        # the share of the garment's places that must be body vertices pushed out by one gap: its own faces
GAP_SLACK = (0.002, 0.0035)   # cells: how far under and over that gap a hem point's may be (hems are lifted 0.002)
WEIGHTS = 0.35      # the most the vertex's weights may differ from the ends' blended (halved sum of differences)


def read(path):
    v, w, t = [], [], []
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == 'v':
            v.append([float(x) for x in p[1:4]])
        elif p[0] == 'w':
            w.append({int(p[i]): float(p[i + 1]) for i in range(1, len(p) - 1, 2)})
        elif p[0] == 'f':
            t.append([int(x) for x in p[1:4]])
        elif p[0] == 'key':
            break
    return np.array(v), w, np.array(t)


def normals(V, T):
    n = np.zeros_like(V)
    f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    for k in range(3):
        np.add.at(n, T[:, k], f)
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    if (f * (V[T].mean(1) - V.mean(0))).sum() < 0:   # wound the other way round
        n = -n
    return n


def differ(a, b):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) / 2


def weld(V):
    index, out = {}, []
    for p in V:
        out.append(index.setdefault(tuple(np.round(p, 5)), len(index)))
    return np.array(out)


def pins_of(V, w, T, BV, bw, BN, E, inside=False):
    """inside: its points within it too, not only its rim's (an under_legwear garment, creased where the trousers' cuff
    lies on it: "rings" in garments.json)."""
    place = weld(V)
    count = {}
    for t in place[T]:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = (min(t[a], t[b]), max(t[a], t[b]))
            count[e] = count.get(e, 0) + 1
    rim = {i for e, c in count.items() if c == 1 for i in e}
    A, B = BV[E[:, 0]], BV[E[:, 1]]
    NA, NB = BN[E[:, 0]], BN[E[:, 1]]
    L = np.linalg.norm(B - A, axis=1)
    # The gap it was pushed out by: the commonest among its places that are a body vertex pushed out.
    first = np.unique(place, return_index=True)[1]
    gaps = []
    for P in V[first]:
        way = P - BV
        d = (way * BN).sum(1)
        on = (np.linalg.norm(way - BN * d[:, None], axis=1) < NEAR) & (d > 0.001) & (d < MOST_GAP)
        if on.any():
            gaps.append(float(d[on].min()))
    if not gaps:
        return [], 0
    usual = (np.bincount((np.array(gaps) / 0.0005).astype(int)).argmax() + 0.5) * 0.0005
    if sum(abs(x - usual) < 0.001 for x in gaps) < FACED * len(first):
        return [], 0
    found, left = [], 0
    for i, P in enumerate(V):
        if place[i] not in rim and not inside:
            continue
        if np.linalg.norm(P - BV, axis=1).min() > 0.15:
            continue
        # The share and the gap, found in turn (each a line's nearest point), for every edge at once.
        g = np.full(len(E), 0.004)
        for _ in range(12):
            a, b = A + NA * g[:, None], B + NB * g[:, None]
            d = b - a
            t = np.clip(((P - a) * d).sum(1) / ((d * d).sum(1) + 1e-12), 0, 1)
            base, way = A + (B - A) * t[:, None], NA + (NB - NA) * t[:, None]
            g = np.clip(((P - base) * way).sum(1) / ((way * way).sum(1) + 1e-12), 0, MOST_GAP)
        miss = np.linalg.norm(P - base - way * g[:, None], axis=1)
        k = int(np.argmin(miss))
        if miss[k] > NEAR or not usual - GAP_SLACK[0] < g[k] < usual + GAP_SLACK[1]:
            left += 1
            continue
        if min(t[k], 1 - t[k]) * L[k] < END_CELLS:
            continue   # a body vertex's own
        ea, eb = int(E[k, 0]), int(E[k, 1])
        blend = {}
        for end, share in ((ea, 1 - t[k]), (eb, t[k])):
            for bone, x in bw[end].items():
                blend[bone] = blend.get(bone, 0) + x * share
        if differ(blend, w[i]) > WEIGHTS:
            left += 1
            continue
        slip = t[k] * (1 - t[k]) * differ(bw[ea], bw[eb]) * L[k]
        found.append((i, ea, eb, float(t[k]), float(g[k]), slip, place[i]))
    return found, left


if __name__ == '__main__':
    chibi, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    BV, bw, BT = read(os.path.join(chibi, 'skin.txt'))
    BN = normals(BV, BT)
    # The body's vertices on a texture seam are one place: edges by place, so a hem point isn't given two edges alike.
    E = np.array(sorted({(min(t[a], t[b]), max(t[a], t[b])) for t in BT.tolist() for a, b in ((0, 1), (1, 2), (2, 0))}))
    names = sys.argv[3:] or sorted(f[8:-4] for f in os.listdir(chibi) if f.startswith('garment_') and f.endswith('.txt'))
    for n in names:
        V, w, T = read(os.path.join(chibi, 'garment_%s.txt' % n))
        inside = 'under_legwear yes' in open(os.path.join(chibi, 'garment_%s.txt' % n)).read()
        found, left = pins_of(V, w, T, BV, bw, BN, E, inside)
        if found:
            with open(os.path.join(out, n + '.pins'), 'w') as f:   # (the game drops the file's garment_)
                f.write('# %s: hem points pinned to the body\'s edges (PinnedHems.cs): pin vertex a b share gap (cells)\n' % n)
                f.write('verts %d\n' % len(V))
                for p in found:
                    f.write('pin %d %d %d %.5f %.5f\n' % p[:5])
        if found or left:
            print('%-18s %3d hem points on edges (%3d places), %3d rim points on neither an edge nor a vertex; most slip %.4f cells'
                  % (n, len(found), len({p[6] for p in found}), left, max([p[5] for p in found] or [0])))
