"""Measures how well a body key animates, clip by clip, against the chibi: the game's baked clips (anim.txt) posed on
both rigs in the posable file (as clip_renders.py does: the same turns, the hips' move scaled by each rig's hip height),
and for every frame sampled, on each body:

  - skin faults: each triangle's stretch against its own rest triangle (the singular values s1 >= s2 of its 2D
    deformation), counted as crushed (area under CRUSH of rest), stretched (over STRETCH), sheared (s1/s2 over SHEAR)
    or turned over (its normal against the rest normal carried by the triangle's own bones' turn), by body region;
  - hands in the body: hand and forearm vertices inside the trunk, legs or head (nearest surface point, against its
    normal), the deepest in cells; and one thigh/shin inside the other;
  - the neck's top out of the head: neck vertices above the head's lowest point at rest that come out of the Head;
  - the floor: the lowest vertex's height in cells (clips that lie down are upright in the file, so left out).

  python3 measure.py <posable .blend> <out folder> [--step N] [--model NAME] [clip ...]   (runs Blender, 8 at once)

NAME is the posable copy's suffix: 'stylized' (Body_stylized, Head_stylized, metarig_stylized) or 'curvy'.
Writes <out>/measure.json (per clip, per figure) and <out>/report.txt (the clips where the key does worst against the
chibi). render_worst.py renders the frames it names."""
import os, sys, json, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
_argv = sys.argv; sys.argv = sys.argv[:1]          # clip_renders runs its Blender side when it sees '--'
from clip_renders import read_anim, pick, qmat, G, BL
sys.argv = _argv

CRUSH, STRETCH, SHEAR = 0.35, 2.2, 3.0
CELL_UNITS = 29.63 / 1.25          # the chibi's idle height is FIGURE_HEIGHT (1.25 cells) and 29.63 units
LYING = ('sleep', 'downed', 'downed_side', 'lovin_', 'spoon_', 'baby', 'dead', 'ragdoll', 'lie', 'knockdown', 'die',
         'caged', 'carried_', 'crawl', 'swim', 'tread', 'roll', 'dive_', 'getup')

def region(bone):
    b = bone
    for key, name in (('thumb', 'hand'), ('f_', 'hand'), ('palm', 'hand'), ('hand', 'hand'), ('forearm', 'forearm'),
                      ('wrist', 'forearm'), ('fore_roll', 'forearm'), ('elbow', 'elbow'), ('blade', 'shoulder'), ('hip_half', 'hips'),
                      ('push_belly', 'belly'), ('upper_arm', 'upper_arm'), ('arm_', 'upper_arm'), ('shoulder', 'shoulder'),
                      ('breast', 'chest'), ('thigh', 'thigh'), ('knee', 'knee'), ('shin', 'shin'), ('foot', 'foot'),
                      ('toe', 'foot'), ('heel', 'foot'), ('pelvis', 'hips'), ('spine.006', 'head'), ('spine.005', 'neck'),
                      ('spine.004', 'neck'), ('spine.003', 'chest'), ('spine.002', 'chest'), ('spine.001', 'belly'),
                      ('spine', 'hips')):
        if key in b:
            side = '.L' if b.endswith('.L') or '.L.' in b else '.R' if b.endswith('.R') or '.R.' in b else ''
            return name + side
    return 'other'

def blender_main():
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree
    a = sys.argv[sys.argv.index('--') + 1:]; job = json.load(open(a[0])); out = a[1]; model = a[2]
    bones, keyed, clips = read_anim(); names = [b for b, _ in bones[:keyed]]
    ob = bpy.data.objects
    rigs = [ob['metarig'], ob['metarig_' + model]]
    figs = [(ob['Body'], ob['Head']), (ob['Body_' + model], ob['Head_' + model])]
    key = model.capitalize()
    for r in rigs:
        if r.animation_data: r.animation_data.action = None
    for o in ('Body', 'Body_' + model):
        for kb in ob[o].data.shape_keys.key_blocks[1:]:
            kb.value = 0
    ob['Body_' + model].data.shape_keys.key_blocks[key].value = 1
    game_spine = bones[0][1]; units = rigs[0].data.bones['spine'].head_local.z / game_spine[1]
    orders = [sorted(r.data.bones, key=lambda b: len(b.parent_recursive)) for r in rigs]
    hip = [r.data.bones['spine'].head_local.z / rigs[0].data.bones['spine'].head_local.z for r in rigs]
    dg = bpy.context.evaluated_depsgraph_get()

    def pose(rig, order, fr, hs):
        arm = rig.data; live = 'arm_aim.L' in arm.bones; P = {}
        if fr is None:
            for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
            return
        R = [G.T @ qmat(fr[i, :4]) @ G for i in range(keyed)]
        move = G.T @ (fr[0, 4:7] - game_spine) * units
        for b in order:
            n = b.name; pb = rig.pose.bones[n]
            pk = P[b.parent.name] if b.parent else Matrix.Identity(4)
            at = pk if b.parent else Matrix.Translation(Vector(move * hs))
            src = 'upper_arm' + n[7:] if n.startswith('arm_aim.') else n
            if src in names:
                h = b.head_local; P[n] = Matrix.Translation(at @ h) @ Matrix(R[names.index(src)].tolist()).to_4x4() @ Matrix.Translation(-h)
                if live and n.startswith('upper_arm.'): continue
                pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ P[n] @ b.matrix_local
            else: P[n] = pk

    def coords(o, rig):
        e = o.evaluated_get(dg); me = e.data; n = len(me.vertices)
        c = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', c); c = c.reshape(-1, 3).astype(np.float64)
        M = np.array(o.matrix_world); c = c @ M[:3, :3].T + M[:3, 3]
        return c - np.array(rig.location)

    def inside(points, verts, tris, cap):
        """Depth (units) of each point inside the surface (0 outside), by the nearest surface point and its normal."""
        if len(points) == 0 or len(tris) == 0: return np.zeros(len(points))
        bvh = BVHTree.FromPolygons([Vector(v) for v in verts], [tuple(int(i) for i in t) for t in tris], all_triangles=True)
        d = np.zeros(len(points))
        for i, p in enumerate(points):
            loc, nrm, idx, dist = bvh.find_nearest(Vector(p), cap)
            if loc is None: continue
            if (Vector(p) - loc).dot(nrm) < 0: d[i] = dist
        return d

    # Per figure, once: triangles, each vertex's strongest deform bone and region, the rest shapes.
    info = []
    for (body, head), rig in zip(figs, rigs):
        deform = {b.name for b in rig.data.bones if b.use_deform}
        gn = {g.index: g.name for g in body.vertex_groups}
        dom = []
        for v in body.data.vertices:
            gs = [g for g in v.groups if gn[g.group] in deform and g.weight > 0]
            dom.append(gn[max(gs, key=lambda g: g.weight).group] if gs else '')
        body.data.calc_loop_triangles(); tris = np.array([t.vertices[:] for t in body.data.loop_triangles])
        head.data.calc_loop_triangles(); htris = np.array([t.vertices[:] for t in head.data.loop_triangles])
        reg = [region(d) for d in dom]
        vb = np.array(dom, dtype=object)
        # a triangle's region: its vertices' commonest region
        treg = []
        for t in tris:
            rs = [reg[i] for i in t]; treg.append(max(set(rs), key=rs.count))
        info.append(dict(tris=tris, htris=htris, reg=np.array(reg), treg=np.array(treg), dom=vb))
    for k, ((body, head), rig) in enumerate(zip(figs, rigs)):
        pose(rig, orders[k], None, 1)
    dg.update(); bpy.context.view_layer.update()
    for k, ((body, head), rig) in enumerate(zip(figs, rigs)):
        I = info[k]; V = coords(body, rig); H = coords(head, rig); I['rest'] = V; I['hrest'] = H
        t = I['tris']; e1 = V[t[:, 1]] - V[t[:, 0]]; e2 = V[t[:, 2]] - V[t[:, 0]]; nrm = np.cross(e1, e2)
        I['rarea'] = np.linalg.norm(nrm, axis=1) / 2; I['rnorm'] = nrm / np.maximum(np.linalg.norm(nrm, axis=1)[:, None], 1e-12)
        # rest frame of each triangle (2D): u along e1, v in plane
        u = e1 / np.linalg.norm(e1, axis=1)[:, None]; w = np.cross(I['rnorm'], u)
        I['rest2'] = np.stack([np.stack([np.sum(e1 * u, 1), np.sum(e1 * w, 1)], 1), np.stack([np.sum(e2 * u, 1), np.sum(e2 * w, 1)], 1)], 1)
        r = I['reg']
        I['hand'] = np.where(np.char.startswith(r.astype(str), 'hand') | np.char.startswith(r.astype(str), 'forearm'))[0]
        # what the hands may not go into: the trunk, legs and head (not the arms, not the shoulders' caps)
        tgt_reg = ('hips', 'belly', 'chest', 'neck', 'thigh', 'knee', 'shin', 'foot')
        tt = [i for i, tr in enumerate(I['treg']) if tr.split('.')[0] in tgt_reg]
        I['tgt'] = t[tt]
        I['legL'] = np.where([x.split('.')[0] in ('thigh', 'knee', 'shin') and x.endswith('.L') for x in r])[0]
        I['legR'] = np.where([x.split('.')[0] in ('thigh', 'knee', 'shin') and x.endswith('.R') for x in r])[0]
        I['legRt'] = t[[i for i, tr in enumerate(I['treg']) if tr.split('.')[0] in ('thigh', 'knee', 'shin') and tr.endswith('.R')]]
        # the neck's top: neck vertices inside the Head at rest (hidden by it), which a pose must not bring out
        nk = np.where([x.startswith('neck') for x in r])[0]
        I['neck'] = nk[inside(V[nk], H, I['htris'], 3.0) > 0] if len(nk) else nk
        I['size'] = V[:, 2].max() - V[:, 2].min()

    results = {}
    for c, fs in job:
        K = clips[c]; rec = [dict(frames=[]) for _ in figs]
        for f in fs:
            for k, rig in enumerate(rigs): pose(rig, orders[k], K[f], hip[k])
            for _ in range(3): bpy.context.view_layer.update()
            if os.environ.get('STYLE_IK') == '1':   # arm_ik.py: the style's hands where the chibi's are, against the chest
                sys.path.insert(0, HERE); import arm_ik; arm_ik.solve_arms(rigs[0], rigs[1], clip=c)
            for k, ((body, head), rig) in enumerate(zip(figs, rigs)):
                I = info[k]; V = coords(body, rig); H = coords(head, rig); t = I['tris']
                e1 = V[t[:, 1]] - V[t[:, 0]]; e2 = V[t[:, 2]] - V[t[:, 0]]; nrm = np.cross(e1, e2)
                area = np.linalg.norm(nrm, axis=1) / 2; ar = area / np.maximum(I['rarea'], 1e-12)
                # stretch: the 3D edges against the rest 2D ones -> singular values
                D = np.stack([e1, e2], 2)                         # n x 3 x 2
                Rinv = np.linalg.pinv(np.transpose(I['rest2'], (0, 2, 1)))   # n x 2 x 2
                F = D @ Rinv; s = np.linalg.svd(F, compute_uv=False); shear = s[:, 0] / np.maximum(s[:, 1], 1e-9)
                # turned over: against the rest normal turned by the triangle's first vertex's strongest bone
                flips = np.zeros(len(t), bool)
                rot = {}
                for i, tri in enumerate(t):
                    b = I['dom'][tri[0]]
                    if not b: continue
                    if b not in rot:
                        pb = rig.pose.bones[b]; rot[b] = np.array((pb.matrix @ rig.data.bones[b].matrix_local.inverted()).to_3x3())
                    flips[i] = (rot[b] @ I['rnorm'][i]) @ nrm[i] < 0
                bad = (ar < CRUSH) | (ar > STRETCH) | (shear > SHEAR) | flips
                regs = {}
                for i in np.where(bad)[0]:
                    regs[I['treg'][i]] = regs.get(I['treg'][i], 0) + 1
                hand = inside(V[I['hand']], np.vstack([V, H]), np.vstack([I['tgt'], I['htris'] + len(V)]), 3.0)
                legs = inside(V[I['legL']], V, I['legRt'], 3.0)
                neck_out = 0.0
                if len(I['neck']):
                    hb = BVHTree.FromPolygons([Vector(v) for v in H], [tuple(int(i) for i in x) for x in I['htris']], all_triangles=True)
                    for p in V[I['neck']]:
                        loc, n2, idx, dist = hb.find_nearest(Vector(p), 3.0)
                        if loc is not None and (Vector(p) - loc).dot(n2) > 0: neck_out = max(neck_out, dist)
                hi = int(np.argmax(hand)) if len(hand) else 0
                rec[k]['frames'].append(dict(
                    f=int(f), crushed=int((ar < CRUSH).sum()), stretched=int((ar > STRETCH).sum()), sheared=int((shear > SHEAR).sum()),
                    flipped=int(flips.sum()), minarea=float(ar.min()), maxarea=float(ar.max()), maxshear=float(shear.max()),
                    regions=regs, hand=float(hand.max() / CELL_UNITS) if len(hand) else 0.0,
                    hand_where=I['reg'][I['hand'][hi]] if len(hand) else '', hand_n=int((hand > 0.15).sum()),
                    legs=float(legs.max() / CELL_UNITS) if len(legs) else 0.0, neck=float(neck_out / CELL_UNITS),
                    floor=float(min(V[:, 2].min(), H[:, 2].min()) / CELL_UNITS)))
        results[c] = rec
    json.dump(results, open(out, 'w'))
    print('MEASURED', len(job))

def report(res, out):
    figs = ('chibi', 'key')
    lines = []
    def worst(c, k, field): return max(fr[field] for fr in res[c][k]['frames'])
    def total(c, k): return max(fr['crushed'] + fr['stretched'] + fr['sheared'] + fr['flipped'] for fr in res[c][k]['frames'])
    rows = []
    for c in res:
        lying = c.startswith(LYING)
        r = dict(clip=c, skin=(total(c, 0), total(c, 1)), hand=(worst(c, 0, 'hand'), worst(c, 1, 'hand')),
                 legs=(worst(c, 0, 'legs'), worst(c, 1, 'legs')), neck=(worst(c, 0, 'neck'), worst(c, 1, 'neck')),
                 sink=(None, None) if lying else (min(fr['floor'] for fr in res[c][0]['frames']), min(fr['floor'] for fr in res[c][1]['frames'])),
                 lift=(None, None) if lying else (min(fr['floor'] for fr in res[c][0]['frames']), min(fr['floor'] for fr in res[c][1]['frames'])))
        rows.append(r)
    def fmt(r, field, unit=''):
        a, b = r[field]; return '%s: chibi %s, key %s' % (field, ('%.3f' % a) if isinstance(a, float) else a, ('%.3f' % b) if isinstance(b, float) else b)
    lines.append('Faulty triangles (most in any frame), the key against the chibi; worst 30 by the key\'s excess:')
    for r in sorted(rows, key=lambda r: -(r['skin'][1] - r['skin'][0]))[:30]:
        c = r['clip']; f = max(res[c][1]['frames'], key=lambda fr: fr['crushed'] + fr['stretched'] + fr['sheared'] + fr['flipped'])
        lines.append('  %-36s chibi %3d  key %3d   (frame %d: crushed %d stretched %d sheared %d flipped %d; %s)' % (
            c, r['skin'][0], r['skin'][1], f['f'], f['crushed'], f['stretched'], f['sheared'], f['flipped'],
            ', '.join('%s %d' % kv for kv in sorted(f['regions'].items(), key=lambda kv: -kv[1])[:4])))
    lines.append('\nHands/forearms inside the trunk, legs or head (deepest, cells); worst 30 by the key:')
    for r in sorted(rows, key=lambda r: -r['hand'][1])[:30]:
        c = r['clip']; f = max(res[c][1]['frames'], key=lambda fr: fr['hand'])
        lines.append('  %-36s chibi %.3f  key %.3f   (frame %d, %s, %d vertices over 0.15 units)' % (c, r['hand'][0], r['hand'][1], f['f'], f['hand_where'], f['hand_n']))
    lines.append('\nOne leg inside the other (deepest, cells); worst 15 by the key:')
    for r in sorted(rows, key=lambda r: -r['legs'][1])[:15]:
        lines.append('  %-36s chibi %.3f  key %.3f' % (r['clip'], r['legs'][0], r['legs'][1]))
    lines.append('\nThe neck\'s top out of the head (furthest, cells); worst 20 by the key:')
    for r in sorted(rows, key=lambda r: -r['neck'][1])[:20]:
        c = r['clip']; f = max(res[c][1]['frames'], key=lambda fr: fr['neck'])
        lines.append('  %-36s chibi %.3f  key %.3f   (frame %d)' % (c, r['neck'][0], r['neck'][1], f['f']))
    lines.append('\nThe floor (lowest point, cells; below 0 sinks; lying clips left out); the 20 that differ most:')
    fl = [r for r in rows if r['sink'][0] is not None]
    for r in sorted(fl, key=lambda r: -abs(r['sink'][1] - r['sink'][0]))[:20]:
        c = r['clip']; f = min(res[c][1]['frames'], key=lambda fr: fr['floor'])
        lines.append('  %-36s chibi %+.3f  key %+.3f   (frame %d)' % (c, r['sink'][0], r['sink'][1], f['f']))
    n = len(rows)
    lines.insert(0, 'Clips measured: %d. Totals: clips where the key has more faulty triangles than the chibi: %d; hands deeper '
                    'than 0.02 cells past the chibi: %d; neck out past 0.01: %d.\n' % (
        n, sum(r['skin'][1] > r['skin'][0] for r in rows), sum(r['hand'][1] > r['hand'][0] + 0.02 for r in rows),
        sum(r['neck'][1] > 0.01 for r in rows)))
    open(out, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))

def main():
    args = sys.argv[1:]; step = 2; model = 'stylized'
    if '--step' in args: i = args.index('--step'); step = int(args[i + 1]); del args[i:i + 2]
    if '--model' in args: i = args.index('--model'); model = args[i + 1]; del args[i:i + 2]
    blend, out = os.path.abspath(args[0]), os.path.abspath(args[1]); os.makedirs(out, exist_ok=True)
    bones, keyed, clips = read_anim(); todo = pick(clips, args[2:])
    jobs = 8; parts = [[(c, list(range(0, len(clips[c]), step))) for c in todo[k::jobs]] for k in range(jobs)]
    ps = []
    for k, part in enumerate(parts):
        if not part: continue
        j = os.path.join(out, 'mjob%d.json' % k); json.dump(part, open(j, 'w'))
        ps.append((subprocess.Popen([BL, '-b', blend, '--python', os.path.abspath(__file__), '--', j, j + '.out', model],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), j))
    res = {}
    for p, j in ps:
        o = p.communicate()[0]
        if 'MEASURED' not in o: print(o[-4000:]); continue
        res.update(json.load(open(j + '.out')))
    json.dump(res, open(os.path.join(out, 'measure.json'), 'w'))
    report(res, os.path.join(out, 'report.txt'))

if '--' in sys.argv:
    blender_main()
elif __name__ == '__main__':
    main()
