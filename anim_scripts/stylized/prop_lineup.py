"""Lines up a Blender render with an autotest picture, to see whether Blender places props as the game does before
rendering the stylized body's prop clips there (dev_notes/handoff_style_props.md).

  python3 prop_lineup.py <posable .blend> <spec .json> <out folder>

The scene is built in the game's world, in cells, in Blender's axes: Blender (x, y, z) = game (x, z, y) (Unity is
left-handed, so swapping y and z keeps the picture unmirrored).
  - The camera: AutoTest.Pose, a free perspective eye lookDistance back from (lookAt.x, lookHeight, lookAt.z) along the yaw,
    raised by the pitch, IsoRim's vertical field of view (LookFov). The view's '_b' picture is the yaw + 90.
  - A prop: IsoRim's OBJ (its loader flips the file's z), turned by the building's yaw (Models.Yaw: rot.AsAngle +
    the ModelDef's rotation; a Unity turn about +y, +z toward +x), scaled, at its DrawPos.
  - The figure: the rig's armature space is our export's (Blender (x, y, z) -> model (-x, z, -y) once IsoRim mirrors z),
    turned by the figure's yaw, scaled by its size (cells per model unit: WalkFigures.SizeOf without the kept height,
    which the style copy's own object scale carries) at its drawn place.
The spec (json): picture, view ('a' or 'b'), look [x, z], yaw, pitch, dist, height, fov; props [{obj, at [x, y, z], yaw,
scale}]; figure {body 'style' or 'chibi', clip, frame, at [x, y, z], yaw, size, ik}. Writes the render's layers and
<name>_overlay.png (the game picture with the prop's outline in cyan and the figure's in magenta) and <name>_blend.png."""
import os, sys, json, math, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
ISORIM_MODELS = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/Models')
MOD_MODELS = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'Models')
_argv = sys.argv; sys.argv = sys.argv[:1]
sys.path.insert(0, HERE); import clip_renders
sys.argv = _argv

def read_obj(name):
    """An OBJ's vertices in the game's model space (z flipped as IsoRim loads it) and its faces."""
    path = name if os.path.isabs(name) else next(p for p in (os.path.join(MOD_MODELS, name + '.obj'), os.path.join(ISORIM_MODELS, name + '.obj')) if os.path.exists(p))
    vs, fs = [], []
    for line in open(path):
        q = line.split()
        if q and q[0] == 'v': vs.append((float(q[1]), float(q[2]), -float(q[3])))
        elif q and q[0] == 'f': fs.append([int(i.split('/')[0]) - 1 for i in q[1:]])
    return np.array(vs), fs

def unity_yaw(v, deg):
    """Unity's Quaternion.Euler(0, deg, 0) on game points (n x 3): +z turned toward +x."""
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.stack([v[:, 0] * c + v[:, 2] * s, v[:, 1], -v[:, 0] * s + v[:, 2] * c], 1)

def to_blender(g):
    return np.stack([g[:, 0], g[:, 2], g[:, 1]], 1)

def blender_main():
    import bpy
    from mathutils import Matrix, Vector
    a = sys.argv[sys.argv.index('--') + 1:]; spec = json.load(open(a[0])); out = a[1]
    ob = bpy.data.objects; sc = bpy.context.scene
    if spec.get('anim'): clip_renders.ANIM = spec['anim']   # the export the game run drew (its anim.txt)
    bones, keyed, clips = clip_renders.read_anim(); names = [b for b, _ in bones[:keyed]]
    rigs = [ob['metarig'], ob['metarig_stylized']]
    for r in rigs:
        if r.animation_data: r.animation_data.action = None
        r['_order'] = [b.name for b in sorted(r.data.bones, key=lambda b: len(b.parent_recursive))]
    for o in ('Body', 'Body_stylized'):
        for kb in ob[o].data.shape_keys.key_blocks[1:]:
            if not kb.name.startswith(('Humanoid', 'Stylized')): kb.value = 0   # (posable files before 2026-12-11 name it Stylized)
    kbs = ob['Body_stylized'].data.shape_keys.key_blocks; (kbs.get('Humanoid') or kbs['Stylized']).value = 1
    fig = spec['figure']; style = fig.get('body', 'style') == 'style'
    rig = rigs[1] if style else rigs[0]
    meshes = {'Body_stylized', 'Head_stylized'} if style else {'Body', 'Head'}
    # The pose, as clip_renders.py (the style's hip move by its hip height), then arm_ik.py's IK if asked.
    game_spine = bones[0][1]; units = rigs[0].data.bones['spine'].head_local.z / game_spine[1]   # Blender units a model unit
    hip = [r.data.bones['spine'].head_local.z / rigs[0].data.bones['spine'].head_local.z for r in rigs]
    def frame_for(k):
        """The figure's pose at its clip's frame k, laid over a base or an under clip as the spec asks."""
        fr = clips[fig['clip']][k]
        if fig.get('base'):
            # Laid over a base clip as SkinnedFigure.Over does (the carry over the idle): each bone's turn slerped from the
            # base's toward the clip's by the clip's 'over' weight in anim.txt (1 for every bone if it has none), the hips'
            # move the base's (Over samples no heads).
            fr = over(clips[fig['base']][fig.get('base_frame', 0)], fr, over_mask(fig['clip'], keyed))
        if fig.get('under'):
            # Laid over another clip from a bone up (as the game lays eat_sit over the sit from spine.001, walk.EAT_UPPER):
            # that bone and those under it in the tree from the clip, the rest and the hips' move from the one under.
            every, parent = [], []   # (parents are numbers in the whole bone list, keyed bones first)
            for l in open(clip_renders.ANIM):
                q = l.split()
                if q and q[0] == 'bone': every.append(q[1]); parent.append(int(q[-1]))
            top = every.index(fig.get("from", "spine.001")); upper = set()
            for i in range(len(names)):
                j = every.index(names[i])
                while j >= 0 and j != top: j = parent[j]
                if j == top: upper.add(i)
            base = clips[fig['under']][fig.get('under_frame', 0)].copy()
            for i in upper: base[i, :4] = fr[i, :4]
            fr = base
        return fr
    fr = frame_for(fig.get('frame', 0))
    clip_renders.pose_frame(rigs, names, keyed, fr, game_spine, units, hip)
    if style and fig.get('ik', True):
        os.environ.update(STYLE_IK='1', STYLE_IK_HEAD='1', STYLE_IK_CONTACT='1')
        import importlib, arm_ik; importlib.reload(arm_ik); arm_ik.solve_arms(rigs[0], rigs[1], clip=fig['clip'])
    # The figure into the world: an empty over the rig (the style rig keeps its driven object scale, the kept height).
    place = bpy.data.objects.new('GamePlace', None); sc.collection.objects.link(place)
    at = fig['at']
    place.matrix_world = (Matrix.Translation((at[0], at[2], at[1])) @ Matrix.Rotation(math.pi - math.radians(fig.get('yaw', 0.0)), 4, 'Z')
                          @ Matrix.Scale(fig['size'] / units, 4))
    for r in rigs: r.location = (0, 0, 0); r.rotation_euler = (0, 0, 0); r.parent = place
    for _ in range(3): bpy.context.view_layer.update()
    if fig.get('seat') is not None:
        # Sat: the figure raised so its seat is on the seat's top (WalkFigures: y = seatHeight - SeatOf, SeatOf's rule
        # without seat weights: the lowest point no further forward than the hips, 0.02 model units on).
        dg = bpy.context.evaluated_depsgraph_get(); fwd = Vector((math.sin(math.radians(fig.get('yaw', 0.0))), math.cos(math.radians(fig.get('yaw', 0.0))), 0))
        hips = (rig.matrix_world @ rig.pose.bones['spine'].head).dot(fwd) + 0.02 * fig['size']
        low = min((ob[n].matrix_world @ v.co).z for n in meshes for v in ob[n].evaluated_get(dg).data.vertices
                  if (ob[n].matrix_world @ v.co).dot(fwd) <= hips)
        place.location.z += fig['seat'] - low; print('SEATED lifted %.4f cells' % (fig['seat'] - low))
        for _ in range(3): bpy.context.view_layer.update()
    # The props.
    props = []
    for k, p in enumerate(spec.get('props', [])):
        v, fs = read_obj(p['obj'])
        g = unity_yaw(v * p.get('scale', 1.0), p.get('yaw', 0.0)) + np.array(p['at'])
        me = bpy.data.meshes.new('Prop%d' % k); me.from_pydata([tuple(x) for x in to_blender(g)], [], fs)
        o = bpy.data.objects.new('Prop%d' % k, me); sc.collection.objects.link(o); props.append(o.name)
    # Marks: small balls at game points (a weapon's logged place), drawn with the props.
    for k, m in enumerate(spec.get('marks', [])):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=m.get('r', 0.03), location=(m['at'][0], m['at'][2], m['at'][1]))
        bpy.context.active_object.name = 'Mark%d' % k; props.append(bpy.context.active_object.name)
    # The camera (AutoTest.Pose, with the spec's 'camfit' corrections if camera_fit.py found any).
    import camera_fit
    eye, fwd, right, up, th = camera_fit.camera(spec)
    cam = bpy.data.objects.new('GameCam', bpy.data.cameras.new('GameCam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = Vector(to_blender(eye[None])[0]); cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = Vector(to_blender(fwd[None])[0]).to_track_quat('-Z', 'Y')
    cam.data.sensor_fit = 'VERTICAL'; cam.data.angle_y = 2 * math.atan(th)
    cam.data.clip_start = 0.05; cam.data.clip_end = 500
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.film_transparent = True
    W, H = spec.get('size', [1898, 1063]); sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.resolution_percentage = 100
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'OBJECT'
    for n in props: ob[n].color = (0.3, 0.8, 0.9, 1)
    for n in meshes: ob[n].color = (0.9, 0.4, 0.8, 1)
    if spec.get('video'):
        return video(spec, out, rigs, frame_for, names, keyed, game_spine, units, hip, place, props, cam)
    # The layers, each alone (so none hides another's outline): the props, the figure, and a carried person if any.
    dg = bpy.context.evaluated_depsgraph_get()
    tv, tf = [], []

    def grab():
        """The posed figure's triangles in the game's world now (for camera_fit.py --figure)."""
        for n in meshes:
            e = ob[n].evaluated_get(dg); me = e.data; me.calc_loop_triangles(); M = ob[n].matrix_world; base = len(tv)
            tv.extend(tuple(M @ v.co) for v in me.vertices); tf.extend([base + i for i in t.vertices] for t in me.loop_triangles)

    def render(layer, show):
        for o in ob: o.hide_render = o.name not in show
        sc.render.filepath = os.path.join(out, layer + '.png'); bpy.ops.render.render(write_still=True)
    render('prop', set(props)); render('figure', meshes); grab()
    hands = {s: tuple(round(c, 3) for c in rig.matrix_world @ rig.pose.bones['hand' + s].head) for s in ('.L', '.R')}
    held = fig.get('held')
    if held:
        # A carried person (WalkFigures.DrawHeld, HeldOn): its carried loop moved by the carrier's chest bone (spine.002)
        # as posed, from its rest; drawn at the carrier's size here (the game scales it about its hips by their sizes).
        # The same rig posed again: the carrier's layer is already rendered.
        chest = rig.pose.bones['spine.002'].matrix @ rig.data.bones['spine.002'].matrix_local.inverted()
        clip_renders.pose_frame(rigs, names, keyed, clips[held['clip']][held.get('frame', 0)], game_spine, units, hip)
        S = rig.matrix_basis.to_scale()
        rig.location = Vector((chest.translation.x * S.x, chest.translation.y * S.y, chest.translation.z * S.z))
        rig.rotation_mode = 'QUATERNION'; rig.rotation_quaternion = chest.to_quaternion()
        for _ in range(3): bpy.context.view_layer.update()
        render('held', meshes); grab()
    tv = np.array(tv); np.savez(os.path.join(out, 'figure_mesh.npz'), v=np.stack([tv[:, 0], tv[:, 2], tv[:, 1]], 1), f=np.array(tf))
    json.dump({'floor': float(tv[:, 2].min()), 'top': float(tv[:, 2].max()), 'hands': hands}, open(os.path.join(out, 'figure.json'), 'w'))
    print('LINEUP DONE')

VARIANTS = (('chibi', 0, False), ('style', 1, False), ('style_ik', 1, True))

def video(spec, out, rigs, frame_for, names, keyed, game_spine, units, hip, place, props, cam):
    """Every frame asked (spec video: frames [first, last, step], views [{yaw, pitch, dist, height, look}...]) rendered
    for the chibi, the style as the clip poses it and the style with arm_ik.py's IK, figure and props together, as
    <out>/frames/<view>/<variant>_<frame>.png."""
    import bpy, importlib, camera_fit
    from mathutils import Vector
    ob = bpy.data.objects; sc = bpy.context.scene; fig = spec['figure']; v = spec['video']
    os.environ.update(STYLE_IK='1', STYLE_IK_HEAD='1', STYLE_IK_CONTACT='1')
    import arm_ik; importlib.reload(arm_ik)
    first, last, step = v.get('frames', [0, -1, 1]); n = len(clip_renders.read_anim()[2][fig['clip']])
    frames = list(range(first, (last if last >= 0 else n - 1) + 1, step))
    W, H = v.get('size', [640, 640]); sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.film_transparent = False; sc.world.color = (0.16, 0.17, 0.19)
    yaw = math.radians(fig.get('yaw', 0.0)); fwd = Vector((math.sin(yaw), math.cos(yaw), 0)); z0 = place.location.z
    for m in ('Body', 'Head', 'Body_stylized', 'Head_stylized'): ob[m].color = (0.85, 0.8, 0.75, 1)
    for m in props: ob[m].color = (0.45, 0.6, 0.65, 1)
    for k in frames:
        clip_renders.pose_frame(rigs, names, keyed, frame_for(k), game_spine, units, hip)
        for name, ri, ik in VARIANTS:
            if ik: arm_ik.solve_arms(rigs[0], rigs[1], clip=fig['clip'])
            meshes = {'Body_stylized', 'Head_stylized'} if ri else {'Body', 'Head'}
            place.location.z = z0
            for _ in range(2): bpy.context.view_layer.update()
            if fig.get('seat') is not None:
                dg = bpy.context.evaluated_depsgraph_get(); rig = rigs[ri]
                hips = (rig.matrix_world @ rig.pose.bones['spine'].head).dot(fwd) + 0.02 * fig['size']
                low = min((ob[m].matrix_world @ p.co).z for m in meshes for p in ob[m].evaluated_get(dg).data.vertices
                          if (ob[m].matrix_world @ p.co).dot(fwd) <= hips)
                place.location.z = z0 + fig['seat'] - low
                for _ in range(2): bpy.context.view_layer.update()
            for o in ob: o.hide_render = o.name not in meshes and o.name not in props
            for vi, view in enumerate(v['views']):
                eye, f, right, up, th = camera_fit.camera(dict(spec, **view), view.get('camfit', {}))
                cam.location = Vector(to_blender(eye[None])[0]); cam.rotation_quaternion = Vector(to_blender(f[None])[0]).to_track_quat('-Z', 'Y')
                cam.data.angle_y = 2 * math.atan(th)
                sc.render.filepath = os.path.join(out, 'frames', 'v%d' % vi, '%s_%04d.png' % (name, k)); bpy.ops.render.render(write_still=True)
    json.dump(frames, open(os.path.join(out, 'frames', 'frames.json'), 'w'))
    print('LINEUP DONE')

def make_video(spec, out, name):
    """The frames side by side (each view: chibi | style | style + IK), at 20 and 8 frames a second."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('DejaVuSans.ttf', 18)
    frames = json.load(open(os.path.join(out, 'frames', 'frames.json'))); views = spec['video']['views']
    W, H = spec['video'].get('size', [640, 640]); w, h = W // 2, H // 2
    d = os.path.join(out, 'rows'); os.makedirs(d, exist_ok=True)
    for i, k in enumerate(frames):
        row = Image.new('RGB', (3 * w, len(views) * h), (40, 40, 40)); dr = ImageDraw.Draw(row)
        for vi, view in enumerate(views):
            for j, (vn, _, _) in enumerate(VARIANTS):
                im = Image.open(os.path.join(out, 'frames', 'v%d' % vi, '%s_%04d.png' % (vn, k))).convert('RGB').resize((w, h))
                row.paste(im, (j * w, vi * h)); dr.text((j * w + 6, vi * h + 4), {'chibi': 'chibi', 'style': 'style', 'style_ik': 'style + IK'}[vn], fill=(235, 235, 235), font=font)
        dr.text((6, len(views) * h - 24), '%s %d' % (spec['figure']['clip'], k), fill=(235, 235, 235), font=font)
        row.save(os.path.join(d, '%04d.png' % i))
    # The clip's own speed (anim.txt's seconds a loop over its frames, the frames' step kept), and a slow copy.
    n, secs = next((int(l.split()[2]), float(l.split()[3])) for l in open(spec.get('anim', clip_renders.ANIM)) if l.startswith('clip %s ' % spec['figure']['clip']))
    real = max(1, round(n / secs / spec['video'].get('frames', [0, -1, 1])[2])) if secs > 0 else 20
    for fps, suf in ((real, ''), (max(1, real // 2), '_slow')):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(fps), '-i', os.path.join(d, '%04d.png'), '-pix_fmt', 'yuv420p',
                        '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', os.path.join(out, name + suf + '.mp4')], check=True)

def over_mask(clip, keyed):
    for l in open(clip_renders.ANIM):
        if l.startswith('over ' + clip + ' '):
            return np.array([float(x) for x in l.split()[2:2 + keyed]])
    return np.ones(keyed)

def slerp(a, b, t):
    if np.dot(a, b) < 0: b = -b
    d = min(max(np.dot(a, b), -1.0), 1.0)
    if d > 0.9995: q = a + t * (b - a)
    else:
        th = math.acos(d); q = (math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)
    return q / np.linalg.norm(q)

def over(base, clip, mask):
    """A frame (keyed x 7: qw qx qy qz x y z) of clip laid over base by mask: turns slerped, heads the base's."""
    out = base.copy()
    for i in range(len(mask)):
        out[i, :4] = slerp(base[i, :4], clip[i, :4], mask[i])
    return out

def outline(alpha, width=2):
    """The edge of a mask (h x w bool), thickened."""
    m = alpha
    e = np.zeros_like(m)
    e[1:, :] |= m[1:, :] != m[:-1, :]; e[:, 1:] |= m[:, 1:] != m[:, :-1]
    for _ in range(width - 1):
        e2 = e.copy(); e2[1:] |= e[:-1]; e2[:-1] |= e[1:]; e2[:, 1:] |= e[:, :-1]; e2[:, :-1] |= e[:, 1:]; e = e2
    return e

def compose(spec, out, name):
    from PIL import Image
    pic = Image.open(spec['picture']).convert('RGB')
    W, H = spec.get('size', [1898, 1063]); pic = pic.resize((W, H), Image.LANCZOS)
    base = np.asarray(pic).copy()
    def mask(layer):
        path = os.path.join(out, layer + '.png')
        return np.asarray(Image.open(path).convert('RGBA'))[:, :, 3] > 128 if os.path.exists(path) else np.zeros((H, W), bool)
    for layers, col in ((('prop',), (0, 255, 255)), (('figure', 'held'), (255, 0, 255))):
        m = np.zeros((H, W), bool)
        for l in layers: m |= mask(l)
        base[outline(m)] = col
    Image.fromarray(base).save(os.path.join(out, name + '_overlay.png'))
    blend = pic.convert('RGBA')
    for l in ('prop', 'figure', 'held'):
        path = os.path.join(out, l + '.png')
        if os.path.exists(path): blend.alpha_composite(Image.blend(Image.new('RGBA', (W, H)), Image.open(path).convert('RGBA'), 0.55))
    blend.convert('RGB').save(os.path.join(out, name + '_blend.png'))

def main():
    blend, spec_path, out = (os.path.abspath(x) for x in sys.argv[1:4]); os.makedirs(out, exist_ok=True)
    spec = json.load(open(spec_path)); name = os.path.splitext(os.path.basename(spec_path))[0]
    r = subprocess.run([clip_renders.BL, '-b', blend, '--python', os.path.abspath(__file__), '--', spec_path, out],
                       capture_output=True, text=True)
    if 'LINEUP DONE' not in r.stdout: print(r.stdout[-4000:], r.stderr[-2000:]); sys.exit(1)
    if spec.get('video'): make_video(spec, out, name)
    else: compose(spec, out, name)
    print(out)

if '--' in sys.argv:
    blender_main()
elif __name__ == '__main__':
    main()
