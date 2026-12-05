"""Compares two folders of garment .glb files (outside Blender, numpy only): for each garment in both, the triangle and
vertex counts and how far the vertices moved (each vertex to its nearest in the other, rig units), so a change to the
cutter can be checked to leave the garments as they were.

  python3 glb_compare.py <folder A> <folder B> [garment ...]

Prints one line a garment: 'same' when the counts match and no vertex is off by more than 1e-4."""
import json, os, struct, sys
import numpy as np


def read_glb(path):
    """The first mesh's positions (n x 3) and triangles (m x 3), all its primitives joined."""
    data = open(path, 'rb').read()
    n = struct.unpack_from('<I', data, 12)[0]
    js = json.loads(data[20:20 + n])
    off = 20 + n
    blen = struct.unpack_from('<I', data, off)[0]
    binary = data[off + 8:off + 8 + blen]

    def acc(i):
        a = js['accessors'][i]
        v = js['bufferViews'][a['bufferView']]
        comp = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
        k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        start = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        arr = np.frombuffer(binary, comp, a['count'] * k, start)
        return arr.reshape(a['count'], k) if k > 1 else arr
    P, T = [], []
    base = 0
    for prim in js['meshes'][0]['primitives']:
        p = acc(prim['attributes']['POSITION']).astype(float)
        t = acc(prim['indices']).astype(int).reshape(-1, 3) + base
        P.append(p)
        T.append(t)
        base += len(p)
    return np.concatenate(P), np.concatenate(T)


def moved(a, b):
    """The largest distance from a point of a to the nearest point of b, and back."""
    def one(x, y):
        best = 0.0
        for s in range(0, len(x), 256):
            d = ((x[s:s + 256, None, :] - y[None, :, :]) ** 2).sum(-1).min(1)
            best = max(best, float(np.sqrt(d.max())))
        return best
    return max(one(a, b), one(b, a))


def main():
    A, B = sys.argv[1], sys.argv[2]
    only = set(sys.argv[3:])
    names = sorted(f[:-4] for f in os.listdir(A) if f.endswith('.glb') and os.path.exists(os.path.join(B, f)))
    differ = 0
    for n in names:
        if only and n not in only:
            continue
        pa, ta = read_glb(os.path.join(A, n + '.glb'))
        pb, tb = read_glb(os.path.join(B, n + '.glb'))
        m = moved(pa, pb)
        same = len(pa) == len(pb) and len(ta) == len(tb) and m < 1e-4
        differ += not same
        print('%-22s %s  tris %d/%d  verts %d/%d  moved %.5f' % (n, 'same ' if same else 'DIFF ', len(ta), len(tb),
                                                                  len(pa), len(pb), m))
    print('%d garments, %d differ' % (len(names) if not only else len(only), differ))


if __name__ == '__main__':
    main()
