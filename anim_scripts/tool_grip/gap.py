# Measure a work stroke's fists against its tool handle on the v2 rig (take_at poses; see dev_notes/clips.md, "Tool grips on the v2 hand").
#   blender -b Models/v2body.blend --python anim_scripts/tool_grip/gap.py -- '{"n":24}'   (writes /tmp/tool_grip/gap.json, held.json)
"""Blender (v2body.blend): pose take_at strokes, measure each fist's gap to the tool's handle."""
import sys, os, json, numpy as np, bpy
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import walk
os.makedirs('/tmp/tool_grip', exist_ok=True)
from mathutils import Vector, Matrix
args = json.loads(sys.argv[sys.argv.index('--') + 1]) if '--' in sys.argv else {}
for k, v in args.get('set', {}).items(): setattr(walk, k, v)
MOD = "/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/"
ISO = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models/')
def wood(name):
    p = MOD + name + '.obj'
    if not os.path.exists(p): p = ISO + name + '.obj'
    vs, mat, out = [], None, []
    allv = []
    for line in open(p):
        if line.startswith('v '): allv.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('usemtl'): mat = line.split()[1]
        elif line.startswith('f ') and 'wood' in mat:
            out += [int(t.split('/')[0]) - 1 for t in line.split()[1:]]
    g = np.array(allv)[sorted(set(out))]
    return np.stack([-g[:, 0], -g[:, 2], g[:, 1]], 1)   # game -> Blender axes
rig = walk.arm if hasattr(walk, 'arm') else None
rigobj = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
if rigobj.animation_data: rigobj.animation_data.action = None
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0
for o in bpy.data.objects:
    if o.type == 'MESH' and o is not body: o.hide_viewport = True
vg = {g.index: g.name for g in body.vertex_groups}
def side_verts(s):
    names = {'hand.' + s, 'hand.%s.001' % s, 'hand.%s.002' % s, 'thumb.' + s, 'thumb.%s.001' % s}
    out = []
    for v in body.data.vertices:
        w = sum(g.weight for g in v.groups if vg.get(g.group) in names)
        if w > 0.5: out.append(v.index)
    return np.array(out)
H = {s: side_verts(s) for s in 'LR'}
inv = np.array(rigobj.matrix_world.inverted())
res = {}
for kind, model in (('pickaxe', 'tool_pickaxe'), ('axe', 'tool_felling_axe')):
    W = wood(model)
    r = np.median(np.hypot(W[:, 0], W[:, 1])); z0, z1 = W[:, 2].min(), W[:, 2].max()
    held = walk.take_held(kind)
    rows = []
    N = args.get('n', 24)
    for i in range(N):
        t = i / N
        X, clamp = walk.take_at(kind, t)
        walk.apply_pose(X); bpy.context.view_layer.update(); bpy.context.view_layer.update()
        ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        c = np.empty(len(ev.data.vertices) * 3, np.float32); ev.data.vertices.foreach_get('co', c)
        mw = np.array(ev.matrix_world); P = c.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        P = P @ inv[:3, :3].T + inv[:3, 3]
        hand = np.array(rigobj.pose.bones['hand.R'].matrix) @ np.array(rigobj.data.bones['hand.R'].matrix_local.inverted())
        M = np.array(X['hand.R'] @ held)   # tool in armature space (walk's own)
        M2 = hand @ np.array(held)          # tool by the rig's evaluated hand
        Mi = np.linalg.inv(M2)
        row = dict(t=round(t, 3), clamp=round(clamp / walk.LEG, 3), rig_vs_walk=round(float(np.abs(M - M2)[:3, 3].max() / walk.LEG), 4))
        scale = np.linalg.norm(M2[:3, 0])
        for s in 'LR':
            Q = P[H[s]] @ Mi[:3, :3].T + Mi[:3, 3]   # model space
            zc = np.clip(Q[:, 2], z0, z1)
            d = np.sqrt(Q[:, 0] ** 2 + Q[:, 1] ** 2 + (Q[:, 2] - zc) ** 2) - r
            d = d * scale / walk.LEG   # leg lengths
            row[s + '_gap'] = round(float(d.min()), 3)          # nearest hand vertex to the handle surface (+ floating)
            row[s + '_in'] = int((d < -0.005).sum())             # vertices sunk in the handle
            cen = Q.mean(0); row[s + '_mid'] = round(float((np.hypot(cen[0], cen[1]) - r) * scale / walk.LEG), 3)
            row[s + '_z'] = round(float(cen[2]), 3)
            sg = -1 if s == 'R' else 1
            at, _ = walk.tool_fist(s, sg)
            dl = np.array(rigobj.pose.bones['hand.' + s].matrix) @ np.array(rigobj.data.bones['hand.' + s].matrix_local.inverted())
            g = dl @ np.array(list(walk.head['hand.' + s] + at) + [1.0])
            gm = Mi @ g
            row[s + '_off'] = round(float(np.hypot(gm[0], gm[1]) * scale / walk.LEG), 3)   # grip point off the handle's axis
            row[s + '_along'] = round(float(gm[2]), 3)                                    # model units from the tool's origin
            gw = np.linalg.inv(M) @ (np.array(X['hand.' + s]) @ np.array(list(walk.head['hand.' + s] + at) + [1.0]))
            row[s + '_woff'] = round(float(np.hypot(gw[0], gw[1]) * scale / walk.LEG), 3)
            row[s + '_drift'] = round(float(np.linalg.norm(dl[:3, 3] - np.array(X['hand.' + s])[:3, 3] + (dl[:3, :3] - np.array(X['hand.' + s])[:3, :3]) @ np.array(walk.head['hand.' + s])) / walk.LEG), 3)
        rows.append(row)
    res[kind] = dict(radius_leg=float(r * np.linalg.norm(M2[:3, 0]) / walk.LEG), rows=rows)
open(args.get('out', '/tmp/tool_grip/gap.json'), 'w').write(json.dumps(res, indent=1))
print('GAPDONE')
dump = {}
for kind, model in (('pickaxe', 'tool_pickaxe'), ('axe', 'tool_felling_axe')):
    W = wood(model)
    dump[kind] = dict(held=[list(r) for r in walk.take_held(kind)], r=float(np.median(np.hypot(W[:, 0], W[:, 1]))), z0=float(W[:, 2].min()), z1=float(W[:, 2].max()))
dump['H'] = {s: H[s].tolist() for s in 'LR'}; dump['LEG'] = walk.LEG; dump['inv'] = inv.tolist()
open(os.path.dirname(args.get('out', '/tmp/tool_grip/x'))+'/held.json', 'w').write(json.dumps(dump))
