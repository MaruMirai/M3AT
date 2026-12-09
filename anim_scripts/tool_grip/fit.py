"""Fit a tool fist on the v2 hand: finger curl (knuckle, middle) and the handle's line (along, out, tilt, cant) so the
handle sits on the palm, the fingers wrap it, and nothing sinks in."""
import sys, os, json, math, random, numpy as np, bpy
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import walk
os.makedirs('/tmp/tool_grip', exist_ok=True)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
args = json.loads(sys.argv[sys.argv.index('--') + 1])
rigobj = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
if rigobj.animation_data: rigobj.animation_data.action = None
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0
L = walk.LEG
X0, _ = walk.take_at('pickaxe', 0.0)
FR = {}
for side in 'RL':
    sign = -1 if side == 'R' else 1; hn = 'hand.' + side
    d0 = (walk.tail[hn] - walk.head[hn]).normalized()
    n0 = Vector((sign * walk.HAND_PALM[0], walk.HAND_PALM[1], walk.HAND_PALM[2])); t0 = -sign * d0.cross(n0)
    t0 = (t0 - t0.dot(d0) * d0).normalized(); n0 = (n0 - n0.dot(d0) * d0).normalized()
    FR[side] = (sign, hn, d0, n0, t0)
SIDES = args.get('sides', 'RL')
cache = {}
def hand_bvh(k1, k2, th):
    sign, hn, d0, n0, t0 = FR[side]
    key = (side, round(k1, 3), round(k2, 3), round(th, 3))
    if key not in cache:
        X = dict(X0); walk.close_hand(X, side, sign, (k1, k2, th, 1.0)); walk.apply_pose(X); bpy.context.view_layer.update()
        ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.data
        Minv = X[hn].inverted(); h0 = walk.head[hn]; ri = rigobj.matrix_world.inverted(); mw = ev.matrix_world
        V = [Minv @ (ri @ (mw @ v.co)) - h0 for v in me.vertices]
        cache[key] = BVHTree.FromPolygons(V, [list(p.vertices) for p in me.polygons])
    return cache[key]
def line(along, out, tilt, cant):
    sign, hn, d0, n0, t0 = FR[side]
    a, c = math.radians(tilt), math.radians(cant)
    way = ((t0 * math.cos(a) + d0 * math.sin(a)) * math.cos(c) - n0 * math.sin(c)).normalized()
    return d0 * along * L + n0 * out * L, way
R = args.get('r', 0.028)
TOL, NEAR = 0.003, 0.008
def measure(p):
    k1, k2, th, along, out, tilt, cant = p
    bvh = hand_bvh(k1, k2, th); at, way = line(along, out, tilt, cant); n0 = FR[side][3]
    u = n0 - n0.dot(way) * way; u.normalize(); w = way.cross(u)
    pen, touch, palm, n = 0.0, 0, [], 0
    span = args.get('span', 0.035)
    for i in range(-4, 5):
        c = at + way * (span * L * i / 4)
        for j in range(16):
            ang = j * math.pi / 8
            r = u * math.cos(ang) + w * math.sin(ang)
            q = c + r * R * L
            loc, nor, _, _ = bvh.find_nearest(q)
            s = (q - loc).length / L * (1 if (q - loc).dot(nor) >= 0 else -1)
            n += 1
            pen += max(0.0, -s - TOL) ** 2
            touch += s < NEAR
            if j == 8: palm.append(s)   # the side toward the palm (-n)
    return pen / n, touch / n, palm
def cost(p):
    global side
    total = 0.0
    for side in SIDES:
        total += cost1(p)
    return total / len(SIDES)
def cost1(p):
    pen, touch, palm = measure(p)
    palm_gap = sum(max(0.0, s - TOL) ** 2 + max(0.0, -s - TOL) ** 2 for s in palm) / len(palm)
    return 4000 * pen / 1e-4 * 1e-4 * 1e4 + 3e4 * palm_gap - touch + (0 if p[0] <= 1.05 and p[1] <= 1.05 else 99)
cur = [1.0, 1.0, 1.0, walk.WORK_GRIP + walk.TOOL_FIST_ALONG, walk.WORK_PALM - walk.TOOL_FIST_IN, walk.TOOL_FIST_TILT, walk.TOOL_FIST_CANT]
print('CUR', [round(x, 3) for x in cur], 'cost %.3f' % cost(cur))
random.seed(1)
steps = args.get('steps', [0.1, 0.1, 0.2, 0.01, 0.01, 8.0, 8.0])   # a 0 holds that value at its start
best_all = None
for start in args.get('starts', [[0.6, 0.6, 1.0, 0.09, 0.06, 20.0, 0.0], [0.8, 0.8, 1.0, 0.1, 0.05, 30.0, 10.0], [0.4, 0.7, 1.0, 0.1, 0.06, 10.0, 0.0]]):
    p = list(start); c = cost(p); sc = 1.0
    for it in range(args.get('iters', 500)):
        q = [x + random.gauss(0, s * sc) for x, s in zip(p, steps)]
        q[2] = min(max(q[2], 0.0), 1.2)
        cq = cost(q)
        if cq < c: p, c = q, cq
        if it % 100 == 99: sc *= 0.6
    print('FIT', [round(x, 3) for x in p], 'cost %.3f' % c)
    for side in SIDES:
        m = measure(p); print('   ', side, 'pen %.2e touch %.2f palm %s' % (m[0], m[1], [round(v, 3) for v in m[2]]))
    if best_all is None or c < best_all[0]: best_all = (c, p)
json.dump(best_all[1], open(args.get('out', '/tmp/tool_grip/fit.json'), 'w'))
