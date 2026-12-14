# Splits one of the rings round the seat into two, one either side of where it was, to hold the full-poly sculpt's
# curve of the buttocks better while adding one ring (dev_notes/body_v2.md, "More rings round the seat").
#
#   blender -b <body.blend> --python anim_scripts/seat_ring.py -- <out.blend> --ring hip|seat|leg [--sa S --sb S --cf F] [--sb-keys S] [--search]
#
# hip: the ring 0, 33-38, 1 (z 13.31, round the hips' widest, its back corner 38 the silhouette's point; Maru's
#   pick, 2026-12-10); above it the ring at 14.36, below it the seat ring.
# seat: the ring 429, 66-71, 430 (z 12.0-12.7, round the cheeks' fullest part, above the legs' parting); the one
#   above is the ring at 13.31, the one below the ring round the top of each leg.
# leg: the ring round the top of each leg (92-100 and mirror, z 11.2-11.75, where the cheek meets the thigh); above it
#   the seat ring, below it the ring 420-428 (z 10.0-10.5).
# The ring is cut once more between itself and the ring below (each upward edge from below split); then each of its
# vertices v and the new point under it are placed along v's column, the curve through v's upward neighbour u (s 0),
# v (s 1) and the lower end d (s 2): the ring at s = sa, the new one at s = sb. In every key the place is the
# quadratic through that key's u, v, d at s; the rest place (and every key with it) then takes the sculpt's own
# relief: how far the sculpt lies off the curve there along the normal, less what u and d lie off it (their share
# by s), so the sculpt's curve is followed without its overall offset (the body is about 0.07 slimmer).
# --search tries sa 0.4-0.95, sb 1.05-1.6 and scores each by the spread (the standard deviation, so the offset
# drops out) of the sculpt's distance to the low body over the band from the ring above to the ring below.
import bpy, bmesh, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
OUT = argv[0]
RING = argv[argv.index('--ring') + 1]
SA = float(argv[argv.index('--sa') + 1]) if '--sa' in argv else None
SB = float(argv[argv.index('--sb') + 1]) if '--sb' in argv else None
SEARCH = '--search' in argv
SB_KEYS = float(argv[argv.index('--sb-keys') + 1]) if '--sb-keys' in argv else None   # the new ring's s in the other keys, if not SB
# (Careful, 2026-12-14: keys add up as moves off the Basis, so an s for the keys apart from the Basis's is a fixed shift
# of the new ring in every key, the hand-only keys too, doubled where two keys are full: the 2026-12-10 hip split's
# --sb-keys 1.6 left a 0.19 notch at the top of the buttocks' cleft in every body type (dev_notes/body_v2.md, "The hip
# ring's keys left behind"; the export now names it, a STALE body line). Give a key-only spacing to the keys that
# want it, by hand, instead.)
CF = float(argv[argv.index('--cf') + 1]) if '--cf' in argv else 0.0   # how far the crotch-side ring points slide, as a share of the rest's
CROTCH = (14, 15)   # the crotch's middle points, front and back
SCULPT = 'Models/unused/v2body_fullpolyhead_reshape2_2026-12-05.blend'

ob = bpy.data.objects['Body']
me = ob.data
NV0 = len(me.vertices)
co0 = np.array([v.co[:] for v in me.vertices])

def mirror(i):
    d = np.linalg.norm(co0 - co0[i] * [-1, 1, 1], axis=1)
    assert d.min() < 1e-4, i
    return int(d.argmin())

def both(left):
    out = list(left)
    for i in left:
        m = mirror(i)
        if m not in out:
            out.append(m)
    return out

if RING == 'hip':
    R = both([0, 33, 34, 35, 36, 37, 38, 1])
    ABOVE = both([2, 39, 40, 41, 42, 43, 44, 3])
    BAND_Z = (11.9, 14.6)
elif RING == 'seat':
    R = both([429, 66, 67, 68, 69, 70, 71, 430])
    ABOVE = both([0, 33, 34, 35, 36, 37, 38, 1])
    BAND_Z = (11.0, 13.6)
else:
    R = both([92, 93, 94, 95, 96, 97, 98, 99, 100])
    ABOVE = both([429, 66, 67, 68, 69, 70, 71, 430, 14, 15])
    BAND_Z = (9.9, 12.8)

with bpy.data.libraries.load(SCULPT) as (src, dst):
    dst.objects = ['Sculpt_reshaped']
so = dst.objects[0]
SP = np.array([v.co[:] for v in so.data.vertices]); so.data.calc_loop_triangles()
ST = [t.vertices[:] for t in so.data.loop_triangles]
sbvh = BVHTree.FromPolygons([Vector(p) for p in SP], ST)
# Sculpt samples over the band, skipping the crotch's inside, which the low body doesn't model.
band = SP[(SP[:, 2] > BAND_Z[0]) & (SP[:, 2] < BAND_Z[1]) & ~((np.abs(SP[:, 0]) < 0.9) & (np.abs(SP[:, 1]) < 1.2))]

def relief(p, n):
    # Signed distance along n from p to the sculpt (outward positive), nearest of the two ways; 0 if none near.
    best = None
    for s in (1, -1):
        h = sbvh.ray_cast(Vector(p), Vector(n * s), 0.6)
        if h[0] is not None:
            d = s * (h[0] - Vector(p)).length
            if best is None or abs(d) < abs(best):
                best = d
    return best if best is not None else 0.0

def build(sa, sb, keys=True, cf=None):
    cf = CF if cf is None else cf
    bm = bmesh.new(); bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    layers = [bm.verts.layers.shape[n] for n in bm.verts.layers.shape.keys()] if keys else []
    rset = {bm.verts[i] for i in R}
    aset = {bm.verts[i] for i in ABOVE}
    # Each ring vertex's column: its most upright neighbour above and (after the cut) the lower end of its edge down.
    def most_upright(v, cands):
        return max(cands, key=lambda o: (o.co.z - v.co.z) / max((o.co - v.co).length, 1e-9))
    up = {}
    for v in rset:
        ups = [e.other_vert(v) for e in v.link_edges if e.other_vert(v) not in rset and e.other_vert(v).co.z > v.co.z + 0.05]
        up[v] = most_upright(v, ups)
    # The band below: take out its diagonals so each ring vertex has one edge down (its most downright one).
    below_faces = {f for v in rset for f in v.link_faces if all(w in rset or w.co.z < v.co.z + 0.05 for w in f.verts) and not any(w in aset for w in f.verts)}
    down = {}
    for v in rset:
        dn = [e for e in v.link_edges if e.other_vert(v) not in rset and e.other_vert(v).co.z < v.co.z - 0.05]
        down[v] = max(dn, key=lambda e: (v.co.z - e.other_vert(v).co.z) / e.calc_length())
    keep = set(down.values())
    drop = [e for e in {e for f in below_faces for e in f.edges}
            if e not in keep and (e.verts[0] in rset) != (e.verts[1] in rset)
            and len([f for f in e.link_faces if f in below_faces]) == 2]
    bmesh.ops.dissolve_edges(bm, edges=drop, use_verts=False)
    # The cut.
    new = {}
    for v in rset:
        e = down[v]
        d = e.other_vert(v)
        ne, nv = bmesh.utils.edge_split(e, v, 0.5)
        new[v] = (nv, d)
    news = {nv for nv, d in new.values()}
    for f in list({f for nv in news for f in nv.link_faces}):
        if f.is_valid:
            vs = [w for w in f.verts if w in news]
            if len(vs) == 2:
                bmesh.ops.connect_verts(bm, verts=vs)
    # Places along each column.
    def quad(pu, pv, pd, s):
        # The quadratic through u, v, d with knots at their distances along the column (0, |uv|, |uv| + |vd|), so a
        # key that bunches the rings unevenly (Fat) doesn't overshoot; s maps onto it piece by piece.
        a = max(np.linalg.norm(pv - pu), 1e-6); b = max(np.linalg.norm(pd - pv), 1e-6)
        t = s * a if s <= 1 else a + (s - 1) * b
        t0, t1, t2 = 0.0, a, a + b
        return (pu * (t - t1) * (t - t2) / ((t0 - t1) * (t0 - t2)) + pv * (t - t0) * (t - t2) / ((t1 - t0) * (t1 - t2))
                + pd * (t - t0) * (t - t1) / ((t2 - t0) * (t2 - t1)))
    bm.normal_update()
    nrm = {v: np.array(v.normal[:]) for v in bm.verts}
    rest = {}
    for v in rset:
        nv, d = new[v]
        u = up[v]
        pu, pv, pd = (np.array(w.co[:]) for w in (u, v, d))
        ru, rd = relief(pu, nrm[u]), relief(pd, nrm[d])
        # Ring vertices beside the crotch's middle points (14, 15) slide only CF of the way the rest do: slid as far, they
        # meet those points in slivers.
        crotch = any(e.other_vert(v).index in CROTCH for e in v.link_edges)
        for w, s in ((v, 1.0 - (1.0 - sa) * cf if crotch else sa), (nv, sb)):
            p = quad(pu, pv, pd, s)
            n = nrm[v]
            base = ru + (rd - ru) * s / 2
            corr = n * (relief(p, n) - base)
            rest[w] = (p + corr, (u, v, d, s, corr))
    newset = {nv for nv, d in new.values()}
    for w, (p, (u, v, d, s, corr)) in rest.items():
        w.co = p
        sk = SB_KEYS if (SB_KEYS is not None and w in newset) else s
        for l in layers:
            w[l] = quad(np.array(u[l][:]), np.array(v[l][:]), np.array(d[l][:]), sk) + corr
    if layers:
        for w, (p, _) in rest.items():
            w[layers[0]] = p
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method='SHORT_EDGE', ngon_method='BEAUTY')
    return bm

def min_angle(bm):
    # The sharpest triangle corner round the seat (degrees) and how many corners are under 8.
    import math
    worst = 180; under = 0
    for f in bm.faces:
        if len(f.verts) != 3 or min(v.co.z for v in f.verts) > 13.5 or max(v.co.z for v in f.verts) < 9.5:
            continue
        P3 = [np.array(v.co[:]) for v in f.verts]
        for j in range(3):
            a, b = P3[(j + 1) % 3] - P3[j], P3[(j + 2) % 3] - P3[j]
            ang = math.degrees(math.acos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))
            worst = min(worst, ang); under += ang < 8
    return worst, under

def score(bm):
    bm.verts.ensure_lookup_table()
    bv = BVHTree.FromBMesh(bm)
    d = []
    for p in band:
        loc, n, i, dist = bv.find_nearest(Vector(p))
        d.append(dist if (Vector(p) - loc).dot(n) > 0 else -dist)
    d = np.array(d)
    return d.std(), np.abs(d - np.median(d)).mean()

base = bmesh.new(); base.from_mesh(me)
print('SEATRING %s: before: spread %.4f, mean off %.4f (%d sculpt points)' % ((RING,) + score(base) + (len(band),)))
print('SEATRING %s: one ring added halfway, ring kept: spread %.4f, mean off %.4f' % ((RING,) + score(build(1.0, 1.5, keys=False))))
if SEARCH:
    best = None
    w0, u0 = min_angle(base)
    print('SEATRING %s: before: sharpest corner %.1f, %d under 8 degrees (no candidate may be worse)' % (RING, w0, u0))
    for cf in (0.0, 0.25, 0.5, 0.75, 1.0):
        for sa in np.arange(0.3, 0.96, 0.05):
            for sb in np.arange(1.05, 1.81, 0.05):
                b = build(sa, sb, keys=False, cf=cf)
                ma, mu = min_angle(b)
                if ma < w0 - 0.05 or mu > u0:
                    continue
                sd, mo = score(b)
                if best is None or sd < best[0]:
                    best = (sd, mo, sa, sb, cf, ma)
        print('SEARCH cf %.2f: best so far %s' % (cf, best and tuple(round(float(x), 4) for x in best)))
    print('SEATRING %s: best sa %.2f sb %.2f cf %.2f: spread %.4f, mean off %.4f, sharpest angle %.1f' % (RING, best[2], best[3], best[4], best[0], best[1], best[5]))
    SA, SB, CF = best[2], best[3], best[4]
bm = build(SA, SB)
nf = len(bm.faces)
bm.to_mesh(me); me.update()
for i, v in enumerate(me.vertices):
    v.co = me.shape_keys.key_blocks[0].data[i].co
P = np.array([v.co[:] for v in me.vertices])
mi = [int(np.linalg.norm(P - P[i] * [-1, 1, 1], axis=1).argmin()) for i in range(len(P))]
for k in me.shape_keys.key_blocks[:5]:
    K = np.array([d.co[:] for d in k.data])
    print('MIRROR %-8s %.4f' % (k.name, np.abs(K[mi] * [-1, 1, 1] - K).max()))
bm2 = bmesh.new(); bm2.from_mesh(me)
import math
thin = []
for f in bm2.faces:
    if len(f.verts) != 3 or min(v.co.z for v in f.verts) > 13.5 or max(v.co.z for v in f.verts) < 9.5:
        continue
    P3 = [np.array(v.co[:]) for v in f.verts]
    angs = []
    for j in range(3):
        a, b = P3[(j + 1) % 3] - P3[j], P3[(j + 2) % 3] - P3[j]
        angs.append(math.degrees(math.acos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))))
    if min(angs) < 10:
        thin.append(([v.index for v in f.verts], round(min(angs), 1)))
print('THIN triangles (under 10 degrees) round the seat:', len(thin), thin[:12])
print('OPEN edges', sum(1 for e in bm2.edges if len(e.link_faces) != 2))
print('SEATRING %s built sa %.2f sb %.2f cf %.2f: vertices %d -> %d, triangles %d' % (RING, SA, SB, CF, NV0, len(me.vertices), nf))
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
