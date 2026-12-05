# The rig's helper bones for the game (Source/RigProgram.cs): every bone of the rig, its constraints and its drivers,
# written as rig.txt, so the game works them out from each pose as Blender does. Used by export_frames.py on a rig
# that has them (Models/v2body.blend: the elbow and knee crease bones, the shoulder lift and blade, the arm's roll and
# rings, the half-turn and push bones); a rig without any writes no rig.txt. dev_notes/body_v2.md, "In the game".
#
# The clips pose only the bones walk.py poses (the clip bones). While they are baked, every driver and constraint on
# the rig is muted and every other bone left at rest on its parent, so anim.txt holds the clips' own turns, not the
# helpers' work on them; the game puts that back from rig.txt after its own posing (Place), which a ragdoll, a reach
# or a held weapon has already changed.
#
# rig.txt is in Blender's world space and units (the rig object must not be moved), not the game's: the drivers'
# numbers (a forearm's length squared, a crease's depth) are in those units. Its scale line turns them into cells.
import bpy, math
from mathutils import Matrix, Vector

SPACES = ('WORLD', 'POSE', 'LOCAL')
TRANSFORM_SPACES = {'WORLD_SPACE': 'world', 'TRANSFORM_SPACE': 'transform', 'LOCAL_SPACE': 'local'}
ROT_MODES = ('QUATERNION', 'SWING_TWIST_X', 'SWING_TWIST_Y', 'SWING_TWIST_Z')


class RigError(Exception):
    pass


def drivers_of(rig):
    return list(rig.animation_data.drivers) if rig.animation_data else []


def has_helpers(rig, deform, clip):
    """Whether the rig has anything for rig.txt: a deforming bone the clips don't pose, a driver or a constraint."""
    return (any(n not in clip for n in deform) or bool(drivers_of(rig))
            or any(pb.constraints for pb in rig.pose.bones))


# Whether each driver and constraint was muted before neutral() muted them all: what rig.txt writes goes by this.
_muted_before = {}

def _muted(x):
    return _muted_before.get(x.as_pointer(), x.mute)


def neutral(rig, clip):
    """Mutes every driver and constraint and puts every bone the clips don't pose at rest on its parent, for baking the
    clips. Returns what to give back to restore()."""
    was = ([(d, d.mute) for d in drivers_of(rig)],
           [(c, c.mute) for pb in rig.pose.bones for c in pb.constraints])
    for x, m in was[0] + was[1]:
        _muted_before.setdefault(x.as_pointer(), m)
    for d, _ in was[0]:
        d.mute = True
    for c, _ in was[1]:
        c.mute = True
    for pb in rig.pose.bones:
        if pb.name not in clip:
            pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return was


def restore(was):
    for d, m in was[0]:
        d.mute = m
    for c, m in was[1]:
        c.mute = m
    bpy.context.view_layer.update()


def proxies(rig, clip):
    """The clip bones whose turn the rig takes from another bone (the shoulder lift's upper_arm, copying arm_aim's
    turn whole): {clip bone: the bone it copies}. The game turns that bone as the clip turns the clip bone, as Maru
    poses arm_aim in Blender in place of upper_arm."""
    driven = {d.data_path.split('"')[1] for d in drivers_of(rig) if d.data_path.startswith('pose.bones["') and not _muted(d)}
    out = {}
    for name in clip:
        pb = rig.pose.bones.get(name)
        if pb is None:
            continue
        for c in pb.constraints:
            if (c.type == 'COPY_ROTATION' and not _muted(c) and c.target == rig and c.subtarget and c.influence == 1.0
                    and c.mix_mode == 'REPLACE' and c.use_x and c.use_y and c.use_z
                    and not (c.invert_x or c.invert_y or c.invert_z)):
                t = rig.pose.bones.get(c.subtarget)
                if (t is not None and not t.bone.use_deform and not any(not _muted(x) for x in t.constraints) and t.name not in driven
                        and t.name not in clip):
                    out[name] = t.name
    return out


def _check_bone(pb):
    b = pb.bone
    if not b.use_inherit_rotation or b.inherit_scale != 'FULL' or not b.use_local_location:
        raise RigError('%s: only bones that inherit rotation and scale fully, with local location, are written' % b.name)
    if pb.rotation_mode not in ('QUATERNION', 'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'):
        raise RigError('%s: rotation mode %s is not written' % (b.name, pb.rotation_mode))


def _constraint_line(pb, c, index, names):
    if _muted(c):   # (a constraint's enabled is only its mute turned round)
        return None
    if getattr(c, 'target', None) is None or c.target != pb.id_data:
        raise RigError('%s: constraint %s must target its own rig' % (pb.name, c.name))
    if c.subtarget not in names:
        raise RigError('%s: constraint %s has no bone target' % (pb.name, c.name))
    if c.type == 'COPY_ROTATION':
        if (c.mix_mode != 'REPLACE' or not (c.use_x and c.use_y and c.use_z) or c.invert_x or c.invert_y or c.invert_z
                or c.use_offset):
            raise RigError('%s: Copy Rotation %s must replace all three axes, not inverted' % (pb.name, c.name))
        if c.owner_space not in SPACES or c.target_space not in SPACES:
            raise RigError('%s: Copy Rotation %s: spaces %s/%s not written' % (pb.name, c.name, c.owner_space, c.target_space))
        return 'con %s copy_rotation %s %s %s %.6f' % (pb.name, c.subtarget, c.owner_space.lower(), c.target_space.lower(), c.influence)
    if c.type == 'COPY_LOCATION':
        if (not (c.use_x and c.use_y and c.use_z) or c.invert_x or c.invert_y or c.invert_z or c.use_offset
                or c.owner_space != 'WORLD' or c.target_space != 'WORLD' or c.use_bbone_shape):
            raise RigError('%s: Copy Location %s must copy all three axes in world space' % (pb.name, c.name))
        return 'con %s copy_location %s %.6f %.6f' % (pb.name, c.subtarget, c.influence, c.head_tail)
    if c.type == 'DAMPED_TRACK':
        if c.use_bbone_shape:
            raise RigError('%s: Damped Track %s: B-Bone shape not written' % (pb.name, c.name))
        axis = {'TRACK_X': 0, 'TRACK_Y': 1, 'TRACK_Z': 2, 'TRACK_NEGATIVE_X': 3, 'TRACK_NEGATIVE_Y': 4, 'TRACK_NEGATIVE_Z': 5}[c.track_axis]
        return 'con %s damped_track %s %.6f %.6f %d' % (pb.name, c.subtarget, c.influence, c.head_tail, axis)
    raise RigError('%s: constraint type %s is not written' % (pb.name, c.type))


def _identity_curve(d):
    """Whether the driver's F-curve hands the expression's value on unchanged."""
    if any(not m.mute for m in d.modifiers):
        return False
    ks = d.keyframe_points
    if len(ks) == 0:
        return True
    if d.extrapolation != 'LINEAR' or len(ks) != 2:
        return False
    for k in ks:
        for p in (k.co, k.handle_left, k.handle_right):
            if abs(p[0] - p[1]) > 1e-5:
                return False
        if k.interpolation not in ('BEZIER', 'LINEAR'):
            return False
    return True


def _target_line(name, v, t, rig, names, props):
    if v.type == 'SINGLE_PROP':
        path = t.data_path
        if t.id != rig:
            raise RigError('driver variable %s: only the rig\'s own properties are written (%s)' % (v.name, path))
        if path.startswith('["') and path.endswith('"]'):
            prop = path[2:-2]
            props[prop] = float(rig[prop])
            return 'var %s prop %s' % (v.name, prop)
        # A bone's raw channel (pose.bones["b"].location[i], .rotation_euler[i], .rotation_quaternion[i]).
        for attr, kind in (('.location[', 'loc'), ('.rotation_euler[', 'euler'), ('.rotation_quaternion[', 'quat')):
            if path.startswith('pose.bones["') and attr in path and path.endswith(']'):
                bone = path.split('"')[1]
                rest = path[len('pose.bones["%s"]' % bone):]
                if rest.startswith(attr) and bone in names:
                    if kind == 'euler' and rig.pose.bones[bone].rotation_mode == 'QUATERNION':
                        raise RigError('driver variable %s: the euler channel of a quaternion bone (%s)' % (v.name, path))
                    return 'var %s chan %s %s %d' % (v.name, bone, kind, int(rest[len(attr):-1]))
        raise RigError('driver variable %s: only rig properties and bones\' channels are written (%s)' % (v.name, path))
    if t.id != rig or t.bone_target not in names:
        raise RigError('driver variable %s: must read a bone of the rig' % v.name)
    if v.type == 'LOC_DIFF':
        t2 = v.targets[1]
        if t2.id != rig or t2.bone_target not in names or t.transform_space != 'WORLD_SPACE' or t2.transform_space != 'WORLD_SPACE':
            raise RigError('driver variable %s: a distance between two bones in world space only' % v.name)
        return 'var %s dist %s %s' % (v.name, t.bone_target, t2.bone_target)
    if v.type == 'TRANSFORMS':
        space = TRANSFORM_SPACES.get(t.transform_space)
        if space is None:
            raise RigError('driver variable %s: transform space %s not written' % (v.name, t.transform_space))
        channel = t.transform_type
        if channel.startswith('LOC_'):
            return 'var %s %s %s %s' % (v.name, space, t.bone_target, channel.lower())
        if channel.startswith('ROT_'):
            mode = t.rotation_mode
            if mode not in ROT_MODES:
                raise RigError('driver variable %s: rotation mode %s not written' % (v.name, mode))
            return 'var %s %s %s %s %s' % (v.name, space, t.bone_target, channel.lower(), mode.lower())
        raise RigError('driver variable %s: channel %s not written' % (v.name, channel))
    raise RigError('driver variable %s: type %s not written' % (v.name, v.type))


def _driver_lines(rig, names, props):
    out = []
    for d in drivers_of(rig):
        if _muted(d):
            continue
        path = d.data_path
        if not path.startswith('pose.bones["'):
            raise RigError('driver on %s: only pose bones\' channels and constraint influences are written' % path)
        bone = path.split('"')[1]
        rest = path[len('pose.bones["%s"]' % bone):]
        if rest == '.location':
            what = 'loc %d' % d.array_index
        elif rest == '.rotation_euler':
            what = 'euler %d' % d.array_index
        elif rest == '.rotation_quaternion':
            what = 'quat %d' % d.array_index
        elif rest.startswith('.constraints["') and rest.endswith('"].influence'):
            cname = rest[len('.constraints["'):-len('"].influence')]
            pb = rig.pose.bones[bone]
            live = [c for c in pb.constraints if not _muted(c)]
            idx = next((i for i, c in enumerate(live) if c.name == cname), None)
            if idx is None:
                continue   # a muted constraint's influence: nothing to drive
            what = 'influence %d' % idx
        else:
            raise RigError('driver on %s: channel not written' % path)
        if not _identity_curve(d):
            raise RigError('driver on %s: its F-curve remaps the value (keyframes or modifiers); not written' % path)
        dr = d.driver
        if dr.type == 'SCRIPTED':
            expr = dr.expression
            if dr.use_self:
                raise RigError('driver on %s: "use self" is not written' % path)
        else:
            vs = [v.name for v in dr.variables]
            expr = {'SUM': '+'.join(vs) or '0', 'AVERAGE': '(%s)/%d' % ('+'.join(vs), max(len(vs), 1)),
                    'MIN': 'min(%s)' % ','.join(vs), 'MAX': 'max(%s)' % ','.join(vs)}[dr.type]
        out.append('driver %s %s' % (bone, what))
        out.append('expr %s' % expr.replace('\n', ' '))
        for v in dr.variables:
            out.append(_target_line(bone, v, v.targets[0], rig, names, props))
    return out


def write(path, rig, deform, clip, scale, key_names, head_move):
    """Writes rig.txt: deform is the deforming bones in skin.txt's order (their numbers there), clip the clip bones,
    scale cells per Blender unit, head_move(key, point) a body key's move of a rest point (export_frames' anchors)."""
    if rig.matrix_world != Matrix.Identity(4):
        raise RigError('the rig object must sit at the origin unturned and unscaled')
    names = [b.name for b in rig.data.bones]   # parents before children
    index = {n: i for i, n in enumerate(names)}
    deform_index = {n: i for i, n in enumerate(deform)}
    props = {}
    lines = []
    for pb in rig.pose.bones:
        _check_bone(pb)
    for n in names:
        b = rig.data.bones[n]
        pb = rig.pose.bones[n]
        m = b.matrix_local
        rot = 'q' if pb.rotation_mode == 'QUATERNION' else pb.rotation_mode.lower()
        lines.append('bone %s %d %d %d %d %s %.6f %.6f %.6f %.6f %s' % (
            n, index[b.parent.name] if b.parent else -1, deform_index.get(n, -1), 1 if n in clip and n in deform_index else 0,
            1 if b.use_connect else 0, rot, m[0][3], m[1][3], m[2][3], b.length,
            ' '.join('%.7f' % m[r][c] for r in range(3) for c in range(3))))
    clip = {n for n in clip if n in deform_index}   # (walk.py also poses IK helpers, heel.02, that nothing deforms by)
    for clip_bone, target in sorted(proxies(rig, clip).items()):
        lines.append('proxy %s %s' % (clip_bone, target))
    for pb in rig.pose.bones:
        for i, c in enumerate([c for c in pb.constraints if not _muted(c)]):
            line = _constraint_line(pb, c, i, index)
            if line:
                lines.append(line)
    driver_lines = _driver_lines(rig, index, props)
    with open(path, 'w') as f:
        f.write('# M3AT: the rig\'s bones, constraints and drivers (anim_scripts/export_rig.py, Source/RigProgram.cs), in\n')
        f.write('# Blender\'s world space and units. scale s: cells per unit. prop name value: a rig property a driver reads.\n')
        f.write('# bone name parent deform clip connected rotation hx hy hz length r00 r01 r02 r10 .. r22: parents first;\n')
        f.write('#   deform: its number in skin.txt (-1: none), clip 1: posed by the clips (anim.txt), rotation q or an euler order.\n')
        f.write('# proxy clip target: the clip bone\'s turn goes to target, which the clip bone copies (the shoulder lift).\n')
        f.write('# con bone kind target ...: a constraint, in order. driver bone loc|euler|quat|influence index, then its\n')
        f.write('#   expr and var lines (var name prop p | dist a b | world|transform|local bone channel [rotation mode] |\n')
        f.write('#   chan bone loc|euler|quat i: a raw channel). key name, then kh bone dx dy dz: a body key\'s move of a bone\'s head.\n')
        f.write('scale %.7f\n' % scale)
        for k, v in sorted(props.items()):
            f.write('prop %s %.7f\n' % (k, v))
        for line in lines + driver_lines:
            f.write(line + '\n')
        for key in key_names:
            moves = []
            for n in names:
                d = head_move(key, rig.data.bones[n].head_local)
                if d.length > 1e-7:
                    moves.append('kh %s %.6f %.6f %.6f' % (n, d.x, d.y, d.z))
            if moves:
                f.write('key %s\n' % key)
                for line in moves:
                    f.write(line + '\n')
    print('RIG %d bones (%d deforming, %d clip), %d constraints, %d drivers, %d proxies -> %s'
          % (len(names), len(deform), len(clip), sum(1 for l in lines if l.startswith('con ')),
             sum(1 for l in driver_lines if l.startswith('driver ')), len(proxies(rig, clip)), path))


if __name__ == '__main__':
    # rig.txt alone, into an export made from this rig (its anim.txt gives the bone order, the clip bones and the
    # scale), after a change to the helpers' drivers, constraints or bones that leaves the clip bones and body as they are:
    #   blender -b Models/v2body.blend --python anim_scripts/export_rig.py -- <export folder>
    # The body keys' moves of the bone heads are worked out as export_frames.py's anchor() does (kept in step by hand).
    import os, sys, numpy
    from mathutils import kdtree
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import walk
    folder = sys.argv[sys.argv.index('--') + 1]
    names, keyed, game_heads = [], None, []
    for line in open(os.path.join(folder, 'anim.txt')):
        p = line.split()
        if p and p[0] == 'bone':
            names.append(p[1])
            game_heads.append(Vector([float(x) for x in p[2:5]]))
        elif p and p[0] == 'keyed':
            keyed = int(p[1])
        elif p and p[0] == 'clip':
            break
    rig = walk.arm
    clip = set(names[:keyed if keyed is not None else len(names)])
    # The scale from any bone's head: the game's (-x, z, -y) times it.
    b0 = max(range(len(names)), key=lambda i: game_heads[i].length)
    h = rig.matrix_world @ rig.data.bones[names[b0]].head_local
    scale = game_heads[b0].length / Vector((-h.x, h.z, -h.y)).length
    body = walk.join_body()
    keys = body.data.shape_keys
    ref = keys.reference_key
    m = body.matrix_world
    rest = [m @ c.co for c in ref.data]
    deltas = {k.name: [m.to_3x3() @ (k.data[i].co - ref.data[i].co) for i in range(len(rest))]
              for k in keys.key_blocks if k != ref}
    tree = kdtree.KDTree(len(rest))
    for i, co in enumerate(rest):
        tree.insert(co, i)
    tree.balance()

    def anchor(p):
        near = tree.find_n(p, 16)
        w0 = [1.0 / (d * d + 1e-6) for _, _, d in near]
        total = sum(w0)
        w0 = [w / total for w in w0]
        cs = numpy.array([(co.x, co.y, co.z, 1.0) for co, _, _ in near])
        start = numpy.array(w0)
        try:
            w = start + cs @ numpy.linalg.solve(cs.T @ cs, numpy.array((p.x, p.y, p.z, 1.0)) - cs.T @ start)
            if abs(w.sum() - 1.0) < 1e-6 and numpy.abs(w).max() < 3.0:
                return [(i, x) for (_, i, _), x in zip(near, w.tolist())]
        except numpy.linalg.LinAlgError:
            pass
        return [(i, x) for (_, i, _), x in zip(near, w0)]

    def head_move(key, p):
        return sum((deltas[key][i] * w for i, w in anchor(p)), Vector())

    write(os.path.join(folder, 'rig.txt'), rig, names, clip, scale, list(deltas), head_move)
