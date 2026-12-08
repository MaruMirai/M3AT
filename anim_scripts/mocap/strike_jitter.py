# Measures how smoothly a strike clip moves the held weapon, as the game plays it (2026-12-08 night, for Maru's "2h melee
# weapons jump/jiggle around a bit in hands ... most noticeable just after the swing hits").
#   blender -b Models/v2body.blend --python anim_scripts/mocap/strike_jitter.py -- <out.json> <clip> [<clip> ...]
#       [--frames N] [NAME=value ...]
# Each clip is baked as export_frames.py bakes it (walk.bake_loop: strike_at per frame through apply_pose, the arm limits
# carried frame to frame), its frames read back off the rig as the export writes them (each bone's move from rest), and
# then played per game tick as SkinnedFigure.Sample plays a clip: phase by WalkFigures.MeleeOf's timing (wound up over
# WindTicks 12 to the hit at 0.5, then through and back over RecoverTicks 36), each bone's turn on its parent blended
# between the two frames either side (nlerp), the bones chained from the root. Also the same clip baked at a tick a frame
# ("fine": what the motion itself does, with no frames to blend between).
# Per tick: the weapon's tip, grip and pommel (the hold placed as render_strike.py places its box) and the other fist,
# with how far that fist is off the weapon's line and where along it. Written as JSON for strike_jitter_plot.py.
import bpy, json, math, os, sys
from mathutils import Matrix, Quaternion, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
clips, frames = [], walk.STRIKE_FRAMES
while args:
    a = args.pop(0)
    if a == '--frames':
        frames = int(args.pop(0))
    elif '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
    else:
        clips.append(a)
WIND, RECOVER = 12, 36
ticks = [0.5 * k / WIND for k in range(WIND)] + [0.5 + 0.5 * k / RECOVER for k in range(RECOVER + 1)]
size = walk.LEG / walk.MODEL_LEG
rig = walk.arm
chain_bones = [b.name for b in rig.data.bones]   # every bone, parents before children (Blender keeps that order? sort to be sure)
chain_bones.sort(key=lambda n: len(rig.data.bones[n].parent_recursive))
rest = {n: (rig.matrix_world @ rig.data.bones[n].matrix_local) for n in chain_bones}
rest_head = {n: rest[n].to_translation() for n in chain_bones}

def moves():
    """Each bone's move from rest to the pose now (world space), as anim.txt keeps it."""
    bpy.context.view_layer.update()
    return {n: (rig.matrix_world @ rig.pose.bones[n].matrix) @ rest[n].inverted() for n in chain_bones}

def baked(clip, n, phase_of, name=None):
    walk.bake_loop(name or clip, lambda t: walk.strike_at(phase_of(t), clip), n)
    got = []
    for f in range(n):
        bpy.context.scene.frame_set(f + 1)
        K = moves()
        loc = {}
        for name in chain_bones:
            p = rig.data.bones[name].parent
            R = K[name].to_quaternion()
            loc[name] = R if p is None else K[p.name].to_quaternion().inverted() @ R
        got.append((loc, K[chain_bones[0]] @ rest_head[chain_bones[0]], K))
    return got

def play(frames_, phase):
    """The pose at phase as SkinnedFigure.Sample blends it: {bone: (position of its head, turn)}."""
    n = len(frames_)
    at = (phase % 1.0) * n
    f0 = int(math.floor(at)) % n
    f1 = (f0 + 1) % n
    u = at - math.floor(at)
    (l0, r0, _), (l1, r1, _) = frames_[f0], frames_[f1]
    pos, turn = {}, {}
    for name in chain_bones:
        a, b = l0[name], l1[name]
        if a.dot(b) < 0:
            b = -b
        q = Quaternion((a.w * (1 - u) + b.w * u, a.x * (1 - u) + b.x * u, a.y * (1 - u) + b.y * u, a.z * (1 - u) + b.z * u))
        q.normalize()
        p = rig.data.bones[name].parent
        if p is None:
            pos[name] = r0.lerp(r1, u)
            turn[name] = q
        else:
            pos[name] = pos[p.name] + turn[p.name] @ (rest_head[name] - rest_head[p.name])
            turn[name] = turn[p.name] @ q
    return pos, turn

def weapon_points(clip):
    """The weapon's tip, grip and pommel, and each fist, in rest space (posed by the hand's move)."""
    keys, guard, hold, side = walk.strike_names()[clip]
    w = walk.WEAPONS[hold]
    pts = {}
    for s in ('R', 'L'):
        hn = 'hand.' + s
        pts['fist' + s] = walk.head[hn] + (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
    hn = 'hand.' + side
    grip = walk.held_grip(w, pts['fist' + side], Matrix.Identity(3))
    ra = walk.blade_rest(hold)[0] if walk.is_melee(hold) else walk.hold_rest(w)[0]
    n = walk.weapon_length(hold) * size
    middle = grip + ra * n * w.get('behind', 0.0)
    pts['grip'] = grip
    pts['tip'] = middle + ra * n * 0.5
    pts['pommel'] = middle - ra * n * 0.5
    return pts, hn, n

def measure(clip, pose_of):
    pts, hn, length = weapon_points(clip)
    rows = []
    for ph in ticks:
        pos, turn = pose_of(ph)
        def at(bone, p):
            return pos[bone] + turn[bone] @ (p - rest_head[bone])
        tip, grip, pommel = (at(hn, pts[k]) for k in ('tip', 'grip', 'pommel'))
        other = 'hand.' + ('L' if hn.endswith('R') else 'R')
        fo = at(other, pts['fist' + other[-1]])
        line = (tip - pommel).normalized()
        along = (fo - grip).dot(line)
        off = ((fo - grip) - line * along).length
        rows.append(dict(phase=ph, tip=list(tip / walk.LEG), grip=list(grip / walk.LEG), pommel=list(pommel / walk.LEG),
                         other=list(fo / walk.LEG), along=along / walk.LEG, off=off / walk.LEG))
    return dict(rows=rows, length=length / walk.LEG)

result = {}
if walk.arm.animation_data:
    walk.arm.animation_data.action = None
for clip in clips:
    fr = baked(clip, frames, lambda t: t)
    game = measure(clip, lambda ph: play(fr, ph))
    # Fine: one frame per tick, no blending (phase_of maps the k'th frame to the k'th tick).
    fine_frames = baked(clip, len(ticks), lambda t: ticks[min(int(round(t * len(ticks))), len(ticks) - 1)], clip + '~fine')
    fine = measure(clip, lambda ph: play(fine_frames, ticks.index(ph) / len(ticks) + 1e-6))
    result[clip] = dict(game=game, fine=fine, frames=frames)
    print('JITTER measured', clip)
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, 'w') as f:
    json.dump(result, f)
print('JITTER wrote', out)
