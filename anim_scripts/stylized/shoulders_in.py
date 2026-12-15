# The Humanoid's shoulders taken in (2026-12-14, Maru: the Humanoid's own shoulder widening stacked with the body
# types' and "most stuff looks a little wide with it"; a little of it back on Male, some off the Hulk; the arm raised
# so the line from the neck to the hand runs straighter). dev_notes/body_v2.md, "The Humanoid's shoulders taken in".
#   blender -b Models/v2body.blend --python anim_scripts/stylized/shoulders_in.py -- <out.blend> [out] [male] [hulk] [up] [u0] [u1]
# out (1.0): the share of the Humanoid key's sideways move of the shoulder joint (0.22) taken out, as one smooth shift:
#   nothing at the neck's side (|x| 1.0), the whole of it from the joint (2.6) out and on the arm, fading down the chest
#   (old height 15.0 to 17.6). The round of the shoulder and the arm keep their shapes. (The first version took each
#   vertex's own sideways move out on the trunk: it squeezed the round in by up to 0.5 and left a corner where it met the
#   arm, Maru 2026-12-14.)
# male (0.0): the share of what was taken out given back on Male (Humanoid_Male). A male Hulk has the Male key too.
# hulk (0.0): the share of the Hulk key's own sideways widening (the same places; the arm by its joint's move) taken off
#   on the Humanoid (Humanoid_Hulk), for every Hulk.
# up (0.0, rig units): the arm below the shoulder's round raised on the Humanoid, so its top runs on from the shoulder's
#   line instead of dropping off the round (Maru: "it should bring the arm up to the shoulder's lowest point ... shrunken
#   around the top line", not the shoulder's slope made steeper): nothing at u0 (0.3) along the upper arm from the
#   shoulder joint, all of it from u1 (1.6) on (the elbow, forearm and hand whole), eased between. The shoulder joint
#   stays; the bones past it are raised by the lift at their heads (their directions kept, as the style's).
#   A first try (cap) raised the arm whole and the shoulder's top with it: a peak at the round, the slope steeper.
# The style's joint moves (all three copies: the "M3AT body styles (json)" text, "Humanoid joints (json)" and Body's
# humanoid_joint_moves, as head_drop.py) of the arm's bones take the arm's move; the corrections' joints are worked out
# at export from the skin (export_rig's anchors). Writes a new file, never its input.
import bpy, sys, json, os
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT = os.path.abspath(argv[0])
if OUT == os.path.abspath(bpy.data.filepath):
    raise SystemExit('shoulders_in.py: give a new file to write, not its input')
OUT_SHARE = float(argv[1]) if len(argv) > 1 else 1.0
MALE = float(argv[2]) if len(argv) > 2 else 0.0
HULK = float(argv[3]) if len(argv) > 3 else 0.0
UP = float(argv[4]) if len(argv) > 4 else 0.0
U0 = float(argv[5]) if len(argv) > 5 else 0.3
U1 = float(argv[6]) if len(argv) > 6 else 1.6
# SHOULDERS_ALONG_ARM=1: the shift goes in along the arm's line in the front view (in and up, 0.6 up per 1 in), not
# along x alone. Along x the A-posed arm (about 31 degrees down) slid in at its own height, so its top line sat about
# 0.13 lower against the shoulder (Maru, 2026-12-14: "moved along the arm or along global x?").
ALONG_ARM = os.environ.get('SHOULDERS_ALONG_ARM', '0') == '1'
STYLE, STYLE_TEXT, JOINTS_TEXT = 'Humanoid', 'M3AT body styles (json)', 'Humanoid joints (json)'
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')   # the rig is saved in Edit Mode; key writes are lost otherwise
body, rig = bpy.data.objects['Body'], bpy.data.objects['metarig']
kbs = body.data.shape_keys.key_blocks

def kc(name):
    return np.array([d.co[:] for d in kbs[name].data])

def put(name, arr):
    kbs[name].data.foreach_set('co', arr.astype(np.float32).ravel())

def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

B = kc('Basis')
Z0 = body.matrix_world.translation.z   # Body sits 0.141 up; the heights below are the world's (old heights)
ax, z = np.abs(B[:, 0]), B[:, 2] + Z0
side = np.sign(B[:, 0])
# The arm: the share of each vertex's deform weight on the arm's bones (helpers included), over its deform total.
deform = set(b.name for b in rig.data.bones if b.use_deform)
names = {g.index: g.name for g in body.vertex_groups}
arm_w, total = np.zeros(len(B)), np.zeros(len(B))
for v in body.data.vertices:
    for g in v.groups:
        n = names[g.group]
        if n in deform:
            total[v.index] += g.weight
            if n.startswith(('upper_arm', 'forearm', 'hand', 'thumb', 'arm_', 'fore_', 'wrist', 'elbow')):
                arm_w[v.index] += g.weight
arm_w /= np.maximum(total, 1e-9)
AW = np.clip(arm_w * 1.5, 0, 1); AW[z < 10] = 0                      # the arm, whole where it is mostly the arm's
TW = ss(ax, 1.0, 2.6) * ss(z, 15.0, 17.6); TW[z < 10] = 0           # the shoulder's trunk
UA_L = np.array(rig.data.bones['upper_arm.L'].head_local) - np.array([0, 0, Z0])
ALONG = np.array(rig.data.bones['forearm.L'].head_local) - np.array([0, 0, Z0]) - UA_L; ALONG /= np.linalg.norm(ALONG)

def along(P):
    """how far along the upper arm from the shoulder joint (rig units), either side"""
    return (np.c_[np.abs(P[:, 0]), P[:, 1:]] - UA_L) @ ALONG

# Across the arm: 1 on its top, 0 under it (the side away from and toward the armpit, along the frontal plane's
# normal to the arm). The underside's lift starts later (BELOW_FROM, BELOW_TO along the arm, whole before the elbow at
# 3.08), so the arm narrows about its top line near the shoulder rather than lifting whole: lifted whole, the underside
# folded into the armpit (2026-12-14 trial, up 0.5).
BELOW_FROM, BELOW_TO = 1.0, 2.6
RISE_PER_IN = -ALONG[2] / ALONG[0]   # the arm's fall per unit out in the front view (0.6): its rise per unit moved in
UPN = np.array([ALONG[2], 0.0, -ALONG[0]]); UPN /= np.linalg.norm(UPN)
if UPN[2] < 0:
    UPN = -UPN
rel = np.c_[np.abs(B[:, 0]), B[:, 1:]] - UA_L
across = rel @ UPN   # above the bone's line (+) or below it, rig units
TOP = np.clip(0.5 + across / 1.2, 0, 1)
RAISE = (TOP * ss(along(B), U0, U1) + (1 - TOP) * ss(along(B), BELOW_FROM, BELOW_TO)) * (arm_w > 0.05)
RAISE[z < 10] = 0     # the arm past the shoulder's round

STYLE_MOVES = json.loads(bpy.data.texts[STYLE_TEXT].as_string())[STYLE]['moves']
UA_HEAD = np.array(rig.data.bones['upper_arm.L'].head_local) - np.array([0, 0, Z0])   # Body's own space

def joint_dx(key):
    """the key's sideways move of the left shoulder joint (upper_arm's head), as the export has it: the style's own
    joint move for the style, else export_rig's anchor (16 nearest vertices, weights fitted to put the point back)"""
    if key == STYLE:
        return float(STYLE_MOVES['upper_arm.L'][0])
    d = np.linalg.norm(B - UA_HEAD, axis=1); near = np.argsort(d)[:16]
    w0 = 1.0 / (d[near] ** 2 + 1e-6); w0 /= w0.sum()
    cs = np.c_[B[near], np.ones(16)]
    w = w0 + cs @ np.linalg.solve(cs.T @ cs, np.r_[UA_HEAD, 1.0] - cs.T @ w0)
    if abs(w.sum() - 1) > 1e-6 or np.abs(w).max() >= 3:
        w = w0
    return float(((kc(key) - B)[near, 0] * w).sum())

def sideways(key, share):
    """take share of key's sideways move of the shoulder joint over the shoulders, as one smooth shift: nothing at the
    neck's side, the joint's whole move from the joint out (the arm whole), fading down the chest. Not each vertex's own
    move: that took the shoulder's round in by up to 0.5 against the arm's 0.22, so the round was squeezed sideways at its
    height and the drop onto the arm steepened into a corner (Maru, 2026-12-14, worst on Thin F)."""
    c = np.zeros_like(B)
    f = -share * joint_dx(key) * np.maximum(TW, AW)
    c[:, 0] = side * f
    if ALONG_ARM:
        c[:, 2] = -f * RISE_PER_IN   # f is the move in (negative): the arm rises as it comes in
    return c

hum_dx = joint_dx(STYLE)
take = sideways(STYLE, OUT_SHARE)
lift = np.zeros_like(B); lift[:, 2] = UP * RAISE
put(STYLE, kc(STYLE) + take + lift)
# SHOULDERS_KEY_IN="Female:0.15,...": a body key's own shoulders taken in further by that many rig units at the joint,
# the same smooth shift (along the arm with SHOULDERS_ALONG_ARM=1), on that key itself (so on every body style). Maru
# 2026-12-15: the Female key's shoulders "a bit further". Its joints come from the skin at export.
for item in filter(None, os.environ.get('SHOULDERS_KEY_IN', '').split(',')):
    kname, amount = item.split(':')
    amount = float(amount)
    c = np.zeros_like(B)
    f = -amount * np.maximum(TW, AW)
    c[:, 0] = side * f
    if ALONG_ARM:
        c[:, 2] = -f * RISE_PER_IN
    put(kname, kc(kname) + c)
    print('SHOULDERS %s taken in %.3f more at the joint' % (kname, amount))
if MALE:
    put(STYLE + '_Male', kc(STYLE + '_Male') - MALE * take)
if HULK:
    put(STYLE + '_Hulk', kc(STYLE + '_Hulk') + sideways('Hulk', HULK))
print('SHOULDERS Humanoid joint dx %.4f, taken %.2f; Male back %.2f; Hulk off %.2f (its joint dx %.4f); up %.3f (from %.2f to %.2f along the arm)'
      % (hum_dx, OUT_SHARE, MALE, HULK, joint_dx('Hulk'), UP, U0, U1))

# The style's joint moves: the arm's bones (upper_arm and below, and the helpers at the shoulder joint, whose move is
# the joint's) take the arm's whole move; the rest of a side's bones near the shoulder the skin's move under them.
arm_move = np.array([-OUT_SHARE * hum_dx, 0.0, OUT_SHARE * hum_dx * RISE_PER_IN if ALONG_ARM else 0.0])
s = json.loads(bpy.data.texts[STYLE_TEXT].as_string())
moves = s[STYLE]['moves']
below = set()
for side_name in ('L', 'R'):
    below |= {b.name for b in rig.data.bones['upper_arm.' + side_name].children_recursive} | {'upper_arm.' + side_name}
corr = take + lift
changed = {}
for name, mv in moves.items():
    if not name.endswith(('.L', '.R')):
        continue
    sg = 1.0 if name.endswith('.L') else -1.0
    ua = np.array(moves['upper_arm.' + name[-1]])
    if name in below or np.linalg.norm(np.array(mv) - ua) < 0.1:
        d = arm_move * np.array([sg, 1, 1])
        h = np.array(rig.data.bones[name].head_local) - np.array([0, 0, Z0])
        u = float(along(h[None])[0])
        d = d + np.array([0, 0, UP * 0.5 * float(ss(u, U0, U1) + ss(u, BELOW_FROM, BELOW_TO))])   # a joint is mid-arm
    else:
        h = np.array(rig.data.bones[name].head_local) - np.array([0, 0, Z0])   # Body's own space
        dist = np.linalg.norm(B - h, axis=1)
        if dist.min() > 0.5:
            continue   # off the body (the *_vals bones): nothing anchors it
        near = np.argsort(dist)[:8]; w = 1.0 / (dist[near] ** 2 + 1e-6)
        d = (corr[near] * w[:, None]).sum(0) / w.sum()
    if np.linalg.norm(d) > 1e-5:
        changed[name] = [round(float(a + b), 5) for a, b in zip(mv, d)]
moves.update(changed)
bpy.data.texts[STYLE_TEXT].clear(); bpy.data.texts[STYLE_TEXT].write(json.dumps(s))
j = json.loads(bpy.data.texts[JOINTS_TEXT].as_string()); j['moves'].update(changed)
bpy.data.texts[JOINTS_TEXT].clear(); bpy.data.texts[JOINTS_TEXT].write(json.dumps(j, indent=1))
p = json.loads(body['humanoid_joint_moves']); p.update(changed); body['humanoid_joint_moves'] = json.dumps(p)
print('SHOULDERS %d joint moves changed: %s' % (len(changed), ', '.join(sorted(changed))))
print('SHOULDERS upper_arm.L move now', changed.get('upper_arm.L'))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('SHOULDERS saved', OUT)
