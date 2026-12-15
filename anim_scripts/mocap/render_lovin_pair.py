# Renders the two at lovin with both caressing (lovin_L~2 and lovin_R~2: walk.LOVIN_CARESS), laid beside each other as
# the game lays them in a double bed with no blanket (walk.lovin_placed, each rested on its lowest point, as the preview
# tool's draw_lovers does), on the chibi or the Humanoid, as a video: before on top, now below; from above the bed and
# from its foot. [mode]: what before leaves out: palm (default: the palm kept on the partner's head, LOVIN_PALM_ON) or
# roll (also the rig's arm_ring_gap_from back at 40 and no LOVIN_ROLL_MOST).
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_lovin_pair.py -- <out.mp4> chibi [frames] [mode]
#   blender -b Models/unused/v2body_humanoid_posable_2026-12-12.blend --python ... -- <out.mp4> humanoid
# The Humanoid: the posable copy (metarig_stylized, Body_stylized, Head_stylized; anim_scripts/stylized/posable_now.py)
# takes each clip bone's turn from the chibi's pose after apply_pose (as anim.txt carries it, clip_renders.pose_frame's
# way), its hands fitted by arm_ik.solve_arms (STYLE_IK_HEAD, STYLE_IK_CONTACT on, as the 2026-12-13 Humanoid against
# chibi renders); placed by the chibi pose's lovin_placed, as the game lays either body alike.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
os.environ.setdefault('STYLE_IK_HEAD', '1')
os.environ.setdefault('STYLE_IK_CONTACT', '1')
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'stylized'))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out, body_kind = args[0], args[1]
N = int(args[2]) if len(args) > 2 else 48
MODE = args[3] if len(args) > 3 else 'shift'   # what 'before' leaves out: shift (the Humanoid's HAND_LIFT), out (LOVIN_OUT, tried), palm (LOVIN_PALM_ON, tried) or roll (the ring crossing at 40, no LOVIN_ROLL_MOST)
for a in args[4:]:   # NAME=value: walk.py numbers changed for the render
    k, v = a.split('=', 1); setattr(walk, k, eval(v, vars(walk)))   # what 'before' leaves out: palm (LOVIN_PALM_ON) or roll (the ring crossing at 40, no LOVIN_ROLL_MOST)
FPS = None   # (N frames over walk.LOVIN_SECONDS: real time)
ob = bpy.data.objects
rc = walk.arm
rs = ob.get('metarig_stylized') if body_kind == 'humanoid' else None
if body_kind == 'humanoid':
    import arm_ik
for r in (rc, rs):
    if r is not None and r.animation_data:
        r.animation_data.action = None
chibi_parts = walk.body_parts()
for o in chibi_parts:
    if o.mode != 'OBJECT':
        with bpy.context.temp_override(active_object=o, object=o, selected_objects=[o]):
            bpy.ops.object.mode_set(mode='OBJECT')
style_parts = [ob['Body_stylized'], ob['Head_stylized']] if rs else []
if rs:
    for kb in ob['Body_stylized'].data.shape_keys.key_blocks[1:]:
        kb.value = 1.0 if kb.name in ('Humanoid', 'Stylized') else 0.0
    order_s = [b.name for b in sorted(rs.data.bones, key=lambda b: len(b.parent_recursive))]
    hip_s = rs.data.bones['spine'].head_local.z / rc.data.bones['spine'].head_local.z
clip_names = [n for n in walk.clip_bones()]

def mesh_of(parts, rig):
    dg = bpy.context.evaluated_depsgraph_get()
    to_arm = rig.matrix_world.inverted()
    vs, fs = [], []
    for o in parts:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        m = to_arm @ o.matrix_world
        base = len(vs)
        vs += [m @ v.co for v in me.vertices]
        fs += [[base + i for i in f.vertices] for f in me.polygons]
        ev.to_mesh_clear()
    return vs, fs

def pose_style():
    """The posable copy posed by the chibi's clip bones' turns (each its world turn from rest, the root's move scaled by
    the hip heights), then its hands fitted (arm_ik)."""
    pc = rc.pose.bones
    R = {n: (pc[n].matrix @ rc.data.bones[n].matrix_local.inverted()).to_3x3() for n in clip_names if n in pc}
    move = (pc['spine'].matrix @ rc.data.bones['spine'].matrix_local.inverted()) @ rc.data.bones['spine'].head_local - rc.data.bones['spine'].head_local
    arm = rs.data; live = 'arm_aim.L' in arm.bones; P = {}
    for n in order_s:
        b = arm.bones[n]; pb = rs.pose.bones[n]
        pk = P[b.parent.name] if b.parent else Matrix.Identity(4)
        at = pk if b.parent else Matrix.Translation(move * hip_s)
        src = 'upper_arm' + n[7:] if n.startswith('arm_aim.') else n
        if src in R:
            h = b.head_local
            P[n] = Matrix.Translation(at @ h) @ R[src].to_4x4() @ Matrix.Translation(-h)
            if live and n.startswith('upper_arm.'):
                continue
            pb.rotation_mode = 'QUATERNION'
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ P[n] @ b.matrix_local
        else:
            P[n] = pk
    for _ in range(3):
        bpy.context.view_layer.update()
    arm_ik.solve_arms(rc, rs, clip='lovin_R~2')
    for _ in range(3):
        bpy.context.view_layer.update()

def pair_at(t):
    """Both figures' meshes at t, placed in the bed's space (each rested on its lowest point)."""
    figures = []
    for side in ('L', 'R'):
        with walk.varied(dict(LOVIN_CARESS=True)):
            X, _ = walk.lovin_at(t, side)
        walk.ARM_SEEN.clear()
        walk.apply_pose(X)
        for _ in range(3):
            rc.update_tag(); bpy.context.view_layer.update()
        if rs:
            pose_style()
            vs, fs = mesh_of(style_parts, rs)
        else:
            vs, fs = mesh_of(chibi_parts, rc)
        m = walk.lovin_placed(side, X, 1.0)
        placed = [m @ v for v in vs]
        low = min(v.z for v in placed)
        figures.append(([v - Vector((0, 0, low)) for v in placed], fs))
    return figures

scene = bpy.context.scene
for o in ob:
    if o.type == 'MESH':
        o.hide_render = True
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.show_cavity = True
scene.display.shading.color_type = 'OBJECT'
scene.render.resolution_x, scene.render.resolution_y = 480, 400
me = bpy.data.meshes.new('pair'); pair = ob.new('pair', me); scene.collection.objects.link(pair); pair.color = (0.85, 0.75, 0.68, 1)
fme = bpy.data.meshes.new('bed'); bed = ob.new('bed', fme); scene.collection.objects.link(bed); bed.color = (0.3, 0.33, 0.38, 1)
cd = bpy.data.cameras.new('c'); cd.type = 'ORTHO'; cam = ob.new('c', cd); scene.collection.objects.link(cam); scene.camera = cam
cell = walk.LEG / walk.MODEL_LEG / walk.GAME_SCALE
fme.from_pydata([(-1.2 * cell, -1.6 * cell, -0.02), (2.2 * cell, -1.6 * cell, -0.02), (2.2 * cell, 1.4 * cell, -0.02), (-1.2 * cell, 1.4 * cell, -0.02)], [], [(0, 1, 2, 3)])

def settings(before):
    for r in (rc, rs):
        if r is not None and 'arm_ring_gap_from' in r:
            r['arm_ring_gap_from'] = 40.0 if before and MODE == 'roll' else 80.0
    walk.LOVIN_ROLL_MOST = None if before and MODE == 'roll' else 60.0
    walk.LOVIN_PALM_ON = MODE == 'palm' and not before
    walk.LOVIN_OUT = MODE == 'out' and not before
    if rs is not None:
        lift = float(os.environ.get('STYLE_LOVIN_LIFT', '0.13'))
        arm_ik.HAND_LIFT['lovin_R~2']['.L'] = 0.0 if before and MODE == 'shift' else lift

if os.environ.get('LOVIN_MEASURE'):
    # How deep each caressing hand goes into the partner's head (the hand: its vertices mostly on that hand's bones;
    # the head: the head mesh's faces), in leg lengths, over N moments; prints and stops. LOVIN_MEASURE=<lifts, comma
    # separated> for the Humanoid's HAND_LIFT on lovin_R~2.
    from mathutils.bvhtree import BVHTree
    bodyo = style_parts[0] if rs else chibi_parts[0]
    names = {g.index: g.name for g in bodyo.vertex_groups}
    def hand_ids(side):
        return [v.index for v in bodyo.data.vertices
                if sum(g.weight for g in v.groups if names.get(g.group, '').startswith(('hand.', 'thumb.', 'f_', 'palm', 'wrist_half'))
                       and (names[g.group].endswith('.' + side) or ('.' + side + '.') in names[g.group])) > 0.5]
    nb = len(bodyo.data.vertices)
    hands = (hand_ids('R'), hand_ids('L'))   # lovin_L~2's caressing hand is its right, lovin_R~2's its left
    for lift in [float(v) for v in os.environ['LOVIN_MEASURE'].split(',')]:
        settings(False)
        if rs is not None:
            arm_ik.HAND_LIFT['lovin_R~2']['.L'] = lift
        worst = [[], []]
        for f in range(N):
            figs = pair_at(f / N)
            for k in (0, 1):
                hv, hf = figs[1 - k]
                faces = [q for q in hf if min(q) >= nb]
                tree = BVHTree.FromPolygons(hv, faces)
                d = -1e9
                for i in hands[k]:
                    q = figs[k][0][i]
                    loc, nrm, _, dist = tree.find_nearest(q)
                    if loc is not None:
                        d = max(d, dist if (q - loc).dot(nrm) < 0 else -dist)
                worst[k].append(d / walk.LEG)
        print('MEASURE lift %.2f: lovin_L~2 hand into partner head max %+.3f | lovin_R~2 %+.3f (legs, + inside)' % (lift, max(worst[0]), max(worst[1])))
    sys.exit(0)

tmp = tempfile.mkdtemp()
centre = None
for f in range(N):
    t = f / N
    rows = []
    for before in (True, False):
        settings(before)
        figs = pair_at(t)
        n0 = len(figs[0][0])
        me.clear_geometry()
        me.from_pydata(figs[0][0] + figs[1][0], [], figs[0][1] + [[i + n0 for i in q] for q in figs[1][1]])
        me.update()
        if centre is None:
            vs = np.array([tuple(v) for v in figs[0][0] + figs[1][0]])
            lo, hi = vs.min(0), vs.max(0)
            centre = Vector(tuple((lo + hi) / 2)); span = float(max(hi[0] - lo[0], hi[1] - lo[1]))
        tiles = []
        for name, direction, scale in (('above', Vector((0.0, -0.45, 1.0)), 1.15), ('foot', Vector((0.0, -1.0, 0.35)), 1.0)):
            cd.ortho_scale = span * scale
            target = centre
            cam.location = target + direction.normalized() * span * 3
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            p = os.path.join(tmp, 't.png'); scene.render.filepath = p; bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(p); w, h = im.size
            tiles.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4)); bpy.data.images.remove(im)
        rows.append(np.concatenate(tiles, axis=1))
    sheet = np.concatenate(rows[::-1], axis=0)
    img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True); img.pixels = sheet.ravel()
    img.filepath_raw = os.path.join(tmp, 'f_%03d.png' % f); img.file_format = 'PNG'; img.save(); bpy.data.images.remove(img)
    print('LOVIN frame', f, flush=True)
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '%.3f' % (N / walk.LOVIN_SECONDS), '-i', os.path.join(tmp, 'f_%03d.png'), '-vf',
                'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', out], check=True)
print('LOVIN wrote', out)
