"""Learns loops from a garment's hems: each open edge loop of the garment (welded by place) laid on the body it was made
on, resampled to a control point about every SPACING round, each control point stored in the rest frame of the bone
that leads its weights there (common.anchor_bone: the spine for a loop round the trunk, the limb bones for a
mirrored one). The loops go into loops.json (by name, replacing one of the same name), to cut garments
on any body made on these bones (loop_cut.py).

blender -b <rig the garment was made on.blend> --python anim_scripts/loop_garments/learn_loops.py -- <loops.json> <garment.glb> name=which [name=which ...]

which: top (the highest hem round the figure's middle), bottom (the lowest), side (the hem off the middle on the
figure's left, the .L side: stored as a mirrored loop, its right side the mirror), side_high or side_low (the same, the
highest or lowest of them: a leotard's armhole, its leg), or a number (the hems in the order
listed). A hand-drawn example is learnt the same way: its hems are the loop, as round_hem.py --learn does.
"""
import bpy, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collections import defaultdict
from mathutils import Vector
import common

SPACING = 1.4    # rig units of curve between control points (about 0.08 cells; a sleeve's cuff gets about 8)
MIN_POINTS = 8
CORNER_EXTRA = 40.0   # degrees: a hem vertex turning this much more than a round loop of its count turns is a corner

argv = sys.argv[sys.argv.index('--') + 1:]
out_json, glb = argv[0], argv[1]
wanted = [a.split('=', 1) for a in argv[2:]]

body = common.Body()
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=glb, disable_bone_shape=True)
new = [o for o in bpy.data.objects if o not in before]
g = next(o for o in new if o.type == 'MESH')
W = g.matrix_world

# Hems: open edge loops of the garment welded by place.
key = lambda c: tuple(round(x * 2500) for x in c)
pid, P = {}, []
for v in g.data.vertices:
    k = key(W @ v.co)
    if k not in pid:
        pid[k] = len(P)
        P.append(W @ v.co)
vp = [pid[key(W @ v.co)] for v in g.data.vertices]
count = defaultdict(int)
for p in g.data.polygons:
    vs = [vp[i] for i in p.vertices]
    for a, b in zip(vs, vs[1:] + vs[:1]):
        count[tuple(sorted((a, b)))] += 1
adj = defaultdict(list)
for (a, b), c in count.items():
    if c == 1:
        adj[a].append(b)
        adj[b].append(a)
seen, hems = set(), []
for s in adj:
    if s in seen:
        continue
    loop, prev, cur = [s], None, s
    seen.add(s)
    while True:
        nx = [x for x in adj[cur] if x != prev and x not in seen]
        if not nx:
            break
        prev, cur = cur, nx[0]
        seen.add(cur)
        loop.append(cur)
    hems.append([P[i] for i in loop])
for o in new:
    bpy.data.objects.remove(o)

def mid(h):
    return sum(h, Vector()) / len(h)

def pick(which):
    middle = [h for h in hems if abs(mid(h).x) < 0.5]
    if which == 'top':
        return max(middle, key=lambda h: mid(h).z), False
    if which == 'bottom':
        return min(middle, key=lambda h: mid(h).z), False
    if which == 'side':
        return max(hems, key=lambda h: mid(h).x), True   # +x is the figure's left (.L), checked below
    if which in ('side_high', 'side_low'):   # of the hems off the middle on the left: a sleeve or armhole, a leg
        left = [h for h in hems if mid(h).x > 0.5]
        return (max if which == 'side_high' else min)(left, key=lambda h: mid(h).z), True
    return hems[int(which)], False

def learn(hem, mirrored):
    skin = [body.nearest(p) for p in hem]
    pts = [s[0] for s in skin]
    off = sum((p - s).length for p, s in zip(hem, pts)) / len(hem)
    n = len(pts)
    # Corners: where the hem turns much more than a round loop of n points does.
    corners = []
    for i in range(n):
        a, b = pts[i] - pts[i - 1], pts[(i + 1) % n] - pts[i]
        turn = math.degrees(a.angle(b, 0.0)) if a.length > 1e-6 and b.length > 1e-6 else 0.0
        corners.append(turn > 360.0 / n + CORNER_EXTRA)
    # Resample by length, always through the corners.
    seg = [(pts[(i + 1) % n] - pts[i]).length for i in range(n)]
    total = sum(seg)
    m = max(MIN_POINTS, round(total / SPACING))
    cum = [0.0]
    for s in seg:
        cum.append(cum[-1] + s)
    # Start at the hem's front-most point on the middle (or anywhere for a side loop), so the order is stable.
    targets = [total * k / m for k in range(m)]
    corner_at = [cum[i] for i in range(n) if corners[i]]
    for c in corner_at:   # move the nearest target onto each corner
        j = min(range(m), key=lambda k: min(abs(targets[k] - c), total - abs(targets[k] - c)))
        targets[j] = c
    out = []
    for t in sorted(set(targets)):
        i = max(k for k in range(n) if cum[k] <= t + 1e-9)
        s = (t - cum[i]) / seg[i] if seg[i] > 0 else 0.0
        p = pts[i].lerp(pts[(i + 1) % n], s)
        at, no, tri, b = body.nearest(p)
        bone = common.anchor_bone(body, tri, b, at, trunk=not mirrored)
        cp = {'bone': bone, 'at': common.to_bone(body, bone, at)}
        if any(abs(t - c) < 1e-6 for c in corner_at):
            cp[common.CORNER] = True
        out.append(cp)
    sides = {cp['bone'][-2:] for cp in out}
    if mirrored and '.R' in sides and '.L' not in sides:
        raise SystemExit('learn_loops.py: the +x hem is on the .R bones; expected the figure\'s left on +x')
    print('LOOP from %s: %d hem points, %.2f long, %d control points (%d corners), %.3f off the skin, bones %s'
          % (os.path.basename(glb), n, total, len(out), sum(1 for c in out if c.get(common.CORNER)), off,
             sorted({c['bone'] for c in out})))
    return {'points': out, 'mirror': mirrored, 'from': os.path.basename(glb), 'body': os.path.basename(bpy.data.filepath)}

lib = json.load(open(out_json)) if os.path.exists(out_json) else {}
for name, which in wanted:
    hem, mirrored = pick(which)
    path = lib.get(name, {}).get('path')   # its hem's costs (loop_cut.py), set by hand: kept
    lib[name] = learn(hem, mirrored)
    if path:
        lib[name]['path'] = path
    print('  as %s' % name)
with open(out_json, 'w') as f:
    json.dump(lib, f, indent=1)
print('WROTE %s (%d loops)' % (out_json, len(lib)))
