# Narrows the v2 body's Female shoulders, on top of the Female key as it is (Maru's hand-tweaked
# key of 2026-12-03, which has no shoulder change). The arm and the shoulder's top come in towards
# the neck along the shoulder's own top line (from where it meets the neck down to the cap), so the
# shoulder gets shorter but keeps its slope: moved straight in towards the middle (--flat, the
# first try) the drop stayed and the shoulder came out much more sloped (Maru, 2026-12-04). The
# shoulder cap (deltoid) is made a little narrower, sideways only, so its top doesn't drop.
# Mirror exact by construction (|x| and the sign of x), as gender_keys.py.
#
#   blender -b Models/v2body.blend --python anim_scripts/gender_keys/female_shoulders.py -- <out.blend> [in] [cap] [--variants] [--flat]
#
# in: how far the arm comes in each side, measured sideways (rig units; the figure is about 22 tall, the shoulder cap
# about 3.5 from the middle), default 0.12. cap: the deltoid's girth taken off, default 0.05 (5%).
# --variants also adds Female_less and Female_more (half and one and a half times) beside the new
# Female, and keeps the key as it was as Female_old: delete those before the body is exported.
import bpy, sys, numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
flags = [a for a in argv if a.startswith('--')]; argv = [a for a in argv if not a.startswith('--')]
out = argv[0]
SHIFT = float(argv[1]) if len(argv) > 1 else 0.12
CAP = float(argv[2]) if len(argv) > 2 else 0.05
variants = '--variants' in flags
flat = '--flat' in flags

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
ARM = [bone('upper_arm.L'), bone('fore_twist.L'), bone('hand.L')]

groups = [g.name for g in ob.vertex_groups]
W = np.zeros((n, len(groups)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
DEFORM = [j for j, g in enumerate(groups) if g in rig.data.bones and rig.data.bones[g].use_deform]
TOTAL = np.maximum(W[:, DEFORM].sum(1), 1e-9)          # weights aren't normalised (the hand's add to 0.78)
cols = [j for j in DEFORM if groups[j].startswith(('arm_', 'upper_arm', 'elbow_', 'fore_', 'wrist_', 'hand', 'thumb'))]
armness = (W[:, cols].sum(1) / TOTAL).clip(0, 1)

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
def band(x, lo, hi, ramp):
    return smooth(lo - ramp, lo, x) * (1 - smooth(hi, hi + ramp, x))

X = np.abs(B[:, 0]); S = np.sign(B[:, 0]); Z = B[:, 2]
L = B.copy(); L[:, 0] = X

def along(points):
    best = np.full(n, np.inf); q = np.zeros((n, 3)); t = np.zeros(n)
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]; d = b - a
        u = np.clip(((L - a) @ d) / (d @ d), 0, 1)
        p = a + u[:, None] * d
        dist = np.linalg.norm(L - p, axis=1)
        better = dist < best
        best[better] = dist[better]; q[better] = p[better]; t[better] = i + u[better]
    return q, t

old = np.zeros(n * 3); kb['Female'].data.foreach_get('co', old); old = old.reshape(-1, 3)

# The shoulder's top line on the Female key: the highest point where the shoulder meets the neck
# (x 1.5-2.0) and the highest of the cap (x 4.0-4.5), on the left side.
def top(lo, hi):
    s = (old[:, 0] >= lo) & (old[:, 0] < hi) & (old[:, 2] > 16.5) & (old[:, 2] < 21)
    return old[np.where(s)[0][np.argmax(old[s, 2])]]
NECK_SIDE, CAP_TOP = top(1.5, 2.0), top(4.0, 4.5)
LINE = np.array([NECK_SIDE[0] - CAP_TOP[0], 0, NECK_SIDE[2] - CAP_TOP[2]])
LINE /= -LINE[0]                                         # per unit of x in: (-1, 0, rise)
print(f"shoulder line {NECK_SIDE.round(2)} -> {CAP_TOP.round(2)}: rises {LINE[2]:.3f} per unit in")

def shoulders(shift, cap):
    d = np.zeros((n, 3))
    # The arm whole and the shoulder's top in. The trunk's part fades in from the collar's middle
    # (x 1.0) to the shoulder (x 2.6), and from the armpit's height up, so the neck and the breasts
    # stay where they are and the side of the ribcage below the armpit doesn't move.
    if flat:
        trunk_part = smooth(1.0, 2.6, X) * smooth(16.4, 18.2, Z)
        d[:, 0] -= S * shift * np.maximum(armness, trunk_part)
    else:
        # Along the line, faded from the neck's side (none) to the cap (all), so points on the line
        # stay on it; and from the armpit's height up, so the ribcage's side doesn't rise.
        trunk_part = smooth(NECK_SIDE[0] - 0.3, CAP_TOP[0] - 1.0, X) * smooth(16.4, 18.2, Z)
        f = shift * np.maximum(armness, trunk_part)
        d[:, 0] -= S * f
        d[:, 2] += LINE[2] * f
    # The shoulder cap a little slimmer: the deltoid's girth about the upper arm's line, only at its
    # top third (none at the elbow), and the trunk side of the cap with it.
    q, t = along(ARM)
    w = np.maximum(armness, trunk_part) * (1 - smooth(0.25, 0.55, t))
    f = 1 - cap * w
    newL = q + (L - q) * f[:, None]
    dd = newL - L; dd[:, 0] *= S
    if not flat:
        dd[:, 1:] = 0                                    # narrower, not lower
    d += dd
    d[np.abs(B[:, 0]) < 1e-6, 0] = 0                    # the centre line stays on it
    return d

def put(name, d):
    if name not in me.shape_keys.key_blocks:
        k = ob.shape_key_add(name=name, from_mix=False)
        k.relative_key = kb['Basis']
    me.shape_keys.key_blocks[name].data.foreach_set('co', (old + d).ravel())
    m = np.linalg.norm(d, axis=1); i = int(m.argmax())
    K = old + d
    up = Z > 15.5
    print(f"{name}: moves up to {m.max():.3f} (vertex {i}), {np.sum(m > 1e-3)} vertices; "
          f"widest above the armpit {old[up & (X < 4.5), 0].max():.3f} -> {K[up & (X < 4.5), 0].max():.3f}")

if variants:
    put('Female_old', np.zeros((n, 3)))
    put('Female_less', shoulders(SHIFT * 0.5, CAP * 0.5))
    put('Female_more', shoulders(SHIFT * 1.5, CAP * 1.5))
put('Female', shoulders(SHIFT, CAP))

# Mirror check: each vertex's mirror partner moves by the mirror of its move.
tree = {tuple(np.round(p, 4)): i for i, p in enumerate(B)}
K = np.zeros(n * 3); kb['Female'].data.foreach_get('co', K); D = K.reshape(-1, 3) - B
worst = 0
for i, p in enumerate(B):
    j = tree.get((round(-p[0], 4), round(p[1], 4), round(p[2], 4)))
    if j is not None:
        worst = max(worst, np.abs(D[i] * [-1, 1, 1] - D[j]).max())
print(f"mirror: worst {worst:.5f}")
bpy.ops.wm.save_as_mainfile(filepath=out)
