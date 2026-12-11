# Blender's own answer for the rig's helper bones (Source/RigProgram.cs), to check the game's against
# (anim_scripts/rigcheck/run.sh does both). Poses the rig with its drivers and constraints live from clip frames of an
# export's anim.txt (and a few strained poses made from them), and writes, for each pose, the clip bones' skin matrices
# as the game would pose them (what RigProgram.Run reads) and every deforming bone's as Blender's rig poses it, in the
# game's model space (cells).
#   blender -b Models/v2body.blend --python anim_scripts/rigcheck/reference.py -- <export folder> <out file> [poses] [seed]
# RIGCHECK_STYLE=<Style>: a body style's posable copy (metarig_<style> in its build file, as stylized/build_blend.py
# makes it) in place of metarig, posed over its own rest heads (its object scale, the kept height, is left out: bones are
# compared in the armature's own space, where its drivers' world distances are taken back by TALL/FULL).
import bpy, math, os, random, sys
from mathutils import Matrix, Quaternion, Vector

args = sys.argv[sys.argv.index('--') + 1:]
folder, out = args[0], args[1]
want = int(args[2]) if len(args) > 2 else 300
random.seed(int(args[3]) if len(args) > 3 else 1)

STYLE = os.environ.get('RIGCHECK_STYLE', '')
rig = bpy.data.objects['metarig_' + STYLE.lower() if STYLE else 'metarig']
if rig.mode != 'OBJECT':
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='OBJECT')
rig.animation_data_create()
rig.animation_data.action = None

# rig.txt: the scale, clip bones and proxies, as the export wrote them.
scale, clip, proxy = None, set(), {}
for line in open(os.path.join(folder, 'rig.txt')):
    p = line.split()
    if not p or p[0].startswith('#'):
        continue
    if p[0] == 'scale':
        scale = float(p[1])
    elif p[0] == 'bone' and p[4] == '1':
        clip.add(p[1])
    elif p[0] == 'proxy':
        proxy[p[2]] = p[1]

# anim.txt: bone order (skin.txt's numbers), rest heads, keyed count, frames.
names, heads, keyed, clips = [], [], None, []
with open(os.path.join(folder, 'anim.txt')) as f:
    clip_frames = None
    for line in f:
        p = line.split()
        if not p or p[0].startswith('#'):
            continue
        if p[0] == 'bone':
            names.append(p[1])
            heads.append(Vector((float(p[2]), float(p[3]), float(p[4]))))
        elif p[0] == 'keyed':
            keyed = int(p[1])
        elif p[0] == 'clip':
            clip_frames = []
            clips.append((p[1], int(p[2]), clip_frames))
            frame = None
        elif p[0] == 'k':
            if frame is None or len(frame) == (keyed or len(names)):
                frame = []
                clip_frames.append(frame)
            frame.append((Quaternion([float(x) for x in p[1:5]]), Vector([float(x) for x in p[5:8]])))
keyed = keyed or len(names)
index = {n: i for i, n in enumerate(names)}

G = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
C = Matrix.Scale(scale, 4) @ G          # game = C @ blender
Ci = C.inverted()
if STYLE:   # the style's own rest heads, as the game's shape has them
    heads = [C @ rig.data.bones[n].head_local for n in names]

def game_skin(q, h, b):
    """A k line's skin matrix in the game's model space: turned by q about the rest head, which ends at h."""
    return Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-heads[b])

# Poses: frames spread over every clip, then some strained (each clip bone turned a random way up to 50 degrees more).
frames = [(name, k, fr[k]) for name, n, fr in clips for k in range(0, n, max(1, n // 3))]
random.shuffle(frames)
poses = frames[:want]
strained = []
for name, k, fr in frames[:max(1, want // 5)]:
    extra = {}
    for b in range(keyed):
        axis = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized()
        extra[b] = Quaternion(axis, math.radians(random.uniform(0, 50)))
    strained.append(('%s#strained' % name, k, fr, extra))

bones = rig.data.bones
rest = {b.name: b.matrix_local.copy() for b in bones}
clip_above = {}
for b in bones:
    a = b.parent
    while a is not None and a.name not in clip:
        a = a.parent
    clip_above[b.name] = a.name if a is not None else None

def pose_game(fr, extra=None):
    """Each keyed bone's skin matrix (game space) for a frame: parent-relative turns rebuilt down the chain from the
    frame's model-space turns, each strained by extra (as the game's own turns would be), placed over the rest heads."""
    model_q = [fr[b][0] for b in range(keyed)]
    parent = {}
    for b in range(keyed):
        a = bones[names[b]].parent
        while a is not None and (a.name not in index or index[a.name] >= keyed):   # (a helper rides its parent)
            a = a.parent
        parent[b] = index[a.name] if a is not None else -1
    local = []
    for b in range(keyed):
        q = model_q[b] if parent[b] < 0 else model_q[parent[b]].inverted() @ model_q[b]
        if extra:
            q = q @ extra[b]
        local.append(q)
    turn, pos, out = {}, {}, {}
    for b in range(keyed):   # parents first in anim.txt's order
        if parent[b] < 0:
            turn[b] = local[b]
            pos[b] = fr[b][1]
        else:
            pa = parent[b]
            turn[b] = turn[pa] @ local[b]
            pos[b] = pos[pa] + turn[pa] @ (heads[b] - heads[pa])
        out[b] = game_skin(turn[b], pos[b], b)
    return out

def posed(label, skins):
    S = {names[b]: Ci @ m @ C for b, m in skins.items()}   # Blender space
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    for b in bones:   # parents first
        n = b.name
        if n not in clip:
            continue
        rel = S[clip_above[n]].inverted() @ S[n] if clip_above[n] else S[n]
        rig.pose.bones[n].matrix_basis = rest[n].inverted() @ rel @ rest[n]
    bpy.context.view_layer.update()
    for target, source in proxy.items():
        pb = rig.pose.bones[target]
        before = (pb.parent.matrix @ rest[pb.parent.name].inverted() @ rest[target]) if pb.parent else rest[target]
        want = (S[source] @ rest[source]).to_3x3()
        pb.matrix_basis = (before.to_3x3().inverted() @ want).to_4x4()
    bpy.context.view_layer.update()
    first = {n: rig.pose.bones[n].matrix.copy() for n in names}
    for _ in range(3):   # settled (a driver reading what another sets later would show here)
        rig.update_tag()
        bpy.context.view_layer.update()
    late = max((rig.pose.bones[n].matrix.translation - first[n].translation).length for n in names) * scale
    lines = ['pose %s %.6f' % (label, late)]
    for b, m in skins.items():
        lines.append('in %d %s' % (b, ' '.join('%.7f' % m[r][c] for r in range(3) for c in range(4))))
    for b, n in enumerate(names):
        m = C @ rig.pose.bones[n].matrix @ rest[n].inverted() @ Ci
        lines.append('out %d %s' % (b, ' '.join('%.7f' % m[r][c] for r in range(3) for c in range(4))))
    for pb in rig.pose.bones:   # every bone's pose (Blender space), to find where a difference starts
        m = pb.matrix
        lines.append('all %s %s' % (pb.name, ' '.join('%.7f' % m[r][c] for r in range(3) for c in range(4))))
    return lines

with open(out, 'w') as f:
    f.write('# rigcheck reference: %d clip frames, %d strained; game model space, 3x4 row-major\n' % (len(poses), len(strained)))
    for name, k, fr in poses:
        for line in posed('%s@%d' % (name, k), pose_game(fr)):
            f.write(line + '\n')
    for name, k, fr, extra in strained:
        for line in posed('%s@%d' % (name, k), pose_game(fr, extra)):
            f.write(line + '\n')
print('RIGCHECK wrote %d poses to %s' % (len(poses) + len(strained), out))
