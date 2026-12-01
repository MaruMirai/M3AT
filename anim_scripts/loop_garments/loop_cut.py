"""Cuts garments out of the body along loops (loops.json, by name in garments.json): every body triangle inside all of a
garment's loops is kept whole, every triangle a loop crosses is cut along it, and the result is pushed out along the
body's normals by the garment's layer offset, with the body's weights, texture places and shape keys blended at each
point, as make_from_groups.py does for a vertex group. The loops are stored on the bones (common.py), so the same
garments.json cuts any body on these bones: re-run it after the body changes.

The cut keeps Docs/Methods.md's rule: every hem point is a body vertex or lies on a body edge, the hem crosses each body
triangle in one straight piece, and a crossed triangle keeps a triangle or a four-sided piece, split the way whose
smallest angle is larger (Methods: along its shorter diagonal, which left slivers on the V2 body's long arm triangles).
How:
1. Each loop is laid on the skin as a dense curve (common.lay_loop).
2. A body edge is crossed where it passes within TOUCH of the curve with its ends on opposite sides of it (side: along
   the skin's normal crossed with the curve's way). The crossing is the edge's point nearest the curve.
3. The vertices are flooded without crossing those edges; a loop that leaks (a crossed edge with both ends in one
   part) is reported, as its curve doesn't close round the body.
4. Snapping (Methods, steps 3 and 4): a vertex within SNAP of the curve is on it, and a crossing within SNAP of an
   edge's end (along the edge) moves onto that end. The two sides are evened out (each crossing's share the mean of its
   own and its mirror's), when the body is mirror symmetric.
5. Each triangle is clipped by each loop whose hem touches it in turn, its new points worked out once per body edge so neighbours share them.
6. With --trim, the rim is trimmed (Methods, "Trimming the rim"): a hem triangle standing under RIM off its open edge is
   dropped. Off by default: it drops a narrow strap's triangles (a tank top's, over the shoulder), and it drops a sliver
   from one garment but not from another cut on the same loop (trousers and shoes at the ankle), which opens a gap.

blender -b Models/v2body.blend --python anim_scripts/loop_garments/loop_cut.py -- <out folder> [garment ...] [--blend out.blend] [--trim]
"""
import bpy, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collections import defaultdict
from mathutils import Vector
from mathutils.kdtree import KDTree
import common

HERE = os.path.dirname(os.path.abspath(__file__))
LAYER_OFFSET = {'OnSkin': 0.1, 'Middle': 0.2, 'Shell': 0.3, 'Webbing': 0.4}   # make_from_groups.py's
SNAP_CELLS = float(os.environ.get('LOOP_SNAP', 0.0025))    # Methods: snap within 0.0025 cells (0.006 made the hem wavy)
RIM_CELLS = 0.008      # Methods: a hem triangle standing under 0.008 cells off its open edge is a sliver
LIFT_CELLS = 0.002      # Methods: the hem lifted this far over the trousers
EASE_TURNED = 0.3      # a face turned further than this (a cosine) from the body's own has its points' offset eased...
EASE_LEAST = 0.5       # ...to this share at least (a jacket's cuff stays over a shirt's)
TOUCH = 0.3            # rig units: an edge passing this near the curve may cross it
PLACES = os.environ.get('LOOP_PLACES', '0') != '0'   # also write <garment>.places.npz (pinned_hems.py)
USE_PATH = os.environ.get('LOOP_PATH', '1') != '0'   # choose_path (off: plain snapping, Methods 3 and 4)

MAIN = __name__ == '__main__'   # imported (make_duster.py --loops), it only cuts: cut_polygons()
blend, trim, out, only = None, False, None, set()
if MAIN:
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if '--blend' in argv:
        k = argv.index('--blend')
        blend = argv[k + 1]
        del argv[k:k + 2]
    trim = '--trim' in argv   # off by default: it eats narrow straps and opens gaps where two garments share a loop
    argv = [a for a in argv if not a.startswith('--')]
    out = os.path.abspath(argv[0])
    only = set(argv[1:])
    os.makedirs(out, exist_ok=True)

LOOPS = json.load(open(os.path.join(HERE, 'loops.json')))
GARMENTS = json.load(open(os.path.join(HERE, 'garments.json')))

body = common.Body()
SNAP = SNAP_CELLS * body.cell
RIM = RIM_CELLS * body.cell
V = body.co
NV = len(V)
mirror = body.mirror_map()
symmetric = all(m is not None for m in mirror)
print('BODY %s: %d vertices, %d triangles, %.2f units a cell, %s' % (
    os.path.basename(bpy.data.filepath), NV, len(body.tris), body.cell,
    'mirror symmetric' if symmetric else 'not mirror symmetric (%d unpaired): sides not evened out'
    % sum(1 for m in mirror if m is None)))

edges = set()
for a, b, c in body.tris:
    for i, j in ((a, b), (b, c), (c, a)):
        edges.add((min(i, j), max(i, j)))
edges = sorted(edges)
neigh = defaultdict(list)
for i, j in edges:
    neigh[i].append(j)
    neigh[j].append(i)


class Laid:
    """One loop laid on the body: its curve, crossed edges, sides and snapped values."""

    def __init__(self, name, samples, normals, mirror_of=None):
        self.name = name
        self.S = samples
        n = len(samples)
        self.T = [(samples[(i + 1) % n] - samples[i - 1]).normalized() for i in range(n)]
        self.N = normals
        self.kd = KDTree(n)
        for i, p in enumerate(samples):
            self.kd.insert(p, i)
        self.kd.balance()
        self.mirror_of = mirror_of
        self.middle = False   # set in build: its own mirror

    def dist(self, p):
        """Distance from p to the curve (to its polyline), and the nearest sample."""
        _, j, _ = self.kd.find(p)
        n = len(self.S)
        best = None
        for a, b in (((j - 1) % n, j), (j, (j + 1) % n)):
            A, B = self.S[a], self.S[b]
            ab = B - A
            t = max(0.0, min(1.0, (p - A).dot(ab) / max(ab.length_squared, 1e-12)))
            d = (A + ab * t - p).length
            if best is None or d < best:
                best = d
        return best, j

    def cross(self):
        """The crossed edges: {(i, j): share from i}."""
        self.crossed = {}
        for i, j in edges:
            A, B = V[i], V[j]
            L = (B - A).length
            dm, _ = self.dist((A + B) * 0.5)
            if dm > L * 0.5 + TOUCH:
                continue
            best = (1e9, 0.0)
            for k in range(41):
                t = k / 40
                best = min(best, (self.dist(A.lerp(B, t))[0], t))
            lo, hi = max(0.0, best[1] - 1 / 40), min(1.0, best[1] + 1 / 40)
            for k in range(41):
                t = lo + (hi - lo) * k / 40
                best = min(best, (self.dist(A.lerp(B, t))[0], t))
            d, t = best
            if d > TOUCH:
                continue
            c = A.lerp(B, t)
            _, s = self.dist(c)
            side = self.N[s].cross(self.T[s])
            sa, sb = (A - self.S[s]).dot(side), (B - self.S[s]).dot(side)
            if sa * sb < 0:
                self.crossed[(i, j)] = t

    def flood(self):
        """Parts of the body the loop's crossed edges leave joined: part[i] for each vertex."""
        self.part = [-1] * NV
        k = 0
        for s in range(NV):
            if self.part[s] >= 0:
                continue
            stack = [s]
            self.part[s] = k
            while stack:
                i = stack.pop()
                for j in neigh[i]:
                    if self.part[j] < 0 and (min(i, j), max(i, j)) not in self.crossed:
                        self.part[j] = k
                        stack.append(j)
            k += 1
        self.leaks = [e for e in self.crossed if self.part[e[0]] == self.part[e[1]]]


PATH_REACH = float(os.environ.get('LOOP_REACH', 1.0))     # rig units: body vertices this near the curve may carry the hem
PATH_OFF = float(os.environ.get('LOOP_OFF', 8.0))     # per unit of hem, times its distance off the curve squared
PATH_TURN = float(os.environ.get('LOOP_TURN', 16.0))   # per unit of hem, times the squared sine of its angle to the curve
PATH_CUT = float(os.environ.get('LOOP_CUT', 1.0))     # cost of a step across a triangle (it adds about one and a half triangles)
PATH_SLIVER = 0.12   # rig units: a crossing this near an edge's end is charged as a sliver...
PATH_SLIP = float(os.environ.get('LOOP_SLIP', 20.0))   # times a crossing's slip (below) squared
MIRROR_GAP = 0.1     # rig units: how near the middle plane a mirrored loop's hem may come
MIDDLE = 1e-3        # rig units: a point this near x = 0 is on the middle plane
PATH_SLIVER_COST = 2.0   # ...this much more


WEIGHTS = {}


def slip(i, j, t):
    """How far a hem point on the body edge i-j, at share t, can leave that edge when the joint between its ends bends
    (rig units for a bend of about 60 degrees, twice that at most). The point takes its ends' weights blended, but the
    body's edge stays straight between its ends' own places: the two part by t (1 - t) times how far the ends' weights
    differ times the edge's length, whatever weights the point is given. So a hem across long edges between a joint's
    two sides sinks into the skin or stands off it as the joint bends (the V2 arm has no ring between the shoulder's and
    the elbow's: the T-shirt's sleeve cut half way between them sank into the bent arm), and one on the body's own
    vertices, or across edges whose ends move alike, doesn't."""
    for k in (i, j):
        if k not in WEIGHTS:
            WEIGHTS[k] = body.weights(k)
    a, b = WEIGHTS[i], WEIGHTS[j]
    differ = sum(abs(a.get(n, 0.0) - b.get(n, 0.0)) for n in set(a) | set(b)) / 2
    return t * (1 - t) * differ * (V[j] - V[i]).length


def tris_of_edge():
    by = defaultdict(list)
    for k, (a, b, c) in enumerate(body.tris):
        for i, j in ((a, b), (b, c), (c, a)):
            by[(min(i, j), max(i, j))].append(k)
    return by


TRIS_OF_EDGE = None


def choose_path(L):
    """The cheapest closed hem round L's curve on the body's own edges and crossings (both kinds of point Methods
    allows): steps along a body edge between two vertices near the curve cost only their straying; a step across a
    triangle, between two of its points not on one edge, costs PATH_CUT more, and a crossing PATH_SLIP times its slip
    squared (a hem moves onto a ring where it would part from the skin, not for a slip smaller than the cloth's
    offset). Straying is two things, each per unit of
    hem: how far off the curve it runs, squared (PATH_OFF: a hem running beside the curve on one of the body's rings
    costs little, one far off it a lot), and how far it turns away from the curve's own way (PATH_TURN: the zigzags and
    notches of a hem jumping from ring to ring. Charged by distance alone, these cost no more than a hem running evenly
    beside the curve, and the shirt's sleeve took a notch up its back). The hem must go round the curve once, forward
    (its place along the curve may fall back only a little). A middle loop on a symmetric body is found on the left half
    alone, from the middle plane to the middle plane, and mirrored (found whole, the crop top's neckline was higher on
    one side). Sets L.on (the hem's body vertices) and L.crossed (the edges it crosses)."""
    global TRIS_OF_EDGE
    if TRIS_OF_EDGE is None:
        TRIS_OF_EDGE = tris_of_edge()
    n = len(L.S)
    half = symmetric and L.middle
    nodes = {}   # key: ('v', i) or ('e', i, j) -> (place, u along the curve)
    for i in range(NV):
        d, j = L.dist(V[i])
        if d < L.reach:
            nodes[('v', i)] = (V[i], j / n)
    for (i, j), t in L.crossed.items():
        p = V[i].lerp(V[j], t)
        nodes[('e', i, j)] = (p, L.dist(p)[1] / n)
    if half:
        nodes = {k: v for k, v in nodes.items() if v[0].x > -MIDDLE}
    elif L.name.endswith('.L') and symmetric:
        # A mirrored loop keeps off the middle: a hem point on it is its mirror's too, and the two hems meet there (the
        # underwear's and leotard's crotch narrowed to a point).
        nodes = {k: v for k, v in nodes.items() if v[0].x > MIRROR_GAP}
    plane = {k for k, v in nodes.items() if abs(v[0].x) < MIDDLE}

    def stray(P, Q):
        way = Q - P
        length = way.length
        if length < 1e-9:
            return 0.0
        way = way / length
        off = turn = 0.0
        for s in (0.0, 0.25, 0.5, 0.75, 1.0):
            d, j = L.dist(P.lerp(Q, s))
            off += d * d / 5
            c = way.dot(L.T[j])
            turn += (1.0 - c * c) / 5
        return length * (off * L.cost_off + turn * L.cost_turn)

    def sliver(key):
        if key[0] != 'e':
            return 0.0
        i, j = key[1], key[2]
        t = L.crossed[(i, j)]
        length = (V[j] - V[i]).length
        return (PATH_SLIVER_COST if min(t, 1 - t) * length < PATH_SLIVER else 0.0) + slip(i, j, t) ** 2 * L.cost_slip

    steps = defaultdict(list)
    for (i, j) in edges:   # along a body edge
        a, b = ('v', i), ('v', j)
        if a in nodes and b in nodes:
            c = stray(nodes[a][0], nodes[b][0])
            steps[a].append((b, c))
            steps[b].append((a, c))
    for k, (a, b, c) in enumerate(body.tris):   # across a triangle
        pts = []
        for v in (a, b, c):
            if ('v', v) in nodes:
                pts.append((('v', v), {v}))
        for i, j in ((a, b), (b, c), (c, a)):
            e = ('e', min(i, j), max(i, j))
            if e in nodes:
                pts.append((e, {i, j}))
        for x in range(len(pts)):
            for y in range(x + 1, len(pts)):
                (ka, sa), (kb, sb) = pts[x], pts[y]
                if len(sa | sb) < 3 and (len(sa) == 2 or len(sb) == 2):
                    continue   # on one edge
                if ka[0] == 'v' and kb[0] == 'v':
                    continue   # that's the edge between them
                cost = stray(nodes[ka][0], nodes[kb][0]) + L.cost_cut + 0.5 * (sliver(ka) + sliver(kb))
                steps[ka].append((kb, cost))
                steps[kb].append((ka, cost))

    import heapq
    def du(a, b):
        d = nodes[b][1] - nodes[a][1]
        if d > 0.5:
            d -= 1.0
        elif d < -0.5:
            d += 1.0
        return d
    best = None
    # Every node in the curve's first stretch, however far off it: with only crossings and vertices near the curve, a hem
    # on a ring that lies off the curve all round (the T-shirt's sleeve on the elbow's) had to leave it for a crossing
    # at the curve's start, and took a notch there. The stretch is as long as the longest step (0.3 of the curve), so no
    # way round can step over it.
    starts = sorted(plane) if half else [k for k, (_, u) in nodes.items() if u < 0.3]
    for s in starts:
        # State: (node, how far round the curve it has come, in shares of the curve, binned to stop loops).
        dist = {(s, 0): 0.0}
        prev = {}
        heap = [(0.0, s, 0.0)]
        done = None
        while heap:
            c, k, gone = heapq.heappop(heap)
            if (k != s and k in plane and 0.3 < gone < 0.7) if half else (k == s and gone > 0.9):
                done = (c, k, gone)
                break
            if dist.get((k, round(gone * 50)), 1e18) < c - 1e-12:
                continue
            for k2, sc in steps[k]:
                d = du(k, k2)
                if d < -0.03 or d > 0.3:
                    continue
                g2 = gone + d
                if g2 < -0.05 or g2 > 1.05 or (k2 == s and g2 < 0.9):
                    continue
                c2 = c + sc
                st = (k2, round(g2 * 50))
                if c2 < dist.get(st, 1e18) - 1e-12:
                    dist[st] = c2
                    prev[st] = (k, round(gone * 50))
                    heapq.heappush(heap, (c2, k2, g2))
        if done is None:
            continue
        if best is None or done[0] < best[0]:
            path = [done[1]]
            st = (done[1], round(done[2] * 50))
            while st in prev:
                st = prev[st]
                path.append(st[0])
                if st == (s, 0):
                    break
            best = (done[0], path)
    if best is None:
        print('  PATH %s: no closed hem found near the curve; the plain cut is kept' % L.name)
        return False
    path = best[1]
    L.on = {k[1] for k in path if k[0] == 'v'}
    L.crossed = {(k[1], k[2]): L.crossed[(k[1], k[2])] for k in path if k[0] == 'e'}
    if half:
        L.on |= {mirror[i] for i in L.on}
        for (i, j), t in list(L.crossed.items()):
            mi, mj = mirror[i], mirror[j]
            L.crossed[(min(mi, mj), max(mi, mj))] = t if mi < mj else 1 - t
    L.path_cost = best[0]
    # How good the hem is: how far off the curve it runs, and its zigzag (the mean squared sine of its angle to the
    # curve, 0 for a hem that runs its way throughout; 0.1 is about 18 degrees off it all round).
    P = [nodes[k][0] for k in path]
    length = sum((b - a).length for a, b in zip(P, P[1:])) or 1.0
    off, zig, far = 0.0, 0.0, 0.0
    for a, b in zip(P, P[1:]):
        w = (b - a).length
        if w < 1e-9:
            continue
        for s in (0.1, 0.3, 0.5, 0.7, 0.9):
            d, j = L.dist(a.lerp(b, s))
            far = max(far, d)
            off += d * w / 5
            zig += (1.0 - ((b - a) / w).dot(L.T[j]) ** 2) * w / 5
    L.hem = (off / length, far, zig / length, max([slip(i, j, t) for (i, j), t in L.crossed.items()] or [0.0]))
    if os.environ.get('LOOP_DEBUG') and L.name.startswith(os.environ['LOOP_DEBUG']):
        for k in path:
            print('   node %-18s at (%.2f, %.2f, %.2f), %.2f off the curve' % ((k,) + tuple(nodes[k][0]) + (L.dist(nodes[k][0])[0],)))
    return True


def sides(laid, seeds):
    """Each loop's sides again once its hem has moved (choose_path): the region flooded from the seeds without crossing
    any loop's crossed edges or stepping onto its hem's vertices; each loop's own parts (flooded the same way, its own
    hem only); kept, the parts beside its hem that hold region vertices, and the region itself (the other foot, apart
    from this ankle's loop, is inside it). Its hem's vertices are on it (0)."""
    def flood(starts, blocked_v, blocked_e):
        seen = set(starts)
        stack = list(starts)
        while stack:
            i = stack.pop()
            for j in neigh[i]:
                if j not in seen and j not in blocked_v and (min(i, j), max(i, j)) not in blocked_e:
                    seen.add(j)
                    stack.append(j)
        return seen
    all_on, all_e = set(), set()
    for L in laid:
        all_on |= L.on
        all_e |= set(L.crossed)
    region = flood([s for s in seeds if s not in all_on], all_on, all_e)
    # The hem vertices on the region's edge belong to it too: left out, another loop took a hem vertex of this one as
    # outside itself and clipped the triangles beside it (the right ankle's loop cut into the left shoe's top).
    region |= {v for v in all_on if any(j in region for j in neigh[v])}
    for L in laid:
        part = [-1] * NV
        k = 0
        for s in range(NV):
            if part[s] >= 0 or s in L.on:
                continue
            for i in flood([s], L.on, set(L.crossed)):
                part[i] = k
            k += 1
        beside = {i for e in L.crossed for i in e} | {j for v in L.on for j in neigh[v]}
        keep = {part[i] for i in beside if i in region and part[i] >= 0}
        # A part no region vertex beside the hem claims (an island: a vertex the hem passes on both sides of, left
        # neither garment's when trousers and shoes are cut on one loop) goes with the side the drawn curve put most
        # of it on.
        votes = defaultdict(int)
        for i in range(NV):
            if part[i] >= 0 and part[i] not in keep:
                votes[part[i]] += 1 if L.pos0[i] else -1
        keep |= {p_ for p_, v_ in votes.items() if v_ > 0}
        L.part = part
        for i in range(NV):
            d = abs(L.f[i])
            L.f[i] = 0.0 if i in L.on else (d if part[i] in keep or i in region else -d)


def flood_all(laid, seeds):
    barrier = set()
    for L in laid:
        barrier |= set(L.crossed)
    inside = set(seeds)
    stack = list(seeds)
    while stack:
        i = stack.pop()
        for j in neigh[i]:
            if j not in inside and (min(i, j), max(i, j)) not in barrier:
                inside.add(j)
                stack.append(j)
    return inside


def seed_vertex(bone):
    """The vertex nearest the middle of bone among those it leads the weights of (nearest of all, the narrow neck lay
    nearer spine.003's line than the chest does, and a dress top seeded there kept only its neck)."""
    head, tail = body.bone_line(bone)
    m = (head + tail) * 0.5
    led = [i for i in range(NV) if (lambda ws: ws and max(ws, key=ws.get) == bone)(body.weights(i))]
    return min(led or range(NV), key=lambda i: (V[i] - m).length)


def mirror_name(name):
    return name.replace('.L', '.R')


def evened(S):
    """A middle loop's curve evened out: each sample moved half way to the curve's mirror, and back onto the skin (a
    loop learnt from a garment is as lopsided as the garment was)."""
    other = Laid('', [Vector((-p.x, p.y, p.z)) for p in reversed(S)], [None] * len(S))
    out_, normals = [], []
    for p in S:
        _, j = other.dist(p)
        at, no, _, _ = body.nearest((p + other.S[j]) * 0.5)
        out_.append(at)
        normals.append(no)
    return out_, normals


def build(gname, spec):
    laid = []
    for ln in spec['loops']:
        loop = LOOPS[ln]
        S, N = common.lay_loop(body, loop)
        if symmetric and not loop.get('mirror'):
            S, N = evened(S)
        laid.append(Laid(ln + ('.L' if loop.get('mirror') else ''), S, N))
        if loop.get('mirror'):
            S, N = common.lay_loop(body, loop, mirror=True)
            laid.append(Laid(ln + '.R', S, N, mirror_of=len(laid) - 1))
            laid[-2].mirror_of = len(laid) - 1
    for L in laid:
        if L.mirror_of is None and symmetric:
            L.mirror_of = laid.index(L)   # a middle loop is its own mirror
            L.middle = True
        # The loop's own "path": {"off": .., "turn": .., "cut": ..} in loops.json: its hem's costs (choose_path). On the
        # loop, not the garment, so garments cut on one loop (trousers and shoes at the ankle) get the same hem. A small
        # "cut" keeps the hem on the drawn curve; a small "off" lets it move onto a ring of the body's nearby.
        costs = LOOPS[L.name.rsplit('.', 1)[0] if L.name.endswith(('.L', '.R')) else L.name].get('path', {})
        L.cost_off = costs.get('off', PATH_OFF)
        L.cost_turn = costs.get('turn', PATH_TURN)
        L.cost_cut = costs.get('cut', PATH_CUT)
        L.cost_slip = costs.get('slip', PATH_SLIP)
        L.reach = costs.get('reach', PATH_REACH)
        L.cross()
        L.flood()
        if len(set(L.part)) < 2:
            print('  LEAK %s: the loop doesn\'t close on the skin (the body is still one part)' % L.name)
    seeds = [seed_vertex(b) for b in spec['seeds']]
    region = flood_all(laid, seeds)
    # Each loop's kept side: the parts holding the region's ends of its crossed edges.
    for L in laid:
        keep_parts = {L.part[i] for e in L.crossed for i in e if i in region}
        L.f = []
        for i in range(NV):
            d, _ = L.dist(V[i])
            L.f.append(d if L.part[i] in keep_parts or i in region else -d)   # a region apart from this loop (the other foot) is inside it
    if USE_PATH:
        for L in laid:
            L.pos0 = [x > 0 for x in L.f]   # each vertex's side by the drawn curve, before the hem moves onto edges
        for L in laid:
            if L.name.endswith('.R') and L.mirror_of is not None and laid[L.mirror_of] is not L:
                continue   # made from its left side's below
            choose_path(L)
        for L in laid:
            if L.name.endswith('.R') and L.mirror_of is not None and symmetric:
                src = laid[L.mirror_of]
                if not hasattr(src, 'path_cost'):
                    continue
                L.on = {mirror[i] for i in src.on}
                L.crossed = {}
                for (i, j), t in src.crossed.items():
                    mi, mj = mirror[i], mirror[j]
                    L.crossed[(min(mi, mj), max(mi, mj))] = t if mi < mj else 1 - t
                L.path_cost = src.path_cost
        sides(laid, seeds)
        return cut_and_make(gname, spec, laid, set(seeds))
    for L in laid:
        # Snapping (Methods 3 and 4).
        L.on = {i for i in range(NV) if abs(L.f[i]) < SNAP}
        for (i, j), t in L.crossed.items():
            length = (V[j] - V[i]).length
            if t * length < SNAP:
                L.on.add(i)
            elif (1 - t) * length < SNAP:
                L.on.add(j)
    if symmetric:   # Methods 7: even out the sides
        for L in laid:
            M_ = laid[L.mirror_of]
            L.on_sym = L.on | {mirror[i] for i in M_.on}
        for L in laid:
            M_ = laid[L.mirror_of]
            new = {}
            for (i, j), t in L.crossed.items():
                mi, mj = mirror[i], mirror[j]
                key = (min(mi, mj), max(mi, mj))
                if key in M_.crossed:
                    tm = M_.crossed[key] if mi < mj else 1 - M_.crossed[key]
                    new[(i, j)] = (t + tm) * 0.5
                else:
                    new[(i, j)] = t
            L.crossed_sym = new
        for L in laid:
            L.on, L.crossed = L.on_sym, L.crossed_sym
    for L in laid:
        for i in L.on:
            L.f[i] = 0.0
    return cut_and_make(gname, spec, laid, set(seeds))


def cut_and_make(gname, spec, laid, seeds):
    # Clip each triangle by the loops whose hems touch it (cross one of its edges, or have one of its corners on them),
    # then keep the pieces joined to the seeds' (across edges both pieces keep a part of). Not by every loop: the garment is all that is inside each hem
    # beside it, and a loop says nothing of a part elsewhere. To the right leg's loop the left thigh above the left
    # stocking is as much outside as the right one is, so the triangles the left hem had cut were cut again by it, at
    # places with nothing to do with the hem: the stockings' and boots' tops were jagged, and the shoes' were not the
    # trousers' cuffs', cut on the same loop.
    def f_at(L, w):
        return sum(L.f[i] * x for i, x in w.items())

    def key_of(w):
        w = {i: x for i, x in w.items() if x > 1e-9}
        if len(w) == 1:
            return ('v', next(iter(w)))
        if len(w) == 2:
            i, j = sorted(w)
            return ('e', i, j, round(w[j], 6))
        return ('i',) + tuple(sorted((i, round(x, 6)) for i, x in w.items()))

    # The loops each hem point lies on (by base name: ankle for ankle.L), for "meet".
    hem_of = defaultdict(set)
    for L in laid:
        for i in L.on:
            hem_of[('v', i)].add(L.name.rsplit('.', 1)[0] if L.name.endswith(('.L', '.R')) else L.name)

    unplanned = []   # body edges cut where the hem doesn't cross them: there should be none

    def cut_point(L, P, Q, fp, fq):
        w = cut_point_(L, P, Q, fp, fq)
        hem_of[key_of(w)].add(L.name.rsplit('.', 1)[0] if L.name.endswith(('.L', '.R')) else L.name)
        return w

    def cut_point_(L, P, Q, fp, fq):
        on_edge = set(P) | set(Q)
        if len(on_edge) == 2:
            i, j = sorted(on_edge)
            t = L.crossed.get((i, j))
            if t is not None:
                return {i: 1 - t, j: t}
            if len(P) == 1 and len(Q) == 1:
                unplanned.append((L.name, i, j))
        s = fp / (fp - fq)
        w = defaultdict(float)
        for i, x in P.items():
            w[i] += x * (1 - s)
        for i, x in Q.items():
            w[i] += x * s
        return dict(w)

    pieces = []   # (triangle, [points as weight dicts])
    clipped = 0
    cut_by = {}   # a body triangle kept in part: the loops that cut it
    for k, tri in enumerate(body.tris):
        # (One a hem touches needn't have a corner in the region: a strap between two loops, a tank top's over the
        # shoulder, can hold no body vertex at all.)
        poly = [{i: 1.0} for i in tri]
        ends = [(min(a, b), max(a, b)) for a, b in zip(tri, tri[1:] + tri[:1])]
        touching = [L for L in laid if any(e in L.crossed for e in ends) or any(i in L.on for i in tri)]
        for L in touching:
            fs = [f_at(L, w) for w in poly]
            if all(x >= 0 for x in fs):
                continue
            clipped += 1
            new = []
            n = len(poly)
            for a in range(n):
                b = (a + 1) % n
                if fs[a] >= 0:
                    new.append(poly[a])
                if (fs[a] > 0 and fs[b] < 0) or (fs[a] < 0 and fs[b] > 0):
                    new.append(cut_point(L, poly[a], poly[b], fs[a], fs[b]))
            poly = new
            if len(poly) < 3:
                break
        if len(poly) >= 3:
            pieces.append((k, poly))
            if any(len(w) > 1 for w in poly):
                cut_by[k] = [L.name for L in touching if any(f_at(L, {i: 1.0}) < 0 for i in tri)]

    # The pieces joined to the seeds', by triangles and not by vertices: between two hems a garment can hold no body
    # vertex at all (a strap over the shoulder, the bra's side under the arm), and flooded by vertices the bra's back
    # never reached its front.
    by_edge = defaultdict(list)
    for n, (k, poly) in enumerate(pieces):
        tri = body.tris[k]
        for a, b in zip(tri, tri[1:] + tri[:1]):
            on_it = {key_of(w) for w in poly if {i for i, x in w.items() if x > 1e-9} <= {a, b}}
            if len(on_it) >= 2:
                by_edge[(min(a, b), max(a, b))].append(n)
    joined = defaultdict(list)
    for ns in by_edge.values():
        for n in ns:
            joined[n] += [m for m in ns if m != n]
    stack = [n for n, (k, _) in enumerate(pieces) if any(i in seeds for i in body.tris[k])]
    reached = set(stack)
    while stack:
        for m in joined[stack.pop()]:
            if m not in reached:
                reached.add(m)
                stack.append(m)
    if not reached:
        print('  SEEDS %s: no piece holds a seed vertex' % gname)
    pieces = [p_ for n, p_ in enumerate(pieces) if n in reached]
    if unplanned:
        print('  UNPLANNED %s: %d edges cut away from the hem: %s' % (gname, len(unplanned), unplanned[:6]))

    if spec.get('_pieces_only'):
        return [poly for _, poly in pieces]

    # Points, and triangles (a four-sided piece split for its angles).
    keys, pts = {}, []
    def index(w):
        kk = key_of(w)
        if kk not in keys:
            keys[kk] = len(pts)
            pts.append({i: x for i, x in w.items() if x > 1e-9})
        return keys[kk]
    pos = lambda w: sum((V[i] * x for i, x in w.items()), Vector())
    faces = []   # (triangle, [point index], [weights in its triangle])
    for k, poly in pieces:
        idx = [index(w) for w in poly]
        # Drop repeated points (a corner on the loop clipped onto itself).
        seq = []
        for p, w in zip(idx, poly):
            if not seq or seq[-1][0] != p:
                seq.append((p, w))
        if len(seq) > 1 and seq[0][0] == seq[-1][0]:
            seq.pop()
        while len(seq) >= 3:
            if len(seq) == 3:
                tris_ = [seq]
                seq = []
            else:
                # Cut off the corner that leaves the best shapes: for four sides, the split whose smallest angle is
                # largest (the shorter diagonal, Methods' rule, left slivers along the V2 body's long arm triangles);
                # for more, the corner that itself is the best triangle.
                n = len(seq)
                def least(*ps):
                    q = [pos(w) for _, w in ps]
                    best_ = 180.0
                    for a in range(3):
                        u, v = q[(a + 1) % 3] - q[a], q[(a + 2) % 3] - q[a]
                        if u.length < 1e-9 or v.length < 1e-9:
                            return 0.0
                        best_ = min(best_, math.degrees(u.angle(v)))
                    return best_
                def shape(a):
                    ear = least(seq[a - 1], seq[a], seq[(a + 1) % n])
                    return min(ear, least(seq[a - 1], seq[(a + 1) % n], seq[(a + 2) % n])) if n == 4 else ear
                c = max(range(n), key=shape)
                tris_ = [[seq[c - 1], seq[c], seq[(c + 1) % n]]]
                seq = seq[:c] + seq[c + 1:] if c > 0 else seq[1:]
            for t3 in tris_:
                A, B, C = (pos(w) for _, w in t3)
                if (B - A).cross(C - A).length > 1e-8:
                    faces.append((k, [p for p, _ in t3], [w for _, w in t3]))

    # Rim trim.
    trimmed = 0
    if trim:
        count = defaultdict(int)
        for _, ps, _ in faces:
            for a, b in zip(ps, ps[1:] + ps[:1]):
                count[(min(a, b), max(a, b))] += 1
        keep = []
        for face in faces:
            ps = face[1]
            P = [pos(pts[p]) for p in ps]
            area = (P[1] - P[0]).cross(P[2] - P[0]).length * 0.5
            opened = [(P[a] - P[(a + 1) % 3]).length for a in range(3)
                      if count[(min(ps[a], ps[(a + 1) % 3]), max(ps[a], ps[(a + 1) % 3]))] == 1]
            if opened and 2 * area / max(opened) < RIM:
                trimmed += 1
                continue
            keep.append(face)
        faces = keep

    used = sorted({p for _, ps, _ in faces for p in ps})
    remap = {p: n for n, p in enumerate(used)}
    offset = spec.get('offset', LAYER_OFFSET[spec.get('layer', 'OnSkin')])

    # Methods, "Lifting the hem over the garment beneath": a garment as near the skin as the trousers ("lift": true)
    # has its hems' points LIFT_CELLS further out and the points one edge in half that, so the trouser triangles its
    # hem crosses (partly covered, so drawn) stay beneath it.
    extra = defaultdict(float)
    # "meet": {loop: offset}: the hem points on that loop stand at that offset (another garment's, cut on the same loop)
    # in place of this garment's, so the two meet edge to edge in every key: the trousers' cuffs on the shoes' tops (0.1
    # against 0.15 left a ring of skin showing between them, once mended by hand and kept by the export's SEAMS).
    meet = spec.get('meet', {})
    if meet:
        open_count_ = defaultdict(int)
        for _, ps, _ in faces:
            for a, b in zip(ps, ps[1:] + ps[:1]):
                open_count_[(min(a, b), max(a, b))] += 1
        rim_ = {i for e, c in open_count_.items() if c == 1 for i in e}
        for kk, p in keys.items():
            if p in rim_:
                for ln, off_ in meet.items():
                    if ln in hem_of.get(kk, ()):
                        extra[p] = off_ - offset
    if spec.get('lift'):
        open_count = defaultdict(int)
        for _, ps, _ in faces:
            for a, b in zip(ps, ps[1:] + ps[:1]):
                open_count[(min(a, b), max(a, b))] += 1
        hem = {i for e, c in open_count.items() if c == 1 for i in e}
        for _, ps, _ in faces:
            if any(p in hem for p in ps):
                for p in ps:
                    extra[p] = max(extra[p], LIFT_CELLS * body.cell * (1.0 if p in hem else 0.5))

    ease = defaultdict(lambda: 1.0)   # each point's share of the offset

    def placed(co, nrm):
        out_ = []
        for p in used:
            n_ = sum((nrm[i] * x for i, x in pts[p].items()), Vector()).normalized()
            out_.append(sum(((co[i] + nrm[i] * (offset * ease[p])) * x for i, x in pts[p].items()), Vector()) + n_ * extra[p])
        return out_

    Mi = body.M.inverted()
    rest = placed(V, body.normals)
    # Where the skin is pinched (the V2 wrist's close rings), a thick offset pushes a small face through itself and it
    # turns over (the jacket's cuffs): its points' offset is eased, a little at a time and never below EASE_LEAST, until
    # it faces as the body's face does. In every key too, so the gap stays the same share.
    for _ in range(12):
        turned = set()
        for k, ps, _w in faces:
            A, B, C = (rest[remap[p]] for p in ps)
            a, b, c = (V[i] for i in body.tris[k])
            if (B - A).cross(C - A).normalized().dot((b - a).cross(c - a).normalized()) < EASE_TURNED:
                turned |= {p for p in ps if ease[p] > EASE_LEAST + 1e-6}
        if not turned:
            break
        for p in turned:
            ease[p] = max(EASE_LEAST, ease[p] * 0.85)
        rest = placed(V, body.normals)
    still = sum(1 for k, ps, _w in faces
                if (rest[remap[ps[1]]] - rest[remap[ps[0]]]).cross(rest[remap[ps[2]]] - rest[remap[ps[0]]]).dot(
                    (V[body.tris[k][1]] - V[body.tris[k][0]]).cross(V[body.tris[k][2]] - V[body.tris[k][0]])) < 0)
    if any(x < 1.0 for x in ease.values()) or still:
        print('  EASED %s: the offset at %d points (least %.2f of it), %d faces still turned over' % (
            gname, sum(1 for x in ease.values() if x < 1.0), min(ease.values()), still))
    if PLACES and out:
        # Where each point is on the body (pinned_hems.py): up to three body vertices and their shares, its share of the
        # offset and its extra lift, its rest place (world), and the triangles.
        import numpy
        idx = numpy.zeros((len(used), 3), int)
        share = numpy.zeros((len(used), 3))
        for n, p in enumerate(used):
            for c, (i, x) in enumerate(sorted(pts[p].items(), key=lambda ix: -ix[1])[:3]):
                idx[n, c], share[n, c] = i, x
        numpy.savez(os.path.join(out, gname + '.places.npz'), idx=idx, share=share,
                    ease=numpy.array([ease[p] for p in used]), extra=numpy.array([extra[p] for p in used]),
                    offset=offset, rest=numpy.array([tuple(r) for r in rest]),
                    tris=numpy.array([[remap[p] for p in ps] for _, ps, _ in faces]))
    old = bpy.data.objects.get(gname)
    if old is not None:
        bpy.data.objects.remove(old)
    mesh = bpy.data.meshes.new(gname)
    mesh.from_pydata([tuple(Mi @ p) for p in rest], [], [[remap[p] for p in ps] for _, ps, _ in faces])
    uv_body = body.me.uv_layers.active.uv if body.me.uv_layers.active else None
    if uv_body is not None:
        uvl = mesh.uv_layers.new(name='UVMap')
        n = 0
        for k, ps, ws in faces:
            corners = body.tris[k]
            loops_ = body.tri_loops[k]
            for w in ws:
                uv = Vector((0.0, 0.0))
                for c, lp in zip(corners, loops_):
                    uv += uv_body[lp].vector * w.get(c, 0.0)
                uvl.uv[n].vector = uv
                n += 1
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()
    g = bpy.data.objects.new(gname, mesh)
    body.obj.users_collection[0].objects.link(g)
    g.parent = body.rig
    g.matrix_world = body.M.copy()
    g.modifiers.new('Armature', 'ARMATURE').object = body.rig
    g['from_loops'] = ' '.join(spec['loops'])
    if spec.get('defs'):
        g['defs'] = spec['defs']
    wcache = {}
    for n, p in enumerate(used):
        mixed = defaultdict(float)
        for i, x in pts[p].items():
            if i not in wcache:
                wcache[i] = body.weights(i)
            for b, w in wcache[i].items():
                mixed[b] += w * x
        for b, w in mixed.items():
            if w > 1e-4:
                (g.vertex_groups.get(b) or g.vertex_groups.new(name=b)).add([n], w, 'REPLACE')
    if body.me.shape_keys:
        g.shape_key_add(name='Basis', from_mix=False)
        for kb in body.me.shape_keys.key_blocks[1:]:
            kco = [body.M @ Vector(d.co) for d in kb.data]
            key = g.shape_key_add(name=kb.name, from_mix=False)
            key.value = 0.0
            for n, p in enumerate(placed(kco, body.vertex_normals(kco))):
                key.data[n].co = Mi @ p

    # Checks (Methods, "Checks after every cut").
    tri_pos = [[rest[remap[p]] for p in ps] for _, ps, _ in faces]
    angles = []
    for A, B, C in tri_pos:
        for P, Q, R in ((A, B, C), (B, C, A), (C, A, B)):
            u, v = Q - P, R - P
            if u.length > 1e-9 and v.length > 1e-9:
                angles.append(math.degrees(u.angle(v)))
    count = defaultdict(int)
    for _, ps, _ in faces:
        for a, b in zip(ps, ps[1:] + ps[:1]):
            count[(min(a, b), max(a, b))] += 1
    opened = [e for e, c in count.items() if c == 1]
    over = [e for e, c in count.items() if c > 2]
    adj = defaultdict(list)
    for a, b in opened:
        adj[a].append(b)
        adj[b].append(a)
    seen, rings = set(), 0
    for s in adj:
        if s in seen:
            continue
        rings += 1
        stack = [s]
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            stack.extend(adj[x])
    print('LOOPCUT %s: %d triangles (%d body triangles clipped, %d rim slivers trimmed), %d vertices, %s at %.2f; '
          'hem rings %d (loops %d), edges over two faces %d; angles under 5 deg %d, under 10 deg %d, smallest %.1f'
          % (gname, len(faces), clipped, trimmed, len(used), spec.get('layer', 'OnSkin'), offset, rings, len(laid),
             len(over), sum(1 for a in angles if a < 5), sum(1 for a in angles if a < 10), min(angles) if angles else 0))
    if rings != len(laid):
        print('  RINGS %s: %d hem rings for %d loops: two hems meet, a piece is missing, or a seed is on the wrong side '
              'of a loop' % (gname, rings, len(laid)))
    made = defaultdict(int)
    for k, ps, ws in faces:
        made[k] += 1
    print('  %d body triangles kept whole, %d cut (giving %d triangles)' % (
        sum(1 for k in made if k not in cut_by), len(cut_by), sum(made[k] for k in cut_by)))
    for L in laid:
        mine = [k for k, ls in cut_by.items() if L.name in ls]
        print('  loop %-18s %3d body triangles cut into %3d,' % (L.name, len(mine), sum(made[k] for k in mine)), end='')
        hem = getattr(L, 'hem', None)
        print(' %3d crossings, %3d vertices on it%s, %d parts%s' % (
            len(L.crossed), len(L.on), '' if hem is None else ', off %.2f (most %.2f), zigzag %.3f, slip %.2f' % hem, len(set(L.part)), '' if not L.leaks else ', %d grazed edges (crossed twice)' % len(L.leaks)))
    return g


def export(g):
    bpy.ops.object.select_all(action='DESELECT')
    g.select_set(True)
    body.rig.select_set(True)
    bpy.context.view_layer.objects.active = g
    path = os.path.join(out, g.name + '.glb')
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format='GLB', export_extras=True,
                              export_skins=True, export_all_influences=True,   # (up to 7 bones a body vertex: 4 is the default)
                              export_morph=True, export_morph_normal=False,
                              export_animations=False, export_apply=False, export_materials='NONE')
    print('GLB %s' % path)


def cut_polygons(gname):
    """The garment gname's faces as cut (garments.json), not yet pushed out: each a list of points, each point a body
    vertex's share {vertex: share} (one vertex, two on a body edge, three inside a triangle), wound as the body's."""
    spec = dict(GARMENTS[gname], _pieces_only=True)
    return build(gname, spec)


if MAIN:
    for gname, spec in GARMENTS.items():
        if only and gname not in only:
            continue
        if spec.get('top_only'):
            continue   # a top for make_duster.py --loops, not a garment of its own
        export(build(gname, spec))
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
