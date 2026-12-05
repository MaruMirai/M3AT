# Adds shape to the v2 body's Male and Female keys on top of what they move now (Maru's hand-made
# breasts in Female are left as they are). Every move is a smooth field of the rest place, made on
# the left half and mirrored by construction (|x| and the sign of x), so the keys stay mirror exact.
#
#   blender -b Models/v2body.blend --python anim_scripts/gender_keys/gender_keys.py -- <out.blend> [--keep-old]
#
# --keep-old keeps the keys as they were as Male_old and Female_old, to flick between in Blender
# (delete them before the body is exported, or they go out as keys too).
# Units are the rig's (the figure is about 22 tall at the neck's top; the arms are along x in the
# A-pose, the figure faces -y). The Body object sits OFFSET_Z above the armature's origin.
import bpy, sys, numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]
keep_old = '--keep-old' in argv
SHOULDER_IN = 0.06      # the Female's shoulders in, each side (posed: 0.16 and 0.10 folded more at the shoulder)

ob = bpy.data.objects['Body']
if ob.mode != 'OBJECT':                    # saved in Edit Mode, the edit mesh would be written back over the keys
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='OBJECT')
me = ob.data
kb = me.shape_keys.key_blocks
n = len(me.vertices)
B = np.zeros(n * 3); kb['Basis'].data.foreach_get('co', B); B = B.reshape(-1, 3)
OFFSET_Z = ob.matrix_world.translation.z
rig = bpy.data.objects['metarig']

def bone(name, end='head'):
    b = rig.data.bones[name]
    p = rig.matrix_world @ (b.head_local if end == 'head' else b.tail_local)
    return np.array([p.x, p.y, p.z - OFFSET_Z])

# Left-side lines (x > 0); a right-side vertex is mirrored onto them.
ARM = [bone('upper_arm.L'), bone('fore_twist.L'), bone('hand.L')]        # shoulder, elbow, wrist
NECK = [bone('spine.004'), bone('spine.005', 'tail')]
THIGH = [bone('thigh.L'), bone('shin.L'), bone('shin.L', 'tail')]       # hip, knee, ankle

groups = [g.name for g in ob.vertex_groups]
W = np.zeros((n, len(groups)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
DEFORM = [j for j, g in enumerate(groups) if g in rig.data.bones and rig.data.bones[g].use_deform]
TOTAL = np.maximum(W[:, DEFORM].sum(1), 1e-9)          # weights aren't normalised in the file (the hand's add to 0.78)
def share(test):
    cols = [j for j in DEFORM if test(groups[j])]
    return (W[:, cols].sum(1) / TOTAL).clip(0, 1)
ARM_BONES = ('arm_', 'upper_arm', 'elbow_', 'fore_', 'wrist_', 'hand', 'thumb')
armness = share(lambda g: g.startswith(ARM_BONES))
legness = share(lambda g: g.startswith(('thigh', 'shin', 'knee_', 'foot', 'toe')))

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
def band(x, lo, hi, ramp):
    return smooth(lo - ramp, lo, x) * (1 - smooth(hi, hi + ramp, x))

X = np.abs(B[:, 0]); S = np.sign(B[:, 0]); Y = B[:, 1]; Z = B[:, 2]
L = B.copy(); L[:, 0] = X                                                 # mirrored onto the left

def along(points):
    """Nearest point on the polyline and the distance along it, counted in segments (0 at its start)."""
    best = np.full(n, np.inf); q = np.zeros((n, 3)); t = np.zeros(n)
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]; d = b - a
        u = np.clip(((L - a) @ d) / (d @ d), 0, 1)
        p = a + u[:, None] * d
        dist = np.linalg.norm(L - p, axis=1)
        better = dist < best
        best[better] = dist[better]; q[better] = p[better]; t[better] = i + u[better]
    return q, t

def girth(points, factor_at, weight):
    """Move each vertex away from (factor > 1) or towards the line, by factor_at(t), faded by weight."""
    q, t = along(points)
    f = 1 + (factor_at(t) - 1) * weight
    newL = q + (L - q) * f[:, None]
    d = newL - L; d[:, 0] *= S                                            # back to each side
    return d

def scale_x(f):
    # Widths about the centre line, for the trunk and legs only: the A-pose's hands hang at waist height.
    d = np.zeros((n, 3)); d[:, 0] = B[:, 0] * (f - 1) * (1 - armness); return d

arm_q, arm_t = along(ARM)

def male():
    d = np.zeros((n, 3))
    # Narrower hips: a man's pelvis is narrower than the base body's hourglass.
    d += scale_x(1 - 0.05 * band(Z, 11.8, 13.2, 1.3))
    # Less of a waist: the base body's taper is a woman's.
    d += scale_x(1 + 0.04 * band(Z, 14.6, 15.8, 1.0))
    # Flatter seat.
    d[:, 1] -= 0.10 * smooth(0.3, 1.3, Y) * band(Z, 11.0, 13.2, 0.9)
    # A broad, flat chest: the front of the ribcage forward, widest across, not a breast.
    d[:, 1] -= 0.10 * smooth(0.4, 1.4, -Y) * band(Z, 16.2, 17.6, 0.7) * (1 - smooth(1.8, 3.0, X)) * (1 - armness)
    # A thicker upper back (lats and trapezius).
    d[:, 1] += 0.08 * smooth(0.4, 1.0, Y) * band(Z, 16.0, 18.4, 0.8) * (1 - smooth(2.2, 3.2, X)) * (1 - armness)
    # Thicker neck.
    d += girth(NECK, lambda t: np.full_like(t, 1.12), band(Z, 19.5, 21.5, 0.5) * (1 - armness))
    # Thicker arms, on the bicep and the forearm's belly only: thickness at the elbow and wrist folds
    # more there, as the rig's crease pushes are sized for the basic arm (posed test, 2026-12-03).
    d += girth(ARM, lambda t: 1 + 0.09 * band(t, 0.15, 0.7, 0.3) + 0.06 * band(t, 1.3, 1.6, 0.25), armness)
    # Thighs a little fuller on the calf, not the hip.
    d += girth(THIGH, lambda t: 1 + 0.04 * band(t, 1.35, 1.7, 0.2), legness)
    return d

def female():
    d = np.zeros((n, 3))
    # Narrower waist: the hourglass's middle drawn in, under the bust.
    w = band(Z, 14.6, 15.4, 1.2) * (1 - armness)
    d += scale_x(1 - 0.055 * w)
    d[:, 1] += (Y - 0.15) * (-0.04 * w)
    # Wider hips and fuller thighs at the top.
    d += scale_x(1 + 0.035 * band(Z, 11.6, 13.0, 1.3))
    # A rounder seat.
    d[:, 1] += 0.10 * smooth(0.3, 1.3, Y) * band(Z, 11.2, 12.9, 0.9)
    # Narrower shoulders: the arm and the shoulder's top come in, fading into the chest.
    trunk_part = smooth(1.2, 2.9, X) * smooth(16.6, 18.4, Z)
    d[:, 0] -= S * SHOULDER_IN * np.maximum(armness, trunk_part)
    # Slimmer arms and neck.
    d += girth(ARM, lambda t: 1 - 0.06 * (1 - smooth(1.6, 1.9, t)), armness)
    d += girth(NECK, lambda t: np.full_like(t, 0.95), band(Z, 19.5, 21.5, 0.5) * (1 - armness))
    return d

# The centre line stays on the centre line.
moves = {'Male': male(), 'Female': female()}
for name, d in moves.items():
    d[np.abs(B[:, 0]) < 1e-6, 0] = 0
    old = np.zeros(n * 3); kb[name].data.foreach_get('co', old)
    if keep_old:
        ob.shape_key_add(name=name + '_old', from_mix=False)
        me.shape_keys.key_blocks[name + '_old'].data.foreach_set('co', old)
    me.shape_keys.key_blocks[name].data.foreach_set('co', (old.reshape(-1, 3) + d).ravel())
    m = np.linalg.norm(d, axis=1)
    i = int(m.argmax())
    print(f"{name}: added moves up to {m.max():.3f} (vertex {i} at {B[i].round(2)}), {np.sum(m > 1e-3)} vertices")

# Mirror check: each vertex's mirror partner moves by the mirror of its move.
tree = {tuple(np.round(p, 4)): i for i, p in enumerate(B)}
worst = 0
for name in moves:
    K = np.zeros(n * 3); me.shape_keys.key_blocks[name].data.foreach_get('co', K); D = K.reshape(-1, 3) - B
    for i, p in enumerate(B):
        j = tree.get((round(-p[0], 4), round(p[1], 4), round(p[2], 4)))
        if j is not None:
            worst = max(worst, np.abs(D[i] * [-1, 1, 1] - D[j]).max())
print(f"mirror: worst {worst:.5f}")
bpy.ops.wm.save_as_mainfile(filepath=out)
