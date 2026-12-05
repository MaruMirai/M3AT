"""Checks garments made on a body (loop_cut.py's, the coats, the dresses): run outside Blender on qa_dump.py's file.

  python3 qa.py <body.npz> <garments folder> <out.json> [garment ...] [--keys] [--outfits]

Per garment:
- mesh: triangles, hem rings, edges over two faces, angles under 5 and 10 degrees, faces turned over against the skin
  under them, doubled triangles (the same three corners twice), vertices no triangle uses.
- fit at rest: how far off the skin its vertices stand (least, most), each hem ring's height and length.
- weights against the body's own, blended at the place under each vertex (the most any vertex's differ by, as the sum
  of the differences halved: 1 is another bone altogether), and the same for the shape keys (rig units, and the gap
  to the skin in each key: a vertex under the skin there).
- texture: triangles with no area on the texture, and stretch (texture area a surface area, 95th over 5th percentile).
- through: per pose, the pixels where skin the garment covers at rest (further than MARGIN inside its hems) is in
  front, as an area (rig units squared, as seen), the most over VIEWS. The garments are as the exporter would write
  them (qa_lib.game_fit: weights and keys). As the game draws it: skin triangles wholly
  under the garment are left out, the rest drawn. Skin up to DEEP in front of the garment is counted; further is
  another part of the body passing in front (an arm before the chest).
- holes: pixels where the bare body would be seen but the dressed one shows nothing there, or only something more
  than HOLE further back (a gap where hidden skin isn't covered).
--keys does the poses again with each of KEYS; --mesh leaves the poses out (the installed garments, on their own rig); --outfits checks the OUTFITS' layers against each other the same way.
"""
import json, os, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from qa_lib import *

MARGIN = 0.12    # rig units inside a garment's hems before the skin counts as covered
DEEP = 0.8
HOLE = 0.25
SIZE = 420       # pixels high of each measured picture
KEYS = ['Fat', 'Hulk', 'Thin', 'Female', 'Male']
KEY_POSES = ['rest', 'bend:stride', 'bend:sit 90', 'bend:arms up', 'bend:waist forward 60', 'walk@']
OUTFITS = [['Pants', 'BasicShirt'], ['Pants', 'BasicShirt', 'Jacket'], ['Pants', 'Shoes'], ['Pants', 'Tanktop'],
           ['Pants', 'BasicShirt', 'Duster'], ['Pants', 'BasicShirt', 'LabCoat'], ['Pants', 'BasicShirt', 'Robe'],
           ['Pants', 'CollarShirt', 'FlakVest'], ['Pants', 'BasicShirt', 'FlakJacket'], ['Pants', 'Boots'],
           ['Pants', 'CollarShirt', 'Duster'], ['LongJohns', 'Pants'], ['Socks', 'Shoes'], ['Tights', 'SkirtMini'],
           ['Skirt', 'BasicShirt']]


def hung_skirts():
    import json
    g = json.load(open(os.path.join(os.environ.get('LOOP_LIB', os.path.dirname(os.path.abspath(__file__))), 'garments.json')))
    return {n for n, e in g.items() if 'skirt' in e or 'skirt' in g.get(e.get('like', ''), {})}


def leg_share(body):
    """Each body vertex's share of its weights on a leg (hip_half counts half)."""
    w = body.W / np.maximum(body.W.sum(1, keepdims=True), 1e-9)
    legs = [i for i, n in enumerate(body.deform) if n.startswith(HANG_BONES + ('knee_',))]
    half = [i for i, n in enumerate(body.deform) if n.startswith('hip_half')]
    return w[:, legs].sum(1) + 0.5 * w[:, half].sum(1)


def drawn_parts(body, layers):
    """Each layer's triangles the game draws (the body first), and the covered maps: [(mesh, kept, covered, grid)]."""
    meshes = [body] + layers
    out = []
    for i, m in enumerate(meshes):
        keep = np.ones(len(m.T), bool)
        cov, g = None, None
        for o in meshes[i + 1:]:
            h = hidden(m, o, body.cell, i == 0)
            if i == 0 and os.environ.get('QA_SKIRT_LEGS') and o.name in hung_skirts():
                lo, hi = (float(x) for x in os.environ['QA_SKIRT_LEGS'].split(','))
                ls = leg_share(body)[body.T]
                h &= ~((ls >= lo) & (ls <= hi)).any(1)
            keep &= ~h
            c, g = covered_map(m, o, body.cell, MARGIN, i == 0)
            cov = c if cov is None else cov | c
        out.append((m, keep, cov, g))
    return out


def measure(body, parts, pose, key=None, amount=1.0):
    """{layer name: (through share, worst view, worst triangle of the layer)}, holes share, over the views."""
    K = body.K[pose]
    V, T, owner, tri, n0 = [], [], [], [], 0
    for k, (m, keep, _, _) in enumerate(parts):
        # (a garment that poses itself: hem_weights.Hem, pinned)
        P = m.posed(K, key, amount) if hasattr(m, 'posed') else skin(shaped(m, key, amount), m.W, K)
        V.append(P)
        T.append(m.T[keep] + n0)
        owner.append(np.full(keep.sum(), k))
        tri.append(np.nonzero(keep)[0])
        n0 += len(P)
    head = skin(body.HV, body.HW, K)
    T.append(body.HT + n0)
    V.append(head)
    owner.append(np.full(len(body.HT), -1))
    tri.append(np.arange(len(body.HT)))
    bare_V = np.concatenate([V[0], head])
    bare_T = np.concatenate([body.T, body.HT + len(V[0])])
    V, T, owner, tri = map(np.concatenate, (V, T, owner, tri))
    through = {m.name: (0.0, '', -1) for m, _, c, _ in parts if c is not None}
    hole = (0.0, '')
    for view, way in VIEWS.items():
        R = look_along(way)
        Q = V @ R.T
        lo, hi = Q.min(0) - 0.3, Q.max(0) + 0.3
        px = SIZE / 22.0   # the same scale in each view
        box = (lo[0], hi[0], lo[1], hi[1])
        w, h = int((box[1] - box[0]) * px) + 1, int((box[3] - box[2]) * px) + 1
        S = to_screen(V, R, box, px)
        fid, z, u, v = raster(S, T, w, h)
        own = np.where(fid >= 0, owner[fid], -2)
        clothes = px * px   # so what is counted is an area
        for k, (m, keep, cov, g) in enumerate(parts):
            if cov is None or not cov.any():
                continue
            yx = np.nonzero(own == k)
            if not len(yx[0]):
                continue
            f = tri[fid[yx]]
            c = g[np.minimum((u[yx] * CELLS).astype(int), CELLS), np.minimum((v[yx] * CELLS).astype(int), CELLS)]
            bad = cov[f, c]
            if not bad.any():
                continue
            over = owner > k
            fo, zo, _, _ = raster(S, T[over], w, h)
            near = (z[yx] - zo[yx]) < DEEP
            bad &= near & (fo[yx] >= 0)
            share = bad.sum() / clothes
            if share > through[m.name][0]:
                through[m.name] = (float(share), view, int(np.bincount(f[bad]).argmax()) if bad.any() else -1)
        bs, bz, _, _ = raster(to_screen(bare_V, R, box, px), bare_T, w, h)
        gone = (bs >= 0) & ((fid < 0) | (z < bz - HOLE))
        # A single row of pixels along an edge is the pictures' rounding: count only those with all four neighbours gone.
        inner = gone[1:-1, 1:-1] & gone[:-2, 1:-1] & gone[2:, 1:-1] & gone[1:-1, :-2] & gone[1:-1, 2:]
        share = inner.sum() / clothes
        if share > hole[0]:
            hole = (float(share), view)
    return through, hole


def mesh_report(body, g):
    r = {'triangles': len(g.T), 'vertices': len(g.V), 'file_vertices': g.file_vertices, 'images': g.images,
         'influences': g.influences, 'flat': g.flat}
    e = g.edges()
    r['over_two_faces'] = sum(1 for c in e.values() if c > 2)
    # each edge should be run once each way by its two faces
    way = {}
    for t in g.T:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            way[(t[a], t[b])] = way.get((t[a], t[b]), 0) + 1
    r['winding_clashes'] = sum(1 for c in way.values() if c > 1)
    faces = [tuple(sorted(t)) for t in g.T]
    r['doubled'] = len(faces) - len(set(faces))
    r['loose'] = len(g.V) - len(np.unique(g.T))
    A = g.V[g.T]
    ang = []
    for k in range(3):
        p, q = A[:, (k + 1) % 3] - A[:, k], A[:, (k + 2) % 3] - A[:, k]
        ang.append(np.degrees(np.arccos(np.clip((p * q).sum(1) / (np.linalg.norm(p, axis=1) * np.linalg.norm(q, axis=1) + 1e-12), -1, 1))))
    small = np.min(ang, axis=0)
    r['under5'], r['under10'], r['smallest'] = int((small < 5).sum()), int((small < 10).sum()), round(float(small.min()), 1)
    r['slivers'] = [[round(float(x), 2) for x in A[k].mean(0)] for k in np.argsort(small)[:6] if small[k] < 5]
    # parts
    root = list(range(len(g.V)))
    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    for a, b in e:
        root[find(a)] = find(b)
    r['pieces'] = len({find(int(x)) for x in np.unique(g.T)})
    # against the skin
    mid, n = A.mean(1), face_normals(g.V, g.T)
    k, d, s = nearest(mid, body.V, body.T)
    bn = face_normals(body.V, body.T)
    close = d < 0.6
    r['turned'] = int(((n * bn[k]).sum(1)[close] < 0).sum())
    k, d, s = nearest(g.V, body.V, body.T)
    foot = np.einsum('vc,vcx->vx', s, body.V[body.T[k]])
    sign = ((g.V - foot) * bn[k]).sum(1)
    r['off_least'], r['off_most'] = round(float(np.where(sign < 0, -d, d).min()), 3), round(float(d.max()), 3)
    tight = d < 0.5
    if g.skinned:
        own = g.W / np.maximum(g.W.sum(1, keepdims=True), 1e-9)
        want = np.einsum('vc,vcb->vb', s, body.W[body.T[k]])
        diff = np.abs(own - want).sum(1) / 2
        r['weight_diff'] = round(float(diff[tight].max()), 3) if tight.any() else None
        w = int(np.argmax(np.where(tight, diff, 0)))
        r['weight_worst'] = [round(float(x), 2) for x in g.V[w]]
        r['unweighted'] = int((g.W.sum(1) < 1e-6).sum())
    r['keys'] = {}
    for key in KEYS:
        if key in g.keys and key in body.keys:
            want = np.einsum('vc,vcx->vx', s, body.keys[key][body.T[k]])
            dk = np.linalg.norm(g.keys[key] - want, axis=1)
            GV, BV = shaped(g, key), shaped(body, key)
            k2, d2, s2 = nearest(GV, BV, body.T)
            fn = face_normals(BV, body.T)[k2]
            ft = np.einsum('vc,vcx->vx', s2, BV[body.T[k2]])
            sg = np.where(((GV - ft) * fn).sum(1) < 0, -d2, d2)
            r['keys'][key] = [round(float(dk[tight].max()), 3) if tight.any() else None, round(float(sg.min()), 3)]
    if g.UV is not None and len(g.UV):
        uv = g.UV
        ua = 0.5 * np.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 2, 0] - uv[:, 0, 0]) * (uv[:, 1, 1] - uv[:, 0, 1]))
        sa = 0.5 * np.linalg.norm(face_normals(g.V, g.T, False), axis=1)
        r['uv_flat'] = int((ua < 1e-9).sum())
        ratio = ua / (sa + 1e-12)
        lo, hi = np.percentile(ratio, [5, 95])
        r['uv_stretch'] = round(float(np.sqrt(hi / max(lo, 1e-12))), 2)
        r['uv_range'] = [round(float(uv.min()), 3), round(float(uv.max()), 3)]
    rims = []
    for ring in sorted(g.rims(), key=lambda q: -g.V[q].mean(0)[2]):
        P = g.V[ring]
        L = np.linalg.norm(P - np.roll(P, 1, 0), axis=1).sum()
        turn = []
        for q in range(len(P)):
            a, b = P[q] - P[q - 1], P[(q + 1) % len(P)] - P[q]
            turn.append(np.degrees(np.arccos(np.clip(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12), -1, 1))))
        rims.append({'points': len(ring), 'middle': [round(float(x), 2) for x in P.mean(0)], 'z': [round(float(P[:, 2].min()), 2), round(float(P[:, 2].max()), 2)],
                     'length': round(float(L), 2), 'turning': round(float(sum(turn))), 'sharpest': round(float(max(turn)))})
    r['rims'] = rims
    return r


def job(a):
    npz, folder, names, keys, outfit, poses_too = a
    body = Body(npz)
    layers = [Garment(os.path.join(folder, n + '.glb'), body) for n in names]
    r = {}
    if not outfit:
        r = mesh_report(body, layers[0])
    if poses_too:
        for g in layers:   # (any weights and keys the file has or hasn't: as the exporter would write it)
            game_fit(g, body)
            pin(g, body)
        if not outfit:   # the gap to the skin in each key, as fitted
            g = layers[0]
            for key in KEYS:
                GV, BV = shaped(g, key), shaped(body, key)
                k, d, s = nearest(GV, BV, body.T)
                foot = np.einsum('vc,vcx->vx', s, BV[body.T[k]])
                sign = ((GV - foot) * face_normals(BV, body.T)[k]).sum(1)
                v = int(np.argmin(np.where(sign < 0, -d, d)))
                r.setdefault('fitted_keys', {})[key] = [round(float(np.where(sign < 0, -d, d).min()), 3), [round(float(x), 2) for x in g.V[v]],
                                                        int((face_normals(GV, g.T) * face_normals(BV, body.T)[nearest(GV[g.T].mean(1), BV, body.T)[0]]).sum(1).__lt__(0).sum())]
        parts = drawn_parts(body, layers)
        r['hidden'] = int((~parts[0][1]).sum())
        runs = [(None, range(len(body.names)))]
        if keys:
            runs += [(k, [i for i, n in enumerate(body.names) if any(n.startswith(p) for p in KEY_POSES)]) for k in KEYS]
        r['through'], r['holes'] = {}, {}
        for key, poses in runs:
            for p in poses:
                t, h = measure(body, parts, p, key)
                nm = (key + ' ' if key else '') + body.names[p]
                r['through'][nm] = t
                r['holes'][nm] = h
    return '+'.join(names), r


if __name__ == '__main__':
    a = sys.argv[1:]
    keys, outfits, mesh_only = '--keys' in a, '--outfits' in a, '--mesh' in a
    a = [x for x in a if not x.startswith('--')]
    npz, folder, out = a[:3]
    have = sorted(f[:-4] for f in os.listdir(folder) if f.endswith('.glb'))
    if outfits:
        sets = [o for o in OUTFITS if all(n in have for n in o)]
    else:
        sets = [[n] for n in (a[3:] or have) if n in have]
    with ProcessPoolExecutor(8) as ex:
        res = dict(ex.map(job, [(npz, folder, s, keys, outfits, not mesh_only) for s in sets]))
    json.dump(res, open(out, 'w'), indent=1)
    for n, r in res.items():
        line = '%-22s' % n
        if 'triangles' in r:
            line += ' tris %3d rims %d(%s) <5 %2d <10 %2d over2 %d clash %d dbl %d loose %d turned %d off %.2f..%.2f w %s uv0 %s str %s' % (
                r['triangles'], len(r['rims']), r['pieces'], r['under5'], r['under10'], r['over_two_faces'], r['winding_clashes'],
                r['doubled'], r['loose'], r['turned'], r['off_least'], r['off_most'], r.get('weight_diff'), r.get('uv_flat'), r.get('uv_stretch'))
        print(line)
        if 'through' in r:
            for layer in sorted({l for t in r['through'].values() for l in t}):
                worst = sorted(((t[layer][0], p, t[layer][1], t[layer][2]) for p, t in r['through'].items() if layer in t), reverse=True)[:3]
                print('    %s through: %s' % (layer, '; '.join('%.3f %s (%s, tri %d)' % (s, p, v, k) for s, p, v, k in worst)))
            n_ = len(r['through'])
            print('    over all %d poses: body through %.2f, holes %.2f (sums: one number to compare tries by)' % (
                n_, sum(t.get('body', [0])[0] for t in r['through'].values()), sum(s for s, _ in r['holes'].values())))
            worst = sorted(((s, p, v) for p, (s, v) in r['holes'].items()), reverse=True)[:3]
            print('    holes: ' + '; '.join('%.3f %s (%s)' % (s, p, v) for s, p, v in worst))
