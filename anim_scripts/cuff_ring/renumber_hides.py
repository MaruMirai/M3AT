"""Garment files' body triangles (their hide and opens lines) renumbered from one skin.txt to another whose body is the
same surface with some triangles cut up, every other line kept as it is. For shipping a cut body without re-exporting
every garment: the exporter's nearest-triangle fit picks between equally near triangles by their number, so a fresh
export moves a few points of fifty garments by up to 0.02 cells in some shapes for no reason.
  python3 renumber_hides.py <old skin.txt> <new skin.txt> <garment_*.txt> ...        (in place)"""
import sys
import numpy as np

def body(path):
    v, f = [], []
    for l in open(path):
        if l.startswith('v '): v.append([float(x) for x in l.split()[1:4]])
        elif l.startswith('f '): f.append([int(x) for x in l.split()[1:4]])
    return np.array(v), f

def mapping(old, new):
    (VA, FA), (VB, FB) = body(old), body(new)
    key = lambda V, t: tuple(sorted(tuple(np.round(V[i], 4)) for i in t))
    at = {}
    for k, t in enumerate(FB):
        at.setdefault(key(VB, t), []).append(k)
    out, cut, used = {}, [], set()
    for k, t in enumerate(FA):
        same = [x for x in at.get(key(VA, t), []) if x not in used]
        if same:
            out[k] = [same[0]]; used.add(same[0])
        else:
            cut.append(k); out[k] = []
    for k in set(range(len(FB))) - used:   # a piece: in the cut triangle that holds its middle
        p = VB[FB[k]].mean(0)
        best = None
        for c in cut:
            a, b, d = VA[FA[c]]
            M = np.array([b - a, d - a]).T
            x = np.linalg.lstsq(M, p - a, rcond=None)[0]
            off = np.linalg.norm(a + M @ x - p); least = min(x[0], x[1], 1 - x.sum())
            score = off * 100 - min(least, 0)
            if best is None or score < best[0]: best = (score, c)
        assert best and best[0] < 0.02, (k, best)
        out[best[1]].append(k)
    assert all(out.values())
    return out, cut

if __name__ == '__main__':
    to, cut = mapping(*sys.argv[1:3])
    print('RENUMBER %d triangles, %d of them cut into %d' % (len(to), len(cut), sum(len(to[c]) for c in cut)))
    for path in sys.argv[3:]:
        lines = open(path).read().split('\n')
        out, counts = [], {}
        runs = {}
        for l in lines:
            tag = l.split(' ', 1)[0]
            if tag in ('hide', 'opens'):
                if tag not in runs:
                    runs[tag] = []; out.append((tag,))
                runs[tag] += [int(x) for x in l.split()[1:]]
            else:
                out.append(l)
        text = []
        for l in out:
            if isinstance(l, tuple):
                ks = sorted(n for k in runs[l[0]] for n in to[k])
                for i in range(0, len(ks), 32):
                    text.append(l[0] + ' ' + ' '.join(map(str, ks[i:i + 32])))
            else:
                text.append(l)
        open(path, 'w').write('\n'.join(text))
