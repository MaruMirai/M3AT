"""Renders the game's baked clips (anim.txt) on the chibi and the stylized body side by side, in Blender, so the
stylized body's own rig (its helper bones and drivers included) does the skinning: a few frames of one clip of each
kind (weapon and slab copies of a clip, and the per-angle aim and fire clips, left out), then contact sheets.

  python3 clip_renders.py <stylized .blend> <out folder> [clip ...]     (runs Blender itself, several at once)

Each clip bone takes anim.txt's world turn from rest (keyed bones only; the rig's helpers follow by its drivers, as
the game's rig.txt does). The hips' move from rest (the root's place in cells) is scaled by each rig's own hip height
over the chibi's, one of the two rules dev_notes/body_v2.md weighs ("Stride and floor"): it mends sitting and running
and sinks crouching and kneeling a little. Lying clips are upright here, as in the file (the game lays them down).
Each figure is rendered alone over its own floor, chibi left. The stylized figure is at the file's own ShrinkHead (its default head, build_blend.py's DEFAULT_HEADS)."""
import os, sys, json, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
ANIM = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt")
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
SKIP = ('aim_', 'fire_', 'nock_', 'hip_aim', 'hip_fire')

def read_anim():
    """bones [(name, rest head in cells)], keyed count, clips {name: frames x keyed x 7} (qw qx qy qz x y z)."""
    bones, clips, keyed, cur, n, rows = [], {}, None, None, 0, []
    for l in open(ANIM):
        p = l.split()
        if not p or p[0] == '#': continue
        if p[0] == 'bone': bones.append((p[1], np.array([float(x) for x in p[2:5]])))
        elif p[0] == 'keyed': keyed = int(p[1])
        elif p[0] == 'clip':
            cur, n, rows = p[1], int(p[2]), []; clips[cur] = rows
        elif p[0] == 'k' and cur is not None: rows.append([float(x) for x in p[1:8]])
    k = keyed or len(bones)
    return bones, k, {c: np.array(r).reshape(-1, k, 7) for c, r in clips.items() if r}

def kind(c):
    import re
    c = re.sub(r'~\d+$', '', c); c = re.sub(r'_slab$', '', c)
    return re.sub(r'_(Pila|NerveSpiker)$', '', re.sub(r'_(Gun|MeleeWeapon|Weapon|CE)_.*$', '', c))

def pick(clips, want):
    if want: return [c for c in want if c in clips]
    seen, out = set(), []
    for c in clips:
        if c.startswith(SKIP) or kind(c) in seen: continue
        seen.add(kind(c)); out.append(c)
    return out

def frames_of(n): return sorted({0, n // 2, n - 1})

def qmat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
G = np.array([[-1, 0, 0], [0, 0, 1], [0, -1, 0.0]])   # game (x, y, z) = (-x, z, -y) of Blender's

def pose_frame(rigs, names, keyed, fr, game_spine, units, hip):
    """Poses each rig (with '_order' set) at one anim.txt frame: each keyed bone's world turn from rest, the root moved
    by the clip's hip move times that rig's hip scale (hip, one a rig), then the view layer updated."""
    import bpy
    from mathutils import Matrix, Vector
    R = [G.T @ qmat(fr[i, :4]) @ G for i in range(keyed)]
    move = G.T @ (fr[0, 4:7] - game_spine) * units   # the root's move, Blender units at the chibi's size
    for rig, hs in zip(rigs, hip):
        arm = rig.data; live = 'arm_aim.L' in arm.bones; P = {}
        for n in rig['_order']:
            b = arm.bones[n]; pb = rig.pose.bones[n]
            pk = P[b.parent.name] if b.parent else Matrix.Identity(4)   # the parent's move, armature space
            at = pk if b.parent else Matrix.Translation(Vector(move * hs))   # where this bone's head is carried
            src = 'upper_arm' + n[7:] if n.startswith('arm_aim.') else n
            if src in names:
                h = b.head_local; P[n] = Matrix.Translation(at @ h) @ Matrix(R[names.index(src)].tolist()).to_4x4() @ Matrix.Translation(-h)
                if live and n.startswith('upper_arm.'): continue
                pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ P[n] @ b.matrix_local
            else: P[n] = pk
    for _ in range(3): bpy.context.view_layer.update()

def blender_main():
    import bpy, math
    from mathutils import Matrix, Vector
    a = sys.argv[sys.argv.index('--') + 1:]; job = json.load(open(a[0])); out = a[1]
    bones, keyed, clips = read_anim(); names = [b for b, _ in bones[:keyed]]
    ob = bpy.data.objects; sc = bpy.context.scene
    rigs = [ob['metarig'], ob['metarig_stylized']]
    for r in rigs:
        if r.animation_data: r.animation_data.action = None
    show = {'Body', 'Head', 'Body_stylized', 'Head_stylized'}
    for o in ob: o.hide_render = o.name not in show
    for o in ('Body', 'Body_stylized'):
        for kb in ob[o].data.shape_keys.key_blocks[1:]:
            if not kb.name.startswith(('Humanoid', 'Stylized')): kb.value = 0   # (posable files before 2026-12-11 name it Stylized)
    kbs = ob['Body_stylized'].data.shape_keys.key_blocks; (kbs.get('Humanoid') or kbs['Stylized']).value = 1
    # The floor, a flat dark square under each figure.
    if 'ClipFloor' not in bpy.data.meshes:
        me = bpy.data.meshes.new('ClipFloor'); me.from_pydata([(-9, -9, 0), (9, -9, 0), (9, 9, 0), (-9, 9, 0)], [], [(0, 1, 2, 3)])
        for x in (0.0, rigs[1].location.x):
            f = ob.new('ClipFloor%d' % int(x), me); sc.collection.objects.link(f); f.location.x = x; f.color = (0.25, 0.27, 0.3, 1)
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 560; sc.render.resolution_y = 720
    sc.display.shading.light = 'STUDIO'; sc.display.shading.show_cavity = True; sc.display.shading.color_type = 'OBJECT'
    for o in ob:
        if o.name in show: o.color = (0.8, 0.8, 0.8, 1)
    cam = ob.get('ClipCam') or ob.new('ClipCam', bpy.data.cameras.new('ClipCam'))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 40
    turn = math.radians(25)   # each figure on its own, the camera over its floor, so wide poses don't cross
    pairs = [({'Body', 'Head'}, 0.0), ({'Body_stylized', 'Head_stylized'}, rigs[1].location.x)]
    cam.rotation_euler = (math.radians(90 - 10), 0, turn)
    game_spine = bones[0][1]; units = rigs[0].data.bones['spine'].head_local.z / game_spine[1]   # Blender units a cell
    for rig in rigs:
        arm = rig.data; order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
        rig['_order'] = [b.name for b in order]
    hip = [r.data.bones['spine'].head_local.z / rigs[0].data.bones['spine'].head_local.z for r in rigs]
    for c, fs in job:
        K = clips[c]
        for f in fs:
            pose_frame(rigs, names, keyed, K[f], game_spine, units, hip)
            if os.environ.get('STYLE_IK') == '1':   # arm_ik.py: the style's hands where the chibi's are, against the chest
                sys.path.insert(0, HERE); import arm_ik; arm_ik.solve_arms(rigs[0], rigs[1], clip=c)
            for side, (objs, x) in enumerate(pairs):
                for o in ob: o.hide_render = o.name not in objs and o.name != 'ClipFloor%d' % int(x)
                cam.location = Vector((x, 0, 11)) + Vector((math.sin(turn), -math.cos(turn), 0.18)) * 100
                sc.render.filepath = os.path.join(out, '%s__%03d_%d.png' % (c, f, side)); bpy.ops.render.render(write_still=True)
    print('RENDERED', len(job))

def sheets(out, todo, clips):
    from PIL import Image, ImageDraw, ImageFont
    try: font = ImageFont.truetype('DejaVuSans.ttf', 22)
    except OSError: font = ImageFont.load_default()
    W, H, PER = 500, 360, 8
    pages = [todo[i:i + PER] for i in range(0, len(todo), PER)]
    for p, cs in enumerate(pages):
        sheet = Image.new('RGB', (W * 3 + 230, H * len(cs)), (40, 40, 40)); d = ImageDraw.Draw(sheet)
        for row, c in enumerate(cs):
            d.text((10, row * H + H // 2 - 12), c, fill=(230, 230, 230), font=font)
            for col, f in enumerate(frames_of(len(clips[c]))):
                im = Image.new('RGB', (1120, 720))
                for side in (0, 1): im.paste(Image.open(os.path.join(out, 'frames', '%s__%03d_%d.png' % (c, f, side))).convert('RGB'), (side * 560, 0))
                im = im.resize((W, H))
                sheet.paste(im, (230 + col * W, row * H)); d.text((235 + col * W, row * H + 5), 'frame %d' % f, fill=(200, 200, 200), font=font)
        sheet.save(os.path.join(out, 'clips_%02d.png' % (p + 1)))
    print('sheets:', len(pages))

def main():
    blend, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(os.path.join(out, 'frames'), exist_ok=True)
    bones, keyed, clips = read_anim(); todo = pick(clips, sys.argv[3:])
    jobs = 8; parts = [[(c, frames_of(len(clips[c]))) for c in todo[k::jobs]] for k in range(jobs)]
    ps = []
    for k, part in enumerate(parts):
        if not part: continue
        j = os.path.join(out, 'job%d.json' % k); json.dump(part, open(j, 'w'))
        ps.append(subprocess.Popen([BL, '-b', blend, '--python', os.path.abspath(__file__), '--', j, os.path.join(out, 'frames')],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    for p in ps:
        o = p.communicate()[0]
        if 'RENDERED' not in o: print(o[-3000:])
    sheets(out, todo, clips)

if '--' in sys.argv:
    blender_main()
elif __name__ == '__main__':
    main()
