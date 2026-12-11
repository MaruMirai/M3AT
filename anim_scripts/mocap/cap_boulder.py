# Writes copies of IsoRim's boulder_1..6.obj (a stone chunk is drawn as one of them, the same one for the same chunk) with
# their open bottoms closed (Maru, 2026-12-09: the chunk pressed overhead showed its missing underside). Each is made to
# sit on the ground: its base is an open rim at y 0 (7 to 17 edges). Each rim loop is closed by a fan, facing down, wound
# as the model's own faces are (each corner of a face is its own vertex in the file, for flat shading; corners are
# matched by place to find the rim). The rest of the file (materials, texture places) is kept as it is.
#   python3 anim_scripts/mocap/cap_boulder.py [out folder]
import os, sys
from collections import Counter

MODELS = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models')
FOLDER = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'previews', 'props')


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def read(lines):
    V, F = [], []
    for l in lines:
        t = l.split()
        if t and t[0] == 'v':
            V.append(tuple(float(x) for x in t[1:4]))
        elif t and t[0] == 'f':
            F.append([int(x.split('/')[0]) - 1 for x in t[1:]])
    return V, F


def welded(V):
    key, idx = {}, []
    for v in V:
        idx.append(key.setdefault(tuple(round(c, 4) for c in v), len(key)))
    return list(key.keys()), idx


def rim_edges(F, idx):
    E = Counter()
    for f in F:
        g = [idx[i] for i in f]
        for i in range(len(g)):
            a, b = g[i], g[(i + 1) % len(g)]
            E[(min(a, b), max(a, b))] += 1
    return [e for e, c in E.items() if c == 1]


def loops_of(rim):
    nxt = {}
    for a, b in rim:
        nxt.setdefault(a, []).append(b)
        nxt.setdefault(b, []).append(a)
    loops, seen = [], set()
    for start in nxt:
        if start in seen:
            continue
        loop, prev = [start], None
        seen.add(start)
        while True:
            step = [v for v in nxt[loop[-1]] if v != prev and (v not in seen or v == loop[0])]
            if not step or step[0] == loop[0]:
                break
            prev = loop[-1]
            loop.append(step[0])
            seen.add(step[0])
        loops.append(loop)
    return loops


def cap(src, out_path):
    lines = open(src).read().splitlines()
    V, F = read(lines)
    P, idx = welded(V)
    centre = tuple(sum(p[k] for p in P) / len(P) for k in range(3))
    # Which way the file winds: its first face's normal against the way out from the middle.
    f0 = [V[i] for i in F[0]]
    n0 = cross(sub(f0[1], f0[0]), sub(f0[2], f0[0]))
    outward_sign = 1 if dot(n0, sub(f0[0], centre)) > 0 else -1
    rim = rim_edges(F, idx)
    loops = loops_of(rim)
    tris = []
    for loop in loops:
        pts = [P[i] for i in loop]
        mid = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            n = cross(sub(a, mid), sub(b, mid))
            want_down = (n[1] < 0) == (outward_sign > 0)
            tris.append((mid, a, b) if want_down else (mid, b, a))
    nv, nt = len(V), sum(1 for l in lines if l.startswith('vt '))
    out = ['# %s from IsoRim with its open base closed (anim_scripts/mocap/cap_boulder.py)' % os.path.basename(src)]
    out += lines + ['vt 0.5000 0.0000']
    for tri in tris:
        for p in tri:
            out.append('v %.4f %.4f %.4f' % p)
    out.append('usemtl stuff_rock')
    for k in range(len(tris)):
        a = nv + 3 * k + 1
        out.append('f %d/%d %d/%d %d/%d' % (a, nt + 1, a + 1, nt + 1, a + 2, nt + 1))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, 'w').write('\n'.join(out) + '\n')
    # Checked: closed (no edge used once) and wound one way (no edge used twice the same way).
    V2, F2 = read(out)
    P2, idx2 = welded(V2)
    D = Counter()
    for f in F2:
        g = [idx2[i] for i in f]
        for i in range(len(g)):
            D[(g[i], g[(i + 1) % len(g)])] += 1
    print('capped %s: %d rim loop(s), %d edges, %d triangles; open edges left %d, winding clashes %d -> %s'
          % (os.path.basename(src), len(loops), len(rim), len(tris), len(rim_edges(F2, idx2)),
             sum(1 for c in D.values() if c > 1), out_path))


if __name__ == '__main__':
    for i in range(1, 7):
        cap(os.path.join(MODELS, 'boulder_%d.obj' % i), os.path.join(FOLDER, 'boulder_%d_capped.obj' % i))
