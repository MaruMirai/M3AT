"""The shipped Rimbody gym clips (anim.txt's gym_* clips, with their props' placings: gym_prop and gym_fixed lines) on
the chibi and on a body style (the Humanoid) side by side, as videos for the Rimbody previews page (2026-12-12).

  python3 render_gym_style.py <posable .blend> <out folder> [clip ...] [--jobs n] [--size px] [--slow k] [--no-ik]

The posable .blend: the chibi (metarig, Body, Head) and the style's copy to pose (metarig_stylized, Body_stylized,
Head_stylized), as anim_scripts/stylized/posable_now.py or build_blend.py writes it. Each clip frame is posed on both
rigs by clip_renders.pose_frame (each keyed bone's world turn, the hips' move scaled by each rig's hip height, as the
game's legScale does), and the props are put in by their placings in the clips' model space, the same placing for both
figures (the game draws them in model space for either body).

The style's hands: the clips' turns carry its longer arms' hands off the bar and the handles, so each hand is solved to
where the chibi's hand is (arm_ik.py's object-clip rule: the chibi's hand place in model space, the style's elbow bent
the chibi's way). The game doesn't do this for the gym clips yet (StyleArms.cs's ObjectClips lists only the
instruments, benches and desk); --no-ik renders them as the game draws them now. The legs are left as the clip turns
them (no foot IK, here or in the game).

Each video is a 2x2 grid: the three-quarter view on top, the side below, the chibi left and the style right, each over
its own floor, both framed alike. Clips run at anim.txt's own rate (gym_export.GYM_FPS, 24), two loops; --slow k also
writes <clip>_slow.mp4 at 1/k speed."""
import os, sys, json, math, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
STYLED = os.path.join(ROOT, 'anim_scripts', 'stylized')
ANIM = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt")
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
PACK = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3852012310/Models')
# The props' models as the game picks them (RimbodyMotion.cs: pack:<name> from the meshes pack, the dumbbell cut out of
# its pair, the carried chunk drawn as one of IsoRim's boulders (boulder_1, every fit's, with an underside) and the
# kettlebell from the pack).
MODELS = {'pack:dumbbell_one': os.path.join(ROOT, 'previews/night_2026-12-08/2_rimbody/props/dumbbell_one.obj'),
          'chunk': os.path.join(ROOT, 'previews/props/boulder_1_capped.obj'),
          'kettle': os.path.join(PACK, 'Rimbody_Kettlebell.obj')}
FPS = 24
# The style's own fits a clip (Maru, 2026-12-12, on the Humanoid): reach: each wrist where the chibi's arm grown to the
# style's length puts it (full extension where the chibi's is full); follow: the props moved with the hands (a side or
# 'both'); rigid: that prop's move given to both hands, so they stay on it; neck: that prop kept on the style's own
# neck, the hands on it; hang: the body lowered till the arms hang straight from the rail, the feet kept off the floor;
# lie: the body moved onto the ball; meet: that prop brought to the hands where they fall short of it, while the
# chibi's are on it; free: the arms as the clip turns them (no hand matching); ramp: the rule eased in
# over the clip's last that many seconds (the bench's bar coming off the hooks); window: the reach rule only over those
# output seconds (the squat lead-in's overhead stretch). --no-fits: none (the hands at the
# chibi's places, as the game does now).
FITS = {
    'gym_bench': {'reach': True, 'follow': {'bar': 'both'}, 'rigid': 'bar'},
    'gym_bench_in': {'reach': True, 'follow': {'bar': 'both'}, 'rigid': 'bar', 'ramp': 0.8},
    'gym_bench_in_m': {'reach': True, 'follow': {'bar': 'both'}, 'rigid': 'bar', 'ramp': 0.8},   # (its mirror, 2026-12-13)
    'gym_press': {'reach': True, 'follow': {'dbL': 'L', 'dbR': 'R'}},
    'gym_curl': {'reach': True, 'follow': {'dbL': 'L', 'dbR': 'R'}},   # (posed from curl_half: gym_curl=curl_half)
    'gym_chunk_press': {'reach': True, 'follow': {'chunk': 'both'}, 'rigid': 'chunk'},
    'gym_squat': {'neck': 'bar'},
    'gym_deadlift': {'meet': 'bar', 'meet_palms': 'bar'},
    'gym_squat_in': {'reach': True, 'follow': {'bar': 'both'}, 'rigid': 'bar', 'window_take': (15.64, 22.27), 'neck': 'bar', 'neck_take': 21.5, 'steady': 'bar',
                     'meet': 'bar', 'meet_palms': 'bar'},   # (its deadlift part as the deadlift)
    'gym_pullup': {'hang': True}, 'gym_pullup_in': {'hang': True}, 'gym_pullup_out': {'hang': True},
    'gym_ball': {'lie': True},
    'gym_dummy': {'free': True},
    'gym_plank': {'plant': 'hold'}, 'gym_plank_in': {'plant': 'last'}, 'gym_plank_out': {'plant': 'first'},
}


def model_path(slot, model):
    if os.path.isabs(model):   # (a procedural clip's own path)
        return model
    if model == 'carried':
        return MODELS[slot]
    return MODELS.get(model) or os.path.join(PACK, model.split(':', 1)[1] + '.obj')


def read_gym():
    """{clip: {'frames': n, 'once': bool, 'props': [(slot, model, [12 numbers a frame])], 'fixed': [(model, 12 numbers)]}}"""
    out, cur = {}, None
    for line in open(ANIM):
        p = line.split()
        if not p:
            continue
        if p[0] == 'clip' and p[1].startswith('gym_'):
            e = out.setdefault(p[1], {'props': [], 'fixed': [], 'once': False})
            e['frames'] = int(p[2]); e['seconds'] = float(p[3]) if len(p) > 3 else 0.0
        elif p[0] == 'gym_once':
            out.setdefault(p[1], {'props': [], 'fixed': [], 'once': False})['once'] = True
        elif p[0] == 'gym_fixed':
            out.setdefault(p[1], {'props': [], 'fixed': [], 'once': False})['fixed'].append((p[2], [float(x) for x in p[3:15]]))
        elif p[0] == 'gym_prop':
            cur = (p[2], p[3], []); out.setdefault(p[1], {'props': [], 'fixed': [], 'once': False})['props'].append(cur)
        elif p[0] == 'p' and cur is not None:
            cur[2].append([float(x) for x in p[1:13]])
        else:
            cur = None if p[0] != 'p' else cur
    return out


def blender_main():
    import bpy
    from mathutils import Matrix, Vector
    sys.path.insert(0, STYLED)
    sys.path.insert(0, os.path.join(ROOT, 'anim_scripts')); sys.path.insert(0, HERE)   # (walk, gym_procedural: the fits use them)
    _argv = sys.argv; sys.argv = sys.argv[:1]
    import clip_renders as CR
    sys.argv = _argv
    import arm_ik
    a = sys.argv[sys.argv.index('--') + 1:]
    job = json.load(open(a[0])); work = a[1]; px = int(a[2]); ik = a[3] == '1'; fits = a[4] == '1'
    bake = a[5] if len(a) > 5 else None; style = 'Humanoid'
    names_of = {'dbL': 'pack:dumbbell_one', 'dbR': 'pack:dumbbell_one', 'bar': 'pack:Rimbody_Barbell'}   # (a procedural clip's own paths, as the game names them)
    bones, keyed, clips = CR.read_anim(); names = [b for b, _ in bones[:keyed]]
    gym = read_gym()
    ob = bpy.data.objects; sc = bpy.context.scene
    rc, rs = ob['metarig'], ob['metarig_stylized']
    rigs = [rc, rs]
    for r in rigs:
        if r.animation_data: r.animation_data.action = None
    figs = [('Body', 'Head'), ('Body_stylized', 'Head_stylized')]
    shown = {n for f in figs for n in f}
    for o in ob:
        o.hide_render = True
    for o in ('Body', 'Body_stylized'):
        for kb in ob[o].data.shape_keys.key_blocks[1:]:
            if not kb.name.startswith(('Humanoid', 'Stylized')): kb.value = 0
    kbs = ob['Body_stylized'].data.shape_keys.key_blocks; (kbs.get('Humanoid') or kbs['Stylized']).value = 1
    hk = ob['Head_stylized'].data.shape_keys.key_blocks
    if 'Humanoid' in hk: hk['Humanoid'].value = 1

    def material(nm, rgb):
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
        return m
    skin = material('_skin', (0.85, 0.68, 0.56))
    for n in shown:
        me = ob[n].data
        if not me.materials: me.materials.append(skin)
        for i in range(len(me.materials)): me.materials[i] = skin
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_shadows = True; sc.display.shading.show_cavity = True
    sc.render.resolution_x = sc.render.resolution_y = px
    COLOURS = {'stuff': (0.55, 0.56, 0.6), 'stuff_dark': (0.16, 0.16, 0.18), 'stuff_shift': (0.5, 0.52, 0.45),
               'halters': (0.7, 0.66, 0.62), 'green': (0.2, 0.7, 0.3), 'red': (0.8, 0.2, 0.2)}
    meshes = {}

    def obj_mesh(path):
        if path in meshes: return meshes[path]
        verts, faces, mats, cur = [], [], [], None
        for line in open(path):
            t = line.split()
            if not t: continue
            if t[0] == 'v': verts.append([float(x) for x in t[1:4]])
            elif t[0] == 'usemtl': cur = t[1]
            elif t[0] == 'f':
                faces.append([int(x.split('/')[0]) - 1 for x in t[1:]]); mats.append(cur)
        me = bpy.data.meshes.new(os.path.basename(path))
        me.from_pydata([(-v[0], v[2], v[1]) for v in verts], [], [list(reversed(f)) for f in faces])
        ns = sorted(set(m or 'stuff' for m in mats))
        for n in ns: me.materials.append(material('_p_' + n, COLOURS.get(n, (0.6, 0.6, 0.6))))
        for poly, m in zip(me.polygons, mats): poly.material_index = ns.index(m or 'stuff')
        me.validate(); meshes[path] = me
        return me

    G4 = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))   # game (x, y, z) = (-x, z, -y) of Blender's
    game_spine = bones[0][1]; units = rc.data.bones['spine'].head_local.z / game_spine[1]   # armature units a cell
    U = Matrix.Diagonal((units, units, units, 1))
    shift = rs.matrix_world.translation - rc.matrix_world.translation

    def placing(v):
        """A model-space placing (3x4 rows, cells, game axes) as the chibi's world placing of the OBJ as obj_mesh reads it."""
        M = Matrix((v[0:4], v[4:8], v[8:12], (0, 0, 0, 1)))
        R = rc.matrix_world.to_3x3().to_4x4(); T = Matrix.Translation(rc.matrix_world.translation)
        return T @ R @ U @ G4.transposed() @ M @ G4

    floor = bpy.data.meshes.new('GymFloor'); s = 9.0
    floor.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)]); floor.materials.append(material('_floor', (0.35, 0.36, 0.33)))
    floors = []
    for k, r in enumerate(rigs):
        f = ob.new('GymFloor%d' % k, floor); sc.collection.objects.link(f); f.location = r.matrix_world.translation.copy(); f.location.z = 0; f.scale = (2.5, 2.5, 1)
        floors.append(f)
    for r in rigs:
        r['_order'] = [b.name for b in sorted(r.data.bones, key=lambda b: len(b.parent_recursive))]
    hip = [r.data.bones['spine'].head_local.z / rc.data.bones['spine'].head_local.z for r in rigs]
    cams = []
    for yaw in (30.0, 90.0):
        cd = bpy.data.cameras.new('gc'); cd.type = 'ORTHO'; c = ob.new('gc%d' % len(cams), cd); sc.collection.objects.link(c)
        cams.append((yaw, c))
    def procedural(key):
        """A clip posed by gym_procedural.CLIPS[key] on the chibi rig, as anim.txt would hold it: (frames x keyed x 7,
        {'props': [(slot, model path, placings)], 'fixed': [(model path, placing)]}), placings as anim.txt's."""
        import numpy as np
        sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'anim_scripts'))
        import walk, gym_procedural as GP
        at, seconds, setup, fixed = GP.CLIPS[key]
        if setup: setup()
        n = max(2, int(round(seconds * FPS)))
        G3 = G4.to_3x3(); Ui = U.inverted(); S = Matrix.Diagonal((GP.CELL, GP.CELL, GP.CELL, 1))
        def game(Mw):
            M = G4 @ Ui @ Mw @ G4.transposed()
            return [M[r][c] for r in range(3) for c in range(4)]
        frames, tracks = [], {}
        for f in range(n):
            X, moving = at(f / n)
            walk.apply_pose(X); bpy.context.view_layer.update()
            row = []
            for i, nm in enumerate(names):
                pb = rc.pose.bones[nm]
                R = pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()
                q = (G3 @ R @ G3.transposed()).to_quaternion()
                pos = [0.0, 0.0, 0.0]
                if i == 0:
                    pos = list(np.array(game_spine) + np.array(G3 @ (pb.head - pb.bone.head_local)) / units)
                row.append([q.w, q.x, q.y, q.z] + pos)
            frames.append(row)
            for slot, spec in moving.items():
                path = spec[0]
                tracks.setdefault(slot, (path, []))[1].append(game(S @ spec[1]))
        fx = []
        for path, at_cells, yaw, scale in fixed:
            at_cells = at_cells() if callable(at_cells) else at_cells
            M = Matrix.Translation(Vector(at_cells)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z') @ Matrix.Scale(scale, 4)
            fx.append((path, game(S @ M)))
        return np.array(frames), {'props': [(sl, pth, v) for sl, (pth, v) in tracks.items() if len(v) == n], 'fixed': fx, 'once': False, 'seconds': seconds}

    for entry in job:
        clip, _, key = entry.partition('=')
        if key:
            K, g = procedural(key); n = len(K)
        else:
            g = gym[clip]; K = clips[clip]; n = len(K)
        rate = n / g['seconds'] if g.get('seconds') else FPS   # (the fits from dumps are 30 frames a second)
        props = []   # (objects a figure, placings a frame or one, slot)
        for model, v in g['fixed']:
            me = obj_mesh(model_path(None, model)); objs = []
            for k in range(2):
                o = ob.new('fx', me); sc.collection.objects.link(o); objs.append(o)
            props.append((objs, [v], None))
        for slot, model, frames in g['props']:
            me = obj_mesh(model_path(slot, model)); objs = []
            for k in range(2):
                o = ob.new('pr', me); sc.collection.objects.link(o); objs.append(o)
            props.append((objs, frames, slot))
        fit = FITS.get(clip, {}) if fits else {}
        if fit.get('window_take'):
            # (the lead-in's rules by the take's own seconds, so they keep to the same moments at any speed: fixed output
            # seconds put the overhead reach off the press in the speed variants, 2026-12-13)
            sys.path[:0] = [p_ for p_ in (HERE, os.path.join(ROOT, 'anim_scripts')) if p_ not in sys.path]
            import gym_procedural as GPq
            fit = dict(fit, window=tuple(GPq.squat_in2_second_of(q) for q in fit['window_take']),
                       ramp=GPq.squat_in2_seconds() - GPq.squat_in2_second_of(fit['neck_take']))
            print('GYMSTYLE %s: reach window %.2f-%.2f s, neck over the last %.2f s' % ((clip,) + fit['window'] + (fit['ramp'],)))
        kd = None
        if fit.get('meet') or fit.get('meet_palms'):
            from mathutils.kdtree import KDTree
            me = next(pp for pp in props if pp[2] == (fit.get('meet') or fit.get('meet_palms')))[0][0].data
            kd = KDTree(len(me.vertices))
            for i, v in enumerate(me.vertices): kd.insert(v.co, i)
            kd.balance()
            pr0 = next(pp for pp in props if pp[2] == (fit.get('meet') or fit.get('meet_palms')))
            bar_low = min(placing(v).translation.z for v in pr0[1])
        base_loc = rs.location.copy()
        secs = n / rate

        def place_props(f, offsets):
            for objs, fr, slot in props:
                W = placing(fr[f] if len(fr) > 1 else fr[0])
                objs[0].matrix_world = W
                objs[1].matrix_world = Matrix.Translation(shift + offsets.get(slot, Vector())) @ W

        def wp(r, b):      # a bone's head, world
            return r.matrix_world @ r.pose.bones[b].head

        def arm_len(r):
            bs = r.data.bones
            return (bs['upper_arm.L'].length + bs['forearm.L'].length) * r.matrix_world.to_scale().x

        tilt = {}

        def raw_pose(f, delta):
            CR.pose_frame(rigs, names, keyed, K[f], game_spine, units, hip)
            rs.location = base_loc + delta
            bpy.context.view_layer.update()
            if f in tilt:   # (plant: the body turned about its toes, in the rig's own space so the bake keeps it)
                a, axis, piv = tilt[f]
                Mi = rs.matrix_world.inverted(); p_ = Mi @ piv; ax = (Mi.to_3x3() @ axis).normalized()
                pb = rs.pose.bones[names[0]]
                pb.matrix = Matrix.Translation(p_) @ Matrix.Rotation(a, 4, ax) @ Matrix.Translation(-p_) @ pb.matrix
                bpy.context.view_layer.update()

        def root_delta(f):
            """The style's body moved (world), before its hands: the pull-up's hang, the ball's lie."""
            d = Vector()
            if fit.get('hang'):
                # the arms straight under the rail: each shoulder where the chibi's arm, grown to the style's length,
                # puts it below its hand; only as the chibi's hands are on the rail (by their height against the rail's,
                # the highest the wrists reach in the clip) and never the feet into the floor
                k = arm_len(rs) / arm_len(rc)
                want = Vector()
                for sd in 'LR':
                    Wc, Sc = wp(rc, 'hand.' + sd), wp(rc, 'upper_arm.' + sd)
                    want += ((Wc + shift) - (Wc - Sc) * k - wp(rs, 'upper_arm.' + sd)) / 2
                on = min(wp(rc, 'hand.L').z, wp(rc, 'hand.R').z)
                w = min(max((on - (rail_z - 0.08 * units)) / (0.06 * units), 0.0), 1.0)
                d = Vector((0, 0, min(want.z, 0.0) * w))
                foot = min(wp(rs, b).z for b in ('foot.L', 'foot.R', 'toe.L', 'toe.R') if b in rs.pose.bones) - sole
                d.z = max(d.z, -max(foot, 0.0))
            if fit.get('lie') and ball is not None:
                # onto the ball: toward its middle, level, by the gap between the style's skin and the ball's surface
                c, r = ball_at(f)
                dg = bpy.context.evaluated_depsgraph_get()
                me = ob['Body_stylized'].evaluated_get(dg).data; M = ob['Body_stylized'].matrix_world
                best = None
                for v in me.vertices:
                    q = M @ v.co
                    gap = (q - c).length - r
                    if best is None or gap < best[0]:
                        best = (gap, q)
                if best[0] > 0:
                    way = c - best[1]; way.z = 0
                    if way.length > 1e-6:
                        d = way.normalized() * best[0] / max(0.5, way.normalized().dot((c - best[1]).normalized()))
            return d

        rail_z = sole = 0.0
        ball = next((pr for pr in props if pr[2] == 'ball'), None)

        def ball_at(f):
            o = ball[0][0]
            place_props(f, {})
            bpy.context.view_layer.update()
            pts = [o.matrix_world @ Vector(cc) for cc in o.bound_box]
            lo = Vector([min(q[k] for q in pts) for k in range(3)]); hi = Vector([max(q[k] for q in pts) for k in range(3)])
            return (lo + hi) / 2 + shift, (hi.x - lo.x) / 2
        deltas = [Vector() for _ in range(n)]
        if fit.get('hang') or fit.get('lie'):
            raw_pose(0, Vector())
            rest_feet = [rs.matrix_world @ rs.data.bones[b].head_local for b in ('foot.L', 'foot.R')]
            sole = min(q.z for q in rest_feet)
            if fit.get('hang'):
                zs = []
                for f in range(n):
                    CR.pose_frame(rigs, names, keyed, K[f], game_spine, units, hip); bpy.context.view_layer.update()
                    zs.append(min(wp(rc, 'hand.L').z, wp(rc, 'hand.R').z))
                rail_z = max(zs)
            raw = []
            for f in range(n):
                raw_pose(f, Vector())
                raw.append(root_delta(f))
            if fit.get('lie'):
                # Pinned (Maru, 2026-12-12: moved onto the ball by each frame's own gap, the body slid about on it): the
                # style's hips go the chibi's own way exactly (the chibi's ball keeps its hips still on it), moved by one
                # offset for the clip: across, the gap fit's mean; up, the style's mean extra hip height (its own legs).
                follow, up = [], 0.0
                for f in range(n):
                    raw_pose(f, Vector())
                    hc, hs = wp(rc, 'spine') + shift, wp(rs, 'spine')
                    follow.append(hc - hs)
                    up += (hs.z - hc.z) / n
                C = Vector((0, 0, up))
                for _ in range(3):
                    gaps = []
                    for f in range(n):
                        raw_pose(f, follow[f] + C); gaps.append(root_delta(f))
                    m = sum(gaps, Vector()) / n
                    C += Vector((m.x, m.y, 0))
                raw = [follow[f] + C for f in range(n)]
            blur = 3
            at_ = (lambda f: min(max(f, 0), n - 1)) if g.get('once') else (lambda f: f % n)   # (a one-shot doesn't go round)
            deltas = [sum((raw[at_(f + j)] for j in range(-blur, blur + 1)), Vector()) / (2 * blur + 1) for f in range(n)]
            print('GYMSTYLE %s: body moved at most %.3f cells' % (clip, max(d.length for d in deltas) / units))

        # plant (Maru, 2026-12-13: the Humanoid's arms slanted forward in the plank, its hands put where the chibi's are,
        # under the chibi's big head): each planted hand moved level by one shift for the clip, the style's shoulder over
        # the chibi's hand at the hold (the hold loop's mean, the way in's last frame, the way out's first), so the arms
        # stand straight under its own shoulders and the hands don't slide; by how near the chibi's wrist is to its lowest
        plant, low = {}, {}
        if fit.get('plant'):
            at = {'last': [n - 1], 'first': [0]}.get(fit['plant'], range(n))
            for sd in 'LR':
                plant[sd] = Vector()
            for f in at:
                raw_pose(f, Vector())
                for sd in 'LR':
                    d = wp(rs, 'upper_arm.' + sd) - (wp(rc, 'hand.' + sd) + shift); d.z = 0
                    plant[sd] += d / len(at)
            zs = {sd: [] for sd in 'LR'}
            for f in range(n):
                raw_pose(f, Vector())
                for sd in 'LR':
                    zs[sd].append(wp(rc, 'hand.' + sd).z)
            low = {sd: min(zs[sd]) for sd in 'LR'}
            print('GYMSTYLE %s: hands planted %.3f %.3f cells over' % (clip, plant['L'].length / units, plant['R'].length / units))
            # and the body turned up about its toes by what the style's arms, a little short of straight, want over the
            # shoulders' height above the hands (its arms are longer than the chibi's for its shoulders' height: the
            # elbows folded by some 37 degrees at the hold), as the hands are planted
            want = []
            for f in range(n):
                raw_pose(f, Vector())
                lift = 0.0
                for sd in 'LR':
                    H = wp(rc, 'hand.' + sd) + shift
                    on = min(max((0.06 - (H.z - shift.z - low[sd]) / units) / 0.04, 0.0), 1.0); on = on * on * (3 - 2 * on)
                    lift += max(0.0, arm_len(rs) * fit.get('plant_straight', 0.985) - (wp(rs, 'upper_arm.' + sd).z - H.z)) * on / 2
                S = (wp(rs, 'upper_arm.L') + wp(rs, 'upper_arm.R')) / 2; T = (wp(rs, 'toe.L') + wp(rs, 'toe.R')) / 2
                h = S - T; h.z = 0
                want.append((math.asin(min(lift / max(h.length, 1e-6), 0.5)), h.cross(Vector((0, 0, 1))).normalized(), T))
            bl = 4
            for f in range(n):
                fs = [min(max(f + j_, 0), n - 1) if g.get('once') else (f + j_) % n for j_ in range(-bl, bl + 1)]
                a = sum(want[q][0] for q in fs) / len(fs)
                if a > 1e-5:
                    tilt[f] = (a, want[f][1], want[f][2])
            print('GYMSTYLE %s: body turned up about the toes at most %.2f degrees' % (clip, math.degrees(max([t[0] for t in tilt.values()] or [0]))))

        steady, seen = {}, {}

        def pose(f):
            raw_pose(f, deltas[f])
            if f in steady:   # (steady: the style's bar by its rules' moves over the whole clip, smoothed)
                slot = fit['steady']
                Mi = rs.matrix_world.inverted()
                arm_ik.solve_arms(rc, rs, clip=clip, targets={'.' + sd: Mi @ (wp(rc, 'hand.' + sd) + shift + steady[f]) for sd in 'LR'})
                place_props(f, {slot: steady[f]})
                bpy.context.view_layer.update()
                return
            offsets, targets = {}, {}
            k = arm_len(rs) / arm_len(rc)
            w = 1.0
            if fit.get('ramp'):   # (the bench's way in: only as the bar comes off the hooks, its last ramp seconds)
                w = min(max((f / rate - (secs - fit['ramp'])) / (fit['ramp'] * 0.75), 0.0), 1.0)
                w = w * w * (3 - 2 * w)
            if fit.get('window'):   # (the reach rule only over these output seconds, eased in and out over 0.6 s)
                t0, t1 = fit['window']
                tt = f / rate
                wr = min(max((tt - t0) / 0.6, 0.0), 1.0) * min(max((t1 - tt) / 0.6, 0.0), 1.0)
                w = wr * wr * (3 - 2 * wr)
            if fit.get('reach') and w > 0:
                # each wrist where the chibi's arm, grown to the style's length, puts it from the style's own shoulder;
                # what the hands hold follows them (a weight its own hand, a bar or stone both)
                moved = {}
                for sd in 'LR':
                    Wc, Sc = wp(rc, 'hand.' + sd), wp(rc, 'upper_arm.' + sd)
                    t = wp(rs, 'upper_arm.' + sd) + (Wc - Sc) * k
                    t = (Wc + shift).lerp(t, w)
                    moved[sd] = t - (Wc + shift)
                    targets[sd] = t
                for slot, side in fit.get('follow', {}).items():
                    offsets[slot] = (moved['L'] + moved['R']) / 2 if side == 'both' else moved[side]
                if fit.get('rigid'):   # (a bar or stone in both hands: both hands moved by its move, so they stay on it)
                    for sd in 'LR':
                        targets[sd] = wp(rc, 'hand.' + sd) + shift + offsets[fit['rigid']]
            if fit.get('window') and fit.get('ramp'):   # (the neck's own ease, apart from the reach's window)
                w = min(max((f / rate - (secs - fit['ramp'])) / (fit['ramp'] * 0.75), 0.0), 1.0)
                w = w * w * (3 - 2 * w)
            if fit.get('neck') and w > 0:   # (none of it before its ease: it would undo another rule's targets)
                # the bar on the style's own neck (as on the chibi's), the hands on it where the chibi's are (eased in by
                # ramp where there is one: the squat's lead-in, as the bar comes onto the back)
                o = (wp(rs, 'spine.004') - (wp(rc, 'spine.004') + shift)) * w
                prev = offsets.get(fit['neck'], Vector())
                offsets[fit['neck']] = prev.lerp(o, w)
                for sd in 'LR':
                    targets[sd] = targets.get(sd, wp(rc, 'hand.' + sd) + shift + prev).lerp(wp(rc, 'hand.' + sd) + shift + o, w)
            if plant:
                for sd in 'LR':
                    up = (wp(rc, 'hand.' + sd).z - low[sd]) / units
                    on = min(max((0.06 - up) / 0.04, 0.0), 1.0); on = on * on * (3 - 2 * on)
                    targets[sd] = wp(rc, 'hand.' + sd) + shift + plant[sd] * on
            if ik and not fit.get('free'):
                # (every wrist given its world place: the hands where the chibi's are unless a fit says otherwise; the
                # object rule's own aim takes the rigs' origins as alike, which a moved body (hang, lie) isn't)
                for sd in 'LR':
                    targets.setdefault(sd, wp(rc, 'hand.' + sd) + shift)
                Mi = rs.matrix_world.inverted()
                miss = arm_ik.solve_arms(rc, rs, clip=clip, targets={'.' + sd: Mi @ t for sd, t in targets.items()})
                if fit.get('meet'):
                    # the bar brought to the style's hands where they fall short of it (the deadlift's top), only while
                    # the chibi's hands are on it (not the drop and the swing): by the wrists' shortfall, both hands'
                    slot = fit['meet']
                    pr = next(pp for pp in props if pp[2] == slot)
                    place_props(f, offsets); bpy.context.view_layer.update()
                    o = pr[0][0]; Mo = o.matrix_world.inverted()
                    near = min(((o.matrix_world @ o.data.vertices[kd.find(Mo @ wp(rc, 'hand.' + sd))[1]].co)
                                - wp(rc, 'hand.' + sd)).length for sd in 'LR') / units
                    on = min(max((0.1 - near) / 0.05, 0.0), 1.0)
                    short = sum(((rs.matrix_world @ rs.pose.bones['hand.' + sd].head) - targets[sd] for sd in 'LR'), Vector()) / 2
                    on = on * on * (3 - 2 * on)
                    # and a little higher still off the floor (Maru, 2026-12-12: some float left at the top; the style's
                    # hand is bigger than the chibi's, so its fist closes further from the wrist): meet_up cells, by how
                    # far the bar is up from its lowest (none on the floor)
                    lift = min(max((o.matrix_world.translation.z - bar_low) / (0.1 * units), 0.0), 1.0)
                    offsets[slot] = offsets.get(slot, Vector()) + short * on + Vector((0, 0, fit.get('meet_up', 0.0) * units * on * lift))
                if fit.get('meet_palms'):
                    # the bar's top surface onto the style's palms as far as the chibi's is onto its own (Maru,
                    # 2026-12-12), raised by the higher palm's difference, while the chibi's hands are on it, off the floor
                    slot = fit['meet_palms']
                    pr = next(pp for pp in props if pp[2] == slot)
                    place_props(f, offsets); bpy.context.view_layer.update()
                    import walk as W_
                    def gap(r, sd, Wm):
                        pb = r.pose.bones['hand.' + sd]
                        palm = r.matrix_world @ ((pb.head + pb.tail) / 2)
                        mid = Wm @ Vector((0.0, 0.0, 0.3035)); along = (Wm.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
                        dv = palm - mid; dv = dv - along * dv.dot(along)
                        return dv.length - 0.069 * Wm.to_3x3().to_scale().x - W_.HAND_HALF * W_.LEG * r.matrix_world.to_scale().x
                    gc = [gap(rc, sd, pr[0][0].matrix_world) for sd in 'LR']
                    gs = [gap(rs, sd, pr[0][1].matrix_world) for sd in 'LR']
                    on = min(max((0.06 * units - max(gc)) / (0.02 * units), 0.0), 1.0)
                    lift = min(max((pr[0][0].matrix_world.translation.z - bar_low) / (0.05 * units), 0.0), 1.0)
                    up = max(gs) - sum(gc) / 2
                    if up > 0:
                        offsets[slot] = offsets.get(slot, Vector()) + Vector((0, 0, up * on * lift))
                if os.environ.get('GYMSTYLE_DEBUG') and f % 6 == 0 and any(pp[2] == 'bar' for pp in props):
                    import walk as W_
                    prb = next(pp for pp in props if pp[2] == 'bar')
                    place_props(f, offsets); bpy.context.view_layer.update()
                    def gap2(r, sd, Wm):
                        pb = r.pose.bones['hand.' + sd]
                        palm = r.matrix_world @ ((pb.head + pb.tail) / 2)
                        mid = Wm @ Vector((0.0, 0.0, 0.3035)); along = (Wm.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
                        dv = palm - mid; dv = dv - along * dv.dot(along)
                        return (dv.length - 0.069 * Wm.to_3x3().to_scale().x - W_.HAND_HALF * W_.LEG * r.matrix_world.to_scale().x) / units
                    print('GYMBAR %s %d %.2fs chibi %.3f %.3f style %.3f %.3f' % (clip, f, f / rate, gap2(rc, 'L', prb[0][0].matrix_world),
                          gap2(rc, 'R', prb[0][0].matrix_world), gap2(rs, 'L', prb[0][1].matrix_world), gap2(rs, 'R', prb[0][1].matrix_world)))
                if os.environ.get('GYMSTYLE_DEBUG') and f % 10 == 0:
                    print('GYMDBG %s %d miss L %.3f R %.3f cells' % (clip, f, miss['.L'][0] * rs.matrix_world.to_scale().x / units,
                                                                     miss['.R'][0] * rs.matrix_world.to_scale().x / units))
            if fit.get('steady'):
                seen[f] = offsets.get(fit['steady'], Vector()).copy()
            place_props(f, offsets)
            bpy.context.view_layer.update()
        if fit.get('steady') and ik:
            # (the rules go by the shoulders, which sway: each move averaged over steady_frames each way, level and up)
            for f in range(n): pose(f)
            wd = int(round(fit.get('steady_frames', 9) * rate / 24.0)); sig = wd / 2.5
            def avg(f, c):
                ks = [(min(max(f + k, 0), n - 1), math.exp(-0.5 * (k / sig) ** 2)) for k in range(-wd, wd + 1)]
                return sum(seen[g_][c] * w_ for g_, w_ in ks) / sum(w_ for _, w_ in ks)
            even = {f: Vector([avg(f, c) for c in range(3)]) for f in range(n)}
            # (coming down onto the back it stops at the height it ends at: it had gone 0.05 cells under and come up again)
            fr_ = next(pp for pp in props if pp[2] == fit['steady'])[1]
            own = [(placing(v) @ Vector((0, 0, 0.3035))).z for v in fr_]
            zz = [own[f] + even[f].z for f in range(n)]
            hi_ = max(range(n), key=lambda f: zz[f])
            z2 = [max(z_, zz[-1]) if f > hi_ else z_ for f, z_ in enumerate(zz)]
            for f in range(hi_ + 1, n):
                k_ = min(4, n - 1 - f, f - hi_)
                even[f].z = sum(z2[f - k_:f + k_ + 1]) / (2 * k_ + 1) - own[f]
            steady.update(even)
            if os.environ.get('GYMSTYLE_DEBUG'):
                bar = next(pp for pp in props if pp[2] == fit['steady'])
                for f in range(0, n, 3):
                    pose(f); c_ = bar[0][1].matrix_world @ Vector((0, 0, 0.3035)) - shift
                    g_ = [(rs.matrix_world @ rs.pose.bones['hand.' + sd].head - (wp(rc, 'hand.' + sd) + shift + steady[f])).length / units for sd in 'LR']
                    print('STEADY %.2fs x %+.3f y %+.3f z %.3f (moved by the averaging %.3f) wrists off %.3f %.3f' % (f / rate, c_.x / units, c_.y / units, c_.z / units, (steady[f] - seen[f]).length / units, g_[0], g_[1]))
        if bake:
            # The fitted style as the game plays it (--bake): each keyed bone's world turn from rest off the style's rig,
            # the root's move put so the game's own scaling of it (SkinnedFigure: by the style's hip height, legScale)
            # gives it back, and the props as fitted, all as anim.txt's lines, under <clip>@<style>.
            import numpy as np
            G3 = G4.to_3x3(); sc_ = rs.matrix_world.to_scale().x
            rest = base_loc + rs.matrix_world.to_3x3() @ rs.data.bones[names[0]].head_local
            tracks = {}
            with open(bake, 'a') as out:
                out.write('clip %s@%s %d %.3f\n' % (clip, style, n, g['seconds'] or n / rate))
                for f in range(n):
                    pose(f)
                    for i, nm in enumerate(names):
                        pb = rs.pose.bones[nm]
                        q = (G3 @ (pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()) @ G3.transposed()).to_quaternion()
                        at_c = Vector(K[f][i][4:7])
                        if i == 0:
                            at_c = Vector(game_spine) + G3 @ ((rs.matrix_world @ pb.head - rest) / sc_) / units / hip[1]
                        out.write('k %.6f %.6f %.6f %.6f %.5f %.5f %.5f\n' % (q.w, q.x, q.y, q.z, *at_c))
                    for objs, fr, slot in props:
                        if slot:
                            M = G4 @ U.inverted() @ Matrix.Translation(-shift) @ objs[1].matrix_world @ G4.transposed()
                            tracks.setdefault(slot, []).append([M[r][c] for r in range(3) for c in range(4)])
                if g['once']:
                    out.write('gym_once %s@%s\n' % (clip, style))
                for slot, model, _ in g['props']:
                    out.write('gym_prop %s@%s %s %s %d\n' % (clip, style, slot, names_of.get(slot, model), n))
                    for v in tracks[slot]:
                        out.write('p ' + ' '.join('%.5f' % x for x in v) + '\n')
            for objs, _, _ in props:
                for o in objs: bpy.data.objects.remove(o)
            rs.location = base_loc
            print('GYMSTYLE baked', clip, n, flush=True)
            continue
        # One framing for the clip from the chibi's bones over it, the same for the style's panels (moved by
        # the rigs' shift); a little room for the style's longer limbs.
        pts = []
        for f in range(0, n, max(1, n // 12)):
            pose(f)
            for pb in rc.pose.bones:
                if pb.bone.use_deform or pb.name.startswith(('hand', 'foot', 'spine')):
                    pts += [rc.matrix_world @ pb.head, rc.matrix_world @ pb.tail]
            # (the body only: the machines would frame the whole pull-up frame, the barbell its 2-cell width)
        lo = Vector([min(q[k] for q in pts) for k in range(3)]); hi = Vector([max(q[k] for q in pts) for k in range(3)])
        lo.z = 0; hi.z = max(hi.z, rc.data.bones['spine'].head_local.z * 2.6) + 0.1 * units
        target = (lo + hi) / 2; span = max((hi - lo).length * 1.3, 1.6 * units)
        height = 1.35 * units
        d = os.path.join(work, clip); os.makedirs(d, exist_ok=True)
        for f in range(n):
            pose(f)
            for vi, (yaw, c) in enumerate(cams):
                c.data.ortho_scale = span; aa = math.radians(yaw)
                for k in range(2):
                    at = target + (shift if k else Vector())
                    c.location = at + Vector((math.sin(aa) * height * 4, -math.cos(aa) * height * 4, height * 0.6))
                    c.rotation_euler = (at - c.location).to_track_quat('-Z', 'Y').to_euler()
                    sc.camera = c
                    for o in ob:
                        o.hide_render = True
                    for nm in figs[k]: ob[nm].hide_render = False
                    floors[k].hide_render = False
                    for objs, _, _ in props: objs[k].hide_render = False
                    sc.render.filepath = os.path.join(d, 'v%d_%d_%04d.png' % (vi, k, f))
                    bpy.ops.render.render(write_still=True)
        for objs, _, _ in props:
            for o in objs: bpy.data.objects.remove(o)
        rs.location = base_loc
        print('GYMSTYLE', clip, n, flush=True)


def settle_rows(rows, parent, seconds, name):
    """clip_pass.settle for a baked style clip's k rows (its own arm solving has one-frame flips the chibi's hasn't): a
    bone that turned faster than clip_pass.SETTLE_JUMP against its parent carries on from where it was, eased onto the new
    way over SETTLE_SECONDS. rows: frames x bones x 7, changed in place."""
    import numpy as np
    jump, span_s = 500.0, 0.3
    def mul(a, b):
        w, x, y, z = np.moveaxis(a, -1, 0); W, X, Y, Z = np.moveaxis(b, -1, 0)
        return np.stack([w*W-x*X-y*Y-z*Z, w*X+x*W+y*Z-z*Y, w*Y-x*Z+y*W+z*X, w*Z+x*Y-y*X+z*W], -1)
    inv = lambda q: q * np.array([1.0, -1, -1, -1])
    n, rate = len(rows), len(rows) / seconds
    q = rows[:, :, :4] / np.linalg.norm(rows[:, :, :4], axis=-1, keepdims=True)
    loc = np.stack([q[:, b] if parent[b] < 0 else mul(inv(q[:, parent[b]]), q[:, b]) for b in range(q.shape[1])], 1)
    said = {}
    for b in range(q.shape[1]):
        raw, off = loc[:, b].copy(), None
        for f in range(1, n):
            d = 2 * math.degrees(math.acos(min(1.0, abs(float(raw[f - 1] @ raw[f])))))
            if d * rate > jump and f < n - 2:
                off = mul(loc[f - 1, b], inv(raw[f])); off = off if off[0] >= 0 else -off
                since, length = f, min(int(round(span_s * rate)), n - 1 - f); said[b] = max(said.get(b, 0), d)
            if off is not None:
                t = min((f - since) / length, 1.0); w = 1 - t * t * (3 - 2 * t)
                a = math.acos(min(1.0, float(off[0]))); v = off[1:] / max(math.sin(a), 1e-9) if a > 1e-6 else off[1:] * 0
                loc[f, b] = mul(np.array([math.cos(a * w), *(v * math.sin(a * w))]), raw[f])
    for b in range(q.shape[1]):   # (parents come first in anim.txt's order)
        q[:, b] = loc[:, b] if parent[b] < 0 else mul(q[:, parent[b]], loc[:, b])
    rows[:, :, :4] = q
    if said: print('settled', name, 'bones', len(said), 'most %.0f degrees in a frame' % max(said.values()))


def settle_file(path, keyed):
    import numpy as np
    names, par = [], []
    for l in open(ANIM):
        if l.startswith('bone '): names.append(l.split()[1]); par.append(int(l.split()[5]))
        elif l.startswith('clip '): break
    parent = []
    for b in range(keyed):   # (the nearest bone the clips pose: the rig's helpers between aren't)
        p_ = par[b]
        while p_ >= keyed: p_ = par[p_]
        assert p_ < b; parent.append(p_)
    L = open(path).read().split('\n'); i = 0
    while i < len(L):
        w = L[i].split()
        if w and w[0] == 'clip':
            m = int(w[2]) * keyed
            r = np.array([[float(x) for x in l.split()[1:8]] for l in L[i + 1:i + 1 + m]]).reshape(-1, keyed, 7)
            settle_rows(r, parent, float(w[3]), w[1])
            L[i + 1:i + 1 + m] = ['k ' + ' '.join('%.6f' % x for x in v[:4]) + ' ' + ' '.join('%.5f' % x for x in v[4:]) for v in r.reshape(-1, 7)]
            i += m
        i += 1
    open(path, 'w').write('\n'.join(L))


def bake_styles(blend, out):
    """--bake: every fitted clip (FITS; the curl posed from curl_half) as the style's own, into one file the game reads
    beside anim.txt (anim_styles.txt): from the shipped anim.txt, so run it after a gym clip is exported."""
    import tempfile
    gym = read_gym()
    todo = [c + ('=curl_half' if c == 'gym_curl' else '') for c in FITS if c in gym and not FITS[c].get('free')]
    work = tempfile.mkdtemp(prefix='gymbake_'); ps = []
    for i in range(3):
        part = todo[i::3]
        if not part: continue
        j = os.path.join(work, 'job%d.json' % i); json.dump(part, open(j, 'w'))
        log = open(os.path.join(work, 'job%d.log' % i), 'w')
        ps.append((part, i, subprocess.Popen([BL, '-b', blend, '--python-exit-code', '1', '--python', os.path.abspath(__file__), '--', j, work, '64', '1', '1',
                                        os.path.join(work, 'part%d.txt' % i)], stdout=log, stderr=subprocess.STDOUT)))
    for part, i, p in ps:
        p.wait(); text = open(os.path.join(work, 'job%d.log' % i)).read()
        if p.returncode or text.count('GYMSTYLE baked') != len(part):
            raise SystemExit('the bake failed, nothing written: ' + text[-2500:])
    keyed = next(l.split()[1] for l in open(ANIM) if l.startswith('keyed '))
    with open(out + '.new', 'w') as f:
        f.write('# The gym clips as a body style plays them, <clip>@<style> (render_gym_style.py --bake): as anim.txt\'s lines.\n')
        f.write('style_keyed %s\n' % keyed)
        for _, i, _ in ps: f.write(open(os.path.join(work, 'part%d.txt' % i)).read())
    settle_file(out + '.new', int(keyed))
    os.replace(out + '.new', out); shutil.rmtree(work)
    print('baked', len(todo), 'clips into', out)


def main():
    if '--bake' in sys.argv:
        i = sys.argv.index('--bake')
        return bake_styles(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[i + 1]))
    args = sys.argv[1:]

    def opt(k, d):
        if k in args:
            i = args.index(k); v = args[i + 1]; del args[i:i + 2]; return v
        return d
    jobs = int(opt('--jobs', '6')); px = int(opt('--size', '400')); slow = opt('--slow', None)
    ik = '0' if '--no-ik' in args else '1'
    fits = '0' if '--no-fits' in args else '1'
    args = [x for x in args if x not in ('--no-ik', '--no-fits')]
    blend, out = os.path.abspath(args[0]), os.path.abspath(args[1]); os.makedirs(out, exist_ok=True)
    gym = read_gym()
    todo = args[2:] or list(gym)   # a clip, or clip=key: posed by gym_procedural.CLIPS[key] (not yet exported)
    size = lambda c: gym[c.split('=')[0]]['frames'] if c.split('=')[0] in gym else 150
    todo.sort(key=lambda c: -size(c))
    work = os.path.join(out, '_frames'); os.makedirs(work, exist_ok=True)
    parts = [[] for _ in range(jobs)]; load = [0] * jobs
    for c in todo:   # longest first onto the least loaded
        k = load.index(min(load)); parts[k].append(c); load[k] += size(c)
    ps = []
    for k, part in enumerate(parts):
        if not part: continue
        j = os.path.join(work, 'job%d.json' % k); json.dump(part, open(j, 'w'))
        log = open(os.path.join(work, 'job%d.log' % k), 'w')
        ps.append(subprocess.Popen([BL, '-b', blend, '--python', os.path.abspath(__file__), '--', j, work, str(px), ik, fits],
                                   stdout=log, stderr=subprocess.STDOUT))
    for p in ps: p.wait()
    for c in [c.split('=')[0] for c in todo]:
        d = os.path.join(work, c)
        if not os.path.exists(os.path.join(d, 'v1_1_0000.png')):
            print('missing frames for', c); continue
        for speed, suf in [(1.0, '')] + ([(float(slow), '_slow')] if slow else []):
            ins = []
            for vi in (0, 1):
                for k in (0, 1):
                    ins += ['-stream_loop', '1', '-framerate', str(FPS / speed), '-i', os.path.join(d, 'v%d_%d_%%04d.png' % (vi, k))]
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + ins + ['-filter_complex', '[0][1]hstack[a];[2][3]hstack[b];[a][b]vstack,fps=30',
                            '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-crf', '20', os.path.join(out, c + suf + '.mp4')], check=True)
        print('video', c)


if '--' in sys.argv:
    blender_main()
elif __name__ == '__main__':
    main()
